# Giai đoạn 4 — MCP server và tích hợp client

**Mục tiêu:** Agent gọi services qua MCP và giữ được hợp đồng, trace, quyền truy cập.

**Cập nhật 21/10/2026:** Hai tool và client stdio đã triển khai, kiểm thử qua process thật. Xem [bằng chứng và giới hạn](../../engineering/mcp-tools.md). Run_id/correlation từ Agent và auth đa người dùng chưa có; chưa coi toàn bộ giai đoạn 4 hoàn thành.

### Việc cần làm và cách thực hiện

1. Chọn MCP SDK/phiên bản và thử nghiệm tối thiểu với transport stdio; ghi quyết định vào `docs/architecture-decisions.md`.
2. Tạo MCP server bọc hai services `get_dataset_context` và `execute_sql`; tool description nêu rõ chức năng, giới hạn và trường hợp sử dụng.
3. Tạo MCP client adapter cho workflow: kết nối, khám phá tools, kiểm tra schema, gọi tool và đóng kết nối.
4. Truyền `run_id`/correlation context từ hệ thống; xác thực dataset theo danh tính tin cậy, không dựa vào mô tả tool hoặc tham số LLM.
5. Chuyển lỗi service thành lỗi có cấu trúc; phân biệt lỗi đầu vào, quyền, query, timeout và kết nối.
6. Định nghĩa chính sách retry khi mất kết nối: không tự gọi lại tác vụ có side effect nếu chưa có idempotency. Với SQL đọc, vẫn ghi nhận lần thực thi và chi phí phát sinh.
7. Làm integration test bằng client độc lập: khám phá tools, gọi thành công, gọi sai tham số, server bị tắt và timeout.

### Sản phẩm bàn giao

- MCP server, client adapter, script/client smoke test.
- `docs/mcp-tools.md`: tên tool, input/output, lỗi và ví dụ.

### Kết quả cần đạt

- [ ] Một MCP client độc lập gọi được hai tools, không đi qua UI.
- [ ] Kết quả qua MCP khớp kết quả service trực tiếp trên fixture.
- [ ] Log ứng dụng không làm hỏng kênh stdio.
- [ ] Server ngắt kết nối tạo run error rõ ràng; không treo vô hạn hoặc rò rỉ process.
- [ ] Không thể đổi dataset ngoài quyền bằng cách sửa tham số tool.

---

[Mục lục lộ trình](index.md) · [Giai đoạn trước](phase-03-sql-tools.md) · [Giai đoạn tiếp theo](phase-05-agent-workflow.md)
