"""llm_calls ledger table

Revision ID: 0005_llm_calls
Revises: 0004_profiles
Create Date: 2026-05-21

Per-call audit trail for every LLM round-trip. One row per
``router.complete()`` invocation:

  - tracks input/cached_input/output tokens broken out so we can see
    how well prompt caching is paying off in production
  - records actual ``cost_usd`` so monthly billing reports are a single
    ``SUM(cost_usd) GROUP BY user_id, month`` away
  - keeps ``provider`` and ``tier`` so a future cost-attribution dashboard
    can answer "what fraction of spend is on Sonnet outbound vs Haiku
    triage" without joining external tables

RLS owner policy mirrors every other domain table — a user can only
see their own calls. The service role bypasses RLS for the periodic
finance roll-up job.
"""
from alembic import op


revision = "0005_llm_calls"
down_revision = "0004_profiles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS llm_calls (
          id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
          user_id UUID NOT NULL,
          provider TEXT NOT NULL,             -- 'anthropic' | 'openai'
          tier TEXT NOT NULL,                 -- 'triage' | 'outbound' | 'batch' | 'embed'
          model TEXT NOT NULL,                -- e.g. 'claude-haiku-4-5'
          input_tokens INTEGER NOT NULL DEFAULT 0,
          cached_input_tokens INTEGER NOT NULL DEFAULT 0,
          cache_write_tokens INTEGER NOT NULL DEFAULT 0,
          output_tokens INTEGER NOT NULL DEFAULT 0,
          cost_usd NUMERIC(12, 6) NOT NULL DEFAULT 0,
          latency_ms INTEGER NOT NULL DEFAULT 0,
          metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        -- Hot index for "this user's spend today / this month".
        CREATE INDEX IF NOT EXISTS idx_llm_calls_user_created
          ON llm_calls(user_id, created_at DESC);
        -- Per-model cost analysis.
        CREATE INDEX IF NOT EXISTS idx_llm_calls_model_created
          ON llm_calls(model, created_at DESC);
        """
    )

    op.execute("ALTER TABLE llm_calls ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE llm_calls FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        DROP POLICY IF EXISTS llm_calls_owner ON llm_calls;
        CREATE POLICY llm_calls_owner ON llm_calls
            FOR ALL
            USING (user_id = auth.uid())
            WITH CHECK (user_id = auth.uid());
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS llm_calls_owner ON llm_calls;")
    op.execute("DROP TABLE IF EXISTS llm_calls CASCADE;")
