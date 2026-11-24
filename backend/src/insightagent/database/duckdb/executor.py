"""Worker DuckDB read-only có deadline; không ghi evidence hoặc retry."""
from insightagent.database.worker_process import run_worker
from insightagent.domain.errors import QueryRejected


def run_query(payload: str, timeout_seconds: float) -> str:
    """Dừng và thu hồi worker thực sự khi quá hạn, giữ lỗi hiện tại."""
    # Process con chỉ đọc và không ghi evidence; output được thu trong deadline.
    return run_worker("insightagent.database.duckdb.worker", payload, timeout_seconds,
                      timeout_error=QueryRejected("QUERY_TIMEOUT: Truy vấn quá hạn; worker đã dừng."),
                      failure_error=QueryRejected("QUERY_WORKER_FAILED: Worker kết thúc bất thường."))
