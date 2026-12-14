"""FastAPI application entrypoint for PropertyManager_App."""

from __future__ import annotations

from pathlib import Path

import pyodbc
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.staticfiles import StaticFiles

import db
from routers import auth, dashboard, export, files, leases, legal, payments, units

PROJECT_ROOT = Path(__file__).resolve().parent
STATIC_DIR = PROJECT_ROOT / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(
    title="PropertyManager API",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

# Mount frontend static assets only; uploads/ is intentionally never mounted publicly.
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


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
app.include_router(leases.router, prefix="/api")
app.include_router(payments.router, prefix="/api")
app.include_router(legal.router, prefix="/api")
app.include_router(export.router, prefix="/api")
