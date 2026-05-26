"""baseline schema

Revision ID: 0001_baseline
Revises:
Create Date: 2026-05-18

Initial schema for CareerOS, derived from ``backend/scripts/setup_db.sql``.

Design notes:

* ``users`` is kept for the transitional period while the legacy custom
  JWT path still mints users. Once the Supabase Auth migration is
  complete, a follow-up revision drops the ``users`` table and points
  the FKs at ``auth.users(id)`` instead. We use a regular FK to
  ``users(id)`` here rather than ``auth.users(id)`` so this migration
  works against both self-hosted Postgres (local docker-compose) and
  Supabase.
* ``vector`` extension is created so pgvector embeddings can land in a
  follow-up migration without a separate migration just for the
  extension.
"""
from alembic import op


# revision identifiers, used by Alembic.
revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp";')
    op.execute("CREATE EXTENSION IF NOT EXISTS vector;")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
          id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
          email TEXT UNIQUE NOT NULL,
          hashed_password TEXT,
          created_at TIMESTAMPTZ DEFAULT NOW(),
          profile_data JSONB,
          settings JSONB
        );
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS contacts (
          id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
          user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          name TEXT NOT NULL,
          email TEXT,
          linkedin_url TEXT,
          twitter_handle TEXT,
          github_username TEXT,
          company TEXT,
          title TEXT,
          tags TEXT[],
          source TEXT,
          contact_type TEXT NOT NULL DEFAULT 'career',
          status TEXT NOT NULL DEFAULT 'discovered',
          quality_score INTEGER DEFAULT 5,
          metadata JSONB DEFAULT '{}'::jsonb,
          created_at TIMESTAMPTZ DEFAULT NOW(),
          last_contacted_at TIMESTAMPTZ
        );
        CREATE INDEX IF NOT EXISTS idx_contacts_user_status ON contacts(user_id, status);
        CREATE INDEX IF NOT EXISTS idx_contacts_tags ON contacts USING GIN(tags);
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS campaigns (
          id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
          user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          name TEXT NOT NULL,
          campaign_type TEXT NOT NULL,
          target_persona TEXT,
          status TEXT NOT NULL DEFAULT 'active',
          metadata JSONB DEFAULT '{}'::jsonb,
          created_at TIMESTAMPTZ DEFAULT NOW()
        );
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS messages (
          id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
          user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          contact_id UUID REFERENCES contacts(id) ON DELETE CASCADE,
          campaign_id UUID REFERENCES campaigns(id) ON DELETE SET NULL,
          platform TEXT NOT NULL,
          subject TEXT,
          body TEXT NOT NULL,
          personalization_score INTEGER DEFAULT 0,
          status TEXT NOT NULL DEFAULT 'draft',
          sent_at TIMESTAMPTZ,
          opened_at TIMESTAMPTZ,
          replied_at TIMESTAMPTZ,
          reply_content TEXT,
          sentiment TEXT,
          metadata JSONB DEFAULT '{}'::jsonb,
          created_at TIMESTAMPTZ DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_messages_status ON messages(user_id, status);
        CREATE INDEX IF NOT EXISTS idx_messages_campaign ON messages(campaign_id);
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS opportunities (
          id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
          user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          title TEXT NOT NULL,
          company TEXT,
          url TEXT,
          opportunity_type TEXT NOT NULL,
          description TEXT,
          requirements TEXT[],
          match_score INTEGER DEFAULT 0,
          status TEXT NOT NULL DEFAULT 'discovered',
          source TEXT,
          discovered_at TIMESTAMPTZ DEFAULT NOW(),
          deadline TIMESTAMPTZ,
          metadata JSONB DEFAULT '{}'::jsonb
        );
        CREATE INDEX IF NOT EXISTS idx_opportunities_match_score ON opportunities(user_id, match_score DESC);
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS activity_log (
          id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
          user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          action_type TEXT NOT NULL,
          platform TEXT,
          success BOOLEAN DEFAULT true,
          metadata JSONB DEFAULT '{}'::jsonb,
          created_at TIMESTAMPTZ DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_activity_date ON activity_log(user_id, created_at DESC);
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_insights (
          id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
          user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          insight_type TEXT NOT NULL,
          title TEXT NOT NULL,
          description TEXT,
          action_items TEXT[],
          priority TEXT DEFAULT 'medium',
          status TEXT DEFAULT 'new',
          metadata JSONB DEFAULT '{}'::jsonb,
          created_at TIMESTAMPTZ DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_insights_status ON agent_insights(user_id, status, priority);
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS webhook_endpoints (
          id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
          user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          url TEXT NOT NULL,
          event_types TEXT[] NOT NULL DEFAULT '{}',
          secret TEXT,
          is_active BOOLEAN DEFAULT true,
          created_at TIMESTAMPTZ DEFAULT NOW(),
          last_triggered_at TIMESTAMPTZ
        );
        CREATE INDEX IF NOT EXISTS idx_webhook_user ON webhook_endpoints(user_id, is_active);
        """
    )


def downgrade() -> None:
    # Reverse order to respect FK dependencies.
    for table in (
        "webhook_endpoints",
        "agent_insights",
        "activity_log",
        "opportunities",
        "messages",
        "campaigns",
        "contacts",
        "users",
    ):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE;")
    # Leave extensions in place — dropping them can break unrelated objects.
