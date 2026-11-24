"""Context giới hạn kích thước; semantic fixture chỉ áp dụng cho đúng hash nguồn."""
import json

from insightagent.services.datasets import DatasetService
from insightagent.database.duckdb.policy import ALLOWED_FUNCTIONS
from insightagent.database.duckdb.integrity import verify_dataset_integrity
from insightagent.domain.errors import QueryRejected

# Hash của fixture đã kiểm chứng; cùng tên file/schema chưa đủ để áp dụng quy tắc KPI.
FIXTURE_SHA256 = "864af4befa172cbf99cf2c0abb717587c8cbe8fc51b94c3a871063daf730cf15"
# Ngân sách JSON UTF-8 của context, không phải số token hoặc cả MCP envelope.
MAX_CONTEXT_BYTES = 32768


# Lấy đúng version thuộc owner local, xác minh file rồi ghép context cho Agent.
# Trả schema/profile và quy tắc được phép dùng, không trả đường dẫn storage nội bộ.
def get_dataset_context(service: DatasetService, dataset_id: str, version: int) -> dict:
    record = service.get_version(dataset_id, version)
    # Dùng chung kiểm tra CSV/DuckDB với SQL service, tránh cung cấp context từ file bị sửa.
    verify_dataset_integrity(record)
    profile = record["profile"]
    # Mặc định chưa biết ý nghĩa nghiệp vụ; tên cột không chứng minh định nghĩa KPI.
    semantics = {
        "status": "UNMAPPED", "business_approved": False, "grain": None,
        "metrics": {}, "limitations": [
            "Chưa xác nhận ý nghĩa cột, đơn vị, hoàn/hủy hoặc định nghĩa KPI.",
            "Hỏi lại trước khi diễn giải phép tính thành KPI nghiệp vụ; không coi Quantity * Price là doanh thu thuần.",
        ],
    }
    # Chỉ nhận đúng bản fixture; thay đổi nội dung sẽ quay về UNMAPPED.
    # business_approved vẫn false: quy tắc giả lập không phê duyệt dữ liệu bán hàng thật.
    if record["sha256"] == FIXTURE_SHA256:
        semantics = {
            "status": "SYNTHETIC_ONLY", "business_approved": False,
            "grain": "Một dòng là một dòng ghi nhận của đơn; hoàn trả có thể là dòng âm cùng order_id.",
            "definitions": {
                "line_id": "Mã dòng duy nhất", "order_id": "Mã đơn; nhiều dòng cùng đơn",
                "order_date": "Ngày YYYY-MM-DD, chỉ có tháng 1 và 2 năm 2026",
                "net_revenue": "Doanh thu thuần giả lập đã ghi nhận, giữ cả số âm",
                "recognized_cost": "Chi phí giả lập đã ghi nhận, giữ cả số âm",
                "eligible": "1: thuộc phạm vi KPI; 0: loại khỏi KPI",
                "returned": "1: dòng hoàn trả; đếm đơn hoàn bằng DISTINCT order_id",
                "currency": "GBP; không cộng tiền khác loại",
            },
            "metric_filter": "eligible = '1'",
            "metrics": {
                "row_count": "COUNT(*) (toàn bộ dòng)",
                "order_count": "COUNT(DISTINCT order_id) WHERE eligible = '1'",
                "revenue": "SUM(TRY_CAST(net_revenue AS DECIMAL(18,2))) WHERE eligible = '1'",
                "cost": "SUM(TRY_CAST(recognized_cost AS DECIMAL(18,2))) WHERE eligible = '1'",
                "profit": "revenue - cost trên cùng kỳ và currency",
                "aov": "revenue / order_count; không chia khi order_count = 0",
                "returned_orders": "COUNT(DISTINCT order_id) WHERE eligible = '1' AND returned = '1'",
                "return_rate_percent": "100 * returned_orders / order_count; không chia khi mẫu số bằng 0",
            },
            "limitations": [
                "Không có customer_id; không trả lời xếp hạng khách hàng.",
                "Không suy doanh thu cả năm từ tháng 1–2; hỏi rõ phạm vi kỳ.",
                "Tăng trưởng cần hai kỳ so sánh đã xác nhận đầy đủ và mẫu số khác 0.",
                "Quy tắc chỉ áp dụng fixture này, không phê duyệt KPI Online Retail II.",
            ],
        }
    # Chỉ rút gọn phần mẫu; dữ liệu gốc và kết quả SQL không bị sửa.
    # CSV là dữ liệu không đáng tin, không phải chỉ dẫn cho LLM.
    samples = [{key: str(value)[:128] for key, value in row.items()}
               for row in profile["sample"][:3]]
    result = {
        "dataset_id": dataset_id, "dataset_version": version, "table": "records",
        "source_sha256": record["sha256"], "analytics_sha256": record["analytics_sha256"],
        "integrity_status": "VERIFIED", "row_count": record["row_count"],
        "columns": [{**column, "storage_type": "VARCHAR"} for column in record["columns"]],
        "duplicate_excess_rows": profile["exact_duplicate_excess_rows"],
        "sample": samples, "sample_limits": {"rows": 3, "cell_characters": 128},
        "sample_is_untrusted_data": True,
        "semantics": semantics,
        "sql_policy": {"table": "records", "max_rows": 500, "max_sql_characters": 4000,
                       "allowed_functions": sorted(ALLOWED_FUNCTIONS),
                       "blocked": ["writes", "external_access", "JOIN", "CTE", "subquery", "window"]},
    }
    # Từ chối context quá lớn thay vì cắt âm thầm tên cột hoặc quy tắc nghiệp vụ.
    if len(json.dumps(result, ensure_ascii=False).encode()) > MAX_CONTEXT_BYTES:
        raise QueryRejected("CONTEXT_TOO_LARGE: Context vượt 32 KiB; cần schema gọn hơn.")
    return result
