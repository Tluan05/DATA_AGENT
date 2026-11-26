# Tài liệu dự án

InsightAgent chạy một luồng database: dữ liệu nạp vào warehouse PostgreSQL bằng CLI có kiểm chất lượng
và lineage, mỗi nguồn có hợp đồng ngữ nghĩa, Agent LangGraph dùng LLM local (Qwen3 4B Instruct qua Ollama)
để hỏi đáp tiếng Việt với câu trả lời gắn evidence. Giới thiệu nhanh ở [README](../README.md).

| Nhóm | Tài liệu |
| --- | --- |
| Sản phẩm | [Hợp đồng V1 và trạng thái](product/v1_contract.md), [kế hoạch hợp nhất một luồng database](product/ke_hoach_hop_nhat_database.md) (giai đoạn P1–P5, KPI Olist chờ duyệt) |
| Vận hành và phát triển | [Hướng dẫn phát triển](engineering/development.md), [chạy test và báo cáo](engineering/testing.md), [frontend](../frontend/README.md) |
| Dữ liệu và Agent | [Warehouse và nạp Olist](engineering/warehouse.md), [nguồn PostgreSQL, LLM local và Agent](engineering/live-database.md), [MCP](engineering/mcp-tools.md) |
| Kiến trúc | [Cấu trúc sản phẩm và ranh giới module](engineering/project-structure.md), [quyết định kiến trúc](engineering/architecture-decisions.md) |
| Báo cáo | [Đánh giá Groq và bộ câu hỏi độ phủ 25/11/2026](reports/danh_gia_llm_api_2026-11-25.md) (trước khi chuyển sang LLM local) |
| Lịch sử | [Lịch sử thay đổi](history/changelog.md) |

Tài liệu và báo cáo của luồng CSV/EDA, roadmap cũ và kế hoạch ban đầu đã gỡ khỏi `docs/` ngày 25/11/2026;
nội dung còn trong lịch sử Git (commit `e3728c7` trở về trước).
