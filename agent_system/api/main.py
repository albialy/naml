from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse
from agent_system.api.task_body import LimitTaskBody
from fastapi.middleware.cors import CORSMiddleware
from agent_system.api.routes import tasks, sessions, auth, admin, settings, conversations, projects
from agent_system.core.connectors.groq_connector import GroqConnector
from agent_system.core.connectors.openrouter_connector import OpenRouterConnector
import logging
from dotenv import load_dotenv
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import os

load_dotenv()
logger = logging.getLogger(__name__)

app = FastAPI(title="Naml", docs_url=None, redoc_url=None, openapi_url=None)

# CORS middleware for localhost:3000 and any origin needed
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(LimitTaskBody)


@app.exception_handler(RequestValidationError)
async def validation_failure(request: Request, exc: RequestValidationError):
    if request.url.path.rstrip("/") == "/api/task":
        # Pydantic can include the entire submitted message (and image bytes) in an error.
        errors = [{k: row[k] for k in ("loc", "msg", "type")} for row in exc.errors()]
        return JSONResponse({"detail": errors}, status_code=422)
    return await request_validation_exception_handler(request, exc)


from agent_system.api.routes import browser, plan_comparisons, simulation
app.include_router(browser.router)
app.include_router(simulation.router)
app.include_router(plan_comparisons.router)
app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(settings.router)
app.include_router(tasks.router)
app.include_router(sessions.router)
app.include_router(conversations.router)
app.include_router(projects.router)

@app.on_event("startup")
async def startup_event():
    # The shipped launcher runs one API process. Unfinished work from its
    # previous lifetime is kept as an interrupted turn, never silently lost.
    if os.getenv("NAML_RECOVER_INTERRUPTED", "true").lower() == "true":
        from agent_system.core.storage import get_storage
        for session in get_storage().list_sessions():
            if session.get("status") in ("pending", "running", "synthesizing"):
                session["status"] = "failed"
                session["final_synthesis"] = "توقف هذا التحليل عند إعادة تشغيل الخادم. يمكنك إرسال رسالة جديدة لمتابعة المحادثة."
                get_storage().save_session(session)
        from agent_system.core.projects import recover_interrupted_proposals
        recover_interrupted_proposals()
    logger.info("Validating API connections... / التحقق من اتصالات واجهة برمجة التطبيقات...")
    groq = GroqConnector()
    if groq.validate_connection():
        logger.info("Groq connection successful / تم الاتصال بـ Groq بنجاح")
    else:
        logger.warning("Groq connection failed / فشل الاتصال بـ Groq")
        
    openrouter = OpenRouterConnector()
    if openrouter.validate_connection():
        logger.info("OpenRouter connection successful / تم الاتصال بـ OpenRouter بنجاح")
    else:
        logger.warning("OpenRouter connection failed / فشل الاتصال بـ OpenRouter")

@app.get("/health")
async def health_check():
    return {"status": "healthy", "message": "System is running / النظام يعمل"}

# Serve React build (must be AFTER all API routes)
DIST_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "dist")
if os.path.exists(DIST_DIR):
    app.mount("/assets", StaticFiles(directory=os.path.join(DIST_DIR, "assets")), name="assets")
    
    @app.get("/{full_path:path}")
    async def serve_react(full_path: str):
        # API routes already handled above; serve index.html for everything else
        index_path = os.path.join(DIST_DIR, "index.html")
        return FileResponse(index_path)
