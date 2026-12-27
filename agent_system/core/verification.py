"""Account-scoped, bounded evaluation history. Never promote automatically or store prompts here."""
import hashlib
import logging
from datetime import datetime, timezone

from agent_system.core.database import get_database


def key(uid):
    return "verification:v1:" + hashlib.sha256(str(uid).encode()).hexdigest()


def history(uid):
    return get_database().get_document(key(uid), [])


def record(uid, method, state, *, severity=None, critic="none", shape=None, execution=None):
    event = dict(version=1, method=method, state=state, severity=severity,
                 critic=critic, eligible=False, at=datetime.now(timezone.utc).isoformat())
    if execution:
        event["execution"] = execution
    if shape:
        event["shape"]=hashlib.sha256(shape.encode()).hexdigest()[:16]
    if uid:
        try:
            get_database().mutate_document(key(uid), lambda rows: [event]+rows[:79], [])
        except Exception:
            logging.getLogger(__name__).warning("Verification journal unavailable")
            event["unsaved"]=True
    return event


def review(memory, calls):
    # Compare actual completed calls including fallback, rather than configured role names.
    verdict=memory.execution.get("critique")
    actors=set()
    critic="none"
    for row in calls:
        if row.get("status")!="complete":
            continue
        model=(row.get("model") or "unknown").lower().split("/")[-1].split(":")[0]
        if row.get("stage")=="review":
            critic=("unknown" if not actors or model=="unknown" or "unknown" in actors
                    else "same" if model in actors else "distinct_id")
        else:
            actors.add(model)
    severity=None
    if memory.status!="complete":
        state="incomplete"
    elif not verdict:
        state="review_failed" if any(c.get("stage")=="review" for c in calls) else "not_reviewed"
    else:
        severity=verdict["severity"]
        if memory.execution.get("revision_applied"):
            state="revision_pending"
        elif verdict["issues"]:
            state="issues"
        else:
            state="reviewed"
    route=memory.execution.get("route")
    route=route if route in {"vision","direct","clarify","single","team","research","linear_program"} else "other"
    return record(memory.user_id,route,state,severity=severity,critic=critic)
