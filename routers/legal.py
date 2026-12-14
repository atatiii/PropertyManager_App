"""Legal case management and PDF upload endpoints (`/api/legal/...`)."""

from __future__ import annotations

from typing import Any

import pyodbc
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

import db
from routers.files import save_validated_upload
from routers.utils import apply_partial_update, normalize_persian
from security import get_current_owner

router = APIRouter(
    prefix="/legal",
    tags=["Legal"],
    dependencies=[Depends(get_current_owner)],
)

LEGAL_UPDATABLE_COLUMNS = {
    "case_type",
    "notice_number",
    "notice_date_jalali",
    "notice_served_date_jalali",
    "lawsuit_tracking_code",
    "court_name",
    "branch_number",
    "case_number",
    "claimed_amount_toman",
    "probable_damages_deposit_toman",
    "status",
    "notes",
}

LEGAL_TEXT_COLUMNS = LEGAL_UPDATABLE_COLUMNS - {
    "claimed_amount_toman",
    "probable_damages_deposit_toman",
}


class LegalCaseCreate(BaseModel):
    lease_id: int
    case_type: str = Field(..., min_length=1, max_length=100)
    notice_number: str | None = Field(default=None, max_length=60)
    notice_date_jalali: str | None = Field(default=None, max_length=20)
    notice_served_date_jalali: str | None = Field(default=None, max_length=20)
    lawsuit_tracking_code: str | None = Field(default=None, max_length=60)
    court_name: str | None = Field(default=None, max_length=150)
    branch_number: str | None = Field(default=None, max_length=50)
    case_number: str | None = Field(default=None, max_length=60)
    claimed_amount_toman: int = Field(default=0, ge=0)
    probable_damages_deposit_toman: int | None = Field(default=None, ge=0)
    status: str = Field(default="awaiting_branch", min_length=1, max_length=50)
    notes: str | None = None


class LegalCaseUpdate(BaseModel):
    case_type: str | None = Field(default=None, min_length=1, max_length=100)
    notice_number: str | None = Field(default=None, max_length=60)
    notice_date_jalali: str | None = Field(default=None, max_length=20)
    notice_served_date_jalali: str | None = Field(default=None, max_length=20)
    lawsuit_tracking_code: str | None = Field(default=None, max_length=60)
    court_name: str | None = Field(default=None, max_length=150)
    branch_number: str | None = Field(default=None, max_length=50)
    case_number: str | None = Field(default=None, max_length=60)
    claimed_amount_toman: int | None = Field(default=None, ge=0)
    probable_damages_deposit_toman: int | None = Field(default=None, ge=0)
    status: str | None = Field(default=None, min_length=1, max_length=50)
    notes: str | None = None


@router.get("")
def list_legal_cases(conn: pyodbc.Connection = Depends(db.get_db_dep)) -> list[dict[str, Any]]:
    return db.fetch_all(
        conn,
        """
        SELECT
            lc.*,
            u.id AS unit_id,
            u.complex_name,
            u.unit_number,
            t.id AS tenant_id,
            t.full_name AS tenant_name,
            t.phone AS tenant_phone,
            l.status AS lease_status,
            l.monthly_rent_toman
        FROM dbo.legal_cases lc
        JOIN dbo.leases l ON l.id = lc.lease_id
        JOIN dbo.units u ON u.id = l.unit_id
        JOIN dbo.tenants t ON t.id = l.tenant_id
        ORDER BY lc.id DESC
        """,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def create_legal_case(
    payload: LegalCaseCreate,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    lease = db.fetch_one(conn, "SELECT id FROM dbo.leases WHERE id = ?", (payload.lease_id,))
    if lease is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lease not found")

    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO dbo.legal_cases (
                lease_id, case_type, notice_number, notice_date_jalali,
                notice_served_date_jalali, lawsuit_tracking_code, court_name,
                branch_number, case_number, claimed_amount_toman,
                probable_damages_deposit_toman, status, notes
            )
            OUTPUT INSERTED.id
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.lease_id,
                normalize_persian(payload.case_type),
                normalize_persian(payload.notice_number),
                normalize_persian(payload.notice_date_jalali),
                normalize_persian(payload.notice_served_date_jalali),
                normalize_persian(payload.lawsuit_tracking_code),
                normalize_persian(payload.court_name),
                normalize_persian(payload.branch_number),
                normalize_persian(payload.case_number),
                payload.claimed_amount_toman,
                payload.probable_damages_deposit_toman,
                normalize_persian(payload.status),
                normalize_persian(payload.notes),
            ),
        )
        new_id = int(cursor.fetchone()[0])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()

    return db.fetch_one(conn, "SELECT * FROM dbo.legal_cases WHERE id = ?", (new_id,)) or {}


@router.patch("/{case_id}")
def update_legal_case(
    case_id: int,
    payload: LegalCaseUpdate,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(conn, "SELECT id FROM dbo.legal_cases WHERE id = ?", (case_id,))
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Legal case not found")

    updates = payload.model_dump(exclude_unset=True)
    try:
        apply_partial_update(
            conn,
            table_name="legal_cases",
            record_id=case_id,
            updates=updates,
            allowed_columns=LEGAL_UPDATABLE_COLUMNS,
            text_columns=LEGAL_TEXT_COLUMNS,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return db.fetch_one(conn, "SELECT * FROM dbo.legal_cases WHERE id = ?", (case_id,)) or {}


@router.post("/{case_id}/document")
async def upload_legal_document(
    case_id: int,
    file: UploadFile = File(...),
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(conn, "SELECT id FROM dbo.legal_cases WHERE id = ?", (case_id,))
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Legal case not found")

    rel_path = await save_validated_upload(file, category="legal", allowed_extensions={".pdf"})

    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            UPDATE dbo.legal_cases
            SET document_file_path = ?,
                updated_at = SYSDATETIME()
            WHERE id = ?
            """,
            (rel_path, case_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()

    return {"case_id": case_id, "document_file_path": rel_path}
