"""Chuỗi làm rõ của RunService: câu mới không bị dính vào yêu cầu đang chờ mãi mãi.

Dùng repository bộ nhớ và Agent giả theo kịch bản; không mở catalog, MCP hay model thật.
"""
from contextlib import asynccontextmanager
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from insightagent.database.postgres.demo import semantic_contract
from tests.helpers.contexts import SOURCE_ID
from insightagent.services.runs import RunService

CONVERSATION = "c-1"


class MemoryRuns:
    """Repository tối thiểu: giữ context hội thoại và body run cuối cùng trong bộ nhớ."""
    def __init__(self, context: dict | None = None):
        self.context = dict(context or {})
        self.runs: dict[str, dict] = {}

    def conversation(self, identifier):
        return {"id": identifier, "source_id": SOURCE_ID, "context_json": json.dumps(self.context)}

    def submit(self, body):
        self.runs[body["run_id"]] = dict(body)

    def save(self, body):
        self.runs[body["run_id"]] = dict(body)

    def complete(self, body, context, trace):
        self.runs[body["run_id"]] = dict(body)
        self.context = dict(context)


class Sources:
    """Nguồn demo đã cấu hình; RunService chỉ đọc hợp đồng ngữ nghĩa để nhận biết câu hỏi mới."""
    def config(self, source_id):
        return SimpleNamespace(semantics=semantic_contract())


class ScriptedAgent:
    """Ghi lại câu hỏi Agent thật sự nhận và trả outcome theo thứ tự kịch bản."""
    questions: list[str] = []
    outcomes: list[dict] = []

    def __init__(self, model, client):
        pass

    async def run(self, question, source_id, run_id, previous, **kwargs):
        ScriptedAgent.questions.append(question)
        return ScriptedAgent.outcomes.pop(0)


@asynccontextmanager
async def no_client():
    yield None


NEEDS_INPUT = {"status": "needs_input", "answer": "Bạn cần làm rõ.", "trace": [], "llm_calls": 1}
FAILED = {"status": "failed", "error": {"code": "LLM_INVALID_OUTPUT", "message": "lỗi"}, "trace": []}
ANSWERED = {"status": "succeeded", "answer": "Đã trả lời.", "trace": [], "llm_calls": 1}


class ClarificationChainTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        ScriptedAgent.questions, ScriptedAgent.outcomes = [], []
        patcher = patch("insightagent.services.runs.LocalAgent", ScriptedAgent)
        patcher.start()
        self.addCleanup(patcher.stop)

    def service(self, repository):
        return RunService(Sources(), model_factory=object, client_factory=no_client, repository=repository)

    async def ask(self, service, question, outcome):
        ScriptedAgent.outcomes.append(outcome)
        body = service.submit(CONVERSATION, question)
        await service.task
        return service.repository.runs[body["run_id"]]

    async def test_clarifying_answer_is_joined_to_the_pending_request(self):
        runs = self.service(MemoryRuns())
        await self.ask(runs, "Doanh thu tháng 1/2026", NEEDS_INPUT)
        await self.ask(runs, "GBP", ANSWERED)
        self.assertEqual(ScriptedAgent.questions[-1], "Doanh thu tháng 1/2026\nNgười dùng làm rõ: GBP")
        # Trả lời câu hỏi "chỉ số nào?" bằng tên metric vẫn là làm rõ, không phải yêu cầu mới.
        await self.ask(runs, "Ngành hàng nào bán tốt nhất?", NEEDS_INPUT)
        await self.ask(runs, "doanh thu", ANSWERED)
        self.assertEqual(ScriptedAgent.questions[-1], "Ngành hàng nào bán tốt nhất?\nNgười dùng làm rõ: doanh thu")

    async def test_new_request_with_a_different_metric_is_not_glued(self):
        runs = self.service(MemoryRuns())
        await self.ask(runs, "Doanh thu tháng 1/2026", NEEDS_INPUT)
        await self.ask(runs, "Đếm số khách hàng", NEEDS_INPUT)
        self.assertEqual(ScriptedAgent.questions[-1], "Đếm số khách hàng")
        # Yêu cầu đang chờ giờ là câu mới, không phải chuỗi ghép.
        self.assertEqual(runs.repository.context["pending_question"], "Đếm số khách hàng")

    async def test_failed_run_clears_the_pending_request(self):
        runs = self.service(MemoryRuns())
        await self.ask(runs, "Doanh thu tháng 1/2026", NEEDS_INPUT)
        await self.ask(runs, "GBP", FAILED)
        self.assertNotIn("pending_question", runs.repository.context)
        await self.ask(runs, "Doanh thu GBP", ANSWERED)
        self.assertEqual(ScriptedAgent.questions[-1], "Doanh thu GBP")

    async def test_oversized_chain_fails_once_then_the_conversation_recovers(self):
        repository = MemoryRuns({"pending_question": "Doanh thu " + "x" * 6000})
        runs = self.service(repository)
        failed = await self.ask(runs, "GBP", ANSWERED)
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["error"]["code"], "CONTEXT_TOO_LARGE")
        # Outcome kịch bản chưa dùng vì lỗi xảy ra trước Agent; xóa để lượt sau dùng outcome mới.
        ScriptedAgent.outcomes.clear()
        self.assertNotIn("pending_question", repository.context)
        await self.ask(runs, "Doanh thu GBP", ANSWERED)
        self.assertEqual(ScriptedAgent.questions[-1], "Doanh thu GBP")


if __name__ == "__main__":
    unittest.main()
