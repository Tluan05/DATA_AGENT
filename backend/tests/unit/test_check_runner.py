"""Kiểm runner bằng process giả/cục bộ, không gọi DB, Docker hay Ollama."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]


def module(name: str, path: str):
    """Nạp công cụ workspace mà không thêm scripts vào dependency runtime."""
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


runner = module("check_runner", "scripts/run_checks.py")
adapter = module("check_unittest_adapter", "scripts/checks/unittest_report.py")


class CheckRunnerTests(unittest.TestCase):
    """Đánh giá lỗi giả xanh, độ bền báo cáo và cách ly credentials của công cụ test."""
    def test_refuses_existing_output(self):
        with TemporaryDirectory() as directory:
            target = Path(directory) / "run"
            runner.CheckRun(target, "quick", "all")
            marker = target / "keep.txt"
            marker.write_text("unchanged")
            with self.assertRaises(FileExistsError):
                runner.CheckRun(target, "quick", "all")
            self.assertEqual(marker.read_text(), "unchanged")

    def test_cases_are_written_before_process_finishes(self):
        with TemporaryDirectory() as directory:
            run = runner.CheckRun(Path(directory) / "run", "quick", "all")
            observed = []
            original = run.case
            def observe(stage, record):
                original(stage, record)
                observed.append(json.loads((run.output / "summary.json").read_text())["stages"][-1]["status"])
            run.case = observe
            script = "import time; print('@@CHECK@@{\"kind\":\"case\",\"id\":\"real\",\"status\":\"passed\"}',flush=True); time.sleep(.1)"
            self.assertTrue(run.command("unit", [sys.executable, "-c", script]))
            self.assertEqual(observed, ["running"])
            self.assertEqual(len((run.output / "cases.jsonl").read_text().splitlines()), 1)

    def test_exit_zero_does_not_hide_failed_or_missing_tests(self):
        with TemporaryDirectory() as directory:
            run = runner.CheckRun(Path(directory) / "run", "quick", "all")
            self.assertFalse(run.command("unit", [sys.executable, "-c", "pass"]))
            script = "print('@@CHECK@@{\"kind\":\"case\",\"id\":\"wrong\",\"status\":\"failed\"}')"
            self.assertFalse(run.command("frontend-tests", [sys.executable, "-c", script]))
            self.assertEqual(run.stages[-1]["status"], "failed")

    def test_missing_executable_is_environment_error_and_logs_are_redacted(self):
        with TemporaryDirectory() as directory:
            run = runner.CheckRun(Path(directory) / "run", "quick", "all")
            self.assertFalse(run.command("missing", [str(Path(directory) / "missing")]))
            self.assertEqual(run.stages[-1]["status"], "environment_error")
            run.secrets.append("fixture-secret-value")
            self.assertTrue(run.command("redact", [sys.executable, "-c",
                "print('postgresql://alice:credential@localhost/db password=other fixture-secret-value')"]))
            log = (run.output / "logs/redact.log").read_text()
            for secret in ("credential", "other", "fixture-secret-value"):
                self.assertNotIn(secret, log)

    def test_timeout_stops_process_and_preserves_report(self):
        with TemporaryDirectory() as directory:
            run = runner.CheckRun(Path(directory) / "run", "quick", "all")
            started = time.monotonic()
            self.assertFalse(run.command("slow", [sys.executable, "-c", "import time; time.sleep(30)"], timeout=.1))
            self.assertLess(time.monotonic() - started, 5)
            self.assertEqual(run.stages[-1]["error_type"], "DeadlineExceeded")
            self.assertEqual(json.loads((run.output / "summary.json").read_text())["status"], "failed")

    def test_ambient_database_configuration_is_removed(self):
        with patch.dict("os.environ", {"DATABASE_URL": "secret", "POSTGRES_PASSWORD": "secret",
                "INSIGHTAGENT_DATA_DIR": "real", "PGSERVICE": "real", "PATH": "/bin"}):
            env = runner.clean_environment()
            self.assertEqual(env["PATH"], "/bin")
            self.assertFalse(set(env) & {"DATABASE_URL", "POSTGRES_PASSWORD", "INSIGHTAGENT_DATA_DIR", "PGSERVICE"})

    def test_subtest_failure_and_skip_are_never_green_cases(self):
        class Probe(unittest.TestCase):
            def test_branches(self):
                with self.subTest(branch="failed"):
                    self.assertEqual(1, 2)
            @unittest.skip("simulated")
            def test_skipped(self):
                pass
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured):
            unittest.TextTestRunner(resultclass=adapter.ReportingResult, stream=io.StringIO()).run(
                unittest.defaultTestLoader.loadTestsFromTestCase(Probe))
        events = [json.loads(line.removeprefix(adapter.PREFIX)) for line in captured.getvalue().splitlines()]
        self.assertEqual(len(events), 2)
        self.assertTrue(all(event["status"] == "failed" for event in events))

    def test_compiler_exit_two_is_failure_not_environment_error(self):
        with TemporaryDirectory() as directory:
            run = runner.CheckRun(Path(directory) / "run", "quick", "all")
            self.assertFalse(run.command("typecheck", [sys.executable, "-c", "raise SystemExit(2)"]))
            self.assertEqual(run.stages[-1]["status"], "failed")

    def test_interrupt_saves_stage_without_retry(self):
        with TemporaryDirectory() as directory:
            run = runner.CheckRun(Path(directory) / "run", "quick", "all")
            with patch.object(runner.subprocess, "Popen", side_effect=KeyboardInterrupt) as process:
                with self.assertRaises(KeyboardInterrupt):
                    run.command("interrupted", [sys.executable, "-c", "pass"])
            self.assertEqual(process.call_count, 1)
            self.assertEqual(json.loads((run.output / "summary.json").read_text())["status"], "interrupted")

    def test_demo_cleanup_runs_after_interruption(self):
        from argparse import Namespace
        observed = []
        with TemporaryDirectory() as directory:
            run = runner.CheckRun(Path(directory) / "run", "model-smoke", "all")
            def command(name, args, **kwargs):
                observed.append(name)
                if name == "demo-init-0":
                    demo = Path(args[args.index("--directory") + 1])
                    demo.mkdir()
                    (demo / "demo-state.json").write_text("{}")
                if name == "model-smoke":
                    raise KeyboardInterrupt
                return True
            run.command = command
            with self.assertRaises(KeyboardInterrupt):
                runner.execute(Namespace(profile="model-smoke", area="all"), run)
            self.assertEqual(observed[-1], "demo-stop-0")
            self.assertEqual(observed.count("model-smoke"), 1)
