"""Khởi động MVP local với cấu hình tường minh, không nạp .env/DB thật.

LLM là Ollama local: model chọn bằng --llm-model (mặc định theo INSIGHTAGENT_LLM_MODEL nếu đã export,
không thì qwen3:4b-instruct), địa chỉ bằng --ollama-url (chỉ máy local). Không có API key hay cloud.
"""
import argparse
import os
from pathlib import Path
import uvicorn
from insightagent.api.app import create_app
from insightagent.bootstrap import model_factory_from_settings
from insightagent.core.settings import LLMSettings


if __name__ == "__main__":
    # Buộc chọn nguồn và storage tường minh; API chỉ lắng nghe trên localhost.
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--llm-model", default=os.getenv("INSIGHTAGENT_LLM_MODEL") or None)
    parser.add_argument("--ollama-url", default=os.getenv("INSIGHTAGENT_OLLAMA_URL") or None)
    args = parser.parse_args()
    models = model_factory_from_settings(LLMSettings(args.llm_model, args.ollama_url))
    uvicorn.run(create_app(args.data_root, sources_config=args.sources, model_factory=models), host="127.0.0.1", port=args.port)
