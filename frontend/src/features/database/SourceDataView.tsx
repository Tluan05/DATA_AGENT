import { useEffect, useRef, useState } from "react";
import { DataTable } from "../../components/DataTable";
import { ErrorMessage } from "../../components/ErrorMessage";
import { request, errorMessage } from "../../lib/http";
import type { QueryEvidence } from "./types";

// Metadata tối thiểu để hiển thị schema và tạo truy vấn inspect trên bảng đã được cấp phép.
type TableSchema = {
  name: string;
  columns: { name: string; data_type: string; nullable: boolean }[];
  primary_key: string[];
};
type Context = { source_id: string; schema_revision: string; tables: TableSchema[] };
// Tên cột từ metadata vẫn là dữ liệu: quote identifier, rồi backend kiểm tra lại policy.
function identifier(name: string) {
  return `"${name.replaceAll('"', '""')}"`;
}

// Tách đọc schema và đọc dòng dữ liệu: đổi bảng chỉ nạp context, không tự chạy SQL.
export function SourceDataView({ sourceId, tables, selectedTable, onSelectTable, agentBusy }: {
  sourceId: string;
  tables: string[];
  selectedTable: string;
  onSelectTable: (table: string) => void;
  agentBusy: boolean;
}) {
  const [context, setContext] = useState<Context | null>(null);
  const [preview, setPreview] = useState<QueryEvidence | null>(null);
  const [rowLimit, setRowLimit] = useState(50);
  const [loadingSchema, setLoadingSchema] = useState(false);
  const [loadingData, setLoadingData] = useState(false);
  const [error, setError] = useState("");
  const query = useRef<AbortController | null>(null);
  const schema = context?.tables.find((table) => table.name === selectedTable);

  // Hủy chờ và bỏ kết quả cũ khi nguồn/bảng đổi; response đến muộn không cập nhật vùng mới.
  useEffect(() => {
    const controller = new AbortController();
    query.current?.abort();
    setContext(null); setPreview(null); setError(""); setLoadingData(false);
    if (!selectedTable) { setLoadingSchema(false); return; }
    setLoadingSchema(true);
    request<Context>(`/sources/${sourceId}/context`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tables: [selectedTable] }), signal: controller.signal,
    }).then((data) => {
      if (!controller.signal.aborted) setContext(data);
    }).catch((e) => {
      if (!controller.signal.aborted) setError(errorMessage(e));
    }).finally(() => {
      if (!controller.signal.aborted) setLoadingSchema(false);
    });
    return () => { controller.abort(); query.current?.abort(); };
  }, [sourceId, selectedTable]);

  // Chỉ đọc record khi người dùng bấm; không tự query khi mở tab/refresh hay retry.
  async function showData() {
    if (!schema || !context || loadingData || agentBusy) return;
    query.current?.abort();
    const controller = new AbortController();
    query.current = controller;
    setLoadingData(true); setPreview(null); setError("");
    const columns = schema.columns.map((column) => identifier(column.name)).join(", ");
    const tableName = schema.name.split(".").map(identifier).join(".");
    // Ưu tiên thứ tự khóa chính để preview ổn định; không tự suy khóa từ tên cột.
    const ordering = schema.primary_key.length ? ` ORDER BY ${schema.primary_key.map(identifier).join(", ")}` : "";
    try {
      // Gửi revision đã đọc cùng metric inspect; backend vẫn kiểm policy và schema trước thực thi.
      const result = await request<QueryEvidence>(`/sources/${sourceId}/query`, {
        method: "POST", headers: { "Content-Type": "application/json" }, signal: controller.signal,
        body: JSON.stringify({ sql: `SELECT ${columns} FROM ${tableName}${ordering}`,
          tables: [schema.name], schema_revision: context.schema_revision, metric: "inspect", row_limit: rowLimit }),
      });
      if (!controller.signal.aborted) setPreview(result);
    } catch (e) {
      if (!controller.signal.aborted) setError(errorMessage(e));
    } finally {
      if (!controller.signal.aborted) setLoadingData(false);
    }
  }

  return <section aria-label="Xem dữ liệu database" className="source-data-view">
    <h2>Xem dữ liệu</h2>
    <p>Chọn bảng để xem cấu trúc và đọc dữ liệu trực tiếp. Phần này không cần gọi AI.</p>
    <div className="data-preview-controls">
      <label>Bảng dữ liệu
        <select aria-label="Bảng dữ liệu" value={selectedTable} onChange={(event) => onSelectTable(event.target.value)}>
          {!tables.length && <option value="">Chưa có bảng</option>}
          {tables.map((table) => <option key={table} value={table}>{table}</option>)}
        </select>
      </label>
      <label>Số dòng tối đa
        <select aria-label="Số dòng tối đa" value={rowLimit} disabled={loadingData} onChange={(event) => { setRowLimit(Number(event.target.value)); setPreview(null); }}>
          {[25, 50, 100, 500].map((limit) => <option key={limit} value={limit}>{limit}</option>)}
        </select>
      </label>
      <button className="button primary" disabled={!schema || loadingSchema || loadingData || agentBusy} onClick={showData}>
        {loadingData ? "Đang đọc dữ liệu…" : "Đọc dữ liệu"}
      </button>
    </div>
    {agentBusy && <p role="status">Đợi câu hỏi đang xử lý xong để đọc dữ liệu.</p>}
    {loadingSchema && <p role="status">Đang đọc cấu trúc bảng…</p>}
    <ErrorMessage message={error} />
    {schema && <details className="schema-preview">
      <summary>Cấu trúc bảng · {schema.columns.length} cột</summary>
      <DataTable caption={`Cấu trúc ${schema.name}`} columns={["Cột", "Kiểu dữ liệu", "Có thể thiếu", "Khóa chính"]}
        rows={schema.columns.map((column) => ({ "Cột": column.name, "Kiểu dữ liệu": column.data_type,
          "Có thể thiếu": column.nullable ? "Có" : "Không", "Khóa chính": schema.primary_key.includes(column.name) ? "Có" : "" }))} />
    </details>}
    {!preview && !loadingData && schema && <p>Bấm “Đọc dữ liệu” để xem các dòng trong bảng.</p>}
    {preview && <>
      <p role="status">Đang hiển thị {preview.rows.length} dòng của {selectedTable}.
        {preview.truncated ? ` Kết quả bị cắt ở ${preview.row_limit} dòng; không phải toàn bộ bảng.` : ""}
      </p>
      <DataTable columns={preview.columns} rows={preview.rows} caption={`Dữ liệu ${selectedTable}`} />
      <p>Đọc lúc {preview.created_at}. Bấm “Đọc dữ liệu” để lấy kết quả mới.</p>
      <details><summary>Bằng chứng lần đọc</summary>
        <pre>{preview.sql}</pre>
        <dl><dt>Result ID</dt><dd>{preview.result_id}</dd>
          <dt>Nguồn</dt><dd>{preview.source_id}</dd>
          <dt>Schema revision</dt><dd>{preview.schema_revision}</dd>
          <dt>Semantic version</dt><dd>{preview.semantic_version}</dd>
          <dt>Checksum kết quả</dt><dd>{preview.artifact_sha256}</dd></dl>
        <p>Checksum xác minh kết quả đã lưu, không phải toàn bộ DB. Độ mới upstream: {preview.upstream_updated_at ?? "chưa xác định"}.</p>
      </details>
    </>}
  </section>;
}
