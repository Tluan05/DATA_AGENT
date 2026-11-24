"""Điểm vào để tạo và kiểm tra các bằng chứng phân tích."""

import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from insightagent.core.paths import workspace_root
from insightagent.analysis.contracts import build_kpi_contract
from insightagent.analysis.data_profile import profile_retail_csv
from insightagent.analysis.kpi_reference import validate_reference_fixture
from insightagent.analysis.summary import build_analysis_summary


PROJECT_ROOT = workspace_root()


# Ghi dữ liệu JSON vào file tạm cùng thư mục rồi thay thế file đích bằng os.replace.
# Tùy chọn chuyển đối tượng không được JSON hỗ trợ sang chuỗi để lưu Decimal.
# Luôn dọn file tạm; tính nguyên tử áp dụng cho từng file, không cho cả bộ báo cáo.
def write_json(path: Path, data: dict, *, decimal_as_string: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False
        ) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, ensure_ascii=False, indent=2,
                      default=str if decimal_as_string else None)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


# Kiểm tra nguồn và fixture, sau đó lập profile, hợp đồng KPI và báo cáo kiểm chứng.
# Đối chiếu tính nhất quán trước khi ghi ba artifact JSON vào thư mục đầu ra.
# Trả các báo cáo và trạng thái nghiệp vụ để CLI hoặc notebook tiếp tục sử dụng.
def run_analysis(source: Path, fixture: Path, output_dir: Path) -> dict:
    if not source.is_file():
        raise FileNotFoundError(f"Thiếu dữ liệu nguồn: {source}")
    if not fixture.is_file():
        raise FileNotFoundError(f"Thiếu fixture tham chiếu: {fixture}")

    profile = profile_retail_csv(source)
    contract = build_kpi_contract(source)
    validation, _, _ = validate_reference_fixture(fixture)
    _, _, status = build_analysis_summary(profile.summary, contract, validation, source)

    write_json(output_dir / "data_profile.json", profile.summary)
    write_json(output_dir / "kpi_contract.json", contract)
    write_json(output_dir / "kpi_validation.json", validation, decimal_as_string=True)
    return {
        "profile": profile.summary,
        "contract": contract,
        "validation": validation,
        "status": dict(zip(status["hang_muc"], status["trang_thai"])),
    }


# Đọc tham số CLI cho nguồn CSV, fixture và thư mục đầu ra rồi chạy pipeline.
# In lỗi dự kiến ra stderr và trả mã 1; thành công in trạng thái và trả mã 0.
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lập hồ sơ dữ liệu và kiểm chứng KPI tham chiếu")
    parser.add_argument("--source", type=Path, default=PROJECT_ROOT / "data/online_retail_II.csv")
    parser.add_argument("--fixture", type=Path, default=PROJECT_ROOT / "fixtures/kpi_reference.csv")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "outputs/analysis")
    args = parser.parse_args(argv)
    try:
        result = run_analysis(args.source, args.fixture, args.output_dir)
    except (OSError, ValueError, KeyError) as exc:
        print(f"Phân tích thất bại: {exc}", file=sys.stderr)
        return 1
    print(f"Đã ghi kết quả vào {args.output_dir}")
    for name, state in result["status"].items():
        print(f"{name}: {state}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
