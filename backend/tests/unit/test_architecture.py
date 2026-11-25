"""Giữ ranh giới modular monolith và constructor thuần, không cần DB/model thật."""
import ast
from contextlib import ExitStack
import importlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

import insightagent


PACKAGE_ROOT = Path(insightagent.__file__).resolve().parent


def module_name(path: Path) -> str:
    """Dùng tên module thực, không phụ thuộc repo đang đặt package ở độ sâu nào."""
    parts = list(path.relative_to(PACKAGE_ROOT).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(["insightagent", *parts])


def imported_modules(path: Path) -> list[tuple[int, str]]:
    """Thu cả import trong hàm để lazy import không né được ràng buộc kiến trúc."""
    result = []
    package = module_name(path) if path.name == "__init__.py" else module_name(path).rpartition(".")[0]
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            result.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parents = package.split(".")[:len(package.split(".")) - node.level + 1]
                base = ".".join([*parents, *([node.module] if node.module else [])])
            else:
                base = node.module or ""
            # Giữ cả base và symbol: from package import child vẫn phải thấy module child.
            result.append((node.lineno, base))
            result.extend((node.lineno, f"{base}.{alias.name}") for alias in node.names if alias.name != "*")
    return result


def belongs(name: str, prefix: str) -> bool:
    return name == prefix or name.startswith(prefix + ".")


class ArchitectureBoundariesTests(unittest.TestCase):
    """Kiểm dependency theo trách nhiệm, không khóa số file/dòng hoặc cách viết thuật toán."""

    def assert_no_imports(self, folder: str, forbidden: tuple[str, ...]) -> None:
        violations = []
        for path in sorted((PACKAGE_ROOT / folder).rglob("*.py")):
            for line, imported in imported_modules(path):
                if any(belongs(imported, prefix) for prefix in forbidden):
                    violations.append(f"{module_name(path)}:{line} -> {imported}")
        self.assertEqual(violations, [], "Import vượt ranh giới:\n" + "\n".join(violations))

    def test_services_do_not_own_http_mcp_or_sqlalchemy(self):
        # Service được gọi adapter/repository; không dùng framework HTTP/SDK hay ORM trực tiếp.
        self.assert_no_imports("services", ("fastapi", "starlette", "mcp", "sqlalchemy",
                                            "insightagent.api", "insightagent.mcp"))

    def test_database_does_not_depend_on_application_adapters(self):
        self.assert_no_imports("database", ("fastapi", "starlette", "mcp", "langgraph",
                                            "insightagent.api", "insightagent.agent", "insightagent.mcp",
                                            "insightagent.services", "insightagent.bootstrap"))

    def test_agent_has_no_database_driver_or_secret_access(self):
        self.assert_no_imports("agent", ("psycopg", "duckdb", "sqlite3", "sqlalchemy", "alembic",
                                         "secrets", "keyring", "getpass", "dotenv", "os", "pathlib", "io",
                                         "subprocess", "socket", "insightagent.services", "insightagent.semantic",
                                         "insightagent.core.settings", "insightagent.database.config",
                                         "insightagent.mcp", "insightagent.api"))
        violations = []
        policies = {"insightagent.database.postgres.policy", "insightagent.database.duckdb.policy"}
        file_or_environment_reads = {"open", "read_text", "read_bytes", "write_text", "write_bytes", "getenv"}
        for path in sorted((PACKAGE_ROOT / "agent").rglob("*.py")):
            for line, imported in imported_modules(path):
                if belongs(imported, "insightagent.database") and not any(belongs(imported, policy) for policy in policies):
                    violations.append(f"{module_name(path)}:{line} -> {imported}")
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                # Kiểm khả năng đọc nguồn secret, không đoán theo tên trường: parsed.password
                # có thể chỉ dùng để từ chối URL chứa credentials, không phải đọc secret server.
                if isinstance(node, ast.Call):
                    function = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else None
                    if function in file_or_environment_reads:
                        violations.append(f"{module_name(path)}:{node.lineno} calls {function}")
        self.assertEqual(violations, [], "Agent vượt phạm vi policy thuần:\n" + "\n".join(violations))

    def test_mcp_client_only_uses_public_contracts(self):
        path = PACKAGE_ROOT / "mcp/client.py"
        forbidden = ("insightagent.mcp.server", "insightagent.mcp.tools", "insightagent.api",
                     "insightagent.services", "insightagent.database", "insightagent.bootstrap")
        bad = [(line, imported) for line, imported in imported_modules(path)
               if any(belongs(imported, prefix) for prefix in forbidden)]
        self.assertEqual(bad, [], "Client không được import implementation server/service")

    def test_internal_import_graph_has_no_cycles(self):
        # Chỉ xét cạnh import tường minh; import package cha ngầm của Python không phải cạnh nghiệp vụ.
        modules = {module_name(path): path for path in PACKAGE_ROOT.rglob("*.py")}
        graph = {name: set() for name in modules}
        for name, path in modules.items():
            for _, imported in imported_modules(path):
                target = imported
                while target and target not in modules:
                    target = target.rpartition(".")[0]
                if target and target != name:
                    graph[name].add(target)
        visiting, done, stack, cycles = set(), set(), [], []

        def visit(name: str) -> None:
            if name in visiting:
                cycles.append(" -> ".join([*stack[stack.index(name):], name]))
                return
            if name in done:
                return
            visiting.add(name); stack.append(name)
            for target in sorted(graph[name]):
                visit(target)
            stack.pop(); visiting.remove(name); done.add(name)

        for name in sorted(graph):
            visit(name)
        self.assertEqual(cycles, [], "Vòng import nội bộ:\n" + "\n".join(cycles))


class CompositionContractsTests(unittest.TestCase):
    """Tạo object chỉ lắp dependency; chỉ bootstrap/start/use case mới được làm I/O."""

    def test_injected_constructors_do_not_touch_files_databases_or_processes(self):
        from insightagent.agent.workflow import LocalAgent
        from insightagent.agent.providers.groq import GroqModel
        from insightagent.database.config import SourceConfig
        from insightagent.evidence.store import EvidenceStore
        from insightagent.services.datasets import DatasetService
        from insightagent.services.source_queries import SourceService
        from insightagent.services.runs import RunService

        catalog = Mock()
        catalog.datasets = Mock()
        catalog.engine = Mock()
        repository, models, clients = Mock(), Mock(), Mock()
        with TemporaryDirectory(prefix="insightagent-pure-constructors-") as directory:
            root = Path(directory) / "not-created"
            config = SourceConfig(source_id=uuid4(), name="test", host="127.0.0.1", port=1,
                                  database="unused", user="unused", password_file=str(root / "absent.secret"),
                                  tables=["orders", "order_lines"])
            with ExitStack() as patches:
                for target in ("pathlib.Path.mkdir", "pathlib.Path.open", "pathlib.Path.read_text",
                               "pathlib.Path.read_bytes", "pathlib.Path.write_text", "pathlib.Path.write_bytes",
                               "psycopg.connect", "duckdb.connect", "sqlalchemy.create_engine", "subprocess.Popen",
                               "insightagent.core.settings.load_dotenv"):
                    patches.enter_context(patch(target, side_effect=AssertionError(f"Constructor làm I/O: {target}")))
                evidence = EvidenceStore(root)
                datasets = DatasetService(root, catalog, evidence=evidence)
                sources = SourceService(root, catalog, [config], evidence=evidence)
                runner = RunService(sources, repository=repository,
                                    model_factory=models, client_factory=clients)
                LocalAgent(GroqModel("test-key"), Mock())
            self.assertFalse(root.exists(), "Constructor không được tạo storage trước bootstrap")
            self.assertIs(datasets.catalog, catalog)
            self.assertIs(sources.catalog, catalog)
            self.assertIs(runner.repository, repository)
        self.assertEqual(catalog.mock_calls, [])
        self.assertEqual(repository.mock_calls, [])
        models.assert_not_called(); clients.assert_not_called()

    def test_public_factory_and_legacy_launchers_reuse_canonical_implementation(self):
        from insightagent.api import create_app
        from insightagent.api.app import create_app as canonical_factory
        self.assertIs(create_app, canonical_factory)
        for legacy, canonical in (("insightagent.sql_worker", "insightagent.database.duckdb.worker"),
                                  ("insightagent.live_worker", "insightagent.database.postgres.worker"),
                                  ("insightagent.mcp_server.server", "insightagent.mcp.server")):
            with self.subTest(legacy=legacy):
                self.assertIs(importlib.import_module(legacy).main, importlib.import_module(canonical).main)


if __name__ == "__main__":
    unittest.main()
