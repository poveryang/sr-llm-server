from __future__ import annotations

from fastapi import Header, HTTPException, status

from app.config import get_settings


async def require_api_token(authorization: str | None = Header(default=None)) -> None:
    token = get_settings().api_token
    if not token:
        return

    expected = f"Bearer {token}"
    if authorization != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "UNAUTHORIZED",
                "message": "缺少或无效的 Authorization Bearer token",
            },
        )

