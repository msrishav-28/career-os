"""
Agent prompt builders + utilities.

Phase-2 redesign: this package no longer exports CrewAI ``Agent``
factories. It exports the cacheable system prompts and the user-message
builders that the crews feed through ``llm.router.complete(...)``.

Pure-Python utility functions (sentiment analysis, scoring) are still
exported here because routes, scheduled tasks, and tests import them.
"""
from .crm_agent import (
    CRM_SYSTEM_PROMPT,
    create_followup_analysis_prompt,
    analyze_response_sentiment,
    calculate_contact_priority,
    get_recommended_followup_timing,
)
from .discovery_agent import (
    DISCOVERY_SYSTEM_PROMPT,
    create_job_discovery_prompt,
    create_network_discovery_prompt,
    create_researcher_discovery_prompt,
)
from .outreach_agent import (
    OUTREACH_SYSTEM_PROMPT,
    RESEARCH_OUTREACH_SYSTEM_PROMPT,
    create_outreach_prompt,
    create_research_outreach_prompt,
    calculate_personalization_score,
    calculate_research_personalization_score,
    validate_message_quality,
    validate_research_email_quality,
)
from .profile_agent import (
    PROFILE_SYSTEM_PROMPT,
    create_profile_analysis_prompt,
)

__all__ = [
    # System prompts (cacheable)
    "CRM_SYSTEM_PROMPT",
    "DISCOVERY_SYSTEM_PROMPT",
    "OUTREACH_SYSTEM_PROMPT",
    "RESEARCH_OUTREACH_SYSTEM_PROMPT",
    "PROFILE_SYSTEM_PROMPT",
    # User-message builders
    "create_followup_analysis_prompt",
    "create_job_discovery_prompt",
    "create_network_discovery_prompt",
    "create_researcher_discovery_prompt",
    "create_outreach_prompt",
    "create_research_outreach_prompt",
    "create_profile_analysis_prompt",
    # Utilities
    "analyze_response_sentiment",
    "calculate_contact_priority",
    "calculate_personalization_score",
    "calculate_research_personalization_score",
    "get_recommended_followup_timing",
    "validate_message_quality",
    "validate_research_email_quality",
]
