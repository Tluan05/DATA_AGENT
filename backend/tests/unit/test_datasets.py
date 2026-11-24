"""Hồi quy cho phiên bản dataset và các CSV bị từ chối."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from insightagent.services.datasets import DatasetError
from insightagent.services.file_queries import execute_query
from tests.helpers.services import dataset_service as DatasetService


CSV = b"Order ID,Amount\nO1,10\nO1,10\n"


class DatasetServiceTests(unittest.TestCase):
    # Mô phỏng hai instance upload đồng thời vào cùng dataset.
    # Xác nhận hai version khác nhau được cấp và mỗi version đều có CSV/DuckDB riêng.
    def test_two_service_instances_allocate_distinct_versions(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            first_service = DatasetService(root)
            second_service = DatasetService(root)
            first = first_service.ingest(BytesIO(CSV), "sales.csv")

            # Tạo CSV nhỏ từ giá trị truyền vào và upload thành version của dataset đang kiểm thử.
            # Dùng làm tác vụ cho hai luồng chạy đồng thời.
            def upload(service: DatasetService, value: bytes) -> dict:
                return service.ingest(BytesIO(b"Order ID,Amount\nO2," + value + b"\n"),
                                      "sales.csv", dataset_id=first["dataset_id"])

            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(upload, first_service, b"20"),
                           pool.submit(upload, second_service, b"30")]
                versions = [future.result() for future in futures]
            self.assertEqual({item["version"] for item in versions}, {2, 3})
            for item in versions:
                record = first_service.get_version(first["dataset_id"], item["version"])
                self.assertTrue(Path(record["snapshot_path"]).is_file())
                self.assertTrue(Path(record["database_path"]).is_file())

    # Upload hai file cùng tên và thêm version mới cho một dataset.
    # Kiểm tra định danh tách biệt, hash version cũ còn nguyên, profile đúng và owner khác bị chặn.
    def test_same_filename_isolated_and_version_is_immutable(self):
        with TemporaryDirectory() as directory:
            service = DatasetService(Path(directory))
            first = service.ingest(BytesIO(CSV), "sales.csv")
            second = service.ingest(BytesIO(CSV), "sales.csv")
            self.assertNotEqual(first["dataset_id"], second["dataset_id"])
            updated = service.ingest(BytesIO(b"Order ID,Amount\nO2,20\n"), "sales.csv",
                                     dataset_id=first["dataset_id"])
            self.assertEqual((first["version"], updated["version"]), (1, 2))
            self.assertEqual(service.get_version(first["dataset_id"], 1)["sha256"], first["sha256"])
            self.assertEqual(first["profile"]["exact_duplicate_excess_rows"], 1)
            self.assertEqual(first["columns"][0]["name"], "order_id")
            with self.assertRaises(KeyError):
                service.get_dataset(first["dataset_id"], owner="other")

    # Thử CSV lệch số ô, trùng tên cột, sai UTF-8 và chỉ có header.
    # Xác nhận service báo DatasetError và không để lại snapshot v*.csv.
    def test_bad_csv_leaves_no_registered_dataset(self):
        cases = [
            b"Order ID,Amount\nO1\n",
            b"Order ID,order_id\nO1,1\n",
            b"Order ID,Amount\nO1,\xff\n",
            b"Order ID,Amount\n",
        ]
        with TemporaryDirectory() as directory:
            service = DatasetService(Path(directory))
            for content in cases:
                with self.subTest(content=content):
                    with self.assertRaises(DatasetError):
                        service.ingest(BytesIO(content), "bad.csv")
            self.assertEqual(list((Path(directory) / "datasets").rglob("v*.csv")), [])

    # Dùng giới hạn byte nhỏ để kiểm tra việc từ chối upload quá dung lượng.
    # Kiểm tra tên file chứa đường dẫn được rút về tên cơ sở trong metadata.
    def test_upload_limit_and_filename_path(self):
        with TemporaryDirectory() as directory:
            service = DatasetService(Path(directory), max_upload_bytes=8)
            with self.assertRaisesRegex(DatasetError, "vượt giới hạn"):
                service.ingest(BytesIO(CSV), "sales.csv")
            service = DatasetService(Path(directory))
            result = service.ingest(BytesIO(CSV), "../../sales.csv")
            self.assertEqual(service.get_dataset(result["dataset_id"])["name"], "sales.csv")

    # Nhập CSV có BOM và giá trị chứa xuống dòng trong dấu nháy.
    # Xác nhận một record vẫn được đếm là một dòng dữ liệu và nội dung mẫu giữ nguyên.
    def test_utf8_bom_and_multiline_record_keep_same_row_count(self):
        content = b'\xef\xbb\xbfOrder ID,Note\nO1,"first\nsecond"\n'
        with TemporaryDirectory() as directory:
            service = DatasetService(Path(directory))
            result = service.ingest(BytesIO(content), "notes.csv")
            self.assertEqual(result["row_count"], 1)
            self.assertEqual(result["columns"][0]["name"], "order_id")
            self.assertEqual(result["profile"]["sample"][0]["note"], "first\nsecond")


    # Code review #3: DuckDB tự cắt khoảng trắng của header nên RENAME theo tên gốc từng lỗi 422.
    # Header kiểu Excel ' Price ' vẫn nạp được và truy vấn theo tên chuẩn hóa.
    def test_header_with_surrounding_spaces_is_loaded_by_position(self):
        with TemporaryDirectory() as directory:
            service = DatasetService(Path(directory))
            result = service.ingest(BytesIO(b" Price ,id\n1.5,A\n2,B\n"), "excel.csv")
            self.assertEqual([column["name"] for column in result["columns"]], ["price", "id"])
            self.assertEqual(result["columns"][0]["source"], " Price ")
            rows = execute_query(service, result["dataset_id"], 1, "SELECT price, id FROM records ORDER BY id")["rows"]
            self.assertEqual(rows, [{"price": "1.5", "id": "A"}, {"price": "2", "id": "B"}])

if __name__ == "__main__":
    unittest.main()
