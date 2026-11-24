"""Adapter LLM cloud tương thích OpenAI (Groq): chỉ HTTP, structured output strict, kiểm Pydantic.

Chỉ dùng khi cấu hình chọn tường minh (`INSIGHTAGENT_LLM_PROVIDER`); không có fallback tự động
giữa các nhà cung cấp. Dữ liệu gửi đi chỉ là câu hỏi, tên bảng/cột và kế hoạch lượt trước;
model không bao giờ nhận dòng dữ liệu hay kết quả truy vấn. API key do composition root đọc
từ file secret rồi truyền vào constructor; module này không đọc file hay biến môi trường.
"""
import asyncio
import json
import time

import httpx

from insightagent.domain.errors import LiveError
from insightagent.agent.ports import ModelOutput, ModelRequest

# Endpoint cố định theo nhà cung cấp; không nhận base URL tùy ý để prompt không bị gửi nhầm chỗ.
PROVIDERS = {
    "groq": {"base_url": "https://api.groq.com/openai/v1", "default_model": "openai/gpt-oss-20b"},
}
# Gemini đã thử và loại bỏ ngày 25/11/2026: hạn mức token miễn phí quá thấp, hay quá tải (503).
# Lỗi tạm thời (quá tải, giới hạn tần suất) được thử lại có giới hạn. Gọi model không có tác dụng
# phụ như `execute_source_sql`, nên thử lại không thể tạo evidence trùng.
TRANSIENT_STATUS = {429, 500, 502, 503, 504}
# Chờ tối đa theo `retry-after` của nhà cung cấp (giới hạn token/phút của gói miễn phí); quá mức
# này thì báo LLM_RATE_LIMITED thay vì chiếm hết deadline của run.
MAX_RETRY_AFTER_SECONDS = 20.0
MAX_OUTPUT_TOKENS = 2048
# Ngân sách payload gửi đi (byte UTF-8 của system + payload); chặn context phình bất thường.
MAX_REQUEST_BYTES = 12000


def strict_schema(node):
    """Chuyển JSON schema sang dạng strict mode yêu cầu: mọi object liệt kê đủ `required`.

    Field tùy chọn của Pydantic (vd. `PlanFilter.value: str | None`) đã cho phép `null` trong
    schema, nên đưa vào `required` không đổi tập giá trị hợp lệ; model chỉ phải ghi rõ `null`.
    """
    if isinstance(node, list):
        return [strict_schema(item) for item in node]
    if not isinstance(node, dict):
        return node
    node = {key: strict_schema(value) for key, value in node.items()}
    if "properties" in node:
        node["required"] = list(node["properties"])
        node["additionalProperties"] = False
    return node


class OpenAICompatibleModel:
    """Vận chuyển request đã ràng buộc schema tới Groq; không chọn bảng hay sinh SQL."""

    def __init__(self, provider: str, api_key: str, model: str | None = None, *,
                 seed: int | None = None, max_attempts: int = 4, backoff_seconds: float = 1.0):
        if provider not in PROVIDERS:
            raise ValueError("Nhà cung cấp LLM chưa được hỗ trợ")
        if not api_key or any(character.isspace() for character in api_key):
            raise ValueError("API key rỗng hoặc sai định dạng")
        if not 1 <= max_attempts <= 5:
            raise ValueError("max_attempts phải từ 1 đến 5")
        self.provider = provider
        self.model = model or PROVIDERS[provider]["default_model"]
        self.base_url = PROVIDERS[provider]["base_url"]
        self.seed, self.max_attempts, self.backoff_seconds = seed, max_attempts, backoff_seconds
        self._api_key = api_key
        self.usage: list[dict] = []

    def __repr__(self) -> str:
        # Không bao giờ đưa key vào log/traceback.
        return f"OpenAICompatibleModel(provider={self.provider!r}, model={self.model!r})"

    def _body(self, request: ModelRequest) -> dict:
        content = json.dumps(request.payload, ensure_ascii=False, separators=(",", ":"))
        if len((request.system + content).encode()) > MAX_REQUEST_BYTES:
            raise LiveError("CONTEXT_TOO_LARGE", "Context vượt ngân sách gửi model; cần câu hỏi/schema gọn hơn")
        body = {"model": self.model, "temperature": 0, "max_completion_tokens": MAX_OUTPUT_TOKENS,
                "messages": [{"role": "system", "content": request.system}, {"role": "user", "content": content}],
                "response_format": {"type": "json_schema", "json_schema": {
                    "name": request.output_type.__name__, "strict": True, "schema": strict_schema(request.schema)}}}
        if self.seed is not None:
            body["seed"] = self.seed
        if self.provider == "groq" and self.model.startswith("openai/gpt-oss"):
            # Suy luận ngắn và không trả phần suy luận: trace/usage không được chứa private reasoning.
            body.update(reasoning_effort="low", include_reasoning=False)
        return body

    @staticmethod
    def _error_code(response) -> str | None:
        """Chỉ đọc mã lỗi máy (vd. `json_validate_failed`); không giữ message vì có thể chứa prompt."""
        try:
            body = response.json()
        except ValueError:
            return None
        error = body.get("error") if isinstance(body, dict) else None
        return error.get("code") if isinstance(error, dict) and isinstance(error.get("code"), str) else None

    def _wait_seconds(self, response, attempt: int) -> float | None:
        """Thời gian chờ trước lần thử lại: theo `retry-after` nếu có, không thì backoff tăng dần.

        None nghĩa là nhà cung cấp yêu cầu chờ lâu hơn ngưỡng cho phép, nên dừng thay vì chờ.
        """
        retry_after = response.headers.get("retry-after") if response is not None else None
        try:
            seconds = float(retry_after) if retry_after is not None else self.backoff_seconds * attempt
        except ValueError:
            seconds = self.backoff_seconds * attempt
        return seconds if seconds <= MAX_RETRY_AFTER_SECONDS else None

    async def _post(self, body: dict) -> dict:
        """Gửi request, thử lại lỗi tạm thời có giới hạn; lỗi trả mã ổn định, không kèm nội dung phản hồi."""
        headers = {"Authorization": f"Bearer {self._api_key}"}
        for attempt in range(1, self.max_attempts + 1):
            response = None
            try:
                async with httpx.AsyncClient(timeout=60) as client:
                    response = await client.post(self.base_url + "/chat/completions", json=body, headers=headers)
            except httpx.HTTPError:
                status = None
            else:
                status = response.status_code
                if status == 200:
                    try:
                        return response.json()
                    except ValueError:
                        raise LiveError("LLM_INVALID_OUTPUT", "Nhà cung cấp trả phản hồi không phải JSON") from None
            if (status is None or status in TRANSIENT_STATUS) and attempt < self.max_attempts:
                wait = self._wait_seconds(response, attempt)
                if wait is not None:
                    await asyncio.sleep(wait)
                    continue
            if status == 429:
                raise LiveError("LLM_RATE_LIMITED", "Đã chạm giới hạn tần suất/hạn mức của nhà cung cấp LLM; thử lại sau")
            if status in (401, 403):
                raise LiveError("LLM_AUTH", "API key LLM không hợp lệ hoặc không có quyền dùng model này")
            if status == 400 and self._error_code(response) == "json_validate_failed":
                # Groq kiểm schema sau khi sinh (Ollama ép ngay lúc sinh token). Output vi phạm schema
                # nghĩa là model cần một trường/điều kiện mà grammar không cho phép cho câu hỏi này:
                # mã riêng để workflow hỏi lại người dùng thay vì báo lỗi hoặc âm thầm bỏ điều kiện.
                raise LiveError("LLM_SCHEMA_CONFLICT", "Model cần trường nằm ngoài phạm vi đã xác minh của câu hỏi")
            if status is not None and 400 <= status < 500:
                raise LiveError("LLM_REQUEST_REJECTED", "Nhà cung cấp LLM từ chối request (model, schema hoặc tham số)")
            raise LiveError("LLM_UNAVAILABLE", "Nhà cung cấp LLM tạm thời không phản hồi; thử lại sau")
        raise LiveError("LLM_UNAVAILABLE", "Nhà cung cấp LLM tạm thời không phản hồi; thử lại sau")

    async def generate(self, request: ModelRequest[ModelOutput]) -> ModelOutput:
        """Một lần sinh có structured output strict; JSON vẫn được kiểm lại bằng Pydantic."""
        started = time.monotonic()
        data = await self._post(self._body(request))
        if not isinstance(data, dict) or not data.get("choices"):
            raise LiveError("LLM_INVALID_OUTPUT", "Model trả JSON không đúng hợp đồng")
        choice = data["choices"][0]
        usage = data.get("usage") or {}
        # Chỉ lưu số đo token/thời gian; nội dung prompt và suy luận không vào usage.
        self.usage.append({"model": self.model, "provider": self.provider,
                           "prompt_eval_count": usage.get("prompt_tokens"), "eval_count": usage.get("completion_tokens"),
                           "total_duration": int((time.monotonic() - started) * 1e9)})
        if choice.get("finish_reason") == "length":
            raise LiveError("LLM_OUTPUT_LIMIT", "Model hết ngân sách đầu ra")
        try:
            return request.output_type.model_validate_json((choice.get("message") or {}).get("content") or "")
        except Exception:
            raise LiveError("LLM_INVALID_OUTPUT", "Model trả JSON không đúng hợp đồng") from None
