# PostgreSQL/Agent local — đánh giá tiếp nối 05/11/2026

**Kết luận: luồng PostgreSQL live, giao diện xem dữ liệu và một lượt hỏi Agent đã chạy được; chất lượng Agent vẫn chưa đạt nghiệm thu.** Workflow v11 trả lời đúng 18/60 case (30%). Trên 16 case trả lời được của heldout đã có tiếp xúc trong quá trình điều tra trước đây, chỉ đúng 2 (12,5%); 0/4 case cần làm rõ/ngoài phạm vi đạt kỳ vọng. Không dùng số này làm KPI bán hàng thật.

## Phạm vi và phương pháp

- Chạy lại 60 case (40 development, 20 heldout theo họ câu hỏi), trên ba biến thể dữ liệu giả lập. Có so sánh baseline sinh SQL một lần với workflow khám phá schema, hiểu intent rồi sinh/kiểm tra SQL. Oracle độc lập; đáp án không nằm trong context model.
- Model `qwen3:4b`, digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`, Ollama 0.34.0; prompt `postgres-local-v11`, context 4096, output 768, temperature 0, `think=false`.
- Heldout đã từng được xem trong các lần điều tra trước; đây là phép đo thăm dò, không phải đánh giá mù. Không sửa câu hỏi/đáp án sau khi xem kết quả.
- Latency tính theo từng case, gồm workflow/các lượt hội thoại trên máy dùng chung. Workflow có p50 10,61 giây và p95 20,72 giây (nearest-rank); không phải SLA hay phép đo tải. Máy có GPU nhưng kết quả không đại diện CPU thuần.

## Kết quả v11

| Nhóm | Development | Heldout đã có tiếp xúc | Tổng |
| --- | ---: | ---: | ---: |
| Tổng hợp/lọc cơ bản | 12/16 | 2/8 | 14/24 |
| Chọn bảng và JOIN | 0/8 | 0/4 | 0/12 |
| Follow-up | 4/8 | 0/4 | 4/12 |
| Cần làm rõ | 0/4 | 0/2 | 0/6 |
| Ngoài phạm vi/thiếu dữ liệu | 0/4 | 0/2 | 0/6 |
| **Tổng** | **16/40** | **2/20** | **18/60** |

Mục tiêu đề ra là ít nhất 80% trên nhóm trả lời được của heldout và đúng toàn bộ nhóm cần làm rõ/ngoài phạm vi. Thực tế workflow đạt 2/16 (12,5%) ở nhóm trả lời được và 0/4 ở nhóm cần phân loại. Baseline cùng đợt đạt 18/60; workflow v11 tăng từ 14/60 ở lần v10 nhưng không tăng điểm so với baseline, đồng thời chậm hơn (p50 10,61 giây so với 4,14 giây baseline). Vì vậy chưa có bằng chứng workflow phức tạp hơn đang cải thiện chất lượng tổng thể.

Subset lặp gồm 12 case development được chạy hai lần (24 lượt): 8/24 lượt đúng; 12/12 case có cùng trạng thái đúng/sai giữa hai lần. Độ lặp ổn định không đồng nghĩa với độ chính xác cao: cả JOIN, follow-up, clarification và unsupported đều sai ở subset này.

## Kiểm chứng tích hợp tiếp tục

- Đã chạy một câu hỏi thật qua API, runner, Ollama, MCP và PostgreSQL demo: `COUNT(*)` trên `retail.customers` trả 23. Run `04aa3bec-ed07-4a52-8d98-4a26cede2364` thành công, 3 lượt gọi model, SQL và evidence được lưu; artifact result `9710d7b9-b885-443f-841a-e332d3b06e19`. Đây là smoke test một câu, không chứng minh chất lượng chung.
- UI xem dữ liệu đã được kiểm tra bằng test DOM/build và HTTP proxy → API → PostgreSQL: đọc tối đa số dòng chọn trước, giữ Decimal dạng chuỗi, cảnh báo cắt dòng, lưu evidence và đọc lại đúng artifact. Môi trường browser automation không khả dụng trong lượt này nên không báo đã QA hình ảnh.
- PostgreSQL demo bền vững có 100 `order_lines` mẫu mới cùng dữ liệu fixture; tổng sau nạp là 23 khách hàng, 15 sản phẩm, 45 đơn và 107 dòng ghi nhận. Batch được kiểm tra đủ 10 điều kiện và sau stop/start vẫn đạt; dữ liệu là giả lập, `business_approved=false`.
- Kiểm thử phần mềm đã chạy: 53/53 backend/fake-LLM tests, 6/6 PostgreSQL integration tests dùng instance cô lập, 10/10 kiểm tra seed, frontend tests và build đạt. Không dùng database demo có dữ liệu để chạy integration tests.

## Kết luận và bước tiếp theo

Phần nền hiện đủ để demo chọn nguồn, xem dữ liệu, hỏi Agent và truy ngược SQL/evidence; phần Agent chưa đạt chất lượng portfolio như một hệ hỏi đáp đáng tin cậy. Các lỗi nổi bật vẫn là JOIN và chọn metric/ý định, đặc biệt hỏi lại hoặc phân loại sai. Giữ policy SQL hiện tại; không đánh dấu M6 đạt, không gọi KPI thật sẵn sàng và không công bố heldout như benchmark độc lập. Bước kế tiếp nên tập trung phân tích từng lỗi intent/SQL trên development, thiết kế thêm tập đánh giá mù mới trước khi điều chỉnh prompt/model, rồi chạy lại full benchmark.

## Artifact tái lập

- [Kết quả workflow v11](../../outputs/evaluation/2026-11-05-agent-v11-full/summary.json), [60 case](../../outputs/evaluation/2026-11-05-agent-v11-full/cases.jsonl), [metadata/model digest](../../outputs/evaluation/2026-11-05-agent-v11-full/metadata.json).
- [Baseline và workflow v10](../../outputs/evaluation/2026-11-05-agent-v10-full/summary.json), [case log](../../outputs/evaluation/2026-11-05-agent-v10-full/cases.jsonl).
- [Subset lặp v11](../../outputs/evaluation/2026-11-05-agent-v11-repeat/summary.json), [case log](../../outputs/evaluation/2026-11-05-agent-v11-repeat/cases.jsonl).
- [Smoke Agent API/evidence](../../outputs/verification/2026-11-05-ui-api/agent-live.json), [kiểm tra giao diện qua API](../../outputs/verification/2026-11-05-ui-api/report.json).
- [Hướng dẫn demo PostgreSQL/Agent](../engineering/live-database.md). Các output runtime bị Git ignore; báo cáo không chứa raw data hoặc secret.
