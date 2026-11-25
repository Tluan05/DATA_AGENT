"""CLI quản trị `insightagent-load`: nạp một bộ dữ liệu đã kiểm chứng vào warehouse PostgreSQL.

Ví dụ (warehouse của Docker Compose, cổng publish chỉ trên localhost):

    insightagent-load olist --source data/olist --port 5434 --database warehouse \\
        --user postgres --password-file .secrets/warehouse_admin_password \\
        --reader-password-file .secrets/warehouse_reader_password

In báo cáo JSON (load_id, số dòng, kết quả kiểm chất lượng), không in dòng dữ liệu hay mật khẩu.
Mã thoát 0 khi công bố hoặc bỏ qua vì bộ file đã được công bố; 1 khi thất bại (kèm mã lỗi).
"""
import argparse
import json
from pathlib import Path

from insightagent.database.warehouse.loader import connect, ensure_reader_role, load_dataset
from insightagent.database.warehouse.olist import DATASETS
from insightagent.domain.errors import LiveError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="insightagent-load", description="Nạp bộ dữ liệu đã kiểm chứng vào warehouse")
    parser.add_argument("dataset", choices=sorted(DATASETS))
    parser.add_argument("--source", type=Path, required=True, help="Thư mục chứa file CSV gốc (chỉ đọc)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5432)
    parser.add_argument("--database", required=True)
    parser.add_argument("--user", required=True, help="Tài khoản quản trị warehouse (không phải role đọc)")
    parser.add_argument("--password-file", type=Path, required=True)
    parser.add_argument("--reader-role", default="insight_reader", help="Role chỉ đọc được cấp quyền trên schema đích")
    parser.add_argument("--reader-password-file", type=Path,
                        help="Tạo role đọc với mật khẩu trong file này nếu role chưa tồn tại")
    args = parser.parse_args(argv)
    try:
        with connect(host=args.host, port=args.port, database=args.database, user=args.user,
                     password_file=args.password_file) as connection:
            if args.reader_password_file:
                ensure_reader_role(connection, args.reader_role, args.reader_password_file)
            report = load_dataset(connection, DATASETS[args.dataset], args.source, reader_role=args.reader_role)
    except LiveError as exc:
        print(json.dumps({"status": "failed", "code": exc.code, "message": exc.message}, ensure_ascii=False))
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
