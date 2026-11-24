"""Worker SQL độc lập; chỉ nhận đường dẫn do service cấp qua stdin."""
import json
import sys
import duckdb
from datetime import date, datetime
from decimal import Decimal
import math


# Đổi Decimal/ngày giờ và NaN/Infinity thành chuỗi để gửi JSON hợp lệ về process cha.
# Decimal không chuyển sang float để tránh mất độ chính xác tiền.
def json_value(value):
    if isinstance(value, (Decimal, datetime, date)):
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def fetch_bounded(cursor, row_limit: int, byte_limit: int) -> dict:
    """Fetch từng dòng trong LIMIT, giữ nguyên ô và từ chối vượt byte thay vì cắt nội dung.

    Dòng row_limit+1 chỉ dùng để đặt `truncated`: không gửi về process cha và không tính
    vào ngân sách byte, vì kết quả trả về chỉ gồm row_limit dòng.
    """
    columns = [column[0] for column in cursor.description]
    result = {"columns": columns, "values": [], "truncated": False}
    size = len(json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8"))
    while True:
        row = cursor.fetchone()
        if row is None:
            break
        if len(result["values"]) == row_limit:
            result["truncated"] = True
            break
        values = [json_value(value) for value in row]
        # Dấu phân cách tính dư nhẹ; process cha còn kiểm cả payload và envelope evidence.
        size += len(json.dumps(values, ensure_ascii=False, allow_nan=False).encode("utf-8")) + 2
        if size > byte_limit:
            raise ValueError("RESULT_TOO_LARGE: Kết quả vượt ngân sách byte; cần truy vấn gọn hơn.")
        result["values"].append(values)
    return result


# Nhận yêu cầu nội bộ từ SQL service; policy và checksum đã được process cha kiểm tra.
# Worker không nhận trực tiếp tham số từ LLM và không ghi evidence.
def main():
    request = json.load(sys.stdin)
    connection = None
    try:
        connection = duckdb.connect(request["database_path"], read_only=True,
                                    config={"enable_external_access": False})
        connection.execute("SET memory_limit='256MB'")
        connection.execute("SET threads=2")
        # Kiểm tên cột từ binder (không thực thi) trước khi bọc LIMIT: lớp bọc `SELECT *`
        # tự đổi tên trùng thành x, x_1 (không phân biệt hoa thường) nên kiểm sau đó vô hiệu.
        columns = connection.sql(request["sql"]).columns
        if len({name.casefold() for name in columns}) != len(columns):
            raise ValueError("RESULT_COLUMNS: Cột kết quả trùng tên; cần alias tường minh.")
        # Đọc dư một dòng để process cha xác định truncated mà không lấy toàn bộ kết quả.
        cursor = connection.execute(
            f"SELECT * FROM ({request['sql']}) AS limited_result LIMIT {request['row_limit'] + 1}"
        )
        result = fetch_bounded(cursor, request["row_limit"], request["byte_limit"])
    except (duckdb.Error, ValueError) as exc:
        result = {"error": str(exc)}
    finally:
        if connection is not None:
            connection.close()
    # stdout chỉ chứa một phản hồi JSON; process cha quyết định lưu evidence khi thành công.
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
