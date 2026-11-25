# Tài liệu dự án

Tài liệu được nhóm theo mục đích sử dụng. InsightAgent chạy một luồng database (25/11/2026): warehouse PostgreSQL nạp bằng CLI có kiểm chất lượng/lineage, semantic layer theo nguồn và Agent LangGraph/Groq; luồng CSV/DuckDB đã gỡ. Xem [warehouse và nạp Olist](engineering/warehouse.md) và [hướng dẫn nguồn live](engineering/live-database.md). KPI Online Retail II tiếp tục chờ xác nhận nghiệp vụ; báo cáo DataPilot là bằng chứng của giai đoạn EDA trước khi chuyển sang sản phẩm.

| Nhóm | Tài liệu |
| --- | --- |
| Sản phẩm | [Hợp đồng V1](product/v1_contract.md), [kế hoạch hợp nhất về một luồng database](product/ke_hoach_hop_nhat_database.md), [kế hoạch tổng thể](product/plan.md), [nhận xét lịch sử và định hướng](product/NHAN_XET.md), [phạm vi phân tích hiện tại](product/analysis_scope.md) |
| Lộ trình triển khai | [Mục lục theo giai đoạn](product/roadmap/index.md), [kiến trúc mục tiêu](product/roadmap/architecture.md), [lịch tham khảo](product/roadmap/schedule.md) |
| Kỹ thuật và dữ liệu | [Cấu trúc sản phẩm](engineering/project-structure.md), [Hướng dẫn phát triển](engineering/development.md), [Chạy test và báo cáo](engineering/testing.md), [MCP local](engineering/mcp-tools.md), [warehouse và nạp Olist](engineering/warehouse.md), [báo cáo rà soát repository](engineering/audit.md), [lộ trình học Backend và AI](engineering/technical.md), [từ điển dữ liệu hiện tại](engineering/data_dictionary.md) |
| Báo cáo | [Đánh giá LLM API (Groq) và bộ câu hỏi độ phủ 25/11](reports/danh_gia_llm_api_2026-11-25.md), [Chuẩn hóa test và báo cáo 07/11](reports/toi_uu_test_2026-11-07.md), [Kiểm chứng runtime thật 07/11](reports/kiem_chung_runtime_2026-11-07.md), [Rà soát sau tái cấu trúc 06/11](reports/ra_soat_sau_tai_cau_truc_2026-11-06.md), [Tái cấu trúc backend 06/11](reports/tai_cau_truc_2026-11-06.md), [Triển khai cải tiến 06/11](reports/cai_tien_2026-11-06.md), [Tổng hợp trao đổi và công việc](reports/bao_cao5thang10.md), [Đánh giá PostgreSQL/Agent 05/11](reports/live_agent_evaluation_2026-11-05.md), [Báo cáo phân tích hiện tại](reports/analysis_report.md), [báo cáo gốc](reports/bao_cao.md), [Hạn chế lịch sử bản 0.2 ngày 28/10](reports/han_che_2026-10-28.md) |
| Lịch sử | [Changelog hiện tại](history/changelog.md), [ghi chú dữ liệu gốc](history/DU_LIEU.md), [lịch sử gốc](history/THAY_DOI.md) |

`README.md` ở thư mục gốc được để rỗng theo yêu cầu để viết phần giới thiệu sản phẩm sau.
