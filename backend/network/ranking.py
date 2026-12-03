from __future__ import annotations

from pathlib import Path

import pandas as pd

from network.build_features import build_goal_profile_text, build_person_profile_text
from network.generate_reasons import generate_reason
from network.merge_enrichment import merge_enrichment
from network.normalize_linkedin import normalize_linkedin
from network.score_people import (
    bucket_action,
    compute_data_confidence,
    compute_goal_alignment,
    compute_reengage_score,
    compute_target_ecosystem_match,
    min_max_rescale,
    normalize_relationship_strength,
    relationship_is_low_or_unknown,
)


def _has_value(value: object) -> bool:
    return value is not None and not pd.isna(value) and bool(str(value).strip())


def rank_connections(
    raw_path: Path,
    normalized_path: Path,
    goals: dict,
    enrichment_path: Path | None = None,
) -> pd.DataFrame:
    normalize_linkedin(raw_path, normalized_path)
    merged = merge_enrichment(normalized_path, enrichment_path)

    goal_text = build_goal_profile_text(goals)
    ecosystem_terms = goals.get("target_ecosystems", [])

    for column in (
        "goal_alignment",
        "target_ecosystem_match",
        "strategic_priority",
        "reengage_score",
    ):
        merged[column] = 0.0
    merged["action_bucket"] = ""
    merged["reason"] = ""
    records = merged.to_dict(orient="records")
    merged["data_confidence"] = [compute_data_confidence(row) for row in records]

    eligible_indices = [
        idx for idx, value in merged["data_confidence"].items() if value >= 0.40
    ]
    eligible_texts = [
        build_person_profile_text(records[idx]) for idx in eligible_indices
    ]
    eligible_alignment = compute_goal_alignment(goal_text, eligible_texts)
    alignment_scores = [0.0] * len(records)
    for idx, score in zip(eligible_indices, eligible_alignment):
        alignment_scores[idx] = score
    merged["goal_alignment_raw"] = alignment_scores
    normalized_alignment = min_max_rescale(eligible_alignment)
    merged["goal_alignment"] = 0.0
    for idx, score in zip(eligible_indices, normalized_alignment):
        merged.at[idx, "goal_alignment"] = score

    eligible_alignment_values = [float(value) for value in normalized_alignment]
    deprioritize_threshold = (
        float(pd.Series(eligible_alignment_values).quantile(0.25))
        if eligible_alignment_values
        else 0.0
    )

    for idx, row in merged.iterrows():
        row_dict = row.to_dict()
        row_dict["goal_alignment"] = float(merged.at[idx, "goal_alignment"])
        row_dict["data_confidence"] = float(merged.at[idx, "data_confidence"])
        row_dict["target_ecosystem_match"] = compute_target_ecosystem_match(
            row_dict, ecosystem_terms
        )
        strategic_priority = (
            0.60 * float(row_dict["goal_alignment"])
            + 0.20 * float(row_dict["target_ecosystem_match"])
            + 0.15 * float(row_dict["data_confidence"])
            + 0.05
            * normalize_relationship_strength(row_dict.get("relationship_strength"))
        )
        merged.at[idx, "data_confidence"] = row_dict["data_confidence"]
        merged.at[idx, "target_ecosystem_match"] = row_dict["target_ecosystem_match"]
        merged.at[idx, "strategic_priority"] = (
            min(1.0, strategic_priority) if row_dict["data_confidence"] >= 0.40 else 0.0
        )
        row_dict["strategic_priority"] = float(merged.at[idx, "strategic_priority"])
        reengage_score = compute_reengage_score(row_dict)
        merged.at[idx, "reengage_score"] = reengage_score
        row_dict["reengage_score"] = reengage_score
        row_dict["deprioritize_candidate"] = (
            row_dict["data_confidence"] >= 0.60
            and float(row_dict["goal_alignment"]) <= min(0.4, deprioritize_threshold)
            and relationship_is_low_or_unknown(row_dict.get("relationship_strength"))
            and not _has_value(row_dict.get("last_meaningful_interaction_at"))
            and not any(
                protected in str(row_dict.get("relationship_context") or "").lower()
                for protected in (
                    "family",
                    "close friend",
                    "college collaborator",
                    "personal",
                )
            )
        )
        merged.at[idx, "deprioritize_candidate"] = row_dict["deprioritize_candidate"]
        merged.at[idx, "action_bucket"] = bucket_action(row_dict)
        merged.at[idx, "reason"] = generate_reason(
            merged.at[idx, "action_bucket"], row_dict
        )

    return merged.drop(columns=["deprioritize_candidate"], errors="ignore").fillna("")
