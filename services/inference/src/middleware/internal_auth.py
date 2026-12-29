from __future__ import annotations

import secrets

from fastapi import HTTPException, Request, status

from logging_setup import set_user_id


def require_internal_api_key(
    request: Request,
) -> None:
    settings = request.app.state.settings
    expected = settings.internal_api_key
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="INTERNAL_API_KEY is not configured",
        )

    provided = request.headers.get("X-Internal-API-Key") or request.headers.get("INTERNAL_API_KEY")
    if not secrets.compare_digest((provided or "").encode(), expected.encode()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid internal API key",
        )
    user_id = request.headers.get("x-user-id")
    if user_id:
        set_user_id(user_id)
        request.state.user_id = user_id
