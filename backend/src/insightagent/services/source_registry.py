"""Registry nguồn server; không đọc DB hoặc ghi catalog trong constructor."""
import json
import re
from pathlib import Path
from insightagent.database.config import SourceConfig
from insightagent.domain.errors import LiveError


def load_sources(path: Path | None) -> list[SourceConfig]:
    if path is None:
        return []
    try:
        configs = [SourceConfig.model_validate(item) for item in json.loads(path.read_text(encoding="utf-8"))]
        if len({item.source_id for item in configs}) != len(configs):
            raise ValueError("duplicate source")
        for config in configs:
            if len(set(config.tables)) != len(config.tables) or any(not re.fullmatch(r"[a-z][a-z0-9_]*", table) for table in config.tables):
                raise ValueError("invalid relation")
        return configs
    # Thông báo chung tránh lộ nội dung cấu hình hoặc lỗi chứa thông tin kết nối.
    except Exception:
        raise LiveError("SOURCE_CONFIG", "Cấu hình nguồn không hợp lệ; kiểm tra file phía server") from None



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
            raise LiveError("SOURCE_NOT_FOUND", "Nguồn không tồn tại hoặc không được phép")
        return self.configs[source_id]
