# Tổng quan lộ trình

| Giai đoạn | Công việc chính | Phụ thuộc | Sản phẩm nghiệm thu |
| --- | --- | --- | --- |
| 0 | Chốt bài toán, dữ liệu, ground truth ban đầu | Không | Data dictionary và bộ câu hỏi mẫu |
| 1 | Repository, config, API, database | 0 | Backend và migration chạy được |
| 2 | Upload, profiling, dataset version | 1 | Dataset hợp lệ truy vấn được bằng DuckDB |
| 3 | SQL policy và service contract | 2 | SQL tool có kiểm thử đúng/sai/an toàn |
| 4 | MCP server/client | 3 | Hai tools đầu tiên gọi được qua MCP |
| 5 | Agent workflow MVP | 4 | Hỏi bằng ngôn ngữ tự nhiên, trả bằng chứng |
| 6 | Thống kê và chart | 5 | Bốn tools hoàn chỉnh qua MCP |
| 7 | Multi-step, follow-up, self-correction | 6 | Phân tích so sánh nhiều bước và hội thoại |
| 8 | Worker, phân quyền, persistence, giới hạn | 7 | Run lifecycle và cô lập tài nguyên |
| 9 | React UI | 8; có thể làm khung UI từ 5 | Luồng người dùng hoàn chỉnh |
| 10 | Benchmark, baseline, phân tích lỗi | 7–9; thu thập test từ 0 | Báo cáo đánh giá có thể tái lập |
| 11 | CI, Docker, deploy, demo | 10 | Bản portfolio có hướng dẫn và bằng chứng |

Mỗi giai đoạn dưới đây phải tạo được sản phẩm nghiệm thu trước khi đánh dấu hoàn thành. Nếu một bước bị lỗi, ghi issue gồm đầu vào, kết quả mong đợi, kết quả thực tế và cách tái hiện.

---

[Mục lục lộ trình](index.md)
