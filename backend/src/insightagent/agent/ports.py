"""Các cổng nhỏ để workflow không phụ thuộc HTTP, MCP SDK hoặc kết nối dữ liệu."""
from dataclasses import dataclass
from typing import Any, Generic, Protocol, TypeVar

from pydantic import BaseModel

ModelOutput = TypeVar("ModelOutput", bound=BaseModel)


@dataclass(frozen=True)
class ModelRequest(Generic[ModelOutput]):
    """Yêu cầu đã được planner ràng buộc schema; provider chỉ vận chuyển và kiểm JSON."""
    output_type: type[ModelOutput]
    system: str
    payload: dict[str, Any]
    schema: dict[str, Any]


class ModelPort(Protocol):
    """Trả model Pydantic đúng hợp đồng, không điều khiển vòng lặp công cụ."""
    async def generate(self, request: ModelRequest[ModelOutput]) -> ModelOutput:
        ...


class ToolPort(Protocol):
    """Một lần gửi tool; lỗi transport không cấp quyền gửi lại query."""
    async def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        ...
