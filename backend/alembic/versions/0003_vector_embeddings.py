"""vector embeddings table

Revision ID: 0003_vector_embeddings
Revises: 0002_rls
Create Date: 2026-05-19

A single ``vector_embeddings`` table replaces the per-user LangChain
``langchain_pg_embedding`` + ``langchain_pg_collection`` pair that the
old vector service maintained. The new schema:

* one row per chunk (resume excerpt, project description, network
  insight, outreach template, etc.)
* ``user_id`` makes RLS straightforward — same per-row owner policy as
  every other domain table
* ``collection`` distinguishes the logical sub-store (``user_profile``,
  ``outreach_templates``, ``network_knowledge``) without exploding into
  per-user tables
* ``embedding vector(1536)`` matches text-embedding-3-small dims
* IVFFlat index on ``embedding`` keeps similarity queries fast once the
  table grows past a few thousand rows
"""
from alembic import op


revision = "0003_vector_embeddings"
down_revision = "0002_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS vector_embeddings (
          id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
          user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          collection TEXT NOT NULL,
          content TEXT NOT NULL,
          metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
          embedding vector(1536),
          created_at TIMESTAMPTZ DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_vector_embeddings_user_collection
          ON vector_embeddings(user_id, collection);
        -- Approximate nearest-neighbour index. lists=100 is reasonable
        -- for <100K rows; tune upward (sqrt(n_rows) is the standard
        -- rule of thumb) as the table grows.
        CREATE INDEX IF NOT EXISTS idx_vector_embeddings_embedding
          ON vector_embeddings
          USING ivfflat (embedding vector_cosine_ops)
          WITH (lists = 100);
        """
    )

    # Bring the table under RLS the same way every other domain table is.
    op.execute("ALTER TABLE vector_embeddings ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE vector_embeddings FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        DROP POLICY IF EXISTS vector_embeddings_owner ON vector_embeddings;
        CREATE POLICY vector_embeddings_owner ON vector_embeddings
            FOR ALL
            USING (user_id = auth.uid())
            WITH CHECK (user_id = auth.uid());
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS vector_embeddings_owner ON vector_embeddings;")
    op.execute("DROP TABLE IF EXISTS vector_embeddings CASCADE;")
