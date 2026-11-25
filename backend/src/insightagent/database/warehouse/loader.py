"""Nạp một bộ dữ liệu vào warehouse PostgreSQL theo ELT có kiểm chất lượng và lineage.

Các bước (xem `load_dataset`):
1. Kiểm từng file: tồn tại, SHA-256 đúng spec, header đúng thứ tự. File không bị sửa hay di chuyển.
2. Khóa advisory theo schema đích: hai lần nạp cùng bộ dữ liệu không chạy song song.
3. Bộ file đã được công bố (cùng manifest SHA-256) thì bỏ qua: nạp lại không tạo dữ liệu trùng.
4. Ghi `meta.load_batches` trạng thái `loading` (commit riêng để lần nạp hỏng vẫn có dấu vết).
5. Trong MỘT transaction: COPY nguyên văn vào `raw_<dataset>.*` (cột text + `_load_id`, hash lại byte
   đang COPY), dựng bảng có kiểu trong schema tạm, kiểm chất lượng; lỗi nghiêm trọng thì rollback toàn
   bộ. Đạt thì thêm PK/NOT NULL/FK/index, cấp quyền đọc và đổi tên schema tạm thành schema đích, nên
   người đọc chỉ thấy bản cũ hoặc bản mới hoàn chỉnh, không thấy dữ liệu dở.
6. Lần nạp hỏng: trạng thái `failed` kèm mã lỗi và kết quả kiểm chất lượng; bản đang công bố giữ nguyên.

Giới hạn: raw giữ mọi lần nạp đã công bố (lịch sử, không tự dọn); không tự retry; dòng không chuyển
được kiểu làm hỏng cả lần nạp thay vì bị loại âm thầm. Ô trống ở cột không phải text được hiểu là
thiếu (NULL); cột text giữ nguyên giá trị nguồn.
"""
import csv
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql

from insightagent.core.json import canonical_sha256
from insightagent.database.warehouse.spec import DatasetSpec, SourceFile, TableSpec
from insightagent.domain.errors import LiveError

# Kích thước mỗi lần đọc file khi hash/COPY; giữ bộ nhớ ổn định với file hàng chục MB.
CHUNK_BYTES = 1 << 20
LOCK_PREFIX = "insightagent-load:"

# Metadata lineage dùng chung cho mọi bộ dữ liệu. `current_loads` là view duy nhất role đọc được cấp
# quyền: worker truy vấn đọc lần nạp đang công bố trong cùng snapshot với truy vấn của người dùng.
META_DDL = (
    "CREATE SCHEMA IF NOT EXISTS meta",
    """CREATE TABLE IF NOT EXISTS meta.load_batches (
        load_id text PRIMARY KEY, dataset text NOT NULL, target_schema text NOT NULL,
        manifest_sha256 text NOT NULL CHECK (manifest_sha256 ~ '^[0-9a-f]{64}$'),
        status text NOT NULL CHECK (status IN ('loading', 'published', 'failed')),
        started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz, published_at timestamptz,
        error_code text, row_counts jsonb)""",
    """CREATE TABLE IF NOT EXISTS meta.load_files (
        load_id text NOT NULL REFERENCES meta.load_batches(load_id), filename text NOT NULL,
        sha256 text NOT NULL, bytes bigint NOT NULL, raw_rows bigint, PRIMARY KEY (load_id, filename))""",
    """CREATE TABLE IF NOT EXISTS meta.dq_results (
        load_id text NOT NULL REFERENCES meta.load_batches(load_id), check_name text NOT NULL,
        table_name text NOT NULL, column_name text NOT NULL, severity text NOT NULL, passed boolean NOT NULL,
        observed bigint NOT NULL, PRIMARY KEY (load_id, check_name, table_name, column_name))""",
    """CREATE OR REPLACE VIEW meta.current_loads AS
        SELECT DISTINCT ON (target_schema) target_schema, load_id, dataset, manifest_sha256, published_at
        FROM meta.load_batches WHERE status = 'published' ORDER BY target_schema, published_at DESC""",
)


@dataclass(frozen=True)
class QualityResult:
    """Kết quả một luật chất lượng; `observed` là số dòng vi phạm (hoặc chênh lệch số dòng)."""
    check: str
    table: str
    column: str
    severity: str
    observed: int

    @property
    def passed(self) -> bool:
        return self.observed == 0


class _QualityFailed(Exception):
    """Có luật mức error không đạt: rollback lần nạp rồi ghi kết quả ở transaction riêng."""
    def __init__(self, results: list[QualityResult]):
        super().__init__("quality")
        self.results = results


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def manifest_sha256(spec: DatasetSpec) -> str:
    """Định danh bộ file của spec: SHA-256 của {tên file: SHA-256 file} đã chuẩn hóa."""
    return canonical_sha256({item.filename: item.sha256 for item in spec.files})


def verify_files(spec: DatasetSpec, directory: Path) -> dict[str, int]:
    """Kiểm file trước khi mở transaction nạp; trả số byte từng file. Chỉ đọc, không sửa file.

    Thông báo lỗi chỉ nêu tên file và loại sai lệch, không đưa nội dung dòng dữ liệu ra ngoài.
    """
    sizes = {}
    for item in spec.files:
        path = directory / item.filename
        if not path.is_file():
            raise LiveError("LOAD_FILE_MISSING", f"Thiếu file nguồn {item.filename}")
        if file_sha256(path) != item.sha256:
            raise LiveError("LOAD_FILE_CHECKSUM", f"{item.filename} khác bản đã kiểm chứng (SHA-256); "
                                                  "cập nhật spec có review trước khi nạp")
        # utf-8-sig bỏ BOM đầu file (vd. file bản dịch ngành hàng) khi so header.
        with path.open(encoding="utf-8-sig", newline="") as stream:
            header = next(csv.reader(stream), [])
        if tuple(header) != item.columns:
            raise LiveError("LOAD_HEADER", f"Header của {item.filename} không khớp spec")
        sizes[item.filename] = path.stat().st_size
    return sizes


def connect(*, host: str, port: int, database: str, user: str, password_file: Path) -> psycopg.Connection:
    """Kết nối quản trị warehouse cho CLI nạp; mật khẩu chỉ đọc từ file, không nằm trong URL/log.

    `search_path=pg_catalog` buộc mọi câu lệnh ghi tên schema tường minh.
    """
    try:
        password = password_file.read_text(encoding="utf-8").strip()
        return psycopg.connect(host=host, port=port, dbname=database, user=user, password=password,
                               connect_timeout=5, application_name="insightagent-load", autocommit=True,
                               options="-c statement_timeout=900000 -c lock_timeout=10000 -c search_path=pg_catalog")
    except (OSError, psycopg.OperationalError):
        raise LiveError("LOAD_CONNECTION", "Không kết nối được warehouse hoặc không đọc được file mật khẩu") from None


def ensure_reader_role(connection: psycopg.Connection, reader_role: str, password_file: Path) -> bool:
    """Tạo role chỉ đọc cho Agent nếu chưa có; role đã tồn tại thì giữ nguyên (không đổi mật khẩu).

    Role không có quyền tạo/ghi, mặc định transaction chỉ đọc và có timeout; database bỏ quyền mặc
    định của PUBLIC. Mật khẩu chỉ đi vào câu lệnh dưới dạng literal, không in ra log. Trả True khi tạo mới.
    """
    if connection.execute("SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = %s", (reader_role,)).fetchone():
        return False
    try:
        password = password_file.read_text(encoding="utf-8").strip()
    except OSError:
        raise LiveError("LOAD_ROLE", "Không đọc được file mật khẩu role đọc") from None
    if len(password) < 16:
        raise LiveError("LOAD_ROLE", "Mật khẩu role đọc quá ngắn")
    role = sql.Identifier(reader_role)
    database = sql.Identifier(connection.info.dbname)
    with connection.transaction():
        connection.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(role, sql.Literal(password)))
        connection.execute(sql.SQL("ALTER ROLE {} SET default_transaction_read_only = on").format(role))
        connection.execute(sql.SQL("ALTER ROLE {} SET statement_timeout = '5s'").format(role))
        connection.execute(sql.SQL("ALTER ROLE {} SET lock_timeout = '1s'").format(role))
        connection.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        connection.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(database))
        connection.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(database, role))
    return True


def load_dataset(connection: psycopg.Connection, spec: DatasetSpec, directory: Path, *, reader_role: str) -> dict:
    """Nạp và công bố một bộ dữ liệu; trả báo cáo (không chứa dòng dữ liệu).

    `connection` phải ở chế độ autocommit (transaction do hàm tự mở). `reader_role` là role chỉ đọc đã
    tạo sẵn khi khởi tạo warehouse; loader chỉ cấp quyền SELECT trên schema đích và view lineage.
    """
    sizes = verify_files(spec, directory)
    manifest = manifest_sha256(spec)
    lock_key = LOCK_PREFIX + spec.target_schema
    if not connection.execute("SELECT pg_try_advisory_lock(hashtext(%s))", (lock_key,)).fetchone()[0]:
        raise LiveError("LOAD_BUSY", "Một lần nạp khác đang chạy cho bộ dữ liệu này")
    try:
        with connection.transaction():
            for statement in META_DDL:
                connection.execute(statement)
        if not connection.execute("SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = %s", (reader_role,)).fetchone():
            raise LiveError("LOAD_ROLE", "Role đọc chưa tồn tại; tạo role khi khởi tạo warehouse")
        current = connection.execute(
            "SELECT load_id FROM meta.current_loads WHERE target_schema = %s AND manifest_sha256 = %s",
            (spec.target_schema, manifest)).fetchone()
        if current:
            return {"status": "skipped", "dataset": spec.name, "target_schema": spec.target_schema,
                    "load_id": current[0], "manifest_sha256": manifest}
        load_id = uuid4().hex
        with connection.transaction():
            connection.execute("INSERT INTO meta.load_batches (load_id, dataset, target_schema, manifest_sha256, status) "
                               "VALUES (%s, %s, %s, %s, 'loading')", (load_id, spec.name, spec.target_schema, manifest))
            for item in spec.files:
                connection.execute("INSERT INTO meta.load_files (load_id, filename, sha256, bytes) VALUES (%s, %s, %s, %s)",
                                   (load_id, item.filename, item.sha256, sizes[item.filename]))
        try:
            with connection.transaction():
                raw_rows = {item.raw_table: _copy_raw(connection, spec, item, directory, load_id) for item in spec.files}
                table_rows, results = _build(connection, spec, load_id)
                if any(result.severity == "error" and not result.passed for result in results):
                    raise _QualityFailed(results)
                _constrain(connection, spec)
                _publish(connection, spec, reader_role)
                for item in spec.files:
                    connection.execute("UPDATE meta.load_files SET raw_rows = %s WHERE load_id = %s AND filename = %s",
                                       (raw_rows[item.raw_table], load_id, item.filename))
                connection.execute("UPDATE meta.load_batches SET status = 'published', published_at = now(), "
                                   "finished_at = now(), row_counts = %s WHERE load_id = %s",
                                   (json.dumps(table_rows), load_id))
                _record(connection, load_id, results)
        except _QualityFailed as failed:
            _mark_failed(connection, load_id, "LOAD_QUALITY", failed.results)
            names = sorted({f"{r.table}.{r.check}" for r in failed.results if r.severity == "error" and not r.passed})
            raise LiveError("LOAD_QUALITY", "Không công bố: luật chất lượng không đạt (" + ", ".join(names[:5]) + ")") from None
        except LiveError as exc:
            _mark_failed(connection, load_id, exc.code, [])
            raise
        except psycopg.Error as exc:
            code = _error_code(exc)
            _mark_failed(connection, load_id, code, [])
            raise LiveError(code, "Nạp dữ liệu thất bại; bản đang công bố giữ nguyên, không tự retry") from None
        return {"status": "published", "dataset": spec.name, "target_schema": spec.target_schema, "load_id": load_id,
                "manifest_sha256": manifest, "raw_rows": raw_rows, "table_rows": table_rows,
                "quality": [{**asdict(result), "passed": result.passed} for result in results]}
    finally:
        connection.execute("SELECT pg_advisory_unlock(hashtext(%s))", (lock_key,))


def _copy_raw(connection, spec: DatasetSpec, item: SourceFile, directory: Path, load_id: str) -> int:
    """COPY nguyên văn một file vào raw (mọi cột text) qua bảng tạm, gắn `_load_id`; trả số dòng.

    Hash lại đúng byte đang gửi: file bị thay giữa lúc kiểm và lúc nạp thì hủy lần nạp.
    """
    raw = sql.Identifier(spec.raw_schema, item.raw_table)
    columns = [sql.Identifier(name) for name in item.columns]
    text_columns = sql.SQL(", ").join(sql.SQL("{} text").format(column) for column in columns)
    connection.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(spec.raw_schema)))
    connection.execute(sql.SQL("CREATE TABLE IF NOT EXISTS {} (_load_id text NOT NULL, {})").format(raw, text_columns))
    existing = [row[0] for row in connection.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = %s AND table_name = %s "
        "ORDER BY ordinal_position", (spec.raw_schema, item.raw_table)).fetchall()]
    if existing != ["_load_id", *item.columns]:
        raise LiveError("LOAD_RAW_SCHEMA", f"Bảng raw {item.raw_table} khác cột của spec; cần migration raw có review")
    stage = sql.Identifier("insightagent_stage_" + item.raw_table)
    connection.execute(sql.SQL("CREATE TEMP TABLE {} ({}) ON COMMIT DROP").format(stage, text_columns))
    digest = hashlib.sha256()
    with connection.cursor() as cursor:
        statement = sql.SQL("COPY pg_temp.{} ({}) FROM STDIN (FORMAT csv, HEADER true, ENCODING 'UTF8')").format(
            stage, sql.SQL(", ").join(columns))
        with cursor.copy(statement) as copy, (directory / item.filename).open("rb") as stream:
            while chunk := stream.read(CHUNK_BYTES):
                digest.update(chunk)
                copy.write(chunk)
    if digest.hexdigest() != item.sha256:
        raise LiveError("LOAD_FILE_CHECKSUM", f"{item.filename} thay đổi trong lúc nạp; hủy lần nạp")
    return connection.execute(sql.SQL("INSERT INTO {} SELECT %s, * FROM pg_temp.{}").format(raw, stage),
                              (load_id,)).rowcount


def _build(connection, spec: DatasetSpec, load_id: str) -> tuple[dict[str, int], list[QualityResult]]:
    """Dựng bảng có kiểu (chưa ràng buộc) trong schema tạm rồi đo chất lượng trên đó."""
    build = sql.Identifier(spec.build_schema)
    connection.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(build))
    connection.execute(sql.SQL("CREATE SCHEMA {}").format(build))
    rows, results = {}, []
    for table in spec.tables:
        target = sql.Identifier(spec.build_schema, table.name)
        connection.execute(sql.SQL("CREATE TABLE {} ({})").format(target, sql.SQL(", ").join(
            sql.SQL("{} " + column.type).format(sql.Identifier(column.name)) for column in table.columns)))
        expressions = sql.SQL(", ").join(
            sql.Identifier(column.name) if column.type == "text"
            else sql.SQL("NULLIF({}, '')::" + column.type).format(sql.Identifier(column.name))
            for column in table.columns)
        try:
            # Savepoint để lỗi chuyển kiểu được báo đúng bảng; lỗi vẫn làm hỏng cả lần nạp.
            with connection.transaction():
                inserted = connection.execute(sql.SQL("INSERT INTO {} ({}) SELECT {} FROM {} WHERE _load_id = %s").format(
                    target, sql.SQL(", ").join(sql.Identifier(c.name) for c in table.columns), expressions,
                    sql.Identifier(spec.raw_schema, table.source)), (load_id,)).rowcount
        except psycopg.errors.DataError:
            raise LiveError("LOAD_CAST", f"Không chuyển được kiểu dữ liệu của bảng {table.name}; không loại dòng âm thầm") from None
        raw_count = _scalar(connection, sql.SQL("SELECT count(*) FROM {} WHERE _load_id = %s").format(
            sql.Identifier(spec.raw_schema, table.source)), (load_id,))
        rows[table.name] = inserted
        results.append(QualityResult("row_count_matches_raw", table.name, "", "error", abs(raw_count - inserted)))
        results.extend(_table_checks(connection, spec, table))
    return rows, results


def _table_checks(connection, spec: DatasetSpec, table: TableSpec) -> list[QualityResult]:
    """Đếm vi phạm NOT NULL, khóa chính, khóa ngoại và miền giá trị của một bảng đã dựng."""
    target = sql.Identifier(spec.build_schema, table.name)
    results = []
    for column in table.columns:
        if not column.nullable:
            count = _scalar(connection, sql.SQL("SELECT count(*) FROM {} WHERE {} IS NULL").format(
                target, sql.Identifier(column.name)))
            results.append(QualityResult("not_null", table.name, column.name, "error", count))
    key = sql.SQL(", ").join(sql.Identifier(name) for name in table.primary_key)
    duplicates = _scalar(connection, sql.SQL(
        "SELECT count(*) FROM (SELECT 1 FROM {} GROUP BY {} HAVING count(*) > 1) AS duplicated").format(target, key))
    results.append(QualityResult("primary_key_unique", table.name, ",".join(table.primary_key), "error", duplicates))
    for relation in table.foreign_keys:
        orphans = _scalar(connection, sql.SQL(
            "SELECT count(*) FROM {child} AS c WHERE c.{column} IS NOT NULL AND NOT EXISTS "
            "(SELECT 1 FROM {parent} AS p WHERE p.{target} = c.{column})").format(
            child=target, column=sql.Identifier(relation.column),
            parent=sql.Identifier(spec.build_schema, relation.target_table), target=sql.Identifier(relation.target_column)))
        results.append(QualityResult("foreign_key_" + relation.target_table, table.name, relation.column,
                                     "error" if relation.enforced else "warning", orphans))
    for domain in table.domains:
        column = sql.Identifier(domain.column)
        conditions = []
        parameters: list = []
        if domain.allowed is not None:
            conditions.append(sql.SQL("NOT ({}::text = ANY(%s))").format(column))
            parameters.append(list(domain.allowed))
        if domain.minimum is not None:
            conditions.append(sql.SQL("{} < %s").format(column))
            parameters.append(domain.minimum)
        if domain.maximum is not None:
            conditions.append(sql.SQL("{} > %s").format(column))
            parameters.append(domain.maximum)
        count = _scalar(connection, sql.SQL("SELECT count(*) FROM {} WHERE {} IS NOT NULL AND ({})").format(
            target, column, sql.SQL(" OR ").join(conditions)), parameters)
        results.append(QualityResult("domain", table.name, domain.column, domain.severity, count))
    return results


def _constrain(connection, spec: DatasetSpec) -> None:
    """Sau khi đạt kiểm chất lượng: thêm NOT NULL, PK, FK bắt buộc, index cột FK và cập nhật thống kê."""
    for table in spec.tables:
        target = sql.Identifier(spec.build_schema, table.name)
        for column in table.columns:
            if not column.nullable:
                connection.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN {} SET NOT NULL").format(
                    target, sql.Identifier(column.name)))
        connection.execute(sql.SQL("ALTER TABLE {} ADD PRIMARY KEY ({})").format(
            target, sql.SQL(", ").join(sql.Identifier(name) for name in table.primary_key)))
    for table in spec.tables:
        target = sql.Identifier(spec.build_schema, table.name)
        for relation in table.foreign_keys:
            if not relation.enforced:
                continue
            connection.execute(sql.SQL("ALTER TABLE {} ADD FOREIGN KEY ({}) REFERENCES {} ({})").format(
                target, sql.Identifier(relation.column), sql.Identifier(spec.build_schema, relation.target_table),
                sql.Identifier(relation.target_column)))
            # Cột FK đã là cột đầu của khóa chính thì đã có index.
            if table.primary_key[0] != relation.column:
                connection.execute(sql.SQL("CREATE INDEX ON {} ({})").format(target, sql.Identifier(relation.column)))
        connection.execute(sql.SQL("ANALYZE {}").format(target))


def _publish(connection, spec: DatasetSpec, reader_role: str) -> None:
    """Cấp quyền đọc cho schema tạm rồi hoán đổi tên trong cùng transaction nạp.

    Role đọc chỉ có USAGE/SELECT trên schema đích và view lineage; không đọc được raw hay meta khác.
    """
    build, target, retired = (sql.Identifier(name) for name in (spec.build_schema, spec.target_schema, spec.retired_schema))
    role = sql.Identifier(reader_role)
    connection.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(build, role))
    connection.execute(sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO {}").format(build, role))
    connection.execute(sql.SQL("GRANT USAGE ON SCHEMA meta TO {}").format(role))
    connection.execute(sql.SQL("GRANT SELECT ON meta.current_loads TO {}").format(role))
    connection.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(retired))
    if connection.execute("SELECT 1 FROM pg_catalog.pg_namespace WHERE nspname = %s", (spec.target_schema,)).fetchone():
        connection.execute(sql.SQL("ALTER SCHEMA {} RENAME TO {}").format(target, retired))
    connection.execute(sql.SQL("ALTER SCHEMA {} RENAME TO {}").format(build, target))
    connection.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(retired))


def _record(connection, load_id: str, results: list[QualityResult]) -> None:
    for result in results:
        connection.execute("INSERT INTO meta.dq_results VALUES (%s, %s, %s, %s, %s, %s, %s)",
                           (load_id, result.check, result.table, result.column, result.severity, result.passed,
                            result.observed))


def _mark_failed(connection, load_id: str, code: str, results: list[QualityResult]) -> None:
    """Ghi trạng thái hỏng ở transaction riêng (sau rollback). Kết nối đã hỏng thì giữ `loading`."""
    try:
        with connection.transaction():
            connection.execute("UPDATE meta.load_batches SET status = 'failed', error_code = %s, finished_at = now() "
                               "WHERE load_id = %s", (code, load_id))
            _record(connection, load_id, results)
    except psycopg.Error:
        pass


def _error_code(exc: psycopg.Error) -> str:
    """Mã công khai cho lỗi driver; không đưa thông điệp PostgreSQL (có thể chứa dữ liệu) ra ngoài."""
    if isinstance(exc, psycopg.errors.QueryCanceled):
        return "LOAD_TIMEOUT"
    if isinstance(exc, psycopg.errors.LockNotAvailable):
        return "LOAD_BUSY"
    if isinstance(exc, psycopg.errors.InsufficientPrivilege):
        return "LOAD_PERMISSION"
    if isinstance(exc, psycopg.OperationalError):
        return "LOAD_CONNECTION"
    return "LOAD_FAILED"


def _scalar(connection, statement, parameters=None) -> int:
    return int(connection.execute(statement, parameters).fetchone()[0])
