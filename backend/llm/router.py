"""
LLM router — the single front door for every LLM call in the backend.

Why this exists
---------------
Every LLM call funnels through here so we get four guarantees in one
place that would otherwise be sprinkled across the codebase:

1. **Tiered routing** — cheap models for cheap work, expensive models
   only for outbound message generation. ``triage`` -> Claude Haiku
   4.5 (~$1/M output). ``outbound`` -> Claude Sonnet 4.7 (~$15/M
   output). Discovery-style batch jobs use Anthropic's Batch API for
   a 50% discount.

2. **Prompt caching** — every router method accepts a ``cached_system``
   parameter that gets wrapped with ``cache_control: {type:"ephemeral"}``
   so stable context (system prompt, user profile, examples) gets the
   90% cache-hit discount on repeat calls. Callers don't have to know
   about the cache-control wire format.

3. **Per-user budget enforcement** — every call is preceded by a
   ``budget.check_before_call`` and followed by a
   ``budget.record_actual``. A user that exceeds their daily cap gets
   a clear ``BudgetExceeded`` exception that maps to HTTP 429 at the
   route layer.

4. **Provider fallback** — if Anthropic returns a 5xx (overloaded,
   internal error) we retry once on OpenAI with the same prompt. The
   token budget is computed against whichever provider actually
   served the call.

Direct ``anthropic.Anthropic()`` / ``openai.OpenAI()`` SDK usage
outside this module is discouraged — those calls bypass budget +
cost tracking.

Usage
-----

    from llm.router import router, Tier

    reply = await router.complete(
        tier=Tier.OUTBOUND,
        user_id=current_user["id"],
        cached_system=OUTREACH_SYSTEM_PROMPT,   # stable, cached
        messages=[
            {"role": "user", "content": prompt},  # dynamic, uncached
        ],
        max_tokens=600,
    )
    # reply.text                          -> the model's reply
    # reply.usage                         -> {input, cached_input, output, ...}
    # reply.cost_usd                      -> charged via budget.record_actual
    # reply.model / reply.provider        -> what actually served the call
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Union

import anthropic
from anthropic import AsyncAnthropic
import openai
from openai import AsyncOpenAI

from config.settings import settings
from llm import budget, ledger
from llm.cost import compute_cost


logger = logging.getLogger("careeros.llm")


# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------
class Tier(str, Enum):
    """Routing tier. Maps to a (model, provider) pair per the price book."""

    TRIAGE = "triage"      # Classify / score / extract — Haiku
    OUTBOUND = "outbound"  # Generate outreach messages — Sonnet
    BATCH = "batch"        # Async bulk discovery — Anthropic Batch API


class Provider(str, Enum):
    ANTHROPIC = "anthropic"
    OPENAI = "openai"


@dataclass
class LLMUsage:
    input_tokens: int = 0
    cached_input_tokens: int = 0
    cache_write_tokens: int = 0
    output_tokens: int = 0


@dataclass
class LLMReply:
    text: str
    model: str
    provider: Provider
    usage: LLMUsage
    cost_usd: float
    # Raw provider response for callers that need parts we don't surface
    # explicitly (tool_use blocks, etc.).
    raw: Any = field(default=None, repr=False)


# ---------------------------------------------------------------------------
# Model routing table
# ---------------------------------------------------------------------------
# Friendly tier -> (primary model, fallback model). Friendly model
# names are dated-snapshot-agnostic; the SDK accepts both.
_ROUTING: Dict[Tier, Dict[Provider, str]] = {
    Tier.TRIAGE: {
        Provider.ANTHROPIC: "claude-haiku-4-5",
        Provider.OPENAI: "gpt-4o-mini",
    },
    Tier.OUTBOUND: {
        Provider.ANTHROPIC: "claude-sonnet-4-7",
        Provider.OPENAI: "gpt-4o",
    },
    Tier.BATCH: {
        # Batch path is Anthropic-only — OpenAI's Batch API has a
        # different shape and we don't need it for this product yet.
        Provider.ANTHROPIC: "claude-haiku-4-5",
        Provider.OPENAI: "gpt-4o-mini",
    },
}


# ---------------------------------------------------------------------------
# Budget pre-flight estimate
# ---------------------------------------------------------------------------
# Cheap, deterministic estimate so the pre-flight budget check has
# something to work with. We deliberately over-estimate slightly
# (treat all input as uncached) so the check is conservative; the
# actual charge in ``record_actual`` uses the true cache-hit split
# from the provider response.
_CHARS_PER_TOKEN_APPROX = 4  # OpenAI rule of thumb; Anthropic is close.


def _estimate_input_tokens(
    cached_system: Optional[str], messages: List[Dict[str, Any]]
) -> int:
    chars = 0
    if cached_system:
        chars += len(cached_system)
    for m in messages:
        content = m.get("content", "")
        if isinstance(content, str):
            chars += len(content)
        elif isinstance(content, list):
            # Anthropic content block list — sum the text parts.
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    chars += len(block.get("text", ""))
    return max(1, chars // _CHARS_PER_TOKEN_APPROX)


def _estimate_call_cost(
    tier: Tier, input_tokens: int, max_output_tokens: int
) -> float:
    """Conservative pre-flight cost estimate (assumes no cache hits)."""
    model = _ROUTING[tier][Provider.ANTHROPIC]
    return compute_cost(
        model,
        input_tokens=input_tokens,
        output_tokens=max_output_tokens,
    )


# ---------------------------------------------------------------------------
# Provider clients (lazy singletons so import doesn't fail without keys)
# ---------------------------------------------------------------------------
_anthropic_client: Optional[AsyncAnthropic] = None
_openai_client: Optional[AsyncOpenAI] = None


def _get_anthropic() -> AsyncAnthropic:
    global _anthropic_client
    if _anthropic_client is None:
        if not settings.ANTHROPIC_API_KEY:
            raise RuntimeError(
                "ANTHROPIC_API_KEY is not configured. Set it in your environment "
                "to enable Claude calls."
            )
        _anthropic_client = AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
    return _anthropic_client


def _get_openai() -> AsyncOpenAI:
    global _openai_client
    if _openai_client is None:
        if not settings.OPENAI_API_KEY:
            raise RuntimeError(
                "OPENAI_API_KEY is not configured. Set it for embeddings + "
                "fallback chat."
            )
        _openai_client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
    return _openai_client


# ---------------------------------------------------------------------------
# Anthropic call
# ---------------------------------------------------------------------------
def _wrap_system_for_caching(cached_system: str) -> List[Dict[str, Any]]:
    """Build the Anthropic system-block list with ephemeral cache control.

    Prompt caching has a minimum-tokens threshold (~1024 tokens for
    Sonnet, ~2048 for Haiku at time of writing). Below that the cache
    write isn't billed and the cache_control marker is effectively a
    no-op. We attach it unconditionally — Anthropic ignores it for
    too-small prompts.
    """
    return [
        {
            "type": "text",
            "text": cached_system,
            "cache_control": {"type": "ephemeral"},
        }
    ]


async def _call_anthropic(
    *,
    model: str,
    cached_system: Optional[str],
    messages: List[Dict[str, Any]],
    max_tokens: int,
    temperature: float,
    tools: Optional[List[Dict[str, Any]]],
) -> LLMReply:
    client = _get_anthropic()

    kwargs: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if cached_system:
        kwargs["system"] = _wrap_system_for_caching(cached_system)
    if tools:
        kwargs["tools"] = tools

    resp = await client.messages.create(**kwargs)

    # Anthropic responses are content-block lists. Concatenate text blocks
    # so the simple-path caller gets a string. Callers that need tool_use
    # blocks can read ``raw``.
    text_parts: List[str] = []
    for block in resp.content:
        block_type = getattr(block, "type", None)
        if block_type == "text":
            text_parts.append(getattr(block, "text", ""))
    text = "".join(text_parts)

    u = resp.usage
    usage = LLMUsage(
        input_tokens=getattr(u, "input_tokens", 0) or 0,
        cached_input_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
        cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
        output_tokens=getattr(u, "output_tokens", 0) or 0,
    )
    cost_usd = compute_cost(
        model,
        input_tokens=usage.input_tokens,
        cached_input_tokens=usage.cached_input_tokens,
        cache_write_tokens=usage.cache_write_tokens,
        output_tokens=usage.output_tokens,
    )
    return LLMReply(
        text=text,
        model=model,
        provider=Provider.ANTHROPIC,
        usage=usage,
        cost_usd=cost_usd,
        raw=resp,
    )


# ---------------------------------------------------------------------------
# OpenAI call (fallback path)
# ---------------------------------------------------------------------------
async def _call_openai(
    *,
    model: str,
    cached_system: Optional[str],
    messages: List[Dict[str, Any]],
    max_tokens: int,
    temperature: float,
) -> LLMReply:
    client = _get_openai()

    # OpenAI uses a flat message list with role=system as the first entry.
    # Anthropic content-block lists are not portable; fall back to
    # text-only for the OpenAI path (callers already speak both).
    oai_messages: List[Dict[str, Any]] = []
    if cached_system:
        oai_messages.append({"role": "system", "content": cached_system})
    for m in messages:
        content = m.get("content", "")
        if isinstance(content, list):
            content = "".join(
                b.get("text", "") for b in content if b.get("type") == "text"
            )
        oai_messages.append({"role": m["role"], "content": content})

    resp = await client.chat.completions.create(
        model=model,
        messages=oai_messages,
        max_tokens=max_tokens,
        temperature=temperature,
    )

    choice = resp.choices[0]
    text = choice.message.content or ""

    u = resp.usage
    cached = 0
    if u and getattr(u, "prompt_tokens_details", None):
        cached = getattr(u.prompt_tokens_details, "cached_tokens", 0) or 0
    input_tokens = (u.prompt_tokens if u else 0) - cached
    output_tokens = u.completion_tokens if u else 0

    usage = LLMUsage(
        input_tokens=max(0, input_tokens),
        cached_input_tokens=cached,
        cache_write_tokens=0,
        output_tokens=output_tokens,
    )
    cost_usd = compute_cost(
        model,
        input_tokens=usage.input_tokens,
        cached_input_tokens=usage.cached_input_tokens,
        output_tokens=usage.output_tokens,
    )
    return LLMReply(
        text=text,
        model=model,
        provider=Provider.OPENAI,
        usage=usage,
        cost_usd=cost_usd,
        raw=resp,
    )


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------
# Anthropic errors we consider transient and worth a fallback attempt.
_ANTHROPIC_TRANSIENT: tuple = (
    anthropic.InternalServerError,
    anthropic.APIStatusError,
    anthropic.APITimeoutError,
    anthropic.APIConnectionError,
)


async def complete(
    *,
    tier: Tier,
    user_id: str,
    messages: List[Dict[str, Any]],
    cached_system: Optional[str] = None,
    max_tokens: int = 1024,
    temperature: float = 0.5,
    tools: Optional[List[Dict[str, Any]]] = None,
) -> LLMReply:
    """
    Run a chat completion through the tier-appropriate model.

    Args:
        tier: TRIAGE / OUTBOUND / BATCH — picks the model.
        user_id: Caller's authenticated user id. Required for budget tracking.
        messages: Anthropic-style ``[{"role": "user", "content": "..."}, ...]``.
        cached_system: System prompt that will be marked for prompt caching.
            Pass the stable parts here (system instructions, user profile
            summary, examples). The dynamic per-call text goes in ``messages``.
        max_tokens: Hard cap on output tokens. Drives the budget estimate.
        temperature: Sampling temperature.
        tools: Optional Anthropic-style tool definitions for tool use.

    Raises:
        BudgetExceeded: User has hit their daily $ cap.
        RuntimeError: Both Anthropic and OpenAI failed.
    """
    import time

    # --- Pre-flight budget check (conservative estimate) ---
    est_in = _estimate_input_tokens(cached_system, messages)
    est_cost = _estimate_call_cost(tier, est_in, max_tokens)
    if not settings.OWNER_USER_ID or str(settings.OWNER_USER_ID) != user_id:
        raise PermissionError("Cloud calls require the configured owner")
    budget.check_before_call(user_id, est_cost)

    primary_model = _ROUTING[tier][Provider.ANTHROPIC]
    fallback_model = _ROUTING[tier][Provider.OPENAI]

    started = time.perf_counter()

    # --- Primary: Anthropic ---
    try:
        reply = await _call_anthropic(
            model=primary_model,
            cached_system=cached_system,
            messages=messages,
            max_tokens=max_tokens,
            temperature=temperature,
            tools=tools,
        )
    except _ANTHROPIC_TRANSIENT as e:
        logger.warning(
            "Anthropic transient failure (%s); falling back to OpenAI %s",
            e.__class__.__name__,
            fallback_model,
        )
        reply = await _call_openai(
            model=fallback_model,
            cached_system=cached_system,
            messages=messages,
            max_tokens=max_tokens,
            temperature=temperature,
        )

    latency_ms = int((time.perf_counter() - started) * 1000)

    # --- Post-call charge with actual cost ---
    budget.record_actual(user_id, reply.cost_usd)

    # --- Persist to the ledger (best-effort; never raises) ---
    ledger.record_call(
        user_id=user_id,
        provider=reply.provider.value,
        tier=tier.value,
        model=reply.model,
        input_tokens=reply.usage.input_tokens,
        cached_input_tokens=reply.usage.cached_input_tokens,
        cache_write_tokens=reply.usage.cache_write_tokens,
        output_tokens=reply.usage.output_tokens,
        cost_usd=reply.cost_usd,
        latency_ms=latency_ms,
    )

    return reply


# ---------------------------------------------------------------------------
# Embeddings (OpenAI text-embedding-3-small)
# ---------------------------------------------------------------------------
async def embed(
    *,
    user_id: str,
    text: Union[str, List[str]],
    model: str = "text-embedding-3-small",
) -> List[List[float]]:
    """
    Embed one or many strings. Returns a list of vectors (one per input).

    Embeddings cost is negligible (~$0.02 per 1M tokens) but still
    flows through the budget so abuse via the /profile/store endpoint
    is bounded.
    """
    inputs = [text] if isinstance(text, str) else text
    if not inputs:
        return []

    # Conservative pre-flight: assume ~25 tokens per item.
    est_tokens = max(1, sum(len(s) for s in inputs) // _CHARS_PER_TOKEN_APPROX)
    est_cost = compute_cost(model, input_tokens=est_tokens)
    if not settings.OWNER_USER_ID or str(settings.OWNER_USER_ID) != user_id:
        raise PermissionError("Cloud calls require the configured owner")
    budget.check_before_call(user_id, est_cost)

    client = _get_openai()
    resp = await client.embeddings.create(model=model, input=inputs)
    vectors = [d.embedding for d in resp.data]

    actual_in = resp.usage.prompt_tokens if resp.usage else est_tokens
    actual_cost = compute_cost(model, input_tokens=actual_in)
    budget.record_actual(user_id, actual_cost)
    return vectors


# ---------------------------------------------------------------------------
# Synchronous wrappers — Celery tasks run sync code; offer a thin shim so
# they don't each have to spin up an event loop.
# ---------------------------------------------------------------------------
def complete_sync(**kwargs: Any) -> LLMReply:
    return asyncio.run(complete(**kwargs))


def embed_sync(**kwargs: Any) -> List[List[float]]:
    return asyncio.run(embed(**kwargs))


# ---------------------------------------------------------------------------
# Public surface
# ---------------------------------------------------------------------------
__all__ = [
    "Tier",
    "Provider",
    "LLMUsage",
    "LLMReply",
    "complete",
    "complete_sync",
    "embed",
    "embed_sync",
]
