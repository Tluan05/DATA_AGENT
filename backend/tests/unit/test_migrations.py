"""Migration checksum bảo toàn metadata legacy, không tự tin cậy file cũ."""
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from insightagent.database.catalog import Catalog


class MigrationTests(unittest.TestCase):
    def test_sqlite_foreign_keys_apply_to_new_and_reopened_connections(self):
        with TemporaryDirectory() as directory:
            catalog = Catalog(f"sqlite:///{directory}/catalog.sqlite3")
            catalog.initialize()
            for _ in range(2):
                with catalog.engine.begin() as connection:
                    self.assertEqual(connection.exec_driver_sql("PRAGMA foreign_keys").scalar(), 1)
                    with self.assertRaises(IntegrityError):
                        connection.execute(text("INSERT INTO conversations VALUES ('orphan', 'missing', '{}', 'today')"))
                catalog.engine.dispose()

    def legacy_catalog(self, directory: str) -> str:
        """Catalog ở revision 0001 (thời còn luồng CSV) với một dataset/version, không cần file dữ liệu."""
        url = f"sqlite:///{directory}/catalog.sqlite3"
        engine = create_engine(url)
        config = Config()
        config.set_main_option("script_location", str(files("insightagent.database.catalog").joinpath("migrations")))
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "0001")
            connection.execute(text("INSERT INTO datasets VALUES ('legacy', 'local', 'old.csv', 'today')"))
            connection.execute(text("""INSERT INTO dataset_versions
                VALUES ('legacy', 1, 'source-hash', 10, 1, '[]', '{}', '/old.csv', '/old.duckdb', 'today')"""))
        engine.dispose()
        return url

    def test_csv_catalog_is_archived_without_deleting_metadata(self):
        """Gỡ luồng CSV: migration 0004 đổi tên bảng dataset sang `legacy_csv_*`, giữ nguyên dòng cũ."""
        with TemporaryDirectory() as directory:
            catalog = Catalog(self.legacy_catalog(directory))
            catalog.initialize()
            catalog.initialize()
            with catalog.engine.connect() as connection:
                tables = {row[0] for row in connection.execute(text("SELECT name FROM sqlite_master WHERE type = 'table'"))}
                self.assertFalse({"datasets", "dataset_versions"} & tables)
                self.assertEqual(connection.execute(text("SELECT name FROM legacy_csv_datasets")).scalar(), "old.csv")
                record = connection.execute(text("SELECT sha256, database_path, analytics_sha256 "
                                                 "FROM legacy_csv_dataset_versions")).one()
            self.assertEqual(tuple(record), ("source-hash", "/old.duckdb", None))
            catalog.engine.dispose()

    def test_orphan_legacy_catalog_fails_without_deleting_metadata(self):
        with TemporaryDirectory() as directory:
            url = self.legacy_catalog(directory)
            engine = create_engine(url)
            with engine.begin() as connection:
                # SQLite cũ chưa bật FK có thể chứa orphan; kiểm tra phải dừng thay vì tự sửa.
                connection.execute(text("DELETE FROM datasets"))
            engine.dispose()
            catalog = Catalog(url)
            with self.assertRaisesRegex(RuntimeError, "CATALOG_INTEGRITY"):
                catalog.initialize()
            with catalog.engine.connect() as connection:
                tables = {row[0] for row in connection.execute(text("SELECT name FROM sqlite_master WHERE type = 'table'"))}
                archived = "legacy_csv_dataset_versions" if "legacy_csv_dataset_versions" in tables else "dataset_versions"
                self.assertEqual(connection.execute(text(f"SELECT dataset_id FROM {archived}")).scalar(), "legacy")
            catalog.engine.dispose()


class SourceContextPersistenceTests(unittest.TestCase):
    def test_unchanged_context_is_not_rewritten(self):
        # Code review #13: mỗi lời gọi tables/context/execute từng UPDATE lại cùng context vào catalog.
        from sqlalchemy import event
        from insightagent.database.catalog.repositories.sources import SourceRepository
        with TemporaryDirectory() as directory:
            catalog = Catalog(f"sqlite:///{Path(directory) / 'catalog.sqlite3'}")
            catalog.initialize()
            repository = SourceRepository(catalog.engine)
            repository.register([{"source_id": "source-1", "name": "demo"}])
            updates = []
            event.listen(catalog.engine, "before_cursor_execute",
                         lambda *args: updates.append(args[2]) if args[2].lstrip().upper().startswith("UPDATE") else None)
            for serialized in ('{"schema_revision": "a"}', '{"schema_revision": "a"}', '{"schema_revision": "b"}'):
                repository.save_context("source-1", serialized)
            self.assertEqual(len(updates), 2)
            with catalog.engine.connect() as connection:
                stored = connection.execute(text("SELECT context_json FROM live_sources WHERE id = 'source-1'")).scalar_one()
            self.assertEqual(stored, '{"schema_revision": "b"}')
            catalog.engine.dispose()
