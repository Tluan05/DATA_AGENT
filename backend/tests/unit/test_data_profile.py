"""Các hồi quy cho đọc CSV và kiểu số trên nguồn nhỏ có kiểm soát."""

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from insightagent.analysis.data_profile import parse_numeric_column, profile_retail_csv, read_retail_csv


HEADER = "Invoice,StockCode,Description,Quantity,InvoiceDate,Price,Customer ID,Country\n"
ROW = "A1,S1,Item,2,2026-01-01 10:00:00,10.50,,UK\n"


class DataProfileTests(unittest.TestCase):
    # Lập profile cho CSV nhỏ có dòng trùng và Customer ID trống.
    # Kiểm tra số dòng, số trùng, số thiếu, các đối chiếu và byte nguồn không thay đổi.
    def test_profile_counts_missing_and_preserves_source(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "retail.csv"
            raw = (HEADER + ROW + ROW).encode("utf-8-sig")
            path.write_bytes(raw)
            result = profile_retail_csv(path)
            self.assertEqual(path.read_bytes(), raw)
            self.assertEqual(result.summary["observed"]["row_count"], 2)
            self.assertEqual(result.summary["observed"]["exact_duplicate_excess_rows"], 1)
            self.assertEqual(result.summary["observed"]["null_counts"]["Customer ID"], 2)
            self.assertTrue(all(result.summary["checks"].values()))

    # Thêm record thiếu cột vào nguồn CSV kiểm thử.
    # Xác nhận bộ đọc từ chối và chỉ rõ record thứ hai bị lỗi.
    def test_malformed_record_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "retail.csv"
            path.write_text(HEADER + ROW + "A2,S2,missing columns\n")
            with self.assertRaisesRegex(ValueError, "Record 2"):
                read_retail_csv(path)

    # Thử số nguyên lớn, số thập phân gần nguyên, giá trị vượt Int64 và ô trống.
    # Kiểm tra độ chính xác số nguyên và mask lỗi không đánh dấu ô trống là sai kiểu.
    def test_integer_parsing_avoids_float_rounding(self):
        source = pd.Series(["9007199254740993", "2.9999999999999995", "9223372036854775808", " "])
        values, invalid = parse_numeric_column(source, integer=True)
        self.assertEqual(values.iloc[0], 9007199254740993)
        self.assertEqual(invalid.tolist(), [False, True, True, False])


if __name__ == "__main__":
    unittest.main()
