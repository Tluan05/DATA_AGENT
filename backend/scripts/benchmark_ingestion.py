"""Đo thời gian và mức RAM cao nhất khi nạp một CSV vào storage tạm."""

import argparse
from pathlib import Path
import resource
from tempfile import TemporaryDirectory
from time import perf_counter

from insightagent.bootstrap import create_services


# Nhận đường dẫn CSV từ CLI và nạp qua DatasetService trong thư mục tạm.
# Đo thời gian ingest, in số dòng, dung lượng, hash và RAM đỉnh của tiến trình trên Linux.
# Thư mục benchmark tự dọn sau khi chạy; không ghi vào storage dữ liệu thật.
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    source = args.source.resolve()
    if not source.is_file():
        parser.error(f"Không tìm thấy CSV: {source}")

    with TemporaryDirectory(prefix="insightagent-benchmark-") as directory, create_services(Path(directory)) as bundle:
        service = bundle.datasets
        started = perf_counter()
        with source.open("rb") as stream:
            result = service.ingest(stream, source.name)
        elapsed = perf_counter() - started
        peak_mib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
        print(f"source: {source}")
        print(f"size_mib: {result['byte_size'] / 1024**2:.1f}")
        print(f"rows: {result['row_count']}")
        print(f"seconds: {elapsed:.2f}")
        print(f"peak_rss_mib: {peak_mib:.1f}")
        print(f"source_sha256: {result['sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
