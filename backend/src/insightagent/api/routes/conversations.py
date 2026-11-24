"""HTTP adapter cho hội thoại/run; lifecycle và persistence thuộc RunService."""
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from insightagent.api.dependencies import get_run_service
from insightagent.api.schemas import ConversationRequest, RunRequest
from insightagent.services.runs import RunService

router = APIRouter()


@router.post("/conversations", status_code=201)
def create_conversation(request: ConversationRequest, runs: RunService = Depends(get_run_service)):
    """Ghim nguồn vào hội thoại; đổi nguồn cần hội thoại khác."""
    return runs.create_conversation(str(request.source_id))


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: UUID, runs: RunService = Depends(get_run_service)):
    """Cho UI xác minh nguồn của ID khôi phục, kể cả hội thoại đang rỗng."""
    return runs.conversation(str(conversation_id))


@router.get("/conversations/{conversation_id}/runs")
def run_history(conversation_id: UUID, limit: int = Query(default=50, ge=1, le=100),
                offset: int = Query(default=0, ge=0), runs: RunService = Depends(get_run_service)):
    """Chỉ đọc trang run đã lưu; refresh không phát lại query hoặc câu hỏi."""
    return runs.history(str(conversation_id), limit=limit, offset=offset)


@router.post("/conversations/{conversation_id}/runs", status_code=202)
async def create_run(conversation_id: UUID, request: RunRequest, runs: RunService = Depends(get_run_service)):
    """Trả queued ngay; giữ async route để runner tạo task trong event loop API."""
    return runs.submit(str(conversation_id), request.question)


@router.get("/runs/{run_id}")
def get_run(run_id: UUID, runs: RunService = Depends(get_run_service)):
    """Đọc trạng thái cuối hoặc needs_input mà không thực thi lại workflow."""
    return runs.get(str(run_id))


@router.get("/runs/{run_id}/trace")
def get_trace(run_id: UUID, runs: RunService = Depends(get_run_service)):
    """Chỉ trả metadata được công bố; không có private reasoning."""
    return runs.trace(str(run_id))
