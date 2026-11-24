"""Use case nhập CSV bất biến; constructor nhận catalog đã bootstrap."""
import hashlib
import os
from pathlib import Path
from threading import Lock
from typing import BinaryIO
from uuid import uuid4
from insightagent.database.catalog import Catalog
from insightagent.core.clock import now_utc
from insightagent.core.hashing import hash_file
from insightagent.domain.errors import DatasetError, DatasetNotFound
from insightagent.evidence.store import EvidenceStore
from insightagent.database.duckdb.ingestion import (MAX_UPLOAD_BYTES,
    ingestion_lock, copy_limited, scan_csv, build_analytics_database)


class DatasetService:
    """Một owner local; đường dẫn storage luôn do server cấp."""

    # Chỉ giữ các dependency đã bootstrap; không tạo thư mục, engine hoặc chạy migration.
    def __init__(self, root: Path, catalog: Catalog, *, evidence: EvidenceStore | None = None,
                 max_upload_bytes: int = MAX_UPLOAD_BYTES):
        self.root = root.resolve()
        self.catalog = catalog
        # Store chỉ giữ đường dẫn; fallback này vẫn thuần và tránh lỗi muộn sau khi SQL đã chạy.
        self.evidence = evidence if evidence is not None else EvidenceStore(self.root)
        self.repository = catalog.datasets
        self.max_upload_bytes = max_upload_bytes
        self._lock = Lock()

    # Nhập CSV thành dataset mới hoặc phiên bản tiếp theo của dataset thuộc owner.
    # Trong vùng khóa: ghi file tạm, lập profile, tạo DuckDB và đối chiếu số dòng.
    # Chuyển file sang vị trí chính thức rồi ghi catalog; nếu lỗi thì dọn file của lần nhập.
    # Trả metadata công khai của phiên bản, không trả đường dẫn lưu trữ nội bộ.
    def ingest(self, source: BinaryIO, filename: str, *, dataset_id: str | None = None,
               owner: str = "local") -> dict:
        if not filename.lower().endswith(".csv"):
            raise DatasetError("Chỉ nhận file .csv ở V1.")
        with self._lock, ingestion_lock(self.root):
            existing = self.repository.get_dataset(dataset_id, owner) if dataset_id else None
            if dataset_id and existing is None:
                raise DatasetNotFound("Dataset không tồn tại hoặc không thuộc owner.")
            identifier = dataset_id or str(uuid4())
            version_number = self.repository.next_version(identifier)
            directory = self.root / "datasets" / identifier
            directory.mkdir(parents=True, exist_ok=True)
            snapshot = directory / f"v{version_number}.csv"
            analytics = directory / f"v{version_number}.duckdb"
            staged_csv = directory / f".{uuid4().hex}.csv.tmp"
            staged_db = directory / f".{uuid4().hex}.duckdb.tmp"
            try:
                sha256, byte_size = copy_limited(source, staged_csv, self.max_upload_bytes)
                profile = scan_csv(staged_csv)
                loaded_rows, duplicate_count = build_analytics_database(
                    staged_csv, staged_db, profile["columns"]
                )
                if loaded_rows != profile["row_count"]:
                    raise DatasetError(
                        f"Số record nạp ({loaded_rows}) khác CSV nguồn ({profile['row_count']})."
                    )
                profile["exact_duplicate_excess_rows"] = duplicate_count
                os.replace(staged_csv, snapshot)
                os.replace(staged_db, analytics)
                record = {
                    "dataset_id": identifier, "version": version_number,
                    "sha256": sha256, "analytics_sha256": hash_file(analytics), "byte_size": byte_size,
                    "row_count": profile["row_count"], "columns": profile["columns"],
                    "profile": profile, "snapshot_path": str(snapshot),
                    "database_path": str(analytics), "created_at": now_utc(),
                }
                dataset = None if existing else {
                    "id": identifier, "owner": owner, "name": Path(filename).name,
                    "created_at": now_utc(),
                }
                self.repository.insert_version(dataset, record)
                return self.public_version(record)
            except Exception:
                for path in (staged_csv, staged_db, snapshot, analytics):
                    path.unlink(missing_ok=True)
                raise

    # Khôi phục legacy bằng version mới; giữ nguyên toàn bộ file/version cũ.
    # Dùng cùng stream đã xác minh hash, ingest vẫn cấp version dưới khóa hiện có.
    def rebuild_verified_version(self, dataset_id: str, version: int, *, owner: str = "local") -> dict:
        record = self.get_version(dataset_id, version, owner)
        with Path(record["snapshot_path"]).open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
            if digest != record["sha256"]:
                raise DatasetError("Snapshot đã thay đổi; không thể tái tạo kho phân tích.")
            source.seek(0)
            return self.ingest(source, "verified-rebuild.csv", dataset_id=dataset_id, owner=owner)

    # Tra dataset trong catalog theo dataset_id và owner.
    # Trả metadata hoặc báo DatasetNotFound nếu không tồn tại hay không thuộc owner.
    def get_dataset(self, dataset_id: str, owner: str = "local") -> dict:
        row = self.repository.get_dataset(dataset_id, owner)
        if row is None:
            raise DatasetNotFound("Dataset không tồn tại hoặc không thuộc owner.")
        return row

    # Tra đúng phiên bản dataset và kiểm tra owner thông qua catalog.
    # Trả bản ghi nội bộ gồm đường dẫn file; báo DatasetNotFound nếu không truy cập được.
    def get_version(self, dataset_id: str, version: int, owner: str = "local") -> dict:
        row = self.repository.get_version(dataset_id, version, owner)
        if row is None:
            raise DatasetNotFound("Phiên bản dataset không tồn tại hoặc không thuộc owner.")
        return row

    # Chọn các trường metadata được phép đưa vào phản hồi API.
    # Giữ định danh, version, hash, kích thước, profile và thời gian; bỏ đường dẫn nội bộ.
    @staticmethod
    def public_version(record: dict) -> dict:
        return {key: record[key] for key in (
            "dataset_id", "version", "sha256", "analytics_sha256", "byte_size", "row_count", "columns", "profile", "created_at"
        )}
