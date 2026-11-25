"""Compiler và grounding kiểm độc lập model/DB; không dùng đáp án làm prompt."""
from datetime import date
import unittest
from insightagent.agent.planning import QueryPlan, QueryPlanDraft, PlanFilter, PlanOrder, ground_plan, compile_plan, plan_context, qualify_columns, planning_bounds, planning_line_scope
from insightagent.agent.planning.schema import prepare_request
from insightagent.agent.answers import render_result_answer
from insightagent.domain.models import LiveError
from insightagent.database.postgres.policy import validate_live_sql
from tests.helpers.live import context, REVENUE_SQL
from insightagent.domain.semantics import contract_from
from insightagent.database.postgres.demo import semantic_contract

# Hợp đồng ngữ nghĩa của nguồn demo mà các helper grammar dùng.
RETAIL = contract_from(semantic_contract())


class QueryPlanTests(unittest.TestCase):
    def test_shorthand_columns_require_unique_metadata_match(self):
        plan = QueryPlan(status="ready", metric="inspect", table="retail.products", columns=["products.name"],
                         filters=[PlanFilter(column="category", op="eq", value="Books")])
        normalized = qualify_columns(plan, context())
        self.assertEqual(normalized.columns, ["retail.products.name"])
        self.assertEqual(normalized.filters[0].column, "retail.products.category")
        self.assertEqual(normalized.filters[0].value, "Books")
        for value in ("id", "missing", "pg_catalog.pg_authid.rolname", "public.products.name"):
            with self.subTest(value=value), self.assertRaisesRegex(LiveError, "PLAN_REJECTED"):
                qualify_columns(plan.model_copy(update={"columns": [value]}), context())

    def revenue(self, **kwargs):
        return QueryPlan(status="ready", metric="revenue", table="retail.order_lines", currency="GBP", **kwargs)

    def test_compiler_joins_fk_and_preserves_metric(self):
        plan = self.revenue(group_by=["retail.customers.region"], period_start="2026-01-01", period_end="2026-02-01")
        plan = ground_plan(plan, "Doanh thu GBP tháng 1/2026 theo khu vực", {}, context())
        sql, tables = compile_plan(plan, context())
        self.assertIn('SUM("t0"."net_amount") AS "value"', sql)
        self.assertEqual(set(tables), {"retail.order_lines", "retail.orders", "retail.customers"})
        self.assertIn("eligible", sql)
        self.assertIn("2026-02-01", sql)
        self.assertNotIn("ABS", sql)

    def test_string_literal_cannot_become_sql(self):
        value = "Books'; DROP TABLE retail.orders; --"
        plan = QueryPlan(status="ready", metric="inspect", table="retail.products", columns=["retail.products.name"],
                         filters=[PlanFilter(column="retail.products.category", op="eq", value=value)])
        plan = ground_plan(plan, "Tên sản phẩm category " + value, {}, context())
        sql, _ = compile_plan(plan, context())
        self.assertIn("Books''; DROP", sql)
        validate_live_sql(sql, context())

    def test_row_count_is_one_table_and_order_count_is_distinct(self):
        count = QueryPlan(status="ready", metric="row_count", table="retail.customers", group_by=["retail.customers.region"])
        sql, _ = compile_plan(count, context())
        self.assertIn('COUNT(*) AS "value"', sql)
        with self.assertRaisesRegex(LiveError, "METRIC_POLICY"):
            compile_plan(count.model_copy(update={"group_by": ["retail.orders.status"]}), context())
        order = QueryPlan(status="ready", metric="order_count", table="retail.orders", period_start="2026-01-01", period_end="2026-02-01")
        sql, _ = compile_plan(order, context())
        self.assertIn('COUNT(DISTINCT "t0"."id")', sql)
        self.assertIn('"order_lines"', sql)

    def test_followup_keeps_filter_group_and_uses_new_period(self):
        plan = self.revenue(group_by=["retail.products.category"], filters=[PlanFilter(column="retail.customers.region", op="eq", value="North")],
                            period_start="2026-02-01", period_end="2026-03-01")
        old = plan_context(plan, [t.name for t in context().tables])
        new = plan.model_copy(update={"period_start": "2026-01-01", "period_end": "2026-02-01"})
        grounded = ground_plan(new, "Còn tháng trước?", old, context())
        sql, _ = compile_plan(grounded, context())
        self.assertIn("North", sql)
        self.assertIn("2026-01-01", sql)
        self.assertEqual(grounded.group_by, plan.group_by)
        self.assertEqual(plan_context(grounded, [])["query_plan"]["filters"][0]["op"], "eq")

    def test_unconfirmed_fields_cannot_be_promoted(self):
        bad = [self.revenue(), self.revenue(filters=[PlanFilter(column="retail.products.category", op="eq", value="Books")]),
               self.revenue(period_start="2026-01-01", period_end="2026-02-01")]
        for plan, question in zip(bad, ["Doanh thu?", "Doanh thu GBP?", "Doanh thu GBP?"]):
            with self.subTest(plan=plan), self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
                ground_plan(plan, question, {}, context())
        with self.assertRaisesRegex(LiveError, "PLAN_REJECTED"):
            compile_plan(self.revenue(group_by=["pg_catalog.pg_user.usename"]), context())

    def test_filter_null_and_distinct_types(self):
        for op, question in [("is_null", "Tên khách bị thiếu"), ("not_null", "Tên khách không thiếu")]:
            plan = QueryPlan(status="ready", metric="inspect", table="retail.customers", columns=["retail.customers.name"],
                             filters=[PlanFilter(column="retail.customers.name", op=op)])
            sql, _ = compile_plan(ground_plan(plan, question, {}, context()), context())
            self.assertIn("NULL", sql)
        count = QueryPlan(status="ready", metric="row_count", table="retail.order_lines", count_distinct="retail.order_lines.currency")
        compile_plan(ground_plan(count, "Đếm tiền tệ khác nhau", {}, context()), context())
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(count, "Đếm dòng", {}, context())

    def test_requested_group_projection_and_sort_cannot_be_dropped_or_changed(self):
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(self.revenue(), "Doanh thu GBP theo ngành hàng", {}, context())
        names = QueryPlan(status="ready", metric="inspect", table="retail.products", columns=["retail.products.id"])
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(names, "Tên sản phẩm", {}, context())
        ranking = self.revenue(order_by=[PlanOrder(column="value", direction="asc")], limit=1)
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(ranking, "Doanh thu GBP cao nhất", {}, context())

    def test_listing_followup_after_ranked_aggregate_drops_invalid_sort(self):
        # Code review #1: `value` chỉ tồn tại khi có aggregate; kế thừa nó cho câu liệt kê từng làm compiler văng ValueError.
        today = date(2026, 3, 1)
        ranked = ground_plan(self.revenue(group_by=["retail.products.category"], order_by=[PlanOrder(column="value", direction="desc")],
                                          limit=3, period_start="2026-01-01", period_end="2026-02-01"),
                             "Top 3 doanh thu GBP tháng 1/2026 theo ngành hàng, xếp giảm dần", {}, context(), today=today)
        previous = plan_context(ranked, [table.name for table in context().tables])
        listing = QueryPlan(status="ready", metric="inspect", table="retail.products", columns=["retail.products.name"])
        grounded = ground_plan(listing, "Liệt kê tên sản phẩm", previous, context(), today=today)
        # Bỏ cả thứ tự lẫn top-N cũ: limit không kèm thứ tự là tập dòng tùy ý.
        self.assertEqual((grounded.order_by, grounded.limit), ([], 100))
        self.assertNotIn("ORDER BY", compile_plan(grounded, context())[0])
        for stale in ({"order_by": ranked.order_by}, {"limit": 3}):
            with self.subTest(stale=stale), self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
                ground_plan(listing.model_copy(update=stale), "Liệt kê tên sản phẩm", previous, context(), today=today)
        # Compiler tự phòng thủ: tên cột thiếu phần bảng là lỗi có mã, không phải ValueError.
        with self.assertRaisesRegex(LiveError, "PLAN_REJECTED"):
            compile_plan(listing.model_copy(update={"order_by": ranked.order_by}), context())

    def test_currency_and_period_follow_only_line_based_plans(self):
        # Code review #2: tiền tệ/kỳ là điều kiện trên dòng ghi nhận, không dính sang đếm bảng khác.
        today = date(2026, 3, 1)
        revenue = ground_plan(self.revenue(period_start="2026-01-01", period_end="2026-02-01"),
                              "Doanh thu tháng 1/2026 bằng GBP", {}, context(), today=today)
        previous = plan_context(revenue, [table.name for table in context().tables])
        customers = QueryPlan(status="ready", metric="row_count", table="retail.customers")
        grounded = ground_plan(customers, "Có bao nhiêu khách hàng?", previous, context(), today=today)
        self.assertEqual(compile_plan(grounded, context())[0], 'SELECT COUNT(*) AS "value" FROM "retail"."customers" AS "t0"')
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(customers.model_copy(update={"currency": "GBP"}), "Có bao nhiêu khách hàng?", previous, context(), today=today)
        # Metric vẫn dựa trên dòng thì giữ lọc cũ (không âm thầm mở rộng), trừ khi bỏ tường minh.
        quantity = revenue.model_copy(update={"metric": "quantity"})
        ground_plan(quantity, "Còn số lượng?", previous, context(), today=today)
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(quantity.model_copy(update={"currency": None}), "Còn số lượng?", previous, context(), today=today)
        ground_plan(quantity.model_copy(update={"currency": None}), "Còn số lượng tất cả tiền tệ?", previous, context(), today=today)
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(revenue.model_copy(update={"currency": None}), "Doanh thu tất cả tiền tệ?", previous, context(), today=today)
        # Structured output dùng cùng quy tắc nên không ép model chép GBP/tháng 1 sang câu đếm khách.
        for question, currency, start in (("Có bao nhiêu khách hàng?", [None], [None]),
                                          ("Còn số lượng?", ["GBP"], ["2026-01-01"])):
            request = prepare_request(QueryPlanDraft, "", {"question": question, "previous": previous["query_plan"],
                                      "columns": {}, "_bounds": planning_bounds(question, previous, context()),
                                      "_line_scope": planning_line_scope(question, previous, context())})
            with self.subTest(question=question):
                self.assertEqual(request.schema["properties"]["currency"]["enum"], currency)
                self.assertEqual(request.schema["properties"]["period_start"]["enum"], start)
        # Lọc tiền tệ kế thừa phải hiện trong câu trả lời của metric không phải tiền.
        answer = render_result_answer({"rows": [{"value": 4}], "truncated": False}, "quantity", quantity.model_dump(), RETAIL)
        self.assertIn("chỉ dòng tiền tệ GBP", answer)

    def test_policy_rejects_metric_decorations_and_fake_counts(self):
        for sql, metric in [(REVENUE_SQL.replace("SUM(l.net_amount)", "SUM(l.net_amount)*2"), "revenue"),
                            (REVENUE_SQL.replace("SUM(l.net_amount)", "COALESCE(SUM(l.net_amount), 0)"), "revenue"),
                            ("SELECT 123 AS value FROM retail.customers", "row_count"),
                            ("SELECT COUNT(1)+1 AS value FROM retail.customers", "row_count"),
                            ("SELECT COUNT(name) AS value FROM retail.customers", "row_count"),
                            (REVENUE_SQL.replace("SUM(l.net_amount)", "SUM(l.net_amount), COUNT(*)"), "revenue")]:
            with self.subTest(sql=sql), self.assertRaisesRegex(LiveError, "METRIC_POLICY"):
                validate_live_sql(sql, context(), metric)

    def test_month_without_year_requires_confirmation_and_year_is_not_complete(self):
        for question in ["Doanh thu GBP tháng 1", "Doanh thu GBP đầy đủ năm 2026"]:
            with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
                ground_plan(self.revenue(), question, {}, context(), today=date(2026,11,6))

    def test_requested_literal_filter_cannot_be_dropped_or_attached_to_another_column(self):
        question = "Doanh thu GBP của ngành hàng Books?"
        for filters in ([], [PlanFilter(column="retail.customers.region", op="eq", value="Books")],
                        [PlanFilter(column="retail.products.category", op="eq", value="Home")]):
            with self.subTest(filters=filters), self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
                ground_plan(self.revenue(filters=filters), question, {}, context())
        valid = self.revenue(filters=[PlanFilter(column="retail.products.category", op="eq", value="Books")])
        self.assertEqual(ground_plan(valid, question, {}, context()), valid)
        amount = QueryPlan(status="ready", metric="quantity", table="retail.order_lines")
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(amount, "Tổng quantity với quantity > 2?", {}, context())
        valid_amount = amount.model_copy(update={"filters": [PlanFilter(column="retail.order_lines.quantity", op="gt", value="2")]})
        ground_plan(valid_amount, "Tổng quantity với quantity > 2?", {}, context())

    def test_requested_count_entity_and_distinct_role_must_match(self):
        for plan, question in [
            (QueryPlan(status="ready", metric="row_count", table="retail.products"), "Đếm số khách hàng?"),
            (QueryPlan(status="ready", metric="row_count", table="retail.customers", count_distinct="retail.customers.region"),
             "Có bao nhiêu tiền tệ khác nhau?"),
            (QueryPlan(status="ready", metric="row_count", table="retail.order_lines"), "Đếm tiền tệ khác nhau"),
            (QueryPlan(status="ready", metric="quantity", table="retail.order_lines", currency="GBP"), "Tổng tiền GBP?"),
        ]:
            with self.subTest(question=question), self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
                ground_plan(plan, question, {}, context())
        quantity = QueryPlan(status="ready", metric="quantity", table="retail.order_lines", currency="GBP")
        self.assertEqual(ground_plan(quantity, "Tổng quantity GBP thuộc phạm vi KPI", {}, context()), quantity)
        order = QueryPlan(status="ready", metric="order_count", table="retail.orders")
        self.assertEqual(ground_plan(order, "Đếm đơn eligible khác nhau", {}, context()), order)
        self.assertEqual(ground_plan(order, "Đếm đơn eligible, chỉ hiển thị kết quả tổng hợp", {}, context()), order)

    def test_null_and_negative_conditions_cannot_be_omitted_or_reversed(self):
        count = QueryPlan(status="ready", metric="row_count", table="retail.customers")
        question = "Đếm số khách hàng có tên không bị thiếu?"
        for filters in ([], [PlanFilter(column="retail.customers.name", op="is_null")]):
            with self.subTest(filters=filters), self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
                ground_plan(count.model_copy(update={"filters": filters}), question, {}, context())
        valid = count.model_copy(update={"filters": [PlanFilter(column="retail.customers.name", op="not_null")]})
        ground_plan(valid, question, {}, context())
        detail = QueryPlan(status="ready", metric="inspect", table="retail.order_lines", columns=["retail.order_lines.id"])
        question = "Các mã dòng ghi nhận có số lượng âm?"
        for filters in ([], [PlanFilter(column="retail.order_lines.quantity", op="gt", value="0")]):
            with self.subTest(filters=filters), self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
                ground_plan(detail.model_copy(update={"filters": filters}), question, {}, context())
        ground_plan(detail.model_copy(update={"filters": [PlanFilter(column="retail.order_lines.quantity", op="lt", value="0")]}),
                    question, {}, context())

    def test_followup_keeps_dimensions_sort_limit_and_filter(self):
        original = self.revenue(group_by=["retail.products.category"],
            filters=[PlanFilter(column="retail.products.category", op="eq", value="Books")],
            order_by=[PlanOrder(column="value", direction="desc")], limit=1,
            period_start="2026-01-01", period_end="2026-02-01")
        previous = plan_context(original, [table.name for table in context().tables])
        followup = original.model_copy(update={"period_start": "2026-02-01", "period_end": "2026-03-01"})
        # Giữ limit=1 hợp lệ dù lượt mới chỉ thay tháng, không cần lặp lại yêu cầu xếp hạng.
        self.assertEqual(ground_plan(followup, "Còn tháng 2?", previous, context()), followup)
        for update in ({"group_by": []}, {"order_by": []}, {"limit": 100}, {"filters": []}):
            with self.subTest(update=update), self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
                ground_plan(followup.model_copy(update=update), "Còn tháng 2?", previous, context())

    def test_all_periods_does_not_clear_other_filters(self):
        original = self.revenue(filters=[PlanFilter(column="retail.products.category", op="eq", value="Books")],
                                period_start="2026-01-01", period_end="2026-02-01")
        previous = plan_context(original, [])
        followup = original.model_copy(update={"period_start": None, "period_end": None})
        ground_plan(followup, "Còn tất cả kỳ?", previous, context())
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(followup.model_copy(update={"filters": []}), "Còn tất cả kỳ?", previous, context())

    def test_switching_aggregate_metric_preserves_groups_unless_explicitly_cleared(self):
        original = self.revenue(group_by=["retail.products.category"])
        previous = plan_context(original, [])
        changed = original.model_copy(update={"metric": "quantity", "group_by": []})
        with self.subTest(change="dropped"), self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(changed, "Đổi sang tổng số lượng, giữ tiền tệ", previous, context())
        with self.subTest(change="preserved"):
            kept = changed.model_copy(update={"group_by": original.group_by})
            ground_plan(kept, "Đổi sang tổng số lượng, giữ tiền tệ", previous, context())
        with self.subTest(change="explicitly_cleared"):
            ground_plan(changed, "Đổi sang tổng số lượng, giữ tiền tệ, trả một tổng", previous, context())

    def test_changed_followup_value_must_replace_the_confirmed_filter(self):
        original = self.revenue(filters=[PlanFilter(column="retail.products.category", op="eq", value="Books")])
        previous = plan_context(original, [])
        for plan in (original, original.model_copy(update={"filters": []})):
            with self.subTest(plan=plan), self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
                ground_plan(plan, "Còn Home?", previous, context())
        valid = original.model_copy(update={"filters": [PlanFilter(column="retail.products.category", op="eq", value="Home")]})
        ground_plan(valid, "Còn Home?", previous, context())

    def test_followup_projection_and_explicit_role_do_not_drift(self):
        original = QueryPlan(status="ready", metric="inspect", table="retail.products", columns=["retail.products.name"],
                             filters=[PlanFilter(column="retail.products.category", op="eq", value="Books")])
        previous = plan_context(original, [])
        valid = original.model_copy(update={"filters": [PlanFilter(column="retail.products.category", op="eq", value="Home")]})
        ground_plan(valid, "Còn category Home?", previous, context())
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(valid.model_copy(update={"columns": ["retail.products.id"]}), "Còn category Home?", previous, context())

    def test_legacy_context_cannot_silently_drop_unstored_dimensions(self):
        legacy = {"metric": "revenue", "currency": "GBP", "filters": {"category": "Books"},
                  "tables": ["retail.order_lines", "retail.products"]}
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(self.revenue(), "Còn tất cả kỳ?", legacy, context())

    def test_missing_schema_subset_cannot_hide_requested_dimension_or_filter(self):
        selected = context()
        selected.tables = [table for table in selected.tables if not table.name.endswith(".products")]
        selected.relationships = [relation for relation in selected.relationships if not relation.target_table.endswith(".products")]
        for question in ("Doanh thu GBP theo category?", "Doanh thu GBP của category Books?"):
            with self.subTest(question=question), self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
                ground_plan(self.revenue(), question, {}, selected)

    def test_single_iso_and_dropped_ranking_need_clarification(self):
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(self.revenue(), "Doanh thu GBP từ ngày 2026-01-01?", {}, context())
        earliest = QueryPlan(status="ready", metric="inspect", table="retail.order_lines", columns=["retail.order_lines.id"], limit=1)
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(earliest, "Mã dòng ghi nhận sớm nhất?", {}, context())
        valid = earliest.model_copy(update={"order_by": [PlanOrder(column="retail.order_lines.recorded_at", direction="asc")]})
        ground_plan(valid, "Mã dòng ghi nhận sớm nhất?", {}, context())
        question = "Mã dòng ghi nhận sớm nhất, khi trùng thời gian chọn id nhỏ nhất."
        bad_tie = valid.model_copy(update={"order_by": valid.order_by + [PlanOrder(column="retail.order_lines.id", direction="desc")]})
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(bad_tie, question, {}, context())
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(valid, question, {}, context())
        valid_tie = valid.model_copy(update={"order_by": valid.order_by + [PlanOrder(column="retail.order_lines.id", direction="asc")]})
        ground_plan(valid_tie, question, {}, context())

    def test_currency_acronyms_are_not_guessed_and_iso_is_case_insensitive(self):
        self.assertEqual(ground_plan(self.revenue(), "Doanh thu GBP thuộc phạm vi KPI?", {}, context()), self.revenue())
        self.assertEqual(ground_plan(self.revenue(), "Doanh thu gbp?", {}, context()), self.revenue())
        eur = self.revenue().model_copy(update={"currency": "EUR"})
        ground_plan(eur, "Doanh thu EUR?", {}, context())
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(self.revenue(), "Doanh thu bằng ABC?", {}, context())

    def test_ready_draft_cannot_hide_an_additional_metric_or_count_grain(self):
        for question in ("Doanh thu GBP và tổng số lượng?", "Doanh thu GBP và số lượng?", "Doanh thu GBP và số đơn?",
                         "Doanh thu GBP và số khách hàng?", "Doanh thu bình quân GBP?",
                         "Doanh thu GBP rồi cho biết số khách hàng?"):
            with self.subTest(question=question), self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
                ground_plan(self.revenue(), question, {}, context())
        count = QueryPlan(status="ready", metric="row_count", table="retail.customers")
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(count, "Đếm số khách hàng và số sản phẩm?", {}, context())
        negatives = QueryPlan(status="ready", metric="row_count", table="retail.order_lines",
                              filters=[PlanFilter(column="retail.order_lines.quantity", op="lt", value="0")])
        ground_plan(negatives, "Đếm số dòng ghi nhận có quantity âm?", {}, context())

    def test_ready_draft_cannot_change_unsupported_time_to_a_month_or_all_time(self):
        for question in ("Doanh thu GBP quý 1/2026?", "Doanh thu GBP tuần 2/2026?",
                         "Doanh thu GBP năm trước?", "Doanh thu GBP hôm qua?",
                         "Doanh thu GBP kỳ gần nhất?", "Doanh thu GBP từ đầu tháng 1/2026?",
                         "Doanh thu GBP ngày 1/1/2026?", "Doanh thu GBP ngày 5?",
                         "Doanh thu GBP tháng sau?", "Doanh thu GBP theo từng ngày?"):
            with self.subTest(question=question), self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
                ground_plan(self.revenue(), question, {}, context())

    def test_month_values_and_multiple_months_are_never_partially_parsed(self):
        january = self.revenue(period_start="2026-01-01", period_end="2026-02-01")
        for question in ("Doanh thu GBP tháng 13?", "Doanh thu GBP tháng 0/2026?",
                         "Doanh thu GBP tháng -1?", "Doanh thu GBP tháng 1.5?",
                         "Doanh thu GBP tháng 1 và tháng 2/2026?", "Doanh thu GBP 1/2026 và 2/2026?",
                         "Doanh thu GBP tất cả kỳ trong tháng 1/2026?"):
            with self.subTest(question=question), self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
                ground_plan(january, question, {}, context())
        ground_plan(january, "Doanh thu GBP tháng 1/2026?", {}, context())

    def test_supported_relative_month_and_explicit_iso_range_remain_valid(self):
        old = self.revenue(period_start="2026-01-01", period_end="2026-02-01")
        prior = plan_context(old, [])
        december = old.model_copy(update={"period_start": "2025-12-01", "period_end": "2026-01-01"})
        ground_plan(december, "Còn tháng trước?", prior, context(), today=date(2026,11,6))
        november = old.model_copy(update={"period_start": "2026-11-01", "period_end": "2026-12-01"})
        ground_plan(november, "Còn tháng này?", prior, context(), today=date(2026,11,6))
        period = self.revenue(period_start="2026-01-01", period_end="2026-04-01")
        ground_plan(period, "Doanh thu GBP từ 2026-01-01 đến 2026-04-01?", {}, context())

    def test_ready_draft_does_not_promote_ambiguous_or_unsupported_requests(self):
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(self.revenue(), "Ngành hàng nào bán tốt nhất?", {}, context())
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(self.revenue(), "Doanh thu tháng 1/2026?", {}, context())
        for question in ("Lợi nhuận GBP?", "Dự báo doanh thu GBP?", "Vì sao doanh thu GBP giảm?"):
            with self.subTest(question=question):
                self.assertEqual(ground_plan(self.revenue(), question, {}, context()).status, "unsupported")

    def test_at_most_filter_is_not_a_row_limit(self):
        """"Tối đa N" sau tên cột là toán tử <=, không được cắt kết quả thành N dòng."""
        question = "Liệt kê mã dòng có số lượng tối đa 2"
        plan = QueryPlan(status="ready", metric="inspect", table="retail.order_lines",
                         columns=["retail.order_lines.id"],
                         filters=[PlanFilter(column="retail.order_lines.quantity", op="lte", value="2")])
        sql, _ = compile_plan(ground_plan(plan, question, {}, context()), context())
        self.assertIn("<= '2'", sql)
        self.assertNotIn("LIMIT 2", sql)
        # Limit = N sẽ âm thầm cắt dòng mà không báo truncated, nên phải bị từ chối.
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(plan.model_copy(update={"limit": 2}), question, {}, context())
        # Cú pháp giới hạn dòng tường minh vẫn được nhận.
        top = QueryPlan(status="ready", metric="inspect", table="retail.products",
                        columns=["retail.products.name"], limit=3)
        self.assertEqual(ground_plan(top, "Liệt kê tên sản phẩm, giới hạn 3", {}, context()).limit, 3)

    def test_row_count_phrase_does_not_pin_the_order_lines_table(self):
        """"Số dòng" là phép đếm; bảng được đếm do danh từ đi kèm quyết định."""
        cases = [("Số dòng của bảng khách hàng", "retail.customers"),
                 ("Đếm số dòng sản phẩm", "retail.products"),
                 ("Có bao nhiêu dòng khách hàng?", "retail.customers"),
                 ("Có bao nhiêu dòng ghi nhận?", "retail.order_lines"),
                 ("Đếm số dòng order_lines", "retail.order_lines")]
        for question, table in cases:
            with self.subTest(question=question):
                plan = QueryPlan(status="ready", metric="row_count", table=table)
                self.assertEqual(ground_plan(plan, question, {}, context()).status, "ready")
                # Kế hoạch đếm nhầm bảng khác vẫn phải bị từ chối.
                other = "retail.orders" if table != "retail.orders" else "retail.products"
                with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
                    ground_plan(plan.model_copy(update={"table": other}), question, {}, context())

    def test_table_word_is_not_read_as_a_currency_code(self):
        """Sau khi bỏ dấu, "bảng" trùng "bằng"; "bảng sản phẩm" không phải mã tiền SAN."""
        plan = QueryPlan(status="ready", metric="row_count", table="retail.products")
        self.assertEqual(ground_plan(plan, "Bảng sản phẩm có bao nhiêu dòng?", {}, context()).status, "ready")
        # Mã tiền tệ ngoài grammar ISO vẫn phải hỏi lại.
        with self.assertRaisesRegex(LiveError, "ISO"):
            ground_plan(self.revenue(), "Doanh thu đổi sang ABC", {}, context())

    def test_malformed_relative_month_asks_instead_of_crashing(self):
        """Chuỗi "tháng trước" dính chữ phía sau không được làm workflow lỗi nội bộ."""
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(self.revenue(), "Doanh thu GBP tháng trướcđó", {}, context(), today=date(2026, 3, 15))

    def test_schema_bounds_do_not_replace_business_validation(self):
        """Bounds chỉ thu hẹp structured output; grounding vẫn kiểm kỳ/tiền tệ dù model bỏ qua bounds."""
        hints = planning_bounds("Doanh thu GBP tháng 1/2026?", {}, context())
        self.assertEqual(hints, {"columns": False, "count_distinct": False, "group_by": False, "filters": False, "order_by": False})
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(QueryPlan(status="ready", metric="revenue", table="retail.order_lines", currency="GBP"),
                        "Doanh thu GBP tháng 1/2026?", {}, context())
        allowed = planning_bounds("Liệt kê id và quantity của dòng có quantity âm", {}, context())
        self.assertTrue(allowed["columns"])

    def test_schema_pins_metric_that_grounding_will_accept(self):
        """Follow-up "Còn tháng 2/2026?" phải giữ metric lượt trước: schema chỉ cho đúng metric đó.

        Groq `gpt-oss-20b` từng trả `inspect` cho câu này khoảng 3/4 lần, khiến grounding hỏi lại.
        Schema và grounding dùng chung `expected_metric`, nên không còn giá trị chắc chắn bị từ chối.
        """
        from insightagent.agent.planning.grammar import expected_metric
        previous = plan_context(self.revenue(period_start="2026-01-01", period_end="2026-02-01"), [])
        self.assertEqual(expected_metric("Còn tháng 2/2026?", previous, RETAIL), "revenue")
        self.assertEqual(expected_metric("Liệt kê tên tất cả sản phẩm.", {}, RETAIL), "inspect")
        self.assertEqual(expected_metric("Còn số đơn thì sao?", previous, RETAIL), "order_count")
        self.assertIsNone(expected_metric("Ngành hàng nào tốt nhất?", {}, RETAIL))
        payload = {"question": "Còn tháng 2/2026?", "previous": previous["query_plan"],
                   "columns": {"retail.order_lines": ["id", "net_amount", "currency"]}, "_metric": "revenue"}
        request = prepare_request(QueryPlanDraft, "Extract a plan", payload)
        self.assertEqual(request.schema["properties"]["metric"]["enum"], ["revenue"])
        self.assertNotIn("_metric", request.payload)
        # Không xác định được metric thì không ghim: grounding sẽ hỏi lại như cũ.
        open_request = prepare_request(QueryPlanDraft, "Extract a plan", {**payload, "_metric": None})
        self.assertNotIn("enum", open_request.schema["properties"]["metric"])

    def test_natural_phrasings_are_grounded(self):
        """Cách nói tự nhiên: "ngành", "chưa có tên", "đơn hợp lệ", "số khách hàng"."""
        from insightagent.agent.planning.grammar import expected_metric
        books = QueryPlan(status="ready", metric="row_count", table="retail.products",
                          filters=[PlanFilter(column="retail.products.category", op="eq", value="Books")])
        self.assertEqual(ground_plan(books, "Có bao nhiêu sản phẩm ngành Books?", {}, context()).status, "ready")
        unnamed = QueryPlan(status="ready", metric="row_count", table="retail.customers",
                            filters=[PlanFilter(column="retail.customers.name", op="is_null")])
        self.assertEqual(ground_plan(unnamed, "Có bao nhiêu khách hàng chưa có tên?", {}, context()).status, "ready")
        self.assertEqual(expected_metric("Số khách hàng theo từng khu vực?", {}, RETAIL), "row_count")
        by_region = QueryPlan(status="ready", metric="row_count", table="retail.customers", group_by=["retail.customers.region"])
        self.assertEqual(ground_plan(by_region, "Số khách hàng theo từng khu vực?", {}, context()).status, "ready")

    def test_eligible_filter_for_kpi_is_the_contract_condition_not_a_new_one(self):
        """"Đơn hợp lệ" ghi thành eligible=true trùng điều kiện compiler luôn thêm; eligible=false thì hỏi lại."""
        question = "Có bao nhiêu đơn hàng hợp lệ?"
        plan = QueryPlan(status="ready", metric="order_count", table="retail.orders",
                         filters=[PlanFilter(column="retail.orders.eligible", op="eq", value="true")])
        grounded = ground_plan(plan, question, {}, context())
        self.assertEqual(grounded.filters, [])
        sql, _ = compile_plan(grounded, context())
        self.assertEqual(sql.count("eligible"), 1)
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(plan.model_copy(update={"filters": [PlanFilter(column="retail.orders.eligible", op="eq", value="false")]}),
                        question, {}, context())
        bounds = planning_bounds(question, {}, context())
        self.assertTrue(bounds["filters"])

    def test_unused_value_in_question_blocks_a_broader_query(self):
        """Lưới an toàn: model bỏ điều kiện (vd. "Books") thì hỏi lại thay vì trả số của toàn bảng."""
        dropped = QueryPlan(status="ready", metric="row_count", table="retail.products")
        # "ngành" grammar đã hiểu nên bị chặn bởi kiểm tra filter thường; "loại" chưa có trong grammar
        # nên chỉ lưới an toàn phát hiện được giá trị "Books" không được dùng.
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(dropped, "Có bao nhiêu sản phẩm ngành Books?", {}, context())
        with self.assertRaisesRegex(LiveError, "Books"):
            ground_plan(dropped, "Có bao nhiêu sản phẩm loại Books?", {}, context())
        # Không chặn nhầm: mã tiền tệ, từ khóa IS NULL, chữ hoa đầu câu, giá trị đã được dùng.
        revenue = self.revenue(period_start="2026-01-01", period_end="2026-02-01")
        self.assertEqual(ground_plan(revenue, "Doanh thu GBP tháng 1/2026?", {}, context()).status, "ready")
        null_plan = QueryPlan(status="ready", metric="row_count", table="retail.customers",
                              filters=[PlanFilter(column="retail.customers.name", op="is_null")])
        self.assertEqual(ground_plan(null_plan, "Có bao nhiêu khách hàng thiếu tên (name IS NULL)?", {}, context()).status, "ready")

    def test_schema_pins_base_table_and_requested_projection(self):
        """Grammar biết chắc bảng gốc/cột cần trả thì schema chỉ cho đúng giá trị đó."""
        from insightagent.agent.planning.grammar import expected_base, requested_projection
        self.assertEqual(expected_base("Dữ liệu bán hàng có bao nhiêu loại tiền tệ khác nhau?", {}, RETAIL), "order_lines")
        self.assertEqual(expected_base("Tổng doanh thu GBP?", {}, RETAIL), "order_lines")
        self.assertEqual(requested_projection("Liệt kê tên tất cả sản phẩm.", "retail.products", context()), {"retail.products.name"})
        self.assertEqual(requested_projection("Liệt kê id và name sản phẩm có category Furniture", "retail.products", context()),
                         {"retail.products.id", "retail.products.name"})
        payload = {"question": "Liệt kê tên tất cả sản phẩm.", "previous": {},
                   "columns": {"retail.products": ["id", "name", "category"], "retail.orders": ["id"]},
                   "_base": "retail.products", "_columns": ["retail.products.name"], "_metric": "inspect"}
        request = prepare_request(QueryPlanDraft, "Extract a plan", payload)
        properties = request.schema["properties"]
        self.assertEqual(properties["table"]["enum"], ["retail.products"])
        self.assertEqual(properties["columns"]["items"]["enum"], ["retail.products.name"])
        self.assertEqual((properties["columns"]["minItems"], properties["columns"]["maxItems"]), (1, 1))
        self.assertFalse({"_base", "_columns", "_metric"} & set(request.payload))
        # Model vẫn tự thêm cột (nhà cung cấp không ép schema) thì grounding từ chối như cũ.
        extra = QueryPlan(status="ready", metric="inspect", table="retail.products",
                          columns=["retail.products.id", "retail.products.name"])
        with self.assertRaisesRegex(LiveError, "PLAN_NEEDS_INPUT"):
            ground_plan(extra, "Liệt kê tên tất cả sản phẩm.", {}, context())

    def test_plural_marker_is_not_a_filter_value(self):
        """"tên các khách hàng": "các" là từ số nhiều, không bắt buộc filter theo tên."""
        plan = QueryPlan(status="ready", metric="inspect", table="retail.customers", columns=["retail.customers.name"],
                         filters=[PlanFilter(column="retail.customers.region", op="eq", value="South")])
        self.assertEqual(ground_plan(plan, "Liệt kê tên các khách hàng ở khu vực South.", {}, context()).status, "ready")

    def test_total_quantity_question_is_quantity_even_with_bao_nhieu(self):
        """"Tổng số lượng ... là bao nhiêu?" là SUM(quantity), không phải đếm dòng."""
        from insightagent.agent.planning.grammar import expected_base, expected_metric
        question = "Tổng số lượng sản phẩm bán ra của các đơn hợp lệ là bao nhiêu?"
        self.assertEqual((expected_metric(question, {}, RETAIL), expected_base(question, {}, RETAIL)), ("quantity", "order_lines"))
        # Model gắn nhầm bảng cho cột eligible vẫn được hiểu là điều kiện KPI có sẵn, không gây lỗi.
        plan = QueryPlan(status="ready", metric="quantity", table="retail.order_lines",
                         filters=[PlanFilter(column="retail.order_lines.eligible", op="eq", value="true")])
        grounded = ground_plan(plan, question, {}, context())
        self.assertEqual(grounded.filters, [])
        self.assertIn('SUM("t0"."quantity")', compile_plan(grounded, context())[0])
