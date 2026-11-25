"""Lưu trữ metadata dataset CSV khi gỡ luồng CSV: đổi tên bảng, không xóa dòng nào.

Luồng CSV (upload → snapshot → DuckDB) đã bị gỡ (25/11/2026). Metadata cũ được giữ nguyên trong
`legacy_csv_datasets`/`legacy_csv_dataset_versions` để còn truy vết evidence lịch sử; không đọc hay
ghi file trong migration. Downgrade đổi tên lại như cũ.
"""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.rename_table("dataset_versions", "legacy_csv_dataset_versions")
    op.rename_table("datasets", "legacy_csv_datasets")


def downgrade():
    op.rename_table("legacy_csv_datasets", "datasets")
    op.rename_table("legacy_csv_dataset_versions", "dataset_versions")
