"""Process đọc nguồn PostgreSQL; chỉ process cha được ghi evidence."""
import json
import sys
from insightagent.database.postgres.connection import read_connection, inspect_schema, fetch_bounded, read_lineage
from insightagent.database.source_config import SourceConfig
from insightagent.domain.models import AppError
from insightagent.database.postgres.policy import validate_sql


# Worker chỉ trả dữ liệu/lỗi qua stdout; process cha quyết định và ghi artifact evidence.
def main() -> None:
    payload = json.load(sys.stdin)
    try:
        config = SourceConfig.model_validate(payload["source"])
        # Introspection và query dùng cùng transaction read-only để kiểm revision sát lúc chạy.
        with read_connection(config, payload["timeout_ms"]) as connection:
            context = inspect_schema(connection, config)
            if context.schema_revision != payload["schema_revision"]:
                raise AppError("SCHEMA_CHANGED", "Schema/ngữ nghĩa đã đổi; cần context mới")
            # Tái lập context được cấp phép, không tin SQL đã kiểm từ process cha là đủ.
            context.restrict_to(payload["tables"])
            sql = validate_sql(payload["sql"], context, payload["metric"])
            result = fetch_bounded(connection, sql, payload["row_limit"], payload["byte_limit"])
            result["sql"] = sql
            # Cùng snapshot REPEATABLE READ với truy vấn: lần nạp ghi vào evidence đúng là bản đã đọc.
            if (lineage := read_lineage(connection, config)) is not None:
                result["lineage"] = lineage
        print(json.dumps({"data": result}, ensure_ascii=False, allow_nan=False))
    except AppError as exc:
        print(json.dumps({"error": {"code": exc.code, "message": exc.message}}))
    # Không phát traceback hay secret qua giao thức worker khi gặp lỗi ngoài dự kiến.
    except Exception:
        print(json.dumps({"error": {"code": "QUERY_WORKER_FAILED", "message": "Worker nguồn PostgreSQL thất bại"}}))


if __name__ == "__main__":
    main()
