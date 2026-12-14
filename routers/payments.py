"""Rent payment collection queue and receipt upload endpoints (`/api/payments/...`)."""

from __future__ import annotations

from typing import Any

import pyodbc
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field

import db
from routers.files import save_validated_upload
from routers.utils import normalize_persian, parse_jalali_month_filter
from security import get_current_owner

router = APIRouter(
    prefix="/payments",
    tags=["Payments"],
    dependencies=[Depends(get_current_owner)],
)

ALLOWED_PAYMENT_STATUSES = {
    "پرداخت‌شده",
    "پرداخت‌نشده",
    "پرداخت‌ناقص",
    "در انتظار سررسید",
    "در انتظار تایید",
}


class PaymentUpdate(BaseModel):
    status: str | None = Field(default=None, max_length=60)
    paid_amount_toman: int | None = Field(default=None, ge=0)
    paid_date_jalali: str | None = Field(default=None, max_length=20)
    notes: str | None = None


def _compute_amounts(
    status_label: str,
    expected_amount: int,
    requested_paid: int | None,
    current_paid: int,
) -> tuple[int, int]:
    if status_label == "پرداخت‌شده":
        paid = expected_amount if requested_paid is None else requested_paid
        return paid, 0
    if status_label == "پرداخت‌ناقص":
        paid = current_paid if requested_paid is None else requested_paid
        return paid, max(0, expected_amount - paid)
    if status_label == "پرداخت‌نشده":
        return 0, expected_amount
    if status_label == "در انتظار سررسید" or status_label.startswith("در انتظار تایید"):
        return 0, 0
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Unsupported payment status",
    )


@router.get("/monthly-queue")
def get_monthly_queue(
    jalali_month: str | None = Query(default=None),
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    target_month = parse_jalali_month_filter(jalali_month)
    items = db.fetch_all(
        conn,
        """
        SELECT
            rp.id AS payment_id,
            rp.lease_id,
            rp.month_index,
            rp.jalali_month_label,
            rp.due_date_gregorian,
            rp.expected_amount_toman,
            rp.paid_amount_toman,
            rp.shortfall_toman,
            rp.status,
            rp.paid_date_jalali,
            rp.receipt_file_path,
            rp.notes,
            l.due_day,
            l.status AS lease_status,
            u.id AS unit_id,
            u.complex_name,
            u.unit_number,
            t.id AS tenant_id,
            t.full_name AS tenant_name,
            t.phone AS tenant_phone
        FROM dbo.rent_payments rp
        JOIN dbo.leases l ON l.id = rp.lease_id
        JOIN dbo.units u ON u.id = l.unit_id
        JOIN dbo.tenants t ON t.id = l.tenant_id
        WHERE l.status IN (N'active', N'legal')
          AND rp.jalali_month_label = ?
        ORDER BY l.due_day ASC, u.complex_name ASC, u.unit_number ASC
        """,
        (target_month,),
    )
    return {
        "jalali_month": target_month,
        "count": len(items),
        "items": items,
    }


@router.get("/grid")
def get_payment_grid(conn: pyodbc.Connection = Depends(db.get_db_dep)) -> dict[str, Any]:
    """Return every active/legal lease with its ordered 12 payment cells in one response."""
    rows = db.fetch_all(
        conn,
        """
        SELECT
            l.id AS lease_id,
            l.status AS lease_status,
            l.due_day,
            l.monthly_rent_toman,
            u.id AS unit_id,
            u.complex_name,
            u.unit_number,
            t.full_name AS tenant_name,
            rp.id AS payment_id,
            rp.month_index,
            rp.jalali_month_label,
            rp.due_date_gregorian,
            rp.expected_amount_toman,
            rp.paid_amount_toman,
            rp.shortfall_toman,
            rp.status,
            rp.paid_date_jalali,
            rp.receipt_file_path,
            rp.notes
        FROM dbo.leases l
        JOIN dbo.units u ON u.id = l.unit_id
        JOIN dbo.tenants t ON t.id = l.tenant_id
        JOIN dbo.rent_payments rp ON rp.lease_id = l.id
        WHERE l.status IN (N'active', N'legal')
        ORDER BY u.complex_name ASC, u.unit_number ASC, rp.month_index ASC
        """,
    )

    leases: dict[int, dict[str, Any]] = {}
    for row in rows:
        lease = leases.setdefault(
            row["lease_id"],
            {
                "lease_id": row["lease_id"],
                "lease_status": row["lease_status"],
                "due_day": row["due_day"],
                "monthly_rent_toman": row["monthly_rent_toman"],
                "unit_id": row["unit_id"],
                "complex_name": row["complex_name"],
                "unit_number": row["unit_number"],
                "tenant_name": row["tenant_name"],
                "cells": [],
            },
        )
        lease["cells"].append(
            {
                "payment_id": row["payment_id"],
                "month_index": row["month_index"],
                "jalali_month_label": row["jalali_month_label"],
                "due_date_gregorian": row["due_date_gregorian"],
                "expected_amount_toman": row["expected_amount_toman"],
                "paid_amount_toman": row["paid_amount_toman"],
                "shortfall_toman": row["shortfall_toman"],
                "status": row["status"],
                "paid_date_jalali": row["paid_date_jalali"],
                "receipt_file_path": row["receipt_file_path"],
                "notes": row["notes"],
            }
        )

    items = list(leases.values())
    return {"count": len(items), "items": items}


@router.patch("/{payment_id}")
def update_payment(
    payment_id: int,
    payload: PaymentUpdate,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(
        conn,
        "SELECT * FROM dbo.rent_payments WHERE id = ?",
        (payment_id,),
    )
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment record not found")

    updates = payload.model_dump(exclude_unset=True)
    new_status = (
        normalize_persian(updates["status"])
        if "status" in updates and updates["status"] is not None
        else existing["status"]
    )
    if not (
        new_status in ALLOWED_PAYMENT_STATUSES
        or (new_status and new_status.startswith("در انتظار تایید"))
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid payment status value",
        )

    expected = int(existing["expected_amount_toman"])
    requested_paid = updates.get("paid_amount_toman")
    paid_amount, shortfall = _compute_amounts(
        new_status,
        expected,
        requested_paid,
        int(existing["paid_amount_toman"]),
    )

    paid_date = (
        normalize_persian(updates["paid_date_jalali"])
        if "paid_date_jalali" in updates
        else existing["paid_date_jalali"]
    )
    notes = (
        normalize_persian(updates["notes"])
        if "notes" in updates
        else existing["notes"]
    )

    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            UPDATE dbo.rent_payments
            SET status = ?,
                paid_amount_toman = ?,
                shortfall_toman = ?,
                paid_date_jalali = ?,
                notes = ?,
                updated_at = SYSDATETIME()
            WHERE id = ?
            """,
            (new_status, paid_amount, shortfall, paid_date, notes, payment_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()

    return db.fetch_one(conn, "SELECT * FROM dbo.rent_payments WHERE id = ?", (payment_id,)) or {}


@router.post("/{payment_id}/receipt")
async def upload_payment_receipt(
    payment_id: int,
    file: UploadFile = File(...),
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(conn, "SELECT id FROM dbo.rent_payments WHERE id = ?", (payment_id,))
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment record not found")

    rel_path = await save_validated_upload(file, category="receipts")

    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            UPDATE dbo.rent_payments
            SET receipt_file_path = ?,
                updated_at = SYSDATETIME()
            WHERE id = ?
            """,
            (rel_path, payment_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()

    return {"payment_id": payment_id, "receipt_file_path": rel_path}
