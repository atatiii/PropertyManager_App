"""Lease management endpoints (`/api/leases/...`)."""

from __future__ import annotations

from typing import Any, Literal

import jdatetime
import pyodbc
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

import db
from routers.files import delete_stored_upload, save_validated_upload
from routers.utils import (
    apply_partial_update,
    generate_12_month_schedule,
    jalali_date_string,
    normalize_persian,
    parse_jalali_date,
)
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


class TenantInline(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=150)
    father_name: str | None = Field(default=None, max_length=100)
    national_id: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=30)
    reliability_notes: str | None = None


class LeaseCreate(BaseModel):
    unit_id: int = Field(..., gt=0)
    tenant_id: int | None = Field(default=None, gt=0)
    tenant: TenantInline | None = None
    start_date_jalali: str = Field(..., min_length=8, max_length=20)
    end_date_jalali: str | None = Field(default=None, min_length=8, max_length=20)
    due_day: int = Field(..., ge=1, le=31)
    deposit_toman: int = Field(default=0, ge=0)
    monthly_rent_toman: int = Field(default=0, ge=0)
    prior_debt_toman: int = Field(default=0, ge=0)
    status: Literal["active", "legal"] = "active"
    contract_type: Literal["عادی با دو شاهد", "عادی بدون شاهد", "رسمی / کدرهگیری"] | None = None
    has_sarghofli: bool = False
    daily_eviction_penalty_toman: int = Field(default=0, ge=0)
    notes: str | None = None


class LeaseRenew(BaseModel):
    start_date_jalali: str | None = Field(default=None, min_length=8, max_length=20)
    end_date_jalali: str | None = Field(default=None, min_length=8, max_length=20)
    due_day: int | None = Field(default=None, ge=1, le=31)
    deposit_toman: int | None = Field(default=None, ge=0)
    monthly_rent_toman: int | None = Field(default=None, ge=0)
    prior_debt_toman: int | None = Field(default=None, ge=0)
    contract_type: Literal["عادی با دو شاهد", "عادی بدون شاهد", "رسمی / کدرهگیری"] | None = None
    has_sarghofli: bool | None = None
    daily_eviction_penalty_toman: int | None = Field(default=None, ge=0)
    notes: str | None = None


def _default_end_date(start: jdatetime.date) -> jdatetime.date:
    """Return the same Jalali day one year later, clamping Esfand when needed."""
    target_year = start.year + 1
    if start.month == 12:
        max_day = 30 if jdatetime.date(target_year, 1, 1).isleap() else 29
        target_day = min(start.day, max_day)
    else:
        target_day = start.day
    return jdatetime.date(target_year, start.month, target_day)


def _insert_tenant(cursor: pyodbc.Cursor, tenant: TenantInline) -> int:
    cursor.execute(
        """
        INSERT INTO dbo.tenants (full_name, father_name, national_id, phone, reliability_notes)
        OUTPUT INSERTED.id
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            normalize_persian(tenant.full_name),
            normalize_persian(tenant.father_name),
            normalize_persian(tenant.national_id),
            normalize_persian(tenant.phone),
            normalize_persian(tenant.reliability_notes),
        ),
    )
    return int(cursor.fetchone()[0])


def _insert_schedule(cursor: pyodbc.Cursor, lease_id: int, rows: list[dict[str, Any]]) -> None:
    for row in rows:
        cursor.execute(
            """
            INSERT INTO dbo.rent_payments (
                lease_id, month_index, jalali_month_label, due_date_gregorian,
                expected_amount_toman, paid_amount_toman, shortfall_toman, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                lease_id,
                row["month_index"],
                normalize_persian(row["jalali_month_label"]),
                row["due_date_gregorian"],
                row["expected_amount_toman"],
                row["paid_amount_toman"],
                row["shortfall_toman"],
                normalize_persian(row["status"]),
            ),
        )


def _lease_response(conn: pyodbc.Connection, lease_id: int) -> dict[str, Any]:
    lease = db.fetch_one(conn, "SELECT * FROM dbo.leases WHERE id = ?", (lease_id,)) or {}
    tenant = db.fetch_one(conn, "SELECT * FROM dbo.tenants WHERE id = ?", (lease.get("tenant_id"),))
    payments = db.fetch_all(
        conn,
        "SELECT * FROM dbo.rent_payments WHERE lease_id = ? ORDER BY month_index ASC",
        (lease_id,),
    )
    return {"lease": lease, "tenant": tenant, "rent_payments": payments}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_lease(
    payload: LeaseCreate,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    start = parse_jalali_date(payload.start_date_jalali)
    end = parse_jalali_date(payload.end_date_jalali) if payload.end_date_jalali else _default_end_date(start)
    if end <= start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Lease end date must be after start date",
        )
    if payload.tenant_id is None and payload.tenant is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="tenant_id or tenant is required",
        )
    if payload.tenant_id is not None and payload.tenant is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide tenant_id or tenant, not both",
        )

    cursor = conn.cursor()
    try:
        unit = db.fetch_one(
            conn,
            "SELECT id FROM dbo.units WITH (UPDLOCK, HOLDLOCK) WHERE id = ?",
            (payload.unit_id,),
        )
        if unit is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found")
        occupied = db.fetch_one(
            conn,
            """
            SELECT TOP 1 id
            FROM dbo.leases WITH (UPDLOCK, HOLDLOCK)
            WHERE unit_id = ? AND status IN (N'active', N'legal')
            """,
            (payload.unit_id,),
        )
        if occupied is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Unit already has an active or legal lease",
            )
        if payload.tenant_id is not None:
            tenant = db.fetch_one(conn, "SELECT id FROM dbo.tenants WHERE id = ?", (payload.tenant_id,))
            if tenant is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
            tenant_id = payload.tenant_id
        else:
            tenant_id = _insert_tenant(cursor, payload.tenant)  # type: ignore[arg-type]

        cursor.execute(
            """
            INSERT INTO dbo.leases (
                unit_id, tenant_id, start_date_jalali, end_date_jalali,
                start_date_gregorian, end_date_gregorian, due_day,
                deposit_toman, monthly_rent_toman, prior_debt_toman, status,
                contract_type, has_sarghofli, daily_eviction_penalty_toman, notes
            )
            OUTPUT INSERTED.id
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.unit_id, tenant_id, jalali_date_string(start), jalali_date_string(end),
                start.togregorian(), end.togregorian(), payload.due_day, payload.deposit_toman,
                payload.monthly_rent_toman, payload.prior_debt_toman, payload.status,
                normalize_persian(payload.contract_type), 1 if payload.has_sarghofli else 0,
                payload.daily_eviction_penalty_toman, normalize_persian(payload.notes),
            ),
        )
        lease_id = int(cursor.fetchone()[0])
        _insert_schedule(
            cursor,
            lease_id,
            generate_12_month_schedule(start, payload.due_day, payload.monthly_rent_toman),
        )
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
    return _lease_response(conn, lease_id)


@router.post("/{lease_id}/renew", status_code=status.HTTP_201_CREATED)
def renew_lease(
    lease_id: int,
    payload: LeaseRenew,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    cursor = conn.cursor()
    try:
        old = db.fetch_one(
            conn,
            "SELECT * FROM dbo.leases WITH (UPDLOCK, HOLDLOCK) WHERE id = ?",
            (lease_id,),
        )
        if old is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lease not found")
        if old["status"] in ("renewed", "vacated"):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Lease has already been closed")

        old_end = parse_jalali_date(str(old["end_date_jalali"]))
        start = (
            parse_jalali_date(payload.start_date_jalali)
            if payload.start_date_jalali
            else old_end + jdatetime.timedelta(days=1)
        )
        end = parse_jalali_date(payload.end_date_jalali) if payload.end_date_jalali else _default_end_date(start)
        if end <= start:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Lease end date must be after start date",
            )
        due_day = payload.due_day if payload.due_day is not None else int(old["due_day"])
        rent = payload.monthly_rent_toman if payload.monthly_rent_toman is not None else int(old["monthly_rent_toman"])
        deposit = payload.deposit_toman if payload.deposit_toman is not None else int(old["deposit_toman"])
        arrears = db.fetch_one(
            conn,
            "SELECT COALESCE(SUM(shortfall_toman), 0) AS shortfall FROM dbo.rent_payments WHERE lease_id = ?",
            (lease_id,),
        )
        computed_debt = int(old["prior_debt_toman"]) + int((arrears or {}).get("shortfall") or 0)
        prior_debt = payload.prior_debt_toman if payload.prior_debt_toman is not None else computed_debt

        cursor.execute(
            "UPDATE dbo.leases SET status = N'renewed', updated_at = SYSDATETIME() WHERE id = ?",
            (lease_id,),
        )
        cursor.execute(
            """
            INSERT INTO dbo.leases (
                unit_id, tenant_id, start_date_jalali, end_date_jalali,
                start_date_gregorian, end_date_gregorian, due_day,
                deposit_toman, monthly_rent_toman, prior_debt_toman, status,
                contract_type, has_sarghofli, daily_eviction_penalty_toman, notes
            )
            OUTPUT INSERTED.id
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, N'active', ?, ?, ?, ?)
            """,
            (
                old["unit_id"], old["tenant_id"], jalali_date_string(start), jalali_date_string(end),
                start.togregorian(), end.togregorian(), due_day, deposit, rent, prior_debt,
                normalize_persian(payload.contract_type if payload.contract_type is not None else old["contract_type"]),
                1 if (payload.has_sarghofli if payload.has_sarghofli is not None else old["has_sarghofli"]) else 0,
                payload.daily_eviction_penalty_toman
                if payload.daily_eviction_penalty_toman is not None
                else old["daily_eviction_penalty_toman"],
                normalize_persian(payload.notes if payload.notes is not None else old["notes"]),
            ),
        )
        new_id = int(cursor.fetchone()[0])
        _insert_schedule(cursor, new_id, generate_12_month_schedule(start, due_day, rent))
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
    return _lease_response(conn, new_id)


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
