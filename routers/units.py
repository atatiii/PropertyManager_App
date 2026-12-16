"""Units management endpoints (`/api/units/...`)."""

from __future__ import annotations

from typing import Any, Literal

import pyodbc
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

import db
from routers.utils import apply_partial_update, normalize_persian
from security import get_current_owner

router = APIRouter(
    prefix="/units",
    tags=["Units"],
    dependencies=[Depends(get_current_owner)],
)

UNIT_UPDATABLE_COLUMNS = {
    "complex_name",
    "unit_number",
    "floor",
    "unit_type",
    "area_sqm",
    "build_year",
    "has_parking",
    "postal_code",
    "electricity_id",
    "water_id",
    "gas_id",
    "phone_line",
    "estimated_price_per_sqm",
    "notes",
}

UNIT_TEXT_COLUMNS = {
    "complex_name",
    "unit_number",
    "floor",
    "unit_type",
    "postal_code",
    "electricity_id",
    "water_id",
    "gas_id",
    "phone_line",
    "notes",
}


class UnitCreate(BaseModel):
    complex_name: str = Field(..., min_length=1, max_length=150)
    unit_number: str = Field(..., min_length=1, max_length=50)
    floor: str | None = Field(default=None, max_length=30)
    unit_type: str | None = Field(default=None, max_length=150)
    area_sqm: float | None = Field(default=None, ge=0)
    build_year: int | None = Field(default=None, ge=1300, le=1500)
    has_parking: bool = False
    postal_code: str | None = Field(default=None, max_length=20)
    electricity_id: str | None = Field(default=None, max_length=50)
    water_id: str | None = Field(default=None, max_length=50)
    gas_id: str | None = Field(default=None, max_length=50)
    phone_line: str | None = Field(default=None, max_length=50)
    estimated_price_per_sqm: int | None = Field(default=None, ge=0)
    notes: str | None = None


class UnitUpdate(BaseModel):
    complex_name: str | None = Field(default=None, min_length=1, max_length=150)
    unit_number: str | None = Field(default=None, min_length=1, max_length=50)
    floor: str | None = Field(default=None, max_length=30)
    unit_type: str | None = Field(default=None, max_length=150)
    area_sqm: float | None = Field(default=None, ge=0)
    build_year: int | None = Field(default=None, ge=1300, le=1500)
    has_parking: bool | None = None
    postal_code: str | None = Field(default=None, max_length=20)
    electricity_id: str | None = Field(default=None, max_length=50)
    water_id: str | None = Field(default=None, max_length=50)
    gas_id: str | None = Field(default=None, max_length=50)
    phone_line: str | None = Field(default=None, max_length=50)
    estimated_price_per_sqm: int | None = Field(default=None, ge=0)
    notes: str | None = None


@router.get("")
def list_units(
    search: str | None = Query(default=None),
    complex: str | None = Query(default=None),
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> list[dict[str, Any]]:
    where_clauses: list[str] = []
    params: list[Any] = []

    if search and search.strip():
        term = f"%{normalize_persian(search)}%"
        where_clauses.append(
            "(u.unit_number LIKE ? OR u.complex_name LIKE ? OR t.full_name LIKE ?)"
        )
        params.extend([term, term, term])

    if complex and complex.strip():
        comp = f"%{normalize_persian(complex)}%"
        where_clauses.append("u.complex_name LIKE ?")
        params.append(comp)

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    return db.fetch_all(
        conn,
        f"""
        SELECT
            u.id,
            u.complex_name,
            u.unit_number,
            u.floor,
            u.unit_type,
            u.area_sqm,
            u.build_year,
            u.has_parking,
            u.postal_code,
            u.estimated_price_per_sqm,
            l.id AS active_lease_id,
            l.status AS lease_status,
            l.start_date_jalali,
            l.end_date_jalali,
            l.due_day,
            l.deposit_toman,
            l.monthly_rent_toman,
            t.id AS tenant_id,
            t.full_name AS tenant_name,
            t.phone AS tenant_phone,
            COALESCE(l.prior_debt_toman, 0) + COALESCE(SUM(rp.shortfall_toman), 0) AS total_arrears_toman
        FROM dbo.units u
        LEFT JOIN dbo.leases l
            ON l.unit_id = u.id AND l.status IN (N'active', N'legal')
        LEFT JOIN dbo.tenants t
            ON t.id = l.tenant_id
        LEFT JOIN dbo.rent_payments rp
            ON rp.lease_id = l.id
        {where_sql}
        GROUP BY
            u.id, u.complex_name, u.unit_number, u.floor, u.unit_type,
            u.area_sqm, u.build_year, u.has_parking, u.postal_code, u.estimated_price_per_sqm,
            l.id, l.status, l.start_date_jalali, l.end_date_jalali, l.due_day,
            l.deposit_toman, l.monthly_rent_toman, l.prior_debt_toman,
            t.id, t.full_name, t.phone
        ORDER BY u.complex_name ASC, u.unit_number ASC
        """,
        params,
    )


@router.get("/{unit_id}")
def get_unit_detail(
    unit_id: int,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    unit = db.fetch_one(conn, "SELECT * FROM dbo.units WHERE id = ?", (unit_id,))
    if unit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found")

    active_lease = db.fetch_one(
        conn,
        """
        SELECT TOP 1 *
        FROM dbo.leases
        WHERE unit_id = ?
        ORDER BY CASE WHEN status IN (N'active', N'legal') THEN 0 ELSE 1 END, id DESC
        """,
        (unit_id,),
    )

    tenant = None
    rent_payments: list[dict[str, Any]] = []
    if active_lease is not None:
        tenant = db.fetch_one(
            conn,
            "SELECT * FROM dbo.tenants WHERE id = ?",
            (active_lease["tenant_id"],),
        )
        rent_payments = db.fetch_all(
            conn,
            """
            SELECT *
            FROM dbo.rent_payments
            WHERE lease_id = ?
            ORDER BY month_index ASC
            """,
            (active_lease["id"],),
        )

    municipal_fees = db.fetch_all(
        conn,
        "SELECT * FROM dbo.municipal_fees WHERE unit_id = ? ORDER BY id DESC",
        (unit_id,),
    )

    legal_cases = db.fetch_all(
        conn,
        """
        SELECT lc.*
        FROM dbo.legal_cases lc
        JOIN dbo.leases l ON l.id = lc.lease_id
        WHERE l.unit_id = ?
        ORDER BY lc.id DESC
        """,
        (unit_id,),
    )

    lease_history = db.fetch_all(
        conn,
        """
        SELECT
            l.*,
            t.full_name AS tenant_name,
            COALESCE(l.prior_debt_toman, 0) + COALESCE(
                (SELECT SUM(rp.shortfall_toman) FROM dbo.rent_payments rp WHERE rp.lease_id = l.id),
                0
            ) AS total_arrears_toman
        FROM dbo.leases l
        JOIN dbo.tenants t ON t.id = l.tenant_id
        WHERE l.unit_id = ? AND l.status IN (N'renewed', N'vacated')
        ORDER BY l.id DESC
        """,
        (unit_id,),
    )

    follow_up_notes = db.fetch_all(
        conn,
        """
        SELECT *
        FROM dbo.follow_up_notes
        WHERE unit_id = ?
        ORDER BY note_date_jalali DESC, id DESC
        """,
        (unit_id,),
    )

    return {
        "unit": unit,
        "active_lease": active_lease,
        "tenant": tenant,
        "rent_payments": rent_payments,
        "municipal_fees": municipal_fees,
        "legal_cases": legal_cases,
        "follow_up_notes": follow_up_notes,
        "lease_history": lease_history,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_unit(
    payload: UnitCreate,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO dbo.units (
                complex_name, unit_number, floor, unit_type, area_sqm, build_year,
                has_parking, postal_code, electricity_id, water_id, gas_id,
                phone_line, estimated_price_per_sqm, notes
            )
            OUTPUT INSERTED.id
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                normalize_persian(payload.complex_name),
                normalize_persian(payload.unit_number),
                normalize_persian(payload.floor),
                normalize_persian(payload.unit_type),
                payload.area_sqm,
                payload.build_year,
                1 if payload.has_parking else 0,
                normalize_persian(payload.postal_code),
                normalize_persian(payload.electricity_id),
                normalize_persian(payload.water_id),
                normalize_persian(payload.gas_id),
                normalize_persian(payload.phone_line),
                payload.estimated_price_per_sqm,
                normalize_persian(payload.notes),
            ),
        )
        new_id = int(cursor.fetchone()[0])
        conn.commit()
    except pyodbc.IntegrityError as err:
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A unit with this complex_name and unit_number already exists",
        ) from err
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()

    return db.fetch_one(conn, "SELECT * FROM dbo.units WHERE id = ?", (new_id,)) or {}


@router.patch("/{unit_id}")
def update_unit(
    unit_id: int,
    payload: UnitUpdate,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(conn, "SELECT id FROM dbo.units WHERE id = ?", (unit_id,))
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found")

    updates = payload.model_dump(exclude_unset=True)
    if "has_parking" in updates and updates["has_parking"] is not None:
        updates["has_parking"] = 1 if updates["has_parking"] else 0

    try:
        apply_partial_update(
            conn,
            table_name="units",
            record_id=unit_id,
            updates=updates,
            allowed_columns=UNIT_UPDATABLE_COLUMNS,
            text_columns=UNIT_TEXT_COLUMNS,
        )
        conn.commit()
    except pyodbc.IntegrityError as err:
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A unit with this complex_name and unit_number already exists",
        ) from err
    except Exception:
        conn.rollback()
        raise

    return db.fetch_one(conn, "SELECT * FROM dbo.units WHERE id = ?", (unit_id,)) or {}


@router.delete("/{unit_id}")
def delete_unit(
    unit_id: int,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(conn, "SELECT id FROM dbo.units WHERE id = ?", (unit_id,))
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found")

    refs = db.fetch_one(
        conn,
        """
        SELECT
            (SELECT COUNT(*) FROM dbo.leases WHERE unit_id = ?) AS leases_count,
            (SELECT COUNT(*) FROM dbo.municipal_fees WHERE unit_id = ?) AS fees_count,
            (SELECT COUNT(*) FROM dbo.follow_up_notes WHERE unit_id = ?) AS notes_count
        """,
        (unit_id, unit_id, unit_id),
    )
    if refs and (
        int(refs["leases_count"]) > 0
        or int(refs["fees_count"]) > 0
        or int(refs["notes_count"]) > 0
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete unit with existing leases, municipal fees, or follow-up notes",
        )

    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM dbo.units WHERE id = ?", (unit_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()

    return {"deleted": True, "unit_id": unit_id}


class FollowUpNoteCreate(BaseModel):
    lease_id: int | None = None
    note_date_jalali: str = Field(..., min_length=1, max_length=20)
    category: Literal["تماس", "پیام", "بازدید", "تذکر", "سایر"]
    content: str = Field(..., min_length=1)


class MunicipalFeeCreate(BaseModel):
    fee_type: str = Field(..., min_length=1, max_length=100)
    jalali_year: str = Field(..., min_length=1, max_length=30)
    amount_toman: int = Field(..., ge=0)
    status: str = Field(default="در انتظار پرداخت", min_length=1, max_length=50)
    paid_date_jalali: str | None = Field(default=None, max_length=20)
    notes: str | None = None


class MunicipalFeeUpdate(BaseModel):
    fee_type: str | None = Field(default=None, min_length=1, max_length=100)
    jalali_year: str | None = Field(default=None, min_length=1, max_length=30)
    amount_toman: int | None = Field(default=None, ge=0)
    status: str | None = Field(default=None, min_length=1, max_length=50)
    paid_date_jalali: str | None = Field(default=None, max_length=20)
    notes: str | None = None


FEE_UPDATABLE_COLUMNS = {"fee_type", "jalali_year", "amount_toman", "status", "paid_date_jalali", "notes"}
FEE_TEXT_COLUMNS = {"fee_type", "jalali_year", "status", "paid_date_jalali", "notes"}


@router.get("/{unit_id}/notes")
def list_unit_notes(
    unit_id: int,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> list[dict[str, Any]]:
    existing = db.fetch_one(conn, "SELECT id FROM dbo.units WHERE id = ?", (unit_id,))
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found")
    return db.fetch_all(
        conn,
        """
        SELECT *
        FROM dbo.follow_up_notes
        WHERE unit_id = ?
        ORDER BY note_date_jalali DESC, id DESC
        """,
        (unit_id,),
    )


@router.post("/{unit_id}/notes", status_code=status.HTTP_201_CREATED)
def create_unit_note(
    unit_id: int,
    payload: FollowUpNoteCreate,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(conn, "SELECT id FROM dbo.units WHERE id = ?", (unit_id,))
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found")

    if payload.lease_id is not None:
        lease = db.fetch_one(
            conn,
            "SELECT id FROM dbo.leases WHERE id = ? AND unit_id = ?",
            (payload.lease_id, unit_id),
        )
        if lease is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lease not found for unit")

    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO dbo.follow_up_notes (
                unit_id, lease_id, note_date_jalali, category, content
            )
            OUTPUT INSERTED.id
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                unit_id,
                payload.lease_id,
                normalize_persian(payload.note_date_jalali),
                normalize_persian(payload.category),
                normalize_persian(payload.content),
            ),
        )
        new_id = int(cursor.fetchone()[0])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()

    return db.fetch_one(conn, "SELECT * FROM dbo.follow_up_notes WHERE id = ?", (new_id,)) or {}


@router.delete("/{unit_id}/notes/{note_id}")
def delete_unit_note(
    unit_id: int,
    note_id: int,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(
        conn,
        "SELECT id FROM dbo.follow_up_notes WHERE id = ? AND unit_id = ?",
        (note_id, unit_id),
    )
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Follow-up note not found")

    cursor = conn.cursor()
    try:
        cursor.execute(
            "DELETE FROM dbo.follow_up_notes WHERE id = ? AND unit_id = ?",
            (note_id, unit_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()

    return {"deleted": True, "note_id": note_id}


@router.post("/{unit_id}/municipal-fees", status_code=status.HTTP_201_CREATED)
def create_municipal_fee(
    unit_id: int,
    payload: MunicipalFeeCreate,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(conn, "SELECT id FROM dbo.units WHERE id = ?", (unit_id,))
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found")

    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO dbo.municipal_fees (
                unit_id, fee_type, jalali_year, amount_toman, status, paid_date_jalali, notes
            )
            OUTPUT INSERTED.id
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                unit_id,
                normalize_persian(payload.fee_type),
                normalize_persian(payload.jalali_year),
                payload.amount_toman,
                normalize_persian(payload.status),
                normalize_persian(payload.paid_date_jalali),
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

    return db.fetch_one(conn, "SELECT * FROM dbo.municipal_fees WHERE id = ?", (new_id,)) or {}


@router.patch("/{unit_id}/municipal-fees/{fee_id}")
def update_municipal_fee(
    unit_id: int,
    fee_id: int,
    payload: MunicipalFeeUpdate,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(
        conn,
        "SELECT id FROM dbo.municipal_fees WHERE id = ? AND unit_id = ?",
        (fee_id, unit_id),
    )
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Municipal fee not found")

    updates = payload.model_dump(exclude_unset=True)
    try:
        apply_partial_update(
            conn,
            table_name="municipal_fees",
            record_id=fee_id,
            updates=updates,
            allowed_columns=FEE_UPDATABLE_COLUMNS,
            text_columns=FEE_TEXT_COLUMNS,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return db.fetch_one(conn, "SELECT * FROM dbo.municipal_fees WHERE id = ?", (fee_id,)) or {}


@router.delete("/{unit_id}/municipal-fees/{fee_id}")
def delete_municipal_fee(
    unit_id: int,
    fee_id: int,
    conn: pyodbc.Connection = Depends(db.get_db_dep),
) -> dict[str, Any]:
    existing = db.fetch_one(
        conn,
        "SELECT id FROM dbo.municipal_fees WHERE id = ? AND unit_id = ?",
        (fee_id, unit_id),
    )
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Municipal fee not found")

    cursor = conn.cursor()
    try:
        cursor.execute(
            "DELETE FROM dbo.municipal_fees WHERE id = ? AND unit_id = ?",
            (fee_id, unit_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()

    return {"deleted": True, "fee_id": fee_id}
