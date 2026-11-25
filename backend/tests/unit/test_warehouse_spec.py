"""Spec và bước kiểm file của loader warehouse; không mở PostgreSQL (phần nạp thật ở integration)."""
import hashlib
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from insightagent.database.warehouse import cli
from insightagent.database.warehouse.loader import manifest_sha256, verify_files
from insightagent.database.warehouse.olist import OLIST
from insightagent.database.warehouse.spec import Column, DatasetSpec, SourceFile, TableSpec
from insightagent.domain.errors import LiveError


def tiny_spec(directory: Path, files: dict[str, str]) -> DatasetSpec:
    """Spec một file dựng từ nội dung đã ghi, hash tính từ chính file đó."""
    for name, content in files.items():
        (directory / name).write_text(content, encoding="utf-8")
    return DatasetSpec("tiny", "raw_tiny", "tiny", tuple(
        SourceFile(name, hashlib.sha256((directory / name).read_bytes()).hexdigest(), name.split(".")[0], ("id", "name"))
        for name in files), ())


class OlistSpecTests(unittest.TestCase):
    """Spec Olist tự nhất quán: loader không phải đoán cột, bảng cha hay khóa."""

    def test_tables_reference_declared_files_columns_and_parents(self):
        raw = {item.raw_table: item for item in OLIST.files}
        self.assertEqual(len(raw), len(OLIST.files))
        seen: dict[str, TableSpec] = {}
        for table in OLIST.tables:
            with self.subTest(table=table.name):
                source_columns = set(raw[table.source].columns)
                names = [column.name for column in table.columns]
                self.assertLessEqual(set(names), source_columns)
                self.assertLessEqual(set(table.primary_key), set(names))
                for column in table.columns:
                    if column.name in table.primary_key:
                        self.assertFalse(column.nullable)
                for relation in table.foreign_keys:
                    # Bảng cha phải dựng trước và cột đích là khóa chính một cột của bảng cha.
                    self.assertIn(relation.target_table, seen)
                    self.assertEqual(seen[relation.target_table].primary_key, (relation.target_column,))
                    self.assertIn(relation.column, names)
                for domain in table.domains:
                    self.assertIn(domain.column, names)
            seen[table.name] = table
        # Mã bưu chính giữ text để không mất số 0 đầu; tiền là numeric, không float.
        types = {(table.name, column.name): column.type for table in OLIST.tables for column in table.columns}
        self.assertEqual(types[("customers", "customer_zip_code_prefix")], "text")
        self.assertEqual(types[("order_items", "price")], "numeric(12,2)")
        self.assertTrue(all(len(item.sha256) == 64 for item in OLIST.files))
        self.assertEqual(OLIST.build_schema, "olist_build")

    def test_column_type_is_allowlisted(self):
        Column("x", "numeric(12,2)")
        for bad in ("text; DROP TABLE x", "float", "numeric(12,2) DEFAULT 1"):
            with self.subTest(type=bad), self.assertRaises(ValueError):
                Column("x", bad)


class VerifyFilesTests(unittest.TestCase):
    """Kiểm tồn tại, SHA-256 và header trước khi mở transaction; không sửa file nguồn."""

    def test_files_must_match_pinned_hash_and_header(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            spec = tiny_spec(directory, {"people.csv": "id,name\n1,An\n", "bom.csv": "﻿id,name\n2,Bình\n"})
            before = {path.name: path.read_bytes() for path in directory.iterdir()}
            self.assertEqual(set(verify_files(spec, directory)), {"people.csv", "bom.csv"})
            self.assertEqual(before, {path.name: path.read_bytes() for path in directory.iterdir()})
            (directory / "people.csv").write_text("id,name\n1,Ân\n", encoding="utf-8")
            with self.assertRaisesRegex(LiveError, "LOAD_FILE_CHECKSUM"):
                verify_files(spec, directory)
            (directory / "people.csv").unlink()
            with self.assertRaisesRegex(LiveError, "LOAD_FILE_MISSING"):
                verify_files(spec, directory)

    def test_header_must_match_spec_order(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            spec = tiny_spec(directory, {"people.csv": "name,id\nAn,1\n"})
            with self.assertRaisesRegex(LiveError, "LOAD_HEADER"):
                verify_files(spec, directory)

    def test_manifest_identifies_the_file_set(self):
        self.assertEqual(manifest_sha256(OLIST), manifest_sha256(OLIST))
        changed = DatasetSpec(OLIST.name, OLIST.raw_schema, OLIST.target_schema,
                              (OLIST.files[0].__class__(OLIST.files[0].filename, "0" * 64, OLIST.files[0].raw_table,
                                                        OLIST.files[0].columns), *OLIST.files[1:]), OLIST.tables)
        self.assertNotEqual(manifest_sha256(OLIST), manifest_sha256(changed))


class LoadCliTests(unittest.TestCase):
    def test_failure_prints_code_without_secret(self):
        with TemporaryDirectory() as folder:
            secret = Path(folder) / "admin.secret"
            secret.write_text("super-secret-value", encoding="utf-8")
            output = io.StringIO()
            with patch.object(cli, "connect", side_effect=LiveError("LOAD_CONNECTION", "Không kết nối được warehouse")), \
                    redirect_stdout(output):
                code = cli.main(["olist", "--source", folder, "--database", "warehouse", "--user", "postgres",
                                 "--password-file", str(secret)])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(output.getvalue())["code"], "LOAD_CONNECTION")
        self.assertNotIn("super-secret-value", output.getvalue())


if __name__ == "__main__":
    unittest.main()
