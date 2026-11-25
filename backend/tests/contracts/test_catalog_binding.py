"""MCP thật dùng cùng catalog/storage với API, toàn bộ dữ liệu nằm trong thư mục tạm."""
import asyncio
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from insightagent.api.app import create_app
from insightagent.bootstrap import create_services
from insightagent.domain.errors import MCPToolError
from insightagent.mcp.client import connect


class CatalogBindingTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        """Báo lỗi môi trường IPC trước khi mở stdio, không skip thành kiểm chứng đạt."""
        left, right = socket.socketpair()
        try:
            left.send(b"x")
        except PermissionError as exc:
            raise RuntimeError("Catalog binding tests cần IPC local.") from exc
        finally:
            left.close()
            right.close()

    async def assert_mcp_serves_with_api_catalog(self, client_factory):
        """Không gọi LLM; mở MCP qua đúng factory RunService dùng và gọi một tool.

        Process con bootstrap (migrate) catalog được bind trước khi phục vụ; các khẳng định "không
        tạo catalog ở chỗ khác" của từng test chứng minh nó không mở nhầm catalog.
        """
        async with client_factory() as client:
            with self.assertRaisesRegex(MCPToolError, "SOURCE_NOT_FOUND"):
                await client.call("list_source_tables", {"source_id": str(uuid4())})

    async def test_default_relative_storage_and_catalog_remain_bound_across_different_cwd(self):
        cwd = Path.cwd()
        with TemporaryDirectory(prefix="insightagent-catalog-binding-") as directory:
            root = Path(directory)
            api_cwd = root / "backend"
            api_cwd.mkdir()
            try:
                with patch.dict(os.environ, {"INSIGHTAGENT_PROJECT_ROOT": str(root),
                                             "INSIGHTAGENT_DATA_DIR": "var",
                                             "DATABASE_URL": "sqlite:///relative.sqlite3"}, clear=True):
                    os.chdir(api_cwd)
                    app = create_app()
                    try:
                        self.assertEqual(app.state.services.root, api_cwd / "var")
                        self.assertEqual(app.state.services.catalog.engine.url.database,
                                         str(api_cwd / "relative.sqlite3"))
                        await asyncio.wait_for(self.assert_mcp_serves_with_api_catalog(app.state.run_service.client_factory), 20)
                    finally:
                        app.state.services.close()
                    self.assertFalse((root / "var").exists())
                    self.assertFalse((root / "relative.sqlite3").exists())
                    self.assertFalse((api_cwd / "var/catalog.sqlite3").exists())
            finally:
                os.chdir(cwd)

    async def test_explicit_api_catalog_is_shared_without_reading_ambient_catalog(self):
        with TemporaryDirectory(prefix="insightagent-catalog-binding-") as directory:
            root = Path(directory)
            with patch.dict(os.environ, {"INSIGHTAGENT_PROJECT_ROOT": str(root),
                                         "DATABASE_URL": "sqlite:///must-not-create.sqlite3",
                                         "INSIGHTAGENT_DB_PASSWORD_FILE": "/must-not-read"}, clear=True):
                app = create_app(root / "storage", f"sqlite:///{root / 'custom.sqlite3'}")
                try:
                    await asyncio.wait_for(self.assert_mcp_serves_with_api_catalog(app.state.run_service.client_factory), 20)
                finally:
                    app.state.services.close()
                self.assertTrue((root / "custom.sqlite3").is_file())
                self.assertFalse((root / "storage/catalog.sqlite3").exists())
                self.assertFalse((root / "must-not-create.sqlite3").exists())

    async def test_standalone_explicit_catalog_config_still_reaches_child(self):
        with TemporaryDirectory(prefix="insightagent-catalog-binding-") as directory:
            root = Path(directory)
            url = f"sqlite:///{root / 'configured.sqlite3'}"
            config = root / "catalog.env"
            config.write_text("DATABASE_URL=" + url + "\n")
            with patch.dict(os.environ, {"INSIGHTAGENT_PROJECT_ROOT": str(root)}, clear=True), \
                 create_services(root / "storage", url) as bundle:
                await asyncio.wait_for(self.assert_mcp_serves_with_api_catalog(
                    lambda: connect(bundle.root, catalog_config=config)), 20)
                self.assertFalse((bundle.root / "catalog.sqlite3").exists())
