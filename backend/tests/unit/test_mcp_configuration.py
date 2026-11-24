"""Root workspace đi cùng MCP server; storage test vẫn không kế thừa DB thật."""
import os
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, Mock, patch

from insightagent.mcp.client import connect


class MCPConfigurationTests(unittest.IsolatedAsyncioTestCase):
    async def test_workspace_override_is_forwarded_only_for_default_storage(self):
        """Không mở process; kiểm cấu hình truyền qua ranh giới parent/server."""
        for root in (None, Path("/unit-storage")):
            transport = AsyncMock()
            adapter = Mock(discover=AsyncMock())
            with self.subTest(explicit=root is not None), \
                    patch.dict(os.environ, {"INSIGHTAGENT_PROJECT_ROOT": "/unit-workspace",
                                           "DATABASE_URL": "sqlite:///test-only.sqlite3"}, clear=True), \
                    patch("insightagent.mcp.client.workspace_root", return_value=Path("/unit-workspace")), \
                    patch("insightagent.mcp.client.Client", return_value=transport) as client, \
                    patch("insightagent.mcp.client.InsightMCPClient", return_value=adapter):
                async with connect(root):
                    pass
                parameters = client.call_args.args[0]
                self.assertEqual(parameters.cwd, "/unit-workspace")
                if root is None:
                    self.assertEqual(parameters.env["INSIGHTAGENT_PROJECT_ROOT"], "/unit-workspace")
                    self.assertEqual(parameters.env["DATABASE_URL"], "sqlite:///test-only.sqlite3")
                else:
                    self.assertEqual(parameters.env, {})
                adapter.discover.assert_awaited_once()
