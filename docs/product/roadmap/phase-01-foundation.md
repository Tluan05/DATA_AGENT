# Giai đoạn 1 — Nền tảng repository và backend

**Mục tiêu:** Có bộ khung chạy được và cách phát triển thống nhất.

### Việc cần làm và cách thực hiện

1. Khởi tạo Git nếu chưa có, Python project, dependency lock, `.gitignore`, `.env.example` và cấu hình lint/test. Xác minh phiên bản tương thích khi triển khai, sau đó khóa phiên bản.
2. Tạo FastAPI app, route `/health`, cấu hình theo môi trường và xử lý lỗi chung có `request_id`.
3. Tách các module `api`, `services`, `database`, `agent`, `mcp_client`, `observability`.
4. Kết nối PostgreSQL và viết migration đầu tiên cho dataset/version, conversation, run; mở rộng theo từng giai đoạn.
5. Tạo config cho model/provider, timeout, upload limit và ngân sách tool calls; kiểm tra thiếu config khi khởi động.
6. Viết health check và smoke test cho startup/config. Dùng fake LLM trong test, chưa cần gọi model thật.
7. Tạo hướng dẫn development ban đầu gồm tạo môi trường, cài dependencies, chạy migration, khởi động API và chạy tests.

### Sản phẩm bàn giao

- Backend khởi động được, migration có version, config không chứa secret trong source.
- `docs/development.md` và cấu hình local PostgreSQL.

### Kết quả cần đạt

- [ ] Làm theo hướng dẫn trên môi trường mới chạy được `/health`.
- [ ] Migration áp dụng được trên database rỗng.
- [ ] Thiếu biến cấu hình bắt buộc tạo lỗi dễ hiểu.
- [ ] Lint và smoke tests chạy thành công bằng các lệnh được ghi trong tài liệu.

---

[Mục lục lộ trình](index.md) · [Giai đoạn trước](phase-00-problem-and-data.md) · [Giai đoạn tiếp theo](phase-02-ingestion-and-profiling.md)
