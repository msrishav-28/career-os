from __future__ import annotations
from typing import Any


def build_goal_profile_text(goals: dict[str, Any]) -> str:
    pieces = [
        f"North star: {goals.get('north_star', '')}",
        "Near-term goals: "
        + "; ".join(goals.get("horizons", {}).get("next_6_months", [])),
        "Target roles: " + ", ".join(goals.get("target_roles", [])),
        "Target ecosystems: " + ", ".join(goals.get("target_ecosystems", [])),
        "Focus topics: " + ", ".join(goals.get("focus_topics", [])),
        "Desired connection types: "
        + ", ".join(goals.get("desired_connection_types", [])),
    ]
    return "\n".join(
        piece for piece in pieces if piece and piece.split(": ", 1)[1].strip()
    )


def build_person_profile_text(row: dict[str, Any]) -> str:
    values = [
        row.get("headline"),
        row.get("role"),
        row.get("company"),
        row.get("location"),
        row.get("about_text"),
        row.get("topics_text"),
        row.get("relationship_context"),
    ]
    text = "\n".join(
        str(value).strip()
        for value in values
        if value is not None
        and not (isinstance(value, float) and value != value)
        and str(value).strip()
    )
    return text
