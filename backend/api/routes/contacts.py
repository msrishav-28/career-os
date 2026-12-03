from fastapi import APIRouter, HTTPException, Query, Depends
from models import ContactCreate, ContactUpdate, ContactStatus, ContactType
from db import contacts_repo
from db.session import get_db_session
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
import uuid
from auth import get_current_user, CurrentUser

router = APIRouter()


@router.post("/")
async def create_contact(
    contact: ContactCreate,
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Create a new contact"""
    result = await contacts_repo.create(
        session, uuid.UUID(current_user["id"]), contact.model_dump(mode="json", exclude_none=True)
    )
    return result


@router.get("/")
async def get_contacts(
    status: Optional[ContactStatus] = None,
    contact_type: Optional[ContactType] = None,
    limit: int = Query(100, le=500),
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Get contacts with optional filters"""
    contacts = await contacts_repo.list(
        session,
        uuid.UUID(current_user["id"]),
        status=status.value if status else None,
        contact_type=contact_type.value if contact_type else None,
        limit=limit,
    )
    return {"contacts": contacts, "count": len(contacts)}


@router.get("/{contact_id}")
async def get_contact(
    contact_id: str,
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Get a single contact by ID — scoped to the authenticated user."""
    contact = await contacts_repo.get(
        session, uuid.UUID(contact_id), uuid.UUID(current_user["id"])
    )
    if not contact:
        # 404 (not 403) so we don't leak existence of other users' rows.
        raise HTTPException(status_code=404, detail="Contact not found")
    return contact


@router.put("/{contact_id}")
async def update_contact(
    contact_id: str,
    update: ContactUpdate,
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Update a contact — scoped to the authenticated user."""
    result = await contacts_repo.update(
        session,
        uuid.UUID(contact_id),
        uuid.UUID(current_user["id"]),
        {k: v for k, v in update.dict().items() if v is not None},
    )
    if not result:
        raise HTTPException(status_code=404, detail="Contact not found")
    return result


@router.get("/pipeline/summary")
async def get_pipeline_summary(
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user),
):
    """
    Get contact pipeline summary (count by status).

    Uses a single GROUP BY query instead of loading all contacts into
    memory and counting in Python (the previous O(n) implementation).
    """
    counts = await contacts_repo.count_by_status(
        session, uuid.UUID(current_user["id"])
    )
    # Ensure every known status is present, defaulting to 0
    summary = {status.value: counts.get(status.value, 0) for status in ContactStatus}
    return summary
