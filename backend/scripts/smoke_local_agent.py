"""Chạy một câu qua LLM local Ollama (model theo .env) + MCP + PostgreSQL thật; lưu evidence ở output riêng."""
import argparse
import asyncio
import json
from pathlib import Path
from uuid import uuid4
from insightagent.bootstrap import create_services, model_factory_from_settings
from insightagent.core.settings import llm_settings_from_env, load_dotenv
from insightagent.services.source_registry import load_sources
from insightagent.agent.workflow import LocalAgent
from insightagent.mcp.client import connect


# Chạy một lượt bằng model/tool thật; từ chối output đã có để giữ nguyên evidence cũ.
async def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    configs = load_sources(args.sources)
    # Bootstrap và đóng pool trước khi process MCP mở catalog của lượt smoke.
    with create_services(args.output, configs=configs):
        pass
    # Chỉ nạp .env để chọn model/địa chỉ Ollama; nguồn/catalog vẫn là output riêng của lượt smoke.
    load_dotenv()
    model = model_factory_from_settings(llm_settings_from_env())()
    async with connect(args.output, sources_config=args.sources) as client:
        result = await LocalAgent(model, client).run(args.question, str(configs[0].source_id), str(uuid4()))
    # Không ghi prompt/private reasoning; evidence lưu bởi service.
    report = {key: result.get(key) for key in ("status", "error", "decision", "answer", "llm_calls", "trace", "prompt_version")}
    report["result_id"] = result.get("result", {}).get("result_id")
    report["usage"] = model.usage
    (args.output / "smoke.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": report["status"], "error": report["error"], "result_id": report["result_id"], "report": str(args.output / "smoke.json")}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--question", default="Doanh thu ghi nhận giả lập tháng 1/2026 bằng GBP là bao nhiêu?")
    asyncio.run(run(parser.parse_args()))
