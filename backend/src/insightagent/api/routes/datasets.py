"""HTTP adapter cho file/version; phép nhập và query vẫn thuộc service."""
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from insightagent.api.dependencies import get_dataset_service
from insightagent.api.schemas import QueryRequest
from insightagent.domain.errors import DatasetNotFound
from insightagent.services.datasets import DatasetError, DatasetService
from insightagent.services.file_queries import QueryRejected, execute_query

router = APIRouter()


def ingest(service: DatasetService, file: UploadFile, dataset_id: str | None = None) -> dict:
    """Đổi lỗi service sang HTTP và luôn đóng upload, kể cả lúc CSV bị từ chối."""
    try:
        return service.ingest(file.file, file.filename or "", dataset_id=dataset_id)
    except DatasetError as exc:
        status = 413 if "vượt giới hạn" in str(exc) else 422
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    except DatasetNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    finally:
        file.file.close()


@router.post("/datasets", status_code=201)
def create_dataset(file: UploadFile = File(...), service: DatasetService = Depends(get_dataset_service)) -> dict:
    """Nhập CSV thành dataset mới; không thay bytes/version đã lưu."""
    return ingest(service, file)


@router.post("/datasets/{dataset_id}/versions", status_code=201)
def create_version(dataset_id: str, file: UploadFile = File(...),
                   service: DatasetService = Depends(get_dataset_service)) -> dict:
    """Tạo version mới cho đúng dataset, giữ toàn bộ version cũ."""
    return ingest(service, file, dataset_id)


@router.get("/datasets/{dataset_id}")
def get_dataset(dataset_id: str, service: DatasetService = Depends(get_dataset_service)) -> dict:
    """Chỉ đọc dataset trong phạm vi owner local của service."""
    try:
        return service.get_dataset(dataset_id)
    except DatasetNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/datasets/{dataset_id}/versions/{version}")
def get_version(dataset_id: str, version: int, service: DatasetService = Depends(get_dataset_service)) -> dict:
    """Loại đường dẫn storage nội bộ khỏi metadata/profile trả cho client."""
    try:
        record = service.get_version(dataset_id, version)
        return service.public_version(record)
    except DatasetNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/datasets/{dataset_id}/versions/{version}/query")
def query(dataset_id: str, version: int, request: QueryRequest,
          service: DatasetService = Depends(get_dataset_service)) -> dict:
    """Query một lần qua integrity/policy/worker dùng chung; không tự retry HTTP."""
    try:
        return execute_query(service, dataset_id, version, request.sql, row_limit=request.row_limit)
    except DatasetNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except QueryRejected as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
