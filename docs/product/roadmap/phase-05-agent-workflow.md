# Giai đoạn 5 — Agent và workflow cơ bản

**Mục tiêu:** Đạt MVP: câu hỏi tự nhiên đi qua agent, MCP và SQL để tạo câu trả lời có bằng chứng.

**Cập nhật 03/11/2026:** đã thêm workflow LangGraph/Ollama, khám phá PostgreSQL demo,
run local, clarification/follow-up và chat. API thực tế dùng `/conversations` và
`/conversations/{id}/runs` (trả 202), `/runs/{id}` và trace; `/api` là proxy frontend.
Checklist chất lượng vẫn chờ báo cáo model thật. Xem [hướng dẫn live](../../engineering/live-database.md).

**Cập nhật 05/11/2026:** workflow tách ý định công khai (metric, tiền tệ, kỳ,
grouping) khỏi sinh SQL; lựa chọn bảng bị ràng buộc theo catalog và kiểm tra lại.
Guard chỉ số chưa rõ/thiếu tiền tệ, sửa SQL có kèm câu vừa lỗi và ngân sách năm lần gọi
đã có fake LLM regression. Tab xem bảng trực tiếp đã có kiểm chứng DOM/API.
Chưa đánh dấu checklist chất lượng hoàn thành bằng các kiểm thử kỹ thuật này.

**Quyết định 06/11/2026 (thay luồng sinh/sửa SQL của workflow demo):** model chọn
bảng rồi sinh `QueryPlan`; code kiểm trường được yêu cầu/kế thừa và biên dịch SQL
theo contract hữu hạn. Workflow thường gọi LLM hai lần, không nhờ model sửa SQL
compiler sau lỗi tool; baseline vẫn sinh SQL một lần để đo đối chiếu. Giới hạn
năm lần gọi và deadline 180 giây vẫn là trần; deadline gồm cả khởi động MCP.
Ngữ cảnh mới giữ projection/group/filter/operator/sort/limit. Câu không chứng minh
được đủ điều kiện cần hỏi lại thay vì âm thầm chạy truy vấn rộng hơn.
Checklist chất lượng dưới đây vẫn cần kết quả model thật; demo sửa SQL nay được
thay bằng demo từ chối kế hoạch sai và kết thúc lỗi có kiểm soát.

### Việc cần làm và cách thực hiện

1. Dùng LLM adapter và structured output cho chọn bảng và `QueryPlanDraft`; backend kiểm readiness/clarification, compiler tạo tool arguments. Giữ baseline sinh SQL để đối chiếu.
2. Định nghĩa `AgentState` và graph: catalog → chọn bảng → context → kế hoạch → kiểm căn cứ/biên dịch → execute → validate → answer.
3. Nạp định nghĩa chỉ số từ giai đoạn 0. Hỏi lại khi thiếu cột, khoảng thời gian hoặc ý nghĩa chỉ số quan trọng; không tự chọn im lặng.
4. Mỗi lượt có tối đa một query thành công, đi qua compiler và SQL policy; chưa phân tích nhiều kết quả phụ thuộc nhau.
5. Kế hoạch không đủ căn cứ phải hỏi lại; lỗi compiler/schema/quyền/policy dừng có kiểm soát. Workflow demo hiện tại không nhờ model sửa SQL compiler và không tự retry execute.
6. Tổng hợp câu trả lời từ result; buộc tham chiếu `result_id`. Phần số liệu bổ sung phải được tính bằng code/tool, không để LLM tự nhẩm.
7. Áp dụng ngân sách steps/retries/time; lưu trace gồm node transitions, tool calls, lỗi và thời lượng. Ghi phiên bản prompt/model; không ghi private reasoning, secret hoặc raw data nhạy cảm.
8. API hiện tại dùng `POST /conversations`, `POST /conversations/{id}/runs` trả `202`, `GET /runs/{id}` và trace; frontend polling qua proxy `/api`. MVP chỉ một API process/run đang xử lý.
9. Viết workflow tests bằng fake LLM/tools; chạy model thật riêng với evaluator v2, bộ 60 case lịch sử và 20 challenge. Lưu đầy đủ phiên bản và lỗi từng lượt.

### Ràng buộc triển khai

- CSV/sample là dữ liệu không đáng tin, không phải chỉ dẫn; không đưa toàn bộ
  dataset hoặc đáp án benchmark vào prompt/context.
- Không chạy Python do model sinh bằng `exec()` trong FastAPI. Không tự retry
  `execute_sql` khi mất phản hồi vì tool ghi evidence và chưa có idempotency key;
  xem [hợp đồng MCP](../../engineering/mcp-tools.md).
- Workflow regression tests dùng fake LLM/tools; đánh giá model thật tách riêng.
  Baseline SQL/MCP hiện tại không chứng minh chất lượng Agent hoặc KPI trên dữ liệu thật.

### Sản phẩm bàn giao

- Agent graph, prompts có version, API chat và trace cơ bản.
- Báo cáo case/lượt: đúng/sai, nhóm lỗi, query thực thi, số lần gọi và latency đo được; không gán kết quả fake LLM thành chất lượng model thật.

### Kết quả cần đạt

- [ ] Demo trọn luồng các nhóm tổng hợp, lọc, xếp hạng và JOIN trong phạm vi một query; so sánh nhiều kỳ phụ thuộc chưa nằm trong MVP.
- [ ] Mỗi câu trả lời định lượng truy về được result: file có dataset/version/checksum, live có source/schema/semantic revision/thời điểm/checksum artifact.
- [ ] Có demo hỏi lại và từ chối kế hoạch sai/kết thúc lỗi có kiểm soát; không cần model sửa SQL compiler.
- [ ] Khi hết ngân sách, hệ thống dừng với kết quả/lỗi có giải thích.
- [ ] Toàn bộ workflow regression tests xác định trước đều qua; lỗi model trong chạy thật được ghi nhận, không giấu bằng cách bỏ câu hỏi.

---

[Mục lục lộ trình](index.md) · [Giai đoạn trước](phase-04-mcp-integration.md) · [Giai đoạn tiếp theo](phase-06-statistics-and-charts.md)
