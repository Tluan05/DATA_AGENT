import type { CellValue } from "../../lib/types";

// Evidence CSV gắn một version cụ thể; rows có thể chỉ là phần đầu khi truncated=true.
export interface QueryResult {
  result_id: string;
  dataset_id: string;
  dataset_version: number;
  source_sha256: string;
  sql: string;
  columns: string[];
  rows: Record<string, CellValue>[];
  truncated: boolean;
  row_limit: number;
  created_at: string;
}
