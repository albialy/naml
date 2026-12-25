from fastapi import Query, Response
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from agent_system.core.auth.manager import auth_manager
from agent_system.core.database import get_database
from agent_system.core.storage import get_storage
from agent_system.core.auth.models import User, UserRole
from agent_system.core.auth.middleware import require_super_admin
import os
import json

router = APIRouter()

class CreateUserRequest(BaseModel):
    reviewer: bool = False
    temporary: bool = False
    username: str
    password: str
    role: str
    session_limit: int = 0

class UpdateUserRequest(BaseModel):
    reviewer: Optional[bool] = None
    is_active: Optional[bool] = None
    session_limit: Optional[int] = None
    role: Optional[str] = None

@router.get("/api/admin/users")
def get_all_users(current_user: User = Depends(require_super_admin)):
    users = auth_manager.list_users(current_user.id)
    for u in users:
        u.pop("password_hash", None)
    return users

@router.post("/api/admin/users")
def create_user(request: CreateUserRequest, current_user: User = Depends(require_super_admin)):
    try:
        role = UserRole(request.role)
    except:
        raise HTTPException(status_code=400, detail={"error": "Invalid role", "code": "INVALID_ROLE"})
        
    if request.reviewer and role != UserRole.USER:
        raise HTTPException(400, "حساب المراجع يحتاج صلاحية مستخدم عادي")
    if request.temporary or request.reviewer:
        if not 12 <= len(request.password.strip()) <= 128 or not 3 <= len(request.username.strip()) <= 60:
            raise HTTPException(400, "راجع طول كلمة المرور واسم المستخدم")
    new_user = auth_manager.create_user(request.username, request.password, role, current_user.id,
        request.session_limit, temporary=request.temporary or request.reviewer, reviewer=request.reviewer)
    if not new_user:
        raise HTTPException(status_code=400, detail={"error": "Username already exists or invalid request", "code": "USER_CREATION_FAILED"})
        
    user_dict = new_user.to_dict()
    user_dict.pop("password_hash", None)
    return user_dict

@router.put("/api/admin/users/{user_id}")
def update_user(user_id: str, request: UpdateUserRequest, current_user: User = Depends(require_super_admin)):
    updates = {k: v for k, v in request.model_dump().items() if v is not None}
    success = auth_manager.update_user(user_id, current_user.id, updates)
    if not success:
        raise HTTPException(status_code=400, detail={"error": "User not found or cannot update self role/status", "code": "USER_UPDATE_FAILED"})
    return {"success": True}

@router.delete("/api/admin/users/{user_id}")
def delete_user(user_id: str, current_user: User = Depends(require_super_admin)):
    success = auth_manager.delete_user(user_id, current_user.id)
    if not success:
        raise HTTPException(status_code=400, detail={"error": "User not found or cannot delete self", "code": "USER_DELETION_FAILED"})
    return {"success": True}

@router.get("/api/admin/sessions")
def get_all_sessions(response: Response, current_user: User = Depends(require_super_admin), limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0)):
    db = get_database()
    users = db.get_document("users", {})
    rows = db.session_summaries(limit=limit+1, offset=offset)
    response.headers["X-Has-More"] = str(len(rows)>limit).lower()
    return [row | {"username": users.get(row["user_id"], {}).get("username", "unknown")} for row in rows[:limit]]

@router.get("/api/admin/metrics")
def admin_metrics(current_user: User = Depends(require_super_admin)):
    db = get_database()
    today = datetime.now(timezone.utc).date().isoformat()
    with db.connection() as conn:
        row = db.execute(conn, "SELECT COUNT(*), COALESCE(SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END),0), COALESCE(SUM(CASE WHEN created_at>=? AND created_at<? THEN 1 ELSE 0 END),0) FROM naml_sessions", (today, today+"~")).fetchone()
        jobs = conn.execute("SELECT state,COUNT(*) FROM naml_jobs GROUP BY state").fetchall()
    return {"users": len(db.get_document("users", {})), "sessions":row[0], "failed":row[1], "today":row[2], "jobs":dict(jobs)}

@router.get("/api/admin/logs")
def get_logs(current_user: User = Depends(require_super_admin)):
    return get_database().get_document("activity_log", [])

@router.get("/api/debug/search-test")
def debug_search_test(q: str = "Egypt earthquake 2026", current_user: User = Depends(require_super_admin)):
    """Temporary diagnostic endpoint - REMOVE after debugging."""
    try:
        from agent_system.core.search_provider import get_search
        results = get_search().search(q)
        return {
            "query": q,
            "count": len(results),
            "results": [
                {"score": r["score"], "domain": r["domain"], "title": r["title"][:80]}
                for r in results
            ]
        }
    except Exception as e:
        return {"error": str(e), "type": type(e).__name__}
