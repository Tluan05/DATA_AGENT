"""Adapter Groq với HTTP giả; không gọi mạng thật và không cần API key thật."""
import json
import unittest
from unittest.mock import patch

from insightagent.agent.planning import QueryPlanDraft
from insightagent.agent.planning.models import TableSelection
from insightagent.agent.planning.schema import prepare_request
from insightagent.agent.providers.groq import GroqModel, strict_schema
from insightagent.domain.models import LiveError

FAKE_KEY = "test-key-not-real"


class Response:
    def __init__(self, status, body, headers=None):
        self.status_code, self._body, self.headers = status, body, headers or {}

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class Client:
    """Trả lần lượt các phản hồi đã định; ghi URL/body/header của từng lần gửi."""
    def __init__(self, responses, sent):
        self.responses, self.sent = responses, sent

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def post(self, url, *, json, headers):
        self.sent.append((url, json, headers))
        return self.responses.pop(0)


def completion(content: dict | str, finish="stop"):
    text = content if isinstance(content, str) else json.dumps(content)
    return Response(200, {"choices": [{"finish_reason": finish, "message": {"role": "assistant", "content": text}}],
                          "usage": {"prompt_tokens": 120, "completion_tokens": 30}})


def plan_request(question="Doanh thu GBP thuộc KPI?", previous=None):
    payload = {"question": question, "previous": previous or {},
               "columns": {"retail.order_lines": ["id", "net_amount", "currency"], "retail.orders": ["id", "eligible"]}}
    return prepare_request(QueryPlanDraft, "Extract a plan", payload)


def table_request():
    return prepare_request(TableSelection, "Select", {"question": "x", "previous": {}, "allowed_tables": ["retail.orders"]})


class GroqModelTests(unittest.IsolatedAsyncioTestCase):
    async def generate(self, model, responses, request=None):
        sent = []
        client = Client(responses, sent)
        with patch("insightagent.agent.providers.groq.httpx.AsyncClient", side_effect=lambda **_: client), \
             patch("insightagent.agent.providers.groq.asyncio.sleep") as sleep:
            result = await model.generate(request or plan_request())
        return result, sent, sleep

    async def test_request_uses_fixed_endpoint_strict_schema_and_hides_reasoning(self):
        model = GroqModel(FAKE_KEY, seed=0)
        draft = QueryPlanDraft(metric="revenue", table="retail.order_lines", currency="GBP").model_dump()
        result, sent, _ = await self.generate(model, [completion(draft)])
        url, body, headers = sent[0]
        self.assertEqual(url, "https://api.groq.com/openai/v1/chat/completions")
        self.assertEqual(headers["Authorization"], f"Bearer {FAKE_KEY}")
        self.assertEqual(body["model"], "openai/gpt-oss-20b")
        self.assertEqual((body["temperature"], body["seed"]), (0, 0))
        self.assertEqual((body["reasoning_effort"], body["include_reasoning"]), ("low", False))
        self.assertTrue(body["response_format"]["json_schema"]["strict"])
        self.assertEqual(result.currency, "GBP")
        self.assertEqual(model.usage[0]["provider"], "groq")
        self.assertNotIn(FAKE_KEY, json.dumps(model.usage))

    async def test_backend_owns_status_and_schema_pins_tables_and_currency(self):
        draft = QueryPlanDraft(metric="revenue", table="retail.order_lines", currency="GBP").model_dump()
        _, sent, _ = await self.generate(GroqModel(FAKE_KEY), [completion(draft)])
        schema = sent[0][1]["response_format"]["json_schema"]["schema"]
        properties = schema["properties"]
        self.assertNotIn("status", properties)
        self.assertNotIn("clarification", properties)
        self.assertEqual(properties["table"]["enum"], ["retail.order_lines", "retail.orders"])
        self.assertEqual(properties["currency"]["enum"], ["GBP"])
        self.assertEqual(schema["required"], list(properties))
        self.assertNotIn("seed", sent[0][1])

    async def test_absent_currency_is_null_and_followup_uses_confirmed_currency(self):
        empty = QueryPlanDraft(metric="row_count", table="retail.orders").model_dump()
        _, sent, _ = await self.generate(GroqModel(FAKE_KEY), [completion(empty)], plan_request("Đếm dòng thuộc KPI?"))
        self.assertEqual(sent[0][1]["response_format"]["json_schema"]["schema"]["properties"]["currency"]["enum"], [None])
        _, sent, _ = await self.generate(GroqModel(FAKE_KEY), [completion(empty)],
                                         plan_request("Còn tháng trước?", {"currency": "USD"}))
        self.assertEqual(sent[0][1]["response_format"]["json_schema"]["schema"]["properties"]["currency"]["enum"], ["USD"])

    async def test_non_gpt_oss_model_gets_no_reasoning_parameters(self):
        _, sent, _ = await self.generate(GroqModel(FAKE_KEY, model="qwen/qwen3.8-27b"),
                                         [completion({"tables": ["retail.orders"]})], table_request())
        body = sent[0][1]
        self.assertEqual(body["model"], "qwen/qwen3.8-27b")
        self.assertNotIn("reasoning_effort", body)

    def test_strict_schema_requires_every_property_without_changing_allowed_values(self):
        schema = strict_schema(plan_request().schema)
        plan_filter = schema["$defs"]["PlanFilter"]
        self.assertEqual(set(plan_filter["required"]), set(plan_filter["properties"]))
        self.assertFalse(plan_filter["additionalProperties"])
        # `value` vẫn cho phép null nên tập giá trị hợp lệ không đổi.
        self.assertIn({"type": "null"}, plan_filter["properties"]["value"]["anyOf"])

    async def test_transient_overload_is_retried_with_backoff_then_succeeds(self):
        model = GroqModel(FAKE_KEY, max_attempts=3)
        responses = [Response(503, {"error": {"code": "service_unavailable"}}), Response(429, {}),
                     completion({"tables": ["retail.orders"]})]
        result, sent, sleep = await self.generate(model, responses, table_request())
        self.assertEqual(result.tables, ["retail.orders"])
        self.assertEqual(len(sent), 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1.0, 2.0])

    async def test_rate_limit_waits_for_retry_after_within_cap(self):
        responses = [Response(429, {}, {"retry-after": "7"}), completion({"tables": ["retail.orders"]})]
        result, _, sleep = await self.generate(GroqModel(FAKE_KEY), responses, table_request())
        self.assertEqual(result.tables, ["retail.orders"])
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [7.0])

    async def test_errors_map_to_stable_codes_without_leaking_key_or_body(self):
        cases = [([Response(429, {})] * 3, "LLM_RATE_LIMITED"),
                 ([Response(429, {}, {"retry-after": "120"})], "LLM_RATE_LIMITED"),
                 ([Response(400, {"error": {"code": "json_validate_failed", "message": "prompt text"}})], "LLM_SCHEMA_CONFLICT"),
                 ([Response(401, {"error": FAKE_KEY})], "LLM_AUTH"),
                 ([Response(400, {"error": "schema"})], "LLM_REQUEST_REJECTED"), ([Response(503, {})] * 3, "LLM_UNAVAILABLE"),
                 ([completion("not json")], "LLM_INVALID_OUTPUT"), ([completion({"tables": []}, finish="length")], "LLM_OUTPUT_LIMIT"),
                 ([Response(200, ValueError("bad json"))], "LLM_INVALID_OUTPUT")]
        for responses, code in cases:
            with self.subTest(code=code):
                with self.assertRaises(LiveError) as raised:
                    await self.generate(GroqModel(FAKE_KEY, max_attempts=3), list(responses))
                self.assertEqual(raised.exception.code, code)
                self.assertNotIn(FAKE_KEY, str(raised.exception))

    async def test_malformed_json_roots_stop_with_controlled_error(self):
        """JSON root ngoài object hoặc thiếu choices phải thành lỗi model có mã, không AttributeError."""
        for payload in (None, [], "not an object", 42, {"choices": []}, {"choices": ["x"]}):
            with self.subTest(payload=payload), self.assertRaisesRegex(LiveError, "LLM_INVALID_OUTPUT"):
                await self.generate(GroqModel(FAKE_KEY), [Response(200, payload)], table_request())

    async def test_model_cannot_send_routing_status_or_invalid_iso_dates(self):
        draft = QueryPlanDraft(metric="revenue", table="retail.order_lines", currency="GBP").model_dump()
        for bad in ({**draft, "status": "ready"}, {**draft, "period_end": "2:00:00"}):
            with self.subTest(bad=bad), self.assertRaisesRegex(LiveError, "LLM_INVALID_OUTPUT"):
                await self.generate(GroqModel(FAKE_KEY), [completion(bad)])

    async def test_context_budget_is_enforced_before_sending(self):
        sent = []
        with patch("insightagent.agent.providers.groq.httpx.AsyncClient", side_effect=lambda **_: Client([], sent)):
            with self.assertRaisesRegex(LiveError, "CONTEXT_TOO_LARGE"):
                await GroqModel(FAKE_KEY).generate(plan_request("a" * 13000))
        self.assertEqual(sent, [])

    def test_constructor_validates_key_and_hides_it(self):
        for key in ("", "has space"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                GroqModel(key)
        model = GroqModel(FAKE_KEY, model="qwen/qwen3.8-27b")
        self.assertEqual(model.model, "qwen/qwen3.8-27b")
        self.assertNotIn(FAKE_KEY, repr(model))


if __name__ == "__main__":
    unittest.main()
