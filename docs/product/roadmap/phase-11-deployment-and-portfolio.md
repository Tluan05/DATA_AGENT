# Giai đoạn 11 — CI, triển khai và portfolio

**Mục tiêu:** Dự án được cài đặt, kiểm tra và demo bởi người khác.

### Việc cần làm và cách thực hiện

1. Hoàn thiện Docker Compose cho frontend, API, worker và PostgreSQL; MCP stdio server chạy như process con được quản lý của worker theo kiến trúc đã chọn.
2. Thêm volume, health checks, migration step, config và cách nạp dataset demo; xác định rõ dữ liệu nào tồn tại sau restart.
3. Cấu hình CI: lint/type check theo phạm vi áp dụng, unit tests, integration với PostgreSQL/DuckDB/MCP, build image và E2E smoke khi phù hợp.
4. CI mặc định dùng fake LLM và fixtures để ổn định, không yêu cầu secret thật cho mọi PR. Live benchmark chạy thủ công hoặc theo lịch có ngân sách và credential riêng.
5. Kiểm tra từ môi trường sạch: clone, tạo `.env`, khởi động, migration, upload, hỏi và kiểm tra kết quả. Chỉ ghi lệnh quick start khi đã chạy thành công thực tế.
6. Chọn một VM/container host phù hợp sau khi đo tài nguyên; cấu hình HTTPS, secret, quota và dữ liệu demo. Không xuất bản dịch vụ có quyền không giới hạn.
7. Quay demo 3–5 phút: profile, SQL, chart, phân tích nhiều bước, hỏi lại hoặc sửa lỗi, trace và kết quả benchmark.
8. Cập nhật README từ tài liệu kế hoạch thành tài liệu sản phẩm: thêm quick start, kiến trúc thực tế, screenshot, kết quả đo, limitations và link demo.
9. Viết CV từ phần đã hoàn thành; mỗi số liệu phải truy về report, không ghi mục tiêu thành thành tích.

### Sản phẩm bàn giao

- Compose/CI hoạt động, hướng dẫn setup và troubleshooting.
- Demo local có thể tái lập, video; link hosted demo nếu đã triển khai.
- Báo cáo kỹ thuật và mô tả CV dựa trên bằng chứng.

### Kết quả cần đạt

- [ ] Người khác chạy được hệ thống từ hướng dẫn trên môi trường sạch.
- [ ] CI required checks qua và không phụ thuộc API key cá nhân trong source.
- [ ] Demo có ít nhất một tình huống thất bại/thiếu dữ liệu được xử lý đúng.
- [ ] README phân biệt rõ tính năng đã có, giới hạn và backlog.
- [ ] Nếu có hosted demo, đã kiểm tra quyền, quota, timeout và cấu hình secret.

---

[Mục lục lộ trình](index.md) · [Giai đoạn trước](phase-10-evaluation.md)
