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

# CORS Middleware (allows cross-origin requests from web clients & mobile devices)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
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
    Validates database connectivity and verifies schema migrations on startup.
    """
    from backend.database import ensure_schema_migrations, test_connection
    logger.info("Starting KadaiMate Core API...")
    try:
        migration_res = ensure_schema_migrations()
        logger.info(f"Schema migration check: {migration_res.get('message', migration_res)}")
    except Exception as ex:
        logger.warning(f"Schema migration check warning on startup: {ex}")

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
