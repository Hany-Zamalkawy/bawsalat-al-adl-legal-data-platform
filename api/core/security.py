"""Constant-time editorial token authentication."""

from __future__ import annotations

import hmac
import os

from fastapi import HTTPException


def require_admin(token: str | None) -> None:
    """Validate `X-Admin-Token` using constant-time HMAC comparison."""
    expected = os.getenv("ADMIN_TOKEN", "").strip()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Administrative actions are disabled: set ADMIN_TOKEN in environment.",
        )
    if not token or not hmac.compare_digest(token.strip(), expected):
        raise HTTPException(status_code=403, detail="Invalid administrative token.")
