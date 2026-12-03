"""Import, review, and act on one owner's professional network."""

import asyncio
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from auth import CurrentUser, get_current_user
from db import activity_repo, contacts_repo, profiles_repo
from db.session import get_db_session
from network.build_features import build_goal_profile_text
from network.ranking import rank_connections

router = APIRouter()
Bucket = Literal[
    "PRIORITIZE", "REENGAGE", "WATCH", "DEPRIORITIZE_REVIEW", "INSUFFICIENT_DATA"
]
MAX_BYTES = 8 * 1024 * 1024


class Goals(BaseModel):
    north_star: str = ""
    target_roles: list[str] = Field(default_factory=list)
    target_ecosystems: list[str] = Field(default_factory=list)
    focus_topics: list[str] = Field(default_factory=list)
    desired_connection_types: list[str] = Field(default_factory=list)
    horizons: dict[str, list[str]] = Field(default_factory=dict)


class Feedback(BaseModel):
    action: Literal[
        "engaged",
        "reached_out",
        "save_for_later",
        "skip",
        "wrong_recommendation",
        "mute_unfollow_manually",
        "keep_context_missing",
        "mark_irrelevant_90_days",
        "add_to_enrichment_shortlist",
    ]
    notes: str = Field(default="", max_length=2000)


async def read_upload(upload: UploadFile) -> bytes:
    data = await upload.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Each CSV must be at most 8 MiB")
    return data


def score_upload(
    connections: bytes, goals: dict, enrichment: bytes | None
) -> list[dict]:
    with TemporaryDirectory() as directory:
        root = Path(directory)
        raw = root / "connections.csv"
        raw.write_bytes(connections)
        extra = None
        if enrichment is not None:
            extra = root / "enrichment.csv"
            extra.write_bytes(enrichment)
        return rank_connections(raw, root / "normalized.csv", goals, extra).to_dict(
            "records"
        )


def profile_url(value: str) -> str | None:
    try:
        parsed = urlsplit(value)
    except ValueError:
        return None
    path = parsed.path.rstrip("/")
    if (
        parsed.scheme not in {"http", "https"}
        or parsed.hostname not in {"www.linkedin.com", "linkedin.com"}
        or not path.startswith("/in/")
        or len(path.split("/")) != 3
        or not path[4:]
    ):
        return None
    return "https://www.linkedin.com" + path


_SAVE = text("""
    INSERT INTO contacts (user_id, source_url, linkedin_url, name, title, company, source, metadata)
    VALUES (:owner, :identity, :url, :name, :title, :company, 'linkedin_export', CAST(:metadata AS jsonb))
    ON CONFLICT (user_id, source_url) WHERE source_url IS NOT NULL AND source_url <> ''
    DO UPDATE SET metadata = COALESCE(contacts.metadata, '{}'::jsonb) || EXCLUDED.metadata,
                  title = COALESCE(EXCLUDED.title, contacts.title),
                  company = COALESCE(EXCLUDED.company, contacts.company),
                  name = EXCLUDED.name
""")


@router.post("/import")
async def import_network(
    connections: UploadFile = File(...),
    goals: str | None = Form(None),
    enrichment: UploadFile | None = File(None),
    owner: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    """Import atomically. Omit goals to reuse the owner's onboarding targets."""
    owner_id = UUID(owner["id"])
    try:
        if goals is None:
            profile = await profiles_repo.get(session, owner_id) or {}
            saved = profile.get("settings") or {}
            parsed = Goals(
                target_roles=saved.get("target_roles", []),
                target_ecosystems=saved.get("target_companies", []),
            )
        else:
            parsed = Goals.model_validate_json(goals)
    except ValidationError:
        raise HTTPException(422, "Invalid goals JSON") from None
    if not build_goal_profile_text(parsed.model_dump()):
        raise HTTPException(422, "Provide goals or save onboarding targets first")
    try:
        rows = await asyncio.to_thread(
            score_upload,
            await read_upload(connections),
            parsed.model_dump(),
            await read_upload(enrichment) if enrichment else None,
        )
    except (ValueError, csv.Error):
        raise HTTPException(422, "Invalid connections or enrichment CSV") from None
    contacts = {}
    for row in rows:
        url = profile_url(row["profile_url"])
        identity = url or "linkedin-export:" + row["person_key"]
        contacts[identity] = {
            "owner": owner_id,
            "identity": identity,
            "url": url,
            "name": row["name"],
            "title": row["role"] or None,
            "company": row["company"] or None,
            "metadata": json.dumps({"network": row}, allow_nan=False),
        }
    if contacts:
        # Acquire row locks in a stable order across overlapping imports.
        await session.execute(_SAVE, [contacts[key] for key in sorted(contacts)])
    return {"rows": len(rows), "contacts_scored": len(contacts)}


@router.get("/recommendations")
async def recommendations(
    bucket: Bucket | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    owner: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(
        text("""
        SELECT id AS contact_id, name, metadata->'network' AS recommendation FROM contacts
        WHERE user_id = :owner AND metadata ? 'network'
          AND (CAST(:bucket AS text) IS NULL OR metadata->'network'->>'action_bucket' = :bucket)
        ORDER BY CASE WHEN :bucket = 'REENGAGE' THEN (metadata->'network'->>'reengage_score')::float
                      WHEN :bucket = 'DEPRIORITIZE_REVIEW' THEN -(metadata->'network'->>'strategic_priority')::float
                      ELSE (metadata->'network'->>'strategic_priority')::float END DESC, id
        LIMIT :limit OFFSET :offset
    """),
        {
            "owner": UUID(owner["id"]),
            "bucket": bucket,
            "limit": limit,
            "offset": offset,
        },
    )
    return {"recommendations": [dict(row) for row in result.mappings()]}


@router.post("/recommendations/{contact_id}/feedback", status_code=201)
async def record_feedback(
    contact_id: UUID,
    feedback: Feedback,
    owner: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    owner_id = UUID(owner["id"])
    contact = await contacts_repo.get(session, contact_id, owner_id)
    network = ((contact or {}).get("metadata") or {}).get("network")
    if not network:
        raise HTTPException(404, "Recommendation not found")
    record = await activity_repo.log(
        session,
        owner_id,
        "network_feedback",
        "linkedin",
        metadata={
            "contact_id": str(contact_id),
            "person_key": network["person_key"],
            "bucket": network["action_bucket"],
            **feedback.model_dump(),
        },
    )
    return {"id": record["id"], "action": feedback.action}


@router.get("/feedback")
async def feedback_history(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    owner: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(
        text("""
        SELECT id, created_at, metadata FROM activity_log WHERE user_id = :owner AND action_type = 'network_feedback'
        ORDER BY created_at DESC,id LIMIT :limit OFFSET :offset
    """),
        {"owner": UUID(owner["id"]), "limit": limit, "offset": offset},
    )
    return {"feedback": [dict(row) for row in result.mappings()]}
