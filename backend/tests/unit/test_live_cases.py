import sys
from tests.helpers.paths import ROOT
from pathlib import Path
import unittest
sys.path.insert(0, str(ROOT / "evaluation"))
from live_cases import cases, expected, expected_turns
from live_scoring import compare_result, score_turn


class BenchmarkContractTests(unittest.TestCase):
    def test_case_count_family_split_and_oracle(self):
        # Kiểm cách chia họ và oracle có kết quả; chưa kiểm comparator hay chất lượng model.
        suite = cases()
        self.assertEqual(len(suite), 60)
        development = [item for item in suite if item["split"] == "development"]
        heldout = [item for item in suite if item["split"] == "heldout"]
        self.assertEqual((len(development), len(heldout)), (40, 20))
        self.assertFalse({item["family"] for item in development} & {item["family"] for item in heldout})
        self.assertEqual({item["variant"] for item in suite}, {0, 1, 2})
        for item in suite:
            self.assertIn(expected(item)["status"], {"answerable", "needs_input", "unsupported"})
            self.assertEqual(len(expected_turns(item)), len(item["questions"]))

    def test_followup_has_independent_first_and_last_oracles(self):
        # Một tổng đúng ở lượt cuối không bù được tổng sai ở lượt đầu.
        case = next(item for item in cases() if item["id"] == "followup-0-v0")
        first, last = expected_turns(case)
        self.assertEqual((first["rows"], last["rows"]), ([[230]], [[100]]))
        case = next(item for item in cases() if item["family"] == "followup-3")
        first, last = expected_turns(case)
        self.assertEqual(len(first["columns"]), 2)
        self.assertEqual(len(last["columns"]), 1)


class EvidenceComparatorTests(unittest.TestCase):
    """Chặn lỗi chấm nhầm mã, vai trò cột, kiểu và thứ tự trả về."""
    def result(self, rows, *, sql="SELECT id, quantity FROM retail.order_lines", columns=None, types=None):
        return {"sql": sql, "columns": columns or ["id", "quantity"], "column_types": types or ["25", "23"],
                "rows": rows, "truncated": False}

    def gold(self, rows, *, ordered=False):
        return {"status": "answerable", "columns": [{"role": "order_lines.id", "type": "text"},
                {"role": "order_lines.quantity", "type": "integer"}], "rows": rows,
                "row_order": "ordered" if ordered else "unordered"}

    def test_text_id_and_numeric_type_do_not_collapse(self):
        gold = self.gold([["001", 1]])
        self.assertTrue(compare_result(self.result([{"id": "001", "quantity": 1}]), gold)[0])
        self.assertFalse(compare_result(self.result([{"id": "1", "quantity": 1}]), gold)[0])
        self.assertFalse(compare_result(self.result([{"id": 1, "quantity": 1}], types=["23", "23"]), gold)[0])
        self.assertFalse(compare_result(self.result([{"id": "001", "quantity": "1"}], types=["25", "25"]), gold)[0])

    def test_alias_and_select_order_can_change_but_values_keep_roles(self):
        gold = self.gold([["001", 2]])
        result = self.result([{"n": 2, "code": "001"}], sql="SELECT quantity AS n, id AS code FROM retail.order_lines",
                             columns=["n", "code"], types=["23", "25"])
        self.assertTrue(compare_result(result, gold)[0])
        # Hai cột cùng kiểu text cũng phải giữ đúng vai trò, không sort cell.
        gold = {"columns": [{"role": "customers.id", "type": "text"}, {"role": "customers.region", "type": "text"}],
                "rows": [["C01", "North"]], "row_order": "unordered"}
        result = self.result([{"id": "North", "region": "C01"}], sql="SELECT id, region FROM retail.customers",
                             columns=["id", "region"], types=["25", "25"])
        self.assertEqual(compare_result(result, gold), (False, "answer_values"))

    def test_order_contract_and_duplicate_rows_are_preserved(self):
        result = self.result([{"id": "002", "quantity": 2}, {"id": "001", "quantity": 1}])
        self.assertTrue(compare_result(result, self.gold([["001", 1], ["002", 2]]))[0])
        self.assertEqual(compare_result(result, self.gold([["001", 1], ["002", 2]], ordered=True)), (False, "answer_order"))
        self.assertFalse(compare_result(result, self.gold([["001", 1], ["001", 1], ["002", 2]]))[0])

    def test_decimal_normalizes_only_numeric_result_columns(self):
        gold = {"columns": [{"role": "order_lines.net_amount:sum", "type": "decimal"}], "rows": [[100]], "row_order": "unordered"}
        result = self.result([{"total": "100.00"}], sql="SELECT SUM(net_amount) AS total FROM retail.order_lines",
                             columns=["total"], types=["1700"])
        self.assertTrue(compare_result(result, gold)[0])
        result["sql"] = "SELECT SUM(net_amount)*2 AS total FROM retail.order_lines"
        self.assertEqual(compare_result(result, gold), (False, "projection_roles"))
        result["sql"] = "SELECT SUM(net_amount) AS total FROM retail.order_lines"
        result["column_types"] = ["25"]
        self.assertEqual(compare_result(result, gold), (False, "column_types"))

    def test_fk_projection_and_unique_unqualified_column_roles(self):
        case = next(item for item in cases() if item["family"] == "join-2")
        gold = expected(case)
        result = self.result([{"id": row[0], "n": row[1]} for row in gold["rows"]],
            sql="SELECT p.id, SUM(quantity) AS n FROM retail.products p JOIN retail.order_lines l ON l.product_id=p.id GROUP BY p.id",
            columns=["id", "n"], types=["25", "20"])
        self.assertTrue(compare_result(result, gold)[0])

    def test_missing_metadata_truncation_null_and_invalid_sql(self):
        gold = self.gold([["001", None]])
        result = self.result([{"id": "001", "quantity": None}])
        self.assertTrue(compare_result(result, gold)[0])
        result["rows"][0]["quantity"] = "<NULL>"
        self.assertFalse(compare_result(result, gold)[0])
        result["truncated"] = True
        self.assertEqual(compare_result(result, gold), (False, "truncated_result"))
        result["truncated"] = False
        result["sql"] = "garbage SQL ?"
        self.assertFalse(compare_result(result, gold)[0])

    def test_execution_success_is_independent_from_answer_and_classification(self):
        gold = self.gold([["001", 1]])
        outcome = {"status": "succeeded", "result": self.result([{"id": "wrong", "quantity": 1}])}
        score = score_turn(outcome, gold)
        self.assertEqual(score["execution_status"], "succeeded")
        self.assertFalse(score["answer_correct"])
        self.assertFalse(score["correct"])
        for status in ("needs_input", "unsupported"):
            outcome = {"status": "needs_input" if status == "needs_input" else "succeeded", "decision": {"status": status}}
            score = score_turn(outcome, {"status": status})
            self.assertTrue(score["classification_correct"])
            self.assertEqual(score["execution_status"], "not_attempted")
            outcome["status"] = "failed"
            self.assertFalse(score_turn(outcome, {"status": status})["correct"])

    def test_lost_response_is_unknown_execution_not_safe_failure(self):
        score = score_turn({"status": "failed", "error": {"code": "MCP_CONNECTION_ERROR"}}, self.gold([]))
        self.assertEqual(score["execution_status"], "unknown")
