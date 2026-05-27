"""
CareerOS LLM layer.

A small, intentional surface over Anthropic + OpenAI for the rest of
the codebase to use. Three modules:

    cost.py    — price book + cost computation per usage record
    budget.py  — per-user daily $ budget tracked in Redis
    router.py  — tiered model routing (Haiku / Sonnet / batch)

Importing ``from llm import router, budget, cost`` is the supported
surface. Direct provider SDK calls outside this layer are discouraged —
they bypass cost tracking and budget enforcement.
"""
from llm import budget, cost, ledger, router  # noqa: F401

__all__ = ["budget", "cost", "ledger", "router"]
