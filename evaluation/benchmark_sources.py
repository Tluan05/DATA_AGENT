"""Xác minh nguồn benchmark explicit khớp fixture; không ghi hoặc thay dữ liệu nguồn."""
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from psycopg import sql

from insightagent.database.postgres.demo import demo_rows, manifest, semantic_contract
from insightagent.database.postgres.connection import inspect_schema, read_connection
from insightagent.core.clock import now_utc
from insightagent.core.canonical_json import canonical_sha256
from insightagent.database.source_config import SourceConfig
from insightagent.services.source_registry import load_sources

TABLE_COLUMNS = {
    "customers": [("id", "text", False), ("name", "text", True), ("region", "text", False)],
    "products": [("id", "text", False), ("name", "text", False), ("category", "text", False)],
    "orders": [("id", "text", False), ("customer_id", "text", False), ("status", "text", False), ("eligible", "boolean", False)],
    "order_lines": [("id", "text", False), ("order_id", "text", False), ("product_id", "text", False),
                    ("recorded_at", "timestamp with time zone", False), ("quantity", "integer", False),
                    ("net_amount", "numeric(18,2)", False), ("currency", "text", False)],
}
RELATIONSHIPS = {("orders", "customer_id", "customers", "id"),
                 ("order_lines", "order_id", "orders", "id"), ("order_lines", "product_id", "products", "id")}


def fixture_snapshot(rows: dict) -> dict:
    """Chuẩn hóa đúng kiểu fixture; text/mã không bao giờ bị ép sang số."""
    snapshot = {}
    for table, columns in TABLE_COLUMNS.items():
        table_rows = []
        for row in rows[table]:
            if len(row) != len(columns):
                raise ValueError("FIXTURE_COLUMNS: số cột nguồn không khớp fixture")
            cells = []
            for value, (_, kind, nullable) in zip(row, columns):
                if value is None:
                    if not nullable:
                        raise ValueError("FIXTURE_NULL: nguồn có NULL ngoài hợp đồng")
                    cells.append(None)
                elif kind == "text":
                    if not isinstance(value, str):
                        raise ValueError("FIXTURE_TYPE: mã/text bị đổi kiểu")
                    cells.append(["text", value])
                elif kind == "boolean":
                    if not isinstance(value, bool):
                        raise ValueError("FIXTURE_TYPE: boolean bị đổi kiểu")
                    cells.append(["boolean", value])
                elif kind == "integer":
                    if isinstance(value, bool) or not isinstance(value, int):
                        raise ValueError("FIXTURE_TYPE: integer bị đổi kiểu")
                    cells.append(["integer", value])
                elif kind.startswith("numeric"):
                    number = Decimal(str(value))
                    if not number.is_finite():
                        raise ValueError("FIXTURE_TYPE: numeric không hữu hạn")
                    cells.append(["decimal", str(number.normalize())])
                else:
                    timestamp = value if isinstance(value, datetime) else datetime.fromisoformat(value)
                    if timestamp.tzinfo is None:
                        raise ValueError("FIXTURE_TIMEZONE: thời gian thiếu timezone")
                    cells.append(["timestamp_utc", timestamp.astimezone(timezone.utc).isoformat()])
            table_rows.append(cells)
        snapshot[table] = sorted(table_rows, key=lambda row: row[0][1])
    return snapshot


def verify_source(config: SourceConfig, variant: int) -> dict:
    """Đọc tối đa số dòng fixture + 1/bảng trong một transaction read-only."""
    if set(config.tables) != set(TABLE_COLUMNS) or config.schema_name != "retail":
        raise ValueError("FIXTURE_SCOPE: benchmark chỉ nhận đúng bốn bảng retail demo")
    if config.semantic_version != "retail-demo-v1" or config.semantics != semantic_contract():
        raise ValueError("FIXTURE_SEMANTICS: contract nguồn không khớp fixture benchmark")
    expected = fixture_snapshot(demo_rows(variant))
    with read_connection(config) as connection:
        context = inspect_schema(connection, config)
        tables = {table.name.split(".")[-1]: table for table in context.tables}
        if set(tables) != set(TABLE_COLUMNS):
            raise ValueError("FIXTURE_SCHEMA: thiếu bảng fixture")
        for name, columns in TABLE_COLUMNS.items():
            actual = [(column.name, column.data_type, column.nullable) for column in tables[name].columns]
            if actual != columns or tables[name].primary_key != ["id"]:
                raise ValueError("FIXTURE_SCHEMA: cột/kiểu/PK nguồn không khớp fixture")
        relations = {(item.table.split(".")[-1], item.column, item.target_table.split(".")[-1], item.target_column)
                     for item in context.relationships}
        if relations != RELATIONSHIPS:
            raise ValueError("FIXTURE_SCHEMA: quan hệ FK nguồn không khớp fixture")
        actual_rows = {}
        for table, columns in TABLE_COLUMNS.items():
            statement = sql.SQL("SELECT {} FROM {}.{} ORDER BY id LIMIT {}").format(
                sql.SQL(", ").join(sql.Identifier(column[0]) for column in columns),
                sql.Identifier(config.schema_name), sql.Identifier(table), sql.Literal(len(expected[table]) + 1))
            actual_rows[table] = connection.execute(statement).fetchall()
        actual = fixture_snapshot(actual_rows)
        if actual != expected:
            raise ValueError("FIXTURE_DATA_MISMATCH: nguồn đã cập nhật hoặc không đúng variant; tạo demo benchmark riêng")
    # Hash chỉ nhận diện snapshot bốn bảng fixture được kiểm; không khẳng định checksum toàn DB.
    return {"source_id": str(config.source_id), "variant": variant, "schema_revision": context.schema_revision,
            "fixture_manifest": manifest(variant), "verified_fixture_sha256": canonical_sha256(actual),
            "verified_at": now_utc(),
            "row_counts": {table: len(rows) for table, rows in actual.items()}}


def verify_sources(paths: dict[int, Path]) -> tuple[dict[int, SourceConfig], list[dict]]:
    """Không dùng vị trí file/source_id làm bằng chứng variant; kiểm dữ liệu thật trước model."""
    configs = {}
    instances, source_ids = set(), set()
    for variant, path in paths.items():
        registered = load_sources(path)
        if len(registered) != 1:
            raise ValueError("FIXTURE_REGISTRY: mỗi config benchmark phải đăng ký đúng một nguồn")
        config = registered[0]
        host = "loopback" if config.host in {"localhost", "127.0.0.1", "::1"} else config.host
        instance = (host, config.port, config.database, config.schema_name)
        if instance in instances or config.source_id in source_ids:
            raise ValueError("FIXTURE_DUPLICATE_SOURCE: ba variant phải có nguồn/instance riêng")
        instances.add(instance)
        source_ids.add(config.source_id)
        configs[variant] = config
    return configs, [verify_source(config, variant) for variant, config in configs.items()]
