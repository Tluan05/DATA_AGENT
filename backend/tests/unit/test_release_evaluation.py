"""Kiểm contract challenge mới; không gọi model và không dùng SQL/compiler làm oracle."""
from tests.helpers.paths import ROOT
import ast
from copy import deepcopy
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(ROOT / "evaluation"))
import release_cases
from live_cases import cases as legacy_cases
from live_scoring import typed_cell
from run_live_benchmark import code_digest, suite_contract, summarize, verify_code_freeze
from insightagent.database.postgres.demo import demo_rows


def oracle_digest(value) -> str:
    """So sánh tổng thể mà không in nội dung/gold challenge vào log kiểm thử."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


class ReleaseSuiteContractTests(unittest.TestCase):
    def test_missing_or_empty_source_tree_cannot_be_frozen(self):
        """Đường dẫn layout sai phải dừng, không tạo bằng chứng phiên bản giả."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for path in (root / "missing", root):
                with self.subTest(path=path), self.assertRaisesRegex(ValueError, "BENCHMARK_SOURCE_MISSING"):
                    code_digest(path)
            (root / "module.py").write_text("value = 1\n")
            first = code_digest(root)
            (root / "module.py").write_text("value = 2\n")
            self.assertNotEqual(first, code_digest(root))

    def test_new_suite_has_separate_ids_questions_and_turn_contract(self):
        suite = release_cases.cases()
        legacy = legacy_cases()
        self.assertEqual(len(suite), 20)
        self.assertEqual(len({case["family"] for case in suite}), 20)
        self.assertEqual({case["split"] for case in suite}, {"heldout"})
        self.assertEqual({case["variant"] for case in suite}, {0, 1, 2})
        self.assertFalse({case["id"] for case in suite} & {case["id"] for case in legacy})
        self.assertFalse({question for case in suite for question in case["questions"]}
                         & {question for case in legacy for question in case["questions"]})
        self.assertEqual(sum(len(case["questions"]) for case in suite), 24)
        statuses = []
        for case in suite:
            oracle = release_cases.expected_turns(case)
            self.assertEqual(len(oracle), len(case["questions"]))
            statuses.extend(turn["status"] for turn in oracle)
        self.assertEqual(statuses.count("answerable"), 20)
        self.assertEqual(statuses.count("needs_input"), 2)
        self.assertEqual(statuses.count("unsupported"), 2)

    def test_oracle_is_deterministic_typed_and_independent_from_sql(self):
        for case in release_cases.cases():
            outputs = release_cases.expected_turns(case)
            self.assertEqual(oracle_digest(outputs), oracle_digest(release_cases.expected_turns(deepcopy(case))))
            for gold in outputs:
                if gold["status"] != "answerable":
                    continue
                self.assertEqual(len({column["role"] for column in gold["columns"]}), len(gold["columns"]))
                for row in gold["rows"]:
                    self.assertEqual(len(row), len(gold["columns"]))
                    for value, column in zip(row, gold["columns"]):
                        typed_cell(value, column["type"])
        tree = ast.parse(Path(release_cases.__file__).read_text())
        modules = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
        modules.extend(alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names)
        self.assertTrue(all(module in {"collections", "decimal", "insightagent.database.postgres.demo"} for module in modules))

    def test_oracle_reacts_to_fixture_boundary_null_and_signed_values(self):
        # Biến đổi dữ liệu đầu vào phải ảnh hưởng oracle; không chỉnh fixture gốc.
        suite = release_cases.cases()
        for index, mutate in (
            (2, lambda data: data["order_lines"].__setitem__(0, (*data["order_lines"][0][:3], "2026-01-12T00:00:00+00:00", *data["order_lines"][0][4:]))),
            (3, lambda data: data["order_lines"].__setitem__(4, (*data["order_lines"][4][:5], Decimal("-999"), data["order_lines"][4][6]))),
            (4, lambda data: data["customers"].__setitem__(2, (data["customers"][2][0], "Tên đã có", data["customers"][2][2]))),
        ):
            case = suite[index]
            before = oracle_digest(release_cases.expected_turns(case))
            changed = deepcopy(demo_rows(case["variant"]))
            mutate(changed)
            with patch("release_cases.demo_rows", return_value=changed):
                self.assertNotEqual(before, oracle_digest(release_cases.expected_turns(case)))

    def test_suite_metadata_does_not_claim_unverified_blindness(self):
        suite, oracle, path, exposure = suite_contract("release")
        self.assertEqual(len(suite), 20)
        self.assertIs(oracle, release_cases.expected_turns)
        self.assertTrue(path.is_file())
        self.assertEqual(exposure["kind"], "reproducible_challenge")
        self.assertFalse(exposure["blind"])
        self.assertFalse(exposure["development_use_allowed"])
        self.assertEqual(len(suite_contract("legacy")[0]), 60)

    def test_release_summary_uses_its_oracle_and_keeps_missing_turns(self):
        case = next(case for case in release_cases.cases() if len(case["questions"]) > 1)
        record = {**case, "mode": "workflow", "correct": False, "seconds": 1, "turns": []}
        summary = summarize([record], release_cases.expected_turns)[0]
        self.assertEqual(summary["expected_turns"], 2)
        self.assertEqual(summary["expected_answerable_turns"], 2)
        self.assertEqual(summary["attempted_turns"], 0)

    def test_changed_code_or_evaluator_invalidates_freeze(self):
        metadata = {"implementation_sha256": "implementation", "evaluator_sha256": "evaluator"}
        with patch("run_live_benchmark.code_digest", side_effect=["implementation", "evaluator"]):
            self.assertTrue(all(verify_code_freeze(Path("/not-read"), metadata).values()))
        with patch("run_live_benchmark.code_digest", side_effect=["new-implementation", "new-evaluator"]):
            self.assertFalse(any(verify_code_freeze(Path("/not-read"), metadata).values()))
