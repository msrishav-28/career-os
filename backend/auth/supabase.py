"""
Supabase JWT verification.

Supabase issues HS256-signed session JWTs using the project's
``SUPABASE_JWT_SECRET``. Backend services that want to authenticate a
Supabase session validate the token symmetrically with that secret —
no JWKS round-trip needed.

Reference: https://supabase.com/docs/guides/auth/jwts

Usage::

    payload = verify_supabase_token(access_token)
    # payload["sub"]   -> Supabase auth.users.id (UUID)
    # payload["email"] -> user's email
    # payload["role"]  -> typically "authenticated"
    # payload["aud"]   -> "authenticated"
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from jose import jwt, JWTError, ExpiredSignatureError

from config.settings import settings


# Supabase tokens use HS256.
_ALGORITHMS = ["HS256"]

# Supabase sets aud="authenticated" for standard end-user sessions.
_EXPECTED_AUDIENCE = "authenticated"


class SupabaseAuthError(Exception):
    """Raised when token verification fails (caught by the FastAPI deps)."""


def is_configured() -> bool:
    """True iff a SUPABASE_JWT_SECRET is set — used during the auth migration
    so legacy code paths still work when Supabase isn't wired up yet."""
    return bool(settings.SUPABASE_JWT_SECRET)


def verify_supabase_token(token: str) -> Dict[str, Any]:
    """
    Verify a Supabase-issued JWT and return the decoded payload.

    Raises ``SupabaseAuthError`` for any verification failure
    (expired, bad signature, wrong audience, missing config).
    """
    if not settings.SUPABASE_JWT_SECRET:
        raise SupabaseAuthError("SUPABASE_JWT_SECRET is not configured")

    try:
        payload = jwt.decode(
            token,
            settings.SUPABASE_JWT_SECRET,
            algorithms=_ALGORITHMS,
            audience=_EXPECTED_AUDIENCE,
            # Supabase issuer claim looks like "<SUPABASE_URL>/auth/v1".
            # We avoid pinning issuer here because the URL changes
            # between dev/staging/prod and is already trust-rooted in
            # the shared secret.
            options={"verify_aud": True, "verify_iss": False},
        )
    except ExpiredSignatureError as e:
        raise SupabaseAuthError("Token expired") from e
    except JWTError as e:
        raise SupabaseAuthError(f"Invalid token: {e}") from e

    if not payload.get("sub"):
        raise SupabaseAuthError("Token payload missing 'sub' (user id)")

    return payload


def extract_user_claims(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Shape the decoded JWT payload into the ``CurrentUser`` dict the rest
    of the codebase expects.

    Pulls out the canonical fields and preserves Google-OAuth identity
    metadata when present (name, avatar_url) so the frontend can render
    the user header without a separate ``/auth/me`` round-trip.
    """
    user_metadata = payload.get("user_metadata") or {}
    app_metadata = payload.get("app_metadata") or {}

    return {
        "id": payload["sub"],
        "email": payload.get("email", ""),
        "name": user_metadata.get("full_name") or user_metadata.get("name") or "",
        "avatar_url": user_metadata.get("avatar_url"),
        "provider": app_metadata.get("provider"),  # e.g. "google" or "email"
        "role": payload.get("role", "authenticated"),
        "token_payload": payload,
    }
