import unittest
from insightagent.database.postgres.policy import validate_live_sql
from insightagent.domain.models import LiveError
from tests.helpers.live import context, REVENUE_SQL


class LivePolicyTests(unittest.TestCase):
    def test_approved_join_and_negative_adjustments_preserved(self):
        sql = validate_live_sql(REVENUE_SQL, context(), "revenue")
        self.assertIn("SUM(l.net_amount)", sql)
        self.assertNotIn("ABS", sql)

    def test_rejects_unsafe_relations_and_functions(self):
        bad = ["DROP TABLE retail.orders", "SELECT * FROM retail.orders", "SELECT id FROM retail.orders; SELECT id FROM retail.products",
               "SELECT pg_sleep(1) FROM retail.orders", "SELECT set_config('x','y',false) FROM retail.orders",
               "SELECT id INTO x FROM retail.orders", "SELECT id FROM retail.orders FOR UPDATE",
               "SELECT usename FROM pg_catalog.pg_user", "SELECT x.id FROM (SELECT id FROM retail.orders) x",
               "WITH x AS (SELECT id FROM retail.orders) SELECT id FROM x",
               "SELECT o.id FROM retail.orders o CROSS JOIN retail.products p",
               "SELECT o.id FROM retail.orders o JOIN retail.products p ON o.id=p.id",
               "SELECT ROW_NUMBER() OVER () FROM retail.orders", "SELECT public.fn() FROM retail.orders",
               "SELECT id OPERATOR(public.||) id FROM retail.orders", "SELECT COUNT(*) FROM ONLY retail.orders",
               "SELECT id FROM retail.orders TABLESAMPLE SYSTEM (10)"]
        for sql in bad:
            with self.subTest(sql=sql), self.assertRaises(LiveError):
                validate_live_sql(sql, context())

    def test_comments_cannot_smuggle_sql_into_normalized_output(self):
        """Comment chứa `*/` không được sống lại thành SQL khi policy sinh lại text.

        Policy kiểm AST nhưng worker chạy text đã chuẩn hóa; nếu comment được ghi lại
        mà không escape, `-- x */ UNION ...` thành SQL thật. Kiểm cả hai lượt kiểm
        (process cha rồi worker) vì comment lồng của PostgreSQL cần hai bước.
        """
        smuggled = [
            "SELECT c.id FROM retail.customers c -- x */ -- y */ UNION ALL SELECT usename FROM pg_catalog.pg_user /* /*",
            "SELECT c.id FROM retail.customers c -- x */ UNION ALL SELECT usename FROM pg_catalog.pg_user /*",
            "SELECT c.id /* a */ FROM retail.customers c",
        ]
        for sql in smuggled:
            with self.subTest(sql=sql):
                first = validate_live_sql(sql, context())
                second = validate_live_sql(first, context())
                for normalized in (first, second):
                    self.assertNotIn("/*", normalized)
                    self.assertNotIn("--", normalized)
                    self.assertNotIn("UNION", normalized.upper())
                    self.assertNotIn("pg_catalog", normalized)
                # Chuẩn hóa ổn định: kiểm lại lần hai không đổi text sẽ chạy.
                self.assertEqual(first, second)

    def test_metric_guards_cannot_be_bypassed_by_or(self):
        for replacement in ["o.eligible=FALSE", "o.eligible=TRUE OR TRUE", "NOT o.eligible=TRUE"]:
            with self.subTest(replacement=replacement), self.assertRaises(LiveError):
                validate_live_sql(REVENUE_SQL.replace("o.eligible=TRUE", replacement), context(), "revenue")
        with self.assertRaisesRegex(LiveError, "METRIC_POLICY"):
            validate_live_sql(REVENUE_SQL.replace(" AND l.currency='GBP'", ""), context(), "revenue")

    def test_order_count_requires_distinct_and_unknown_semantics_stop(self):
        with self.assertRaisesRegex(LiveError, "METRIC_POLICY"):
            validate_live_sql("SELECT COUNT(*) FROM retail.orders o WHERE o.eligible=TRUE", context(), "order_count")
        validate_live_sql("SELECT COUNT(DISTINCT o.id) FROM retail.orders o WHERE o.eligible=TRUE", context(), "order_count")
        unknown = context(); unknown.semantics = {"status": "UNMAPPED"}
        with self.assertRaisesRegex(LiveError, "METRIC_UNMAPPED"):
            validate_live_sql(REVENUE_SQL, unknown, "revenue")
        # Nguồn chưa bật KPI không biết cột nào là tiền/số lượng đã duyệt: mọi SUM/AVG bị chặn kể cả
        # khi gắn nhãn inspect; đếm/MIN/MAX vẫn đọc được.
        for sql in ("SELECT SUM(p.id) AS value FROM retail.products p", "SELECT AVG(l.quantity) FROM retail.order_lines l"):
            with self.subTest(sql=sql), self.assertRaisesRegex(LiveError, "METRIC_UNMAPPED"):
                validate_live_sql(sql, unknown, "inspect")
        validate_live_sql("SELECT COUNT(*) AS value FROM retail.products p", unknown, "row_count")
        # Hợp đồng lệch semantic_version đã đăng ký thì không được dùng.
        mismatched = context(); mismatched.semantic_version = "retail-demo-v0"
        with self.assertRaisesRegex(LiveError, "METRIC_UNMAPPED"):
            validate_live_sql(REVENUE_SQL, mismatched, "revenue")

    def test_columns_and_aliases_checked(self):
        for sql in ["SELECT missing FROM retail.orders", "SELECT z.id FROM retail.orders o", "SELECT id FROM retail.orders o JOIN retail.order_lines l ON o.id=l.order_id"]:
            with self.assertRaisesRegex(LiveError, "SQL_COLUMN"):
                validate_live_sql(sql, context())
