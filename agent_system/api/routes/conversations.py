import base64
import re
from fastapi import APIRouter, Depends, HTTPException, Response, Query
from agent_system.core.vision import image_key
from pydantic import BaseModel, Field
from agent_system.core.auth.middleware import get_current_user
from agent_system.core.auth.models import User, UserRole
from agent_system.core.database import get_database, ConversationBusy

from agent_system.api.presentation import conversation as present_conversation

router = APIRouter(prefix="/api/conversations")


@router.get("")
def list_conversations(response: Response, current_user: User = Depends(get_current_user),
                       limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0),
                       search: str = Query("", max_length=200)):
    rows = get_database().list_conversations(current_user.id, limit=limit + 1, offset=offset, search=search.strip())
    response.headers["X-Has-More"] = str(len(rows) > limit).lower()
    response.headers["Cache-Control"] = "private, no-store"
    return rows[:limit]


@router.get("/{conversation_id}")
def get_conversation(conversation_id: str, current_user: User = Depends(get_current_user)):
    conversation = get_database().get_conversation(conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="المحادثة غير موجودة")
    if conversation["user_id"] != current_user.id and current_user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="لا يمكنك الوصول لهذه المحادثة")
    return present_conversation(conversation, current_user)


@router.get("/{conversation_id}/images/{digest}")
def get_image(conversation_id: str, digest: str, user: User = Depends(get_current_user)):
    db = get_database()
    conversation = db.get_conversation(conversation_id)
    if not conversation or (conversation["user_id"] != user.id and user.role != UserRole.SUPER_ADMIN):
        raise HTTPException(404, "الصورة غير موجودة")
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise HTTPException(404, "الصورة غير موجودة")
    url = db.get_document(image_key(conversation_id, digest))
    if not url:
        raise HTTPException(404, "الصورة غير موجودة")
    header, encoded = url.split(",", 1)
    return Response(base64.b64decode(encoded), media_type=header[5:-7],
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


class StopRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    branch_id: str = Field(min_length=1, max_length=100)
    revision: int = Field(ge=0)


class BranchRequest(BaseModel):
    branch_id: str = Field(min_length=1, max_length=100)
    revision: int = Field(ge=0)


def change(action):
    try:
        return action()
    except KeyError:
        raise HTTPException(404, "المحادثة أو المسار غير موجود")
    except PermissionError:
        raise HTTPException(403, "لا يمكنك تعديل محادثة مستخدم آخر")
    except ConversationBusy as exc:
        raise HTTPException(409, str(exc))


@router.post("/{conversation_id}/stop")
def stop(conversation_id: str, body: StopRequest, user: User = Depends(get_current_user)):
    return present_conversation(change(lambda: get_database().cancel_turn(conversation_id, user.id, body.session_id, body.revision, body.branch_id)), user)


@router.post("/{conversation_id}/branch")
def branch(conversation_id: str, body: BranchRequest, user: User = Depends(get_current_user)):
    return present_conversation(change(lambda: get_database().switch_branch(conversation_id, user.id, body.branch_id, body.revision)), user)
