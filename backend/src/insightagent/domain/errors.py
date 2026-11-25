"""Lỗi nghiệp vụ chung; không phụ thuộc HTTP, MCP SDK hoặc database driver."""

# Mã và thông điệp có kiểm soát để API/MCP không trả nguyên lỗi kết nối chứa secret.
class LiveError(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


class MCPConnectionError(RuntimeError):
    """Kết nối/transport lỗi; không tự gửi lại tool call."""


class MCPToolError(RuntimeError):
    """Lỗi tool có mã ổn định, giữ nguyên nội dung giao thức hiện có."""
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")
