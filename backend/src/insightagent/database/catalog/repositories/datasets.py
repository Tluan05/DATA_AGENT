"""Repository dataset/version; transaction không nằm trong HTTP/MCP."""
import json
from sqlalchemy import select, func
from sqlalchemy.engine import Engine
from insightagent.database.catalog.schema import datasets, versions


class DatasetRepository:
    """Các phép đọc/ghi metadata phiên bản trên engine được inject."""
    def __init__(self, engine: Engine):
        self.engine = engine

    # Đọc một dataset có cả id và owner khớp điều kiện truy vấn.
    # Trả dictionary của bản ghi hoặc None nếu không có dữ liệu phù hợp.
    def get_dataset(self, dataset_id: str, owner: str) -> dict | None:
        with self.engine.connect() as connection:
            row = connection.execute(
                select(datasets).where(datasets.c.id == dataset_id, datasets.c.owner == owner)
            ).mappings().first()
            return dict(row) if row else None

    # Kiểm tra dataset thuộc owner trước khi đọc phiên bản được yêu cầu.
    # Giải mã columns_json và profile_json thành cấu trúc Python; thiếu bản ghi trả None.
    def get_version(self, dataset_id: str, version: int, owner: str) -> dict | None:
        if self.get_dataset(dataset_id, owner) is None:
            return None
        with self.engine.connect() as connection:
            row = connection.execute(select(versions).where(
                versions.c.dataset_id == dataset_id, versions.c.version == version
            )).mappings().first()
            if row is None:
                return None
            result = dict(row)
            result["columns"] = json.loads(result.pop("columns_json"))
            result["profile"] = json.loads(result.pop("profile_json"))
            return result

    # Tìm số phiên bản lớn nhất của dataset và cộng một; dataset mới bắt đầu từ 1.
    # Hàm không tự khóa: bên gọi phải giữ khóa nhập dữ liệu để tránh cấp trùng version.
    def next_version(self, dataset_id: str) -> int:
        with self.engine.connect() as connection:
            maximum = connection.execute(
                select(func.max(versions.c.version)).where(versions.c.dataset_id == dataset_id)
            ).scalar()
            return (maximum or 0) + 1

    # Ghi dataset mới nếu được cung cấp và ghi metadata phiên bản trong một transaction.
    # Chuyển cấu trúc cột/profile thành JSON; lỗi ghi sẽ rollback transaction database.
    def insert_version(self, dataset: dict | None, version: dict) -> None:
        with self.engine.begin() as connection:
            if dataset is not None:
                connection.execute(datasets.insert().values(**dataset))
            connection.execute(versions.insert().values(
                dataset_id=version["dataset_id"], version=version["version"],
                sha256=version["sha256"], analytics_sha256=version["analytics_sha256"],
                byte_size=version["byte_size"],
                row_count=version["row_count"],
                columns_json=json.dumps(version["columns"], ensure_ascii=False),
                profile_json=json.dumps(version["profile"], ensure_ascii=False),
                snapshot_path=version["snapshot_path"],
                database_path=version["database_path"], created_at=version["created_at"],
            ))
