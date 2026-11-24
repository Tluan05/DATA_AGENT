"""Từ chối envelope sai dù schema công bố chưa mô tả được ràng buộc chéo."""
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from insightagent.domain.models import SourceTableList
from insightagent.mcp.client import InsightMCPClient, MCPToolError
from insightagent.mcp.contracts import LiveToolResponse, ToolResponse


class MCPEnvelopeTests(unittest.IsolatedAsyncioTestCase):
    """SDK giả chỉ trả một phản hồi; không mở process hay retry tool."""

    async def invoke(self, body, *, is_error=False, live=False):
        """Đi qua đường kiểm tra thật của adapter với schema của server."""
        sdk = SimpleNamespace(call_tool=AsyncMock(return_value=SimpleNamespace(
            structured_content=body, is_error=is_error)))
        client = InsightMCPClient(sdk)
        name = "list_source_tables" if live else "get_dataset_context"
        client.tools[name] = SimpleNamespace(input_schema={"type": "object", "properties": {}},
            output_schema=(LiveToolResponse[SourceTableList] if live else ToolResponse).model_json_schema())
        try:
            return await client.call(name, {})
        finally:
            sdk.call_tool.assert_awaited_once_with(name, {})

    def body(self, **updates):
        """Dữ liệu envelope công khai, không có dữ liệu nguồn hay credentials."""
        return {"ok": True, "call_id": "audit-call", "tool": "get_dataset_context",
                "duration_ms": 1.0, "data": {}, "error": None, **updates}

    async def test_success_can_have_empty_data(self):
        response = await self.invoke(self.body())
        self.assertTrue(response["ok"])
        self.assertEqual(response["data"], {})

    async def test_invalid_outcome_is_rejected_for_file_and_live(self):
        """Không cho success/None đi tới workflow rồi mới phát sinh TypeError."""
        error = {"code": "SOURCE_UNAVAILABLE", "message": "Nguồn tạm dừng", "retryable": False}
        for live in (False, True):
            name = "list_source_tables" if live else "get_dataset_context"
            for ok, data, fault in ((True, None, None), (True, None, error),
                                    (False, None, None), (False, {}, error)):
                with self.subTest(live=live, ok=ok, data=data, error=fault):
                    with self.assertRaisesRegex(MCPToolError, "INVALID_RESPONSE"):
                        await self.invoke(self.body(tool=name, ok=ok, data=data, error=fault),
                                          is_error=not ok, live=live)

    async def test_tool_and_transport_status_must_match(self):
        for body, flag in ((self.body(tool="execute_sql"), False), (self.body(), True),
                           (self.body(ok=False, data=None,
                                      error={"code": "SOURCE_UNAVAILABLE", "message": "Nguồn tạm dừng"}), False)):
            with self.subTest(body=body, flag=flag):
                with self.assertRaisesRegex(MCPToolError, "INVALID_RESPONSE"):
                    await self.invoke(body, is_error=flag)

    async def test_valid_error_keeps_code_and_never_retries(self):
        with self.assertRaisesRegex(MCPToolError, "SOURCE_UNAVAILABLE"):
            await self.invoke(self.body(ok=False, data=None,
                error={"code": "SOURCE_UNAVAILABLE", "message": "Nguồn tạm dừng"}), is_error=True)


class DatasetToolErrorMappingTests(unittest.TestCase):
    """Code review #10: chỉ lỗi không-tồn-tại thật mới là DATASET_NOT_FOUND; LiveError giữ mã."""

    def tools(self):
        from insightagent.mcp.tools.datasets import register_dataset_tools
        registered = {}
        server = SimpleNamespace(tool=lambda **_: lambda function: registered.setdefault(function.__name__, function))
        register_dataset_tools(server, service=object())
        return registered

    def code(self, result):
        return result.structured_content["error"]["code"]

    def test_errors_keep_their_own_codes(self):
        from unittest.mock import patch
        from uuid import uuid4
        from insightagent.domain.errors import DatasetNotFound, LiveError
        tools = self.tools()
        for error, expected in ((DatasetNotFound("Dataset không tồn tại"), "DATASET_NOT_FOUND"),
                                (KeyError("exact_duplicate_excess_rows"), "INTERNAL_ERROR")):
            with self.subTest(error=error), patch("insightagent.mcp.tools.datasets.context_service", side_effect=error):
                self.assertEqual(self.code(tools["get_dataset_context"](dataset_id=uuid4(), version=1)), expected)
        with patch("insightagent.mcp.tools.datasets.execute_query",
                   side_effect=LiveError("RESULT_EXISTS", "Result đã tồn tại; không ghi đè evidence")):
            result = tools["execute_sql"](dataset_id=uuid4(), version=1, sql="SELECT 1 FROM records")
        self.assertEqual(self.code(result), "RESULT_EXISTS")
        self.assertEqual(str(DatasetNotFound("Dataset không tồn tại")), "Dataset không tồn tại")
