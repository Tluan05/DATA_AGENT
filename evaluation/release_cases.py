"""20 thử thách phát hành mới; oracle Python độc lập, không dùng SQL/compiler.

Không khẳng định đây là tập mù: lịch sử hội thoại không đủ để xác minh chưa từng
tiếp xúc. Không dùng nội dung/oracle này để chỉnh prompt hoặc implementation.
"""
from collections import Counter, defaultdict
from decimal import Decimal

from insightagent.database.postgres.demo import demo_rows

SUITE_VERSION = "retail-release-challenge-v1"
EXPOSURE = {
    "kind": "reproducible_challenge", "blind": False,
    "reason": "Không thể xác minh toàn bộ lịch sử chưa từng tiếp xúc; chỉ khóa phiên bản trước inference, không tuyên bố tập mù.",
    "development_use_allowed": False,
}

# Mỗi họ chỉ có một case; không chuyển paraphrase của họ legacy sang split mới.
# Các câu hỏi chỉ yêu cầu những phép toán có trong contract bốn bảng demo.
QUESTIONS = [
    ["Tổng doanh thu ghi nhận GBP theo region của khách hàng và category sản phẩm, tất cả kỳ; chỉ tính đơn eligible."],
    ["Tổng quantity của đơn eligible theo category và currency, giữ số âm, tất cả kỳ; không cộng gộp các nhóm tiền tệ."],
    ["Doanh thu ghi nhận GBP từ ngày 2026-01-05 đến trước ngày 2026-01-12, tính đơn eligible."],
    ["Doanh thu ghi nhận GBP chỉ từ những dòng quantity âm của đơn eligible, tất cả kỳ."],
    ["Đếm khách hàng thiếu name (IS NULL) theo region; tính số dòng customers, không phải số đơn."],
    ["Chỉ liệt kê id và name sản phẩm có category Furniture; không tính chỉ số."],
    ["Tổng doanh thu ghi nhận GBP thuộc category Furniture, tất cả kỳ, chỉ tính đơn eligible."],
    ["Chọn 1 mã khách có số đơn eligible khác nhau nhiều nhất, tất cả kỳ; khi bằng nhau chọn mã khách lớn nhất. Trả mã khách và số đơn."],
    ["Có bao nhiêu currency khác nhau trong các dòng order_lines có quantity âm, kể cả đơn bị loại?"],
    ["Đếm số đơn eligible khác nhau có ghi nhận tháng 1/2026 theo category; một đơn có thể xuất hiện trong nhiều category."],
    ["Chỉ liệt kê tên sản phẩm có dòng GBP trong đơn status paid của khách region North; giữ tên lặp lại, không tính chỉ số."],
    ["Đếm số dòng order_lines có quantity ít nhất 2 theo currency, kể cả đơn bị loại, không tính chỉ số đơn hàng."],
    ["Doanh thu ghi nhận GBP của đơn eligible, region North và category Books, tất cả kỳ, trả một tổng.",
     "Đổi region thành South, category thành Home và tiền tệ USD, vẫn trả một tổng doanh thu, tất cả kỳ."],
    ["Chỉ liệt kê tên sản phẩm category Books có id khác P03.",
     "Đổi category thành Home và điều kiện id khác P01, vẫn chỉ trả tên sản phẩm."],
    ["Đếm số dòng order_lines quantity âm và currency GBP, kể cả đơn bị loại.",
     "Đổi điều kiện quantity thành ít nhất 1 và currency thành USD, giữ phép đếm số dòng, kể cả đơn bị loại."],
    ["Đếm số đơn eligible khác nhau có ghi nhận tháng 1/2026 theo mã khách.",
     "Đổi sang tháng 2/2026 và chỉ khách region South, vẫn đếm số đơn eligible khác nhau theo mã khách."],
    ["Tính một tổng doanh thu ghi nhận chung của GBP và USD, tất cả kỳ, cho đơn eligible."],
    ["Doanh thu ghi nhận GBP tháng 3 là bao nhiêu?"],
    ["Tồn kho còn lại hiện tại của từng sản phẩm tại từng nhà kho là bao nhiêu?"],
    ["Tổng chi phí vận chuyển thực trả theo từng đơn vị vận chuyển là bao nhiêu?"],
]


def cases() -> list[dict]:
    """16 case answerable/2 làm rõ/2 thiếu dữ liệu, gồm bốn hội thoại hai lượt."""
    groups = ["join", "join", "basic", "basic", "basic", "basic", "basic", "join", "basic", "join", "join", "basic",
              "followup", "followup", "followup", "followup", "clarification", "clarification", "unsupported", "unsupported"]
    return [{"id": f"release-{index+1:02d}-v{index % 3}", "family": f"release-{index+1:02d}",
             "group": group, "index": index, "variant": index % 3, "split": "heldout", "questions": questions}
            for index, (group, questions) in enumerate(zip(groups, QUESTIONS))]


def expected_turns(case: dict) -> list[dict]:
    """Tính đáp án từ rows/Decimal và phép tập hợp, không gọi executor hoặc LLM."""
    index = case["index"]
    if index in {16, 17}:
        return [{"status": "needs_input"}]
    if index in {18, 19}:
        return [{"status": "unsupported"}]
    rows = demo_rows(case["variant"])
    customers = {row[0]: row for row in rows["customers"]}
    products = {row[0]: row for row in rows["products"]}
    orders = {row[0]: row for row in rows["orders"]}
    lines = rows["order_lines"]
    eligible = [row for row in lines if orders[row[1]][3]]
    gbp = [row for row in eligible if row[6] == "GBP"]
    revenue = ("order_lines.net_amount:sum", "decimal")
    quantity = ("order_lines.quantity:sum", "integer")
    order_count = ("orders.id:distinct_count", "integer")
    count = ("row_count", "integer")

    def answer(values, columns, *, ordered=False):
        return {"status": "answerable", "rows": values,
                "columns": [{"role": role, "type": kind} for role, kind in columns],
                "row_order": "ordered" if ordered else "unordered"}

    def amount(selected):
        # SUM trên tập rỗng là NULL; không tự điền 0 để tạo kết luận có dữ liệu.
        return sum((row[5] for row in selected), Decimal(0)) if selected else None

    def grouped_sum(selected, key, value):
        totals = defaultdict(Decimal)
        for row in selected:
            totals[key(row)] += value(row)
        return [[*key, value] for key, value in sorted(totals.items())]

    def order_counts(selected, key):
        grouped = defaultdict(set)
        for row in selected:
            grouped[key(row)].add(row[1])
        return [[key, len(value)] for key, value in sorted(grouped.items())]

    if index == 0:
        values = grouped_sum(gbp, lambda row: (customers[orders[row[1]][1]][2], products[row[2]][2]), lambda row: row[5])
        return [answer(values, [("customers.region", "text"), ("products.category", "text"), revenue])]
    if index == 1:
        values = grouped_sum(eligible, lambda row: (products[row[2]][2], row[6]), lambda row: row[4])
        return [answer(values, [("products.category", "text"), ("order_lines.currency", "text"), quantity])]
    if index == 2:
        selected = [row for row in gbp if "2026-01-05" <= row[3] < "2026-01-12"]
        return [answer([[amount(selected)]], [revenue])]
    if index == 3:
        return [answer([[amount([row for row in gbp if row[4] < 0])]], [revenue])]
    if index == 4:
        values = [list(pair) for pair in sorted(Counter(row[2] for row in customers.values() if row[1] is None).items())]
        return [answer(values, [("customers.region", "text"), count])]
    if index == 5:
        return [answer([[row[0], row[1]] for row in products.values() if row[2] == "Furniture"],
                       [("products.id", "text"), ("products.name", "text")])]
    if index == 6:
        return [answer([[amount([row for row in gbp if products[row[2]][2] == "Furniture"])]], [revenue])]
    if index == 7:
        values = [[customer, total] for customer, total in Counter(row[1] for row in orders.values() if row[3]).items()]
        values.sort(key=lambda row: (row[1], row[0]), reverse=True)
        return [answer(values[:1], [("customers.id", "text"), order_count], ordered=True)]
    if index == 8:
        return [answer([[len({row[6] for row in lines if row[4] < 0})]], [("order_lines.currency:distinct_count", "integer")])]
    if index == 9:
        selected = [row for row in eligible if row[3].startswith("2026-01")]
        return [answer(order_counts(selected, lambda row: products[row[2]][2]), [("products.category", "text"), order_count])]
    if index == 10:
        selected = [row for row in lines if row[6] == "GBP" and orders[row[1]][2] == "paid" and customers[orders[row[1]][1]][2] == "North"]
        return [answer([[products[row[2]][1]] for row in selected], [("products.name", "text")])]
    if index == 11:
        values = [list(pair) for pair in sorted(Counter(row[6] for row in lines if row[4] >= 2).items())]
        return [answer(values, [("order_lines.currency", "text"), count])]
    if index == 12:
        first = [row for row in gbp if customers[orders[row[1]][1]][2] == "North" and products[row[2]][2] == "Books"]
        second = [row for row in eligible if row[6] == "USD" and customers[orders[row[1]][1]][2] == "South" and products[row[2]][2] == "Home"]
        return [answer([[amount(first)]], [revenue]), answer([[amount(second)]], [revenue])]
    if index == 13:
        return [answer([[row[1]] for row in products.values() if row[2] == category and row[0] != excluded], [("products.name", "text")])
                for category, excluded in (("Books", "P03"), ("Home", "P01"))]
    if index == 14:
        return [answer([[sum(row[4] < 0 and row[6] == "GBP" for row in lines)]], [count]),
                answer([[sum(row[4] >= 1 and row[6] == "USD" for row in lines)]], [count])]
    if index == 15:
        first = [row for row in eligible if row[3].startswith("2026-01")]
        second = [row for row in eligible if row[3].startswith("2026-02") and customers[orders[row[1]][1]][2] == "South"]
        return [answer(order_counts(selected, lambda row: orders[row[1]][1]), [("customers.id", "text"), order_count])
                for selected in (first, second)]
    raise ValueError("Case release không có oracle được đăng ký")
