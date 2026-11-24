"""CSV snapshot/scan và tạo DuckDB; không đăng ký catalog hoặc phục vụ HTTP."""
import csv
from contextlib import contextmanager
import fcntl
import hashlib
import re
from pathlib import Path
from typing import BinaryIO, Iterator
import unicodedata
import duckdb
from insightagent.domain.errors import DatasetError


MAX_UPLOAD_BYTES = 128 * 1024 * 1024
MAX_COLUMNS = 100
SAMPLE_ROWS = 5


# Khóa file dùng chung để tuần tự hóa quá trình nhập dữ liệu giữa các process.
# Giữ khóa trong khối with và luôn mở khóa khi thoát, kể cả khi nhập dữ liệu lỗi.
@contextmanager
def ingestion_lock(root: Path) -> Iterator[None]:
    with (root / ".ingest.lock").open("a+b") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)


# Chuẩn hóa tên cột thành chữ thường ASCII, thay ký tự đặc biệt bằng dấu gạch dưới.
# Tên rỗng được thay bằng vị trí cột; tên bắt đầu bằng số được thêm tiền tố column_.
def canonical_column(name: str, position: int) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    result = re.sub(r"[^a-z0-9]+", "_", ascii_name.lower()).strip("_")
    if not result:
        result = f"column_{position}"
    if result[0].isdigit():
        result = f"column_{result}"
    return result


# Sao chép luồng nhị phân vào file mới theo từng khối và tính SHA-256 đồng thời.
# Từ chối file rỗng hoặc vượt max_bytes; trả hash và tổng số byte đã đọc.
# Việc dọn file khi có lỗi do hàm gọi đảm nhiệm.
def copy_limited(source: BinaryIO, target: Path, max_bytes: int) -> tuple[str, int]:
    digest = hashlib.sha256()
    total = 0
    with target.open("xb") as output:
        while chunk := source.read(1024 * 1024):
            total += len(chunk)
            if total > max_bytes:
                raise DatasetError(f"CSV vượt giới hạn {max_bytes} bytes.")
            digest.update(chunk)
            output.write(chunk)
    if total == 0:
        raise DatasetError("CSV rỗng.")
    return digest.hexdigest(), total


# Đọc CSV UTF-8 theo từng record để kiểm tra header và số ô trên mỗi dòng.
# Từ chối cột trống, cột trùng sau chuẩn hóa, quá nhiều cột hoặc không có dữ liệu.
# Trả số dòng/cột, mapping tên cột, số ô thiếu và tối đa SAMPLE_ROWS dòng mẫu.
def scan_csv(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            header = next(reader, None)
            if not header or any(not name.strip() for name in header):
                raise DatasetError("Header CSV rỗng hoặc chứa tên cột trống.")
            if len(header) > MAX_COLUMNS:
                raise DatasetError(f"CSV có quá {MAX_COLUMNS} cột.")
            names = [canonical_column(name, i) for i, name in enumerate(header, 1)]
            if len(set(names)) != len(names):
                raise DatasetError("Tên cột bị trùng sau khi chuẩn hóa.")
            missing = [0] * len(header)
            sample = []
            row_count = 0
            for row_count, row in enumerate(reader, 1):
                if len(row) != len(header):
                    raise DatasetError(f"Record {row_count} có {len(row)} ô; cần {len(header)}.")
                for index, value in enumerate(row):
                    if not value.strip():
                        missing[index] += 1
                if len(sample) < SAMPLE_ROWS:
                    sample.append(dict(zip(names, row)))
            if row_count == 0:
                raise DatasetError("CSV không có record dữ liệu.")
    except (UnicodeError, csv.Error) as exc:
        raise DatasetError(f"CSV không phải UTF-8 hợp lệ hoặc sai cấu trúc: {exc}") from exc
    return {
        "row_count": row_count,
        "column_count": len(header),
        "columns": [{"source": old, "name": new, "missing": count}
                    for old, new, count in zip(header, names, missing)],
        "sample": sample,
    }


# Tạo bảng records trong DuckDB từ CSV, giữ giá trị ở dạng chuỗi.
# Gán tên chuẩn hóa theo vị trí cột, đếm tổng dòng và số dòng trùng vượt lần xuất hiện đầu.
# Trả hai số đếm; chuyển lỗi DuckDB thành DatasetError và luôn đóng kết nối.
def build_analytics_database(csv_path: Path, database_path: Path,
                             columns: list[dict]) -> tuple[int, int]:
    connection = duckdb.connect(str(database_path), config={
        "memory_limit": "256MB",
        "threads": "2",
        "preserve_insertion_order": "false",
        "temp_directory": str(database_path.parent / f".{database_path.name}.spill"),
    })
    try:
        names = [item["name"] for item in columns]
        # Gán tên theo vị trí thay vì đổi tên theo header gốc: DuckDB tự làm sạch header
        # (vd. cắt khoảng trắng ' Price ') nên tên nguồn có thể không còn khớp để RENAME.
        connection.execute(
            "CREATE TABLE records AS SELECT * FROM read_csv(?, header=true, all_varchar=true, delim=',', names=?)",
            [str(csv_path), names],
        )
        # names ngắn hơn số cột thật không làm DuckDB báo lỗi; bắt buộc khớp đúng kết quả scan_csv.
        loaded = [column[0] for column in connection.execute("SELECT * FROM records LIMIT 0").description]
        if loaded != names:
            raise DatasetError("DuckDB đọc cột khác kết quả kiểm tra CSV; không nạp dữ liệu lệch cột.")
        row_count, duplicate_count = connection.execute(
            "SELECT (SELECT COUNT(*) FROM records), "
            "(SELECT COUNT(*) FROM records) - "
            "(SELECT COUNT(*) FROM (SELECT DISTINCT * FROM records))"
        ).fetchone()
        connection.execute("CHECKPOINT")
        return int(row_count), int(duplicate_count)
    except duckdb.Error as exc:
        raise DatasetError(f"DuckDB không thể nạp CSV: {exc}") from exc
    finally:
        connection.close()


