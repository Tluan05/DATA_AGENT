# Giai đoạn 9 — Frontend và trải nghiệm sử dụng

**Mục tiêu:** Người dùng hoàn thành công việc mà không cần gọi API thủ công.

### Việc cần làm và cách thực hiện

1. Dùng React cho UI V1; chưa cần thêm Next.js nếu không có nhu cầu cụ thể. Có thể dựng khung giao diện bằng mock API từ cuối giai đoạn 5.
2. Xây dataset sidebar với upload, chọn dataset và trạng thái xử lý.
3. Xây profile view: schema, chất lượng dữ liệu, mapping tên cột và định nghĩa chỉ số.
4. Xây chat view: câu hỏi, clarification, câu trả lời, bảng kết quả, chart và evidence.
5. Poll run status; có trạng thái chờ/đang xử lý/lỗi/hủy và nút hủy. Không tự gửi lại tác vụ khi refresh trang.
6. Tạo trace panel cho developer: kế hoạch có cấu trúc, tool calls, thời lượng, retries, lỗi và SQL nếu được phép; không hiển thị private reasoning.
7. Thêm empty/error states: chưa chọn dataset, file sai, không có kết quả, hết thời gian hoặc artifact hết hạn.
8. Chạy E2E trên luồng upload → hỏi → xem chart → follow-up → mở trace; kiểm tra refresh và quyền truy cập.

### Sản phẩm bàn giao

- UI tích hợp API thật, screenshot và E2E smoke test.

### Kết quả cần đạt

- [ ] Một người khác hoàn thành luồng demo theo hướng dẫn mà không cần sửa request.
- [ ] Thông tin lỗi cho biết bước tiếp theo phù hợp, không lộ stack trace.
- [ ] UI phân biệt rõ đang xử lý, không có dữ liệu và xử lý thất bại.
- [ ] Người dùng kiểm tra được nguồn của số liệu/biểu đồ.

---

[Mục lục lộ trình](index.md) · [Giai đoạn trước](phase-08-workers-and-security.md) · [Giai đoạn tiếp theo](phase-10-evaluation.md)
