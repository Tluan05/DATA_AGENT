"""Kiểm tra lifecycle bằng mock Docker/DB; không đọc cấu hình hoặc volume thật."""
from tests.helpers.paths import ROOT
from contextlib import redirect_stdout
from importlib.util import module_from_spec, spec_from_file_location
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from uuid import UUID

import psycopg


spec = spec_from_file_location("demo_database_script", ROOT / "backend/scripts/demo_database.py")
demo_database = module_from_spec(spec)
spec.loader.exec_module(demo_database)


class DemoLifecycleTests(unittest.TestCase):
    """Readiness có retry hữu hạn; các thao tác ghi chỉ thực hiện một lần sau khi DB sẵn sàng."""

    def test_readiness_retries_only_read(self):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        with patch.object(demo_database.psycopg, "connect", side_effect=[psycopg.OperationalError(), connection]) as connect, \
                patch.object(demo_database.time, "monotonic", side_effect=[0, 0, 0.1, 0.2]), \
                patch.object(demo_database.time, "sleep") as sleep, \
                patch.object(demo_database, "bootstrap") as bootstrap:
            demo_database.wait_for_database(12345, "test-only")
        self.assertEqual(connect.call_count, 2)
        self.assertEqual(connection.execute.call_args.args, ("SELECT 1",))
        self.assertIn("default_transaction_read_only=on", connect.call_args.kwargs["options"])
        sleep.assert_called_once_with(0.5)
        bootstrap.assert_not_called()

    def test_readiness_deadline_is_failure_not_false_success(self):
        with patch.object(demo_database.psycopg, "connect", side_effect=psycopg.OperationalError()), \
                patch.object(demo_database.time, "monotonic", side_effect=[0, 0, 30, 30]), \
                patch.object(demo_database.time, "sleep") as sleep:
            with self.assertRaisesRegex(SystemExit, "chưa sẵn sàng"):
                demo_database.wait_for_database(12345, "test-only")
        sleep.assert_not_called()

    def test_start_waits_without_reseed_or_rewrite(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            state = {"container": "insightagent-demo-test", "port": 12345, "volume": "isolated-test-data", "source_id": "old-source"}
            (directory / "demo-state.json").write_text(json.dumps(state))
            (directory / "sources.json").write_text("existing-source-registration")
            (directory / "admin.secret").write_text("test-only")
            before = {name: (directory / name).read_bytes() for name in ("demo-state.json", "sources.json")}
            # start kiểm cổng Docker đang publish còn khớp state trước khi chờ readiness.
            docker_output = lambda command, **_: "127.0.0.1:12345\n" if command[1] == "port" else "isolated-demo\n"
            with patch.object(sys, "argv", ["demo_database.py", "start", "--directory", str(directory)]), \
                    patch.object(demo_database.subprocess, "check_output", side_effect=docker_output), \
                    patch.object(demo_database.subprocess, "run") as run, \
                    patch.object(demo_database, "wait_for_database") as readiness, \
                    patch.object(demo_database, "bootstrap") as bootstrap, redirect_stdout(io.StringIO()):
                demo_database.main()
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0], ["docker", "start", state["container"]])
            readiness.assert_called_once_with(12345, "test-only")
            bootstrap.assert_not_called()
            self.assertEqual(before, {name: (directory / name).read_bytes() for name in before})

    def test_init_same_variant_creates_distinct_source_instances(self):
        with tempfile.TemporaryDirectory() as temporary:
            sources = []
            states = []
            connection = MagicMock()
            for suffix in ("first", "second"):
                directory = Path(temporary) / suffix
                with patch.object(sys, "argv", ["demo_database.py", "init", "--directory", str(directory)]), \
                        patch.object(demo_database.subprocess, "run"), \
                        patch.object(demo_database.subprocess, "check_output", return_value="127.0.0.1:12345\n"), \
                        patch.object(demo_database, "wait_for_database"), \
                        patch.object(demo_database.psycopg, "connect", return_value=connection), \
                        patch.object(demo_database, "bootstrap") as bootstrap, redirect_stdout(io.StringIO()):
                    demo_database.main()
                bootstrap.assert_called_once()
                sources.append(json.loads((directory / "sources.json").read_text())[0])
                states.append(json.loads((directory / "demo-state.json").read_text()))
            self.assertNotEqual(sources[0]["source_id"], sources[1]["source_id"])
            self.assertEqual(UUID(sources[0]["source_id"]).version, 4)
            self.assertEqual(states[0]["source_id"], sources[0]["source_id"])
            self.assertEqual(states[0]["seed_sha256"], states[1]["seed_sha256"])
            self.assertEqual(states[0]["variant"], states[1]["variant"])


if __name__ == "__main__":
    unittest.main()
