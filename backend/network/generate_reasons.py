from __future__ import annotations

import pandas as pd


def generate_reason(action_bucket: str, row: dict) -> str:
    confidence = float(row.get("data_confidence", 0.0) or 0.0)
    float(row.get("goal_alignment", 0.0) or 0.0)
    company = row.get("company")
    role = row.get("role")
    name = row.get("name")
    company = (
        "an identified company"
        if pd.isna(company) or not str(company).strip()
        else str(company).strip()
    )
    role = (
        "a relevant role"
        if pd.isna(role) or not str(role).strip()
        else str(role).strip()
    )
    name = (
        "this person" if pd.isna(name) or not str(name).strip() else str(name).strip()
    )
    if action_bucket == "PRIORITIZE":
        return (
            f"High alignment with your current goals. {name} appears in {role} at {company}. "
            f"Data confidence: {'high' if confidence >= 0.70 else 'medium'}."
        )
    if action_bucket == "REENGAGE":
        return (
            f"Strong known relationship and high alignment with your current focus. {name} has relevant context in {company}. "
            "Review a specific reason to reconnect before sending anything."
        )
    if action_bucket == "WATCH":
        return (
            f"Potential relevance through {role.lower()}, but limited relationship or profile context. "
            "No outreach recommendation yet."
        )
    if action_bucket == "DEPRIORITIZE_REVIEW":
        return (
            "Low alignment with your current declared goals, no known strong relationship, and no recent meaningful interaction. "
            "This is an attention-allocation recommendation, not a judgement of the person."
        )
    return "The LinkedIn export does not provide enough professional context to assess relevance safely."
