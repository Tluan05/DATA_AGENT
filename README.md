# DataPilot — tuần 1 theo từng task

Mỗi task có một notebook riêng. Phân tích cơ bản vẫn nằm trong notebook; chưa dựng package, CLI hoặc API.

## Task đi đôi với file

| Thứ tự | File | Việc cần làm | Điều kiện hoàn thành |
| --- | --- | --- | --- |
| 00 | [Bài toán và phạm vi](notebooks/00_bai_toan_va_pham_vi.ipynb) | Người dùng, 5 câu hỏi, grain và in/out scope | Người chủ dự án rà soát và chốt phạm vi |
| 01 | [Khám phá dữ liệu đầu vào](notebooks/01_kham_pha_du_lieu_dau_vao.ipynb) | Đọc CSV, thống kê mô tả, thiếu/trùng/sai kiểu, tháng/quốc gia | Đọc đủ dòng, kiểm tra nhất quán đạt, giữ nguyên nguồn |
| 02 | [Định nghĩa KPI](notebooks/02_dinh_nghia_kpi.ipynb) | Công thức, đơn vị, cách đếm, điều kiện và trạng thái từng KPI | Đủ định nghĩa/lý do; rà soát phần nghiệp vụ còn mở |
| 03 | [Kiểm chứng KPI tính tay](notebooks/03_kiem_chung_kpi_tinh_tay.ipynb) | 24 dòng giả lập, đáp án tính tay và các ca biên | 11 so sánh tính tay và 13 ca biên đạt |
| 04 | [Kết luận và bàn giao](notebooks/04_ket_luan_va_ban_giao.ipynb) | Kết luận có bằng chứng, checklist và backlog | Kỹ thuật đạt; ghi rõ các xác nhận còn thiếu |

Đọc theo **00 → 01 → 02 → 03 → 04**. Chạy mỗi file bằng **Restart Kernel and Run All Cells**, không dùng biến của notebook khác. Task 00 và 02 có phần đề xuất cần người chủ dự án rà soát; code chạy thành công không tự biến thành xác nhận nghiệp vụ.

## Cách mở và chạy

Đã có `.venv`. Từ thư mục gốc:

```bash
source .venv/bin/activate
jupyter lab notebooks/
```

Trong JupyterLab/VS Code chọn kernel `.venv/bin/python`. Task 01 đọc toàn bộ CSV vào RAM; Olist trong `data/data_test/` được giữ riêng. Khi đổi dữ liệu hoặc code, chạy lại **01 → 02 → 03 → 04** để cập nhật kết luận.

Khi cài trên máy mới, dùng Python 3.11 trở lên; môi trường đã kiểm tra là Python 3.12.3:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Ba thư viện chính được khóa phiên bản; chưa phải lockfile đầy đủ cho phụ thuộc gián tiếp. Raw CSV không được commit nên cần đặt dữ liệu vào `data/` trên máy mới.

## Đầu ra của từng task

Kết quả chi tiết hiển thị trong notebook. Chỉ có ba JSON tổng hợp để bàn giao giữa task, không tạo thư mục run cho mỗi lần chạy:

| File tự sinh trong `outputs/tuan_01/` | File tạo | File đọc |
| --- | --- | --- |
| `eda_summary.json` | 01 | 04 |
| `kpi_contract.json` | 02 | 04 |
| `gold_results.json` | 03 | 04 |

Chạy lại cập nhật cùng file. `outputs/` đã được gitignore; có thể tạo lại bằng notebook. Task 04 kiểm hash nguồn của EDA và đối chiếu header của hợp đồng KPI; không thay thế hệ thống versioning khi sửa code. Kết quả giả lập không dùng để công bố KPI thật.

`docs/DU_LIEU.md` giữ từ điển nguồn; `docs/THAY_DOI.md` ghi thay đổi cấu trúc. Không tạo thêm tài liệu riêng trùng nội dung từng task.

## Quy tắc code

- Một task chính cho mỗi notebook, mỗi cell một việc và có giải thích Markdown.
- Mỗi hàm có docstring tiếng Việt; tên biến rõ ràng, code ngắn nhưng không bỏ kiểm tra cần thiết.
- Giữ `df_raw` nguyên trạng. Chuyển kiểu trên biến mới và công bố giá trị không chuyển được.
- Không tự xóa số âm/trùng, điền thiếu hoặc dùng số dòng làm số đơn hàng.
- Task 01 chỉ EDA; task 02 chỉ định nghĩa; task 03 chỉ kiểm chứng giả lập; task 04 chỉ tổng hợp/đánh giá.
- Chỉ tách module `.py` khi có nhu cầu dùng lại thực tế ở chức năng hệ thống.
- Trước khi chia sẻ notebook, kiểm tra output và bỏ dữ liệu riêng tư nếu có; output hiện tại chỉ có bảng tổng hợp và dữ liệu giả lập.

Tuần 1 chưa tự động DONE: nguồn dữ liệu, phạm vi và định nghĩa nghiệp vụ vẫn cần xác nhận. Checklist nằm trong task 04.
