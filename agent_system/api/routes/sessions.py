from agent_system.core.database import get_database
from fastapi import Query, Response
from fastapi import APIRouter, HTTPException, Depends
from agent_system.core.auth.models import User, UserRole
from agent_system.core.auth.middleware import get_current_user
from agent_system.core.storage import get_storage

from agent_system.api.presentation import session as present_session

router = APIRouter()

@router.get("/api/sessions")
def list_sessions(response: Response, current_user: User = Depends(get_current_user), limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0)):
    rows = get_database().session_summaries(None if current_user.role == UserRole.SUPER_ADMIN else current_user.id, limit+1, offset)
    response.headers["X-Has-More"] = str(len(rows)>limit).lower()
    return [{k:v for k,v in row.items() if k not in ("user_id", "conversation_id")} for row in rows[:limit]]

@router.get("/api/sessions/{session_id}")
def get_session(session_id: str, current_user: User = Depends(get_current_user)):
    data = get_storage().get_session(session_id)
    if data is None:
        raise HTTPException(status_code=404, detail={"error": "Session not found", "code": "NOT_FOUND"})
    if current_user.role != UserRole.SUPER_ADMIN and data.get("user_id") != current_user.id:
        raise HTTPException(status_code=403, detail={"error": "Access denied", "code": "FORBIDDEN"})
    return present_session(data, current_user)
