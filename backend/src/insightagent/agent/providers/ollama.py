"""Adapter Ollama loopback: chỉ HTTP, budget runtime và xác thực output Pydantic."""
import json
from urllib.parse import urlparse

import httpx

from insightagent.domain.errors import LiveError
from insightagent.agent.ports import ModelOutput, ModelRequest

# Cấu hình sinh cố định; benchmark ghi đúng các giá trị này vào metadata/freeze.
DEFAULT_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen3:4b"
GENERATION_OPTIONS = {"num_ctx": 4096, "num_predict": 768, "temperature": 0}
THINK = False


class OllamaModel:
    """Vận chuyển request đã chuẩn bị; không chọn bảng, ràng buộc tiền tệ hoặc sinh SQL."""
    # Chỉ nhận địa chỉ loopback để cấu hình này không vô tình chuyển prompt lên cloud.
    def __init__(self, base_url: str = DEFAULT_BASE_URL, model: str = DEFAULT_MODEL, *, seed: int | None = None):
        parsed = urlparse(base_url)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"} or parsed.username or parsed.password:
            raise ValueError("Ollama chỉ dùng HTTP loopback, không cloud fallback")
        self.base_url, self.model, self.seed = base_url.rstrip("/"), model, seed
        self.usage: list[dict] = []

    async def generate(self, request: ModelRequest[ModelOutput]) -> ModelOutput:
        """Gửi đúng một lần, không cloud/retry; không ghi prompt hoặc private reasoning."""
        output_type, system, payload, schema = request.output_type, request.system, request.payload, request.schema
        content = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        schema_text = json.dumps(schema, ensure_ascii=False, separators=(",", ":"))
        # `format` ràng buộc decoder nhưng model cũng cần đọc schema trong prompt.
        # Ngân sách tính cả bản schema này, không dựa vào runtime cắt context.
        system_content = system + "\nJSON schema:\n" + schema_text
        # Qwen byte-level tokenizer: UTF-8 bytes là cận trên bảo thủ của số token.
        # Dành chỗ riêng cho chat template và output; không để runtime cắt schema.
        if len((system_content + content).encode()) > 3000:
            raise LiveError("CONTEXT_TOO_LARGE", "Context vượt ngân sách model local; cần câu hỏi/schema gọn hơn")
        body = {"model": self.model, "stream": False, "think": THINK, "format": schema,
                "messages": [{"role": "system", "content": system_content}, {"role": "user", "content": content}],
                "options": dict(GENERATION_OPTIONS), "keep_alive": "5m"}
        if self.seed is not None:
            body["options"]["seed"] = self.seed
        try:
            async with httpx.AsyncClient(timeout=65, trust_env=False) as client:
                response = await client.post(self.base_url + "/api/chat", json=body)
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError):
            raise LiveError("LLM_UNAVAILABLE", "Ollama không phản hồi hợp lệ; kiểm tra model local") from None
        # JSON hợp lệ vẫn có thể là array/null/scalar; không để .get gây lỗi runtime ngoài hợp đồng.
        if not isinstance(data, dict):
            raise LiveError("LLM_INVALID_OUTPUT", "Model trả JSON không đúng hợp đồng")
        # Chỉ lưu số đo runtime/token; nội dung prompt và private reasoning không vào usage.
        self.usage.append({key: data.get(key) for key in ("model", "total_duration", "load_duration", "prompt_eval_count", "eval_count")})
        if data.get("done_reason") == "length":
            raise LiveError("LLM_OUTPUT_LIMIT", "Model hết ngân sách đầu ra")
        try:
            return output_type.model_validate_json(data["message"]["content"])
        except Exception:
            raise LiveError("LLM_INVALID_OUTPUT", "Model trả JSON không đúng hợp đồng") from None
