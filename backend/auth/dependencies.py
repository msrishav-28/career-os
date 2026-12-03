"""Authenticate the single owner of this installation."""
from __future__ import annotations

import json
import hmac
from config.settings import settings
from typing import Any, Dict, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from auth.supabase import (
    SupabaseAuthError,
    extract_user_claims,
    is_configured as supabase_is_configured,
    verify_supabase_token,
)


# Type alias used across all routes
CurrentUser = Dict[str, Any]

# Optional bearer — allows cookie fallback
_bearer_scheme = HTTPBearer(auto_error=False)


def _extract_token(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials],
) -> Optional[str]:
    """Pull a bearer token out of header or cookies (in that order)."""
    if credentials and credentials.credentials:
        return credentials.credentials

    # Supabase SSR (@supabase/ssr) writes one of these depending on
    # configuration. We accept both shapes so client-side and SSR work.
    sb_token = request.cookies.get("sb-access-token")
    if sb_token:
        return sb_token

    # @supabase/ssr also writes a JSON-encoded cookie keyed by project ref.
    # Format: 'sb-<ref>-auth-token' = JSON.stringify([access_token, refresh_token, ...])
    for name, raw_value in request.cookies.items():
        if name.startswith("sb-") and name.endswith("-auth-token"):
            try:
                parsed = json.loads(raw_value)
                if isinstance(parsed, list) and parsed and isinstance(parsed[0], str):
                    return parsed[0]
                if isinstance(parsed, dict) and parsed.get("access_token"):
                    return parsed["access_token"]
            except (ValueError, TypeError):
                pass

    return None


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> CurrentUser:
    owner = settings.OWNER_USER_ID
    if owner is None:
        raise HTTPException(503, "Set OWNER_USER_ID before using this installation")
    token = _extract_token(request, credentials)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if settings.OWNER_API_TOKEN and credentials and hmac.compare_digest(
        credentials.credentials.encode(), settings.OWNER_API_TOKEN.get_secret_value().encode()
    ):
        request.state.user_id = str(owner)
        return {"id": str(owner), "provider": "local", "email": "", "name": "Owner"}
    if not supabase_is_configured():
        raise HTTPException(401, "Invalid owner credential")

    try:
        payload = verify_supabase_token(token)
    except SupabaseAuthError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = extract_user_claims(payload)
    if user["id"] != str(owner):
        raise HTTPException(403, "This installation is restricted to its owner")
    # Cache the user id on request.state so DB session + audit logging
    # can use it without re-parsing the JWT.
    request.state.user_id = user["id"]
    return user
