"""Database transactions for public health checks, owner requests, and background jobs."""
from __future__ import annotations

import json
from typing import AsyncGenerator, Optional

from fastapi import Depends
from auth import CurrentUser, get_current_user
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from config.settings import settings


# ---------------------------------------------------------------------------
# Engine construction
# ---------------------------------------------------------------------------
def _normalize_db_url(raw: str) -> str:
    """
    Normalize a Postgres connection string to the asyncpg dialect.

    Render and many other hosts hand out ``postgres://...``. asyncpg
    requires ``postgresql+asyncpg://``. We rewrite both ``postgres://``
    and ``postgresql://`` so values copied verbatim from dashboards work.

    Returns a safe localhost default when ``raw`` is empty so unit tests
    and CI can import the app without a configured DB.
    """
    if not raw:
        return "postgresql+asyncpg://postgres:postgres@localhost:5432/careeros"
    if raw.startswith("postgresql+asyncpg://"):
        return raw
    if raw.startswith("postgresql://"):
        return raw.replace("postgresql://", "postgresql+asyncpg://", 1)
    if raw.startswith("postgres://"):
        return raw.replace("postgres://", "postgresql+asyncpg://", 1)
    return raw


_async_url = _normalize_db_url(settings.DATABASE_URL or "")

engine = create_async_engine(
    _async_url,
    echo=False,
    hide_parameters=True,
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True,
)

_async_session_factory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


# ---------------------------------------------------------------------------
# RLS helpers
# ---------------------------------------------------------------------------
async def set_session_user(session: AsyncSession, user_id: Optional[str]) -> None:
    """
    Push the authenticated user_id into the Postgres session so RLS
    policies that read ``auth.uid()`` (which is defined as
    ``COALESCE((current_setting('request.jwt.claims', true)::jsonb)->>'sub', '')``)
    apply correctly.

    Pass ``None`` to clear the claim (e.g. unauthenticated public
    endpoints). The ``true`` third argument to ``set_config`` makes the
    setting transaction-local so it does not leak between sessions in
    the pool.
    """
    if user_id:
        claims = json.dumps({"sub": str(user_id)})
        await session.execute(
            text("SELECT set_config('request.jwt.claims', :claims, true)"),
            {"claims": claims},
        )
    else:
        await session.execute(
            text("SELECT set_config('request.jwt.claims', '', true)")
        )


# ---------------------------------------------------------------------------
# FastAPI dependencies
# ---------------------------------------------------------------------------
async def open_db_session() -> AsyncGenerator[AsyncSession, None]:
    async with _async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_db_session(owner: CurrentUser = Depends(get_current_user),
                         session: AsyncSession = Depends(open_db_session)) -> AsyncSession:
    await set_session_user(session, owner["id"])
    return session


# For Celery / scripts (non-FastAPI contexts)
# ---------------------------------------------------------------------------
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    """Return the session factory for use outside of FastAPI."""
    return _async_session_factory
