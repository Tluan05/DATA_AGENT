# Giai đoạn 2 — Tiếp nhận dữ liệu và profiling

**Mục tiêu:** File đầu vào trở thành dataset có schema, phiên bản và quyền sở hữu rõ ràng.

### Việc cần làm và cách thực hiện

1. Làm CSV trước: upload streaming có giới hạn, kiểm tra phần mở rộng/nội dung, encoding, delimiter và lỗi parse.
2. Server sinh storage key; không dùng trực tiếp tên hoặc đường dẫn do người dùng đưa vào. Lưu file ngoài thư mục mã nguồn.
3. Chuẩn hóa tên cột và lưu mapping về tên gốc. Trả cảnh báo khi tên bị trùng hoặc kiểu dữ liệu không rõ.
4. Tính row/column count, null count/rate, duplicate count, unique count và thống kê cột số. Giới hạn kích thước sample gửi cho LLM.
5. Đăng ký bảng vào DuckDB; lưu `dataset_id`, version/hash, owner, schema, profile và trạng thái nhập dữ liệu vào PostgreSQL.
6. Tạo API upload, metadata/profile và schema; bảo đảm trạng thái lỗi nhập dữ liệu không bị đánh dấu là sẵn sàng.
7. Bổ sung XLSX sau khi CSV ổn định: chọn sheet tường minh, giới hạn số hàng/cột và kích thước giải nén; không thực thi macro hoặc nội dung nhúng.
8. Viết tests với CSV hợp lệ, file rỗng, encoding khác, cột trùng, ngày không hợp lệ, upload vượt giới hạn và workbook nhiều sheet.

### Sản phẩm bàn giao

- Loader, profiler và dataset service.
- API trả profile có cấu trúc và bộ file kiểm thử.

### Kết quả cần đạt

- [ ] Profile của fixture khớp đáp án chuẩn.
- [ ] File lỗi trả thông báo có nguyên nhân và không để dataset ở trạng thái `ready`.
- [ ] Cùng tên file không ghi đè dataset khác.
- [ ] Dataset version xuất hiện trong metadata và được giữ lại cho các bước phân tích sau.
- [ ] CSV hoàn thành trước khi sang giai đoạn 3; XLSX hoàn thành chậm nhất cuối giai đoạn 6.

---

[Mục lục lộ trình](index.md) · [Giai đoạn trước](phase-01-foundation.md) · [Giai đoạn tiếp theo](phase-03-sql-tools.md)
