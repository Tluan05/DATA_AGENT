"""Process PostgreSQL giới hạn deadline; không retry và không ghi evidence."""
import json
from insightagent.database.worker_process import run_worker
from insightagent.domain.errors import LiveError


def run_query(payload: dict) -> dict:
    """Chờ phản hồi xác nhận một lần; trạng thái không rõ là lỗi, không replay."""
    # Deadline process là lớp ngoài timeout PostgreSQL; trạng thái không rõ
    # sau ngắt worker không cho phép tự thực thi lại truy vấn.
    output = run_worker("insightagent.database.postgres.worker", json.dumps(payload), 12,
                        timeout_error=LiveError("QUERY_TIMEOUT", "Worker quá hạn; kết quả không được xác nhận, không retry"),
                        failure_error=LiveError("QUERY_WORKER_FAILED", "Worker kết thúc bất thường; không retry"))
    return json.loads(output)
