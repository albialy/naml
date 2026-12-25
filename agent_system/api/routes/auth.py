from fastapi import Request
from agent_system.core.rate_limit import allow
from fastapi import APIRouter, Depends, HTTPException, Security
from pydantic import BaseModel
from agent_system.core.auth.manager import auth_manager
from agent_system.core.auth.models import User, UserRole
from agent_system.core.auth.middleware import get_current_user
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

router = APIRouter()
security = HTTPBearer()

from agent_system.api.routes.github_auth import router as github_router
router.include_router(github_router)
from agent_system.api.routes.research import router as research_router
router.include_router(research_router)

class LoginRequest(BaseModel):
    replacement: str | None = None
    username: str
    password: str

class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str

@router.post("/api/auth/login")
def login(request: LoginRequest, http_request: Request):
    allow(http_request.client.host if http_request.client else "unknown", "login", 10)
    username = request.username.strip()
    existing = auth_manager.get_user_by_username(username)
    record = auth_manager.database.get_document("users", {}).get(existing.id, {}) if existing else {}
    password = request.password
    if record.get("pending_password") and existing.is_active and auth_manager.matches(existing.password_hash, password):
        if request.replacement is None:
            return {"change_required": True}
        if not 12 <= len(request.replacement.strip()) <= 128 or request.replacement == password:
            raise HTTPException(400, "اختر كلمة مرور مختلفة من 12 إلى 128 حرفًا")
        if not auth_manager.change_password(existing.id, password, request.replacement):
            raise HTTPException(409, "أعد تسجيل الدخول")
        password = request.replacement
    token = auth_manager.login(username, password)
    if not token:
        raise HTTPException(status_code=401, detail={"error": "Invalid credentials or inactive user", "code": "INVALID_CREDENTIALS"})
    
    user = auth_manager.get_user(token.user_id)
    return {
        "access_token": token.token,
        "reviewer": bool(record.get("review_owner")),
        "user": {
            "id": user.id,
            "username": user.username,
            "role": user.role.value if hasattr(user.role, 'value') else user.role
        }
    }

@router.post("/api/auth/logout")
def logout(credentials: HTTPAuthorizationCredentials = Security(security)):
    success = auth_manager.logout(credentials.credentials)
    if not success:
        raise HTTPException(status_code=401, detail={"error": "Invalid token", "code": "INVALID_TOKEN"})
    return {"success": True}

@router.get("/api/auth/me")
def get_me(current_user: User = Depends(get_current_user)):
    user_dict = current_user.to_dict()
    user_dict.pop("password_hash", None)
    if current_user.role != UserRole.SUPER_ADMIN:
        user_dict.pop("allowed_models", None)
    return user_dict

@router.post("/api/auth/change-password")
def change_password(request: ChangePasswordRequest, current_user: User = Depends(get_current_user)):
    if not 12 <= len(request.new_password.strip()) <= 128:
        raise HTTPException(400, "اختر كلمة مرور من 12 إلى 128 حرفًا")
    success = auth_manager.change_password(current_user.id, request.old_password, request.new_password)
    if not success:
        raise HTTPException(status_code=400, detail={"error": "Invalid old password", "code": "INVALID_PASSWORD"})
    return {"success": True}

