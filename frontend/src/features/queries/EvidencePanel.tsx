import { useEffect, useRef, useState } from "react";
import { getEvidence } from "./api";
import type { QueryResult } from "./types";
import { ErrorMessage } from "../../components/ErrorMessage";
import { LoadingState } from "../../components/LoadingState";
import { errorMessage } from "../../lib/http";

// Hiển thị nguồn của kết quả, hỗ trợ đọc lại JSON đã lưu và tải bản sao về máy.
// Hủy request khi rời panel để không cập nhật state sau khi unmount.
export function EvidencePanel({ result }: { result: QueryResult | null }) {
  const [stored, setStored] = useState<QueryResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  if (!result)
    return (
      <div className="empty-inline">
        Chạy một truy vấn SQL để tạo bằng chứng.
      </div>
    );
  const evidence = stored ?? result;
  // Chỉ GET artifact theo result_id; việc đọc lại không tạo truy vấn hoặc evidence mới.
  async function reload() {
    if (!result || busy) return;
    const current = new AbortController();
    controller.current = current;
    setBusy(true);
    setError(null);
    try {
      const response = await getEvidence(result.result_id, current.signal);
      if (!current.signal.aborted) setStored(response);
    } catch (failure) {
      if (!current.signal.aborted) setError(errorMessage(failure));
    } finally {
      if (!current.signal.aborted) setBusy(false);
    }
  }
  // Tạo bản sao JSON đang hiển thị rồi thu hồi URL tạm sau khi kích hoạt tải xuống.
  function download() {
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(evidence, null, 2)], {
        type: "application/json",
      }),
    );
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${evidence.result_id}.json`;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return (
    <section className="card evidence-card">
      <div className="section-heading">
        <div>
          <h2>Bằng chứng truy vấn</h2>
          <p>Đối chiếu kết quả với nguồn và phiên bản dữ liệu.</p>
        </div>
        <span className="tag green">
          {stored ? "Đã đọc lại từ server" : "Từ phản hồi truy vấn"}
        </span>
      </div>
      <dl className="evidence-details">
        <div>
          <dt>Result ID</dt>
          <dd>{evidence.result_id}</dd>
        </div>
        <div>
          <dt>Dataset ID</dt>
          <dd>{evidence.dataset_id}</dd>
        </div>
        <div>
          <dt>Phiên bản</dt>
          <dd>{evidence.dataset_version}</dd>
        </div>
        <div>
          <dt>Tạo lúc</dt>
          <dd>{new Date(evidence.created_at).toLocaleString("vi-VN")}</dd>
        </div>
        <div className="wide">
          <dt>SHA-256 của CSV nguồn</dt>
          <dd>{evidence.source_sha256}</dd>
        </div>
        <div>
          <dt>Dòng hiển thị / giới hạn</dt>
          <dd>
            {evidence.rows.length} / {evidence.row_limit}
          </dd>
        </div>
        <div>
          <dt>Kết quả bị cắt</dt>
          <dd>{evidence.truncated ? "Có" : "Không"}</dd>
        </div>
      </dl>
      <h3>SQL đã thực thi</h3>
      <pre className="code-block">{evidence.sql}</pre>
      <div className="actions">
        <button className="button primary" disabled={busy} onClick={reload}>
          {busy ? <LoadingState label="Đang đọc…" /> : "Đọc lại từ backend"}
        </button>
        <button className="button secondary" onClick={download}>
          Tải JSON ↓
        </button>
      </div>
      <ErrorMessage message={error} />
      <details className="json-details">
        <summary>Xem JSON đầy đủ</summary>
        <pre>{JSON.stringify(evidence, null, 2)}</pre>
      </details>
    </section>
  );
}
