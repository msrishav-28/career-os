"""row-level security on domain tables

Revision ID: 0002_rls
Revises: 0001_baseline
Create Date: 2026-05-18

Enables Postgres Row-Level Security on every domain table and adds an
``owner`` policy that restricts both reads and writes to rows where
``user_id`` matches the authenticated user.

The user identity is sourced from the standard PostgREST / Supabase
claim path::

    auth.uid()  -- COALESCE(current_setting('request.jwt.claims', true)::jsonb ->> 'sub', '')::uuid

Our backend sets ``request.jwt.claims`` per-request in
``db.session.set_session_user`` so RLS fires for application traffic
too. Supabase's anon role uses the same mechanism end-to-end.

We define ``auth.uid()`` if it doesn't already exist (it always exists
in Supabase; it doesn't in local docker-compose Postgres). Defining it
ourselves makes this migration run against both environments
identically.
"""
from alembic import op


# revision identifiers, used by Alembic.
revision = "0002_rls"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


_TABLES = (
    "contacts",
    "campaigns",
    "messages",
    "opportunities",
    "activity_log",
    "agent_insights",
    "webhook_endpoints",
)


def upgrade() -> None:
    # Ensure auth schema + uid() helper exist. Supabase already has
    # these; local Postgres does not. Idempotent.
    op.execute(
        """
        CREATE SCHEMA IF NOT EXISTS auth;
        CREATE OR REPLACE FUNCTION auth.uid() RETURNS uuid
        LANGUAGE sql STABLE AS $$
            SELECT NULLIF(
                current_setting('request.jwt.claims', true)::jsonb ->> 'sub',
                ''
            )::uuid
        $$;
        """
    )

    for table in _TABLES:
        # Enable + force RLS so even table owners must satisfy policies.
        # FORCE is important because the connection user owns the schema
        # in self-hosted setups; without FORCE, ownership bypasses RLS.
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")

        # Owner policy: row visible to and writable by its owning user.
        op.execute(
            f"""
            DROP POLICY IF EXISTS {table}_owner ON {table};
            CREATE POLICY {table}_owner ON {table}
                FOR ALL
                USING (user_id = auth.uid())
                WITH CHECK (user_id = auth.uid());
            """
        )


def downgrade() -> None:
    for table in _TABLES:
        op.execute(f"DROP POLICY IF EXISTS {table}_owner ON {table};")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")
    # Don't drop auth.uid() / auth schema — they may be Supabase-managed.
