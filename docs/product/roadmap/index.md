# Lộ trình triển khai InsightAgent

InsightAgent là dự án portfolio hướng đến vị trí **Fresher/Junior AI Engineer**: người dùng tải dữ liệu bán hàng, đặt câu hỏi bằng ngôn ngữ tự nhiên và nhận kết quả phân tích có bằng chứng, kèm biểu đồ khi phù hợp.

**Trạng thái 03/11/2026:** giữ nền tảng CSV 0.2 và bổ sung MVP PostgreSQL/Agent local theo hướng khám phá schema, JOIN có kiểm soát và evidence live. Workflow/chat/benchmark đã có code; nghiệm thu chất lượng model tách khỏi regression tests. [Hợp đồng V1](../v1_contract.md) và [hướng dẫn live](../../engineering/live-database.md) ghi phạm vi hiện tại. Không tự đánh dấu toàn bộ roadmap hoàn thành.

**Kiến trúc mục tiêu:** Một agent, workflow LangGraph, MCP server cung cấp tools, FastAPI phục vụ ứng dụng, DuckDB xử lý phân tích và PostgreSQL lưu trạng thái ứng dụng.

**Cập nhật 06/11/2026:** workflow demo chuyển sang `QueryPlan` + compiler SQL,
evaluator v2 chấm từng lượt/kiểu/vai trò cột, bổ sung evidence/lifecycle/UI resilience.
Đây là tiến độ triển khai và kiểm chứng kỹ thuật; chưa tự đổi checklist chất lượng,
phần trăm hoàn thành hoặc phê duyệt KPI thật.
Đánh giá v13 đã khóa chưa đạt: held-out có thể trả lời đúng 2/16, challenge 3/20.
Xem [báo cáo cải tiến](../../reports/cai_tien_2026-11-06.md) trước khi mô tả mức
hoàn thành hoặc năng lực Agent; regression kỹ thuật đạt không thay thế mốc này.

Tài liệu này cụ thể hóa [kế hoạch tổng thể](../plan.md) thành lộ trình triển khai. Khi khác với lịch 6 tuần trong `plan.md`, ưu tiên thứ tự phụ thuộc và tiêu chí nghiệm thu trong bộ tài liệu lộ trình này; lịch được điều chỉnh để có thời gian cho MCP, kiểm thử và đánh giá.

Các tài liệu bên dưới được tách từ README ban đầu. `README.md` ở thư mục gốc được để trống để viết phần giới thiệu GitHub sau. Các đường dẫn mã nguồn và sản phẩm bàn giao trong lộ trình được tính từ thư mục gốc repository.

## Mục lục

Mã triển khai đã tổ chức lại theo [cấu trúc sản phẩm](../../engineering/project-structure.md).
Các sơ đồ mục tiêu bên dưới cần đối chiếu hợp đồng hiện tại; không mặc định mọi
thư mục hoặc tính năng trong kế hoạch đã được tạo.

- [Phạm vi và nguyên tắc](scope.md)
- [Kiến trúc và hợp đồng dữ liệu](architecture.md)
- [Tổng quan lộ trình](milestones.md)
- [Giai đoạn 0 — Chốt bài toán và dữ liệu](phase-00-problem-and-data.md)
- [Giai đoạn 1 — Nền tảng repository và backend](phase-01-foundation.md)
- [Giai đoạn 2 — Tiếp nhận dữ liệu và profiling](phase-02-ingestion-and-profiling.md)
- [Giai đoạn 3 — Bộ công cụ SQL an toàn](phase-03-sql-tools.md)
- [Giai đoạn 4 — MCP server và tích hợp client](phase-04-mcp-integration.md)
- [Giai đoạn 5 — Agent và workflow cơ bản](phase-05-agent-workflow.md)
- [Giai đoạn 6 — Thống kê và biểu đồ](phase-06-statistics-and-charts.md)
- [Giai đoạn 7 — Phân tích nhiều bước và hội thoại](phase-07-multistep-and-context.md)
- [Giai đoạn 8 — Quản lý run, worker và phân quyền](phase-08-workers-and-security.md)
- [Giai đoạn 9 — Frontend và trải nghiệm sử dụng](phase-09-frontend.md)
- [Giai đoạn 10 — Benchmark và tối ưu chất lượng](phase-10-evaluation.md)
- [Giai đoạn 11 — CI, triển khai và portfolio](phase-11-deployment-and-portfolio.md)
- [Cấu trúc repository dự kiến](repository-structure.md)
- [Lịch trình và cách quản lý công việc](schedule.md)
- [Điều kiện hoàn thành dự án](definition-of-done.md)
- [Hướng mở rộng sau V1](future-work.md)

## Cách sử dụng

Đọc phạm vi, kiến trúc và tổng quan trước; sau đó thực hiện giai đoạn 0–11 theo thứ tự phụ thuộc. Mỗi file giai đoạn giữ nguyên việc cần làm, sản phẩm bàn giao và checklist nghiệm thu. Dùng lịch trình và tiêu chí hoàn thành để theo dõi tiến độ.
