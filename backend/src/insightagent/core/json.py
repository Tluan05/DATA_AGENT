"""JSON canonical cho fingerprint/evidence, không phụ thuộc connector."""
import hashlib
import json


def canonical_json(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def canonical_sha256(value) -> str:
    """SHA-256 hex của canonical JSON; nơi ghi và nơi kiểm checksum phải dùng chung hàm này."""
    return hashlib.sha256(canonical_json(value)).hexdigest()
