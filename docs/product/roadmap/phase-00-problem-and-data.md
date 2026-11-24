# Giai đoạn 0 — Chốt bài toán và dữ liệu

**Mục tiêu:** Tránh xây agent tổng quát khi chưa biết câu trả lời đúng là gì.

### Việc cần làm và cách thực hiện

1. Chọn một dataset bán hàng có quyền sử dụng; lưu nguồn, giấy phép và thông tin dữ liệu tổng hợp nếu có.
2. Xác định grain: một dòng là một mặt hàng trong đơn hay một đơn hàng. Liệt kê khóa, cột ngày, mã đơn, số lượng, giá và ngành hàng.
3. Viết data dictionary: tên cột, kiểu dữ liệu, đơn vị, ý nghĩa, quy tắc null và ví dụ.
4. Chốt định nghĩa doanh thu, đơn hợp lệ, hoàn trả, số đơn duy nhất, AOV và thời điểm ghi nhận. Công thức phải phù hợp dataset thực tế.
5. Tạo một fixture nhỏ có kết quả tính tay được và một dataset lớn hơn để demo. Bổ sung hàng trùng, null, hoàn trả và nhiều mặt hàng cùng đơn.
6. Viết 20 câu hỏi ban đầu và đáp án được xác minh độc lập; có câu cần hỏi lại và câu không đủ dữ liệu.

### Sản phẩm bàn giao

- `docs/problem-statement.md`: người dùng, bài toán, phạm vi.
- `docs/data-dictionary.md`: schema và định nghĩa nghiệp vụ.
- `datasets/README.md`: nguồn, giấy phép và cách tạo/tải dữ liệu.
- `evaluation/fixtures/` và bộ ground truth khởi đầu.

### Kết quả cần đạt

- [ ] Người đọc khác tính lại được ít nhất doanh thu, số đơn và AOV từ fixture.
- [ ] Có ít nhất một trường hợp chứng minh `COUNT(*)` khác số đơn thực tế.
- [ ] Mỗi câu hỏi mẫu được phân loại: trả lời được, cần làm rõ hoặc ngoài phạm vi.
- [ ] Không dùng output của chính agent làm đáp án chuẩn duy nhất.

---

[Mục lục lộ trình](index.md) · [Giai đoạn tiếp theo](phase-01-foundation.md)
