"""Runner toàn repository: output bất biến, cấu hình test riêng, không tự retry query."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import glob
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import signal
import selectors
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / ".venv/bin/python"
PREFIX = "@@CHECK@@"
STATUSES = {"passed", "failed", "environment_error", "interrupted"}


def clean_environment() -> dict[str, str]:
    """Không cho test kế thừa kết nối/storage thật; bootstrap luôn nhận đường dẫn riêng."""
    return {key: value for key, value in os.environ.items()
            if not key.startswith(("INSIGHTAGENT_", "POSTGRES_", "PG", "OLLAMA_"))
            and key not in {"DATABASE_URL", "API_HOST", "API_PORT", "NODE_OPTIONS", "PYTHONPATH"}}


def llm_defaults() -> dict[str, str]:
    """Đọc riêng INSIGHTAGENT_LLM_PROVIDER/MODEL từ .env để chọn LLM mặc định; bỏ qua mọi khóa khác.

    Runner vẫn chạy test với môi trường sạch; giá trị này chỉ được truyền tường minh qua cờ
    --provider/--llm-model của benchmark và smoke, không đưa cấu hình DB thật vào lượt chạy.
    """
    values = {}
    path = ROOT / ".env"
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, _, value = line.strip().partition("=")
            if key.strip() in {"INSIGHTAGENT_LLM_PROVIDER", "INSIGHTAGENT_LLM_MODEL"}:
                values[key.strip()] = value.split("#", 1)[0].strip().strip("\"'")
    return values


def redact(text: str, secrets: list[str]) -> str:
    """Lọc credentials trước khi ghi log; chỉ runner demo được phép cung cấp secret thử nghiệm."""
    for secret in sorted(secrets, key=len, reverse=True):
        if secret:
            text = text.replace(secret, "[REDACTED]")
    text = re.sub(r"(?i)([a-z][a-z0-9+.-]*://)[^\s/@]+:[^\s/@]+@", r"\1[REDACTED]@", text)
    text = re.sub(r'(?i)((?:password|passwd|token|api_key|secret)[\w]*[\"\x27]?\s*[:=]\s*)[^\s,}]+', r'\1[REDACTED]', text)
    return text


def source_digest() -> str:
    """Khóa bytes code/test/config cần kiểm, không đọc dữ liệu, secret hay output cũ."""
    digest = hashlib.sha256()
    paths = []
    for directory in ("backend/src", "backend/tests", "backend/scripts", "scripts", "evaluation", "frontend/src", "frontend/tests"):
        paths.extend(path for path in (ROOT / directory).rglob("*")
                     if path.is_file() and path.suffix in {".py", ".ts", ".tsx", ".mjs", ".json"})
    paths.extend(ROOT / name for name in ("pyproject.toml", "requirements.txt", "requirements-dev.txt", "frontend/package-lock.json"))
    for path in sorted(paths):
        digest.update(str(path.relative_to(ROOT)).encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def write_json(path: Path, value: dict) -> None:
    """Thay summary nguyên tử; không công bố JSON viết dở khi process bị dừng."""
    temporary = path.with_suffix(".pending")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def stop_process(process: subprocess.Popen) -> None:
    """Dừng cả nhóm con API/MCP/worker; TERM có thời gian cleanup trước KILL."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=5)
    except ProcessLookupError:
        pass


class CheckRun:
    """Ghi tiến độ sau từng bước; mọi lỗi môi trường/gián đoạn đều không thể thành xanh."""
    def __init__(self, output: Path, profile: str, area: str):
        self.output = output.resolve()
        self.output.mkdir(parents=True, exist_ok=False, mode=0o700)
        (self.output / "logs").mkdir()
        (self.output / "evidence").mkdir()
        (self.output / "cases.jsonl").touch()
        self.profile, self.area = profile, area
        self.stages: list[dict] = []
        self.cases: list[dict] = []
        self.secrets: list[str] = []
        self.started = time.monotonic()
        self.final_status = None
        self.save()
        write_json(self.output / "metadata.json", {"profile": profile, "area": area,
            "started_at": datetime.now(timezone.utc).isoformat(), "python": platform.python_version(),
            "platform": platform.system(), "runner_version": 1,
            "implementation_sha256": source_digest(),
            "note": "Test kỹ thuật và model smoke không thay thế nghiệm thu benchmark."})

    def save(self) -> None:
        """Tách số case thực tế khỏi số command/check, không biến build thành testcase."""
        statuses = [stage["status"] for stage in self.stages]
        status = self.final_status or next((item for item in ("interrupted", "environment_error", "failed") if item in statuses), "running")
        write_json(self.output / "summary.json", {"profile": self.profile, "area": self.area,
            "status": status, "seconds": round(time.monotonic() - self.started, 3),
            "case_counts": dict(Counter(case["status"] for case in self.cases)),
            "case_total": len(self.cases), "stages": self.stages})

    def case(self, stage: str, record: dict) -> None:
        """Chỉ nhận trường công khai, append+fsync để giữ case đã hoàn tất khi bị ngắt."""
        value = {key: record.get(key) for key in ("id", "status", "error_type", "seconds")}
        if value["status"] not in STATUSES:
            raise ValueError("Trạng thái case không hợp lệ")
        value["stage"] = stage
        self.cases.append(value)
        with (self.output / "cases.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(value, ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())

    def command(self, name: str, args: list[str], *, timeout: float = 120,
                env: dict | None = None, cwd: Path = ROOT, environment: bool = False) -> bool:
        """Chạy tuần tự trong process group riêng; log đã lọc và event không chứa traceback."""
        started = time.monotonic()
        stage = {"name": name, "status": "running", "case_count": 0, "exit_code": None}
        self.stages.append(stage)
        self.save()
        print(f"[{name}] đang chạy", flush=True)
        process = None
        def consume(line: str, log) -> None:
            # Lọc trước khi ghi ra ổ đĩa; tiến độ case không chờ cả suite kết thúc.
            line = redact(line, self.secrets)
            log.write(line)
            log.flush()
            if line.startswith(PREFIX):
                try:
                    event = json.loads(line[len(PREFIX):])
                    if event.get("kind") == "case":
                        self.case(name, event)
                        stage["case_count"] += 1
                        self.save()
                except (ValueError, TypeError):
                    stage.update(status="failed", error_type="InvalidTestReport")

        with (self.output / "logs" / f"{name}.log").open("w", encoding="utf-8") as log:
            pending = b""
            try:
                process = subprocess.Popen(args, cwd=cwd, env=env or clean_environment(),
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    while selector.get_map():
                        if time.monotonic() - started > timeout:
                            stop_process(process)
                            stage["error_type"] = "DeadlineExceeded"
                            break
                        for key, _ in selector.select(timeout=.2):
                            chunk = os.read(key.fd, 65536)
                            if not chunk:
                                selector.unregister(key.fileobj)
                                continue
                            pending += chunk
                            while b"\n" in pending:
                                line, pending = pending.split(b"\n", 1)
                                consume(line.decode("utf-8", errors="replace") + "\n", log)
                            if len(pending) > 1048576:
                                stage["error_type"] = "LogLineTooLarge"
                                stop_process(process)
                                raise ValueError("LogLineTooLarge")
                if pending:
                    consume(pending.decode("utf-8", errors="replace"), log)
                process.wait(timeout=5)
                stage["exit_code"] = process.returncode
                stage["status"] = ("passed" if process.returncode == 0 and "error_type" not in stage
                                   else "environment_error" if environment or (name in {"model-smoke", "browser"} and process.returncode == 2) else "failed")
            except OSError as exc:
                stage.update(status="environment_error", error_type=type(exc).__name__)
            except KeyboardInterrupt:
                if process:
                    stop_process(process)
                stage.update(status="interrupted", error_type="KeyboardInterrupt")
                raise
            except Exception as exc:
                stage.update(status="failed", error_type=type(exc).__name__)
                raise
            finally:
                if process:
                    # Kể cả process chính đã thoát, dọn các worker còn cùng group giữ pipe.
                    stop_process(process)
                    if process.stdout:
                        process.stdout.close()
                if any(case["status"] != "passed" for case in self.cases if case["stage"] == name) and stage["status"] not in {"interrupted", "environment_error"}:
                    stage["status"] = "failed"
                if name in {"unit", "contracts", "postgres", "frontend-tests", "model-smoke", "browser", "csv-baseline", "mcp-baseline", "benchmark"} and not stage["case_count"] and stage["status"] == "passed":
                    stage.update(status="failed", error_type="MissingTestReport")
                if name in {"model-smoke", "browser"} and stage["status"] == "passed" and stage["case_count"] != 6:
                    stage.update(status="failed", error_type="IncompleteSmokeSuite")
                stage["seconds"] = round(time.monotonic() - started, 3)
                self.save()
        print(f"[{name}] {stage['status']} ({stage['seconds']}s, {stage['case_count']} case)", flush=True)
        return stage["status"] == "passed"


def execute(args: argparse.Namespace, run: CheckRun) -> None:
    """Cô lập demo theo lượt; regression không chạy LLM để tránh chi phí/latency nhiễu."""
    py = str(PYTHON)
    if not run.command("ipc-preflight", [py, "-c",
            "import socket,subprocess; s=socket.socket(); s.bind(('127.0.0.1',0)); s.close(); subprocess.run(['true'],check=True)"], environment=True):
        return
    with tempfile.TemporaryDirectory(prefix="insightagent-checks-") as temporary:
        temp = Path(temporary)
        demos: list[Path] = []
        try:
            if args.profile in {"quick", "regression"}:
                if args.area != "frontend":
                    run.command("unit", [py, "scripts/checks/unittest_report.py", "unit"])
                if args.area != "backend":
                    files = sorted(glob.glob("tests/*.test.tsx", root_dir=ROOT / "frontend"))
                    run.command("frontend-tests", ["node", "--import", "tsx", "--import", "./tests/setup.mjs", "--test",
                        "--test-reporter", "../scripts/checks/node_reporter.mjs", *files], cwd=ROOT / "frontend")
                    run.command("typecheck", ["./node_modules/.bin/tsc", "--noEmit"], cwd=ROOT / "frontend")
                if args.profile == "quick":
                    return
                run.command("contracts", [py, "scripts/checks/unittest_report.py", "contracts"])
                run.command("csv-baseline", [py, "evaluation/run_baseline.py", "--report-events"])
                run.command("mcp-baseline", [py, "evaluation/run_mcp_baseline.py", "--report-events"])
                run.command("dependencies", [py, "-m", "pip", "check"])
                run.command("wheel", [py, "scripts/check_backend_distribution.py"], timeout=240)
                run.command("frontend-build", ["npm", "run", "build"], cwd=ROOT / "frontend")
            if not run.command("docker-preflight", ["docker", "info", "--format", "{{.ServerVersion}}"], environment=True):
                return
            # Che API key cloud khỏi mọi log của lượt chạy, kể cả khi thư viện in lỗi có header.
            provider = getattr(args, "provider", "ollama")
            key_file = ROOT / ".secrets" / f"{provider}_api_key"
            if provider != "ollama" and key_file.is_file():
                run.secrets.append(key_file.read_text(encoding="utf-8").strip())
            for variant in range(3 if args.profile == "benchmark" else 1):
                demo = temp / f"demo-{variant}"
                demos.append(demo)  # Ghi trước init để cleanup cả lượt bootstrap lỗi.
                if not run.command(f"demo-init-{variant}", [py, "backend/scripts/demo_database.py", "init",
                        "--directory", str(demo), "--variant", str(variant)], timeout=120, environment=True):
                    return
                run.secrets.extend(path.read_text(encoding="utf-8").strip() for path in demo.glob("*.secret"))
            if args.profile == "regression":
                env = clean_environment()
                env["INSIGHTAGENT_TEST_SOURCES"] = str(demos[0] / "sources.json")
                run.command("postgres", [py, "scripts/checks/unittest_report.py", "integration"], env=env)
            elif args.profile in {"model-smoke", "browser"}:
                run.command(args.profile, [py, "scripts/checks/live_smoke.py", "--sources", str(demos[0] / "sources.json"),
                    "--output", str(run.output / "evidence/live"), "--demo", str(demos[0]),
                    *(["--browser"] if args.profile == "browser" else []), "--provider", getattr(args, "provider", "ollama"),
                    *(["--llm-model", args.llm_model] if getattr(args, "llm_model", None) else [])], timeout=1500)
            else:
                command = [py, "evaluation/run_live_benchmark.py", "--report-events", "--output", str(run.output / "evidence/benchmark"),
                    "--split", args.split, "--mode", args.mode, "--suite", args.suite, "--provider", getattr(args, "provider", "ollama")]
                if getattr(args, "llm_model", None):
                    command += ["--llm-model", args.llm_model]
                for demo in demos:
                    command += ["--sources", str(demo / "sources.json")]
                if args.limit:
                    command += ["--limit", str(args.limit)]
                if run.command("benchmark", command, timeout=21600):
                    # Exit 0 của evaluator chỉ nghĩa chạy xong; tính đúng/sai phải đọc từng case.
                    metadata = json.loads((run.output / "evidence/benchmark/metadata.json").read_text(encoding="utf-8"))
                    consistent = all(metadata.get(key) is True for key in
                        ("source_consistency_verified", "implementation_consistency_verified", "evaluator_consistency_verified"))
                    if not consistent or not run.cases or any(item["status"] != "passed" for item in run.cases):
                        run.stages[-1]["status"] = "failed"
        finally:
            for index, demo in enumerate(demos):
                if (demo / "demo-state.json").exists():
                    stopped = run.command(f"demo-stop-{index}", [py, "backend/scripts/demo_database.py", "stop", "--directory", str(demo)], environment=True)
                    if not stopped:
                        # Giữ token sở hữu để có thể dọn an toàn sau khi Docker hoạt động lại;
                        # không sao chép password/source config ra khỏi temp.
                        recovery = run.output / "evidence" / f"cleanup-{index}"
                        recovery.mkdir()
                        write_json(recovery / "demo-state.json", json.loads((demo / "demo-state.json").read_text(encoding="utf-8")))


def main() -> int:
    """Một output mới mỗi lượt; không nhận source thật và không ghi đè báo cáo cũ."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=["quick", "regression", "model-smoke", "browser", "benchmark"])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--area", choices=["all", "backend", "frontend"], default="all")
    parser.add_argument("--split", choices=["all", "development", "heldout"], default="all")
    parser.add_argument("--mode", choices=["both", "baseline", "workflow"], default="both")
    parser.add_argument("--suite", choices=["legacy", "release", "coverage"], default="legacy")
    parser.add_argument("--limit", type=int)
    defaults = llm_defaults()
    parser.add_argument("--provider", choices=["ollama", "groq"],
                        default=(defaults.get("INSIGHTAGENT_LLM_PROVIDER") or "ollama").lower(),
                        help="LLM cho benchmark/smoke (mặc định theo .env); API cloud đọc key từ .secrets/<provider>_api_key")
    parser.add_argument("--llm-model", default=defaults.get("INSIGHTAGENT_LLM_MODEL") or None,
                        help="Model của provider (mặc định theo .env)")
    args = parser.parse_args()
    if args.area != "all" and args.profile != "quick":
        parser.error("--area chỉ dành cho quick; regression luôn chạy đầy đủ")
    if args.limit is not None and (args.profile != "benchmark" or args.limit <= 0):
        parser.error("--limit phải dương và chỉ dùng cho benchmark probe")
    output = args.output or ROOT / "outputs/test-runs" / (datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:8])
    # SIGTERM từ CI cũng phải qua finally để ghi interrupted và dọn demo của lượt này.
    def interrupted(_signum, _frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, interrupted)
    run = CheckRun(output, args.profile, args.area)
    metadata_path = run.output / "metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata["benchmark_options"] = ({"split": args.split, "mode": args.mode, "suite": args.suite,
        "limit": args.limit, "full_suite_requested": args.limit is None and args.split == "all",
        "provider": args.provider, "llm_model": args.llm_model}
        if args.profile == "benchmark" else None)
    write_json(metadata_path, metadata)
    try:
        execute(args, run)
    except KeyboardInterrupt:
        run.final_status = "interrupted"
    except Exception as exc:
        # Không dump str(exc) vì driver có thể nhúng cấu hình kết nối trong đó.
        run.stages.append({"name": "runner", "status": "failed", "error_type": type(exc).__name__})
    finally:
        if run.final_status is None:
            run.final_status = next((status for status in ("interrupted", "environment_error", "failed")
                if any(stage["status"] == status for stage in run.stages)), "passed")
        run.save()
    print(f"Báo cáo: {run.output / 'summary.json'}", flush=True)
    return 0 if run.final_status == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
