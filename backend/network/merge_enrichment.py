from __future__ import annotations

from pathlib import Path

import pandas as pd


def merge_enrichment(
    normalized_path: Path, enrichment_path: Path | None
) -> pd.DataFrame:
    people_df = pd.read_csv(normalized_path, dtype=str, keep_default_na=False)
    if enrichment_path is None:
        return people_df
    required_columns = [
        "person_key",
        "headline",
        "role",
        "company",
        "location",
        "about_text",
        "topics_text",
        "relationship_context",
        "last_meaningful_interaction_at",
        "relationship_strength",
        "active_recently",
    ]

    enrichment_df = pd.read_csv(enrichment_path, dtype=str, keep_default_na=False)
    if "person_key" not in enrichment_df:
        raise ValueError("Enrichment requires person_key")
    for column in required_columns:
        if column not in enrichment_df.columns:
            enrichment_df[column] = ""
    enrichment_df = enrichment_df.drop_duplicates("person_key", keep="last")
    merged = people_df.merge(
        enrichment_df[required_columns],
        on="person_key",
        how="left",
        suffixes=("", "_enrichment"),
    )
    for column in required_columns:
        if column == "person_key" or column not in merged.columns:
            continue
        enrichment_column = merged.get(f"{column}_enrichment", "")
        base_values = merged[column].fillna("").astype(str).str.strip()
        enrichment_values = (
            enrichment_column.fillna("").astype(str).str.strip()
            if hasattr(enrichment_column, "fillna")
            else ""
        )
        merged[column] = base_values.where(base_values.ne(""), enrichment_values)
    enrichment_columns = [
        column for column in merged.columns if column.endswith("_enrichment")
    ]
    return merged.drop(columns=enrichment_columns)
