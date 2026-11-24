"""Schema metadata catalog; các revision lịch sử giữ nguyên."""
from sqlalchemy import BigInteger, Column, ForeignKey, Integer, MetaData, String, Table, Text


metadata = MetaData()
# Catalog chỉ lưu metadata/version và đường dẫn; dữ liệu phân tích nằm trong snapshot/DuckDB.
datasets = Table(
    "datasets", metadata,
    Column("id", String(36), primary_key=True),
    Column("owner", String(100), nullable=False),
    Column("name", Text, nullable=False),
    Column("created_at", String(32), nullable=False),
)
versions = Table(
    "dataset_versions", metadata,
    Column("dataset_id", String(36), ForeignKey("datasets.id"), primary_key=True),
    Column("version", Integer, primary_key=True),
    Column("sha256", String(64), nullable=False),
    Column("analytics_sha256", String(64), nullable=True),
    Column("byte_size", BigInteger, nullable=False),
    Column("row_count", BigInteger, nullable=False),
    Column("columns_json", Text, nullable=False),
    Column("profile_json", Text, nullable=False),
    Column("snapshot_path", Text, nullable=False),
    Column("database_path", Text, nullable=False),
    Column("created_at", String(32), nullable=False),
)

# Nguồn live giữ thông tin công khai/context; credentials được resolve từ config ngoài catalog.
live_sources = Table("live_sources", metadata,
    Column("id", String(36), primary_key=True), Column("public_json", Text, nullable=False),
    Column("context_json", Text))
# Hội thoại lưu context kế thừa, run/message/tool-call lưu lịch sử từng lượt xử lý.
conversations = Table("conversations", metadata,
    Column("id", String(36), primary_key=True),
    Column("source_id", String(36), ForeignKey("live_sources.id"), nullable=False),
    Column("context_json", Text, nullable=False), Column("created_at", String(40), nullable=False))
analysis_runs = Table("analysis_runs", metadata,
    Column("id", String(36), primary_key=True),
    Column("conversation_id", String(36), ForeignKey("conversations.id"), nullable=False),
    Column("status", String(24), nullable=False), Column("body_json", Text, nullable=False))
messages = Table("messages", metadata,
    Column("id", String(36), primary_key=True),
    Column("conversation_id", String(36), ForeignKey("conversations.id"), nullable=False),
    Column("run_id", String(36), ForeignKey("analysis_runs.id"), nullable=False),
    Column("role", String(16), nullable=False), Column("content", Text, nullable=False))
tool_calls = Table("tool_calls", metadata,
    Column("id", String(36), primary_key=True),
    Column("run_id", String(36), ForeignKey("analysis_runs.id"), nullable=False),
    Column("body_json", Text, nullable=False))


