"""Literature review between one invited reviewer and the inviting administrator."""
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from agent_system.core.auth.manager import auth_manager
from agent_system.core.auth.middleware import get_current_user
from agent_system.core.auth.models import UserRole

router = APIRouter(prefix="/api/research")


def teams(user):
    users = auth_manager.database.get_document("users", {})
    result = []
    for rid, reviewer in users.items():
        owner = reviewer.get("review_owner")
        if not owner or user.id not in (rid, owner):
            continue
        lead = users.get(owner, {})
        if (lead.get("role") != UserRole.SUPER_ADMIN or not lead.get("is_active")
                or reviewer["role"] != UserRole.USER or not reviewer["is_active"]):
            continue
        result.append(dict(id=rid, reviewer=reviewer["username"], owner=lead["username"]))
    return result


def board_key(user, rid):
    if not any(t["id"] == rid for t in teams(user)):
        raise HTTPException(404, "مساحة المراجعة غير متاحة")
    owner = auth_manager.database.get_document("users", {})[rid].get("review_owner")
    if user.id not in (rid, owner) or not owner:
        raise HTTPException(404)
    return f"research:v1:{owner}:{rid}"


@router.get("")
def index(user=Depends(get_current_user)):
    return teams(user)


@router.get("/{rid}")
def board(rid: str, user=Depends(get_current_user)):
    return auth_manager.database.get_document(board_key(user, rid), [])


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    public_only: Literal[True]


class Question(Form):
    title: str = Field(min_length=4,max_length=180)
    context: str = Field(min_length=4,max_length=2500)
    reference: str = Field(default="",max_length=500)


class Reply(Form):
    decision: Literal["comment","revise","supported","insufficient","disputed"]
    evidence: Literal["review","observational","trial","guideline","other","none"] = "none"
    reference: str = Field(default="",max_length=500)
    text: str = Field(min_length=3,max_length=3000)
    limits: str = Field(default="",max_length=1200)
    version: int = Field(ge=0)


def stamp(user):
    return dict(author=user.username, time=datetime.now(timezone.utc).isoformat())


@router.post("/{rid}")
def create(rid: str, body: Question, user=Depends(get_current_user)):
    key = board_key(user,rid)
    def add(items):
        if len(items) >= 100:
            raise HTTPException(409,"بلغت المساحة حد 100 سؤال")
        items.insert(0,dict(id=uuid4().hex, **stamp(user), **body.model_dump(exclude={"public_only"}),
                            status="pending", events=[]))
        return items
    return auth_manager.database.mutate_document(key,add,[])[0]


@router.post("/{rid}/{qid}")
def reply(rid: str, qid: str, body: Reply, user=Depends(get_current_user)):
    key = board_key(user,rid)
    if body.decision != "comment":
        if user.id != rid:
            raise HTTPException(403,"قرار المراجعة للمراجع المكلّف فقط")
        if not body.limits or (body.decision in ("supported","disputed") and (
                not body.reference or body.evidence=="none")):
            raise HTTPException(422,"اذكر حدود الاستنتاج والمصدر ونوع الدليل عند التأييد أو الاعتراض")
    def append(items):
        item = next((i for i in items if i["id"]==qid),None)
        if item is None:
            raise HTTPException(404,"السؤال غير موجود")
        if len(item["events"]) != body.version:
            raise HTTPException(409,"تغيّرت المراجعة. حدّث الصفحة وراجع آخر رد قبل الإرسال.")
        if body.version>=60:
            raise HTTPException(409,"افتح سؤال متابعة جديدًا")
        item["events"].append(dict(**stamp(user),**body.model_dump(exclude={"version","public_only"})))
        if body.decision != "comment":
            item["status"] = body.decision
        return items
    auth_manager.database.mutate_document(key,append,[])
    return {"saved":True}
