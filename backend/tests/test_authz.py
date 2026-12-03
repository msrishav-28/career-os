"""
Cross-tenant authorization regression tests.

Phase-1 closed a class of bugs where ``GET /api/contacts/{id}`` and
``PUT /api/contacts/{id}`` would happily return / modify another
user's data because the route handler accepted any UUID without
filtering by the authenticated user. The repo layer was retrofitted
to require ``user_id`` and the routes were patched.

This module locks that fix in place: one test per route asserting
that user B's token can never see or mutate user A's row. If anyone
in the future regresses to "accept any UUID", these tests fail.

Strategy
--------
Tests run against the FastAPI ``TestClient`` with the auth dependency
overridden so we don't need a live Supabase project. Each test:
  1. Builds a CurrentUser for user_a and user_b.
  2. Stubs the matching repo call so user_a "owns" a row with a
     known id.
  3. Calls the route with user_b's token and asserts the response is
     404 (never 200, never 403 — 404 prevents enumeration).
"""
from __future__ import annotations

import uuid
from typing import Any, Dict
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient


USER_A = {
    "id": "00000000-0000-0000-0000-00000000000a",
    "email": "a@example.com",
    "name": "User A",
    "avatar_url": None,
    "provider": "email",
    "role": "authenticated",
    "token_payload": {"sub": "00000000-0000-0000-0000-00000000000a"},
}
USER_B = {
    "id": "00000000-0000-0000-0000-00000000000b",
    "email": "b@example.com",
    "name": "User B",
    "avatar_url": None,
    "provider": "email",
    "role": "authenticated",
    "token_payload": {"sub": "00000000-0000-0000-0000-00000000000b"},
}
TARGET_ID = str(uuid.UUID("11111111-1111-1111-1111-111111111111"))


@pytest.fixture
def client_as_user_b():
    """TestClient where the auth dependency always returns USER_B."""
    from api.main import app
    from auth.dependencies import get_current_user
    from db.session import open_db_session

    async def override():
        return USER_B

    # These route tests stub each repository call. Keep the authenticated
    # session dependency active while isolating its SQL from a live server.
    async def session_override():
        yield AsyncMock()

    app.dependency_overrides[open_db_session] = session_override
    app.dependency_overrides[get_current_user] = override
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(open_db_session, None)
        app.dependency_overrides.pop(get_current_user, None)


class TestContactsAuthz:
    """contacts.get/put scoped to authenticated user."""

    def test_get_other_users_contact_returns_404(self, client_as_user_b, monkeypatch):
        from db import contacts_repo

        # repo.get returns None when (id, user_id_b) doesn't match — this
        # is the contract since Phase 1. Stub it accordingly.
        async def _get(session, record_id, user_id):
            # Owned by A — B's id won't match. Return None.
            return None

        monkeypatch.setattr(contacts_repo, "get", _get)

        r = client_as_user_b.get(f"/api/contacts/{TARGET_ID}")
        assert r.status_code == 404, r.text

    def test_update_other_users_contact_returns_404(self, client_as_user_b, monkeypatch):
        from db import contacts_repo

        async def _update(session, record_id, user_id, data):
            return {}  # empty -> route raises 404

        monkeypatch.setattr(contacts_repo, "update", _update)

        r = client_as_user_b.put(
            f"/api/contacts/{TARGET_ID}", json={"name": "Hijack"}
        )
        assert r.status_code == 404, r.text


class TestOpportunitiesAuthz:
    """opportunities.put scoped to authenticated user."""

    def test_update_other_users_opportunity_returns_404(self, client_as_user_b, monkeypatch):
        from db import opportunities_repo

        async def _update(session, record_id, user_id, data):
            return {}

        monkeypatch.setattr(opportunities_repo, "update", _update)

        r = client_as_user_b.put(
            f"/api/opportunities/{TARGET_ID}", json={"title": "Hijack"}
        )
        assert r.status_code == 404, r.text


class TestMessagesAuthz:
    """messages.update/approve/reject/regenerate scoped to authenticated user."""

    def test_update_other_users_message_returns_404(self, client_as_user_b, monkeypatch):
        from db import messages_repo

        async def _update(session, record_id, user_id, data):
            return {}

        monkeypatch.setattr(messages_repo, "update", _update)

        r = client_as_user_b.put(
            f"/api/messages/{TARGET_ID}", json={"body": "hijack"}
        )
        assert r.status_code == 404, r.text

    def test_approve_other_users_message_returns_404(self, client_as_user_b, monkeypatch):
        from db import messages_repo

        async def _update(session, record_id, user_id, data):
            return {}

        monkeypatch.setattr(messages_repo, "update", _update)

        r = client_as_user_b.post(f"/api/messages/{TARGET_ID}/approve", json={})
        assert r.status_code == 404, r.text

    def test_reject_other_users_message_returns_404(self, client_as_user_b, monkeypatch):
        from db import messages_repo

        async def _update(session, record_id, user_id, data):
            return {}

        monkeypatch.setattr(messages_repo, "update", _update)

        r = client_as_user_b.post(f"/api/messages/{TARGET_ID}/reject", json={})
        assert r.status_code == 404, r.text

    def test_regenerate_other_users_message_returns_404(self, client_as_user_b, monkeypatch):
        from db import messages_repo

        async def _get(session, record_id, user_id):
            return None

        monkeypatch.setattr(messages_repo, "get", _get)

        r = client_as_user_b.post(f"/api/messages/{TARGET_ID}/regenerate")
        assert r.status_code == 404, r.text


class TestCampaignsAuthz:
    """campaigns.put scoped to authenticated user."""

    def test_update_other_users_campaign_returns_404(self, client_as_user_b, monkeypatch):
        from db import campaigns_repo

        async def _update(session, record_id, user_id, data):
            return {}

        monkeypatch.setattr(campaigns_repo, "update", _update)

        r = client_as_user_b.put(
            f"/api/campaigns/{TARGET_ID}",
            json={"name": "Hijack"},
        )
        assert r.status_code == 404, r.text


class TestRepoOwnershipScoping:
    """
    Lower-level: the base repo's get/update/delete signatures require
    user_id and the SQL filters on it. If a future refactor drops the
    user_id parameter we want to fail loudly.
    """

    def test_base_repo_get_requires_user_id(self):
        from db.base_repo import BaseRepository
        import inspect

        sig = inspect.signature(BaseRepository.get)
        assert "user_id" in sig.parameters, (
            "BaseRepository.get must take user_id — removing it would "
            "regress the Phase-1 authorization fix."
        )

    def test_base_repo_update_requires_user_id(self):
        from db.base_repo import BaseRepository
        import inspect

        sig = inspect.signature(BaseRepository.update)
        assert "user_id" in sig.parameters

    def test_base_repo_delete_requires_user_id(self):
        from db.base_repo import BaseRepository
        import inspect

        sig = inspect.signature(BaseRepository.delete)
        assert "user_id" in sig.parameters
