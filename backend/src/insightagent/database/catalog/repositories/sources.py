"""Repository metadata công khai của nguồn; không lưu credentials."""
import json
from sqlalchemy import select, update
from insightagent.database.catalog.tables import live_sources


class SourceRepository:
    def __init__(self, engine):
        self.engine = engine

    def register(self, sources: list[dict]) -> None:
        """Bootstrap upsert thông tin công khai trong một transaction."""
        with self.engine.begin() as connection:
            for source in sources:
                identifier = source["source_id"]
                public = json.dumps(source, ensure_ascii=False)
                if connection.execute(select(live_sources.c.id).where(live_sources.c.id == identifier)).first():
                    connection.execute(update(live_sources).where(live_sources.c.id == identifier).values(public_json=public))
                else:
                    connection.execute(live_sources.insert().values(id=identifier, public_json=public))

    def save_context(self, source_id: str, serialized: str) -> None:
        """Chỉ ghi khi context đổi.

        Mọi lời gọi tables/context/execute đều đi qua đây; UPDATE vô điều kiện tạo vài
        transaction ghi thừa mỗi run và tranh khóa ghi SQLite giữa API và process MCP.
        Đọc trước chỉ cần khóa đọc; hai writer cùng thấy khác thì cùng ghi một giá trị.
        """
        with self.engine.connect() as connection:
            current = connection.execute(
                select(live_sources.c.context_json).where(live_sources.c.id == source_id)).scalar_one_or_none()
        if current == serialized:
            return
        with self.engine.begin() as connection:
            connection.execute(update(live_sources).where(live_sources.c.id == source_id).values(context_json=serialized))
