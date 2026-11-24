# Giai đoạn 6 — Thống kê và biểu đồ

**Mục tiêu:** Hoàn thiện bốn tools, mở rộng phân tích mà không chạy mã Python tùy ý.

### Việc cần làm và cách thực hiện

1. Xây `run_statistics` với allowlist thao tác: describe, correlation, outlier theo IQR và group comparison mô tả.
2. Chốt cách xử lý null, cột không phải số, cột hằng, số quan sát quá ít và phạm vi filter; trả phương pháp/số quan sát trong output.
3. Chạy hàm thống kê trong worker/process có giới hạn, ngoài API process. MCP chỉ gọi hàm đã đăng ký.
4. Tạo `ChartSpec` cho line, bar, histogram, scatter và box plot khi dữ liệu phù hợp; kiểm tra trường x/y, kiểu dữ liệu, đơn vị và số điểm.
5. `create_chart` đọc kết quả qua `source_result_id`, kiểm tra owner/dataset version và lưu artifact. Không nhận một mảng số do LLM tự bịa làm nguồn.
6. Nếu chart cần aggregation mới, gọi tool tính toán trước hoặc dùng phép biến đổi renderer được định nghĩa/ghi nhận rõ ràng.
7. Đăng ký hai tools mới vào MCP và cập nhật router.
8. Hoàn thành XLSX nếu còn tồn từ giai đoạn 2; kiểm thử chart từ cùng dữ liệu trên CSV và XLSX.

### Sản phẩm bàn giao

- Statistics service, chart service/renderer, hai MCP tools mới.
- Artifact endpoint có kiểm tra quyền và tests kiểm tra dữ liệu biểu đồ.

### Kết quả cần đạt

- [ ] Thống kê trên fixture khớp giá trị tính độc lập trong tolerance đã định nghĩa.
- [ ] Cột hằng/null không tạo kết luận correlation sai; cảnh báo đủ rõ.
- [ ] Giá trị trên chart khớp kết quả nguồn, kể cả khi preview gửi LLM bị giới hạn.
- [ ] Chart sai trường, sai kiểu hoặc nguồn ngoài quyền bị từ chối.
- [ ] Không có đường chạy mã Python tự do do LLM sinh trong V1.

---

[Mục lục lộ trình](index.md) · [Giai đoạn trước](phase-05-agent-workflow.md) · [Giai đoạn tiếp theo](phase-07-multistep-and-context.md)
