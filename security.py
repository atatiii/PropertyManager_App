"""Authentication, JWT, bcrypt, and in-memory login rate limiting for PropertyManager_App."""

from __future__ import annotations

import hmac
import os
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

load_dotenv()

JWT_ALGORITHM = "HS256"
MAX_FAILED_ATTEMPTS = 5
RATE_LIMIT_WINDOW_SECONDS = 60

bearer_scheme = HTTPBearer(auto_error=False)
_failed_attempts: dict[str, deque[float]] = defaultdict(deque)


def _get_jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET_KEY", "").strip()
    if not secret:
        raise RuntimeError("JWT_SECRET_KEY is not configured in .env")
    return secret


def _get_expire_hours() -> int:
    raw = os.getenv("JWT_EXPIRE_HOURS", "12").strip()
    try:
        hours = int(raw)
        return hours if hours > 0 else 12
    except ValueError:
        return 12


def get_admin_username() -> str:
    return os.getenv("ADMIN_USERNAME", "admin").strip()


def get_admin_password_hash() -> str:
    return os.getenv("ADMIN_PASSWORD_HASH", "").strip()


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except ValueError:
        return False


def verify_owner_credentials(username: str, password: str) -> bool:
    """Verify submitted credentials against configured owner username and bcrypt hash."""
    expected_user = get_admin_username()
    expected_hash = get_admin_password_hash()
    user_ok = hmac.compare_digest(username.strip(), expected_user)
    pass_ok = verify_password(password, expected_hash)
    return user_ok and pass_ok


def create_access_token(subject: str) -> tuple[str, int]:
    """Create a signed HS256 JWT and return (token, expires_in_seconds)."""
    expire_hours = _get_expire_hours()
    expires_in = expire_hours * 3600
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
    }
    token = jwt.encode(payload, _get_jwt_secret(), algorithm=JWT_ALGORITHM)
    return token, expires_in


def check_rate_limit(client_ip: str) -> None:
    """Raise HTTP 429 if client_ip has reached the failed login limit in the last 60 seconds."""
    now = time.monotonic()
    attempts = _failed_attempts[client_ip]
    while attempts and (now - attempts[0]) > RATE_LIMIT_WINDOW_SECONDS:
        attempts.popleft()
    if len(attempts) >= MAX_FAILED_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please try again in 1 minute.",
        )


def record_failed_attempt(client_ip: str) -> None:
    _failed_attempts[client_ip].append(time.monotonic())


def clear_failed_attempts(client_ip: str) -> None:
    _failed_attempts.pop(client_ip, None)


def reset_rate_limiter() -> None:
    """Clear all in-memory rate-limit counters (primarily for tests)."""
    _failed_attempts.clear()


def get_current_owner(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    """FastAPI dependency validating `Authorization: Bearer <token>`."""
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized

    try:
        payload = jwt.decode(
            credentials.credentials,
            _get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
        )
    except jwt.PyJWTError as err:
        raise unauthorized from err

    subject = payload.get("sub")
    if not isinstance(subject, str) or not hmac.compare_digest(subject, get_admin_username()):
        raise unauthorized
    return subject
