"""Chứng minh kế hoạch theo grammar và ngữ cảnh; không tự sửa điều kiện sai.

Từ vựng, metric KPI, điều kiện nghiệp vụ cố định và khái niệm ngoài phạm vi đọc từ hợp đồng ngữ
nghĩa của nguồn (`SourceContext.semantics`); phần kiểm hai chiều (không thêm, không bỏ điều kiện) là chung.
"""
from datetime import date
import re

from insightagent.domain.errors import AppError
from insightagent.domain.models import SourceContext
from insightagent.domain.semantics import contract_from
from insightagent.agent.planning.plan import QueryPlan
from insightagent.agent.planning.compiler import required_tables
from insightagent.agent.planning.grammar import (
    CURRENCY_CODES, GROUP_MARKER, _field_matches, _field_roles, _guard_single_request,
    _literal_bound, _outermost_columns, _requested_metric, _requires_literal,
    _guard_boolean_request, _literal_required_after, _raw_span, _without_quoted_literals, plain, requested_currencies, requested_period,
    ALL_CURRENCY_TERMS, DISTINCT_TERMS, LIMIT_REQUEST, NULL_REQUEST, carries_line_scope, expected_base, expected_count_distinct,
    expected_metric, requested_groups, requested_predicates, requests_sort,
    requested_projection, unbound_literals, unbound_numbers, unsupported_request, without_line_scope, without_metric_phrase,
)


def qualify_columns(plan: QueryPlan, context: SourceContext) -> QueryPlan:
    """Chỉ mở rộng tên viết tắt nếu metadata xác định duy nhất; không sửa nghĩa.

    `category` có thể là `retail.products.category`, còn `id` trên nhiều bảng
    phải bị từ chối. Không bỏ filter/projection sai để làm kế hoạch chạy qua.
    """
    available = {table.name + "." + column.name for table in context.tables for column in table.columns}
    def resolve(value: str) -> str:
        if value in available:
            return value
        candidates = [column for column in available if column.endswith("." + value)]
        if len(candidates) != 1:
            raise AppError("PLAN_REJECTED", "Cột viết tắt thiếu hoặc mơ hồ trong schema được chọn")
        return candidates[0]
    return plan.model_copy(update={
        "columns": [resolve(column) for column in plan.columns],
        "group_by": [resolve(column) for column in plan.group_by],
        "count_distinct": resolve(plan.count_distinct) if plan.count_distinct else None,
        "filters": [item.model_copy(update={"column": resolve(item.column)}) for item in plan.filters],
        "order_by": [item.model_copy(update={"column": resolve(item.column)}) if item.column != "value" else item for item in plan.order_by],
    })

def _inherited_ordering(old: dict, plan: QueryPlan) -> tuple[list[dict], int]:
    """Thứ tự và limit kế thừa khi câu mới không yêu cầu sắp xếp.

    `value` chỉ tồn tại khi có aggregate; kế hoạch tổng hợp chỉ xếp theo dimension
    hoặc `value`. Thứ tự cũ không còn hợp lệ với hình dạng kế hoạch mới thì bỏ cả
    chuỗi (vế phá hòa phụ thuộc vế chính) và bỏ luôn limit cũ, vì top-N không có
    thứ tự là tập dòng tùy ý.
    """
    order = old.get("order_by", [])
    aggregate = plan.metric != "inspect"
    def valid(column: str) -> bool:
        return (column == "value" or column in plan.group_by) if aggregate else column != "value"
    if all(valid(item["column"]) for item in order):
        return order, old.get("limit", 100)
    return [], 100


def ground_plan(plan: QueryPlan, question: str, previous: dict, context: SourceContext,
                *, today: date | None = None) -> QueryPlan:
    """Chứng minh kế hoạch khớp grammar hữu hạn và context; thiếu căn cứ thì hỏi lại.

    Kiểm hai chiều: model không tự thêm điều kiện và không được bỏ yêu cầu đã
    nhận diện. Giá trị không thuộc grammar chưa được coi là đã xác nhận chỉ vì
    model trả JSON hợp lệ. Mỗi trường kế thừa giữ nguyên trừ thay đổi tường minh.
    """
    def clarify(message: str) -> None:
        raise AppError("PLAN_NEEDS_INPUT", message)

    contract = contract_from(context.semantics)
    text = plain(question)
    if unsupported_request(text, contract):
        return plan.model_copy(update={"status": "unsupported", "clarification": contract.unsupported.message})
    if plan.status != "ready":
        return plan
    _guard_boolean_request(question)
    _guard_single_request(text, contract)
    if previous and not previous.get("query_plan"):
        clarify("Context hội thoại cũ chưa giữ đủ grouping/phép chiếu; hãy bắt đầu hội thoại mới và nêu lại yêu cầu đầy đủ.")
    metric_words = [word for spec in contract.metrics.values() for word in spec.words]
    if plan.metric is None or ("tot nhat" in text and not any(word in text for word in metric_words)):
        clarify("Bạn muốn dùng chỉ số nào để đánh giá?")
    old = previous.get("query_plan", {})
    explicit = _requested_metric(text, contract)
    metric = expected_metric(question, previous, contract)
    if contract.locked_metric(metric):
        clarify(contract.locked_metric_message(metric))
    if not metric or plan.metric != metric or metric not in contract.metric_names():
        clarify("Kế hoạch chưa khớp chỉ số hoặc kiểu dữ liệu bạn yêu cầu; hãy xác nhận chỉ số/kiểu đọc.")
    spec = contract.metrics.get(plan.metric)
    # Cùng helper với schema: bảng cố định của KPI, đối tượng trong câu, hoặc bảng lượt trước.
    base = expected_base(question, previous, contract)
    if not base or plan.table.rsplit(".", 1)[-1] != base:
        clarify(contract.clarifications.base_mismatch)
    roles = _field_roles(context, plan.table, contract)
    # Tạm thời hỏi lại nếu cùng cột có nhiều predicate: set(required_columns) không
    # chứng minh đủ từng vế, nên không cho model âm thầm giữ một điều kiện của range/AND.
    labels = without_metric_phrase(_without_quoted_literals(text), contract)
    # Metric có nhãn trùng tên cột (hợp đồng khai trong `metric_mentions`, vd. quantity).
    metric_column = "." + spec.table + "." + spec.column if spec and plan.metric in contract.metric_mentions else None
    for column, terms in roles.items():
        predicates = 0
        for label in _field_matches(labels, terms):
            tail = text[label.end():]
            if metric_column and column.endswith(metric_column) and re.match(r"\s+voi\b", tail):
                continue  # "Tổng quantity với quantity > ...": lần đầu là tên metric.
            predicates += _literal_required_after(tail, contract)
        if predicates > 1:
            clarify("Nhiều điều kiện trên cùng một cột cần được xác nhận riêng; không tự bỏ bớt một vế.")
    if spec and contract.eligibility:
        # Compiler luôn thêm điều kiện hợp lệ của hợp đồng (vd. `orders.eligible = TRUE`) cho KPI;
        # filter eligible=true do model ghi lại từ "đơn hợp lệ" trùng đúng điều kiện đó nên bỏ đi
        # không đổi nghĩa truy vấn. Làm trước khi chuẩn hóa tên cột vì model có thể gắn nhầm bảng
        # (vd. `order_lines.eligible`). Giá trị khác (vd. false) vẫn giữ để bị từ chối bên dưới.
        eligible_name = contract.eligibility.column.rsplit(".", 1)[-1]
        plan = plan.model_copy(update={"filters": [item for item in plan.filters if not (
            item.column.rsplit(".", 1)[-1] == eligible_name and item.op == "eq" and str(item.value).lower() in {"true", "1"})]})
    # qualify_columns chỉ trả cột có trong schema được chọn, hoặc raise PLAN_REJECTED.
    plan = qualify_columns(plan, context)

    # Tiền tệ/kỳ chỉ kế thừa khi kế hoạch còn dựa trên bảng ghi nhận; table/metric đã được kiểm ở trên.
    carried = previous if carries_line_scope(plan.metric, plan.table, contract) else without_line_scope(previous)
    currencies = requested_currencies(question)
    if currencies and not contract.currency_column:
        clarify("Nguồn này không có cột tiền tệ; không lọc hay quy đổi theo mã tiền tệ.")
    # Không dùng "bang" làm nhãn: sau plain() cả "bảng" (table) lẫn "bằng" đều thành "bang",
    # nên "bảng sản phẩm" từng bị đọc thành mã tiền "SAN" và hỏi lại vô lý.
    currency_hint = re.search(r"\b(?:tien te|currency|doi sang|chuyen sang)\s+([a-z]{3})\b", text)
    if currency_hint and currency_hint[1].upper() not in CURRENCY_CODES:
        clarify("Mã tiền tệ chưa thuộc grammar ISO được hỗ trợ; hãy xác nhận mã tiền tệ.")
    # "Tất cả tiền tệ" bỏ lọc kế thừa; doanh thu không có tiền tệ vẫn bị hỏi lại bên dưới.
    inherited_currency = None if any(term in text for term in ALL_CURRENCY_TERMS) else carried.get("currency")
    expected_currency = currencies[0] if len(set(currencies)) == 1 else inherited_currency
    if len(set(currencies)) > 1:
        clarify("Mỗi truy vấn chỉ dùng một tiền tệ; bạn muốn chọn loại nào?")
    if plan.currency != expected_currency or (spec and spec.money and contract.currency_column and not expected_currency):
        clarify("Bạn muốn dùng tiền tệ nào? Kế hoạch chưa có tiền tệ được xác nhận.")
    expected_period = requested_period(question, carried, today or date.today())
    if any(expected_period) and not contract.time_column:
        clarify("Nguồn này không có cột thời gian; không lọc được theo kỳ.")
    if (plan.period_start, plan.period_end) != expected_period:
        clarify("Kế hoạch chưa khớp kỳ thời gian bạn yêu cầu; hãy xác nhận tháng/năm hoặc khoảng ngày.")

    # Cùng helper với schema: cột được nêu khi hỏi "khác nhau", khóa cố định của metric đếm phân biệt,
    # hoặc phép đếm phân biệt kế thừa từ lượt trước.
    distinct_requested = any(word in text for word in DISTINCT_TERMS)
    allowed_distinct = expected_count_distinct(question, previous, plan.table, context, plan.metric)
    if distinct_requested and plan.metric == "row_count":
        if not plan.count_distinct or plan.count_distinct not in (allowed_distinct or []):
            clarify("Đếm phân biệt cần đúng vai trò cột được yêu cầu, không thay bằng đếm dòng hoặc cột khác.")
    elif distinct_requested and spec and spec.aggregate == "count_distinct":
        if plan.count_distinct:
            clarify("Đếm đơn luôn DISTINCT khóa đơn theo contract, không thay khóa đếm.")
    elif plan.count_distinct != (old.get("count_distinct") if not explicit else None):
        clarify("Bạn muốn đếm số dòng hay giữ phép đếm giá trị phân biệt của câu trước?")

    # Grouping được nhận diện cả khi bảng cần thiết bị model bỏ khỏi subset.
    group_marker = GROUP_MARKER.search(text)
    clear_groups = any(term in text for term in ("khong chia nhom", "khong phan nhom", "bo nhom", "mot tong", "tong chung"))
    if group_marker and plan.metric != "inspect":
        # Cùng helper với schema: chiều dimension nêu sau "theo/từng/mỗi".
        required_groups = requested_groups(question, plan.table, context)
        if not required_groups or set(plan.group_by) != required_groups:
            clarify("Nhóm tổng hợp chưa khớp chiều phân tích được yêu cầu hoặc thiếu schema cần thiết.")
    elif plan.metric != "inspect" and clear_groups:
        if plan.group_by:
            clarify("Bạn đã yêu cầu một tổng chung, không chia nhóm.")
    elif old and (plan.metric == old.get("metric") or (
            plan.metric != "inspect" and old.get("metric") in {*contract.metrics, "row_count"})):
        # Đổi metric tổng hợp không tự đổi chiều phân tích đã được xác nhận.
        if plan.group_by != old.get("group_by", []):
            clarify("Follow-up cần giữ chiều tổng hợp của câu trước trừ khi bạn yêu cầu đổi/bỏ nhóm.")
    elif plan.group_by:
        clarify("Nhóm tổng hợp chưa được yêu cầu.")

    if plan.metric == "inspect":
        # Cùng helper với schema: cột mã/tên/số lượng được yêu cầu trong phần chiếu của câu.
        required_projection = requested_projection(question, plan.table, context)
        if len(plan.columns) != len(set(plan.columns)):
            clarify("Các cột mã/tên/số lượng cần đúng vai trò được yêu cầu, không bỏ hoặc tự thêm cột.")
        if required_projection:
            if set(plan.columns) != required_projection:
                clarify("Các cột mã/tên/số lượng cần đúng vai trò được yêu cầu, không bỏ hoặc tự thêm cột.")
        elif old and old.get("metric") == "inspect":
            if plan.columns != old.get("columns", []):
                clarify("Follow-up cần giữ phép chiếu của câu trước trừ khi bạn yêu cầu đổi cột.")
        else:
            clarify("Chưa xác định được các cột cần xem; hãy nêu tên/mã hoặc cột cần trả.")

    clear_filters = any(term in text for term in ("bo loc", "bo dieu kien loc", "khong loc"))
    old_filters = [] if clear_filters else old.get("filters", [])
    current = [item.model_dump() for item in plan.filters]
    required_columns = {column for column, terms in roles.items()
                        if _requires_literal(without_metric_phrase(text, contract), terms, contract)}
    null_columns = {column for column, terms in roles.items() if _field_matches(text, terms)}
    null_request = bool(NULL_REQUEST.search(text))
    null_not = bool(re.search(r"\b(?:khong(?: bi)? thieu|not null|khong null)\b", text))
    null_expected = "not_null" if null_not else "is_null"
    if null_request:
        # Thiếu dữ liệu phải gắn với cột rõ ràng; không mặc nhiên hiểu là thiếu tên.
        if not null_columns:
            clarify("Bạn muốn lọc thiếu dữ liệu ở cột nào?")
        required_columns |= null_columns
    # Cụm nghiệp vụ của hợp đồng tương đương filter cố định (vd. "số lượng âm" → quantity < 0,
    # "đơn bị hủy" → status = cancelled): cột đó bắt buộc có đúng filter ấy.
    fixed = {}
    for predicate in requested_predicates(text, contract):
        column = next((column for column in roles if column.endswith("." + predicate.column)), "")
        if column in fixed and (fixed[column].op, fixed[column].value) != (predicate.op, predicate.value):
            # "thanh toán boleto và voucher", "đơn đã giao và đã hủy": plan chỉ có AND, giữ một vế là bỏ
            # âm thầm vế kia (trước đây chỉ đếm boleto/đơn đã giao).
            clarify("Câu hỏi nêu nhiều giá trị trên cùng một cột; mỗi lượt chỉ lọc một giá trị, hãy tách thành từng câu.")
        fixed.setdefault(column, predicate)
        required_columns.add(column)

    # Bare follow-up chỉ thay giá trị khi một cột lọc/nhóm duy nhất đã được xác nhận.
    bare_change = None
    bare = re.fullmatch(r"(?:con|chi(?: lay| tinh)?)\s+([\w-]+)[?.!\s]*", text)
    if bare and bare[1] not in {"thang", "nam", "nay", "truoc"} and plain(expected_currency or "") != bare[1]:
        candidates = {item["column"] for item in old_filters} | set(old.get("group_by", []))
        if len(candidates) != 1:
            clarify(contract.clarifications.bare_followup)
        bare_change = (next(iter(candidates)), _raw_span(question, bare.start(1), bare.end(1)))
        required_columns.add(bare_change[0])

    for item in plan.filters:
        if item.column not in roles:
            clarify("Cột lọc chưa có grammar được hỗ trợ; hãy xác nhận định nghĩa trước.")
        prior = item.model_dump() in old_filters
        changed_here = item.column in required_columns
        if bare_change and item.column == bare_change[0]:
            grounded = item.op == "eq" and item.value == bare_change[1]
        elif null_request and item.column in null_columns:
            grounded = item.op == null_expected and item.value is None
        elif item.column in fixed:
            grounded = item.op == fixed[item.column].op and item.value == fixed[item.column].value
        elif prior and not changed_here:
            grounded = True
        else:
            grounded = _literal_bound(item, question, roles[item.column])
        if not grounded:
            clarify("Điều kiện lọc chưa khớp cột/operator/giá trị được yêu cầu hoặc xác nhận.")
    if not required_columns <= {item.column for item in plan.filters}:
        clarify("Kế hoạch đã bỏ điều kiện lọc được yêu cầu hoặc thiếu bảng chứa điều kiện đó.")
    for item in old_filters:
        if item["column"] not in required_columns and item not in current:
            clarify("Follow-up cần giữ nguyên điều kiện lọc của câu trước; 'tất cả kỳ' chỉ đổi thời gian.")
    if clear_filters and any(item.model_dump() in old.get("filters", []) and item.column not in required_columns for item in plan.filters):
        clarify("Bạn đã yêu cầu bỏ lọc; kế hoạch vẫn giữ điều kiện cũ.")

    # Cùng helper với compiler: kế hoạch cần bảng ngoài context, hoặc đếm dòng cần JOIN, thì hỏi lại thay
    # vì để compiler/policy từ chối làm run thất bại (vd. "số dòng hàng tháng 1/2018" cần kỳ trên orders).
    needed = required_tables(plan, context)
    if not needed <= {table.name for table in context.tables}:
        clarify("Kế hoạch cần bảng chưa được chọn cho điều kiện/chiều nhóm/kỳ; hãy nêu rõ đối tượng cần hỏi.")
    if plan.metric == "row_count" and needed != {plan.table}:
        clarify("Đếm dòng chỉ chạy trên một bảng (không JOIN, để không đổi grain) nhưng điều kiện, chiều nhóm "
                "hoặc kỳ nằm ở bảng khác; hãy hỏi trên bảng chứa điều kiện đó hoặc tách câu hỏi.")

    # Limit/sort kế thừa nếu còn hợp lệ; số tháng/năm không được coi là số dòng yêu cầu.
    # "tối đa N" không thuộc grammar limit: grammar lọc dùng nó cho toán tử <=, và nếu
    # coi là LIMIT thì "số lượng tối đa 2" sẽ cắt còn 2 dòng mà không báo truncated.
    inherited_order, inherited_limit = _inherited_ordering(old, plan)
    limit_match = LIMIT_REQUEST.search(text)
    extreme = any(term in text for term in ("cao nhat", "lon nhat", "nhieu nhat", "muon nhat", "thap nhat", "nho nhat", "som nhat", "dau tien"))
    requested_limit = int(limit_match[1]) if limit_match else (1 if extreme else inherited_limit)
    if plan.limit != requested_limit:
        clarify("Giới hạn số dòng phải đúng yêu cầu hoặc được giữ nguyên từ câu trước.")
    if not requests_sort(text):
        if [order.model_dump() for order in plan.order_by] != inherited_order:
            clarify("Thứ tự sắp xếp phải giữ nguyên; câu hiện tại chưa yêu cầu đổi thứ tự.")
    else:
        if not plan.order_by:
            clarify("Yêu cầu xếp hạng cần thứ tự sắp xếp tường minh.")
        direction = "desc" if any(term in text for term in ("cao nhat", "lon nhat", "giam dan", "nhieu nhat", "muon nhat")) else (
            "asc" if any(term in text for term in ("thap nhat", "nho nhat", "tang dan", "som nhat", "dau tien")) else None)
        # "Sớm/muộn nhất" xếp theo cột thời gian của hợp đồng (vd. order_lines.recorded_at).
        time_column = next((column for column in roles if contract.time_column and column.endswith("." + contract.time_column)), "")
        expected_sort = time_column if any(term in text for term in ("som nhat", "muon nhat")) else (
            "value" if plan.metric != "inspect" else None)
        if direction and plan.order_by[0].direction != direction:
            clarify("Chiều sắp xếp chưa khớp yêu cầu.")
        if expected_sort and plan.order_by[0].column != expected_sort:
            clarify("Cột xếp hạng chưa khớp vai trò thời gian/chỉ số được yêu cầu.")
        # Nhãn tên/mã chung chỉ thuộc grain đọc; không mượn "tên sản phẩm" để sort tên khách.
        sort_text = plain(_without_quoted_literals(question))
        if not expected_sort and not _field_matches(sort_text, roles.get(plan.order_by[0].column, (plan.order_by[0].column,))):
            clarify("Cột sắp xếp chưa được yêu cầu.")
        tie_marker = re.search(r"\b(?:khi trung|neu trung|khi bang nhau|neu bang nhau|pha hoa)\b", text)
        if tie_marker:
            tie_text = text[tie_marker.end():]
            required_ties = {column for column, terms in roles.items() if _field_matches(tie_text, terms)}
            if not required_ties or not required_ties <= {order.column for order in plan.order_by[1:]}:
                clarify("Kế hoạch thiếu điều kiện phá hòa được yêu cầu; hãy xác nhận cột và thứ tự.")
        for order in plan.order_by[1:]:
            # Điều kiện phá hòa có vai trò/chiều riêng, không mượn chiều của metric chính.
            matches = _field_matches(text, roles.get(order.column, (order.column,)))
            tail = text[matches[-1].end():] if matches else ""
            tie_direction = "desc" if re.search(r"\b(?:lon nhat|cao nhat|giam dan)\b", tail) else (
                "asc" if re.search(r"\b(?:nho nhat|thap nhat|tang dan)\b", tail) else None)
            if tie_direction is None or order.direction != tie_direction:
                clarify("Điều kiện phá hòa cần đúng cột và chiều sắp xếp được yêu cầu.")
    # Lưới an toàn cuối: giá trị riêng trong câu (vd. "Books", "P03") mà kế hoạch không dùng làm
    # filter nghĩa là có điều kiện bị bỏ hoặc chưa hiểu; hỏi lại thay vì trả số của tập rộng hơn.
    # Số thừa (vd. "5 sao", "điểm từ 4") cũng là điều kiện bị bỏ, kể cả khi grammar không nhận ra cột nào.
    values = [item.value for item in plan.filters if item.value]
    missing = unbound_literals(question, values, context) + unbound_numbers(
        question, values, plan.limit, (plan.period_start, plan.period_end))
    if missing:
        # Gợi ý cột có nhãn trong câu (vd. "tiểu bang người bán SP" → seller_state); không có đúng một cột
        # như vậy thì dùng ví dụ trung tính của hợp đồng, tránh gợi ý cột sai ("product_category_name = Paulo").
        named = _outermost_columns(labels, roles)
        column = named[0].rsplit(".", 1)[-1] if len(named) == 1 else contract.clarifications.example_filter_column
        clarify("Câu hỏi có giá trị chưa được dùng làm điều kiện (" + ", ".join(missing[:3]) + "); "
                "hãy nêu rõ cột cần lọc, vd. " + column + " = " + missing[0] + ".")
    return plan
