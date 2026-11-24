# Quyết định MCP local — 21/10/2026

## Tổ chức backend — 06/11/2026

- Một Python package trong `backend/src`, API/services/Agent/MCP/database/evidence
  tách trách nhiệm. Không thêm service triển khai độc lập.
- Bootstrap chung tạo dependency; service constructor thuần; repository giữ SQL
  catalog và transaction hoàn tất run. Migration đóng gói cùng database module.
- Giữ protocol/entrypoint cũ qua facade/launcher mỏng; không sao chép nghiệp vụ.
- Xem [cấu trúc sản phẩm](project-structure.md) và
  [bằng chứng refactor](../reports/tai_cau_truc_2026-11-06.md). Điểm model frozen
  trước refactor không được gán thành kết quả đo trên source hash mới.

## MCP local — quyết định lịch sử

- Dùng Python MCP SDK 2.3.0 đã pin và kiểm thử với dependency hiện tại. Chọn
  stdio để tích hợp local; chưa triển khai endpoint mạng/auth đa người dùng.
- Server bọc service, không gọi vòng qua HTTP API và không chứa LLM.
- Giữ logic integrity dùng chung cho SQL/context; evidence vẫn do SQL service ghi.
- Context fixture gắn với hash nguồn cố định, không áp dụng cho CSV cùng schema.
- Client adapter kiểm tra schema, có timeout đọc, không tự retry có side effect.
- Chuẩn hóa lỗi nghiệp vụ trong structuredContent và isError; schema validation
  trước handler do SDK quản lý. Log chỉ trên stderr.
- Phần tiếp theo: workflow một LLM, run/correlation context và benchmark Agent.

Xem [hợp đồng và hướng dẫn MCP](mcp-tools.md) để chạy và nghiệm thu.

## QueryPlan cho PostgreSQL demo — 06/11/2026

- Workflow `postgres-plan-v13` dùng model để chọn bảng và lập kế hoạch có kiểu;
  compiler dựng SQL theo contract hữu hạn của bốn bảng. Baseline sinh SQL một
  lần vẫn giữ riêng để so sánh bằng cùng executor/policy/evaluator.
- Kiểm căn cứ từ câu hỏi/context trước biên dịch; chưa đủ căn cứ thì hỏi lại.
  Không coi JSON Schema đúng là đã hiểu đúng nghiệp vụ. Grammar hữu hạn chưa
  chứng minh mọi cách diễn đạt tiếng Việt.
- Biểu thức KPI và hướng JOIN do code giữ; policy kiểm độc lập, không cho model
  tự sửa SQL compiler sau lỗi rồi thay nghĩa kế hoạch. Không tự retry execute.
- Context follow-up giữ phép chiếu, nhóm, operator/filter/value, kỳ, tiền tệ,
  thứ tự và giới hạn; mỗi lượt đọc dữ liệu mới, evidence cũ giữ bất biến.
- Evaluator v2 giữ vai trò/kiểu/thứ tự cột, chấm từng lượt và xác minh fixture thật.
  Suite release tách khỏi lịch sử; freeze hash trước inference, không tự nhận
  đây là tập mù hoặc đo CPU thuần. Mục tiêu chất lượng vẫn cần kết quả thực tế.
- Đây là thay thế đường sinh SQL của workflow demo, không phải framework nhiều
  Agent, hỗ trợ mọi DB/schema hoặc công cụ SQL tùy ý. API/MCP và luồng CSV giữ
  ranh giới service cũ.
