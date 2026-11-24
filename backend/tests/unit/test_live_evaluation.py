"""Evaluator regression không mở socket, không đọc .env hoặc dùng nguồn thật."""
from tests.helpers.paths import ROOT
from contextlib import asynccontextmanager, contextmanager
import asyncio
from argparse import Namespace
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

sys.path.insert(0, str(ROOT / "evaluation"))
from live_cases import cases
from live_verification import TABLE_COLUMNS, RELATIONSHIPS, fixture_snapshot, verify_source, verify_sources
from run_live_benchmark import evaluate, model_residency, summarize, summarize_cache_latency
from live_scoring import compare_result, score_turn
from insightagent.database.postgres.demo import demo_rows, semantic_contract
from insightagent.database.config import SourceConfig
from insightagent.domain.models import ColumnInfo, RelationInfo, SourceContext, TableInfo
from insightagent.agent.planning import QueryPlan, compile_plan


class FixtureVerificationTests(unittest.TestCase):
    """Bằng chứng variant là dữ liệu/schema, không phải tên file hoặc source ID."""
    def config(self, *, port=5432):
        return SourceConfig(source_id=uuid4(), name="test", host="127.0.0.1", port=port, database="retail_demo",
            user="reader", password_file="/not-read-in-test", tables=list(TABLE_COLUMNS),
            semantic_version="retail-demo-v1", semantics=semantic_contract())

    def context(self, config):
        return SourceContext(source_id=str(config.source_id), schema_revision="a"*64, semantic_version=config.semantic_version,
            semantics=config.semantics,
            tables=[TableInfo(name="retail."+name, columns=[ColumnInfo(name=c, data_type=t, nullable=n) for c, t, n in columns],
                              primary_key=["id"]) for name, columns in TABLE_COLUMNS.items()],
            relationships=[RelationInfo(table="retail."+a, column=b, target_table="retail."+c, target_column=d)
                           for a, b, c, d in RELATIONSHIPS])

    def connection(self, data):
        class Result:
            def __init__(self, rows):
                self.rows = rows
            def fetchall(self):
                return self.rows
        class Connection:
            def execute(self, statement):
                # Chỉ các SELECT bốn bảng cố định mới được verifier phát ra.
                rendered = statement.as_string(None)
                assert rendered.startswith("SELECT ") and " LIMIT " in rendered
                table = next(name for name in TABLE_COLUMNS if f'FROM "retail"."{name}"' in rendered)
                return Result(data[table])
        @contextmanager
        def connector(config):
            yield Connection()
        return connector

    def test_real_numeric_and_timestamp_representations_match_fixture(self):
        config = self.config()
        data = deepcopy(demo_rows(1))
        data["order_lines"] = [(*row[:3], datetime.fromisoformat(row[3]), row[4], row[5].quantize(Decimal("0.01")), row[6])
                               for row in data["order_lines"]]
        with patch("live_verification.read_connection", self.connection(data)), patch("live_verification.inspect_schema", return_value=self.context(config)):
            verified = verify_source(config, 1)
        self.assertEqual(verified["variant"], 1)
        self.assertEqual(verified["row_counts"]["order_lines"], 7)
        self.assertEqual(len(verified["verified_fixture_sha256"]), 64)

    def test_wrong_variant_updated_data_and_schema_fail_before_model(self):
        config = self.config()
        with patch("live_verification.read_connection", self.connection(demo_rows(2))), patch("live_verification.inspect_schema", return_value=self.context(config)):
            with self.assertRaisesRegex(ValueError, "FIXTURE_DATA_MISMATCH"):
                verify_source(config, 0)
        data = demo_rows(0)
        data["customers"].append(("extra", "Khách mới", "North"))
        with patch("live_verification.read_connection", self.connection(data)), patch("live_verification.inspect_schema", return_value=self.context(config)):
            with self.assertRaisesRegex(ValueError, "FIXTURE_DATA_MISMATCH"):
                verify_source(config, 0)
        context = self.context(config)
        context.tables[0].primary_key = []
        with patch("live_verification.read_connection", self.connection(demo_rows(0))), patch("live_verification.inspect_schema", return_value=context):
            with self.assertRaisesRegex(ValueError, "FIXTURE_SCHEMA"):
                verify_source(config, 0)

    def test_fixture_text_and_timezone_types_remain_strict(self):
        data = demo_rows(0)
        data["customers"][0] = (1, "Khách A", "North")
        with self.assertRaisesRegex(ValueError, "FIXTURE_TYPE"):
            fixture_snapshot(data)
        data = demo_rows(0)
        row = data["order_lines"][0]
        data["order_lines"][0] = (*row[:3], "2026-01-05T08:00:00", *row[4:])
        with self.assertRaisesRegex(ValueError, "FIXTURE_TIMEZONE"):
            fixture_snapshot(data)

    def test_duplicate_instance_and_multi_source_config_rejected(self):
        first, second = self.config(), self.config()
        second.host = "localhost"
        with patch("live_verification.load_sources", side_effect=[[first], [second]]), patch("live_verification.verify_source") as verifier:
            with self.assertRaisesRegex(ValueError, "FIXTURE_DUPLICATE_SOURCE"):
                verify_sources({0: Path("a"), 1: Path("b")})
            verifier.assert_not_called()
        with patch("live_verification.load_sources", return_value=[first, second]):
            with self.assertRaisesRegex(ValueError, "FIXTURE_REGISTRY"):
                verify_sources({0: Path("a")})

    def test_compiled_quoted_aliases_and_count_roles_match_oracle(self):
        # Kiểm đúng SQL do compiler thật phát ra, không sao chép serializer của compiler.
        config = self.config()
        context = self.context(config)
        plans = [
            ("basic-0", QueryPlan(status="ready", metric="row_count", table="retail.customers")),
            ("basic-9", QueryPlan(status="ready", metric="row_count", table="retail.order_lines",
                                 count_distinct="retail.order_lines.currency")),
            ("join-1", QueryPlan(status="ready", metric="revenue", table="retail.order_lines", currency="GBP",
                                group_by=["retail.products.category"])),
            ("join-2", QueryPlan(status="ready", metric="quantity", table="retail.order_lines", currency="GBP",
                                group_by=["retail.products.id"])),
            ("join-3", QueryPlan(status="ready", metric="order_count", table="retail.orders",
                                group_by=["retail.orders.customer_id"])),
        ]
        from live_cases import expected
        for family, plan in plans:
            with self.subTest(family=family):
                case = next(case for case in cases() if case["family"] == family)
                gold = expected(case)
                compiled, _ = compile_plan(plan, context)
                names = [column.rsplit(".", 1)[-1] for column in plan.group_by] + ["value"]
                result = {"sql": compiled, "columns": names, "column_types": ["25"]*len(plan.group_by) + ["1700" if plan.metric == "revenue" else "20"],
                          "rows": [dict(zip(names, row)) for row in gold["rows"]], "truncated": False}
                self.assertTrue(compare_result(result, gold)[0], compiled)


class EvaluationSummaryTests(unittest.TestCase):
    def test_nullable_error_decision_and_trace_do_not_crash_scoring(self):
        outcome = {"status": "failed", "error": None, "trace": None, "decision": None}
        self.assertFalse(score_turn(outcome, {"status": "unsupported"})["correct"])

    def test_source_mismatch_stops_before_any_model_http_request(self):
        # Không đọc config/nguồn thật; chứng minh preflight đứng trước truy cập Ollama.
        with TemporaryDirectory() as directory:
            args = Namespace(output=Path(directory) / "new-report", sources=[Path("v0"), Path("v1"), Path("v2")])
            with patch("run_live_benchmark.verify_sources", side_effect=ValueError("FIXTURE_DATA_MISMATCH")), patch("run_live_benchmark.httpx.AsyncClient") as http:
                with self.assertRaisesRegex(ValueError, "FIXTURE_DATA_MISMATCH"):
                    asyncio.run(evaluate(args))
                http.assert_not_called()

    def test_missing_followup_turn_stays_in_expected_denominator(self):
        case = next(item for item in cases() if item["family"] == "followup-0")
        score = {"correct": False, "execution_status": "succeeded", "answer_correct": False, "classification_correct": None,
                 "failure_kind": "answer_values"}
        record = {**case, "mode": "workflow", "correct": False, "seconds": 1,
                  "turns": [{"score": score}], "cache_observation": "resident", "usage": [{"load_duration": 5}]}
        summary = summarize([record])[0]
        self.assertEqual((summary["expected_turns"], summary["attempted_turns"]), (2, 1))
        self.assertEqual(summary["expected_answerable_turns"], 2)
        self.assertEqual(summary["execution_succeeded_turns"], 1)
        self.assertEqual(summary["answer_correct_turns"], 0)
        cold = {**record, "cache_observation": "not_resident", "cold_start_requested": True, "seconds": 4}
        groups = summarize_cache_latency([record, cold])
        self.assertEqual(len(groups), 2)
        self.assertEqual({group["p50_seconds"] for group in groups}, {1, 4})


class RuntimeObservationTests(unittest.IsolatedAsyncioTestCase):
    """Quan sát VRAM phải có nguồn runtime và không được ghi metadata ngoài whitelist."""
    async def observe(self, models, *, cold=False):
        response = Mock()
        response.json.return_value = {"models": models}
        client = AsyncMock()
        client.get.return_value = response
        client.post.return_value = response
        manager = AsyncMock()
        manager.__aenter__.return_value = client
        with patch("run_live_benchmark.httpx.AsyncClient", return_value=manager):
            result = await model_residency(cold_start=cold)
        return result, client

    async def test_only_whitelisted_hardware_fields_are_recorded(self):
        result, client = await self.observe([{"name": "qwen3:4b", "size": 100, "size_vram": 60, "context_length": 4096,
                                             "details": {"private": "must-not-copy"}, "path": "/not-published"}])
        self.assertEqual(result["runtime_hardware"]["api_ps"], {"size": 100, "size_vram": 60, "context_length": 4096})
        self.assertTrue(result["runtime_hardware"]["gpu_memory_reported"])
        self.assertFalse(result["runtime_hardware"]["cpu_only_verified"])
        self.assertNotIn("must-not-copy", str(result))
        client.post.assert_not_called()

    async def test_unloaded_or_zero_vram_does_not_prove_cpu_only(self):
        result, client = await self.observe([], cold=True)
        self.assertIsNone(result["runtime_hardware"]["gpu_memory_reported"])
        self.assertFalse(result["runtime_hardware"]["cpu_only_verified"])
        client.post.assert_awaited_once()
        result, _ = await self.observe([{"name": "qwen3:4b", "size_vram": 0}])
        self.assertFalse(result["runtime_hardware"]["gpu_memory_reported"])
        self.assertFalse(result["runtime_hardware"]["cpu_only_verified"])

    async def test_fake_benchmark_writes_freeze_scores_and_runtime_without_network(self):
        # Thử toàn runner bằng adapters giả; không chạm .env, DB, model hoặc artifact cũ.
        config = FixtureVerificationTests().config()
        response_tags, response_version = Mock(), Mock()
        response_tags.json.return_value = {"models": [{"name": "qwen3:4b", "digest": "test-digest"}]}
        response_version.json.return_value = {"version": "test-runtime"}
        http = AsyncMock()
        http.get.side_effect = [response_tags, response_version]
        manager = AsyncMock()
        manager.__aenter__.return_value = http
        @asynccontextmanager
        async def fake_connect(*args, **kwargs):
            yield Mock()
        outcome = {"status": "succeeded", "error": None, "decision": {"status": "ready"}, "confirmed": {},
                   "llm_calls": 2, "result": {"result_id": "fake-result", "sql": "SELECT COUNT(*) AS value FROM retail.customers",
                   "columns": ["value"], "column_types": ["20"], "rows": [{"value": 3}], "truncated": False}}
        model = Mock(usage=[{"load_duration": 1}])
        agent = Mock()
        agent.run = AsyncMock(return_value=outcome)
        with TemporaryDirectory() as directory:
            args = Namespace(output=Path(directory) / "new-report", sources=[Path("v0"), Path("v1"), Path("v2")],
                suite="legacy", seed=0, cold_start=False, split="development", family=None, limit=1, shuffle=False, repeat=1, mode="workflow")
            with patch("run_live_benchmark.verify_sources", return_value=({i: config for i in range(3)}, [])), \
                 patch("run_live_benchmark.verify_source", return_value={"verified": True}), \
                 patch("run_live_benchmark.httpx.AsyncClient", return_value=manager), \
                 patch("run_live_benchmark.create_services"), \
                 patch("run_live_benchmark.OllamaModel", return_value=model), \
                 patch("run_live_benchmark.LocalAgent", return_value=agent), \
                 patch("run_live_benchmark.connect", fake_connect), \
                 patch("run_live_benchmark.code_digest", return_value="locked-hash"), \
                 patch("run_live_benchmark.model_residency", new=AsyncMock(return_value={"runtime_hardware": {"cpu_only_verified": False}})), \
                 patch("builtins.print"):
                await evaluate(args)
            metadata = json.loads((args.output / "metadata.json").read_text())
            freeze_bytes = (args.output / "freeze.json").read_bytes()
            self.assertEqual(metadata["freeze_sha256"], hashlib.sha256(freeze_bytes).hexdigest())
            self.assertTrue(json.loads(freeze_bytes)["locked_before_inference"])
            self.assertFalse(metadata["heldout_blind"])
            self.assertTrue(metadata["source_consistency_verified"])
            self.assertTrue(metadata["implementation_consistency_verified"])
            record = json.loads((args.output / "cases.jsonl").read_text())
            self.assertTrue(record["correct"])
            self.assertTrue(record["turns"][0]["score"]["answer_correct"])
            self.assertFalse(record["runtime_after_case"]["runtime_hardware"]["cpu_only_verified"])
