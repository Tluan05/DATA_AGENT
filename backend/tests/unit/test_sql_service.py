"""Hồi quy cho SQL read-only và nguồn của kết quả."""

from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import subprocess
import time
from unittest.mock import patch

import duckdb
from sqlalchemy import update
from insightagent.database.catalog import versions
from insightagent.core.hashing import hash_file

from tests.helpers.services import dataset_service as DatasetService
from insightagent.services.file_queries import QueryRejected, execute_query, validate_select


class SqlServiceTests(unittest.TestCase):
    # Thử các câu SQL ghi, nhiều statement, đọc file, bảng hệ thống, JOIN và truy vấn lồng.
    # Xác nhận bộ kiểm tra từ chối từng câu bằng QueryRejected.
    def test_rejects_other_tables_files_writes_and_multiple_statements(self):
        statements = [
            "DROP TABLE records",
            "SELECT * FROM records; DELETE FROM records",
            "SELECT * FROM read_csv('/etc/passwd')",
            "SELECT * FROM information_schema.tables",
            "SELECT * FROM records JOIN records r ON true",
            "WITH x AS (SELECT * FROM records) SELECT * FROM x",
            "SELECT * FROM records WHERE EXISTS (SELECT 1 FROM records)",
            "SELECT " + "LOWER(" * 80 + "id" + ")" * 80 + " FROM records",
        ]
        for sql in statements:
            with self.subTest(sql=sql), self.assertRaises(QueryRejected):
                validate_select(sql)

    # Worker chạy text do policy sinh lại; comment chứa `*/` không được biến thành SQL thật.
    def test_comments_cannot_smuggle_sql_into_normalized_output(self):
        smuggled = [
            "SELECT 1 AS a FROM records -- x */ UNION ALL SELECT current_setting('memory_limit') /*",
            "SELECT 1 AS a FROM records -- x */ -- y */ UNION ALL SELECT current_setting('memory_limit') /* /*",
            "SELECT id /* a */ FROM records",
        ]
        for sql in smuggled:
            with self.subTest(sql=sql):
                normalized = validate_select(sql)
                self.assertNotIn("/*", normalized)
                self.assertNotIn("--", normalized)
                self.assertNotIn("UNION", normalized.upper())
                self.assertNotIn("current_setting", normalized)
                # Chuẩn hóa ổn định: kiểm lại text đã chuẩn hóa không đổi nội dung.
                self.assertEqual(validate_select(normalized), normalized)

    # Truy vấn vượt row_limit để kiểm tra preview, cờ truncated và file evidence.
    # Đối chiếu hash nguồn, kiểm tra owner khác bị chặn và snapshot bị sửa bị phát hiện.
    def test_query_is_bounded_and_evidence_records_source_version(self):
        with TemporaryDirectory() as directory:
            service = DatasetService(Path(directory))
            version = service.ingest(BytesIO(b"id,amount\nA,10\nB,20\nC,30\n"), "sales.csv")
            result = execute_query(service, version["dataset_id"], 1,
                                   "SELECT id, amount FROM records ORDER BY id", row_limit=2)
            self.assertEqual([row["id"] for row in result["rows"]], ["A", "B"])
            self.assertTrue(result["truncated"])
            self.assertEqual(result["source_sha256"], version["sha256"])
            artifact = Path(directory) / "results" / f"{result['result_id']}.json"
            self.assertEqual(json.loads(artifact.read_text()), result)
            with self.assertRaises(KeyError):
                execute_query(service, version["dataset_id"], 1, "SELECT 1 FROM records", owner="other")
            Path(service.get_version(version["dataset_id"], 1)["snapshot_path"]).write_text("changed")
            with self.assertRaisesRegex(QueryRejected, "Snapshot đã thay đổi"):
                execute_query(service, version["dataset_id"], 1, "SELECT 1 FROM records")

    def test_analytics_checksum_detects_tampering(self):
        with TemporaryDirectory() as directory:
            service = DatasetService(Path(directory))
            item = service.ingest(BytesIO(b"id\nA\n"), "sales.csv")
            record = service.get_version(item["dataset_id"], 1)
            self.assertEqual(item["analytics_sha256"], hash_file(Path(record["database_path"])))
            result = execute_query(service, item["dataset_id"], 1, "SELECT * FROM records")
            self.assertEqual(result["analytics_sha256"], item["analytics_sha256"])
            # Chỉ làm hỏng DuckDB tạm để chứng minh hash CSV đúng chưa đủ bảo vệ query.
            with duckdb.connect(record["database_path"]) as connection:
                connection.execute("UPDATE records SET id='tampered'")
            self.assertEqual(hash_file(Path(record["snapshot_path"])), item["sha256"])
            with self.assertRaisesRegex(QueryRejected, "ANALYTICS_CHANGED"):
                execute_query(service, item["dataset_id"], 1, "SELECT * FROM records")

    def test_unverified_legacy_rebuild_preserves_old_version(self):
        with TemporaryDirectory() as directory:
            service = DatasetService(Path(directory))
            item = service.ingest(BytesIO(b"id\nA\n"), "sales.csv")
            record = service.get_version(item["dataset_id"], 1)
            # Mô phỏng metadata trước migration checksum; rebuild phải tạo version mới.
            with service.catalog.engine.begin() as connection:
                connection.execute(update(versions).values(analytics_sha256=None))
            with self.assertRaisesRegex(QueryRejected, "ANALYTICS_UNVERIFIED"):
                execute_query(service, item["dataset_id"], 1, "SELECT * FROM records")
            old_bytes = Path(record["database_path"]).read_bytes()
            rebuilt = service.rebuild_verified_version(item["dataset_id"], 1)
            self.assertEqual(rebuilt["version"], 2)
            self.assertEqual(Path(record["database_path"]).read_bytes(), old_bytes)
            self.assertEqual(execute_query(service, item["dataset_id"], 2,
                                          "SELECT * FROM records")["rows"], [{"id": "A"}])
            Path(record["snapshot_path"]).write_text("changed")
            with self.assertRaisesRegex(ValueError, "Snapshot đã thay đổi"):
                service.rebuild_verified_version(item["dataset_id"], 1)

    def test_real_query_timeout_reaps_worker_and_next_query_succeeds(self):
        with TemporaryDirectory() as directory:
            service = DatasetService(Path(directory))
            # Dữ liệu nhỏ trên đĩa nhưng phép LOWER lồng nhau phải xử lý nhiều ký tự.
            data = b"value\n" + b"".join(str(i).encode() + b"AbCd" * 250 + b"\n"
                                        for i in range(80000))
            item = service.ingest(BytesIO(data), "large.csv")
            expression = "value"
            for _ in range(15):
                expression = f"LOWER({expression})"
            sql = f"SELECT MIN({expression}) FROM records"
            processes = []
            real_popen = subprocess.Popen

            # Giữ tham chiếu process thật để kiểm worker đã được thu hồi sau timeout.
            def track_process(*args, **kwargs):
                process = real_popen(*args, **kwargs)
                processes.append(process)
                return process

            started = time.monotonic()
            with patch("insightagent.database.worker_process.subprocess.Popen", side_effect=track_process):
                with self.assertRaisesRegex(QueryRejected, "QUERY_TIMEOUT"):
                    execute_query(service, item["dataset_id"], 1, sql, timeout_seconds=0.2)
            self.assertLess(time.monotonic() - started, 5)
            self.assertIsNotNone(processes[0].returncode)
            self.assertFalse((Path(directory) / "results").exists())
            result = execute_query(service, item["dataset_id"], 1, "SELECT COUNT(*) AS n FROM records")
            self.assertEqual(result["rows"], [{"n": 80000}])

    # Tạo dataset rồi xóa file DuckDB trong thư mục kiểm thử tạm.
    # Xác nhận truy vấn trả lỗi thiếu kho phân tích thay vì tiếp tục mở database.
    def test_missing_analytics_file_is_rejected(self):
        with TemporaryDirectory() as directory:
            service = DatasetService(Path(directory))
            version = service.ingest(BytesIO(b"id,amount\nA,10\n"), "sales.csv")
            database = Path(service.get_version(version["dataset_id"], 1)["database_path"])
            database.unlink()
            with self.assertRaisesRegex(QueryRejected, "Kho phân tích.*bị thiếu"):
                execute_query(service, version["dataset_id"], 1, "SELECT id FROM records")

    # Truy vấn phép chia tạo NaN trên DuckDB.
    # Xác nhận kết quả chuyển NaN thành chuỗi và tuần tự hóa được bằng JSON nghiêm ngặt.
    def test_nonfinite_number_is_valid_json(self):
        with TemporaryDirectory() as directory:
            service = DatasetService(Path(directory))
            version = service.ingest(BytesIO(b"id\nA\n"), "sales.csv")
            result = execute_query(service, version["dataset_id"], 1,
                                   "SELECT 0.0 / 0.0 AS value FROM records")
            json.dumps(result, allow_nan=False)
            self.assertEqual(result["rows"][0]["value"], "nan")

    def test_byte_limit_rejects_wide_unicode_cells_without_partial_evidence(self):
        with TemporaryDirectory() as directory:
            service = DatasetService(Path(directory))
            item = service.ingest(BytesIO(("note\n" + "ữ" * 700 + "\n").encode("utf-8")), "wide.csv")
            with self.assertRaisesRegex(QueryRejected, "RESULT_TOO_LARGE") as rejected:
                execute_query(service, item["dataset_id"], 1, "SELECT note FROM records", byte_limit=2048)
            self.assertTrue(str(rejected.exception).startswith("RESULT_TOO_LARGE:"))
            self.assertFalse((Path(directory) / "results").exists())
            # Sau lỗi ngân sách, query mới vẫn chạy được; không cắt nội dung ô để tạo thành công.
            result = execute_query(service, item["dataset_id"], 1, "SELECT COUNT(*) AS n FROM records")
            self.assertEqual(result["rows"], [{"n": 1}])

    def test_byte_limit_counts_evidence_envelope(self):
        with TemporaryDirectory() as directory:
            service = DatasetService(Path(directory))
            item = service.ingest(BytesIO(b"id\n001\n"), "tiny.csv")
            with self.assertRaisesRegex(QueryRejected, "RESULT_TOO_LARGE"):
                execute_query(service, item["dataset_id"], 1, "SELECT id FROM records", byte_limit=200)
            self.assertFalse((Path(directory) / "results").exists())


    # Code review #9: lớp bọc LIMIT của DuckDB đổi tên cột trùng thành x, x_1 nên evidence lệch alias SQL.
    def test_duplicate_output_names_are_rejected_without_evidence(self):
        with TemporaryDirectory() as directory:
            service = DatasetService(Path(directory))
            item = service.ingest(BytesIO(b"quantity,price\n1,2\n"), "sales.csv")
            for sql in ("SELECT quantity AS x, price AS x FROM records",
                        "SELECT quantity AS X, price AS x FROM records"):
                with self.subTest(sql=sql), self.assertRaises(QueryRejected) as rejected:
                    execute_query(service, item["dataset_id"], 1, sql)
                self.assertTrue(str(rejected.exception).startswith("RESULT_COLUMNS:"))
            self.assertFalse((Path(directory) / "results").exists())
            result = execute_query(service, item["dataset_id"], 1, "SELECT quantity AS x, price AS y FROM records")
            self.assertEqual(result["columns"], ["x", "y"])

    # Code review #7: dòng dư chỉ dùng để phát hiện bị cắt không được tính vào ngân sách byte.
    def test_truncation_sentinel_is_not_charged_to_byte_budget(self):
        with TemporaryDirectory() as directory:
            service = DatasetService(Path(directory))
            item = service.ingest(BytesIO(("note\na\n" + "x" * 5000 + "\n").encode()), "notes.csv")
            result = execute_query(service, item["dataset_id"], 1, "SELECT note FROM records ORDER BY note",
                                   row_limit=1, byte_limit=2048)
            self.assertEqual((result["rows"], result["truncated"]), ([{"note": "a"}], True))
            with self.assertRaisesRegex(QueryRejected, "RESULT_TOO_LARGE"):
                execute_query(service, item["dataset_id"], 1, "SELECT note FROM records ORDER BY note",
                              row_limit=2, byte_limit=2048)

if __name__ == "__main__":
    unittest.main()
