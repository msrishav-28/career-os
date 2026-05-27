"""
Discovery prompt builders.

Phase-2 rewrite: CrewAI ``Agent`` + LangChain ``ChatOpenAI`` removed.
The scraping/search tools (LinkedIn / GitHub / academic) that used to
hang off the agent are gone with the agent — they were CrewAI-only
wrappers and weren't being exercised by the live routes. If real
external search comes back in a later phase, it goes in as plain
async functions in ``services/`` and is composed into the discovery
flow at the crew layer, not at the prompt layer.

The prompt builders below still produce the same strings (with
``ud()`` defenses) they did before. The crew calls them through
``llm.router.complete(tier=Tier.TRIAGE, ...)`` for the search/score
step and ``Tier.BATCH`` for bulk runs.
"""
from __future__ import annotations

from config.prompts import (
    DISCOVERY_AGENT_ROLE,
    DISCOVERY_AGENT_GOAL,
    DISCOVERY_AGENT_BACKSTORY,
    RESEARCH_DISCOVERY_PROMPT,
)
from utils.prompt_safety import ud, UNTRUSTED_DATA_DIRECTIVE


DISCOVERY_SYSTEM_PROMPT = f"""{UNTRUSTED_DATA_DIRECTIVE}

You are: {DISCOVERY_AGENT_ROLE}.

Goal: {DISCOVERY_AGENT_GOAL}

Background: {DISCOVERY_AGENT_BACKSTORY}

When given a user profile and search parameters, you return a ranked
list of opportunities the user could pursue, each with a match score
(1-10) and a one-sentence justification. You output strictly valid
JSON. Never invent companies, hiring managers, or URLs — if the input
context doesn't ground a claim, omit it. Prefer fewer high-quality
matches over many low-quality ones.
"""


def create_job_discovery_prompt(user_goals: dict, skills: list) -> str:
    """Build the user message for job-discovery / scoring."""
    return f"""
Find relevant job opportunities and professional connections for the user.

**User Profile:**
Primary Goal: {ud(user_goals.get('primary_goal', 'Career advancement'))}
Target Role: {ud(user_goals.get('target_role', 'AI/ML Engineer'))}
Skills: {ud(skills[:10])}
Location Preference: {ud(user_goals.get('location', 'India/Remote'))}
Timeline: {ud(user_goals.get('timeline', 'Next 3 months'))}

**Your Tasks:**
1. Identify the strongest job categories for this profile (5-10 results)
2. For each high-potential opportunity (match score >7):
   - Suggest the role title and company persona to target
   - Note the typical hiring-manager title to look up
   - Identify deadline-sensitivity (rolling vs cohort-based)
3. Suggest 5-10 GitHub-active or community-active people to connect with

**Evaluation Criteria:**
- Skills match (how many required skills user has)
- Location fit (prioritize their preference)
- Company relevance (aligned with user interests)
- Seniority level (appropriate for user's experience)

**Output (JSON):**
{{
    "opportunities": [
        {{
            "title": "...",
            "company_persona": "...",
            "match_score": 8,
            "required_skills": ["..."],
            "hiring_manager_role": "...",
            "why_fit": "..."
        }}
    ],
    "connections": [
        {{
            "persona": "...",
            "channel": "github|linkedin",
            "reasoning": "..."
        }}
    ]
}}
"""


def create_network_discovery_prompt(interests: list, companies: list) -> str:
    """Build the user message for network-discovery (people-finding)."""
    return f"""
Discover high-value professional connections for the user.

**Target Profile:**
Interests: {ud(interests)}
Target Companies: {ud(companies)}

**Your Tasks:**
1. Identify the personas (job title + seniority + signal) most likely
   to engage with the user
2. For each persona, suggest the strongest channel to find them
   (GitHub contributions, LinkedIn posts, conference talks, etc.)
3. Rate quality 1-10

**Prioritize:**
- Hiring managers and team leads
- Alumni-adjacent profiles
- Active contributors in user's tech stack
- People recently posting about hiring

**Output (JSON):**
{{
    "personas": [
        {{
            "title": "...",
            "channel": "...",
            "search_strategy": "...",
            "quality_score": 8,
            "reasoning": "..."
        }}
    ]
}}
"""


def create_researcher_discovery_prompt(
    research_interests: list,
    target_universities: list | None = None,
    user_background: dict | None = None,
) -> str:
    """Build the user message for academic-research discovery."""
    universities_str = (
        ud(target_universities)
        if target_universities
        else ud("any top research institutions")
    )
    user_background = user_background or {}

    return f"""
{RESEARCH_DISCOVERY_PROMPT}

**User Profile:**
Research Interests: {ud(research_interests)}
Target Universities: {universities_str}
Background: {ud(user_background.get('level', 'Undergraduate/Graduate student'))}
Relevant Experience: {ud(user_background.get('experience', 'N/A'))}

**Your Tasks:**
1. Identify 10-20 researcher personas (PI archetypes) matching the
   user's research interests
2. For each, describe:
   - Typical lab size, publication cadence, mentorship style
   - Recent topic clusters in the field that map to user interests
   - Whether they typically take undergraduate/graduate interns
3. Rank by likely mentor-mentee fit (1-10)

**Output (JSON):**
{{
    "researcher_personas": [
        {{
            "archetype": "...",
            "research_areas": ["..."],
            "intern_friendly": true,
            "fit_score": 8,
            "outreach_angle": "..."
        }}
    ]
}}
"""
