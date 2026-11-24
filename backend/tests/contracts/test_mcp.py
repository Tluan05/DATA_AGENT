"""Integration test MCP stdio thực, không cần LLM hoặc dữ liệu người dùng."""
from tests.helpers.paths import ROOT
import asyncio
from io import BytesIO
import json
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import mcp.client.stdio as stdio_transport

import duckdb
from sqlalchemy import update

from insightagent.database.catalog import versions
from tests.helpers.services import dataset_service as DatasetService
from insightagent.services.dataset_context import MAX_CONTEXT_BYTES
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

    # Gọi server thật để kiểm tra schema, 18 đáp án, evidence, SQL policy, owner và version.
    def test_stdio_discovery_baseline_validation_versions_and_evidence(self):
        async def scenario():
            with TemporaryDirectory() as directory:
                root = Path(directory)
                service = DatasetService(root)
                item = service.ingest(BytesIO((ROOT / 'fixtures/kpi_reference.csv').read_bytes()), 'fixture.csv')
                args = {'dataset_id': item['dataset_id'], 'version': 1}
                other = service.ingest(BytesIO(b'id\nsecret\n'), 'other.csv', owner='other')
                async with connect(root) as client:
                    self.assertEqual(set(client.tools), {'get_dataset_context', 'execute_sql'})
                    for tool in client.tools.values():
                        self.assertIsNotNone(tool.output_schema)
                    context = (await client.call('get_dataset_context', args))['data']
                    self.assertEqual(context['row_count'], 24)
                    self.assertEqual(context['semantics']['status'], 'SYNTHETIC_ONLY')
                    self.assertFalse(context['semantics']['business_approved'])
                    self.assertLessEqual(len(json.dumps(context, ensure_ascii=False).encode()), MAX_CONTEXT_BYTES)
                    self.assertNotIn('snapshot_path', context)
                    suite = json.loads((ROOT / 'evaluation/questions.json').read_text())
                    passed = 0
                    for question in suite['questions']:
                        if question['expected_status'] != 'answerable':
                            continue
                        response = await client.call('execute_sql', {**args, 'sql': question['sql']})
                        result = response['data']
                        self.assertEqual(result['rows'][0]['value'], question['expected_value'], question['id'])
                        self.assertEqual(json.loads((root / 'results' / (result['result_id'] + '.json')).read_text()), result)
                        passed += 1
                    self.assertEqual(passed, 18)
                    for invalid in [{**args, 'version': 0}, {**args, 'version': '1'}, {**args, 'owner': 'other'}]:
                        with self.assertRaises(MCPToolError):
                            await client.call('get_dataset_context', invalid)
                    raw = await client.client.call_tool('execute_sql', {**args, 'sql': 'SELECT * FROM records', 'row_limit': 501})
                    self.assertTrue(raw.is_error)
                    for sql in ['DROP TABLE records', 'SELECT * FROM records; SELECT * FROM records',
                                "SELECT * FROM read_csv('/etc/passwd')", 'SELECT * FROM absent']:
                        with self.assertRaisesRegex(MCPToolError, 'QUERY_REJECTED'):
                            await client.call('execute_sql', {**args, 'sql': sql})
                    with self.assertRaisesRegex(MCPToolError, 'DATASET_NOT_FOUND'):
                        await client.call('get_dataset_context', {'dataset_id': other['dataset_id'], 'version': 1})
                    with self.assertRaisesRegex(MCPToolError, 'DATASET_NOT_FOUND'):
                        await client.call('get_dataset_context', {**args, 'version': 999})
                    service.ingest(BytesIO(b'id\nA\nB\n'), 'new.csv', dataset_id=item['dataset_id'])
                    old = (await client.call('get_dataset_context', args))['data']
                    new = (await client.call('get_dataset_context', {**args, 'version': 2}))['data']
                    self.assertEqual(old['row_count'], 24)
                    self.assertEqual(new['row_count'], 2)
                    self.assertEqual(new['semantics']['status'], 'UNMAPPED')
                    limited = (await client.call('execute_sql', {**args, 'version': 2, 'sql': 'SELECT * FROM records', 'row_limit': 1}))['data']
                    self.assertTrue(limited['truncated'])
                    self.assertEqual(len(limited['rows']), 1)
                service.catalog.engine.dispose()
        asyncio.run(asyncio.wait_for(scenario(), 60))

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

            with TemporaryDirectory() as directory:
                root = Path(directory)
                service = DatasetService(root)
                item = service.ingest(BytesIO(b'id\nA\n'), 'x.csv')
                with patch.object(stdio_transport, '_create_platform_compatible_process', capture):
                    async with connect(root) as client:
                        await client.call('get_dataset_context', {'dataset_id': item['dataset_id'], 'version': 1})
                    self.assertIsNotNone(processes[-1].returncode)
                    async with connect(root, read_timeout=2) as client:
                        processes[-1].kill()
                        await processes[-1].wait()
                        with self.assertRaises(MCPConnectionError):
                            await client.call('get_dataset_context', {'dataset_id': item['dataset_id'], 'version': 1})
                    self.assertIsNotNone(processes[-1].returncode)
                service.catalog.engine.dispose()
        asyncio.run(asyncio.wait_for(scenario(), 20))

    # Sửa fixture cùng schema để kiểm tra UNMAPPED; schema quá rộng phải trả lỗi ngân sách context.
    def test_context_does_not_infer_semantics_and_enforces_budget(self):
        async def scenario():
            with TemporaryDirectory() as directory:
                service = DatasetService(Path(directory))
                changed = (ROOT / 'fixtures/kpi_reference.csv').read_bytes().replace(b'60,36', b'61,36', 1)
                item = service.ingest(BytesIO(changed), 'kpi_reference.csv')
                wide = ','.join('column_' + str(i) + '_' + 'a' * 400 for i in range(100))
                oversized = service.ingest(BytesIO((wide + '\n' + ','.join(['1'] * 100) + '\n').encode()), 'wide.csv')
                async with connect(Path(directory)) as client:
                    result = await client.call('get_dataset_context', {'dataset_id': item['dataset_id'], 'version': 1})
                    self.assertEqual(result['data']['semantics']['status'], 'UNMAPPED')
                    with self.assertRaisesRegex(MCPToolError, 'CONTEXT_TOO_LARGE'):
                        await client.call('get_dataset_context', {'dataset_id': oversized['dataset_id'], 'version': 1})
                service.catalog.engine.dispose()
        asyncio.run(asyncio.wait_for(scenario(), 20))

    # Sửa checksum/file tạm, kiểm tra lỗi qua MCP và khả năng dùng version tái tạo từ CSV đã xác minh.
    def test_checksum_errors_through_mcp_and_recovery(self):
        async def scenario():
            with TemporaryDirectory() as directory:
                service = DatasetService(Path(directory))
                item = service.ingest(BytesIO(b'id\nA\n'), 'x.csv')
                record = service.get_version(item['dataset_id'], 1)
                args = {'dataset_id': item['dataset_id'], 'version': 1}
                async with connect(Path(directory)) as client:
                    with service.catalog.engine.begin() as connection:
                        connection.execute(update(versions).values(analytics_sha256=None))
                    for tool in ['get_dataset_context', 'execute_sql']:
                        parameters = {**args, **({'sql': 'SELECT * FROM records'} if tool == 'execute_sql' else {})}
                        with self.assertRaisesRegex(MCPToolError, 'ANALYTICS_UNVERIFIED'):
                            await client.call(tool, parameters)
                    with service.catalog.engine.begin() as connection:
                        connection.execute(update(versions).values(analytics_sha256=record['analytics_sha256']))
                    with duckdb.connect(record['database_path']) as connection:
                        connection.execute("UPDATE records SET id='changed'")
                    with self.assertRaisesRegex(MCPToolError, 'ANALYTICS_CHANGED'):
                        await client.call('execute_sql', {**args, 'sql': 'SELECT * FROM records'})
                    rebuilt = service.rebuild_verified_version(item['dataset_id'], 1)
                    result = await client.call('execute_sql', {**args, 'version': rebuilt['version'], 'sql': 'SELECT * FROM records'})
                    self.assertEqual(result['data']['rows'], [{'id': 'A'}])
                    Path(record['snapshot_path']).write_text('changed')
                    with self.assertRaisesRegex(MCPToolError, 'SOURCE_CHANGED'):
                        await client.call('get_dataset_context', args)
                service.catalog.engine.dispose()
        asyncio.run(asyncio.wait_for(scenario(), 30))

    # Gây timeout bằng query nặng thật; server còn trả context và query nhẹ chạy khi kết nối lại với timeout mặc định.
    def test_timeout_does_not_poison_server(self):
        async def scenario():
            with TemporaryDirectory() as directory:
                service = DatasetService(Path(directory))
                data = b'value\n' + b''.join(str(i).encode() + b'AbCd' * 250 + b'\n' for i in range(80000))
                item = service.ingest(BytesIO(data), 'large.csv')
                args = {'dataset_id': item['dataset_id'], 'version': 1}
                expression = 'LOWER(' * 15 + 'value' + ')' * 15
                async with connect(Path(directory), query_timeout=0.2) as client:
                    with self.assertRaisesRegex(MCPToolError, 'QUERY_TIMEOUT'):
                        await client.call('execute_sql', {**args, 'sql': f'SELECT MIN({expression}) FROM records'})
                    self.assertFalse((Path(directory) / 'results').exists())
                    context = await client.call('get_dataset_context', args)
                    self.assertEqual(context['data']['row_count'], 80000)
                async with connect(Path(directory)) as client:
                    result = await client.call('execute_sql', {**args, 'sql': 'SELECT COUNT(*) AS n FROM records'})
                    self.assertEqual(result['data']['rows'], [{'n': 80000}])
                service.catalog.engine.dispose()
        asyncio.run(asyncio.wait_for(scenario(), 30))
