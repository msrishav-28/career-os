"""
FastAPI authentication dependencies — Supabase-only.

Phase-3 cleanup: the transitional legacy-JWT fallback branch is gone
along with ``auth/jwt.py`` and ``auth/routes.py``. The single source
of identity is the Supabase session — verified by
``auth/supabase.py`` against ``SUPABASE_JWT_SECRET``.

Token resolution order (unchanged):
  1. ``Authorization: Bearer <jwt>`` header
  2. Supabase SSR session cookies (``sb-access-token``, or
     ``sb-<project-ref>-auth-token`` written by ``@supabase/ssr``)

Anything that doesn't verify as a Supabase JWT is rejected with 401.
"""
from __future__ import annotations

import json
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
    """
    Extract and validate the current user from the request.

    On success, also stamps ``request.state.user_id`` so the
    ``get_db_session_with_user`` dependency can push the id into the
    Postgres session for RLS enforcement.

    Raises:
        HTTPException 401 if no valid token found, the token doesn't
        verify against the Supabase JWT secret, or Supabase auth isn't
        configured at all (treated as a misconfiguration that should
        block the request, not silently allow it).
    """
    if not supabase_is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Authentication is not configured: SUPABASE_JWT_SECRET is unset. "
                "Configure Supabase Auth before serving requests."
            ),
        )

    token = _extract_token(request, credentials)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = verify_supabase_token(token)
    except SupabaseAuthError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = extract_user_claims(payload)
    # Cache the user id on request.state so DB session + audit logging
    # can use it without re-parsing the JWT.
    request.state.user_id = user["id"]
    return user
