"""Initial dataset and version catalog.

Revision ID: 0001
Revises:
"""

from alembic import op
import sqlalchemy as sa


revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


# Tạo bảng datasets và dataset_versions để lưu quyền sở hữu và metadata phiên bản.
# Đặt khóa chính ghép dataset_id/version và khóa ngoại liên kết phiên bản với dataset.
def upgrade() -> None:
    op.create_table(
        "datasets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner", sa.String(100), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("created_at", sa.String(32), nullable=False),
    )
    op.create_table(
        "dataset_versions",
        sa.Column("dataset_id", sa.String(36), sa.ForeignKey("datasets.id"), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("byte_size", sa.BigInteger(), nullable=False),
        sa.Column("row_count", sa.BigInteger(), nullable=False),
        sa.Column("columns_json", sa.Text(), nullable=False),
        sa.Column("profile_json", sa.Text(), nullable=False),
        sa.Column("snapshot_path", sa.Text(), nullable=False),
        sa.Column("database_path", sa.Text(), nullable=False),
        sa.Column("created_at", sa.String(32), nullable=False),
    )


# Gỡ schema của migration đầu tiên, xóa bảng phiên bản trước bảng dataset.
# Thao tác này xóa metadata trong hai bảng, không tự xóa file CSV hoặc DuckDB trên đĩa.
def downgrade() -> None:
    op.drop_table("dataset_versions")
    op.drop_table("datasets")
