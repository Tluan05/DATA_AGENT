# Hợp đồng sản phẩm V1 và trạng thái triển khai

**Tên sản phẩm:** InsightAgent. **Người dùng V1:** một người phân tích dữ liệu bán hàng trên máy local.
**Mục tiêu V1:** dữ liệu được nạp vào warehouse PostgreSQL bằng pipeline quản trị có kiểm chất lượng và
lineage; người dùng hỏi bằng tiếng Việt trên nguồn có hợp đồng ngữ nghĩa và nhận câu trả lời gắn với bằng
chứng truy vấn. Olist là dữ liệu thật đầu tiên; nguồn `retail` giả lập dùng cho test/benchmark có đáp án chuẩn.

## Trạng thái hiện tại (25/11/2026): bản 0.4, đang nghiệm thu

- **Một luồng database.** Luồng CSV (upload → DuckDB → SQL tự viết) và module EDA Online Retail II đã gỡ.
- **Nạp dữ liệu:** CLI `insightagent-load` (spec ghim SHA-256 file nguồn, raw → bảng có kiểu → kiểm chất
  lượng → công bố nguyên tử, lineage ở `meta`). Olist đã nạp: 8 bảng, số dòng khớp file nguồn.
- **Semantic layer:** grammar, grounding, compiler, SQL policy, prompt và câu trả lời đọc hợp đồng của
  nguồn (`olist-v1`, `retail-demo-v1`). KPI Olist chưa phê duyệt: Agent chỉ đọc, đếm, liệt kê, nhóm và lọc;
  câu hỏi KPI được hỏi lại kèm định nghĩa đề xuất.
- **Agent:** LangGraph; model chỉ chọn bảng và điền `QueryPlan` qua structured output, backend quyết định
  ready/needs_input/unsupported và sinh SQL. LLM là **Qwen3 4B Instruct chạy local qua Ollama**; không còn
  API cloud. Model chỉ nhận câu hỏi, tên bảng/cột và kế hoạch, không nhận dòng dữ liệu.
- **Evidence:** mỗi số liệu có `result_id`, SQL, revision schema/ngữ nghĩa, checksum artifact; nguồn
  warehouse ghi thêm lần nạp đã đọc.

Chưa tuyên bố đạt V1 chỉ vì code/tests hoạt động. Xem [kế hoạch hợp nhất database](ke_hoach_hop_nhat_database.md),
[warehouse](../engineering/warehouse.md) và [nguồn live](../engineering/live-database.md).

## Chất lượng đã đo

- Model local (25/11/2026): `model-smoke` 6/6 lượt đạt trên nguồn demo, mỗi lượt khoảng 7–13 giây trên GPU
  4 GB. Chưa chạy lại bộ benchmark đầy đủ với model local.
- Groq `gpt-oss-20b` (25/11/2026, trước khi gỡ): bộ độ phủ 52 case, độ chính xác khi trả lời 100%, độ phủ
  52%; không trả sai số liệu. Xem [báo cáo](../reports/danh_gia_llm_api_2026-11-25.md). Không so trực tiếp
  với model local.
- Olist: smoke 20/25 câu đúng, 0 câu sai số liệu, 5 câu hỏi lại/lỗi; còn 14 phát hiện review (một số có thể
  trả số sai với cách hỏi chưa được nhận ra) cần sửa trước khi dùng thật.

## Quyết định nghiệp vụ còn mở

- KPI Olist (đơn hợp lệ, doanh thu, phí vận chuyển, tổng thanh toán, số khách hàng thật): định nghĩa đề xuất
  ở mục 5 của [kế hoạch hợp nhất database](ke_hoach_hop_nhat_database.md); tới khi duyệt giữ
  `business_approved=false`.
- Online Retail II chưa nạp; `Quantity * Price` chưa được phê duyệt là doanh thu thuần.
- Chưa có xác thực người dùng hoặc phân quyền nhiều người; API chỉ bind localhost. Không mở ra Internet.

## Đường tới V1

1. Sửa các phát hiện review của hợp đồng Olist; phê duyệt KPI Olist rồi bật trong hợp đồng.
2. Bộ câu hỏi Olist có đáp án tính độc lập từ file gốc, gồm phần câu hỏi người dùng tự viết và khóa hash
   trước khi chạy; đo đúng/sai theo đường đi của Agent với model local.
3. Mở rộng bộ câu hỏi và phân tích lỗi trước khi coi V1 đạt chất lượng; kiểm soát quyền/tài nguyên trước
   khi mở cho người dùng khác.
