"""Kiểm liên kết evidence và render bằng chính giá trị đã lưu, không gọi LLM."""
from insightagent.domain.errors import LiveError
from insightagent.domain.semantics import SemanticContract

# Tiêu đề của metric chung; metric KPI lấy tiêu đề từ hợp đồng ngữ nghĩa của nguồn.
GENERIC_TITLES = {"inspect": "Kết quả truy vấn", "row_count": "Số dòng dữ liệu"}


def validate_evidence_binding(result: dict, source_id: str, run_id: str, context: dict, decision: dict) -> None:
    """Giữ nguyên binding SQL/run/schema/semantic trước khi công bố câu trả lời."""
    if result["source_id"] != source_id or result["schema_revision"] != context["schema_revision"] or not result.get("result_id") or result.get("run_id") != run_id or result.get("sql") != decision["sql"] or result.get("semantic_version") != context["semantic_version"]:
        raise LiveError("INVALID_EVIDENCE", "Kết quả sai nguồn/revision")


def render_result_answer(result: dict, metric: str, intent: dict, contract: SemanticContract) -> str:
    """Số, NULL và cảnh báo lấy nguyên từ evidence; không tự suy độ mới upstream.

    Tiêu đề metric KPI và ghi chú cuối câu trả lời (vd. "Dữ liệu giả lập") lấy từ hợp đồng của nguồn.
    """
    spec = contract.metrics.get(metric)
    title = spec.title if spec else GENERIC_TITLES[metric]
    if metric == "row_count" and intent.get("count_distinct"):
        title = "Số giá trị phân biệt"
    if spec and spec.money and intent.get("currency"):
        title += " (" + intent["currency"] + ")"
    elif intent.get("currency"):
        # Tiền tệ kế thừa vẫn lọc dòng ghi nhận; nêu rõ để kết quả không bị hiểu là toàn bộ.
        title += " (chỉ dòng tiền tệ " + intent["currency"] + ")"
    if not result["rows"]:
        answer = "Không có dòng kết quả phù hợp; chưa đủ dữ liệu để kết luận."
    elif len(result["rows"]) == 1:
        answer = title + ": " + "; ".join(f"{key} = {value if value is not None else 'NULL (thiếu dữ liệu)'}" for key, value in result["rows"][0].items())
    else:
        answer = title + ": xem bảng kết quả có bằng chứng bên dưới."
    if result["truncated"]:
        answer += " Kết quả bị cắt; không coi bảng này là toàn bộ dữ liệu."
    answer += " " + contract.answer_note
    return answer


def render_decision_answer(decision: dict, status: str) -> dict:
    """Clarification kết thúc lượt hiện tại; không tự gửi lại hoặc gọi thêm query."""
    message = decision.get("clarification") or "Cần làm rõ chỉ số, thời gian hoặc dữ liệu nguồn."
    return {"answer": message, "status": "needs_input" if status == "needs_input" else "succeeded"}
