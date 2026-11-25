"""Composition root API/MCP/tests; chuẩn bị storage, catalog và đăng ký nguồn."""
from dataclasses import dataclass
import os
from pathlib import Path
from sqlalchemy.engine import URL
from insightagent.core.settings import (LLMSettings, load_dotenv, data_dir_from_env, database_url_from_env,
                                        read_secret_file)
from insightagent.database.catalog import Catalog
from insightagent.database.catalog.repositories.runs import RunRepository
from insightagent.database.config import SourceConfig
from insightagent.database.duckdb.ingestion import MAX_UPLOAD_BYTES
from insightagent.evidence.store import EvidenceStore
from insightagent.agent.providers.groq import GroqModel
from insightagent.domain.errors import LiveError
from insightagent.services.datasets import DatasetService
from insightagent.services.source_queries import SourceService
from insightagent.services.source_registry import load_sources


@dataclass
class ServiceBundle:
    """Sở hữu pool catalog của process; worker/model/runtime do caller quản lý riêng."""
    root: Path
    catalog: Catalog
    datasets: DatasetService
    sources: SourceService
    evidence: EvidenceStore
    run_repository: RunRepository
    sources_config: Path | None

    def close(self) -> None:
        self.catalog.engine.dispose()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()


def create_services(data_root: Path | None = None, database_url: str | URL | None = None, *,
                    sources_config: Path | None = None, catalog_config: Path | None = None,
                    max_upload_bytes: int = MAX_UPLOAD_BYTES, source_timeout_ms: int = 5000,
                    source_byte_limit: int = 2 * 1024 * 1024,
                    configs: list[SourceConfig] | None = None) -> ServiceBundle:
    """Explicit root không đọc .env mặc định hoặc nguồn thật từ ambient environment.

    Chuẩn bị root, migrate tuần tự, đăng ký nguồn và lắp các constructor thuần.
    Lỗi startup luôn dispose pool; không mở kết nối nguồn, worker hoặc model.
    """
    explicit = data_root is not None
    if not explicit:
        load_dotenv()
    if catalog_config is not None:
        load_dotenv(catalog_config)
    root = (data_root if explicit else data_dir_from_env()).resolve()
    resolved_url = database_url if database_url is not None else (
        database_url_from_env() if not explicit or catalog_config is not None else None)
    if sources_config is None and not explicit and os.getenv("INSIGHTAGENT_SOURCES_CONFIG"):
        sources_config = Path(os.environ["INSIGHTAGENT_SOURCES_CONFIG"])
    # Context/MCP mở sau startup vẫn dùng đúng file cấu hình đã được resolve tại đây.
    if sources_config is not None:
        sources_config = sources_config.resolve()
    configured = configs if configs is not None else load_sources(sources_config)
    root.mkdir(parents=True, exist_ok=True)
    catalog = Catalog(resolved_url or f"sqlite:///{root / 'catalog.sqlite3'}")
    try:
        catalog.initialize()
        evidence = EvidenceStore(root)
        datasets = DatasetService(root, catalog, evidence=evidence, max_upload_bytes=max_upload_bytes)
        sources = SourceService(root, catalog, configured, timeout_ms=source_timeout_ms,
                                byte_limit=source_byte_limit, evidence=evidence)
        sources.register()
        return ServiceBundle(root, catalog, datasets, sources, evidence,
                             RunRepository(catalog.engine), sources_config)
    except BaseException:
        catalog.engine.dispose()
        raise


def model_factory_from_settings(settings: LLMSettings, *, seed: int | None = None):
    """Trả hàm tạo model Groq cho mỗi run; đây là nơi duy nhất đọc API key.

    Key được đọc ở lần tạo model đầu tiên rồi giữ trong closure: API vẫn khởi động và phục vụ
    CSV/xem dữ liệu khi chưa có key, còn lượt chat báo `LLM_CONFIG` rõ ràng thay vì lỗi chung.
    `agent/` chỉ nhận key qua constructor, không chạm file hay biến môi trường.
    """
    cached: dict[str, str] = {}

    def create() -> GroqModel:
        if "key" not in cached:
            try:
                cached["key"] = read_secret_file(settings.api_key_file)
            except ValueError:
                raise LiveError("LLM_CONFIG", "Chưa có API key Groq hợp lệ (.secrets/groq_api_key)") from None
        return GroqModel(cached["key"], settings.model, seed=seed)
    return create
