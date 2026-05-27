"""
Discovery crew — find + score opportunities for a user.

Phase-2 rewrite: CrewAI orchestration removed. This is now a thin
class that:

1. Optionally enriches the search with a user-profile summary pulled
   from the vector service.
2. Builds the discovery user-message via ``create_job_discovery_prompt``.
3. Calls ``llm.router.complete(tier=Tier.TRIAGE, ...)`` — discovery is
   classification/scoring work, not creative generation, so it lives
   on the cheap Haiku tier.
4. Parses the JSON response.

The contract callers see is unchanged: ``DiscoveryCrew(user_id).
discover_opportunities(search_params) -> dict``.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List

from agents import DISCOVERY_SYSTEM_PROMPT, create_job_discovery_prompt
from llm.router import Tier, complete_sync


logger = logging.getLogger("careeros.crew.discovery")


class DiscoveryCrew:
    """Discover and score opportunities for a user."""

    def __init__(self, user_id: str):
        self.user_id = user_id

    def _load_user_skills(self) -> List[str]:
        """Pull a small skill list from the vector profile, if available."""
        try:
            from services import vector_service

            entries = vector_service.query_user_profile(
                self.user_id, "skills technologies stacks", n_results=5
            )
            skills: List[str] = []
            for e in entries:
                meta = e.get("metadata") or {}
                if "skills" in meta and isinstance(meta["skills"], list):
                    skills.extend(meta["skills"])
            # De-dupe and cap so the prompt stays compact.
            return list(dict.fromkeys(skills))[:10]
        except Exception as e:
            logger.warning("skill load failed (%s); proceeding without", e)
            return []

    def discover_opportunities(
        self, search_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Run the discovery flow. Returns parsed JSON from the LLM."""
        user_goals = {
            "primary_goal": search_params.get("primary_goal", "Career advancement"),
            "target_role": search_params.get("keywords", "AI/ML Engineer"),
            "location": search_params.get("location", "India/Remote"),
            "timeline": search_params.get("timeline", "Next 3 months"),
        }
        skills = self._load_user_skills()
        user_prompt = create_job_discovery_prompt(user_goals, skills)

        reply = complete_sync(
            tier=Tier.TRIAGE,
            user_id=self.user_id,
            cached_system=DISCOVERY_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
            max_tokens=2000,
            temperature=0.4,
        )

        return _parse_json(
            reply.text, fallback={"opportunities": [], "error": "parse_failed"}
        )


def _parse_json(text: str, *, fallback: Dict[str, Any]) -> Dict[str, Any]:
    """Defensive JSON parse — same helper as outreach_crew."""
    body = text.strip()
    if body.startswith("```"):
        body = body.split("\n", 1)[1] if "\n" in body else body[3:]
        if body.endswith("```"):
            body = body[:-3]
        body = body.strip()
    start = body.find("{")
    if start > 0:
        body = body[start:]
    try:
        return json.loads(body)
    except json.JSONDecodeError as e:
        logger.warning("LLM JSON parse failed (%s); returning fallback", e)
        return {**fallback, "raw_reply": text[:500]}
