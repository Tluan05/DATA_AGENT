"""Adapter unittest: phát từng kết quả có cấu trúc, không lưu traceback chứa cấu hình."""
import argparse
import json
from pathlib import Path
import sys
import time
import unittest

PREFIX = "@@CHECK@@"


def emit(value: dict) -> None:
    """Flush mỗi case để runner giữ được tiến độ ngay khi process bị gián đoạn."""
    print(PREFIX + json.dumps(value, ensure_ascii=False), flush=True)


class ReportingResult(unittest.TextTestResult):
    """Giữ lỗi trong terminal đã lọc; JSON chỉ chứa tên test, loại lỗi và thời lượng."""
    def startTest(self, test):
        super().startTest(test)
        self.started = time.monotonic()
        self.outcome = "passed"
        self.error_type = None

    def addError(self, test, err):
        self.outcome, self.error_type = "failed", err[0].__name__
        super().addError(test, err)

    def addFailure(self, test, err):
        self.outcome, self.error_type = "failed", err[0].__name__
        super().addFailure(test, err)

    def addSubTest(self, test, subtest, err):
        # Một test có nhiều subtest vẫn tính một case; bất kỳ nhánh lỗi nào cũng làm case lỗi.
        if err:
            self.outcome, self.error_type = "failed", err[0].__name__
        super().addSubTest(test, subtest, err)

    def addSkip(self, test, reason):
        self.outcome, self.error_type = "failed", "SkippedTest"
        super().addSkip(test, reason)

    def addExpectedFailure(self, test, err):
        self.outcome, self.error_type = "failed", "ExpectedFailure"
        super().addExpectedFailure(test, err)

    def addUnexpectedSuccess(self, test):
        self.outcome, self.error_type = "failed", "UnexpectedSuccess"
        super().addUnexpectedSuccess(test)

    def stopTest(self, test):
        emit({"kind": "case", "id": test.id(), "status": self.outcome,
              "error_type": self.error_type, "seconds": round(time.monotonic() - self.started, 4)})
        super().stopTest(test)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", choices=["unit", "contracts", "integration"])
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "backend"))
    suite = unittest.defaultTestLoader.discover(str(root / "backend/tests" / args.suite), top_level_dir=str(root / "backend"))
    result = unittest.TextTestRunner(resultclass=ReportingResult, verbosity=2).run(suite)
    emit({"kind": "counts", "total": result.testsRun})
    raise SystemExit(0 if result.wasSuccessful() and result.testsRun and not result.skipped and not result.expectedFailures else 1)
