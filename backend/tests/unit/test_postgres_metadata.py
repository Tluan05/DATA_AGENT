"""Metadata theo lô giữ giới hạn nguồn và fingerprint, không cần socket DB."""
import hashlib
from types import SimpleNamespace
import unittest

from insightagent.database.postgres.connection import fetch_bounded, inspect_schema
from insightagent.core.canonical_json import canonical_json
from insightagent.database.source_config import SourceConfig
from insightagent.domain.models import AppError


class MetadataConnection:
    """Giả lập ba result set metadata; không thực thi query hoặc đọc secret."""
    def __init__(self):
        self.calls = []
        self.columns = [
            ("customers", "id", "text", "NO", None, None, None),
            ("customers", "balance", "numeric", "YES", 18, 2, None),
            ("orders", "id", "text", "NO", None, None, None),
            ("orders", "customer_id", "text", "NO", None, None, None),
            ("orders", "eligible", "boolean", "NO", None, None, None),
        ]
        self.rows = []

    def execute(self, sql, parameters):
        """Phân biệt query theo nguồn catalog để test chi phí và phạm vi metadata."""
        self.calls.append((sql, parameters))
        if "information_schema.columns" in sql:
            self.rows = self.columns
        elif "pg_catalog.pg_index" in sql:
            self.rows = [("customers", "id"), ("orders", "id")]
        else:
            self.rows = [("orders", "customer_id", "customers", "id", 1),
                         ("orders", "id", "outside", "id", 1),
                         ("orders", "id", "customers", "id", 2)]
        return self

    def fetchall(self):
        return self.rows


class MetadataTests(unittest.TestCase):
    def config(self) -> SourceConfig:
        return SourceConfig(source_id="66d949d0-2381-4a4e-8fd4-3f1801286abf", name="metadata-only",
            host="127.0.0.1", port=1, database="unused", user="unused", password_file="unused.secret",
            tables=["orders", "customers"])

    def test_three_round_trips_preserve_context_order_scope_and_revision(self):
        connection = MetadataConnection()
        config = self.config()
        context = inspect_schema(connection, config)
        self.assertEqual(len(connection.calls), 3)
        self.assertEqual([table.name for table in context.tables], ["retail.orders", "retail.customers"])
        self.assertEqual(context.tables[1].columns[1].data_type, "numeric(18,2)")
        self.assertTrue(context.tables[1].columns[1].nullable)
        self.assertEqual(len(context.relationships), 1)
        self.assertEqual(context.relationships[0].column, "customer_id")
        self.assertNotIn("outside", context.model_dump_json())
        # Payload fingerprint vẫn giữ format trước tối ưu; không thêm counts/data vào revision.
        expected = {"source_id": str(config.source_id), "tables": [
            {"name": "retail.orders", "columns": [
                {"name": "id", "data_type": "text", "nullable": False},
                {"name": "customer_id", "data_type": "text", "nullable": False},
                {"name": "eligible", "data_type": "boolean", "nullable": False}], "primary_key": ["id"]},
            {"name": "retail.customers", "columns": [
                {"name": "id", "data_type": "text", "nullable": False},
                {"name": "balance", "data_type": "numeric(18,2)", "nullable": True}], "primary_key": ["id"]}],
            "relationships": [{"table": "retail.orders", "column": "customer_id", "target_table": "retail.customers", "target_column": "id"}],
            "semantic_version": "unmapped", "semantics": {"status": "UNMAPPED", "business_approved": False}}
        self.assertEqual(context.schema_revision, hashlib.sha256(canonical_json(expected)).hexdigest())
        for sql, parameters in connection.calls:
            self.assertIn("ANY(%s)", sql)
            self.assertIn(config.tables, parameters)
        connection.columns[1] = ("customers", "balance", "numeric", "YES", 19, 2, None)
        self.assertNotEqual(inspect_schema(connection, config).schema_revision, context.schema_revision)

    def test_missing_table_does_not_return_partial_context(self):
        connection = MetadataConnection()
        connection.columns = [row for row in connection.columns if row[0] != "orders"]
        with self.assertRaisesRegex(AppError, "SOURCE_PERMISSION"):
            inspect_schema(connection, self.config())


class FakeResultCursor:
    """Server cursor giả: tôn trọng LIMIT trong SQL bọc, trả dòng theo lô fetchmany."""
    def __init__(self, rows):
        self.rows, self.position = rows, 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql):
        self.rows = self.rows[:int(sql.rsplit("LIMIT", 1)[1])]
        self.description = [SimpleNamespace(name="note", type_code=25)]

    def fetchmany(self, size):
        batch = self.rows[self.position:self.position + size]
        self.position += len(batch)
        return batch


class BoundedFetchTests(unittest.TestCase):
    def fetch(self, rows, row_limit, byte_limit):
        cursor = FakeResultCursor(rows)
        return fetch_bounded(SimpleNamespace(cursor=lambda name: cursor), "SELECT note FROM t", row_limit, byte_limit)

    def test_truncation_sentinel_is_not_charged_to_byte_budget(self):
        # Code review #7: dòng thứ row_limit+1 chỉ báo bị cắt, không được làm kết quả vừa ngân sách thành lỗi.
        rows = [("a",), ("x" * 5000,)]
        result = self.fetch(rows, row_limit=1, byte_limit=200)
        self.assertEqual((result["rows"], result["truncated"]), ([{"note": "a"}], True))
        with self.assertRaisesRegex(AppError, "RESULT_TOO_LARGE"):
            self.fetch(rows, row_limit=2, byte_limit=200)
        many = [(str(index),) for index in range(120)]
        result = self.fetch(many, row_limit=100, byte_limit=10_000)
        self.assertEqual((len(result["rows"]), result["truncated"]), (100, True))
        self.assertFalse(self.fetch(many[:100], row_limit=100, byte_limit=10_000)["truncated"])
