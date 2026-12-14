"""Authentication endpoints (`/api/auth/...`)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from security import (
    check_rate_limit,
    clear_failed_attempts,
    create_access_token,
    get_current_owner,
    record_failed_attempt,
    verify_owner_credentials,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request) -> TokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    check_rate_limit(client_ip)

    if not verify_owner_credentials(payload.username, payload.password):
        record_failed_attempt(client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    clear_failed_attempts(client_ip)
    token, expires_in = create_access_token(payload.username.strip())
    return TokenResponse(access_token=token, token_type="bearer", expires_in=expires_in)


@router.get("/me")
def get_me(owner: str = Depends(get_current_owner)) -> dict[str, str]:
    return {"username": owner}
