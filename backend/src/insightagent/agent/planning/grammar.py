"""Grammar tiếng Việt hữu hạn và biên structured output từ yêu cầu đã xác nhận.

Phần ngữ pháp chung (thời gian, phủ định, toán tử, literal) nằm trong module này. Từ vựng bảng/cột,
metric KPI, điều kiện nghiệp vụ và quy tắc nhận diện riêng của từng nguồn đọc từ hợp đồng ngữ nghĩa
(`SemanticContract`), nên thêm nguồn mới không phải sửa module này.
"""
from datetime import date
import re
import unicodedata

from insightagent.domain.errors import AppError
from insightagent.domain.models import SourceContext
from insightagent.domain.semantics import SemanticContract, contract_from
from insightagent.agent.planning.plan import PlanFilter


def plain(value: str) -> str:
    """So khớp tiếng Việt có/không dấu nhưng không thay đổi giá trị đưa vào SQL."""
    return "".join(c for c in unicodedata.normalize("NFD", value.lower().replace("đ", "d"))
                   if unicodedata.category(c) != "Mn")


def _raw_offset(value: str, normalized_offset: int) -> int:
    """Đổi vị trí nhãn đã bỏ dấu về chuỗi gốc; literal không bị đổi case/Unicode."""
    if normalized_offset == 0:
        return 0
    size = 0
    for index, character in enumerate(value):
        size += len(plain(character))
        if size >= normalized_offset:
            end = index + 1
            while end < len(value) and unicodedata.category(value[end]) == "Mn":
                end += 1
            return end
    return len(value)


def _raw_span(value: str, start: int, end: int) -> str:
    """Giữ nguyên chuỗi follow-up, không casefold hoặc chuẩn hóa Unicode của mã/tên."""
    return value[_raw_offset(value, start):_raw_offset(value, end)]


def _without_quoted_literals(value: str) -> str:
    """Không hiểu OR/NOT bên trong một giá trị có nháy thành toán tử của yêu cầu."""
    return re.sub(r"'[^']*'|\"[^\"]*\"", lambda match: " " * len(match[0]), value)


def _guard_boolean_request(question: str) -> None:
    """Plan chỉ có AND; toán tử chưa biểu diễn được phải hỏi lại, không bỏ một vế.

    Chỉ bỏ qua các phủ định đã có grammar riêng (NULL, so sánh và bỏ lọc/nhóm/kỳ).
    Đây là guard hữu hạn, không phải cam kết hiểu mọi cách diễn đạt tiếng Việt.
    """
    unquoted = _without_quoted_literals(question)
    text = plain(unquoted)
    # "hãy" là lời yêu cầu, khác từ lựa chọn "hay"; chỉ nhãn grammar mới bỏ dấu.
    alternatives = unicodedata.normalize("NFC", unquoted).lower()
    alternatives = re.sub(r"^\s*hay\s+(?=(?:chi\s+)?(?:liet ke|dem|tinh|hien thi|cho biet)\b)", "", alternatives)
    if re.search(r"\b(?:hoac|or)\b", text) or re.search(r"\bhay\b", alternatives):
        raise AppError("PLAN_NEEDS_INPUT", "Điều kiện OR/chọn một trong nhiều giá trị chưa thuộc kế hoạch hỗ trợ; hãy tách câu hoặc xác nhận một điều kiện.")
    allowed = (r"\bkhong\s+(?:bi\s+)?thieu\b", r"\b(?:not|khong)\s+null\b",
               r"\bkhong\s+(?:qua|bang)\b", r"\bkhong\s+gioi han ky\b",
               r"\bkhong\s+(?:chia|phan)\s+nhom\b", r"\bkhong\s+loc\b",
               r"\bkhong\s+tinh\s+kpi\b")
    for pattern in allowed:
        text = re.sub(pattern, "", text)
    # "chưa" là phủ định ("đơn chưa giao", "chưa thanh toán"); "chưa có" là yêu cầu lọc thiếu (NULL_REQUEST).
    # Trước đây "chưa" lọt qua guard, không cụm nào nhận ra nên kế hoạch đếm cả bảng.
    if re.search(r"\b(?:khong|not|ngoai tru|loai tru|bo qua|exclude|except)\b|\bchua\b(?!\s+co\b)", text):
        raise AppError("PLAN_NEEDS_INPUT", "Phủ định này chưa có grammar xác nhận; hãy dùng điều kiện cột và toán tử tường minh.")


def _unparsed_time(text: str) -> bool:
    """Không đổi time-intent chưa parse thành all-time hoặc kỳ cũ một cách im lặng."""
    remainder = re.sub(r"\bgiu(?: nguyen)?\s+(?:ky|thang|thoi gian|khoang thoi gian)\b", "", text)
    return bool(re.search(r"\b(?:thang|nam|ngay|gio|phut|giay|ky|month|year|day|hour|period)\b|\b\d{4}-\d{2}-\d{2}\b", remainder))


def _remaining_time(text: str, spans: list[tuple[int, int]]) -> None:
    """Có một kỳ parse được không cho phép bỏ một vế thời gian khác trong cùng câu."""
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + " " * (end - start) + text[end:]
    if _unparsed_time(_without_quoted_literals(text)):
        raise AppError("PLAN_NEEDS_INPUT", "Yêu cầu còn vế thời gian chưa được parse; hãy xác nhận đúng một kỳ.")

def requested_period(question: str, previous: dict, today: date) -> tuple[str | None, str | None]:
    """Kỳ tháng dùng UTC [đầu tháng, đầu tháng sau); không tự đoán năm thiếu."""
    text = plain(question)
    # Nhận diện yêu cầu thời gian trước khi regex tháng có thể khớp một phần quý/ngày.
    # Những kỳ ngoài grammar không được âm thầm biến thành toàn thời gian hoặc một tháng.
    unsupported_time = (r"\b(?:quy|quarter|tuan|week)\b", r"\bnam\s+(?:nay|truoc|sau|gan nhat)\b",
                        r"\b(?:hom nay|hom qua|hom kia|gan nhat|moi nhat)\b",
                        r"\b(?:dau|cuoi|giua|nua)\s+(?:thang|nam)\b", r"\bthang\s+(?:sau|ke tiep)\b",
                        r"\b\d{1,2}[/.-]\d{1,2}[/.-]20\d{2}\b", r"\bngay\s+\d{1,2}\b",
                        r"\b(?:theo|tung|moi)\s+ngay\b",
                        r"\b\d+\s+(?:ngay|days?|gio|hours?|phut|minutes?|giay|seconds?)\b",
                        r"\b\d+\s+(?:thang|nam)\s+(?:qua|truoc|gan nhat)\b")
    if any(re.search(pattern, text) for pattern in unsupported_time):
        raise AppError("PLAN_NEEDS_INPUT", "Kỳ này chưa thuộc grammar hỗ trợ; hãy chọn một tháng/năm hoặc hai biên ngày ISO tường minh.")
    month_tokens = re.findall(r"\bthang\s*([+-]?\d+)\b", text)
    if any(not 1 <= int(token) <= 12 for token in month_tokens) or re.search(r"\bthang\s*[+-]?\d+[.,]\d+", text):
        raise AppError("PLAN_NEEDS_INPUT", "Tháng phải là số nguyên từ 1 đến 12; không tự sửa giá trị tháng.")
    month_year_tokens = re.findall(r"\b(?:0?[1-9]|1[0-2])\s*[/\-]\s*20\d{2}\b", text)
    if len(month_tokens) > 1 or len(month_year_tokens) > 1:
        raise AppError("PLAN_NEEDS_INPUT", "Một lượt chỉ có một kỳ; nhiều tháng cần xác nhận bằng hai biên ngày ISO.")
    all_periods = bool(re.search(r"\btat ca(?: cac)? ky\b", text)) or any(term in text for term in ("moi ky", "toan bo thoi gian", "all time", "khong gioi han ky"))
    if all_periods and (month_tokens or month_year_tokens or re.search(r"\b20\d{2}-\d{2}-\d{2}\b", text)):
        raise AppError("PLAN_NEEDS_INPUT", "Yêu cầu vừa bỏ giới hạn kỳ vừa nêu kỳ cụ thể; bạn muốn giữ điều kiện nào?")
    if all_periods:
        residual = re.sub(r"\btat ca(?: cac)? ky\b|\bmoi ky\b|\btoan bo thoi gian\b|\ball time\b|\bkhong gioi han ky\b", "", text)
        if _unparsed_time(residual):
            raise AppError("PLAN_NEEDS_INPUT", "Yêu cầu toàn thời gian còn chứa kỳ chưa được xác nhận; hãy chọn rõ một phạm vi.")
        return None, None
    match = re.search(r"(?:thang\s*|\b)(1[0-2]|0?[1-9])\s*[/\-]\s*(20\d{2})\b", text)
    if not match:
        match = re.search(r"thang\s*(1[0-2]|0?[1-9])\s+(?:nam\s*)?(20\d{2})\b", text)
    if match:
        month, year = int(match[1]), int(match[2])
        period_spans = [match.span()]
    # Nhánh tháng tương đối dựa trên chính match có ranh giới từ: kiểm chuỗi con ("tháng trướcđó")
    # từng vào nhánh này rồi gọi .span() trên None, làm run lỗi nội bộ thay vì hỏi lại.
    elif relative := re.search(r"\bthang\s+(truoc|nay)\b", text):
        previous_month = relative[1] == "truoc"
        anchor = date.fromisoformat(previous["period_start"]) if previous_month and previous.get("period_start") else today
        month, year = anchor.month, anchor.year
        if previous_month:
            month, year = (12, year-1) if month == 1 else (month-1, year)
        period_spans = [relative.span()]
    else:
        month_only = re.search(r"thang\s*(1[0-2]|0?[1-9])\b", text)
        if month_only:
            if not previous.get("period_start"):
                raise AppError("PLAN_NEEDS_INPUT", "Bạn muốn truy vấn tháng đó của năm nào?")
            month, year = int(month_only[1]), date.fromisoformat(previous["period_start"]).year
            period_spans = [month_only.span()]
        else:
            iso = re.findall(r"\b20\d{2}-\d{2}-\d{2}\b", question)
            if len(iso) == 2:
                try:
                    start, end = map(date.fromisoformat, iso)
                except ValueError:
                    raise AppError("PLAN_NEEDS_INPUT", "Ngày bắt đầu/kết thúc không hợp lệ") from None
                if start >= end:
                    raise AppError("PLAN_NEEDS_INPUT", "Kỳ cần ngày bắt đầu trước ngày kết thúc (không bao gồm ngày kết thúc)")
                spans = [item.span() for item in re.finditer(r"(?:\bngay\s+)?[\"']?20\d{2}-\d{2}-\d{2}[\"']?", text)]
                _remaining_time(text, spans)
                return start.isoformat(), end.isoformat()
            if iso:
                raise AppError("PLAN_NEEDS_INPUT", "Khoảng ngày cần đủ hai biên ISO; hãy xác nhận ngày bắt đầu và ngày kết thúc không bao gồm.")
            if re.search(r"\b20\d{2}\b", text) and not iso:
                raise AppError("PLAN_NEEDS_INPUT", "Chưa chứng minh được dữ liệu đầy đủ cả năm; hãy chọn tháng hoặc khoảng ngày.")
            if _unparsed_time(plain(_without_quoted_literals(question))):
                raise AppError("PLAN_NEEDS_INPUT", "Kỳ thời gian chưa được parse đầy đủ; hãy chọn một tháng/năm hoặc hai biên ngày ISO tường minh.")
            return previous.get("period_start"), previous.get("period_end")
    _remaining_time(text, period_spans)
    return date(year, month, 1).isoformat(), date(year+1 if month == 12 else year, 1 if month == 12 else month+1, 1).isoformat()

# Cụm yêu cầu lọc giá trị thiếu (IS NULL) trên câu đã plain(); grounding và bounds dùng chung.
NULL_REQUEST = re.compile(r"\b(?:thieu|null|chua co)\b")

# Grammar nhận một tập mã ISO phổ biến, không xem acronym như KPI/API là tiền tệ.
CURRENCY_CODES = frozenset("AUD CAD CHF CNY DKK EUR GBP HKD INR JPY KRW NOK NZD PLN SEK SGD THB USD VND ZAR".split())
# Yêu cầu giới hạn số dòng trên câu đã plain() ("top 5", "giới hạn 10", "chỉ lấy 3", "liệt kê 5 khách hàng");
# grounding và lưới an toàn số dùng chung. Tối đa 3 chữ số và không dính "/"/"-" để năm/ngày không thành limit.
LIMIT_REQUEST = re.compile(r"\b(?:top|gioi han|chi(?: lay)?|liet ke|hien thi|lay)\s+(\d{1,3})\b(?![/\-.,]\d)")
# Từ báo hiệu chia nhóm trên câu đã plain(); schema bounds và grounding phải nhận diện giống nhau.
GROUP_MARKER = re.compile(r"\b(?:theo|tung|moi)\b")
# Yêu cầu đếm giá trị phân biệt (câu đã plain()); dùng chung cho schema và grounding.
DISTINCT_TERMS = ("khac nhau", "phan biet", "distinct", "duy nhat")
# Từ chức năng không phải giá trị cần lọc; hợp đồng bổ sung nhãn riêng của nguồn (`stopwords`).
# "các"/"những" là từ chỉ số nhiều ("tên các khách hàng"), không phải giá trị cần lọc.
_GENERIC_STOPWORDS = frozenset({"theo", "moi", "tung", "cua", "trong", "co", "hay", "va", "bao", "khong", "bi", "thieu",
                                "cac", "nhung", "null", "khac", "nhau", "phan", "biet", "duy", "nhat", "tot", "cao", "thap",
                                "lon", "nho", "ban", "nhieu", "it", "som", "muon", "tang", "giam", "thang", "nam", "tat",
                                "toan", "ghi"})


def unsupported_request(text: str, contract: SemanticContract) -> bool:
    """Câu (đã plain()) nhắc khái niệm nguồn không có dữ liệu; chọn bảng và grounding dùng chung.

    Kiểm trước cả câu hỏi KPI chưa duyệt: "doanh thu trung bình" là phép tính ngoài phạm vi, không phải
    câu chờ phê duyệt KPI.
    """
    return any(phrase in text for phrase in contract.unsupported.phrases)


def requests_sort(text: str) -> bool:
    """Câu (đã plain()) yêu cầu sắp xếp/xếp hạng; schema bounds và grounding dùng chung.

    "duy nhất" là đếm phân biệt, không phải "… nhất": che trước khi dò để câu "mã khách hàng duy nhất"
    không bị đòi thứ tự sắp xếp.
    """
    text = re.sub(r"\bduy nhat\b", " ", text)
    return bool(re.search(r"\b(?:xep|sap|tang|giam|nhat|top|dau tien|order by)\b", text))


def requested_currencies(question: str) -> list[str]:
    """Mã tiền tệ trong câu hỏi gốc theo thứ tự xuất hiện (có thể lặp).

    Dùng chung cho enum structured output và grounding để hai bước không lệch nhau.
    """
    return [token.upper() for token in re.findall(r"\b[A-Za-z]{3}\b", question) if token.upper() in CURRENCY_CODES]


# Bỏ lọc tiền tệ kế thừa (câu đã plain()). Tránh cụm "bo loc"/"khong loc" vì các cụm đó
# đã có nghĩa bỏ toàn bộ filter; doanh thu vẫn bắt buộc đúng một tiền tệ.
ALL_CURRENCY_TERMS = ("tat ca tien te", "moi tien te", "tat ca loai tien", "moi loai tien")
# Tiền tệ và kỳ là điều kiện trên bảng ghi nhận của hợp đồng (vd. order_lines.currency/recorded_at).
LINE_SCOPED_KEYS = frozenset({"currency", "period_start", "period_end"})


def carries_line_scope(metric: str | None, table: str, contract: SemanticContract) -> bool:
    """Kế hoạch mới còn dựa trên bảng ghi nhận nên được kế thừa tiền tệ/kỳ của lượt trước.

    Đếm/liệt kê bảng khác (khách hàng, sản phẩm...) không mang theo hai điều kiện này:
    áp vào sẽ buộc JOIN sang bảng ghi nhận, đổi grain hoặc vi phạm luật đếm dòng không JOIN.
    Tiền tệ/kỳ nêu tường minh trong câu hỏi vẫn được áp dụng như cũ.
    """
    scope = contract.scope_table()
    return metric in contract.metrics or bool(scope and table.endswith("." + scope))


def without_line_scope(previous: dict) -> dict:
    """Context lượt trước đã bỏ tiền tệ/kỳ, dùng khi kế hoạch mới không dựa trên bảng ghi nhận."""
    return {key: value for key, value in previous.items() if key not in LINE_SCOPED_KEYS}

def _word_pattern(value: str) -> str:
    """Ranh giới từ tránh coi 'mã' là một phần của tên hoặc giá trị khác."""
    return r"(?<!\w)" + re.escape(plain(value)) + r"(?!\w)"

def _field_roles(context: SourceContext, table: str, contract: SemanticContract) -> dict[str, tuple[str, ...]]:
    """Giữ cả vai trò ngoài subset để thiếu bảng không làm biến mất yêu cầu của người dùng.

    Nhãn chung "mã"/"tên" và `column_labels` của thực thể chỉ gắn vào cột của bảng gốc (theo hợp đồng).
    """
    schema = next((item.name.split(".", 1)[0] for item in context.tables), "retail")
    roles = {schema + "." + key: tuple(spec.labels) for key, spec in contract.fields.items()}
    if table in {item.name for item in context.tables}:
        entity = contract.entities.get(table.rsplit(".", 1)[-1])
        generic = ((entity.id_column, ("ma", "id")), (entity.name_column, ("ten", "name")),
                   *((column, tuple(labels)) for column, labels in entity.column_labels.items())) if entity else ()
        for column, labels in generic:
            key = table + "." + str(column)
            if column and key in roles:
                roles[key] += labels
    return {column: (column,) + terms for column, terms in roles.items()}

def _field_matches(text: str, terms: tuple[str, ...]) -> list[re.Match]:
    """Tên đầy đủ và nhãn tiếng Việt là hai cách chỉ cùng một vai trò cột."""
    return list(re.finditer("|".join(_word_pattern(term) for term in sorted(terms, key=len, reverse=True)), text))

def _outermost_columns(text: str, roles: dict[str, tuple[str, ...]]) -> list[str]:
    """Cột có nhãn khớp trong câu, bỏ cột chỉ khớp bên trong nhãn dài hơn của một cột khác.

    "mã khách hàng duy nhất" khớp cả nhãn "mã khách hàng" (customer_id) lẫn "mã khách hàng duy nhất"
    (customer_unique_id), nhưng người dùng chỉ nêu cột sau. Nếu coi cả hai là cột được nêu thì grounding
    nhận `COUNT(DISTINCT customer_id)`, đếm mã khách theo đơn thay vì người mua thật.
    """
    spans = {column: [match.span() for match in _field_matches(text, terms)] for column, terms in roles.items()}
    spans = {column: found for column, found in spans.items() if found}

    def covered(span: tuple[int, int], column: str) -> bool:
        return any(other != column and start <= span[0] and span[1] <= end and end - start > span[1] - span[0]
                   for other, found in spans.items() for start, end in found)
    return sorted(column for column, found in spans.items() if not all(covered(span, column) for span in found))


def _requested_entity(text: str, contract: SemanticContract) -> str | None:
    """Danh từ xuất hiện đầu tiên xác định grain đọc/đếm; metric KPI có grain riêng.

    Cụm đếm của hợp đồng (vd. "số dòng" ở nguồn demo, nơi "dòng" còn là nhãn bảng order_lines) được
    che trước để danh từ đi kèm ("số dòng khách hàng") quyết định bảng. Che bằng khoảng trắng cùng
    độ dài để vị trí khớp của các danh từ khác không đổi.
    """
    if contract.count_phrase_mask:
        text = re.sub(contract.count_phrase_mask, lambda match: " " * len(match[0]), text)
    matches = [(match.start(), -len(term), table) for table, spec in contract.entities.items()
               for term in spec.labels if (match := re.search(_word_pattern(term), text))]
    if matches:
        return min(matches)[2]
    for key, spec in contract.fields.items():
        if any(re.search(_word_pattern(term), text) for term in spec.labels):
            return key.split(".")[0]
    return None

def _requested_metric(text: str, contract: SemanticContract) -> str | None:
    """Phân biệt liệt kê cột số lượng với phép SUM; câu chưa rõ không tự suy metric.

    Thứ tự: câu liệt kê → quy tắc của hợp đồng → "đếm/bao nhiêu" (đếm dòng) → quy tắc muộn của hợp
    đồng → nhắc "tên/mã" (liệt kê). Quy tắc đầu tiên khớp được chọn.
    """
    primary = re.split(r"[,;?]", text, maxsplit=1)[0]
    if re.match(r"^(?:(?:hay|vui long)\s+)?(?:chi\s+)?(?:liet ke|danh sach|hien thi|cac ma|cac ten|xem ma|xem ten)\b", primary):
        return "inspect"
    for rule in contract.metric_rules:
        if re.search(rule.pattern, text):
            return rule.metric
    if any(re.search(_word_pattern(term), text) for term in ("dem", "bao nhieu")):
        return "row_count"
    for rule in contract.late_metric_rules:
        if re.search(rule.pattern, text):
            return rule.metric
    if any(re.search(_word_pattern(term), text) for term in ("ten", "ma", "name", "id")):
        return "inspect"
    return None


def starts_new_request(pending: str, question: str, contract: SemanticContract) -> bool:
    """Câu mới là yêu cầu khác hẳn yêu cầu đang chờ làm rõ, không phải câu trả lời bổ sung.

    Chỉ coi là yêu cầu mới khi cả hai câu đều nêu metric tường minh và hai metric khác
    nhau (vd. đang chờ "Doanh thu tháng 1" rồi hỏi "Đếm số khách hàng"). Câu không nêu
    metric ("GBP", "tháng 1 năm 2026") hoặc trả lời câu hỏi "chỉ số nào?" vẫn được ghép
    vào yêu cầu đang chờ, để không âm thầm chạy truy vấn rộng hơn yêu cầu gốc.
    """
    previous_metric = _requested_metric(plain(pending), contract)
    current_metric = _requested_metric(plain(question), contract)
    return previous_metric is not None and current_metric is not None and previous_metric != current_metric


def _guard_single_request(text: str, contract: SemanticContract) -> None:
    """Một plan chỉ biểu diễn một phép đọc/tổng hợp; không bỏ vế thứ hai để trả thành công."""
    signals = {metric for metric, pattern in contract.single_request_signals.items() if re.search(pattern, text)}
    # Nhãn vừa là tên metric vừa là cột: không kèm điều kiện so sánh ngay sau thì là nhắc metric.
    predicate = r"\s*(?:am\b|duong\b|[<>=!]|nho hon\b|lon hon\b|khong qua\b|it nhat\b|toi da\b)"
    for metric, pattern in contract.metric_mentions.items():
        if any(not re.match(predicate, text[match.end():]) for match in re.finditer(pattern, text)):
            signals.add(metric)
    count_targets = set(re.findall(contract.count_target_pattern, text)) if contract.count_target_pattern else set()
    derived = re.search(r"\b(?:ty le|phan tram|ty trong|binh quan|trung binh|tang truong|chenh lech|quy doi)\b|%", text)
    multiple = re.search(r"\b(?:sau do|dong thoi|va cho biet|roi cho biet|roi tinh|roi dem)\b", text)
    if len(signals) > 1 or len(count_targets) > 1 or derived or multiple:
        raise AppError("PLAN_NEEDS_INPUT", "Một lượt hiện chỉ hỗ trợ một metric/phép đọc theo contract; hãy tách yêu cầu hoặc chọn rõ một chỉ số.")

def _literal_bound(item: PlanFilter, question: str, terms: tuple[str, ...]) -> bool:
    """Nhãn/operator có thể không dấu; giá trị phải khớp nguyên chuỗi người dùng.

    Không nhận tiền tố của mã, số thập phân hoặc tên nhiều từ. Nháy bao literal
    được nhận diện riêng; phần literal luôn giữ nguyên case và Unicode vào SQL.
    """
    if item.value is None:
        return False
    links = {"eq": r"(?:la\s+|bang\s+|thuoc\s+|=\s*)?",
             "ne": r"(?:khac\s+|khong bang\s+|!=\s*|<>\s*)",
             "lt": r"(?:nho hon\s+|duoi\s+|<\s*)", "lte": r"(?:khong qua\s+|toi da\s+|<=\s*)",
             "gt": r"(?:lon hon\s+|tren\s+|>\s*)", "gte": r"(?:it nhat\s+|tu\s+|>=\s*)"}
    if item.op not in links:
        return False
    text = plain(question)
    for match in _field_matches(text, terms):
        operator = re.match(r"\s*[:=]?\s*" + links[item.op], text[match.end():])
        if not operator:
            continue
        start = _raw_offset(question, match.end() + operator.end())
        tail = question[start:]
        if tail.startswith(("'", '"')):
            quote = tail[0]
            closing = tail.find(quote, 1)
            if closing >= 0 and tail[1:closing] == item.value:
                return True
            continue
        if not tail.startswith(item.value) or not item.value or item.value[-1] in ".,;?!":
            continue
        rest = tail[len(item.value):]
        if not rest or re.fullmatch(r"[.,;?!]\s*", rest):
            return True
        if rest[0] in ",;?!" and (len(rest) == 1 or not rest[1].isdigit()):
            return True
        # Chỉ ranh giới cú pháp hữu hạn mới kết thúc literal không nháy.
        if re.match(r"\s+(?:va|theo|cua|trong|thuoc|tat ca|ke ca|tra|giu|thang|chi|khong)\b", plain(rest)):
            return True
    return False

def _literal_required_after(tail: str, contract: SemanticContract) -> bool:
    """Kiểm đúng một lần xuất hiện của nhãn; không gom mất các vế cùng cột."""
    stops = _GENERIC_STOPWORDS | set(contract.stopwords) | {code.lower() for code in CURRENCY_CODES}
    tail = tail.lstrip(" :=\"'")
    tail = re.sub(r"^(?:la|bang|thuoc)\s+", "", tail)
    if re.match(r"(?:!=|<>|<=|>=|<|>|khong bang\b|nho hon\b|lon hon\b|it nhat\b|khong qua\b|toi da\b|duoi\b|tren\b|khac(?! nhau)\b)", tail):
        return True
    token = re.match(r"([\w-]+)", tail)
    return bool(token and token[1] not in stops)


def without_metric_phrase(text: str, contract: SemanticContract) -> str:
    """Che cụm tên phép tính của hợp đồng (vd. "tổng số lượng") khi dò điều kiện lọc.

    "Tổng số lượng sản phẩm bán ra" gọi tên metric quantity, không phải điều kiện trên cột số
    lượng; lần nhắc sau ("dòng có số lượng âm") vẫn được dò như cũ. Che bằng khoảng trắng cùng độ
    dài để vị trí các nhãn khác không đổi.
    """
    if not contract.metric_phrase_mask:
        return text
    return re.sub(contract.metric_phrase_mask, lambda match: " " * len(match[0]), text)


def _requires_literal(text: str, terms: tuple[str, ...], contract: SemanticContract) -> bool:
    """Nhãn có giá trị ngay sau nó bắt buộc có filter; nhãn grouping/projection thì không."""
    return any(_literal_required_after(text[match.end():], contract) for match in _field_matches(text, terms))

def expected_metric(question: str, previous: dict, contract: SemanticContract) -> str | None:
    """Metric duy nhất grounding chấp nhận: metric nêu tường minh trong câu, nếu không thì metric
    đã xác nhận của lượt trước; None khi chưa xác định được (grounding sẽ hỏi lại).

    Structured output và grounding dùng chung helper này: schema ghim enum `metric` theo giá trị
    này, nên model không sinh được metric mà grounding chắc chắn từ chối. Ví dụ follow-up "Còn
    tháng 2/2026?" phải giữ `revenue` của lượt trước; trước đây model hay trả `inspect`.
    """
    return _requested_metric(plain(question), contract) or previous.get("metric")


def _planned_metric_and_base(text: str, previous: dict, context: SourceContext,
                             contract: SemanticContract) -> tuple[str | None, str]:
    """Metric và bảng gốc dự kiến từ câu đã plain(), fallback về kế hoạch lượt trước."""
    metric = expected_metric(text, previous, contract)
    entity = _requested_entity(text, contract)
    base = next((table.name for table in context.tables if table.name.endswith("." + str(entity))),
                previous.get("query_plan", {}).get("table", ""))
    return metric, base


def requested_predicates(text: str, contract: SemanticContract) -> list:
    """Cụm nghiệp vụ trong câu (đã plain) tương đương filter cố định của hợp đồng."""
    return [item for item in contract.predicates if re.search(item.pattern, text)]


def planning_bounds(question: str, previous: dict, context: SourceContext) -> dict[str, bool]:
    """Chặn trường dư ngay ở structured output; ground_plan vẫn kiểm đầy đủ sau đó.

    Chỉ dùng câu hỏi, schema và context xác nhận; không đọc mẫu/đáp án. Các biên
    này không cấp quyền hay tự điền/bỏ điều kiện để sửa kế hoạch sai.
    """
    contract = contract_from(context.semantics)
    text = plain(question)
    old = previous.get("query_plan", {})
    metric, base = _planned_metric_and_base(text, previous, context, contract)
    roles = _field_roles(context, base, contract)
    # Tiền tệ/thời gian có trường riêng trong kế hoạch, không phải filter thường.
    special = tuple("." + column for column in (contract.currency_column, contract.time_column) if column)
    ordinary_filters = any(_requires_literal(without_metric_phrase(text, contract), terms, contract)
                           for column, terms in roles.items() if not (special and column.endswith(special)))
    fixed_predicates = bool(NULL_REQUEST.search(text) or requested_predicates(text, contract))
    # Model hay ghi lại "đơn hợp lệ" thành filter eligible; cho phép để không xung đột schema,
    # grounding bỏ filter trùng với điều kiện compiler luôn thêm cho KPI.
    kpi_scope = metric in contract.metrics and bool(contract.eligibility and re.search(contract.eligibility.pattern, text))
    followup_filter = bool(old.get("filters")) or bool(old.get("group_by") and re.match(r"(?:con|chi)\s+", text))
    return {"columns": metric == "inspect", "count_distinct": metric == "row_count",
            "group_by": bool(GROUP_MARKER.search(text) or old.get("group_by")),
            "filters": ordinary_filters or fixed_predicates or followup_filter or kpi_scope,
            "order_by": bool(old.get("order_by") or requests_sort(text))}


def planning_line_scope(question: str, previous: dict, context: SourceContext) -> bool:
    """Dự đoán trước lượt gọi model: kế hoạch có kế thừa tiền tệ/kỳ không.

    Dùng cùng metric/bảng gốc suy từ câu hỏi như planning_bounds; ground_plan vẫn kiểm
    lại bằng kế hoạch thật nên đây chỉ thu hẹp enum structured output.
    """
    contract = contract_from(context.semantics)
    return carries_line_scope(*_planned_metric_and_base(plain(question), previous, context, contract), contract)


def expected_base(question: str, previous: dict, contract: SemanticContract) -> str | None:
    """Bảng gốc (không kèm schema) mà grounding chấp nhận: bảng cố định của metric KPI, nếu
    không thì đối tượng nêu trong câu, nếu không thì bảng của kế hoạch lượt trước.

    Schema ghim enum `table` theo giá trị này và grounding kiểm bằng cùng helper, nên model không
    chọn được bảng gốc chắc chắn bị từ chối (vd. "bao nhiêu loại tiền tệ" phải đếm trên dòng ghi nhận).
    """
    old = previous.get("query_plan", {})
    spec = contract.metrics.get(expected_metric(question, previous, contract) or "")
    return ((spec.table if spec else None) or _requested_entity(plain(question), contract)
            or (old.get("table", "").rsplit(".", 1)[-1] if old.get("table") else None))


def requested_projection(question: str, table: str, context: SourceContext) -> set[str]:
    """Cột mã/tên/số lượng người dùng yêu cầu trả về trong câu liệt kê (tên đầy đủ schema.bảng.cột).

    Chỉ phần trước điều kiện là phép chiếu ("mã dòng có số lượng âm" không bắt trả số lượng). Nhãn
    tên/mã chung ("tên", "mã") chỉ áp cho bảng gốc, không tự kéo cột của bảng JOIN vào output.
    Schema ghim `columns` theo tập này và grounding kiểm bằng cùng helper.
    """
    contract = contract_from(context.semantics)
    text = plain(question)
    roles = _field_roles(context, table, contract)
    projection = re.split(r"\b(?:co|thuoc|voi|where|trong)\b", text, maxsplit=1)[0]
    projectable = {key for key, spec in contract.fields.items() if spec.projection}
    required = {column for column in _outermost_columns(projection, roles)
                if ".".join(column.split(".")[-2:]) in projectable}
    return {column for column in required if column.rsplit(".", 1)[0] == table or any(
        re.search(_word_pattern(term), projection) for term in contract.fields[".".join(column.split(".")[-2:])].labels)}


def requested_groups(question: str, table: str, context: SourceContext) -> set[str]:
    """Chiều nhóm người dùng nêu sau "theo/từng/mỗi" (tên đầy đủ schema.bảng.cột), chỉ cột dimension.

    Rỗng khi câu không có từ chia nhóm hoặc không nhận ra chiều nào (grounding sẽ hỏi lại). Schema
    ghim `group_by` theo tập này và grounding kiểm bằng cùng helper.
    """
    contract = contract_from(context.semantics)
    text = plain(question)
    marker = GROUP_MARKER.search(text)
    if not marker:
        return set()
    dimensions = {key for key, spec in contract.fields.items() if spec.dimension}
    tail = text[marker.end():]
    # Nhãn nằm trong nhãn dài hơn của cột khác không tính ("theo mã khách hàng duy nhất" chỉ là
    # customer_unique_id; nhóm thêm theo customer_id sẽ tách một người mua thành nhiều nhóm).
    return {column for column in _outermost_columns(tail, _field_roles(context, table, contract))
            if ".".join(column.split(".")[-2:]) in dimensions}


def expected_count_distinct(question: str, previous: dict, table: str, context: SourceContext,
                            metric: str | None) -> list[str | None] | None:
    """Các giá trị `count_distinct` grounding chấp nhận; None khi chưa xác định được (không ghim).

    - Hỏi "khác nhau/phân biệt" với đếm dòng: một trong các cột được nêu trong câu.
    - Hỏi phân biệt với metric đếm phân biệt của hợp đồng: khóa cố định, nên `count_distinct` rỗng.
    - Còn lại: kế thừa phép đếm phân biệt lượt trước nếu câu không nêu metric mới, nếu không thì rỗng.
    """
    contract = contract_from(context.semantics)
    text = plain(question)
    spec = contract.metrics.get(metric or "")
    if any(term in text for term in DISTINCT_TERMS):
        if metric == "row_count":
            return _outermost_columns(text, _field_roles(context, table, contract)) or None
        if spec and spec.aggregate == "count_distinct":
            return [None]
    old = previous.get("query_plan", {})
    return [old.get("count_distinct") if not _requested_metric(text, contract) else None]


def filter_columns(question: str, previous: dict, table: str, context: SourceContext, metric: str | None) -> set[str]:
    """Cột mà một filter có thể được grounding chấp nhận: cột có nhãn trong câu, cột của cụm nghiệp vụ
    cố định, cột lọc/nhóm của lượt trước (giữ hoặc đổi giá trị) và cột điều kiện hợp lệ của KPI.

    Filter trên cột khác (vd. chép kỳ thành điều kiện trên cột thời gian) chắc chắn bị từ chối, nên
    schema chỉ cho chọn các cột này.
    """
    contract = contract_from(context.semantics)
    text = plain(question)
    roles = _field_roles(context, table, contract)
    columns = {column for column, terms in roles.items() if _field_matches(text, terms)}
    columns |= {column for predicate in requested_predicates(text, contract)
                for column in roles if column.endswith("." + predicate.column)}
    old = previous.get("query_plan", {})
    columns |= {item["column"] for item in old.get("filters", [])} | set(old.get("group_by", []))
    if metric in contract.metrics and contract.eligibility:
        columns.add(table.split(".", 1)[0] + "." + contract.eligibility.column)
    return columns


# Từ viết hoa thường gặp trong câu hỏi nhưng không phải giá trị dữ liệu.
_NON_VALUE_WORDS = {"is", "null", "not", "and", "or", "kpi", "id", "sql", "iso", "utc", "true", "false", "top"}


def unbound_literals(question: str, values: list[str], context: SourceContext) -> list[str]:
    """Giá trị dạng mã/tên riêng trong câu hỏi (Books, South, P03...) mà kế hoạch không dùng.

    Lưới an toàn chống trả số sai: nếu grammar không nhận ra một điều kiện và model bỏ nó, câu
    hỏi vẫn còn giá trị chưa được dùng làm filter, nên grounding hỏi lại thay vì chạy truy vấn
    rộng hơn yêu cầu. Xét token ASCII bắt đầu bằng chữ hoa (không đứng đầu câu) và mã viết thường có
    gạch dưới (vd. `beleza_saude`); bỏ qua mã tiền tệ, tên bảng/cột, nhãn của hợp đồng và từ khóa như
    IS NULL. Từ tiếng Việt có dấu không bị xét.
    """
    contract = contract_from(context.semantics)
    vocabulary = set(_NON_VALUE_WORDS) | {code.lower() for code in CURRENCY_CODES}
    labels = [*(spec.labels for spec in contract.fields.values()), *(spec.labels for spec in contract.entities.values()),
              *(labels for spec in contract.entities.values() for labels in spec.column_labels.values())]
    vocabulary |= {word for terms in labels for term in terms for word in term.split()}
    for table in context.tables:
        vocabulary.add(table.name.rsplit(".", 1)[-1].lower())
        vocabulary |= {column.name.lower() for column in table.columns}
    used = [value.casefold() for value in values if value]
    unbound = []
    for match in re.finditer(r"(?<!\w)(?:[A-Z][A-Za-z0-9_-]*|[a-z][a-z0-9]*(?:_[a-z0-9]+)+)(?!\w)", question):
        token = match[0]
        before = question[:match.start()].rstrip()
        sentence_start = not before or before[-1] in ".?!:;"
        if token.lower() in vocabulary or (sentence_start and not token.islower()):
            continue
        if not any(token.casefold() in value for value in used):
            unbound.append(token)
    return unbound


def _same_number(token: str, value: str) -> bool:
    """Số trong câu khớp giá trị lọc: bằng nhau về số (bỏ dấu âm), hoặc là một phần tách rời của mã."""
    try:
        if abs(float(token.replace(",", "."))) == abs(float(value.replace(",", "."))):
            return True
    except ValueError:
        pass
    return bool(re.search(r"(?<!\d)" + re.escape(token) + r"(?!\d)", value))


def unbound_numbers(question: str, values: list[str], limit: int, period: tuple[str | None, str | None]) -> list[str]:
    """Số trong câu hỏi mà kế hoạch không dùng làm giá trị lọc, giới hạn dòng hoặc tháng/năm/ngày của kỳ.

    Lưới an toàn cùng loại với `unbound_literals`, cho giá trị là số ("đánh giá 5 sao", "điểm từ 4 trở
    lên"): grammar không nhận ra điều kiện thì schema cấm filter và model trả kế hoạch đếm cả bảng. Số
    còn thừa trong câu cho thấy một điều kiện bị bỏ, nên grounding hỏi lại thay vì trả số của tập rộng
    hơn. Kỳ chỉ "giải thích" được số khi kế hoạch có kỳ; bỏ qua phần trong nháy và số dính chữ (mã P03).
    """
    text = plain(_without_quoted_literals(question))
    if any(period):
        text = re.sub(r"\b20\d{2}-\d{2}-\d{2}\b", " ", text)
        text = re.sub(r"\bthang\s*(?:1[0-2]|0?[1-9])(?:\s*[/\-]\s*20\d{2}|\s+(?:nam\s*)?20\d{2})?\b", " ", text)
        text = re.sub(r"\b(?:1[0-2]|0?[1-9])\s*[/\-]\s*20\d{2}\b", " ", text)
    # Cùng cú pháp giới hạn dòng với grounding.
    text = LIMIT_REQUEST.sub(lambda match: " " if int(match[1]) == limit else match[0], text)
    used = [value for value in values if value]
    return [token for token in re.findall(r"(?<![\w.,])\d+(?:[.,]\d+)?(?!\w)", text)
            if not any(_same_number(token, value) for value in used)]
