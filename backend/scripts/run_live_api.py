"""Khởi động MVP local với cấu hình tường minh, không nạp .env/DB thật.

LLM là Groq: model chọn bằng --llm-model (mặc định theo INSIGHTAGENT_LLM_MODEL nếu đã export);
key đọc từ .secrets/groq_api_key qua composition root ở lượt chat đầu tiên.
"""
import argparse
import os
from pathlib import Path
import uvicorn
from insightagent.api.app import create_app
from insightagent.bootstrap import model_factory_from_settings
from insightagent.core.paths import workspace_root
from insightagent.core.settings import LLMSettings


if __name__ == "__main__":
    # Buộc chọn nguồn và storage tường minh; API chỉ lắng nghe trên localhost.
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--llm-model", default=os.getenv("INSIGHTAGENT_LLM_MODEL") or None)
    args = parser.parse_args()
    models = model_factory_from_settings(LLMSettings(args.llm_model, workspace_root() / ".secrets" / "groq_api_key"))
    uvicorn.run(create_app(args.data_root, sources_config=args.sources, model_factory=models), host="127.0.0.1", port=args.port)
