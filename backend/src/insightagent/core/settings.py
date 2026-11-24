"""Cấu hình local; không đọc file hay thay đổi môi trường khi import."""

from dataclasses import dataclass
import os
from pathlib import Path

from sqlalchemy.engine import URL
from insightagent.core.paths import workspace_root


# Nạp cặp KEY=VALUE từ file .env được chỉ định hoặc file ở gốc dự án.
# Bỏ dòng trống/comment, kiểm tra tên biến và gỡ nháy bao giá trị.
# Giữ nguyên biến môi trường đã tồn tại; thiếu file thì không thay đổi môi trường.
def load_dotenv(env_path: Path | None = None) -> None:
    target = env_path or workspace_root() / ".env"
    if not target.is_file():
        return
    for number, raw_line in enumerate(target.read_text(encoding="utf-8").splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(f"{target}:{number}: cấu hình .env không có dấu '='.")
        key, value = line.split("=", 1)
        key = key.strip()
        if not key.isidentifier():
            raise ValueError(f"{target}:{number}: tên biến môi trường không hợp lệ.")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key, value)


# Lấy thư mục lưu dữ liệu từ INSIGHTAGENT_DATA_DIR, mặc định là var.
# Trả đối tượng Path; hàm này không tạo thư mục hoặc kiểm tra quyền ghi.
def data_dir_from_env() -> Path:
    return Path(os.getenv("INSIGHTAGENT_DATA_DIR", "var"))


# Chọn cấu hình DB theo thứ tự: Docker secret, DATABASE_URL, PostgreSQL local.
# Kiểm tra secret, tên user/database và cổng khi dựng URL PostgreSQL.
# Chỉ trả None để bên gọi dùng SQLite khi không có cấu hình PostgreSQL; cấu hình thiếu báo lỗi.
def database_url_from_env() -> str | URL | None:
    secret_file = os.getenv("INSIGHTAGENT_DB_PASSWORD_FILE")
    if secret_file:
        secret_path = Path(secret_file)
        password = secret_path.read_text(encoding="utf-8").strip()
        if not password:
            raise ValueError("Database secret file rỗng.")
        default_host = "db"
    else:
        direct_url = os.getenv("DATABASE_URL")
        if direct_url:
            return direct_url
        password = os.getenv("POSTGRES_PASSWORD")
        default_host = "localhost"
        if not password:
            if os.getenv("POSTGRES_USER") or os.getenv("POSTGRES_DB"):
                raise ValueError("Cần POSTGRES_PASSWORD khi cấu hình PostgreSQL local.")
            return None

    username = os.getenv("POSTGRES_USER")
    database = os.getenv("POSTGRES_DB")
    if not username or not database:
        raise ValueError("Cần POSTGRES_USER và POSTGRES_DB khi dùng PostgreSQL.")
    port = int(os.getenv("POSTGRES_PORT", "5432"))
    if not 1 <= port <= 65535:
        raise ValueError("POSTGRES_PORT phải trong khoảng 1–65535.")
    return URL.create(
        "postgresql+psycopg",
        username=username,
        password=password,
        host=os.getenv("POSTGRES_HOST", default_host),
        port=port,
        database=database,
    )


# Nhà cung cấp LLM hỗ trợ; Ollama local là mặc định, cloud chỉ bật khi cấu hình tường minh.
LLM_PROVIDERS = ("ollama", "groq")


@dataclass(frozen=True)
class LLMSettings:
    """Lựa chọn LLM của process; key không nằm ở đây mà trong file secret được trỏ tới."""
    provider: str
    model: str | None
    api_key_file: Path | None


# Đọc INSIGHTAGENT_LLM_PROVIDER/MODEL/API_KEY_FILE. Không tự chuyển sang nhà cung cấp khác khi
# lỗi; key mặc định nằm ở .secrets/<provider>_api_key (thư mục đã nằm trong .gitignore).
def llm_settings_from_env() -> LLMSettings:
    provider = os.getenv("INSIGHTAGENT_LLM_PROVIDER", "ollama").strip().lower() or "ollama"
    if provider not in LLM_PROVIDERS:
        raise ValueError("INSIGHTAGENT_LLM_PROVIDER phải là một trong: " + ", ".join(LLM_PROVIDERS))
    model = os.getenv("INSIGHTAGENT_LLM_MODEL", "").strip() or None
    if provider == "ollama":
        return LLMSettings(provider, model, None)
    key_file = os.getenv("INSIGHTAGENT_LLM_API_KEY_FILE", "").strip()
    return LLMSettings(provider, model, Path(key_file) if key_file else workspace_root() / ".secrets" / f"{provider}_api_key")


# Đọc secret một dòng (API key); thiếu file hoặc rỗng thì báo lỗi rõ, không in nội dung.
def read_secret_file(path: Path) -> str:
    try:
        secret = path.read_text(encoding="utf-8").strip()
    except OSError:
        raise ValueError(f"Không đọc được file secret: {path}") from None
    if not secret:
        raise ValueError(f"File secret rỗng: {path}")
    return secret
