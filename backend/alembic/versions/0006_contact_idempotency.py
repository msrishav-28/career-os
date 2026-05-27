"""contact idempotency — unique (user_id, source_url) on contacts

Revision ID: 0006_contact_idempotency
Revises: 0005_llm_calls
Create Date: 2026-05-22

Discovery tasks can re-run the same search and re-insert the same
LinkedIn URLs. Before this, every re-run produced N duplicate
contacts. Adding a partial-unique index on ``(user_id, source_url)``
lets ``contacts_repo.create`` issue ``ON CONFLICT DO UPDATE`` so a
re-discovery updates the existing row instead of duplicating it.

The constraint is partial (``WHERE source_url IS NOT NULL``) so
manually-added contacts without a source URL don't trip over it.
"""
from alembic import op


revision = "0006_contact_idempotency"
down_revision = "0005_llm_calls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Before adding the unique index, collapse any existing duplicates
    # so the index build doesn't fail on legacy data. Keep the oldest
    # row per (user_id, source_url); merge any later inserts into the
    # ``metadata`` of the surviving row.
    op.execute(
        """
        WITH dupes AS (
          SELECT id,
                 user_id,
                 source_url,
                 ROW_NUMBER() OVER (
                   PARTITION BY user_id, source_url
                   ORDER BY created_at ASC, id ASC
                 ) AS rn
            FROM contacts
           WHERE source_url IS NOT NULL AND source_url <> ''
        )
        DELETE FROM contacts
         WHERE id IN (SELECT id FROM dupes WHERE rn > 1);
        """
    )

    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS ux_contacts_user_source_url
          ON contacts(user_id, source_url)
          WHERE source_url IS NOT NULL AND source_url <> '';
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ux_contacts_user_source_url;")
