"""Lỗi nghiệp vụ chung; không phụ thuộc HTTP, MCP SDK hoặc database driver."""

# Mã và thông điệp có kiểm soát để API/MCP không trả nguyên lỗi kết nối chứa secret.
class LiveError(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


class QueryRejected(ValueError):
    """Câu SQL nằm ngoài hợp đồng truy vấn đọc của V1."""


class DatasetError(ValueError):
    """Dữ liệu người dùng không đạt hợp đồng đầu vào."""


class DatasetNotFound(KeyError):
    """Dataset/version không tồn tại hoặc khác owner.

    Lỗi riêng để API/MCP chỉ báo 404/DATASET_NOT_FOUND cho đúng trường hợp này, không
    nuốt KeyError do lỗi lập trình. Kế thừa KeyError để caller cũ vẫn bắt được.
    """
    def __str__(self) -> str:
        # KeyError mặc định bọc message trong nháy đơn; trả thông điệp gốc cho người đọc.
        return str(self.args[0]) if self.args else ""


class MCPConnectionError(RuntimeError):
    """Kết nối/transport lỗi; không tự gửi lại tool call."""


class MCPToolError(RuntimeError):
    """Lỗi tool có mã ổn định, giữ nguyên nội dung giao thức hiện có."""
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")
