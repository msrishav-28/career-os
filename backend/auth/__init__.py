"""
Authentication package.

Phase 3: the custom-JWT helpers (``create_access_token`` /
``verify_token`` / ``hash_password`` etc.) are gone. Identity is
issued by Supabase Auth and verified via ``auth/supabase.py``. The
only public surface routes need is the ``get_current_user``
dependency.
"""
from auth.dependencies import CurrentUser, get_current_user

__all__ = [
    "CurrentUser",
    "get_current_user",
]
