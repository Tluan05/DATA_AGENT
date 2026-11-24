"""Result ID chỉ được publish một lần, không thay byte artifact cũ khi trùng ID."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from insightagent.domain.errors import LiveError
from insightagent.evidence.store import EvidenceStore


class EvidencePublicationTests(unittest.TestCase):
    def csv_result(self, identifier: str, value: str) -> dict:
        """Artifact CSV hợp lệ với mã giữ nguyên số 0 đầu."""
        return {"result_id": identifier, "dataset_id": str(uuid4()), "dataset_version": 1,
                "source_sha256": "a" * 64, "sql": "SELECT id FROM records", "columns": ["id"],
                "rows": [{"id": value}], "truncated": False, "row_limit": 100,
                "created_at": "2026-11-05T00:00:00Z"}

    def test_duplicate_result_id_preserves_original_csv_bytes(self):
        with TemporaryDirectory() as directory:
            store = EvidenceStore(Path(directory))
            identifier = str(uuid4())
            content = self.csv_result(identifier, "001")
            store.write_csv(content, 4096)
            artifact = store.root / "results" / f"{identifier}.json"
            before = artifact.read_bytes()
            self.assertEqual(before, (json.dumps(content, ensure_ascii=False, indent=2) + "\n").encode())
            with self.assertRaisesRegex(LiveError, "RESULT_EXISTS"):
                store.write_csv(self.csv_result(identifier, "002"), 4096)
            self.assertEqual(artifact.read_bytes(), before)
            self.assertEqual(store.read(identifier)["rows"], [{"id": "001"}])
            self.assertEqual(list(artifact.parent.glob("*.tmp")), [])

    def test_parallel_same_id_has_one_complete_winner(self):
        with TemporaryDirectory() as directory:
            store = EvidenceStore(Path(directory))
            identifier = str(uuid4())

            def publish(value):
                """Mô phỏng hai writer va ID, lỗi còn lại không được thay nội dung winner."""
                try:
                    store.write_csv(self.csv_result(identifier, value), 4096)
                    return value
                except LiveError as exc:
                    self.assertEqual(exc.code, "RESULT_EXISTS")
                    return None

            with ThreadPoolExecutor(max_workers=8) as pool:
                winners = [value for value in pool.map(publish, [f"{i:03d}" for i in range(16)]) if value is not None]
            self.assertEqual(len(winners), 1)
            self.assertEqual(store.read(identifier)["rows"], [{"id": winners[0]}])
            self.assertEqual(list((store.root / "results").glob("*.tmp")), [])

    def test_failed_publish_cleans_temporary_file(self):
        from unittest.mock import patch
        with TemporaryDirectory() as directory:
            store = EvidenceStore(Path(directory))
            with patch("insightagent.evidence.store.os.link", side_effect=OSError("test-only")):
                with self.assertRaises(OSError):
                    store.write_csv(self.csv_result(str(uuid4()), "001"), 4096)
            self.assertEqual(list((store.root / "results").iterdir()), [])
