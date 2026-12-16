"""Lease management endpoints (`/api/leases/...`)."""

from __future__ import annotations

from typing import Any, Literal

import pyodbc
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

import db
from routers.files import delete_stored_upload, save_validated_upload
from routers.utils import apply_partial_update
from security import get_current_owner

router = APIRouter(
    prefix="/leases",
    tags=["Leases"],
    dependencies=[Depends(get_current_owner)],
)

LEASE_UPDATABLE_COLUMNS = {
    "notes",
    "status",
    "deposit_toman",
    "monthly_rent_toman",
    "prior_debt_toman",
    "contract_type",
    "has_sarghofli",
    "daily_eviction_penalty_toman",
}


class LeaseUpdate(BaseModel):
    notes: str | None = None
    status: Literal["active", "renewed", "vacated", "legal"] | None = None
    deposit_toman: int | None = Field(default=None, ge=0)
    monthly_rent_toman: int | None = Field(default=None, ge=0)
    prior_debt_toman: int | None = Field(default=None, ge=0)
    contract_type: Literal["عادی با دو شاهد", "عادی بدون شاهد", "رسمی / کدرهگیری"] | None = None
    has_sarghofli: bool | None = None
    daily_eviction_penalty_toman: int | None = Field(default=None, ge=0)


@router.get("/{lease_id}")
def get_lease_detail(
    lease_id: int,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    lease = db.fetch_one(
        conn,
        """
        SELECT l.*, u.complex_name, u.unit_number, u.floor, u.unit_type
        FROM dbo.leases l
        JOIN dbo.units u ON u.id = l.unit_id
        WHERE l.id = ?
        """,
        (lease_id,),
    )
    if lease is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lease not found")

    tenant = db.fetch_one(
        conn,
        "SELECT * FROM dbo.tenants WHERE id = ?",
        (lease["tenant_id"],),
    )
    payments = db.fetch_all(
        conn,
        """
        SELECT *
        FROM dbo.rent_payments
        WHERE lease_id = ?
        ORDER BY month_index ASC
        """,
        (lease_id,),
    )
    return {
        "lease": lease,
        "tenant": tenant,
        "rent_payments": payments,
    }


@router.patch("/{lease_id}")
def update_lease(
    lease_id: int,
    payload: LeaseUpdate,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(conn, "SELECT id FROM dbo.leases WHERE id = ?", (lease_id,))
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lease not found")

    updates = payload.model_dump(exclude_unset=True)
    if "has_sarghofli" in updates and updates["has_sarghofli"] is not None:
        updates["has_sarghofli"] = 1 if updates["has_sarghofli"] else 0
    try:
        apply_partial_update(
            conn,
            table_name="leases",
            record_id=lease_id,
            updates=updates,
            allowed_columns=LEASE_UPDATABLE_COLUMNS,
            text_columns={"notes", "status", "contract_type"},
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return db.fetch_one(conn, "SELECT * FROM dbo.leases WHERE id = ?", (lease_id,)) or {}


@router.post("/{lease_id}/contract")
async def upload_lease_contract(
    lease_id: int,
    file: UploadFile = File(...),
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(
        conn,
        "SELECT id, contract_file_path FROM dbo.leases WHERE id = ?",
        (lease_id,),
    )
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lease not found")

    old_path = existing.get("contract_file_path")
    rel_path = await save_validated_upload(file, category="contracts")

    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            UPDATE dbo.leases
            SET contract_file_path = ?,
                updated_at = SYSDATETIME()
            WHERE id = ?
            """,
            (rel_path, lease_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        delete_stored_upload(rel_path)
        raise
    finally:
        cursor.close()

    if old_path and old_path != rel_path:
        delete_stored_upload(old_path)

    return {"lease_id": lease_id, "contract_file_path": rel_path}


@router.delete("/{lease_id}/contract")
def delete_lease_contract(
    lease_id: int,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(
        conn,
        "SELECT id, contract_file_path FROM dbo.leases WHERE id = ?",
        (lease_id,),
    )
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lease not found")

    old_path = existing.get("contract_file_path")

    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            UPDATE dbo.leases
            SET contract_file_path = NULL,
                updated_at = SYSDATETIME()
            WHERE id = ?
            """,
            (lease_id,),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()

    if old_path:
        delete_stored_upload(old_path)

    return {"deleted": True, "lease_id": lease_id, "contract_file_path": None}
