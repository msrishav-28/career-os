from __future__ import annotations

import csv
import hashlib
import re
from pathlib import Path
from typing import Iterable

import pandas as pd

from network.config import CANONICAL_COLUMNS

_FIELD_ALIASES = {
    "name": ["first name", "full name", "name"],
    "profile_url": ["profile url", "linkedin url", "url", "profile"],
    "headline": ["headline"],
    "role": ["role", "position", "occupation", "title"],
    "company": ["company", "current company"],
    "location": ["location"],
    "about_text": ["about", "about text", "summary"],
    "topics_text": ["topics", "keywords", "interests"],
    "relationship_context": ["relationship context", "relationship"],
    "connected_on": ["connected on", "connection date"],
}


def _normalize_header(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()


def _find_matching_column(columns: Iterable[str], aliases: list[str]) -> str | None:
    normalized = {_normalize_header(col): col for col in columns}
    for alias in aliases:
        if alias in normalized:
            return normalized[alias]
    return None


def detect_encoding(file_path: str | Path) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with open(file_path, "r", encoding=encoding, newline="") as handle:
                handle.read()
            return encoding
        except UnicodeDecodeError:
            continue
    return "latin-1"


def normalize_linkedin(raw_path: str | Path, output_path: str | Path) -> dict:
    raw_path = Path(raw_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    encoding = detect_encoding(raw_path)
    with raw_path.open(encoding=encoding, newline="") as handle:
        reader = csv.reader(handle, strict=True)
        for columns in reader:
            if {_normalize_header(c) for c in columns} & {
                "name",
                "full name",
                "first name",
            }:
                break
        else:
            raise ValueError("Missing connection name columns")
        records = []
        for row in reader:
            if not any(field.strip() for field in row):
                continue
            if len(row) != len(columns) or len(records) >= 10000:
                raise ValueError("Invalid row or export exceeds 10000 rows")
            records.append(row)
        df = pd.DataFrame(records, columns=columns)

    column_map = {_normalize_header(column): column for column in df.columns}
    name_column = column_map.get("name") or column_map.get("full name")
    first_name_column = column_map.get("first name")
    last_name_column = column_map.get("last name")

    # Reconstruct a name if the source exports separate first/last names.
    normalized_rows = []
    for _, row in df.iterrows():
        item = {key: "" for key in CANONICAL_COLUMNS}
        item["platform"] = "linkedin"

        raw_name = row.get(name_column, "") if name_column else ""
        if pd.isna(raw_name) or not str(raw_name).strip():
            raw_name = " ".join(
                part
                for part in [
                    row.get(first_name_column, ""),
                    row.get(last_name_column, ""),
                ]
                if not pd.isna(part) and str(part).strip()
            )
        item["name"] = str(raw_name or "").strip()

        for canonical, aliases in _FIELD_ALIASES.items():
            if canonical == "name":
                continue
            mapped_col = _find_matching_column(df.columns, aliases)
            if mapped_col:
                val = row.get(mapped_col, "")
                item[canonical] = "" if pd.isna(val) else str(val).strip()

        if not item["name"]:
            item["name"] = "Unknown connection"

        if not item["profile_url"]:
            item["profile_url"] = ""

        key_source = "|".join(
            [
                item["name"],
                item["profile_url"],
                item["headline"],
                item["company"],
                item["role"],
            ]
        ).strip("|")
        item["person_key"] = hashlib.sha256(key_source.encode("utf-8")).hexdigest()[:12]
        normalized_rows.append(item)

    normalized_df = pd.DataFrame(normalized_rows, columns=CANONICAL_COLUMNS)
    normalized_df.to_csv(output_path, index=False)

    total_records = len(normalized_df)
    records_with_profile_url = int(
        normalized_df["profile_url"].fillna("").astype(str).str.strip().ne("").sum()
    )
    records_with_headline_role_company = int(
        (
            (normalized_df["headline"].fillna("").astype(str).str.strip() != "")
            | (normalized_df["role"].fillna("").astype(str).str.strip() != "")
            | (normalized_df["company"].fillna("").astype(str).str.strip() != "")
        ).sum()
    )
    records_eligible = int(
        (
            (normalized_df["headline"].fillna("").astype(str).str.strip() != "")
            | (normalized_df["role"].fillna("").astype(str).str.strip() != "")
            | (normalized_df["company"].fillna("").astype(str).str.strip() != "")
            | (normalized_df["about_text"].fillna("").astype(str).str.strip() != "")
            | (normalized_df["topics_text"].fillna("").astype(str).str.strip() != "")
        ).sum()
    )
    report = {
        "total_records": total_records,
        "records_with_profile_url": records_with_profile_url,
        "records_with_headline_role_company": records_with_headline_role_company,
        "eligible_for_semantic_scoring": records_eligible,
        "insufficient_data": max(total_records - records_eligible, 0),
    }
    return report
