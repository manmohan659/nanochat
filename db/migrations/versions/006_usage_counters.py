"""Counters behind the per-user and site-wide usage limits."""
import sqlalchemy as sa
from alembic import op

revision = "006_usage_counters"
down_revision = "005_auth_session_rotation"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "usage_counters",
        sa.Column("bucket", sa.String(100), primary_key=True),
        sa.Column("window_start", sa.BigInteger(), primary_key=True),
        sa.Column("count", sa.Integer(), nullable=False),
    )


def downgrade():
    op.drop_table("usage_counters")
