"""Đọc và lập hồ sơ chất lượng cho schema Online Retail II."""

import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from insightagent.core.clock import now_utc
from insightagent.core.hashing import hash_file

import pandas as pd


EXPECTED_COLUMNS = [
    "Invoice", "StockCode", "Description", "Quantity",
    "InvoiceDate", "Price", "Customer ID", "Country",
]


@dataclass
class DataProfile:
    """Các bảng EDA cùng JSON tóm tắt của một lần đọc nguồn."""

    schema: pd.DataFrame
    quality: pd.DataFrame
    descriptive: pd.DataFrame
    signals: pd.DataFrame
    monthly: pd.DataFrame
    countries: pd.DataFrame
    checks: pd.DataFrame
    summary: dict


# Kiểm tra đuôi CSV, header Online Retail II và số ô của từng record.
# Nạp pandas với kiểu chuỗi để giữ nguyên định danh và ô trống, rồi đối chiếu số dòng.
# Trả DataFrame hoặc báo lỗi nếu cấu trúc nguồn không đúng hợp đồng.
def read_retail_csv(path: Path) -> pd.DataFrame:
    if path.suffix.lower() != ".csv":
        raise ValueError("Nguồn phải là CSV.")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != EXPECTED_COLUMNS:
            raise ValueError("Header khác cấu trúc Online Retail II dự kiến.")
        row_count = 0
        for row_count, row in enumerate(reader, 1):
            if len(row) != len(EXPECTED_COLUMNS):
                raise ValueError(
                    f"Record {row_count} có {len(row)} ô; cần {len(EXPECTED_COLUMNS)} ô."
                )
    if row_count == 0:
        raise ValueError("File không có dòng dữ liệu.")

    frame = pd.read_csv(
        path, dtype=str, keep_default_na=False, encoding="utf-8-sig",
        skip_blank_lines=False, on_bad_lines="error",
    )
    if len(frame) != row_count or list(frame.columns) != EXPECTED_COLUMNS:
        raise ValueError("Số dòng/cột pandas đọc không khớp kiểm tra cấu trúc CSV.")
    return frame


# Chuyển cột chuỗi thành số, đồng thời trả mask đánh dấu giá trị sai kiểu.
# Ô trống là dữ liệu thiếu, không bị tính như lỗi; loại số vô hạn và giá trị không hợp lệ.
# Chế độ integer dùng Decimal và Int64 để tránh làm tròn qua số thực.
def parse_numeric_column(column: pd.Series, *, integer: bool = False) -> tuple[pd.Series, pd.Series]:
    raw = column.str.strip()
    if integer:
        minimum, maximum = -(2**63), 2**63 - 1

        # Phân tích một chuỗi thành số nguyên có dấu 64 bit bằng Decimal.
        # Trả pd.NA cho ô trống, số lẻ, số không hữu hạn hoặc giá trị vượt miền Int64.
        def parse_int64(value: str):
            if not value:
                return pd.NA
            try:
                number = Decimal(value)
            except InvalidOperation:
                return pd.NA
            if not number.is_finite() or not (minimum <= number <= maximum):
                return pd.NA
            if number != number.to_integral_value():
                return pd.NA
            return int(number)

        values = pd.Series(pd.array(raw.map(parse_int64), dtype="Int64"), index=column.index)
    else:
        values = pd.to_numeric(raw, errors="coerce")
        values = values.where(values.notna() & values.abs().ne(float("inf")))
    invalid = raw.ne("") & values.isna()
    return values, invalid


# Lập các bảng EDA: schema, dữ liệu thiếu/sai kiểu, thống kê số và dấu hiệu bất thường.
# Tổng hợp số dòng theo tháng, quốc gia và chạy sáu đối chiếu nhất quán.
# Kiểm tra hash để phát hiện nguồn thay đổi; trả DataProfile mà không sửa file nguồn.
def profile_retail_csv(path: Path) -> DataProfile:
    source_hash = hash_file(path)
    frame = read_retail_csv(path)
    if hash_file(path) != source_hash:
        raise ValueError("Nguồn thay đổi trong lúc đọc; hãy chạy lại.")

    schema = pd.DataFrame({"cot": frame.columns, "kieu_doc": frame.dtypes.astype(str).values})
    missing = {name: int(frame[name].str.strip().eq("").sum()) for name in frame.columns}
    quantity, invalid_quantity = parse_numeric_column(frame["Quantity"], integer=True)
    price, invalid_price = parse_numeric_column(frame["Price"])
    dates = pd.to_datetime(frame["InvoiceDate"], format="%Y-%m-%d %H:%M:%S", errors="coerce")
    invalid_dates = frame["InvoiceDate"].str.strip().ne("") & dates.isna()
    invalid = {name: 0 for name in frame.columns}
    invalid.update({
        "Quantity": int(invalid_quantity.sum()),
        "Price": int(invalid_price.sum()),
        "InvoiceDate": int(invalid_dates.sum()),
    })
    quality = pd.DataFrame([
        {
            "cot": name,
            "so_o_thieu": missing[name],
            "ty_le_thieu_phan_tram": round(missing[name] / len(frame) * 100, 2),
            "so_gia_tri_sai_kieu": invalid[name],
        }
        for name in frame.columns
    ])

    numeric = pd.DataFrame({"Quantity": quantity, "Price": price})
    descriptive = numeric.describe(percentiles=[0.25, 0.5, 0.75]).T.rename(columns={
        "count": "so_gia_tri_hop_le", "mean": "trung_binh", "std": "do_lech_chuan_mau",
        "min": "nho_nhat", "25%": "phan_vi_25", "50%": "trung_vi",
        "75%": "phan_vi_75", "max": "lon_nhat",
    })

    valid_pair = frame["Invoice"].str.strip().ne("") & frame["StockCode"].str.strip().ne("")
    observed = {
        "row_count": len(frame),
        "column_count": len(frame.columns),
        "exact_duplicate_excess_rows": int(frame.duplicated().sum()),
        "distinct_invoice": int(frame.loc[frame["Invoice"].str.strip().ne(""), "Invoice"].nunique()),
        "distinct_invoice_stockcode": int(frame.loc[valid_pair, ["Invoice", "StockCode"]].drop_duplicates().shape[0]),
        "null_counts": missing,
        "quantity_negative": int(quantity.lt(0).sum()),
        "price_negative": int(price.lt(0).sum()),
        "price_zero": int(price.eq(0).sum()),
        "invoice_c_rows": int(frame["Invoice"].str.startswith("C").sum()),
    }
    signal_counts = {
        "Dòng trùng vượt lần đầu": observed["exact_duplicate_excess_rows"],
        "Dòng có Quantity âm": observed["quantity_negative"],
        "Dòng có Price âm": observed["price_negative"],
        "Dòng có Price bằng 0": observed["price_zero"],
        "Dòng có Invoice bắt đầu bằng C": observed["invoice_c_rows"],
    }
    signals = pd.DataFrame([
        {"dau_hieu": name, "so_dong": count, "ty_le_phan_tram": round(count / len(frame) * 100, 2)}
        for name, count in signal_counts.items()
    ])

    if not dates.notna().any():
        raise ValueError("Không có ngày hợp lệ để phân tích theo tháng.")
    month_counts = dates.dt.to_period("M").value_counts().sort_index()
    all_months = pd.period_range(month_counts.index.min(), month_counts.index.max(), freq="M")
    monthly = month_counts.reindex(all_months, fill_value=0).rename_axis("thang").rename("so_dong").reset_index()
    monthly["thang"] = monthly["thang"].astype(str)
    country_counts = frame.loc[frame["Country"].str.strip().ne(""), "Country"].value_counts()
    countries = country_counts.head(10).rename_axis("quoc_gia").rename("so_dong").reset_index()
    countries["ty_le_phan_tram"] = (countries["so_dong"] / len(frame) * 100).round(2)

    checks = {
        "nguon_khong_doi": hash_file(path) == source_hash,
        "du_dong_ngay": int(dates.notna().sum()) + missing["InvoiceDate"] + invalid["InvoiceDate"] == len(frame),
        "du_dong_quantity": int(quantity.notna().sum()) + missing["Quantity"] + invalid["Quantity"] == len(frame),
        "du_dong_price": int(price.notna().sum()) + missing["Price"] + invalid["Price"] == len(frame),
        "du_dong_theo_thang": int(monthly["so_dong"].sum()) == int(dates.notna().sum()),
        "du_dong_quoc_gia": int(country_counts.sum()) + missing["Country"] == len(frame),
    }
    if not all(checks.values()):
        raise ValueError("Hồ sơ dữ liệu chưa đạt kiểm tra nhất quán.")
    summary = {
        "created_at": now_utc(),
        "source_sha256": source_hash,
        "observed": observed,
        "invalid_counts": invalid,
        "date_min": dates.min().isoformat(),
        "date_max": dates.max().isoformat(),
        "checks": {name: bool(ok) for name, ok in checks.items()},
    }
    return DataProfile(
        schema=schema,
        quality=quality,
        descriptive=descriptive,
        signals=signals,
        monthly=monthly,
        countries=countries,
        checks=pd.DataFrame([{"kiem_tra": name, "dat": bool(ok)} for name, ok in checks.items()]),
        summary=summary,
    )
