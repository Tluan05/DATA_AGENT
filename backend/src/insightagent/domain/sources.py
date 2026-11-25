"""DTO nguồn/context công khai; không chứa thông tin kết nối."""
from typing import Any
from insightagent.domain.base import StrictModel


# Metadata cột phục vụ kiểm tham chiếu SQL, không chứa giá trị của dữ liệu nguồn.
class ColumnInfo(StrictModel):
    name: str
    data_type: str
    nullable: bool


# Một quan hệ một cột; nguồn khám phá chỉ công bố FK đã xác minh trong phạm vi.
class RelationInfo(StrictModel):
    table: str
    column: str
    target_table: str
    target_column: str


# Tên bảng có schema giúp policy phân biệt bảng được phép với quan hệ ngoài nguồn.
class TableInfo(StrictModel):
    name: str
    columns: list[ColumnInfo]
    primary_key: list[str]


# Revision nhận diện metadata/ngữ nghĩa, không phải checksum toàn bộ dữ liệu DB.
class SourceContext(StrictModel):
    source_id: str
    schema_revision: str
    semantic_version: str
    tables: list[TableInfo]
    relationships: list[RelationInfo]
    semantics: dict[str, Any]
    metadata_is_untrusted: bool = True

    def restrict_to(self, tables) -> None:
        """Thu hẹp tại chỗ về tập bảng đã chọn, chỉ giữ quan hệ nằm trọn trong tập đó.

        Process cha (context trả Agent) và worker (tái lập phạm vi trước policy) phải
        lọc giống hệt nhau; schema_revision của toàn nguồn được giữ nguyên.
        """
        selected = set(tables)
        self.tables = [t for t in self.tables if t.name in selected]
        self.relationships = [r for r in self.relationships if r.table in selected and r.target_table in selected]


# Danh mục gọn cho bước chọn bảng trước khi Agent nhận context chi tiết. `semantics` là hợp đồng ngữ
# nghĩa của nguồn (cùng nội dung với `SourceContext.semantics`): Agent cần nó ngay từ bước chọn bảng
# để dựng prompt và biết bảng gốc của metric, trước khi đọc schema chi tiết.
class SourceTableList(StrictModel):
    source_id: str
    tables: list[str]
    semantic_version: str
    semantics: dict[str, Any]


