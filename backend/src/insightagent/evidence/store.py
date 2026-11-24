"""Evidence immutable: validation/read/publish, giữ tương thích artifact lịch sử."""
import json
import os
import tempfile
from pathlib import Path
from uuid import UUID
from insightagent.core.json import canonical_json, canonical_sha256
from insightagent.domain.results import LiveResult
from insightagent.evidence.validation import validate_evidence
from insightagent.domain.errors import LiveError, QueryRejected


# UUID cố định tên artifact; thiếu/đổi kind live không được rơi vào nhánh CSV.
def read_evidence(root: Path, result_id: str) -> dict:
    try:
        identifier = str(UUID(result_id))
        # Evidence luôn là UTF-8, không phụ thuộc locale của process đọc.
        result = json.loads((root / "results" / f"{identifier}.json").read_text(encoding="utf-8"))
    except (ValueError, OSError):
        raise LiveError("RESULT_NOT_FOUND", "Không tìm thấy result") from None
    return validate_evidence(result, identifier)


def _link_new(directory: Path, name: str, serialized: str, *, prefix: str) -> bool:
    """Ghi file tạm UTF-8 đầy đủ (fsync) rồi hard link sang `name`; không bao giờ ghi đè.

    Trả False khi đích đã tồn tại để caller tự quyết (so nội dung hoặc từ chối).
    Tên tạm riêng tránh hai writer cùng đích thay nội dung của nhau; file tạm luôn bị xóa.
    """
    directory.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory,
                                         prefix=prefix, suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(serialized)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            # Hard link công bố nguyên tử: reader chỉ thấy file hoàn chỉnh.
            os.link(temporary, directory / name)
        except FileExistsError:
            return False
        return True
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _same_json_content(existing: str, serialized: str) -> bool:
    """So nội dung JSON, không so thứ tự khóa/định dạng; file hỏng coi là khác."""
    if existing == serialized:
        return True
    try:
        return canonical_json(json.loads(existing)) == canonical_json(json.loads(serialized))
    except ValueError:
        return False


def _publish_context(directory: Path, revision: str, serialized: str) -> None:
    """Chỉ công bố file hoàn chỉnh; tranh chấp cùng revision không thấy nội dung viết dở.

    Revision đã công bố thì chỉ so nội dung, bỏ qua ghi file tạm/fsync; nhánh link vẫn
    xử lý trường hợp hai writer cùng tạo revision mới. Revision băm JSON đã sắp khóa
    nên cùng revision có thể khác thứ tự khóa (vd. `semantics` trong sources.json được
    sinh lại); so canonical để không khóa nguồn oan, artifact đầu tiên giữ nguyên byte.
    """
    target = directory / f"{revision}.json"
    if target.exists() or not _link_new(directory, target.name, serialized, prefix=".context-"):
        if not _same_json_content(target.read_text(encoding="utf-8"), serialized):
            raise LiveError("CONTEXT_CHANGED", "Artifact context không khớp revision")


class EvidenceStore:
    """Constructor thuần; bootstrap chuẩn bị root, từng lệnh mới ghi artifact."""
    def __init__(self, root: Path):
        self.root = root.resolve()

    def read(self, result_id: str) -> dict:
        return read_evidence(self.root, result_id)

    def publish_context(self, revision: str, serialized: str) -> None:
        _publish_context(self.root / "source-contexts", revision, serialized)

    def write_live(self, content: dict, byte_limit: int) -> LiveResult:
        # Checksum artifact không đại diện toàn trạng thái nguồn PostgreSQL.
        content["artifact_sha256"] = canonical_sha256(content)
        if len(canonical_json(content)) > byte_limit:
            raise LiveError("RESULT_TOO_LARGE", "Evidence gồm checksum vượt ngân sách byte")
        result = LiveResult.model_validate(content)
        self._write(result.result_id, json.dumps(content, ensure_ascii=False, indent=2))
        return result

    def write_csv(self, content: dict, byte_limit: int) -> None:
        # Giữ nguyên byte format CSV evidence cũ, kể cả newline cuối file.
        serialized = json.dumps(content, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if len(serialized.encode("utf-8")) > byte_limit:
            raise QueryRejected("RESULT_TOO_LARGE: Evidence vượt ngân sách byte; cần truy vấn gọn hơn.")
        self._write(content["result_id"], serialized)

    def _write(self, identifier: str, serialized: str) -> None:
        """Publish đầy đủ và không ghi đè result cũ, kể cả khi hai writer trùng ID.

        Cả evidence CSV lẫn live đều ghi UTF-8: ghi theo locale từng lỗi với tiếng Việt
        trên máy không dùng UTF-8 và làm checksum đọc lại không ổn định.
        """
        if not _link_new(self.root / "results", f"{identifier}.json", serialized, prefix=".result-"):
            raise LiveError("RESULT_EXISTS", "Result đã tồn tại; không ghi đè evidence")
