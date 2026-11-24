"""Kiểm tra pipeline chỉ xuất artifact hợp lệ và không mở KPI thật."""
from tests.helpers.paths import ROOT

import json
import tempfile
import unittest
from pathlib import Path

from insightagent.analysis.pipeline import run_analysis
from insightagent.analysis.summary import build_analysis_summary


HEADER = "Invoice,StockCode,Description,Quantity,InvoiceDate,Price,Customer ID,Country\n"
ROW = "A1,S1,Item,2,2026-01-01 10:00:00,10.50,C1,UK\n"


class PipelineTests(unittest.TestCase):
    # Chạy pipeline trên CSV nhỏ và kiểm tra đúng ba artifact được tạo.
    # Xác nhận KPI thật vẫn NOT_READY; sửa nguồn rồi kiểm tra bước tổng hợp phát hiện hash đổi.
    def test_small_source_creates_three_artifacts_without_business_approval(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "retail.csv"
            source.write_text(HEADER + ROW)
            result = run_analysis(source, ROOT / "fixtures/kpi_reference.csv", root / "output")
            self.assertEqual(result["status"]["KPI trên dữ liệu thật"], "NOT_READY")
            self.assertFalse(json.loads((root / "output/kpi_contract.json").read_text())["business_approved"])
            self.assertEqual(
                {path.name for path in (root / "output").glob("*.json")},
                {"data_profile.json", "kpi_contract.json", "kpi_validation.json"},
            )
            source.write_text(HEADER + ROW + ROW)
            with self.assertRaisesRegex(ValueError, "Nguồn đã thay đổi"):
                build_analysis_summary(result["profile"], result["contract"], result["validation"], source)


if __name__ == "__main__":
    unittest.main()
