"""Adapter LLM local qua Ollama (mặc định Qwen3 4B Instruct): chỉ HTTP local, structured output, kiểm Pydantic.

Mọi lượt sinh chạy trên máy: adapter chỉ nhận địa chỉ local (loopback, hoặc `host.docker.internal` khi
API chạy trong container), không có fallback lên cloud. Dữ liệu gửi đi chỉ là câu hỏi, tên bảng/cột và kế
hoạch lượt trước; model không nhận dòng dữ liệu hay kết quả truy vấn. Module không đọc file hay biến môi
trường: cấu hình do composition root (`bootstrap.model_factory_from_settings`) truyền vào.
"""
import json
import time
from urllib.parse import urlparse

import httpx
from jsonschema import ValidationError, validate

from insightagent.domain.errors import LiveError
from insightagent.agent.ports import ModelOutput, ModelRequest

DEFAULT_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen3:4b-instruct"
# Host được phép: chỉ máy local. `host.docker.internal` là máy host khi API chạy trong Docker Compose.
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "host.docker.internal"}
# Cấu hình sinh cố định; benchmark ghi đúng các giá trị này vào metadata. `num_ctx` 8192 vừa GPU 4 GB
# với Qwen3 4B Q4 (KV cache khoảng 1,2 GB); `num_predict` đủ cho QueryPlan nhiều trường.
TEMPERATURE = 0
NUM_CTX = 8192
MAX_OUTPUT_TOKENS = 1024
GENERATION_OPTIONS = {"num_ctx": NUM_CTX, "num_predict": MAX_OUTPUT_TOKENS, "temperature": TEMPERATURE}
# Ngân sách đầu vào (byte UTF-8 của system + schema + payload). Ollama tự cắt prompt dài hơn num_ctx
# mà không báo lỗi, nên chặn trước. Tokenizer byte-level của Qwen cho số token ≤ số byte, nên 7000 byte
# là cận trên an toàn: còn chỗ cho chat template và MAX_OUTPUT_TOKENS trong num_ctx. Đo 25/11/2026:
# request lớn nhất (Olist, 4 bảng) khoảng 3.000 byte ≈ 730 token.
MAX_REQUEST_BYTES = 7000
# Một lượt sinh trên GPU laptop mất vài giây tới vài chục giây (gồm nạp model lần đầu).
REQUEST_TIMEOUT_SECONDS = 120


def grammar_schema(node):
    """Schema tương đương mà bộ chuyển JSON schema → grammar của Ollama ràng buộc được.

    Backend ghim giá trị bằng `enum` đặt cạnh `anyOf` (vd. `metric: {anyOf: [...], enum: ["revenue"]}`).
    Ollama bỏ qua `enum` đứng cạnh `anyOf` nên model sinh được giá trị khác (đo 25/11/2026: `metric: null`
    ở follow-up). Tập giá trị hợp lệ là giao của hai ràng buộc, chính là `enum`, nên thay nút đó bằng `enum`.
    """
    if isinstance(node, list):
        return [grammar_schema(item) for item in node]
    if not isinstance(node, dict):
        return node
    if "anyOf" in node and "enum" in node:
        return {"enum": list(node["enum"])}
    return {key: grammar_schema(value) for key, value in node.items()}


class OllamaModel:
    """Vận chuyển request đã ràng buộc schema tới Ollama local; không chọn bảng hay sinh SQL."""
    provider = "ollama"

    def __init__(self, base_url: str = DEFAULT_BASE_URL, model: str | None = None, *, seed: int | None = None):
        parsed = urlparse(base_url)
        if parsed.scheme != "http" or parsed.hostname not in LOCAL_HOSTS or parsed.username or parsed.password:
            raise ValueError("Ollama chỉ dùng HTTP tới máy local, không có fallback lên cloud")
        self.base_url, self.model, self.seed = base_url.rstrip("/"), model or DEFAULT_MODEL, seed
        self.usage: list[dict] = []

    def __repr__(self) -> str:
        return f"OllamaModel(model={self.model!r})"

    def _body(self, request: ModelRequest) -> dict:
        content = json.dumps(request.payload, ensure_ascii=False, separators=(",", ":"))
        # `format` ràng buộc bộ giải mã theo đúng schema backend đã chuẩn bị (gồm biên cấm như `filters`
        # tối đa 0 phần tử): model 4B hay tự thêm trường thừa (vd. filter `eligible`), ràng buộc cứng loại
        # chúng. Đổi lại, một điều kiện thật mà grammar chưa nhận ra cũng bị bỏ khi giải mã; phần đó do
        # grammar/hợp đồng chặn (cụm nghiệp vụ cố định, lưới an toàn `unbound_literals`), không ở adapter.
        # Model vẫn đọc schema trong prompt để điền đúng nghĩa; ngân sách tính cả bản schema này.
        schema = grammar_schema(request.schema)
        system = request.system + "\nJSON schema:\n" + json.dumps(schema, ensure_ascii=False, separators=(",", ":"))
        if len((system + content).encode()) > MAX_REQUEST_BYTES:
            raise LiveError("CONTEXT_TOO_LARGE", "Context vượt ngân sách model local; cần câu hỏi/schema gọn hơn")
        body = {"model": self.model, "stream": False, "format": schema, "keep_alive": "10m",
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
                "options": dict(GENERATION_OPTIONS)}
        if self.seed is not None:
            body["options"]["seed"] = self.seed
        return body

    async def _post(self, body: dict) -> dict:
        """Gửi đúng một lần: model local không có lỗi tạm thời cần thử lại, lỗi trả mã ổn định."""
        try:
            async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS, trust_env=False) as client:
                response = await client.post(self.base_url + "/api/chat", json=body)
        except httpx.HTTPError:
            raise LiveError("LLM_UNAVAILABLE", "Không kết nối được Ollama local; kiểm tra `ollama serve`") from None
        if response.status_code == 404:
            raise LiveError("LLM_CONFIG", f"Ollama chưa có model {self.model}; chạy `ollama pull {self.model}`")
        if response.status_code != 200:
            raise LiveError("LLM_UNAVAILABLE", "Ollama local không phản hồi hợp lệ")
        try:
            return response.json()
        except ValueError:
            raise LiveError("LLM_INVALID_OUTPUT", "Ollama trả phản hồi không phải JSON") from None

    async def generate(self, request: ModelRequest[ModelOutput]) -> ModelOutput:
        """Một lần sinh có structured output; JSON vẫn được kiểm lại bằng Pydantic."""
        started = time.monotonic()
        data = await self._post(self._body(request))
        # JSON hợp lệ vẫn có thể là array/null/scalar; không để .get gây lỗi runtime ngoài hợp đồng.
        if not isinstance(data, dict):
            raise LiveError("LLM_INVALID_OUTPUT", "Model trả JSON không đúng hợp đồng")
        # Chỉ lưu số đo token/thời gian; nội dung prompt không vào usage.
        self.usage.append({"model": self.model, "provider": self.provider, "prompt_tokens": data.get("prompt_eval_count"),
                           "completion_tokens": data.get("eval_count"), "load_duration": data.get("load_duration"),
                           "total_duration": data.get("total_duration") or int((time.monotonic() - started) * 1e9)})
        if data.get("done_reason") == "length":
            raise LiveError("LLM_OUTPUT_LIMIT", "Model hết ngân sách đầu ra")
        message = data.get("message") if isinstance(data.get("message"), dict) else {}
        try:
            output = json.loads(message.get("content") or "")
        except ValueError:
            raise LiveError("LLM_INVALID_OUTPUT", "Model trả JSON không đúng hợp đồng") from None
        try:
            # Giải mã đã bị ràng buộc theo schema; kiểm lại phòng runtime bỏ qua `format` (vd. bản Ollama cũ).
            validate(output, request.schema)
        except ValidationError:
            raise LiveError("LLM_INVALID_OUTPUT", "Model trả JSON không đúng schema đã ràng buộc") from None
        try:
            return request.output_type.model_validate(output)
        except Exception:
            raise LiveError("LLM_INVALID_OUTPUT", "Model trả JSON không đúng hợp đồng") from None
