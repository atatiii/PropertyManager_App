"""Idempotent fictional demo seeder for PropertyManager_App (public GitHub safe).

Populates realistic fictional Persian commercial/office property data:
- 2 fictional complexes, 6 fictional units & tenants (synthetic phones 09120000001-09120000006)
- 6 leases (5 active, 1 legal) with 12-month Jalali/Gregorian rent schedules
- Sample paid, partial, unpaid, and upcoming months
- 1 fictional legal case and 3 sample municipal fee records

Warning: Resets all 6 tables before inserting demo records so repeated runs are idempotent.
"""

from __future__ import annotations

import datetime
import sys
from typing import Any

import jdatetime

import db

PERSIAN_MONTHS = [
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
]


def normalize_persian(value: str | None) -> str | None:
    if value is None:
        return None
    return value.replace("\u064a", "\u06cc").replace("\u0643", "\u06a9").strip()


def jalali_to_gregorian(jalali_str: str) -> datetime.date:
    y, m, d = (int(part) for part in jalali_str.split("/"))
    return jdatetime.date(y, m, d).togregorian()


def month_due_date(start_jalali: str, month_index: int, due_day: int) -> tuple[str, datetime.date]:
    y, m, _ = (int(part) for part in start_jalali.split("/"))
    total_m = (m - 1) + month_index
    target_y = y + (total_m // 12)
    target_m = (total_m % 12) + 1
    is_leap = jdatetime.date(target_y, 1, 1).isleap()
    max_day = 31 if target_m <= 6 else (30 if target_m <= 11 else (30 if is_leap else 29))
    clamped_day = min(due_day, max_day)
    label = f"{PERSIAN_MONTHS[target_m - 1]} {target_y}"
    greg = jdatetime.date(target_y, target_m, clamped_day).togregorian()
    return label, greg


DEMO_RECORDS: list[dict[str, Any]] = [
    {
        "unit": {
            "complex_name": "مجتمع تجاری آفتاب",
            "unit_number": "101",
            "floor": "1",
            "unit_type": "تجاری (لوازم التحریر)",
            "area_sqm": 28.0,
            "build_year": 1394,
            "has_parking": True,
            "postal_code": "1415510101",
            "electricity_id": "9001000001",
            "water_id": "8001000001",
            "gas_id": "7001000001",
            "phone_line": "02188000101",
            "estimated_price_per_sqm": 120000000,
            "notes": "واحد نمونه تجاری در طبقه اول",
        },
        "tenant": {
            "full_name": "آرش رادمنش",
            "father_name": "کامبیز",
            "national_id": "0010000001",
            "phone": "09120000001",
            "reliability_notes": "خوش‌حساب و منظم در پرداخت",
        },
        "lease": {
            "start_date_jalali": "1405/01/15",
            "end_date_jalali": "1406/01/15",
            "due_day": 15,
            "deposit_toman": 150000000,
            "monthly_rent_toman": 18000000,
            "prior_debt_toman": 0,
            "status": "active",
            "notes": "قرارداد یک‌ساله نمونه",
        },
        "paid_months": 8,
        "partial_month": None,
        "unpaid_months": [],
    },
    {
        "unit": {
            "complex_name": "مجتمع تجاری آفتاب",
            "unit_number": "102",
            "floor": "1",
            "unit_type": "تجاری (پوشاک)",
            "area_sqm": 22.0,
            "build_year": 1394,
            "has_parking": False,
            "postal_code": "1415510102",
            "electricity_id": "9001000002",
            "water_id": None,
            "gas_id": None,
            "phone_line": None,
            "estimated_price_per_sqm": 115000000,
            "notes": "انشعابات آب و گاز مشاع",
        },
        "tenant": {
            "full_name": "سارا فرهادی",
            "father_name": "مجید",
            "national_id": "0010000002",
            "phone": "09120000002",
            "reliability_notes": "دارای کسری جزئی در یک ماه",
        },
        "lease": {
            "start_date_jalali": "1405/03/01",
            "end_date_jalali": "1406/03/01",
            "due_day": 1,
            "deposit_toman": 120000000,
            "monthly_rent_toman": 15000000,
            "prior_debt_toman": 3000000,
            "status": "active",
            "notes": "۳ میلیون تومان مانده از دوره قبل",
        },
        "paid_months": 5,
        "partial_month": (6, 5000000),
        "unpaid_months": [],
    },
    {
        "unit": {
            "complex_name": "مجتمع تجاری آفتاب",
            "unit_number": "204",
            "floor": "2",
            "unit_type": "تجاری (خدمات موبایل)",
            "area_sqm": 18.0,
            "build_year": 1394,
            "has_parking": False,
            "postal_code": None,
            "electricity_id": None,
            "water_id": None,
            "gas_id": None,
            "phone_line": None,
            "estimated_price_per_sqm": None,
            "notes": "کد پستی و انشعابات نیاز به تکمیل دارد",
        },
        "tenant": {
            "full_name": "بهرام نادری",
            "father_name": "حسین",
            "national_id": "0010000003",
            "phone": "09120000003",
            "reliability_notes": "دو ماه تاخیر در پرداخت اجاره",
        },
        "lease": {
            "start_date_jalali": "1405/02/10",
            "end_date_jalali": "1406/02/10",
            "due_day": 10,
            "deposit_toman": 80000000,
            "monthly_rent_toman": 11000000,
            "prior_debt_toman": 0,
            "status": "active",
            "notes": "پیگیری پرداخت دو ماه معوق",
        },
        "paid_months": 5,
        "partial_month": None,
        "unpaid_months": [6, 7],
    },
    {
        "unit": {
            "complex_name": "برج اداری سپهر",
            "unit_number": "301",
            "floor": "3",
            "unit_type": "اداری (مهندسی)",
            "area_sqm": None,
            "build_year": 1398,
            "has_parking": True,
            "postal_code": "1415530301",
            "electricity_id": "9002000301",
            "water_id": "8002000301",
            "gas_id": "7002000301",
            "phone_line": "02188000301",
            "estimated_price_per_sqm": 160000000,
            "notes": "متراژ دقیق پس از تایید سند ثبت می‌شود",
        },
        "tenant": {
            "full_name": "نگین کاظمی",
            "father_name": "رضا",
            "national_id": "0010000004",
            "phone": "09120000004",
            "reliability_notes": "تسویه کامل تا تاریخ امروز",
        },
        "lease": {
            "start_date_jalali": "1405/05/01",
            "end_date_jalali": "1406/05/01",
            "due_day": 1,
            "deposit_toman": 250000000,
            "monthly_rent_toman": 22000000,
            "prior_debt_toman": 0,
            "status": "active",
            "notes": "واحد اداری با پارکینگ اختصاصی",
        },
        "paid_months": 4,
        "partial_month": None,
        "unpaid_months": [],
    },
    {
        "unit": {
            "complex_name": "برج اداری سپهر",
            "unit_number": "402",
            "floor": "4",
            "unit_type": "اداری (حسابداری)",
            "area_sqm": 65.0,
            "build_year": 1398,
            "has_parking": True,
            "postal_code": "1415540402",
            "electricity_id": "9002000402",
            "water_id": "8002000402",
            "gas_id": "7002000402",
            "phone_line": "02188000402",
            "estimated_price_per_sqm": 165000000,
            "notes": "قرارداد نزدیک به سررسید تمدید",
        },
        "tenant": {
            "full_name": "کامران شریفی",
            "father_name": "احمد",
            "national_id": "0010000005",
            "phone": "09120000005",
            "reliability_notes": "یک ماه معوق اخیر",
        },
        "lease": {
            "start_date_jalali": "1404/10/20",
            "end_date_jalali": "1405/10/20",
            "due_day": 20,
            "deposit_toman": 200000000,
            "monthly_rent_toman": 19000000,
            "prior_debt_toman": 0,
            "status": "active",
            "notes": "در آستانه پایان قرارداد",
        },
        "paid_months": 9,
        "partial_month": None,
        "unpaid_months": [10],
    },
    {
        "unit": {
            "complex_name": "برج اداری سپهر",
            "unit_number": "505",
            "floor": "5",
            "unit_type": "تجاری (انباری)",
            "area_sqm": 16.0,
            "build_year": 1398,
            "has_parking": False,
            "postal_code": None,
            "electricity_id": None,
            "water_id": None,
            "gas_id": None,
            "phone_line": None,
            "estimated_price_per_sqm": 95000000,
            "notes": "واحد نمونه در وضعیت پیگیری قضایی",
        },
        "tenant": {
            "full_name": "پیمان افشار",
            "father_name": "فریدون",
            "national_id": "0010000006",
            "phone": "09120000006",
            "reliability_notes": "عدم پرداخت مستمر؛ ارجاع به پرونده قضایی",
        },
        "lease": {
            "start_date_jalali": "1404/11/01",
            "end_date_jalali": "1405/11/01",
            "due_day": 1,
            "deposit_toman": 30000000,
            "monthly_rent_toman": 6000000,
            "prior_debt_toman": 0,
            "status": "legal",
            "contract_type": "عادی با دو شاهد",
            "has_sarghofli": False,
            "daily_eviction_penalty_toman": 500000,
            "notes": "پرونده مطالبه اجور معوقه در جریان است",
        },
        "paid_months": 4,
        "partial_month": None,
        "unpaid_months": [5, 6, 7, 8, 9],
    },
]


def reset_tables(cursor: Any) -> None:
    for table in (
        "follow_up_notes",
        "legal_events",
        "rent_payments",
        "legal_cases",
        "municipal_fees",
        "leases",
        "tenants",
        "units",
    ):
        cursor.execute(f"DELETE FROM dbo.{table};")
        cursor.execute(f"DBCC CHECKIDENT ('dbo.{table}', RESEED, 0);")


def seed_demo() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    with db.get_db() as conn:
        cur = conn.cursor()
        reset_tables(cur)

        legal_lease_id: int | None = None
        unit_ids: list[int] = []
        lease_ids: list[int] = []

        for item in DEMO_RECORDS:
            u = item["unit"]
            cur.execute(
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
                    normalize_persian(u["complex_name"]),
                    normalize_persian(u["unit_number"]),
                    normalize_persian(u["floor"]),
                    normalize_persian(u["unit_type"]),
                    u["area_sqm"],
                    u["build_year"],
                    1 if u["has_parking"] else 0,
                    normalize_persian(u["postal_code"]),
                    normalize_persian(u["electricity_id"]),
                    normalize_persian(u["water_id"]),
                    normalize_persian(u["gas_id"]),
                    normalize_persian(u["phone_line"]),
                    u["estimated_price_per_sqm"],
                    normalize_persian(u["notes"]),
                ),
            )
            unit_id = int(cur.fetchone()[0])
            unit_ids.append(unit_id)

            t = item["tenant"]
            cur.execute(
                """
                INSERT INTO dbo.tenants (full_name, father_name, national_id, phone, reliability_notes)
                OUTPUT INSERTED.id
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    normalize_persian(t["full_name"]),
                    normalize_persian(t["father_name"]),
                    normalize_persian(t["national_id"]),
                    normalize_persian(t["phone"]),
                    normalize_persian(t["reliability_notes"]),
                ),
            )
            tenant_id = int(cur.fetchone()[0])

            lease = item["lease"]
            cur.execute(
                """
                INSERT INTO dbo.leases (
                    unit_id, tenant_id, start_date_jalali, end_date_jalali,
                    start_date_gregorian, end_date_gregorian, due_day,
                    deposit_toman, monthly_rent_toman, prior_debt_toman,
                    status, contract_type, has_sarghofli, daily_eviction_penalty_toman,
                    contract_file_path, notes
                )
                OUTPUT INSERTED.id
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    unit_id,
                    tenant_id,
                    lease["start_date_jalali"],
                    lease["end_date_jalali"],
                    jalali_to_gregorian(lease["start_date_jalali"]),
                    jalali_to_gregorian(lease["end_date_jalali"]),
                    lease["due_day"],
                    lease["deposit_toman"],
                    lease["monthly_rent_toman"],
                    lease["prior_debt_toman"],
                    lease["status"],
                    normalize_persian(lease.get("contract_type", "رسمی / کدرهگیری")),
                    1 if lease.get("has_sarghofli", False) else 0,
                    int(lease.get("daily_eviction_penalty_toman", 0)),
                    None,
                    normalize_persian(lease["notes"]),
                ),
            )
            lease_id = int(cur.fetchone()[0])
            lease_ids.append(lease_id)
            if lease["status"] == "legal":
                legal_lease_id = lease_id

            rent = lease["monthly_rent_toman"]
            partial_idx, partial_shortfall = item["partial_month"] if item["partial_month"] else (None, 0)
            unpaid_set = set(item["unpaid_months"])

            for m_idx in range(1, 13):
                label, due_greg = month_due_date(lease["start_date_jalali"], m_idx, lease["due_day"])
                if m_idx <= item["paid_months"]:
                    status = "پرداخت‌شده"
                    paid = rent
                    shortfall = 0
                elif m_idx == partial_idx:
                    status = "پرداخت‌ناقص"
                    shortfall = partial_shortfall
                    paid = rent - shortfall
                elif m_idx in unpaid_set:
                    status = "پرداخت‌نشده"
                    paid = 0
                    shortfall = rent
                else:
                    status = "در انتظار سررسید"
                    paid = 0
                    shortfall = 0

                cur.execute(
                    """
                    INSERT INTO dbo.rent_payments (
                        lease_id, month_index, jalali_month_label, due_date_gregorian,
                        expected_amount_toman, paid_amount_toman, shortfall_toman,
                        status, paid_date_jalali, receipt_file_path, notes
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        lease_id,
                        m_idx,
                        normalize_persian(label),
                        due_greg,
                        rent,
                        paid,
                        shortfall,
                        normalize_persian(status),
                        None,
                        None,
                        None,
                    ),
                )

        if legal_lease_id is not None:
            cur.execute(
                """
                INSERT INTO dbo.legal_cases (
                    lease_id, case_type, notice_number, notice_date_jalali,
                    notice_served_date_jalali, lawsuit_tracking_code, court_name,
                    branch_number, case_number, claimed_amount_toman,
                    probable_damages_deposit_toman, probable_damages_refunded, status, notes
                )
                OUTPUT INSERTED.id
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    legal_lease_id,
                    normalize_persian("مطالبه اجور معوقه و تخلیه"),
                    "1405000000000001",
                    "1405/08/10",
                    "1405/08/12",
                    "1405000000000002",
                    normalize_persian("دادگاه صلح نمونه"),
                    None,
                    None,
                    30000000,
                    3000000,
                    0,
                    "awaiting_branch",
                    normalize_persian("پرونده نمونه جهت تست بخش حقوقی و پیگیری تامین خواسته"),
                ),
            )
            legal_case_id = int(cur.fetchone()[0])
            demo_events = [
                (
                    "1405/08/10",
                    "ارسال اظهارنامه",
                    "ثبت اظهارنامه رسمی مطالبه اجاره",
                    "ارسال از طریق دفتر خدمات الکترونیک قضایی",
                ),
                (
                    "1405/08/12",
                    "ابلاغ اظهارنامه (مبنای ماده ۵۲۲)",
                    "ابلاغ قانونی به مخاطب",
                    "مبنای محاسبه خسارت تاخیر تادیه",
                ),
                (
                    "1405/08/20",
                    "ثبت دادخواست",
                    "ثبت دادخواست تخلیه و مطالبه اجور معوقه",
                    "در انتظار ارجاع به شعبه",
                ),
            ]
            for ev_date, ev_stage, ev_title, ev_notes in demo_events:
                cur.execute(
                    """
                    INSERT INTO dbo.legal_events (
                        legal_case_id, event_date_jalali, stage, title, notes
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        legal_case_id,
                        ev_date,
                        normalize_persian(ev_stage),
                        normalize_persian(ev_title),
                        normalize_persian(ev_notes),
                    ),
                )

        demo_notes = [
            (
                unit_ids[2],
                lease_ids[2],
                "1405/09/05",
                "تماس",
                "تماس تلفنی با مستاجر برای یادآوری اجاره معوق؛ قول پرداخت تا پایان هفته.",
            ),
            (
                unit_ids[5],
                lease_ids[5],
                "1405/08/14",
                "تذکر",
                "پیگیری تلفنی پس از ابلاغ اظهارنامه رسمی بدون پاسخ.",
            ),
        ]
        for uid, lid, ndate, cat, content in demo_notes:
            cur.execute(
                """
                INSERT INTO dbo.follow_up_notes (unit_id, lease_id, note_date_jalali, category, content)
                VALUES (?, ?, ?, ?, ?)
                """,
                (uid, lid, ndate, normalize_persian(cat), normalize_persian(content)),
            )

        sample_fees = [
            (unit_ids[0], "عوارض صنفی شهرداری", "1405", 1250000, "پرداخت‌شده", "1405/03/10", "فیش نمونه پرداخت‌شده"),
            (unit_ids[1], "عوارض صنفی شهرداری", "1405", 950000, "در انتظار پرداخت", None, "فیش نمونه سال ۱۴۰۵"),
            (unit_ids[4], "عوارض نوسازی", "1405", 1800000, "پرداخت‌شده", "1405/02/20", "تسویه سالانه نمونه"),
        ]
        for uid, ftype, jyear, amt, st, pdate, note in sample_fees:
            cur.execute(
                """
                INSERT INTO dbo.municipal_fees (
                    unit_id, fee_type, jalali_year, amount_toman, status, paid_date_jalali, notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (uid, normalize_persian(ftype), jyear, amt, normalize_persian(st), pdate, normalize_persian(note)),
            )

        summary = db.fetch_one(
            conn,
            """
            SELECT
                (SELECT COUNT(*) FROM dbo.units) AS unit_count,
                (SELECT COUNT(*) FROM dbo.leases WHERE status IN (N'active', N'legal')) AS lease_count,
                (SELECT SUM(deposit_toman) FROM dbo.leases WHERE status IN (N'active', N'legal')) AS total_deposits,
                (SELECT SUM(monthly_rent_toman) FROM dbo.leases WHERE status IN (N'active', N'legal')) AS total_rent,
                (SELECT SUM(prior_debt_toman) FROM dbo.leases WHERE status IN (N'active', N'legal'))
                  + (SELECT SUM(shortfall_toman) FROM dbo.rent_payments) AS total_arrears,
                (SELECT COUNT(*) FROM dbo.legal_cases) AS legal_cases
            """,
        )
        print("=== Demo Seed Completed ===")
        print(f"Units: {summary['unit_count']} | Active/Legal Leases: {summary['lease_count']}")
        print(f"Total Deposits: {summary['total_deposits']:,} Toman")
        print(f"Total Monthly Rent: {summary['total_rent']:,} Toman")
        print(f"Total Arrears: {summary['total_arrears']:,} Toman")
        print(f"Legal Cases: {summary['legal_cases']}")


if __name__ == "__main__":
    seed_demo()
