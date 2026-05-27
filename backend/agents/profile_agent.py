"""
Profile-fit prompt builders.

Phase-2 rewrite: CrewAI/LangChain dependencies removed. The
``create_profile_analysis_prompt`` builder is preserved (untrusted
opportunity fields are wrapped via ``ud()``). Callers run it through
``llm.router.complete(tier=Tier.TRIAGE, ...)`` — profile-fit scoring
is a triage-tier task, no need to burn Sonnet credits on it.
"""
from __future__ import annotations

from config.prompts import (
    PROFILE_AGENT_ROLE,
    PROFILE_AGENT_GOAL,
    PROFILE_AGENT_BACKSTORY,
)
from utils.prompt_safety import ud, UNTRUSTED_DATA_DIRECTIVE


PROFILE_SYSTEM_PROMPT = f"""{UNTRUSTED_DATA_DIRECTIVE}

You are: {PROFILE_AGENT_ROLE}.

Goal: {PROFILE_AGENT_GOAL}

Background: {PROFILE_AGENT_BACKSTORY}

You output strictly valid JSON. Never wrap JSON in markdown fences.
Score conservatively — if you can't justify a high match score from
the evidence in the user message, return a lower one.
"""


def create_profile_analysis_prompt(opportunity: dict, user_id: str) -> str:
    """Build the user message for profile-fit scoring."""
    return f"""
Analyze the user's profile for fit with this opportunity:

**Opportunity Details:**
Title: {ud(opportunity.get('title', 'N/A'))}
Company: {ud(opportunity.get('company', 'N/A'))}
Type: {ud(opportunity.get('opportunity_type', 'N/A'))}
Requirements: {ud(opportunity.get('requirements', []))}
Description: {ud(opportunity.get('description', 'N/A'))}

**Your Task:**
1. Query the user's profile for relevant skills, projects, and experiences
2. Calculate a match score (1-10) based on:
   - Skills alignment with requirements (40%)
   - Relevant project experience (30%)
   - Past experiences in similar roles (20%)
   - Goal alignment (10%)
3. Identify the user's 3 most relevant projects/experiences
4. List any skill gaps

**Output Format (JSON):**
{{
    "match_score": <1-10>,
    "relevant_skills": ["skill1", "skill2", ...],
    "relevant_projects": [
        {{"name": "project name", "relevance": "why it's relevant"}}
    ],
    "relevant_experiences": ["experience1", "experience2"],
    "skill_gaps": ["gap1", "gap2"],
    "reasoning": "explanation of the match score"
}}

User ID: {user_id}
"""
