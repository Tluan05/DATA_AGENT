// Kiểu ô dùng chung cho CSV và PostgreSQL; chuỗi giữ mã có số 0 đầu và Decimal.
// Không ép giá trị trông giống số thành number vì có thể làm mất độ chính xác hoặc mã gốc.
export type CellValue = string | number | boolean | null;
