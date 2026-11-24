"""Integrity dùng chung context/query, không tự tin cậy analytics legacy."""
from pathlib import Path
from insightagent.core.hashing import hash_file
from insightagent.domain.errors import QueryRejected


def verify_dataset_integrity(dataset: dict) -> tuple[Path, str]:
    """Dùng chung cho SQL và context; không tin metadata khi file nguồn bị sửa."""
    snapshot = Path(dataset["snapshot_path"])
    if not snapshot.is_file() or hash_file(snapshot) != dataset["sha256"]:
        raise QueryRejected("SOURCE_CHANGED: Snapshot đã thay đổi hoặc bị thiếu.")

    database_path = Path(dataset["database_path"])
    if not database_path.is_file():
        raise QueryRejected("ANALYTICS_MISSING: Kho phân tích của phiên bản đã bị thiếu.")
    expected_hash = dataset.get("analytics_sha256")
    if not expected_hash:
        raise QueryRejected("ANALYTICS_UNVERIFIED: Phiên bản chưa có checksum; cần tái tạo từ CSV đã xác minh.")
    if hash_file(database_path) != expected_hash:
        raise QueryRejected("ANALYTICS_CHANGED: Kho phân tích đã thay đổi.")
    return database_path, expected_hash


