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
    """Một bảng nghiệp vụ; `id_column`/`name_column` nhận nhãn chung "mã"/"tên" khi là bảng gốc.

    `column_labels` là nhãn chỉ áp khi bảng này là bảng gốc của câu hỏi, cho cột mà nhiều bảng cùng
    có (vd. "thành phố" là thành phố của người bán khi hỏi về người bán, của khách khi hỏi về khách).
    """
    labels: list[str]
    id_column: str | None = None
    name_column: str | None = None
    column_labels: dict[str, list[str]] = Field(default_factory=dict)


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


class ClarificationTexts(StrictModel):
    """Câu hỏi lại có ví dụ riêng của nguồn; mặc định trung tính cho nguồn chưa khai báo."""
    # `no_table` và `schema_conflict` không còn được đọc từ khi gỡ adapter Groq: Ollama ràng buộc schema lúc
    # giải mã nên không báo xung đột để chuyển thành câu hỏi lại. olist-v2 đã bỏ hai khóa này; trường vẫn giữ
    # vì olist-v1/retail-demo-v1 (đã ghim SHA) còn khai báo (StrictModel cấm khóa lạ), và bỏ trường khỏi model
    # làm đổi SHA của mọi hợp đồng. Bỏ khi các hợp đồng đó lên phiên bản mới.
    no_table: str = "Câu hỏi chưa gắn được với dữ liệu của nguồn. Hãy hỏi về các bảng của nguồn đang chọn."
    schema_conflict: str = ("Câu hỏi có điều kiện hoặc cách diễn đạt mà hệ thống chưa xác minh được; "
                            "hãy nêu rõ chỉ số, cột cần lọc và giá trị, hoặc tách thành câu đơn giản hơn.")
    base_mismatch: str = "Bảng gốc chưa khớp đối tượng mà bạn yêu cầu."
    bare_followup: str = "Giá trị follow-up chưa chỉ rõ cột cần thay; hãy nêu tên cột cần lọc."
    # Cột ví dụ trong câu hỏi lại của lưới an toàn khi câu hỏi không nêu đúng một cột có nhãn.
    example_filter_column: str = "tên_cột"
    # {title}: tiêu đề metric; {definition}: định nghĩa đề xuất trong `metric_definitions`.
    locked_metric: str = ("Chỉ số \"{title}\" của nguồn này chưa được phê duyệt nghiệp vụ{definition}; hiện chỉ hỗ trợ "
                          "đọc, đếm dòng và nhóm theo chiều. Không tính chỉ số theo định nghĩa chưa duyệt.")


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
    clarifications: ClarificationTexts = Field(default_factory=ClarificationTexts)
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

    def locked_metric(self, metric: str | None) -> bool:
        """Metric KPI có định nghĩa trong hợp đồng nhưng chưa được bật (chưa phê duyệt nghiệp vụ)."""
        return bool(metric) and metric in self.metrics and not self.kpi_enabled

    def locked_metric_message(self, metric: str) -> str:
        """Câu hỏi lại cho KPI chưa phê duyệt, kèm định nghĩa đề xuất nếu hợp đồng có ghi."""
        definition = self.metric_definitions.get(metric)
        return self.clarifications.locked_metric.format(
            title=self.metrics[metric].title, definition=f" (đề xuất: {definition})" if definition else "")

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
