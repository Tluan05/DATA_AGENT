"""Hợp đồng ngữ nghĩa của một nguồn dữ liệu (semantic layer); thuần dữ liệu, không đọc file.

Hợp đồng mô tả cách hiểu nghiệp vụ của nguồn: thực thể và nhãn tiếng Việt, vai trò cột, metric
KPI, điều kiện bắt buộc, cột tiền tệ/thời gian, quy tắc nhận diện câu hỏi và ghi chú prompt. Grammar,
grounding, compiler, SQL policy, prompt và renderer đọc hợp đồng thay vì gắn cứng schema; thêm nguồn
mới chỉ cần viết hợp đồng. Hợp đồng đi tới Agent qua `SourceContext.semantics`.

Mọi `pattern` là regex áp lên câu hỏi đã `plain()` (chữ thường, bỏ dấu). Nhãn (`labels`) cũng viết ở
dạng đã bỏ dấu.
"""
from typing import Any, Literal

from pydantic import Field

from insightagent.domain.base import StrictModel

# Metric chung có ở mọi nguồn: đọc chi tiết và đếm dòng trên một bảng.
GENERIC_METRICS = ("inspect", "row_count")


class EntitySpec(StrictModel):
    """Một bảng nghiệp vụ; `id_column`/`name_column` nhận nhãn chung "mã"/"tên" khi là bảng gốc."""
    labels: list[str]
    id_column: str | None = None
    name_column: str | None = None


class FieldSpec(StrictModel):
    """Một cột có nhãn; khóa là `bảng.cột` (không kèm schema)."""
    labels: list[str]
    dimension: bool = False         # được dùng làm chiều GROUP BY
    projection: bool = False        # được yêu cầu trả về trong câu liệt kê (mã/tên/số lượng)
    context_filter: bool = False    # baseline giữ filter literal của cột này cho follow-up


class MetricSpec(StrictModel):
    """Metric KPI: phép tổng hợp cố định trên bảng gốc, kèm điều kiện hợp lệ của hợp đồng."""
    aggregate: Literal["sum", "count_distinct"]
    table: str                      # bảng gốc (grain) của metric
    column: str                     # cột được SUM hoặc đếm DISTINCT, thuộc bảng gốc
    money: bool = False             # là tiền: nguồn nhiều tiền tệ thì bắt buộc đúng một tiền tệ
    title: str                      # tiêu đề câu trả lời
    words: list[str]                # cụm gọi tên metric (dùng cho "tốt nhất", nhiều metric/lượt)


class EligibilitySpec(StrictModel):
    """Điều kiện hợp lệ compiler luôn thêm cho KPI (cột boolean = TRUE)."""
    column: str                     # `bảng.cột`
    pattern: str                    # cụm nhắc tới phạm vi hợp lệ ("đơn hợp lệ")


class MetricRule(StrictModel):
    """Một quy tắc nhận diện metric từ câu hỏi; quy tắc đầu tiên khớp được chọn."""
    metric: str
    pattern: str


class PredicateSpec(StrictModel):
    """Cụm nghiệp vụ tương đương một filter cố định (vd. "số lượng âm" → quantity < 0)."""
    pattern: str
    column: str
    op: Literal["eq", "ne", "lt", "lte", "gt", "gte", "is_null", "not_null"]
    value: str | None = None


class UnsupportedSpec(StrictModel):
    """Khái niệm nguồn không có dữ liệu (lợi nhuận, dự báo...): trả `unsupported` kèm lời giải thích."""
    phrases: list[str] = Field(default_factory=list)
    message: str = "Nguồn không có dữ liệu cho khái niệm này."


class PromptNotes(StrictModel):
    """Ghi chú riêng của nguồn chèn vào khung prompt chung."""
    select_tables: str = ""
    query_plan: str = ""
    baseline_sql: str = ""


class SemanticContract(StrictModel):
    """Hợp đồng ngữ nghĩa đầy đủ; phần mô tả cho người đọc và phần máy dùng nằm chung một chỗ."""
    version: str
    status: Literal["UNMAPPED", "SYNTHETIC_ONLY", "MAPPED"]
    business_approved: bool = False
    # Mô tả cho người đọc (hiển thị/kiểm toán), không dùng để sinh SQL.
    timezone: str = "UTC"
    coverage: str = ""
    grain: dict[str, str] = Field(default_factory=dict)
    metric_definitions: dict[str, str] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    # Phần máy dùng.
    entities: dict[str, EntitySpec] = Field(default_factory=dict)
    fields: dict[str, FieldSpec] = Field(default_factory=dict)
    metrics: dict[str, MetricSpec] = Field(default_factory=dict)
    eligibility: EligibilitySpec | None = None
    currency_column: str | None = None
    time_column: str | None = None
    metric_rules: list[MetricRule] = Field(default_factory=list)
    late_metric_rules: list[MetricRule] = Field(default_factory=list)
    single_request_signals: dict[str, str] = Field(default_factory=dict)
    metric_mentions: dict[str, str] = Field(default_factory=dict)
    count_target_pattern: str | None = None
    metric_phrase_mask: str | None = None
    count_phrase_mask: str | None = None
    predicates: list[PredicateSpec] = Field(default_factory=list)
    unsupported: UnsupportedSpec = Field(default_factory=UnsupportedSpec)
    stopwords: list[str] = Field(default_factory=list)
    prompts: PromptNotes = Field(default_factory=PromptNotes)
    answer_note: str = "Thời điểm truy vấn không chứng minh độ mới upstream."

    @property
    def mapped(self) -> bool:
        return self.status != "UNMAPPED"

    @property
    def kpi_enabled(self) -> bool:
        """KPI chỉ dùng khi đã phê duyệt nghiệp vụ, hoặc nguồn giả lập dùng để kiểm chứng."""
        return bool(self.metrics) and (self.business_approved or self.status == "SYNTHETIC_ONLY")

    def metric_names(self) -> list[str]:
        """Metric model được phép chọn: metric chung, cộng KPI nếu đã được bật."""
        return list(GENERIC_METRICS) + (list(self.metrics) if self.kpi_enabled else [])

    def scope_table(self) -> str | None:
        """Bảng mang tiền tệ/thời gian; kế hoạch trên bảng này kế thừa tiền tệ/kỳ của lượt trước."""
        column = self.time_column or self.currency_column
        return column.split(".", 1)[0] if column else None


UNMAPPED = SemanticContract(version="unmapped", status="UNMAPPED")


def contract_from(semantics: dict[str, Any] | None) -> SemanticContract:
    """Đọc hợp đồng từ `SourceContext.semantics`; thiếu hoặc chưa ánh xạ thì là `UNMAPPED`."""
    if not semantics or semantics.get("status", "UNMAPPED") == "UNMAPPED" or "version" not in semantics:
        return UNMAPPED
    return SemanticContract.model_validate(semantics)
