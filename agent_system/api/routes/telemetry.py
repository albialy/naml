import logging
import json
from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, ConfigDict
from agent_system.core.auth.middleware import get_current_user

router = APIRouter(prefix="/api/telemetry")
log = logging.getLogger("naml.rum")
if not log.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(handler)
log.setLevel(logging.INFO)
log.propagate = False

class Vital(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Literal["CLS", "INP", "LCP", "TTFB"]
    value: float = Field(ge=0, le=3600000, allow_inf_nan=False)
    route: Literal["home", "conversation", "history", "projects", "simulation", "browser", "settings", "admin", "other"]

@router.post("/vitals", status_code=204)
def vital(body: Vital, user=Depends(get_current_user)):
    log.info(json.dumps({"event":"web_vital", "name":body.name, "route":body.route, "value":round(body.value, 3)}))
