# Báo cáo PostgreSQL/Agent local — 03/11/2026

**Kết luận: đã có triển khai và kiểm chứng nền tảng; chất lượng model chưa đạt nghiệm thu MVP.** Không dùng kết quả SQL/MCP hoặc fake LLM để tuyên bố Agent đạt chất lượng.

## Phương pháp và môi trường

- 60 case, 40 development / 20 heldout theo họ câu hỏi; ba biến thể dữ liệu giả lập. Hai chế độ cùng model: baseline sinh SQL một lần và workflow chọn schema + kiểm tra/sửa lỗi có giới hạn.
- Oracle Python/Decimal độc lập; không đưa đáp án vào prompt. Follow-up chấm kết quả cuối và yêu cầu đủ số lượt thành công.
- Model `qwen3:4b`, digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`; Ollama 0.34.0, prompt `postgres-local-v5`, context 4096, output 768, temperature 0, think=false.
- Máy i5-12500H, RAM khoảng 16 GB. `ollama ps` khi đo báo 25%/75% CPU/GPU, model resident khoảng 3,5 GB. Không phải phép đo CPU thuần; không sửa driver.
- Latency là thời gian mỗi case gồm MCP startup và các lượt hội thoại, trên máy dùng chung; không phải SLA hoặc benchmark tải. Usage giữ load_duration/prompt_eval_count/eval_count, không ước tính chi phí cloud.
- Hạn chế đánh giá: log một phần tập heldout của lần v4 bị ngắt đã được xem khi điều tra; tập này không còn là đánh giá mù. Kết quả v5 là kiểm tra thăm dò, cần một heldout mới khi chốt chất lượng; không xóa hay thay câu khó sau khi xem kết quả.

## Kết quả đo đầy đủ

| Chế độ | Đúng / tổng | Development | Heldout đã có tiếp xúc | p50 / p95 (giây) |
| --- | --- | --- | --- | --- |
| baseline | 11/60 | 9/40 | 2/20 | 4.15 / 10.33 |
| workflow | 16/60 | 12/40 | 4/20 | 5.53 / 12.47 |

| Nhóm | Baseline | Workflow |
| --- | --- | --- |
| basic | 7/24 | 14/24 |
| join | 0/12 | 0/12 |
| followup | 0/12 | 0/12 |
| clarification | 4/6 | 2/6 |
| unsupported | 0/6 | 0/6 |

Workflow đạt 2/16 case trả lời được trong heldout và 2/4 case làm rõ/ngoài phạm vi. Chưa đạt mục tiêu 80% và đúng toàn bộ nhóm phân loại.

Subset phát triển 6 case chạy hai lần: 12/12 đạt. Đây là subset đơn giản, không thay thế kết quả đầy đủ. Cold-start smoke ban đầu có load_duration trong artifact riêng; không so trực tiếp latency smoke prompt cũ với benchmark v5.

## Phân tích lỗi

- Model hỏi lại cả câu đủ thông tin, nhầm metric hoặc sinh literal ngày không hợp lệ. Workflow có nhánh sửa lỗi cú pháp/cột, không tự retry lỗi quyền/policy.
- Một số SQL chạy thành công nhưng sai filter, grouping hoặc follow-up; đây là lỗi chất lượng, không phải thành công của Agent.
- JOIN/ranking có câu dùng SELECT DISTINCT ngoài hợp đồng hiện tại hoặc thiếu guard KPI nên bị chặn. Không nới policy để làm đẹp điểm.
- Nhóm unsupported thường trả needs_input thay vì unsupported; evaluator không gộp hai trạng thái để tăng điểm.
- Renderer lấy số từ evidence nên không tự bịa số; điều đó vẫn không chứng minh query trả lời đúng câu hỏi.

## Kiểm chứng kỹ thuật và giới hạn

- Backend regression/fake LLM, API/MCP và migration: kết quả cuối được ghi trong audit cùng ngày.
- Integration PostgreSQL: 5/5 đạt trên nguồn variant 0 cô lập, bao gồm quyền đọc, timeout phía DB, schema drift, batch idempotency, rollback và artifact integrity.
- SQL baseline CSV và MCP baseline: mỗi đường 18/18 khớp; hai câu làm rõ/thiếu dữ liệu không được tính là Agent trả lời đúng.
- Frontend: hai file test đạt, gồm bảy kịch bản DOM/HTTP mock; TypeScript/Vite build đạt. Có thêm kiểm tra trình duyệt thật: chọn nguồn, gửi câu hỏi, xem SQL/evidence và refresh giữ cùng result.
- CI đã có cấu hình, chưa chạy trên GitHub. Chưa nghiệm thu multi-user/public, PostgreSQL catalog vận hành thật, khôi phục sau sự cố hệ thống hoặc desktop/mobile đầy đủ.

## Artifact và tái lập

- [Metadata/model digest/code hash](../../outputs/evaluation/2026-11-03-postgres-mvp/full/metadata.json).
- [Tất cả 120 lượt đánh giá case](../../outputs/evaluation/2026-11-03-postgres-mvp/full/cases.jsonl).
- [Tổng hợp với p95 nearest-rank](../../outputs/evaluation/2026-11-03-postgres-mvp/full/summary_nearest_rank.json). `summary.json` gốc giữ nguyên; bản này sửa cách lấy phân vị cho nhóm rất nhỏ, không đổi đáp án hoặc lượt đo.
- [Subset lặp](../../outputs/evaluation/2026-11-03-postgres-mvp/repeat/cases.jsonl).
- [Lần v4 bị ngắt](../../outputs/evaluation/2026-11-03-postgres-mvp/interrupted-v4/interrupted.json) được giữ; không gộp vào điểm v5.
- Snapshot mã nguồn đúng code hash nằm dưới `outputs/evaluation/2026-11-03-postgres-mvp/full/implementation/`. Sau phép đo đầy đủ có hardening chặn operator tùy biến, TABLESAMPLE/ONLY và schema hệ thống; được kiểm chứng bằng regression riêng. Không đổi prompt hay nới policy.
- [Ảnh trình duyệt](../../outputs/evaluation/2026-11-03-postgres-mvp/ui-live.jpg). UI result `83752656-e74a-4896-9552-ce749aacc33b`, source `d7bb3bda-f3f1-4e8d-9a7b-587b523315bf`; SQL/checksum hiển thị trong ảnh và evidence runtime.
- Raw reports/evidence nằm trong `outputs/` bị Git ignore, không được commit. Báo cáo Markdown là bản tóm tắt; muốn chia sẻ phép đo phải chuyển artifact giả lập theo quy trình riêng.

Cách chạy lại nằm trong [hướng dẫn live](../engineering/live-database.md). Không dùng các số đo này làm KPI dữ liệu bán hàng thật.
