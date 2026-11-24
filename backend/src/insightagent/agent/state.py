"""Trạng thái công khai đi qua các node của graph; không lưu private reasoning."""
from typing import TypedDict


class AgentState(TypedDict, total=False):
    """Dữ liệu một lượt hỏi chảy qua graph; mỗi node chỉ bổ sung phần bước sau cần.

    `total=False` vì state lớn dần theo từng bước. Dependency (model, MCP client) và nhật ký
    của lượt (trace, số lần gọi LLM) không nằm ở đây mà ở `RunScope` trong workflow.py,
    vì graph lỗi giữa chừng thì không trả state, còn nhật ký vẫn phải giữ lại.
    """
    # Đầu vào của lượt.
    question: str
    source_id: str
    run_id: str
    previous: dict          # context đã xác nhận của lượt trước (follow-up)
    # Khám phá nguồn: danh mục bảng → tập bảng model chọn → schema/PK/FK của tập đó.
    catalog: dict
    tables: list[str]
    context: dict
    # Quyết định: kế hoạch model điền (đã grounding) và quyết định ready/needs_input/unsupported.
    intent: dict
    decision: dict
    status: str
    # Kết quả: evidence từ tool, câu trả lời và context xác nhận cho lượt sau.
    result: dict
    answer: str
    confirmed: dict
