import json
from types import SimpleNamespace

import pytest

from agent_system.api.routes.plan_comparisons import STAFFING
from agent_system.core.director import Director
from agent_system.core.linear_program import report, solve_lp
from agent_system.core.plan_comparison import compare, rate_model, saved_plan


def test_staffing_from_chat_to_simulation(client, headers, monkeypatch):
    base = "solve_lp(" + ", ".join(f"{k}={v!r}" for k, v in STAFFING.items()) + ")"
    inputs = iter([base, 'change_rate(variable="مكالمات",rate=3)', 'change_rate(variable="مكالمات")'])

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
    question = {"conversation_id": cid, "task": "إمتى أغير توزيع ساعات المكالمات؟"}
    response = client.post("/api/task", headers=headers, json=question)
    assert response.status_code == 200
    answer = client.get("/api/conversations/" + cid, headers=headers).json()["messages"][-1]
    assert "عتبة تغيّر التوزيع الأمثل" in answer["content"]
    assert "مكالمات = 4" in answer["content"]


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


@pytest.mark.parametrize("variable, rate, threshold, below, above", [
    ("مكالمات", 3, 4, [0, 10], [4, 6]),
    ("مكالمات", 4, 4, [0, 10], [4, 6]),
    ("مكالمات", 5, 4, [0, 10], [4, 6]),
    ("واتساب", 4, 6, [4, 6], [0, 10]),
])
def test_decision_threshold(client, headers, variable, rate, threshold, below, above):
    response = client.post("/api/simulation/plans/staffing", headers=headers, json={"variable":variable, "rate":rate})
    comparison = response.json()["comparison"]
    decision = comparison["decision"]
    assert decision["rate"] == threshold
    assert decision["below"]["values"] == below
    assert decision["above"]["values"] == above
    if variable == "مكالمات" and rate == 5:
        assert comparison["identical"]
        assert comparison["baseline"]["score"] == comparison["alternative"]["score"] == 44


def test_threshold_uses_resource_weights_and_bounds():
    from agent_system.core.plan_comparison import allocation_threshold, parse_rate_change
    model = dict(sense="max", variables=[("A",1,3),("B",2,None)], objective=[12,4],
                 constraints=[("budget", [2,1], "<=", 10)])
    prior = {"model":model, "values":[3,4]}
    same, name = parse_rate_change('change_rate(variable="A")', prior)
    decision = allocation_threshold(same, name)
    assert decision["rate"] == 8
    assert decision["below"]["values"] == [1,8]
    assert decision["above"]["values"] == [3,4]
    for rate, side in [(7, "below"), (9, "above")]:
        assert solve_lp(**rate_model(prior, "A", rate))["values"] == decision[side]["values"]
    for constrained in [
        {**model, "constraints":model["constraints"] + [("extra", [1,2], "<=", 12)]},
        {**model, "variables":[("A",1,1),("B",2,None)]},
        {**model, "sense":"min"},
    ]:
        assert allocation_threshold(constrained, "A") is None


def test_explicit_bounds_in_chat_model_and_saved_study(client, headers, monkeypatch):
    from agent_system.core.plan_comparison import allocation_threshold, comparison_report
    model = dict(sense="max", variables=[("واتساب",0,None),("مكالمات",0,None)], objective=[6,5],
                 constraints=[("إجمالي الوقت (ساعة)", [1,1], "<=", 10),
                              ("مكالمات حد أقصى (ساعة)", [0,1], "<=", 4),
                              ("واتساب حد أدنى (ساعة)", [1,0], ">=", 2)])
    answer = solve_lp(**model)
    previous = {"model":model, "values":answer["values"]}
    assert previous["values"] == [10,0] and answer["objective"] == 60
    result = compare(previous, model, answer["values"], "مكالمات")
    decision = result["decision"]
    assert decision["rate"] == 6
    assert decision["below"]["values"] == [10,0]
    assert decision["above"]["values"] == [6,4]
    assert "المثلى (60)" in comparison_report(result)
    for rate, score in [(5,60),(6,60),(7,64)]:
        assert solve_lp(**rate_model(previous, "مكالمات", rate))["objective"] == score
    equivalent = {**model, "variables":[("واتساب",2,None),("مكالمات",0,4)],
                  "constraints":model["constraints"][:1]}
    assert compare(previous, equivalent, answer["values"], "مكالمات") == result
    negative = {**model, "constraints":[("cap", [0,-2], ">=", -8), ("min", [-3,0], "<=", -6),
                                         *model["constraints"][:1]]}
    assert allocation_threshold(negative, "مكالمات") == decision
    fixed = {**model, "constraints":model["constraints"] + [("fixed", [0,2], "==", 4)]}
    assert allocation_threshold(fixed, "مكالمات") is None
    # A comparison saved before this fix had an explicit JSON null decision.
    legacy = dict(status="complete", execution={"solver":{"status":"optimal"}, "lp_plan":previous,
                                                "lp_comparison":{**result, "decision":None}})
    monkeypatch.setattr("agent_system.api.routes.plan_comparisons.get_database",
                        lambda: SimpleNamespace(get_session=lambda source: legacy))
    reopened = client.get("/api/simulation/plans/legacy", headers=headers)
    assert reopened.status_code == 200
    assert reopened.json()["comparison"]["decision"] == decision
