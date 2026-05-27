"""profiles table (replaces the legacy users table for app data)

Revision ID: 0004_profiles
Revises: 0003_vector_embeddings
Create Date: 2026-05-20

The legacy ``users`` table was a hand-rolled identity store from the
custom-JWT era — it held ``email``, ``hashed_password``, plus
``profile_data`` / ``settings`` JSONB blobs. Phase-2 moved identity to
Supabase Auth (``auth.users`` owns email + password + sessions). This
migration:

  - Creates a domain-owned ``profiles`` table keyed on the Supabase
    user id, holding only application metadata (display name, JSONB
    profile + settings).
  - Backfills any existing rows from ``users`` into ``profiles``.
  - Enables RLS so a user can only see their own row.

The ``users`` table itself stays around (FK target for legacy rows
that haven't been migrated). New writes go to ``profiles``; new
reads do too. A later migration will drop ``users`` once the data is
fully reconciled.
"""
from alembic import op


revision = "0004_profiles"
down_revision = "0003_vector_embeddings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS profiles (
          id UUID PRIMARY KEY,                            -- matches auth.users(id)
          display_name TEXT,
          avatar_url TEXT,
          profile_data JSONB NOT NULL DEFAULT '{}'::jsonb,
          settings JSONB NOT NULL DEFAULT '{}'::jsonb,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """
    )

    # RLS so the row is reachable only by its owner.
    op.execute("ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE profiles FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        DROP POLICY IF EXISTS profiles_owner ON profiles;
        CREATE POLICY profiles_owner ON profiles
            FOR ALL
            USING (id = auth.uid())
            WITH CHECK (id = auth.uid());
        """
    )

    # Backfill from the legacy users table when both exist. Idempotent
    # via ON CONFLICT — re-running the migration won't double-write.
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (
              SELECT 1 FROM information_schema.tables
              WHERE table_schema = 'public' AND table_name = 'users'
          ) THEN
            INSERT INTO profiles (id, profile_data, settings, created_at)
            SELECT id, COALESCE(profile_data, '{}'::jsonb),
                       COALESCE(settings, '{}'::jsonb),
                       COALESCE(created_at, NOW())
              FROM users
            ON CONFLICT (id) DO NOTHING;
          END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS profiles_owner ON profiles;")
    op.execute("DROP TABLE IF EXISTS profiles CASCADE;")
