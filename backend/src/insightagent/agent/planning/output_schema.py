"""Chuẩn bị schema động từ câu hỏi/catalog; provider không biết grammar hoặc metric."""
from datetime import datetime, timezone

from insightagent.domain.errors import AppError
from insightagent.domain.semantics import GENERIC_METRICS
from insightagent.agent.ports import ModelOutput, ModelRequest
from insightagent.agent.planning.plan import QueryDecision, QueryPlanDraft, TableSelection
from insightagent.agent.planning.grammar import ALL_CURRENCY_TERMS, plain, requested_currencies, requested_period, without_line_scope


def compact_schema(value):
    """Bỏ nhãn trình bày, giữ nguyên ràng buộc JSON Schema."""
    if isinstance(value, dict):
        return {key: compact_schema(item) for key, item in value.items() if key not in {"title", "default"}}
    if isinstance(value, list):
        return [compact_schema(item) for item in value]
    return value


def prepare_request(output_type: type[ModelOutput], system: str, payload: dict) -> ModelRequest[ModelOutput]:
    """Khóa schema trước adapter; bounds không vào prompt và không thay grounding.

    Chỉ đọc câu hỏi, ngữ cảnh đã xác nhận và catalog được công bố. Giữ nguyên
    schema/thứ tự field của v13; không đưa dữ liệu, credentials hoặc oracle vào đây.

    `_metrics` là danh sách metric hợp đồng của nguồn cho phép (metric chung + KPI đã bật); thiếu thì
    chỉ có metric chung. Enum gắn đúng hình dạng cũ (`enum` + `type`), nên với nguồn demo schema gửi
    model không đổi so với khi metric còn là Literal cố định.
    """
    schema = compact_schema(output_type.model_json_schema())
    metrics = list(payload.get("_metrics") or GENERIC_METRICS)
    if output_type is QueryDecision:
        schema["properties"]["metric"] = {"enum": metrics, "type": "string"}
        schema["required"] = ["status", "metric", "sql", "clarification"]
    # Enum lấy từ catalog của lượt hiện tại, không dùng danh sách model tự đưa vào.
    if output_type is TableSelection:
        schema["properties"]["tables"]["items"]["enum"] = payload["allowed_tables"]
    if output_type is QueryPlanDraft:
        # Chỉ ràng buộc bằng schema/câu hỏi/context, không bằng giá trị/đáp án fixture.
        schema["properties"]["metric"] = {"anyOf": [{"enum": metrics, "type": "string"}, {"type": "null"}]}
        schema["properties"]["table"]["enum"] = list(payload["columns"])
        # Cùng quy tắc với grounding: kế hoạch không dựa trên dòng thì không kế thừa tiền tệ/kỳ.
        previous = payload["previous"] if payload.get("_line_scope", True) else without_line_scope(payload["previous"])
        currencies = set(requested_currencies(payload["question"]))
        prior_currency = previous.get("currency")
        if any(term in plain(payload["question"]) for term in ALL_CURRENCY_TERMS):
            prior_currency = None
        if not currencies and prior_currency:
            currencies.add(prior_currency)
        schema["properties"]["currency"]["enum"] = sorted(currencies) if currencies else [None]
        try:
            dates = requested_period(payload["question"], previous, datetime.now(timezone.utc).date())
        except AppError:
            # Grounding sẽ hỏi lại với đúng lỗi thời gian; không để model đoán biên.
            dates = (None, None)
        for field, value in zip(("period_start", "period_end"), dates):
            schema["properties"][field]["enum"] = [value]
        schema["required"] = list(schema["properties"])
        # Metric/bảng gốc/cột chiếu đã xác định (tường minh hoặc kế thừa) thì chỉ cho đúng giá trị
        # grounding chấp nhận; grounding vẫn kiểm lại bằng cùng helper trong grammar.py.
        if payload.get("_metric"):
            schema["properties"]["metric"]["enum"] = [payload["_metric"]]
        if payload.get("_base") in payload["columns"]:
            schema["properties"]["table"]["enum"] = [payload["_base"]]
        if payload.get("_columns"):
            columns = schema["properties"]["columns"]
            columns["items"]["enum"] = list(payload["_columns"])
            columns["minItems"] = columns["maxItems"] = len(payload["_columns"])
        if payload.get("_groups"):
            groups = schema["properties"]["group_by"]
            groups["items"]["enum"] = list(payload["_groups"])
            groups["minItems"] = groups["maxItems"] = len(payload["_groups"])
        if payload.get("_filter_columns"):
            schema["$defs"]["PlanFilter"]["properties"]["column"]["enum"] = list(payload["_filter_columns"])
        elif payload.get("_filter_columns") is not None:
            # Đã biết bảng gốc mà không cột nào lọc được: mọi filter đều bị grounding từ chối.
            schema["properties"]["filters"]["maxItems"] = 0
        for field, allowed in payload.get("_bounds", {}).items():
            if not allowed:
                if field == "count_distinct":
                    schema["properties"][field]["enum"] = [None]
                else:
                    schema["properties"][field]["maxItems"] = 0
        if payload.get("_count_distinct") is not None:
            schema["properties"]["count_distinct"]["enum"] = list(payload["_count_distinct"])
    # Hints là ràng buộc backend cho schema, không phải nội dung từ nguồn.
    payload = {key: value for key, value in payload.items()
               if key not in {"_bounds", "_line_scope", "_metric", "_base", "_columns", "_metrics", "_groups",
                              "_count_distinct", "_filter_columns"}}
    return ModelRequest(output_type=output_type, system=system, payload=payload, schema=schema)
