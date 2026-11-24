import { useEffect, useRef, useState, type FormEvent } from "react";
import { executeQuery } from "./api";
import type { QueryResult as Result } from "./types";
import type { DatasetVersion } from "../datasets/types";
import { errorMessage } from "../../lib/http";
import { ErrorMessage } from "../../components/ErrorMessage";
import { LoadingState } from "../../components/LoadingState";
import { QueryResult } from "./QueryResult";

// Chạy query có trạng thái chờ/lỗi; hủy việc chờ khi component bị tháo khỏi trang.
// Workspace gắn key theo dataset/version để kết quả đến muộn không lọt sang dataset mới.
export function SqlPanel({
  dataset,
  result,
  onResult,
  onEvidence,
}: {
  dataset: DatasetVersion;
  result: Result | null;
  onResult: (result: Result | null) => void;
  onEvidence: () => void;
}) {
  const [sql, setSql] = useState("SELECT * FROM records LIMIT 20");
  const [limit, setLimit] = useState("100");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  // Kiểm giới hạn trước khi gửi và xóa kết quả cũ, tránh gắn evidence cũ với SQL đang chạy.
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || !sql.trim()) return;
    const rowLimit = Number(limit);
    if (!Number.isInteger(rowLimit) || rowLimit < 1 || rowLimit > 500) {
      setError("Giới hạn dòng phải là số nguyên từ 1 đến 500.");
      return;
    }
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    setBusy(true);
    setError(null);
    onResult(null);
    try {
      const response = await executeQuery(
        dataset.dataset_id,
        dataset.version,
        sql,
        rowLimit,
        current.signal,
      );
      if (!current.signal.aborted) onResult(response);
    } catch (failure) {
      if (!current.signal.aborted) setError(errorMessage(failure));
    } finally {
      if (!current.signal.aborted) setBusy(false);
    }
  }
  return (
    <div className="stack section-stack">
      <section className="card query-card">
        <div className="section-heading">
          <div>
            <h2>Truy vấn dữ liệu</h2>
            <p>
              Một câu SELECT trên bảng <code>records</code>.
            </p>
          </div>
          <span className="tag green">Chỉ đọc</span>
        </div>
        <form onSubmit={submit} className="stack">
          <div className="query-examples">
            <span>Bắt đầu với</span>
            <button
              type="button"
              disabled={busy}
              onClick={() => setSql("SELECT * FROM records LIMIT 20")}
            >
              20 dòng đầu
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                setSql("SELECT COUNT(*) AS row_count FROM records")
              }
            >
              Đếm số dòng
            </button>
          </div>
          <label className="sql-label" htmlFor="sql">
            Câu lệnh SQL
          </label>
          <textarea
            id="sql"
            spellCheck={false}
            value={sql}
            onChange={(e) => setSql(e.target.value)}
            required
            maxLength={4000}
            disabled={busy}
            rows={7}
          />
          <div className="query-footer">
            <label className="limit-label">
              Giới hạn dòng
              <input
                type="number"
                min="1"
                max="500"
                step="1"
                value={limit}
                required
                disabled={busy}
                onChange={(e) => setLimit(e.target.value)}
              />
            </label>
            <button className="button primary" disabled={busy || !sql.trim()}>
              {busy ? (
                <LoadingState label="Đang truy vấn…" />
              ) : (
                <>
                  Chạy truy vấn <span aria-hidden="true">→</span>
                </>
              )}
            </button>
          </div>
        </form>
        <ErrorMessage message={error} />
        <p className="footnote">
          Chưa hỗ trợ JOIN, CTE hoặc truy vấn con. Cột số đang lưu dạng chuỗi;
          dùng TRY_CAST khi tính toán.
        </p>
      </section>
      {result ? (
        <QueryResult result={result} onEvidence={onEvidence} />
      ) : (
        !busy && (
          <div className="empty-inline">
            <span aria-hidden="true">↳</span> Kết quả và bằng chứng sẽ xuất hiện
            sau khi chạy truy vấn.
          </div>
        )
      )}
    </div>
  );
}
