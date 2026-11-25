"""Cấu hình kết nối private; chỉ bootstrap/connector resolve credentials."""
from uuid import UUID
from typing import Any
from pydantic import Field
from insightagent.domain.base import StrictModel

# Chỉ server đọc cấu hình kết nối; các hợp đồng công khai bên dưới không chứa secret.
class SourceConfig(StrictModel):
    source_id: UUID
    name: str
    host: str
    port: int = Field(default=5432, ge=1, le=65535)
    database: str
    user: str
    password_file: str = Field(repr=False)
    schema_name: str = Field(default="retail", pattern=r"^[a-z][a-z0-9_]*$")
    # Danh mục bảng của nguồn; mỗi context/truy vấn vẫn chỉ chọn tối đa 4 bảng.
    tables: list[str] = Field(min_length=1, max_length=16)
    # Nguồn chưa đăng ký ngữ nghĩa không tự được coi là đã phê duyệt KPI.
    semantic_version: str = "unmapped"
    semantics: dict[str, Any] = Field(default_factory=lambda: {"status": "UNMAPPED", "business_approved": False})
    # SHA-256 nội dung hợp đồng đóng gói mà cấu hình này đã kiểm (tùy chọn). Có ghim mà lệch thì
    # registry từ chối, để sửa hợp đồng không âm thầm đổi nghĩa của nguồn đang chạy.
    semantic_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    # Nguồn là warehouse do `insightagent-load` công bố: evidence ghi lần nạp đang dùng
    # (`meta.current_loads`), thiếu thông tin lần nạp thì từ chối truy vấn.
    warehouse_lineage: bool = False


