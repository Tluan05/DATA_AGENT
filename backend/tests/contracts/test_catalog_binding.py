"""MCP thật dùng cùng catalog/storage với API, toàn bộ dữ liệu nằm trong thư mục tạm."""
import asyncio
from io import BytesIO
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from insightagent.api.app import create_app
from insightagent.bootstrap import create_services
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

    async def assert_mcp_reads_api_dataset(self, app):
        """Không gọi LLM; đọc dataset qua đúng factory mà RunService sẽ sử dụng."""
        item = app.state.dataset_service.ingest(BytesIO(b"id,amount\n001,10\n"), "test.csv")
        async with app.state.run_service.client_factory() as client:
            result = await client.call("get_dataset_context", {"dataset_id": item["dataset_id"], "version": 1})
        self.assertEqual(result["data"]["row_count"], 1)
        self.assertEqual(result["data"]["dataset_id"], item["dataset_id"])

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
                        await asyncio.wait_for(self.assert_mcp_reads_api_dataset(app), 20)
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
                    await asyncio.wait_for(self.assert_mcp_reads_api_dataset(app), 20)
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
                item = bundle.datasets.ingest(BytesIO(b"id\n001\n"), "test.csv")
                async with connect(bundle.root, catalog_config=config) as client:
                    response = await client.call("get_dataset_context", {"dataset_id": item["dataset_id"], "version": 1})
                self.assertEqual(response["data"]["row_count"], 1)
                self.assertFalse((bundle.root / "catalog.sqlite3").exists())
