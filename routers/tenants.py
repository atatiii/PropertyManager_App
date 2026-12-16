"""Tenant management endpoints (`/api/tenants/...`)."""

from __future__ import annotations

from typing import Any

import pyodbc
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

import db
from routers.utils import apply_partial_update, normalize_persian
from security import get_current_owner

router = APIRouter(
    prefix="/tenants",
    tags=["Tenants"],
    dependencies=[Depends(get_current_owner)],
)

TENANT_UPDATABLE_COLUMNS = {
    "full_name",
    "father_name",
    "national_id",
    "phone",
    "reliability_notes",
}

TENANT_TEXT_COLUMNS = TENANT_UPDATABLE_COLUMNS


class TenantCreate(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=150)
    father_name: str | None = Field(default=None, max_length=100)
    national_id: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=30)
    reliability_notes: str | None = None


class TenantUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    father_name: str | None = Field(default=None, max_length=100)
    national_id: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=30)
    reliability_notes: str | None = None


@router.get("")
def list_tenants(
    search: str | None = Query(default=None),
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> list[dict[str, Any]]:
    where_sql = ""
    params: list[Any] = []

    if search and search.strip():
        term = f"%{normalize_persian(search)}%"
        where_sql = "WHERE (t.full_name LIKE ? OR t.national_id LIKE ? OR t.phone LIKE ?)"
        params.extend([term, term, term])

    return db.fetch_all(
        conn,
        f"""
        SELECT
            t.*,
            (SELECT COUNT(*) FROM dbo.leases l WHERE l.tenant_id = t.id) AS leases_count
        FROM dbo.tenants t
        {where_sql}
        ORDER BY t.full_name ASC, t.id ASC
        """,
        params,
    )


@router.get("/{tenant_id}")
def get_tenant(
    tenant_id: int,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    tenant = db.fetch_one(
        conn,
        """
        SELECT
            t.*,
            (SELECT COUNT(*) FROM dbo.leases l WHERE l.tenant_id = t.id) AS leases_count
        FROM dbo.tenants t
        WHERE t.id = ?
        """,
        (tenant_id,),
    )
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    return tenant


@router.post("", status_code=status.HTTP_201_CREATED)
def create_tenant(
    payload: TenantCreate,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO dbo.tenants (
                full_name, father_name, national_id, phone, reliability_notes
            )
            OUTPUT INSERTED.id
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                normalize_persian(payload.full_name),
                normalize_persian(payload.father_name),
                normalize_persian(payload.national_id),
                normalize_persian(payload.phone),
                normalize_persian(payload.reliability_notes),
            ),
        )
        new_id = int(cursor.fetchone()[0])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()

    return db.fetch_one(conn, "SELECT * FROM dbo.tenants WHERE id = ?", (new_id,)) or {}


@router.patch("/{tenant_id}")
def update_tenant(
    tenant_id: int,
    payload: TenantUpdate,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(conn, "SELECT id FROM dbo.tenants WHERE id = ?", (tenant_id,))
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")

    updates = payload.model_dump(exclude_unset=True)
    try:
        apply_partial_update(
            conn,
            table_name="tenants",
            record_id=tenant_id,
            updates=updates,
            allowed_columns=TENANT_UPDATABLE_COLUMNS,
            text_columns=TENANT_TEXT_COLUMNS,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return db.fetch_one(conn, "SELECT * FROM dbo.tenants WHERE id = ?", (tenant_id,)) or {}


@router.delete("/{tenant_id}")
def delete_tenant(
    tenant_id: int,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(conn, "SELECT id FROM dbo.tenants WHERE id = ?", (tenant_id,))
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")

    ref = db.fetch_one(
        conn,
        "SELECT COUNT(*) AS leases_count FROM dbo.leases WHERE tenant_id = ?",
        (tenant_id,),
    )
    if ref and int(ref["leases_count"]) > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete tenant with existing leases",
        )

    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM dbo.tenants WHERE id = ?", (tenant_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()

    return {"deleted": True, "tenant_id": tenant_id}
