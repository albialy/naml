from unittest.mock import Mock
import pytest
from fastapi import HTTPException
from agent_system.simulation import service, planner, long_context
from agent_system.simulation.catalog import CATALOG, describe
from agent_system.simulation.models import example, Design
from agent_system.simulation.schema import template, experiment_adapter
from agent_system.simulation.engine import run_experiment


@pytest.mark.parametrize("kind", ["production", "workflow", "queue", "schedule", "cohort"])
def test_description_matches_actual_report(kind):
    raw = template(kind) if kind in ("production", "workflow") else example(kind)
    model = experiment_adapter.validate_python(raw)
    desc = describe(model)
    out = run_experiment(raw, 1)
    keys = set(out["summary"]) if "summary" in out else {m["key"] for m in out["metrics"]}
    assert desc["executable"] and set(desc["metrics"]) == keys
    assert desc["horizon"] > 0 and desc["time_unit"]
    assert desc["kind"] in planner.KINDS


def test_design_is_never_a_calculation():
    study = Design(kind="design", name="دراسة", objective="هدف", assumptions="فرض", data_source="مصدر")
    assert not describe(study)["executable"]
    assert set(planner.KINDS) == set(CATALOG) - {"design"}
    with pytest.raises(ValueError):
        run_experiment(study.model_dump(), 1)


@pytest.mark.parametrize("group,n,read", [("scenario", 100, service.list_scenarios),
                                         ("run", 200, service.list_runs)])
def test_batched_read(database, monkeypatch, group, n, read):
    owner = "alice"
    idx = f"simulation:{group}s:{owner}"
    assert read(owner) == []
    ids = list(map(str, range(n)))
    database.set_document(idx, ids)
    for i in ids:
        database.set_document(f"simulation:{group}:{i}", dict(id=i, user_id=owner, spec=template()))
    execute = Mock(wraps=database.execute)
    monkeypatch.setattr(database, "execute", execute)
    assert [r["id"] for r in read(owner)] == ids[::-1]
    assert execute.call_count == 2
    for bad in ("missing", "foreign"):
        database.set_document(idx, [bad])
        if bad == "foreign":
            database.set_document(f"simulation:{group}:foreign", dict(user_id="bob"))
        with pytest.raises(HTTPException) as err:
            read(owner)
        assert err.value.status_code == 404


def test_long_draft_routing(monkeypatch):
    monkeypatch.setenv("SUBQ_API_KEY", "test-only")
    monkeypatch.delenv("NAML_SUBQ_DRAFT_USERS", raising=False)
    post = Mock()
    monkeypatch.setattr(long_context.requests, "post", post)
    context = {"question": "س" * 37000}
    assert long_context.read_draft("a", "draft", context) is None
    monkeypatch.setenv("NAML_SUBQ_DRAFT_USERS", "a")
    assert long_context.read_draft("b", "draft", context) is None
    assert not long_context.allowed("a", 36000)
    assert not long_context.allowed("a", 160001)
    assert long_context.allowed("a", 160000)
    post.assert_not_called()
    post.return_value.status_code = 200
    post.return_value.json.return_value = {"choices": [{"finish_reason":"stop", "message":{"content":'{"message":"ok"}'}}]}
    assert long_context.read_draft("a", "draft", context) == {"message":"ok"}
    assert post.call_args.args[0] == "https://api.subq.ai/v1/chat/completions"
    assert post.call_args.kwargs["json"]["model"] == "subq-savant-latest"
    post.return_value.status_code = 429
    assert long_context.read_draft("a", "draft", context) is None
    post.side_effect = long_context.requests.Timeout()
    assert long_context.read_draft("a", "draft", context) is None
    monkeypatch.delenv("SUBQ_API_KEY")
    assert not long_context.allowed("a", 40000)


def test_large_draft_cannot_skip_schema(monkeypatch):
    monkeypatch.setenv("SUBQ_API_KEY", "test-only")
    monkeypatch.setenv("NAML_SUBQ_DRAFT_USERS", "a")
    monkeypatch.setattr(planner, "read_sources", lambda doc: {"A": ("file", "page", "x"*40000)})
    read = Mock(return_value={"spec":{"kind":"unknown"}})
    monkeypatch.setattr(long_context, "read_draft", read)
    body = planner.DraftRequest(question="دراسة بدائل")
    assert planner.draft(body, "b")["spec"]["kind"] == "design"
    read.assert_not_called()
    assert planner.draft(body, "a")["spec"]["kind"] == "design"
    read.assert_called_once()
