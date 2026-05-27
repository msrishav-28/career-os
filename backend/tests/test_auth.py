"""
Tests for the Supabase-based auth layer.

Phase-3 rewrite: the custom-JWT helpers (``create_access_token`` /
``verify_token`` / ``hash_password`` / login + register routes) are
gone. The auth surface is now just the Supabase JWT verifier in
``auth/supabase.py``. These tests exercise that and the FastAPI
dependency.
"""
from __future__ import annotations

import time

import pytest
from jose import jwt


SECRET = "test-supabase-jwt-secret-do-not-use-in-prod"


@pytest.fixture(autouse=True)
def configure_supabase_secret(monkeypatch):
    """Provide a stable JWT secret for the duration of this test module."""
    monkeypatch.setenv("SUPABASE_JWT_SECRET", SECRET)
    monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
    # Patch the in-memory Settings singleton directly so the change
    # takes effect without restarting the process.
    from config.settings import settings as settings_obj

    monkeypatch.setattr(settings_obj, "SUPABASE_JWT_SECRET", SECRET)
    monkeypatch.setattr(settings_obj, "SUPABASE_URL", "https://test.supabase.co")
    yield


def _mint_supabase_jwt(
    *,
    sub: str = "00000000-0000-0000-0000-000000000001",
    email: str = "user@example.com",
    expires_in: int = 3600,
    audience: str = "authenticated",
) -> str:
    """Helper: forge a JWT exactly like Supabase would issue."""
    now = int(time.time())
    payload = {
        "sub": sub,
        "email": email,
        "aud": audience,
        "role": "authenticated",
        "iat": now,
        "exp": now + expires_in,
        "user_metadata": {"full_name": "Test User"},
        "app_metadata": {"provider": "email"},
    }
    return jwt.encode(payload, SECRET, algorithm="HS256")


class TestSupabaseJWTVerification:
    """Exercises auth/supabase.py — the only auth code in this build."""

    def test_valid_token_decodes(self):
        from auth.supabase import verify_supabase_token

        token = _mint_supabase_jwt(sub="abc-123", email="a@b.com")
        payload = verify_supabase_token(token)
        assert payload["sub"] == "abc-123"
        assert payload["email"] == "a@b.com"
        assert payload["aud"] == "authenticated"

    def test_expired_token_rejected(self):
        from auth.supabase import SupabaseAuthError, verify_supabase_token

        token = _mint_supabase_jwt(expires_in=-10)
        with pytest.raises(SupabaseAuthError):
            verify_supabase_token(token)

    def test_wrong_signing_key_rejected(self):
        from auth.supabase import SupabaseAuthError, verify_supabase_token

        bad = jwt.encode(
            {"sub": "x", "aud": "authenticated", "exp": int(time.time()) + 60},
            "different-secret",
            algorithm="HS256",
        )
        with pytest.raises(SupabaseAuthError):
            verify_supabase_token(bad)

    def test_wrong_audience_rejected(self):
        from auth.supabase import SupabaseAuthError, verify_supabase_token

        token = _mint_supabase_jwt(audience="anon")
        with pytest.raises(SupabaseAuthError):
            verify_supabase_token(token)

    def test_extract_claims_includes_google_identity_fields(self):
        from auth.supabase import extract_user_claims

        payload = {
            "sub": "u1",
            "email": "u@example.com",
            "aud": "authenticated",
            "role": "authenticated",
            "user_metadata": {
                "full_name": "Jane Doe",
                "avatar_url": "https://example.com/a.png",
            },
            "app_metadata": {"provider": "google"},
        }
        claims = extract_user_claims(payload)
        assert claims["id"] == "u1"
        assert claims["email"] == "u@example.com"
        assert claims["name"] == "Jane Doe"
        assert claims["avatar_url"] == "https://example.com/a.png"
        assert claims["provider"] == "google"

    def test_no_secret_configured_raises(self, monkeypatch):
        from config.settings import settings as settings_obj
        from auth.supabase import SupabaseAuthError, verify_supabase_token

        monkeypatch.setattr(settings_obj, "SUPABASE_JWT_SECRET", None)
        with pytest.raises(SupabaseAuthError):
            verify_supabase_token("anything")


class TestSupabaseConfigured:
    """is_configured() drives the FastAPI dependency's 503 branch."""

    def test_returns_true_when_secret_present(self):
        from auth.supabase import is_configured

        assert is_configured() is True

    def test_returns_false_when_secret_missing(self, monkeypatch):
        from config.settings import settings as settings_obj
        from auth.supabase import is_configured

        monkeypatch.setattr(settings_obj, "SUPABASE_JWT_SECRET", None)
        assert is_configured() is False
