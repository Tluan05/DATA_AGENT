"""Đánh giá model local thật, không đưa ground truth vào Agent/context."""
import argparse
import asyncio
from collections import Counter, defaultdict
import json
import hashlib
import math
from pathlib import Path
import platform
import random
import statistics
import sys
import time
from uuid import uuid4
import httpx
from insightagent.bootstrap import create_services, model_factory_from_settings
from insightagent.core.settings import LLM_PROVIDERS, LLMSettings
from insightagent.agent.providers.openai_compatible import MAX_OUTPUT_TOKENS
from insightagent.agent.workflow import LocalAgent
from insightagent.agent.providers.ollama import DEFAULT_BASE_URL, DEFAULT_MODEL, GENERATION_OPTIONS, THINK, OllamaModel
from insightagent.agent.prompts import PROMPT_VERSION
from insightagent.mcp.client import connect
from live_cases import cases, expected_turns
from live_scoring import score_turn
from live_metrics import format_metrics, quality_metrics
from live_verification import verify_source, verify_sources
import release_cases
import coverage_cases

# v3: thêm đáp án `no_query` (câu hỏi hệ thống/injection) và metrics.json (độ phủ, độ chính xác...).
EVALUATOR_VERSION = "retail-evaluator-v3"


def validate_limit(value: int | None) -> int | None:
    """Probe phải giới hạn dương; 0/số âm không được vô tình chạy toàn bộ suite."""
    if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value <= 0):
        raise ValueError("limit phải là số nguyên lớn hơn 0")
    return value


def positive_limit(value: str) -> int:
    """Đổi lỗi CLI thành argparse trước khi tạo output hoặc đọc cấu hình nguồn."""
    try:
        parsed = int(value)
        validate_limit(parsed)
        return parsed
    except ValueError as exc:
        raise argparse.ArgumentTypeError("limit phải là số nguyên lớn hơn 0") from exc


def suite_contract(name: str):
    """Tách suite lịch sử khỏi challenge mới; không lấy oracle làm context cho model."""
    if name == "legacy":
        module = sys.modules[cases.__module__]
        return cases(), expected_turns, Path(module.__file__), {
            "name": "legacy", "version": "retail-legacy-60",
            "kind": "historical", "blind": False, "development_use_allowed": True,
            "reason": "Các họ heldout lịch sử đã được xem khi phát triển; không phải tập mù mới.",
        }
    if name == "release":
        return release_cases.cases(), release_cases.expected_turns, Path(release_cases.__file__), {
            "name": "release", "version": release_cases.SUITE_VERSION, **release_cases.EXPOSURE,
        }
    if name == "coverage":
        return coverage_cases.cases(), coverage_cases.expected_turns, Path(coverage_cases.__file__), {
            "name": "coverage", "version": coverage_cases.SUITE_VERSION, **coverage_cases.EXPOSURE,
        }
    raise ValueError("Suite đánh giá chưa được đăng ký")


def code_digest(directory: Path) -> str:
    """Băm cả đường dẫn tương đối và bytes để phân biệt bản evaluator/implementation."""
    paths = sorted(directory.rglob("*.py"))
    if not directory.is_dir() or not paths:
        # Đổi layout không được biến một source tree mất thành hash của chuỗi rỗng.
        raise ValueError("BENCHMARK_SOURCE_MISSING: Không tìm thấy mã nguồn để khóa phiên bản")
    digest = hashlib.sha256()
    for path in paths:
        if "__pycache__" in path.parts:
            continue
        content = path.read_bytes()
        digest.update(str(path.relative_to(directory)).encode() + b"\0")
        digest.update(str(len(content)).encode() + b"\0" + content)
    return digest.hexdigest()


def verify_code_freeze(project: Path, metadata: dict) -> dict:
    """Không chấp nhận benchmark trộn các phiên bản code/evaluator khi đang chạy."""
    return {"implementation_consistency_verified": code_digest(project / "backend/src/insightagent") == metadata["implementation_sha256"],
            "evaluator_consistency_verified": code_digest(project / "evaluation") == metadata["evaluator_sha256"]}


async def model_residency(*, cold_start: bool) -> dict:
    """Ghi quan sát cache trước case; không suy cold/warm chỉ từ latency."""
    async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
        if cold_start:
            response = await client.post(DEFAULT_BASE_URL + "/api/generate",
                                         json={"model": DEFAULT_MODEL, "keep_alive": 0})
            response.raise_for_status()
        response = await client.get(DEFAULT_BASE_URL + "/api/ps")
        response.raise_for_status()
        entry = next((item for item in response.json().get("models", []) if item.get("name") == DEFAULT_MODEL), None)
        loaded = entry is not None
        # Chỉ lưu số đo whitelist từ runtime, không dump config/model metadata toàn bộ.
        hardware = {field: entry.get(field) if entry else None for field in ("size", "size_vram", "context_length")}
    return {"cold_start_requested": cold_start, "resident_before_case": loaded,
            "cache_observation": "resident" if loaded else "not_resident",
            "runtime_hardware": {"api_ps": hardware,
                                 "gpu_memory_reported": (hardware["size_vram"] > 0 if isinstance(hardware["size_vram"], (int, float)) else None),
                                 "cpu_only_verified": False}}


def latency_percentiles(items: list[dict]) -> dict:
    """p50 và p95 (nearest-rank) của thời gian từng case trong một nhóm."""
    times = sorted(item["seconds"] for item in items)
    return {"p50_seconds": statistics.median(times), "p95_seconds": times[math.ceil(len(times)*.95)-1]}


def summarize(records: list[dict], oracle=expected_turns) -> list[dict]:
    """Đếm case và lượt riêng; execution rate không được ghi như answer accuracy."""
    groups = defaultdict(list)
    for record in records:
        groups[(record["mode"], record["split"], record["group"])].append(record)
    summary = []
    for key, items in groups.items():
        turns = [turn["score"] for item in items for turn in item.get("turns", [])]
        expected = [gold for item in items for gold in oracle(item)]
        summary.append({"mode": key[0], "split": key[1], "group": key[2],
                        "correct": sum(item["correct"] for item in items), "total": len(items),
                        "expected_turns": sum(len(item["questions"]) for item in items), "attempted_turns": len(turns),
                        "correct_turns": sum(turn["correct"] for turn in turns),
                        "execution_succeeded_turns": sum(turn["execution_status"] == "succeeded" for turn in turns),
                        "execution_unknown_turns": sum(turn["execution_status"] == "unknown" for turn in turns),
                        "expected_answerable_turns": sum(gold["status"] == "answerable" for gold in expected),
                        "attempted_answerable_turns": sum(turn["answer_correct"] is not None for turn in turns),
                        "answer_correct_turns": sum(turn["answer_correct"] is True for turn in turns),
                        "expected_classification_turns": sum(gold["status"] != "answerable" for gold in expected),
                        "attempted_classification_turns": sum(turn["classification_correct"] is not None for turn in turns),
                        "classification_correct_turns": sum(turn["classification_correct"] is True for turn in turns),
                        "failure_kinds": dict(Counter(turn["failure_kind"] for turn in turns if turn["failure_kind"])),
                        "llm_calls": sum(turn.get("llm_calls") or 0 for item in items for turn in item.get("turns", [])),
                        **latency_percentiles(items)})
    return summary


def summarize_cache_latency(records: list[dict]) -> list[dict]:
    """Tách số đo theo cache quan sát và yêu cầu unload; không trộn cold với warm."""
    groups = defaultdict(list)
    for record in records:
        groups[(record["mode"], record.get("cold_start_requested", False), record.get("cache_observation", "unknown"))].append(record)
    summary = []
    for (mode, cold_start, observation), items in groups.items():
        summary.append({"mode": mode, "cold_start_requested": cold_start, "cache_observation": observation,
                        "cases": len(items), **latency_percentiles(items),
                        "load_duration_ns": sum(usage.get("load_duration") or 0 for item in items for usage in item.get("usage", []))})
    return summary


# Chạy tuần tự trên ba nguồn demo tường minh, lưu riêng catalog/evidence từng case.
# Ghi metadata để truy lại cấu hình; đây là benchmark model thật, không phải regression test.
async def evaluate(args):
    case_limit = validate_limit(getattr(args, "limit", None))
    args.output.mkdir(parents=True, exist_ok=False)
    suite, oracle, suite_path, exposure = suite_contract(getattr(args, "suite", "legacy"))
    paths = {index: path for index, path in enumerate(args.sources)}
    required = {case["variant"] for case in suite}
    if set(paths) != required:
        raise ValueError("Cần ba --sources theo thứ tự variant 0,1,2")
    # Phải khớp dữ liệu/schema thật trước bất kỳ lời gọi model, không chỉ ghi manifest dự kiến.
    configs, verified = verify_sources(paths)
    project = Path(__file__).resolve().parents[1]
    provider = getattr(args, "provider", "ollama")
    if provider == "ollama":
        # Ghi digest/runtime thực tế của Ollama; không chuyển sang model hay endpoint dự phòng.
        async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
            tags = (await client.get(DEFAULT_BASE_URL + "/api/tags")).json()
            version = (await client.get(DEFAULT_BASE_URL + "/api/version")).json()
        model_info = next(item for item in tags["models"] if item["name"] == DEFAULT_MODEL)
        model_name, model_digest, runtime = DEFAULT_MODEL, model_info["digest"], version
        config = {**GENERATION_OPTIONS, "think": THINK, "seed": args.seed}
        make_model = lambda: OllamaModel(seed=args.seed)
    else:
        # API cloud: key đọc từ .secrets/<provider>_api_key qua composition root; không ghi key vào metadata.
        make_model = model_factory_from_settings(
            LLMSettings(provider, getattr(args, "llm_model", None), project / ".secrets" / f"{provider}_api_key"), seed=args.seed)
        sample = make_model()
        model_name, model_digest, runtime = sample.model, None, {"provider": provider, "endpoint": sample.base_url}
        config = {"temperature": 0, "max_output_tokens": MAX_OUTPUT_TOKENS, "strict_schema": True, "seed": args.seed}
    # Model/config lấy từ chính provider để metadata/freeze không lệch cấu hình chạy thật.
    metadata = {"provider": provider, "model": model_name, "digest": model_digest, "runtime": runtime, "prompt_version": PROMPT_VERSION,
                "evaluator_version": EVALUATOR_VERSION,
                "config": config,
                "source_verification_before": verified, "split_policy": "family-disjoint", "started_at": time.time(),
                "suite": exposure, "suite_sha256": hashlib.sha256(suite_path.read_bytes()).hexdigest(),
                "heldout_blind": exposure["blind"], "heldout_note": exposure["reason"],
                "python": sys.version.split()[0], "platform": platform.platform(), "cold_start_each_case": args.cold_start}
    metadata["runtime_hardware_evidence"] = {"endpoint": "local Ollama /api/ps", "fields": ["size", "size_vram", "context_length"],
                                             "cpu_only_verified": False,
                                             "interpretation": "size_vram > 0 chứng minh runtime báo bộ nhớ GPU; không coi benchmark này là đo CPU-only."}
    metadata["implementation_sha256"] = code_digest(project / "backend/src/insightagent")
    metadata["evaluator_sha256"] = code_digest(project / "evaluation")
    records = []
    selected = [case for case in suite if args.split == "all" or case["split"] == args.split]
    if args.family:
        unknown = set(args.family) - {case["family"] for case in selected}
        if unknown:
            raise ValueError("Họ câu hỏi không thuộc tập đã chọn: " + ", ".join(sorted(unknown)))
        selected = [case for case in selected if case["family"] in args.family]
    if case_limit is not None:
        selected = selected[:case_limit]
    if not selected:
        raise ValueError("Không có case thuộc cấu hình đã chọn")
    if args.shuffle:
        random.Random(args.seed).shuffle(selected)
    # Repeat tạo lượt độc lập cho cùng case; context chỉ được giữ giữa các câu trong một case.
    selected = [{**case, "repeat": repeat} for repeat in range(args.repeat) for case in selected]
    metadata["selection"] = {"split": args.split, "families": args.family, "limit": args.limit,
                             "repeat": args.repeat, "shuffle": args.shuffle, "case_count_per_mode": len(selected),
                             "case_order": [f"{case['id']}-r{case['repeat']}" for case in selected]}
    # Freeze được ghi trước inference, không sửa sau khi xem report. Nó khóa phiên bản,
    # không chứng minh nội dung chưa từng được biết và không biến challenge thành tập mù.
    freeze = {key: metadata[key] for key in ("implementation_sha256", "evaluator_sha256", "suite_sha256", "prompt_version", "config", "suite", "selection")}
    freeze.update({"locked_before_inference": True, "created_at": time.time(), "model_digest": model_digest, "provider": provider})
    freeze_bytes = json.dumps(freeze, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    with (args.output / "freeze.json").open("xb") as stream:
        stream.write(freeze_bytes)
    metadata["freeze_sha256"] = hashlib.sha256(freeze_bytes).hexdigest()
    (args.output / "metadata.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    modes = ["baseline", "workflow"] if args.mode == "both" else [args.mode]
    for mode in modes:
        for case in selected:
            suffix = f"-r{case['repeat']}" if args.repeat > 1 else ""
            output = args.output / mode / (case["id"] + suffix)
            output.mkdir(parents=True)
            config = configs[case["variant"]]
            with create_services(output, configs=[config]):
                pass
            model = make_model()
            previous = {}
            turns = []
            started = time.monotonic()
            record = {**case, "mode": mode, "correct": False, "turns": turns}
            try:
                if not all(verify_code_freeze(project, metadata).values()):
                    raise ValueError("BENCHMARK_CODE_CHANGED: implementation/evaluator đã đổi sau freeze")
                # Phát hiện batch/update giữa benchmark; không chạy model trên nguồn lệch oracle.
                record["fixture_verification"] = verify_source(config, case["variant"])
                if provider == "ollama":
                    record.update(await model_residency(cold_start=args.cold_start))
                else:
                    record.update({"cold_start_requested": False, "resident_before_case": None, "cache_observation": "remote"})
                async with connect(output, sources_config=paths[case["variant"]]) as client:
                    for index, question in enumerate(case["questions"]):
                        turn_started = time.monotonic()
                        outcome = await LocalAgent(model, client, baseline=mode == "baseline").run(question, str(config.source_id), str(uuid4()), previous)
                        # Chỉ lấy oracle sau Agent.run; không đưa gold vào payload/context.
                        gold = oracle(case)[index]
                        result = outcome.get("result")
                        turn = {key: outcome.get(key) for key in ("status", "intent", "decision", "error", "trace", "llm_calls")}
                        turn.update({"turn_index": index, "expected": gold, "score": score_turn(outcome, gold),
                                     "result_id": result.get("result_id") if result else None,
                                     "seconds": round(time.monotonic()-turn_started, 3)})
                        turns.append(turn)
                        if outcome.get("result"):
                            previous = outcome["confirmed"]
                        elif len(case["questions"]) > 1:
                            break
                record["correct"] = len(turns) == len(case["questions"]) and all(turn["score"]["correct"] for turn in turns)
                record["result_id"] = turns[-1]["result_id"] if turns else None
            except Exception as exc:
                # Không ghi str(exc) vì lỗi driver/config có thể chứa thông tin kết nối.
                record["error_type"] = type(exc).__name__
            record["usage"] = model.usage
            if model.usage and provider == "ollama":
                # Cold case có thể chưa load ở quan sát đầu; đọc lại sau inference để có VRAM thực báo.
                # Lỗi quan sát phụ không làm đổi đáp án đã chấm hoặc gửi lại query.
                try:
                    record["runtime_after_case"] = await model_residency(cold_start=False)
                except Exception as exc:
                    record["runtime_after_case"] = {"observation_error_type": type(exc).__name__}
            record["seconds"] = round(time.monotonic()-started, 3)
            records.append(record)
            # Ghi nối ngay sau mỗi case để giữ kết quả đã chạy nếu benchmark bị gián đoạn.
            with (args.output / "cases.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
            if getattr(args, "report_events", False):
                # Metadata tiến độ không chứa oracle/prompt; báo cáo chi tiết vẫn giữ riêng.
                print("@@CHECK@@" + json.dumps({"kind": "case", "id": f"{mode}:{case['id']}",
                    "status": "passed" if record["correct"] else "failed", "seconds": record["seconds"]}), flush=True)
            print(f"{mode} {case['id']} {'PASS' if record['correct'] else 'FAIL'} {record['seconds']}s", flush=True)
    # So snapshot cuối để đánh dấu cả benchmark không hợp lệ nếu nguồn đã bị thay ngoài luồng.
    try:
        metadata["source_verification_after"] = [verify_source(config, variant) for variant, config in configs.items()]
        metadata["source_consistency_verified"] = True
    except Exception as exc:
        metadata["source_consistency_verified"] = False
        metadata["source_verification_error_type"] = type(exc).__name__
    metadata["finished_at"] = time.time()
    metadata.update(verify_code_freeze(project, metadata))
    (args.output / "metadata.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    summary = summarize(records, oracle)
    for item in summary:
        item["source_consistency_verified"] = metadata["source_consistency_verified"]
        item.update({key: metadata[key] for key in ("implementation_consistency_verified", "evaluator_consistency_verified")})
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (args.output / "latency_by_cache.json").write_text(json.dumps(summarize_cache_latency(records), indent=2), encoding="utf-8")
    # Chỉ số tổng hợp theo lượt (độ phủ, độ chính xác, hỏi lại thừa...) kèm khoảng tin cậy.
    metrics = quality_metrics(records, oracle)
    (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    print(format_metrics(metrics), flush=True)
    print(f"Báo cáo: {args.output / 'summary.json'}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--report-events", action="store_true", help="Phát tiến độ có cấu trúc cho runner")
    parser.add_argument("--sources", action="append", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--split", choices=["all", "development", "heldout"], default="all")
    parser.add_argument("--mode", choices=["both", "baseline", "workflow"], default="both")
    parser.add_argument("--suite", choices=["legacy", "release", "coverage"], default="legacy",
                        help="60 case lịch sử, 20 challenge phát hành, hoặc 52 case đo độ phủ (hỏi tự nhiên, hệ thống, injection)")
    parser.add_argument("--limit", type=positive_limit)
    parser.add_argument("--provider", choices=list(LLM_PROVIDERS), default="ollama",
                        help="Ollama local (mặc định) hoặc API cloud; key đọc từ .secrets/<provider>_api_key")
    parser.add_argument("--llm-model", help="Model của provider; bỏ trống để dùng model mặc định")
    parser.add_argument("--family", action="append", help="Probe theo họ câu hỏi; không thay thế đánh giá đầy đủ")
    parser.add_argument("--repeat", type=int, choices=range(1, 6), default=1)
    parser.add_argument("--seed", type=int, default=0, help="Seed gửi Ollama và dùng cho thứ tự case")
    parser.add_argument("--shuffle", action="store_true", help="Xáo thứ tự có seed, giữ cùng thứ tự giữa hai mode")
    parser.add_argument("--cold-start", action="store_true", help="Unload qwen3:4b trước từng case để đo cold start riêng")
    asyncio.run(evaluate(parser.parse_args()))
