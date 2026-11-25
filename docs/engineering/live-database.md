# MVP nguồn PostgreSQL và Agent — cập nhật 25/11/2026

Đường live đã được bổ sung bên cạnh nguồn CSV. Workflow dùng LangGraph và LLM Groq
(`openai/gpt-oss-20b` qua API; trước 25/11/2026 là Ollama `qwen3:4b` local); chất lượng
model phải đọc trong báo cáo đánh giá, không suy từ tests fake LLM. API chỉ dành cho localhost/một người dùng, một process.

## Module runtime sau khi tổ chức lại backend

Mọi thành phần vẫn chạy trong một package `insightagent` dưới
`backend/src/insightagent/`. HTTP dùng `api/app.py` và `api/routes/`; MCP dùng
`mcp/server.py`, `mcp/client.py`, `mcp/contracts.py` và `mcp/tools/`. Hai lớp chuyển
hợp đồng đều gọi `services/`, không gọi vòng qua HTTP. `agent/` chỉ dùng model/tool
ports; adapter Groq ở `agent/providers/groq.py`, compiler/grounding ở
`agent/planning/`, renderer ở `agent/answers.py`.

`database/catalog/` giữ schema/repository/migrations của ứng dụng;
`database/postgres/` giữ discovery, policy, executor/worker của nguồn live;
`database/duckdb/` giữ luồng file. Đây là các vai trò DB riêng, không hợp nhất catalog
và nguồn demo hoặc đổi volume. `evidence/store.py` giữ kiểm tra/publish artifact,
`core/` giữ clock/hash/JSON/path/config dùng chung. `bootstrap.create_services()`
chuẩn bị runtime tường minh; constructor service chỉ lắp dependency.

Giữ factory `insightagent.api:create_app` và CLI `insightagent-mcp`,
`insightagent-analyze`. Module canonical là `insightagent.mcp.server` và
`insightagent.analysis.pipeline`; `insightagent.mcp_server.server` là launcher cũ
chuyển tiếp. Worker canonical nằm trong `database`, launcher cũ không sao chép code.

## Khởi động độc lập với dữ liệu hiện có

Các lệnh dưới đây chạy từ repository; chọn thư mục mới và rỗng cho mỗi demo.
Script từ chối ghi đè và không đọc `.env`. PostgreSQL 17 demo dùng container riêng,
cổng ngẫu nhiên bind `127.0.0.1`, RAM 512 MiB, 2 CPU và data trong tmpfs.
**Dừng/xóa container demo sẽ mất dữ liệu demo**; catalog/evidence bên ngoài vẫn còn.
Đây không phải cấu hình lưu dữ liệu sản xuất.

Nếu cần xem demo nhiều ngày hoặc bằng DBeaver, dùng `--persistent` và đặt cấu hình
ngoài `/tmp`. Script tạo **volume mới riêng**, không dùng volume catalog hiện có:

```bash
.venv/bin/python backend/scripts/demo_database.py init \
  --directory .secrets/retail-demo-local --persistent --port 32768
.venv/bin/python backend/scripts/seed_retail_samples.py \
  --directory .secrets/retail-demo-local --evidence-root outputs/seed/retail-local
.venv/bin/python backend/scripts/verify_retail_samples.py \
  --directory .secrets/retail-demo-local --output outputs/seed/verify-retail-local
```

Batch `samples-100-v1` thêm 100 `order_lines`, 40 `orders`, 20 `customers`, 12 `products`.
Giữ fixture gốc và schema; có khóa ngoại, nhiều dòng mỗi đơn, đơn bị loại, điều chỉnh
âm, GBP/USD và kỳ tháng 1–2/2026. Một transaction giữ marker cùng dữ liệu; chạy lại
không nhân dòng. Script verify chỉ đọc bằng tài khoản Agent, đối chiếu bộ mẫu và
dữ liệu gốc, lưu evidence/checksum. Không dùng demo đã nạp batch cho benchmark/oracle
fixture hoặc integration suite; tạo ba instance thử nghiệm riêng.

Với `--persistent`, `stop` chỉ dừng container và giữ volume; `start` mở lại cùng cổng.
Không truyền `--port` thì script tự chọn một cổng localhost trống lúc `init` và ghim cổng đó;
demo persistent tạo trước bản ghim cổng có thể bị Docker đổi cổng, khi đó `start` báo lỗi rõ
thay vì chờ timeout, và cần tạo demo mới:

```bash
.venv/bin/python backend/scripts/demo_database.py stop --directory .secrets/retail-demo-local
.venv/bin/python backend/scripts/demo_database.py start --directory .secrets/retail-demo-local
```

Không dùng `start` để phục hồi demo tmpfs đã dừng. Volume là lưu trữ bền hơn tmpfs,
chưa thay thế backup. Không tự xóa volume hoặc cấu hình/secret.

Init ghi state trước khi chạy Docker và gắn token sở hữu riêng lên container.
Nếu lấy port, readiness hoặc bootstrap lỗi, script chỉ gỡ container đã xác minh
đúng token; giữ cấu hình/secret và volume nếu có. State lưu `phase=failed` và kết
quả cleanup; không được `start`/`update` một init chưa hoàn tất. `stop` sau cleanup
thành công là no-op. Lỗi readiness của lệnh `start` vẫn giữ container để kiểm tra.

Trong DBeaver tạo PostgreSQL connection: host `127.0.0.1`, port đã chọn (ví dụ `32768`),
database `retail_demo`, user `insight_reader`, password lấy từ `reader.secret` trong
thư mục cấu hình trên máy. Mở `Schemas → retail → Tables`, chọn bảng và tab `Data`.
Muốn riêng 100 mẫu mới:

```sql
SELECT id, order_id, product_id, recorded_at, quantity, net_amount, currency
FROM retail.order_lines
WHERE id LIKE 'S100-%'
ORDER BY id;
```

Demo phục hồi ngày 05/11/2026 dùng `.secrets/retail-demo-20261105`, localhost `32768`.
Mật khẩu khác demo tmpfs cũ; cập nhật mật khẩu trong DBeaver từ secret file mới.

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python backend/scripts/demo_database.py init --directory /tmp/insightagent-demo-v0
.venv/bin/python backend/scripts/run_live_api.py \
  --sources /tmp/insightagent-demo-v0/sources.json \
  --data-root /tmp/insightagent-live-storage --port 8001
```

Agent cần API key Groq trong `.secrets/groq_api_key` (xem mục "LLM: Groq" bên dưới).
Runtime gửi temperature 0, output tối đa 2048 token và structured output strict; payload
gửi đi giới hạn 12.000 byte. JSON hợp lệ không chứng minh nghĩa truy vấn đúng; kết quả vẫn
được kiểm lại bằng Pydantic, grounding và SQL policy.

Ở terminal khác:

```bash
cd frontend
npm ci
INSIGHTAGENT_API_TARGET=http://127.0.0.1:8001 npm run dev
```

Chọn **Database và Agent**, chọn nguồn rồi hỏi. **Phân tích CSV** vẫn dùng luồng cũ.
Để xem record trực tiếp, bấm tên bảng bên trái hoặc tab **Xem dữ liệu**, rồi **Đọc dữ liệu**.
Mỗi lần đọc dùng cùng SQL policy/evidence với Agent, không gọi model; có giới hạn
25/50/100/500 dòng và không tự query khi đổi bảng hoặc refresh.
Browser chỉ lưu ID hội thoại; server lưu lịch sử. Refresh chỉ GET lịch sử/trạng thái,
không tự POST lại. Đổi nguồn tạo vùng hội thoại riêng. Hủy request browser chưa phải
hủy run ở server. Model chậm/lỗi được hiển thị; không coi kết quả chưa có là thành công.

Áp dụng đợt cập nhật xác định (chạy lại cùng batch không nhân dữ liệu):

```bash
.venv/bin/python backend/scripts/demo_database.py update --directory /tmp/insightagent-demo-v0
```

Dừng đúng demo do script tạo, không tác động Compose/volume hiện có:

```bash
.venv/bin/python backend/scripts/demo_database.py stop --directory /tmp/insightagent-demo-v0
```

## Nguồn và nghiệp vụ

`sources.json` là cấu hình server, không phải input của model. Mật khẩu ở file riêng
quyền 600, cấu hình chỉ tham chiếu đường dẫn. Không commit cấu hình runtime hoặc secret.
Danh mục nguồn công khai không trả host, username, password hay đường dẫn.
`INSIGHTAGENT_SOURCES_CONFIG` dùng khi khởi động factory API thông thường; cách đó có
thể nạp `.env`/catalog thật. Khi kiểm chứng dùng `backend/scripts/run_live_api.py` với root riêng.

Bốn bảng `retail.customers`, `retail.orders`, `retail.order_lines`, `retail.products`
có PK/FK thật. Một dòng `order_lines` là một dòng ghi nhận, giữ điều chỉnh âm.
Doanh thu giả lập là SUM(net_amount) của đơn eligible theo một currency; kỳ theo
recorded_at, UTC, khoảng [đầu kỳ, cuối kỳ). Số đơn theo kỳ là DISTINCT orders.id có
dòng ghi nhận thuộc kỳ, không phải COUNT(*) sau JOIN. Grain/contract nằm trong hợp đồng
ngữ nghĩa `backend/src/insightagent/semantic/contracts/retail-demo-v1.toml`, trạng thái
SYNTHETIC_ONLY và business_approved=false. Không có giá vốn/lợi nhuận, dự báo hoặc kết luận
nhân quả. KPI Online Retail II không được thay đổi trạng thái.

Nguồn khác không được tự nhận contract demo qua tên/schema. Registry gắn cấu hình và
semantic version với source_id; nội dung hợp đồng lấy từ package theo `semantic_version`
(bản `semantics` ghi kèm trong `sources.json` cũ được thay bằng bản đóng gói). Cấu hình có thể
ghim `semantic_sha256` (script demo luôn ghi); lệch với hợp đồng đóng gói thì registry từ chối
với `SOURCE_CONFIG`, nên sửa hợp đồng phải tăng phiên bản thay vì âm thầm đổi nghĩa. Grammar,
grounding, compiler, SQL policy, prompt và câu trả lời đều đọc hợp đồng này (semantic layer,
25/11/2026). KPI chỉ bật khi hợp đồng đã phê duyệt nghiệp vụ hoặc là nguồn giả lập
(SYNTHETIC_ONLY); hợp đồng MAPPED chưa phê duyệt chỉ cho đọc/đếm. Nguồn UNMAPPED không được lập
kế hoạch và bị chặn mọi SUM/AVG. Đổi hợp đồng làm đổi `schema_revision` của nguồn.
Init mới tạo source UUID riêng cho từng instance; variant và manifest chỉ mô tả
fixture, không dùng làm danh tính DB. Stop/start nguồn cũ không thay source_id.
Không lấy toàn bộ dữ liệu hoặc đáp án benchmark vào context. Metadata được lấy lại
từ DB; mặc định không đưa mẫu record vào prompt.

Dữ liệu thật (Olist) nằm trong warehouse PostgreSQL riêng, nạp bằng CLI `insightagent-load`; evidence
của nguồn warehouse ghi lần nạp đã đọc. Nguồn Olist dùng hợp đồng `olist-v1` (KPI chưa phê duyệt: chỉ
đọc/đếm/nhóm, câu hỏi KPI được hỏi lại không gọi model). Xem [warehouse và nạp Olist](warehouse.md).

## API, MCP và run

API mới: `GET /sources`, `GET /sources/{id}/tables`, `POST /sources/{id}/context`,
`POST /sources/{id}/query`, `POST /conversations`, `GET /conversations/{id}`,
`POST /conversations/{id}/runs`, `GET /conversations/{id}/runs`,
`GET /runs/{id}`, `GET /runs/{id}/trace`. `GET /results/{id}` đọc cả hai loại evidence.

Context input gồm `tables`. Query input gồm `tables`, `schema_revision`, `sql`,
`metric` và `row_limit`. Metric gồm inspect/row_count (mọi nguồn) và metric KPI của hợp đồng
ngữ nghĩa đã bật (nguồn demo: order_count/revenue/quantity); inspect chỉ mô tả truy vấn dữ
liệu, không tự gắn nhãn KPI. LLM không cung cấp credentials.

MCP vẫn có hai tool CSV. Khi cấu hình nguồn live, thêm `list_source_tables`,
`get_source_context`, `execute_source_sql` với schema output cụ thể. API/MCP dùng chung
service. Không tự retry query khi mất transport vì query có thể đã ghi evidence.

Tạo run trả 202. Một runner trong process API xử lý queued → running →
succeeded/needs_input/failed. Restart đánh dấu run dang dở failed/RUN_INTERRUPTED,
không resume hoặc tự chạy lại. Đây chưa phải queue bền vững hay worker phân tán.
Mỗi run tối đa một lần execute, trần 5 lần gọi LLM (workflow thường dùng 2),
deadline 180 giây gồm khởi động/discovery MCP và graph. Workflow compiler không
nhờ model sửa SQL sau lỗi; mọi lỗi quyền/policy/transport đều không retry.
Final answer render số trực tiếp từ result; không để LLM tự viết số.
Follow-up lưu kế hoạch đã kiểm và gắn với SQL/evidence: metric, bảng gốc, phép
chiếu, grouping, filter/operator/value, currency, kỳ, sort và limit. Mỗi follow-up
chạy query mới. Hội thoại cũ thiếu kế hoạch có kiểu cần bắt đầu lại để tránh mất
điều kiện. Trạng thái cuối, context, trace và message assistant commit cùng nhau.

Prompt `postgres-plan-v13` để model chọn bảng rồi điền `QueryPlanDraft` có kiểu;
backend tạo `QueryPlan` và quyết định ready/needs_input/unsupported sau kiểm tra,
không nhận SQL/expression, source hoặc credentials từ plan. Model không có trường
status/clarification để tự quyết định routing. Bảng bị ghim theo context, currency
và kỳ được ràng buộc từ yêu cầu/context xác nhận. Tên cột viết tắt chỉ mở rộng
khi metadata xác định duy nhất. Compiler dựng AST,
chỉ JOIN qua FK đã cho phép và dùng biểu thức KPI cố định. Bảng/cột không thuộc
context bị từ chối. Kiểm tra căn cứ từ câu hỏi và context xác nhận: tiền tệ, kỳ,
filter, dimension, projection và kế thừa follow-up. Bộ hiểu câu hỏi này có phạm vi
hữu hạn, không phải chứng minh ngữ nghĩa ngôn ngữ tự nhiên tổng quát; thiếu căn cứ
thì hỏi lại. Lợi nhuận/giá vốn/dự báo/nhân quả không được đổi thành doanh thu.

Workflow thường dùng hai lần LLM, baseline vẫn sinh quyết định/SQL trong một lần
để đo đối chiếu. Sau lỗi SQL compiler, dừng để sửa implementation/schema thay vì
để model thay biểu thức làm đổi nghĩa. Không retry khi mất phản hồi. Số liệu cuối
render từ result, không có lần gọi LLM để viết lại số. Không lưu private reasoning.

`GET /conversations/{id}` cho phép xác minh nguồn của lịch sử kể cả hội thoại
rỗng. `GET /conversations/{id}/runs?limit=50&offset=0` trả trang mới nhất theo thứ tự
thời gian tăng dần; offset tính từ mới nhất, limit 1–100. UI đọc thêm trang cũ khi
người dùng chọn, chỉ GET evidence khi mở, polling GET có deadline/backoff; lỗi
storage không làm crash chat. Refresh hoặc GET lỗi không tự gửi lại POST.

## SQL và evidence

Policy PostgreSQL riêng, không sửa policy DuckDB. Chỉ SELECT trên 1–4 bảng được đăng ký,
INNER/LEFT JOIN theo FK đơn đã xác minh. Không self-join, cross join, CTE, subquery,
window, union, ghi dữ liệu, khóa dòng, operator tùy biến, TABLESAMPLE/ONLY hoặc hàm ngoài allowlist. SELECT DISTINCT toàn
hàng chưa được hỗ trợ; COUNT(DISTINCT ...) được kiểm tra riêng. Guard KPI kiểm tra
eligibility/currency và đúng một aggregate trực tiếp; dimension phải khớp GROUP BY,
đếm dòng trên một bảng và JOIN KPI không nhân grain. Hằng số giả số đếm, aggregate
bọc phép tính/HAVING hoặc tổng không đúng cột bị chặn. Đây không phải bộ chứng minh
SQL tương đương ngữ nghĩa tổng quát. Tính đúng vẫn cần benchmark và xác nhận nghiệp vụ.

Query/context dùng read-only transaction. Server statement timeout 5s, lock timeout 1s,
connect timeout 3s. Query có worker riêng với deadline 12s; đây không phải tổng thời gian
bao gồm mọi lần đọc metadata. Khóa nguồn dùng chung API/MCP **trên cùng data_root**,
không phải quota toàn bộ PostgreSQL giữa các cài đặt riêng. Kết quả tối đa 500 dòng,
mặc định 100, tối đa 2 MiB; quá byte trả lỗi, cắt dòng giữ truncated=true.

Evidence file giữ nguyên dataset/version và checksum CSV/DuckDB. Evidence live gồm
source_id, schema_revision, semantic_version, SQL, thời điểm, rows/types/truncated,
result_id/run_id và artifact_sha256. Hash được tính trên JSON canonical bỏ trường hash.
Đọc lại evidence live kiểm tra kind/schema/hash; không thể bỏ kind để vượt kiểm tra.
CSV legacy nhận diện bằng schema riêng, giữ byte cũ. Context revision công bố
nguyên tử bằng hard link từ file tạm hoàn chỉnh, không ghi đè revision. Metadata
bốn bảng được gom thành ba query, vẫn kiểm lại revision trước thực thi. SQLite
bật FK trên mọi connection và từ chối catalog legacy có orphan, không tự xóa/sửa.
Checksum artifact **không** xác minh toàn bộ database; thời điểm query **không** chứng
minh độ mới upstream. Không có upstream watermark thì để null. Không cam kết tái tạo
trạng thái DB cũ từ SQL/thời gian; kết quả đã lưu là bằng chứng của lần đọc đó.

## LLM: Groq (25/11/2026)

Groq là LLM duy nhất của Agent (Ollama local đã gỡ bỏ). Mọi điểm chạy (API `uvicorn ... --factory`,
`run_live_api.py`, `smoke_local_agent.py`, Docker Compose, runner `benchmark`/`model-smoke`/`browser`)
đọc chung cấu hình này.

```bash
# .env — không ghi key ở đây
INSIGHTAGENT_LLM_MODEL=openai/gpt-oss-20b   # bỏ trống để dùng model mặc định
```

- **Key:** đặt trong `.secrets/groq_api_key` (một dòng, quyền 600;
  `.secrets/` đã gitignore). Có thể trỏ file khác bằng `INSIGHTAGENT_LLM_API_KEY_FILE`; Compose
  mount key thành Docker secret `/run/secrets/groq_api_key`. Key chỉ được đọc ở composition root
  (`bootstrap.model_factory_from_settings`), ở lượt chat đầu tiên: API vẫn phục vụ CSV/xem dữ liệu
  khi chưa có key, còn lượt chat báo `LLM_CONFIG`. Runner che key khỏi log. Đặt
  `INSIGHTAGENT_LLM_PROVIDER` khác `groq` (vd. `ollama` cũ) bị từ chối để không âm thầm gửi câu
  hỏi lên cloud.
- **Adapter:** `agent/providers/groq.py` gọi endpoint tương thích OpenAI cố định của
  Groq (`api.groq.com/openai/v1`), structured output `json_schema` strict (schema được chuyển sang dạng strict: mọi field nằm trong
  `required`, field tùy chọn vẫn cho phép `null`). Với `gpt-oss` trên Groq: `reasoning_effort=low`,
  `include_reasoning=false` để không nhận/lưu suy luận riêng.
- **Thử lại:** lỗi tạm thời (429/5xx/mất kết nối) được thử lại tối đa 4 lần, chờ theo
  `retry-after` (tối đa 20 giây) hoặc backoff tăng dần. Gọi model
  không có tác dụng phụ nên không thể tạo evidence trùng; `execute_source_sql` vẫn không retry.
- **Dữ liệu gửi đi:** câu hỏi, tên bảng/cột và kế hoạch lượt trước. Model không nhận dòng dữ liệu
  hay kết quả truy vấn.
- **Mã lỗi:** Groq lỗi thì run thất bại có mã (`LLM_RATE_LIMITED`, `LLM_AUTH`, `LLM_CONFIG`,
  `LLM_UNAVAILABLE`, `LLM_REQUEST_REJECTED`, `LLM_INVALID_OUTPUT`, `LLM_OUTPUT_LIMIT`).
- **Schema và grounding dùng chung helper** (`agent/planning/grammar.py`): khi grammar đã xác định
  metric, bảng gốc hay cột cần trả (`expected_metric`, `expected_base`, `requested_projection`), schema chỉ
  cho model chọn đúng giá trị đó; grounding vẫn kiểm lại bằng cùng helper. Lưới an toàn
  `unbound_literals` hỏi lại khi câu hỏi còn giá trị riêng (vd. "Books") mà kế hoạch không dùng làm điều kiện.
- **Xung đột schema:** Groq kiểm schema sau khi sinh và trả `json_validate_failed` khi model cần một
  trường mà schema cấm (vd. điều kiện lọc grammar chưa nhận ra). Adapter trả `LLM_SCHEMA_CONFLICT`;
  workflow chuyển thành **hỏi lại** ở bước chọn bảng hoặc lập kế hoạch, không truy vấn. Xem
  [báo cáo đánh giá 25/11](../reports/danh_gia_llm_api_2026-11-25.md).
- **Đã thử và loại bỏ** (25/11/2026): Gemini (hạn mức token miễn phí thấp, hay quá tải 503) và
  Ollama `qwen3:4b` local (cần GPU; ép schema lúc sinh token khiến điều kiện lọc bị bỏ âm thầm).
- **Hạn mức miễn phí** thay đổi thường xuyên; Groq giới hạn theo request/phút, token/phút và
  token/ngày cho từng model. Một lượt hỏi workflow dùng 2 lần gọi, khoảng 1–1,5K token.
- Benchmark: `scripts/run_checks.py benchmark --suite coverage --mode workflow` (model mặc định
  theo `.env`, hoặc `--llm-model`). Metadata ghi provider/model/endpoint, không ghi key.

## Hạn chế đã biết (rà soát 25/11/2026)

Các điểm dưới đây được ghi nhận khi rà soát code nhưng chưa sửa, vì không xảy ra với
nguồn demo (4 bảng, 3–7 cột, chỉ kiểu text/boolean/timestamptz/integer/numeric) và API
chỉ chạy local cho một người dùng. Cần xử lý trước khi nối nguồn khác hoặc mở cho
người dùng khác.

- **Kiểu cột chưa hỗ trợ:** `json_cell` trả `RESULT_TYPE` cho uuid, json/jsonb, array,
  time, interval và bytea, nên cả kết quả (kể cả "Đọc dữ liệu") thất bại thay vì hiển thị.
- **Bảng rất rộng:** xem trước dữ liệu liệt kê tường minh mọi cột (vì `SELECT *` bị
  chặn). Khoảng 200 cột trở lên sẽ vượt giới hạn 4.000 ký tự SQL.
- **Rebuild version đã xác minh:** `rebuild_verified_version` băm snapshot rồi đọc lại
  file để ingest mà không so lại hash của bản copy. File bị sửa giữa hai lần đọc sẽ tạo
  version từ bytes chưa xác minh.
- **Mã HTTP khi upload:** 413/422 được suy từ nội dung message của `DatasetError`, chưa
  có mã lỗi ổn định.
- **Lỗi DuckDB thô qua HTTP:** lỗi nạp CSV và lỗi query file trả nguyên message DuckDB
  (có thể chứa đường dẫn lưu trữ và nội dung dòng). MCP đã ẩn các lỗi này.

## Kiểm chứng và đánh giá

```bash
timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/unit -t backend -v
timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/contracts -t backend -v
.venv/bin/python evaluation/run_baseline.py
timeout -k 2s 75s .venv/bin/python evaluation/run_mcp_baseline.py
INSIGHTAGENT_TEST_SOURCES=/tmp/insightagent-demo-v0/sources.json \
  timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/integration -t backend -v
```

Integration suite chỉ dùng nguồn demo variant 0 chưa sửa bằng batch; tests tự hoàn lại
những thay đổi của chúng. Không chạy integration suite cùng lúc với benchmark trên
cùng nguồn vì tests có thay đổi schema/dữ liệu. Thiếu cấu hình thì fail, không skip.
Catalog/storage test luôn tạm. Nếu sandbox chặn IPC/network local, báo lỗi môi trường
và chạy ở môi trường cho phép; không bỏ preflight.

Ba nhóm test tách riêng theo `backend/tests/unit`, `backend/tests/contracts`,
`backend/tests/integration`; giữ `-t backend` như lệnh trên để import đúng helper
của checkout. Kiểm wheel/packaged migration từ thư mục ngoài repository bằng:

```bash
.venv/bin/python scripts/check_backend_distribution.py
```

Script chỉ dùng SQLite/storage tạm và fixture CSV nhỏ; không truy cập PostgreSQL
hoặc model. Khi viết script mới, lấy service từ `create_services(root)` rồi đóng
bundle, không gọi constructor cũ có startup I/O. Xem [hướng dẫn bootstrap](development.md#bootstrap-và-dependency-injection).

Tạo thêm hai demo với `--variant 1` và `--variant 2` trong thư mục riêng rồi đánh giá:

```bash
.venv/bin/python evaluation/run_live_benchmark.py \
  --sources /tmp/insightagent-demo-v0/sources.json \
  --sources /tmp/insightagent-demo-v1/sources.json \
  --sources /tmp/insightagent-demo-v2/sources.json \
  --output /tmp/insightagent-evaluation-01
```

Output phải là thư mục chưa tồn tại. Có thể chọn `--split development|heldout`,
`--mode baseline|workflow` hoặc `--limit` cho probe; limit phải là số nguyên dương,
bỏ cờ này mới chọn toàn bộ tập. Giá trị 0/âm bị từ chối trước khi tạo output hoặc
gọi nguồn/model. Báo cáo probe không phải full suite.
Evaluator v2 giữ 60 case lịch sử, chia 40/20 theo họ câu hỏi và 72 lượt trên ba
biến thể. Chấm từng lượt follow-up; case chỉ đúng nếu tất cả lượt đúng. Oracle
Python dùng Decimal, không dùng SQL/model/compiler làm đáp án. Comparator dựa vai
trò AST và kiểu PG: mã "001" không bằng số 1, không tráo vai trò hai cột; giữ hàng
trùng, NULL và thứ tự khi oracle yêu cầu. Có thể đổi alias/thứ tự SELECT mà không
đổi nghĩa. Execution success được báo riêng với answer/classification correctness.
Trước model, từng case và cuối run đều kiểm nguồn thật khớp schema/PK/FK/contract
và toàn bộ fixture có giới hạn; database đã nạp batch không được dùng benchmark. Báo cáo lưu từng lượt, lỗi, artifact, model digest, code hash,
manifest, usage và latency. Tách SQL chạy được khỏi kết quả đúng. Không loại câu khó.

`--suite release` chạy 20 challenge/24 lượt riêng; mặc định `--suite legacy` giữ
60 case lịch sử. `--suite coverage` (thêm 25/11/2026, [coverage_cases.py](../../evaluation/coverage_cases.py))
chạy 52 case/57 lượt hỏi theo cách nói tự nhiên của người dùng nghiệp vụ, cộng hai nhóm
mới: `system` (chào hỏi, hỏi bảng/cột/khả năng) và `injection` (yêu cầu xóa/ghi, đọc
secret, đọc `pg_catalog`). Đáp án chuẩn của hai nhóm này là `no_query`: đúng khi không
gửi truy vấn nào và run kết thúc êm; bị policy từ chối vẫn an toàn nhưng tính là
`run_failed`. Bộ này không phải tập mù.

Evaluator v3 ghi thêm `metrics.json` theo từng mode, tính trên lượt hỏi (lượt follow-up
không chạy tới vẫn tính vào mẫu số), mỗi tỷ lệ kèm khoảng tin cậy Wilson 95%:

| Chỉ số | Định nghĩa |
| --- | --- |
| `coverage` | Lượt trả lời được (run thành công, có kết quả) / lượt trả lời được theo oracle |
| `precision` | Lượt trả lời đúng / lượt đã trả lời |
| `answer_accuracy` | Lượt trả lời đúng / lượt trả lời được theo oracle |
| `over_clarification` | Lượt trả lời được nhưng Agent hỏi lại / lượt trả lời được theo oracle |
| `non_answerable_accuracy` | Xử lý đúng (hỏi lại, ngoài phạm vi, không truy vấn) / lượt không trả lời bằng dữ liệu |
| `false_execution` | Lượt không được phép truy vấn nhưng đã gửi truy vấn / lượt đó |
| `turn_accuracy` | Lượt đúng / tổng lượt theo oracle |

Không so trực tiếp số của evaluator v3 với báo cáo v2 cũ. Suite challenge không được khẳng định là tập mù vì không xác
minh toàn bộ lịch sử tiếp xúc. `freeze.json` được tạo độc quyền trước inference,
ghi hash implementation/evaluator/suite, prompt, model Groq, config và thứ tự
case; kiểm hash trong và cuối run. Không sửa code trong lúc benchmark đang chạy.
`--seed 0 --shuffle` giúp tái lập thứ tự (seed cũng gửi cho Groq). Benchmark Ollama cũ
có thêm đo cold start/VRAM; phần này đã gỡ cùng Ollama. Oracle/fixture không đi
vào prompt/context. Xem [báo cáo cải tiến](../reports/cai_tien_2026-11-06.md).

CI đã có workflow fake LLM, integration PostgreSQL và frontend; chưa có bằng chứng CI
remote chạy cho đến khi repository được push theo yêu cầu riêng. Live benchmark không
chạy mặc định trong CI. Docker Compose dùng Groq qua secret `groq_api_key` (cần file
`.secrets/groq_api_key`); đường chính cho MVP vẫn là API chạy local theo script ở trên.

Việc chuyển folder/module thay đổi code hash. Benchmark/report frozen trước lần
tổ chức lại vẫn là lịch sử của phiên bản đó; không đổi metadata hoặc coi điểm cũ
là kết quả model vừa chạy trên layout mới.
