"""
Model price book + cost computation.

Single source of truth for per-million-token prices on the models we
route to. Prices are expressed in USD per 1M tokens and segregated by
billing category (cached input, uncached input, output) so prompt
caching is accounted for correctly.

Updated: May 2026.

Usage:

    from llm.cost import compute_cost

    cost_usd = compute_cost(
        model="claude-haiku-4-5",
        input_tokens=1500,        # uncached input
        cached_input_tokens=8000, # cache-hit input (90% discount)
        output_tokens=400,
    )
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class ModelPricing:
    """USD per 1M tokens."""

    input_per_m: float          # Uncached input
    cached_input_per_m: float   # Cache-hit input (Anthropic 'cache_read')
    output_per_m: float
    # Cache writes are slightly more expensive than uncached input on
    # Anthropic; ~1.25x. Default to input price * 1.25 unless overridden.
    cache_write_per_m: float = 0.0


# ---------------------------------------------------------------------------
# Anthropic — Claude 4.x family. Prices reflect Anthropic's May 2026
# rate card. We use the friendly aliases the router exposes; SDK calls
# resolve them to dated snapshots in ``router.py``.
# ---------------------------------------------------------------------------
_ANTHROPIC: Dict[str, ModelPricing] = {
    # Triage / scoring / classification.
    "claude-haiku-4-5": ModelPricing(
        input_per_m=1.00,
        cached_input_per_m=0.10,   # 90% discount on cache hits
        output_per_m=5.00,
        cache_write_per_m=1.25,
    ),
    # Outbound generation (high quality, infrequent).
    "claude-sonnet-4-7": ModelPricing(
        input_per_m=3.00,
        cached_input_per_m=0.30,
        output_per_m=15.00,
        cache_write_per_m=3.75,
    ),
}

# ---------------------------------------------------------------------------
# OpenAI — fallback chat models + embeddings. Anthropic-cache equivalents
# don't apply here (OpenAI has its own prompt caching but with different
# semantics; we treat their cached input price the same way).
# ---------------------------------------------------------------------------
_OPENAI: Dict[str, ModelPricing] = {
    # Cheap fallback for triage when Anthropic is 5xx-ing.
    "gpt-4o-mini": ModelPricing(
        input_per_m=0.15,
        cached_input_per_m=0.075,
        output_per_m=0.60,
    ),
    # Mid-tier fallback for outbound.
    "gpt-4o": ModelPricing(
        input_per_m=2.50,
        cached_input_per_m=1.25,
        output_per_m=10.00,
    ),
    # Embeddings — only input matters.
    "text-embedding-3-small": ModelPricing(
        input_per_m=0.02,
        cached_input_per_m=0.02,
        output_per_m=0.0,
    ),
}

_ALL_PRICES: Dict[str, ModelPricing] = {**_ANTHROPIC, **_OPENAI}


class UnknownModel(KeyError):
    """Raised when ``compute_cost`` is called with a model we don't price."""


def get_pricing(model: str) -> ModelPricing:
    """Look up pricing for a model id. Accepts dated snapshots by stripping
    a trailing ``-YYYYMMDD`` suffix (Anthropic SDK format)."""
    if model in _ALL_PRICES:
        return _ALL_PRICES[model]
    # Strip dated snapshot suffix, e.g. claude-haiku-4-5-20260501 -> claude-haiku-4-5
    base = model.rsplit("-", 1)[0] if model.rsplit("-", 1)[-1].isdigit() else model
    if base in _ALL_PRICES:
        return _ALL_PRICES[base]
    raise UnknownModel(f"No pricing entry for model {model!r}. Add it to llm/cost.py.")


def compute_cost(
    model: str,
    *,
    input_tokens: int = 0,
    cached_input_tokens: int = 0,
    cache_write_tokens: int = 0,
    output_tokens: int = 0,
) -> float:
    """
    Compute the USD cost of one LLM call from its token usage record.

    Token category mapping for Anthropic responses:
        usage.input_tokens               -> input_tokens
        usage.cache_read_input_tokens    -> cached_input_tokens
        usage.cache_creation_input_tokens -> cache_write_tokens
        usage.output_tokens              -> output_tokens

    For OpenAI:
        usage.prompt_tokens          -> input_tokens
        usage.prompt_tokens_details.cached_tokens -> cached_input_tokens
        usage.completion_tokens      -> output_tokens
    """
    p = get_pricing(model)
    # Treat cache_write as priced separately. Default to input_per_m * 1.25
    # when the model didn't explicitly set cache_write_per_m.
    cache_write_price = p.cache_write_per_m or (p.input_per_m * 1.25)
    return (
        (input_tokens * p.input_per_m)
        + (cached_input_tokens * p.cached_input_per_m)
        + (cache_write_tokens * cache_write_price)
        + (output_tokens * p.output_per_m)
    ) / 1_000_000.0
