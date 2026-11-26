"""Test workflow bằng kế hoạch/công cụ giả; không tuyên bố chất lượng model thật."""
import asyncio
import unittest
from uuid import uuid4
from insightagent.agent.workflow import LocalAgent, TableSelection
from insightagent.agent.planning import QueryPlan
from insightagent.mcp.client import MCPToolError, MCPConnectionError
from tests.helpers.contexts import SOURCE_ID


from tests.helpers.agent import FakeModel, FakeClient, revenue_plan


class AgentTests(unittest.TestCase):
    def run_agent(self, model, client, previous=None, question="Doanh thu GBP?"):
        return asyncio.run(LocalAgent(model, client).run(question, SOURCE_ID, str(uuid4()), previous))

    def test_grounded_answer_and_one_success(self):
        client = FakeClient()
        outcome = self.run_agent(FakeModel(), client)
        self.assertEqual(outcome["status"], "succeeded", outcome)
        self.assertIn("330.00", outcome["answer"])
        self.assertEqual(outcome["llm_calls"], 2)
        self.assertEqual(sum(name == "execute_source_sql" for name, _ in client.calls), 1)
        self.assertEqual(outcome["confirmed"]["query_plan"]["currency"], "GBP")

    def test_clarification_and_followup_context(self):
        model = FakeModel([QueryPlan(status="needs_input", metric=None, clarification="Bạn chọn tiền tệ nào?")])
        client = FakeClient()
        previous = {"metric": "revenue", "currency": "GBP", "period_start": "2026-01-01"}
        result = self.run_agent(model, client, previous)
        self.assertEqual(result["status"], "needs_input")
        self.assertFalse(any(n == "execute_source_sql" for n, _ in client.calls))
        self.assertEqual(model.payloads[-1]["previous"], previous)

    def test_compiler_errors_are_not_repaired_by_model(self):
        client = FakeClient(MCPToolError("SQL_COLUMN", "bad column"))
        result = self.run_agent(FakeModel(), client)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["llm_calls"], 2)
        self.assertEqual(sum(name == "execute_source_sql" for name, _ in client.calls), 1)

    def test_unsupported_request_cannot_be_disguised_as_revenue(self):
        client = FakeClient()
        result = self.run_agent(FakeModel(), client, question="Lợi nhuận GBP?")
        self.assertEqual(result["decision"]["status"], "unsupported")
        self.assertFalse(any(name == "execute_source_sql" for name, _ in client.calls))

    def test_hallucinated_currency_and_period_require_clarification(self):
        for plan, question in [(revenue_plan(), "Doanh thu?"),
                               (revenue_plan(period_start="2026-01-01", period_end="2026-02-01"), "Doanh thu GBP?")]:
            client = FakeClient()
            result = self.run_agent(FakeModel([plan]), client, question=question)
            self.assertEqual(result["decision"]["status"], "needs_input")
            self.assertFalse(any(name == "execute_source_sql" for name, _ in client.calls))

    def test_permission_and_lost_response_are_not_retried(self):
        for error in [MCPToolError("SOURCE_PERMISSION", "denied"), MCPConnectionError("disconnected")]:
            client = FakeClient(error)
            result = self.run_agent(FakeModel(), client)
            self.assertEqual(result["status"], "failed")
            self.assertEqual(sum(name == "execute_source_sql" for name, _ in client.calls), 1)

    def test_deadline(self):
        class SlowModel(FakeModel):
            async def generate(self, *args):
                await asyncio.sleep(1)
        result = asyncio.run(LocalAgent(SlowModel(), FakeClient()).run("x", SOURCE_ID, str(uuid4()), deadline=0.01))
        self.assertEqual(result["error"]["code"], "RUN_TIMEOUT")

    def test_wrong_evidence_binding_and_untrusted_table_choice_stop(self):
        for key in ("source_id", "schema_revision", "semantic_version", "sql", "run_id"):
            class WrongBinding(FakeClient):
                async def call(self, name, args):
                    response = await super().call(name, args)
                    if name == "execute_source_sql":
                        response["data"][key] = "wrong"
                    return response
            self.assertEqual(self.run_agent(FakeModel(), WrongBinding())["error"]["code"], "INVALID_EVIDENCE")
        class InjectedModel(FakeModel):
            async def generate(self, request):
                return TableSelection(tables=["pg_catalog.pg_authid"])
        client = FakeClient()
        self.assertEqual(self.run_agent(InjectedModel(), client)["error"]["code"], "TABLE_NOT_ALLOWED")
        self.assertFalse(any(name == "execute_source_sql" for name, _ in client.calls))

    def test_invalid_model_json_does_not_execute(self):
        from insightagent.domain.models import AppError
        class InvalidModel(FakeModel):
            async def generate(self, *args):
                raise AppError("LLM_INVALID_OUTPUT", "invalid JSON")
        client = FakeClient()
        self.assertEqual(self.run_agent(InvalidModel(), client)["error"]["code"], "LLM_INVALID_OUTPUT")
        self.assertFalse(any(name == "execute_source_sql" for name, _ in client.calls))

    def test_unexpected_error_keeps_trace_and_result_link(self):
        # Code review #6: lỗi ngoài 4 loại đã biết từng thoát ra ngoài và làm mất trace/liên kết evidence.
        class MalformedResult(FakeClient):
            async def call(self, name, args):
                response = await super().call(name, args)
                if name == "execute_source_sql":
                    response["data"]["result_id"] = "11111111-1111-4111-8111-111111111111"
                    del response["data"]["truncated"]
                return response
        client = MalformedResult()
        outcome = self.run_agent(FakeModel(), client)
        self.assertEqual((outcome["status"], outcome["error"]["code"]), ("failed", "AGENT_INTERNAL_ERROR"))
        self.assertEqual(outcome["llm_calls"], 2)
        self.assertEqual(outcome["decision"]["status"], "ready")
        executed = [step for step in outcome["trace"] if step["step"] == "execute_source_sql"]
        self.assertEqual(executed[0]["result_id"], "11111111-1111-4111-8111-111111111111")
        self.assertEqual(outcome["trace"][-1], {"step": "internal_error", "code": "AGENT_INTERNAL_ERROR", "error_type": "KeyError"})
        self.assertEqual(sum(name == "execute_source_sql" for name, _ in client.calls), 1)

    def test_duplicate_table_selection_is_deduplicated_not_failed(self):
        # Code review #12: service từ chối danh sách bảng trùng; model nhỏ lặp bảng không được làm hỏng run.
        class RepeatingModel(FakeModel):
            async def generate(self, request):
                if request.output_type is TableSelection:
                    self.payloads.append(request.payload)
                    return TableSelection(tables=["retail.order_lines", "retail.orders", "retail.order_lines"])
                return await super().generate(request)
        client = FakeClient()
        outcome = self.run_agent(RepeatingModel(), client)
        self.assertEqual(outcome["status"], "succeeded", outcome)
        context_args = [args for name, args in client.calls if name == "get_source_context"]
        self.assertEqual(context_args[0]["tables"], ["retail.order_lines", "retail.orders"])

    def test_base_table_known_by_grammar_is_loaded_even_if_model_skips_it(self):
        """"Bao nhiêu loại tiền tệ" cần order_lines; model chỉ chọn orders thì vẫn nạp order_lines."""
        class NarrowModel(FakeModel):
            async def generate(self, request):
                if request.output_type is TableSelection:
                    self.payloads.append(request.payload)
                    return TableSelection(tables=["retail.orders"])
                return await super().generate(request)
        client = FakeClient()
        self.run_agent(NarrowModel(), client, question="Dữ liệu bán hàng có bao nhiêu loại tiền tệ khác nhau?")
        context_args = [args for name, args in client.calls if name == "get_source_context"]
        self.assertEqual(context_args[0]["tables"], ["retail.orders", "retail.order_lines"])

    def test_graph_matches_documented_flow_and_has_no_retry_loop(self):
        """Sơ đồ trong docstring workflow.py phải khớp graph thật; không có cạnh quay lại."""
        from insightagent.agent.workflow import GRAPH
        graph = GRAPH.get_graph()
        edges = {(edge.source, edge.target) for edge in graph.edges}
        self.assertEqual(edges, {
            ("__start__", "load_source_catalog"), ("load_source_catalog", "select_tables"),
            ("select_tables", "load_selected_context"), ("select_tables", "answer"),
            ("load_selected_context", "clarify_or_generate_sql"),
            ("clarify_or_generate_sql", "execute"), ("clarify_or_generate_sql", "answer"),
            ("execute", "validate"), ("validate", "answer"), ("answer", "__end__"),
        })
        # Chỉ một nhánh rẽ (ready → execute); execute không thể chạy lại trong cùng lượt.
        self.assertEqual({edge.source for edge in graph.edges if edge.conditional}, {"select_tables", "clarify_or_generate_sql"})
        self.assertEqual(sum(target == "execute" for _, target in edges), 1)

    def test_baseline_still_uses_one_sql_generation(self):
        outcome = asyncio.run(LocalAgent(FakeModel(), FakeClient(), baseline=True).run("Doanh thu GBP?", SOURCE_ID, str(uuid4())))
        self.assertEqual(outcome["status"], "succeeded")
        self.assertEqual(outcome["llm_calls"], 1)


class PinnedSchemaClarificationTests(unittest.TestCase):
    """Câu hỏi đòi cột ngoài context hoặc quá nhiều chiều nhóm: hỏi lại, không để run thất bại."""

    class Model:
        """Chọn đúng tập bảng cho trước; bị gọi lập kế hoạch là lỗi vì phải hỏi lại trước bước đó."""
        def __init__(self, tables):
            self.tables, self.calls = tables, 0

        async def generate(self, request):
            self.calls += 1
            if request.output_type is TableSelection:
                return TableSelection(tables=self.tables)
            raise AssertionError("Không được gọi model lập kế hoạch")

    class Client(FakeClient):
        """Context bị thu hẹp đúng tập bảng được chọn, như service thật."""
        async def call(self, name, args):
            response = await super().call(name, args)
            if name == "get_source_context":
                from insightagent.domain.models import SourceContext
                restricted = SourceContext.model_validate(response["data"])
                restricted.restrict_to(args["tables"])
                response["data"] = restricted.model_dump()
            return response

    def run_question(self, question, tables):
        model, client = self.Model(tables), self.Client()
        outcome = asyncio.run(LocalAgent(model, client).run(question, SOURCE_ID, str(uuid4())))
        return outcome, model, client

    def test_group_column_outside_selected_tables_asks_back(self):
        """Trước đây schema ép model nhóm theo customers.region dù context không có bảng customers,
        grounding báo PLAN_REJECTED và run thất bại."""
        outcome, model, client = self.run_question("Doanh thu GBP tháng 1/2026 theo khu vực",
                                                   ["retail.order_lines", "retail.orders"])
        self.assertEqual(outcome["status"], "needs_input", outcome)
        self.assertEqual(model.calls, 1)
        self.assertNotIn("execute_source_sql", [name for name, _ in client.calls])

    def test_more_groups_than_plan_allows_asks_back(self):
        """Trước đây schema đòi 4 chiều nhóm, Pydantic chỉ nhận 3 nên run thất bại LLM_INVALID_OUTPUT."""
        from insightagent.agent.planning.grammar import requested_groups
        from tests.helpers.contexts import context
        question = "Doanh thu GBP tháng 1/2026 theo khu vực, ngành hàng, trạng thái đơn, mã khách hàng"
        self.assertGreater(len(requested_groups(question, "retail.order_lines", context())), 3)
        outcome, model, _ = self.run_question(question, [table.name for table in context().tables])
        self.assertEqual(outcome["status"], "needs_input", outcome)
        self.assertIn("tối đa 3 chiều", outcome["answer"])
        self.assertEqual(model.calls, 1)
