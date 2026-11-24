# Rà soát repository InsightAgent — 15/10/2026

## Kết luận hiện tại

Nền tảng local 0.2 chạy được: CSV upload → profile/version → SQL đọc → evidence JSON. Compose kết nối PostgreSQL, dữ liệu phân tích lưu DuckDB. Pipeline EDA Online Retail II và notebook chạy được. **Đây chưa phải V1 Agent**: chưa có hỏi đáp ngôn ngữ tự nhiên, UI, xác thực người dùng hoặc quy tắc KPI dữ liệu thật được phê duyệt. Không dùng kết quả fixture để tuyên bố KPI của Online Retail II đã đúng.

Các lỗi cấu hình, cấp version đồng thời và xử lý kết quả truy vấn nêu bên dưới đã được sửa trong lần rà này. Không xóa dữ liệu, volume PostgreSQL, báo cáo lịch sử hay notebook gốc. `README.md` ở gốc tiếp tục để trống theo yêu cầu.

## Phạm vi kiểm tra theo thư mục

| Thư mục / file | Đã đối chiếu | Kết quả và giới hạn |
| --- | --- | --- |
| Cấu hình gốc: `.env.example`, `compose.yaml`, `Dockerfile`, `.dockerignore`, `.gitignore`, `pyproject.toml`, `requirements*.txt`, `.python-version`, `alembic.ini` | Ưu tiên cấu hình DB, secret, quyền file, build image, dependency runtime/dev và ignore | Compose hợp lệ; image build/khởi động; `.env`, `.secrets/`, `data/`, `var/`, build metadata bị Git bỏ qua. Dependency trực tiếp được pin, dependency gián tiếp chưa có lockfile. |
| `src/insightagent/settings.py`, `api.py` | Nạp `.env`, chọn SQLite/PostgreSQL, route và lỗi HTTP | Test có `data_root` riêng không chạm DB thật; Compose dùng secret và host `db`. API chỉ phù hợp localhost vì chưa có auth. |
| `src/insightagent/datasets.py`, `catalog.py` và `migrations/` | Giới hạn CSV, profile streaming, snapshot, version, schema DB, migration | Sửa khóa cấp version giữa các process dùng cùng `var/`; kiểm tra file lỗi không được đăng ký. Chưa có kiểm thử khôi phục sau crash hoặc backup đồng bộ catalog + file. |
| `src/insightagent/sql_service.py` | AST allowlist, giới hạn dòng/thời gian, snapshot hash, JSON evidence | Sửa lỗi thiếu DuckDB thành lỗi rõ ràng và số không hữu hạn thành JSON hợp lệ. Chưa có checksum được lưu cho file DuckDB, nên hash CSV một mình chưa chứng minh file phân tích không bị sửa. |
| `src/insightagent/data_profile.py`, `contracts.py`, `kpi_reference.py`, `summary.py`, `pipeline.py` | EDA, hợp đồng KPI, fixture và trạng thái tổng hợp | Pipeline thật chạy trên 1.067.371 dòng/8 cột; 6 kiểm tra nhất quán, 11 phép tính tay, 13 ca biên đạt. `business_approved=false`, KPI thật `NOT_READY`. EDA hiện đọc CSV nhiều lần và nạp pandas toàn bộ; cần benchmark khi tăng quy mô. |
| `scripts/` | Setup secret, entrypoint phân tích, benchmark | Setup không ghi đè secret; benchmark chỉ dùng thư mục tạm. File `.env` cũ cần kiểm tra UID/GID khi chuyển máy. |
| `tests/`, `evaluation/`, `fixtures/` | Test backend, 20 câu hỏi fixture, baseline SQL | 23 test đạt; 18 đáp án SQL tham chiếu khớp, 2 câu cần hỏi lại/thiếu dữ liệu. Đây chưa phải đánh giá Agent end-to-end. |
| `notebooks/` | Cấu trúc và thực thi notebook EDA | Notebook 9 cell hợp lệ, thực thi thành công trong thư mục tạm; logic tính toán nằm ở package Python. |
| `docs/` | Link nội bộ, phân biệt hiện trạng với thiết kế mục tiêu/lịch sử | Không có link Markdown nội bộ gãy. `NHAN_XET.md` ngày 09/10 có mô tả hiện trạng cũ; đã gắn cảnh báo. Roadmap và `plan.md` là mục tiêu, không phải tính năng đã giao. |
| `data/`, `outputs/`, `var/` | Sự hiện diện, vai trò và Git ignore | Online Retail II là demo EDA; 9 CSV Olist chưa được nối vào luồng sản phẩm. `outputs/` là artifact tạo lại được; `var/` giữ dataset/evidence runtime. Không xóa hoặc sửa dữ liệu người dùng. |

## Lỗi đã sửa và lý do

1. `.env` bị nạp ngay khi import, khiến test dùng nhầm PostgreSQL local. Nay chỉ nạp khi tạo app local không có `data_root` riêng; cấu hình thiếu hoặc secret lỗi sẽ báo rõ. `DATABASE_URL` local được ưu tiên trước các biến PostgreSQL local, còn Docker secret được ưu tiên cao nhất.
2. Compose từng lấy `POSTGRES_DB/USER` chung với cấu hình host và bắt buộc `APP_UID/GID` mà `.env` hiện có thiếu. Nay Compose dùng biến `INSIGHTAGENT_POSTGRES_*` riêng, host DB nội bộ `db`, và có giá trị mặc định cho UID/GID; script setup sinh UID/GID thật cho môi trường mới.
3. Hai service/process cùng upload vào một dataset từng có thể cùng chọn một số version và ghi đè file. Khóa file trong `var/.ingest.lock` giữ nguyên thứ tự cấp version trên một máy/shared filesystem hỗ trợ `flock`.
4. Truy vấn khi file DuckDB biến mất từng có thể trả HTTP 500; nay trả lỗi truy vấn có nội dung rõ. Giá trị float `NaN`/`Infinity` trong kết quả được biểu diễn bằng chuỗi để evidence và HTTP response là JSON hợp lệ.
5. Baseline từng in cố định số câu chưa trả lời; nay đếm từ bộ câu hỏi. `.gitignore`/`.dockerignore` bỏ qua build metadata. Dockerfile cài dependency trước khi copy source để tận dụng cache khi chỉ sửa code. Mật khẩu PostgreSQL local không còn nằm trong `.env` hiện tại; Docker vẫn đọc secret riêng.

## Rủi ro còn mở, theo mức ảnh hưởng

| Mức | Rủi ro | Điều kiện xử lý trước khi mở rộng |
| --- | --- | --- |
| Chặn public | API chưa có auth, owner vẫn cố định `local`; `/health` chỉ cho biết tiến trình chạy. | Thiết kế danh tính/quyền theo dataset, giới hạn request và kiểm tra readiness trước khi mở khỏi localhost. |
| Chặn KPI thật | Nguồn CSV và chính sách doanh thu/hoàn/hủy/thuế/kỳ đầy đủ chưa được người phụ trách xác nhận. | Phê duyệt hợp đồng nghiệp vụ, fixture theo quy tắc mới và test trên dữ liệu được phép dùng. |
| Cao cho tính đúng | Chỉ snapshot CSV có SHA-256 lưu trong catalog; file DuckDB có thể bị thay đổi mà evidence vẫn mang hash CSV đúng. | Lưu checksum/manifest cho DuckDB khi ingest, migration cho dữ liệu cũ và kiểm tra trước truy vấn; cân nhắc chi phí I/O. |
| Trung bình | Upload được kiểm tra 128 MiB trong service, sau khi framework đã nhận/spool multipart; số request đồng thời và dung lượng đĩa chưa được giới hạn ở lớp HTTP. | Đặt giới hạn body/rate/quota tại proxy hoặc middleware trước khi phục vụ nhiều người. |
| Trung bình | Catalog và các file `var/` là hai nơi lưu khác nhau; lỗi/crash giữa bước ghi file và commit DB có thể để lại orphan. | Thiết kế recovery/cleanup và backup/restore đồng bộ; không xóa file thủ công theo catalog chưa đối chiếu. |
| Trung bình | Dependency gián tiếp và base image chưa khóa bất biến; chưa có CI. | Lock môi trường/build và chạy test, baseline, Compose config trong CI khi chuẩn bị bàn giao GitHub. |
| Theo quy mô | EDA pandas toàn bộ, query hash lại CSV mỗi lần, DuckDB dùng bộ nhớ/CPU cố định; Olist chưa có mapping và mục đích trong sản phẩm. | Benchmark theo kích cỡ thật, rồi tối ưu dựa trên số đo; quyết định giữ hay tách Olist khỏi demo. |

## Bằng chứng kiểm chứng

- `python -m unittest discover -s tests -v`: **23/23 đạt**.
- `python evaluation/run_baseline.py`: **18 SQL tham chiếu khớp**, 2 câu không thuộc nhóm trả lời được.
- `python -m insightagent.pipeline --output-dir /tmp/insightagent-audit-output`: **1.067.371 dòng/8 cột**, 6 kiểm tra nhất quán đạt, nghiệp vụ vẫn PENDING.
- Notebook EDA thực thi qua `nbconvert` vào `/tmp`, không sửa notebook nguồn.
- `docker compose config --quiet` đạt; `docker compose up -d --build` chạy được; `GET /health` trả `ok`; API đọc lại một version 24 dòng đã có trong PostgreSQL mà không tạo thêm dataset. Volume PostgreSQL được giữ nguyên.
- Kiểm tra link tương đối trong tài liệu Markdown: **0 link gãy** tại thời điểm rà soát.

Ưu tiên tiếp theo là chốt quy tắc nghiệp vụ và manifest toàn vẹn dữ liệu trước khi gắn Agent/LLM vào kết quả. Khi có câu hỏi tự nhiên, phải đánh giá toàn bộ câu trả lời theo định nghĩa chỉ số, không chỉ kiểm tra SQL chạy được.

## Cập nhật 21/10/2026 — API tests, checksum và timeout

- Nguyên nhân test API treo đã tái hiện độc lập: sandbox chặn socketpair.send
  (`EPERM`), khiến AnyIO/asyncio không đánh thức event loop. API tests có preflight
  báo lỗi môi trường; cùng hai test chạy đạt ngoài sandbox. Không đổi endpoint để
  né lỗi môi trường.
- Migration 0002 bổ sung analytics_sha256; ingest mới lưu checksum DuckDB sau khi
  đóng kết nối, query kiểm tra cả CSV/DuckDB, evidence mang cả hai hash.
- Legacy không được tự gán hash từ file chưa xác minh. Hàm rebuild_verified_version
  xác minh CSV và tạo version mới, giữ bản cũ; chưa chạy chuyển đổi dữ liệu người dùng.
- SQL chuyển sang subprocess riêng có terminate/kill và thu hồi process khi hết
  deadline. Test chạy query nặng thật, xác nhận không lưu evidence khi timeout và
  query sau đó vẫn hoạt động. Chưa có queue hay quota tổng worker.
- Kiểm chứng: **27/27 backend tests đạt** ngoài sandbox với SQLite/file tạm;
  **18/18 SQL baseline khớp**, 2 câu cần làm rõ/thiếu dữ liệu. Migration legacy được
  test trên SQLite; chưa chạy lại Docker/PostgreSQL trong lần cập nhật này.
- Rủi ro checksum DuckDB và timer cùng process nêu trong báo cáo cũ đã được xử lý
  ở phạm vi trên. Hướng dẫn vận hành và giới hạn deadline nằm trong development.md.

## Cập nhật 21/10/2026 — MCP local

- MCP Python SDK 2.3.0, hai tool `get_dataset_context`/`execute_sql`, server stdio
  và client adapter có khám phá/schema validation, giới hạn chờ, không tự retry.
- Context tối đa 32 KiB, semantic fixture gắn với hash; dữ liệu khác UNMAPPED.
  HTTP/SQL/MCP context dùng chung kiểm tra integrity, SQL tool dùng service cũ.
- Kiểm chứng cuối: **33/33 tests đạt trong 16,923 giây**, gồm sáu integration
  scenarios MCP chạy process thật; 18/18 SQL tham chiếu khớp qua MCP, evidence
  khớp file lưu. `pip check` không phát hiện dependency hỏng.
- Test MCP bao gồm startup lỗi, server bị kill/đóng bình thường, giới hạn context,
  version, owner khác, checksum, SQL policy và timeout. Kiểm thử dùng storage tạm.
- Chưa có Agent/LLM, run_id từ workflow, auth đa người dùng hoặc triển khai MCP
  HTTP. Hai câu cần làm rõ/thiếu dữ liệu chờ đánh giá Agent.
- Hướng dẫn và hợp đồng: [MCP tools](mcp-tools.md).

## Cập nhật 03/11/2026 — PostgreSQL demo và Agent local

- Đã bổ sung registry/context nguồn live, policy PostgreSQL/FK JOIN riêng, worker đọc có
  timeout/giới hạn RAM, evidence live có checksum artifact, ba MCP tools mới, LangGraph
  và Ollama qwen3:4b, run local/polling và hai chế độ frontend. Giữ nguyên nguồn CSV.
- M0 sửa file upload version còn giữ khi đổi dataset và SQL baseline thiếu eligibility.
  Catalog có migration 0003 và khóa migration local để API/MCP không chạy đồng thời.
- Kiểm chứng thực chạy: **49/49 backend/fake LLM tests đạt** trong 15,516 giây;
  **5/5 PostgreSQL integration tests đạt**, chạy lại sau hardening/giới hạn RAM;
  **18/18 SQL baseline và 18/18 MCP baseline** khớp. Frontend hai file test đạt
  (bảy kịch bản DOM/HTTP mock), TypeScript/Vite build đạt; pip check đạt.
- Sandbox chặn IPC đã được báo đúng và suite chạy lại ở môi trường cho phép IPC.
  Tests dùng SQLite/storage tạm; PostgreSQL nguồn nằm trong container demo riêng.
- Trình duyệt thật đã xác minh nguồn/bảng, chuyển chế độ CSV, gửi câu hỏi qua Ollama/MCP,
  mở SQL/evidence, đọc lại và refresh giữ cùng result_id. Chưa QA đầy đủ mobile/accessibility.
- Đã chạy 60 case ở hai chế độ: baseline **11/60**, workflow **16/60**. Subset phát triển
  sáu case lặp hai lần đạt 12/12; không thay thế full suite. Chất lượng Agent **chưa đạt**.
  Phương pháp, lỗi, tiếp xúc heldout trong debug và artifact tại
  [báo cáo đánh giá](../reports/live_agent_evaluation_2026-11-03.md).
- Runtime Ollama báo dùng 25%/75% CPU/GPU; không sửa driver, không gọi cloud. Không coi đây
  là benchmark CPU thuần. Các lần smoke/benchmark bị ngắt vẫn được lưu riêng.
- CI đã có file workflow; chưa push/commit hay chạy GitHub CI. Không chạy lại toàn bộ
  EDA, không sửa dữ liệu/volume thật; README gốc giữ rỗng. Hướng vận hành:
  [PostgreSQL/Agent local](live-database.md).

## Cập nhật 05/11/2026 — dữ liệu demo, explorer và Agent v11

- Nguồn demo PostgreSQL riêng được dựng lại trên volume bền vững sau khi container demo
  cũ chạy tmpfs đã mất dữ liệu. Nạp 100 `order_lines` mẫu cùng customer/order/product;
  tổng hiện tại: 23 customers, 15 products, 45 orders, 107 order_lines. Batch giữ fixture,
  có idempotency marker, không phê duyệt KPI thật. Verify trước và sau restart: 10/10 đạt.
- Frontend có tab xem dữ liệu, chọn bảng, đọc giới hạn dòng và hiển thị schema/evidence.
  Frontend tests/build và kiểm tra HTTP proxy → API → PostgreSQL đạt; browser automation
  host không khả dụng nên không có xác nhận QA hình ảnh.
- Agent v11 thêm intent có metric nullable và hỏi làm rõ khi thiếu định nghĩa/tiền tệ;
  SQL policy không đổi. Full workflow: **18/60**, baseline: **18/60**. Heldout đã có tiếp xúc
  trước đó: workflow đúng **2/16** câu trả lời được và **0/4** câu làm rõ/ngoài phạm vi.
  Subset development 12 case × 2 lần đạt 8/24 lượt, trạng thái ổn định 12/12 case.
  Chưa đạt M6; kết quả và caveat trong [báo cáo 05/11](../reports/live_agent_evaluation_2026-11-05.md).
- API smoke chạy thật với câu đếm customers: trả 23, SQL/evidence được lưu và đọc lại;
  chỉ chứng minh đường tích hợp cho một câu hỏi. Kiểm chứng: 53 backend/fake-LLM,
  6 PostgreSQL integration, 10 seed checks, frontend tests/build đều đạt ở các lần chạy ghi nhận.
- Giữ database demo, API và Vite local chạy để tiếp tục xem. Test PostgreSQL cô lập được
  dọn riêng sau benchmark; không đụng volume catalog/dữ liệu lịch sử, không commit/push.
