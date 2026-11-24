"""Lấy service đã khởi tạo một lần bởi composition root, không mở DB theo request."""
from fastapi import Request

from insightagent.services.datasets import DatasetService
from insightagent.services.source_queries import SourceService
from insightagent.services.runs import RunService
from insightagent.evidence.store import EvidenceStore


def get_dataset_service(request: Request) -> DatasetService:
    """Dùng catalog/storage đã ghim cho vòng đời ứng dụng."""
    return request.app.state.dataset_service


def get_source_service(request: Request) -> SourceService:
    """HTTP và MCP đi qua cùng service/policy nguồn live."""
    return request.app.state.source_service


def get_run_service(request: Request) -> RunService:
    """Giữ một runner của API, không tạo thêm task queue hay worker riêng cho route."""
    return request.app.state.run_service


def get_evidence_store(request: Request) -> EvidenceStore:
    """Dùng reader chung để evidence file/live giữ cùng kiểm tra integrity."""
    return request.app.state.evidence_store
