"""Kiểm tra hành vi phép tính tham chiếu và ranh giới nghiệp vụ."""
from tests.helpers.paths import ROOT

import unittest
from decimal import Decimal
from pathlib import Path
import tempfile

from insightagent.analysis.contracts import build_kpi_contract
from insightagent.analysis.kpi_reference import calculate_mom_growth, validate_reference_fixture




class KpiReferenceTests(unittest.TestCase):
    # Chạy kiểm chứng fixture 24 dòng/12 đơn với các đáp án được định nghĩa trước.
    # Xác nhận 11 đối chiếu và 13 ca biên đều đạt, doanh thu tháng đầu bằng 600.
    def test_reference_matches_independent_answers_and_edges(self):
        report, comparison, edges = validate_reference_fixture(ROOT / "fixtures/kpi_reference.csv")
        self.assertEqual((report["rows"], report["orders"]), (24, 12))
        self.assertEqual((len(comparison), len(edges)), (11, 13))
        self.assertTrue(comparison["dat"].all())
        self.assertTrue(edges["dat"].all())
        self.assertEqual(report["months"]["2026-01"]["revenue"], Decimal("600"))

    # Tính tăng trưởng với hai tháng không liên tiếp.
    # Xác nhận trạng thái NOT_APPLICABLE thay vì trả tỷ lệ so sánh không hợp lệ.
    def test_mom_requires_comparable_period(self):
        self.assertEqual(
            calculate_mom_growth(Decimal(750), Decimal(600), "2026-03", "2026-01")[1],
            "NOT_APPLICABLE",
        )

    # Lập hợp đồng KPI từ header nguồn hợp lệ trong thư mục tạm.
    # Xác nhận nghiệp vụ chưa được duyệt và từng KPI giữ đúng trạng thái giới hạn.
    def test_real_data_contract_remains_unapproved(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "retail.csv"
            source.write_text("Invoice,StockCode,Description,Quantity,InvoiceDate,Price,Customer ID,Country\n")
            contract = build_kpi_contract(source)
        self.assertFalse(contract["business_approved"])
        self.assertEqual(
            {item["kpi"]: item["status"] for item in contract["contracts"]},
            {"revenue": "NEEDS_CONFIRMATION", "profit": "UNSUPPORTED",
             "return_rate": "UNSUPPORTED", "mom_growth": "NEEDS_CONFIRMATION"},
        )


if __name__ == "__main__":
    unittest.main()
