# Giai đoạn 10 — Benchmark và tối ưu chất lượng

**Mục tiêu:** Có bằng chứng đo được về chất lượng và giá trị của agent.

### Việc cần làm và cách thực hiện

1. Mở rộng từ 20 câu ban đầu thành bộ 100 câu ứng viên theo bảng dưới. Tách 60 câu phát triển và 40 câu giữ lại để đánh giá; bảo đảm các nhóm đều xuất hiện trong hai phần.
2. Tránh đưa các câu chỉ khác tên tháng hoặc paraphrase của cùng template sang hai tập khác nhau. Dùng ít nhất ba biến thể dataset/schema có kết quả được xác minh để tránh học thuộc một schema.
3. Ground truth gồm dataset/version, câu hỏi, kết quả mong đợi, tolerance, trạng thái mong đợi và rubric với câu nhiều bước. Các câu hỏi không nhất thiết chỉ có một chuỗi tool hợp lệ.
4. Đánh giá số/bảng bằng phép so sánh xác định; quy định thứ tự hàng, làm tròn, đơn vị và null. Chart chấm nguồn dữ liệu, trường, aggregation và loại biểu đồ.
5. Chấm phần giải thích bằng rubric và kiểm tra thủ công một mẫu. Nếu dùng LLM judge, ghi model/prompt và không dùng làm nguồn chấm duy nhất cho số liệu.
6. So sánh ba cấu hình cùng dữ liệu, provider/model và điều kiện: Text-to-SQL một lần; thêm validator/retry; workflow đầy đủ. Với baseline SQL-only, chỉ so sánh trực tiếp nhóm tác vụ cả hai đều hỗ trợ; báo riêng coverage và nhóm nâng cao.
7. Thu result accuracy, task success, clarification/refusal correctness, latency p50/p95, tool calls, retries và token/cost nếu có. Tách query chạy thành công khỏi câu trả lời đúng.
8. Chạy lặp một subset để đánh giá độ biến động; ghi cấu hình, thời gian đo, môi trường và dataset version.
9. Phân loại lỗi: schema linking, định nghĩa nghiệp vụ, SQL, context, tool routing, chart, hạ tầng. Sửa theo nhóm lỗi trên development set rồi đánh giá held-out có version.

### Cơ cấu benchmark đề xuất

| Nhóm | Số câu |
| --- | --- |
| Aggregation | 20 |
| Filter/grouping | 15 |
| Comparison/trend | 15 |
| Statistics | 10 |
| Visualization | 10 |
| Multi-step | 10 |
| Follow-up | 10 |
| Ambiguous/unsupported | 10 |
| **Tổng** | **100** |

Các tình huống bảo mật và tài nguyên được kiểm thử riêng bằng bộ security regression; không gộp tỷ lệ chặn tấn công vào result accuracy của benchmark phân tích.

### Sản phẩm bàn giao

- `evaluation/benchmark.json`, evaluator, cấu hình baseline và raw reports.
- `docs/evaluation-report.md`: phương pháp, kết quả, lỗi và giới hạn.

### Kết quả cần đạt

- [ ] Chạy lại được phép đánh giá từ cấu hình đã lưu.
- [ ] Báo cáo nêu số mẫu, tử số/mẫu số và metric theo từng nhóm.
- [ ] Có bảng so sánh baseline với agent cả chất lượng lẫn chi phí/latency.
- [ ] Không loại câu khó sau khi xem kết quả để làm đẹp báo cáo.
- [ ] Mục tiêu nội bộ đề xuất: ít nhất 90% đúng ở nhóm SQL cơ bản trên held-out; đây là mục tiêu, chưa phải thành tích. Nếu chưa đạt, tiếp tục sửa hoặc công bố rõ giới hạn trước khi dùng vào CV.
- [ ] Các security regression bắt buộc đều qua; lỗi nghiêm trọng về quyền/thực thi phải sửa trước khi public demo.

---

[Mục lục lộ trình](index.md) · [Giai đoạn trước](phase-09-frontend.md) · [Giai đoạn tiếp theo](phase-11-deployment-and-portfolio.md)
