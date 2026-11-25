"""Suite riêng bắt buộc có PostgreSQL demo cô lập; không skip khi thiếu cấu hình."""
import asyncio
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4
import psycopg
from tests.helpers.services import service_bundle
from insightagent.database.postgres.demo import apply_batch, apply_sample_batch_100
from insightagent.database.postgres.adapter import read_connection
from insightagent.domain.models import LiveError
from tests.helpers.services import source_service as SourceService
from insightagent.services.source_registry import load_sources
from insightagent.evidence.store import read_evidence
from insightagent.services.source_queries import source_lock
from insightagent.mcp.client import connect

REVENUE_SQL = "SELECT SUM(l.net_amount) AS value FROM retail.order_lines l JOIN retail.orders o ON l.order_id=o.id WHERE o.eligible=TRUE AND l.currency='GBP'"


class PostgresIntegrationTests(unittest.TestCase):
    # Bắt buộc nguồn demo được chỉ định riêng; catalog và evidence luôn ở thư mục tạm.
    def setUp(self):
        path = os.getenv("INSIGHTAGENT_TEST_SOURCES")
        if not path:
            self.fail("Cần INSIGHTAGENT_TEST_SOURCES từ backend/scripts/demo_database.py; không dùng .env")
        self.config_path = Path(path)
        self.config = load_sources(self.config_path)[0]
        if self.config.database != "retail_demo" or not (self.config_path.parent / "demo-state.json").is_file():
            self.fail("Chỉ cho phép PostgreSQL demo cô lập")
        self.temporary = TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.bundle = service_bundle(self.root)
        self.service = SourceService(self.root, self.bundle.catalog, [self.config])
        self.source_id = str(self.config.source_id)

    def tearDown(self):
        if hasattr(self, "bundle"):
            self.bundle.close()
            self.temporary.cleanup()

    # Lấy revision mới trước mỗi query; test schema đổi tự truyền revision cũ khi cần.
    def query(self, sql=REVENUE_SQL, **kwargs):
        context = self.service.context(self.source_id)
        return self.service.execute(self.source_id, sql, context.schema_revision, [t.name for t in context.tables], **kwargs)

    # Chỉ test tích hợp dùng quyền quản trị để tạo tình huống thay đổi/rollback trên demo.
    def admin(self):
        return psycopg.connect(host=self.config.host, port=self.config.port, dbname="retail_demo", user="postgres",
                               password=(self.config_path.parent / "admin.secret").read_text(), connect_timeout=3)

    def test_context_query_evidence_and_readonly_role(self):
        context = self.service.context(self.source_id)
        self.assertEqual(len(context.tables), 4)
        self.assertEqual(len(context.relationships), 3)
        result = self.query(metric="revenue")
        self.assertEqual(result.rows[0]["value"], "330.00")
        self.assertEqual(read_evidence(self.root, result.result_id)["artifact_sha256"], result.artifact_sha256)
        with self.assertRaises(LiveError):
            with read_connection(self.config) as connection:
                connection.execute("DELETE FROM retail.orders")
        with read_connection(self.config) as connection:
            permissions = connection.execute("SELECT has_table_privilege(current_user, 'retail.orders','INSERT'), has_table_privilege(current_user,'public.demo_batches','SELECT')").fetchone()
            self.assertEqual(permissions, (False, False))

    def test_limits_busy_and_tampered_evidence(self):
        result = self.query("SELECT id FROM retail.order_lines", row_limit=1)
        self.assertTrue(result.truncated)
        with source_lock(self.root, self.source_id), self.assertRaisesRegex(LiveError, "SOURCE_BUSY"):
            self.query()
        context = self.service.context(self.source_id)
        with self.assertRaisesRegex(LiveError, "SCHEMA_CHANGED"):
            self.service.execute(self.source_id, REVENUE_SQL, "b"*64, [t.name for t in context.tables])
        result_file = self.root / "results" / (result.result_id + ".json")
        body = json.loads(result_file.read_text()); body["rows"][0]["id"] = "changed"
        result_file.write_text(json.dumps(body))
        with self.assertRaisesRegex(LiveError, "RESULT_CHANGED"):
            read_evidence(self.root, result.result_id)
        limited = SourceService(self.root, self.bundle.catalog, [self.config], byte_limit=32)
        with self.assertRaisesRegex(LiveError, "RESULT_TOO_LARGE"):
            limited.execute(self.source_id, "SELECT id, name FROM retail.products", context.schema_revision, [t.name for t in context.tables])

    def test_live_change_rollback_and_batch_idempotency(self):
        old = self.query(metric="revenue")
        with self.admin() as connection:
            connection.execute("UPDATE retail.order_lines SET net_amount=net_amount+1 WHERE id='L01'")
            connection.rollback()
        self.assertEqual(self.query().rows, old.rows)
        try:
            with self.admin() as connection:
                self.assertTrue(apply_batch(connection))
                self.assertFalse(apply_batch(connection))
            self.assertEqual(self.query().rows[0]["value"], "355.00")
            self.assertEqual(read_evidence(self.root, old.result_id)["rows"], old.rows)
        finally:
            # Dọn đúng batch test vừa commit, giữ fixture ban đầu cho các test tiếp theo.
            with self.admin() as connection:
                connection.execute("DELETE FROM retail.order_lines WHERE id='L08'")
                connection.execute("DELETE FROM retail.orders WHERE id='O06'")
                connection.execute("DELETE FROM public.demo_batches WHERE id='day-03'")

    def test_sample_batch_atomic_and_idempotent(self):
        # Transaction ngoài được rollback: fixture benchmark không bị thay đổi.
        with self.admin() as connection:
            connection.execute("SELECT 1")
            try:
                self.assertTrue(apply_sample_batch_100(connection))
                self.assertFalse(apply_sample_batch_100(connection))
                self.assertEqual(connection.execute("SELECT count(*) FROM retail.order_lines").fetchone()[0], 107)
                self.assertEqual(connection.execute("SELECT count(*) FROM retail.orders").fetchone()[0], 45)
            finally:
                connection.rollback()
            # Cố ý trùng PK để kiểm cả marker và các bảng khác không bị ghi dở dang.
            connection.execute("INSERT INTO retail.customers VALUES ('S100-C-0001', 'collision', 'North')")
            try:
                with self.assertRaises(psycopg.errors.UniqueViolation):
                    apply_sample_batch_100(connection)
                self.assertEqual(connection.execute("SELECT count(*) FROM public.demo_batches WHERE id='samples-100-v1'").fetchone()[0], 0)
                self.assertEqual(connection.execute("SELECT count(*) FROM retail.products").fetchone()[0], 3)
            finally:
                connection.rollback()
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM retail.order_lines", metric="row_count").rows[0]["n"], 7)

    def test_real_server_timeout_and_schema_change(self):
        # pg_sleep chỉ trong probe hạ tầng đáng tin; policy Agent vẫn chặn hàm này.
        with self.assertRaisesRegex(LiveError, "QUERY_TIMEOUT"):
            with read_connection(self.config, timeout_ms=20) as connection:
                connection.execute("SELECT pg_sleep(0.2)")
        with self.admin() as connection:
            active = connection.execute("SELECT count(*) FROM pg_stat_activity WHERE application_name='insightagent-readonly' AND state='active'").fetchone()[0]
        self.assertEqual(active, 0)
        self.query()
        context = self.service.context(self.source_id)
        try:
            with self.admin() as connection:
                connection.execute("ALTER TABLE retail.products ADD COLUMN test_extra text")
            with self.assertRaisesRegex(LiveError, "SCHEMA_CHANGED"):
                self.service.execute(self.source_id, REVENUE_SQL, context.schema_revision, [t.name for t in context.tables])
        finally:
            # Đưa schema demo về trạng thái trước probe kể cả khi assertion thất bại.
            with self.admin() as connection:
                connection.execute("ALTER TABLE retail.products DROP COLUMN test_extra")

    def test_mcp_live_tools_and_evidence(self):
        async def scenario():
            async with connect(self.root, sources_config=self.config_path) as client:
                self.assertEqual(set(client.tools), {"list_source_tables", "get_source_context", "execute_source_sql"})
                catalog = (await client.call("list_source_tables", {"source_id": self.source_id}))["data"]
                context = (await client.call("get_source_context", {"source_id": self.source_id, "tables": catalog["tables"]}))["data"]
                result = (await client.call("execute_source_sql", {"source_id": self.source_id, "tables": catalog["tables"],
                    "schema_revision": context["schema_revision"], "sql": REVENUE_SQL, "metric": "revenue"}))["data"]
                self.assertEqual(read_evidence(self.root, result["result_id"])["rows"][0]["value"], "330.00")
        asyncio.run(scenario())

    def test_compiled_agent_plan_and_followup_use_real_mcp_evidence(self):
        from insightagent.agent.workflow import LocalAgent, TableSelection
        from insightagent.agent.planning import QueryPlanDraft
        class PlannedModel:
            # Chỉ mô phỏng output model; tool/service/worker/PostgreSQL đều chạy thật.
            def __init__(self):
                self.month = 0
            async def generate(self, request):
                kind, payload = request.output_type, request.payload
                if kind is TableSelection:
                    return TableSelection(tables=['retail.orders', 'retail.order_lines'])
                self.month += 1
                return QueryPlanDraft(metric='revenue', table='retail.order_lines', currency='GBP',
                    period_start=f'2026-0{self.month}-01', period_end=f'2026-0{self.month+1}-01')
        async def scenario():
            model = PlannedModel()
            async with connect(self.root, sources_config=self.config_path) as client:
                jan = await LocalAgent(model, client).run('Doanh thu GBP tháng 1/2026?', self.source_id, str(uuid4()))
                self.assertEqual(jan['status'], 'succeeded', jan)
                self.assertEqual(jan['result']['rows'], [{'value': '230.00'}])
                feb = await LocalAgent(model, client).run('Còn tháng 2/2026?', self.source_id, str(uuid4()), jan['confirmed'])
                self.assertEqual(feb['status'], 'succeeded', feb)
                self.assertEqual(feb['result']['rows'], [{'value': '100.00'}])
                self.assertNotEqual(jan['result']['result_id'], feb['result']['result_id'])
                self.assertEqual(read_evidence(self.root, jan['result']['result_id'])['rows'], [{'value': '230.00'}])
        asyncio.run(scenario())

    def test_compiled_period_boundary_currency_and_string_codes(self):
        from insightagent.agent.planning import QueryPlan, PlanFilter, compile_plan
        # Ghi edge case chỉ trên instance integration tạm và dọn đúng PK đã thêm.
        try:
            with self.admin() as connection:
                connection.execute("INSERT INTO retail.customers VALUES ('001',NULL,'Edge')")
                connection.execute("INSERT INTO retail.orders VALUES ('001','001','paid',true)")
                connection.execute("INSERT INTO retail.order_lines VALUES ('EDGE-JAN','001','P01','2026-01-31T23:59:59.999Z',0,7.25,'USD')")
                connection.execute("INSERT INTO retail.order_lines VALUES ('EDGE-FEB','001','P01','2026-02-01T00:00:00Z',0,17.25,'GBP')")
            context = self.service.context(self.source_id)
            plan = QueryPlan(status='ready', metric='revenue', table='retail.order_lines', currency='GBP',
                period_start='2026-01-01', period_end='2026-02-01')
            jan, tables = compile_plan(plan, context)
            result = self.service.execute(self.source_id, jan, context.schema_revision, tables, metric='revenue')
            self.assertEqual(result.rows, [{'value': '230.00'}])
            feb, tables = compile_plan(plan.model_copy(update={'period_start': '2026-02-01', 'period_end': '2026-03-01'}), context)
            result = self.service.execute(self.source_id, feb, context.schema_revision, tables, metric='revenue')
            self.assertEqual(result.rows, [{'value': '117.25'}])
            detail = QueryPlan(status='ready', metric='inspect', table='retail.customers', columns=['retail.customers.id','retail.customers.name'],
                filters=[PlanFilter(column='retail.customers.id', op='eq', value='001')])
            sql, tables = compile_plan(detail, context)
            codes = self.service.execute(self.source_id, sql, context.schema_revision, tables)
            self.assertEqual(codes.rows, [{'id': '001', 'name': None}])
            self.assertEqual(codes.column_types, ['25', '25'])
        finally:
            with self.admin() as connection:
                connection.execute("DELETE FROM retail.order_lines WHERE id IN ('EDGE-JAN','EDGE-FEB')")
                connection.execute("DELETE FROM retail.orders WHERE id='001'")
                connection.execute("DELETE FROM retail.customers WHERE id='001'")

    def test_default_plan_limit_does_not_hide_truncation(self):
        from insightagent.agent.planning import QueryPlan, compile_plan
        try:
            with self.admin() as connection:
                # Nạp batch trên instance thử nghiệm rồi hoàn nguyên đúng các PK mẫu.
                self.assertTrue(apply_sample_batch_100(connection))
            context = self.service.context(self.source_id)
            plan = QueryPlan(status='ready', metric='inspect', table='retail.order_lines', columns=['retail.order_lines.id'])
            sql, tables = compile_plan(plan, context)
            result = self.service.execute(self.source_id, sql, context.schema_revision, tables)
            self.assertEqual(len(result.rows), 100)
            self.assertTrue(result.truncated)
        finally:
            with self.admin() as connection:
                for table in ('order_lines', 'orders', 'products', 'customers'):
                    # Tên bảng là hằng của test, không phải giá trị do model cung cấp.
                    connection.execute(f"DELETE FROM retail.{table} WHERE id LIKE 'S100-%'")
                connection.execute("DELETE FROM public.demo_batches WHERE id='samples-100-v1'")
