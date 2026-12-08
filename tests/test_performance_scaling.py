import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pytest
from fastapi import HTTPException
from agent_system.core.database import Database, ConversationBusy
from agent_system.core.memory import SharedMemory
from agent_system.core import task_queue
from agent_system.core.auth.manager import auth_manager
from agent_system.core.rate_limit import allow
from agent_system.core.circuit_breaker import admit, record, CircuitOpen


def seed(db, n=65, user='owner'):
    with db.connection(write=True) as conn:
        for i in range(n):
            db._put(conn, f'conversation:{user}-{i}', {'conversation_id':f'{user}-{i}', 'user_id':user, 'created_at':'2026-12-07', 'updated_at':f'2026-12-07T12:{i:02}', 'title':f'Conversation {i}', 'messages':[{'content':'x'*1000}]*10, 'status':'complete'})


def test_summary_pages_privacy_search_and_index(database):
    seed(database)
    seed(database, 3, 'other')
    rows = database.list_conversations('owner', limit=30)
    assert len(rows) == 30 and all('messages' not in row for row in rows)
    assert len(database.list_conversations('owner', limit=30, offset=60)) == 5
    assert database.list_conversations('owner', search='%') == []
    assert len(database.list_conversations('owner', search='Conversation 64')) == 1
    with database.connection() as conn:
        plan = conn.execute("EXPLAIN QUERY PLAN SELECT summary FROM naml_conversations WHERE user_id='owner' ORDER BY updated_at DESC,conversation_id DESC LIMIT 30").fetchall()
    assert 'naml_conversations_user_updated' in str(plan)
    database.delete_document('conversation:owner-64')
    assert not database.list_conversations('owner', search='Conversation 64')


def test_summary_backfill_reopen(database, tmp_path):
    seed(database, 5)
    with database.connection(write=True) as conn:
        conn.execute('DELETE FROM naml_migrations')
        conn.execute('DELETE FROM naml_conversations')
    reopened = Database(backend='sqlite', path=database.path, legacy_dir=tmp_path/'none')
    assert len(reopened.list_conversations('owner')) == 5


def test_api_page_validation(client, headers, database):
    seed(database, user=auth_manager.get_user_by_username('admin').id)
    response = client.get('/api/conversations?limit=30', headers=headers)
    assert len(response.json()) == 30 and response.headers['X-Has-More'] == 'true'
    assert client.get('/api/conversations?limit=101', headers=headers).status_code == 422
    assert client.get('/api/conversations?offset=-1', headers=headers).status_code == 422


def test_idempotency_concurrent_and_payload_conflict(database):
    def submit(_):
        return database.start_turn(SharedMemory('same', 'owner').to_dict(), request_key='same-key', fingerprint='hash1', queue=True)
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(submit, range(16)))
    assert len({r['session_id'] for r in results}) == 1
    assert len(database.list_sessions('owner')) == 1
    with pytest.raises(ConversationBusy):
        database.start_turn(SharedMemory('different', 'owner').to_dict(), request_key='same-key', fingerprint='hash2')
    with database.connection() as conn:
        assert conn.execute('SELECT COUNT(*) FROM naml_jobs').fetchone()[0] == 1


def test_queue_single_claim_and_expired_writer_fence(database):
    data = database.start_turn(SharedMemory('queued', 'owner').to_dict(), queue=True)
    with ThreadPoolExecutor(max_workers=4) as executor:
        jobs = list(executor.map(lambda _:task_queue.claim(database), range(4)))
    assert len([j for j in jobs if j]) == 1
    sid, token = next(j for j in jobs if j)
    assert task_queue.heartbeat(database, sid, token)
    with database.connection(write=True) as conn:
        database.execute(conn, 'UPDATE naml_jobs SET lease_until=0 WHERE session_id=?', (sid,))
    task_queue.recover_expired(database)
    data.update(status='complete', final_synthesis='late', _job_token=token)
    assert database.save_session(data) is False
    assert database.get_session(sid)['status'] == 'failed'
    assert task_queue.claim(database) is None


def test_queue_worker_executes_once(client, headers, database, monkeypatch):
    from agent_system import task_worker
    from agent_system.core.director import Director
    calls = []
    def run(self, task, memory):
        calls.append(task)
        memory.status='complete'; memory.final_synthesis='done'; memory.save_to_file()
    monkeypatch.setenv('NAML_TASK_QUEUE','database')
    monkeypatch.setattr(Director,'run',run)
    h = headers | {'Idempotency-Key':'test-request-123'}
    first=client.post('/api/task',headers=h,json={'task':'hello'})
    repeat=client.post('/api/task',headers=h,json={'task':'hello'})
    assert first.status_code == 200 and repeat.json()==first.json() and calls==[]
    assert task_worker.run_one()
    assert calls==['hello'] and not task_worker.run_one()
    assert database.get_session(first.json()['session_id'])['status']=='complete'
    assert client.post('/api/task',headers=h,json={'task':'changed'}).status_code==409


def test_rate_limit_is_atomic(database):
    def attempt(_):
        try: allow('u','test',5,3600); return True
        except HTTPException as e: assert e.status_code==429 and 'Retry-After' in e.headers; return False
    with ThreadPoolExecutor(max_workers=8) as executor:
        assert sum(executor.map(attempt, range(20))) == 5


def test_circuit_shared_half_open(database, monkeypatch):
    from agent_system.core import circuit_breaker as breaker
    clock=[1000]
    monkeypatch.setattr(breaker.time,'time',lambda:clock[0])
    for _ in range(3): record('test','model',admit('test','model'),True)
    with pytest.raises(CircuitOpen): admit('test','model')
    clock[0]+=31
    ticket=admit('test','model')
    with pytest.raises(CircuitOpen): admit('test','model')
    record('test','model',ticket,False)
    assert isinstance(admit('test','model'),int)


def test_catalog_single_flight_and_credential_isolation(monkeypatch):
    from agent_system.core.catalog_cache import cached_catalog, _local
    monkeypatch.delenv('REDIS_URL',raising=False);_local.clear()
    calls=[]
    def fetch(): calls.append(1);time.sleep(.01);return ['model']
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert list(pool.map(lambda _:cached_catalog('test','key',fetch),range(8))) == [['model']]*8
    assert len(calls)==1
    cached_catalog('test','different',fetch)
    assert len(calls)==2


def test_gzip_and_cache_headers(client, headers, database):
    seed(database, user=auth_manager.get_user_by_username('admin').id)
    r=client.get('/api/conversations', headers=headers | {'Accept-Encoding':'gzip'})
    assert r.headers.get('content-encoding')=='gzip'
    assert r.headers['cache-control']=='private, no-store'
    assert 'Server-Timing' in r.headers and 'X-Request-ID' in r.headers
    assets=list(Path('dist/assets').glob('*.js'))
    if assets:
        response=client.get('/assets/'+assets[0].name)
        assert 'immutable' in response.headers['cache-control']
        assert client.get('/').headers['cache-control']=='no-cache'


def test_replay_after_daily_quota_and_concurrent_quota(database):
    from agent_system.core.database import SessionQuota
    day='2026-12-07'
    def submit(key):
        data=SharedMemory('task','limited').to_dict();data['created_at']=day+'T00:00:00Z'
        return database.start_turn(data,request_key=key,fingerprint='same',session_limit=1,quota_day=day)
    first=submit('one')
    assert submit('one')['session_id']==first['session_id']
    with pytest.raises(SessionQuota): submit('two')


def test_telemetry_minimal_schema_and_auth(client,headers):
    assert client.post('/api/telemetry/vitals',json={'name':'LCP','value':123,'route':'home'}).status_code in (401,403)
    assert client.post('/api/telemetry/vitals',headers=headers,json={'name':'LCP','value':123,'route':'home'}).status_code==204
    assert client.post('/api/telemetry/vitals',headers=headers,json={'name':'LCP','value':123,'route':'home','message':'not allowed'}).status_code==422


def test_admin_session_n_plus_one_removed(client,headers,database,monkeypatch):
    for i in range(5):database.start_turn(SharedMemory('x','owner').to_dict())
    calls=[]
    original=database.get_document
    def read(key,*args):
        calls.append(key);return original(key,*args)
    monkeypatch.setattr(database,'get_document',read)
    r=client.get('/api/admin/sessions',headers=headers)
    assert r.status_code==200 and len(r.json())==5
    # Authentication reads users once; enrichment reads it once for all rows.
    assert calls.count('users')==2


def test_queue_capacity_is_transactional(database,monkeypatch):
    monkeypatch.setenv('NAML_MAX_QUEUED_JOBS','1')
    database.start_turn(SharedMemory('one','owner').to_dict(),queue=True)
    with pytest.raises(task_queue.QueueFull):
        database.start_turn(SharedMemory('two','owner').to_dict(),queue=True)
    assert len(database.list_sessions('owner'))==1
    assert len(database.list_conversations('owner'))==1
