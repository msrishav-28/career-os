"""
System control API routes.

Implements the System Control endpoints from API_CONTRACTS.md §4:
  - POST /system/pause
  - POST /system/resume
  - GET  /system/status

Uses Redis to store per-user system state for instant pause/resume.

SECURITY NOTE: pause/resume were previously global (a single shared
Redis key meant any authenticated user could halt automation for every
user). Status is now keyed per-user — one user's pause does not affect
another user's sending pipeline.
"""
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime, timezone
import uuid

from db.session import get_db_session
from db import messages_repo, activity_repo
from auth import get_current_user, CurrentUser
from services.redis_service import redis_service
from config.settings import settings

router = APIRouter()


# ---------------------------------------------------------------------------
# Redis key helpers (per-user)
# ---------------------------------------------------------------------------
def _status_key(user_id: str) -> str:
    return f"careeros:user:{user_id}:system:status"


def _paused_at_key(user_id: str) -> str:
    return f"careeros:user:{user_id}:system:paused_at"


def _get_user_status(user_id: str) -> str:
    """Get current system status for a user (defaults to 'active')."""
    try:
        status = redis_service.get(_status_key(user_id))
        return status or "active"
    except Exception:
        return "active"


@router.post("/pause")
async def pause_system(
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user),
):
    """
    Pause message generation and sending for the authenticated user.

    Per API_CONTRACTS.md §4: POST /system/pause
    Backend for the Emergency Stop button — affects only the caller's
    automation pipeline.
    """
    now = datetime.now(timezone.utc).isoformat()
    uid = current_user["id"]

    redis_service.set(_status_key(uid), "paused")
    redis_service.set(_paused_at_key(uid), now)

    await activity_repo.log(
        session,
        uuid.UUID(uid),
        action_type="system_pause",
        metadata={"paused_at": now},
    )

    return {
        "success": True,
        "data": {"system_status": "paused", "paused_at": now},
    }


@router.post("/resume")
async def resume_system(
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Resume message generation and sending for the authenticated user."""
    now = datetime.now(timezone.utc).isoformat()
    uid = current_user["id"]

    redis_service.set(_status_key(uid), "active")
    redis_service.delete(_paused_at_key(uid))

    await activity_repo.log(
        session,
        uuid.UUID(uid),
        action_type="system_resume",
        metadata={"resumed_at": now},
    )

    return {
        "success": True,
        "data": {"system_status": "active", "resumed_at": now},
    }


@router.get("/status")
async def get_system_status(
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user),
):
    """
    Get current system status including health checks (for the caller).

    Per API_CONTRACTS.md §4: GET /system/status
    """
    uid = uuid.UUID(current_user["id"])
    system_status = _get_user_status(current_user["id"])

    pending = await messages_repo.list(session, uid, status="draft", limit=1000)
    sent_today = await messages_repo.count_sent_today(session, uid)

    db_ok = True  # If we're here, the DB is working
    redis_ok = False
    ai_ok = True

    try:
        redis_ok = bool(redis_service.client.ping())
    except Exception:
        redis_ok = False

    return {
        "success": True,
        "data": {
            "status": system_status,
            "pending_messages": len(pending),
            "messages_sent_today": sent_today,
            "daily_limit": settings.EMAIL_DAILY_LIMIT,
            "health": {
                "database": "healthy" if db_ok else "unhealthy",
                "queue": "healthy" if redis_ok else "unhealthy",
                "ai_service": "healthy" if ai_ok else "unhealthy",
            },
        },
    }


def is_system_paused(user_id: str) -> bool:
    """
    Utility for background tasks to check if a user's automation is paused.

    Usage in Celery tasks::

        from api.routes.system import is_system_paused
        if is_system_paused(user_id):
            continue  # skip this user

    The signature requires ``user_id`` because pause state is per-user.
    Callers that used to invoke this with no argument must be updated.
    """
    return _get_user_status(user_id) == "paused"
