"""Hợp đồng kế hoạch và quyết định công khai; không mang kết nối hoặc SQL tùy ý."""
from typing import Annotated, Literal

from pydantic import Field

from insightagent.domain.limits import MAX_QUERY_TABLES, MAX_SQL_CHARS
from insightagent.domain.models import StrictModel

# Tên metric do hợp đồng ngữ nghĩa của nguồn quyết định (metric chung + KPI đã bật), nên kiểu ở đây
# chỉ giới hạn hình dạng; `prepare_request` gắn enum đúng danh sách của nguồn vào structured output,
# còn grounding và SQL policy kiểm lại metric theo hợp đồng.
MetricName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$", max_length=64)]
# Trần số cột chiếu/chiều nhóm của một kế hoạch. Workflow hỏi lại trước khi gọi model khi câu hỏi nêu
# nhiều hơn, vì schema ghim đúng số phần tử sẽ vượt trần này và output bị Pydantic từ chối.
MAX_COLUMNS = 8
MAX_GROUP_BY = 3


# Model chỉ đề xuất tên bảng; service vẫn kiểm lại phạm vi nguồn trước khi đọc schema.
class TableSelection(StrictModel):
    tables: list[str] = Field(min_length=1, max_length=MAX_QUERY_TABLES)


# Quyết định công khai để graph chọn thực thi, hỏi lại hoặc báo ngoài phạm vi.
class QueryDecision(StrictModel):
    status: Literal["ready", "needs_input", "unsupported"]
    metric: MetricName = "inspect"
    sql: str = Field(default="", max_length=MAX_SQL_CHARS)
    clarification: str = Field(default="", max_length=500)


# Operator hữu hạn; giá trị vẫn phải được grounding vào đúng cột trong câu hỏi/context.
class PlanFilter(StrictModel):
    column: str
    op: Literal["eq", "ne", "lt", "lte", "gt", "gte", "is_null", "not_null"]
    value: str | None = None

# Cột và chiều sắp xếp được kiểm riêng, kể cả điều kiện phá hòa.
class PlanOrder(StrictModel):
    column: str
    direction: Literal["asc", "desc"]

class QueryPlanDraft(StrictModel):
    """Model chỉ trích trường; không được tự quyết định hỏi lại hoặc thực thi."""
    metric: MetricName | None
    table: str = ""
    columns: list[str] = Field(default_factory=list, max_length=MAX_COLUMNS)
    group_by: list[str] = Field(default_factory=list, max_length=MAX_GROUP_BY)
    count_distinct: str | None = None
    filters: list[PlanFilter] = Field(default_factory=list, max_length=8)
    currency: str | None = None
    period_start: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    period_end: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    order_by: list[PlanOrder] = Field(default_factory=list, max_length=3)
    limit: int = Field(default=100, ge=1, le=100)

class QueryPlan(QueryPlanDraft):
    """Quyết định công khai do backend xác nhận, không nhận source/SQL tùy ý."""
    status: Literal["ready", "needs_input", "unsupported"]
    clarification: str = Field(default="", max_length=500)
