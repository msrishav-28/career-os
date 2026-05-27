from fastapi import APIRouter, HTTPException, Depends
from models import UserProfile, UserSettings
from services import vector_service
from db import profiles_repo
from db.session import get_db_session
from sqlalchemy.ext.asyncio import AsyncSession
import uuid
from auth import get_current_user, CurrentUser

router = APIRouter()


@router.post("/store")
async def store_profile(
    profile: UserProfile,
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Store user profile in the vector index and the profiles table."""
    vector_service.store_user_profile(current_user["id"], profile.dict())
    await profiles_repo.upsert(
        session,
        uuid.UUID(current_user["id"]),
        profile_data=profile.dict(),
    )
    return {"message": "Profile stored successfully", "user_id": current_user["id"]}


@router.get("/query")
async def query_profile(
    query: str,
    n_results: int = 5,
    current_user: CurrentUser = Depends(get_current_user),
):
    """Query the user's vector profile memory."""
    n_results = max(1, min(n_results, 50))
    results = vector_service.query_user_profile(current_user["id"], query, n_results)
    return {"results": results, "count": len(results)}


@router.get("/")
async def get_profile(
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user),
):
    """
    Return the caller's profile row.

    If the row doesn't exist yet (e.g. brand-new Supabase user that
    hasn't completed onboarding), return an empty shell rather than
    404 so the dashboard can render.
    """
    user_id = uuid.UUID(current_user["id"])
    row = await profiles_repo.get(session, user_id)
    if not row:
        return {
            "id": current_user["id"],
            "email": current_user.get("email"),
            "name": current_user.get("name"),
            "profile_data": {},
            "settings": {},
        }
    # Merge in identity-side fields from the Supabase JWT so the
    # frontend doesn't need a second round-trip for email/name/avatar.
    row.setdefault("email", current_user.get("email"))
    row.setdefault("name", current_user.get("name") or row.get("display_name"))
    return row


@router.put("/settings")
async def update_settings(
    settings: UserSettings,
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Update user settings."""
    await profiles_repo.upsert(
        session,
        uuid.UUID(current_user["id"]),
        settings=settings.dict(),
    )
    return {"message": "Settings updated successfully"}
