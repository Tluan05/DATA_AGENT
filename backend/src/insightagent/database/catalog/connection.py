"""Engine, FK và migration tài nguyên package; không phụ thuộc cwd checkout."""
import fcntl
import hashlib
import tempfile
from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, URL, make_url


def resolve_catalog_url(database_url: str | URL) -> URL:
    """Gắn catalog SQLite dạng file với cwd lúc khởi tạo, không phụ thuộc cwd của process con."""
    url = make_url(database_url)
    database = url.database
    if url.get_backend_name() != "sqlite" or not database or database == ":memory:":
        return url
    # URI memory không thể chia sẻ qua stdio; giữ nguyên cho caller local tự quản lý.
    if database.startswith("file:"):
        if database.startswith("file::memory:") or url.query.get("mode") == "memory":
            return url
        filename = database[5:]
        if filename and not Path(filename).is_absolute():
            return url.set(database="file:" + str(Path(filename).resolve()))
        return url
    return url.set(database=str(Path(database).resolve()))


class Catalog:
    """Registry đơn giản; SQLite cho local, PostgreSQL cho Compose."""

    # Tạo SQLAlchemy engine từ URL SQLite hoặc PostgreSQL.
    # Bật kiểm tra kết nối khi lấy từ pool để phát hiện kết nối đã mất hiệu lực.
    def __init__(self, database_url: str | URL):
        self.engine: Engine = create_engine(resolve_catalog_url(database_url), pool_pre_ping=True)
        if self.engine.dialect.name == "sqlite":
            # SQLite mặc định bỏ qua FK; bật trên mọi connection mới, kể cả pool tạo lại.
            @event.listens_for(self.engine, "connect")
            def enable_foreign_keys(connection, _record):
                cursor = connection.cursor()
                try:
                    cursor.execute("PRAGMA foreign_keys=ON")
                finally:
                    cursor.close()

    # Dùng tài nguyên migration đi cùng package, chạy được khi wheel nằm ngoài checkout.
    # Kết nối của engine nâng schema tuần tự; không tự sửa revision lịch sử.
    def initialize(self) -> None:
        config = Config()
        config.set_main_option("script_location", "insightagent.database.catalog:migrations")
        # Cùng catalog phải chạy migration tuần tự, kể cả API/MCP khởi động đồng thời.
        key = hashlib.sha256(str(self.engine.url).encode()).hexdigest()
        lock_path = Path(tempfile.gettempdir()) / f"insightagent-migration-{key}.lock"
        with lock_path.open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                with self.engine.begin() as connection:
                    config.attributes["connection"] = connection
                    command.upgrade(config, "head")
                    # Catalog legacy có orphan phải dừng rõ ràng; không tự xóa/sửa metadata.
                    if (self.engine.dialect.name == "sqlite"
                            and connection.exec_driver_sql("PRAGMA foreign_key_check").first() is not None):
                        raise RuntimeError("CATALOG_INTEGRITY: Catalog có khóa ngoại không hợp lệ; cần kiểm tra metadata legacy")
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

