# Dữ liệu và giới hạn phân tích

## Nguồn đang dùng

- `data/online_retail_II.csv`: bộ phát triển hiện tại, 1.067.371 dòng và 8 cột ở lần kiểm tra gần nhất. Notebook tính lại từ file, không gắn cứng các con số này.
- `data/data_test/`: 9 bảng Olist, giữ nguyên để đánh giá sau; notebook không đọc các dòng trong bộ này.

Tên/schema của file local phù hợp Online Retail II, nhưng chưa có lịch sử chuyển đổi từ XLSX gốc sang CSV. Nguồn đối chiếu trước đây: [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online%2Bretail%2Bii), Chen, D. (2012), DOI 10.24432/C5CG6D. Trang [Olist trên Kaggle](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) là nguồn ứng viên; quyền phân phối bản local chưa được xác minh. Không đăng lại raw data theo mặc định.

## Từ điển tám cột

| Cột | Cách đọc và ý nghĩa |
| --- | --- |
| Invoice | Chuỗi mã hóa đơn; có thể có tiền tố chữ; không phải khóa duy nhất của dòng |
| StockCode | Chuỗi mã hàng hoặc điều chỉnh; không ép thành số |
| Description | Mô tả; có dữ liệu thiếu |
| Quantity | Số lượng; yêu cầu số hữu hạn/nguyên để thống kê; số âm chưa tự động là lỗi |
| InvoiceDate | Ngày giờ dạng `%Y-%m-%d %H:%M:%S`; chưa xác nhận múi giờ |
| Price | Đơn giá; thống kê số thực để mô tả; chưa chốt tax/discount, không tính doanh thu bằng giả định |
| Customer ID | Mã khách hàng dạng chuỗi; giữ nguyên cả dạng `13085.0` và ô thiếu |
| Country | Nhãn quốc gia gắn record; chưa tự suy nơi giao hàng |

Ô rỗng hoặc toàn khoảng trắng là thiếu. Chuỗi `NA`, `null`, `0` được giữ nguyên; khi nằm trong cột số/ngày mà không đọc được, chúng được tính là sai kiểu. Số không hữu hạn và Quantity không nguyên bị đếm sai kiểu, không đưa vào thống kê số. Dữ liệu gốc không bị sửa.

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

`Quantity * Price` chưa được xác nhận là doanh thu thuần. Mean/std/percentile trong notebook chỉ là thống kê mô tả. Khi cần tính tiền nghiệp vụ chính xác sẽ xác định quy tắc và cách tính phù hợp ở bước đó.

## Việc tiếp theo

Rà lại các bất thường, xác nhận ngữ nghĩa với nguồn dữ liệu, rồi thử các quy tắc xử lý trên bản sao trong notebook. Chỉ tách thành module hệ thống khi có chức năng cụ thể cần tái sử dụng.

## Notebook theo task

Chi tiết công thức và trạng thái KPI nằm tại [task 02](../notebooks/02_dinh_nghia_kpi.ipynb); đáp án tính tay nằm tại [task 03](../notebooks/03_kiem_chung_kpi_tinh_tay.ipynb). Dùng [task 04](../notebooks/04_ket_luan_va_ban_giao.ipynb) để ghi kết luận và rà checklist, không đánh đồng kết quả giả lập với KPI thật.
