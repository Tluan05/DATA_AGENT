"""Hợp đồng MCP công khai; không có transport, service hoặc thông tin kết nối."""
from typing import Annotated, Any, Generic, TypeVar
from pydantic import BaseModel, Field, model_validator

from insightagent.domain.models import StrictModel

# SDK dùng type hint công bố schema; giữ strict int để không nhận chuỗi số âm thầm.
Version = Annotated[int, Field(ge=1, strict=True)]
RowLimit = Annotated[int, Field(ge=1, le=500, strict=True)]
SQL = Annotated[str, Field(min_length=1, max_length=4000)]
# Tập bảng nguồn live được chọn cho một lượt; giới hạn khớp kiểm tra phạm vi ở service.
TableList = Annotated[list[str], Field(min_length=1, max_length=4)]
T = TypeVar("T")


# Mã lỗi ổn định cho workflow và thông điệp cho người đọc.
# Mặc định không gợi ý retry; client hiện cũng không tự retry tool call.
class ToolError(BaseModel):
    code: str
    message: str
    retryable: bool = False


class _ToolEnvelope(StrictModel):
    """Trường chung của envelope tool, từ chối trường ngoài hợp đồng; data do lớp con định kiểu."""
    ok: bool
    call_id: str
    tool: str
    duration_ms: float
    data: Any = None
    error: ToolError | None = None

    # Kiểm cả ở server và client: JSON Schema không biểu diễn validator sau khi parse.
    @model_validator(mode="after")
    def check_outcome(self):
        """Chỉ nhận một kết quả: data khi thành công, error khi thất bại."""
        if self.ok != (self.data is not None) or self.ok == (self.error is not None):
            raise ValueError("Phản hồi cần đúng một data hoặc error")
        return self


# Phản hồi chung cho hai tool file, kèm call_id để đối chiếu log; data tùy theo từng tool.
class ToolResponse(_ToolEnvelope):
    data: dict[str, Any] | None = None


class LiveToolResponse(_ToolEnvelope, Generic[T]):
    """Envelope live có kiểu cho từng tool, giữ nguyên schema và call_id hiện hành."""
    data: T | None = None
