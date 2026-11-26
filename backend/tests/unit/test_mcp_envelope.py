"""Từ chối envelope sai dù schema công bố chưa mô tả được ràng buộc chéo."""
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from insightagent.domain.models import SourceTableList
from insightagent.mcp.client import InsightMCPClient, MCPToolError
from insightagent.mcp.contracts import TypedToolResponse

TOOL = "list_source_tables"
CATALOG = {"source_id": "s", "tables": ["retail.orders"], "semantic_version": "unmapped", "semantics": {"status": "UNMAPPED"}}


class MCPEnvelopeTests(unittest.IsolatedAsyncioTestCase):
    """SDK giả chỉ trả một phản hồi; không mở process hay retry tool."""

    async def invoke(self, body, *, is_error=False):
        """Đi qua đường kiểm tra thật của adapter với schema của server."""
        sdk = SimpleNamespace(call_tool=AsyncMock(return_value=SimpleNamespace(
            structured_content=body, is_error=is_error)))
        client = InsightMCPClient(sdk)
        client.tools[TOOL] = SimpleNamespace(input_schema={"type": "object", "properties": {}},
            output_schema=TypedToolResponse[SourceTableList].model_json_schema())
        try:
            return await client.call(TOOL, {})
        finally:
            sdk.call_tool.assert_awaited_once_with(TOOL, {})

    def body(self, **updates):
        """Dữ liệu envelope công khai, không có dữ liệu nguồn hay credentials."""
        return {"ok": True, "call_id": "audit-call", "tool": TOOL,
                "duration_ms": 1.0, "data": CATALOG, "error": None, **updates}

    async def test_valid_success_is_returned(self):
        response = await self.invoke(self.body())
        self.assertTrue(response["ok"])
        self.assertEqual(response["data"]["tables"], ["retail.orders"])

    async def test_invalid_outcome_is_rejected(self):
        """Không cho success/None đi tới workflow rồi mới phát sinh TypeError."""
        error = {"code": "SOURCE_UNAVAILABLE", "message": "Nguồn tạm dừng", "retryable": False}
        for ok, data, fault in ((True, None, None), (True, None, error), (False, None, None), (False, CATALOG, error)):
            with self.subTest(ok=ok, data=data, error=fault):
                with self.assertRaisesRegex(MCPToolError, "INVALID_RESPONSE"):
                    await self.invoke(self.body(ok=ok, data=data, error=fault), is_error=not ok)

    async def test_tool_and_transport_status_must_match(self):
        for body, flag in ((self.body(tool="execute_source_sql"), False), (self.body(), True),
                           (self.body(ok=False, data=None,
                                      error={"code": "SOURCE_UNAVAILABLE", "message": "Nguồn tạm dừng"}), False)):
            with self.subTest(body=body, flag=flag):
                with self.assertRaisesRegex(MCPToolError, "INVALID_RESPONSE"):
                    await self.invoke(body, is_error=flag)

    async def test_valid_error_keeps_code_and_never_retries(self):
        with self.assertRaisesRegex(MCPToolError, "SOURCE_UNAVAILABLE"):
            await self.invoke(self.body(ok=False, data=None,
                error={"code": "SOURCE_UNAVAILABLE", "message": "Nguồn tạm dừng"}), is_error=True)


if __name__ == "__main__":
    unittest.main()
