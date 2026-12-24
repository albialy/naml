from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from agent_system.core.auth.middleware import get_current_user
from agent_system.simulation import planner, reader
from .simulation_intake import spend

router = APIRouter(prefix="/reading")


def scope(project_id: str | None = None, user=Depends(get_current_user)):
    planner.project_for(user.id, project_id)
    return user.id, project_id


@router.get("")
def listing(identity=Depends(scope)):
    return {"enabled": reader.enabled(identity[0]), "jobs": reader.listing(*identity)}


@router.post("")
async def upload(request: Request, identity=Depends(scope)):
    if not reader.enabled(identity[0]):
        raise HTTPException(403, "القراءة غير متاحة.")
    await run_in_threadpool(spend, identity[0], "reading", 20)
    data = bytearray()
    async for part in request.stream():
        if len(data) + len(part) > reader.MAX_BODY:
            raise HTTPException(413, "تجاوز حجم الطلب ٢٤ ميبيبايت.")
        data.extend(part)
    return await run_in_threadpool(reader.stage, *identity, data)


@router.post("/{jid}/confirm")
def confirm(jid: str, identity=Depends(scope)):
    return reader.action(*identity, jid, True)


@router.delete("/{jid}")
def remove(jid: str, identity=Depends(scope)):
    return reader.action(*identity, jid, False)
