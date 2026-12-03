import json
from types import SimpleNamespace

import pytest

from agent_system.core.director import Director
from agent_system.core.linear_program import execute, model_from_code, solve_lp


def factory(days):
    return f'''solve_lp(sense="max",
        variables=[("iPod",5000,10000),("iPhone",0,15000),("iPad",4000,8000)],
        objective=[4,6,10],constraints=[
        ("أيام الإنتاج", ["1/6000","1/5000","1/3000"], "<=", {days}),
        ("مساحة المخزن", [0.04,0.045,0.21], "<=", 6000)])'''


def test_factory_and_followups_in_chat(client, headers, monkeypatch):
    conversation = None
    turns = iter([5, 4, 2])
    history = []

    def complete(system_prompt, user_message, **kwargs):
        if "lightweight request router" in system_prompt:
            return json.dumps({"route": "linear_program"})
        history.append(user_message)
        return factory(next(turns))

    connector = SimpleNamespace(complete=complete, provider="local", model_name="fixture")
    monkeypatch.setattr(Director, "_role_connector", lambda self, role: connector)
    for task, status, expected in [
        ("حل مسألة المصنع بخمسة أيام", "optimal", "145,000"),
        ("طيب لو أربعة أيام؟", "optimal", "115,000"),
        ("ولو يومين؟", "infeasible", "2.16666667"),
    ]:
        data = {"task": task}
        if conversation:
            data["conversation_id"] = conversation
        response = client.post("/api/task", headers=headers, json=data)
        assert response.status_code == 200, response.text
        run = response.json()
        conversation = run["conversation_id"]
        session = client.get(f"/api/task/{run['session_id']}/status", headers=headers).json()
        assert session["status"] == "complete", session
        assert session["execution"]["solver"]["status"] == status
        assert expected in session["final_synthesis"]
    assert "145,000" in history[1] and "115,000" in history[2]


def test_equality_and_minimization():
    model = dict(sense="min", variables=[("x",None,None)], objective=[3], constraints=[("fixed",[1],"==",-2)])
    result = solve_lp(**model)
    assert result == {"status":"optimal", "objective":-6, "values":[-2], "lhs":[-2]}


def test_unbounded_and_timeout():
    model = dict(sense="max", variables=[("x",0,None)],objective=[1],constraints=[])
    assert solve_lp(**model) == {"status":"unbounded"}
    assert execute(factory(5), 0)[1] == {"status":"limit"}


@pytest.mark.parametrize("code", [
    "print(99)", factory(5).replace("5000,10000", "abs(-5000),10000"),
    factory(5).replace("0.045,0.21", "0.045"), factory(5).replace("0.045","1e999"),
])
def test_invalid_models(code):
    with pytest.raises(ValueError):
        model_from_code(code)
