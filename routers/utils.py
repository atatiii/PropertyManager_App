"""Shared router helpers for Persian normalization, Jalali dates, and partial updates."""

from __future__ import annotations

import re
from typing import Any

import jdatetime
import pyodbc
from fastapi import HTTPException, status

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

JALALI_DATE_PATTERN = re.compile(r"(\d{4})/(\d{1,2})/(\d{1,2})")

_DIGIT_TRANS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_digits(text: str) -> str:
    """Convert Persian and Arabic-Indic digits to ASCII digits."""
    return text.translate(_DIGIT_TRANS)


def normalize_persian(value: str | None) -> str | None:
    """Normalize Arabic yeh/kaf to Persian and strip surrounding whitespace."""
    if value is None:
        return None
    normalized = value.replace("\u064a", "\u06cc").replace("\u0643", "\u06a9").strip()
    return normalized


def parse_jalali_date(date_str: str) -> jdatetime.date:
    """Parse an ASCII or Persian-digit Jalali date in YYYY/MM/DD format."""
    cleaned = normalize_digits(normalize_persian(date_str) or "")
    match = JALALI_DATE_PATTERN.fullmatch(cleaned)
    if match is None:
        raise HTTPException(
            status_code=422,
            detail="Jalali date must use YYYY/MM/DD format",
        )
    try:
        return jdatetime.date(*(int(part) for part in match.groups()))
    except ValueError as err:
        raise HTTPException(
            status_code=422,
            detail="Invalid Jalali date",
        ) from err


def jalali_date_string(value: jdatetime.date) -> str:
    """Format a Jalali date using the API's normalized ASCII-digit representation."""
    return f"{value.year:04d}/{value.month:02d}/{value.day:02d}"


def jalali_month_length(year: int, month: int) -> int:
    """Return the number of days in a Jalali month."""
    if month <= 6:
        return 31
    if month <= 11:
        return 30
    return 30 if jdatetime.date(year, 1, 1).isleap() else 29


def generate_12_month_schedule(
    start_date: jdatetime.date,
    due_day: int,
    monthly_rent_toman: int,
) -> list[dict[str, Any]]:
    """Generate the twelve monthly payment rows after a lease start date."""
    if not 1 <= due_day <= 31:
        raise ValueError("due_day must be between 1 and 31")

    rows: list[dict[str, Any]] = []
    for month_index in range(1, 13):
        total_month = (start_date.month - 1) + month_index
        target_year = start_date.year + (total_month // 12)
        target_month = (total_month % 12) + 1
        target_day = min(due_day, jalali_month_length(target_year, target_month))
        due_date = jdatetime.date(target_year, target_month, target_day)
        rows.append(
            {
                "month_index": month_index,
                "jalali_month_label": f"{PERSIAN_MONTHS[target_month - 1]} {target_year}",
                "due_date_gregorian": due_date.togregorian(),
                "expected_amount_toman": monthly_rent_toman,
                "paid_amount_toman": 0,
                "shortfall_toman": 0,
                "status": "در انتظار سررسید",
            }
        )
    return rows


def current_jalali_month_label() -> str:
    """Return the current Jalali month formatted like 'آذر 1405'."""
    today = jdatetime.date.today()
    return f"{PERSIAN_MONTHS[today.month - 1]} {today.year}"


def parse_jalali_month_filter(raw: str | None) -> str:
    """Normalize a Jalali month query param ('آذر 1405' or '1405/09') to '<MonthName> <Year>'."""
    if raw is None or not raw.strip():
        return current_jalali_month_label()

    cleaned = normalize_digits(normalize_persian(raw) or "")
    slash_match = re.fullmatch(r"(\d{4})/(\d{1,2})", cleaned)
    if slash_match:
        year = int(slash_match.group(1))
        month_num = int(slash_match.group(2))
        if 1 <= month_num <= 12:
            return f"{PERSIAN_MONTHS[month_num - 1]} {year}"
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Jalali month number must be between 1 and 12",
        )
    return cleaned


def apply_partial_update(
    conn: pyodbc.Connection,
    table_name: str,
    record_id: int,
    updates: dict[str, Any],
    allowed_columns: set[str],
    text_columns: set[str] | None = None,
) -> int:
    """Apply a parameterized partial UPDATE on an allow-listed table/column set."""
    if not updates:
        return 0

    norm_cols = text_columns or set()
    assignments: list[str] = []
    params: list[Any] = []

    for col, val in updates.items():
        if col not in allowed_columns:
            continue
        if col in norm_cols and isinstance(val, str):
            val = normalize_persian(val)
        assignments.append(f"[{col}] = ?")
        params.append(val)

    if not assignments:
        return 0

    assignments.append("updated_at = SYSDATETIME()")
    params.append(record_id)
    sql = f"UPDATE dbo.[{table_name}] SET {', '.join(assignments)} WHERE id = ?"

    cursor = conn.cursor()
    try:
        cursor.execute(sql, tuple(params))
        return cursor.rowcount
    finally:
        cursor.close()
