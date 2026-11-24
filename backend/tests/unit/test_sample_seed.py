"""Kiểm tra mẫu đủ cột, kiểu, khóa và điều chỉnh hợp lệ trước khi nạp."""
from datetime import datetime, timezone
from decimal import Decimal
import unittest
from insightagent.database.postgres.demo import sample_rows_100, demo_rows


class SampleSeedTests(unittest.TestCase):
    def test_schema_relations_and_original_fixture_preserved(self):
        batch = sample_rows_100()
        self.assertEqual(len(batch["order_lines"]), 100)
        self.assertEqual(batch, sample_rows_100())
        originals = demo_rows()
        for table, rows in batch.items():
            self.assertEqual(len({row[0] for row in rows}), len(rows))
            self.assertFalse({row[0] for row in rows} & {row[0] for row in originals[table]})
        customers = {row[0] for row in batch["customers"]}
        products = {row[0] for row in batch["products"]}
        orders = {row[0]: row for row in batch["orders"]}
        for row in orders.values():
            self.assertEqual(len(row), 4)
            self.assertIn(row[1], customers)
            self.assertIsInstance(row[3], bool)
            self.assertEqual(row[3], row[2] == "paid")
        # Dòng điều chỉnh phải tham chiếu một ghi nhận dương trước đó của cùng đơn/sản phẩm;
        # kiểm dấu và thời gian để không biến tiền âm thành dữ liệu lỗi cần tự sửa.
        positives = {}
        for row in batch["order_lines"]:
            self.assertEqual(len(row), 7)
            self.assertIn(row[1], orders)
            self.assertIn(row[2], products)
            self.assertIsInstance(row[4], int)
            self.assertIsInstance(row[5], Decimal)
            self.assertEqual(row[5].as_tuple().exponent, -2)
            self.assertIn(row[6], {"GBP", "USD"})
            self.assertGreaterEqual(row[3], datetime(2026, 1, 1, tzinfo=timezone.utc))
            self.assertLess(row[3], datetime(2026, 3, 1, tzinfo=timezone.utc))
            if row[4] > 0:
                positives[(row[1], row[2])] = row
            else:
                original = positives[(row[1], row[2])]
                self.assertGreater(row[3], original[3])
                self.assertLessEqual(abs(row[4]), original[4])
                self.assertLess(row[5], 0)
