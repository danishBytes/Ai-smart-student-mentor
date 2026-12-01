import logging
import os
from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.auth import router as auth_router
from app.api.v1.users import router as users_router
from app.api.v1.admin import router as admin_router
from app.api.v1.super_admin import router as super_admin_router
from app.api.v1.intelligence import router as intelligence_router
from app.api.v1.learning_resources import router as learning_resources_router
from app.api.v1.mentor import router as mentor_router
from app.api.v1.learning_progress import router as learning_progress_router
from app.core.mentor_limits import BodyLimit
from app.core.database import get_db
from app.api.v1.organization import router as organization_router
from app.api.v1.portfolio import router as portfolio_router
from app.api.v1.privacy import router as privacy_router
from app.api.v1.support import router as support_router
from app.api.v1.campus import router as campus_router
from app.core.security_headers import SecurityHeaders
from app.api.v1.staff_accounts import router as staff_accounts_router
from app.api.v1.learner import router as learner_router
from app.api.v1.skill_practice import router as skill_practice_router
from app.api.v1.staff_assistant import router as staff_assistant_router

logger = logging.getLogger("trialshopy")

def _api_docs_enabled() -> bool:
    """Interactive docs and the OpenAPI schema list every admin/campus/privacy route, so production hides them
    unless ENABLE_API_DOCS=true is set explicitly. Development keeps them on."""
    if (os.getenv('APP_ENV') or '').strip().lower() in ('production', 'prod'):
        return (os.getenv('ENABLE_API_DOCS') or '').strip().lower() == 'true'
    return True


_docs = _api_docs_enabled()
app = FastAPI(
    title="Trialshopy AI Smart Student Mentor",
    description="AI-powered academic and career mentoring platform",
    version="1.0.0",
    docs_url="/docs" if _docs else None,
    redoc_url="/redoc" if _docs else None,
    openapi_url="/openapi.json" if _docs else None,
)
app.add_middleware(BodyLimit)
app.add_middleware(SecurityHeaders)

# --------------------------------------------------
# CORS CONFIGURATION
# --------------------------------------------------

# Read origins from environment variable
# Defaults to localhost for development
frontend_origins = os.getenv(
    "FRONTEND_ORIGINS",
    "http://localhost:3000"
).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in frontend_origins
        if origin.strip()
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------
# ROUTERS
# --------------------------------------------------

app.include_router(auth_router, prefix="/api/v1")
app.include_router(users_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(super_admin_router, prefix="/api/v1")
app.include_router(intelligence_router, prefix="/api/v1")
app.include_router(learning_resources_router, prefix="/api/v1")
app.include_router(mentor_router, prefix="/api/v1")
app.include_router(learning_progress_router, prefix="/api/v1")
app.include_router(support_router, prefix="/api/v1")
app.include_router(campus_router, prefix="/api/v1")
app.include_router(organization_router, prefix="/api/v1")
app.include_router(portfolio_router, prefix="/api/v1")
app.include_router(privacy_router, prefix="/api/v1")
app.include_router(staff_accounts_router, prefix="/api/v1")
app.include_router(learner_router, prefix="/api/v1")
app.include_router(skill_practice_router, prefix="/api/v1")
app.include_router(staff_assistant_router, prefix="/api/v1")


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.get("/")
async def root():
    return {
        "message": "Welcome to Trialshopy AI Smart Student Mentor",
        "status": "running"
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "application": "Trialshopy AI Mentor"
    }


# --------------------------------------------------
# HEAD SUPPORT FOR MONITORING TOOLS
# --------------------------------------------------

@app.head("/health")
async def health_check_head():
    return None


# --------------------------------------------------
# READINESS (operational status for monitors and the admin dashboard)
# --------------------------------------------------

def _alembic_head():
    """The newest migration revision shipped with this code, read from alembic/versions so the
    expectation can never drift from the migrations (a hard-coded value went stale before)."""
    from pathlib import Path
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    return ScriptDirectory.from_config(config).get_current_head()


EXPECTED_SCHEMA_REVISION = _alembic_head()

SCHEMA_OUTDATED_DETAIL = ("The server's database is not up to date with this version of Trialshopy. "
                          "An administrator must apply the pending database migrations (alembic upgrade head).")


@app.exception_handler(ProgrammingError)
async def schema_error_handler(request, exc):
    """A missing table/column means the database is behind the code. Handled here (inside CORS) so the browser
    receives a readable 503 instead of an opaque network failure; other SQL errors stay ordinary 500s."""
    code = getattr(getattr(exc, "orig", None), "sqlstate", None)
    if code in ("42P01", "42703"):  # undefined_table, undefined_column
        logger.error("Database schema is behind the code (%s) on %s %s", code, request.method, request.url.path)
        return JSONResponse({"detail": SCHEMA_OUTDATED_DETAIL, "code": "schema_outdated"}, status_code=503)
    logger.exception("Database error on %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse({"detail": "Internal Server Error"}, status_code=500)


@app.on_event("startup")
def warn_if_schema_outdated():
    try:
        from app.core.database import engine
        with engine.connect() as conn:
            revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except Exception:
        return  # Databases without Alembic (test schemas) or unreachable databases are reported by /health/ready.
    if revision != EXPECTED_SCHEMA_REVISION:
        logger.warning("DATABASE SCHEMA OUTDATED: database is at %s, this code expects %s. Most student and staff "
                       "pages will fail until the migrations are applied.", revision, EXPECTED_SCHEMA_REVISION)


@app.on_event("startup")
def report_email_configuration():
    """Log (without secrets) whether SMTP looks usable, so a hosted service without a shell can be diagnosed
    from its logs before the first student tries to sign up."""
    from app.services import email_service
    try:
        settings = email_service.smtp_settings()
    except RuntimeError:
        logger.warning("SMTP is not configured: sign-up OTP, password reset and contact emails will fail")
        return
    problems = [p for p in email_service.smtp_diagnosis(settings) if not p.startswith("credentials look")]
    if problems:
        logger.warning("SMTP configuration problem (host=%s port=%s): %s", settings["host"], settings["port"],
                       "; ".join(problems))
    else:
        logger.info("SMTP configured: host=%s port=%s", settings["host"], settings["port"])


@app.on_event("startup")
def warm_mentor_models():
    """Load the local Mentor models in the background so the first learner does not hit a cold start.
    MENTOR_WARMUP=disabled turns this off. Never blocks startup and never contacts a remote host."""
    try:
        from app.services import mentor_warmup
        mentor_warmup.startup()
    except Exception:
        logger.warning("Mentor warm-up could not be started", exc_info=True)


@app.get("/health/ready")
def readiness_check(db: Session = Depends(get_db)):
    """Database reachable and schema current. Never returns configuration values or secrets."""
    from app.services.mentor_provider import configuration_status
    checks = {}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "unavailable"
    if checks["database"] == "ok":
        try:
            revision = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
            checks["schema"] = "current" if revision == EXPECTED_SCHEMA_REVISION else "outdated"
        except Exception:
            db.rollback()
            checks["schema"] = "unknown"
    provider, _ = configuration_status()
    checks["mentor_provider"] = "configured" if provider is not None else "not_configured"
    from app.services.mentor_code_check import execution_mode
    checks["mentor_code_execution"] = execution_mode()[0]
    from app.services import email_service, learner_service
    try:
        email_service.smtp_settings()
        checks["email"] = "configured"
    except RuntimeError:
        checks["email"] = "not_configured"
    checks["document_storage"] = learner_service._storage_backend()
    ready = checks["database"] == "ok" and checks.get("schema") != "outdated"
    if (os.getenv('APP_ENV') or '').lower() in ('production', 'prod'):
        ready = ready and checks.get('schema') == 'current'
    return JSONResponse({"status": "ready" if ready else "not_ready", "checks": checks},
                        status_code=200 if ready else 503)
