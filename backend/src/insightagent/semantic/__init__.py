"""Kho hợp đồng ngữ nghĩa đóng gói theo phiên bản (`contracts/<version>.toml`).

Chỉ phía server dùng module này (registry nguồn, demo, evaluation): nó đọc file trong package rồi
kiểm bằng `SemanticContract`. Agent không đọc file; Agent nhận hợp đồng qua `SourceContext.semantics`.
"""
from functools import lru_cache
from importlib import resources
import tomllib

from insightagent.core.canonical_json import canonical_sha256
from insightagent.domain.semantics import SemanticContract


def available_versions() -> list[str]:
    """Các phiên bản hợp đồng có trong package."""
    folder = resources.files(__package__) / "contracts"
    return sorted(item.name[:-5] for item in folder.iterdir() if item.name.endswith(".toml"))


@lru_cache(maxsize=None)
def _load(version: str) -> SemanticContract:
    if version not in available_versions():
        raise KeyError(version)
    text = (resources.files(__package__) / "contracts" / f"{version}.toml").read_text(encoding="utf-8")
    contract = SemanticContract.model_validate(tomllib.loads(text))
    if contract.version != version:
        raise ValueError("Tên file hợp đồng khác trường version")
    return contract


def load_contract(version: str) -> dict:
    """Hợp đồng dạng dict (đưa vào `semantics` của nguồn); bản sao mới mỗi lần gọi."""
    return _load(version).model_dump(mode="json")


def contract_sha256(version: str) -> str:
    """Băm nội dung hợp đồng đã chuẩn hóa; dùng để ghim phiên bản trong cấu hình nguồn."""
    return canonical_sha256(load_contract(version))
