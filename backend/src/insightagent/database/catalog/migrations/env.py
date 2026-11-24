"""Alembic migration context for local SQLite and PostgreSQL."""

from alembic import context

from insightagent.database.catalog import metadata


# Lấy kết nối database do Catalog truyền vào cấu hình Alembic.
# Chạy các migration trong transaction; báo lỗi nếu chưa được cấp kết nối.
def run_migrations_online() -> None:
    connection = context.config.attributes.get("connection")
    if connection is None:
        raise RuntimeError("Run migrations through bootstrap/Catalog with a connection.")
    context.configure(connection=connection, target_metadata=metadata)
    with context.begin_transaction():
        context.run_migrations()


run_migrations_online()
