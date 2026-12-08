"""Shared provider/model circuit state; one half-open probe across processes."""
import hashlib
import time
from agent_system.core.database import get_database

class CircuitOpen(RuntimeError):
    pass


def _key(provider, model):
    return "circuit:" + hashlib.sha256((provider + ":" + model).encode()).hexdigest()


def admit(provider, model):
    ticket = []
    def update(state):
        state = state or {"failures": 0, "until": 0, "generation": 0}
        if state["until"] > time.time():
            raise CircuitOpen("المصدر غير متاح مؤقتًا؛ أعد المحاولة لاحقًا.")
        if state["failures"] >= 3:
            state["generation"] += 1
            state["until"] = time.time() + 100  # only one probe; bounded by provider timeout
        ticket.append(state["generation"])
        return state
    get_database().mutate_document(_key(provider, model), update)
    return ticket[0]


def record(provider, model, ticket, failed):
    def update(state):
        if not state or state["generation"] != ticket:
            return state
        if not failed:
            return {"failures": 0, "until": 0, "generation": ticket + 1}
        state["failures"] += 1
        if state["failures"] >= 3:
            state.update(until=time.time() + 30, generation=ticket + 1)
        return state
    get_database().mutate_document(_key(provider, model), update)
