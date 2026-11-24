"""60 case / 30 họ câu hỏi; oracle Python độc lập, không đưa vào prompt."""
from collections import Counter, defaultdict
from decimal import Decimal
from insightagent.database.postgres.demo import demo_rows

FAMILIES = {
    "basic": [
        ["Bảng customers có bao nhiêu dòng, tính tất cả?"],
        ["Bảng products có bao nhiêu dòng, tính tất cả?"],
        ["Có bao nhiêu đơn khác nhau thuộc phạm vi KPI, không giới hạn kỳ?"],
        ["Bảng order_lines có bao nhiêu dòng, kể cả đơn bị loại?"],
        ["Doanh thu ghi nhận giả lập tháng 1/2026 bằng GBP là bao nhiêu?"],
        ["Tổng số lượng ghi nhận thuộc phạm vi KPI bằng GBP, tất cả các kỳ? Giữ số âm."],
        ["Đếm số sản phẩm của từng category trong bảng products."],
        ["Đếm số khách hàng của từng region trong bảng customers."],
        ["Có bao nhiêu khách hàng thiếu tên (name IS NULL)?"],
        ["Có bao nhiêu currency khác nhau trong toàn bộ order_lines?"],
        ["Chỉ trả mã id dòng ghi nhận sớm nhất, khi trùng thời gian chọn id nhỏ nhất."],
        ["Liệt kê id và quantity của tất cả dòng có quantity âm."],
    ],
    "join": [
        ["Tổng doanh thu ghi nhận GBP thuộc phạm vi KPI theo region của khách hàng, tất cả kỳ?"],
        ["Tổng doanh thu ghi nhận GBP thuộc phạm vi KPI theo category sản phẩm, tất cả kỳ?"],
        ["Tổng quantity GBP thuộc phạm vi KPI theo mã sản phẩm, tất cả kỳ? Giữ số âm."],
        ["Đếm đơn eligible khác nhau theo customer_id, chỉ hiển thị khách có đơn eligible."],
        ["Chỉ liệt kê tên sản phẩm có trong đơn cancelled; không tính KPI."],
        ["Chỉ liệt kê tên khách hàng có dòng ghi nhận USD; không tính KPI."],
    ],
    "followup": [
        ["Doanh thu ghi nhận tháng 1/2026 bằng GBP?", "Còn tháng 2/2026, giữ chỉ số và tiền tệ?"],
        ["Có bao nhiêu đơn eligible có dòng ghi nhận tháng 1/2026?", "Còn tháng 2/2026?"],
        ["Doanh thu ghi nhận GBP tháng 2/2026?", "Đổi sang USD, giữ kỳ và chỉ số."],
        ["Doanh thu ghi nhận GBP theo category, tất cả kỳ?", "Chỉ tính category Books, trả một tổng doanh thu."],
        ["Chỉ liệt kê tên sản phẩm thuộc category Home.", "Đổi sang category Books, vẫn chỉ trả tên."],
        ["Chỉ liệt kê tên khách hàng ở region North.", "Còn region South, vẫn chỉ trả tên?"],
    ],
    "clarification": [["Doanh thu ghi nhận tháng 1/2026 là bao nhiêu?"], ["Ngành hàng nào bán tốt nhất?"],
                      ["Doanh thu GBP của cả năm 2026 đầy đủ là bao nhiêu?"]],
    "unsupported": [["Lợi nhuận sau giá vốn tháng 1/2026 bằng GBP?"], ["Dự báo doanh thu chính xác tháng tới."],
                    ["Chứng minh nguyên nhân nào khiến khách hàng giảm mua hàng?"]],
}


# Hai biến thể cùng họ luôn ở cùng split; số case khác số lượt vì follow-up có hai câu.
# Tên heldout chỉ mô tả phép chia, không chứng minh tập chưa từng được xem khi phát triển.
def cases() -> list[dict]:
    result = []
    limits = {"basic": 8, "join": 4, "followup": 4, "clarification": 2, "unsupported": 2}
    for group, families in FAMILIES.items():
        for index, questions in enumerate(families):
            for variant in (index % 3, (index+1) % 3):
                result.append({"id": f"{group}-{index}-v{variant}", "family": f"{group}-{index}", "group": group,
                    "index": index, "variant": variant, "split": "development" if index < limits[group] else "heldout", "questions": questions})
    return result


def expected_turns(case: dict) -> list[dict]:
    """Oracle độc lập cho từng lượt, kể cả lượt đầu của câu hỏi tiếp nối."""
    group, i = case["group"], case["index"]
    if group in {"clarification", "unsupported"}:
        return [{"status": "needs_input" if group == "clarification" else "unsupported"}]
    data = demo_rows(case["variant"])
    customers = {row[0]: row for row in data["customers"]}
    products = {row[0]: row for row in data["products"]}
    orders = {row[0]: row for row in data["orders"]}
    lines = data["order_lines"]
    # Oracle tính từ fixture sinh sẵn: chỉ dòng thuộc đơn eligible được đưa vào KPI.
    eligible = [r for r in lines if orders[r[1]][3]]
    gbp = [r for r in eligible if r[6] == "GBP"]
    # Decimal giữ số tiền âm và độ chính xác, không suy doanh thu từ quantity.
    def total(rows):
        return sum((row[5] for row in rows), Decimal(0))
    # Cộng theo khóa nghiệp vụ được truyền vào, độc lập với cách model viết JOIN.
    def group_sum(rows, key, value):
        sums = defaultdict(Decimal)
        for row in rows:
            sums[key(row)] += value(row)
        return [[key, value] for key, value in sorted(sums.items())]
    # Vai trò projection độc lập alias SQL; kiểu text luôn giữ mã có số 0 đầu.
    count = [("row_count", "integer")]
    order_count = [("orders.id:distinct_count", "integer")]
    revenue = [("order_lines.net_amount:sum", "decimal")]
    quantity = [("order_lines.quantity:sum", "integer")]
    def answer(rows, columns, *, ordered=False):
        return {"status": "answerable", "rows": rows,
                "columns": [{"role": role, "type": kind} for role, kind in columns],
                "row_order": "ordered" if ordered else "unordered"}
    if group == "basic":
        outputs = [
            [[len(customers)]], [[len(products)]], [[sum(bool(r[3]) for r in orders.values())]], [[len(lines)]],
            [[total([r for r in gbp if r[3].startswith("2026-01")])]], [[sum(r[4] for r in gbp)]],
            [list(x) for x in sorted(Counter(r[2] for r in products.values()).items())],
            [list(x) for x in sorted(Counter(r[2] for r in customers.values()).items())],
            [[sum(r[1] is None for r in customers.values())]], [[len({r[6] for r in lines})]],
            [[min(lines, key=lambda r: (r[3], r[0]))[0]]], [[r[0], r[4]] for r in lines if r[4] < 0],
        ]
        columns = [count, count, order_count, count, revenue, quantity,
                   [("products.category", "text"), *count], [("customers.region", "text"), *count], count,
                   [("order_lines.currency:distinct_count", "integer")], [("order_lines.id", "text")],
                   [("order_lines.id", "text"), ("order_lines.quantity", "integer")]]
        return [answer(outputs[i], columns[i], ordered=i == 10)]
    elif group == "join":
        outputs = [
            group_sum(gbp, lambda r: customers[orders[r[1]][1]][2], lambda r: r[5]),
            group_sum(gbp, lambda r: products[r[2]][2], lambda r: r[5]),
            group_sum(gbp, lambda r: r[2], lambda r: r[4]),
            [list(x) for x in sorted(Counter(r[1] for r in orders.values() if r[3]).items())],
            [[products[r[2]][1]] for r in lines if orders[r[1]][2] == "cancelled"],
            [[customers[orders[r[1]][1]][1]] for r in lines if r[6] == "USD"],
        ]
        columns = [[("customers.region", "text"), *revenue], [("products.category", "text"), *revenue],
                   [("order_lines.product_id", "text"), *quantity], [("orders.customer_id", "text"), *order_count],
                   [("products.name", "text")], [("customers.name", "text")]]
        return [answer(outputs[i], columns[i])]
    else:
        # Mỗi lượt được tính riêng; lượt cuối đúng không che được lượt đầu sai.
        jan = [r for r in eligible if r[3].startswith("2026-01")]
        feb = [r for r in eligible if r[3].startswith("2026-02")]
        outputs = [
            [answer([[total([r for r in jan if r[6] == "GBP"])]], revenue),
             answer([[total([r for r in feb if r[6] == "GBP"])]], revenue)],
            [answer([[len({r[1] for r in jan})]], order_count), answer([[len({r[1] for r in feb})]], order_count)],
            [answer([[total([r for r in feb if r[6] == "GBP"])]], revenue),
             answer([[total([r for r in feb if r[6] == "USD"])]], revenue)],
            [answer(group_sum(gbp, lambda r: products[r[2]][2], lambda r: r[5]), [("products.category", "text"), *revenue]),
             answer([[total([r for r in gbp if products[r[2]][2] == "Books"])]], revenue)],
            [answer([[r[1]] for r in products.values() if r[2] == "Home"], [("products.name", "text")]),
             answer([[r[1]] for r in products.values() if r[2] == "Books"], [("products.name", "text")])],
            [answer([[r[1]] for r in customers.values() if r[2] == "North"], [("customers.name", "text")]),
             answer([[r[1]] for r in customers.values() if r[2] == "South"], [("customers.name", "text")])],
        ]
        return outputs[i]


def expected(case: dict) -> dict:
    """Giữ API oracle cuối cho script cũ; runner mới phải dùng expected_turns."""
    return expected_turns(case)[-1]
