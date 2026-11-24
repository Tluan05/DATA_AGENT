# Báo cáo phân tích dữ liệu demo InsightAgent

**Trạng thái hiện tại:** kiểm tra kỹ thuật `PASSED`; phê duyệt nghiệp vụ `PENDING`; KPI trên dữ liệu thật `NOT_READY`. Kết quả này phản ánh nguồn CSV local ở thời điểm chạy, không xác thực xuất xứ file hay định nghĩa kinh doanh.

## Luồng xử lý

```text
data/online_retail_II.csv ──> data_profile.py ─┐
                          └─> contracts.py ─────┼─> summary.py ─> trạng thái
fixtures/kpi_reference.csv ─> kpi_reference.py ─┘
                         pipeline.py ─> outputs/analysis/*.json
```

Chạy `insightagent-analyze` từ môi trường đã cài theo [hướng dẫn phát triển](../engineering/development.md). Lệnh kiểm tra toàn bộ đầu vào và điều kiện trước khi ghi ba JSON. [Notebook EDA](../../notebooks/01_data_profile.ipynb) trình bày các bảng khám phá, không giữ logic cốt lõi hoặc đóng vai trò bước phụ thuộc của pipeline. Hồi quy tự động nằm trong `tests/`.

## Hồ sơ nguồn hiện tại

| Chỉ tiêu | Kết quả |
| --- | ---: |
| Dòng / cột | 1.067.371 / 8 |
| Khoảng thời gian quan sát | 01/12/2009 07:45 đến 09/12/2011 12:50 |
| `Customer ID` thiếu | 243.007 dòng (22,77%) |
| Dòng trùng hoàn toàn vượt lần đầu | 34.335 dòng |
| `Quantity` âm | 22.950 dòng |
| `Price` âm / bằng 0 | 5 / 6.202 dòng |
| `Invoice` bắt đầu bằng `C` | 19.494 dòng |

Các dấu hiệu có thể chồng lấp. Dòng trùng hoàn toàn chưa chứng minh trùng nghiệp vụ; `Quantity` âm hoặc `Invoice C` chưa đủ xác định một đơn hoàn. Tháng 12/2011 chỉ có dữ liệu đến ngày 09; sự hiện diện của dữ liệu không chứng minh những tháng khác đầy đủ. Xem [từ điển dữ liệu](../engineering/data_dictionary.md) để biết cách đọc tám cột.

## Hợp đồng KPI

| KPI | Trạng thái | Điều kiện chưa đáp ứng |
| --- | --- | --- |
| Doanh thu | `NEEDS_CONFIRMATION` | Gross/net, thuế, giảm giá, hủy và điều chỉnh chưa được chốt |
| Lợi nhuận | `UNSUPPORTED` | Không có chi phí được định nghĩa |
| Tỷ lệ trả hàng | `UNSUPPORTED` | Không có liên kết hoàn về đơn gốc |
| Tăng trưởng tháng | `NEEDS_CONFIRMATION` | Phụ thuộc doanh thu, múi giờ và hai tháng đầy đủ |

Fixture giả lập 24 dòng và 12 đơn cho kết quả tham chiếu: tháng 01/2026 doanh thu 600, lợi nhuận 240, tỷ lệ trả hàng 33,33%; tháng 02/2026 lần lượt là 750, 300 và 16,67%; tăng trưởng doanh thu 25%. **11/11 đối chiếu tính tay và 13/13 ca biên đạt.** Những giá trị này chỉ kiểm chứng code với giả định của fixture, không phải số liệu từ Online Retail II.

## Giới hạn kỹ thuật và bước tiếp theo

Bộ đọc hiện kiểm tra số ô từng record bằng `csv.reader`, sau đó nạp toàn bộ nguồn vào pandas và đối chiếu SHA-256. Cách này phát hiện lỗi cấu trúc và thay đổi file trong lúc chạy nhưng dùng nhiều I/O và RAM. Khi tăng quy mô, cần đo thời gian và bộ nhớ rồi cân nhắc chunking hoặc công cụ phù hợp; chưa tuyên bố mức cải thiện khi chưa benchmark.

Trước khi đưa KPI lên giao diện hoặc Agent, cần có người phụ trách phê duyệt nguồn CSV, grain đơn hàng, quy tắc doanh thu/hoàn, bảng chi phí và tiêu chí kỳ đầy đủ. Sau đó mới xây phép tính trên dữ liệu thật cùng bộ test nghiệp vụ và ghi rõ nguồn của từng kết quả.
