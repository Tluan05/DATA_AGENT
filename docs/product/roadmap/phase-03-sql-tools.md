# Giai đoạn 3 — Bộ công cụ SQL an toàn

**Mục tiêu:** Tạo service phân tích đúng và kiểm soát được trước khi kết nối LLM.

### Việc cần làm và cách thực hiện

1. Định nghĩa Pydantic schemas cho input/output, result metadata và mã lỗi.
2. Viết `get_dataset_context` service, trả schema/profile/định nghĩa nghiệp vụ trong ngân sách kích thước cố định.
3. Viết `execute_sql` service. Parse SQL thành AST; chỉ nhận một truy vấn đọc hợp lệ theo policy, kiểm tra cả CTE/subquery và bảng tham chiếu.
4. Chặn lệnh ghi, nhiều statements, thao tác extension/attach/export và hàm có thể đọc tài nguyên ngoài dataset được cấp quyền. Chỉ kiểm tra từ khóa hoặc chỉ dùng read-only connection là chưa đủ.
5. Dùng registry ánh xạ dataset sang tài nguyên do server quản lý; LLM không cung cấp file path cho DuckDB.
6. Thực thi trong process/worker có thể ngắt thực sự khi timeout; giới hạn tài nguyên và kích thước output. Không chỉ timeout việc chờ trong HTTP trong khi query vẫn chạy.
7. Lưu result có `result_id`, dataset version, SQL, cột/kiểu, thời lượng và trạng thái cắt dữ liệu. Tách preview gửi LLM khỏi dữ liệu kết quả phục vụ chart; nếu kết quả vượt giới hạn lưu trữ, trả lỗi/đề nghị truy vấn gọn hơn.
8. Kiểm thử truy vấn đúng trên fixture và các tình huống sai tên cột, sai dataset, ghi dữ liệu, đọc file ngoài phạm vi, query quá lâu.

### Sản phẩm bàn giao

- SQL policy, SQL execution service, result store và schema tool service.
- `docs/sql-policy.md`: các trường hợp cho phép/chặn và giới hạn còn lại.
- Tests cho correctness, quyền tài nguyên và giới hạn thực thi.

### Kết quả cần đạt

- [ ] Các truy vấn aggregation/filter/grouping mẫu khớp ground truth.
- [ ] Các truy vấn vi phạm trong bộ kiểm thử bị chặn trước thực thi.
- [ ] Query timeout được dừng; tài nguyên được giải phóng.
- [ ] Kết quả bị cắt được đánh dấu, không trình bày như tập dữ liệu đầy đủ.
- [ ] Thay đổi SQL policy có regression tests tương ứng.

---

[Mục lục lộ trình](index.md) · [Giai đoạn trước](phase-02-ingestion-and-profiling.md) · [Giai đoạn tiếp theo](phase-04-mcp-integration.md)
