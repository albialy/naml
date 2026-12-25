from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from agent_system.api.routes import context_routes as routes
from agent_system.api.routes.simulation import router
from agent_system.core.auth.middleware import get_current_user

url="/api/simulation/context"
data={"question":"كم؟","excerpts":["عدد العمال 15"],"confirmed":True,"services":["Groq"]}
valid='{"answer":"15 [1]","quotes":[{"id":1,"text":"عدد العمال 15"}]}'


@pytest.fixture
def ctx(database, monkeypatch):
    monkeypatch.setenv("NAML_CONTEXT_USERS","a")
    monkeypatch.setenv("NAML_CONTEXT_ROUTES","small,large")
    monkeypatch.setenv("GROQ_API_KEY","dummy")
    app=FastAPI()
    app.include_router(router)
    user=SimpleNamespace(id="a")
    app.dependency_overrides[get_current_user]=lambda:user
    factory=Mock()
    factory.return_value.last_result={"status_code":200,"usage":{"total_tokens":50}}
    factory.return_value.complete.return_value=valid
    monkeypatch.setattr(routes,"connector",factory)
    with TestClient(app) as client:
        yield client,user,factory


def test_off_and_permissions(ctx,monkeypatch):
    client,user,factory=ctx
    assert client.get(url).json()["services"]==["Groq"]
    assert client.post(url+"/ask",json={**data,"confirmed":False}).status_code==403
    assert client.post(url+"/ask?project_id=missing",json=data).status_code==404
    user.id="b"
    assert client.post(url+"/ask",json=data).status_code==403
    user.id="a"
    monkeypatch.delenv("GROQ_API_KEY")
    assert client.get(url).json()["services"]==[]
    factory.assert_not_called()


def test_rating_changes_route_and_cannot_repeat(ctx):
    client,user,factory=ctx
    first=client.post(url+"/ask",json=data).json()
    assert first["quotes"][0]["text"]=="عدد العمال 15"
    assert factory.call_args.args[0]=="small"
    vote=dict(receipt=first["receipt"],useful=False)
    user.id="b"
    assert client.post(url+"/rate",json=vote).status_code==409
    user.id="a"
    assert client.post(url+"/rate",json=vote).status_code==200
    assert client.post(url+"/rate",json=vote).status_code==409
    assert client.post(url+"/ask",json=data).status_code==200
    assert factory.call_args.args[0]=="large"


def test_failure_and_no_automatic_retry(ctx):
    client,_,factory=ctx
    factory.return_value.last_result={"status_code":429,"retry_after":90}
    for code in [502,502,429]:
        assert client.post(url+"/ask",json=data).status_code==code
    assert factory.call_count==2


def test_wrong_citation(ctx):
    client,_,factory=ctx
    factory.return_value.complete.return_value=valid.replace("15","16")
    assert client.post(url+"/ask",json=data).status_code==502
    assert factory.call_count==1


def test_rejects_long(ctx):
    client,_,factory=ctx
    assert client.post(url+"/ask",json={**data,"excerpts":["ن"*720]*6}).status_code==413
    factory.assert_not_called()


def test_long_term_decay():
    history={"small":{"strength":.05,"time":0,"n":3}}
    assert routes.select(["small","large"],history,0)=="large"
    assert routes.select(["small","large"],history,12096000)=="small"


def test_price_and_provider_consent(ctx,monkeypatch):
    client,_,factory=ctx
    assert client.post(url+"/ask",json={**data,"services":["NVIDIA"]}).status_code==403
    factory.assert_not_called()
    monkeypatch.setenv("NAML_CONTEXT_USD_SMALL","0.01")
    monkeypatch.setenv("NAML_CONTEXT_USD_LARGE","0")
    assert client.post(url+"/ask",json=data).status_code==200
    assert factory.call_args.args[0]=="large"


def test_private_audit_and_reason(ctx):
    client,user,factory=ctx
    answer=client.post(url+"/ask",json=data).json()
    assert "audit" not in answer
    vote=dict(receipt=answer["receipt"],useful=False,issue="math")
    assert client.post(url+"/rate",json={**vote,"issue":"invalid"}).status_code==422
    assert client.post(url+"/rate",json=vote).json()=={"saved":True}
    user.role=routes.UserRole.SUPER_ADMIN
    answer=client.post(url+"/ask",json=data).json()
    assert answer["audit"]["tokens"]==50
    assert answer["audit"]["route"]=="large"
    assert set(answer["audit"]["before"])=={"small","large"}
    vote.update(receipt=answer["receipt"],issue="scope")
    response=client.post(url+"/rate",json=vote).json()
    assert response["priorities"]["large"] < answer["audit"]["after"]["large"]
    assert client.post(url+"/rate",json=vote).status_code==409
    assert client.post(url+"/ask",json=data).json()["audit"]["issues"]=={"math":1}


def test_strict_math(ctx):
    client,_,factory=ctx
    factory.return_value.complete.return_value='{"inputs":[[1,"15","عامل"],[0,"3","عامل"]],"steps":[["add",1,2]]}'
    payload={**data,"arithmetic":True,"question":"أضف 3 عمال"}
    result=client.post(url+"/ask",json=payload).json()
    assert result["answer"]==""
    assert result["calculation"][-1]["value"]=="18"
    assert factory.return_value.complete.call_args.args[0]==routes.math_program.PROMPT
    factory.return_value.complete.return_value=valid
    assert client.post(url+"/ask",json=payload).status_code==502
    assert factory.call_count==2
