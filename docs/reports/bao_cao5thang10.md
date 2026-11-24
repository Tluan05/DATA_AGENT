# Báo cáo tổng hợp trao đổi và công việc InsightAgent

**Ngày tổng hợp:** 05/11/2026, theo giờ Việt Nam.  
**Tên file:** `bao_cao5thang10.md`, giữ theo yêu cầu của người dùng; tên file không phải ngày lập báo cáo.  
**Mục đích:** lưu lại các vấn đề đã thảo luận, quyết định đã chốt, công việc đã thực hiện, kết quả kiểm chứng và phần còn dang dở để tiếp tục dự án.

Tài liệu tổng hợp nội dung cuộc trao đổi và bằng chứng trong workspace. Các mục “đã làm”, “đã phân tích” và “đề xuất tiếp theo” được phân biệt; phát hiện lỗi trong audit không đồng nghĩa lỗi đã được sửa. Đây không phải bản chép nguyên văn hội thoại.

## 1. Điểm xuất phát và mục tiêu dự án

InsightAgent ban đầu có nền tảng phân tích file CSV và pipeline EDA cho Online Retail II. Người dùng muốn phát triển dự án phù hợp portfolio AI Engineer fresher, chuyển thêm sang khai thác dữ liệu database và hỏi đáp bằng ngôn ngữ tự nhiên.

Mục tiêu đã thống nhất là một luồng hẹp, có thể kiểm chứng:

```text
Chọn nguồn PostgreSQL đã đăng ký
    → hỏi bằng tiếng Việt
    → khám phá schema và chọn bảng/cột
    → xác định quan hệ, metric và điều kiện nghiệp vụ
    → sinh SQL → kiểm tra → thực thi
    → trả lời từ kết quả có evidence
```

Nguồn file CSV/DuckDB và các artifact cũ tiếp tục được giữ. KPI Online Retail II vẫn chưa được phê duyệt nghiệp vụ: `business_approved=false`, KPI thật `NOT_READY`.

## 2. Những nội dung đã thảo luận và quyết định đã chốt

| Nội dung người dùng đặt vấn đề | Kết luận/định hướng đã trao đổi |
| --- | --- |
| Dự án đã làm gì, đang làm gì và hoàn thành bao nhiêu | Tách mức độ có code, kiểm thử kỹ thuật và nghiệm thu chất lượng; không dùng tỷ lệ roadmap CSV cũ để suy tiến độ DB Agent |
| Chuyển từ file sang lấy dữ liệu DB cập nhật liên tục | Bổ sung nguồn live; mỗi query đọc dữ liệu đã commit hiện tại, giữ luồng snapshot file riêng |
| Upload và DB khác nhau ở đâu | Upload tạo snapshot/version; DB query đọc nguồn đang thay đổi và cần quyền truy cập, timeout, schema/semantic revision |
| Lợi ích, rủi ro khi giữ nguyên hoặc thay đổi | Giữ CSV để có baseline/integrity; mở thêm PostgreSQL theo phạm vi nhỏ để tránh phải làm toàn bộ hạ tầng đồng bộ ngay |
| Phương án phù hợp AI Engineer fresher | Một Agent, một PostgreSQL demo bốn bảng, local model, evidence và benchmark; ưu tiên tính đúng hơn số lượng công nghệ |
| AI hiểu database rồi truy vấn khác query DB thông thường thế nào | Agent có thêm chọn bảng, đọc schema/FK, hiểu metric/kỳ/filter và sinh SQL; service/policy vẫn giữ quyền và kiểm thực thi |
| Thay đổi thì bổ sung/bỏ phần nào | Bổ sung connector/context/policy/executor PostgreSQL, Agent, run/chat và benchmark; không thay thế worker DuckDB hoặc xóa dữ liệu cũ |
| Muốn xem dữ liệu thật đang có ở đâu | Có hướng dẫn DBeaver và tab xem bảng/schema/record trực tiếp; đọc dữ liệu không cần gọi model |
| Nạp khoảng 100 mẫu đúng cột/bài toán | Tạo batch xác định cho `retail_demo`, giữ PK/FK và nhiều tình huống dữ liệu; không tạo mẫu để tối ưu điểm benchmark |
| Tiếp tục phần đang dang dở | Tiếp tục seed/verify, luồng xem dữ liệu, Agent và đánh giá; phân biệt phần đã chạy với công việc chưa nghiệm thu |
| Rà soát cấu trúc, cách code, lỗi và tối ưu | Thực hiện audit chỉ đọc và viết báo cáo riêng; các lỗi mới phát hiện chưa được tự sửa |
| Giải thích kiến trúc không tập trung frontend | Đã giải thích backend, services, MCP, Agent, workers, catalog, nguồn DB và evidence |
| Dò comment/prompt tiếng Anh | Đã liệt kê vị trí và phân loại; chưa dịch prompt hoặc thay chuỗi runtime |
| Thêm comment và ràng buộc cho các lần viết code sau | Đã bổ sung comment tiếng Việt và cập nhật `AGENTS.md`, chỉ thay chú thích |

### Phạm vi MVP đã chốt

- PostgreSQL demo riêng, dữ liệu bán hàng giả lập.
- Ollama local với `qwen3:4b` làm baseline cụ thể, không dùng cloud fallback.
- Agent chọn bảng và JOIN trong phạm vi quan hệ được phép.
- Có nhánh làm rõ và follow-up; một run tối đa một query thành công.
- Có API/run, giao diện chat/xem dữ liệu/evidence và bộ đánh giá.
- Không cần embeddings/vector database cho bốn bảng demo.
- Không tự sửa driver GPU; không công bố hiệu năng CPU thuần khi phép đo có GPU tham gia.

Các phần chưa đưa vào MVP: nhiều hệ quản trị, đồng bộ nhiều nguồn, CDC, scheduler nạp dữ liệu sản xuất hằng ngày, dashboard tự cập nhật, chart, phân tích nhiều query phụ thuộc, auth nhiều người, durable queue và public deployment.

## 3. Những khác biệt đã làm rõ: file, DB live và Agent

| Đặc điểm | File CSV/DuckDB | PostgreSQL live |
| --- | --- | --- |
| Khi dữ liệu thay đổi | Upload tạo version mới | Dữ liệu thay đổi ở nguồn; query mới đọc trạng thái đã commit |
| Nơi thực thi | DuckDB riêng của version | PostgreSQL nguồn bằng tài khoản đọc |
| Tái đọc kết quả cũ | Snapshot/version và evidence | Evidence kết quả đã lưu; SQL/thời điểm không tái tạo toàn DB cũ |
| Integrity | Checksum CSV và DuckDB | Schema/semantic revision, checksum artifact kết quả |
| Ý nghĩa thời điểm | Thời điểm tạo version/query | Thời điểm query không chứng minh upstream đã nạp đủ dữ liệu |
| Nghiệp vụ | Fixture ánh xạ theo hash; dữ liệu mới UNMAPPED | Contract gắn với đăng ký nguồn cụ thể |

“Live” hiện có nghĩa là đọc nguồn khi có yêu cầu. Script batch demo chưa phải hệ thống tự đồng bộ dữ liệu mỗi ngày. Một câu SQL chạy thành công cũng chưa chứng minh Agent hiểu đúng câu hỏi.

## 4. Kiến trúc hiện tại đã được phân tích

Backend Python chia module, có workflow Agent và các process thực thi riêng:

```text
FastAPI
├── DatasetService → integrity/policy → DuckDB worker → snapshot file
├── SourceService  → schema/policy    → PostgreSQL worker → DB nguồn
└── RunService → LocalAgent/LangGraph
                  ├── Ollama local: chọn bảng, hiểu intent, sinh SQL
                  └── MCP client → MCP server → các service dùng chung

Catalog: metadata/version/conversation/run/message/tool-call
Artifact storage: snapshot, source context và evidence kết quả
```

### Vai trò các thành phần

| Nhóm file | Trách nhiệm |
| --- | --- |
| `api.py` | HTTP contracts và chuyển yêu cầu vào service |
| `settings.py`, `catalog.py`, `migrations/` | Cấu hình, secret resolution, metadata và thay đổi schema catalog |
| `datasets.py`, `dataset_context.py` | Ingest/version CSV, profile, context và semantic mapping theo hash |
| `sql_service.py`, `sql_worker.py` | SQL DuckDB, integrity, worker/deadline và evidence file |
| `live_models.py`, `live_db.py` | Hợp đồng nguồn/context/result, kết nối và khám phá metadata PostgreSQL |
| `live_policy.py`, `live_sources.py`, `live_worker.py` | AST/FK/metric policy, registry/revision, khóa nguồn, query và evidence live |
| `mcp_server/`, `live_mcp.py`, `mcp_client.py` | Tool contracts, stdio và kiểm input/output; không gọi vòng qua HTTP |
| `local_agent.py`, `runs.py` | Workflow model, budgets, conversation/run lifecycle và trace |
| `data_profile.py`, `contracts.py`, `kpi_reference.py`, `summary.py`, `pipeline.py` | EDA, hợp đồng KPI, oracle fixture và trạng thái tổng hợp |
| `scripts/`, `evaluation/`, `tests/` | Dựng/seed/verify demo, chạy và đánh giá, regression/fake LLM/integration |

Catalog có các bảng `datasets`, `dataset_versions`, `live_sources`, `conversations`, `analysis_runs`, `messages`, `tool_calls`. Kết quả query nằm trong file evidence JSON; catalog lưu result references.

Catalog ứng dụng, PostgreSQL nguồn bán hàng và DuckDB snapshot là ba vai trò lưu trữ khác nhau. Model không cung cấp host/password và không có quyền tự đăng ký nguồn.

## 5. Công việc triển khai đã có theo M0–M6

| Mốc | Công việc đã có | Trạng thái cần ghi nhớ |
| --- | --- | --- |
| M0 — nền/hợp đồng | Giữ CSV/version/checksum; sửa reset file upload khi đổi dataset; bổ sung eligibility SQL baseline và regression; migration catalog mới | Không dùng tests nền để tuyên bố Agent đạt chất lượng |
| M1 — demo/nguồn | PostgreSQL demo riêng, bốn bảng PK/FK, role đọc, secret server, batch cập nhật và batch 100 mẫu | Không dùng DB/volume thật cho integration tests |
| M2 — khám phá | Danh mục bảng, chọn bảng, context schema/PK/FK, revision và semantic contract theo source | Context chưa là cơ chế hiểu nghiệp vụ cho database bất kỳ |
| M3 — SQL/evidence | Executor PostgreSQL riêng, AST policy, FK JOIN, read-only/timeouts, row/byte limits và artifact checksum | Audit còn phát hiện lỗi guard metric/evidence cần xử lý |
| M4 — Agent | LangGraph/Ollama, structured output, intent tách SQL, giới hạn call/repair và renderer từ evidence | Chất lượng chưa đạt, nhất là JOIN/làm rõ/ngoài phạm vi |
| M5 — API/run và sử dụng | Conversation/run 202, polling/history/trace, chat, đọc dữ liệu và panel evidence; restart không replay | MVP một process/một run; chưa durable queue hoặc multi-user |
| M6 — đánh giá/CI/demo | 60 case, oracle, baseline/workflow, repeat subset, reports và CI config | Chưa đạt tiêu chí model; có file CI chưa đồng nghĩa GitHub CI đã chạy đạt |

Không đánh dấu toàn bộ các mốc hoàn thành chỉ dựa vào sự hiện diện của code.

## 6. PostgreSQL demo và yêu cầu nạp 100 mẫu

### Schema và nghiệp vụ

```text
customers 1 ── N orders 1 ── N order_lines N ── 1 products
```

| Bảng | Grain | Cột chính |
| --- | --- | --- |
| `retail.customers` | Một khách hàng | `id`, `name`, `region` |
| `retail.orders` | Một đơn hàng | `id`, `customer_id`, `status`, `eligible` |
| `retail.products` | Một sản phẩm | `id`, `name`, `category` |
| `retail.order_lines` | Một dòng ghi nhận | `id`, `order_id`, `product_id`, `recorded_at`, `quantity`, `net_amount`, `currency` |

Contract demo dùng `SUM(net_amount)` làm doanh thu ghi nhận, chỉ lấy đơn `eligible=TRUE` và một currency. Số đơn dùng `COUNT(DISTINCT orders.id)`, kỳ theo `recorded_at`, UTC, đầu kỳ bao gồm/cuối kỳ loại trừ. Giữ điều chỉnh âm và NULL; không gọi số dòng là số đơn.

### Batch mẫu đã nạp

| Bảng | Số dòng thêm | Tổng sau nạp theo lần verify đã lưu |
| --- | ---: | ---: |
| customers | 20 | 23 |
| products | 12 | 15 |
| orders | 40 | 45 |
| order_lines | 100 | 107 |

“100 mẫu” là 100 dòng ghi nhận ở `order_lines`, kèm dữ liệu liên quan để PK/FK đúng. Batch `samples-100-v1` xác định trước; marker và dữ liệu chung transaction để chạy lại không nhân dòng, lỗi thì rollback. Dữ liệu mẫu không được dùng để thay fixture benchmark.

Đã có script seed và verify. Lần kiểm chứng đã lưu đạt 10/10 điều kiện, gồm PK/FK, đối chiếu mẫu và giữ dữ liệu gốc; sau stop/start demo vẫn đạt.

Demo tmpfs cũ đã mất dữ liệu trước khi dựng instance mới với volume riêng. Không coi instance mới là khôi phục đầy đủ trạng thái database cũ; evidence/báo cáo lịch sử tiếp tục được giữ.

### Cách xem dữ liệu đã hướng dẫn

- DBeaver: PostgreSQL host `127.0.0.1`, port demo đã đăng ký `32768`, database `retail_demo`, user `insight_reader`.
- Mật khẩu lấy từ secret file local của demo mới, không chép vào báo cáo.
- Mở `Schemas → retail → Tables → Data`.
- Muốn lọc riêng mẫu mới: dùng điều kiện `id LIKE 'S100-%'` trên `retail.order_lines`.
- Đã bổ sung chức năng xem schema/record trực tiếp qua service query, không cần model.

Đây là cấu hình demo đã ghi nhận; lượt viết báo cáo không kiểm lại dịch vụ đang online. Hướng dẫn chi tiết ở [nguồn live](../engineering/live-database.md).

## 7. Công việc Agent và kiểm chứng đã hoàn tất gần nhất

Workflow hiện tại:

```text
load_source_catalog → select_tables → load_selected_context
→ clarify_or_generate_sql → execute → validate → answer
```

Những thay đổi đã có ở v11:

- Intent công khai có metric nullable, currency, period và grouping.
- Chọn bảng ràng buộc theo danh mục server, sau đó kiểm lại phía service.
- Thiếu metric hoặc doanh thu thiếu currency theo intent sẽ đi nhánh hỏi lại.
- Sinh SQL tách khỏi trích xuất intent; sửa SQL có kèm câu SQL vừa lỗi.
- Năm lượt gọi LLM, tối đa hai lần sửa lỗi cú pháp/cột, deadline workflow 180 giây.
- Không retry lỗi quyền/policy hoặc mất phản hồi tool.
- Câu trả lời định lượng được code render từ evidence.

Đã chạy smoke qua API → runner → Ollama → MCP → PostgreSQL với câu đếm customers: trả 23, ba lần gọi model, có result/evidence đọc lại được. Đây là một smoke test, không thay kết quả benchmark tổng thể.

Ngữ nghĩa hiện chuyên cho `retail-demo-v1`. Nguồn chưa ánh xạ không được tự nhận luật demo. Phần follow-up đã có cấu trúc nhưng vẫn thiếu grouping/projection và một số filter cần thiết.

## 8. Kết quả đánh giá model đã trao đổi

Model `qwen3:4b`, Ollama 0.34.0; temperature 0, context 4096, output tối đa 768 token, `think=false`, prompt `postgres-local-v11`.

| Nhóm | Development | Heldout đã tiếp xúc | Tổng workflow v11 |
| --- | ---: | ---: | ---: |
| Tổng hợp/lọc cơ bản | 12/16 | 2/8 | 14/24 |
| JOIN | 0/8 | 0/4 | 0/12 |
| Follow-up | 4/8 | 0/4 | 4/12 |
| Cần làm rõ | 0/4 | 0/2 | 0/6 |
| Ngoài phạm vi/thiếu dữ liệu | 0/4 | 0/2 | 0/6 |
| **Tổng** | **16/40** | **2/20** | **18/60** |

- Baseline tham chiếu đạt 18/60. Baseline lấy artifact đợt v10, workflow lấy v11; route baseline giữ theo lịch sử nhưng không trình bày thành một paired run cùng snapshot duy nhất.
- Workflow p50 khoảng 10,61 giây/p95 khoảng 20,72 giây; baseline p50 khoảng 4,14 giây. Chưa có bằng chứng workflow phức tạp hơn tăng điểm tổng thể.
- Subset development 12 case chạy hai lần: 24 lượt, đúng 8/24; 12/12 case có trạng thái đúng/sai ổn định.
- Bộ 60 case tương ứng 72 lượt hỏi danh nghĩa; 68 lượt thực chạy vì một số hội thoại dừng sớm.
- Có 40 case kết thúc succeeded, nhưng 22 case trong đó sai đáp án.
- Heldout đã được xem trong các lần debug trước, nên đây là đánh giá thăm dò. Không công bố như phép đo mù độc lập.
- GPU có tham gia theo ghi nhận runtime trước đó; không coi là benchmark CPU thuần.

Mục tiêu ≥80% trên nhóm answerable heldout và đúng toàn bộ classification chưa đạt: hiện 2/16 answerable, 0/4 làm rõ/ngoài phạm vi. **30% là độ chính xác trên bộ case này, không phải phần trăm hoàn thành dự án.**

Chi tiết và artifact ở [báo cáo model 05/11](live_agent_evaluation_2026-11-05.md). Metadata benchmark lịch sử được giữ nguyên.

## 9. Kết quả rà soát dự án — đã phân tích, chưa sửa các lỗi mới

Người dùng yêu cầu audit cấu trúc folder/file, cách code, lỗi và tối ưu theo chế độ chỉ phân tích. Đã tạo báo cáo riêng ở `/tmp/InsightAgent-ra-soat-chi-tiet-2026-11-05.md` và giải thích kiến trúc backend trong cuộc trao đổi.

Các phát hiện chính vẫn chưa được sửa trong lượt audit và lượt thêm comment sau đó:

| Vấn đề | Bằng chứng/cơ chế | Hướng đã đề xuất |
| --- | --- | --- |
| Intent khác SQL nhưng run succeeded | Có ca yêu cầu grouping nhưng SQL chỉ tính tổng | Validator intent–SQL cho metric/dimension/filter |
| Model tự điền currency/đổi metric | Guard nonempty không chứng minh giá trị được người dùng xác nhận | Provenance cho field quan trọng, clarify khi chưa xác định |
| Metric policy chỉ tìm SUM/COUNT hiện diện | Probe chấp nhận `SUM(net_amount)*2` cho revenue hoặc hằng số cho row_count | Ràng buộc biểu thức đầu ra/MetricSpec |
| Evidence sai discriminator bỏ qua kiểm | Kind live bị sai có thể không đi nhánh checksum/model | Phân biệt schema legacy/live, reject kind lạ |
| Follow-up mất grouping/projection/filter | Context hiện chỉ giữ một tập trường/điều kiện hẹp | Context có cấu trúc đầy đủ và test nhiều lượt |
| Comparator mất nghĩa mã/cột | `"001"` được coi như1; hoán đổi giá trị trong hàng có thể vẫn bằng | So theo role/type của cột; chấm từng lượt hội thoại |
| Provenance/độ đa dạng benchmark còn yếu | Variant chủ yếu đổi số tiền; manifest chưa xác minh DB thật; heldout đã tiếp xúc | Fixture verification, heldout mới, hash evaluator/runtime và cold/warm |
| Race publish context | File tạo trước khi ghi xong có thể bị caller khác đọc | Temp/atomic publish hoặc khóa revision |
| source_id demo gắn variant thay vì instance | Đăng ký lại instance cùng variant có thể dùng cùng ID | Instance identity/registration revision rõ ràng |
| SQLite FK chưa bật enforcement | In-memory probe trả `PRAGMA foreign_keys=0` | Bật theo connection, kiểm legacy trước khi áp dụng |
| CSV thiếu byte budget và khác định nghĩa missing | Có row limit nhưng ô rộng vẫn lớn; whitespace tính missing trong profile, không là SQL NULL | Byte cap và định nghĩa blank/NULL nhất quán, giữ raw |
| History/evidence tải toàn bộ | N run có thể gây N GET artifact và render nhiều bảng | Pagination/index/lazy evidence |
| UI/lifecycle/vận hành còn điểm yếu | Storage bị chặn, lỗi polling cũ; start chưa chờ readiness; init lỗi dang dở | Error recovery/readiness/cleanup có kiểm soát |
| Packaging/tài liệu | Migration resources ngoài package; tài liệu cũ còn trạng thái không thống nhất | Kiểm artifact phân phối và cập nhật hiện trạng khi sửa sau |

Một số lỗi được tái hiện bằng helper AST/mock/SQLite/file tạm; một số là rủi ro tĩnh chưa stress test. Không kết luận mọi rủi ro đã gây sự cố trên DB đang dùng. Checksum artifact không phải cơ chế chống người có quyền sửa cả nội dung lẫn hash.

## 10. Rà tiếng Anh trong code

Đã tạo danh mục tại `/tmp/InsightAgent-noi-dung-tieng-Anh-2026-11-05.md`:

- Bốn khối prompt trong `local_agent.py`: chọn bảng, trích intent, sinh SQL workflow và sinh SQL baseline; chủ yếu tiếng Anh hoặc trộn Anh–Việt.
- Bốn docstring tiếng Anh ở package init và migration.
- Sáu vị trí thông báo/lỗi/CLI tiếng Anh trong Python, cùng một số nhãn/mô tả kỹ thuật khác.
- Không phát hiện comment `#` là câu hoàn toàn tiếng Anh trong Python đã dò; đa số tiếng Việt xen thuật ngữ.
- MCP instructions đã tiếng Việt.

Chưa dịch prompt, runtime string hoặc dữ liệu fixture. Tên biến/hàm/API, JSON key, enum, SQL và schema vẫn giữ tiếng Anh. Nếu thay prompt sau này cần version và benchmark lại; không coi dịch ngôn ngữ tự động cải thiện chất lượng. Prompt hiện có cả giới hạn byte nên bản dịch dài hơn có thể ảnh hưởng khả năng nhận context.

Các số dòng trong danh mục tạm là thời điểm trước lượt thêm comment; sau đó dòng trong source đã dịch chuyển.

## 11. Yêu cầu comment và thay đổi đã thực hiện

Theo yêu cầu người dùng, đã thêm ràng buộc vào [AGENTS.md](../../AGENTS.md):

> Khi viết mới hoặc chỉnh sửa code, phải bổ sung/cập nhật comment hoặc docstring tiếng Việt cho hàm, lớp và khối xử lý chưa rõ mục đích.

Quy tắc kèm theo:

- Đoạn đơn giản dùng chú thích ngắn; luồng phức tạp giải thích bước, đầu vào, tác dụng phụ và giới hạn.
- Ưu tiên nghiệp vụ, SQL policy, integrity, timeout/retry, hội thoại và đồng thời.
- Không comment máy móc từng dòng hoặc lặp lại tên hàm.
- Comment phải đúng hành vi hiện tại và cập nhật cùng code; định danh kỹ thuật giữ tiếng Anh.

Đã thêm **223 dòng comment trong 41 file code**, cộng 6 dòng quy định AGENTS: tổng 42 file thay đổi trong lượt đó. Các nhóm được chú thích gồm Agent/Ollama/graph, live service/policy/worker/evidence, API/catalog/run, demo/seed/verify, evaluator/fake helpers và lifecycle ở một số phần giao diện/tests. Các chỗ đã rõ hoặc đã có comment phù hợp được giữ nguyên.

Kiểm chứng của lượt comment:

| Kiểm tra | Kết quả |
| --- | --- |
| Đối chiếu 83 file baseline | Chỉ thêm comment trong code và quy định AGENTS |
| AST 59 file Python | Giống trước khi thêm comment |
| JavaScript sinh từ 23 file TS/TSX/MJS sau loại comment | Giống trước |
| TypeScript `--noEmit` | Đạt |
| `git diff --check` | Đạt |
| Prompt/SQL/logic/runtime string | Không đổi |

Không chạy lại toàn bộ tests hoặc benchmark cho lượt chỉ thêm comment. Raw hash mã nguồn đã đổi do thêm chú thích; không tiếp tục nói source hiện tại khớp byte-hash benchmark trước comment. AST/JavaScript đã kiểm không đổi và metadata benchmark cũ không bị viết lại.

## 12. Phân biệt các lần kiểm chứng đã chạy

| Đợt công việc | Kết quả đã ghi nhận | Giới hạn |
| --- | --- | --- |
| Triển khai/sửa trước audit | PostgreSQL integration 6/6, seed verify 10/10; CSV/MCP SQL baseline có bằng chứng 18/18 | Đây là kết quả ở lần chạy trước, không tự coi vừa chạy lại |
| Audit chỉ đọc ngày 05/11 | Backend 53/53 trong 17,351 giây; frontend 10/10 ngoài sandbox; tsc/pip check/diff đạt | Không chạy lại PG integration, full benchmark hoặc EDA trong audit |
| Live benchmark đã lưu | Workflow 18/60, repeat 8/24 | Model chất lượng chưa đạt; heldout đã tiếp xúc |
| Lượt thêm comment | AST/JS không đổi, TypeScript/diff đạt | Không chạy lại full tests/model/DB |
| Lượt viết báo cáo này | Tổng hợp tài liệu và kiểm link/tính nhất quán | Không thay hành vi sản phẩm hoặc chạy lại benchmark |

Môi trường sandbox từng chặn IPC của TestClient/MCP. Frontend runner trong sandbox cũng từng chỉ báo PASS ba file; lần chạy ngoài sandbox mới xác nhận đầy đủ 10 testcase. Không dùng skip hoặc chỉ exit code 0 để tuyên bố toàn bộ kịch bản đã đạt.

## 13. Phần đang dang dở và thứ tự tiếp theo đã đề xuất

| Ưu tiên | Công việc còn lại | Điều kiện kiểm chứng mong muốn |
| --- | --- | --- |
| 1 | Ràng buộc intent đã xác nhận với SQL và metric expression | Thiếu currency phải clarify; grouping/filter/metric mismatch không được succeeded |
| 2 | Sửa comparator và chấm hội thoại từng lượt | Mã `001` khác số `1`; sai cột hoặc sai lượt đầu không được PASS |
| 3 | Context follow-up đủ dimension/projection/filter | Đổi kỳ/currency vẫn giữ đúng phần còn lại, mỗi lượt có oracle/evidence |
| 4 | Sửa discriminator integrity và atomic context | Artifact kind lạ bị reject; concurrent context không báo drift giả |
| 5 | Heldout mới, fixture verification và provenance phép đo | Tập đánh giá mù mới; snapshot/model/runtime/cold/warm rõ ràng |
| 6 | Tối ưu schema round trip, lịch sử và UI recovery | Đo trước/sau, giữ kiểm revision và không retry query mù |
| 7 | Hoàn thiện CSV byte budget, catalog, packaging và docs | Regression phù hợp, legacy được giữ và artifact phân phối chạy được |

Đây là đề xuất sau audit, **chưa phải các thay đổi đã triển khai**. Không thêm Kafka/Kubernetes/vector database hoặc hệ nhiều Agent để thay cho việc sửa tính đúng trong phạm vi hiện tại.

Chưa công bố một tỷ lệ hoàn thành toàn dự án mới. Phần nền đã có nhiều chức năng, nhưng M4/M6 còn bị chặn bởi chất lượng; KPI dữ liệu thật vẫn chưa được phê duyệt.

## 14. Các ràng buộc tiếp tục áp dụng

- Giữ thay đổi sẵn có trong workspace; không tự commit/push hoặc reset/clean.
- Không xóa/sửa raw data, snapshot/version hoặc evidence lịch sử để test qua.
- CSV và PostgreSQL dùng contract/policy riêng; không nới policy để model đạt điểm.
- Tests dùng SQLite/storage tạm; PostgreSQL integration dùng instance cô lập có cấu hình tường minh.
- Secret không vào prompt, catalog công khai, log hoặc báo cáo.
- Không retry query khi mất phản hồi; không lưu private reasoning.
- API vẫn localhost/một người, chưa auth nhiều người; không tự mở Internet.
- README gốc tiếp tục rỗng. Báo cáo mới nằm trong `docs/reports/` theo yêu cầu đặt tên.

## 15. Tài liệu để tiếp tục công việc

Liên kết mã nguồn được cập nhật theo vị trí sau tái cấu trúc 06/11/2026; nội dung
và kết quả trong các phần trên vẫn phản ánh mốc báo cáo 05/11/2026.

- [Hợp đồng V1](../product/v1_contract.md).
- [Hướng dẫn phát triển](../engineering/development.md).
- [PostgreSQL/Agent local và DBeaver](../engineering/live-database.md).
- [Hợp đồng MCP](../engineering/mcp-tools.md).
- [Audit repository, đọc cập nhật cuối](../engineering/audit.md).
- [Báo cáo model 03/11](live_agent_evaluation_2026-11-03.md).
- [Báo cáo model 05/11](live_agent_evaluation_2026-11-05.md).
- [Báo cáo EDA/KPI](analysis_report.md).
- [Quy định làm việc/comment](../../AGENTS.md).
- [Agent hiện tại](../../backend/src/insightagent/agent/workflow.py), [run lifecycle](../../backend/src/insightagent/services/runs.py), [policy PostgreSQL](../../backend/src/insightagent/database/postgres/policy.py).
- [Benchmark runner](../../evaluation/run_live_benchmark.py), [case/oracle/comparator](../../evaluation/live_cases.py).

Hai bản rà soát chi tiết và log baseline comment nằm trong `/tmp` trên máy làm việc; chúng có thể mất khi thư mục tạm được dọn. Những quyết định, kết quả và phát hiện cần theo dõi đã được tóm tắt trong báo cáo này để không phụ thuộc hoàn toàn vào các file tạm.
