"""Use case query file: policy/integrity → executor → evidence, không có logic driver."""
import json
import math
from uuid import uuid4
from insightagent.core.clock import now_utc
from insightagent.database.duckdb.policy import validate_select
from insightagent.database.duckdb.integrity import verify_dataset_integrity
from insightagent.database.duckdb.executor import run_query
from insightagent.domain.errors import QueryRejected
from insightagent.services.datasets import DatasetService


def execute_query(service: DatasetService, dataset_id: str, version: int, sql: str,
                  *, owner: str = "local", row_limit: int = 100,
                  timeout_seconds: float = 5.0, byte_limit: int = 2 * 1024 * 1024) -> dict:
    if not 1 <= row_limit <= 500:
        raise QueryRejected("row_limit phải từ 1 đến 500.")
    normalized = validate_select(sql)
    dataset = service.get_version(dataset_id, version, owner)
    database_path, expected_hash = verify_dataset_integrity(dataset)
    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise QueryRejected("timeout_seconds phải hữu hạn và lớn hơn 0.")
    if not 1 <= byte_limit <= 2 * 1024 * 1024:
        raise QueryRejected("byte_limit phải từ 1 đến 2 MiB.")
    payload = json.dumps({"database_path": str(database_path), "sql": normalized,
                          "row_limit": row_limit, "byte_limit": byte_limit})
    output = run_query(payload, timeout_seconds)
    if len(output.encode("utf-8")) > byte_limit:
        raise QueryRejected("RESULT_TOO_LARGE: Kết quả vượt ngân sách byte; cần truy vấn gọn hơn.")
    response = json.loads(output)
    if "error" in response:
        if response["error"].startswith(("RESULT_TOO_LARGE:", "RESULT_COLUMNS:")):
            # Giữ mã ổn định để HTTP/MCP phân biệt ngân sách byte/cột trùng với lỗi SQL khác.
            raise QueryRejected(response["error"])
        raise QueryRejected(f"Truy vấn không thực hiện được: {response['error']}")
    names, values = response["columns"], response["values"]
    result_id = str(uuid4())
    result = {
        "result_id": result_id, "dataset_id": dataset_id, "dataset_version": version,
        "source_sha256": dataset["sha256"], "analytics_sha256": expected_hash, "sql": normalized,
        "columns": names,
        # Worker chỉ trả tối đa row_limit dòng; dòng dư dùng để phát hiện bị cắt không được gửi về.
        "rows": [dict(zip(names, row)) for row in values],
        "truncated": response["truncated"],
        "row_limit": row_limit, "created_at": now_utc(),
    }
    service.evidence.write_csv(result, byte_limit)
    return result
