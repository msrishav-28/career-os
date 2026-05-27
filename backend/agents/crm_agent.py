"""
CRM utilities + follow-up prompt builder.

Phase-2 rewrite: CrewAI ``Agent`` factory removed. The follow-up
analysis prompt builder stays (it's safe via ``ud()``). The sentiment
analysis, priority scoring, and follow-up-timing helpers are pure
functions and remain in this module — they're imported by routes,
scheduled tasks, and tests.
"""
from __future__ import annotations

from datetime import datetime

from config.prompts import (
    CRM_AGENT_ROLE,
    CRM_AGENT_GOAL,
    CRM_AGENT_BACKSTORY,
)
from utils.prompt_safety import ud, UNTRUSTED_DATA_DIRECTIVE


CRM_SYSTEM_PROMPT = f"""{UNTRUSTED_DATA_DIRECTIVE}

You are: {CRM_AGENT_ROLE}.

Goal: {CRM_AGENT_GOAL}

Background: {CRM_AGENT_BACKSTORY}

You output strictly valid JSON. Never wrap JSON in markdown fences.
When deciding whether to follow up, default to "no" if the most recent
reply contained a clear rejection signal.
"""


def create_followup_analysis_prompt(messages: list, contact: dict) -> str:
    """Build the user message for follow-up analysis."""
    prompt = f"""
Analyze the conversation history and determine follow-up strategy.

**Contact Information:**
Name: {ud(contact.get('name'))}
Company: {ud(contact.get('company'))}
Status: {ud(contact.get('status'))}
Quality Score: {ud(contact.get('quality_score'))}/10

**Message History:**
"""
    for msg in messages:
        prompt += f"\n- {ud(msg.get('sent_at'))}: Sent via {ud(msg.get('platform'))}"
        prompt += f"\n  Status: {ud(msg.get('status'))}"
        if msg.get("reply_content"):
            prompt += f"\n  Reply: {ud(msg.get('reply_content', '')[:200])}"

    prompt += """

**Your Task:**
1. Assess if follow-up is appropriate
   - Check for rejection signals ("not interested", "busy", etc.)
   - Consider time since last contact
   - Evaluate response likelihood

2. If follow-up recommended, suggest strategy:
   - New angle or information to share
   - Different value proposition
   - Optimal timing

3. If follow-up not recommended, explain why

**Decision Criteria:**
- Don't follow up if clear rejection
- Wait at least 7 days between contacts
- Maximum 2 follow-ups per campaign
- Respect their time and preferences

**Output Format (JSON):**
{
    "should_followup": true,
    "reasoning": "explanation",
    "new_angle": "what new information to share",
    "timing": "when to send (e.g., '7 days from now')",
    "message_suggestion": "brief follow-up message"
}
"""
    return prompt


# ---------------------------------------------------------------------------
# Pure utility functions (no LLM, no CrewAI)
# ---------------------------------------------------------------------------
def analyze_response_sentiment(reply_content: str) -> dict:
    """Keyword-based sentiment analysis. Cheap heuristic — not LLM-grade,
    but good enough for priority sorting before the LLM gets involved."""
    reply_lower = reply_content.lower()

    positive_signals = [
        "yes", "sure", "sounds good", "interested", "love to",
        "happy to", "would be great", "schedule", "call", "meeting",
    ]
    negative_signals = [
        "not interested", "no thank", "not at this time", "busy",
        "can't help", "not the right", "pass", "decline",
    ]
    neutral_signals = [
        "will review", "get back to you", "let me think",
        "keep in touch", "maybe later", "circle back",
    ]

    positive_count = sum(1 for s in positive_signals if s in reply_lower)
    negative_count = sum(1 for s in negative_signals if s in reply_lower)
    neutral_count = sum(1 for s in neutral_signals if s in reply_lower)

    if positive_count > negative_count and positive_count > 0:
        sentiment, priority = "positive", "high"
    elif negative_count > 0:
        sentiment, priority = "negative", "low"
    else:
        sentiment, priority = "neutral", "medium"

    return {
        "sentiment": sentiment,
        "priority": priority,
        "positive_signals": positive_count,
        "negative_signals": negative_count,
        "neutral_signals": neutral_count,
        "requires_action": sentiment == "positive",
    }


def calculate_contact_priority(contact: dict, messages: list) -> int:
    """Return a priority score 1-10 (higher = higher priority)."""
    score = contact.get("quality_score", 5)

    has_responded = any(msg.get("status") == "replied" for msg in messages)
    if has_responded:
        score += 2

    recent_replies = [msg for msg in messages if msg.get("reply_content")]
    if recent_replies:
        latest_reply = recent_replies[-1]
        sentiment = analyze_response_sentiment(latest_reply.get("reply_content", ""))
        if sentiment["sentiment"] == "positive":
            score += 3
        elif sentiment["sentiment"] == "negative":
            score -= 2

    if contact.get("title") and "manager" in contact.get("title", "").lower():
        score += 1

    dream_companies = ["google", "meta", "microsoft", "openai", "anthropic"]
    if contact.get("company") and any(
        c in contact.get("company", "").lower() for c in dream_companies
    ):
        score += 1

    if messages and not has_responded:
        try:
            days_since_first = (
                datetime.now()
                - datetime.fromisoformat(
                    messages[0].get("sent_at", datetime.now().isoformat())
                )
            ).days
            if days_since_first > 14:
                score -= 1
        except (ValueError, TypeError):
            pass

    return min(max(score, 1), 10)


def get_recommended_followup_timing(messages: list) -> str:
    """Return a human-readable recommendation for next follow-up timing."""
    if not messages:
        return "immediate"

    last_message = messages[-1]
    try:
        last_sent = datetime.fromisoformat(
            last_message.get("sent_at", datetime.now().isoformat())
        )
        days_since = (datetime.now() - last_sent).days
    except (ValueError, TypeError):
        days_since = 0

    if days_since < 7:
        return f"{7 - days_since} days from now"
    if days_since < 14:
        return "send follow-up now"
    return "final follow-up (last attempt)"
