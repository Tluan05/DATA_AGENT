"""Giới hạn probe sai phải dừng trước output, truy cập nguồn hoặc lời gọi model."""
from argparse import Namespace
import asyncio
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tests.helpers.paths import ROOT

sys.path.insert(0, str(ROOT / "evaluation"))
import run_live_benchmark as benchmark


class BenchmarkLimitTests(unittest.TestCase):
    """Kiểm cả CLI thực tế và evaluate được gọi trực tiếp bằng cấu hình không hợp lệ."""

    def test_direct_evaluation_rejects_invalid_limits_before_side_effects(self):
        for limit in (0, -1, True, 1.5, "2"):
            with self.subTest(limit=limit), TemporaryDirectory() as temporary:
                output = Path(temporary) / "report"
                args = Namespace(output=output, limit=limit)
                with patch.object(benchmark, "suite_contract") as suite, \
                        patch.object(benchmark, "verify_sources") as sources, \
                        patch.object(benchmark, "model_factory_from_settings") as model_factory:
                    with self.assertRaisesRegex(ValueError, "lớn hơn 0"):
                        asyncio.run(benchmark.evaluate(args))
                self.assertFalse(output.exists())
                suite.assert_not_called()
                sources.assert_not_called()
                model_factory.assert_not_called()

    def test_cli_rejects_zero_negative_and_noninteger_limits(self):
        for value in ("0", "-1", "not-an-integer"):
            with self.subTest(limit=value), TemporaryDirectory() as temporary:
                output = Path(temporary) / "report"
                # Một config giả cũng đảm bảo không thể tới verifier nếu parser bị hồi quy.
                completed = subprocess.run([
                    sys.executable, str(ROOT / "evaluation/run_live_benchmark.py"),
                    "--sources", str(Path(temporary) / "not-a-source.json"),
                    "--output", str(output), "--limit=" + value,
                ], cwd=temporary, text=True, capture_output=True, timeout=20)
                self.assertEqual(completed.returncode, 2, completed.stderr)
                self.assertIn("limit phải là số nguyên lớn hơn 0", completed.stderr)
                self.assertFalse(output.exists())

    def test_positive_limit_and_omitted_limit_pass_to_preflight(self):
        for limit in (None, 1, 2):
            with self.subTest(limit=limit), TemporaryDirectory() as temporary:
                output = Path(temporary) / "report"
                args = Namespace(output=output, limit=limit)
                # Không mở fixture/gold: sentinel chặn ngay sau khâu validation/output.
                with patch.object(benchmark, "suite_contract", side_effect=RuntimeError("preflight sentinel")) as suite:
                    with self.assertRaisesRegex(RuntimeError, "preflight sentinel"):
                        asyncio.run(benchmark.evaluate(args))
                suite.assert_called_once()
                self.assertTrue(output.is_dir())


if __name__ == "__main__":
    unittest.main()
