"""Đọc demo bằng quyền Agent, đối chiếu bộ mẫu và giữ evidence; không ghi DB."""
import argparse
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path
from uuid import uuid4

from insightagent.core.clock import now_utc
from insightagent.bootstrap import create_services
from insightagent.database.postgres.demo import demo_rows, sample_rows_100
from insightagent.services.source_registry import load_sources


# Kiểm PK/FK và đối chiếu chính xác batch mẫu cùng fixture gốc bằng truy vấn đọc.
# Chỉ ghi báo cáo/evidence vào output; không sửa dữ liệu để làm kiểm chứng đạt.
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    configs = load_sources(args.directory / "sources.json")
    config = configs[0]
    if config.database != "retail_demo" or config.schema_name != "retail" or config.host != "127.0.0.1":
        raise SystemExit("Chỉ kiểm chứng demo local retail_demo")
    state = json.loads((args.directory / "demo-state.json").read_text(encoding="utf-8"))
    originals, samples = demo_rows(state["variant"]), sample_rows_100()
    columns = {
        "customers": ["id", "name", "region"], "products": ["id", "name", "category"],
        "orders": ["id", "customer_id", "status", "eligible"],
        "order_lines": ["id", "order_id", "product_id", "recorded_at", "quantity", "net_amount", "currency"],
    }

    # Đưa thời gian/tiền về kiểu so sánh chung, giữ nguyên mã chuỗi và giá trị NULL.
    def normalize(table: str, row: dict) -> tuple:
        values = [row[key] for key in columns[table]]
        if table == "order_lines":
            values[3] = datetime.fromisoformat(str(values[3]))
            values[5] = Decimal(str(values[5]))
        return tuple(values)

    bundle = create_services(args.output, configs=configs)
    dataset = bundle.datasets
    report = {"checked_at": now_utc(), "source_id": str(config.source_id), "checks": {}, "evidence": {}}
    try:
        service = bundle.sources
        context = service.context(str(config.source_id), [f"retail.{table}" for table in columns])
        report["checks"]["primary_keys"] = all(t.primary_key == ["id"] for t in context.tables)
        expected_links = {("retail.orders", "customer_id", "retail.customers", "id"),
                          ("retail.order_lines", "order_id", "retail.orders", "id"),
                          ("retail.order_lines", "product_id", "retail.products", "id")}
        report["checks"]["foreign_keys"] = expected_links == {
            (r.table, r.column, r.target_table, r.target_column) for r in context.relationships}
        for table, fields in columns.items():
            # Kết quả bị cắt không đủ chứng minh batch đầy đủ; kiểm riêng dòng gốc còn nguyên.
            relation = f"retail.{table}"
            result = service.execute(str(config.source_id), f"SELECT {', '.join(fields)} FROM {relation} ORDER BY id",
                                     context.schema_revision, [relation], metric="inspect", row_limit=500)
            actual = {row["id"]: normalize(table, row) for row in result.rows}
            reference = {row[0]: normalize(table, dict(zip(fields, row))) for row in samples[table]}
            original = {row[0]: normalize(table, dict(zip(fields, row))) for row in originals[table]}
            report["checks"][table + "_samples_exact"] = not result.truncated and {
                key: value for key, value in actual.items() if key.startswith("S100-")} == reference
            report["checks"][table + "_originals_preserved"] = all(actual.get(key) == row for key, row in original.items())
            report["evidence"][table] = {"rows_returned": len(result.rows), "sample_rows": len(reference),
                                         "result_id": result.result_id, "artifact_sha256": result.artifact_sha256}
        report["passed"] = all(report["checks"].values())
        path = dataset.root / f"verification-{uuid4()}.json"
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"passed": report["passed"], "checks": report["checks"], "report": str(path)}, ensure_ascii=False))
        if not report["passed"]:
            raise SystemExit(1)
    finally:
        bundle.close()


if __name__ == "__main__":
    main()
