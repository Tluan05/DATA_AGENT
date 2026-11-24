"""Khởi động MVP local với cấu hình tường minh, không nạp .env/DB thật.

LLM chọn bằng --llm-provider/--llm-model (mặc định theo INSIGHTAGENT_LLM_* nếu đã export, nếu không
là Ollama local). Key cloud đọc từ .secrets/<provider>_api_key qua composition root.
"""
import argparse
import os
from pathlib import Path
import uvicorn
from insightagent.api.app import create_app
from insightagent.bootstrap import model_factory_from_settings
from insightagent.core.paths import workspace_root
from insightagent.core.settings import LLM_PROVIDERS, LLMSettings


if __name__ == "__main__":
    # Buộc chọn nguồn và storage tường minh; API chỉ lắng nghe trên localhost.
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--llm-provider", choices=list(LLM_PROVIDERS),
                        default=os.getenv("INSIGHTAGENT_LLM_PROVIDER", "ollama").strip().lower() or "ollama")
    parser.add_argument("--llm-model", default=os.getenv("INSIGHTAGENT_LLM_MODEL") or None)
    args = parser.parse_args()
    key_file = None if args.llm_provider == "ollama" else workspace_root() / ".secrets" / f"{args.llm_provider}_api_key"
    models = model_factory_from_settings(LLMSettings(args.llm_provider, args.llm_model, key_file))
    uvicorn.run(create_app(args.data_root, sources_config=args.sources, model_factory=models), host="127.0.0.1", port=args.port)
