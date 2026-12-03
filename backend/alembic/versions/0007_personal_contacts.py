"""Add the existing contact API's research fields on new installs."""
from alembic import op

revision = "0007_personal_contacts"
down_revision = "0006_contact_idempotency"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE contacts ADD COLUMN IF NOT EXISTS lab_url TEXT,
        ADD COLUMN IF NOT EXISTS research_areas TEXT[],
        ADD COLUMN IF NOT EXISTS publications JSONB
    """)


def downgrade():
    # The fields may predate this revision and hold user-entered data.
    pass
