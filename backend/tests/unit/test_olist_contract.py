"""Hợp đồng Olist (olist-v2) trên context dựng từ spec warehouse: KPI bị khóa, nhãn không chồng nhau, grounding an toàn.

Không gọi model hay database; kế hoạch được viết tay như output model để kiểm grounding/compiler/policy.
"""
import asyncio
import re
import unittest

from insightagent.agent.planning import PlanFilter, QueryPlan, compile_plan, ground_plan, planning_bounds
from insightagent.agent.planning.grammar import (expected_base, expected_count_distinct, expected_metric, filter_columns,
                                                 requested_groups)
from insightagent.agent.workflow import LocalAgent
from insightagent.database.postgres.policy import validate_sql
from insightagent.domain.errors import AppError
from insightagent.domain.semantics import contract_from
from tests.helpers.contexts import olist_context


class OlistContractTests(unittest.TestCase):
    def setUp(self):
        self.context = olist_context()
        self.contract = contract_from(self.context.semantics)

    def ground(self, question, **plan):
        return ground_plan(QueryPlan(status="ready", **plan), question, {}, self.context)

    def test_kpis_are_defined_but_locked(self):
        self.assertTrue(self.contract.mapped)
        self.assertFalse(self.contract.kpi_enabled)
        self.assertEqual(self.contract.metric_names(), ["inspect", "row_count"])
        for question, metric in (("Doanh thu tháng 1/2018 là bao nhiêu?", "revenue"),
                                 ("Có bao nhiêu khách hàng?", "customer_count"),
                                 ("Có bao nhiêu đơn hợp lệ?", "order_count")):
            with self.subTest(question=question):
                self.assertEqual(expected_metric(question, {}, self.contract), metric)
                self.assertTrue(self.contract.locked_metric(metric))
                self.assertIn("chưa được phê duyệt", self.contract.locked_metric_message(metric))
        # Policy chặn mọi SUM trên nguồn chưa bật KPI, kể cả gắn nhãn inspect.
        for metric in ("revenue", "inspect"):
            with self.subTest(metric=metric), self.assertRaisesRegex(AppError, "METRIC_UNMAPPED"):
                validate_sql("SELECT SUM(i.price) AS value FROM olist.order_items i", self.context, metric)

    def test_labels_do_not_collide_after_removing_accents(self):
        """Nhãn bắt đầu bằng "bang" khớp cả "bảng"/"bằng" ("tiểu bang" thì an toàn); nhãn trùng giữa hai
        cột làm grounding đòi cả hai cột."""
        labels = [label for spec in self.contract.fields.values() for label in spec.labels]
        self.assertEqual(len(labels), len(set(labels)))
        everything = labels + [label for spec in self.contract.entities.values() for label in spec.labels]
        self.assertFalse([label for label in everything if re.match(r"bang(?!\w)", label)])

    def test_locked_kpi_asks_back_without_calling_model(self):
        class NoModel:
            async def generate(self, request):
                raise AssertionError("KPI chưa duyệt không được gọi model")

        class Catalog:
            def __init__(self, context):
                self.context, self.calls = context, []

            async def call(self, name, arguments):
                self.calls.append(name)
                return {"data": {"source_id": self.context.source_id, "tables": [t.name for t in self.context.tables],
                                 "semantic_version": self.context.semantic_version, "semantics": self.context.semantics}, "call_id": "c"}
        client = Catalog(self.context)
        outcome = asyncio.run(LocalAgent(NoModel(), client).run("Doanh thu tháng 1/2018 là bao nhiêu?",
                                                                self.context.source_id, "run-1"))
        self.assertEqual((outcome["status"], outcome["llm_calls"]), ("needs_input", 0))
        self.assertIn("Doanh thu", outcome["answer"])
        self.assertEqual(client.calls, ["list_source_tables"])

    def test_lowercase_values_are_required_filters(self):
        """"thanh toán bằng boleto": model bỏ điều kiện thì hỏi lại, không trả số của toàn bảng."""
        question = "Có bao nhiêu thanh toán bằng boleto?"
        with self.assertRaisesRegex(AppError, "PLAN_NEEDS_INPUT"):
            self.ground(question, metric="row_count", table="olist.order_payments")
        plan = self.ground(question, metric="row_count", table="olist.order_payments",
                           filters=[PlanFilter(column="olist.order_payments.payment_type", op="eq", value="boleto")])
        self.assertIn("'boleto'", compile_plan(plan, self.context)[0])
        with self.assertRaisesRegex(AppError, "beleza_saude"):
            self.ground("Có bao nhiêu sản phẩm beleza_saude?", metric="row_count", table="olist.products")

    def test_subject_specific_labels(self):
        """"giá" không khớp trong "đánh giá"; thành phố/tiểu bang thuộc bảng được hỏi."""
        question = "Có bao nhiêu đánh giá có điểm đánh giá 1?"
        plan = self.ground(question, metric="row_count", table="olist.order_reviews",
                           filters=[PlanFilter(column="olist.order_reviews.review_score", op="eq", value="1")])
        self.assertEqual(plan.status, "ready")
        self.assertEqual(requested_groups("Số người bán theo tiểu bang", "olist.sellers", self.context),
                         {"olist.sellers.seller_state"})
        self.assertEqual(requested_groups("Số sản phẩm theo ngành hàng", "olist.products", self.context),
                         {"olist.products.product_category_name"})
        sellers = self.ground("Có bao nhiêu người bán ở tiểu bang SP?", metric="row_count", table="olist.sellers",
                              filters=[PlanFilter(column="olist.sellers.seller_state", op="eq", value="SP")])
        self.assertEqual(sellers.status, "ready")

    def test_schema_helpers_pin_values_grounding_accepts(self):
        """Cột lọc không gồm cột thời gian khi chỉ nêu kỳ; "khác nhau" ghim đúng cột được hỏi."""
        question = "Liệt kê mã đơn hàng đã hủy tháng 9/2018"
        columns = filter_columns(question, {}, "olist.orders", self.context, "inspect")
        self.assertIn("olist.orders.order_status", columns)
        self.assertNotIn("olist.orders.order_purchase_timestamp", columns)
        distinct = "Có bao nhiêu thành phố khác nhau của khách hàng?"
        self.assertEqual(expected_base(distinct, {}, self.contract), "customers")
        self.assertEqual(expected_count_distinct(distinct, {}, "olist.customers", self.context, "row_count"),
                         ["olist.customers.customer_city"])
        self.assertEqual(expected_count_distinct("Có bao nhiêu người bán?", {}, "olist.sellers", self.context, "row_count"),
                         [None])
        self.assertFalse(planning_bounds("Có bao nhiêu người bán?", {}, self.context)["filters"])

    def test_period_filters_purchase_time_and_unsupported_concepts(self):
        plan = self.ground("Số đơn hàng tháng 1/2018", metric="row_count", table="olist.orders",
                           period_start="2018-01-01", period_end="2018-02-01")
        sql, _ = compile_plan(plan, self.context)
        self.assertIn('"order_purchase_timestamp" >= \'2018-01-01\'', sql)
        unsupported = self.ground("Điểm đánh giá trung bình là bao nhiêu?", metric="row_count", table="olist.order_reviews")
        self.assertEqual(unsupported.status, "unsupported")
        with self.assertRaisesRegex(AppError, "tiền tệ"):
            self.ground("Có bao nhiêu dòng hàng USD?", metric="row_count", table="olist.order_items")


class OlistReviewRegressionTests(unittest.TestCase):
    """Tái hiện các phát hiện review của olist-v1: câu hỏi từng ra số sai hoặc làm run thất bại."""

    def setUp(self):
        self.context = olist_context()

    def ground(self, question, **plan):
        return ground_plan(QueryPlan(status="ready", **plan), question, {}, self.context)

    def assert_asks_back(self, question, pattern="PLAN_NEEDS_INPUT", **plan):
        with self.subTest(question=question), self.assertRaisesRegex(AppError, pattern):
            self.ground(question, **plan)

    def test_late_or_failed_delivery_is_not_counted_as_delivered(self):
        """Trước đây "giao thất bại/trễ" khớp cụm "đơn giao" và trả số đơn đã giao."""
        delivered = [PlanFilter(column="olist.orders.order_status", op="eq", value="delivered")]
        for question in ("Có bao nhiêu đơn hàng giao thất bại?", "Có bao nhiêu đơn hàng giao trễ?",
                         "Có bao nhiêu đơn đã giao trễ hạn?"):
            with self.subTest(question=question):
                plan = self.ground(question, metric="row_count", table="olist.orders", filters=delivered)
                self.assertEqual(plan.status, "unsupported")
        plan = self.ground("Có bao nhiêu đơn hàng đã giao?", metric="row_count", table="olist.orders", filters=delivered)
        self.assertIn("'delivered'", compile_plan(plan, self.context)[0])

    def test_two_values_on_one_column_ask_back(self):
        """Trước đây chỉ giữ giá trị đầu: "boleto và voucher" chỉ đếm boleto."""
        self.assert_asks_back("Có bao nhiêu thanh toán boleto và voucher?", "nhiều giá trị", metric="row_count",
                              table="olist.order_payments",
                              filters=[PlanFilter(column="olist.order_payments.payment_type", op="eq", value="boleto")])
        self.assert_asks_back("Có bao nhiêu đơn hàng đã giao và đã hủy?", "nhiều giá trị", metric="row_count",
                              table="olist.orders",
                              filters=[PlanFilter(column="olist.orders.order_status", op="eq", value="delivered")])

    def test_star_ratings_are_filters_not_whole_table(self):
        """Trước đây "5 sao", "điểm 5", "chưa giao" ra COUNT(*) của cả bảng."""
        five = [PlanFilter(column="olist.order_reviews.review_score", op="eq", value="5")]
        for question in ("Có bao nhiêu đánh giá 5 sao?", "Có bao nhiêu đánh giá điểm 5?"):
            with self.subTest(question=question):
                self.assertTrue(planning_bounds(question, {}, self.context)["filters"])
                plan = self.ground(question, metric="row_count", table="olist.order_reviews", filters=five)
                self.assertIn("\"review_score\" = '5'", compile_plan(plan, self.context)[0])
            self.assert_asks_back(question, metric="row_count", table="olist.order_reviews")
        # So sánh chưa có cụm cố định: số 4 còn thừa trong câu nên hỏi lại, không đếm cả bảng.
        self.assert_asks_back("Có bao nhiêu đánh giá từ 4 sao trở lên?", r"\(4\)", metric="row_count",
                              table="olist.order_reviews")
        self.assert_asks_back("Có bao nhiêu đánh giá 4,5 sao?", metric="row_count", table="olist.order_reviews",
                              filters=five)
        self.assert_asks_back("Có bao nhiêu đơn hàng chưa giao?", "Phủ định", metric="row_count", table="olist.orders")

    def test_old_contract_still_asks_back_for_star_counts(self):
        """Cấu hình cũ ghim olist-v1 không có cụm sao; lưới an toàn số vẫn chặn đếm cả bảng."""
        old = olist_context("olist-v1")
        with self.assertRaisesRegex(AppError, r"\(5\)"):
            ground_plan(QueryPlan(status="ready", metric="row_count", table="olist.order_reviews"),
                        "Có bao nhiêu đánh giá 5 sao?", {}, old)

    def test_unique_customer_code_is_not_per_order_code(self):
        """Nhãn "mã khách hàng" nằm trong "mã khách hàng duy nhất"; "duy nhất" không phải yêu cầu sắp xếp."""
        question = "Có bao nhiêu mã khách hàng duy nhất?"
        self.assertEqual(expected_count_distinct(question, {}, "olist.customers", self.context, "row_count"),
                         ["olist.customers.customer_unique_id"])
        self.assertFalse(planning_bounds(question, {}, self.context)["order_by"])
        plan = self.ground(question, metric="row_count", table="olist.customers",
                           count_distinct="olist.customers.customer_unique_id")
        self.assertIn('COUNT(DISTINCT "t0"."customer_unique_id")', compile_plan(plan, self.context)[0])
        self.assert_asks_back(question, metric="row_count", table="olist.customers",
                              count_distinct="olist.customers.customer_id")
        self.assertEqual(requested_groups("Số khách hàng theo mã khách hàng duy nhất", "olist.customers", self.context),
                         {"olist.customers.customer_unique_id"})

    def test_row_count_that_needs_join_asks_back(self):
        """Trước đây grounding nhận kế hoạch cần JOIN rồi compiler báo METRIC_POLICY, run thất bại."""
        cases = (("Có bao nhiêu thanh toán của đơn đã giao?", dict(
                     table="olist.order_payments",
                     filters=[PlanFilter(column="olist.orders.order_status", op="eq", value="delivered")])),
                 ("Số dòng hàng tháng 1/2018", dict(table="olist.order_items", period_start="2018-01-01",
                                                    period_end="2018-02-01")),
                 ("Số đơn hàng theo tiểu bang khách hàng", dict(table="olist.orders",
                                                                group_by=["olist.customers.customer_state"])))
        for question, plan in cases:
            self.assert_asks_back(question, "Đếm dòng chỉ chạy trên một bảng", metric="row_count", **plan)

    def test_listing_count_is_a_row_limit(self):
        """"Liệt kê 5 mã người bán": 5 là giới hạn dòng, không phải giá trị chưa dùng; năm không thành limit."""
        question = "Liệt kê 5 mã người bán"
        plan = self.ground(question, metric="inspect", table="olist.sellers", columns=["olist.sellers.seller_id"], limit=5)
        self.assertIn("LIMIT 5", compile_plan(plan, self.context)[0])
        self.assert_asks_back(question, "Giới hạn số dòng", metric="inspect", table="olist.sellers",
                              columns=["olist.sellers.seller_id"])
        from insightagent.agent.planning.grammar import LIMIT_REQUEST
        self.assertIsNone(LIMIT_REQUEST.search("liet ke ma don hang 2018-01-01"))
        self.assertIsNone(LIMIT_REQUEST.search("lay 1/2018"))

    def test_safety_net_hint_does_not_name_an_unrelated_column(self):
        """Trước đây gợi ý "product_category_name = Paulo" cho câu hỏi về thành phố."""
        with self.assertRaises(AppError) as caught:
            self.ground("Có bao nhiêu người bán ở São Paulo?", metric="row_count", table="olist.sellers")
        self.assertIn("Paulo", caught.exception.message)
        self.assertNotIn("product_category_name", caught.exception.message)


class OlistAgentTests(unittest.TestCase):
    """Workflow trên danh mục 8 bảng của Olist với model/tool giả; không gọi model thật."""

    class Client:
        def __init__(self, context):
            self.context, self.calls = context, []

        async def call(self, name, arguments):
            self.calls.append((name, arguments))
            if name == "list_source_tables":
                data = {"source_id": self.context.source_id, "tables": [t.name for t in self.context.tables],
                        "semantic_version": self.context.semantic_version, "semantics": self.context.semantics}
            elif name == "get_source_context":
                data = self.context.model_copy(deep=True)
                data.restrict_to(arguments["tables"])
                data = data.model_dump()
            else:
                raise AssertionError("Test không chạy truy vấn")
            return {"data": data, "call_id": "c"}

    class Model:
        def __init__(self, tables=None, plan=None):
            self.tables, self.plan, self.kinds = tables, plan, []

        async def generate(self, request):
            from insightagent.agent.planning import QueryPlanDraft
            from insightagent.agent.planning.plan import TableSelection
            self.kinds.append(request.output_type.__name__)
            if request.output_type is TableSelection and self.tables:
                return TableSelection(tables=self.tables)
            if request.output_type is QueryPlanDraft and self.plan:
                return QueryPlanDraft.model_validate(self.plan)
            raise AssertionError("Không được gọi model ở bước này")

    def run_agent(self, question, model, *, baseline=False):
        context = olist_context()
        client = self.Client(context)
        outcome = asyncio.run(LocalAgent(model, client, baseline=baseline).run(question, context.source_id, "run-1"))
        return outcome, [name for name, _ in client.calls], client

    def test_unsupported_concept_wins_over_locked_kpi(self):
        """Trước đây "doanh thu trung bình" nhận lời nhắc KPI chưa duyệt thay vì ngoài phạm vi."""
        outcome, calls, _ = self.run_agent("Doanh thu trung bình tháng 1/2018 là bao nhiêu?", self.Model())
        self.assertEqual((outcome["status"], outcome["llm_calls"]), ("succeeded", 0))
        self.assertIn("trung bình", outcome["answer"])
        self.assertNotIn("phê duyệt", outcome["answer"])
        self.assertEqual(calls, ["list_source_tables"])

    def test_baseline_rejects_catalog_larger_than_context_limit(self):
        """Trước đây baseline gửi cả 8 bảng vào get_source_context và bị từ chối giữa chừng."""
        outcome, calls, _ = self.run_agent("Có bao nhiêu người bán?", self.Model(), baseline=True)
        self.assertEqual((outcome["status"], outcome["error"]["code"]), ("failed", "TABLE_NOT_ALLOWED"))
        self.assertEqual(calls, ["list_source_tables"])

    def test_missing_base_table_is_not_added_as_fifth_table(self):
        """Model chọn đủ 4 bảng nhưng thiếu bảng gốc: không thêm bảng thứ 5, grounding hỏi lại."""
        tables = ["olist.orders", "olist.order_items", "olist.customers", "olist.products"]
        model = self.Model(tables, {"metric": "row_count", "table": "olist.orders"})
        outcome, calls, client = self.run_agent("Có bao nhiêu người bán?", model)
        self.assertEqual(outcome["status"], "needs_input", outcome)
        context_call = next(arguments for name, arguments in client.calls if name == "get_source_context")
        self.assertEqual(context_call["tables"], tables)
        self.assertNotIn("execute_source_sql", calls)


class WarehouseSourceScriptTests(unittest.TestCase):
    """Script tạo sources.json kiểm danh sách gộp trước khi tạo file (không để lại file hỏng)."""

    def test_invalid_merged_config_leaves_no_file(self):
        import importlib.util
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from uuid import uuid4
        script = Path(__file__).resolve().parents[2] / "scripts" / "make_olist_sources.py"
        spec = importlib.util.spec_from_file_location("make_olist_sources_under_test", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.SEMANTIC_VERSION, "olist-v2")
        with TemporaryDirectory() as directory:
            root = Path(directory)
            password = root / "reader_password"
            password.write_text("x", encoding="utf-8")
            include = root / "demo.json"
            include.write_text(json.dumps([{"source_id": str(uuid4()), "name": "demo", "host": "127.0.0.1",
                                            "database": "demo", "user": "reader", "password_file": str(password),
                                            "tables": ["customers"]}]), encoding="utf-8")
            output = root / "out" / "sources.json"
            argv = ["make_olist_sources.py", "--output", str(output), "--include", str(include), "--include", str(include),
                    "--reader-password-file", str(password)]
            with patch("sys.argv", argv), self.assertRaisesRegex(AppError, "SOURCE_CONFIG"):
                module.main()
            self.assertFalse(output.exists())
            # Một --include hợp lệ vẫn tạo được file sau lần lỗi.
            with patch("sys.argv", argv[:5] + argv[7:]), patch("builtins.print"):
                module.main()
            self.assertEqual(len(json.loads(output.read_text(encoding="utf-8"))), 2)


if __name__ == "__main__":
    unittest.main()
