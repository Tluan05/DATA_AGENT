"""Thời gian UTC dùng chung, không phụ thuộc catalog/database."""
from datetime import datetime, timezone


def now_utc() -> str:
    """Chuỗi ISO có múi giờ cho metadata/evidence, không đại diện freshness upstream."""
    return datetime.now(timezone.utc).isoformat()
