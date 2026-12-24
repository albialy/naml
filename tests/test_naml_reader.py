import json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from agent_system.api.routes.simulation import router
from agent_system.core.auth.middleware import get_current_user
from agent_system.simulation import reader as r

URL = "/api/simulation/reading"


def sample(text="نص تجريبي"):
    return {"question":"ما القيود؟", "files":[{"name":"بيانات.txt","text":text}]}


def raw(text="abc"):
    return json.dumps(sample(text), ensure_ascii=False).encode()


@pytest.fixture
def account(database, monkeypatch):
    monkeypatch.setenv("SUBQ_API_KEY","fake-only")
    monkeypatch.setenv("NAML_READER_USERS","a,b")
    monkeypatch.setattr(r.requests,"post",Mock(side_effect=AssertionError("unexpected network")))
    app = FastAPI()
    app.include_router(router)
    user = SimpleNamespace(id="a")
    app.dependency_overrides[get_current_user] = lambda: user
    with TestClient(app) as client:
        yield client, user, database


def test_ownership_approval_and_result(account, monkeypatch):
    client, user, db = account
    db.set_document("project:one", {"user_id":"a"})
    path = URL+"?project_id=one"
    res = client.post(path, json=sample())
    assert res.status_code == 200, res.text
    j = res.json()
    assert j["state"]=="ready" and "owner" not in j
    assert not r.run_one()
    assert not client.get(URL).json()["jobs"]
    endpoint = URL + "/" + j["id"]
    user.id = "b"
    assert client.get(path).status_code == 404
    assert client.delete(endpoint).status_code == 404
    user.id = "a"
    assert client.post(endpoint+"/confirm").status_code == 404
    for _ in range(2):
        assert client.post(endpoint+"/confirm?project_id=one").json()["state"]=="queued"
    mocked = Mock(return_value={"answer":"النتيجة"})
    monkeypatch.setattr(r,"request_text",mocked)
    assert r.run_one() and not r.run_one()
    assert mocked.call_count == 1
    assert db.get_document(r.payload_key(j["id"])) is None
    assert client.get(path).json()["jobs"][0]["answer"]=="النتيجة"
    assert client.delete(endpoint+"?project_id=one").status_code == 200
    assert client.get(path).json()["jobs"] == []


def test_disabled_and_oversize(account, monkeypatch):
    client,user,_ = account
    user.id="off"
    assert client.post(URL,json=sample()).status_code==403
    user.id="a"
    assert client.post(URL,json=sample(" ")).status_code==422
    assert client.post(URL,json=sample("a\0b")).status_code==422
    monkeypatch.setattr(r,"MAX_BODY",30)
    assert client.post(URL,json=sample("x"*31)).status_code==413


def test_estimate_without_truncation():
    text, meta = r.prepare(raw("x"*11_960_000))
    assert len(json.loads(text)["files"][0]["text"])==11_960_000
    assert 3900000 < meta["estimated"] < r.WINDOW-r.OUTPUT
    assert meta["usd"] <= meta["ceiling"]
    with pytest.raises(HTTPException) as e:
        r.prepare(raw("x"*12_000_000))
    assert e.value.status_code == 413


def test_race_and_no_stale_publish(account,monkeypatch):
    j = r.stage("a",None,raw())
    r.action("a",None,j["id"],True)
    def read(*args):
        r.action("a",None,j["id"],False)
        return {"answer":"stale"}
    monkeypatch.setattr(r,"request_text",read)
    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(lambda _: r.run_one(),range(4))) == 1
    assert r.listing("a",None)==[]


def test_recovery_no_paid_retry(account,monkeypatch):
    j = r.stage("a",None,raw())
    r.action("a",None,j["id"],True)
    assert r.claim()
    now = r.time.time()
    monkeypatch.setattr(r.time,"time",lambda:now+1300)
    assert not r.run_one()
    assert r.listing("a",None)[0]["state"]=="failed"
    monkeypatch.setattr(r.time,"time",lambda:now+90000)
    assert not r.run_one() and r.listing("a",None)==[]


def test_stream(account):
    fake = Mock()
    response = Mock(status_code=200)
    response.iter_lines.return_value = [
        b': keepalive',b'data: {"choices":[{"delta":{"reasoning":"private"}}]}',
        b'data: {"choices":[{"delta":{"content":"yes"},"finish_reason":"stop"}]}',
        b'data: {"choices":[],"usage":{"prompt_tokens":1000,"completion_tokens":100}}',
        b'data: [DONE]']
    fake.__enter__ = Mock(return_value=response)
    fake.__exit__ = Mock(return_value=False)
    r.requests.post.side_effect=None
    r.requests.post.return_value=fake
    assert r.request_text("test",lambda:False)==dict(answer="yes",input_tokens=1000,output_tokens=100,usage_usd=.000075)
    response.status_code=429
    with pytest.raises(r.ReadError):
        r.request_text("test", lambda:False)


def test_quota(account):
    for _ in range(5):
        j = r.stage("a",None,raw())
        r.action("a",None,j["id"],True)
        r.action("a",None,j["id"],False)
    j = r.stage("a",None,raw())
    with pytest.raises(HTTPException) as err:
        r.action("a",None,j["id"],True)
    assert err.value.status_code==429


def test_expiry_removes_payload(account,monkeypatch):
    _,_,db = account
    j = r.stage("a",None,raw())
    monkeypatch.setattr(r.time,"time",lambda:j["expires"]+1)
    assert not r.run_one()
    assert db.get_document(r.payload_key(j["id"])) is None


def test_background_loop_runs_confirmed_jobs_only(account, monkeypatch):
    from threading import Thread, Event
    from time import monotonic, sleep
    client, _, _ = account
    monkeypatch.setattr(r,"request_text",lambda value, cancelled: {"answer":"ok"})
    stop = Event()
    worker = Thread(target=r.loop, args=(stop,), daemon=True)
    worker.start()
    try:
        job = client.post(URL,json=sample()).json()
        assert client.get(URL).json()["jobs"][0]["state"] == "ready"
        client.post(URL + "/" + job["id"] + "/confirm").raise_for_status()
        deadline = monotonic() + 4
        while monotonic() < deadline:
            item = client.get(URL).json()["jobs"][0]
            if item["state"] == "done":
                break
            sleep(.05)
        assert item["answer"]=="ok"
    finally:
        stop.set()
        r.wake.set()
        worker.join(3)
        assert not worker.is_alive()
