"""Tạo cấu hình Compose local và mật khẩu DB, không ghi đè secret cũ."""

import os
from pathlib import Path
import secrets


ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"
SECRET_DIR = ROOT / ".secrets"
PASSWORD_FILE = SECRET_DIR / "postgres_password"
# Warehouse (service `warehouse` của Compose): mật khẩu quản trị (secret của container, CLI nạp dùng)
# và mật khẩu role đọc insight_reader (CLI nạp tạo role bằng file này).
WAREHOUSE_SECRETS = (SECRET_DIR / "warehouse_admin_password", SECRET_DIR / "warehouse_reader_password")


# Tạo file mới với quyền 600 và ghi nội dung UTF-8.
# Dùng O_EXCL để từ chối ghi đè file đã tồn tại, bảo vệ cấu hình hoặc secret cũ.
def write_private(path: Path, content: str) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(content)


def ensure_warehouse_secrets() -> list[str]:
    """Tạo mật khẩu warehouse còn thiếu (quyền 600); file đã có được giữ nguyên."""
    SECRET_DIR.mkdir(mode=0o700, exist_ok=True)
    created = []
    for path in WAREHOUSE_SECRETS:
        if not path.exists():
            write_private(path, secrets.token_hex(32) + "\n")
            created.append(path.name)
    return created


# Tạo cấu hình Compose local, thư mục riêng tư và mật khẩu PostgreSQL ngẫu nhiên.
# Giữ nguyên khi cả .env và secret đã có; dừng nếu chỉ tồn tại một trong hai.
# Ghi UID/GID của người chạy vào .env để container có quyền ghi storage phù hợp.
# Mật khẩu warehouse được bổ sung độc lập, kể cả khi cấu hình cũ đã tồn tại.
def main() -> int:
    if ENV_FILE.exists() and PASSWORD_FILE.exists():
        created = ensure_warehouse_secrets()
        print("Cấu hình local đã tồn tại; giữ nguyên .env và database secret."
              + (" Đã tạo " + ", ".join(created) + " (quyền 600)." if created else ""))
        return 0
    if ENV_FILE.exists() or PASSWORD_FILE.exists():
        raise SystemExit("Chỉ có một trong hai file .env/secret; kiểm tra thủ công trước khi tiếp tục.")

    SECRET_DIR.mkdir(mode=0o700, exist_ok=True)
    SECRET_DIR.chmod(0o700)
    data_dir = ROOT / "var"
    data_dir.mkdir(mode=0o700, exist_ok=True)
    data_dir.chmod(0o700)
    write_private(PASSWORD_FILE, secrets.token_hex(32) + "\n")
    write_private(
        ENV_FILE,
        "INSIGHTAGENT_POSTGRES_DB=insightagent\n"
        "INSIGHTAGENT_POSTGRES_USER=insightagent\n"
        "API_PORT=8000\n"
        f"APP_UID={os.getuid()}\n"
        f"APP_GID={os.getgid()}\n",
    )
    ensure_warehouse_secrets()
    print("Đã tạo .env, .secrets/postgres_password và mật khẩu warehouse (quyền 600); không commit các file này.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
