"""Dashboard KPI summary and attention alerts (`/api/dashboard/...`)."""

from __future__ import annotations

from typing import Any

import pyodbc
from fastapi import APIRouter, Depends

import db
from security import get_current_owner

router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"],
    dependencies=[Depends(get_current_owner)],
)


@router.get("/summary")
def get_dashboard_summary(conn: pyodbc.Connection = Depends(db.get_db_dep)) -> dict[str, Any]:
    kpis = db.fetch_one(
        conn,
        """
        SELECT
            (SELECT COUNT(*) FROM dbo.units) AS total_units,
            (SELECT COUNT(*) FROM dbo.leases WHERE status IN (N'active', N'legal')) AS active_leases,
            COALESCE((SELECT SUM(deposit_toman) FROM dbo.leases WHERE status IN (N'active', N'legal')), 0)
                AS total_deposits_toman,
            COALESCE((SELECT SUM(monthly_rent_toman) FROM dbo.leases WHERE status IN (N'active', N'legal')), 0)
                AS total_monthly_rent_toman,
            COALESCE((SELECT SUM(prior_debt_toman) FROM dbo.leases WHERE status IN (N'active', N'legal')), 0)
              + COALESCE((
                    SELECT SUM(rp.shortfall_toman)
                    FROM dbo.rent_payments rp
                    JOIN dbo.leases l ON l.id = rp.lease_id
                    WHERE l.status IN (N'active', N'legal')
                ), 0) AS total_arrears_toman,
            COALESCE((
                SELECT COUNT(*)
                FROM dbo.rent_payments rp
                JOIN dbo.leases l ON l.id = rp.lease_id
                WHERE l.status IN (N'active', N'legal')
                  AND rp.status = N'پرداخت‌نشده'
            ), 0) AS unpaid_months_count,
            COALESCE((
                SELECT COUNT(*)
                FROM dbo.leases
                WHERE status IN (N'active', N'legal')
                  AND DATEDIFF(DAY, CAST(GETDATE() AS DATE), end_date_gregorian) <= 60
            ), 0) AS expiring_soon_count
        """,
    )

    overdue_leases = db.fetch_all(
        conn,
        """
        SELECT
            l.id AS lease_id,
            u.id AS unit_id,
            u.complex_name,
            u.unit_number,
            t.full_name AS tenant_name,
            t.phone AS tenant_phone,
            l.status AS lease_status,
            l.monthly_rent_toman,
            l.prior_debt_toman,
            SUM(CASE WHEN rp.status = N'پرداخت‌نشده' THEN 1 ELSE 0 END) AS unpaid_months,
            SUM(CASE WHEN rp.status = N'پرداخت‌ناقص' THEN 1 ELSE 0 END) AS partial_months,
            l.prior_debt_toman + COALESCE(SUM(rp.shortfall_toman), 0) AS total_arrears_toman
        FROM dbo.leases l
        JOIN dbo.units u ON u.id = l.unit_id
        JOIN dbo.tenants t ON t.id = l.tenant_id
        LEFT JOIN dbo.rent_payments rp ON rp.lease_id = l.id
        WHERE l.status IN (N'active', N'legal')
        GROUP BY
            l.id, u.id, u.complex_name, u.unit_number, t.full_name, t.phone,
            l.status, l.monthly_rent_toman, l.prior_debt_toman
        HAVING l.prior_debt_toman + COALESCE(SUM(rp.shortfall_toman), 0) > 0
        ORDER BY total_arrears_toman DESC
        """,
    )

    expiring_leases = db.fetch_all(
        conn,
        """
        SELECT
            l.id AS lease_id,
            u.id AS unit_id,
            u.complex_name,
            u.unit_number,
            t.full_name AS tenant_name,
            t.phone AS tenant_phone,
            l.status AS lease_status,
            l.end_date_jalali,
            l.end_date_gregorian,
            DATEDIFF(DAY, CAST(GETDATE() AS DATE), l.end_date_gregorian) AS days_remaining,
            l.deposit_toman,
            l.monthly_rent_toman
        FROM dbo.leases l
        JOIN dbo.units u ON u.id = l.unit_id
        JOIN dbo.tenants t ON t.id = l.tenant_id
        WHERE l.status IN (N'active', N'legal')
          AND DATEDIFF(DAY, CAST(GETDATE() AS DATE), l.end_date_gregorian) <= 60
        ORDER BY days_remaining ASC
        """,
    )

    active_legal_cases = db.fetch_all(
        conn,
        """
        SELECT
            lc.id AS case_id,
            lc.lease_id,
            u.id AS unit_id,
            u.complex_name,
            u.unit_number,
            t.full_name AS tenant_name,
            lc.case_type,
            lc.notice_number,
            lc.lawsuit_tracking_code,
            lc.court_name,
            lc.claimed_amount_toman,
            lc.status AS legal_status,
            lc.notes
        FROM dbo.legal_cases lc
        JOIN dbo.leases l ON l.id = lc.lease_id
        JOIN dbo.units u ON u.id = l.unit_id
        JOIN dbo.tenants t ON t.id = l.tenant_id
        WHERE lc.status NOT IN (N'closed', N'settled', N'dismissed')
        ORDER BY lc.id ASC
        """,
    )

    return {
        **(kpis or {}),
        "needs_attention": {
            "overdue_leases": overdue_leases,
            "expiring_leases": expiring_leases,
            "active_legal_cases": active_legal_cases,
        },
    }
