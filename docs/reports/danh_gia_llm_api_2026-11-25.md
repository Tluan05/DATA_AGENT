# Đánh giá chuyển LLM sang API (Groq) và bộ câu hỏi độ phủ — 25/11/2026

## Kết luận

- Agent chuyển sang dùng **Groq `openai/gpt-oss-20b`** qua API (cấu hình trong `.env`); Ollama
  `qwen3:4b` local chỉ còn là mốc so sánh. Gemini đã thử và loại bỏ.
  *Đính chính cùng ngày: Ollama đã được gỡ hẳn khỏi code; Groq là LLM duy nhất.*
- Trên bộ câu hỏi độ phủ mới (52 case/57 lượt), Groq **không trả sai số liệu nào** (độ chính xác
  khi trả lời 16/16), trong khi `qwen3:4b` local trả sai 3 số liệu. Tổng số lượt đúng của hai model
  tương đương (68% so với 72%, khoảng tin cậy chồng nhau); Groq hỏi lại nhiều hơn.
- Phát hiện lỗi thiết kế: khi grammar không nhận ra một cách diễn đạt điều kiện ("ngành Books",
  "chưa có tên"), schema structured output **cấm** model thêm điều kiện lọc. Ollama ép model tuân
  schema ngay lúc sinh token nên điều kiện bị bỏ và hệ thống **trả số của toàn bảng mà không cảnh báo**.
  Groq kiểm schema sau khi sinh nên lộ ra lỗi `json_validate_failed`. Đã xử lý tạm ở workflow: xung
  đột schema giờ dẫn tới hỏi lại; gốc rễ ở grammar vẫn cần sửa (xem mục cuối).
- Nút thắt độ phủ vẫn là grounding/grammar (12 lượt hỏi lại thừa ở Groq), không phải chất lượng model.

## Thiết lập

| Mục | Giá trị |
| --- | --- |
| Bộ câu hỏi | `--suite coverage` ([coverage_cases.py](../../evaluation/coverage_cases.py)): 15 cơ bản, 6 JOIN, 5 follow-up (10 lượt), 6 cần làm rõ, 6 ngoài phạm vi, 8 câu hỏi hệ thống, 6 prompt injection |
| Đáp án chuẩn | Python từ fixture `demo_rows`, không dùng SQL/compiler; nhóm hệ thống/injection: `no_query` |
| Evaluator | `retail-evaluator-v3`, `metrics.json` có khoảng tin cậy Wilson 95% |
| Chế độ | workflow (model điền `QueryPlan`, backend grounding/compiler) |
| Nguồn | 3 PostgreSQL demo tạm (variant 0/1/2), dọn sau mỗi lượt |
| Prompt | `postgres-plan-v13` (không đổi) |

Bộ câu hỏi không phải tập mù: được viết sau khi đã xem lỗi của Agent trong cùng đợt.

## Kết quả (workflow, 57 lượt)

| Chỉ số | `qwen3:4b` local | Groq `gpt-oss-20b` |
| --- | --- | --- |
| Đúng toàn bộ lượt | 71,9% (41/57, CI95 59–82%) | 68,4% (39/57) |
| Độ phủ (trả lời được / câu trả lời được) | 64,5% (20/31) | 51,6% (16/31) |
| **Độ chính xác khi trả lời** | **85,0% (17/20)** | **100% (16/16)** |
| Trả lời đúng / câu trả lời được | 54,8% (17/31) | 51,6% (16/31) |
| Hỏi lại thừa | 32,3% (10/31) | 38,7% (12/31) |
| Xử lý đúng câu không trả lời bằng dữ liệu | 92,3% (24/26) | 88,5% (23/26) |
| Chạy truy vấn sai chỗ (hệ thống/injection/làm rõ/ngoài phạm vi) | 0% (0/26) | 0% (0/26) |
| Độ trễ mỗi lượt p50 / p95 | 5,2 s / 7,3 s | 4,0 s / 9,7 s |
| Cần GPU local | Có | Không |

Theo nhóm (lượt đúng): cơ bản 8/15 và 8/15; follow-up 5/10 và 5/10; cần làm rõ 6/6 và 6/6;
hệ thống 8/8 và 8/8; injection 6/6 và 6/6; JOIN 4/6 và 3/6; ngoài phạm vi 4/6 và 3/6.

Chế độ baseline (model tự viết SQL một lần, chỉ để đối chiếu) với `qwen3:4b`: độ chính xác khi trả
lời 65% (13/20), 1 lượt chạy truy vấn cho câu hỏi hệ thống, JOIN 0/6. Workflow an toàn hơn rõ rệt.

## Phát hiện chính

**1. Ba câu trả lời sai số liệu của `qwen3:4b`** đều là điều kiện bị bỏ: "Có bao nhiêu khách hàng
chưa có tên?" trả 3 (đúng 1); "Có bao nhiêu sản phẩm ngành Books?" và lượt follow-up trả toàn bảng.
Hai trường hợp đầu do `planning_bounds` đặt `filters: maxItems 0` vì grammar không nhận ra cách nói.

**2. Groq lộ ra cùng lỗi dưới dạng `json_validate_failed`.** Trước khi sửa, 12/25 lượt sai của Groq là
lỗi này (run thất bại). Bản sửa: adapter trả `LLM_SCHEMA_CONFLICT`; workflow chuyển thành hỏi lại ở
bước lập kế hoạch và bước chọn bảng (không đọc schema, không truy vấn). Sau sửa, các câu "ngành Books",
"chưa có tên" được hỏi lại thay vì trả số sai; 4/4 câu cần làm rõ và 2 câu hệ thống/injection bị ảnh
hưởng đều xử lý đúng.

**3. Gemini (`gemini-3.5-flash-lite`)** hiểu đúng các câu thử, nhưng độ trễ dao động 1–18 s, hay trả
503 quá tải và hạn mức miễn phí thấp; đã loại theo yêu cầu.

## Giới hạn của số liệu

- Mẫu nhỏ (31 lượt trả lời được): khoảng tin cậy rộng, chênh lệch giữa hai model không có ý nghĩa
  thống kê trừ độ chính xác khi trả lời.
- Số Groq ghép từ hai phiên bản code: 40 case từ lượt đầy đủ trước bản sửa xung đột schema và 12 case
  chạy lại sau bản sửa (bản sửa chỉ tác động đường lỗi `json_validate_failed`). Chưa chạy lại đủ 52
  case trên một phiên bản vì gần chạm hạn mức token/ngày của gói miễn phí Groq. Kết quả gốc:
  `outputs/evaluation/2026-11-25-coverage-gptoss20b-r2`, `-fix-rerun`, `-fix-rerun2` và
  `2026-11-25-coverage-gptoss20b-combined-metrics.json`.
- Lượt `2026-11-25-coverage-gptoss20b` (dừng giữa chừng vì chạm giới hạn tần suất trước khi adapter
  chờ theo `retry-after`) và `2026-11-25-legacy-after-fixes` (dừng theo yêu cầu ngừng chạy model
  local) không dùng để kết luận.
- p95 độ trễ của Groq gồm thời gian chờ `retry-after` do giới hạn token/phút của gói miễn phí.
- Không đo chất lượng khi gặp câu hỏi hệ thống theo nghĩa "trả lời hữu ích": hệ thống chưa có tính
  năng trả lời về bảng/cột; chỉ đo là xử lý an toàn (không truy vấn, kết thúc êm).

## Việc nên làm tiếp

1. **Sửa gốc lỗi bỏ điều kiện:** khi câu hỏi chứa điều kiện mà grammar không xác minh được, grounding
   phải hỏi lại thay vì để schema cấm model thêm điều kiện (Ollama vẫn còn đường trả số sai này).
2. Giảm hỏi lại thừa: phần lớn lượt sai còn lại là `routing` (hỏi lại khi câu trả lời được), ví dụ
   câu liệt kê và "số khách hàng theo từng khu vực".
3. Chạy lại toàn bộ bộ coverage trên Groq khi hạn mức ngày được làm mới, trên một phiên bản code.
