"""Access a saved chat allocation or the illustrative seasonal staffing case."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from agent_system.core.auth.middleware import get_current_user
from agent_system.core.auth.models import User, UserRole
from agent_system.core.database import get_database
from agent_system.core.linear_program import execute_model
from agent_system.core.plan_comparison import allocation_threshold, compare, rate_model, saved_plan

router = APIRouter(prefix="/api/simulation/plans")

STAFFING = dict(sense="max", variables=[("مكالمات", 0, 4), ("واتساب", 2, None)],
                objective=[6, 4], constraints=[("إجمالي الساعات", [1, 1], "<=", 10)])


def optimal(model):
    _, result = execute_model(model, 10)
    if result["status"] != "optimal":
        raise HTTPException(422, "تعذّر اعتماد حل أمثل لهذا المعدّل.")
    return {"model": model, "values": result["values"]}


def load_plan(source, user):
    if source == "staffing":
        return optimal(STAFFING), None
    session = get_database().get_session(source)
    if not session or (session.get("user_id") != user.id and user.role != UserRole.SUPER_ADMIN):
        raise HTTPException(404, "التجربة غير متاحة.")
    plan = saved_plan(session)
    if not plan:
        raise HTTPException(404, "تعذّر استرجاع الخطة من هذا الرد.")
    run = session["execution"]
    comparison = run.get("lp_comparison")
    if comparison and comparison.get("decision") is None:
        # Old chat results already store the solved model and its selected variable.
        comparison = {**comparison, "decision": allocation_threshold(plan["model"], comparison["variable"])}
    return run.get("lp_baseline", plan), comparison


class RateChange(BaseModel):
    variable: str = Field(min_length=1, max_length=80)
    rate: float = Field(ge=-1e12, le=1e12, allow_inf_nan=False)


def run_comparison(plan, variable, rate):
    try:
        model = rate_model(plan, variable, rate)
    except ValueError:
        raise HTTPException(422, "راجع اسم المتغير وقيمة المعدّل.") from None
    alternative = optimal(model)
    return compare(plan, model, alternative["values"], variable)


@router.get("/{source}")
def open_study(source: str, user: User = Depends(get_current_user)):
    plan, comparison = load_plan(source, user)
    if source == "staffing":
        comparison = run_comparison(plan, "مكالمات", 3)
    return {"plan": plan, "comparison": comparison}


@router.post("/{source}")
def revalue(source: str, change: RateChange, user: User = Depends(get_current_user)):
    if source == "staffing" and change.rate < 0:
        raise HTTPException(422, "معدل تأكيدات الاهتمام يجب أن يكون صفرًا أو أكثر.")
    plan, _ = load_plan(source, user)
    return {"plan": plan, "comparison": run_comparison(plan, change.variable, change.rate)}
