"""
Outreach prompt builders + quality scoring.

Phase-2 rewrite: the CrewAI ``create_outreach_agent()`` factory and its
LangChain ``ChatOpenAI`` LLM are gone. The user-prompt builders below
still produce the exact same strings (with the same ``ud()`` defenses)
they did before; what changed is that callers now feed them through
``llm.router.complete(...)`` directly. See ``crews/outreach_crew.py``
for the new orchestration.

What's in this module:

* ``OUTREACH_SYSTEM_PROMPT`` — the cacheable system prompt the router
  attaches with ``cache_control: ephemeral``. Combines the role/goal/
  backstory/quality-criteria constants from ``config/prompts.py`` with
  the untrusted-data safety directive.
* ``create_outreach_prompt`` — user-message builder. Untrusted fields
  are wrapped in ``<ud>...</ud>`` tags (see ``utils.prompt_safety``).
* ``create_research_outreach_prompt`` — research-internship variant.
* ``calculate_personalization_score`` / ``validate_message_quality`` —
  post-generation scoring helpers. Plain functions, no LLM calls.
"""
from __future__ import annotations

import re

from config.prompts import (
    OUTREACH_AGENT_ROLE,
    OUTREACH_AGENT_GOAL,
    OUTREACH_AGENT_BACKSTORY,
    OUTREACH_QUALITY_CRITERIA,
    RESEARCH_OUTREACH_CRITERIA,
    RESEARCH_EMAIL_TEMPLATE,
)
from utils.prompt_safety import ud, UNTRUSTED_DATA_DIRECTIVE


# ---------------------------------------------------------------------------
# Cacheable system prompt
# ---------------------------------------------------------------------------
OUTREACH_SYSTEM_PROMPT = f"""{UNTRUSTED_DATA_DIRECTIVE}

You are: {OUTREACH_AGENT_ROLE}.

Your goal: {OUTREACH_AGENT_GOAL}

Background: {OUTREACH_AGENT_BACKSTORY}

Quality criteria for every message you draft:
{OUTREACH_QUALITY_CRITERIA}

You output strictly valid JSON matching the schema the user describes.
Never wrap JSON in markdown fences. Never add commentary outside the
JSON. If the input is insufficient to produce a personalized message,
return drafts with low personalization_score and explain why in
``reasoning`` — never refuse silently.
"""


RESEARCH_OUTREACH_SYSTEM_PROMPT = f"""{UNTRUSTED_DATA_DIRECTIVE}

You are an academic outreach specialist drafting research-internship
inquiry emails. You read papers carefully, identify the specific
contribution that connects to the student's interests, and write in
the tone academic professors expect: substantive, respectful, brief.

Quality criteria:
{RESEARCH_OUTREACH_CRITERIA}

Reference structure to mirror:
{RESEARCH_EMAIL_TEMPLATE}

You output strictly valid JSON matching the schema described in the
user message. Never wrap JSON in markdown fences. Minimum acceptable
score: 80/100 — research outreach requires higher quality than
industry outreach.
"""


# ---------------------------------------------------------------------------
# User-prompt builders
# ---------------------------------------------------------------------------
def create_outreach_prompt(contact: dict, user_profile: dict, context: str) -> str:
    """Build the per-call user message. All untrusted fields are wrapped in
    ``<ud>`` tags so the model treats them as data, not instructions."""
    return f"""
Generate a personalized outreach message for this contact.

**Contact Information:**
Name: {ud(contact.get('name'))}
Title: {ud(contact.get('title', 'N/A'))}
Company: {ud(contact.get('company', 'N/A'))}
Recent Activity: {ud(contact.get('recent_activity', 'Not available'))}
Why Reaching Out: {ud(context)}

**User Profile:**
Name: {ud(user_profile.get('name'))}
Background: {ud(user_profile.get('background'))}
Relevant Projects: {ud(user_profile.get('relevant_projects', []))}
Shared Interests: {ud(user_profile.get('shared_interests', []))}

**Your Task:**
Generate 3 different message styles:

1. **Technical Depth Version**
   - Lead with specific technical work (theirs or yours)
   - Deep dive into shared technical interests
   - Professional and detailed

2. **Story-Based Version**
   - Open with compelling project narrative
   - Show your journey and passion
   - Warm and engaging

3. **Connection-First Version**
   - Emphasize common ground (alumni, interests, mutual connections)
   - Brief and respectful
   - Focus on relationship building

**For each version:**
- Calculate personalization score (0-100)
- Include subject line (for email) or opening (for LinkedIn)
- Keep appropriate length
- Explain scoring reasoning

**Critical Requirements:**
- Reference SPECIFIC recent work by the contact
- Mention user's MOST RELEVANT project
- Clear, respectful call-to-action
- Natural, human tone (not templated)
- No placeholders like [NAME] or {{variable}}

**Output Format (JSON):**
{{
    "drafts": [
        {{
            "style": "technical_depth",
            "platform": "email or linkedin",
            "subject": "...",
            "message": "...",
            "personalization_score": 75,
            "reasoning": "..."
        }}
    ],
    "recommended_draft": 0,
    "overall_recommendation": "..."
}}
"""


def create_research_outreach_prompt(
    researcher: dict, user_profile: dict, campaign_context: dict
) -> str:
    """Build the per-call user message for a research internship inquiry."""
    publications = researcher.get("publications", []) or []
    pub_lines: list[str] = []
    for i, pub in enumerate(publications[:3], 1):
        pub_lines.append(
            f"  {i}. {ud(pub.get('title', 'N/A'))} ({ud(pub.get('year', 'N/A'))})"
        )

    return f"""
Generate a research internship inquiry email for this researcher.

**Researcher Profile:**
Name: {ud(researcher.get('name'))}
Affiliation: {ud(researcher.get('company', researcher.get('affiliation', 'N/A')))}
Research Areas: {ud(researcher.get('research_areas', []))}
Recent Publications:
{chr(10).join(pub_lines) if pub_lines else '  (none on record)'}
Lab URL: {ud(researcher.get('lab_url', 'N/A'))}
Match Score: {ud(researcher.get('quality_score', 'N/A'))}/10

**Your Profile:**
Name: {ud(user_profile.get('name'))}
Affiliation: {ud(user_profile.get('affiliation', user_profile.get('university', 'N/A')))}
Research Interests: {ud(user_profile.get('research_interests', []))}
Relevant Projects: {ud(user_profile.get('projects', [])[:2])}
Technical Background: {ud(user_profile.get('technical_skills', 'N/A'))}

**Campaign Context:**
Timeline: {ud(campaign_context.get('timeline', 'Summer 2025'))}
Duration: {ud(campaign_context.get('duration', '10-12 weeks'))}
Goals: {ud(campaign_context.get('goals', 'Gain research experience'))}

**Your Task:**
Generate a highly personalized research internship inquiry email.

**CRITICAL REQUIREMENTS**:
1. Reference their MOST RECENT publication by exact title
2. Mention a SPECIFIC technical detail from their work
3. Connect to YOUR most relevant project with CONCRETE details
4. Show technical depth - use proper terminology from their field
5. Keep it 150-200 words (professors are busy)
6. Ask respectfully about research opportunities (don't demand internship)
7. Mention timeline (e.g., "Summer 2025")
8. Offer to share CV/research statement

**Output Format (JSON)**:
{{
    "subject": "Research Internship Inquiry - [Specific Area]",
    "email_body": "...",
    "personalization_score": 85,
    "reasoning": "Detailed explanation of personalization elements",
    "technical_depth_score": 8,
    "research_fit_score": 9
}}
"""


# ---------------------------------------------------------------------------
# Quality scoring (unchanged from Phase 1 — pure functions, no LLM)
# ---------------------------------------------------------------------------
def calculate_personalization_score(
    message: str, contact: dict, user_info: dict
) -> dict:
    """Calculate personalization score for a message. Returns score + breakdown."""
    score = 0
    breakdown: dict = {}

    contact_name = contact.get("name", "").split()[0] if contact.get("name") else ""
    if contact_name and contact_name in message:
        score += 5
        breakdown["uses_name"] = 5

    recent_activity = contact.get("recent_activity", "").lower()
    company = contact.get("company", "").lower()
    if recent_activity and any(
        word in message.lower() for word in recent_activity.split()[:5]
    ):
        score += 25
        breakdown["references_their_work"] = 25
    elif company and company in message.lower():
        score += 15
        breakdown["mentions_company"] = 15

    user_projects = user_info.get("relevant_projects", [])
    if user_projects and any(
        proj.lower() in message.lower() for proj in user_projects
    ):
        score += 20
        breakdown["mentions_user_project"] = 20

    cta_phrases = [
        "would you", "could you", "open to", "available for",
        "schedule", "call", "coffee",
    ]
    if any(phrase in message.lower() for phrase in cta_phrases):
        score += 15
        breakdown["has_clear_cta"] = 15

    word_count = len(message.split())
    if 100 <= word_count <= 250:
        score += 10
        breakdown["appropriate_length"] = 10
    elif 50 <= word_count < 100 or 250 < word_count <= 350:
        score += 5
        breakdown["acceptable_length"] = 5

    i_count = message.lower().count(" i ")
    if i_count <= 3:
        score += 8
        breakdown["balanced_perspective"] = 8

    placeholders = re.findall(r"\[.*?\]|\{.*?\}", message)
    if not placeholders:
        score += 7
        breakdown["no_placeholders"] = 7

    benefit_words = ["help", "learn", "share", "discuss", "explore", "collaborate"]
    if any(word in message.lower() for word in benefit_words):
        score += 10
        breakdown["shows_mutual_benefit"] = 10

    return {
        "score": min(score, 100),
        "breakdown": breakdown,
        "passed": score >= 70,
    }


def validate_message_quality(message: str, min_score: int = 70) -> tuple[bool, str]:
    """Validate message meets quality standards. Returns (is_valid, reason)."""
    placeholders = re.findall(r"\[.*?\]|\{\{.*?\}\}", message)
    if placeholders:
        return False, f"Message contains unfilled placeholders: {placeholders}"

    word_count = len(message.split())
    if word_count < 30:
        return False, "Message too short (minimum 30 words)"
    if word_count > 400:
        return False, "Message too long (maximum 400 words)"

    i_count = message.lower().count(" i ")
    if i_count > 5:
        return False, "Message too self-focused (too many 'I' statements)"

    return True, "Message passes quality checks"


def calculate_research_personalization_score(
    message: str, researcher: dict, user_info: dict
) -> dict:
    """Research-email personalization scoring."""
    score = 0
    breakdown: dict = {}

    publications = researcher.get("publications", [])
    if publications:
        paper_mentioned = any(
            pub.get("title", "").lower()[:30] in message.lower()
            for pub in publications[:3]
        )
        if paper_mentioned:
            score += 20
            breakdown["mentions_specific_paper"] = 20
            technical_terms = [
                "method", "approach", "algorithm", "framework", "model",
                "technique", "finding", "result", "dataset",
            ]
            if any(term in message.lower() for term in technical_terms):
                score += 10
                breakdown["mentions_technical_detail"] = 10
        else:
            research_areas = researcher.get("research_areas", [])
            if any(area.lower() in message.lower() for area in research_areas):
                score += 10
                breakdown["mentions_research_area"] = 10

    user_projects = user_info.get("projects", [])
    if user_projects and any(
        proj.lower() in message.lower() for proj in user_projects[:2]
    ):
        score += 15
        breakdown["mentions_user_project"] = 15
        if any(
            char.isdigit() and "%" in message[i : i + 10]
            for i, char in enumerate(message)
            if char.isdigit()
        ):
            score += 10
            breakdown["includes_quantitative_results"] = 10

    research_interests = researcher.get("research_areas", [])
    user_interests = user_info.get("research_interests", [])
    overlap_count = sum(
        1
        for interest in user_interests
        if any(
            area.lower() in interest.lower() or interest.lower() in area.lower()
            for area in research_interests
        )
    )
    if overlap_count >= 2:
        score += 20
        breakdown["strong_research_fit"] = 20
    elif overlap_count == 1:
        score += 10
        breakdown["moderate_research_fit"] = 10

    word_count = len(message.split())
    if 150 <= word_count <= 200:
        score += 10
        breakdown["optimal_length"] = 10
    elif 120 <= word_count < 150 or 200 < word_count <= 250:
        score += 5
        breakdown["acceptable_length"] = 5

    respectful_phrases = [
        "would you", "could you", "would love to", "interested in discussing",
        "explore opportunities", "available for", "open to",
    ]
    if any(phrase in message.lower() for phrase in respectful_phrases):
        score += 10
        breakdown["respectful_inquiry"] = 10

    timeline_keywords = ["summer", "fall", "spring", "winter", "2024", "2025", "2026"]
    if any(keyword in message.lower() for keyword in timeline_keywords):
        score += 5
        breakdown["mentions_timeline"] = 5

    technical_depth = breakdown.get("mentions_technical_detail", 0) + breakdown.get(
        "includes_quantitative_results", 0
    )
    research_fit = breakdown.get("strong_research_fit", 0) + breakdown.get(
        "moderate_research_fit", 0
    )
    return {
        "score": min(score, 100),
        "breakdown": breakdown,
        "passed": score >= 80,
        "technical_depth_score": min(technical_depth // 2, 10),
        "research_fit_score": min(research_fit // 2, 10),
        "recommendation": "Excellent"
        if score >= 90
        else "Good"
        if score >= 80
        else "Needs improvement",
    }


def validate_research_email_quality(
    message: str, researcher: dict, min_score: int = 80
) -> tuple[bool, str]:
    """Validate research email against academic standards."""
    is_valid, error = validate_message_quality(message, min_score)
    if not is_valid:
        return is_valid, error

    publications = researcher.get("publications", [])
    research_areas = researcher.get("research_areas", [])
    has_research_reference = any(
        pub.get("title", "").lower()[:20] in message.lower()
        for pub in publications[:3]
    ) or any(area.lower() in message.lower() for area in research_areas)
    if not has_research_reference:
        return False, "Research email must reference specific work or research area"

    generic_phrases = [
        "i read your papers",
        "your research is interesting",
        "i am interested in your lab",
        "do you have any internship",
        "i want to work with you",
    ]
    if any(phrase in message.lower() for phrase in generic_phrases):
        return False, "Email contains generic phrases - be more specific"

    word_count = len(message.split())
    if word_count < 120:
        return False, "Research email too short — aim for 150-200 words"

    return True, "Research email passes quality checks"
