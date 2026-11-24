// Giữ cả tên cột gốc và tên chuẩn hóa để SQL vẫn truy ngược được về CSV nguồn.
export interface ColumnProfile {
  source: string;
  name: string;
  missing: number;
}
// Metadata của snapshot bất biến; thay file tạo version mới thay vì sửa version đang xem.
export interface DatasetVersion {
  dataset_id: string;
  version: number;
  sha256: string;
  byte_size: number;
  row_count: number;
  columns: ColumnProfile[];
  profile: {
    row_count: number;
    column_count: number;
    columns: ColumnProfile[];
    sample: Record<string, string>[];
    exact_duplicate_excess_rows: number;
  };
  created_at: string;
}
// Tham chiếu local cho thao tác mở lại; không chứa raw CSV hoặc nội dung kết quả.
export interface RecentDataset {
  id: string;
  version: number;
  label: string;
}
