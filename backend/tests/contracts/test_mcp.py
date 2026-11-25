"""Integration test MCP stdio thực, không cần LLM hay PostgreSQL (truy vấn nguồn thật ở integration)."""
import asyncio
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4
import mcp.client.stdio as stdio_transport

from insightagent.mcp.client import connect, MCPToolError, MCPConnectionError


class MCPTests(unittest.TestCase):
    # Phát hiện sandbox chặn IPC trước khi mở event loop, tránh treo test không rõ nguyên nhân.
    @classmethod
    def setUpClass(cls):
        left, right = socket.socketpair()
        try:
            left.send(b'x')
        except PermissionError as exc:
            raise RuntimeError("MCP tests cần IPC local; sandbox chặn socketpair.send.") from exc
        finally:
            left.close()
            right.close()

    # Server chỉ công bố ba tool nguồn database, mỗi tool có output schema; tham số sai bị chặn ở client.
    def test_discovery_publishes_only_database_tools_and_validates_arguments(self):
        async def scenario():
            with TemporaryDirectory() as directory:
                async with connect(Path(directory)) as client:
                    self.assertEqual(set(client.tools), {'list_source_tables', 'get_source_context', 'execute_source_sql'})
                    for tool in client.tools.values():
                        self.assertIsNotNone(tool.output_schema)
                    with self.assertRaisesRegex(MCPToolError, 'SOURCE_NOT_FOUND'):
                        await client.call('list_source_tables', {'source_id': str(uuid4())})
                    for name, arguments in (
                            ('list_source_tables', {'source_id': 'not-a-uuid'}),
                            ('get_source_context', {'source_id': str(uuid4()), 'tables': ['a', 'b', 'c', 'd', 'e']}),
                            ('execute_source_sql', {'source_id': str(uuid4()), 'sql': 'SELECT 1', 'schema_revision': 'x',
                                                    'tables': ['a'], 'row_limit': 501}),
                            ('list_source_tables', {'source_id': str(uuid4()), 'extra': 1})):
                        with self.subTest(name=name), self.assertRaisesRegex(MCPToolError, 'INVALID_ARGUMENT'):
                            await client.call(name, arguments)
        asyncio.run(asyncio.wait_for(scenario(), 20))

    # Dùng file làm storage không hợp lệ để kiểm tra client chuẩn hóa lỗi startup.
    def test_startup_failure_is_connection_error(self):
        async def scenario():
            with TemporaryDirectory() as directory:
                invalid = Path(directory) / 'not-a-directory'
                invalid.write_text('temporary file')
                with self.assertRaises(MCPConnectionError):
                    async with connect(invalid, read_timeout=2):
                        self.fail('Server không được khởi động với storage là file')
        asyncio.run(asyncio.wait_for(scenario(), 10))

    # Theo dõi process thật khi đóng bình thường hoặc kill server lúc rảnh; không được treo hay rò process.
    def test_server_disconnect_and_normal_shutdown_reap_process(self):
        async def scenario():
            processes = []
            original = stdio_transport._create_platform_compatible_process

            async def capture(*args, **kwargs):
                process = await original(*args, **kwargs)
                processes.append(process)
                return process

            arguments = {'source_id': str(uuid4())}
            with TemporaryDirectory() as directory:
                root = Path(directory)
                with patch.object(stdio_transport, '_create_platform_compatible_process', capture):
                    async with connect(root) as client:
                        with self.assertRaisesRegex(MCPToolError, 'SOURCE_NOT_FOUND'):
                            await client.call('list_source_tables', arguments)
                    self.assertIsNotNone(processes[-1].returncode)
                    async with connect(root, read_timeout=2) as client:
                        processes[-1].kill()
                        await processes[-1].wait()
                        with self.assertRaises(MCPConnectionError):
                            await client.call('list_source_tables', arguments)
                    self.assertIsNotNone(processes[-1].returncode)
        asyncio.run(asyncio.wait_for(scenario(), 20))


if __name__ == '__main__':
    unittest.main()
