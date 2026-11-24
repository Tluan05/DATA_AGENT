"""Đối chiếu bằng chứng và tạo bảng tổng hợp phân tích."""

from pathlib import Path

import pandas as pd

from insightagent.analysis.data_profile import EXPECTED_COLUMNS
from insightagent.core.hashing import hash_file


# Đối chiếu hash, schema nguồn và kết quả kiểm tra trước khi tổng hợp báo cáo.
# Trả ba bảng: phát hiện EDA, giới hạn KPI và trạng thái sử dụng.
# Chỉ đánh dấu KPI thật READY khi kỹ thuật đạt, nghiệp vụ đã duyệt và mọi KPI đều sẵn sàng.
def build_analysis_summary(
    profile: dict, contract: dict, validation: dict, source: Path
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    if hash_file(source) != profile["source_sha256"]:
        raise ValueError("Nguồn đã thay đổi sau khi lập hồ sơ dữ liệu.")
    if not all(profile["checks"].values()) or not validation["all_passed"]:
        raise ValueError("EDA hoặc phép tính tham chiếu chưa đạt kiểm tra.")
    current_columns = list(pd.read_csv(source, nrows=0, encoding="utf-8-sig").columns)
    if current_columns != EXPECTED_COLUMNS or set(current_columns) != set(contract["columns"]):
        raise ValueError("Schema khác hợp đồng KPI.")

    observed = profile["observed"]
    findings = pd.DataFrame([
        ["Quy mô", f"{observed['row_count']:,} dòng · {observed['column_count']} cột", "Số dòng không phải số đơn hàng"],
        ["Thời gian", f"{profile['date_min']} → {profile['date_max']}", "Chưa xác nhận kỳ đầy đủ"],
        ["Thiếu Customer ID", f"{observed['null_counts']['Customer ID']:,} dòng", "Giới hạn phân tích khách hàng"],
        ["Dòng trùng hoàn toàn", f"{observed['exact_duplicate_excess_rows']:,} dòng", "Chưa xác nhận trùng nghiệp vụ"],
        ["Quantity âm", f"{observed['quantity_negative']:,} dòng", "Chưa phân loại hoàn/hủy"],
        ["Price âm / bằng 0", f"{observed['price_negative']:,} / {observed['price_zero']:,} dòng", "Chưa xác nhận cách xử lý"],
    ], columns=["hang_muc", "quan_sat", "gioi_han"])
    contracts = pd.DataFrame(contract["contracts"])[["kpi", "status", "reason"]]
    technical_pass = all(profile["checks"].values()) and validation["all_passed"]
    business_approved = bool(contract["business_approved"])
    all_kpis_ready = all(item["status"] == "READY" for item in contract["contracts"])
    status = pd.DataFrame([
        ["Kiểm tra dữ liệu và phép tính giả lập", "PASSED" if technical_pass else "FAILED"],
        ["Phê duyệt quy tắc nghiệp vụ", "APPROVED" if business_approved else "PENDING"],
        ["KPI trên dữ liệu thật", "READY" if technical_pass and business_approved and all_kpis_ready else "NOT_READY"],
    ], columns=["hang_muc", "trang_thai"])
    return findings, contracts, status
