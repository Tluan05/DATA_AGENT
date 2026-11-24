import { DataTable } from "../../components/DataTable";
import type { DatasetVersion } from "./types";

// Hiển thị profile API đã tính; tỷ lệ thiếu chỉ suy ra từ số ô thiếu và tổng dòng.
// Các cột DuckDB hiện được giữ dạng chuỗi, không gán nhãn kiểu số/ngày suy đoán.
export function DatasetProfile({ dataset }: { dataset: DatasetVersion }) {
  const profile = dataset.profile;
  return (
    <div className="stack section-stack">
      <section className="card">
        <div className="section-heading">
          <div>
            <h2>Cấu trúc & chất lượng</h2>
            <p>Tên cột đã chuẩn hóa để sử dụng trong truy vấn SQL.</p>
          </div>
          <span className="tag">{profile.column_count} cột</span>
        </div>
        <DataTable
          caption="Chất lượng từng cột"
          columns={["Cột gốc", "Tên SQL", "Lưu trữ", "Ô thiếu", "Tỷ lệ thiếu"]}
          rows={profile.columns.map((column) => ({
            "Cột gốc": column.source,
            "Tên SQL": column.name,
            "Lưu trữ": "Chuỗi",
            "Ô thiếu": column.missing,
            "Tỷ lệ thiếu": `${(profile.row_count ? (column.missing / profile.row_count) * 100 : 0).toFixed(1)}%`,
          }))}
        />
      </section>
      <section className="card">
        <div className="section-heading">
          <div>
            <h2>Xem trước dữ liệu</h2>
            <p>Mẫu tối đa 5 dòng từ CSV nguồn.</p>
          </div>
          <span className="tag">{profile.sample.length} dòng mẫu</span>
        </div>
        <DataTable
          caption="Mẫu dữ liệu nguồn"
          columns={dataset.columns.map((column) => column.name)}
          rows={profile.sample}
        />
      </section>
      <p className="footnote">
        Dòng trùng là bản ghi trùng hoàn toàn; chưa đồng nghĩa với đơn hàng bị
        trùng nghiệp vụ.
      </p>
    </div>
  );
}
