"""Adapter LLM cloud (Groq/Gemini) với HTTP giả; không gọi mạng thật và không cần API key thật."""
import json
import unittest
from unittest.mock import patch

from insightagent.agent.planning import QueryPlanDraft
from insightagent.agent.planning.models import TableSelection
from insightagent.agent.planning.schema import prepare_request
from insightagent.agent.providers.openai_compatible import OpenAICompatibleModel, strict_schema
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


def plan_request():
    payload = {"question": "Doanh thu GBP?", "previous": {},
               "columns": {"retail.order_lines": ["id", "net_amount", "currency"], "retail.orders": ["id", "eligible"]}}
    return prepare_request(QueryPlanDraft, "Extract a plan", payload)


class OpenAICompatibleModelTests(unittest.IsolatedAsyncioTestCase):
    async def generate(self, model, responses, request=None):
        sent = []
        clients = [Client(responses, sent)]
        with patch("insightagent.agent.providers.openai_compatible.httpx.AsyncClient", side_effect=lambda **_: clients[0]), \
             patch("insightagent.agent.providers.openai_compatible.asyncio.sleep") as sleep:
            result = await model.generate(request or plan_request())
        return result, sent, sleep

    async def test_groq_request_uses_fixed_endpoint_strict_schema_and_hides_reasoning(self):
        model = OpenAICompatibleModel("groq", FAKE_KEY, seed=0)
        draft = QueryPlanDraft(metric="revenue", table="retail.order_lines", currency="GBP").model_dump()
        result, sent, _ = await self.generate(model, [completion(draft)])
        url, body, headers = sent[0]
        self.assertEqual(url, "https://api.groq.com/openai/v1/chat/completions")
        self.assertEqual(headers["Authorization"], f"Bearer {FAKE_KEY}")
        self.assertEqual(body["model"], "openai/gpt-oss-20b")
        self.assertEqual((body["temperature"], body["seed"]), (0, 0))
        self.assertEqual((body["reasoning_effort"], body["include_reasoning"]), ("low", False))
        schema = body["response_format"]["json_schema"]
        self.assertTrue(schema["strict"])
        # Ràng buộc enum của planner vẫn còn nguyên sau khi chuyển sang strict.
        self.assertEqual(schema["schema"]["properties"]["currency"]["enum"], ["GBP"])
        self.assertEqual(result.currency, "GBP")
        self.assertEqual(model.usage[0]["provider"], "groq")
        self.assertNotIn(FAKE_KEY, json.dumps(model.usage))

    async def test_non_gpt_oss_model_gets_no_reasoning_parameters_and_unknown_provider_is_rejected(self):
        model = OpenAICompatibleModel("groq", FAKE_KEY, model="qwen/qwen3.8-27b")
        _, sent, _ = await self.generate(model, [completion({"tables": ["retail.orders"]})],
                                         prepare_request(TableSelection, "Select", {"question": "x", "previous": {}, "allowed_tables": ["retail.orders"]}))
        _, body, _ = sent[0]
        self.assertEqual(body["model"], "qwen/qwen3.8-27b")
        self.assertNotIn("reasoning_effort", body)
        self.assertNotIn("seed", body)
        with self.assertRaises(ValueError):
            OpenAICompatibleModel("gemini", FAKE_KEY)

    def test_strict_schema_requires_every_property_without_changing_allowed_values(self):
        schema = strict_schema(plan_request().schema)
        plan_filter = schema["$defs"]["PlanFilter"]
        self.assertEqual(set(plan_filter["required"]), set(plan_filter["properties"]))
        self.assertFalse(plan_filter["additionalProperties"])
        # `value` vẫn cho phép null nên tập giá trị hợp lệ không đổi.
        self.assertIn({"type": "null"}, plan_filter["properties"]["value"]["anyOf"])

    async def test_transient_overload_is_retried_with_backoff_then_succeeds(self):
        model = OpenAICompatibleModel("groq", FAKE_KEY, max_attempts=3)
        responses = [Response(503, {"error": {"code": "service_unavailable"}}), Response(429, {}),
                     completion({"tables": ["retail.orders"]})]
        result, sent, sleep = await self.generate(model, responses,
                                                  prepare_request(TableSelection, "Select", {"question": "x", "previous": {}, "allowed_tables": ["retail.orders"]}))
        self.assertEqual(result.tables, ["retail.orders"])
        self.assertEqual(len(sent), 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1.0, 2.0])

    async def test_errors_map_to_stable_codes_without_leaking_key_or_body(self):
        cases = [([Response(429, {})] * 3, "LLM_RATE_LIMITED"),
                 ([Response(429, {}, {"retry-after": "120"})], "LLM_RATE_LIMITED"),
                 ([Response(400, {"error": {"code": "json_validate_failed", "message": "prompt text"}})], "LLM_SCHEMA_CONFLICT"), ([Response(401, {"error": FAKE_KEY})], "LLM_AUTH"),
                 ([Response(400, {"error": "schema"})], "LLM_REQUEST_REJECTED"), ([Response(503, {})] * 3, "LLM_UNAVAILABLE"),
                 ([completion("not json")], "LLM_INVALID_OUTPUT"), ([completion({"tables": []}, finish="length")], "LLM_OUTPUT_LIMIT"),
                 ([Response(200, ValueError("bad json"))], "LLM_INVALID_OUTPUT")]
        for responses, code in cases:
            with self.subTest(code=code):
                model = OpenAICompatibleModel("groq", FAKE_KEY, max_attempts=3)
                with self.assertRaises(LiveError) as raised:
                    await self.generate(model, list(responses))
                self.assertEqual(raised.exception.code, code)
                self.assertNotIn(FAKE_KEY, str(raised.exception))

    async def test_rate_limit_waits_for_retry_after_within_cap(self):
        model = OpenAICompatibleModel("groq", FAKE_KEY)
        responses = [Response(429, {}, {"retry-after": "7"}), completion({"tables": ["retail.orders"]})]
        result, sent, sleep = await self.generate(model, responses,
                                                  prepare_request(TableSelection, "Select", {"question": "x", "previous": {}, "allowed_tables": ["retail.orders"]}))
        self.assertEqual(result.tables, ["retail.orders"])
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [7.0])

    async def test_model_cannot_send_its_own_routing_status(self):
        draft = QueryPlanDraft(metric="revenue", table="retail.order_lines", currency="GBP").model_dump()
        with self.assertRaisesRegex(LiveError, "LLM_INVALID_OUTPUT"):
            await self.generate(OpenAICompatibleModel("groq", FAKE_KEY), [completion({**draft, "status": "ready"})])

    def test_constructor_rejects_unknown_provider_and_hides_key(self):
        with self.assertRaises(ValueError):
            OpenAICompatibleModel("openai", FAKE_KEY)
        for key in ("", "has space"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                OpenAICompatibleModel("groq", key)
        model = OpenAICompatibleModel("groq", FAKE_KEY, model="qwen/qwen3.8-27b")
        self.assertEqual(model.model, "qwen/qwen3.8-27b")
        self.assertNotIn(FAKE_KEY, repr(model))


if __name__ == "__main__":
    unittest.main()
