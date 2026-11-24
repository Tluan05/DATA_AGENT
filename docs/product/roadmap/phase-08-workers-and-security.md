# Giai đoạn 8 — Quản lý run, worker và phân quyền

**Mục tiêu:** Run tồn tại độc lập với request HTTP; dữ liệu và kết quả được bảo vệ theo owner.

### Việc cần làm và cách thực hiện

1. Hoàn thiện persistence: users, datasets/versions, conversations/messages, analysis_runs, tool_calls, results và charts; có foreign keys/migrations phù hợp.
2. Chuyển `/api/chat` sang tạo run và trả `202` cùng `run_id`; UI/client đọc trạng thái qua polling trước, streaming là tùy chọn sau.
3. Xây một worker nhận job từ cơ chế hàng đợi bền vững dựa trên PostgreSQL, claim job nguyên tử để tránh xử lý trùng. Chưa cần scale nhiều worker.
4. Định nghĩa trạng thái: `queued → running → succeeded/failed/cancelled/needs_input`. Clarification tạo run kết thúc ở `needs_input`; câu trả lời của người dùng tạo run mới liên kết run trước.
5. Thêm hủy run, deadline toàn run, heartbeat và cleanup. Khi worker chết, phát hiện run hết lease và đánh dấu thất bại có nguyên nhân; V1 chưa tự resume giữa bước.
6. Thêm idempotency key khi tạo run để gửi lại request không tạo job trùng; quy định rõ tác dụng phụ khi retry tạo chart/artifact.
7. Thực hiện xác thực và kiểm tra owner ở cả API và tool service. Artifact/result chỉ truy cập qua ID đã kiểm tra quyền.
8. Giới hạn upload, concurrency, bộ nhớ, số bước và thời gian; cấu hình retention cho file/result/chart, xóa tài nguyên hết hạn an toàn.
9. Redact log; không ghi key, token, file path nhạy cảm hoặc toàn bộ dữ liệu người dùng. Ghi latency/token usage theo khả năng provider; chi phí chỉ ước tính nếu có bảng giá cấu hình.
10. Kiểm thử với hai tài khoản, hủy lúc đang chạy, mất kết nối HTTP, worker crash và hai request trùng idempotency key.

### Sản phẩm bàn giao

- Worker, run lifecycle, ownership checks, cleanup và migration đầy đủ.
- `docs/security.md` và `docs/run-lifecycle.md`.

### Kết quả cần đạt

- [ ] Ngắt HTTP không làm mất run; trạng thái cuối truy vấn lại được.
- [ ] User A không đọc/gọi tool trên dataset, run, result hoặc chart của user B.
- [ ] Hủy/timeout dừng tác vụ thực thi và thu hồi tài nguyên theo thời hạn cấu hình.
- [ ] Worker crash không để run `running` vô hạn.
- [ ] Request gửi lại theo cùng idempotency key trả cùng run, không tạo job mới.
- [ ] Không bật demo nhiều người dùng trước khi các kiểm tra quyền vượt qua.

---

[Mục lục lộ trình](index.md) · [Giai đoạn trước](phase-07-multistep-and-context.md) · [Giai đoạn tiếp theo](phase-09-frontend.md)
