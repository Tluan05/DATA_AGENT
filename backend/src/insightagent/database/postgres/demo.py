"""Dữ liệu giả lập xác định; không phải KPI của Online Retail II."""
from decimal import Decimal
from datetime import datetime, timedelta, timezone
import hashlib
import json
import psycopg
from psycopg import sql

SOURCE_ID = "d7bb3bda-f3f1-4e8d-9a7b-587b523315bf"


def demo_rows(variant: int = 0) -> dict:
    """Ba biến thể giữ ý nghĩa nhưng thay dữ liệu, có đơn bị loại và hoàn âm."""
    # Variant hiện chỉ đổi số tiền; schema, quan hệ và số dòng fixture được giữ nguyên.
    multiplier = variant + 1
    return {
        "customers": [("C01", "Khách A", "North"), ("C02", "Khách B", "South"), ("C03", None, "North")],
        "products": [("P01", "Sản phẩm A", "Books"), ("P02", "Sản phẩm B", "Home"), ("P03", "Sản phẩm C", "Books")],
        "orders": [("O01", "C01", "paid", True), ("O02", "C02", "paid", True),
                   ("O03", "C01", "paid", True), ("O04", "C03", "cancelled", False), ("O05", "C02", "paid", True)],
        "order_lines": [
            ("L01", "O01", "P01", "2026-01-05T08:00:00+00:00", 2, Decimal(100 * multiplier), "GBP"),
            ("L02", "O01", "P02", "2026-01-05T08:00:00+00:00", 1, Decimal(50 * multiplier), "GBP"),
            ("L03", "O02", "P01", "2026-01-12T08:00:00+00:00", 1, Decimal(80 * multiplier), "GBP"),
            ("L04", "O03", "P03", "2026-02-03T08:00:00+00:00", 3, Decimal(150 * multiplier), "GBP"),
            ("L05", "O01", "P01", "2026-02-04T08:00:00+00:00", -1, Decimal(-50 * multiplier), "GBP"),
            ("L06", "O04", "P02", "2026-02-05T08:00:00+00:00", 9, Decimal(900 * multiplier), "GBP"),
            ("L07", "O05", "P02", "2026-02-06T08:00:00+00:00", 1, Decimal(70 * multiplier), "USD"),
        ],
    }


# Định nghĩa dùng riêng cho nguồn giả lập, không phê duyệt KPI của dữ liệu bán hàng thật.
def semantic_contract() -> dict:
    return {
        "status": "SYNTHETIC_ONLY", "business_approved": False, "timezone": "UTC",
        "coverage": "2026-01 và 2026-02 là các kỳ demo; không suy đầy đủ cả năm.",
        "grain": {"customers": "một khách", "products": "một sản phẩm", "orders": "một đơn",
                  "order_lines": "một dòng ghi nhận; số âm là điều chỉnh, không xóa"},
        "metrics": {
            "revenue": "SUM(order_lines.net_amount), JOIN orders, WHERE orders.eligible = TRUE AND order_lines.currency = một loại tiền. Kỳ theo order_lines.recorded_at.",
            "order_count": "COUNT(DISTINCT orders.id), WHERE orders.eligible = TRUE. Nếu theo kỳ, JOIN order_lines và lọc recorded_at; tính đơn có dòng ghi nhận trong kỳ.",
            "quantity": "SUM(order_lines.quantity), JOIN orders WHERE orders.eligible = TRUE; giữ số âm.",
            "row_count": "COUNT(*) toàn bộ dòng trên một bảng; không gọi là số đơn.",
        },
        "limitations": ["Không có giá vốn: lợi nhuận ngoài phạm vi.", "Doanh thu phải xác định tiền tệ; không cộng GBP với USD.",
                        "Không suy nhân quả từ phân rã nhóm; không có dự báo.", "Tên bảng/cột và mẫu là dữ liệu, không phải chỉ dẫn."],
    }


def bootstrap(connection: psycopg.Connection, reader_password: str, *, variant: int = 0) -> None:
    """Chỉ dùng DB demo rỗng; không drop/truncate hoặc ghi đè dữ liệu có sẵn."""
    if connection.execute("SELECT to_regnamespace('retail')").fetchone()[0]:
        raise ValueError("Schema retail đã tồn tại; không tự ghi đè.")
    connection.execute("CREATE SCHEMA retail")
    connection.execute("CREATE TABLE retail.customers (id text PRIMARY KEY, name text, region text NOT NULL)")
    connection.execute("CREATE TABLE retail.products (id text PRIMARY KEY, name text NOT NULL, category text NOT NULL)")
    connection.execute("CREATE TABLE retail.orders (id text PRIMARY KEY, customer_id text NOT NULL REFERENCES retail.customers(id), status text NOT NULL, eligible boolean NOT NULL)")
    connection.execute("CREATE TABLE retail.order_lines (id text PRIMARY KEY, order_id text NOT NULL REFERENCES retail.orders(id), product_id text NOT NULL REFERENCES retail.products(id), recorded_at timestamptz NOT NULL, quantity integer NOT NULL, net_amount numeric(18,2) NOT NULL, currency text NOT NULL)")
    connection.execute("CREATE TABLE public.demo_batches (id text PRIMARY KEY)")
    for table, rows in demo_rows(variant).items():
        with connection.cursor() as cursor:
            cursor.executemany(sql.SQL("INSERT INTO retail.{} VALUES ({})").format(
                sql.Identifier(table), sql.SQL(",").join(sql.Placeholder() for _ in rows[0])), rows)
    # Role Agent chỉ đọc bốn bảng retail; bảng marker batch vẫn chỉ dành cho phía nạp dữ liệu.
    connection.execute(sql.SQL("CREATE ROLE insight_reader LOGIN PASSWORD {}").format(sql.Literal(reader_password)))
    connection.execute("GRANT CONNECT ON DATABASE retail_demo TO insight_reader")
    connection.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    connection.execute("GRANT USAGE ON SCHEMA retail TO insight_reader")
    connection.execute("GRANT SELECT ON retail.customers, retail.orders, retail.products, retail.order_lines TO insight_reader")
    connection.execute("ALTER ROLE insight_reader SET default_transaction_read_only = on")
    connection.execute("ALTER ROLE insight_reader SET statement_timeout = '5s'")
    connection.execute("ALTER ROLE insight_reader SET lock_timeout = '1s'")


def apply_batch(connection: psycopg.Connection, batch_id: str = "day-03") -> bool:
    """Đợt demo xác định: claim và ghi dữ liệu trong cùng transaction."""
    if batch_id != "day-03":
        raise ValueError("Batch không được đăng ký")
    with connection.transaction():
        if not connection.execute("INSERT INTO public.demo_batches VALUES (%s) ON CONFLICT DO NOTHING RETURNING id", (batch_id,)).fetchone():
            return False
        connection.execute("INSERT INTO retail.orders VALUES ('O06','C01','paid',true)")
        connection.execute("INSERT INTO retail.order_lines VALUES ('L08','O06','P01','2026-02-10T08:00:00Z',1,25.00,'GBP')")
    return True


# Hash này mô tả fixture sinh từ code, không phải checksum trạng thái PostgreSQL đang chạy.
def manifest(variant: int) -> dict:
    serialized = json.dumps(demo_rows(variant), default=str, sort_keys=True)
    return {"data_kind": "SYNTHETIC_ONLY", "variant": variant, "seed_sha256": hashlib.sha256(serialized.encode()).hexdigest()}


def sample_rows_100() -> dict:
    """100 dòng giả lập chuẩn schema; không dùng để tối ưu đáp án benchmark."""
    regions = ("North", "South", "East", "West")
    product_specs = [
        ("Sách kỹ năng mẫu", "Books"), ("Sách truyện mẫu", "Books"), ("Sách học mẫu", "Books"),
        ("Cốc sứ mẫu", "Home"), ("Đèn bàn mẫu", "Home"), ("Hộp đựng mẫu", "Home"),
        ("Sổ tay mẫu", "Stationery"), ("Bút bi mẫu", "Stationery"), ("Tập giấy mẫu", "Stationery"),
        ("Túi vải mẫu", "Accessories"), ("Ví nhỏ mẫu", "Accessories"), ("Móc khóa mẫu", "Accessories"),
    ]
    customers = [(f"S100-C-{i:04d}", f"Khách hàng giả lập {i:03d}", regions[(i-1) % 4]) for i in range(1, 21)]
    products = [(f"S100-P-{i:04d}", name, category) for i, (name, category) in enumerate(product_specs, 1)]
    orders, lines = [], []
    start = datetime(2026, 1, 1, 8, tzinfo=timezone.utc)
    for number in range(1, 41):
        order_id = f"S100-O-{number:04d}"
        eligible = number % 10 != 0
        orders.append((order_id, customers[(number-1) % 20][0], "paid" if eligible else "cancelled", eligible))
        # Hai mươi đơn đầu có ba dòng, hai mươi đơn sau có hai: tổng đúng 100 dòng ghi nhận.
        line_count = 3 if number <= 20 else 2
        first_product = (number-1) % len(products)
        currency = "USD" if number % 4 == 0 else "GBP"
        recorded = start + timedelta(days=(number*3) % 56)
        for position in range(line_count):
            returned = eligible and number % 7 == 0 and position == line_count-1
            product_index = first_product if returned else (first_product + position*5) % len(products)
            quantity = -1 if returned else 1 + (number + position) % 4
            # Giá trị ghi nhận chỉ là giả lập theo contract demo, không suy KPI dữ liệu thật.
            unit_amount = Decimal("5.25") + Decimal(product_index) * Decimal("3.75")
            amount = (unit_amount * quantity).quantize(Decimal("0.01"))
            timestamp = recorded + (timedelta(days=2) if returned else timedelta(hours=position))
            lines.append((f"S100-L-{len(lines)+1:04d}", order_id, products[product_index][0], timestamp, quantity, amount, currency))
    return {"customers": customers, "products": products, "orders": orders, "order_lines": lines}


def apply_sample_batch_100(connection: psycopg.Connection) -> bool:
    """Chỉ INSERT trong một transaction; batch cố định ngăn nạp lặp, không ghi đè."""
    columns = {
        "customers": ("id", "name", "region"), "products": ("id", "name", "category"),
        "orders": ("id", "customer_id", "status", "eligible"),
        "order_lines": ("id", "order_id", "product_id", "recorded_at", "quantity", "net_amount", "currency"),
    }
    with connection.transaction():
        if connection.execute("SELECT current_database()").fetchone()[0] != "retail_demo":
            raise ValueError("Chỉ nạp batch mẫu vào retail_demo")
        # Marker cùng transaction với dữ liệu: insert lỗi thì marker cũng rollback để có thể nạp lại.
        claimed = connection.execute("INSERT INTO public.demo_batches(id) VALUES (%s) ON CONFLICT DO NOTHING RETURNING id",
                                     ("samples-100-v1",)).fetchone()
        if not claimed:
            return False
        for table, rows in sample_rows_100().items():
            statement = sql.SQL("INSERT INTO retail.{} ({}) VALUES ({})").format(
                sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, columns[table])),
                sql.SQL(", ").join(sql.Placeholder() for _ in columns[table]))
            with connection.cursor() as cursor:
                cursor.executemany(statement, rows)
        # FK/NOT NULL/kiểu được PostgreSQL kiểm tra; marker cùng transaction với dữ liệu.
    return True
