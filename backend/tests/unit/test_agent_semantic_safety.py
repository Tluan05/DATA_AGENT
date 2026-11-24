"""Regression cho guard trước refactor; fake schema/model, không mở DB hoặc Ollama."""
from datetime import date
import unicodedata
import unittest
from unittest.mock import patch

from insightagent.agent.planning import QueryPlan, PlanFilter, PlanOrder, ground_plan, compile_plan, plan_context
from insightagent.agent.planning.models import TableSelection
from insightagent.agent.planning.schema import prepare_request
from insightagent.agent.providers.ollama import OllamaModel
from insightagent.domain.errors import LiveError
from tests.helpers.live import context


class SemanticSafetyTests(unittest.TestCase):
    """Kế hoạch hợp SQL vẫn phải giữ nguyên literal, logic và kỳ của câu hỏi."""
    def detail(self, value, *, table="products", column="category", op="eq"):
        return QueryPlan(status="ready", metric="inspect", table="retail."+table,
            columns=[f"retail.{table}.name"], filters=[PlanFilter(column=f"retail.{table}.{column}", op=op, value=value)])

    def assert_clarification(self, plan, question, previous=None):
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(plan, question, previous or {}, context(), today=date(2026,11,6))

    def test_text_case_accents_and_full_identifiers_are_not_interchangeable(self):
        for value, question, table, column in (
            ("NORTH", "Chỉ liệt kê tên khách hàng thuộc region North.", "customers", "region"),
            ("Ha Noi", "Chỉ liệt kê tên khách hàng thuộc region Hà Nội.", "customers", "region"),
            ("P01", "Chỉ liệt kê tên sản phẩm có id P01-X.", "products", "id"),
            ("Books", "Chỉ liệt kê tên sản phẩm có category Books Home.", "products", "category"),
        ):
            with self.subTest(table=table, column=column, value=value):
                self.assert_clarification(self.detail(value, table=table, column=column), question)

    def test_exact_unquoted_and_quoted_values_keep_their_unicode(self):
        decomposed = unicodedata.normalize("NFD", "Hà Nội")
        for value, literal in (("Books", "Books"), ("Books Home", '"Books Home"'),
                               ("P01-X", "P01-X"), (decomposed, '"'+decomposed+'"')):
            table, column = ("customers", "region") if value == decomposed else ("products", "id" if value == "P01-X" else "category")
            plan = self.detail(value, table=table, column=column)
            question = f"Chỉ liệt kê tên {'khách hàng' if table == 'customers' else 'sản phẩm'} có {column} {literal}."
            grounded = ground_plan(plan, question, {}, context())
            sql, _ = compile_plan(grounded, context())
            self.assertEqual(grounded.filters[0].value, value)
            self.assertIn(value, sql)
        # Không tự coi hai biểu diễn Unicode bằng nhau khi giá trị gốc khác nhau.
        self.assert_clarification(self.detail("Hà Nội", table="customers", column="region"),
                                  'Chỉ liệt kê tên khách hàng có region "'+decomposed+'".')

    def test_bare_followup_preserves_exact_case_and_code(self):
        original = self.detail("Books")
        previous = plan_context(original, [])
        self.assert_clarification(self.detail("home"), "Còn Home?", previous)
        valid = ground_plan(self.detail("Home"), "Còn Home?", previous, context())
        self.assertEqual(valid.filters[0].value, "Home")
        accented = unicodedata.normalize("NFD", "Bắc")
        self.assert_clarification(self.detail("Bac"), "Còn "+accented+"?", previous)
        valid = ground_plan(self.detail(accented), "Còn "+accented+"?", previous, context())
        self.assertEqual(valid.filters[0].value, accented)
        original = self.detail("P01", column="id")
        previous = plan_context(original, [])
        self.assert_clarification(self.detail("P02", column="id"), "Còn P02-X?", previous)
        ground_plan(self.detail("P02-X", column="id"), "Còn P02-X?", previous, context())

    def test_or_is_not_silently_changed_to_one_filter_or_and(self):
        question = "Chỉ liệt kê tên khách hàng thuộc region North hoặc region South."
        for plan in (self.detail("North", table="customers", column="region"),
                     self.detail("North", table="customers", column="region").model_copy(update={"filters": [
                         PlanFilter(column="retail.customers.region", op="eq", value=value) for value in ("North", "South")]})):
            self.assert_clarification(plan, question)
        self.assert_clarification(self.detail("North", table="customers", column="region"),
                                  "Chỉ liệt kê tên khách hàng có region North hay region South?")

    def test_unsupported_negation_cannot_be_reversed(self):
        for question in ("Chỉ liệt kê tên sản phẩm không thuộc category Books.",
                         "Chỉ liệt kê tên sản phẩm ngoại trừ category Books.",
                         "Chỉ liệt kê tên sản phẩm NOT category Books."):
            with self.subTest(question=question):
                self.assert_clarification(self.detail("Books"), question)

    def test_repeated_predicates_cannot_be_reduced_to_one_filter(self):
        self.assert_clarification(self.detail("North", table="customers", column="region"),
                                  "Chỉ liệt kê tên khách hàng có region North và region South.")
        plan = QueryPlan(status="ready", metric="quantity", table="retail.order_lines", filters=[
            PlanFilter(column="retail.order_lines.quantity", op="gt", value="2")])
        self.assert_clarification(plan, "Tổng quantity với quantity > 2 và quantity < 10?")
        valid = QueryPlan(status="ready", metric="revenue", table="retail.order_lines", currency="GBP", filters=[
            PlanFilter(column="retail.customers.region", op="eq", value="North"),
            PlanFilter(column="retail.products.category", op="eq", value="Books")])
        ground_plan(valid, "Doanh thu GBP có region North và category Books?", {}, context())

    def test_supported_negative_null_comparison_and_literal_operators_still_work(self):
        for op, expression in (("ne", "khác P01"), ("ne", "không bằng P01")):
            plan = self.detail("P01", column="id", op=op)
            ground_plan(plan, "Chỉ liệt kê tên sản phẩm có id "+expression+".", {}, context())
        quantity = QueryPlan(status="ready", metric="quantity", table="retail.order_lines", filters=[
            PlanFilter(column="retail.order_lines.quantity", op="lte", value="2")])
        ground_plan(quantity, "Tổng quantity với quantity không quá 2?", {}, context())
        missing = QueryPlan(status="ready", metric="inspect", table="retail.customers", columns=["retail.customers.name"],
            filters=[PlanFilter(column="retail.customers.name", op="not_null")])
        ground_plan(missing, "Tên khách không bị thiếu", {}, context())
        quoted = self.detail("OR")
        ground_plan(quoted, 'Hãy chỉ liệt kê tên sản phẩm có category "OR".', {}, context())

    def test_unknown_time_does_not_fall_back_to_all_time_or_prior_period(self):
        plan = QueryPlan(status="ready", metric="revenue", table="retail.order_lines", currency="GBP")
        for question in ("Doanh thu GBP năm 1999?", "Doanh thu GBP trong 7 ngày qua?", "Doanh thu GBP tháng một?",
                         "Doanh thu GBP tất cả kỳ trong năm 1999?", "Doanh thu GBP từ 1999-01-01 đến 1999-02-01?"):
            with self.subTest(question=question):
                self.assert_clarification(plan, question)
        previous_plan = plan.model_copy(update={"period_start": "2026-01-01", "period_end": "2026-02-01"})
        self.assert_clarification(previous_plan, "Còn 7 ngày qua?", plan_context(previous_plan, []))
        self.assert_clarification(previous_plan, "Doanh thu GBP tháng 1/2026 tới năm 1999?")
        self.assert_clarification(previous_plan, "Doanh thu GBP từ 2026-01-01 đến 2026-02-01 tới năm 1999?")

    def test_supported_time_and_explicit_inheritance_remain_valid(self):
        plan = QueryPlan(status="ready", metric="revenue", table="retail.order_lines", currency="GBP",
            period_start="2026-01-01", period_end="2026-02-01")
        ground_plan(plan, "Doanh thu GBP tháng 1 năm 2026?", {}, context())
        ground_plan(plan, "Doanh thu GBP từ 2026-01-01 đến 2026-02-01?", {}, context())
        previous = plan_context(plan, [])
        ground_plan(plan.model_copy(update={"currency": "USD"}), "Đổi sang USD, giữ kỳ và chỉ số.", previous, context())
        ground_plan(plan.model_copy(update={"period_start": None, "period_end": None}), "Còn tất cả kỳ?", previous, context())

    def test_sort_role_cannot_borrow_a_name_from_another_entity(self):
        question = "Chỉ liệt kê tên sản phẩm, sắp xếp theo tên sản phẩm tăng dần."
        plan = QueryPlan(status="ready", metric="inspect", table="retail.products", columns=["retail.products.name"],
            order_by=[PlanOrder(column="retail.customers.name", direction="asc")])
        self.assert_clarification(plan, question)
        valid = plan.model_copy(update={"order_by": [PlanOrder(column="retail.products.name", direction="asc")]})
        sql, tables = compile_plan(ground_plan(valid, question, {}, context()), context())
        self.assertEqual(tables, ["retail.products"])
        self.assertNotIn("JOIN", sql)


class OllamaEnvelopeSafetyTests(unittest.IsolatedAsyncioTestCase):
    """JSON root ngoài object phải thành lỗi model có mã, không AttributeError."""
    async def test_malformed_json_roots_stop_with_controlled_error(self):
        for payload in (None, [], "not an object", 42):
            class Response:
                def raise_for_status(self):
                    pass
                def json(self):
                    return payload
            class Client:
                async def __aenter__(self):
                    return self
                async def __aexit__(self, *args):
                    pass
                async def post(self, *args, **kwargs):
                    return Response()
            with self.subTest(payload_type=type(payload).__name__), patch("insightagent.agent.providers.ollama.httpx.AsyncClient", return_value=Client()):
                request = prepare_request(TableSelection, "Select.", {"question": "test", "previous": {}, "allowed_tables": ["retail.customers"]})
                with self.assertRaisesRegex(LiveError, "LLM_INVALID_OUTPUT"):
                    await OllamaModel().generate(request)
