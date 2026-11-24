"""Sáu lượt API/LLM/MCP thật trên demo riêng (LLM: Ollama local hoặc API cloud); có thể gửi lượt đầu bằng Chromium."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from decimal import Decimal
import json
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

import httpx
from insightagent.agent.prompts import PROMPT_VERSION
from insightagent.evidence.validation import validate_evidence
from insightagent.services.source_registry import load_sources

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evaluation"))
from live_verification import verify_source

PREFIX = "@@CHECK@@"


def emit(value: dict) -> None:
    """Chỉ phát metadata testcase, không xuất prompt/model reasoning/cấu hình nguồn."""
    print(PREFIX + json.dumps(value, ensure_ascii=False), flush=True)


def free_port() -> int:
    """Xin cổng localhost tạm; readiness sẽ phát hiện lỗi bind thay vì mở ra Internet."""
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        return server.getsockname()[1]


def stop(process: subprocess.Popen) -> None:
    """Uvicorn được phép shutdown runner/MCP trước khi buộc dừng process."""
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def ready(client: httpx.Client, process: subprocess.Popen, url: str) -> None:
    """Chỉ retry GET readiness; tuyệt đối không tự gửi lại câu hỏi hay query."""
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise ConnectionError("ServerStartupFailed")
        try:
            if client.get(url).status_code == 200:
                return
        except httpx.TransportError:
            pass
        time.sleep(.2)
    raise ConnectionError("ServerReadinessTimeout")


def poll(client: httpx.Client, identifier: str) -> dict:
    """Polling chỉ đọc run đã tạo một lần; timeout không thực thi lại SQL."""
    deadline = time.monotonic() + 190
    while time.monotonic() < deadline:
        response = client.get(f"/runs/{identifier}")
        response.raise_for_status()
        run = response.json()
        if run["status"] not in {"queued", "running"}:
            return run
        time.sleep(.4)
    raise TimeoutError("RunPollingTimeout")


def assert_run(client: httpx.Client, run: dict, source_id: str, expected: str | None, output: Path) -> dict | None:
    """Đối chiếu số từ artifact, binding run/source/checksum và đúng số lần execute."""
    trace = client.get(f"/runs/{run['run_id']}/trace").json()
    executions = [item for item in trace if item.get("step") == "execute_source_sql"]
    assert run["source_id"] == source_id
    assert run["status"] == ("needs_input" if expected is None else "succeeded"), run["status"]
    assert len(executions) == (0 if expected is None else 1)
    if expected is None:
        assert run["result_id"] is None
        return None
    result = client.get(f"/results/{run['result_id']}").json()
    validate_evidence(result, run["result_id"])
    assert result["source_id"] == source_id and result["run_id"] == run["run_id"]
    assert result["sql"] and result["schema_revision"] and result["semantic_version"]
    assert result["upstream_updated_at"] is None and not result["truncated"]
    assert len(result["rows"]) == 1 and len(result["columns"]) == 1
    value = result["rows"][0][result["columns"][0]]
    assert Decimal(str(value)) == Decimal(expected)
    assert str(value) in run["answer"]
    # Chỉ sao chép evidence của fixture giả lập; catalog và credentials vẫn ở temp.
    (output / f"{result['result_id']}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main(args: argparse.Namespace) -> None:
    """Tách oracle khỏi model; sáu lượt có cập nhật commit, clarification và restart."""
    args.output.mkdir(parents=True, exist_ok=False)
    configs = load_sources(args.sources)
    assert len(configs) == 1
    verify_source(configs[0], 0)
    source_id = str(configs[0].source_id)
    # Profile luôn nhận nguồn từ đúng thư mục demo mới do runner tạo.
    assert args.sources.resolve() == (args.demo / "sources.json").resolve()
    state = json.loads((args.demo / "demo-state.json").read_text(encoding="utf-8"))
    assert state["source_id"] == source_id and state.get("instance_token")
    metadata = {"provider": args.provider, "prompt_version": PROMPT_VERSION,
                "fixture": "retail-demo-v0", "scope": "6 smoke turns; không phải benchmark giữ lại"}
    if args.provider == "ollama":
        # Chỉ Ollama local mới có digest/residency để ghi; API cloud ghi provider/model đã chọn.
        with httpx.Client(trust_env=False, timeout=10) as observer:
            tags = observer.get("http://127.0.0.1:11434/api/tags")
            tags.raise_for_status()
            model = next(item for item in tags.json()["models"] if item["name"] == "qwen3:4b")
            version = observer.get("http://127.0.0.1:11434/api/version").json()
            residency = observer.get("http://127.0.0.1:11434/api/ps").json()
        metadata.update({"model": "qwen3:4b", "digest": model["digest"], "ollama_version": version.get("version"),
                         "resident_before": any(item["name"] == "qwen3:4b" for item in residency.get("models", []))})
    else:
        metadata["model"] = args.llm_model or "mặc định của provider"
    (args.output / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="insightagent-live-smoke-") as temporary, ExitStack() as stack:
        storage = Path(temporary) / "storage"
        port = free_port()
        client = stack.enter_context(httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=15))

        def start_api() -> subprocess.Popen:
            """API và MCP dùng cùng SQLite/storage mới, không tải .env."""
            process = subprocess.Popen([sys.executable, str(ROOT / "backend/scripts/run_live_api.py"),
                "--sources", str(args.sources), "--data-root", str(storage), "--port", str(port),
                "--llm-provider", args.provider, *(["--llm-model", args.llm_model] if args.llm_model else [])],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            stack.callback(stop, process)
            ready(client, process, "/health")
            return process

        api = start_api()
        browser_page = None
        posts: list[str] = []
        if args.browser:
            from playwright.sync_api import sync_playwright
            playwright = stack.enter_context(sync_playwright())
            # Dùng Chrome hệ thống nếu có; giữ sandbox, không thêm --no-sandbox.
            executable = shutil.which("google-chrome") or shutil.which("chromium")
            try:
                browser = playwright.chromium.launch(headless=True, executable_path=executable, chromium_sandbox=True)
            except Exception:
                raise ConnectionError("BrowserStartupFailed") from None
            stack.callback(browser.close)
            browser_page = browser.new_page()
            browser_page.set_default_timeout(20000)
            vite_port = free_port()
            import os
            env = dict(os.environ, INSIGHTAGENT_API_TARGET=f"http://127.0.0.1:{port}")
            vite = subprocess.Popen([str(ROOT / "frontend/node_modules/.bin/vite"), "--port", str(vite_port)],
                cwd=ROOT / "frontend", env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            stack.callback(stop, vite)
            ready(client, vite, f"http://127.0.0.1:{vite_port}/")
            browser_page.on("request", lambda request: posts.append(request.url) if request.method == "POST" and "/runs" in request.url else None)
            browser_page.goto(f"http://127.0.0.1:{vite_port}/")
            browser_page.get_by_label("Nguồn database").select_option(source_id)

        conversation = None
        pending = None
        old_result = None
        old_bytes = None
        update_conversation = None
        for index, (identifier, question, expected) in enumerate([
            ("january", "Doanh thu GBP tháng 1/2026?", "230.00"),
            ("followup-february", "Còn tháng 2/2026?", "100.00"),
            ("clarification", "Doanh thu?", None),
            ("committed-update", "Doanh thu GBP tháng 2/2026?", "125.00"),
            ("clarification-after-restart", "GBP tháng 1/2026", "230.00"),
            ("followup-after-restart", "Còn tháng 2/2026?", "125.00"),
        ]):
            started = time.monotonic()
            try:
                if index == 3:
                    subprocess.run([sys.executable, str(ROOT / "backend/scripts/demo_database.py"), "update", "--directory", str(args.demo)],
                                   check=True, stdout=subprocess.DEVNULL)
                if index == 4:
                    stop(api)
                    api = start_api()
                if index in {0, 2, 3} and not (index == 0 and browser_page):
                    response = client.post("/conversations", json={"source_id": source_id})
                    assert response.status_code == 201
                    current = response.json()["conversation_id"]
                    if index == 0:
                        conversation = current
                    if index == 2:
                        pending = current
                    if index == 3:
                        update_conversation = current
                elif index in {1, 5}:
                    current = conversation
                elif index == 4:
                    current = pending
                if index == 0 and browser_page:
                    browser_page.get_by_label("Câu hỏi phân tích").fill(question)
                    with browser_page.expect_response(lambda response: response.request.method == "POST" and "/runs" in response.url) as received:
                        browser_page.get_by_role("button", name="Gửi câu hỏi", exact=True).click()
                    assert received.value.status == 202
                    body = received.value.json()
                    current = conversation = body["conversation_id"]
                else:
                    response = client.post(f"/conversations/{current}/runs", json={"question": question})
                    assert response.status_code == 202
                    body = response.json()
                run = poll(client, body["run_id"])
                result = assert_run(client, run, source_id, expected, args.output)
                if index == 1:
                    old_result = result
                    old_bytes = (storage / "results" / f"{result['result_id']}.json").read_bytes()
                if index == 5:
                    assert client.get(f"/results/{old_result['result_id']}").json() == old_result
                    assert (storage / "results" / f"{old_result['result_id']}.json").read_bytes() == old_bytes
                    assert "pending_question" not in client.get(f"/conversations/{pending}").json()["context"]
                if index == 0 and browser_page:
                    browser_page.get_by_role("button", name="Xem kết quả và evidence", exact=True).click(timeout=200000)
                    browser_page.get_by_text("230.00", exact=True).wait_for()
                    browser_page.get_by_text("SQL và bằng chứng", exact=True).click()
                    browser_page.get_by_text(result["artifact_sha256"], exact=True).wait_for()
                    count = len(posts)
                    browser_page.reload()
                    browser_page.get_by_role("button", name="Xem kết quả và evidence", exact=True).wait_for()
                    assert len(posts) == count == 1
                    assert len(client.get(f"/conversations/{current}/runs").json()) == 1
                    browser_page.screenshot(path=str(args.output / "browser.png"), full_page=True)
                # Metadata run chỉ whitelist; không lưu context/prompt/private reasoning.
                (args.output / f"{identifier}.json").write_text(json.dumps({key: run.get(key) for key in
                    ("run_id", "source_id", "status", "result_id", "llm_calls", "usage", "prompt_version")}, indent=2), encoding="utf-8")
                emit({"kind": "case", "id": identifier, "status": "passed", "seconds": round(time.monotonic() - started, 3)})
            except Exception as exc:
                emit({"kind": "case", "id": identifier, "status": "failed", "error_type": type(exc).__name__,
                      "seconds": round(time.monotonic() - started, 3)})
                raise
        assert len(list((storage / "results").glob("*.json"))) == 5
        for identifier, count in ((conversation, 3), (pending, 2), (update_conversation, 1)):
            assert len(client.get(f"/conversations/{identifier}/runs").json()) == count


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--demo", type=Path, required=True)
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--provider", choices=["ollama", "groq"], default="ollama")
    parser.add_argument("--llm-model")
    # TERM từ runner phải unwind ExitStack để đóng browser/API trước khi process kết thúc.
    def interrupted(_signum, _frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, interrupted)
    try:
        main(parser.parse_args())
    except (httpx.TransportError, httpx.HTTPStatusError, ConnectionError, ImportError, StopIteration) as exc:
        print(json.dumps({"error_type": type(exc).__name__, "status": "environment_error"}))
        raise SystemExit(2)
    except Exception as exc:
        print(json.dumps({"error_type": type(exc).__name__, "status": "failed"}))
        raise SystemExit(1)
