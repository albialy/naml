import os
from agent_system.core.rate_limit import allow
from fastapi import Request, HTTPException, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from agent_system.core.auth.manager import auth_manager
from agent_system.core.auth.models import User, UserRole

security = HTTPBearer()

def get_current_user(request: Request, credentials: HTTPAuthorizationCredentials = Security(security)) -> User:
    token = credentials.credentials
    user = auth_manager.validate_token(token)
    if not user:
        raise HTTPException(
            status_code=401,
            detail={"error": "Invalid or expired token", "code": "UNAUTHORIZED"}
        )
    allow(user.id, "api", int(os.getenv("NAML_API_RATE_PER_MINUTE", "240")))
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        allow(user.id, "write", int(os.getenv("NAML_WRITE_RATE_PER_MINUTE", "30")))
    return user

async def require_super_admin(current_user: User = Security(get_current_user)) -> User:
    if current_user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(
            status_code=403,
            detail={"error": "Requires SUPER_ADMIN role", "code": "FORBIDDEN"}
        )
    return current_user

async def require_operator_or_above(current_user: User = Security(get_current_user)) -> User:
    if current_user.role not in [UserRole.SUPER_ADMIN, UserRole.OPERATOR]:
        raise HTTPException(
            status_code=403,
            detail={"error": "Requires OPERATOR or higher role", "code": "FORBIDDEN"}
        )
    return current_user
