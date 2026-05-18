from fastapi import APIRouter, HTTPException, Depends
from models import UserProfile, UserSettings
from services import vector_service
from db import users_repo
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
    """Store user profile in vector database."""
    vector_service.store_user_profile(current_user["id"], profile.dict())
    await users_repo.update(
        session, uuid.UUID(current_user["id"]), {"profile_data": profile.dict()}
    )
    return {"message": "Profile stored successfully", "user_id": current_user["id"]}


@router.get("/query")
async def query_profile(
    query: str,
    n_results: int = 5,
    current_user: CurrentUser = Depends(get_current_user),
):
    """Query user profile memory."""
    # Clamp n_results so unauthenticated calls (or accidental high values)
    # can't blow up the vector store budget per request.
    n_results = max(1, min(n_results, 50))
    results = vector_service.query_user_profile(current_user["id"], query, n_results)
    return {"results": results, "count": len(results)}


@router.get("/")
async def get_profile(
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Get user profile."""
    user = await users_repo.get_by_id(session, uuid.UUID(current_user["id"]))
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    # Defense-in-depth: scrub hashed_password before returning. RLS will
    # do this once Supabase Auth is wired, but until then, never let the
    # password hash cross the API boundary.
    user.pop("hashed_password", None)
    return user


@router.put("/settings")
async def update_settings(
    settings: UserSettings,
    session: AsyncSession = Depends(get_db_session),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Update user settings."""
    await users_repo.update(
        session, uuid.UUID(current_user["id"]), {"settings": settings.dict()}
    )
    return {"message": "Settings updated successfully"}
