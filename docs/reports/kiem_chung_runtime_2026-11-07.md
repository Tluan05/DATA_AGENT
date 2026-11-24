# Kiểm chứng chạy lại InsightAgent — 07/11/2026

## Kết quả và phạm vi

Chưa phát hiện sai lệch kết quả hoặc lỗi runtime mới trong các kịch bản đã chạy.
Đã kiểm tra lại tests, baseline, wheel và luồng thật qua Vite proxy → FastAPI →
MCP → PostgreSQL/Ollama, sau đó khởi động lại API để kiểm hội thoại/evidence.
Không sửa mã runtime, prompt, SQL policy hoặc đổi model trong đợt này.

Đây là regression và smoke test trên dữ liệu giả lập riêng. Sáu lượt model thật
đạt không chứng minh Agent đúng với mọi câu hỏi hoặc đạt mục tiêu held-out 80%.

## Môi trường và cách cô lập

- Dùng `.venv` hiện có; API có storage/catalog SQLite riêng trong `/tmp`.
- PostgreSQL 17 demo variant 0 chạy trong container **mới**, tmpfs, không volume,
  bind localhost. Không dùng `.env`, `.secrets`, `data/`, `var/` hoặc DB thật.
- API và Vite chạy cổng localhost tạm, không chiếm cổng server đang dùng của
  người dùng. Các request smoke đi qua proxy `/api` thật của Vite.
- Ollama `0.34.0`, model `qwen3:4b`, prompt `postgres-plan-v13`; temperature 0,
  `think=false`, context 4096, output 768 token; không đặt seed hoặc fallback model.
- Model digest: `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`.
  Có lưu hash source/runtime metadata riêng, không lưu prompt hoặc private reasoning.
- `/api/ps` báo model dùng `2728006778` byte VRAM. Không coi lần chạy này là đo
  CPU thuần hoặc bằng chứng đã kiểm toàn bộ GPU driver.

## Các kiểm tra tự động đã chạy mới

| Nhóm | Kết quả thực tế |
| --- | --- |
| Backend unit | **161/161 đạt**, 21,757 giây, không skip |
| HTTP/MCP/lifecycle contracts | **16/16 đạt**, 31,883 giây, không skip |
| PostgreSQL integration cô lập | **9/9 đạt**, 16,746 giây, không skip |
| Frontend DOM/HTTP mock | **21/21 đạt**, không fail/cancel/skip/todo |
| TypeScript/Vite | Strict typecheck gồm noUnusedLocals/noUnusedParameters và build đạt |
| CSV SQL reference | **18 đáp án khớp**, 2 câu làm rõ/thiếu dữ liệu tách riêng |
| MCP stdio baseline | **18 đáp án khớp**, 2 câu deferred tách riêng |
| Distribution | Wheel trong venv mới ngoài checkout: migration, API, MCP, worker và CLI đạt |
| CLI backend | **7/7** lệnh `--help` đạt tại `backend/scripts/` |
| Tài liệu trước khi thêm báo cáo này | **49 Markdown, 311 link/anchor** hợp lệ |
| Nền môi trường | `pip check`, compileall, Compose với `.env.example`, `git diff --check` đạt |

Các test cần socket/process chạy ở môi trường cho phép IPC; không skip để báo
đạt. Thông báo `QUERY_TIMEOUT` trong ca cố ý gây quá hạn là kết quả được kiểm
chứng, không phải lỗi mới ngoài dự kiến.

PostgreSQL được verifier độc lập kiểm schema/PK/FK/kiểu và toàn bộ fixture trước,
sau integration. Cả hai khớp seed gốc: 3 customers, 3 products, 5 orders,
7 order_lines; schema revision và hash snapshot fixture không đổi. Đây là hash
của snapshot fixture được đọc và kiểm, không phải checksum toàn database.

## Chạy thật qua frontend proxy và API

Tổng cộng **35 assertion hạ tầng/vòng đời đạt**, gồm:

| Luồng | Điều đã xác nhận |
| --- | --- |
| Vite → API | HTML, main module, LivePage và SourceDataView được Vite transform; health và các API đi qua proxy thành công |
| Nguồn PostgreSQL | Chỉ có nguồn demo đăng ký; danh mục đúng bốn bảng, context có revision |
| Query thủ công | Doanh thu eligible GBP toàn kỳ bằng `330.00`; trả về đúng theo contract, không dùng Quantity × Price |
| Giới hạn và kiểu | Row limit giữ cảnh báo cắt; NULL và mã CSV `001`, `002` được giữ nguyên |
| SQL policy/revision | `DROP TABLE` bị từ chối; revision không đúng trả `SCHEMA_CHANGED`/409 |
| File/version | Upload, query, tạo version 2; version 1 và evidence trước vẫn truy lại đúng |
| Live update | Batch demo commit làm tổng GBP từ `330.00` thành `355.00`; query mới có result ID mới, artifact cũ không đổi |
| Độ mới nguồn | `upstream_updated_at` vẫn null; không biến thời điểm query thành watermark nguồn |
| Hội thoại/refresh | GET history lặp lại không tạo run/query/evidence mới |
| Restart API | Bốn run ban đầu giữ nguyên status/result reference; evidence, checksum và pending clarification đọc lại được |
| Clarification | Trả lời phần thiếu tạo run mới; thành công xóa pending question |
| Follow-up sau update | Cùng hội thoại truy vấn lại dữ liệu mới; kết quả tháng 2 cũ `100.00` vẫn bất biến |

Sau toàn bộ probe có đúng **6 run và 11 result artifacts**, khớp các lần gửi
tường minh: 5 query model thành công và 6 query thủ công. Trace mỗi run thành
công có đúng một `execute_source_sql`; run cần làm rõ không thực thi SQL.
Mỗi run gọi LLM hai lần. Không replay POST/query khi polling hoặc restart.

## Sáu lượt Ollama thật

Đáp án kiểm tra nằm ở harness bên ngoài ứng dụng; không đưa đáp án hoặc cả
dataset vào context model. Các lần gọi dùng provider/model/config hiện có.

| Thời điểm và câu hỏi | Kết quả quan sát | Thời gian toàn lượt |
| --- | --- | ---: |
| Ban đầu: `Doanh thu GBP tháng 1/2026?` | succeeded, `230.00 GBP` | 42,336 giây |
| Cùng hội thoại: `Còn tháng 2/2026?` | succeeded, `100.00 GBP` | 32,533 giây |
| Hội thoại mới: `Doanh thu?` | needs_input, không có query | 22,723 giây |
| Sau commit batch: `Doanh thu GBP tháng 2/2026?` | succeeded, `125.00 GBP` | 25,869 giây |
| Sau restart, làm rõ lượt đang chờ: `GBP tháng 1/2026` | succeeded, `230.00 GBP`, pending được xóa | 23,287 giây |
| Sau restart, hỏi lại trong hội thoại cũ: `Còn tháng 2/2026?` | succeeded, `125.00 GBP`, result ID mới; artifact `100.00` cũ vẫn đúng | 24,621 giây |

Các đáp án đúng gồm eligibility, currency và kỳ UTC; số liệu câu trả lời khớp
evidence của đúng source/run. Lượt đầu quan sát khi model chưa được load theo
`/api/ps`; các lượt sau không unload model. Không coi bảng này là benchmark
cold/warm có lặp hoặc thí nghiệm latency kiểm soát đầy đủ.

## Nhận xét còn lại

- Các luồng đã kiểm hoạt động, nhưng độ trễ khoảng **23–42 giây/lượt** còn đáng
  chú ý khi demo chat. Chưa đo tải/concurrency hay độ biến động qua nhiều lần chạy.
- Đây là sáu lượt có lựa chọn, không phải chạy lại 60 case/held-out/challenge.
  Điểm benchmark frozen cũ giữ nguyên ý nghĩa lịch sử; chưa công bố điểm mới,
  chưa đánh dấu MVP đạt chất lượng hoặc tăng phần trăm hoàn thành.
- Grammar vẫn hữu hạn; nhiều predicate/kỳ/logic chưa được chứng minh đầy đủ cần
  hỏi lại. Không suy từ các câu đơn giản thành khả năng phân tích tự do.
- Frontend được kiểm bằng DOM tests, build và HTTP/Vite proxy thật; **chưa có QA
  thao tác trực quan bằng trình duyệt** trong lần này.
- Chưa build Docker image, chạy CI remote hoặc EDA toàn raw data. Không kết nối
  database thật của người dùng để chứng minh các môi trường đó tương đương.
- Logs/snapshot `/tmp` của phiên cũ không còn trong môi trường hiện tại. Đợt này
  chạy mới và đối chiếu đáp án độc lập, không tuyên bố diff toàn bộ byte source
  trước/sau tái cấu trúc hoặc model thật hoàn toàn không đổi chất lượng.
- KPI Online Retail II vẫn `business_approved=false`, `NOT_READY`; dữ liệu demo
  không dùng để phê duyệt định nghĩa nghiệp vụ của nguồn thật.

## Bằng chứng và dọn môi trường

Trong lúc chạy, log kiểm chứng được lưu ở `/tmp/insightagent-20261107-backend-*.log`,
`/tmp/insightagent-20261107-frontend-*.log`,
`/tmp/insightagent-20261107-postgres.log`,
`/tmp/insightagent-20261107-runtime.log` và `/tmp/insightagent-20261107-restart.log`.
Report/trace/evidence/metadata của probe được lưu trong
`/tmp/insightagent-20261107-runtime/`; cấu hình demo ở thư mục `/tmp` riêng.
Sau lần gián đoạn phiên, các thư mục `/tmp` này không còn trong môi trường khi
kiểm tra bàn giao. Các số liệu trên được ghi từ kết quả thực thi đã hoàn tất
trước gián đoạn; không coi chúng là lượt chạy lại sau gián đoạn. Báo cáo hiện
tại giữ kết quả tổng hợp, không commit runtime storage hoặc credentials. Muốn
kiểm tra lại toàn bộ trace/artifact bằng file cần chạy lại probe trong môi
trường phù hợp, không tự khôi phục hoặc tạo giả evidence đã mất.

Các API/Vite process của probe đã dừng sau kiểm tra; không tác động server của
người dùng. PostgreSQL demo được xác minh lần cuối rồi dừng theo token sở hữu;
không xóa volume hoặc dữ liệu thật. README gốc tiếp tục rỗng; không commit/push.
