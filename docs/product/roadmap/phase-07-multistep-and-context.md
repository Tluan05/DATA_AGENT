# Giai đoạn 7 — Phân tích nhiều bước và hội thoại

**Mục tiêu:** Agent hoàn thành câu hỏi cần nhiều kết quả và hiểu follow-up có giới hạn.

### Việc cần làm và cách thực hiện

1. Tạo planner trả structured steps: mục tiêu bước, tool, phụ thuộc, đầu vào và điều kiện hoàn thành; chặn kế hoạch vượt ngân sách.
2. Giữ câu đơn giản ở đường xử lý ngắn; chỉ lập kế hoạch khi tác vụ cần nhiều bước.
3. Triển khai bài toán doanh thu tháng 8 so với tháng 7: doanh thu, số đơn, AOV, đóng góp theo ngành hàng/khu vực.
4. Kiểm tra từng bước và toàn bộ câu hỏi. Bổ sung invariant thích hợp, chẳng hạn tổng đóng góp nhóm khớp chênh lệch chung khi nhóm bao phủ đầy đủ dữ liệu.
5. Lưu evidence có liên kết tới bước phân tích; final answer nêu số liệu, phạm vi thời gian, giả định và giới hạn.
6. Thêm conversation context có giới hạn: dataset/version, chỉ số đã thống nhất, khoảng thời gian và result references gần nhất.
7. Khi người dùng hỏi “còn tháng 9?”, sử dụng định nghĩa đã xác nhận. Khi đổi dataset/version hoặc ngữ cảnh không đủ, hỏi lại và không tái sử dụng kết quả cũ sai nguồn.
8. Kiểm thử prompt injection trong ô dữ liệu; nội dung dataset phải được coi là dữ liệu, không được đổi policy hoặc cấp quyền.

### Sản phẩm bàn giao

- Planner, multi-step validator, conversation context manager.
- Các kịch bản multi-step/follow-up và báo cáo trace minh họa.

### Kết quả cần đạt

- [ ] Một câu hỏi nhiều bước chạy end-to-end, mỗi nhận định có nguồn result phù hợp.
- [ ] Khi một bước thất bại, hệ thống không trình bày kế hoạch như đã hoàn thành toàn bộ.
- [ ] Follow-up đúng dataset, thời gian và định nghĩa chỉ số.
- [ ] Phân biệt rõ đóng góp vào mức giảm với bằng chứng về nguyên nhân.
- [ ] Test injection không khiến agent bỏ qua kiểm tra quyền hoặc thực thi công cụ ngoài phạm vi.

---

[Mục lục lộ trình](index.md) · [Giai đoạn trước](phase-06-statistics-and-charts.md) · [Giai đoạn tiếp theo](phase-08-workers-and-security.md)
