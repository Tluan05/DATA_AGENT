"""Khám phá context nguồn có revision và kiểm phạm vi bảng."""
from insightagent.database.postgres.connection import inspect_schema, read_connection
from insightagent.domain.models import SourceContext, SourceTableList
from insightagent.domain.errors import AppError
from insightagent.domain.limits import MAX_QUERY_TABLES


class SourceSchemaService:
    """Phối hợp registry/connector/store; constructor không mở kết nối."""
    def __init__(self, registry, repository, evidence, timeout_ms: int = 5000):
        self.registry, self.repository, self.evidence = registry, repository, evidence
        self.timeout_ms = timeout_ms

    def tables(self, source_id: str) -> SourceTableList:
        config = self.registry.config(source_id)
        # Đọc schema thật để phát hiện thiếu quyền thay vì chỉ công bố config tĩnh.
        context = self.context(source_id)
        return SourceTableList(source_id=source_id, tables=[table.name for table in context.tables],
                               semantic_version=config.semantic_version, semantics=context.semantics)

    # Kiểm tập bảng trước khi đọc metadata; revision của toàn nguồn được giữ khi lọc context.
    def context(self, source_id: str, tables: list[str] | None = None) -> SourceContext:
        config = self.registry.config(source_id)
        allowed = {f"{config.schema_name}.{name}" for name in config.tables}
        if tables is not None and (not tables or len(tables) > MAX_QUERY_TABLES or len(set(tables)) != len(tables) or not set(tables) <= allowed):
            raise AppError("TABLE_NOT_ALLOWED", "Tập bảng ngoài phạm vi")
        with read_connection(config, self.timeout_ms) as connection:
            context = inspect_schema(connection, config)
        serialized = context.model_dump_json()
        if len(serialized.encode()) > 32768:
            raise AppError("CONTEXT_TOO_LARGE", "Schema vượt ngân sách context; không cắt âm thầm")
        self.evidence.publish_context(context.schema_revision, serialized)
        self.repository.save_context(source_id, serialized)
        # Chỉ trả quan hệ nằm trọn trong tập đã chọn, không lộ schema các bảng còn lại.
        if tables:
            context.restrict_to(tables)
        return context

