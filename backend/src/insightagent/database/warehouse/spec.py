"""Khai báo một bộ dữ liệu nạp vào warehouse: file nguồn đã kiểm chứng, bảng có kiểu, khóa và luật chất lượng.

Spec là dữ liệu thuần, không mở kết nối hay file. Loader (`loader.py`) dựa vào spec để:
kiểm SHA-256/header của file, COPY nguyên văn vào schema raw, dựng bảng có kiểu trong schema tạm,
kiểm chất lượng rồi mới công bố. Tên cột giữ nguyên như file nguồn để truy vết được từng cột.
"""
from dataclasses import dataclass
import re
from typing import Literal

Severity = Literal["error", "warning"]
# Kiểu được ghép vào DDL/biểu thức CAST nên chỉ nhận allowlist này (tên cột luôn được quote riêng).
COLUMN_TYPE = re.compile(r"text|integer|smallint|bigint|boolean|date|timestamp|numeric\(\d{1,2},\d{1,2}\)")


@dataclass(frozen=True)
class Column:
    """Một cột của bảng đích; `type` là kiểu PostgreSQL (text, integer, smallint, numeric(p,s), timestamp)."""
    name: str
    type: str = "text"
    nullable: bool = True

    def __post_init__(self) -> None:
        if not COLUMN_TYPE.fullmatch(self.type):
            raise ValueError(f"Kiểu cột ngoài allowlist: {self.type}")


@dataclass(frozen=True)
class ForeignKey:
    """Quan hệ một cột. `enforced=False`: chỉ đo tỷ lệ mồ côi (cảnh báo), không tạo ràng buộc."""
    column: str
    target_table: str
    target_column: str
    enforced: bool = True


@dataclass(frozen=True)
class DomainCheck:
    """Miền giá trị của một cột: tập giá trị cho phép và/hoặc khoảng [minimum, maximum]."""
    column: str
    allowed: tuple[str, ...] | None = None
    minimum: float | None = None
    maximum: float | None = None
    severity: Severity = "error"


@dataclass(frozen=True)
class SourceFile:
    """File CSV nguồn đã kiểm chứng: SHA-256 ghim sẵn và header đúng thứ tự cột."""
    filename: str
    sha256: str
    raw_table: str
    columns: tuple[str, ...]


@dataclass(frozen=True)
class TableSpec:
    """Bảng có kiểu được dựng từ một bảng raw (một dòng raw thành đúng một dòng đích)."""
    name: str
    source: str
    columns: tuple[Column, ...]
    primary_key: tuple[str, ...]
    foreign_keys: tuple[ForeignKey, ...] = ()
    domains: tuple[DomainCheck, ...] = ()


@dataclass(frozen=True)
class DatasetSpec:
    """Một bộ dữ liệu. `tables` theo thứ tự cha trước con; file không có bảng đích chỉ nằm ở raw."""
    name: str
    raw_schema: str
    target_schema: str
    files: tuple[SourceFile, ...]
    tables: tuple[TableSpec, ...]

    @property
    def build_schema(self) -> str:
        """Schema dựng tạm trong transaction nạp; đổi tên thành `target_schema` khi công bố."""
        return self.target_schema + "_build"

    @property
    def retired_schema(self) -> str:
        """Tên tạm của bản đang công bố trong lúc hoán đổi; bị xóa ngay trong cùng transaction."""
        return self.target_schema + "_retired"

    def file_for(self, raw_table: str) -> SourceFile:
        return next(item for item in self.files if item.raw_table == raw_table)
