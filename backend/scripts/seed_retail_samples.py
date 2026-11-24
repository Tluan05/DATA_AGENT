"""Nạp 100 dòng mẫu chuẩn schema vào demo đã có; giữ evidence số dòng trước/sau."""
import argparse
import hashlib
import json
from pathlib import Path
from uuid import uuid4
import psycopg
from insightagent.core.clock import now_utc
from insightagent.bootstrap import create_services
from insightagent.database.postgres.demo import apply_sample_batch_100, sample_rows_100
from insightagent.services.source_registry import load_sources


# Nạp batch cố định vào demo đã đăng ký và ghi báo cáo trước/sau ở storage riêng.
# Dùng tài khoản quản trị để nạp; việc đếm và lưu evidence đi qua quyền đọc của Agent.
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--evidence-root", type=Path, required=True)
    args = parser.parse_args()
    directory = args.directory.resolve()
    state = json.loads((directory / "demo-state.json").read_text(encoding="utf-8"))
    config = load_sources(directory / "sources.json")[0]
    # Đối chiếu danh tính demo trước khi mở kết nối ghi; không suy đích nạp từ .env.
    if (config.database != "retail_demo" or config.schema_name != "retail" or config.host != "127.0.0.1"
            or config.port != state["port"] or not state["container"].startswith("insightagent-demo-")):
        raise SystemExit("Cấu hình không khớp demo local đã đăng ký; không ghi dữ liệu")
    bundle = create_services(args.evidence_root, configs=[config])
    dataset = bundle.datasets
    service = bundle.sources
    source_id = str(config.source_id)

    # Mỗi bảng có result_id/hash riêng để đối chiếu số dòng mà tài khoản Agent nhìn thấy.
    def counts():
        results = {}
        for table in config.tables:
            relation = f"retail.{table}"
            context = service.context(source_id, [relation])
            result = service.execute(source_id, f'SELECT COUNT(*) AS row_count FROM "retail"."{table}"',
                                     context.schema_revision, [relation], metric="row_count", row_limit=1)
            results[table] = {"rows": result.rows[0]["row_count"], "result_id": result.result_id,
                              "artifact_sha256": result.artifact_sha256}
        return results

    try:
        before = counts()
        # Helper nạp batch có marker idempotency; chạy lại không nhân đôi 100 dòng mẫu.
        with psycopg.connect(host=config.host, port=config.port, dbname="retail_demo", user="postgres",
                             password=(directory / "admin.secret").read_text(encoding="utf-8").strip(), connect_timeout=3) as connection:
            applied = apply_sample_batch_100(connection)
        after = counts()
        batch = sample_rows_100()
        # Hash mô tả batch sinh ra, không phải checksum toàn bộ database đang chạy.
        report = {"data_kind": "SYNTHETIC_ONLY", "business_approved": False, "batch_id": "samples-100-v1",
                  "source_id": source_id, "applied": applied, "created_at": now_utc(), "before": before, "after": after,
                  "generated_rows": {table: len(rows) for table, rows in batch.items()},
                  "batch_sha256": hashlib.sha256(json.dumps(batch, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()}
        report_path = dataset.root / f"seed-report-{uuid4()}.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"applied": applied, "totals": {name: item["rows"] for name, item in after.items()},
                          "report": str(report_path)}, ensure_ascii=False))
    finally:
        bundle.close()


if __name__ == "__main__":
    main()
