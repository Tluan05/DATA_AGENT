"""Adapter Ollama local với HTTP giả; không gọi model thật, không có mạng hay key."""
import json
import unittest
from unittest.mock import patch

import httpx

from insightagent.agent.planning import QueryPlanDraft
from insightagent.agent.planning.output_schema import prepare_request
from insightagent.agent.providers.ollama import MAX_REQUEST_BYTES, OllamaModel
from insightagent.domain.models import AppError


class Response:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class Client:
    """Trả một phản hồi đã định (hoặc ném lỗi kết nối); ghi URL/body và tham số tạo client."""
    def __init__(self, response, sent, options):
        self.response, self.sent, self.options = response, sent, options

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def post(self, url, *, json):
        self.sent.append((url, json))
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def reply(draft: dict, **extra) -> Response:
    return Response(200, {"model": "qwen3:4b-instruct", "message": {"role": "assistant", "content": json.dumps(draft)},
                          "done_reason": "stop", "prompt_eval_count": 700, "eval_count": 90, **extra})


def plan_request(question="Doanh thu GBP thuộc KPI?", previous=None):
    payload = {"question": question, "previous": previous or {}, "_metrics": ["inspect", "row_count", "revenue"],
               "columns": {"retail.order_lines": ["id", "net_amount", "currency"], "retail.orders": ["id", "eligible"]}}
    return prepare_request(QueryPlanDraft, "Extract a plan", payload)


class OllamaModelTests(unittest.IsolatedAsyncioTestCase):
    async def generate(self, response, *, request=None, seed=None, model=None):
        sent, options = [], []

        def make_client(**kwargs):
            options.append(kwargs)
            return Client(response, sent, options)
        with patch("insightagent.agent.providers.ollama.httpx.AsyncClient", side_effect=make_client):
            model = model or OllamaModel(seed=seed)
            result = await model.generate(request or plan_request())
        return result, sent, options, model

    async def test_schema_is_enforced_by_format_and_shown_to_model(self):
        draft = QueryPlanDraft(metric="revenue", table="retail.order_lines", currency="GBP").model_dump()
        result, sent, options, model = await self.generate(reply(draft), seed=0)
        url, body = sent[0]
        self.assertEqual(url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual(body["model"], "qwen3:4b-instruct")
        self.assertEqual(body["format"]["properties"]["currency"]["enum"], ["GBP"])
        self.assertNotIn("status", body["format"]["properties"])
        self.assertEqual(json.loads(body["messages"][0]["content"].split("\nJSON schema:\n")[1]), body["format"])
        self.assertEqual((body["options"]["temperature"], body["options"]["num_ctx"], body["options"]["seed"]), (0, 8192, 0))
        self.assertFalse(body["stream"])
        self.assertNotIn("think", body)  # Model instruct không có chế độ suy luận; không gửi cờ think.
        self.assertFalse(options[0]["trust_env"])  # Không đi qua proxy hệ thống.
        self.assertEqual(result.currency, "GBP")
        # Usage chỉ có số đo, không có prompt hay nội dung trả lời.
        self.assertEqual(model.usage[0]["prompt_tokens"], 700)
        self.assertNotIn("Extract a plan", json.dumps(model.usage))

    async def test_pins_next_to_anyof_are_enforceable_by_ollama_grammar(self):
        """Ollama bỏ qua `enum` cạnh `anyOf`: metric/kỳ đã ghim phải thành `enum` thuần trong `format`."""
        request = prepare_request(QueryPlanDraft, "Extract a plan", {
            "question": "Còn tháng 2/2026?", "previous": {"period_start": "2026-01-01"}, "_metric": "revenue",
            "_metrics": ["inspect", "row_count", "revenue"], "columns": {"retail.order_lines": ["id"]}})
        self.assertIn("anyOf", request.schema["properties"]["metric"])
        draft = QueryPlanDraft(metric="revenue", table="retail.order_lines", period_start="2026-02-01",
                               period_end="2026-03-01").model_dump()
        _, sent, _, _ = await self.generate(reply(draft), request=request)
        decoding = sent[0][1]["format"]["properties"]
        self.assertEqual(decoding["metric"], {"enum": ["revenue"]})
        self.assertEqual(decoding["period_start"], {"enum": ["2026-02-01"]})
        # Biên không ghim (anyOf không kèm enum) giữ nguyên.
        self.assertIn("anyOf", decoding["count_distinct"])

    async def test_only_local_addresses_are_accepted(self):
        for url in ("https://api.groq.com", "http://example.com:11434", "http://user:pass@127.0.0.1:11434", "ftp://127.0.0.1"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                OllamaModel(url)
        self.assertEqual(OllamaModel("http://host.docker.internal:11434/").base_url, "http://host.docker.internal:11434")

    async def test_context_is_checked_before_sending_never_truncated_by_runtime(self):
        sent = []
        with patch("insightagent.agent.providers.ollama.httpx.AsyncClient", return_value=Client(None, sent, [])):
            with self.assertRaisesRegex(AppError, "CONTEXT_TOO_LARGE"):
                await OllamaModel().generate(plan_request(question="a" * MAX_REQUEST_BYTES))
        self.assertEqual(sent, [])

    async def test_runtime_failures_have_stable_codes_and_are_not_retried(self):
        draft = QueryPlanDraft(metric="revenue", table="retail.order_lines", currency="GBP").model_dump()
        cases = ((httpx.ConnectError("refused"), "LLM_UNAVAILABLE"), (Response(404, {"error": "model not found"}), "LLM_CONFIG"),
                 (Response(500, {"error": "boom"}), "LLM_UNAVAILABLE"), (Response(200, ValueError("not json")), "LLM_INVALID_OUTPUT"),
                 (Response(200, ["not", "an", "object"]), "LLM_INVALID_OUTPUT"),
                 (reply(draft, done_reason="length"), "LLM_OUTPUT_LIMIT"),
                 (reply({**draft, "status": "ready"}), "LLM_INVALID_OUTPUT"),
                 (reply({**draft, "period_end": "2:00:00"}), "LLM_INVALID_OUTPUT"))
        for response, code in cases:
            with self.subTest(code=code, response=type(response).__name__):
                sent = []
                with patch("insightagent.agent.providers.ollama.httpx.AsyncClient", return_value=Client(response, sent, [])):
                    with self.assertRaisesRegex(AppError, code):
                        await OllamaModel().generate(plan_request())
                self.assertEqual(len(sent), 1)

    async def test_forbidding_bounds_constrain_decoding_and_are_rechecked(self):
        """Biên cấm (filters tối đa 0) ràng buộc lúc giải mã; output vượt biên vẫn bị từ chối khi kiểm lại."""
        from insightagent.agent.planning import planning_bounds
        from tests.helpers.contexts import context
        question = "Doanh thu GBP tháng 1/2026?"
        payload = {"question": question, "previous": {}, "columns": {"retail.order_lines": ["id", "net_amount", "currency"]},
                   "_bounds": planning_bounds(question, {}, context()), "_metric": "revenue",
                   "_metrics": ["inspect", "row_count", "revenue"]}
        request = prepare_request(QueryPlanDraft, "Extract a plan", payload)
        extra = QueryPlanDraft(metric="revenue", table="retail.order_lines", currency="GBP", period_start="2026-01-01",
                               period_end="2026-02-01",
                               filters=[{"column": "retail.orders.eligible", "op": "is_null", "value": None}]).model_dump()
        sent = []
        with patch("insightagent.agent.providers.ollama.httpx.AsyncClient", return_value=Client(reply(extra), sent, [])):
            with self.assertRaisesRegex(AppError, "LLM_INVALID_OUTPUT"):
                await OllamaModel().generate(request)
        self.assertEqual(sent[0][1]["format"]["properties"]["filters"]["maxItems"], 0)

    async def test_schema_bounds_do_not_replace_business_validation(self):
        from insightagent.agent.planning import QueryPlan, planning_bounds, ground_plan
        from tests.helpers.contexts import context
        hints = planning_bounds("Doanh thu GBP tháng 1/2026?", {}, context())
        self.assertEqual(hints, {"columns": False, "count_distinct": False, "group_by": False, "filters": False, "order_by": False})
        # Model bỏ qua hints vẫn không được chạy: backend giữ kiểm kỳ/tiền tệ.
        with self.assertRaisesRegex(AppError, "PLAN_NEEDS_INPUT"):
            ground_plan(QueryPlan(status="ready", metric="revenue", table="retail.order_lines", currency="GBP"),
                        "Doanh thu GBP tháng 1/2026?", {}, context())


if __name__ == "__main__":
    unittest.main()
