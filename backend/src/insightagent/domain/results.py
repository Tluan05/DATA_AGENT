"""DTO evidence của truy vấn PostgreSQL; giữ riêng semantics provenance của từng loại nguồn."""
from typing import Any, Literal
from pydantic import Field
from insightagent.domain.base import StrictModel


class WarehouseLineage(StrictModel):
    """Lần nạp warehouse mà truy vấn đọc (cùng snapshot): truy ngược kết quả về bộ file nguồn.

    `manifest_sha256` băm danh sách {tên file: SHA-256} của lần nạp; chi tiết từng file nằm ở
    `meta.load_files` trong warehouse. Đây không phải checksum toàn bộ database.
    """
    load_id: str
    manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    published_at: str


# Evidence lưu kết quả tại thời điểm truy vấn; dữ liệu nguồn thay đổi không cập nhật artifact cũ.
class QueryResult(StrictModel):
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
    # Chỉ nguồn warehouse có lineage; nguồn demo/khác để None (artifact cũ không có trường này).
    lineage: WarehouseLineage | None = None
    artifact_sha256: str


