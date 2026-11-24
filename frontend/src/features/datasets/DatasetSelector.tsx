import { useState, type FormEvent } from "react";

// Mở dataset bằng ID/version do backend chưa có endpoint liệt kê toàn bộ dataset.
export function DatasetSelector({
  disabled,
  onOpen,
}: {
  disabled: boolean;
  onOpen: (id: string, version: number) => void;
}) {
  const [id, setId] = useState("");
  const [version, setVersion] = useState("1");
  // Chỉ mở version nguyên dương cụ thể; không tự chuyển về phiên bản mới nhất.
  function submit(event: FormEvent) {
    event.preventDefault();
    const number = Number(version);
    if (id.trim() && Number.isSafeInteger(number) && number > 0)
      onOpen(id.trim(), number);
  }
  return (
    <form onSubmit={submit} className="stack">
      <label>
        Dataset ID
        <input
          value={id}
          onChange={(e) => setId(e.target.value)}
          placeholder="Dán ID dataset đã lưu"
          required
          disabled={disabled}
        />
      </label>
      <div className="form-row">
        <label>
          Phiên bản
          <input
            type="number"
            min="1"
            step="1"
            value={version}
            onChange={(e) => setVersion(e.target.value)}
            required
            disabled={disabled}
          />
        </label>
        <button className="button secondary" disabled={disabled || !id.trim()}>
          Mở dataset
        </button>
      </div>
    </form>
  );
}
