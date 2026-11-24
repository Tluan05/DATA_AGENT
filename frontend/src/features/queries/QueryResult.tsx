import { DataTable } from "../../components/DataTable";
import type { QueryResult as Result } from "./types";

// Trình bày preview theo giới hạn server; không gọi số dòng trả về là tổng số dòng khớp.
export function QueryResult({
  result,
  onEvidence,
}: {
  result: Result;
  onEvidence: () => void;
}) {
  return (
    <section className="card">
      <div className="section-heading">
        <div>
          <h2>Kết quả truy vấn</h2>
          <p>
            {result.rows.length} dòng hiển thị · Phiên bản{" "}
            {result.dataset_version}
          </p>
        </div>
        <button className="button secondary" onClick={onEvidence}>
          Xem bằng chứng ↗
        </button>
      </div>
      {result.truncated && (
        <div className="notice warning" role="status">
          Kết quả đã bị cắt ở {result.row_limit} dòng. Đây không phải toàn bộ dữ
          liệu khớp truy vấn.
        </div>
      )}
      <DataTable
        caption="Kết quả SQL"
        columns={result.columns}
        rows={result.rows}
      />
    </section>
  );
}
