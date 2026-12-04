import json
from types import SimpleNamespace

import pytest

from agent_system.api.routes.plan_comparisons import STAFFING
from agent_system.core.director import Director
from agent_system.core.linear_program import report, solve_lp
from agent_system.core.plan_comparison import compare, rate_model, saved_plan


def test_staffing_from_chat_to_simulation(client, headers, monkeypatch):
    base = "solve_lp(" + ", ".join(f"{k}={v!r}" for k, v in STAFFING.items()) + ")"
    inputs = iter([base, 'change_rate(variable="مكالمات",rate=3)'])

    def complete(system_prompt, user_message, **kwargs):
        if "lightweight request router" in system_prompt:
            return json.dumps({"route": "linear_program"})
        return next(inputs)

    connector = SimpleNamespace(complete=complete, provider="local", model_name="fixture")
    monkeypatch.setattr(Director, "_role_connector", lambda self, role: connector)
    run = client.post("/api/task", headers=headers, json={"task": "وزع وقت التواصل"}).json()
    cid = run["conversation_id"]
    run = client.post("/api/task", headers=headers, json={
        "conversation_id": cid, "task": "خفض معدل المكالمات إلى 3 وقارن وحدد التعادل"
    }).json()
    messages = client.get("/api/conversations/" + cid, headers=headers).json()["messages"]
    answer = messages[-1]
    assert answer["has_plan"] and answer["status"] == "complete"
    assert all(s in answer["content"] for s in ("الخطة السابقة: 36", "الخطة الجديدة: 40", "مكالمات = 4"))
    url = "/api/simulation/plans/" + run["session_id"]
    assert client.get(url).status_code in (401, 403)
    data = client.get(url, headers=headers).json()
    assert data["plan"]["values"] == [4, 6]
    comparison = data["comparison"]
    assert comparison["alternative"]["values"] == [0, 10]
    assert comparison["baseline"]["score"] == 36
    assert comparison["difference"] == comparison["crossing"] == 4
    preview = client.post(url, headers=headers, json={"variable":"مكالمات","rate":5}).json()
    assert preview["comparison"]["alternative"]["values"] == [4, 6]
    assert preview["comparison"]["identical"]
    assert client.get(url, headers=headers).json() == data


def test_saved_legacy_and_checked_cli_report():
    result = solve_lp(**STAFFING)
    legacy = {"status":"complete", "execution":{"solver":{"status":"optimal"}},
              "final_synthesis":report(STAFFING, result)}
    plan = saved_plan(legacy)
    assert plan["values"] == [4, 6]
    model = rate_model(plan, "مكالمات", 3)
    assert compare(plan, model, solve_lp(**model)["values"])["crossing"] == 4
    model["variables"][0] = ("مكالمات", 3, 4)
    assert compare(plan, model, [3, 7]) is None
    with pytest.raises(ValueError):
        rate_model(plan, "غير موجود", 3)


def test_standalone_case(client, headers):
    path = "/api/simulation/plans/staffing"
    assert client.get(path, headers=headers).json()["comparison"]["difference"] == 4
    assert client.post(path, headers=headers, json={"variable":"wrong", "rate":4}).status_code == 422
    assert client.get("/api/simulation/plans/missing",headers=headers).status_code == 404
