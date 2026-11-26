"""Kết nối PostgreSQL chỉ đọc, metadata giới hạn và fetch có ngân sách byte."""
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
import psycopg
from insightagent.database.source_config import SourceConfig
from insightagent.domain.models import ColumnInfo, AppError, RelationInfo, SourceContext, TableInfo


# Chuẩn hóa thứ tự khóa và cách mã hóa để các bên tính cùng một checksum artifact.
from insightagent.core.canonical_json import canonical_json, canonical_sha256

# Số dòng mỗi lần FETCH của server cursor: giảm round trip nhưng giữ bộ nhớ chờ kiểm byte nhỏ.
FETCH_BATCH_ROWS = 50


@contextmanager
def read_connection(config: SourceConfig, timeout_ms: int = 5000):
    """Không có URL chứa mật khẩu trong lỗi/log; settings thuộc server."""
    connection = None
    try:
        password = Path(config.password_file).read_text(encoding="utf-8").strip()
        connection = psycopg.connect(host=config.host, port=config.port, dbname=config.database,
            user=config.user, password=password, connect_timeout=3, application_name="insightagent-readonly",
            options=f"-c statement_timeout={timeout_ms} -c lock_timeout=1000 -c default_transaction_read_only=on -c search_path=pg_catalog",
            keepalives_idle=5, keepalives_interval=2, keepalives_count=2, tcp_user_timeout=10000)
        # Metadata và query trong cùng kết nối thấy một snapshot; không cho ghi vào nguồn.
        with connection.transaction():
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            connection.execute("SET LOCAL TIME ZONE 'UTC'")
            yield connection
    # Chuyển lỗi driver thành mã công khai, không đưa nguyên thông tin kết nối ra ngoài.
    except AppError:
        raise
    except psycopg.errors.QueryCanceled:
        raise AppError("QUERY_TIMEOUT", "PostgreSQL đã hủy statement quá hạn") from None
    except psycopg.errors.InsufficientPrivilege:
        raise AppError("SOURCE_PERMISSION", "Quyền truy cập nguồn không đủ") from None
    except (psycopg.errors.UndefinedColumn, psycopg.errors.AmbiguousColumn):
        raise AppError("SQL_COLUMN", "Cột thiếu hoặc mơ hồ; lấy lại schema") from None
    except psycopg.errors.SyntaxError:
        raise AppError("SQL_SYNTAX", "SQL sai cú pháp PostgreSQL") from None
    except (psycopg.errors.InvalidDatetimeFormat, psycopg.errors.InvalidTextRepresentation):
        raise AppError("SQL_SYNTAX", "Literal sai định dạng kiểu dữ liệu; ngày cần YYYY-MM-DD") from None
    except psycopg.errors.LockNotAvailable:
        raise AppError("SOURCE_BUSY", "Nguồn đang bị khóa") from None
    except (OSError, psycopg.OperationalError):
        raise AppError("SOURCE_UNAVAILABLE", "Không kết nối được nguồn hoặc secret file") from None
    except psycopg.Error:
        raise AppError("SOURCE_QUERY_FAILED", "PostgreSQL từ chối truy vấn; không tự retry") from None
    finally:
        if connection is not None:
            connection.close()


# Chỉ khám phá bảng trong cấu hình server; tên cột giống nhau không tạo quyền JOIN.
def inspect_schema(connection, config: SourceConfig) -> SourceContext:
    tables = []
    relationships = []
    # Gom metadata theo nguồn thành ba round trip, không mở rộng phạm vi bảng được phép.
    column_rows = connection.execute("""SELECT table_name, column_name, data_type, is_nullable,
        numeric_precision, numeric_scale, character_maximum_length FROM information_schema.columns
        WHERE table_schema=%s AND table_name=ANY(%s) ORDER BY table_name, ordinal_position""",
        (config.schema_name, config.tables)).fetchall()
    pk_rows = connection.execute("""SELECT t.relname, a.attname FROM pg_catalog.pg_index i
        JOIN pg_catalog.pg_class t ON t.oid=i.indrelid JOIN pg_catalog.pg_namespace n ON n.oid=t.relnamespace
        JOIN pg_catalog.pg_attribute a ON a.attrelid=t.oid AND a.attnum=ANY(i.indkey)
        WHERE i.indisprimary AND n.nspname=%s AND t.relname=ANY(%s) ORDER BY t.relname, a.attnum""",
        (config.schema_name, config.tables)).fetchall()
    for name in config.tables:
        columns = [row[1:] for row in column_rows if row[0] == name]
        if not columns:
            raise AppError("SOURCE_PERMISSION", "Bảng thiếu hoặc không được cấp quyền")
        infos = [ColumnInfo(name=c[0], data_type=c[1] + (
            f"({c[3]},{c[4]})" if c[1] in {"numeric", "decimal"} and c[3] else
            f"({c[5]})" if c[5] else ""), nullable=c[2] == "YES") for c in columns]
        tables.append(TableInfo(name=f"{config.schema_name}.{name}", columns=infos,
                                primary_key=[column for table, column in pk_rows if table == name]))
    # Chỉ nhận FK đã validate; FK nhiều cột chưa được mô hình quan hệ hiện tại hỗ trợ.
    rows = connection.execute("""SELECT s.relname, a.attname, d.relname, b.attname, cardinality(c.conkey)
        FROM pg_catalog.pg_constraint c JOIN pg_catalog.pg_class s ON s.oid=c.conrelid
        JOIN pg_catalog.pg_namespace ns ON ns.oid=s.relnamespace
        JOIN pg_catalog.pg_class d ON d.oid=c.confrelid JOIN pg_catalog.pg_namespace nd ON nd.oid=d.relnamespace
        JOIN pg_catalog.pg_attribute a ON a.attrelid=s.oid AND a.attnum=c.conkey[1]
        JOIN pg_catalog.pg_attribute b ON b.attrelid=d.oid AND b.attnum=c.confkey[1]
        WHERE c.contype='f' AND c.convalidated AND ns.nspname=%s AND nd.nspname=%s
        AND s.relname=ANY(%s) AND d.relname=ANY(%s)
        ORDER BY s.relname,a.attname""", (config.schema_name, config.schema_name, config.tables, config.tables)).fetchall()
    for source, column, target, target_column, count in rows:
        if source in config.tables and target in config.tables and count == 1:
            relationships.append(RelationInfo(table=f"{config.schema_name}.{source}", column=column,
                                              target_table=f"{config.schema_name}.{target}", target_column=target_column))
    # Fingerprint bao gồm contract ngữ nghĩa nhưng không đọc hay băm các dòng dữ liệu.
    payload = {"source_id": str(config.source_id), "tables": [t.model_dump() for t in tables], "relationships": [r.model_dump() for r in relationships],
               "semantic_version": config.semantic_version, "semantics": config.semantics}
    digest = canonical_sha256(payload)
    return SourceContext(source_id=str(config.source_id), schema_revision=digest, semantic_version=config.semantic_version,
                         tables=tables, relationships=relationships, semantics=config.semantics)


# Decimal/ngày giờ thành chuỗi để JSON không làm tròn tiền hoặc mất định dạng thời gian.
def json_cell(value):
    if isinstance(value, (Decimal, date, datetime)):
        return str(value)
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        import math
        return value if math.isfinite(value) else str(value)
    raise AppError("RESULT_TYPE", "Kiểu dữ liệu kết quả chưa được hỗ trợ")


def read_lineage(connection, config: SourceConfig) -> dict | None:
    """Lần nạp đang công bố của schema nguồn, đọc trong cùng transaction/snapshot với truy vấn.

    Chỉ áp dụng nguồn `warehouse_lineage`; thiếu view hoặc chưa có lần nạp công bố thì từ chối với
    `SOURCE_LINEAGE` thay vì ghi evidence không truy được về file nguồn.
    """
    if not config.warehouse_lineage:
        return None
    try:
        with connection.transaction():
            row = connection.execute("SELECT load_id, manifest_sha256, published_at FROM meta.current_loads "
                                     "WHERE target_schema = %s", (config.schema_name,)).fetchone()
    except (psycopg.errors.UndefinedTable, psycopg.errors.InvalidSchemaName, psycopg.errors.InsufficientPrivilege):
        row = None
    if row is None:
        raise AppError("SOURCE_LINEAGE", "Không đọc được lần nạp đang công bố của warehouse")
    return {"load_id": row[0], "manifest_sha256": row[1], "published_at": row[2].isoformat()}


def fetch_bounded(connection, sql: str, row_limit: int, byte_limit: int) -> dict:
    # Cursor server tránh fetchall vô hạn; LIMIT ngoài chỉ giới hạn output, không thay semantics aggregate.
    with connection.cursor(name="insightagent_result") as cursor:
        cursor.execute(f"SELECT * FROM ({sql}) AS bounded_result LIMIT {row_limit + 1}")
        # Lấy theo lô nhỏ thay vì mỗi dòng một round trip FETCH; số dòng vẫn bị LIMIT
        # chặn trên và byte budget vẫn được cộng/kiểm theo từng dòng.
        batch = cursor.fetchmany(FETCH_BATCH_ROWS)
        description = cursor.description
        columns = [c.name for c in description]
        if len(columns) != len(set(columns)):
            raise AppError("RESULT_COLUMNS", "Cột kết quả trùng tên; cần alias tường minh")
        rows = []
        truncated = False
        size = len(canonical_json(columns))
        # Đọc thêm một dòng để nhận biết bị cắt; vượt byte budget là lỗi, không cắt nội dung ô.
        while batch and not truncated:
            for record in batch:
                if len(rows) == row_limit:
                    # Dòng row_limit+1 chỉ báo bị cắt và không được trả về, nên không tính vào ngân sách byte.
                    truncated = True
                    break
                row = dict(zip(columns, (json_cell(v) for v in record)))
                size += len(canonical_json(row))
                if size > byte_limit:
                    raise AppError("RESULT_TOO_LARGE", "Kết quả vượt ngân sách byte; cần truy vấn gọn hơn")
                rows.append(row)
            if not truncated:
                batch = cursor.fetchmany(FETCH_BATCH_ROWS)
        return {"columns": columns, "column_types": [str(c.type_code) for c in description],
                "rows": rows, "truncated": truncated, "row_limit": row_limit}
