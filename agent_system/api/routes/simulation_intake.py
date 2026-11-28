"""Authenticated drafting and document preview; only the run endpoint schedules work."""
import io
import time
import uuid
from pathlib import PurePath
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import Field
from starlette.concurrency import run_in_threadpool

from agent_system.core import browser_client
from agent_system.core.auth.middleware import get_current_user
from agent_system.core.auth.models import User
from agent_system.core.database import get_database
from agent_system.core.search_provider import get_search
from agent_system.simulation import documents, mapping, planner
from agent_system.simulation.models import Strict, example
from agent_system.simulation.schema import template

router = APIRouter()
DOC_TTL = 4 * 3600


def spend(uid, action, limit):
    key = f"simulation:intake-budget:{action}:{uid}"
    window = int(time.time() // 3600)

    def increment(value):
        count = value["count"] if value and value["window"] == window else 0
        if count >= limit:
            raise HTTPException(429, "بلغت حد الطلبات المتاحة لهذه الساعة. المحاكاة المحفوظة تظل متاحة.")
        return {"window": window, "count": count + 1}
    get_database().mutate_document(key, increment)


def cached(uid, pid, ident):
    if not ident:
        return None
    entries = get_database().get_document("simulation:imports:" + uid, [])
    for d in entries:
        if d["id"] == ident and d["project_id"] == pid and d["until"] > time.time():
            return d
    raise HTTPException(404, "انتهت صلاحية معاينة الملف أو أنه ليس في مساحة العمل هذه. أعد إرفاقه.")


def present(d):
    fields = {k: d[k] for k in ("id", "name", "sheets", "warnings")}
    maps = {str(i): mapping.guess(s) for i, s in enumerate(d["sheets"])}
    return {**fields, "mappings": maps, "choices": mapping.candidates(d, maps),
            "fields": {k: v[0] for k, v in mapping.ALIASES.items()}}


@router.post("/imports")
async def upload(request: Request, filename: str = Query(min_length=1, max_length=180),
                 project_id: str | None = Query(default=None, max_length=100), user: User = Depends(get_current_user)):
    planner.project_for(user.id, project_id)
    name = PurePath(filename.replace("\\", "/")).name
    extension = name.rsplit(".", 1)[-1].lower()
    if extension not in ("xlsx", "pdf"):
        raise HTTPException(415, "اختر ملف Excel بصيغة xlsx أو ملف PDF.")
    spend(user.id, "import", 35)
    buf = bytearray()
    async for chunk in request.stream():
        if len(buf) + len(chunk) > documents.MAX_BYTES:
            raise HTTPException(413, "الحد الأقصى للملف ٤ ميغابايت.")
        buf.extend(chunk)
    try:
        info = await run_in_threadpool(documents.extract, bytes(buf), extension)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    d = {**info, "name": name, "project_id": project_id, "id": uuid.uuid4().hex, "until": time.time() + DOC_TTL}
    # One bounded slot per account. Eviction of a preview never changes a saved scenario.
    get_database().mutate_document("simulation:imports:" + user.id,
                                   lambda old: [item for item in old if item["until"] > time.time()][-2:] + [d], [])
    return present(d)


@router.post("/draft")
def draft(body: planner.DraftRequest, user: User = Depends(get_current_user)):
    spend(user.id, "draft", 100)
    try:
        return planner.draft(body, user.id, cached(user.id, body.project_id, body.import_id))
    except ValueError as exc:
        raise HTTPException(422, planner.friendly(exc)) from None


@router.get("/examples/model/{kind}")
def model(kind: Literal["production", "workflow", "queue", "schedule", "cohort"], user: User = Depends(get_current_user)):
    return template(kind) if kind in ("production", "workflow") else example(kind)


@router.get("/examples/workbook")
def workbook(user: User = Depends(get_current_user)):
    from openpyxl import Workbook
    wb = Workbook()
    arrivals = wb.active
    arrivals.title = "الزيارات"
    arrivals.append(["دقيقة الوصول", "مدة الخدمة"])
    for minute in range(0, 120, 5):
        arrivals.append([minute, 8])
    periods = wb.create_sheet("فترات العمل")
    for row in [["الوردية", "بداية", "نهاية", "السعة", "المطلوب"], ["الصباح", 0, 60, 1, 1], ["الظهر", 60, 120, 1, 2]]:
        periods.append(row)
    staff = wb.create_sheet("الموظفون")
    for row in [["الموظف", "تكلفة الوردية", "أقصى ورديات", "الورديات المتاحة"],
                ["أ", 80, 2, "الصباح، الظهر"], ["ب", 65, 1, "الظهر"]]:
        staff.append(row)
    settings = wb.create_sheet("الإعدادات")
    settings.append(["المتغير", "القيمة"])
    settings.append(["العملة", "ر.س"])
    for sheet in wb:
        sheet.sheet_view.rightToLeft = True
        sheet.freeze_panes = "A2"
        for col in sheet.columns:
            sheet.column_dimensions[col[0].column_letter].width = 21
    out = io.BytesIO()
    wb.save(out)
    wb.close()
    return Response(out.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="naml-service-center.xlsx"'})


class PublicSearch(Strict):
    query: str = Field(min_length=3, max_length=240)


class SourcePage(Strict):
    url: str = Field(min_length=10, max_length=1200, pattern=r"^https?://[^\s]+$")


@router.post("/sources/search")
def search(body: PublicSearch, user: User = Depends(get_current_user)):
    spend(user.id, "search", 30)
    try:
        matches = get_search().search(body.query, max_results=5)
    except Exception:
        raise HTTPException(503, "تعذر البحث الآن. يمكنك إرفاق مصدر أو إدخال رابطه.") from None
    return [{"title": str(item.get("title") or "")[:220], "url": item["url"], "snippet": str(item.get("snippet") or "")[:350]}
            for item in matches if str(item.get("url") or "").startswith(("https://", "http://")) and len(item["url"]) <= 1200]


@router.post("/sources/read")
def read_page(body: SourcePage, user: User = Depends(get_current_user)):
    spend(user.id, "source-read", 35)
    try:
        # The application's isolated browser performs public-URL validation, including redirects.
        page = browser_client.capture(url=body.url, screenshot=False)
        excerpt = (page.get("text") or "").strip()[:10000]
        url = str(page.get("url") or body.url)
        if not excerpt or urlsplit(url).scheme not in ("http", "https") or len(url) > 1200:
            raise ValueError()
    except (ValueError, KeyError):
        raise HTTPException(422, "تعذرت قراءة نص المصدر. افتحه للتحقق أو أرفق نسخة PDF.") from None
    return {"title": str(page.get("title") or urlsplit(url).hostname)[:220], "url": url, "text": excerpt}
