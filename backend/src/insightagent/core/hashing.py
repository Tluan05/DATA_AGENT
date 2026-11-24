"""Hash nội dung file dùng chung integrity; không đọc nguồn khi import."""
import hashlib
from pathlib import Path


def hash_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
