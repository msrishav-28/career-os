"""
Repository for the ``profiles`` table.

Replaces the legacy ``users_repo``. Identity (email, password, session)
lives in Supabase Auth; this table is purely for application-owned
per-user metadata: display name, avatar, the resume-derived
``profile_data`` blob, and a ``settings`` blob.

The ``id`` column matches Supabase ``auth.users(id)`` exactly, so all
operations are keyed on the authenticated user's UUID.
"""
from __future__ import annotations

import json
from typing import Any, Dict, Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class ProfilesRepository:
    """CRUD over the profiles table — keyed on the user id."""

    table_name = "profiles"

    async def get(
        self, session: AsyncSession, user_id: UUID
    ) -> Optional[Dict[str, Any]]:
        query = text("SELECT * FROM profiles WHERE id = :id")
        result = await session.execute(query, {"id": str(user_id)})
        row = result.mappings().first()
        return dict(row) if row else None

    async def upsert(
        self,
        session: AsyncSession,
        user_id: UUID,
        *,
        display_name: Optional[str] = None,
        avatar_url: Optional[str] = None,
        profile_data: Optional[Dict[str, Any]] = None,
        settings: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Insert-or-update the profile row for a user."""
        # Only include fields the caller actually wants to set, so an
        # upsert that updates ``settings`` doesn't accidentally null
        # out ``profile_data``.
        cols: Dict[str, Any] = {"id": str(user_id)}
        updates: list[str] = []
        if display_name is not None:
            cols["display_name"] = display_name
            updates.append("display_name = EXCLUDED.display_name")
        if avatar_url is not None:
            cols["avatar_url"] = avatar_url
            updates.append("avatar_url = EXCLUDED.avatar_url")
        if profile_data is not None:
            cols["profile_data"] = json.dumps(profile_data)
            updates.append("profile_data = EXCLUDED.profile_data")
        if settings is not None:
            cols["settings"] = json.dumps(settings)
            updates.append("settings = EXCLUDED.settings")

        updates.append("updated_at = NOW()")

        columns = ", ".join(cols.keys())
        placeholders = ", ".join(f":{k}" for k in cols.keys())
        update_clause = ", ".join(updates)

        query = text(
            f"INSERT INTO profiles ({columns}) VALUES ({placeholders}) "
            f"ON CONFLICT (id) DO UPDATE SET {update_clause} RETURNING *"
        )
        result = await session.execute(query, cols)
        row = result.mappings().first()
        return dict(row) if row else cols


profiles_repo = ProfilesRepository()
