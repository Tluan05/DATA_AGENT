"""Build/cài wheel tạm và kiểm API, migration, hợp đồng ngữ nghĩa, CLI, MCP, worker ngoài checkout."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]

SMOKE = '''
import asyncio
import importlib
from pathlib import Path
import sys
from uuid import uuid4

site, checkout, work = map(Path, sys.argv[1:])
# Venv tạm cài wheel thật; cả process MCP con dùng cùng interpreter, không cần
# PYTHONPATH (MCP SDK chủ động không kế thừa biến này).
source_paths = {checkout, checkout / "src", checkout / "backend/src"}
assert not any(p and Path(p).resolve() in source_paths for p in sys.path), sys.path
for name in ["insightagent.api", "insightagent.bootstrap", "insightagent.agent.workflow",
             "insightagent.mcp.server", "insightagent.database.catalog.connection", "insightagent.database.warehouse.loader"]:
    module = importlib.import_module(name)
    assert Path(module.__file__).resolve().is_relative_to(site), name
from insightagent.api import create_app
from insightagent.bootstrap import create_services
from insightagent.domain.errors import MCPToolError
from insightagent.mcp.client import connect
from insightagent.database.postgres.worker import main as pg_main
from insightagent.live_worker import main as old_pg_main
from insightagent.semantic import available_versions, load_contract
from fastapi.testclient import TestClient
assert pg_main is old_pg_main
# Hợp đồng ngữ nghĩa là package data: phải có trong wheel và đọc được ngoài checkout.
assert {"retail-demo-v1", "olist-v1", "olist-v2"} <= set(available_versions()), available_versions()
assert load_contract("olist-v2")["status"] == "MAPPED"
storage = work / "storage"
with create_services(storage) as bundle:
    assert bundle.sources.list_sources() == []
async def verify_mcp():
    async with connect(storage) as client:
        assert set(client.tools) == {"list_source_tables", "get_source_context", "execute_source_sql"}
        try:
            await client.call("list_source_tables", {"source_id": str(uuid4())})
        except MCPToolError as exc:
            assert "SOURCE_NOT_FOUND" in str(exc), exc
        else:
            raise AssertionError("Nguồn không đăng ký phải bị từ chối")
asyncio.run(asyncio.wait_for(verify_mcp(), 25))
with TestClient(create_app(work / "api-storage")) as client:
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/sources").json() == []
print("Wheel ngoài checkout: migration, API, hợp đồng ngữ nghĩa, MCP và launcher tương thích đạt.")
'''


def run(command: list[str], *, cwd: Path, env: dict[str, str] | None = None) -> None:
    """Giới hạn toàn bộ subprocess; lỗi in log build/test, không có config hay secret."""
    result = subprocess.run(command, cwd=cwd, env=env, text=True, capture_output=True, timeout=120)
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    if "-c" in command:
        print(result.stdout.strip())


def main() -> None:
    """Chỉ copy mã và metadata công khai; mọi wheel/catalog/evidence nằm trong /tmp."""
    with TemporaryDirectory(prefix="insightagent-wheel-check-") as directory:
        work = Path(directory)
        project, environment = work / "project", work / "environment"
        project.mkdir()
        for filename in ("pyproject.toml", "requirements.txt"):
            shutil.copy2(ROOT / filename, project / filename)
        shutil.copytree(ROOT / "backend/src", project / "backend/src",
                        ignore=shutil.ignore_patterns("__pycache__", "*.egg-info", "*.pyc"))
        run([sys.executable, "-m", "pip", "wheel", "--no-index", "--no-deps", "--no-build-isolation",
             "--wheel-dir", str(work / "wheels"), "."], cwd=project)
        wheel = next((work / "wheels").glob("insightagent-*.whl"))
        run([sys.executable, "-m", "venv", str(environment)], cwd=work)
        python = environment / "bin/python"
        site = Path(subprocess.check_output([str(python), "-c",
                    "import sysconfig; print(sysconfig.get_path('purelib'))"], text=True, timeout=15).strip())
        # Mượn thư viện runtime đã có nhưng không chạy các .pth editable của .venv
        # phát triển. Wheel cài vào site riêng, được ưu tiên trước các dependencies.
        (site / "runtime_dependencies.pth").write_text(sysconfig.get_path("purelib") + "\n", encoding="utf-8")
        # Không truyền DATABASE_URL, POSTGRES_* hoặc cấu hình nguồn của môi trường thật.
        env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL", "TMPDIR") if key in os.environ}
        env.update(PYTHONDONTWRITEBYTECODE="1", OPENBLAS_NUM_THREADS="1", PIP_DISABLE_PIP_VERSION_CHECK="1")
        run([str(python), "-m", "pip", "install", "--no-index", "--no-deps", str(wheel)], cwd=work, env=env)
        run([str(python), "-c", SMOKE, str(site), str(ROOT), str(work)], cwd=work, env=env)
        for name in ("insightagent-load", "insightagent-mcp"):
            run([str(python), str(environment / "bin" / name), "--help"], cwd=work, env=env)
        run([str(python), "-m", "insightagent.mcp_server.server", "--help"], cwd=work, env=env)
        print("Console scripts (insightagent-load, insightagent-mcp) và MCP CLI cũ đạt; artifacts tạm được dọn.")


if __name__ == "__main__":
    main()
