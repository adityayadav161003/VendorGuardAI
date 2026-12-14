import os
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import uuid as _uuid
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.database import SessionLocal, init_db
from app.api import api_router
from app.api.auth import seed_admin_user

# Initialize database tables and the bootstrap admin on startup
init_db()
with SessionLocal() as _startup_db:
    seed_admin_user(_startup_db)

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description=settings.DESCRIPTION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json"
)

# CORS: explicit allow-list only. '*' together with credentials is invalid per
# the fetch spec and would let any site make credentialed calls.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

from app.core.middleware import RequestIDMiddleware

app.add_middleware(RequestIDMiddleware)

@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    request_id = request.headers.get("X-Request-ID") or _uuid.uuid4().hex[:16]
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    if not os.getenv("SPACE_ID"):
        response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response

# Mount all domain routers under /api
app.include_router(api_router, prefix=settings.API_V1_STR)

@app.get("/ready")
def readiness():
    """Verify that the deployed application can read its supplier schema."""
    from fastapi.responses import JSONResponse
    from sqlalchemy.exc import SQLAlchemyError
    from app.models.entities import Supplier

    try:
        with SessionLocal() as db:
            db.query(Supplier.supplier_id).limit(1).first()
            dialect = db.get_bind().dialect.name
    except SQLAlchemyError:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ready", "database": dialect}


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION
    }

STATIC_DIR = Path(os.getenv("VENDORGUARD_STATIC_DIR", Path(__file__).resolve().parent.parent / "static")).resolve()

if STATIC_DIR.is_dir():
    assets_dir = STATIC_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        candidate = (STATIC_DIR / full_path).resolve()
        if full_path and candidate.is_file() and STATIC_DIR in candidate.parents:
            return FileResponse(str(candidate))
        return FileResponse(str(STATIC_DIR / "index.html"))
else:
    @app.get("/")
    def root():
        return {
            "message": f"Welcome to {settings.PROJECT_NAME} API. Visit /docs for OpenAPI documentation.",
            "version": settings.VERSION,
            "endpoints": {
                "auth": f"{settings.API_V1_STR}/auth/login",
                "suppliers": f"{settings.API_V1_STR}/suppliers",
                "claims": f"{settings.API_V1_STR}/claims",
                "chat": f"{settings.API_V1_STR}/chat",
                "docs": "/docs"
            }
        }
