"""Health chỉ xác nhận tiến trình API phản hồi, không khẳng định DB/storage sẵn sàng."""
from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health() -> dict:
    """Giữ payload health cũ để client kiểm tra kết nối tiến trình."""
    return {"status": "ok"}
