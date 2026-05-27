"""
Database package — exports all repository singletons and session utilities.

Phase 3: ``users_repo`` is gone. Identity is owned by Supabase Auth
(``auth.users``); application-side per-user metadata moved to
``profiles_repo`` against the new ``profiles`` table.
"""
from db.session import get_db_session, get_sessionmaker
from db.profiles_repo import profiles_repo
from db.contacts_repo import contacts_repo
from db.messages_repo import messages_repo
from db.campaigns_repo import campaigns_repo
from db.opportunities_repo import opportunities_repo
from db.insights_repo import insights_repo
from db.activity_repo import activity_repo

__all__ = [
    "get_db_session",
    "get_sessionmaker",
    "profiles_repo",
    "contacts_repo",
    "messages_repo",
    "campaigns_repo",
    "opportunities_repo",
    "insights_repo",
    "activity_repo",
]
