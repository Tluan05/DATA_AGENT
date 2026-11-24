"""Client local cho workflow; không tự retry tool có evidence side effect."""
from contextlib import asynccontextmanager
from pathlib import Path
import sys
import os

from jsonschema import validate, ValidationError, FormatChecker
from pydantic import ValidationError as ModelValidationError
from mcp import Client, StdioServerParameters
from insightagent.mcp.contracts import ToolResponse
from insightagent.domain.errors import MCPConnectionError, MCPToolError
from insightagent.core.paths import workspace_root


# Lớp adapter dành cho workflow: dùng SDK để giao tiếp và kiểm tra hợp đồng hai đầu.
# Không chứa LLM và không tự quyết định câu SQL cần chạy.
class InsightMCPClient:
    # Nhận kết nối SDK đã mở; danh sách tool sẽ được nạp ở bước discover.
    def __init__(self, client: Client):
        self.client = client
        self.tools = {}

    # Hỏi server danh sách tool và schema; chỉ chấp nhận đúng bộ tool của bản local này.
    # Lưu schema để các lần gọi sau kiểm tra được input và output.
    async def discover(self):
        listing = await self.client.list_tools()
        self.tools = {tool.name: tool for tool in listing.tools}
        required = {"get_dataset_context", "execute_sql"}
        supported = required | {"list_source_tables", "get_source_context", "execute_source_sql"}
        if not required <= set(self.tools) or not set(self.tools) <= supported:
            raise MCPConnectionError("MCP server thiếu tool bắt buộc hoặc có tool chưa hỗ trợ.")
        return self.tools

    # Kiểm tra input → gọi MCP → kiểm tra output → trả dữ liệu hoặc lỗi có mã.
    # Hàm chỉ gửi một lần: mất phản hồi không đồng nghĩa SQL chưa chạy hoặc chưa lưu evidence.
    async def call(self, name: str, arguments: dict) -> dict:
        if name not in self.tools:
            raise MCPToolError("UNKNOWN_TOOL", "Tool chưa được khám phá.")
        schema = self.tools[name].input_schema
        try:
            # FormatChecker kiểm tra cả định dạng UUID; kiểm tra thêm khóa lạ bên dưới.
            validate(arguments, schema, format_checker=FormatChecker())
            if set(arguments) - set(schema.get("properties", {})):
                raise MCPToolError("INVALID_ARGUMENT", "Tham số ngoài hợp đồng tool.")
        except ValidationError as exc:
            raise MCPToolError("INVALID_ARGUMENT", "Tham số không khớp schema tool.") from exc
        try:
            result = await self.client.call_tool(name, arguments)
        except Exception as exc:
            raise MCPConnectionError("MCP_CONNECTION_ERROR: tool call bị gián đoạn; không tự retry.") from exc
        # Lỗi validation của SDK có thể xảy ra trước handler nên chưa có ToolResponse.
        if result.structured_content is None:
            raise MCPToolError("INVALID_ARGUMENT" if result.is_error else "INVALID_RESPONSE",
                               "Server không trả phản hồi theo hợp đồng.")
        try:
            # Kiểm tra schema server công bố, rồi hợp đồng phản hồi mà workflow sử dụng.
            validate(result.structured_content, self.tools[name].output_schema)
            response = ToolResponse.model_validate(result.structured_content)
        except (ValidationError, ModelValidationError) as exc:
            raise MCPToolError("INVALID_RESPONSE", "Output không khớp hợp đồng tool.") from exc
        # Không gắn dữ liệu của tool khác hoặc envelope mâu thuẫn vào lượt gọi này.
        # Validator outcome chạy lại ở client vì JSON Schema không chứa ràng buộc đó.
        if response.tool != name or response.ok == result.is_error:
            raise MCPToolError("INVALID_RESPONSE", "Tool hoặc trạng thái phản hồi không khớp lượt gọi.")
        if result.is_error or not response.ok:
            if response.error:
                raise MCPToolError(response.error.code, response.error.message)
            raise MCPToolError("INVALID_RESPONSE", "Phản hồi lỗi thiếu mã lỗi.")
        return response.model_dump(mode="json")


# Dùng bằng async with: SDK khởi chạy server qua stdio và dọn kết nối/process khi thoát.
# query_timeout giới hạn worker SQL; read_timeout giới hạn chờ phản hồi MCP ở client.
@asynccontextmanager
async def connect(data_root: Path | None = None, *, query_timeout: float = 5.0,
                  read_timeout: float = 25.0, sources_config: Path | None = None,
                  catalog_config: Path | None = None, catalog_url: str | None = None):
    args = ["-m", "insightagent.mcp.server", "--query-timeout", str(query_timeout)]
    if data_root is not None:
        args += ["--data-root", str(data_root.resolve())]
    if sources_config is not None:
        args += ["--sources-config", str(sources_config.resolve())]
    if catalog_config is not None:
        args += ["--catalog-config", str(catalog_config.resolve())]
    # Chỉ chuyển các biến cấu hình ứng dụng cần thiết sang process con.
    # Khi chỉ định data_root, dùng SQLite cô lập và không chuyển cấu hình DB thật.
    config_keys = ("INSIGHTAGENT_PROJECT_ROOT", "INSIGHTAGENT_DATA_DIR", "DATABASE_URL", "INSIGHTAGENT_DB_PASSWORD_FILE",
                   "POSTGRES_USER", "POSTGRES_DB", "POSTGRES_PASSWORD", "POSTGRES_HOST", "POSTGRES_PORT")
    config_env = {key: os.environ[key] for key in config_keys if key in os.environ} if data_root is None else {}
    if catalog_url is not None:
        if data_root is None:
            raise ValueError("Catalog đã resolve cần data_root tường minh đi cùng")
        # URL có thể chứa mật khẩu: chỉ chuyển qua environment của child, không qua argv.
        # Flag riêng khiến --data-root thông thường tiếp tục bỏ qua DB ambient.
        config_env = {"INSIGHTAGENT_MCP_CATALOG_URL": catalog_url}
        args.append("--catalog-from-env")
    # Resolver độc lập độ sâu module; nguồn/storage đã được truyền bằng đường dẫn tuyệt đối.
    parameters = StdioServerParameters(command=sys.executable, args=args, env=config_env,
                                       cwd=str(workspace_root()))
    # Phân biệt lỗi khởi động với ngoại lệ phát sinh trong phần sử dụng client của bên gọi.
    entered = False
    try:
        async with Client(parameters, read_timeout_seconds=read_timeout) as client:
            adapter = InsightMCPClient(client)
            await adapter.discover()
            entered = True
            yield adapter
    except Exception as exc:
        if entered:
            # Giữ nguyên lỗi sau khi đã kết nối, tránh gắn nhầm mọi lỗi thành lỗi startup.
            raise
        raise MCPConnectionError("MCP_CONNECTION_ERROR: Không khởi động/kết nối được server.") from exc
