"""
FastAPI authentication dependencies.

Provides ``get_current_user`` — the core dependency used by every
protected route.

Token resolution order:
  1. ``Authorization: Bearer <jwt>`` header
  2. Supabase SSR session cookies (``sb-access-token``, or
     ``sb-<project-ref>-auth-token`` written by ``@supabase/ssr``)
  3. Legacy ``next-auth.session-token`` cookie (transitional)

Verification order:
  1. If ``SUPABASE_JWT_SECRET`` is configured, try Supabase verification.
  2. Otherwise (or on Supabase failure with a non-Supabase-shaped token)
     fall back to the legacy custom-JWT verifier.

The transitional fallback exists so the backend keeps accepting the
legacy ``/auth/login`` tokens while the frontend cuts over to Supabase
Auth. Once the migration is complete the legacy branch will be
removed alongside ``auth/jwt.py`` and ``auth/routes.py``.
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
from auth.jwt import verify_token as verify_legacy_token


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
    # We scan for any cookie starting with sb- and ending in -auth-token.
    for name, raw_value in request.cookies.items():
        if name.startswith("sb-") and name.endswith("-auth-token"):
            try:
                parsed = json.loads(raw_value)
                if isinstance(parsed, list) and parsed and isinstance(parsed[0], str):
                    return parsed[0]
                if isinstance(parsed, dict) and parsed.get("access_token"):
                    return parsed["access_token"]
            except (ValueError, TypeError):
                # Fall through — the cookie shape may evolve; we just
                # don't try harder than this.
                pass

    # Legacy NextAuth cookies (transitional)
    return request.cookies.get("next-auth.session-token") or request.cookies.get(
        "__Secure-next-auth.session-token"
    )


def _verify_token_any(token: str) -> Dict[str, Any]:
    """
    Try Supabase verification first (if configured), then fall back to
    the legacy custom-JWT verifier.

    Raises a 401 if both fail.
    """
    # Path A: Supabase Auth (production path after migration completes)
    if supabase_is_configured():
        try:
            payload = verify_supabase_token(token)
            return extract_user_claims(payload)
        except SupabaseAuthError:
            # Fall through to legacy verification — useful during the
            # transition period when a single token might be either kind.
            # Once the legacy verifier is removed, this becomes a 401.
            pass

    # Path B: Legacy custom JWT
    legacy_payload = verify_legacy_token(token)
    if legacy_payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = legacy_payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token payload missing user identifier",
        )

    return {
        "id": user_id,
        "email": legacy_payload.get("email", ""),
        "name": "",
        "avatar_url": None,
        "provider": "legacy",
        "role": "authenticated",
        "token_payload": legacy_payload,
    }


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
        HTTPException 401 if no valid token found.
    """
    token = _extract_token(request, credentials)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = _verify_token_any(token)
    # Cache the user id on request.state so other dependencies (DB
    # session, audit logging) can use it without re-parsing the JWT.
    request.state.user_id = user["id"]
    return user
