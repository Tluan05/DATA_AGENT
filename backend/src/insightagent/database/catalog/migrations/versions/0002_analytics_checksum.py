"""Checksum DuckDB; legacy versions remain unverified until rebuilt."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("dataset_versions", sa.Column("analytics_sha256", sa.String(64), nullable=True))


def downgrade():
    op.drop_column("dataset_versions", "analytics_sha256")
