import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from agent_system.api.routes import context_routes
from agent_system.core import verification
from agent_system.core.auth.manager import auth_manager
from agent_system.core.auth.models import UserRole
from agent_system.core.memory import SharedMemory
from agent_system.simulation.math_program import execute
from agent_system.simulation.scope_check import ScopeError

Q="مدة العمل 435 دقيقة. تتوقف 2 محطة فقط لمدة 120 دقيقة لكل محطة."
PARTS=["تعمل 15 محطة بالتوازي. في المحطة الواحدة تحتاج العبوة إلى 3 دقائق."]
INPUTS=[[0,"435","دقيقة"],[0,"120","دقيقة"],[1,"3","دقيقة/عبوة"],[1,"15",""],[0,"2",""]]
RIGHT=[["sub",1,2],["div",6,3],["mul",7,5],["div",1,3],["sub",4,5],["mul",9,10],["add",8,11]]
WRONG=[["sub",1,2],["div",5,3],["mul",6,4]]
URL="/api/simulation/context"


def program(steps=RIGHT,inputs=INPUTS):
    return json.dumps(dict(inputs=inputs,steps=steps))


def test_scope_and_ignored_constraint():
    with pytest.raises(ScopeError):
        execute(program(WRONG,INPUTS[:-1]),Q,PARTS)
    # Include the missing input but cancel its effect mechanically.
    with pytest.raises(ScopeError):
        execute(program([["sub",1,2],["div",6,3],["sub",5,5],["add",4,8],["mul",7,9]]),Q,PARTS)
    good=execute(program(),Q,PARTS)
    assert good["calculation"][-1]["value"]=="2095"
    assert good["verification"]["state"]=="scope_checked"
    assert execute(program(),Q.replace("435","٤٣٥"),PARTS)["verification"]["affected"]==2


def test_ambiguous_scope_and_full_outage():
    with pytest.raises(ScopeError):
        execute(program(),Q+" استراحة إضافية.",PARTS)
    all_stations=program(RIGHT,INPUTS[:-1]+[[0,"15",""]])
    assert execute(all_stations,Q.replace("2 محطة","15 محطة"),PARTS)["calculation"][-1]["value"]=="1575"
    normal=execute(program([["div",1,2],["mul",4,3]],[INPUTS[0],INPUTS[2],INPUTS[3]]),
                   "مدة العمل 435 دقيقة دون توقف.",PARTS)
    assert normal["calculation"][-1]["value"]=="2175"
    assert normal["verification"]["state"]=="arithmetic_only"


def test_own_and_admin_history(client,headers,database,monkeypatch):
    admin=auth_manager.get_user_by_username("admin")
    def account(name):
        u=auth_manager.create_user(name,"example-123456",UserRole.USER,admin.id)
        return u.id,{"Authorization":"Bearer "+auth_manager.issue_token_for_user(u.id).token}
    uid,owner=account("first")
    _,other=account("second")
    monkeypatch.setenv("NAML_CONTEXT_USERS",uid)
    monkeypatch.setenv("NAML_CONTEXT_ROUTES","small")
    monkeypatch.setenv("GROQ_API_KEY","dummy")
    model=Mock()
    model.last_result={"status_code":200}
    model.complete.side_effect=[program(WRONG,INPUTS[:-1]),program(),program()]
    monkeypatch.setattr(context_routes,"connector",lambda _:model)
    body=dict(arithmetic=True,question=Q,excerpts=PARTS,confirmed=True,services=["Groq"])
    first=client.post(URL+"/ask",json=body,headers=owner)
    assert first.status_code==422 and "1575" not in first.text
    second=client.post(URL+"/ask",json=body,headers=owner)
    assert second.status_code==200 and second.json()["verification"]["state"]=="scope_checked"
    third=client.post(URL+"/ask",json={**body,"question":Q+" التزام إضافي 55."},headers=owner)
    assert third.status_code==422
    path=URL+"/verification?owner="+uid
    assert client.get(path,headers=other).status_code==403
    assert client.get(URL+"/verification",headers=other).json()==[]
    logs=client.get(path,headers=headers).json()
    assert len(logs)==3 and logs[1]["shape"] and not logs[1]["eligible"]
    assert "shape" not in client.get(path,headers=owner).json()[1]
    assert Q not in json.dumps(logs,ensure_ascii=False)
    sid=database.start_turn(SharedMemory("test-content",uid).to_dict())["session_id"]
    assert client.get("/api/sessions/"+sid,headers=other).status_code==403
    assert client.get("/api/sessions/"+sid,headers=headers).json()["task_original"]=="test-content"


def test_model_identity_and_revision(database):
    m=SimpleNamespace(execution=dict(route="single",critique=dict(severity=7,issues=True)),
                      user_id="audit-test",status="complete")
    calls=[dict(stage="answer",model="provider/test",status="complete"),
           dict(stage="review",model="test",status="complete")]
    assert verification.review(m,calls)["critic"]=="same"
    calls[-1]["model"]="other"
    m.execution["revision_applied"]=True
    entry=verification.review(m,calls)
    assert entry["critic"]=="distinct_id" and entry["state"]=="revision_pending"
    assert not entry["eligible"]
    for _ in range(81):
        verification.record(m.user_id,"strict","scope_blocked")
    assert len(verification.history(m.user_id))==80


def test_unused_number_requires_reconciliation(client,headers,monkeypatch):
    uid=auth_manager.get_user_by_username("admin").id
    monkeypatch.setenv("NAML_CONTEXT_USERS",uid)
    monkeypatch.setenv("NAML_CONTEXT_ROUTES","small")
    monkeypatch.setenv("GROQ_API_KEY","dummy")
    model=Mock()
    model.last_result={"status_code":200}
    model.complete.return_value=program([["add",1,2]],[[0,"2","صندوق"],[1,"10","صندوق"]])
    monkeypatch.setattr(context_routes,"connector",lambda _:model)
    body=dict(arithmetic=True,question="أضف 2 واطرح 4",excerpts=["المتاح 10"],confirmed=True,services=["Groq"])
    res=client.post(URL+"/ask",json=body,headers=headers)
    assert res.status_code==422 and "calculation" not in res.json()
    assert verification.history(uid)[0]["state"]=="scope_blocked"


def test_no_critic_is_not_a_pass(database):
    memory=SimpleNamespace(status="complete",execution={"route":"direct"},user_id="self")
    assert verification.review(memory,[])["state"]=="not_reviewed"
    assert verification.review(memory,[{"stage":"review","status":"failed"}])["state"]=="review_failed"
