"""Validation/checksum evidence thuần; không mở file hoặc sửa artifact."""
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from insightagent.core.canonical_json import canonical_json, canonical_sha256
from insightagent.domain.results import QueryResult
from insightagent.domain.errors import AppError


class _CsvEvidence(BaseModel):
    """Nhận diện artifact file cũ bằng hợp đồng riêng, không suy từ việc thiếu kind."""
    model_config = ConfigDict(extra="forbid", strict=True)
    result_id: str
    dataset_id: str
    dataset_version: int = Field(ge=1)
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    # Evidence trước migration 0002 chưa có hash DuckDB; không tự backfill hash.
    analytics_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    sql: str
    columns: list[str]
    rows: list[dict]
    truncated: bool
    row_limit: int = Field(ge=1, le=500)
    created_at: str


def validate_evidence(result: object, identifier: str) -> dict:
    """Giữ dispatch/hash/legacy schema hiện tại; trả đúng đối tượng đã đọc, không chuẩn hóa lại."""
    try:
        if not isinstance(result, dict) or result.get("result_id") != identifier:
            raise ValueError("invalid identity")
        if result.get("evidence_kind") == "postgresql_live":
            checksum = result.get("artifact_sha256")
            content = {key: value for key, value in result.items() if key != "artifact_sha256"}
            if canonical_sha256(content) != checksum:
                raise AppError("RESULT_CHANGED", "Artifact kết quả đã thay đổi")
            validated = QueryResult.model_validate(result, strict=True)
            if len(validated.columns) != len(validated.column_types):
                raise ValueError("invalid column types")
        elif "evidence_kind" not in result:
            # Chỉ schema file đã biết mới được đọc theo đường legacy; mọi trường của evidence PostgreSQL bị cấm.
            validated = _CsvEvidence.model_validate(result)
            UUID(validated.dataset_id)
        else:
            raise ValueError("unknown evidence kind")
        if (len(validated.columns) != len(set(validated.columns))
                or len(validated.rows) > validated.row_limit
                or any(set(row) != set(validated.columns) for row in validated.rows)):
            raise ValueError("invalid result shape")
        canonical_json(result)  # Từ chối cả NaN/Infinity không thuộc JSON hợp lệ.
    except (ValueError, TypeError, ValidationError) as exc:
        if isinstance(exc, AppError):
            raise
        raise AppError("RESULT_INVALID", "Artifact kết quả không đúng hợp đồng evidence") from None
    return result
