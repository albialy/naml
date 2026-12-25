from fastapi import FastAPI
from fastapi.testclient import TestClient
from agent_system.api.routes import admin,auth
from agent_system.core.auth.manager import auth_manager,AuthManager

def test_review_board(database,monkeypatch):
    monkeypatch.setattr(auth_manager,"database",database)
    AuthManager()
    app=FastAPI()
    app.include_router(auth.router)
    app.include_router(admin.router)
    client=TestClient(app)
    def headers(token):
        return {"Authorization":"Bearer "+token}
    owner=auth_manager.get_user_by_username("admin")
    lead=headers(auth_manager.issue_token_for_user(owner.id).token)
    url="/api/admin/users"
    data=dict(username="test-reviewer",password="temporary-example",role="user",reviewer=True)
    result=client.post(url,json=data,headers=lead)
    assert result.status_code==200 and "password_hash" not in result.json()
    rid=result.json()["id"]
    assert not auth_manager.issue_token_for_user(rid)
    assert client.post(url,json=data,headers=lead).status_code==400
    login="/api/auth/login"
    creds=dict(username=data["username"],password=data["password"])
    assert client.post(login,json=creds).json()=={"change_required":True}
    assert client.post(login,json={**creds,"replacement":"short"}).status_code==400
    doc=headers(client.post(login,json={**creds,"replacement":"new-private-password"}).json()["access_token"])
    assert client.post(login,json=creds).status_code==401
    assert client.get(url,headers=doc).status_code==403
    assert client.post(url,json=data,headers=doc).status_code==403
    second=client.post(url,json={**data,"username":"second"},headers=lead).json()["id"]
    root="/api/research"
    assert len(client.get(root,headers=doc).json())==1
    assert client.get(root+"/"+second,headers=doc).status_code==404
    path=root+"/"+rid
    assert client.get(path).status_code in [401,403]
    question=dict(title="Question",context="Public sources only")
    assert client.post(path,json=question,headers=lead).status_code==422
    record=client.post(path,json={**question,"public_only":True},headers=lead).json()
    assert client.get(path,headers=doc).json()==[record]
    target=path+"/"+record["id"]
    reply=dict(decision="supported",text="Review",limits="sample",version=0,public_only=True)
    assert client.post(target,json=reply,headers=lead).status_code==403
    assert client.post(target,json=reply,headers=doc).status_code==422
    reply.update(evidence="review",reference="public paper")
    assert client.post(target,json=reply,headers=doc).status_code==200
    assert client.post(target,json=reply,headers=doc).status_code==409
    assert client.post(target,json={**reply,"version":1,"decision":"comment"},headers=lead).status_code==200
    assert client.get(path,headers=lead).json()[0]["status"]=="supported"
    assert client.put(url+"/"+rid,headers=lead,json={"reviewer":False}).status_code==200
    assert client.get(path,headers=doc).status_code==404
    assert client.get("/api/auth/me",headers=doc).json()["role"]=="user"
    assert client.put(url+"/"+rid,headers=lead,json={"reviewer":True}).status_code==200
    assert client.get(path,headers=doc).json()[0]["status"]=="supported"
    for active in [False,True]:
        assert client.put(url+"/"+rid,headers=lead,json=dict(is_active=active)).status_code==200
        assert client.get(path,headers=doc).status_code==401


def test_normal_then_grant(database,monkeypatch):
    from agent_system.core.auth.github_oauth import check_password
    monkeypatch.setattr(auth_manager,"database",database)
    AuthManager()
    app=FastAPI()
    app.include_router(auth.router)
    app.include_router(admin.router)
    client=TestClient(app)
    owner=auth_manager.get_user_by_username("admin")
    def headers(token):
        return {"Authorization":"Bearer "+token}
    lead=headers(auth_manager.issue_token_for_user(owner.id).token)
    creds={"username":"account66","password":"temporary-password"}
    url="/api/admin/users"
    rid=client.post(url,json={**creds,"role":"user","temporary":True},headers=lead).json()["id"]
    token=client.post("/api/auth/login",json={**creds,"replacement":"replacement-pass"}).json()["access_token"]
    authz=headers(token)
    assert client.get("/api/research",headers=authz).json()==[]
    assert client.get("/api/research/"+rid,headers=authz).status_code==404
    assert client.put(url+"/"+rid,json={"reviewer":True},headers=lead).status_code==200
    assert client.get("/api/research",headers=authz).json()[0]["id"]==rid
    assert client.post("/api/auth/change-password",headers=authz,json={
        "old_password":"replacement-pass","new_password":"another-pass-example"}).status_code==200
    assert client.get("/api/auth/me",headers=authz).status_code==401
    assert check_password(auth_manager.get_user(rid),"another-pass-example")
