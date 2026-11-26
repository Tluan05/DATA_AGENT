# Lịch sử thay đổi

## Chuyển lõi phân tích sang package Python — 15/10/2026

- Đưa đọc CSV, EDA, hợp đồng KPI, phép tính tham chiếu và tổng hợp trạng thái vào `src/datapilot/` với CLI `datapilot-analyze`.
- Đưa fixture 24 dòng vào `fixtures/kpi_reference.csv` và thêm bảy bài kiểm tra hồi quy trong `tests/`.
- Giữ một notebook EDA trình bày kết quả; bỏ ba notebook dùng để chạy logic KPI và kết luận.
- Giữ nguyên ba JSON đầu ra so với pipeline notebook trước đó, ngoại trừ thời điểm tạo hồ sơ; kiểm tra thực tế 6/6, 11/11 và 13/13 đạt. KPI thật tiếp tục `NOT_READY`.
- Cập nhật README và tài liệu theo cấu trúc mới. Các mục bên dưới ghi lại những trạng thái trước chuyển đổi, không mô tả cấu trúc hiện tại.

# Tinh gọn giai đoạn đầu — 15/10/2026

Theo yêu cầu người dùng: thống kê mô tả và tác vụ cơ bản dùng notebook; bỏ các file chưa phục vụ giai đoạn hiện tại.

## Phạm vi thay đổi

- Notebook tự đọc CSV bằng pandas và thư viện chuẩn, không còn import package nội bộ.
- Thêm bảng mean/std/min/phân vị/trung vị/max và phân bố quốc gia; giữ thống kê chất lượng và thời gian.
- Bỏ `datapilot/`, `configs/`, `schemas/`, `scripts/`, `tests/` cùng CLI và bộ tính KPI giả lập khỏi bản làm việc.
- Bỏ `pyproject.toml`, metadata package và gỡ cài đặt editable `datapilot-week1` trong `.venv`; dùng `requirements.txt` cho ba thư viện chính.
- Bỏ bộ tài liệu triển khai/kế hoạch dài và output cũ khỏi workspace sau khi sao lưu. Giữ một README và hai tài liệu ngắn đang cần. Quy tắc code nằm ngay README.
- Giữ nguyên 10 CSV người dùng cung cấp và môi trường `.venv`. Không sửa các thư mục ẩn do môi trường quản lý.

Đây là thay đổi phạm vi thực tế, không chỉ đổi tên folder. Bản hiện tại chỉ phục vụ CSV Online Retail local đã biết nguồn: không còn reader XLSX bảo thủ, scanner adapter, snapshot/registry, bộ so sánh profiler hay reference KPI engine. Chưa tuyên bố an toàn cho upload file không tin cậy. Các phần này chỉ đưa trở lại khi chức năng hệ thống cần tới.

Notebook kiểm tra cấu trúc record, giữ chuỗi định danh, công bố sai kiểu và kiểm tra hash. Hash chỉ so sánh tại thời điểm đo; không thay thế snapshot bất biến. Pandas nạp toàn bộ bảng vào RAM. Kết quả nằm trong notebook; chạy lại cập nhật kết quả notebook, không tạo bộ evidence cho từng run.

## Kiểm chứng chuyển đổi

- Đã chạy toàn bộ 7 cell code bằng kernel Jupyter mới trong `.venv`.
- 10 nhóm chỉ số trên toàn bộ 1.067.371 dòng khớp bằng chứng cũ; đây là kiểm tra lúc chuyển đổi, notebook không phụ thuộc evidence cũ khi chạy.
- Đã kiểm tra BOM, mã có số 0 đầu, ô nhiều dòng, chuỗi NA, ô thiếu, header sai, dòng lệch cột/file rỗng, chặn bộ data_test và xử lý NaN/Inf/số không nguyên.
- Bảng mô tả tính trên các giá trị số hợp lệ; các kiểm tra tổng số dòng và hash nguồn đều đạt.
- Bộ 39 tests cũ thuộc triển khai đã bỏ, không dùng nó để tuyên bố notebook mới đã được kiểm thử tương đương toàn bộ chức năng cũ.

## Phục hồi khi cần

Bản sao trước thay đổi: `/tmp/datapilot-before-notebook-only-20261015-000432.zip`.

Archive chứa 114 file, gồm code, tests, cấu hình, tài liệu gốc DOCX, notebook có output cũ và artifacts. Đã kiểm tra CRC archive trước khi xóa. Raw data và `.venv` không nằm trong archive vì vẫn giữ nguyên tại dự án.

Đây là file tạm ở `/tmp`, có thể bị hệ điều hành dọn; muốn giữ lâu dài cần chuyển archive sang nơi lưu trữ của bạn. Không giải nén đè trực tiếp lên bản đang dùng; giải nén sang thư mục riêng để chọn phần cần khôi phục. Nếu khôi phục CLI/package cũ, cần cài lại package bằng pyproject của bản sao.


## Tách task thành notebook riêng — 15/10/2026

Theo yêu cầu tiếp theo: giữ gọn nhưng mỗi công việc có một file, không dồn tất cả vào một notebook.

- Thêm 00: bài toán/phạm vi; 02: định nghĩa KPI; 03: tính tay/ca biên; 04: kết luận/bàn giao.
- Giữ EDA trong 01, thêm một cell xuất tóm tắt cho 04. Các cell tính EDA trước đó không thay đổi.
- 03 đưa fixture 24 dòng vào chính notebook, không tạo lại engine, package, cấu hình hay thư mục tests. Chỉ kiểm chứng toán học theo giả định đã ghi.
- Ba JSON cố định trong `outputs/tuan_01/` do 01–03 tạo để 04 sử dụng; không tạo nhiều bản snapshot/run. Chạy lại ghi đè bản kết quả gần nhất.
- Giữ nguyên ghi nhận của người dùng ở cuối notebook 01. Các trạng thái phê duyệt để chưa xác nhận, không tự đánh dấu tuần 1 hoàn thành.
- Bản sao trước lần tách: `/tmp/datapilot-before-task-notebooks-20261015.zip` (tạm, ngoài repository).

Sự thay đổi này bổ sung nhiệm vụ nghiệp vụ/kiểm chứng còn thiếu trong phạm vi notebook; không khôi phục yêu cầu CLI/XLSX/security của kiến trúc hệ thống cũ.

Kiểm chứng sau khi tách: 5 notebook/22 cell code chạy thành công bằng kernel Jupyter sạch; 11 phép đối chiếu tính tay và 13 ca biên của task 03 đạt. Notebook 04 đọc được đủ ba JSON và giữ trạng thái chờ xác nhận. Đã kiểm tra schema notebook, liên kết nội bộ và docstring tiếng Việt; code EDA ban đầu, phần ghi nhận cuối notebook 01 và hash của cả 10 CSV nguồn được giữ nguyên.

## Sửa độ chính xác và tái lập — 15/10/2026

- Task 01 đọc `Quantity` trực tiếp từ chuỗi vào miền Int64, không kiểm tra tính nguyên sau khi đã đổi sang `float`. Có ca chặn hồi quy cho số lớn hơn `2**53`, số lẻ và giá trị ngoài Int64. Dữ liệu nguồn không đổi.
- Thêm `scripts/run_analysis.py` để chạy tuần tự 00–04, dừng khi lỗi và kiểm tra ba JSON được tạo mới. Khai báo trực tiếp `nbclient`/`nbformat` trong requirements. Notebook có output của lần chạy được lưu dưới `outputs/tuan_01/notebooks/`; đã xóa output cũ khỏi năm notebook nguồn để tránh nhầm kết quả cũ với lần chạy mới.
- Đồng bộ README, từ điển dữ liệu và báo cáo với phạm vi thật của tuần 1. Backlog tuần 2 tiếp tục từ xác nhận ngữ nghĩa dữ liệu và đánh giá phát hiện lỗi, chưa triển khai Agent.
- Chạy lại đủ năm notebook trên CSV hiện có: 6/6 kiểm tra EDA, 11/11 đối chiếu tính tay và 13/13 ca biên đạt. Phê duyệt nghiệp vụ vẫn để mở.

## Chuẩn hóa nội dung notebook — 15/10/2026

- Chuyển nội dung phạm vi từ notebook 00 sang `docs/PHAM_VI.md`; quy trình chạy còn bốn notebook 01–04 với các bước xử lý dữ liệu, đánh giá điều kiện KPI, kiểm chứng tính toán và tổng hợp kết quả.
- Viết lại Markdown trong notebook theo cấu trúc đầu vào, phương pháp, đầu ra và giới hạn sử dụng. Bỏ bảng câu hỏi, checklist học tập và ô ghi nhận để trống khỏi notebook.
- Notebook 04 tính trạng thái từ JSON đã tạo; chỉ hiển thị KPI thật `READY` khi kiểm tra kỹ thuật đạt, nghiệp vụ được phê duyệt và mọi KPI trong hợp đồng đều `READY`.
- Cập nhật script chạy, README và báo cáo theo cấu trúc mới. Dữ liệu nguồn và công thức kiểm chứng giả lập không thay đổi.

## Chuẩn hóa tên file và thư mục — 15/10/2026

- Notebook dùng số thứ tự và tên chức năng: `01_data_profile`, `02_kpi_contract`, `03_kpi_validation`, `04_analysis_summary`.
- Tài liệu dự án nằm trong `docs/` với tên `analysis_scope.md`, `data_dictionary.md`, `analysis_report.md` và `changelog.md`.
- Kết quả sinh ra chuyển từ `outputs/tuan_01/` sang `outputs/analysis/`; JSON tương ứng là `data_profile.json`, `kpi_contract.json` và `kpi_validation.json`.
- Bộ dữ liệu Olist local chuyển từ `data/data_test/` sang `data/olist/`. File CSV Online Retail và tên các CSV Olist giữ nguyên để bảo toàn dấu vết nguồn. Notebook EDA chỉ chấp nhận đúng file CSV phát triển đã cấu hình.

## Chuẩn hóa trình bày notebook — 15/10/2026

- Thống nhất tiêu đề theo số thứ tự và chức năng, bảng đầu vào/đầu ra ở đầu mỗi notebook, các mục phương pháp, kết quả và giới hạn ngay cạnh phép tính.
- Rút gọn phần diễn giải lặp lại. Notebook 01 nêu phạm vi sử dụng của hồ sơ dữ liệu; notebook 02 nêu điều kiện KPI; notebook 03 nêu kết quả kiểm chứng; notebook 04 đọc trạng thái cuối từ dữ liệu của lần chạy.
- Chỉnh Markdown và rút gọn bảng hiển thị ở notebook 04; không thay đổi hàm tính hoặc quy tắc kiểm tra dữ liệu.

## QueryPlan, evaluator và độ tin cậy — 06/11/2026

- Workflow demo dùng QueryPlan có kiểu, kiểm căn cứ từ câu hỏi/context và biên dịch
  SQL bằng AST. Baseline SQL một lần giữ riêng; workflow không sửa/retry SQL compiler.
- Siết metric aggregate/grain/grouping; follow-up giữ projection/filter/operator/
  group/sort/limit và query lại dữ liệu mới. Context legacy thiếu plan cần hội thoại mới.
- Evidence dispatch chặt, context công bố nguyên tử, CSV/live cap 2 MiB và SQLite FK.
  Metadata bốn bảng gom còn ba query; schema revision vẫn được kiểm trước query.
- Run commit trạng thái/context/trace/message cùng transaction, deadline gồm MCP
  startup. History phân trang; giao diện chịu lỗi storage/GET/response đến muộn,
  chỉ mở evidence theo yêu cầu và không tự gửi lại POST.
- Demo init có UUID nguồn riêng, start đợi DB sẵn sàng. Không thay volume, dữ liệu,
  snapshots, artifacts cũ hoặc trạng thái phê duyệt KPI thật.
- Evaluator v2 giữ vai trò/kiểu/thứ tự, chấm mỗi lượt, xác minh fixture thực tế;
  thêm challenge riêng, freeze code/suite và quan sát runtime. Không tự khẳng định
  chất lượng đạt mục tiêu hoặc challenge là tập mù.
- Chi tiết kiểm thử, benchmark và giới hạn: báo cáo cải tiến (đã gỡ, xem lịch sử Git).
  Có kịch bản demo portfolio (đã gỡ, xem lịch sử Git); chưa chạy CI remote.


## Tổ chức backend theo module sản phẩm — 06/11/2026

- Chuyển runtime vào `backend/src/insightagent/`, tests vào `backend/tests/`; tách
  API, services, Agent, MCP, database, evidence, domain, core và analysis.
- Bootstrap chung quản lý dependency/lifecycle; constructor service thuần, catalog
  repositories giữ SQL/transaction, migrations là package resources.
- Giữ HTTP/MCP/evidence/SQL policy, CLI và launcher tương thích; không đổi schema,
  dữ liệu, volume hoặc artifact lịch sử. Docker, CI, scripts và notebook import
  đã đồng bộ. README gốc tiếp tục rỗng.
- Kiểm chứng: 130 unit, 13 contracts, 9 PostgreSQL integration, 20 frontend tests
  và build đạt; baseline CSV/MCP mỗi runner 18 đáp án; wheel ngoài checkout đạt.
- Không chạy lại model thật hoặc gán điểm frozen cho source sau refactor.
  Xem báo cáo tái cấu trúc (đã gỡ, xem lịch sử Git).

## Rà soát sau tái cấu trúc — 06/11/2026

- Sửa guard literal/logic/kỳ/sort của Agent; câu chưa chứng minh đầy đủ cần làm
  rõ, không âm thầm bỏ điều kiện. Giữ prompt v13, model và SQL policy.
- API/MCP dùng cùng storage/catalog đã resolve; kiểm envelope model/tool, xử lý
  dependency evidence và marker workspace sai hình dạng; evidence không ghi đè ID.
- Sửa polling recovery, cleanup demo init thất bại theo token sở hữu và validation
  benchmark limit. Dọn import, cấu hình và grammar không còn caller.
- Kiểm chứng: 161 unit, 16 contracts, 9 PostgreSQL integration, 21 frontend tests
  và build đạt; 18 CSV results và 5 plan/SQL trước–sau khớp, 4 HTTP request capture
  giữ prompt/schema/options; MCP baseline và wheel ngoài checkout đạt.
- Không chạy lại model thật; điểm frozen không áp cho implementation mới. Xem
  báo cáo rà soát chi tiết (đã gỡ, xem lịch sử Git).

## Tối ưu bố trí file toàn repository — 06/11/2026

- Chuyển bảy CLI chuyên backend vào `backend/scripts/`; root `scripts/` giữ
  `setup_env.py` và `check_backend_distribution.py`. Đồng bộ CI/tests/hướng dẫn;
  không tạo wrapper trùng ở vị trí cũ.
- `CellValue` frontend nằm ở `lib/types.ts`; hợp đồng evidence live dùng chung
  ở `features/live/types.ts`. Bật kiểm tra import/parameter không dùng.
- Các caller hash/JSON/clock/provider/prompt import module canonical, giữ facade
  tương thích và nguyên body thuật toán. Không thay SQL, prompt hay nghiệp vụ.
- Chuyển `fiixloi.md` về `docs/reports/han_che_2026-10-28.md`; giữ nội dung mốc
  0.2 và sửa bốn link theo vị trí. Sửa ba link mã nguồn và một anchor đã hỏng trong
  báo cáo cũ, có ghi rõ mapping mã sau tái cấu trúc.
- Kiểm chứng: 161 unit, 16 HTTP/MCP contracts, 21 frontend tests, build, wheel,
  18 đáp án baseline và bảy CLI help đạt. Không chạy lại PostgreSQL/model thật.

## Chạy lại và kiểm chứng runtime thật — 07/11/2026

- Chạy mới 161 unit, 16 HTTP/MCP contracts, 9 PostgreSQL integration, 21 frontend
  tests, build, hai baseline 18 đáp án và wheel ngoài checkout: đạt, không skip.
- Thử Vite proxy/API thật trên PostgreSQL demo tmpfs mới: CSV/version, query,
  policy/revision, kiểu dữ liệu, update và evidence. 35 assertion hạ tầng đạt.
- Sáu lượt `qwen3:4b` thật kiểm query/follow-up, thiếu thông tin, clarification
  sau restart và dữ liệu mới sau commit: đạt, khoảng 23–42 giây/lượt. Mỗi run
  thành công có một SQL, clarification không query; không replay run khi restart.
- Không sửa runtime/model/prompt/policy; chưa chạy lại full benchmark hoặc đổi
  mức nghiệm thu chất lượng. Kiểm độc lập dữ liệu demo sau probe và dọn đúng
  process/container của phiên thử. Không dùng hoặc thay dữ liệu thật.
- Xem báo cáo kiểm chứng (đã gỡ, xem lịch sử Git).


## Chuẩn hóa kiểm thử và báo cáo — 07/11/2026

Bổ sung runner toàn repository có quick/regression/model-smoke/browser/benchmark,
báo cáo JSON/log bền, CI upload artifact có whitelist và Playwright extra tùy chọn.
Thêm 10 test runner; regression cuối đạt 253 phép kiểm tra, browser sáu lượt đạt,
probe evaluator hai mode đạt và SIGTERM thật được ghi interrupted/dọn đúng demo.
Không đổi SQL policy/prompt/model hoặc tuyên bố đạt benchmark đầy đủ.
Xem [hướng dẫn](../engineering/testing.md) và báo cáo (đã gỡ, xem lịch sử Git).

## Sửa lỗi sau rà soát code — 25/11/2026

- **Bảo mật SQL policy:** policy DuckDB và PostgreSQL sinh lại SQL với `comments=False`.
  Trước đó sqlglot ghi lại comment mà không escape `*/`, nên `-- x */ UNION ...` sống lại
  thành SQL thật trong text worker thực thi (đọc được cấu hình DuckDB và `pg_catalog`).
- **Grounding:** "tối đa N" không còn bị hiểu thành `LIMIT N` (trước đó cắt kết quả mà
  không báo `truncated`); "số dòng"/"bao nhiêu dòng" không còn chốt bảng `order_lines`;
  chữ "bảng" không còn bị đọc thành mã tiền tệ; "tháng trước" dính chữ phía sau hỏi lại
  thay vì lỗi `AGENT_INTERNAL_ERROR`.
- **Hội thoại:** câu nêu metric khác hẳn yêu cầu đang chờ được coi là yêu cầu mới, không
  bị ghép; run thất bại (kể cả `CONTEXT_TOO_LARGE` trước Agent) xóa yêu cầu đang chờ, nên
  hội thoại không còn kẹt tới mức phải tạo hội thoại mới.
- Đọc/ghi file text dùng `encoding="utf-8"` tường minh trong runtime, scripts và evaluation.
- Tài liệu: bảng mã lỗi của tool MCP nguồn live; mục "Hạn chế đã biết" trong
  [hướng dẫn nguồn live](../engineering/live-database.md).
- Không đổi prompt (`PROMPT_VERSION` giữ nguyên), không nới SQL policy, không sửa test cũ.
  Grounding thay đổi nên điểm benchmark v13 không còn so trực tiếp được; chưa chạy lại
  benchmark model thật.
- Kiểm chứng: 195 unit (thêm 10 test tái hiện), 16 HTTP/MCP contracts, 21 frontend tests,
  typecheck, hai baseline 18 đáp án và wheel ngoài checkout đạt. Chưa chạy PostgreSQL
  integration và model thật.

## Viết lại workflow Agent theo cách dùng LangGraph chuẩn — 25/11/2026

- `agent/workflow.py`: graph dựng một lần trong `build_graph()` (`GRAPH`) thay vì dựng lại
  trong mỗi lượt; mỗi node là một hàm riêng có docstring; dependency và nhật ký của lượt
  chuyển từ biến `nonlocal` sang dataclass `RunScope` truyền qua `Runtime` context của
  LangGraph. Docstring đầu file có sơ đồ luồng.
- `agent/state.py`: bỏ ba trường không node nào dùng (`trace`, `llm_calls`, `error`);
  nhóm các trường theo bước.
- Hành vi giữ nguyên: không đổi prompt, policy, grounding, outcome hay mã lỗi; test cũ
  không sửa. Thêm test kiểm graph khớp sơ đồ và không có cạnh chạy lại `execute`.
- Kiểm chứng: 196 unit, 16 HTTP/MCP contracts, baseline MCP 18 đáp án và wheel ngoài
  checkout đạt. Chưa chạy PostgreSQL integration và model thật.

## Bộ câu hỏi độ phủ, chỉ số đánh giá và chuyển LLM sang Groq — 25/11/2026

- Thêm `--suite coverage` (52 case/57 lượt): hỏi tự nhiên, câu hỏi hệ thống, prompt injection;
  đáp án `no_query` cho hai nhóm sau. Evaluator v3 ghi `metrics.json` (độ phủ, độ chính xác khi trả
  lời, hỏi lại thừa, chạy truy vấn sai chỗ...) kèm khoảng tin cậy Wilson 95%.
- LLM chọn trong `.env` (`INSIGHTAGENT_LLM_PROVIDER`/`MODEL`): adapter `openai_compatible.py` cho Groq
  (structured output strict, thử lại theo `retry-after`, key trong `.secrets/`, runner che key khỏi
  log). Mặc định cấu hình local: Groq `openai/gpt-oss-20b`; Ollama vẫn chọn được. Gemini đã thử và loại.
  API chính, `run_live_api.py`, `smoke_local_agent.py`, profile `model-smoke`/`browser` và benchmark
  dùng chung cấu hình. AGENTS.md cập nhật quy tắc chọn provider.
- Xung đột schema (`LLM_SCHEMA_CONFLICT`) ở bước chọn bảng/lập kế hoạch dẫn tới hỏi lại thay vì lỗi;
  graph có thêm nhánh `select_tables → answer`.
- Kết quả: Groq độ chính xác khi trả lời 16/16 (qwen3:4b local 17/20), tổng lượt đúng 68% so với 72%.
  Xem [báo cáo](../reports/danh_gia_llm_api_2026-11-25.md). Phát hiện lỗi grammar khiến điều kiện lọc
  bị bỏ (Ollama) — chưa sửa gốc.
- Kiểm chứng: 218 unit, 16 HTTP/MCP contracts đạt. Benchmark Groq ghép 40 case trước và 12 case sau bản
  sửa xung đột schema (gần chạm hạn mức token/ngày); chưa chạy PostgreSQL integration.

## Gỡ Ollama, Groq là LLM duy nhất — 25/11/2026

- Xóa `agent/providers/ollama.py` và đổi adapter `openai_compatible.py` thành `agent/providers/groq.py`
  (`GroqModel`, endpoint cố định). Bỏ khái niệm chọn provider: `.env` chỉ còn `INSIGHTAGENT_LLM_MODEL`;
  đặt `INSIGHTAGENT_LLM_PROVIDER` khác `groq` bị từ chối để không âm thầm gửi câu hỏi lên cloud.
- Key Groq đọc ở lượt chat đầu tiên (`bootstrap.model_factory_from_settings`): API vẫn khởi động và
  phục vụ CSV/xem dữ liệu khi chưa có key; lượt chat báo `LLM_CONFIG`.
- Benchmark bỏ phần riêng Ollama (đo cold start, VRAM `/api/ps`, `latency_by_cache.json`, cờ
  `--cold-start`, `--provider`); runner, `live_smoke.py`, `run_live_api.py` bỏ cờ provider. Docker
  Compose mount key thành secret `groq_api_key`.
- Test: xóa `test_ollama.py`, chuyển các kiểm tra schema/an toàn sang `test_groq.py`; cập nhật test
  kiến trúc, cấu hình và benchmark theo Groq. Tài liệu hiện hành và AGENTS.md cập nhật theo Groq-only;
  báo cáo/lịch sử cũ giữ nguyên.
- Sửa follow-up với Groq: `gpt-oss-20b` trả `metric: inspect` cho "Còn tháng 2/2026?" khoảng 3/4
  lần nên grounding hỏi lại. Thêm helper `grammar.expected_metric` dùng chung cho grounding và
  structured output; schema ghim enum `metric` khi metric đã xác định (tường minh hoặc kế thừa),
  đúng quy tắc "schema không ép model sinh giá trị mà grounding chắc chắn từ chối". Sau sửa: 4/4 lần
  đúng; `model-smoke` 6/6 lượt đạt (2,4–6,5 giây/lượt). Chưa chạy lại bộ coverage sau bản sửa này.
- Kiểm chứng: `regression` (214→215 unit, 16 contracts, 21 frontend, typecheck, hai baseline 18 đáp án,
  pip check, wheel, build, 9 PostgreSQL integration) và `model-smoke` với Groq đạt; Compose config hợp lệ.

## Grammar hiểu cách nói tự nhiên và lưới an toàn chống trả số sai — 25/11/2026

- Từ đồng nghĩa: "ngành" (= category), "chưa có" (= thiếu/IS NULL), "đơn hợp lệ"/"eligible" trong câu KPI
  (trùng điều kiện compiler luôn thêm nên filter eligible=true của model được bỏ, kể cả khi gắn nhầm
  bảng), "số khách hàng"/"số sản phẩm" (= đếm dòng), "tổng số lượng … là bao nhiêu" (= SUM quantity,
  trước đây bị hiểu thành đếm dòng); "các"/"những" không còn bị coi là giá trị cần lọc.
- Ghim schema bằng helper dùng chung với grounding (`grammar.expected_base`, `requested_projection`):
  bảng gốc và cột cần trả trong câu liệt kê; bước chọn bảng luôn nạp bảng gốc grammar đã xác định.
- Lưới an toàn `grammar.unbound_literals`: giá trị riêng trong câu (vd. "Books", "P03") mà kế hoạch không
  dùng làm điều kiện thì hỏi lại thay vì chạy truy vấn rộng hơn yêu cầu.
- Kiểm chứng: 222 unit (thêm 7), `regression` đủ 14 bước đạt. Chạy lại offline trên kế hoạch đã lưu:
  63/63 kế hoạch từng đúng vẫn chạy; 2 câu từng trả số sai (qwen3:4b) nay hỏi lại. Groq thật: 8/8 câu
  từng bị hỏi lại thừa nay trả đúng đáp án chuẩn. Chưa chạy lại toàn bộ bộ coverage (hạn mức ngày).
- Bộ `coverage` được khai lại là đã dùng để phát triển (`development_use_allowed: true`): số đo trên
  bộ này từ nay là số trên tập phát triển; cần bộ câu hỏi mới viết độc lập để đo khách quan.

## Semantic layer: Agent đọc hợp đồng ngữ nghĩa thay vì gắn cứng schema demo — 25/11/2026

Giai đoạn P1 của [kế hoạch hợp nhất một luồng database](../product/ke_hoach_hop_nhat_database.md).

- Thêm `domain/semantics.py` (`SemanticContract`, dữ liệu thuần) và package `insightagent.semantic`
  đọc hợp đồng đóng gói `semantic/contracts/<version>.toml`. Hợp đồng `retail-demo-v1` chép nguyên văn
  từ vựng, metric KPI, điều kiện `eligible`, cột tiền tệ/thời gian, cụm nghiệp vụ cố định, khái niệm
  ngoài phạm vi và ghi chú prompt đang gắn cứng trước đây.
- Grammar, grounding, compiler, SQL policy PostgreSQL, prompt (thành hàm dựng từ hợp đồng), câu trả
  lời và enum metric của structured output đọc hợp đồng của nguồn. Agent nhận hợp đồng qua `semantics`
  của `list_source_tables` (trường mới) và `get_source_context`; không import loader (test kiến trúc).
- Registry lấy nội dung hợp đồng theo `semantic_version` (sources.json cũ vẫn chạy); có thể ghim
  `semantic_sha256`, lệch thì `SOURCE_CONFIG`. Đổi hợp đồng làm đổi `schema_revision` của nguồn.
- Policy chặt hơn với nguồn chưa bật KPI: mọi `SUM`/`AVG` bị chặn `METRIC_UNMAPPED`, kể cả gắn nhãn
  `inspect`; hợp đồng MAPPED chưa phê duyệt chỉ cho đọc/đếm. Ba thông báo lỗi `METRIC_POLICY` đổi câu
  chữ (vd. "Metric revenue phải SUM(order_lines.net_amount)"), mã lỗi giữ nguyên.
- Giữ nguyên hành vi trên nguồn demo: prompt trùng từng ký tự nên `PROMPT_VERSION` vẫn
  `postgres-plan-v13`; schema structured output giống hệt. Đối chiếu bản trước/sau trên 126 câu hỏi,
  1.850 kế hoạch (đã lưu từ 41 lần benchmark và biến thể), 1.128 cặp câu hội thoại, 860 SQL: kết quả
  grammar/schema, grounding + SQL biên dịch, nhận diện yêu cầu mới và câu trả lời trùng khớp; policy
  cùng mã lỗi ở mọi trường hợp, chỉ 181 trường hợp khác câu chữ thông báo nêu trên.
- Kiểm chứng: `regression` đủ 14 bước (311 case: 229 unit, 21 frontend, 16 contracts, hai baseline 18
  đáp án, wheel, 9 PostgreSQL integration) và `model-smoke` 6/6 với Groq đạt. Không chạy lại bộ
  coverage với Groq vì request gửi model không đổi (tiết kiệm hạn mức).

## Warehouse PostgreSQL và CLI nạp Olist — 25/11/2026

Giai đoạn P2 của [kế hoạch hợp nhất một luồng database](../product/ke_hoach_hop_nhat_database.md).
Chi tiết: [warehouse và nạp Olist](../engineering/warehouse.md).

- Thêm `database/warehouse/`: spec bộ dữ liệu (file nguồn ghim SHA-256, header, bảng có kiểu, PK/FK,
  luật chất lượng), spec Olist và loader ELT; CLI `insightagent-load` (entrypoint mới trong
  `pyproject.toml`). Loader COPY nguyên văn vào `raw_olist`, dựng `olist` có kiểu trong schema tạm, kiểm
  chất lượng rồi đổi tên schema trong cùng transaction; ghi lineage ở `meta` (`load_batches`,
  `load_files`, `dq_results`, view `current_loads`). Nạp lại cùng bộ file thì bỏ qua.
- Service `warehouse` trong Docker Compose (PostgreSQL 17, volume riêng, cổng 127.0.0.1:5434);
  `scripts/setup_env.py` tạo thêm mật khẩu warehouse. Role đọc `insight_reader` do CLI tạo (secret file
  của Compose giữ quyền 600 của host nên script init trong container không đọc được).
- Evidence nguồn live có thêm `lineage` (load_id, manifest SHA-256, thời điểm công bố) khi cấu hình nguồn
  bật `warehouse_lineage`; worker đọc trong cùng snapshot với truy vấn, thiếu thì `SOURCE_LINEAGE`.
- Nạp Olist thật vào PostgreSQL tạm: khoảng 7 giây, số dòng 8 bảng khớp file nguồn, 1 cảnh báo (13 sản
  phẩm thuộc 2 ngành chưa có bản dịch); nạp lại trả `skipped`; role đọc không đọc được raw/meta.
- Test: 6 unit (`test_warehouse_spec.py`), 2 integration (`test_warehouse.py`, database/role tạm trong
  container demo cô lập).

## Hợp đồng Olist và Agent trên dữ liệu thật — 25/11/2026

Giai đoạn P3 của [kế hoạch hợp nhất một luồng database](../product/ke_hoach_hop_nhat_database.md).

- Hợp đồng `olist-v1` (MAPPED, KPI chưa phê duyệt): nhãn tiếng Việt cho 8 bảng, nhãn cột theo bảng gốc
  (`column_labels`, vd. thành phố/tiểu bang của khách hoặc người bán), cụm trạng thái đơn/loại thanh
  toán thành điều kiện bắt buộc, khái niệm ngoài phạm vi. KPI đề xuất được nhận diện và hỏi lại kèm định
  nghĩa đề xuất ngay ở bước chọn bảng, không gọi model.
- Câu hỏi lại có ví dụ riêng của nguồn (`[clarifications]`); văn bản của nguồn demo giữ nguyên.
- Schema structured output ghim thêm chiều nhóm, cột lọc và `count_distinct` bằng helper dùng chung với
  grounding; lưới an toàn bắt thêm mã viết thường có gạch dưới (vd. `beleza_saude`).
- `backend/scripts/warehouse_source.py` tạo cấu hình nguồn Olist (ghim phiên bản/SHA hợp đồng, bật
  lineage); giới hạn bảng của một nguồn nâng lên 16 (mỗi truy vấn vẫn tối đa 4 bảng).
- Kiểm chứng: `regression` 328 case đạt; đối chiếu trước/sau trên 1.850 kế hoạch retail không đổi. Smoke
  Groq trên Olist: 20/25 đúng, 0 sai số liệu, 5 câu hỏi lại/lỗi (đã sửa 3 nguyên nhân); lượt chạy lại
  bị chặn vì hết hạn mức 200.000 token/ngày của Groq.
- Còn mở: 14 phát hiện của `/code-review` (vd. "đơn giao thất bại" bị hiểu là đã giao, "5 sao" không
  được nhận ra) sẽ được sửa ở bước sau.

## Gỡ luồng CSV và module EDA: chỉ còn một luồng database — 25/11/2026

Giai đoạn P4 của [kế hoạch hợp nhất một luồng database](../product/ke_hoach_hop_nhat_database.md).

- Xóa luồng CSV: `services/datasets.py`, `file_queries.py`, `dataset_context.py`, `database/duckdb/`,
  launcher `sql_worker.py`, repository dataset, tool MCP `get_dataset_context`/`execute_sql`, route
  `/datasets`, `evaluation/run_baseline.py`, `run_mcp_baseline.py`, `questions.json`,
  `fixtures/kpi_reference.csv`, `backend/scripts/benchmark_ingestion.py`; frontend bỏ chế độ CSV
  (`pages/WorkspacePage.tsx`, `features/datasets`, `features/queries`, `LoadingState`, CSS không còn dùng).
- Xóa module EDA Online Retail II theo quyết định của người dùng: `analysis/`, notebook
  `01_data_profile.ipynb`, CLI `insightagent-analyze`, `backend/scripts/run_analysis.py`; `core/hashing.py`
  không còn nơi dùng. Bỏ dependency `duckdb`, `pandas`, `python-multipart`, `jupyterlab`, `ipykernel`.
- MCP chỉ công bố ba tool nguồn database; client yêu cầu đúng bộ đó; bỏ flag `--query-timeout`.
- Catalog: migration `0004` đổi tên `datasets`/`dataset_versions` thành `legacy_csv_*` (giữ nguyên dòng).
  Evidence CSV lịch sử vẫn đọc/kiểm được qua `GET /results/{id}`; bỏ `write_csv`, `DatasetNotFound`,
  `QueryRejected`, `DatasetError`.
- Test: bỏ test của phần đã xóa; viết lại test MCP (discovery đúng ba tool, kiểm tham số, vòng đời
  process), binding catalog, API (route CSV không còn, evidence lịch sử đọc được), migration (lưu trữ bảng
  CSV), xuất bản evidence (dùng evidence live). Runner bỏ hai bước `csv-baseline`, `mcp-baseline`; kiểm
  wheel chuyển sang API/MCP/hợp đồng đóng gói và `insightagent-load`.
- Tài liệu hiện hành (AGENTS.md, phát triển, cấu trúc, MCP, nguồn live, hợp đồng V1, frontend) cập nhật
  theo kiến trúc một luồng; báo cáo và lịch sử cũ giữ nguyên.

## LLM local Qwen3 4B Instruct thay Groq; dọn dự án — 25–26/11/2026

- Gỡ Groq/API cloud: xóa `agent/providers/groq.py` và test, cấu hình API key (`LLMSettings.api_key_file`,
  `read_secret_file`), secret `groq_api_key` trong Compose, bước che key trong runner. Thêm
  `agent/providers/ollama.py`: chỉ địa chỉ local (loopback, `host.docker.internal`), `format` = JSON schema,
  temperature 0, `num_ctx` 8192, ngân sách 7.000 byte kiểm trước khi gửi, không retry, kiểm lại output bằng
  schema và Pydantic. `enum` cạnh `anyOf` được chuẩn hóa vì Ollama bỏ qua dạng đó (làm follow-up trả
  `metric: null`). Model mặc định `qwen3:4b-instruct`; cấu hình `INSIGHTAGENT_LLM_MODEL`,
  `INSIGHTAGENT_OLLAMA_URL`; provider khác `ollama` bị từ chối.
- Thử nới biên cấm lúc giải mã để model báo xung đột thay vì bỏ điều kiện: model 4B tự thêm trường thừa
  (filter `eligible is_null`, cột `net_amount`) nên câu cơ bản cũng bị hỏi lại; quay về ràng buộc cứng, điều
  kiện chưa nhận ra phải được chặn ở grammar/hợp đồng (ghi trong ADR).
- Kiểm chứng: `model-smoke` 6/6 lượt đạt với model local (7–13 giây/lượt, RTX 3050 4 GB).
- Gỡ phần còn sót của Groq (26/11): hai nhánh workflow đổi `LLM_SCHEMA_CONFLICT` thành câu hỏi lại (Ollama
  không sinh mã này) cùng hai test của chúng. Câu hỏi lại `no_table`/`schema_conflict` trong hợp đồng chưa
  xóa vì đổi TOML làm lệch SHA đã ghim; bỏ ở phiên bản hợp đồng kế tiếp.
- Dọn dự án: viết `README.md`; gỡ tài liệu của luồng CSV/EDA và kế hoạch cũ (roadmap, `plan.md`,
  `technical.md`, audit, báo cáo thời CSV; còn trong lịch sử Git); viết lại `docs/index.md` và hợp đồng V1;
  bỏ `file_for` không dùng, chuyển `SOURCE_ID` cố định của demo sang helper test; gỡ khỏi `.venv` các gói
  không còn thuộc dependency (Jupyter, duckdb, pandas, numpy..., 735 MB → 328 MB); xóa cache, `frontend/dist`
  và file key Groq không còn dùng.
- Dọn tiếp (27/11): rà code chết bằng phân tích AST (định nghĩa không ai gọi, import thừa, re-export chỉ test
  dùng, hàm trùng thân), không còn code runtime thừa. Bỏ CSS của giao diện EDA cũ (`.metric`, `.loading`,
  `@keyframes spin`), import thừa trong `test_local_agent.py`, mẫu ignore `*.duckdb`/`.ipynb_checkpoints/`;
  sửa comment/mô tả còn nhắc DuckDB, upload CSV, Online Retail II.

