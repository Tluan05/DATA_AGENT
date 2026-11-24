# Hướng mở rộng sau V1

| Hướng mở rộng | Chỉ bắt đầu khi | Bằng chứng cần có |
| --- | --- | --- |
| MCP qua network cho client ngoài | Có nhu cầu chia sẻ tools giữa ứng dụng | Xác thực, phân quyền, transport lifecycle và kiểm thử client ngoài |
| Nhiều bảng hoặc nguồn dữ liệu | Câu hỏi thực tế cần JOIN/connector | Semantic definitions, join tests, permissions cho từng nguồn |
| Python do LLM sinh | Các hàm cấu trúc không đáp ứng tác vụ quan trọng | Sandbox độc lập, threat model, resource limits và security tests |
| Multi-agent | Tác vụ có phần việc độc lập rõ ràng | So sánh với một agent về chất lượng, chi phí và độ trễ |
| Streaming | Polling không đáp ứng trải nghiệm | Đo thời gian chờ, reconnect và cancellation tests |
| Scale nhiều workers | Tải thực tế vượt khả năng một worker | Load test, scheduling, isolation và dữ liệu capacity |

Ưu tiên triển khai: **Tính đúng đắn → An toàn → Đánh giá → Khả năng quan sát → Trải nghiệm người dùng → Tính năng mở rộng.**

---

[Mục lục lộ trình](index.md)
