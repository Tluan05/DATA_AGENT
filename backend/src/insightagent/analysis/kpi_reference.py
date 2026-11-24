"""Phép tính tham chiếu cho fixture giả lập; không áp dụng trực tiếp cho dữ liệu thật."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from pathlib import Path

import pandas as pd


# Chuyển chuỗi tiền thành Decimal để tính toán không qua float.
# Báo ValueError nếu chuỗi sai định dạng hoặc biểu diễn NaN/vô hạn.
def parse_money(value: str) -> Decimal:
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Giá trị tiền không hợp lệ.") from exc
    if not number.is_finite():
        raise ValueError("Giá trị tiền phải hữu hạn.")
    return number


# Kiểm tra fixture của một tháng: định danh, tiền tệ, ngày và cờ nghiệp vụ nhất quán.
# Chỉ cộng doanh thu/chi phí của dòng eligible; đếm đơn và đơn hoàn theo order_id duy nhất.
# Trả KPI cùng trạng thái; thiếu chi phí không tính lợi nhuận, không có đơn không chia tỷ lệ.
def calculate_month_metrics(frame: pd.DataFrame) -> dict:
    if frame.empty or frame["line_id"].duplicated().any():
        raise ValueError("Bảng rỗng hoặc line_id bị trùng.")
    if frame[["line_id", "order_id", "currency"]].apply(lambda col: col.str.strip().eq("")).any().any():
        raise ValueError("Thiếu định danh hoặc currency.")
    if frame["currency"].nunique() != 1:
        raise ValueError("Không cộng tiền khác currency.")
    if not frame[["eligible", "returned"]].isin(["0", "1"]).all().all():
        raise ValueError("Cờ eligible/returned chỉ nhận 0 hoặc 1.")
    if frame.groupby("order_id")[["order_date", "eligible"]].nunique().gt(1).any().any():
        raise ValueError("Một order phải cùng ngày và eligibility.")
    dates = pd.to_datetime(frame["order_date"], format="%Y-%m-%d", errors="raise")
    if dates.isna().any() or dates.dt.to_period("M").nunique() != 1:
        raise ValueError("Cần ngày hợp lệ và dữ liệu của đúng một tháng.")

    eligible = frame.loc[frame["eligible"].eq("1")]
    revenue = sum((parse_money(value) for value in eligible["net_revenue"]), Decimal(0))
    cost_missing = eligible["recognized_cost"].str.strip().eq("").any()
    cost = None if cost_missing else sum((parse_money(value) for value in eligible["recognized_cost"]), Decimal(0))
    order_count = int(eligible["order_id"].nunique())
    returned_count = int(eligible.loc[eligible["returned"].eq("1"), "order_id"].nunique())
    return_rate = None if order_count == 0 else (
        Decimal(returned_count) / order_count * 100
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
    return {
        "revenue": revenue,
        "profit": None if cost is None else revenue - cost,
        "profit_status": "UNSUPPORTED" if cost_missing else "READY",
        "eligible_orders": order_count,
        "returned_orders": returned_count,
        "return_rate_percent": return_rate,
        "return_rate_status": "NOT_APPLICABLE" if order_count == 0 else "READY",
    }


# Tính phần trăm tăng trưởng doanh thu giữa hai tháng liên tiếp đã xác nhận đầy đủ.
# Thiếu kỳ trước, kỳ không liên tiếp hoặc mẫu số bằng 0 thì trả trạng thái không áp dụng.
# Kết quả hợp lệ được làm tròn hai chữ số bằng Decimal, kèm trạng thái và lý do nếu có.
def calculate_mom_growth(
    current: Decimal,
    previous: Decimal | None,
    current_month: str,
    previous_month: str | None,
    *,
    complete: bool = True,
) -> tuple[Decimal | None, str, str | None]:
    if not complete:
        return None, "NEEDS_CONFIRMATION", "Kỳ chưa được xác nhận đầy đủ"
    if previous is None or previous_month is None:
        return None, "NOT_APPLICABLE", "Thiếu tháng trước"
    if pd.Period(current_month, freq="M") - 1 != pd.Period(previous_month, freq="M"):
        return None, "NOT_APPLICABLE", "Hai tháng không liên tiếp"
    if previous == 0:
        return None, "NOT_APPLICABLE", "Doanh thu tháng trước bằng 0"
    value = ((current - previous) / previous * 100).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_EVEN
    )
    return value, "READY", None


# Đọc CSV giả lập thành DataFrame chuỗi, giữ nguyên tiền và định danh.
# Kiểm tra fixture có đúng 24 dòng và 12 đơn trước khi dùng làm dữ liệu tham chiếu.
def load_reference_fixture(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    if len(frame) != 24 or frame["order_id"].nunique() != 12:
        raise ValueError("Fixture tham chiếu cần 24 dòng và 12 đơn.")
    return frame


# Tính KPI hai tháng của fixture và so sánh với 11 đáp án được viết trước.
# Tạo thêm 13 kiểm tra biên để xác minh các trường hợp thiếu dữ liệu hoặc sai nghiệp vụ.
# Trả báo cáo tổng hợp cùng bảng đối chiếu và bảng kiểm tra biên.
def validate_reference_fixture(path: Path) -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    fixture = load_reference_fixture(path)
    jan = fixture.loc[fixture["order_date"].str.startswith("2026-01")].copy()
    feb = fixture.loc[fixture["order_date"].str.startswith("2026-02")].copy()
    actual = {"2026-01": calculate_month_metrics(jan), "2026-02": calculate_month_metrics(feb)}
    expected = {
        "2026-01": {
            "revenue": Decimal("600"), "profit": Decimal("240"),
            "eligible_orders": 6, "returned_orders": 2,
            "return_rate_percent": Decimal("33.33"),
        },
        "2026-02": {
            "revenue": Decimal("750"), "profit": Decimal("300"),
            "eligible_orders": 6, "returned_orders": 1,
            "return_rate_percent": Decimal("16.67"),
        },
    }
    comparisons = [
        {"thang": month, "chi_so": key, "tinh_tay": value, "code": actual[month][key], "dat": value == actual[month][key]}
        for month, metrics in expected.items() for key, value in metrics.items()
    ]
    mom = calculate_mom_growth(
        actual["2026-02"]["revenue"], actual["2026-01"]["revenue"], "2026-02", "2026-01"
    )
    comparisons.append({
        "thang": "2026-02", "chi_so": "mom_percent", "tinh_tay": Decimal("25.00"),
        "code": mom[0], "dat": mom == (Decimal("25.00"), "READY", None),
    })

    # Thử tính KPI trên một biến thể fixture để kiểm tra khả năng từ chối dữ liệu sai.
    # Trả True khi calculate_month_metrics phát sinh ValueError; trường hợp còn lại trả False.
    def rejected(frame: pd.DataFrame) -> bool:
        try:
            calculate_month_metrics(frame)
        except ValueError:
            return True
        return False

    missing_cost = jan.copy()
    missing_cost.loc[missing_cost.index[0], "recognized_cost"] = ""
    missing_result = calculate_month_metrics(missing_cost)
    no_orders = calculate_month_metrics(jan.assign(eligible="0"))
    mixed_currency = jan.copy()
    mixed_currency.loc[mixed_currency.index[0], "currency"] = "USD"
    invalid_money = jan.copy()
    invalid_money.loc[invalid_money.index[0], "net_revenue"] = "NaN"
    inconsistent_order = jan.copy()
    inconsistent_order.loc[inconsistent_order.index[0], "eligible"] = "0"
    edge_checks = {
        "dem_order_khong_dem_line": actual["2026-01"]["eligible_orders"] == 6 and len(jan) == 12,
        "partial_return_mot_don": actual["2026-01"]["returned_orders"] == 2,
        "thieu_cost_chi_chan_profit": missing_result["profit"] is None and missing_result["profit_status"] == "UNSUPPORTED" and missing_result["revenue"] == Decimal(600),
        "khong_co_order_khong_tra_0_phan_tram": no_orders["return_rate_percent"] is None and no_orders["return_rate_status"] == "NOT_APPLICABLE",
        "thieu_thang_truoc": calculate_mom_growth(Decimal(600), None, "2026-01", None)[1] == "NOT_APPLICABLE",
        "mau_so_0": calculate_mom_growth(Decimal(750), Decimal(0), "2026-02", "2026-01")[1] == "NOT_APPLICABLE",
        "thang_khong_lien_tiep": calculate_mom_growth(Decimal(750), Decimal(600), "2026-03", "2026-01")[1] == "NOT_APPLICABLE",
        "ky_chua_day_du": calculate_mom_growth(Decimal(750), Decimal(600), "2026-02", "2026-01", complete=False)[1] == "NEEDS_CONFIRMATION",
        "trung_line": rejected(pd.concat([jan, jan.iloc[[0]]])),
        "khac_currency": rejected(mixed_currency),
        "tien_khong_huu_han": rejected(invalid_money),
        "eligibility_khong_nhat_quan": rejected(inconsistent_order),
        "nhieu_thang": rejected(fixture),
    }
    if not all(row["dat"] for row in comparisons) or not all(edge_checks.values()):
        raise ValueError("Phép tính tham chiếu không khớp đáp án kỳ vọng.")
    report = {
        "data_kind": "SYNTHETIC_ONLY",
        "rows": len(fixture),
        "orders": int(fixture["order_id"].nunique()),
        "months": actual,
        "mom_february": mom,
        "hand_checks": len(comparisons),
        "edge_checks": {key: bool(value) for key, value in edge_checks.items()},
        "all_passed": True,
    }
    comparison_table = pd.DataFrame(comparisons)
    edge_table = pd.DataFrame([{"ca": key, "dat": bool(value)} for key, value in edge_checks.items()])
    return report, comparison_table, edge_table
