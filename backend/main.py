"""
KadaiMate - FastAPI Main Application Entrypoint
Mounts CORS middleware, API routers, static frontend assets, and provides application health checks.
"""

import os
import logging
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("kadaimate.main")

from backend.routes import (
    auth,
    inventory,
    sales,
    expenses,
    customers,
    analytics,
    ai_voice,
)

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(
    title="KadaiMate API",
    description="Multilingual Voice-First Retail SaaS Platform for Indian Kirana Shopkeepers",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

def _get_allowed_origins() -> list[str]:
    """
    Resolves explicit CORS allowed origins for credentialed requests.
    Avoids wildcard '*' with allow_credentials=True.
    """
    raw = os.getenv("ALLOWED_ORIGINS", "").strip()
    if raw:
        return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]

    origins = []
    frontend_url = os.getenv("FRONTEND_URL", "").strip().rstrip("/")
    if frontend_url:
        origins.append(frontend_url)
    vercel_url = os.getenv("VERCEL_URL", "").strip()
    if vercel_url:
        origins.append(f"https://{vercel_url}".rstrip("/"))
    for local_origin in ("http://localhost:8000", "http://127.0.0.1:8000"):
        if local_origin not in origins:
            origins.append(local_origin)
    return origins


# CORS Middleware (explicit origins for credentialed HttpOnly cookie requests)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API Routers under /api
app.include_router(auth.router)
app.include_router(inventory.router)
app.include_router(sales.router)
app.include_router(expenses.router)
app.include_router(customers.router)
app.include_router(analytics.router)
app.include_router(ai_voice.router)


@app.on_event("startup")
def on_startup():
    """
    Validates database connectivity and optionally verifies schema migrations on startup.
    In serverless production (VERCEL=1), DDL migrations are skipped unless RUN_MIGRATIONS_ON_STARTUP=true.
    """
    from backend.database import ensure_schema_migrations, test_connection
    logger.info("Starting KadaiMate Core API...")
    run_mig_env = os.getenv("RUN_MIGRATIONS_ON_STARTUP")
    should_run_migrations = (
        run_mig_env.strip().lower() in ("true", "1", "yes")
        if run_mig_env is not None
        else not bool(os.getenv("VERCEL"))
    )
    if should_run_migrations:
        try:
            migration_res = ensure_schema_migrations()
            logger.info(f"Schema migration check: {migration_res.get('message', migration_res)}")
        except Exception as ex:
            logger.warning(f"Schema migration check warning on startup: {ex}")
    else:
        logger.info("Skipping startup schema migrations (serverless/configured mode).")

    try:
        conn_res = test_connection()
        if conn_res.get("success"):
            logger.info(f"Database connection verified: MySQL {conn_res.get('version')} ({conn_res.get('database')})")
        else:
            logger.error(f"Database connection failed on startup: {conn_res.get('message')}")
    except Exception as ex:
        logger.error(f"Error during database connectivity check: {ex}")

    try:
        from backend.services.email_service import get_email_config_status
        email_cfg = get_email_config_status()
        logger.info(
            f"Email service status: mode={email_cfg['mode']}, host={email_cfg['host']}, "
            f"port={email_cfg['port']}, tls={email_cfg['tls']}, from={email_cfg['from_email']}"
        )
    except Exception as ex:
        logger.warning(f"Email configuration check warning: {ex}")


@app.get("/api/health", tags=["System Health"])
def health_check():
    """
    Returns system status, active languages, database health, and email configuration status.
    """
    from backend.database import test_connection
    from backend.services.email_service import get_email_config_status
    db_status = test_connection()
    email_status = get_email_config_status()
    return {
        "status": "online" if db_status.get("success") else "degraded",
        "service": "KadaiMate Core API",
        "version": "1.0.0",
        "supported_languages": ["en", "ta", "hi", "te", "ml", "kn"],
        "database": db_status,
        "email": email_status,
    }


# Mount frontend static directory if exists
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_frontend_root():
        index_file = FRONTEND_DIR / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return JSONResponse({
            "message": "KadaiMate API is running.",
            "docs": "/api/docs",
            "health": "/api/health"
        })


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
