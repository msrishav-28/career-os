"""
Rate limiting dependency factory for FastAPI.

Phase-4 hardening
-----------------
The previous version was **fail-open**: when Redis was unreachable,
every limited endpoint silently allowed every request. That's the
worst possible default — an attacker who can take Redis off the
network instantly removes the limiter.

This version is **fail-soft with a circuit breaker**:

  - When Redis is reachable: enforce the limit normally.
  - When Redis is briefly unreachable (single failure): allow the
    request, log loudly to Sentry. Single Redis blips shouldn't 503
    the whole app.
  - When Redis stays unreachable for ``_OUTAGE_THRESHOLD_SECONDS``
    consecutively: flip to **fail-closed** — every rate-limited
    endpoint returns 503 until Redis recovers. Better to drop
    traffic than to let an attacker bypass the limiter indefinitely.

The breaker state lives in a small process-local dict; in a
multi-worker deployment each worker maintains its own counter.
That's fine for the threshold semantics (each worker independently
notices the outage in ~60s).
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Dict

from fastapi import Depends, HTTPException, Request, status

from auth.dependencies import CurrentUser, get_current_user


logger = logging.getLogger("careeros.rate_limit")


# ---------------------------------------------------------------------------
# Circuit-breaker state
# ---------------------------------------------------------------------------
_OUTAGE_THRESHOLD_SECONDS = 60
_state_lock = threading.Lock()
_breaker: Dict[str, float] = {
    "first_failure_at": 0.0,   # epoch seconds; 0 means "no current outage"
    "last_failure_at": 0.0,
    "consecutive_failures": 0,
}


def _record_redis_failure() -> bool:
    """
    Record a Redis failure; return True if we've crossed the
    consecutive-outage threshold and should now fail closed.
    """
    now = time.time()
    with _state_lock:
        if _breaker["first_failure_at"] == 0.0:
            _breaker["first_failure_at"] = now
        _breaker["last_failure_at"] = now
        _breaker["consecutive_failures"] += 1
        in_outage_for = now - _breaker["first_failure_at"]
    return in_outage_for >= _OUTAGE_THRESHOLD_SECONDS


def _record_redis_success() -> None:
    """Reset the breaker once Redis answers normally again."""
    with _state_lock:
        if _breaker["first_failure_at"] != 0.0:
            outage_duration = time.time() - _breaker["first_failure_at"]
            logger.info(
                "rate-limit: Redis recovered after %.1fs outage (%d failures)",
                outage_duration,
                _breaker["consecutive_failures"],
            )
        _breaker["first_failure_at"] = 0.0
        _breaker["last_failure_at"] = 0.0
        _breaker["consecutive_failures"] = 0


def _send_to_sentry(exception: Exception, *, fail_closed: bool) -> None:
    """Best-effort Sentry breadcrumb so a sustained outage is visible."""
    try:
        import sentry_sdk  # type: ignore[import-not-found]

        with sentry_sdk.push_scope() as scope:
            scope.set_tag("subsystem", "rate_limit")
            scope.set_tag("fail_closed", str(fail_closed))
            scope.set_extra(
                "consecutive_failures", _breaker["consecutive_failures"]
            )
            sentry_sdk.capture_exception(exception)
    except Exception:  # pragma: no cover — Sentry is optional
        pass


# ---------------------------------------------------------------------------
# FastAPI dependency factory
# ---------------------------------------------------------------------------
def rate_limit(
    action: str,
    max_per_minute: int = 60,
    window_seconds: int = 60,
):
    """
    Build a FastAPI dependency that enforces a per-user rate limit.

    Usage::

        @router.post("/generate")
        async def generate(
            ...,
            _: None = Depends(rate_limit("message_generate", 10)),
        ): ...
    """

    async def _check_rate(
        request: Request,
        current_user: CurrentUser = Depends(get_current_user),
    ) -> None:
        user_id = current_user["id"]

        try:
            from services.redis_service import redis_service

            allowed, current_count = redis_service.check_rate_limit(
                user_id=user_id,
                action_type=action,
                limit=max_per_minute,
                window_seconds=window_seconds,
            )
        except Exception as e:  # noqa: BLE001 — any Redis hiccup
            fail_closed = _record_redis_failure()
            logger.warning(
                "rate-limit: Redis check failed (%s); failures=%d, fail_closed=%s",
                e,
                _breaker["consecutive_failures"],
                fail_closed,
            )
            _send_to_sentry(e, fail_closed=fail_closed)
            if fail_closed:
                # The outage has lasted long enough that we no longer
                # trust silently allowing requests.
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "success": False,
                        "error": {
                            "code": "RATE_LIMITER_UNAVAILABLE",
                            "message": "Rate limiter is unavailable; try again shortly.",
                        },
                    },
                    headers={"Retry-After": "30"},
                )
            # Short outage — allow the request, but the alert above is
            # already in flight.
            return

        # Redis answered — make sure the breaker is reset.
        _record_redis_success()

        request.state.rate_limit_remaining = max(0, max_per_minute - current_count)
        request.state.rate_limit_limit = max_per_minute

        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "success": False,
                    "error": {
                        "code": "RATE_LIMIT_EXCEEDED",
                        "message": (
                            f"Too many requests. Limit: {max_per_minute} per {window_seconds}s."
                        ),
                        "retry_after": window_seconds,
                    },
                },
                headers={
                    "Retry-After": str(window_seconds),
                    "X-RateLimit-Limit": str(max_per_minute),
                    "X-RateLimit-Remaining": "0",
                },
            )

    return _check_rate
