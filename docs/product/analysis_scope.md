# Phạm vi phân tích

InsightAgent phục vụ một người phân tích trên máy local. Nhánh file giữ nền tảng
CSV 0.2: upload, hồ sơ chất lượng và truy vấn đọc theo version. Nhánh PostgreSQL
demo hiện có hỏi đáp bằng model local, khám phá schema/PK/FK, QueryPlan/compiler
và evidence live; chất lượng model chưa đạt nghiệm thu MVP. Online Retail II là
dữ liệu để nghiên cứu nghiệp vụ, KPI thật chưa được phê duyệt. [Hợp đồng V1](v1_contract.md)
ghi rõ phạm vi hiện tại và phần còn thiếu.

| Thành phần | Phạm vi hiện tại |
| --- | --- |
| Nguồn phát triển | `data/online_retail_II.csv` (đặt local, không commit) |
| Đơn vị quan sát | Dòng hàng hoặc dòng điều chỉnh trên hóa đơn |
| EDA | [Notebook hồ sơ dữ liệu](../../notebooks/01_data_profile.ipynb) |
| Kiểm chứng phép tính | Fixture giả lập 24 dòng, 12 đơn trong `fixtures/kpi_reference.csv` |
| Artifact EDA | Ba JSON trong `outputs/analysis/`, tạo bằng `insightagent-analyze` |
| Artifact file | CSV bất biến, DuckDB và evidence truy vấn trong `var/`; metadata trong SQLite hoặc PostgreSQL |
| Nguồn live demo | Bốn bảng bán hàng giả lập trong PostgreSQL riêng, dữ liệu không được coi là Online Retail II |
| Artifact live | Result bất biến có source/schema/semantic revision, SQL, thời điểm và checksum artifact; không phải checksum toàn DB |
| Trạng thái nghiệp vụ | Chưa phê duyệt nguồn gốc bản CSV và quy tắc KPI |

`Invoice` lặp giữa nhiều dòng; cặp `Invoice`–`StockCode` cũng chưa được xác nhận là khóa duy nhất. Vì vậy số dòng hoặc mã hóa đơn không tự động là số đơn hàng nghiệp vụ. Bộ Olist trong `data/olist/` được giữ riêng cho giai đoạn sau.

Pipeline EDA nằm trong `backend/src/insightagent/analysis/`, chạy qua CLI giữ nguyên
`insightagent-analyze` hoặc module `insightagent.analysis.pipeline`. API/MCP là adapter,
`services/` giữ use case, `database/` giữ connector/policy/worker/catalog và
`evidence/` giữ artifact. Đây vẫn là một package Python, không phải nhiều service
độc lập. Chuyển thư mục không đổi raw data, snapshots, volume hoặc bằng chứng cũ.

Luồng Agent hiện chỉ áp dụng contract PostgreSQL demo đã đăng ký, không tự biến
CSV bất kỳ thành nguồn hỏi đáp đã ánh xạ. Không tự xóa trùng, điền thiếu, đảo dấu
số âm hay công bố KPI thật. Cần xác nhận nguồn gốc CSV, quyền sử dụng, chính sách
doanh thu, hoàn/hủy, múi giờ, đơn vị tiền và định nghĩa dòng trùng trước khi mở rộng.
