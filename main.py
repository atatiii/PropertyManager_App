"""FastAPI application entrypoint for PropertyManager_App."""

from __future__ import annotations

from pathlib import Path

import pyodbc
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import db
from routers import auth, dashboard, export, files, leases, legal, payments, tenants, units

PROJECT_ROOT = Path(__file__).resolve().parent
STATIC_DIR = PROJECT_ROOT / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

# Swagger UI / ReDoc load assets from a CDN, so the strict CSP is not applied to them.
CSP_EXEMPT_PATHS = {"/api/docs", "/api/redoc", "/api/docs/oauth2-redirect"}

CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self' blob: data:",
        "font-src 'self'",
        "frame-src 'self' blob:",
        "object-src 'self' blob:",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)

app = FastAPI(
    title="PropertyManager API",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("X-Frame-Options", "DENY")
    if request.url.path not in CSP_EXEMPT_PATHS:
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
    return response


# Mount frontend static assets only; uploads/ is intentionally never mounted publicly.
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_app_shell() -> FileResponse:
    """Serve the single-page app shell (contains no database data)."""
    index_file = STATIC_DIR / "index.html"
    if not index_file.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="UI not built")
    return FileResponse(index_file, media_type="text/html; charset=utf-8")


@app.get("/api/health", tags=["System"])
def health_check(conn: pyodbc.Connection = Depends(db.get_db_dep)) -> dict[str, str]:
    row = db.fetch_one(conn, "SELECT ? AS ok", (1,))
    if not row or row.get("ok") != 1:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database health check failed",
        )
    return {"status": "ok", "database": "connected"}


app.include_router(auth.router, prefix="/api")
app.include_router(files.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
app.include_router(units.router, prefix="/api")
app.include_router(tenants.router, prefix="/api")
app.include_router(leases.router, prefix="/api")
app.include_router(payments.router, prefix="/api")
app.include_router(legal.router, prefix="/api")
app.include_router(export.router, prefix="/api")
