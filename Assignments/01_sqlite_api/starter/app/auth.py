"""Thin API-key auth.

Right now: compare the ``X-API-Key`` header against a comma-separated ``API_KEYS``
environment variable. If ``API_KEYS`` is unset the API is open (dev mode) and
logs a warning.
"""

from __future__ import annotations

import hmac
import os
import warnings

from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader

# This defines the security scheme for Swagger UI's Authorize button
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def _allowed_keys() -> set[str]:
    return {k.strip() for k in os.environ.get("API_KEYS", "").split(",") if k.strip()}


def require_api_key(x_api_key: str | None = Depends(api_key_header)) -> str:
    """FastAPI dependency. Returns a caller label; raises 401 on a bad key."""
    allowed = _allowed_keys()

    if not allowed:
        warnings.warn("API_KEYS is unset -- auth is disabled (dev mode)", stacklevel=2)
        return "anonymous"

    if not x_api_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing X-API-Key header")

    if not any(hmac.compare_digest(x_api_key, k) for k in allowed):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid X-API-Key")

    return "api-key"