"""Tạo file cấu hình nguồn (sources.json) cho schema Olist của warehouse; không ghi đè file đã có.

Ví dụ: gộp nguồn demo sẵn có và thêm Olist để giao diện chọn được cả hai nguồn:

    .venv/bin/python backend/scripts/make_olist_sources.py --output var/sources/live.json \\
        --include .secrets/retail-demo-20261105/sources.json

File chỉ tham chiếu file mật khẩu role đọc (`--reader-password-file`), không chứa mật khẩu. Hợp đồng
ngữ nghĩa được ghim bằng `semantic_version` và `semantic_sha256`; evidence ghi lần nạp đang dùng.
"""
import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

from insightagent.database.source_config import SourceConfig
from insightagent.database.warehouse.olist import OLIST
from insightagent.semantic import contract_sha256
from insightagent.services.source_registry import load_sources, parse_sources

# olist-v2 sửa các cụm trả số sai của olist-v1; v1 vẫn đóng gói cho cấu hình đã ghim SHA.
SEMANTIC_VERSION = "olist-v2"


def olist_source(*, host: str, port: int, database: str, user: str, password_file: Path) -> dict:
    """Cấu hình nguồn Olist: mọi bảng đích của spec, role đọc, lineage warehouse bật."""
    config = SourceConfig(source_id=uuid4(), name="Olist (Brazil e-commerce)", host=host, port=port, database=database,
                          user=user, password_file=str(password_file.resolve()), schema_name=OLIST.target_schema,
                          tables=[table.name for table in OLIST.tables], semantic_version=SEMANTIC_VERSION,
                          semantic_sha256=contract_sha256(SEMANTIC_VERSION), warehouse_lineage=True)
    # `semantics` để registry nạp từ package theo version/sha; không chép hợp đồng vào file cấu hình.
    return config.model_dump(mode="json", exclude={"semantics"})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, required=True, help="File sources.json mới (không ghi đè)")
    parser.add_argument("--include", type=Path, action="append", default=[], help="sources.json có sẵn cần gộp")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5434)
    parser.add_argument("--database", default="warehouse")
    parser.add_argument("--user", default="insight_reader")
    parser.add_argument("--reader-password-file", type=Path, default=Path(".secrets/warehouse_reader_password"))
    args = parser.parse_args()
    if not args.reader_password_file.is_file():
        raise SystemExit("Không thấy file mật khẩu role đọc; chạy scripts/setup_env.py và insightagent-load trước.")
    # Olist đứng đầu: giao diện chọn sẵn nguồn đầu danh sách.
    sources = [olist_source(host=args.host, port=args.port, database=args.database, user=args.user,
                            password_file=args.reader_password_file)]
    for path in args.include:
        # Đọc qua registry để từ chối cấu hình hỏng; giữ nguyên nội dung gốc của từng nguồn.
        load_sources(path)
        sources.extend(json.loads(path.read_text(encoding="utf-8")))
    # Kiểm cả danh sách gộp (vd. trùng source_id khi --include lặp) trước khi tạo file: trước đây file được
    # ghi rồi mới kiểm, lỗi để lại file hỏng và lần chạy lại gặp FileExistsError.
    parse_sources(sources)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(sources, stream, ensure_ascii=False, indent=2)
    print(f"Đã tạo {args.output} với {len(sources)} nguồn; dùng INSIGHTAGENT_SOURCES_CONFIG hoặc --sources.")


if __name__ == "__main__":
    main()
