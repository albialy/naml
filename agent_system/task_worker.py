"""Run with: python -m agent_system.task_worker (same DB and model configuration as API)."""
import logging
import signal
import threading
from agent_system.core.database import get_database
from agent_system.core.memory import SharedMemory
from agent_system.core import task_queue

log = logging.getLogger(__name__)


def run_one():
    db = get_database()
    task_queue.recover_expired(db)
    job = task_queue.claim(db)
    if not job:
        return False
    sid, token = job
    data = db.get_session(sid)
    if not data or data.get("status") in ("complete", "failed", "cancelled"):
        task_queue.finish(db, sid, token)
        return True
    memory = SharedMemory(data["task_original"], data["user_id"])
    for key in memory.to_dict():
        if key in data:
            setattr(memory, key, data[key])
    memory._job_token = token
    stopped = threading.Event()
    def pulse():
        while not stopped.wait(10):
            try:
                if not task_queue.heartbeat(db, sid, token):
                    return
            except Exception:
                log.warning("Job heartbeat unavailable")
    thread = threading.Thread(target=pulse, daemon=True)
    thread.start()
    try:
        from agent_system.api.routes.tasks import run_task_background
        run_task_background(memory.task_original, memory)
        task_queue.finish(db, sid, token)
    finally:
        stopped.set()
        thread.join(timeout=2)
    return True


def main():
    if not task_queue.enabled():
        raise SystemExit("Set NAML_TASK_QUEUE=database on the API and worker")
    logging.basicConfig(level=logging.INFO)
    stopped = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stopped.set())
    while not stopped.is_set():
        try:
            busy = run_one()
        except Exception:
            log.exception("Task worker unavailable")
            busy = False
        if not busy:
            stopped.wait(1)
    get_database().close()

if __name__ == "__main__":
    main()
