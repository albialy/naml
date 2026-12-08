"""Transactional outbox for chat jobs. No automatic replay of charged model calls."""
import os
import time
import uuid


def enabled():
    return os.getenv("NAML_TASK_QUEUE", "inline") == "database"


def initialize(db):
    with db.connection(write=True) as conn:
        db.lock(conn, "schema:jobs:v1")
        conn.execute("CREATE TABLE IF NOT EXISTS naml_jobs (session_id TEXT PRIMARY KEY, state TEXT NOT NULL, token TEXT, lease_until DOUBLE PRECISION NOT NULL DEFAULT 0, created_at TEXT NOT NULL)")
        conn.execute("CREATE INDEX IF NOT EXISTS naml_jobs_state_created ON naml_jobs (state, created_at)")
        conn.execute("CREATE TABLE IF NOT EXISTS naml_requests (request_key TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, session_id TEXT NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS naml_rate_limits (bucket TEXT PRIMARY KEY, count INTEGER NOT NULL, expires_at DOUBLE PRECISION NOT NULL)")
        conn.execute("CREATE INDEX IF NOT EXISTS naml_rate_limits_expiry ON naml_rate_limits (expires_at)")


class QueueFull(ValueError):
    pass


def check_capacity(db, conn, user_id):
    db.lock(conn, "queue:admission")
    total = conn.execute("SELECT COUNT(*) FROM naml_jobs WHERE state='queued'").fetchone()[0]
    owned = db.execute(conn, "SELECT COUNT(*) FROM naml_jobs j JOIN naml_sessions s ON s.session_id=j.session_id WHERE j.state='queued' AND s.user_id=?", (user_id,)).fetchone()[0]
    if total >= int(os.getenv("NAML_MAX_QUEUED_JOBS", "1000")) or owned >= int(os.getenv("NAML_MAX_USER_QUEUED_JOBS", "20")):
        raise QueueFull("طابور التنفيذ ممتلئ مؤقتًا. أعد المحاولة لاحقًا.")


def enqueue(db, conn, data):
    db.execute(conn, "INSERT INTO naml_jobs (session_id,state,created_at) VALUES (?,?,?)", (data["session_id"], "queued", data["created_at"]))


def claim(db):
    with db.connection(write=True) as conn:
        sql = "SELECT session_id FROM naml_jobs WHERE state='queued' ORDER BY created_at,session_id LIMIT 1"
        if db.backend == "postgres":
            sql += " FOR UPDATE SKIP LOCKED"
        row = conn.execute(sql).fetchone()
        if not row:
            return None
        token = uuid.uuid4().hex
        db.execute(conn, "UPDATE naml_jobs SET state='running',token=?,lease_until=? WHERE session_id=?", (token, time.time() + 90, row[0]))
        return row[0], token


def heartbeat(db, sid, token):
    with db.connection(write=True) as conn:
        return db.execute(conn, "UPDATE naml_jobs SET lease_until=? WHERE session_id=? AND token=? AND state='running' AND lease_until>?", (time.time() + 90, sid, token, time.time())).rowcount == 1


def finish(db, sid, token):
    with db.connection(write=True) as conn:
        db.execute(conn, "UPDATE naml_jobs SET state='done',lease_until=0 WHERE session_id=? AND token=? AND state='running'", (sid, token))


def recover_expired(db):
    from agent_system.core.database import now
    with db.connection(write=True) as conn:
        sql = "SELECT session_id FROM naml_jobs WHERE state='running' AND lease_until<?"
        if db.backend == "postgres":
            sql += " FOR UPDATE SKIP LOCKED"
        for (sid,) in db.execute(conn, sql, (time.time(),)).fetchall():
            db.execute(conn, "UPDATE naml_jobs SET state='failed',token=NULL WHERE session_id=?", (sid,))
            row = db.execute(conn, "SELECT data FROM naml_sessions WHERE session_id=?", (sid,)).fetchone()
            if row:
                import json
                data = json.loads(row[0])
                if data.get("status") in ("pending", "running", "synthesizing"):
                    data.update(status="failed", completed_at=now(), final_synthesis="توقف عامل التنفيذ. يمكنك إعادة المحاولة؛ لم نكرر الاستدعاء تلقائيًا.")
                    data.pop("_job_token", None)
                    if data.get("conversation_id"):
                        db.lock(conn, "conversation:" + data["conversation_id"])
                    db._save_session(conn, data)
                    db._update_conversation(conn, data)
