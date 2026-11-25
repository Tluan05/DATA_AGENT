"""Smoke test HTTP: health, không còn route CSV, evidence CSV lịch sử vẫn đọc được."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import socket
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from insightagent.api.app import create_app


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # asyncio đánh thức event loop qua socketpair; sandbox chặn send sẽ treo TestClient.
        # Báo lỗi môi trường ngay, không skip hoặc che lỗi bằng cách đổi HTTP transport.
        left, right = socket.socketpair()
        try:
            left.send(b"x")
        except PermissionError as exc:
            raise RuntimeError(
                "Môi trường chặn socketpair.send cần cho asyncio/TestClient. "
                "Chạy suite trong môi trường cho phép IPC local; đây không phải lỗi endpoint."
            ) from exc
        finally:
            left.close()
            right.close()

    # Đặt DATABASE_URL không hợp lệ nhưng truyền data_root tạm cho ứng dụng.
    # Kiểm tra API health vẫn chạy, chứng minh test không dùng nhầm DB môi trường.
    def test_explicit_data_root_ignores_ambient_database_url(self):
        with TemporaryDirectory() as directory:
            with patch.dict("os.environ", {"DATABASE_URL": "postgresql://invalid@invalid/invalid"}):
                with TestClient(create_app(Path(directory))) as client:
                    self.assertEqual(client.get("/health").status_code, 200)

    # Luồng CSV đã gỡ: route upload/query không còn; artifact evidence CSV cũ trong storage vẫn đọc được
    # qua /results (không sửa, không backfill), còn nguồn database liệt kê qua /sources.
    def test_csv_routes_are_gone_but_historical_evidence_is_readable(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            result_id = str(uuid4())
            legacy = {"result_id": result_id, "dataset_id": str(uuid4()), "dataset_version": 1, "source_sha256": "a" * 64,
                      "analytics_sha256": None, "sql": "SELECT COUNT(*) AS value FROM records", "columns": ["value"],
                      "rows": [{"value": 2}], "truncated": False, "row_limit": 100, "created_at": "2026-11-01T00:00:00Z"}
            (root / "results").mkdir(parents=True)
            (root / "results" / f"{result_id}.json").write_text(json.dumps(legacy), encoding="utf-8")
            with TestClient(create_app(root)) as client:
                self.assertEqual(client.get("/health").json(), {"status": "ok"})
                self.assertEqual(client.get("/sources").json(), [])
                self.assertEqual(client.post("/datasets", files={"file": ("a.csv", b"a\n1\n", "text/csv")}).status_code, 404)
                self.assertEqual(client.get(f"/results/{result_id}").json(), legacy)


if __name__ == "__main__":
    unittest.main()
