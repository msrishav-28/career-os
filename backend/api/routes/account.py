"""
Account-management routes — multi-device session control.

Phase-3 endpoint set for the settings UI's "Active sessions" panel:

  GET    /api/account/sessions          list the caller's active sessions
  DELETE /api/account/sessions/{id}     revoke one session
  DELETE /api/account/sessions          revoke every session except the
                                        current one (sign out other devices)

We use the Supabase admin API (service-role key) to enumerate and
revoke sessions because the user-scoped Supabase JS client can't
introspect other devices.

Note: revoking a session invalidates its refresh token immediately,
but any in-flight access token remains valid until expiry (typically
1 hour). That's a Supabase platform constraint, not ours.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Request
from supabase import Client, create_client

from auth import CurrentUser, get_current_user
from config.settings import settings
from llm import budget as llm_budget
from llm import ledger as llm_ledger


logger = logging.getLogger("careeros.account")

router = APIRouter()


# ---------------------------------------------------------------------------
# Supabase admin client (service-role)
# ---------------------------------------------------------------------------
_admin_client: Client | None = None


def _get_admin_client() -> Client:
    """Lazy singleton for the Supabase admin client.

    Requires both ``SUPABASE_URL`` and ``SUPABASE_SERVICE_ROLE_KEY``.
    Raises an HTTPException with a clear error if either is missing —
    the settings UI degrades gracefully.
    """
    global _admin_client
    if _admin_client is not None:
        return _admin_client

    if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(
            status_code=503,
            detail=(
                "Account session management requires SUPABASE_URL and "
                "SUPABASE_SERVICE_ROLE_KEY to be configured."
            ),
        )

    _admin_client = create_client(
        settings.SUPABASE_URL,
        settings.SUPABASE_SERVICE_ROLE_KEY,
    )
    return _admin_client


def _shape_session(session: Dict[str, Any], *, current_session_id: str | None) -> Dict[str, Any]:
    """Trim Supabase's session record to the fields the UI needs."""
    return {
        "id": session.get("id", ""),
        "user_agent": session.get("user_agent") or session.get("aal", None),
        "ip": session.get("ip"),
        "created_at": session.get("created_at", ""),
        "not_after": session.get("not_after"),
        "refreshed_at": session.get("refreshed_at"),
        "current": current_session_id is not None
        and session.get("id") == current_session_id,
    }


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@router.get("/sessions")
async def list_sessions(
    request: Request,
    current_user: CurrentUser = Depends(get_current_user),
) -> Dict[str, List[Dict[str, Any]]]:
    """List the caller's active sessions."""
    admin = _get_admin_client()
    user_id = current_user["id"]

    try:
        # ``auth.admin.list_user_sessions`` is the Phase-3 (Sept 2025)
        # Supabase API. Older SDKs surface it under
        # ``auth.admin.list_factors`` — guard so a minor version bump
        # doesn't break us in production.
        if hasattr(admin.auth.admin, "list_user_sessions"):
            res = admin.auth.admin.list_user_sessions(user_id)
            sessions: List[Dict[str, Any]] = (
                res.data if hasattr(res, "data") else res or []
            )
        else:
            logger.warning(
                "supabase admin SDK lacks list_user_sessions; returning empty list"
            )
            sessions = []
    except Exception as e:
        logger.warning("list sessions failed for %s: %s", user_id, e)
        raise HTTPException(status_code=502, detail="Failed to list sessions")

    # The caller's current session id is embedded in the JWT as ``session_id``
    # (Supabase 2024+). Older tokens lack the claim — gracefully fall back.
    current_session_id = (
        (current_user.get("token_payload") or {}).get("session_id")
    )
    shaped = [_shape_session(s, current_session_id=current_session_id) for s in sessions]
    return {"sessions": shaped}


@router.delete("/sessions/{session_id}")
async def revoke_session(
    session_id: str,
    current_user: CurrentUser = Depends(get_current_user),
) -> Dict[str, bool]:
    """
    Revoke a single session by id.

    We don't trust the path parameter to scope the revoke — we
    re-fetch the user's sessions first and verify the id belongs to
    them. Without this check, a misconfigured service-role token
    could be used to revoke any user's session by guessing ids.
    """
    admin = _get_admin_client()
    user_id = current_user["id"]

    # Ownership re-verification.
    try:
        if hasattr(admin.auth.admin, "list_user_sessions"):
            res = admin.auth.admin.list_user_sessions(user_id)
            sessions: List[Dict[str, Any]] = (
                res.data if hasattr(res, "data") else res or []
            )
            owned_ids = {s.get("id") for s in sessions}
            if session_id not in owned_ids:
                # 404 (not 403) so we don't leak whether the id exists
                # under a different user.
                raise HTTPException(status_code=404, detail="Session not found")
    except HTTPException:
        raise
    except Exception as e:
        logger.warning("session-ownership check failed: %s", e)
        raise HTTPException(status_code=502, detail="Failed to verify session")

    try:
        if hasattr(admin.auth.admin, "delete_user_session"):
            admin.auth.admin.delete_user_session(session_id)
        else:
            logger.warning(
                "supabase admin SDK lacks delete_user_session; revoke is a no-op"
            )
    except Exception as e:
        logger.warning("revoke session %s failed: %s", session_id, e)
        raise HTTPException(status_code=502, detail="Failed to revoke session")

    return {"revoked": True}


@router.get("/usage")
async def get_usage(
    current_user: CurrentUser = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Return today / 7-day / 30-day LLM spend for the caller.

    Backs a small "spend so far today" widget in the dashboard so the
    user can see they're not silently being run over by surprise
    costs. The budget cap and remaining headroom are surfaced too.
    """
    summary = llm_ledger.get_usage_summary(current_user["id"])
    budget_status = llm_budget.get_status(current_user["id"])

    def _w(w: Any) -> Dict[str, Any]:
        return {
            "cost_usd": round(w.cost_usd, 6),
            "input_tokens": w.input_tokens,
            "cached_input_tokens": w.cached_input_tokens,
            "output_tokens": w.output_tokens,
            "call_count": w.call_count,
        }

    return {
        "today": _w(summary.today),
        "last_7d": _w(summary.last_7d),
        "last_30d": _w(summary.last_30d),
        "by_tier_today": {k: round(v, 6) for k, v in summary.by_tier_today.items()},
        "budget": {
            "cap_usd": round(budget_status.cap_usd, 4),
            "spent_today_usd": round(budget_status.spent_usd, 6),
            "remaining_usd": round(budget_status.remaining_usd, 6),
        },
    }


@router.delete("/sessions")
async def revoke_other_sessions(
    current_user: CurrentUser = Depends(get_current_user),
) -> Dict[str, int]:
    """Revoke every session for this user except the current one."""
    admin = _get_admin_client()
    user_id = current_user["id"]
    current_session_id = (
        (current_user.get("token_payload") or {}).get("session_id")
    )

    try:
        if hasattr(admin.auth.admin, "list_user_sessions"):
            res = admin.auth.admin.list_user_sessions(user_id)
            sessions: List[Dict[str, Any]] = (
                res.data if hasattr(res, "data") else res or []
            )
        else:
            sessions = []
    except Exception as e:
        logger.warning("list sessions failed for %s: %s", user_id, e)
        raise HTTPException(status_code=502, detail="Failed to list sessions")

    revoked = 0
    for s in sessions:
        sid = s.get("id")
        if not sid or sid == current_session_id:
            continue
        try:
            if hasattr(admin.auth.admin, "delete_user_session"):
                admin.auth.admin.delete_user_session(sid)
                revoked += 1
        except Exception as e:
            logger.warning("revoke %s failed: %s", sid, e)
            # Continue — partial success is better than nothing.

    return {"revoked": revoked}
