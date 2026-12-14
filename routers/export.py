"""In-memory RTL Persian Excel export endpoint (`/api/export/excel`)."""

from __future__ import annotations

import io
from typing import Any

import openpyxl
import pyodbc
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from openpyxl.styles import Alignment, Font, PatternFill

import db
from security import get_current_owner

router = APIRouter(
    prefix="/export",
    tags=["Export"],
    dependencies=[Depends(get_current_owner)],
)

HEADER_FILL = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
HEADER_FONT = Font(bold=True, color="FFFFFF")
RTL_ALIGN = Alignment(horizontal="right", vertical="center")


def _style_sheet(ws: Any, headers: list[str], rows: list[list[Any]]) -> None:
    ws.sheet_view.rightToLeft = True
    ws.append(headers)
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = RTL_ALIGN

    for row_vals in rows:
        ws.append(row_vals)

    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = RTL_ALIGN

    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 14), 45)


def build_portfolio_workbook(conn: pyodbc.Connection) -> openpyxl.Workbook:
    """Build the 4-sheet RTL Persian Excel portfolio workbook."""
    wb = openpyxl.Workbook()

    # 1. Summary sheet
    ws_summary = wb.active
    ws_summary.title = "خلاصه داشبورد"
    summary_row = db.fetch_one(
        conn,
        """
        SELECT
            (SELECT COUNT(*) FROM dbo.units) AS total_units,
            (SELECT COUNT(*) FROM dbo.leases WHERE status IN (N'active', N'legal')) AS active_leases,
            COALESCE((SELECT SUM(deposit_toman) FROM dbo.leases WHERE status IN (N'active', N'legal')), 0) AS deposits,
            COALESCE((SELECT SUM(monthly_rent_toman) FROM dbo.leases WHERE status IN (N'active', N'legal')), 0)
                AS monthly_rent,
            COALESCE((SELECT SUM(prior_debt_toman) FROM dbo.leases WHERE status IN (N'active', N'legal')), 0)
              + COALESCE((
                    SELECT SUM(rp.shortfall_toman)
                    FROM dbo.rent_payments rp
                    JOIN dbo.leases l ON l.id = rp.lease_id
                    WHERE l.status IN (N'active', N'legal')
                ), 0) AS total_arrears
        """,
    ) or {}
    _style_sheet(
        ws_summary,
        ["شاخص", "مقدار"],
        [
            ["تعداد کل واحدها", summary_row.get("total_units", 0)],
            ["تعداد قراردادهای فعال/حقوقی", summary_row.get("active_leases", 0)],
            ["مجموع رهن و ودیعه (تومان)", summary_row.get("deposits", 0)],
            ["جمع اجاره ماهانه (تومان)", summary_row.get("monthly_rent", 0)],
            ["جمع کل بدهی معوق (تومان)", summary_row.get("total_arrears", 0)],
        ],
    )

    # 2. Units & Leases sheet
    ws_units = wb.create_sheet("واحدها و قراردادها")
    unit_rows = db.fetch_all(
        conn,
        """
        SELECT
            u.complex_name, u.unit_number, u.floor, u.unit_type, u.area_sqm,
            t.full_name, t.phone, l.status, l.start_date_jalali, l.end_date_jalali,
            l.deposit_toman, l.monthly_rent_toman,
            COALESCE(l.prior_debt_toman, 0) + COALESCE(SUM(rp.shortfall_toman), 0) AS total_arrears_toman
        FROM dbo.units u
        LEFT JOIN dbo.leases l ON l.unit_id = u.id AND l.status IN (N'active', N'legal')
        LEFT JOIN dbo.tenants t ON t.id = l.tenant_id
        LEFT JOIN dbo.rent_payments rp ON rp.lease_id = l.id
        GROUP BY
            u.complex_name, u.unit_number, u.floor, u.unit_type, u.area_sqm,
            t.full_name, t.phone, l.status, l.start_date_jalali, l.end_date_jalali,
            l.deposit_toman, l.monthly_rent_toman, l.prior_debt_toman
        ORDER BY u.complex_name, u.unit_number
        """,
    )
    _style_sheet(
        ws_units,
        [
            "مجتمع", "شماره واحد", "طبقه", "کاربری", "متراژ",
            "نام مستاجر", "تلفن", "وضعیت قرارداد", "شروع", "پایان",
            "رهن (تومان)", "اجاره ماهانه (تومان)", "بدهی معوق (تومان)",
        ],
        [
            [
                r["complex_name"], r["unit_number"], r["floor"], r["unit_type"],
                float(r["area_sqm"]) if r["area_sqm"] is not None else None,
                r["full_name"], r["phone"], r["status"], r["start_date_jalali"], r["end_date_jalali"],
                r["deposit_toman"], r["monthly_rent_toman"], r["total_arrears_toman"],
            ]
            for r in unit_rows
        ],
    )

    # 3. 12-Month Payments sheet
    ws_payments = wb.create_sheet("پرداخت‌های ۱۲ ماهه")
    pay_rows = db.fetch_all(
        conn,
        """
        SELECT
            u.complex_name, u.unit_number, t.full_name,
            rp.month_index, rp.jalali_month_label,
            rp.expected_amount_toman, rp.paid_amount_toman, rp.shortfall_toman,
            rp.status, rp.paid_date_jalali, rp.notes
        FROM dbo.rent_payments rp
        JOIN dbo.leases l ON l.id = rp.lease_id
        JOIN dbo.units u ON u.id = l.unit_id
        JOIN dbo.tenants t ON t.id = l.tenant_id
        ORDER BY u.complex_name, u.unit_number, rp.month_index
        """,
    )
    _style_sheet(
        ws_payments,
        [
            "مجتمع", "واحد", "مستاجر", "ردیف ماه", "ماه شمسی",
            "مبلغ مورد انتظار", "پرداخت‌شده", "کسری", "وضعیت", "تاریخ پرداخت", "توضیحات",
        ],
        [
            [
                r["complex_name"], r["unit_number"], r["full_name"],
                r["month_index"], r["jalali_month_label"],
                r["expected_amount_toman"], r["paid_amount_toman"], r["shortfall_toman"],
                r["status"], r["paid_date_jalali"], r["notes"],
            ]
            for r in pay_rows
        ],
    )

    # 4. Legal Cases sheet
    ws_legal = wb.create_sheet("پرونده‌های حقوقی")
    legal_rows = db.fetch_all(
        conn,
        """
        SELECT
            u.complex_name, u.unit_number, t.full_name,
            lc.case_type, lc.notice_number, lc.notice_date_jalali,
            lc.lawsuit_tracking_code, lc.court_name, lc.branch_number,
            lc.case_number, lc.claimed_amount_toman, lc.status, lc.notes
        FROM dbo.legal_cases lc
        JOIN dbo.leases l ON l.id = lc.lease_id
        JOIN dbo.units u ON u.id = l.unit_id
        JOIN dbo.tenants t ON t.id = l.tenant_id
        ORDER BY lc.id
        """,
    )
    _style_sheet(
        ws_legal,
        [
            "مجتمع", "واحد", "مستاجر", "نوع پرونده", "شماره اظهارنامه",
            "تاریخ اظهارنامه", "کد رهگیری دادخواست", "دادگاه", "شعبه",
            "شماره پرونده", "خواسته (تومان)", "وضعیت", "یادداشت",
        ],
        [
            [
                r["complex_name"], r["unit_number"], r["full_name"],
                r["case_type"], r["notice_number"], r["notice_date_jalali"],
                r["lawsuit_tracking_code"], r["court_name"], r["branch_number"],
                r["case_number"], r["claimed_amount_toman"], r["status"], r["notes"],
            ]
            for r in legal_rows
        ],
    )

    return wb


@router.get("/excel")
def export_portfolio_excel(conn: pyodbc.Connection = Depends(db.get_db_dep)) -> StreamingResponse:
    wb = build_portfolio_workbook(conn)
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="property_portfolio_export.xlsx"'},
    )
