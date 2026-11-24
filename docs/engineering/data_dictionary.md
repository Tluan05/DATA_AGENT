# Dữ liệu và giới hạn phân tích

Tài liệu này mô tả nhánh CSV/EDA Online Retail II, không phải semantic contract
của bốn bảng PostgreSQL giả lập. Nguồn live có schema/PK/FK, grain, currency và
eligibility riêng trong [hướng dẫn PostgreSQL](live-database.md); không áp dụng
quy tắc demo đó để phê duyệt KPI Online Retail II.

## Nguồn đang dùng

- `data/online_retail_II.csv`: bộ phát triển hiện tại, 1.067.371 dòng và 8 cột ở lần kiểm tra gần nhất. Pipeline tính lại từ file, không gắn cứng các con số này.
- `data/olist/`: 9 bảng Olist, giữ nguyên để đánh giá sau; pipeline hiện không đọc các dòng trong bộ này.

Tên/schema của file local phù hợp Online Retail II, nhưng chưa có lịch sử chuyển đổi từ XLSX gốc sang CSV. Nguồn đối chiếu trước đây: [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online%2Bretail%2Bii), Chen, D. (2012), DOI 10.24432/C5CG6D. Trang [Olist trên Kaggle](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) là nguồn ứng viên; quyền phân phối bản local chưa được xác minh. Không đăng lại raw data theo mặc định.

## Từ điển tám cột

| Cột | Cách đọc và ý nghĩa |
| --- | --- |
| Invoice | Chuỗi mã hóa đơn; có thể có tiền tố chữ; không phải khóa duy nhất của dòng |
| StockCode | Chuỗi mã hàng hoặc điều chỉnh; không ép thành số |
| Description | Mô tả; có dữ liệu thiếu |
| Quantity | Số lượng; đọc trực tiếp từ chuỗi thành số nguyên hữu hạn trong miền Int64; số âm chưa tự động là lỗi |
| InvoiceDate | Ngày giờ dạng `%Y-%m-%d %H:%M:%S`; chưa xác nhận múi giờ |
| Price | Đơn giá; thống kê số thực để mô tả; chưa chốt tax/discount, không tính doanh thu bằng giả định |
| Customer ID | Mã khách hàng dạng chuỗi; giữ nguyên cả dạng `13085.0` và ô thiếu |
| Country | Nhãn quốc gia gắn record; chưa tự suy nơi giao hàng |

Ô rỗng hoặc toàn khoảng trắng là thiếu. Chuỗi `NA`, `null`, `0` được giữ nguyên; khi nằm trong cột số/ngày mà không đọc được, chúng được tính là sai kiểu. Số không hữu hạn, Quantity không nguyên hoặc ngoài miền Int64 bị đếm sai kiểu, không đưa vào thống kê số. Dữ liệu gốc không bị sửa.

## Những gì có thể kết luận

Có thể mô tả số dòng/cột, thiếu/trùng/sai kiểu, phân bố số lượng/đơn giá và số dòng theo tháng/quốc gia. Không cộng các dấu hiệu chồng lấp thành tổng số dòng lỗi. Dòng trùng hoàn toàn chưa chứng minh trùng nghiệp vụ vì chưa có line ID đáng tin cậy.

Dữ liệu quan sát từ 01/12/2009 đến 09/12/2011. Tháng cuối chưa đủ tháng; sự hiện diện của record không chứng minh các tháng khác đầy đủ. Hóa đơn tiền tố C hoặc Quantity âm không đủ để đếm đơn trả hàng theo đơn gốc.

## KPI chưa đủ điều kiện

| KPI | Điều còn thiếu |
| --- | --- |
| Doanh thu | Chốt gross/net, tax/discount, hủy/điều chỉnh và quy tắc dòng trùng |
| Lợi nhuận | Không có giá vốn/chi phí đã được định nghĩa |
| Tỷ lệ trả hàng | Thiếu liên kết về đơn gốc và chính sách hoàn một phần |
| Tăng trưởng tháng | Chưa chốt doanh thu, múi giờ và kỳ đầy đủ |

`Quantity * Price` chưa được xác nhận là doanh thu thuần. Mean/std/percentile trong hồ sơ EDA chỉ là thống kê mô tả. Khi cần tính tiền nghiệp vụ chính xác sẽ xác định quy tắc và cách tính phù hợp ở bước đó.

## Việc tiếp theo

Xác nhận ngữ nghĩa và nguồn gốc dữ liệu, rà các dấu hiệu bất thường, rồi ghi quy tắc xử lý có người phê duyệt. Mọi biến đổi sau đó cần chạy trên bản sao và có kiểm thử hồi quy; raw CSV giữ nguyên.

## Điểm đọc kết quả

[Notebook EDA](../../notebooks/01_data_profile.ipynb) hiển thị bảng mô tả. Hợp đồng KPI và kiểm chứng phép tính được tạo bởi `backend/src/insightagent/analysis/` và lưu tại `outputs/analysis/` sau khi chạy `insightagent-analyze` hoặc module canonical `insightagent.analysis.pipeline`. Trạng thái và giới hạn hiện tại được giải thích trong [báo cáo](../reports/analysis_report.md).

Việc chuyển source sang `backend/` không đổi đường dẫn/bytes raw data hoặc
artifact cũ. Hàm kiểm SHA-256 dùng chung ở `backend/src/insightagent/core/hashing.py`;
hash chỉ kiểm integrity theo evidence/catalog, không xác nhận ngữ nghĩa nghiệp vụ.
