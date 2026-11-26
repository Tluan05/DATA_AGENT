"""Truy vấn nguồn PostgreSQL: service điều phối, connector/policy/store sở hữu hạ tầng."""
from contextlib import contextmanager
import fcntl
from pathlib import Path
import time
from uuid import UUID, uuid4
from insightagent.core.clock import now_utc
from insightagent.database.source_config import SourceConfig
from insightagent.database.catalog.repositories.sources import SourceRepository
from insightagent.database.postgres.executor import run_query
from insightagent.database.postgres.policy import validate_sql
from insightagent.domain.models import QueryResult
from insightagent.domain.errors import AppError
from insightagent.evidence.store import EvidenceStore
from insightagent.services.source_registry import SourceRegistry
from insightagent.services.source_schema import SourceSchemaService


@contextmanager
def source_lock(root: Path, source_id: str):
    """Khóa chung API/MCP trên storage local; không chờ vô hạn."""
    path = root / "locks"
    path.mkdir(exist_ok=True)
    # Khóa file áp dụng giữa API/MCP dùng cùng storage trên máy, không phải khóa phân tán.
    with (path / f"source-{UUID(source_id)}.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise AppError("SOURCE_BUSY", "Nguồn đang có truy vấn; không tự gửi lại") from None
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)



class SourceQueryService:
    """Một query giữ khóa qua kiểm schema/execution/evidence, không ghi catalog trực tiếp."""
    def __init__(self, root, registry, schema, evidence, timeout_ms=5000, byte_limit=2*1024*1024):
        if not 1 <= timeout_ms <= 5000 or not 1 <= byte_limit <= 2 * 1024 * 1024:
            raise ValueError("Giới hạn nguồn không hợp lệ")
        self.root, self.registry, self.schema, self.evidence = root, registry, schema, evidence
        self.timeout_ms, self.byte_limit = timeout_ms, byte_limit

    def execute(self, source_id: str, sql: str, schema_revision: str, tables: list[str], *,
                metric: str = "inspect", row_limit: int = 100, run_id: str | None = None) -> QueryResult:
        if not 1 <= row_limit <= 500:
            raise AppError("INVALID_ARGUMENT", "row_limit phải từ 1 đến 500")
        config = self.registry.config(source_id)
        with source_lock(self.root, source_id):
            started, timestamp = time.monotonic(), now_utc()
            context = self.schema.context(source_id, tables)
            if context.schema_revision != schema_revision:
                raise AppError("SCHEMA_CHANGED", "Schema/ngữ nghĩa đã đổi; lấy context mới")
            # Kiểm ở process cha trước; worker kiểm lại trong transaction của chính query.
            normalized = validate_sql(sql, context, metric)
            payload = {"source": config.model_dump(mode="json"), "schema_revision": schema_revision,
                       "tables": tables, "sql": normalized, "metric": metric, "row_limit": row_limit,
                       "timeout_ms": self.timeout_ms, "byte_limit": self.byte_limit}
            response = run_query(payload)
            if response.get("error"):
                raise AppError(**response["error"])
            # Chỉ có phản hồi xác nhận mới tạo evidence; không suy độ mới dữ liệu upstream.
            content = {"evidence_kind": "postgresql_live", "result_id": str(uuid4()), "source_id": source_id,
                       "run_id": run_id, "schema_revision": schema_revision, "semantic_version": context.semantic_version,
                       "started_at": timestamp, "created_at": now_utc(), "duration_ms": round((time.monotonic()-started)*1000, 3),
                       "upstream_updated_at": None, **response["data"]}
            return self.evidence.write_result(content, self.byte_limit)


class SourceService:
    """Facade mỏng cho API/MCP; constructor thuần, bootstrap gọi register tường minh."""
    def __init__(self, root: Path, catalog, configs: list[SourceConfig], *, timeout_ms=5000,
                 byte_limit=2*1024*1024, evidence: EvidenceStore | None = None):
        self.root, self.catalog = root.resolve(), catalog
        self.registry = SourceRegistry(configs)
        self.repository = SourceRepository(catalog.engine)
        self.evidence = evidence or EvidenceStore(self.root)
        self.schema = SourceSchemaService(self.registry, self.repository, self.evidence, timeout_ms)
        self.queries = SourceQueryService(self.root, self.registry, self.schema, self.evidence, timeout_ms, byte_limit)

    def register(self) -> None:
        """Chỉ bootstrap hoặc fixture factory gọi, không ghi metadata khi tạo service."""
        self.repository.register(self.registry.list_sources())

    def list_sources(self):
        return self.registry.list_sources()

    def config(self, source_id):
        return self.registry.config(source_id)

    def tables(self, source_id):
        return self.schema.tables(source_id)

    def context(self, source_id, tables=None):
        return self.schema.context(source_id, tables)

    def execute(self, source_id, sql, schema_revision, tables, **kwargs):
        return self.queries.execute(source_id, sql, schema_revision, tables, **kwargs)
