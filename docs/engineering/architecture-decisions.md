# Quyết định MCP local — 21/10/2026

## Tổ chức backend — 06/11/2026

- Một Python package trong `backend/src`, API/services/Agent/MCP/database/evidence
  tách trách nhiệm. Không thêm service triển khai độc lập.
- Bootstrap chung tạo dependency; service constructor thuần; repository giữ SQL
  catalog và transaction hoàn tất run. Migration đóng gói cùng database module.
- Giữ protocol/entrypoint cũ qua facade/launcher mỏng; không sao chép nghiệp vụ.
- Xem [cấu trúc sản phẩm](project-structure.md) và
  bằng chứng refactor (đã gỡ, xem lịch sử Git). Điểm model frozen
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

## Một luồng database và semantic layer — 25/11/2026

Trạng thái: đã triển khai P1–P4 ngày 25/11/2026 (semantic layer, warehouse/CLI nạp, hợp đồng Olist, gỡ
luồng CSV và module EDA). Metadata dataset CSV cũ được lưu trữ ở bảng `legacy_csv_*` của catalog
(migration `0004`); evidence CSV lịch sử vẫn đọc được.

- Bỏ luồng CSV (upload → DuckDB → người dùng tự viết SQL). Dữ liệu được nạp vào PostgreSQL
  "warehouse" bằng pipeline quản trị (CLI ELT: `raw` nguyên văn → `core` có kiểu/PK/FK → kiểm chất
  lượng, ghi lineage SHA-256 file nguồn). Người dùng cuối chỉ hỏi đáp qua Agent trên nguồn database.
- Hiểu nghiệp vụ tách khỏi code lõi thành **hợp đồng ngữ nghĩa** theo từng nguồn (thực thể, nhãn
  tiếng Việt, vai trò cột, metric KPI, điều kiện bắt buộc, giới hạn). Grammar, grounding, compiler,
  SQL policy, prompt và renderer đọc hợp đồng; thêm nguồn mới không sửa code lõi.
- Database demo `retail` giả lập giữ làm nguồn test/benchmark có đáp án chuẩn; Olist là dữ liệu thật
  đầu tiên. KPI của nguồn thật chỉ bật khi hợp đồng có `business_approved=true`.
- Thứ tự triển khai giữ ứng dụng luôn có một đường dữ liệu hoạt động: semantic layer (không đổi hành
  vi) → warehouse Olist → Agent trên Olist → gỡ luồng CSV. Xem
  [kế hoạch hợp nhất](../product/ke_hoach_hop_nhat_database.md).

## LLM local thay cho API cloud — 25/11/2026

- Agent dùng **Qwen3 4B Instruct chạy local qua Ollama** (`agent/providers/ollama.py`); adapter Groq, API key
  và secret Compose đã gỡ. Lý do: hạn mức gói miễn phí (200.000 token/ngày) không đủ cho benchmark/smoke,
  và dữ liệu câu hỏi/schema không rời khỏi máy.
- Adapter chỉ nhận địa chỉ local (loopback, `host.docker.internal` cho Compose), không fallback cloud.
  Structured output bằng `format` của Ollama, ràng buộc cứng cả biên cấm (model 4B hay tự thêm trường thừa);
  `enum` cạnh `anyOf` được chuẩn hóa vì Ollama bỏ qua dạng đó. Hệ quả: điều kiện mà grammar chưa nhận ra bị
  bỏ lúc giải mã thay vì thành `LLM_SCHEMA_CONFLICT` như Groq, nên grammar/hợp đồng phải nhận ra điều kiện
  (cụm nghiệp vụ cố định, lưới an toàn `unbound_literals`). Nhánh workflow đổi `LLM_SCHEMA_CONFLICT` thành
  câu hỏi lại đã gỡ; output sai schema là `LLM_INVALID_OUTPUT` (run thất bại, không che lỗi runtime).
- Ngân sách context kiểm trước khi gửi (7.000 byte, cận trên số token) vì Ollama tự cắt prompt dài mà không
  báo. Chất lượng model local phải đo bằng benchmark riêng; không dùng số của Groq.
