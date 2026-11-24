"""Đối chiếu câu SQL tham chiếu với 18 đáp án viết trước trên fixture giả lập."""

import argparse
import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from insightagent.bootstrap import create_services
from insightagent.services.file_queries import execute_query


ROOT = Path(__file__).resolve().parents[1]


# Nạp fixture vào storage tạm và chạy SQL tham chiếu của các câu hỏi answerable.
# So sánh giá trị truy vấn với đáp án có sẵn; sai khác làm phát sinh AssertionError.
# Đếm riêng câu cần làm rõ/thiếu dữ liệu; đây là baseline SQL, chưa phải đánh giá Agent.
def main(*, report_events: bool = False) -> int:
    suite = json.loads((ROOT / 'evaluation/questions.json').read_text(encoding="utf-8"))
    with TemporaryDirectory() as directory, create_services(Path(directory)) as bundle:
        service = bundle.datasets
        item = service.ingest(BytesIO((ROOT / suite['fixture']).read_bytes()), 'reference.csv')
        passed = 0
        deferred = 0
        for question in suite['questions']:
            if question['expected_status'] != 'answerable':
                deferred += 1
                continue
            result = execute_query(service, item['dataset_id'], 1, question['sql'])
            actual = result['rows'][0]['value']
            if actual != question['expected_value']:
                raise AssertionError(f"{question['id']}: expected {question['expected_value']!r}, got {actual!r}")
            passed += 1
            if report_events:
                print("@@CHECK@@" + json.dumps({"kind": "case", "id": question["id"], "status": "passed"}), flush=True)
    print(f'{passed} SQL reference answers matched; {deferred} questions require clarification/no data.')
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument("--report-events", action="store_true", help="Phát metadata từng phép đối chiếu cho runner")
    raise SystemExit(main(report_events=parser.parse_args().report_events))
