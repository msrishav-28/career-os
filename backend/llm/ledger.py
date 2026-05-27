"""
LLM call ledger — durable per-call audit trail.

Every router.complete() call lands a row in ``llm_calls`` (Alembic
migration 0005). This module provides:

  - ``record_call(...)``: fire-and-forget insert, called by the router
    after a successful or failed LLM call. Failure to write the
    ledger MUST NOT break the user's request — exceptions are logged
    and swallowed.
  - ``get_usage_summary(user_id)``: read aggregate spend for the
    ``/api/account/usage`` endpoint. Returns today, 7-day, 30-day
    totals and per-tier breakdowns.

Storage is sync psycopg2 to match ``services/vector_service.py`` —
LLM calls happen from both sync (Celery) and async (FastAPI) contexts
and a sync write is the simplest correct path for both.
"""
from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass
from typing import Any, Dict, Optional

import psycopg2
from psycopg2.extras import RealDictCursor

from config.settings import settings


logger = logging.getLogger("careeros.llm.ledger")


def _sync_db_url() -> str:
    raw = settings.DATABASE_URL or ""
    if not raw:
        return "postgresql://postgres:postgres@localhost:5432/careeros"
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql://", 1)
    if raw.startswith("postgres://"):
        return raw.replace("postgres://", "postgresql://", 1)
    return raw


def _connect():
    return psycopg2.connect(_sync_db_url())


def record_call(
    *,
    user_id: str,
    provider: str,
    tier: str,
    model: str,
    input_tokens: int = 0,
    cached_input_tokens: int = 0,
    cache_write_tokens: int = 0,
    output_tokens: int = 0,
    cost_usd: float = 0.0,
    latency_ms: int = 0,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    """
    Insert one ledger row. Never raises — ledger writes are best-effort.

    If the DB is briefly unreachable the call is lost from the ledger,
    but the user's request still succeeds. For a billing-grade audit
    we'd queue these to Redis and drain in a background task; today's
    volume doesn't justify the extra moving part.
    """
    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO llm_calls
                        (id, user_id, provider, tier, model,
                         input_tokens, cached_input_tokens, cache_write_tokens,
                         output_tokens, cost_usd, latency_ms, metadata)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                    """,
                    (
                        str(uuid.uuid4()),
                        user_id,
                        provider,
                        tier,
                        model,
                        int(input_tokens),
                        int(cached_input_tokens),
                        int(cache_write_tokens),
                        int(output_tokens),
                        float(cost_usd),
                        int(latency_ms),
                        json.dumps(metadata or {}),
                    ),
                )
            conn.commit()
    except Exception as e:
        logger.warning("ledger record_call failed (%s); request unaffected", e)


@dataclass(frozen=True)
class UsageWindow:
    cost_usd: float
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    call_count: int


@dataclass(frozen=True)
class UsageSummary:
    user_id: str
    today: UsageWindow
    last_7d: UsageWindow
    last_30d: UsageWindow
    by_tier_today: Dict[str, float]


_ZERO_WINDOW = UsageWindow(
    cost_usd=0.0,
    input_tokens=0,
    cached_input_tokens=0,
    output_tokens=0,
    call_count=0,
)


def get_usage_summary(user_id: str) -> UsageSummary:
    """
    Aggregate the caller's spend across today / last 7 days / last 30 days.

    The endpoint that exposes this should be cheap to call (it backs a
    small UI widget) — we keep the query to a single round-trip with
    three FILTER clauses and one GROUP BY for tier breakdown.
    """
    sql_main = """
        SELECT
          COALESCE(SUM(cost_usd) FILTER (WHERE created_at >= CURRENT_DATE), 0)                AS cost_today,
          COALESCE(SUM(input_tokens) FILTER (WHERE created_at >= CURRENT_DATE), 0)            AS in_today,
          COALESCE(SUM(cached_input_tokens) FILTER (WHERE created_at >= CURRENT_DATE), 0)     AS cin_today,
          COALESCE(SUM(output_tokens) FILTER (WHERE created_at >= CURRENT_DATE), 0)           AS out_today,
          COALESCE(COUNT(*) FILTER (WHERE created_at >= CURRENT_DATE), 0)                     AS n_today,

          COALESCE(SUM(cost_usd) FILTER (WHERE created_at >= NOW() - INTERVAL '7 days'), 0)            AS cost_7d,
          COALESCE(SUM(input_tokens) FILTER (WHERE created_at >= NOW() - INTERVAL '7 days'), 0)        AS in_7d,
          COALESCE(SUM(cached_input_tokens) FILTER (WHERE created_at >= NOW() - INTERVAL '7 days'), 0) AS cin_7d,
          COALESCE(SUM(output_tokens) FILTER (WHERE created_at >= NOW() - INTERVAL '7 days'), 0)       AS out_7d,
          COALESCE(COUNT(*) FILTER (WHERE created_at >= NOW() - INTERVAL '7 days'), 0)                 AS n_7d,

          COALESCE(SUM(cost_usd) FILTER (WHERE created_at >= NOW() - INTERVAL '30 days'), 0)            AS cost_30d,
          COALESCE(SUM(input_tokens) FILTER (WHERE created_at >= NOW() - INTERVAL '30 days'), 0)        AS in_30d,
          COALESCE(SUM(cached_input_tokens) FILTER (WHERE created_at >= NOW() - INTERVAL '30 days'), 0) AS cin_30d,
          COALESCE(SUM(output_tokens) FILTER (WHERE created_at >= NOW() - INTERVAL '30 days'), 0)       AS out_30d,
          COALESCE(COUNT(*) FILTER (WHERE created_at >= NOW() - INTERVAL '30 days'), 0)                 AS n_30d
        FROM llm_calls
        WHERE user_id = %s
    """
    sql_by_tier = """
        SELECT tier, COALESCE(SUM(cost_usd), 0) AS cost
        FROM llm_calls
        WHERE user_id = %s AND created_at >= CURRENT_DATE
        GROUP BY tier
    """

    try:
        with _connect() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(sql_main, (user_id,))
                main_row = cur.fetchone() or {}
                cur.execute(sql_by_tier, (user_id,))
                tier_rows = cur.fetchall() or []
    except Exception as e:
        logger.warning("get_usage_summary failed (%s); returning zeros", e)
        return UsageSummary(
            user_id=user_id,
            today=_ZERO_WINDOW,
            last_7d=_ZERO_WINDOW,
            last_30d=_ZERO_WINDOW,
            by_tier_today={},
        )

    def _w(prefix: str) -> UsageWindow:
        return UsageWindow(
            cost_usd=float(main_row.get(f"cost_{prefix}", 0) or 0),
            input_tokens=int(main_row.get(f"in_{prefix}", 0) or 0),
            cached_input_tokens=int(main_row.get(f"cin_{prefix}", 0) or 0),
            output_tokens=int(main_row.get(f"out_{prefix}", 0) or 0),
            call_count=int(main_row.get(f"n_{prefix}", 0) or 0),
        )

    return UsageSummary(
        user_id=user_id,
        today=_w("today"),
        last_7d=_w("7d"),
        last_30d=_w("30d"),
        by_tier_today={r["tier"]: float(r["cost"]) for r in tier_rows},
    )
