"""Smoke test HTTP cho luồng upload → profile → query → evidence."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import socket
from unittest.mock import patch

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

    # Chạy luồng HTTP: từ chối CSV lỗi, upload CSV đúng, đọc profile, query và đọc evidence.
    # Đối chiếu tổng số dòng và kiểm tra lệnh DROP TABLE bị API từ chối.
    def test_vertical_slice_and_invalid_upload(self):
        with TemporaryDirectory() as directory:
            with TestClient(create_app(Path(directory))) as client:
                self.assertEqual(client.get("/health").json(), {"status": "ok"})
                bad = client.post("/datasets", files={"file": ("bad.csv", b"a,b\n1\n", "text/csv")})
                self.assertEqual(bad.status_code, 422)
                uploaded = client.post(
                    "/datasets",
                    files={"file": ("sales.csv", b"order_id,amount\nO1,10\nO2,20\n", "text/csv")},
                )
                self.assertEqual(uploaded.status_code, 201)
                item = uploaded.json()
                dataset_id = item["dataset_id"]
                profile = client.get(f"/datasets/{dataset_id}/versions/1").json()["profile"]
                self.assertEqual(profile["row_count"], 2)
                query = client.post(
                    f"/datasets/{dataset_id}/versions/1/query",
                    json={"sql": "SELECT COUNT(*) AS value FROM records"},
                )
                self.assertEqual(query.status_code, 200)
                result = query.json()
                self.assertEqual(result["rows"], [{"value": 2}])
                self.assertEqual(client.get(f"/results/{result['result_id']}").json(), result)
                denied = client.post(
                    f"/datasets/{dataset_id}/versions/1/query",
                    json={"sql": "DROP TABLE records"},
                )
                self.assertEqual(denied.status_code, 422)


if __name__ == "__main__":
    unittest.main()
