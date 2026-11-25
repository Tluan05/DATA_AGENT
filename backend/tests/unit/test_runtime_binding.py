"""Hồi quy binding catalog/storage và dependency thuần; không đọc .env thật."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, Mock, patch

from insightagent.core.paths import workspace_root
from insightagent.database.catalog.connection import resolve_catalog_url
from insightagent.evidence.store import EvidenceStore
from insightagent.mcp.client import connect
from insightagent.services.source_queries import SourceService


class RuntimeBindingTests(unittest.IsolatedAsyncioTestCase):
    async def test_resolved_catalog_uses_child_env_without_ambient_credentials_or_secret_argv(self):
        """Binding riêng không được lẫn password-file/DB ambient hoặc lộ URL qua command line."""
        transport = AsyncMock()
        adapter = Mock(discover=AsyncMock())
        url = "postgresql+psycopg://user:private-password@localhost/catalog"
        with patch.dict(os.environ, {"DATABASE_URL": "must-not-forward",
                                     "INSIGHTAGENT_DB_PASSWORD_FILE": "/must-not-read"}, clear=True), \
             patch("insightagent.mcp.client.Client", return_value=transport) as client, \
             patch("insightagent.mcp.client.InsightMCPClient", return_value=adapter):
            async with connect(Path("/unit-storage"), catalog_url=url,
                               catalog_config=Path("/unit-catalog.env")):
                pass
        parameters = client.call_args.args[0]
        self.assertEqual(parameters.env, {"INSIGHTAGENT_MCP_CATALOG_URL": url})
        self.assertIn("--catalog-from-env", parameters.args)
        self.assertIn("--catalog-config", parameters.args)
        self.assertIn("/unit-catalog.env", parameters.args)
        self.assertNotIn("private-password", " ".join(parameters.args))
        self.assertNotIn(url, " ".join(parameters.args))

    async def test_catalog_binding_requires_explicit_storage(self):
        with self.assertRaisesRegex(ValueError, "data_root"):
            async with connect(catalog_url="sqlite:///not-opened.sqlite3"):
                self.fail("Binding thiếu storage phải dừng trước khi mở process")

    def test_sqlite_catalog_paths_bind_to_parent_cwd_and_keep_memory_semantics(self):
        with TemporaryDirectory() as directory:
            with patch("os.getcwd", return_value=directory):
                self.assertEqual(resolve_catalog_url("sqlite:///relative.sqlite3").database,
                                 str(Path(directory) / "relative.sqlite3"))
                uri = resolve_catalog_url("sqlite:///file:relative.sqlite3?uri=true&mode=rwc")
                self.assertEqual(uri.database, "file:" + str(Path(directory) / "relative.sqlite3"))
                self.assertEqual(uri.query, {"uri": "true", "mode": "rwc"})
                self.assertEqual(resolve_catalog_url("sqlite:///:memory:").database, ":memory:")
                self.assertEqual(resolve_catalog_url("sqlite:///file::memory:?uri=true").database,
                                 "file::memory:")

    def test_foreign_scalar_project_marker_falls_back_to_source_checkout(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            foreign = root / "foreign"
            foreign.mkdir()
            checkout = root / "checkout"
            source = checkout / "backend/src/insightagent/core/paths.py"
            source.parent.mkdir(parents=True)
            source.touch()
            (checkout / "pyproject.toml").write_text('[project]\nname = "insightagent"\n')
            for shape in ('"foreign"', '["foreign"]', '42'):
                (foreign / "pyproject.toml").write_text(f"project = {shape}\n")
                with self.subTest(shape=shape), patch.dict(os.environ, {}, clear=True), \
                     patch("insightagent.core.paths.__file__", str(source)), \
                     patch("pathlib.Path.cwd", return_value=foreign):
                    self.assertEqual(workspace_root(), checkout)

    def test_default_evidence_dependency_is_pure(self):
        """SourceService tự tạo EvidenceStore khi không được inject, không tạo storage trước bootstrap."""
        with TemporaryDirectory() as directory:
            root = Path(directory) / "storage"
            service = SourceService(root, Mock(engine=Mock()), [])
            self.assertIsInstance(service.evidence, EvidenceStore)
            self.assertFalse(root.exists())
