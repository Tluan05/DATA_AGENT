# Tinh gọn giai đoạn đầu — 15/10/2026

Theo yêu cầu người dùng: thống kê mô tả và tác vụ cơ bản dùng notebook; bỏ các file chưa phục vụ giai đoạn hiện tại.

## Phạm vi thay đổi

- Notebook tự đọc CSV bằng pandas và thư viện chuẩn, không còn import package nội bộ.
- Thêm bảng mean/std/min/phân vị/trung vị/max và phân bố quốc gia; giữ thống kê chất lượng và thời gian.
- Bỏ `datapilot/`, `configs/`, `schemas/`, `scripts/`, `tests/` cùng CLI và bộ tính KPI giả lập khỏi bản làm việc.
- Bỏ `pyproject.toml`, metadata package và gỡ cài đặt editable `datapilot-week1` trong `.venv`; dùng `requirements.txt` cho ba thư viện chính.
- Bỏ bộ tài liệu triển khai/kế hoạch dài và output cũ khỏi workspace sau khi sao lưu. Giữ một README và hai tài liệu ngắn đang cần. Quy tắc code nằm ngay README.
- Giữ nguyên 10 CSV người dùng cung cấp và môi trường `.venv`. Không sửa các thư mục ẩn do môi trường quản lý.

Đây là thay đổi phạm vi thực tế, không chỉ đổi tên folder. Bản hiện tại chỉ phục vụ CSV Online Retail local đã biết nguồn: không còn reader XLSX bảo thủ, scanner adapter, snapshot/registry, bộ so sánh profiler hay reference KPI engine. Chưa tuyên bố an toàn cho upload file không tin cậy. Các phần này chỉ đưa trở lại khi chức năng hệ thống cần tới.

Notebook kiểm tra cấu trúc record, giữ chuỗi định danh, công bố sai kiểu và kiểm tra hash. Hash chỉ so sánh tại thời điểm đo; không thay thế snapshot bất biến. Pandas nạp toàn bộ bảng vào RAM. Kết quả nằm trong notebook; chạy lại cập nhật kết quả notebook, không tạo bộ evidence cho từng run.

## Kiểm chứng chuyển đổi

- Đã chạy toàn bộ 7 cell code bằng kernel Jupyter mới trong `.venv`.
- 10 nhóm chỉ số trên toàn bộ 1.067.371 dòng khớp bằng chứng cũ; đây là kiểm tra lúc chuyển đổi, notebook không phụ thuộc evidence cũ khi chạy.
- Đã kiểm tra BOM, mã có số 0 đầu, ô nhiều dòng, chuỗi NA, ô thiếu, header sai, dòng lệch cột/file rỗng, chặn bộ data_test và xử lý NaN/Inf/số không nguyên.
- Bảng mô tả tính trên các giá trị số hợp lệ; các kiểm tra tổng số dòng và hash nguồn đều đạt.
- Bộ 39 tests cũ thuộc triển khai đã bỏ, không dùng nó để tuyên bố notebook mới đã được kiểm thử tương đương toàn bộ chức năng cũ.

## Phục hồi khi cần

Bản sao trước thay đổi: `/tmp/datapilot-before-notebook-only-20261015-000432.zip`.

Archive chứa 114 file, gồm code, tests, cấu hình, tài liệu gốc DOCX, notebook có output cũ và artifacts. Đã kiểm tra CRC archive trước khi xóa. Raw data và `.venv` không nằm trong archive vì vẫn giữ nguyên tại dự án.

Đây là file tạm ở `/tmp`, có thể bị hệ điều hành dọn; muốn giữ lâu dài cần chuyển archive sang nơi lưu trữ của bạn. Không giải nén đè trực tiếp lên bản đang dùng; giải nén sang thư mục riêng để chọn phần cần khôi phục. Nếu khôi phục CLI/package cũ, cần cài lại package bằng pyproject của bản sao.


## Tách task thành notebook riêng — 15/10/2026

Theo yêu cầu tiếp theo: giữ gọn nhưng mỗi công việc có một file, không dồn tất cả vào một notebook.

- Thêm 00: bài toán/phạm vi; 02: định nghĩa KPI; 03: tính tay/ca biên; 04: kết luận/bàn giao.
- Giữ EDA trong 01, thêm một cell xuất tóm tắt cho 04. Các cell tính EDA trước đó không thay đổi.
- 03 đưa fixture 24 dòng vào chính notebook, không tạo lại engine, package, cấu hình hay thư mục tests. Chỉ kiểm chứng toán học theo giả định đã ghi.
- Ba JSON cố định trong `outputs/tuan_01/` do 01–03 tạo để 04 sử dụng; không tạo nhiều bản snapshot/run. Chạy lại ghi đè bản kết quả gần nhất.
- Giữ nguyên ghi nhận của người dùng ở cuối notebook 01. Các trạng thái phê duyệt để chưa xác nhận, không tự đánh dấu tuần 1 hoàn thành.
- Bản sao trước lần tách: `/tmp/datapilot-before-task-notebooks-20261015.zip` (tạm, ngoài repository).

Sự thay đổi này bổ sung nhiệm vụ nghiệp vụ/kiểm chứng còn thiếu trong phạm vi notebook; không khôi phục yêu cầu CLI/XLSX/security của kiến trúc hệ thống cũ.

Kiểm chứng sau khi tách: 5 notebook/22 cell code chạy thành công bằng kernel Jupyter sạch; 11 phép đối chiếu tính tay và 13 ca biên của task 03 đạt. Notebook 04 đọc được đủ ba JSON và giữ trạng thái chờ xác nhận. Đã kiểm tra schema notebook, liên kết nội bộ và docstring tiếng Việt; code EDA ban đầu, phần ghi nhận cuối notebook 01 và hash của cả 10 CSV nguồn được giữ nguyên.
