# Triển khai runner và báo cáo kiểm thử — 07/11/2026

Đã triển khai cách chạy test, lưu kết quả bền vững, CI artifact và kiểm tra browser
thật theo kế hoạch thảo luận. Phạm vi là công cụ kiểm chứng; không sửa nghiệp vụ,
SQL policy, prompt `postgres-plan-v13` hoặc model `qwen3:4b`. Không commit/push,
không dùng database/volume thật và giữ README gốc rỗng.

## Các phần đã bổ sung

- `scripts/run_checks.py`: năm profile `quick`, `regression`, `model-smoke`,
  `browser`, `benchmark`; `quick --area backend|frontend` giúp chọn đúng phần cần
  kiểm thường ngày. Regression vẫn chạy đầy đủ trước bàn giao.
- `scripts/checks/unittest_report.py` và `node_reporter.mjs`: phát metadata từng
  testcase từ runner thực tế, không đếm số file thành số test. Skip, thiếu case,
  thất bại subtest hoặc exit 0 nhưng có case lỗi đều không thể xanh.
- `scripts/checks/live_smoke.py`: sáu lượt API/Ollama/MCP/PostgreSQL thật, có oracle
  độc lập, cập nhật batch đã commit, follow-up, clarification và restart. Profile
  browser dùng Chrome/Chromium sandbox, qua Vite proxy, mở evidence và reload
  để kiểm tra không POST lại.
- Ba script evaluator hiện có nhận thêm `--report-events`; giữ mặc định và engine
  chấm hiện có. Baseline SQL không được biến thành đánh giá chất lượng Agent.
- Output mới cho mỗi lượt dưới `outputs/test-runs/`, gồm summary, metadata,
  cases JSONL, log đã lọc và evidence phù hợp. Case được append/fsync khi hoàn tất,
  summary thay nguyên tử; output cũ không bị ghi đè.
- Phân biệt `failed`, `environment_error`, `interrupted`; các trạng thái này trả mã
  khác 0. Timeout dừng process group; SIGTERM có cleanup cho API/browser/demo.
  Nếu Docker cleanup lỗi, giữ riêng state sở hữu để có thể dọn an toàn sau đó.
- `.github/workflows/checks.yml` dùng cùng regression runner và upload whitelist
  báo cáo/log bằng `always()`, giữ 14 ngày. Không upload catalog, credentials hay
  toàn bộ evidence. Playwright nằm trong extra tùy chọn `browser` của pyproject;
  regression/CI không phải cài adapter browser.
- Thêm 10 unit test cho độ bền báo cáo, lỗi giả xanh, redaction, timeout, gián đoạn,
  cleanup và cách ly cấu hình thật. Hướng dẫn tại [tài liệu kiểm thử](../engineering/testing.md).

## Kết quả thực sự đã chạy

Lượt regression cuối: `outputs/test-runs/20261107-093831-dd42625c/summary.json`.

| Nhóm | Số phép kiểm tra đạt |
| --- | ---: |
| Backend unit, bao gồm 10 test runner mới | 171 |
| HTTP/MCP/run contracts | 16 |
| PostgreSQL integration trên instance mới | 9 |
| Frontend Node/Testing Library | 21 |
| CSV SQL baseline | 18 |
| MCP SQL baseline | 18 |
| Tổng | **253** |

Typecheck, frontend build, pip check, wheel ngoài checkout, preflight IPC/Docker,
khởi tạo và dọn PostgreSQL thử nghiệm cũng đạt; không đếm các command này vào 253
case. Mỗi baseline giữ hai câu deferred ngoài số đối chiếu đạt.

Lượt browser đầy đủ:
`outputs/test-runs/20261107-093603-cc49d04b/summary.json`, **6/6 đạt**.
Số từ evidence lần lượt là 230.00, 100.00, cần làm rõ không query, 125.00 sau
commit batch, 230.00 sau restart/trả lời làm rõ, và 125.00 ở follow-up cuối.
Đã kiểm checksum, source/run binding, số execute, tổng năm result artifact,
lịch sử và byte evidence 100.00 cũ không đổi. Screenshot UI thật ở
`evidence/live/browser.png` trong lượt đó. Model digest được lưu cùng evidence,
không suy chất lượng model từ việc sáu lượt này đạt.

Probe evaluator:
`outputs/test-runs/20261107-093304-8ac40f5e/summary.json`, **2/2 đạt**:
một case legacy cho mỗi mode baseline/workflow trên ba instance riêng.
Đây chỉ kiểm tích hợp runner/evaluator, không phải chạy lại bộ benchmark đầy đủ.
Evaluator đã xác minh consistency code/nguồn ở cuối lượt.

Kiểm SIGTERM thật:
`outputs/test-runs/interruption-2fe409ba/summary.json` ghi `interrupted`, exit 1,
không có testcase hoàn tất; chỉ một browser stage được tạo, stop demo đạt và
container thuộc lượt đó đã bị dọn. Báo cáo kiểm tra riêng ở
`evidence/interruption-check.json`. Kết quả này là kiểm chứng xử lý gián đoạn,
không được tính như một lượt smoke sáu câu thành công.

Một lượt trong sandbox bị chặn socket đã ghi đúng `environment_error` và exit 1
(`20261107-092835-343f427c`); không skip để báo đạt. Các lượt IPC/DB/browser nêu trên
được chạy lại với quyền môi trường phù hợp. Sau bổ sung SIGTERM handler đã chạy
lại 10 unit test runner, kiểm SIGTERM thật và regression cuối nêu trên.

Compileall, pip check, cú pháp workflow YAML, liên kết tài liệu và diff whitespace
đã được kiểm tra. Chưa chạy workflow trên GitHub; mới kiểm cấu hình và chạy cùng
runner ở local.

## Giới hạn và cách sử dụng

Các artifact hiện nằm trong workspace và được Git ignore, không tự xuất hiện trong
clone mới. Chúng không còn phụ thuộc `/tmp`; catalog/credentials thử nghiệm vẫn ở
thư mục tạm và được dọn. Giữ bản sao báo cáo quan trọng nếu cần lưu lâu dài.

Các stage chạy tuần tự; chọn `quick --area` và tách model khỏi regression là tối ưu
đang áp dụng. Chưa tự chọn test từ Git diff, chưa chạy nhiều stage song song và
chưa có khóa Ollama giữa hai runner độc lập. Không chạy hai lượt model đồng thời
khi đo latency. SIGKILL/máy tắt không thể bảo đảm ghi summary cuối hoặc cleanup.

Chưa chạy benchmark 60 case/heldout đầy đủ trong đợt này; chưa công bố cải thiện
accuracy, đạt mục tiêu 80%, phần trăm hoàn thành mới hoặc hiệu năng CPU/GPU.
KPI Online Retail II vẫn chưa phê duyệt và `NOT_READY`.

Lệnh thường dùng:

```bash
.venv/bin/python scripts/run_checks.py quick
.venv/bin/python scripts/run_checks.py regression
.venv/bin/python scripts/run_checks.py browser
```
