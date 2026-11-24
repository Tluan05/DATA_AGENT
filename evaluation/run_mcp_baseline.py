"""18 đáp án SQL chạy qua MCP stdio thật; không phải đánh giá LLM."""
import argparse
import asyncio
import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from insightagent.bootstrap import create_services
from insightagent.mcp.client import connect

ROOT = Path(__file__).resolve().parents[1]


# Gửi SQL viết sẵn qua client/server MCP thật rồi so với đáp án độc lập.
# Chưa đánh giá khả năng LLM hiểu câu hỏi hoặc sinh SQL.
async def evaluate(*, report_events: bool = False):
    suite = json.loads((ROOT / "evaluation/questions.json").read_text(encoding="utf-8"))
    # Catalog, CSV, DuckDB và evidence ở thư mục tạm, tự xóa khi chạy xong.
    with TemporaryDirectory() as directory, create_services(Path(directory)) as bundle:
        service = bundle.datasets
        item = service.ingest(BytesIO((ROOT / suite["fixture"]).read_bytes()), "reference.csv")
        # Đóng pool bước chuẩn bị; MCP server mở catalog bằng kết nối riêng.
        service.catalog.engine.dispose()
        async with connect(Path(directory)) as client:
            args = {"dataset_id": item["dataset_id"], "version": 1}
            context = await client.call("get_dataset_context", args)
            # Xác nhận server nhận diện đúng fixture trước khi kiểm chứng phép tính.
            assert context["data"]["semantics"]["status"] == "SYNTHETIC_ONLY"
            passed = 0
            for question in suite["questions"]:
                # Hai câu cần làm rõ/thiếu dữ liệu chưa có SQL để đối chiếu ở bước này.
                if question["expected_status"] != "answerable":
                    continue
                result = await client.call("execute_sql", {**args, "sql": question["sql"]})
                # Mỗi query trả một giá trị; sai đáp án sẽ dừng script bằng AssertionError.
                actual = result["data"]["rows"][0]["value"]
                assert actual == question["expected_value"], question["id"]
                passed += 1
                if report_events:
                    print("@@CHECK@@" + json.dumps({"kind": "case", "id": question["id"], "status": "passed"}), flush=True)
            print(f"{passed} MCP SQL reference answers matched; 2 questions deferred to Agent evaluation.")


if __name__ == "__main__":
    # Giới hạn toàn kịch bản, tách khỏi timeout từng query và timeout đọc MCP.
    parser = argparse.ArgumentParser()
    parser.add_argument("--report-events", action="store_true", help="Phát metadata từng phép đối chiếu cho runner")
    asyncio.run(asyncio.wait_for(evaluate(report_events=parser.parse_args().report_events), timeout=60))
