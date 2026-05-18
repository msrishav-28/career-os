"""
Generic async repository base class.

Uses raw SQL via SQLAlchemy `text()` so we don't need ORM mapper classes —
the existing Pydantic models + raw SQL schema are sufficient. All methods
return plain dicts for easy JSON serialization.

SECURITY NOTE: All single-row operations (``get``, ``update``, ``delete``)
require a ``user_id`` argument and filter on both ``id`` and the
ownership column. This prevents the cross-tenant data-exposure class of
bug where a route handler accepts an arbitrary UUID and forgets to scope
it to the authenticated user. Defense in depth — Phase-1 Postgres RLS
provides the second layer.

For tables where the ownership column is not ``user_id`` (e.g. the
``users`` table where the PK *is* the user id), subclasses override
``user_id_column``.
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from typing import Any, Dict, List, Optional
from uuid import UUID
from datetime import datetime, timezone


class BaseRepository:
    """
    Generic CRUD repository for a single PostgreSQL table.

    Subclasses set ``table_name``, optionally override ``user_id_column``,
    and may override methods for custom filtering or joins.
    """

    table_name: str = ""
    # Name of the column that identifies the owning user. Defaults to
    # ``user_id``. Tables whose primary key IS the user id (e.g. the
    # legacy ``users`` table) should set this to ``id``.
    user_id_column: str = "user_id"

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------
    async def get(
        self,
        session: AsyncSession,
        record_id: UUID,
        user_id: UUID,
    ) -> Optional[Dict[str, Any]]:
        """
        Fetch a single record by primary key, scoped to the owning user.

        Returns ``None`` both when the row does not exist AND when it
        exists but is owned by another user — same response prevents
        UUID-enumeration leakage.
        """
        query = text(
            f"SELECT * FROM {self.table_name} "
            f"WHERE id = :id AND {self.user_id_column} = :user_id"
        )
        result = await session.execute(
            query, {"id": str(record_id), "user_id": str(user_id)}
        )
        row = result.mappings().first()
        return dict(row) if row else None

    async def list(
        self,
        session: AsyncSession,
        user_id: UUID,
        limit: int = 100,
        offset: int = 0,
        **filters: Any,
    ) -> List[Dict[str, Any]]:
        """
        List records for a given user with optional filters.
        Subclasses should override for custom filter logic.
        """
        clauses = [f"{self.user_id_column} = :user_id"]
        params: Dict[str, Any] = {
            "user_id": str(user_id),
            "limit": limit,
            "offset": offset,
        }

        for key, value in filters.items():
            if value is not None:
                clauses.append(f"{key} = :{key}")
                params[key] = value if not isinstance(value, UUID) else str(value)

        where = " AND ".join(clauses)
        query = text(
            f"SELECT * FROM {self.table_name} "
            f"WHERE {where} "
            f"ORDER BY created_at DESC "
            f"LIMIT :limit OFFSET :offset"
        )
        result = await session.execute(query, params)
        return [dict(row) for row in result.mappings().all()]

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------
    async def create(
        self,
        session: AsyncSession,
        user_id: UUID,
        data: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Insert a new record and return it."""
        data = {k: v for k, v in data.items() if v is not None}
        # Only set user_id column if the column actually exists on this
        # table (skipped for tables where user_id_column == 'id').
        if self.user_id_column == "user_id":
            data["user_id"] = str(user_id)

        # Serialize complex types for JSONB / array columns
        for key, value in data.items():
            if isinstance(value, UUID):
                data[key] = str(value)
            elif isinstance(value, datetime):
                data[key] = value.isoformat()
            elif isinstance(value, list) and key not in self._array_columns():
                # Assume JSONB — leave as is (asyncpg handles dicts/lists)
                pass

        columns = ", ".join(data.keys())
        placeholders = ", ".join(f":{k}" for k in data.keys())

        query = text(
            f"INSERT INTO {self.table_name} ({columns}) "
            f"VALUES ({placeholders}) "
            f"RETURNING *"
        )
        result = await session.execute(query, data)
        row = result.mappings().first()
        return dict(row) if row else data

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------
    async def update(
        self,
        session: AsyncSession,
        record_id: UUID,
        user_id: UUID,
        data: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Update a record by ID scoped to ``user_id``. Returns the updated
        row, or ``{}`` if no row matched (either nonexistent or owned by
        another user).
        """
        data = {k: v for k, v in data.items() if v is not None}
        if not data:
            existing = await self.get(session, record_id, user_id)
            return existing or {}

        # Serialize
        for key, value in list(data.items()):
            if isinstance(value, UUID):
                data[key] = str(value)
            elif isinstance(value, datetime):
                data[key] = value.isoformat()

        set_clause = ", ".join(f"{k} = :{k}" for k in data.keys())
        data["id"] = str(record_id)
        data["user_id"] = str(user_id)

        query = text(
            f"UPDATE {self.table_name} SET {set_clause} "
            f"WHERE id = :id AND {self.user_id_column} = :user_id "
            f"RETURNING *"
        )
        result = await session.execute(query, data)
        row = result.mappings().first()
        return dict(row) if row else {}

    # ------------------------------------------------------------------
    # Delete
    # ------------------------------------------------------------------
    async def delete(
        self,
        session: AsyncSession,
        record_id: UUID,
        user_id: UUID,
    ) -> bool:
        """Delete a record scoped to ``user_id``. Returns True if a row was deleted."""
        query = text(
            f"DELETE FROM {self.table_name} "
            f"WHERE id = :id AND {self.user_id_column} = :user_id"
        )
        result = await session.execute(
            query, {"id": str(record_id), "user_id": str(user_id)}
        )
        return result.rowcount > 0

    # ------------------------------------------------------------------
    # Bulk operations
    # ------------------------------------------------------------------
    async def bulk_update_status_for_user(
        self,
        session: AsyncSession,
        record_ids: List[str],
        user_id: UUID,
        new_status: str,
    ) -> int:
        """
        Set ``status`` on a list of records, but only those owned by
        ``user_id``. Returns the count actually updated. Safe replacement
        for any old unscoped ``bulk_update_status``.
        """
        if not record_ids:
            return 0
        query = text(
            f"UPDATE {self.table_name} SET status = :status "
            f"WHERE id = ANY(:ids) AND {self.user_id_column} = :user_id"
        )
        result = await session.execute(
            query,
            {
                "status": new_status,
                "ids": [str(rid) for rid in record_ids],
                "user_id": str(user_id),
            },
        )
        return result.rowcount or 0

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _array_columns(self) -> set:
        """
        Override in subclasses to list columns that are PostgreSQL ARRAY type
        (vs JSONB). This affects serialization.
        """
        return set()
