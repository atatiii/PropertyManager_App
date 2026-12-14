"""Database connection helper for PropertyManager_App (Microsoft SQL Server via pyodbc).

Reads connection settings from `.env` using python-dotenv and always uses
parameterized queries (`?` placeholders) to prevent SQL injection.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Any, Generator, Iterable

import pyodbc
from dotenv import load_dotenv

load_dotenv()


def build_connection_string() -> str:
    """Build an ODBC connection string from environment variables."""
    driver = os.getenv("DB_DRIVER", "ODBC Driver 17 for SQL Server")
    server = os.getenv("DB_SERVER", "localhost")
    port = os.getenv("DB_PORT", "1433")
    database = os.getenv("DB_NAME", "PropertyManagerDB")
    trusted = os.getenv("DB_TRUSTED_CONNECTION", "yes").strip().lower() in ("yes", "true", "1")
    trust_cert = os.getenv("DB_TRUST_SERVER_CERTIFICATE", "yes").strip().lower() in ("yes", "true", "1")

    server_spec = f"{server},{port}" if port else server
    parts = [
        f"DRIVER={{{driver}}}",
        f"SERVER={server_spec}",
        f"DATABASE={database}",
    ]

    if trusted:
        parts.append("Trusted_Connection=yes")
    else:
        user = os.getenv("DB_USER", "")
        password = os.getenv("DB_PASSWORD", "")
        parts.append(f"UID={user}")
        parts.append(f"PWD={password}")

    if trust_cert:
        parts.append("TrustServerCertificate=yes")

    return ";".join(parts) + ";"


def get_connection(autocommit: bool = False) -> pyodbc.Connection:
    """Open and return a new pyodbc connection."""
    return pyodbc.connect(build_connection_string(), autocommit=autocommit)


@contextmanager
def get_db() -> Generator[pyodbc.Connection, None, None]:
    """Transactional context manager that commits on success and rolls back on error."""
    conn = get_connection(autocommit=False)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_db_dep() -> Generator[pyodbc.Connection, None, None]:
    """FastAPI dependency yielding a pyodbc connection and closing it after the request."""
    conn = get_connection(autocommit=False)
    try:
        yield conn
    finally:
        conn.close()


def fetch_all(
    conn: pyodbc.Connection,
    sql: str,
    params: Iterable[Any] = (),
) -> list[dict[str, Any]]:
    """Execute a parameterized SELECT query and return all rows as dictionaries."""
    cursor = conn.cursor()
    try:
        cursor.execute(sql, tuple(params))
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
    finally:
        cursor.close()


def fetch_one(
    conn: pyodbc.Connection,
    sql: str,
    params: Iterable[Any] = (),
) -> dict[str, Any] | None:
    """Execute a parameterized SELECT query and return a single row as a dictionary."""
    cursor = conn.cursor()
    try:
        cursor.execute(sql, tuple(params))
        row = cursor.fetchone()
        if row is None:
            return None
        columns = [col[0] for col in cursor.description]
        return dict(zip(columns, row, strict=True))
    finally:
        cursor.close()
