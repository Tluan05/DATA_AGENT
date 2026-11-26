import type { CellValue } from "../../lib/types";

// Cùng một hợp đồng evidence cho kết quả Agent và lần đọc bảng PostgreSQL.
// Thời điểm query/checksum chỉ mô tả kết quả đã lưu, không xác nhận độ mới toàn bộ DB.
export type QueryEvidence = {
  result_id: string;
  source_id: string;
  sql: string;
  created_at: string;
  schema_revision: string;
  semantic_version: string;
  artifact_sha256: string;
  rows: Record<string, CellValue>[];
  columns: string[];
  truncated: boolean;
  row_limit: number;
  upstream_updated_at: string | null;
};
