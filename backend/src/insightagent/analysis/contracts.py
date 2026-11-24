"""Đánh giá điều kiện áp dụng KPI cho schema dữ liệu hiện tại."""

import csv
from pathlib import Path

from insightagent.analysis.data_profile import EXPECTED_COLUMNS


# Kiểm tra header nguồn có đúng schema Online Retail II trước khi lập hợp đồng KPI.
# Trả trạng thái khả dụng và lý do giới hạn của doanh thu, lợi nhuận, hoàn trả, tăng trưởng.
# Luôn giữ business_approved=False vì code không thay thế việc phê duyệt nghiệp vụ.
def build_kpi_contract(source: Path) -> dict:
    with source.open(encoding="utf-8-sig", newline="") as stream:
        columns = next(csv.reader(stream), None)
    if columns != EXPECTED_COLUMNS:
        raise ValueError("Schema thay đổi; cần đánh giá lại hợp đồng KPI.")

    contracts = [
        {
            "kpi": "revenue", "status": "NEEDS_CONFIRMATION", "unit": "tiền tệ cần xác nhận",
            "reason": "Quantity * Price chưa được chốt là net revenue; thiếu chính sách hủy/điều chỉnh, thuế và giảm giá.",
        },
        {
            "kpi": "profit", "status": "UNSUPPORTED", "unit": "tiền tệ cần xác nhận",
            "reason": "Không có recognized_cost/profit đã được định nghĩa.",
        },
        {
            "kpi": "return_rate", "status": "UNSUPPORTED", "unit": "%",
            "reason": "Không có ánh xạ hoàn về đơn gốc; không dùng số dòng âm hoặc Invoice C thay thế.",
        },
        {
            "kpi": "mom_growth", "status": "NEEDS_CONFIRMATION", "unit": "%",
            "reason": "Phụ thuộc định nghĩa doanh thu, timezone và hai tháng đầy đủ.",
        },
    ]
    return {
        "dataset": source.name,
        "columns": sorted(columns),
        "contracts": contracts,
        "business_approved": False,
        "approval_note": "Chưa có xác nhận nghiệp vụ; không tự đổi thành True khi code chạy thành công.",
    }
