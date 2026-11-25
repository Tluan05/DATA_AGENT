"""Grammar tiếng Việt hữu hạn và biên structured output từ yêu cầu đã xác nhận."""
from datetime import date
import re
import unicodedata

from insightagent.domain.errors import LiveError
from insightagent.domain.models import SourceContext
from insightagent.agent.planning.models import PlanFilter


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
        raise LiveError("PLAN_NEEDS_INPUT", "Điều kiện OR/chọn một trong nhiều giá trị chưa thuộc kế hoạch hỗ trợ; hãy tách câu hoặc xác nhận một điều kiện.")
    allowed = (r"\bkhong\s+(?:bi\s+)?thieu\b", r"\b(?:not|khong)\s+null\b",
               r"\bkhong\s+(?:qua|bang)\b", r"\bkhong\s+gioi han ky\b",
               r"\bkhong\s+(?:chia|phan)\s+nhom\b", r"\bkhong\s+loc\b",
               r"\bkhong\s+tinh\s+kpi\b")
    for pattern in allowed:
        text = re.sub(pattern, "", text)
    if re.search(r"\b(?:khong|not|ngoai tru|loai tru|bo qua|exclude|except)\b", text):
        raise LiveError("PLAN_NEEDS_INPUT", "Phủ định này chưa có grammar xác nhận; hãy dùng điều kiện cột và toán tử tường minh.")


def _unparsed_time(text: str) -> bool:
    """Không đổi time-intent chưa parse thành all-time hoặc kỳ cũ một cách im lặng."""
    remainder = re.sub(r"\bgiu(?: nguyen)?\s+(?:ky|thang|thoi gian|khoang thoi gian)\b", "", text)
    return bool(re.search(r"\b(?:thang|nam|ngay|gio|phut|giay|ky|month|year|day|hour|period)\b|\b\d{4}-\d{2}-\d{2}\b", remainder))


def _remaining_time(text: str, spans: list[tuple[int, int]]) -> None:
    """Có một kỳ parse được không cho phép bỏ một vế thời gian khác trong cùng câu."""
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + " " * (end - start) + text[end:]
    if _unparsed_time(_without_quoted_literals(text)):
        raise LiveError("PLAN_NEEDS_INPUT", "Yêu cầu còn vế thời gian chưa được parse; hãy xác nhận đúng một kỳ.")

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
        raise LiveError("PLAN_NEEDS_INPUT", "Kỳ này chưa thuộc grammar hỗ trợ; hãy chọn một tháng/năm hoặc hai biên ngày ISO tường minh.")
    month_tokens = re.findall(r"\bthang\s*([+-]?\d+)\b", text)
    if any(not 1 <= int(token) <= 12 for token in month_tokens) or re.search(r"\bthang\s*[+-]?\d+[.,]\d+", text):
        raise LiveError("PLAN_NEEDS_INPUT", "Tháng phải là số nguyên từ 1 đến 12; không tự sửa giá trị tháng.")
    month_year_tokens = re.findall(r"\b(?:0?[1-9]|1[0-2])\s*[/\-]\s*20\d{2}\b", text)
    if len(month_tokens) > 1 or len(month_year_tokens) > 1:
        raise LiveError("PLAN_NEEDS_INPUT", "Một lượt chỉ có một kỳ; nhiều tháng cần xác nhận bằng hai biên ngày ISO.")
    all_periods = bool(re.search(r"\btat ca(?: cac)? ky\b", text)) or any(term in text for term in ("moi ky", "toan bo thoi gian", "all time", "khong gioi han ky"))
    if all_periods and (month_tokens or month_year_tokens or re.search(r"\b20\d{2}-\d{2}-\d{2}\b", text)):
        raise LiveError("PLAN_NEEDS_INPUT", "Yêu cầu vừa bỏ giới hạn kỳ vừa nêu kỳ cụ thể; bạn muốn giữ điều kiện nào?")
    if all_periods:
        residual = re.sub(r"\btat ca(?: cac)? ky\b|\bmoi ky\b|\btoan bo thoi gian\b|\ball time\b|\bkhong gioi han ky\b", "", text)
        if _unparsed_time(residual):
            raise LiveError("PLAN_NEEDS_INPUT", "Yêu cầu toàn thời gian còn chứa kỳ chưa được xác nhận; hãy chọn rõ một phạm vi.")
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
                raise LiveError("PLAN_NEEDS_INPUT", "Bạn muốn truy vấn tháng đó của năm nào?")
            month, year = int(month_only[1]), date.fromisoformat(previous["period_start"]).year
            period_spans = [month_only.span()]
        else:
            iso = re.findall(r"\b20\d{2}-\d{2}-\d{2}\b", question)
            if len(iso) == 2:
                try:
                    start, end = map(date.fromisoformat, iso)
                except ValueError:
                    raise LiveError("PLAN_NEEDS_INPUT", "Ngày bắt đầu/kết thúc không hợp lệ") from None
                if start >= end:
                    raise LiveError("PLAN_NEEDS_INPUT", "Kỳ cần ngày bắt đầu trước ngày kết thúc (không bao gồm ngày kết thúc)")
                spans = [item.span() for item in re.finditer(r"(?:\bngay\s+)?[\"']?20\d{2}-\d{2}-\d{2}[\"']?", text)]
                _remaining_time(text, spans)
                return start.isoformat(), end.isoformat()
            if iso:
                raise LiveError("PLAN_NEEDS_INPUT", "Khoảng ngày cần đủ hai biên ISO; hãy xác nhận ngày bắt đầu và ngày kết thúc không bao gồm.")
            if re.search(r"\b20\d{2}\b", text) and not iso:
                raise LiveError("PLAN_NEEDS_INPUT", "Demo không chứng minh dữ liệu đầy đủ cả năm; hãy chọn tháng hoặc khoảng ngày.")
            if _unparsed_time(plain(_without_quoted_literals(question))):
                raise LiveError("PLAN_NEEDS_INPUT", "Kỳ thời gian chưa được parse đầy đủ; hãy chọn một tháng/năm hoặc hai biên ngày ISO tường minh.")
            return previous.get("period_start"), previous.get("period_end")
    _remaining_time(text, period_spans)
    return date(year, month, 1).isoformat(), date(year+1 if month == 12 else year, 1 if month == 12 else month+1, 1).isoformat()

# Các nhãn dưới đây là từ vựng schema, không phải danh sách giá trị trong fixture.
FIELD_TERMS = {
    "customers.id": ("ma khach hang", "ma khach", "customer id"),
    "customers.name": ("ten khach hang", "ten khach", "customer name"),
    "customers.region": ("khu vuc", "vung", "region"),
    "products.id": ("ma san pham", "product id"),
    "products.name": ("ten san pham", "product name"),
    "products.category": ("nganh hang", "nganh", "danh muc", "nhom hang", "category"),
    "orders.id": ("ma don hang", "ma don", "order id"),
    "orders.customer_id": ("customer_id",),
    "orders.status": ("trang thai", "status"),
    "order_lines.id": ("ma dong ghi nhan", "ma dong", "line id"),
    "order_lines.product_id": ("product_id",),
    "order_lines.quantity": ("so luong", "quantity"),
    "order_lines.net_amount": ("tien ghi nhan", "net_amount"),
    "order_lines.currency": ("tien te", "currency"),
    "order_lines.recorded_at": ("thoi gian ghi nhan", "recorded_at"),
}

ENTITY_TERMS = {
    "customers": ("khach hang", "khach", "customers", "customer"),
    "products": ("san pham", "products", "product"),
    "orders": ("don hang", "don", "orders", "order"),
    "order_lines": ("dong ghi nhan", "dong", "order_lines"),
}

# Metric KPI luôn tính trên đơn eligible và có bảng gốc cố định theo contract demo; compiler tự
# thêm `orders.eligible = TRUE`, nên "đơn hợp lệ"/"eligible" trong câu hỏi KPI không phải điều kiện mới.
KPI_BASE = {"revenue": "order_lines", "quantity": "order_lines", "order_count": "orders"}
KPI_SCOPE = re.compile(r"\b(?:hop le|eligible|thuoc pham vi kpi|pham vi kpi)\b")
# Cụm yêu cầu lọc giá trị thiếu (IS NULL) trên câu đã plain(); grounding và bounds dùng chung.
NULL_REQUEST = re.compile(r"\b(?:thieu|null|chua co)\b")

# Grammar nhận một tập mã ISO phổ biến, không xem acronym như KPI/API là tiền tệ.
CURRENCY_CODES = frozenset("AUD CAD CHF CNY DKK EUR GBP HKD INR JPY KRW NOK NZD PLN SEK SGD THB USD VND ZAR".split())
# Từ báo hiệu chia nhóm trên câu đã plain(); schema bounds và grounding phải nhận diện giống nhau.
GROUP_MARKER = re.compile(r"\b(?:theo|tung|moi)\b")


def requested_currencies(question: str) -> list[str]:
    """Mã tiền tệ trong câu hỏi gốc theo thứ tự xuất hiện (có thể lặp).

    Dùng chung cho enum structured output và grounding để hai bước không lệch nhau.
    """
    return [token.upper() for token in re.findall(r"\b[A-Za-z]{3}\b", question) if token.upper() in CURRENCY_CODES]


# Bỏ lọc tiền tệ kế thừa (câu đã plain()). Tránh cụm "bo loc"/"khong loc" vì các cụm đó
# đã có nghĩa bỏ toàn bộ filter; doanh thu vẫn bắt buộc đúng một tiền tệ.
ALL_CURRENCY_TERMS = ("tat ca tien te", "moi tien te", "tat ca loai tien", "moi loai tien")
# Tiền tệ và kỳ là điều kiện trên dòng ghi nhận (order_lines.currency/recorded_at).
LINE_SCOPED_KEYS = frozenset({"currency", "period_start", "period_end"})


def carries_line_scope(metric: str | None, table: str) -> bool:
    """Kế hoạch mới còn dựa trên dòng ghi nhận nên được kế thừa tiền tệ/kỳ của lượt trước.

    Đếm/liệt kê bảng khác (khách hàng, sản phẩm...) không mang theo hai điều kiện này:
    áp vào sẽ buộc JOIN sang dòng, đổi grain hoặc vi phạm luật đếm dòng không JOIN.
    Tiền tệ/kỳ nêu tường minh trong câu hỏi vẫn được áp dụng như cũ.
    """
    return metric in {"revenue", "quantity", "order_count"} or table.endswith(".order_lines")


def without_line_scope(previous: dict) -> dict:
    """Context lượt trước đã bỏ tiền tệ/kỳ, dùng khi kế hoạch mới không dựa trên dòng."""
    return {key: value for key, value in previous.items() if key not in LINE_SCOPED_KEYS}

def _word_pattern(value: str) -> str:
    """Ranh giới từ tránh coi 'mã' là một phần của tên hoặc giá trị khác."""
    return r"(?<!\w)" + re.escape(plain(value)) + r"(?!\w)"

def _field_roles(context: SourceContext, table: str) -> dict[str, tuple[str, ...]]:
    """Giữ cả vai trò ngoài subset để thiếu bảng không làm biến mất yêu cầu của người dùng."""
    schema = next((item.name.split(".", 1)[0] for item in context.tables), "retail")
    roles = {schema + "." + suffix: terms for suffix, terms in FIELD_TERMS.items()}
    if table in {item.name for item in context.tables}:
        for column in ("id", "name"):
            key = table + "." + column
            if key in roles:
                roles[key] += (("ma", "id") if column == "id" else ("ten", "name"))
    return {column: (column,) + terms for column, terms in roles.items()}

def _field_matches(text: str, terms: tuple[str, ...]) -> list[re.Match]:
    """Tên đầy đủ và nhãn tiếng Việt là hai cách chỉ cùng một vai trò cột."""
    return list(re.finditer("|".join(_word_pattern(term) for term in sorted(terms, key=len, reverse=True)), text))

def _requested_entity(text: str) -> str | None:
    """Danh từ xuất hiện đầu tiên xác định grain đọc/đếm; metric KPI có grain riêng.

    "dòng" trong cụm đếm ("số dòng", "bao nhiêu dòng", "đếm dòng") là phép đếm, không phải
    bảng order_lines; che cụm này để danh từ đi kèm ("số dòng khách hàng") quyết định bảng.
    "dòng ghi nhận" vẫn giữ nguyên vì đó là tên nghiệp vụ của order_lines. Che bằng khoảng
    trắng cùng độ dài để vị trí khớp của các danh từ khác không đổi.
    """
    text = re.sub(r"\b(?:so|bao nhieu|dem)\s+dong\b(?!\s+ghi nhan)", lambda match: " " * len(match[0]), text)
    matches = [(match.start(), -len(term), table) for table, terms in ENTITY_TERMS.items()
               for term in terms if (match := re.search(_word_pattern(term), text))]
    if matches:
        return min(matches)[2]
    for suffix, terms in FIELD_TERMS.items():
        if any(re.search(_word_pattern(term), text) for term in terms):
            return suffix.split(".")[0]
    return None

def _requested_metric(text: str) -> str | None:
    """Phân biệt liệt kê cột số lượng với phép SUM; câu chưa rõ không tự suy metric."""
    primary = re.split(r"[,;?]", text, maxsplit=1)[0]
    if re.match(r"^(?:(?:hay|vui long)\s+)?(?:chi\s+)?(?:liet ke|danh sach|hien thi|cac ma|cac ten|xem ma|xem ten)\b", primary):
        return "inspect"
    if "doanh thu" in text:
        return "revenue"
    if any(re.search(_word_pattern(term), text) for term in ("so dong", "dem dong")):
        return "row_count"
    if any(re.search(_word_pattern(term), text) for term in ("so don", "bao nhieu don", "dem don")):
        return "order_count"
    if re.search(r"\bso (?:khach(?: hang)?|san pham)\b", text):
        return "row_count"
    # "Tổng số lượng ... là bao nhiêu?" là SUM(quantity); xét trước quy tắc chung "bao nhiêu" → đếm dòng.
    if re.search(r"\b(?:tong|sum)\s+(?:so luong|quantity)\b", text):
        return "quantity"
    if any(re.search(_word_pattern(term), text) for term in ("dem", "bao nhieu")):
        return "row_count"
    if "so luong" in text or re.search(_word_pattern("quantity"), text):
        return "quantity"
    if any(re.search(_word_pattern(term), text) for term in ("ten", "ma", "name", "id")):
        return "inspect"
    return None


def starts_new_request(pending: str, question: str) -> bool:
    """Câu mới là yêu cầu khác hẳn yêu cầu đang chờ làm rõ, không phải câu trả lời bổ sung.

    Chỉ coi là yêu cầu mới khi cả hai câu đều nêu metric tường minh và hai metric khác
    nhau (vd. đang chờ "Doanh thu tháng 1" rồi hỏi "Đếm số khách hàng"). Câu không nêu
    metric ("GBP", "tháng 1 năm 2026") hoặc trả lời câu hỏi "chỉ số nào?" vẫn được ghép
    vào yêu cầu đang chờ, để không âm thầm chạy truy vấn rộng hơn yêu cầu gốc.
    """
    previous_metric = _requested_metric(plain(pending))
    current_metric = _requested_metric(plain(question))
    return previous_metric is not None and current_metric is not None and previous_metric != current_metric


def _guard_single_request(text: str) -> None:
    """Một plan chỉ biểu diễn một phép đọc/tổng hợp; không bỏ vế thứ hai để trả thành công."""
    signals = {metric for metric, pattern in (
        ("revenue", r"\bdoanh thu\b"),
        ("quantity", r"\b(?:tong|sum)\s+(?:so luong|quantity)\b"),
        ("order_count", r"\b(?:so don|dem don|bao nhieu don)\b"),
        ("row_count", r"\b(?:so (?:khach(?: hang)?|san pham|dong)|dem dong|bao nhieu dong)\b"),
    ) if re.search(pattern, text)}
    quantity_predicate = r"\s*(?:am\b|duong\b|[<>=!]|nho hon\b|lon hon\b|khong qua\b|it nhat\b|toi da\b)"
    if any(not re.match(quantity_predicate, text[match.end():])
           for match in re.finditer(r"\b(?:so luong|quantity)\b", text)):
        signals.add("quantity")
    count_targets = set(re.findall(r"\b(?:dem|so|bao nhieu)\s+(?:so\s+)?(khach(?: hang)?|san pham|don(?: hang)?|dong(?: ghi nhan)?)\b", text))
    derived = re.search(r"\b(?:ty le|phan tram|ty trong|binh quan|trung binh|tang truong|chenh lech|quy doi)\b|%", text)
    multiple = re.search(r"\b(?:sau do|dong thoi|va cho biet|roi cho biet|roi tinh|roi dem)\b", text)
    if len(signals) > 1 or len(count_targets) > 1 or derived or multiple:
        raise LiveError("PLAN_NEEDS_INPUT", "Một lượt hiện chỉ hỗ trợ một metric/phép đọc theo contract; hãy tách yêu cầu hoặc chọn rõ một chỉ số.")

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

def _literal_required_after(tail: str) -> bool:
    """Kiểm đúng một lần xuất hiện của nhãn; không gom mất các vế cùng cột."""
    # "các"/"những" là từ chỉ số nhiều ("tên các khách hàng"), không phải giá trị cần lọc.
    stops = {"theo", "moi", "tung", "cua", "trong", "co", "hay", "va", "bao", "khong", "bi", "thieu", "cac", "nhung",
             "null", "khac", "nhau", "phan", "biet", "duy", "nhat", "tot", "cao", "thap", "lon", "nho",
             "ban", "nhieu", "it", "som", "muon", "tang", "giam", "thang", "nam", "tat", "toan", "ghi",
             "category", "region", "status", "currency", "nganh", "khu", "vung", "danh", "nhom", "so", "id", "name"}
    stops |= {code.lower() for code in CURRENCY_CODES}
    tail = tail.lstrip(" :=\"'")
    tail = re.sub(r"^(?:la|bang|thuoc)\s+", "", tail)
    if re.match(r"(?:!=|<>|<=|>=|<|>|khong bang\b|nho hon\b|lon hon\b|it nhat\b|khong qua\b|toi da\b|duoi\b|tren\b|khac(?! nhau)\b)", tail):
        return True
    token = re.match(r"([\w-]+)", tail)
    return bool(token and token[1] not in stops)


def without_metric_phrase(text: str) -> str:
    """Che cụm tên phép tính "tổng số lượng"/"sum quantity" (câu đã plain) khi dò điều kiện lọc.

    "Tổng số lượng sản phẩm bán ra" gọi tên metric quantity, không phải điều kiện trên cột số
    lượng; lần nhắc sau ("dòng có số lượng âm") vẫn được dò như cũ. Che bằng khoảng trắng cùng độ
    dài để vị trí các nhãn khác không đổi.
    """
    return re.sub(r"\b(?:tong|sum)\s+(?:so luong|quantity)\b", lambda match: " " * len(match[0]), text)


def _requires_literal(text: str, terms: tuple[str, ...]) -> bool:
    """Nhãn có giá trị ngay sau nó bắt buộc có filter; nhãn grouping/projection thì không."""
    return any(_literal_required_after(text[match.end():]) for match in _field_matches(text, terms))

def expected_metric(question: str, previous: dict) -> str | None:
    """Metric duy nhất grounding chấp nhận: metric nêu tường minh trong câu, nếu không thì metric
    đã xác nhận của lượt trước; None khi chưa xác định được (grounding sẽ hỏi lại).

    Structured output và grounding dùng chung helper này: schema ghim enum `metric` theo giá trị
    này, nên model không sinh được metric mà grounding chắc chắn từ chối. Ví dụ follow-up "Còn
    tháng 2/2026?" phải giữ `revenue` của lượt trước; trước đây model hay trả `inspect`.
    """
    return _requested_metric(plain(question)) or previous.get("metric")


def _planned_metric_and_base(text: str, previous: dict, context: SourceContext) -> tuple[str | None, str]:
    """Metric và bảng gốc dự kiến từ câu đã plain(), fallback về kế hoạch lượt trước."""
    metric = expected_metric(text, previous)
    entity = _requested_entity(text)
    base = next((table.name for table in context.tables if table.name.endswith("." + str(entity))),
                previous.get("query_plan", {}).get("table", ""))
    return metric, base


def planning_bounds(question: str, previous: dict, context: SourceContext) -> dict[str, bool]:
    """Chặn trường dư ngay ở structured output; ground_plan vẫn kiểm đầy đủ sau đó.

    Chỉ dùng câu hỏi, schema và context xác nhận; không đọc mẫu/đáp án. Các biên
    này không cấp quyền hay tự điền/bỏ điều kiện để sửa kế hoạch sai.
    """
    text = plain(question)
    old = previous.get("query_plan", {})
    metric, base = _planned_metric_and_base(text, previous, context)
    roles = _field_roles(context, base)
    ordinary_filters = any(_requires_literal(without_metric_phrase(text), terms) for column, terms in roles.items()
                           if not column.endswith((".currency", ".recorded_at")))
    null_negative_status = bool(NULL_REQUEST.search(text) or re.search(r"\bcancelled\b|\b(?:quantity|so luong)\s+am\b|\bdon(?: hang)?\s+(?:bi |da )?huy\b", text))
    # Model hay ghi lại "đơn hợp lệ" thành filter eligible; cho phép để không xung đột schema,
    # grounding bỏ filter trùng với điều kiện compiler luôn thêm cho KPI.
    kpi_scope = metric in KPI_BASE and bool(KPI_SCOPE.search(text))
    followup_filter = bool(old.get("filters")) or bool(old.get("group_by") and re.match(r"(?:con|chi)\s+", text))
    return {"columns": metric == "inspect", "count_distinct": metric == "row_count",
            "group_by": bool(GROUP_MARKER.search(text) or old.get("group_by")),
            "filters": ordinary_filters or null_negative_status or followup_filter or kpi_scope,
            "order_by": bool(old.get("order_by") or re.search(r"\b(?:xep|sap|tang|giam|nhat|top)\b|dau tien|order by", text))}


def planning_line_scope(question: str, previous: dict, context: SourceContext) -> bool:
    """Dự đoán trước lượt gọi model: kế hoạch có kế thừa tiền tệ/kỳ không.

    Dùng cùng metric/bảng gốc suy từ câu hỏi như planning_bounds; ground_plan vẫn kiểm
    lại bằng kế hoạch thật nên đây chỉ thu hẹp enum structured output.
    """
    return carries_line_scope(*_planned_metric_and_base(plain(question), previous, context))


def expected_base(question: str, previous: dict) -> str | None:
    """Bảng gốc (không kèm schema) mà grounding chấp nhận: bảng cố định của metric KPI, nếu
    không thì đối tượng nêu trong câu, nếu không thì bảng của kế hoạch lượt trước.

    Schema ghim enum `table` theo giá trị này và grounding kiểm bằng cùng helper, nên model không
    chọn được bảng gốc chắc chắn bị từ chối (vd. "bao nhiêu loại tiền tệ" phải đếm trên dòng ghi nhận).
    """
    old = previous.get("query_plan", {})
    return (KPI_BASE.get(expected_metric(question, previous)) or _requested_entity(plain(question))
            or (old.get("table", "").rsplit(".", 1)[-1] if old.get("table") else None))


def requested_projection(question: str, table: str, context: SourceContext) -> set[str]:
    """Cột mã/tên/số lượng người dùng yêu cầu trả về trong câu liệt kê (tên đầy đủ schema.bảng.cột).

    Chỉ phần trước điều kiện là phép chiếu ("mã dòng có số lượng âm" không bắt trả số lượng). Nhãn
    tên/mã chung ("tên", "mã") chỉ áp cho bảng gốc, không tự kéo cột của bảng JOIN vào output.
    Schema ghim `columns` theo tập này và grounding kiểm bằng cùng helper.
    """
    text = plain(question)
    roles = _field_roles(context, table)
    projection = re.split(r"\b(?:co|thuoc|voi|where|trong)\b", text, maxsplit=1)[0]
    required = {column for column, terms in roles.items() if _field_matches(projection, terms)
                and column.endswith((".name", ".id", ".quantity"))}
    return {column for column in required if column.rsplit(".", 1)[0] == table or any(
        re.search(_word_pattern(term), projection) for term in FIELD_TERMS.get(".".join(column.split(".")[-2:]), ()))}


# Từ viết hoa thường gặp trong câu hỏi nhưng không phải giá trị dữ liệu.
_NON_VALUE_WORDS = {"is", "null", "not", "and", "or", "kpi", "id", "sql", "iso", "utc", "true", "false", "top"}


def unbound_literals(question: str, values: list[str], context: SourceContext) -> list[str]:
    """Giá trị dạng mã/tên riêng trong câu hỏi (Books, South, P03...) mà kế hoạch không dùng.

    Lưới an toàn chống trả số sai: nếu grammar không nhận ra một điều kiện và model bỏ nó, câu
    hỏi vẫn còn giá trị chưa được dùng làm filter, nên grounding hỏi lại thay vì chạy truy vấn
    rộng hơn yêu cầu. Chỉ xét token ASCII bắt đầu bằng chữ hoa, không đứng đầu câu; bỏ qua mã tiền
    tệ, tên bảng/cột, nhãn grammar và từ khóa như IS NULL. Từ tiếng Việt có dấu không bị xét.
    """
    vocabulary = set(_NON_VALUE_WORDS) | {code.lower() for code in CURRENCY_CODES}
    vocabulary |= {word for terms in (*FIELD_TERMS.values(), *ENTITY_TERMS.values()) for term in terms for word in term.split()}
    for table in context.tables:
        vocabulary.add(table.name.rsplit(".", 1)[-1].lower())
        vocabulary |= {column.name.lower() for column in table.columns}
    used = [value.casefold() for value in values if value]
    unbound = []
    for match in re.finditer(r"(?<!\w)[A-Z][A-Za-z0-9_-]*(?!\w)", question):
        token = match[0]
        before = question[:match.start()].rstrip()
        if not before or before[-1] in ".?!:;" or token.lower() in vocabulary:
            continue
        if not any(token.casefold() in value for value in used):
            unbound.append(token)
    return unbound
