"""Repository hội thoại/run; commit kết quả và context trong cùng transaction."""
import json
from uuid import uuid4
from sqlalchemy import JSON, cast, select, type_coerce, update
from insightagent.core.clock import now_utc
from insightagent.database.catalog.schema import conversations, analysis_runs, messages, tool_calls


class RunRepository:
    """Chỉ lưu metadata, không chạy model, query nguồn hay tạo asyncio task."""
    def __init__(self, engine):
        self.engine = engine

    def interrupt_pending(self) -> None:
        with self.engine.begin() as connection:
            rows = connection.execute(select(analysis_runs).where(analysis_runs.c.status.in_(["queued", "running"]))).mappings().all()
            for row in rows:
                body = json.loads(row["body_json"])
                body.update(status="failed", error={"code": "RUN_INTERRUPTED", "message": "API khởi động lại; không tự chạy lại"}, finished_at=now_utc())
                connection.execute(update(analysis_runs).where(analysis_runs.c.id == row["id"]).values(status="failed", body_json=json.dumps(body)))

    def conversation(self, identifier: str) -> dict | None:
        with self.engine.connect() as connection:
            row = connection.execute(select(conversations).where(conversations.c.id == identifier)).mappings().first()
        return dict(row) if row else None

    def create_conversation(self, identifier: str, source_id: str) -> None:
        with self.engine.begin() as connection:
            connection.execute(conversations.insert().values(id=identifier, source_id=source_id, context_json="{}", created_at=now_utc()))

    def get(self, identifier: str) -> dict | None:
        with self.engine.connect() as connection:
            row = connection.execute(select(analysis_runs).where(analysis_runs.c.id == identifier)).mappings().first()
        return dict(row) if row else None

    def history(self, conversation_id: str, limit: int, offset: int) -> list[dict]:
        with self.engine.connect() as connection:
            # SQLite cần JSON text nguyên trạng; PostgreSQL TEXT cần CAST thật.
            json_body = (type_coerce(analysis_runs.c.body_json, JSON) if self.engine.dialect.name == "sqlite"
                         else cast(analysis_runs.c.body_json, JSON))
            created = json_body["created_at"].as_string()
            rows = connection.execute(select(analysis_runs.c.body_json).where(analysis_runs.c.conversation_id == conversation_id)
                .order_by(created.desc(), analysis_runs.c.id.desc()).limit(limit).offset(offset)).scalars().all()
        return [json.loads(row) for row in reversed(rows)]

    def trace(self, run_id: str) -> list[dict]:
        with self.engine.connect() as connection:
            rows = connection.execute(select(tool_calls.c.body_json).where(tool_calls.c.run_id == run_id)).scalars().all()
        return sorted([json.loads(row) for row in rows], key=lambda row: row["index"])

    def submit(self, body: dict) -> None:
        with self.engine.begin() as connection:
            connection.execute(analysis_runs.insert().values(id=body["run_id"], conversation_id=body["conversation_id"], status="queued", body_json=json.dumps(body, ensure_ascii=False)))
            connection.execute(messages.insert().values(id=str(uuid4()), conversation_id=body["conversation_id"], run_id=body["run_id"], role="user", content=body["question"]))

    def save(self, body: dict) -> None:
        with self.engine.begin() as connection:
            connection.execute(update(analysis_runs).where(analysis_runs.c.id == body["run_id"]).values(status=body["status"], body_json=json.dumps(body, ensure_ascii=False)))

    def complete(self, body: dict, context: dict, trace: list[dict]) -> None:
        """Một transaction giữ run/context/trace/message nhất quán; lỗi bất kỳ đều rollback."""
        with self.engine.begin() as connection:
            connection.execute(update(analysis_runs).where(analysis_runs.c.id == body["run_id"]).values(status=body["status"], body_json=json.dumps(body, ensure_ascii=False)))
            connection.execute(update(conversations).where(conversations.c.id == body["conversation_id"]).values(context_json=json.dumps(context)))
            for index, item in enumerate(trace):
                connection.execute(tool_calls.insert().values(id=str(uuid4()), run_id=body["run_id"], body_json=json.dumps({"index": index, **item})))
            if body.get("answer"):
                connection.execute(messages.insert().values(id=str(uuid4()), conversation_id=body["conversation_id"], run_id=body["run_id"], role="assistant", content=body["answer"]))
