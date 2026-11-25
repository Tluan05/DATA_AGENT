"""Hợp đồng olist-v1 trên context dựng từ spec warehouse: KPI bị khóa, nhãn không chồng nhau, grounding an toàn.

Không gọi model hay database; kế hoạch được viết tay như output model để kiểm grounding/compiler/policy.
"""
import asyncio
import re
import unittest

from insightagent.agent.planning import PlanFilter, QueryPlan, compile_plan, ground_plan, planning_bounds
from insightagent.agent.planning.grammar import (expected_base, expected_count_distinct, expected_metric, filter_columns,
                                                 requested_groups)
from insightagent.agent.workflow import LocalAgent
from insightagent.database.postgres.policy import validate_live_sql
from insightagent.domain.errors import LiveError
from insightagent.domain.semantics import contract_from
from tests.helpers.live import olist_context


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
            with self.subTest(metric=metric), self.assertRaisesRegex(LiveError, "METRIC_UNMAPPED"):
                validate_live_sql("SELECT SUM(i.price) AS value FROM olist.order_items i", self.context, metric)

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
                                 "semantic_version": "olist-v1", "semantics": self.context.semantics}, "call_id": "c"}
        client = Catalog(self.context)
        outcome = asyncio.run(LocalAgent(NoModel(), client).run("Doanh thu tháng 1/2018 là bao nhiêu?",
                                                                self.context.source_id, "run-1"))
        self.assertEqual((outcome["status"], outcome["llm_calls"]), ("needs_input", 0))
        self.assertIn("Doanh thu", outcome["answer"])
        self.assertEqual(client.calls, ["list_source_tables"])

    def test_lowercase_values_are_required_filters(self):
        """"thanh toán bằng boleto": model bỏ điều kiện thì hỏi lại, không trả số của toàn bảng."""
        question = "Có bao nhiêu thanh toán bằng boleto?"
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            self.ground(question, metric="row_count", table="olist.order_payments")
        plan = self.ground(question, metric="row_count", table="olist.order_payments",
                           filters=[PlanFilter(column="olist.order_payments.payment_type", op="eq", value="boleto")])
        self.assertIn("'boleto'", compile_plan(plan, self.context)[0])
        with self.assertRaisesRegex(LiveError, "beleza_saude"):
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
        with self.assertRaisesRegex(LiveError, "tiền tệ"):
            self.ground("Có bao nhiêu dòng hàng USD?", metric="row_count", table="olist.order_items")


if __name__ == "__main__":
    unittest.main()
