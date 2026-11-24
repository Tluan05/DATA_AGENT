"""Danh mục/context/query nguồn live, dùng trực tiếp service chung với MCP."""
from uuid import UUID

from fastapi import APIRouter, Depends

from insightagent.api.dependencies import get_source_service
from insightagent.api.schemas import ContextRequest, LiveQueryRequest
from insightagent.services.source_queries import SourceService

router = APIRouter()


@router.get("/sources")
def list_sources(sources: SourceService = Depends(get_source_service)):
    """Chỉ trả metadata công khai, không đưa thông tin kết nối ra danh mục."""
    return sources.list_sources()


@router.get("/sources/{source_id}/tables")
def source_tables(source_id: UUID, sources: SourceService = Depends(get_source_service)):
    """Đối chiếu danh mục với schema thực của nguồn đã đăng ký."""
    return sources.tables(str(source_id))


@router.post("/sources/{source_id}/context")
def source_context(source_id: UUID, request: ContextRequest,
                   sources: SourceService = Depends(get_source_service)):
    """Giới hạn context theo bảng đã chọn và giữ revision để query kiểm lại."""
    return sources.context(str(source_id), request.tables)


@router.post("/sources/{source_id}/query")
def source_query(source_id: UUID, request: LiveQueryRequest,
                 sources: SourceService = Depends(get_source_service)):
    """SQL kiểm chứng thủ công vẫn qua policy/evidence; không gọi model."""
    return sources.execute(str(source_id), request.sql, request.schema_revision, request.tables,
                           metric=request.metric, row_limit=request.row_limit)
