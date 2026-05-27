"""
Per-user daily LLM budget.

The cost-zero hosting plan (Vercel + Fly.io + Supabase + Upstash) only
holds at SaaS economics if no single user can burn through the
operator's monthly margin. This module enforces a hard $/user/day cap
checked atomically in Redis before every LLM call.

Strategy:

    key = "llm_budget:<user_id>:<YYYY-MM-DD UTC>"
    INCRBYFLOAT key <cost_usd>        -> atomic accumulator
    EXPIRE key 172800                 -> 48h TTL covers timezone slop
    GET key                           -> spent_today

    if spent_today + estimated_call_cost > cap:
        raise BudgetExceeded(retry_after_seconds=seconds_until_midnight_utc)

Default cap: 0.50 USD/user/day -> $15/user/month max if maxed every
day. At realistic usage (~$0.10-0.50/user/month from the Phase-2
projection) the cap is purely a circuit breaker.

Per-user overrides live in a Redis hash ``llm_budget_overrides`` so a
support session can raise a specific user's cap without redeploying.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from services.redis_service import redis_service


# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------
DEFAULT_DAILY_CAP_USD: float = 0.50

# Time-to-live on a daily counter key. 48h is enough to span any
# timezone-induced day boundary while keeping the key garbage-collected.
_KEY_TTL_SECONDS: int = 48 * 60 * 60

_OVERRIDE_HASH = "llm_budget_overrides"


class BudgetExceeded(Exception):
    """Raised when a user's daily LLM spend would exceed their cap."""

    def __init__(
        self,
        user_id: str,
        spent_usd: float,
        cap_usd: float,
        retry_after_seconds: int,
    ):
        self.user_id = user_id
        self.spent_usd = spent_usd
        self.cap_usd = cap_usd
        self.retry_after_seconds = retry_after_seconds
        super().__init__(
            f"User {user_id} has spent ${spent_usd:.4f} today "
            f"(cap ${cap_usd:.2f}); retry in {retry_after_seconds}s"
        )


@dataclass(frozen=True)
class BudgetStatus:
    user_id: str
    spent_usd: float
    cap_usd: float
    remaining_usd: float


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _seconds_until_midnight_utc() -> int:
    now = datetime.now(timezone.utc)
    tomorrow = now.replace(hour=0, minute=0, second=0, microsecond=0)
    # next midnight = today's date + 1 day
    from datetime import timedelta
    next_midnight = tomorrow + timedelta(days=int(now > tomorrow) + 1) if now >= tomorrow else tomorrow
    # Simpler form: compute via date arithmetic.
    next_midnight = (now + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return max(1, int((next_midnight - now).total_seconds()))


def _key(user_id: str) -> str:
    return f"llm_budget:{user_id}:{_today_utc()}"


def get_cap(user_id: str) -> float:
    """Return this user's effective daily cap (override or default)."""
    raw = redis_service.client.hget(_OVERRIDE_HASH, user_id)
    if raw is None:
        return DEFAULT_DAILY_CAP_USD
    try:
        return float(raw)
    except (TypeError, ValueError):
        return DEFAULT_DAILY_CAP_USD


def set_cap(user_id: str, cap_usd: Optional[float]) -> None:
    """Override a user's daily cap. Pass ``None`` to reset to default."""
    if cap_usd is None:
        redis_service.client.hdel(_OVERRIDE_HASH, user_id)
    else:
        redis_service.client.hset(_OVERRIDE_HASH, user_id, str(cap_usd))


def get_status(user_id: str) -> BudgetStatus:
    """Return today's spend + cap + remaining for a user."""
    raw = redis_service.client.get(_key(user_id))
    spent = float(raw) if raw else 0.0
    cap = get_cap(user_id)
    return BudgetStatus(
        user_id=user_id,
        spent_usd=spent,
        cap_usd=cap,
        remaining_usd=max(0.0, cap - spent),
    )


# ---------------------------------------------------------------------------
# Enforcement
# ---------------------------------------------------------------------------
def check_before_call(user_id: str, estimated_usd: float) -> BudgetStatus:
    """
    Verify a planned call is within budget without charging.

    Raises ``BudgetExceeded`` if the estimated call would push the user
    over their cap. Use this when you can predict cost up-front
    (token-counted prompts). The router calls this before dispatching.
    """
    status = get_status(user_id)
    projected = status.spent_usd + max(0.0, estimated_usd)
    if projected > status.cap_usd:
        raise BudgetExceeded(
            user_id=user_id,
            spent_usd=status.spent_usd,
            cap_usd=status.cap_usd,
            retry_after_seconds=_seconds_until_midnight_utc(),
        )
    return status


def record_actual(user_id: str, actual_usd: float) -> BudgetStatus:
    """
    Charge a user for an actual call. Atomic; safe under concurrent
    workers because INCRBYFLOAT is server-side.

    Returns the post-charge ``BudgetStatus``. Negative ``actual_usd``
    is silently clamped to 0 — refunds/credits go through ``set_cap``,
    not negative charges.
    """
    charge = max(0.0, actual_usd)
    if charge == 0:
        return get_status(user_id)

    key = _key(user_id)
    pipe = redis_service.client.pipeline()
    pipe.incrbyfloat(key, charge)
    pipe.expire(key, _KEY_TTL_SECONDS)
    new_spent_raw, _ = pipe.execute()
    new_spent = float(new_spent_raw)

    cap = get_cap(user_id)
    return BudgetStatus(
        user_id=user_id,
        spent_usd=new_spent,
        cap_usd=cap,
        remaining_usd=max(0.0, cap - new_spent),
    )


def reset_today(user_id: str) -> None:
    """Wipe today's counter for a user (support / debugging only)."""
    redis_service.client.delete(_key(user_id))
