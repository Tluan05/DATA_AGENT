"""Schema metadata catalog; các revision lịch sử giữ nguyên."""
from sqlalchemy import Column, ForeignKey, MetaData, String, Table, Text


metadata = MetaData()
# Bảng dataset CSV cũ được migration 0004 đổi tên thành `legacy_csv_*` (lưu trữ, không còn dùng);
# catalog hiện chỉ lưu nguồn database, hội thoại và run.
# Nguồn PostgreSQL giữ thông tin công khai/context; credentials được resolve từ config ngoài catalog.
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


