"""
Outreach crew — generate personalized message drafts.

Phase-2 rewrite: CrewAI orchestration removed. This is now a thin
class that:

1. Loads the user profile (resume highlights, skills, projects) from
   the vector service.
2. Builds the outreach user-message via ``create_outreach_prompt``.
3. Calls ``llm.router.complete(tier=Tier.OUTBOUND, ...)`` with the
   cacheable ``OUTREACH_SYSTEM_PROMPT``.
4. Parses the JSON response.

The contract callers see is unchanged: ``OutreachCrew(user_id).
generate_outreach(contact, context) -> dict``. Only the internals
moved off CrewAI/LangChain onto direct Anthropic SDK calls through
the router.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict

from agents import (
    OUTREACH_SYSTEM_PROMPT,
    create_outreach_prompt,
)
from llm.router import Tier, complete_sync


logger = logging.getLogger("careeros.crew.outreach")


class OutreachCrew:
    """Generates personalized outreach drafts for a contact."""

    def __init__(self, user_id: str):
        self.user_id = user_id

    def _load_user_profile(self) -> Dict[str, Any]:
        """Best-effort load of the user's profile summary.

        Pulled from the vector service when available so the prompt
        gets concrete projects/skills to reference. If the vector
        service isn't reachable (cold dev environment, missing
        embeddings, etc.) we fall back to an empty profile rather
        than failing the whole call — the LLM will produce a generic
        but still well-formed draft and the personalization score
        will reflect the weaker grounding.
        """
        try:
            from services import vector_service

            entries = vector_service.query_user_profile(
                self.user_id, "professional background relevant projects", n_results=5
            )
            if not entries:
                return {}
            # vector_service returns a list of dicts with 'text' + 'metadata';
            # collapse into the shape the prompt builder expects.
            background_chunks = [e.get("text", "") for e in entries if e.get("text")]
            return {
                "background": "\n".join(background_chunks)[:2000],
                "relevant_projects": [],
                "shared_interests": [],
            }
        except Exception as e:
            logger.warning("user-profile load failed (%s); using empty profile", e)
            return {}

    def generate_outreach(self, contact: Dict[str, Any], context: str) -> Dict[str, Any]:
        """Produce 3 message drafts + recommendation. Returns the parsed JSON."""
        user_profile = self._load_user_profile()
        user_prompt = create_outreach_prompt(contact, user_profile, context)

        reply = complete_sync(
            tier=Tier.OUTBOUND,
            user_id=self.user_id,
            cached_system=OUTREACH_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
            max_tokens=2000,
            temperature=0.7,
        )

        return _parse_json(reply.text, fallback={"drafts": [], "error": "parse_failed"})


def _parse_json(text: str, *, fallback: Dict[str, Any]) -> Dict[str, Any]:
    """
    Parse a JSON object from a model reply.

    The system prompt forbids markdown fences, but defensive: strip a
    surrounding ``` block if one slipped through, and locate the first
    ``{`` if the model added a preamble.
    """
    body = text.strip()
    if body.startswith("```"):
        # Drop the opening fence + optional language tag, drop the closing fence.
        body = body.split("\n", 1)[1] if "\n" in body else body[3:]
        if body.endswith("```"):
            body = body[:-3]
        body = body.strip()

    # Find the first '{' so a leading sentence doesn't break parsing.
    start = body.find("{")
    if start > 0:
        body = body[start:]

    try:
        return json.loads(body)
    except json.JSONDecodeError as e:
        logger.warning("LLM JSON parse failed (%s); returning fallback", e)
        return {**fallback, "raw_reply": text[:500]}
