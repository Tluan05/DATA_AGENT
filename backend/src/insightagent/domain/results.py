"""DTO evidence live; giữ riêng semantics provenance của từng loại nguồn."""
from typing import Any, Literal
from insightagent.domain.base import StrictModel


# Evidence lưu kết quả tại thời điểm truy vấn; dữ liệu nguồn thay đổi không cập nhật artifact cũ.
class LiveResult(StrictModel):
    evidence_kind: Literal["postgresql_live"] = "postgresql_live"
    result_id: str
    source_id: str
    run_id: str | None = None
    schema_revision: str
    semantic_version: str
    sql: str
    started_at: str
    created_at: str
    duration_ms: float
    columns: list[str]
    column_types: list[str]
    rows: list[dict[str, Any]]
    truncated: bool
    row_limit: int
    # Không suy độ mới upstream từ started_at/created_at của chính truy vấn.
    upstream_updated_at: str | None = None
    artifact_sha256: str


