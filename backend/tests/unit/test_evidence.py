"""Hồi quy đọc evidence và công bố context không cần PostgreSQL thật."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
import unittest
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

from insightagent.core.json import canonical_json
from insightagent.domain.models import LiveError
from insightagent.evidence.store import _publish_context, read_evidence


class EvidenceTests(unittest.TestCase):
    def csv_result(self) -> dict:
        """Mô phỏng artifact lịch sử đúng schema file, chưa có hash DuckDB."""
        return {"result_id": str(uuid4()), "dataset_id": str(uuid4()), "dataset_version": 1,
                "source_sha256": "a" * 64, "sql": "SELECT id FROM records", "columns": ["id"],
                "rows": [{"id": "001"}], "truncated": False, "row_limit": 100, "created_at": "2026-11-05T00:00:00Z"}

    def live_result(self) -> dict:
        """Hash canonical của artifact tạm; không đại diện checksum toàn DB."""
        result = {"evidence_kind": "postgresql_live", "result_id": str(uuid4()), "source_id": str(uuid4()),
                  "run_id": None, "schema_revision": "b" * 64, "semantic_version": "retail-demo-v1",
                  "sql": "SELECT id FROM retail.products", "started_at": "2026-11-05T00:00:00Z",
                  "created_at": "2026-11-05T00:00:00Z", "duration_ms": 1.0, "columns": ["id"],
                  "column_types": ["25"], "rows": [{"id": "001"}], "truncated": False,
                  "row_limit": 100, "upstream_updated_at": None}
        result["artifact_sha256"] = hashlib.sha256(canonical_json(result)).hexdigest()
        return result

    def read_result(self, root: Path, result: object, result_id: str) -> dict:
        """Chỉ ghi artifact kiểm thử trong storage tạm đã chọn."""
        directory = root / "results"
        directory.mkdir(exist_ok=True)
        (directory / f"{result_id}.json").write_text(json.dumps(result), encoding="utf-8")
        return read_evidence(root, result_id)

    def test_explicit_legacy_schema_preserves_original_bytes_and_codes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            result = self.csv_result()
            self.assertEqual(self.read_result(root, result, result["result_id"]), result)
            artifact = root / "results" / f"{result['result_id']}.json"
            before = artifact.read_bytes()
            self.assertEqual(read_evidence(root, result["result_id"])["rows"], [{"id": "001"}])
            self.assertEqual(artifact.read_bytes(), before)
            result["analytics_sha256"] = "c" * 64
            self.assertEqual(self.read_result(root, result, result["result_id"]), result)

    def test_live_hash_and_kind_cannot_be_bypassed(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            result = self.live_result()
            self.assertEqual(self.read_result(root, result, result["result_id"]), result)
            result["rows"][0]["id"] = "tampered"
            with self.assertRaisesRegex(LiveError, "RESULT_CHANGED"):
                self.read_result(root, result, result["result_id"])
            for kind in (None, "postgres_live", "csv"):
                damaged = self.live_result()
                if kind is None:
                    damaged.pop("evidence_kind")
                else:
                    damaged["evidence_kind"] = kind
                with self.subTest(kind=kind), self.assertRaisesRegex(LiveError, "RESULT_INVALID"):
                    self.read_result(root, damaged, damaged["result_id"])

    def test_invalid_shape_identity_and_hybrid_artifacts_are_rejected(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            result = self.csv_result()
            malformed = [[], {}, {**result, "source_id": str(uuid4())},
                         {**result, "dataset_version": "1"}, {**result, "rows": [{"wrong": "001"}]},
                         {**result, "row_limit": 0}, {**result, "columns": ["id", "id"]}]
            for payload in malformed:
                with self.subTest(payload=payload), self.assertRaisesRegex(LiveError, "RESULT_INVALID"):
                    self.read_result(root, payload, result["result_id"])
            with self.assertRaisesRegex(LiveError, "RESULT_INVALID"):
                self.read_result(root, result, str(uuid4()))

    def test_live_payload_budget_includes_checksum_envelope(self):
        """Checksum thêm bytes vào response, không được vượt cap sau bước kiểm size."""
        from tests.helpers.services import dataset_service as DatasetService
        from insightagent.database.postgres.demo import SOURCE_ID
        from insightagent.database.config import SourceConfig
        from tests.helpers.services import source_service as SourceService
        from tests.helpers.live import context
        with TemporaryDirectory() as directory:
            root = Path(directory)
            dataset = DatasetService(root)
            body = self.live_result()
            body.update(source_id=SOURCE_ID, duration_ms=0.0)
            body.pop("artifact_sha256")
            # Chỉ thừa một byte trước khi thêm checksum; response đầy đủ chắc chắn quá cap.
            cap = len(canonical_json(body)) + 1
            config = SourceConfig(source_id=SOURCE_ID, name="test", host="127.0.0.1", database="unused", user="unused",
                                  password_file="/not-read", tables=["products"])
            service = SourceService(root, dataset.catalog, [config], byte_limit=cap)
            data = {key: body[key] for key in ("sql", "columns", "column_types", "rows", "truncated", "row_limit")}
            worker = MagicMock(returncode=0)
            worker.communicate.return_value = (json.dumps({"data": data}), "")
            with patch.object(service.schema, "context", return_value=context()), \
                 patch("insightagent.database.worker_process.subprocess.Popen") as launch, \
                 patch("insightagent.services.source_queries.now_utc", return_value=body["created_at"]), \
                 patch("insightagent.services.source_queries.uuid4", return_value=UUID(body["result_id"])), \
                 patch("insightagent.services.source_queries.time.monotonic", return_value=0.0):
                launch.return_value.__enter__.return_value = worker
                with self.assertRaisesRegex(LiveError, "RESULT_TOO_LARGE"):
                    service.execute(SOURCE_ID, body["sql"], "a"*64, ["retail.products"])
            self.assertFalse((root / "results").exists())
            dataset.catalog.engine.dispose()


    def test_live_evidence_is_utf8_regardless_of_locale(self):
        # Code review #8: evidence live từng ghi theo locale; locale ASCII làm "Khách A" lỗi khi ghi.
        script = """
import sys, tempfile
from pathlib import Path
from uuid import uuid4
from insightagent.evidence.store import EvidenceStore
with tempfile.TemporaryDirectory() as directory:
    store = EvidenceStore(Path(directory))
    content = {"evidence_kind": "postgresql_live", "result_id": str(uuid4()), "source_id": str(uuid4()), "run_id": None,
               "schema_revision": "b" * 64, "semantic_version": "retail-demo-v1", "sql": "SELECT name FROM retail.customers",
               "started_at": "2026-11-05T00:00:00Z", "created_at": "2026-11-05T00:00:00Z", "duration_ms": 1.0,
               "columns": ["name"], "column_types": ["25"], "rows": [{"name": "Kh\\u00e1ch A"}], "truncated": False,
               "row_limit": 100, "upstream_updated_at": None}
    result = store.write_live(content, 2 * 1024 * 1024)
    raw = (Path(directory) / "results" / f"{result.result_id}.json").read_bytes()
    assert "Kh\\u00e1ch A".encode("utf-8") in raw, raw
    assert store.read(result.result_id)["rows"] == [{"name": "Kh\\u00e1ch A"}]
"""
        environment = {**os.environ, "LC_ALL": "C", "LANG": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0",
                       "PYTHONIOENCODING": "utf-8"}
        completed = subprocess.run([sys.executable, "-c", script], env=environment, capture_output=True, text=True,
                                   encoding="utf-8", timeout=60)
        self.assertEqual(completed.returncode, 0, completed.stderr[-2000:])

class ContextPublicationTests(unittest.TestCase):
    def test_parallel_publication_is_complete_and_immutable(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            revision = "a" * 64
            serialized = json.dumps({"metadata": "dữ liệu" * 1500})
            with ThreadPoolExecutor(max_workers=8) as pool:
                tasks = [pool.submit(_publish_context, root, revision, serialized) for _ in range(32)]
                for task in tasks:
                    task.result()
            target = root / f"{revision}.json"
            self.assertEqual(target.read_text(), serialized)
            self.assertEqual(list(root.glob("*.tmp")), [])
            with self.assertRaisesRegex(LiveError, "CONTEXT_CHANGED"):
                _publish_context(root, revision, "changed")
            self.assertEqual(target.read_text(), serialized)

    def test_same_revision_with_reordered_keys_is_not_a_change(self):
        # Code review #5: revision băm JSON đã sắp khóa, nên chỉ đổi thứ tự khóa không phải nội dung khác.
        with TemporaryDirectory() as directory:
            root = Path(directory)
            revision = "b" * 64
            _publish_context(root, revision, json.dumps({"semantics": {"status": "SYNTHETIC_ONLY", "timezone": "UTC"}}))
            original = (root / f"{revision}.json").read_bytes()
            _publish_context(root, revision, json.dumps({"semantics": {"timezone": "UTC", "status": "SYNTHETIC_ONLY"}}))
            self.assertEqual((root / f"{revision}.json").read_bytes(), original)
            with self.assertRaisesRegex(LiveError, "CONTEXT_CHANGED"):
                _publish_context(root, revision, json.dumps({"semantics": {"timezone": "UTC", "status": "OTHER"}}))

    def test_reader_only_sees_target_after_full_temporary_write(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            revision, serialized = "a" * 64, '{"schema": "hoàn chỉnh"}'
            import os
            real_link = os.link

            def inspect_publish(source, target):
                # Hook ngay trước thao tác publish để xác minh đích chưa bị công bố sớm.
                self.assertFalse(Path(target).exists())
                self.assertEqual(Path(source).read_text(), serialized)
                real_link(source, target)

            with patch("insightagent.evidence.store.os.link", side_effect=inspect_publish):
                _publish_context(root, revision, serialized)
            self.assertEqual((root / f"{revision}.json").read_text(), serialized)
