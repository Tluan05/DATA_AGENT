"""Nguồn live và run local; không đổi metadata của dataset file."""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("live_sources", sa.Column("id", sa.String(36), primary_key=True),
                    sa.Column("public_json", sa.Text(), nullable=False),
                    sa.Column("context_json", sa.Text(), nullable=True))
    op.create_table("conversations", sa.Column("id", sa.String(36), primary_key=True),
                    sa.Column("source_id", sa.String(36), sa.ForeignKey("live_sources.id"), nullable=False),
                    sa.Column("context_json", sa.Text(), nullable=False),
                    sa.Column("created_at", sa.String(40), nullable=False))
    op.create_table("analysis_runs", sa.Column("id", sa.String(36), primary_key=True),
                    sa.Column("conversation_id", sa.String(36), sa.ForeignKey("conversations.id"), nullable=False),
                    sa.Column("status", sa.String(24), nullable=False),
                    sa.Column("body_json", sa.Text(), nullable=False))
    op.create_table("messages", sa.Column("id", sa.String(36), primary_key=True),
                    sa.Column("conversation_id", sa.String(36), sa.ForeignKey("conversations.id"), nullable=False),
                    sa.Column("run_id", sa.String(36), sa.ForeignKey("analysis_runs.id"), nullable=False),
                    sa.Column("role", sa.String(16), nullable=False), sa.Column("content", sa.Text(), nullable=False))
    op.create_table("tool_calls", sa.Column("id", sa.String(36), primary_key=True),
                    sa.Column("run_id", sa.String(36), sa.ForeignKey("analysis_runs.id"), nullable=False),
                    sa.Column("body_json", sa.Text(), nullable=False))


def downgrade():
    for table in ("tool_calls", "messages", "analysis_runs", "conversations", "live_sources"):
        op.drop_table(table)
