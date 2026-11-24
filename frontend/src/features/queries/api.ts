import { request } from "../../lib/http";
import type { QueryResult } from "./types";

// Gửi SQL cho đúng version, không retry để tránh tạo evidence trùng ngoài ý muốn.
export function executeQuery(
  datasetId: string,
  version: number,
  sql: string,
  rowLimit: number,
  signal?: AbortSignal,
) {
  return request<QueryResult>(
    `/datasets/${encodeURIComponent(datasetId)}/versions/${version}/query`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sql, row_limit: rowLimit }),
      signal,
    },
  );
}

// Đọc evidence đã lưu trên server để kiểm chứng khả năng truy xuất lại kết quả.
export function getEvidence(resultId: string, signal?: AbortSignal) {
  return request<QueryResult>(`/results/${encodeURIComponent(resultId)}`, {
    signal,
  });
}
