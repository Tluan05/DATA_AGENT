"""Lifecycle API với fake LLM/tools; không phụ thuộc Ollama hoặc PostgreSQL thật."""
from contextlib import asynccontextmanager
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from insightagent.api.app import create_app
from insightagent.database.catalog import analysis_runs
from insightagent.database.postgres.demo import SOURCE_ID, semantic_contract
from insightagent.agent.workflow import QueryDecision
from tests.helpers.agent import FakeClient, FakeModel


@asynccontextmanager
async def fake_client():
    # Cùng giao diện lifecycle với MCP client nhưng không mở process hoặc kết nối DB nguồn.
    yield FakeClient()


class RunApiTests(unittest.TestCase):
    def test_async_run_history_followup_and_restart(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "sources.json"
            # Cấu hình cố ý không kết nối được; test chỉ được dùng model và client giả đã inject.
            config.write_text(json.dumps([{"source_id": SOURCE_ID, "name": "test", "host": "127.0.0.1", "port": 1,
                "database": "unused", "user": "unused", "password_file": str(root / "unused.secret"),
                "tables": ["orders", "order_lines"], "semantic_version": "retail-demo-v1", "semantics": semantic_contract()}]))
            app = create_app(root, sources_config=config, model_factory=FakeModel, client_factory=fake_client)
            with TestClient(app) as client:
                public = client.get("/sources").json()
                self.assertNotIn("password_file", json.dumps(public))
                conversation = client.post("/conversations", json={"source_id": SOURCE_ID}).json()["conversation_id"]
                response = client.post(f"/conversations/{conversation}/runs", json={"question": "Doanh thu GBP?"})
                self.assertEqual(response.status_code, 202)
                run_id = response.json()["run_id"]
                # Poll tác vụ nền có giới hạn; assertion sau vòng lặp vẫn bắt run chưa kết thúc.
                for _ in range(100):
                    body = client.get(f"/runs/{run_id}").json()
                    if body["status"] not in {"queued", "running"}: break
                    time.sleep(.01)
                self.assertEqual(body["status"], "succeeded", body)
                self.assertIn("330.00", body["answer"])
                self.assertEqual(len(client.get(f"/conversations/{conversation}/runs").json()), 1)
                trace = client.get(f"/runs/{run_id}/trace").json()
                self.assertTrue(trace)
                self.assertNotIn("thinking", json.dumps(trace))
                # Mô phỏng process chết sau commit run, trước lúc trả lời.
                body["status"] = "running"
                with app.state.dataset_service.catalog.engine.begin() as connection:
                    connection.execute(update(analysis_runs).where(analysis_runs.c.id == run_id).values(status="running", body_json=json.dumps(body)))
            replacement = create_app(root, sources_config=config, model_factory=FakeModel, client_factory=fake_client)
            with TestClient(replacement) as client:
                recovered = client.get(f"/runs/{run_id}").json()
                self.assertEqual(recovered["status"], "failed")
                self.assertEqual(recovered["error"]["code"], "RUN_INTERRUPTED")
                self.assertEqual(len(client.get(f"/conversations/{conversation}/runs").json()), 1)

    def test_unconfigured_source_and_strict_input(self):
        with TemporaryDirectory() as directory:
            with TestClient(create_app(Path(directory))) as client:
                self.assertEqual(client.get("/sources").json(), [])
                self.assertEqual(client.post("/conversations", json={"source_id": str(uuid4())}).status_code, 404)
                self.assertEqual(client.post("/conversations", json={"source_id": str(uuid4()), "password": "never"}).status_code, 422)

    def test_history_pagination_uses_dates_not_uuid_and_verifies_conversation(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / 'sources.json'
            config.write_text(json.dumps([{"source_id": SOURCE_ID, "name": "test", "host": "127.0.0.1", "port": 1,
                "database": "unused", "user": "unused", "password_file": str(root / 'unused.secret'), "tables": ["orders"]}]))
            app = create_app(root, sources_config=config, model_factory=FakeModel, client_factory=fake_client)
            with TestClient(app) as client:
                identifier = client.post('/conversations', json={"source_id": SOURCE_ID}).json()['conversation_id']
                self.assertEqual(client.get(f'/conversations/{identifier}').json()['source_id'], SOURCE_ID)
                # UUID cố ý ngược thời gian để bắt lỗi CAST JSON của SQLite.
                with app.state.dataset_service.catalog.engine.begin() as connection:
                    for run_id, month in [('zz-old', '01'), ('mm-mid', '02'), ('aa-new', '03')]:
                        body = {"run_id": run_id, "conversation_id": identifier, "source_id": SOURCE_ID,
                                "status": "succeeded", "created_at": f'2026-{month}-01T00:00:00+00:00'}
                        connection.execute(analysis_runs.insert().values(id=run_id, conversation_id=identifier,
                            status='succeeded', body_json=json.dumps(body)))
                latest = client.get(f'/conversations/{identifier}/runs?limit=2').json()
                self.assertEqual([row['run_id'] for row in latest], ['mm-mid', 'aa-new'])
                older = client.get(f'/conversations/{identifier}/runs?limit=2&offset=2').json()
                self.assertEqual([row['run_id'] for row in older], ['zz-old'])
                self.assertEqual(client.get(f'/conversations/{identifier}/runs?limit=101').status_code, 422)
                self.assertEqual(client.get(f'/conversations/{identifier}/runs?offset=-1').status_code, 422)

    def test_mcp_startup_is_in_deadline_and_no_execution_is_retried(self):
        import asyncio
        calls = []
        @asynccontextmanager
        async def slow_start():
            calls.append('start')
            await asyncio.sleep(1)
            yield FakeClient()
        with TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / 'sources.json'
            config.write_text(json.dumps([{"source_id": SOURCE_ID, "name": "test", "host": "127.0.0.1", "port": 1,
                "database": "unused", "user": "unused", "password_file": str(root / 'unused.secret'), "tables": ["orders"]}]))
            app = create_app(root, sources_config=config, model_factory=FakeModel, client_factory=slow_start)
            app.state.run_service.run_deadline = .03
            with TestClient(app) as client:
                identifier = client.post('/conversations', json={"source_id": SOURCE_ID}).json()['conversation_id']
                body = client.post(f'/conversations/{identifier}/runs', json={"question": 'Doanh thu GBP?'}).json()
                for _ in range(100):
                    body = client.get('/runs/' + body['run_id']).json()
                    if body['status'] not in {'queued', 'running'}:
                        break
                    time.sleep(.01)
                self.assertEqual(body['error']['code'], 'RUN_TIMEOUT')
                self.assertEqual(calls, ['start'])
                self.assertIsNone(body['result_id'])

    def test_failed_final_write_does_not_publish_successful_context(self):
        from sqlalchemy import event
        with TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / 'sources.json'
            config.write_text(json.dumps([{"source_id": SOURCE_ID, "name": "test", "host": "127.0.0.1", "port": 1,
                "database": "unused", "user": "unused", "password_file": str(root / 'unused.secret'), "tables": ["orders"]}]))
            app = create_app(root, sources_config=config, model_factory=FakeModel, client_factory=fake_client)
            engine = app.state.dataset_service.catalog.engine
            @event.listens_for(engine, 'before_cursor_execute')
            def fail_trace_once(_connection, _cursor, statement, _parameters, _context, _executemany):
                if statement.startswith('INSERT INTO tool_calls'):
                    raise RuntimeError('simulated storage error')
            with TestClient(app) as client:
                identifier = client.post('/conversations', json={"source_id": SOURCE_ID}).json()['conversation_id']
                body = client.post(f'/conversations/{identifier}/runs', json={"question": 'Doanh thu GBP?'}).json()
                for _ in range(100):
                    body = client.get('/runs/' + body['run_id']).json()
                    if body['status'] not in {'queued', 'running'}:
                        break
                    time.sleep(.01)
                self.assertEqual(body['status'], 'failed')
                self.assertEqual(body['error']['code'], 'RUN_FAILED')
                self.assertEqual(client.get(f'/conversations/{identifier}').json()['context'], {})
                self.assertEqual(client.get('/runs/' + body['run_id'] + '/trace').json(), [])
            event.remove(engine, 'before_cursor_execute', fail_trace_once)
