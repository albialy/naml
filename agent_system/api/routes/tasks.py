import hashlib
import json
from agent_system.core import task_queue
from fastapi import APIRouter, BackgroundTasks, HTTPException, Depends, Header
from pydantic import BaseModel, Field, model_validator
from typing import Optional, Literal
import datetime
from agent_system.core.memory import SharedMemory
from agent_system.core.director import Director
from agent_system.core.auth.models import User, UserRole
from agent_system.core.auth.middleware import get_current_user, require_super_admin
from agent_system.core.auth.manager import auth_manager
from agent_system.core.storage import get_storage
from agent_system.core.database import get_database, ConversationBusy, SessionQuota

from agent_system.api.presentation import session as present_session
from agent_system.core.vision import validate_images, VISION_FAILURE

router = APIRouter()
director = Director()

class Reference(BaseModel):
    message_id: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1, max_length=6000)

class TaskRequest(BaseModel):
    client_timezone: Optional[str] = Field(default=None, max_length=80)
    utc_offset_minutes: Optional[int] = Field(default=None, ge=-720, le=840, strict=True)
    task: str = Field(min_length=1, max_length=20000)
    conversation_id: Optional[str] = None
    project_id: Optional[str] = None
    response_detail: Literal["auto", "brief", "detailed"] = "auto"
    action: Literal["send", "edit", "retry"] = "send"
    message_id: Optional[str] = Field(default=None, max_length=100)
    branch_id: Optional[str] = Field(default=None, max_length=100)
    expected_revision: Optional[int] = Field(default=None, ge=0)
    interrupt_session_id: Optional[str] = Field(default=None, max_length=100)
    reference: Optional[Reference] = None
    images: list[str] = Field(default_factory=list)
    image_source: Optional[str] = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def check_action(self):
        if self.action != "send" and (not self.conversation_id or not self.message_id or self.expected_revision is None or not self.branch_id):
            raise ValueError("تعديل الرسائل يحتاج المحادثة والرسالة والمسار ونسخة المحادثة")
        if self.interrupt_session_id and (self.action != "send" or not self.conversation_id or self.expected_revision is None or not self.branch_id):
            raise ValueError("الإيقاف وإعادة التوجيه يحتاج المحادثة والمسار ونسخة المحادثة")
        return self

def run_task_background(task: str, memory: SharedMemory):
    try:
        saved = get_database().get_session(memory.session_id)
        if saved and saved.get("status") == "cancelled":
            return
        runner = Director(settings_override=memory.run_settings) if memory.run_settings else director
        runner.run(task, memory)
    except Exception as e:
        memory.status = "failed"
        memory.final_synthesis = VISION_FAILURE if memory.image_ids else "تعذر إكمال الطلب. يمكنك إعادة المحاولة."
        memory.save_to_file()

    saved = get_database().get_session(memory.session_id)
    if saved and saved.get("status") == "cancelled":
        return
    if (memory.status == "complete" and memory.project_id
            and memory.execution.get("route") not in ("direct", "clarify")
            and memory.execution.get("project_relevant") is True):
        from agent_system.core.projects import request_proposal
        try:
            runtime = getattr(memory, "_runtime", None)
            if runtime:
                runtime.check()
            request_proposal(memory.project_id, memory.user_id, automatic=True, runtime=runtime)
        except Exception:
            pass  # A board proposal must never turn a saved successful reply into a failure.
        finally:
            if getattr(memory, "_runtime", None):
                memory.execution.update(memory._runtime.summary())
                memory.save_to_file()

def _check_user_access(session_data: dict, current_user: User):
    if current_user.role == UserRole.SUPER_ADMIN:
        return
    if session_data.get("user_id") != current_user.id:
        raise HTTPException(status_code=403, detail={"error": "Access denied", "code": "FORBIDDEN"})

def _check_session_limit(current_user: User):
    if current_user.role == UserRole.SUPER_ADMIN or current_user.session_limit == 0:
        return
    today = datetime.datetime.now().date().isoformat()
    count = get_database().count_user_sessions(current_user.id, today)
    if count >= current_user.session_limit:
        raise HTTPException(status_code=429, detail={"error": "Session limit exceeded for today", "code": "SESSION_LIMIT_EXCEEDED"})

@router.post("/api/task")
def create_task(request: TaskRequest, background_tasks: BackgroundTasks, current_user: User = Depends(get_current_user), idempotency_key: str | None = Header(default=None, min_length=8, max_length=128)):
    if not request.task.strip():
        raise HTTPException(status_code=400, detail={"error": "Task cannot be empty", "code": "INVALID_REQUEST"})


    memory = SharedMemory(task_original=request.task, user_id=current_user.id)
    memory.response_detail = request.response_detail
    memory.execution.update(timezone=request.client_timezone, offset=request.utc_offset_minutes)
    from agent_system.core.projects import model_settings, get_project
    project_id = request.project_id
    if request.conversation_id:
        existing = get_database().get_conversation(request.conversation_id)
        if existing and existing.get("user_id") == current_user.id:
            project_id = existing.get("project_id") or project_id
    try:
        project = get_project(project_id, current_user.id) if project_id else None
    except KeyError:
        raise HTTPException(404, "المشروع غير موجود")
    memory.run_settings = model_settings(current_user.id, project)
    fingerprint = hashlib.sha256(json.dumps(request.model_dump(), sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    try:
        images = validate_images(request.images)
        saved = get_database().start_turn(memory.to_dict(), request.conversation_id, request.project_id,
            action=request.action, message_id=request.message_id, expected_revision=request.expected_revision,
            branch_id=request.branch_id, interrupt_session_id=request.interrupt_session_id,
            images=images, image_source=request.image_source,
            request_key=idempotency_key, fingerprint=fingerprint, queue=task_queue.enabled(),
            session_limit=current_user.session_limit if current_user.role != UserRole.SUPER_ADMIN else 0,
            quota_day=datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
            reference=request.reference.model_dump() if request.reference else None)
    except KeyError:
        raise HTTPException(status_code=404, detail="المحادثة غير موجودة")
    except PermissionError:
        raise HTTPException(status_code=403, detail="لا يمكنك متابعة محادثة مستخدم آخر")
    except task_queue.QueueFull as exc:
        raise HTTPException(503, detail=str(exc), headers={"Retry-After": "30"})
    except SessionQuota as exc:
        raise HTTPException(429, detail=str(exc))
    except ConversationBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if saved.get("_replayed"):
        return {"session_id": saved["session_id"], "conversation_id": saved["conversation_id"], "status": "started"}
    memory.conversation_id = saved["conversation_id"]
    memory.chat_history = saved["chat_history"]
    memory.task_original = saved["task_original"]
    memory.branch_id = saved["branch_id"]
    memory.reference = saved.get("reference")
    memory.image_ids = saved.get("image_ids", [])
    memory.project_id = saved.get("project_id")
    memory.project_context = saved.get("project_context", "")

    auth_manager._log_activity("SUBMIT_TASK", current_user.id, memory.session_id)

    if not task_queue.enabled():
        background_tasks.add_task(run_task_background, memory.task_original, memory)

    return {"session_id": memory.session_id, "conversation_id": memory.conversation_id, "status": "started"}

@router.get("/api/task/{session_id}/status")
def get_task_status(session_id: str, current_user: User = Depends(get_current_user)):
    data = get_storage().get_session(session_id)
    if data is None:
        raise HTTPException(status_code=404, detail={"error": "Session not found", "code": "NOT_FOUND"})
    _check_user_access(data, current_user)
    return present_session(data, current_user)

@router.get("/api/task/{session_id}/result")
def get_task_result(session_id: str, current_user: User = Depends(get_current_user)):
    data = get_storage().get_session(session_id)
    if data is None:
        raise HTTPException(status_code=404, detail={"error": "Session not found", "code": "NOT_FOUND"})
    _check_user_access(data, current_user)

    if data.get("status") not in ("complete", "failed", "cancelled"):
        raise HTTPException(status_code=400, detail={"error": "Task not complete yet", "code": "NOT_COMPLETE"})

    return present_session(data, current_user)

@router.delete("/api/task/{session_id}")
def delete_task(session_id: str, current_user: User = Depends(require_super_admin)):
    try:
        deleted = get_storage().delete_session(session_id)
    except ConversationBusy:
        raise HTTPException(status_code=409, detail="لا يمكن حذف تحليل جارٍ")
    if deleted:
        auth_manager._log_activity("DELETE_TASK", current_user.id, session_id)
        return {"status": "deleted"}
    raise HTTPException(status_code=404, detail={"error": "Session not found", "code": "NOT_FOUND"})
