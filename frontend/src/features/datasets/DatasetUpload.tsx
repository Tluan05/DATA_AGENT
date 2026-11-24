import { useRef, useState, type FormEvent } from "react";
import { ErrorMessage } from "../../components/ErrorMessage";

// Kiểm tra sơ bộ file trước khi gửi; backend vẫn là nơi xác thực nội dung chính thức.
// Chỉ bỏ file đã chọn khi upload thành công để người dùng có thể thử lại sau lỗi.
export function DatasetUpload({
  disabled,
  onUpload,
  versionMode = false,
}: {
  disabled: boolean;
  onUpload: (file: File) => Promise<boolean>;
  versionMode?: boolean;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  // Chỉ kiểm đuôi/kích thước ở client; kết quả onUpload quyết định có xóa file đã chọn hay không.
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!file || disabled) return;
    if (!file.name.toLowerCase().endsWith(".csv")) {
      setError("Chỉ nhận file .csv.");
      return;
    }
    if (!file.size || file.size > 128 * 1024 * 1024) {
      setError("File phải có dữ liệu và không vượt quá 128 MiB.");
      return;
    }
    setError(null);
    if (await onUpload(file)) {
      setFile(null);
      if (input.current) input.current.value = "";
    }
  }
  return (
    <form onSubmit={submit} className="upload-form">
      <label className="file-zone">
        <span className="upload-symbol" aria-hidden="true">
          ↑
        </span>
        <strong>
          {file
            ? file.name
            : versionMode
              ? "Chọn CSV cập nhật"
              : "Chọn dữ liệu của bạn"}
        </strong>
        <span>CSV · UTF-8 · Tối đa 128 MiB</span>
        <input
          ref={input}
          type="file"
          accept=".csv,text/csv"
          disabled={disabled}
          aria-label={versionMode ? "File CSV phiên bản mới" : "File CSV mới"}
          onChange={(event) => {
            setFile(event.target.files?.[0] ?? null);
            setError(null);
          }}
        />
      </label>
      <ErrorMessage message={error} />
      <button className="button primary full" disabled={disabled || !file}>
        {versionMode ? "Tạo phiên bản mới" : "Tải lên & khám phá"}
        <span aria-hidden="true"> ↗</span>
      </button>
    </form>
  );
}
