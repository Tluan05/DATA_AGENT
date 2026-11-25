"""Loader warehouse trên PostgreSQL thử nghiệm: database và role tạm trong container demo cô lập.

Không dùng warehouse/volume thật hay `data/`: file CSV nhỏ được ghi vào thư mục tạm, spec tính hash
từ chính các file đó. Database và role tạm bị xóa sau mỗi test.
"""
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

import psycopg
from psycopg import sql

from insightagent.database.config import SourceConfig
from insightagent.database.warehouse.loader import connect, ensure_reader_role, load_dataset
from insightagent.database.warehouse.spec import Column, DatasetSpec, DomainCheck, ForeignKey, SourceFile, TableSpec
from insightagent.domain.errors import LiveError
from insightagent.evidence.store import read_evidence
from insightagent.services.source_registry import load_sources
from tests.helpers.services import dataset_service, source_service

CUSTOMER_COLUMNS = ("customer_id", "zip_code")
ORDER_COLUMNS = ("order_id", "customer_id", "status", "purchased_at", "amount")


def write_dataset(folder: Path, customers: list[tuple], orders: list[tuple]) -> DatasetSpec:
    """Ghi hai file CSV và trả spec ghim đúng SHA-256 của chúng (giống cách spec Olist ghim file thật)."""
    folder.mkdir(parents=True)
    files = []
    for name, columns, rows in (("customers.csv", CUSTOMER_COLUMNS, customers), ("orders.csv", ORDER_COLUMNS, orders)):
        lines = [",".join(columns)] + [",".join(row) for row in rows]
        (folder / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
        files.append(SourceFile(name, hashlib.sha256((folder / name).read_bytes()).hexdigest(), name[:-4], columns))
    tables = (
        TableSpec("customers", "customers", (Column("customer_id", nullable=False), Column("zip_code", nullable=False)),
                  ("customer_id",)),
        TableSpec("orders", "orders",
                  (Column("order_id", nullable=False), Column("customer_id", nullable=False), Column("status", nullable=False),
                   Column("purchased_at", "timestamp", nullable=False), Column("amount", "numeric(12,2)", nullable=False)),
                  ("order_id",), (ForeignKey("customer_id", "customers", "customer_id"),),
                  (DomainCheck("status", allowed=("delivered", "canceled")), DomainCheck("amount", minimum=0))),
    )
    return DatasetSpec("tiny", "raw_tiny", "tiny", tuple(files), tables)


class WarehouseLoaderIntegrationTests(unittest.TestCase):
    def setUp(self):
        path = os.getenv("INSIGHTAGENT_TEST_SOURCES")
        if not path:
            self.fail("Cần INSIGHTAGENT_TEST_SOURCES từ backend/scripts/demo_database.py; không dùng .env")
        config_path = Path(path)
        config = load_sources(config_path)[0]
        if config.database != "retail_demo" or not (config_path.parent / "demo-state.json").is_file():
            self.fail("Chỉ cho phép PostgreSQL demo cô lập")
        self.host, self.port = config.host, config.port
        self.admin_secret = config_path.parent / "admin.secret"
        suffix = uuid4().hex[:10]
        self.database, self.role = "insightagent_wh_test_" + suffix, "insightagent_wh_reader_" + suffix
        with self.admin("postgres") as connection:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(self.database)))
        self.addCleanup(self.drop)
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.reader_secret = self.folder / "reader.secret"
        self.reader_secret.write_text(uuid4().hex + uuid4().hex, encoding="utf-8")
        self.reader_secret.chmod(0o600)

    def admin(self, database: str) -> psycopg.Connection:
        return psycopg.connect(host=self.host, port=self.port, dbname=database, user="postgres", autocommit=True,
                               password=self.admin_secret.read_text(encoding="utf-8").strip(), connect_timeout=3)

    def drop(self):
        with self.admin("postgres") as connection:
            connection.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(self.database)))
            connection.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(self.role)))

    def load(self, spec: DatasetSpec, folder: Path) -> dict:
        with connect(host=self.host, port=self.port, database=self.database, user="postgres",
                     password_file=self.admin_secret) as connection:
            ensure_reader_role(connection, self.role, self.reader_secret)
            return load_dataset(connection, spec, folder, reader_role=self.role)

    def reader(self) -> psycopg.Connection:
        return psycopg.connect(host=self.host, port=self.port, dbname=self.database, user=self.role, connect_timeout=3,
                               password=self.reader_secret.read_text(encoding="utf-8"))

    def test_publish_skip_quality_gate_and_reader_scope(self):
        customers = [("C1", "01001"), ("C2", "02002")]
        first = write_dataset(self.folder / "v1", customers,
                              [("O1", "C1", "delivered", "2018-01-02 10:00:00", "10.50"),
                               ("O2", "C2", "canceled", "2018-01-03 11:00:00", "")])
        # Ô tiền trống ở cột NOT NULL: lỗi chất lượng, không công bố, không loại dòng âm thầm.
        with self.assertRaisesRegex(LiveError, "LOAD_QUALITY"):
            self.load(first, self.folder / "v1")
        valid = write_dataset(self.folder / "v2", customers,
                              [("O1", "C1", "delivered", "2018-01-02 10:00:00", "10.50"),
                               ("O2", "C2", "canceled", "2018-01-03 11:00:00", "0.00")])
        report = self.load(valid, self.folder / "v2")
        self.assertEqual((report["status"], report["table_rows"]), ("published", {"customers": 2, "orders": 2}))
        # Cùng bộ file: bỏ qua, không tạo dữ liệu trùng.
        again = self.load(valid, self.folder / "v2")
        self.assertEqual((again["status"], again["load_id"]), ("skipped", report["load_id"]))
        with self.reader() as connection:
            self.assertEqual(connection.execute("SELECT zip_code FROM tiny.customers WHERE customer_id = 'C1'").fetchone()[0], "01001")
            self.assertEqual(connection.execute("SELECT count(*) FROM tiny.orders").fetchone()[0], 2)
            self.assertEqual(connection.execute("SELECT load_id FROM meta.current_loads").fetchone()[0], report["load_id"])
            for statement in ("SELECT count(*) FROM raw_tiny.orders", "SELECT count(*) FROM meta.load_batches"):
                with self.subTest(statement=statement), self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    connection.execute(statement)
                connection.rollback()
        # Bản mới có đơn mồ côi và kiểu sai: không công bố, bản đang dùng giữ nguyên.
        orphan = write_dataset(self.folder / "v3", customers, [("O9", "C9", "delivered", "2018-02-01 09:00:00", "5.00")])
        with self.assertRaisesRegex(LiveError, "LOAD_QUALITY"):
            self.load(orphan, self.folder / "v3")
        broken = write_dataset(self.folder / "v4", customers, [("O9", "C1", "delivered", "not-a-time", "5.00")])
        with self.assertRaisesRegex(LiveError, "LOAD_CAST"):
            self.load(broken, self.folder / "v4")
        with self.reader() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM tiny.orders").fetchone()[0], 2)
        with self.admin(self.database) as connection:
            statuses = connection.execute("SELECT status, error_code FROM meta.load_batches ORDER BY started_at").fetchall()
            failed_checks = connection.execute("SELECT DISTINCT table_name, check_name FROM meta.dq_results "
                                               "WHERE NOT passed AND severity = 'error' ORDER BY 1, 2").fetchall()
        self.assertEqual(statuses, [("failed", "LOAD_QUALITY"), ("published", None), ("failed", "LOAD_QUALITY"),
                                    ("failed", "LOAD_CAST")])
        self.assertEqual(failed_checks, [("orders", "foreign_key_customers"), ("orders", "not_null")])

    def test_query_evidence_records_published_load(self):
        spec = write_dataset(self.folder / "v1", [("C1", "01001")], [("O1", "C1", "delivered", "2018-01-02 10:00:00", "10.50")])
        report = self.load(spec, self.folder / "v1")
        config = SourceConfig(source_id=uuid4(), name="tiny", host=self.host, port=self.port, database=self.database,
                              user=self.role, password_file=str(self.reader_secret), schema_name="tiny",
                              tables=["customers", "orders"], warehouse_lineage=True)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            datasets = dataset_service(root)
            try:
                service = source_service(root, datasets.catalog, [config])
                source_id = str(config.source_id)
                context = service.context(source_id)
                result = service.execute(source_id, "SELECT COUNT(*) AS value FROM tiny.orders o", context.schema_revision,
                                         [table.name for table in context.tables], metric="row_count")
                self.assertEqual(result.rows, [{"value": 1}])
                self.assertEqual((result.lineage.load_id, result.lineage.manifest_sha256),
                                 (report["load_id"], report["manifest_sha256"]))
                self.assertEqual(read_evidence(root, result.result_id)["lineage"]["load_id"], report["load_id"])
                # Nguồn khai báo lineage nhưng chưa có lần nạp công bố: từ chối, không ghi evidence thiếu nguồn gốc.
                with self.admin(self.database) as connection:
                    connection.execute("UPDATE meta.load_batches SET status = 'failed'")
                with self.assertRaisesRegex(LiveError, "SOURCE_LINEAGE"):
                    service.execute(source_id, "SELECT COUNT(*) AS value FROM tiny.orders o", context.schema_revision,
                                    [table.name for table in context.tables], metric="row_count")
            finally:
                datasets.catalog.engine.dispose()


if __name__ == "__main__":
    unittest.main()
