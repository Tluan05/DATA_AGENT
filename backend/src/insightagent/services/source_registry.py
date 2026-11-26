"""Registry nguồn server; không đọc DB hoặc ghi catalog trong constructor."""
import json
import re
from pathlib import Path
from insightagent.database.source_config import SourceConfig
from insightagent.domain.errors import AppError
from insightagent.semantic import available_versions, contract_sha256, load_contract


def resolve_semantics(config: SourceConfig) -> SourceConfig:
    """Nội dung hợp đồng ngữ nghĩa lấy từ package theo `semantic_version` đã ghim.

    File cấu hình nguồn chỉ cần ghim phiên bản; bản `semantics` cũ ghi kèm (vd. sources.json tạo
    trước khi có semantic layer) được thay bằng hợp đồng đóng gói, để mọi tiến trình dùng đúng một
    định nghĩa. Có `semantic_sha256` thì phải khớp nội dung hợp đồng đóng gói. Phiên bản không có
    trong package thì không được ghim SHA và giữ nguyên `semantics` (thường là `unmapped`).
    """
    if config.semantic_version not in available_versions():
        if config.semantic_sha256:
            raise ValueError("pinned contract is not packaged")
        return config
    if config.semantic_sha256 and config.semantic_sha256 != contract_sha256(config.semantic_version):
        raise ValueError("semantic contract checksum mismatch")
    return config.model_copy(update={"semantics": load_contract(config.semantic_version)})


def load_sources(path: Path | None) -> list[SourceConfig]:
    """Đọc và kiểm cấu hình nguồn phía server; lỗi chỉ trả mã chung, không lộ nội dung file."""
    if path is None:
        return []
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        raise AppError("SOURCE_CONFIG", "Cấu hình nguồn không hợp lệ; kiểm tra file phía server") from None
    return parse_sources(items)


def parse_sources(items: list) -> list[SourceConfig]:
    """Kiểm danh sách cấu hình nguồn đã đọc (dùng chung cho file và cho script tạo cấu hình trước khi ghi).

    Lỗi chỉ trả mã chung, không lộ nội dung cấu hình hoặc thông tin kết nối.
    """
    try:
        configs = [resolve_semantics(SourceConfig.model_validate(item)) for item in items]
        if len({item.source_id for item in configs}) != len(configs):
            raise ValueError("duplicate source")
        for config in configs:
            if len(set(config.tables)) != len(config.tables) or any(not re.fullmatch(r"[a-z][a-z0-9_]*", table) for table in config.tables):
                raise ValueError("invalid relation")
        return configs
    # Thông báo chung tránh lộ nội dung cấu hình hoặc lỗi chứa thông tin kết nối.
    except Exception:
        raise AppError("SOURCE_CONFIG", "Cấu hình nguồn không hợp lệ; kiểm tra file phía server") from None



class SourceRegistry:
    """Chỉ nguồn còn cấu hình mới được công bố; không trả cấu hình private cho model."""
    def __init__(self, configs: list[SourceConfig]):
        self.configs = {str(config.source_id): config for config in configs}

    @staticmethod
    def public_source(config: SourceConfig) -> dict:
        return {"source_id": str(config.source_id), "name": config.name, "kind": "postgresql",
                "semantic_version": config.semantic_version, "semantic_status": config.semantics.get("status", "UNMAPPED")}

    def list_sources(self) -> list[dict]:
        return [self.public_source(config) for config in self.configs.values()]

    def config(self, source_id: str) -> SourceConfig:
        if source_id not in self.configs:
            raise AppError("SOURCE_NOT_FOUND", "Nguồn không tồn tại hoặc không được phép")
        return self.configs[source_id]
