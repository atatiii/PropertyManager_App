"""Legal case management and PDF upload endpoints (`/api/legal/...`)."""

from __future__ import annotations

from typing import Any

import pyodbc
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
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
    "probable_damages_refunded",
    "status",
    "notes",
}

LEGAL_TEXT_COLUMNS = LEGAL_UPDATABLE_COLUMNS - {
    "claimed_amount_toman",
    "probable_damages_deposit_toman",
    "probable_damages_refunded",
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
    probable_damages_refunded: bool | None = None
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
            l.monthly_rent_toman,
            l.contract_type,
            l.has_sarghofli,
            l.daily_eviction_penalty_toman,
            (SELECT COUNT(*) FROM dbo.legal_events le WHERE le.legal_case_id = lc.id) AS events_count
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
    if "probable_damages_refunded" in updates and updates["probable_damages_refunded"] is not None:
        updates["probable_damages_refunded"] = 1 if updates["probable_damages_refunded"] else 0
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


@router.get("/{case_id}/events")
def list_legal_events(
    case_id: int,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> list[dict[str, Any]]:
    existing = db.fetch_one(conn, "SELECT id FROM dbo.legal_cases WHERE id = ?", (case_id,))
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Legal case not found")
    return db.fetch_all(
        conn,
        """
        SELECT *
        FROM dbo.legal_events
        WHERE legal_case_id = ?
        ORDER BY event_date_jalali ASC, id ASC
        """,
        (case_id,),
    )


@router.post("/{case_id}/events", status_code=status.HTTP_201_CREATED)
async def create_legal_event(
    case_id: int,
    event_date_jalali: str = Form(..., min_length=1, max_length=20),
    stage: str = Form(..., min_length=1, max_length=100),
    title: str = Form(..., min_length=1, max_length=200),
    notes: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(conn, "SELECT id FROM dbo.legal_cases WHERE id = ?", (case_id,))
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Legal case not found")

    rel_path: str | None = None
    if file is not None and file.filename:
        rel_path = await save_validated_upload(file, category="legal", allowed_extensions={".pdf"})

    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO dbo.legal_events (
                legal_case_id, event_date_jalali, stage, title, notes, document_file_path
            )
            OUTPUT INSERTED.id
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                case_id,
                normalize_persian(event_date_jalali),
                normalize_persian(stage),
                normalize_persian(title),
                normalize_persian(notes),
                rel_path,
            ),
        )
        new_id = int(cursor.fetchone()[0])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()

    return db.fetch_one(conn, "SELECT * FROM dbo.legal_events WHERE id = ?", (new_id,)) or {}


@router.delete("/{case_id}/events/{event_id}")
def delete_legal_event(
    case_id: int,
    event_id: int,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(
        conn,
        "SELECT id FROM dbo.legal_events WHERE id = ? AND legal_case_id = ?",
        (event_id, case_id),
    )
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Legal event not found")

    cursor = conn.cursor()
    try:
        cursor.execute(
            "DELETE FROM dbo.legal_events WHERE id = ? AND legal_case_id = ?",
            (event_id, case_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()

    return {"deleted": True, "event_id": event_id}
