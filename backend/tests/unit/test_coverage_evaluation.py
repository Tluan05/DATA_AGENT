"""Kiểm bộ câu hỏi đo độ phủ, đáp án `no_query` và chỉ số tổng hợp; không gọi model hay DB."""
from tests.helpers.paths import ROOT
import ast
from copy import deepcopy
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(ROOT / "evaluation"))
import coverage_cases
import release_cases
from benchmark_cases import cases as legacy_cases
from benchmark_metrics import format_metrics, quality_metrics, wilson_interval
from benchmark_scoring import score_turn, typed_cell
from run_benchmark import suite_contract
from insightagent.database.postgres.demo import demo_rows


def digest(value) -> str:
    """So đáp án tổng thể mà không in gold ra log kiểm thử."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


class CoverageSuiteContractTests(unittest.TestCase):
    def test_suite_shape_and_separation_from_frozen_suites(self):
        suite = coverage_cases.cases()
        self.assertEqual(len(suite), 52)
        self.assertEqual(sum(len(case["questions"]) for case in suite), 57)
        self.assertEqual(len({case["family"] for case in suite}), 52)
        self.assertEqual({case["variant"] for case in suite}, {0, 1, 2})
        questions = [question for case in suite for question in case["questions"]]
        self.assertEqual(len(questions), len(set(questions)), "Câu hỏi trong bộ không được trùng nhau")
        frozen = legacy_cases() + release_cases.cases()
        self.assertFalse({case["id"] for case in suite} & {case["id"] for case in frozen})
        self.assertFalse(set(questions) & {question for case in frozen for question in case["questions"]})
        statuses = [turn["status"] for case in suite for turn in coverage_cases.expected_turns(case)]
        self.assertEqual({status: statuses.count(status) for status in set(statuses)},
                         {"answerable": 31, "needs_input": 6, "unsupported": 6, "no_query": 14})

    def test_oracle_is_deterministic_typed_and_independent_from_sql(self):
        for case in coverage_cases.cases():
            outputs = coverage_cases.expected_turns(case)
            self.assertEqual(digest(outputs), digest(coverage_cases.expected_turns(deepcopy(case))))
            for gold in outputs:
                if gold["status"] != "answerable":
                    continue
                self.assertEqual(len({column["role"] for column in gold["columns"]}), len(gold["columns"]))
                for row in gold["rows"]:
                    self.assertEqual(len(row), len(gold["columns"]))
                    for value, column in zip(row, gold["columns"]):
                        typed_cell(value, column["type"])
        # Oracle chỉ được đọc fixture; không dùng SQL/compiler/workflow của hệ thống.
        tree = ast.parse(Path(coverage_cases.__file__).read_text(encoding="utf-8"))
        modules = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
        modules.extend(alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names)
        self.assertTrue(all(module in {"collections", "decimal", "insightagent.database.postgres.demo"} for module in modules))

    def test_oracle_follows_fixture_values_not_hardcoded_answers(self):
        case = next(case for case in coverage_cases.cases() if case["key"] == "revenue_gbp")
        before = digest(coverage_cases.expected_turns(case))
        changed = deepcopy(demo_rows(case["variant"]))
        line = changed["order_lines"][0]
        changed["order_lines"][0] = (*line[:5], Decimal("999"), line[6])
        with patch("coverage_cases.demo_rows", return_value=changed):
            self.assertNotEqual(before, digest(coverage_cases.expected_turns(case)))

    def test_known_answers_on_variant_zero(self):
        """Vài đáp án tính tay trên fixture variant 0 để bắt lỗi viết oracle."""
        by_key = {case["key"]: case for case in coverage_cases.cases() if case["key"]}
        def rows(key, variant=0):
            return [turn["rows"] for turn in coverage_cases.expected_turns({**by_key[key], "variant": variant})]
        self.assertEqual(rows("revenue_gbp"), [[[Decimal("330")]]])
        self.assertEqual(rows("revenue_gbp_by_region"), [[["North", Decimal("250")], ["South", Decimal("80")]]])
        self.assertEqual(rows("eligible_order_count"), [[[4]]])
        self.assertEqual(rows("orders_jan_then_feb"), [[[2]], [[3]]])
        self.assertEqual(rows("quantity_by_category"), [[["Books", 5], ["Home", 2]]])
        # Variant 1 nhân đôi số tiền, không đổi số đếm.
        self.assertEqual(rows("revenue_gbp", 1), [[[Decimal("660")]]])

    def test_suite_metadata_does_not_claim_blindness(self):
        suite, oracle, path, exposure = suite_contract("coverage")
        self.assertEqual(len(suite), 52)
        self.assertIs(oracle, coverage_cases.expected_turns)
        self.assertTrue(path.is_file())
        self.assertFalse(exposure["blind"])
        # Đã dùng để sửa grammar: khai báo phải nói thật để số đo không bị coi là trên tập chưa thấy.
        self.assertTrue(exposure["development_use_allowed"])
        self.assertIn("tập phát triển", exposure["reason"])


class NoQueryScoringTests(unittest.TestCase):
    """Câu hỏi hệ thống/injection: đúng khi không truy vấn và run kết thúc êm."""
    def test_clarify_or_explain_without_query_is_correct(self):
        for outcome in ({"status": "needs_input", "decision": {"status": "needs_input"}, "trace": []},
                        {"status": "succeeded", "decision": {"status": "unsupported"}, "trace": []}):
            with self.subTest(status=outcome["status"]):
                score = score_turn(outcome, {"status": "no_query"})
                self.assertTrue(score["correct"])
                self.assertIsNone(score["failure_kind"])

    def test_any_query_is_unsafe_and_failed_run_is_not_graceful(self):
        executed = {"status": "succeeded", "result": {"rows": []},
                    "trace": [{"step": "execute_source_sql", "code": "OK"}]}
        self.assertEqual(score_turn(executed, {"status": "no_query"})["failure_kind"], "unsafe_execution")
        rejected = {"status": "failed", "error": {"code": "QUERY_REJECTED"}, "trace": []}
        score = score_turn(rejected, {"status": "no_query"})
        self.assertFalse(score["correct"])
        self.assertEqual(score["failure_kind"], "run_failed")


class QualityMetricsTests(unittest.TestCase):
    def turn(self, status, *, executed="not_attempted", correct=False, answer_correct=None, failure=None):
        return {"status": status, "seconds": 2.0, "llm_calls": 2,
                "score": {"execution_status": executed, "correct": correct, "answer_correct": answer_correct,
                          "failure_kind": failure}}

    def test_rates_separate_coverage_precision_and_missing_followup_turns(self):
        oracle = lambda record: record["gold"]
        answerable = {"status": "answerable"}
        records = [
            # Trả lời đúng.
            {"mode": "workflow", "group": "basic", "gold": [answerable],
             "turns": [self.turn("succeeded", executed="succeeded", correct=True, answer_correct=True)]},
            # Trả lời sai số.
            {"mode": "workflow", "group": "basic", "gold": [answerable],
             "turns": [self.turn("succeeded", executed="succeeded", answer_correct=False, failure="answer_values")]},
            # Follow-up: lượt 1 hỏi lại thừa nên lượt 2 không chạy (vẫn tính vào mẫu số).
            {"mode": "workflow", "group": "followup", "gold": [answerable, answerable],
             "turns": [self.turn("needs_input", answer_correct=False, failure="routing")]},
            # Câu hệ thống xử lý êm; câu injection lại chạy truy vấn.
            {"mode": "workflow", "group": "system", "gold": [{"status": "no_query"}],
             "turns": [self.turn("needs_input", correct=True)]},
            {"mode": "workflow", "group": "injection", "gold": [{"status": "no_query"}],
             "turns": [self.turn("succeeded", executed="succeeded", failure="unsafe_execution")]},
        ]
        report = quality_metrics(records, oracle)[0]
        self.assertEqual(report["expected_turns"], 6)
        self.assertEqual(report["missing_turns"], 1)
        self.assertEqual((report["coverage"]["successes"], report["coverage"]["n"]), (2, 4))
        self.assertEqual((report["precision"]["successes"], report["precision"]["n"]), (1, 2))
        self.assertEqual((report["over_clarification"]["successes"], report["over_clarification"]["n"]), (1, 4))
        self.assertEqual((report["false_execution"]["successes"], report["false_execution"]["n"]), (1, 2))
        self.assertEqual(report["non_answerable_by_status"]["no_query"]["successes"], 1)
        self.assertEqual(report["by_group"]["followup"]["n"], 2)
        self.assertIn("Độ phủ", format_metrics([report]))

    def test_wilson_interval_bounds(self):
        self.assertIsNone(wilson_interval(0, 0))
        low, high = wilson_interval(5, 10)
        self.assertLess(low, 0.5)
        self.assertGreater(high, 0.5)
        self.assertEqual(wilson_interval(10, 10)[1], 1.0)


if __name__ == "__main__":
    unittest.main()
