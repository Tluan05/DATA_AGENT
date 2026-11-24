"""Lỗi init được bù trừ bằng mock; không chạm Docker, database hoặc volume thật."""
from contextlib import redirect_stdout
from importlib.util import module_from_spec, spec_from_file_location
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from tests.helpers.paths import ROOT


spec = spec_from_file_location("demo_failure_script", ROOT / "backend/scripts/demo_database.py")
demo_database = module_from_spec(spec)
spec.loader.exec_module(demo_database)


class DemoInitFailureTests(unittest.TestCase):
    """Đã tạo container thì phải giữ dấu vết và chỉ cleanup đúng token lần init đó."""

    def test_port_failure_cleans_only_owned_container_and_keeps_volume(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "isolated"
            state_file = directory / "demo-state.json"
            observed = []

            def docker_run(command, **_kwargs):
                # Trạng thái phải có sẵn ngay trước thao tác có thể tạo container.
                state = json.loads(state_file.read_text())
                observed.append(command)
                if command[1] == "run":
                    self.assertEqual(state["phase"], "initializing")
                    self.assertIn("insightagent.instance=" + state["instance_token"], command)

            def output(command, **_kwargs):
                if command[1] == "port":
                    raise subprocess.CalledProcessError(1, command)
                state = json.loads(state_file.read_text())
                return json.dumps({"insightagent.role": "isolated-demo", "insightagent.instance": state["instance_token"]})

            with patch.object(sys, "argv", ["demo_database.py", "init", "--persistent", "--directory", str(directory)]), \
                    patch.object(demo_database.subprocess, "run", side_effect=docker_run), \
                    patch.object(demo_database.subprocess, "check_output", side_effect=output), \
                    patch.object(demo_database, "bootstrap") as bootstrap:
                with self.assertRaises(subprocess.CalledProcessError):
                    demo_database.main()
            state = json.loads(state_file.read_text())
            self.assertEqual((state["phase"], state["cleanup"]), ("failed", "removed"))
            self.assertEqual(observed[1], ["docker", "rm", "-f", state["container"]])
            self.assertEqual(len(observed), 2)
            self.assertIsNotNone(state["volume"])
            self.assertTrue((directory / "admin.secret").exists())
            self.assertFalse((directory / "sources.json").exists())
            bootstrap.assert_not_called()
            # CI có thể gọi stop sau init lỗi mà không tiếp tục xóa tài nguyên khác.
            with patch.object(sys, "argv", ["demo_database.py", "stop", "--directory", str(directory)]), \
                    patch.object(demo_database.subprocess, "run") as run, \
                    patch.object(demo_database.subprocess, "check_output") as inspect, redirect_stdout(io.StringIO()):
                demo_database.main()
            run.assert_not_called()
            inspect.assert_not_called()

    def test_persistent_demo_publishes_fixed_port(self):
        # Code review #4: "127.0.0.1::5432" để Docker đổi cổng mỗi lần start; demo persistent phải ghim cổng.
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "isolated"
            commands = []
            def output(command, **_kwargs):
                raise subprocess.CalledProcessError(1, command)  # Dừng sau docker run; chỉ kiểm lệnh publish.
            with patch.object(sys, "argv", ["demo_database.py", "init", "--persistent", "--directory", str(directory)]), \
                    patch.object(demo_database, "free_local_port", return_value=55432), \
                    patch.object(demo_database.subprocess, "run", side_effect=lambda command, **_: commands.append(command)), \
                    patch.object(demo_database.subprocess, "check_output", side_effect=output):
                with self.assertRaises(subprocess.CalledProcessError):
                    demo_database.main()
            self.assertIn("127.0.0.1:55432:5432", commands[0])
            self.assertEqual(json.loads((directory / "demo-state.json").read_text())["port"], 55432)

    def test_start_reports_port_drift_instead_of_waiting(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "demo-state.json").write_text(json.dumps({
                "container": "insightagent-demo-legacy", "port": 49153, "volume": "insightagent-demo-legacy-data",
                "phase": "ready", "instance_token": "token"}))
            def output(command, **_kwargs):
                if command[1] == "port":
                    return "127.0.0.1:49999\n"
                return json.dumps({"insightagent.role": "isolated-demo", "insightagent.instance": "token"})
            with patch.object(sys, "argv", ["demo_database.py", "start", "--directory", str(directory)]), \
                    patch.object(demo_database.subprocess, "run"), \
                    patch.object(demo_database.subprocess, "check_output", side_effect=output), \
                    patch.object(demo_database, "wait_for_database") as wait:
                with self.assertRaisesRegex(SystemExit, "49153 sang 49999"):
                    demo_database.main()
            wait.assert_not_called()

    def test_name_collision_never_removes_another_demo(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "isolated"
            error = subprocess.CalledProcessError(125, ["docker", "run"])
            with patch.object(sys, "argv", ["demo_database.py", "init", "--directory", str(directory)]), \
                    patch.object(demo_database.subprocess, "run", side_effect=error) as run, \
                    patch.object(demo_database.subprocess, "check_output", return_value=json.dumps({
                        "insightagent.role": "isolated-demo", "insightagent.instance": "existing-instance"})), \
                    patch.object(demo_database, "bootstrap") as bootstrap:
                with self.assertRaises(subprocess.CalledProcessError) as raised:
                    demo_database.main()
            self.assertIs(raised.exception, error)
            self.assertEqual(run.call_count, 1)
            self.assertEqual(json.loads((directory / "demo-state.json").read_text())["cleanup"], "unverified")
            bootstrap.assert_not_called()

    def test_readiness_or_bootstrap_failure_is_not_retried(self):
        for stage in ("readiness", "bootstrap"):
            with self.subTest(stage=stage), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary) / "isolated"
                error = SystemExit("readiness failed") if stage == "readiness" else RuntimeError("bootstrap failed")

                def output(command, **_kwargs):
                    if command[1] == "port":
                        return "127.0.0.1:12345\n"
                    state = json.loads((directory / "demo-state.json").read_text())
                    return json.dumps({"insightagent.role": "isolated-demo", "insightagent.instance": state["instance_token"]})

                with patch.object(sys, "argv", ["demo_database.py", "init", "--directory", str(directory)]), \
                        patch.object(demo_database.subprocess, "run") as run, \
                        patch.object(demo_database.subprocess, "check_output", side_effect=output), \
                        patch.object(demo_database, "wait_for_database", side_effect=error if stage == "readiness" else None) as readiness, \
                        patch.object(demo_database.psycopg, "connect", return_value=MagicMock()), \
                        patch.object(demo_database, "bootstrap", side_effect=error if stage == "bootstrap" else None) as bootstrap:
                    with self.assertRaises(type(error)) as raised:
                        demo_database.main()
                self.assertIs(raised.exception, error)
                readiness.assert_called_once()
                self.assertEqual(bootstrap.call_count, int(stage == "bootstrap"))
                self.assertEqual(run.call_count, 2)
                state = json.loads((directory / "demo-state.json").read_text())
                self.assertEqual((state["port"], state["phase"], state["cleanup"]), (12345, "failed", "removed"))

    def test_unavailable_inspection_keeps_original_error_and_blocks_reuse(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "isolated"
            error = subprocess.CalledProcessError(125, ["docker", "run"])
            with patch.object(sys, "argv", ["demo_database.py", "init", "--directory", str(directory)]), \
                    patch.object(demo_database.subprocess, "run", side_effect=error) as run, \
                    patch.object(demo_database.subprocess, "check_output", side_effect=OSError("Docker unavailable")):
                with self.assertRaises(subprocess.CalledProcessError) as raised:
                    demo_database.main()
            self.assertIs(raised.exception, error)
            run.assert_called_once()
            self.assertEqual(json.loads((directory / "demo-state.json").read_text())["cleanup"], "unverified")
            for action in ("start", "update"):
                with patch.object(sys, "argv", ["demo_database.py", action, "--directory", str(directory)]), \
                        patch.object(demo_database.subprocess, "run") as run, \
                        patch.object(demo_database.psycopg, "connect") as connect:
                    with self.assertRaisesRegex(SystemExit, "chưa init thành công"):
                        demo_database.main()
                run.assert_not_called()
                connect.assert_not_called()

    def test_state_write_failure_precedes_container_creation(self):
        with tempfile.TemporaryDirectory() as temporary:
            with patch.object(sys, "argv", ["demo_database.py", "init", "--directory", temporary]), \
                    patch.object(demo_database, "write_state", side_effect=OSError("disk unavailable")), \
                    patch.object(demo_database.subprocess, "run") as run:
                with self.assertRaises(OSError):
                    demo_database.main()
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
