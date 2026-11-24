"""Hợp đồng HTTP; chỉ chứa dữ liệu công khai, không tạo service hoặc kết nối DB."""
from uuid import UUID

from pydantic import BaseModel, Field

from insightagent.domain.models import StrictModel


class QueryRequest(BaseModel):
    """Giữ hợp đồng file cũ: đường dẫn và dataset version do route/server chọn."""
    sql: str = Field(min_length=1, max_length=4000)
    row_limit: int = Field(default=100, ge=1, le=500)


class ContextRequest(StrictModel):
    """Client chỉ chọn tập bảng đã đăng ký; không nhận trường ngoài hợp đồng."""
    tables: list[str] = Field(min_length=1, max_length=4)


class LiveQueryRequest(ContextRequest):
    """Ghim SQL vào revision đã khám phá; service vẫn kiểm policy và metric."""
    sql: str = Field(min_length=1, max_length=4000)
    schema_revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    metric: str = "inspect"
    row_limit: int = Field(default=100, ge=1, le=500)


class ConversationRequest(StrictModel):
    """Một hội thoại chỉ nhận định danh nguồn; credentials luôn thuộc server."""
    source_id: UUID


class RunRequest(StrictModel):
    """Clarification là lượt hỏi mới, không phải yêu cầu phát lại query trước."""
    question: str = Field(min_length=1, max_length=1500)
