"""Đọc evidence bất biến; không thực thi lại SQL để dựng kết quả cũ."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from insightagent.api.dependencies import get_evidence_store
from insightagent.evidence.store import EvidenceStore

router = APIRouter()


@router.get("/results/{result_id}")
def get_result(result_id: str, evidence: EvidenceStore = Depends(get_evidence_store)) -> dict:
    """Giữ 404 cho ID sai; reader chung kiểm loại/schema/checksum artifact."""
    try:
        identifier = str(UUID(result_id))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Result không tồn tại.") from exc
    return evidence.read(identifier)
