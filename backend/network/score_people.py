from __future__ import annotations

import os
from functools import lru_cache
from typing import Iterable

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer


def _present(value: object) -> bool:
    return value is not None and not pd.isna(value) and bool(str(value).strip())


def min_max_rescale(values: Iterable[float]) -> list[float]:
    values = list(values)
    if not values:
        return []
    min_value = min(values)
    max_value = max(values)
    if max_value == min_value:
        return [min(1.0, max(0.0, value)) for value in values]
    return [(value - min_value) / (max_value - min_value) for value in values]


@lru_cache(maxsize=2)
def _load_embedding_model(model_name: str):
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(model_name, local_files_only=True)


def compute_data_confidence(row: dict) -> float:
    score = 0.0
    if _present(row.get("headline")):
        score += 0.35
    if _present(row.get("role")):
        score += 0.20
    if _present(row.get("company")):
        score += 0.20
    if _present(row.get("location")):
        score += 0.10
    if _present(row.get("topics_text")) or _present(row.get("about_text")):
        score += 0.10
    if _present(row.get("relationship_context")):
        score += 0.05
    return min(score, 1.0)


def compute_goal_alignment(goal_text: str, person_texts: list[str]) -> list[float]:
    if not person_texts:
        return []
    model_name = os.getenv("NETWORK_RECOMMENDATION_EMBEDDING_MODEL")
    if not model_name:
        terms = " ".join(
            line.partition(": ")[2] or line for line in goal_text.splitlines()
        )
        try:
            vectors = TfidfVectorizer().fit_transform([terms, *person_texts])
        except ValueError:
            return [0.0] * len(person_texts)
        return (vectors[1:] @ vectors[0].T).toarray().ravel().tolist()
    model = _load_embedding_model(model_name)
    goal_embedding = np.asarray(
        model.encode(
            [goal_text or ""], normalize_embeddings=True, show_progress_bar=False
        )[0],
        dtype=float,
    )
    person_embeddings = np.asarray(
        model.encode(
            [text or "" for text in person_texts],
            normalize_embeddings=True,
            show_progress_bar=False,
        ),
        dtype=float,
    )
    return np.asarray(person_embeddings @ goal_embedding, dtype=float).tolist()


def normalize_relationship_strength(value: object) -> float:
    if value in (None, "", "unknown") or pd.isna(value):
        return 0.5
    try:
        numeric = float(value)
        if numeric > 1.0:
            numeric /= 5.0
        return max(0.0, min(1.0, numeric))
    except (TypeError, ValueError):
        return 0.5


def relationship_is_low_or_unknown(value: object) -> bool:
    if value in (None, "", "unknown") or pd.isna(value):
        return True
    try:
        numeric = float(value)
        return numeric <= 2.0 if numeric > 1.0 else numeric <= 0.4
    except (TypeError, ValueError):
        return True


def compute_reengage_score(row: dict) -> float:
    """Score only relationships with an explicit strength and interaction date."""
    relationship = row.get("relationship_strength")
    interaction_date = row.get("last_meaningful_interaction_at")
    if not _present(relationship) or not _present(interaction_date):
        return 0.0
    try:
        interaction = pd.to_datetime(interaction_date)
        if pd.isna(interaction):
            return 0.0
        if getattr(interaction, "tzinfo", None) is not None:
            interaction = interaction.tz_localize(None)
        days_since_interaction = max(
            0, (pd.Timestamp.utcnow().tz_localize(None) - interaction).days
        )
    except (TypeError, ValueError):
        return 0.0
    if days_since_interaction <= 30:
        return 0.0
    dormancy = (
        0.4
        if days_since_interaction <= 90
        else 0.8
        if days_since_interaction <= 180
        else 1.0
    )
    return min(
        1.0,
        0.60 * float(row.get("strategic_priority", 0.0) or 0.0)
        + 0.25 * normalize_relationship_strength(relationship)
        + 0.15 * dormancy,
    )


def compute_target_ecosystem_match(row: dict, ecosystem_terms: list[str]) -> float:
    combined = " ".join(
        str(value) if _present(value) else ""
        for value in [
            row.get("headline"),
            row.get("role"),
            row.get("company"),
            row.get("location"),
            row.get("about_text"),
            row.get("topics_text"),
        ]
    ).lower()
    matches = 0
    for term in ecosystem_terms:
        if term.lower() in combined:
            matches += 1
    return min(1.0, matches / max(len(ecosystem_terms), 1))


def bucket_action(row: dict) -> str:
    confidence = float(row.get("data_confidence", 0.0) or 0.0)
    alignment = float(row.get("goal_alignment", 0.0) or 0.0)
    relationship_strength = normalize_relationship_strength(
        row.get("relationship_strength")
    )

    if confidence < 0.40:
        return "INSUFFICIENT_DATA"
    if row.get("deprioritize_candidate"):
        return "DEPRIORITIZE_REVIEW"
    if row.get("reengage_score", 0.0) >= 0.60 and alignment >= 0.60:
        return "REENGAGE"
    if alignment >= 0.75 and relationship_strength >= 0.6:
        return "PRIORITIZE"
    return "WATCH"
