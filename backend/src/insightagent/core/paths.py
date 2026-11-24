"""Tìm workspace theo marker hoặc cấu hình tường minh, không phụ thuộc độ sâu package."""
import os
from pathlib import Path
import tomllib


def _is_workspace(candidate: Path) -> bool:
    """Chỉ nhận checkout InsightAgent, không coi pyproject của ứng dụng khác là marker."""
    try:
        with (candidate / "pyproject.toml").open("rb") as stream:
            project = tomllib.load(stream).get("project", {})
    except (OSError, UnicodeError, tomllib.TOMLDecodeError):
        return False
    # TOML hợp lệ vẫn có thể dùng project dạng scalar/list ở repository khác.
    # Marker không đúng hình dạng phải bị bỏ qua để tiếp tục tìm checkout nguồn.
    return isinstance(project, dict) and project.get("name") == "insightagent" and any(
        (candidate / source / "insightagent").is_dir() for source in ("backend/src", "src"))


def workspace_root(start: Path | None = None) -> Path:
    """Ưu tiên root được chỉ định; wheel ngoài checkout dùng cwd của ứng dụng."""
    configured = os.getenv("INSIGHTAGENT_PROJECT_ROOT")
    if configured:
        return Path(configured).resolve()
    origins = [start or Path.cwd(), Path(__file__).resolve()]
    for origin in origins:
        current = origin.resolve()
        if current.is_file():
            current = current.parent
        for candidate in (current, *current.parents):
            if _is_workspace(candidate):
                return candidate
    return Path.cwd().resolve()
