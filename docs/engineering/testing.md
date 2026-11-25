# Chạy test và đọc báo cáo

Runner toàn repository là `scripts/run_checks.py`. Chạy từ gốc dự án sau khi cài
`requirements-dev.txt` trong `.venv` và chạy `npm ci` trong `frontend/`.
Runner giữ test công cụ, smoke model và benchmark thành các lượt riêng; kết quả
regression không chứng minh chất lượng hiểu câu hỏi của model.

## Chọn lượt chạy

| Mục đích | Lệnh | Phạm vi |
| --- | --- | --- |
| Sửa backend thường ngày | `.venv/bin/python scripts/run_checks.py quick --area backend` | Unit, fake LLM, policy, migration, kiến trúc |
| Sửa frontend thường ngày | `.venv/bin/python scripts/run_checks.py quick --area frontend` | Node test runner và TypeScript |
| Kiểm nhanh hai phía | `.venv/bin/python scripts/run_checks.py quick` | Hai nhóm trên |
| Trước bàn giao/CI | `.venv/bin/python scripts/run_checks.py regression` | Unit, frontend, contract, hai baseline, pip check, wheel, build và PostgreSQL riêng |
| Kiểm model/API local | `.venv/bin/python scripts/run_checks.py model-smoke` | Sáu lượt thật, một PostgreSQL demo mới |
| Kiểm trình duyệt thật | `.venv/bin/python scripts/run_checks.py browser` | Sáu lượt tương tự; lượt đầu qua Chromium → Vite proxy → API, mở evidence và refresh |
| Đánh giá model đầy đủ | `.venv/bin/python scripts/run_checks.py benchmark --suite legacy --mode both` | Ba PostgreSQL riêng, evaluator hiện có, cả baseline/workflow |
| Đo độ phủ câu hỏi tự nhiên/hệ thống/injection | `.venv/bin/python scripts/run_checks.py benchmark --suite coverage --mode both` | 52 case/57 lượt; `metrics.json` có độ phủ, độ chính xác, hỏi lại thừa, chạy truy vấn sai chỗ |
| Probe evaluator ngắn | `.venv/bin/python scripts/run_checks.py benchmark --limit 1 --mode both` | Chỉ kiểm một case cho mỗi mode, không gọi là benchmark đầy đủ |

`--area` chỉ được dùng với `quick`; regression luôn chạy đủ. Chọn theo phần đã sửa,
không tự suy từ Git khi checkout còn nhiều file chưa tracked. Chỉ sửa tài liệu
thì kiểm link/lệnh/nhất quán, không cần gọi model. Các bước trong một lượt chạy
**tuần tự** để log, lifecycle và tài nguyên có thứ tự rõ ràng. Không chạy đồng thời
hai lượt model nếu cần đo latency; runner chưa có khóa model giữa các lượt độc lập.

Các profile cần IPC local. `regression` cần Docker và image `postgres:17-alpine`;
runner tạo PostgreSQL tmpfs localhost mới, không dùng cấu hình `INSIGHTAGENT_TEST_SOURCES`
ngoài môi trường. Các profile model cần API key Groq trong `.secrets/groq_api_key` và mạng; model mặc định
theo `.env` hoặc `--llm-model`. Không tự đổi model khi thiếu điều kiện. Benchmark mặc định không nằm trong CI.

Profile browser dùng Playwright đã ghim trong extra tùy chọn `browser`, không
bắt CI/regression tải adapter này:

```bash
.venv/bin/python -m pip install -e '.[browser]'
```

Nó dùng
Chrome/Chromium hệ thống nếu có; nếu chưa có, cài browser riêng:

```bash
.venv/bin/python -m playwright install chromium
```

Giữ browser sandbox; không thêm `--no-sandbox` để làm test qua. Môi trường Linux có
thể cần thư viện hệ thống hỗ trợ Chromium; thiếu browser/quyền chạy sẽ là lỗi môi trường.

## Báo cáo và trạng thái

Mặc định mỗi lượt tạo một thư mục mới:

```text
outputs/test-runs/<ngày-giờ>-<id>/
├── summary.json        # Trạng thái chung, từng stage, số testcase và thời lượng
├── metadata.json       # Profile, phiên bản Python, fingerprint code/test/config
├── cases.jsonl         # Từng case đã hoàn tất: id, stage, status, error_type, seconds
├── logs/               # Stdout/stderr đã lọc credentials
└── evidence/           # Chỉ các profile model/benchmark có kết quả chi tiết
```

Có thể chọn `--output <thư_mục_mới>`; thư mục đã tồn tại bị từ chối. Không dùng chung
output cho hai lượt. `outputs/` được Git ignore và không phải nơi backup tự động.
Lưu báo cáo quan trọng ở vị trí bền vững hoặc tải artifact CI; `/tmp` chỉ dành cho
infrastructure và catalog thử nghiệm có thể xóa sau lượt chạy.

Summary dùng `running` trong lúc chạy; kết thúc là `passed`, `failed`,
`environment_error` hoặc `interrupted`. Chỉ `passed` trả exit code 0. Thiếu socket,
Docker hoặc API key Groq không được biến thành skipped/passed. Một assertion thất bại
vẫn là thất bại, kể cả process trả 0. Bộ test không phát case hoặc smoke thiếu sáu
lượt không thể xanh. Skip/expected failure của unittest cũng không được tính đạt.

`case_total` đếm testcase đã phát event; không đếm build/typecheck/preflight thành
case. Mỗi unittest có subtest vẫn tính một case, bất kỳ subtest lỗi làm case đó lỗi.
Hai baseline có 18 đối chiếu SQL mỗi bộ; hai câu deferred của mỗi bộ không tính đạt.
Nếu bị ngắt trước khi chạy hết, số case là số thực sự đã hoàn tất; đọc thêm stage
và trạng thái chung, không lấy riêng tỷ lệ case đã hoàn tất để tuyên bố đạt.

Runner append+flush+fsync từng case và thay summary nguyên tử; log ghi theo dòng.
SIGINT/SIGTERM cho phép lưu `interrupted` và dọn đúng container do lượt này tạo.
Nếu lệnh stop trả lỗi, token sở hữu được giữ trong
`evidence/cleanup-<n>/demo-state.json` (không có password/source config) để sau đó
chạy `backend/scripts/demo_database.py stop --directory <thư_mục_cleanup>` khi
Docker hoạt động lại. Phần này không nằm trong whitelist upload CI.
SIGKILL, máy tắt hoặc Docker mất kết nối không thể đảm bảo cleanup; khi đó summary
có thể còn `running`, không phải thành công. Không dùng `docker compose down -v`
hoặc xóa volume thật để dọn thử nghiệm. Timeout command dừng process group; hành vi
hủy SQL phía PostgreSQL vẫn do integration test riêng kiểm chứng.

## Sáu lượt smoke có oracle độc lập

Dùng fixture variant 0 mới, không phải `retail_demo` người dùng đã nạp thêm mẫu:

| Lượt | Câu hỏi / thao tác | Kết quả phải đạt |
| --- | --- | --- |
| 1 | Doanh thu GBP tháng 1/2026? | 230.00; một execute, có evidence |
| 2 | Còn tháng 2/2026? | 100.00; giữ hội thoại |
| 3 | Doanh thu? | `needs_input`, không execute, không result |
| 4 | Áp dụng batch rồi hỏi doanh thu GBP tháng 2/2026 | 125.00 từ dữ liệu đã commit |
| 5 | Restart API, trả lời làm rõ GBP tháng 1/2026 | 230.00; tiếp tục pending conversation |
| 6 | Follow-up tháng 2 trong hội thoại ban đầu | 125.00; evidence 100.00 cũ vẫn nguyên |

Oracle chỉ nằm ở harness, không đưa vào context model. Harness kiểm status,
số lần execute, số từ rows, answer, binding source/run/schema/semantic, checksum
artifact và tổng số artifact. Profile browser còn kiểm UI gửi câu hỏi, mở SQL /
checksum và reload không POST lại. API/catalog dùng thư mục tạm; chỉ metadata
whitelist và evidence dữ liệu giả lập được sao chép về output. Không lưu private reasoning.

## Benchmark và CI

Benchmark giữ nguyên evaluator, oracle, split và chính sách hiện có. `--split`,
`--mode`, `--suite`, `--limit` được chuyển tới evaluator; không nhân bản engine.
Mỗi case phát event và giữ báo cáo chi tiết riêng dưới `evidence/benchmark/`.
Model digest, prompt/runtime, fixture verification, cache/latency nằm trong metadata
của evaluator. Runner kiểm consistency code/nguồn sau lượt; case sai hoặc consistency
không đạt làm lượt lỗi. Đây là quy tắc báo lỗi nghiêm ngặt của runner, không tự thay
mục tiêu nghiệm thu 80% trong hợp đồng. Probe/smoke không chứng minh đạt mục tiêu đó;
các suite lịch sử đã được xem khi phát triển cũng không phải tập mù mới.

CI cài môi trường rồi gọi cùng profile regression. Bước `upload-artifact` chạy
`always()` với whitelist summary, metadata, cases và log đã lọc, giữ 14 ngày. Không
upload source config, secret, catalog hoặc toàn bộ evidence. Lỗi cài dependency
trước khi runner khởi động có thể chưa tạo báo cáo; đọc log setup của job. Chạy CI
trên GitHub thực sự vẫn cần push/PR do người dùng thực hiện; chạy local không thay thế nó.
