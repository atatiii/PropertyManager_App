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
