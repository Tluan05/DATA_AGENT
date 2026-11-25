# Technical — Kiến thức Backend và AI cho InsightAgent

**Nội dung học ban đầu:** 28/10/2026; **đồng bộ hiện trạng và đường dẫn:** 06/11/2026. **Đối tượng:** người có nền lập trình cơ bản, muốn tự
xây dựng, kiểm chứng và giải thích dự án ở mức Intern/Fresher AI Engineer.

> **Lưu ý 25/11/2026:** dự án đã chuyển sang một luồng database (warehouse PostgreSQL, semantic layer,
> Agent Groq). Các ví dụ thực hành nhắc tới luồng CSV/DuckDB, `fixtures/kpi_reference.csv`,
> `evaluation/questions.json`, `run_baseline.py`, `run_mcp_baseline.py`, module `analysis/`, notebook hay
> `insightagent-analyze` là của bản trước và các file đó đã gỡ; xem lịch sử Git trước commit gỡ luồng CSV.
> Hiện trạng: [cấu trúc](project-structure.md), [warehouse](warehouse.md), [nguồn live](live-database.md).

Tài liệu trả lời năm câu hỏi cho từng chủ đề: **cần có đầu vào gì, học gì, phải
hiểu điều gì, thực hành ở đâu trong dự án và đánh giá bằng cách nào**. Mục tiêu
là có thể tự làm và xử lý tình huống mới, thay vì chỉ chạy được code có sẵn.

Truy cập nhanh: [Backend](#backend) · [AI](#ai) · [Lộ trình](#lo-trinh) · [Bài tổng hợp](#bai-tong-hop).

Các bài tập và ngưỡng đạt dưới đây là **tiêu chí học tập đề xuất**. Chúng không
phải kết quả kiểm thử đã thực hiện, bằng chứng tính năng đã hoàn thành hoặc sự
phê duyệt KPI của dữ liệu thật.

## Cách sử dụng và đầu vào chung

### Phân biệt hiện trạng với nội dung cần học tiếp

| Thành phần | Trạng thái tại mốc tài liệu | Ý nghĩa khi học |
| --- | --- | --- |
| FastAPI, CSV upload, profile, dataset version | Đã có ở nền tảng 0.2 | Đọc code, tái hiện, bổ sung kiểm chứng và giải thích giới hạn |
| SQLite local/PostgreSQL Compose, DuckDB, migrations | Đã có | Học vai trò từng nơi lưu và thực hành bằng DB/storage tạm |
| SQL policy, checksum CSV/DuckDB, worker timeout, evidence | Đã có | Kiểm chứng tính đúng và phạm vi bảo vệ, không coi mọi rủi ro đã được giải quyết |
| MCP stdio, client và hai tool file/ba tool PostgreSQL khi đăng ký nguồn | Đã có | Học giao thức và hợp đồng; MCP server không chứa Agent/LLM |
| Frontend CSV và PostgreSQL/chat/evidence | Đã có | Dùng để học hợp đồng API, trạng thái và kiểm thử xuyên các lớp |
| LLM Groq (trước 25/11/2026: Ollama), LangGraph, QueryPlan/compiler, clarification, renderer evidence | Đã có cho PostgreSQL demo | Đọc implementation và fake tests; chất lượng model thật chưa đạt nghiệm thu |
| Follow-up một query/lượt | Đã có context có kiểu | Học cách giữ metric/filter/projection/group/sort và truy vấn lại dữ liệu mới |
| Statistics/chart tools, phân tích nhiều query phụ thuộc | Ngoài MVP hiện tại | Học tiếp theo giai đoạn 6–7, không tự thêm vào scope |
| Run worker bền vững, auth nhiều người dùng, public deployment | Chưa hoàn thành | Nghiên cứu và thử trên môi trường cô lập theo giai đoạn 8–11 |

Đối chiếu [hợp đồng V1](../product/v1_contract.md),
[hướng dẫn phát triển](development.md), [hợp đồng MCP](mcp-tools.md) và
[hạn chế lịch sử 28/10](../reports/han_che_2026-10-28.md) trước khi đánh giá một chức năng.
Không lấy checklist roadmap hoặc ví dụ thiết kế làm mô tả code đang chạy.
Báo cáo hạn chế là mốc nền tảng 0.2; đọc thêm [rà soát hiện tại](../reports/ra_soat_sau_tai_cau_truc_2026-11-06.md)
để biết những lỗi đã được xử lý sau đó.

### Kiến thức đầu vào tối thiểu

- Viết được hàm Python, dùng `list`/`dict`/`set`, vòng lặp và bắt exception.
- Đọc được CSV nhỏ, JSON và một câu `SELECT ... WHERE ... GROUP BY`.
- Biết chạy lệnh trong terminal, chọn đúng môi trường Python và đọc traceback.
- Hiểu phép tính trung bình, tỷ lệ phần trăm và có thể tính một ví dụ nhỏ bằng tay.
- Biết xem `git status`/diff và giữ riêng dữ liệu thử nghiệm với dữ liệu thật.

Nếu thiếu một phần, học phần nền tương ứng trước. Không cần học xong toàn bộ ML
hoặc xây neural network mới bắt đầu làm ingestion/API/SQL.

### Đầu vào thực hành và quy tắc làm bài

1. Dùng repository hiện tại để đọc code; dùng `fixtures/kpi_reference.csv` làm
   dữ liệu giả lập chính. Tạo bản sao trong thư mục tạm cho các bài sửa giá trị.
2. Mỗi bài ghi lại: input, output mong đợi, cách kiểm tra độc lập và lỗi cố ý
   đưa vào. Không tự lấy output của code cần kiểm tra làm ground truth.
3. Dùng SQLite/storage tạm; test không được tự đọc `.env`, ghi vào `var/` thật
   hoặc thay raw data. Không cần gọi model trả phí để học phần nền và workflow giả lập.
4. Đọc các ví dụ số liệu theo quy tắc **giả lập** đã công bố. Quy tắc này không
   phê duyệt doanh thu/hoàn hủy của Online Retail II.
5. Bài tập có endpoint/module chưa tồn tại phải được coi là thiết kế tiếp theo;
   không chạy lệnh theo tên ví dụ rồi kết luận dự án hiện bị lỗi vì thiếu file.

### Kiểm tra đầu vào: tự trả lời trước khi đọc phần đáp án

| Câu hỏi | Dấu hiệu hiểu đúng / đáp án ngắn | Phần nên học lại nếu chưa giải thích được |
| --- | --- | --- |
| Một đơn có hai dòng 10 và 20. Có mấy đơn, mấy dòng? | Một đơn, hai dòng; phải biết grain trước khi đếm | Ingestion, SQL và semantic KPI |
| Có `NULL`, chuỗi rỗng và một dấu cách. Chúng có tự động giống nhau không? | Không; phụ thuộc parser và định nghĩa missing, cần kiểm tra dữ liệu lưu thực | Profiling và SQL NULL |
| `async def` có tự làm một phép tính nặng chạy song song không? | Không; cần phân biệt I/O, CPU, event loop, thread và process | Python và concurrency |
| Rollback transaction DB có tự xóa file CSV đã ghi không? | Không; filesystem và DB là hai nơi cập nhật riêng | Transaction, storage và recovery |
| Hàm trả lỗi timeout có chứng minh worker đã dừng không? | Không; phải kiểm tra terminate/kill, thu hồi process và tác dụng phụ | Worker và deadline |
| JSON đúng schema có chứng minh câu trả lời đúng doanh thu không? | Không; còn ngữ nghĩa KPI, filter, đơn vị, kỳ và evidence | Structured output và validation |
| MCP server có tự là một Agent hoặc sandbox không? | Không; giao thức gọi tool, điều phối và cách ly thực thi là trách nhiệm khác nhau | MCP và workflow |
| 18 câu SQL viết sẵn chạy đúng có chứng minh Agent hiểu đúng 18 câu hỏi không? | Không; chưa kiểm tra bước hiểu câu hỏi, chọn tool, sinh SQL hoặc synthesis | Evaluation |
| Dữ liệu tháng 1–2 có đủ trả lời doanh thu cả năm không? | Cần làm rõ kỳ/phạm vi, không suy tổng năm đầy đủ từ phần dữ liệu này | Semantics và clarification |
| Thêm retry làm tăng độ chính xác nhưng tốn thời gian hơn. So sánh thế nào? | Cùng tập, model/config và ngân sách; đo đúng/sai, số lần gọi, latency và chi phí nếu có | Evaluation và thiết kế thử nghiệm |

Không dùng số câu nhớ được để tự nhận đã làm chủ hệ thống. Bước tiếp theo là
tái hiện ví dụ và giải thích điều gì thay đổi khi input bị sửa.

### Mẫu đánh giá dùng chung cho từng module

Mỗi năng lực chấm từ 0 đến 4 bằng bằng chứng cụ thể:

| Điểm | Mức thể hiện |
| --- | --- |
| 0 | Chưa làm được hoặc giải thích trái với hành vi thực tế |
| 1 | Nhắc được khái niệm, làm theo ví dụ nhưng chưa giải thích được lỗi/giới hạn |
| 2 | Tự làm đúng bài chuẩn và giải thích được luồng chính |
| 3 | Tự làm đúng bài chuẩn lẫn ca lỗi, chỉ ra nguyên nhân và chứng minh bằng kiểm tra độc lập |
| 4 | Xử lý được biến thể mới, nêu đánh đổi và thiết kế regression/đo lường phù hợp |

| Năng lực được chấm | Bằng chứng phải có |
| --- | --- |
| Giải thích | Vẽ/diễn giải luồng bằng lời của mình, trả lời câu hỏi “tại sao” |
| Thực hành | Một ví dụ nhỏ hoặc thay đổi độc lập, có input/output rõ |
| Tính đúng và giới hạn | Expected results độc lập, ca biên và ràng buộc bắt buộc của module |
| Chẩn đoán | Một lỗi được tái hiện, log/test giúp định vị đúng lớp và cách xác nhận đã xử lý |
| Đánh đổi | So sánh ít nhất hai lựa chọn và nêu điều kiện cần thay đổi thiết kế |

**Ngưỡng học tập đề xuất:** đạt ít nhất 15/20, không năng lực nào dưới 2, đồng
thời năng lực tính đúng/giới hạn phải ít nhất 3 và tất cả ca bắt buộc trong module
phải đạt. Lỗi làm sai dữ liệu, vượt quyền, thực thi ngoài policy hoặc bịa evidence
không được bù bằng tổng điểm cao.

“Đã đọc”, “AI đã viết hộ”, ảnh chụp một lần chạy hoặc tỷ lệ test coverage cao
chưa đủ chứng minh hiểu. Có thể dùng AI hỗ trợ, nhưng sau đó phải tự giải thích,
đổi input và kiểm chứng lại mà không cần chép nguyên lời giải.

Mỗi module lưu một phiếu ngắn theo mẫu; đây là mẫu để người học tự tạo khi cần:

```text
Module:
Đầu vào và điều kiện môi trường:
Giải thích của tôi:
Bài thực hành / đường dẫn artefact:
Expected result và nguồn đáp án độc lập:
Lệnh hoặc thao tác đã chạy:
Actual result và ca chưa đạt:
Lỗi đã tái hiện, nguyên nhân, cách kiểm tra lại:
Điểm từng năng lực / tổng điểm:
Đánh đổi và câu hỏi còn mở:
```

### Tra cứu 20 chủ đề

| Backend | AI |
| --- | --- |
| [BE01 — Python, cấu trúc chương trình và quản lý tài nguyên](#be01) | [AI01 — Ngữ nghĩa dữ liệu và định nghĩa bài toán phân tích](#ai01) |
| [BE02 — HTTP, FastAPI và hợp đồng API với frontend](#be02) | [AI02 — Nền tảng LLM, token, context và độ bất định](#ai02) |
| [BE03 — Ingestion, profiling và bảo toàn ý nghĩa dữ liệu](#be03) | [AI03 — Prompt, structured output và kiểm tra ngữ nghĩa](#ai03) |
| [BE04 — SQL, DuckDB và policy theo AST](#be04) | [AI04 — Tool calling và MCP: hợp đồng, danh tính và vòng đời](#ai04) |
| [BE05 — Metadata, PostgreSQL/SQLite, transaction và migration](#be05) | [AI05 — Text-to-SQL: từ ý định đến truy vấn được kiểm soát](#ai05) |
| [BE06 — Process, concurrency, timeout và ngân sách tài nguyên](#be06) | [AI06 — Workflow một agent và LangGraph state machine](#ai06) |
| [BE07 — Storage, version, checksum, evidence và phục hồi](#be07) | [AI07 — Validation, evidence và câu trả lời có căn cứ](#ai07) |
| [BE08 — Cấu hình, danh tính, phân quyền và dữ liệu nhạy cảm](#be08) | [AI08 — Retry, ngân sách, hội thoại và phân tích nhiều bước](#ai08) |
| [BE09 — Kiểm thử, debugging và chứng minh một bản sửa đúng](#be09) | [AI09 — Công cụ thống kê và biểu đồ dựa trên kết quả đã tính](#ai09) |
| [BE10 — Đóng gói, Docker, CI và quan sát vận hành](#be10) | [AI10 — Đánh giá Agent, chống leakage và tối ưu theo bằng chứng](#ai10) |

### Quy ước đường dẫn

Module runtime nằm trong `backend/src/insightagent/`, chia `api`, `services`,
`agent`, `mcp`, `database`, `evidence`, `analysis`, `core`, `domain`; vẫn một package
Python. Tests nằm trong `backend/tests/{unit,contracts,integration,helpers}`;
runner `run_baseline.py`, `run_mcp_baseline.py` vẫn thuộc `evaluation/` tại root.
Đường dẫn đầy đủ khác tính từ gốc repository; liên kết Markdown đã tính từ tài liệu này.

| Symbol/chức năng | Module canonical hiện tại |
| --- | --- |
| `DatasetService.ingest()`, `rebuild_verified_version()` | `services/datasets.py`; parser/copy/DuckDB build nằm ở `database/duckdb/ingestion.py` |
| `hash_file()`, `now_utc()`, `canonical_json()` | `core/hashing.py`, `core/clock.py`, `core/json.py` |
| `execute_query()`, `validate_select()` | `services/file_queries.py`, `database/duckdb/policy.py` |
| PostgreSQL policy/executor/worker | `database/postgres/policy.py`, `executor.py`, `worker.py` |
| Vòng đời process worker (deadline, thu hồi, không retry) | `database/worker_process.py`, dùng chung cho executor DuckDB/PostgreSQL |
| `Catalog.initialize()` và truy cập dataset | `database/catalog/connection.py`, `database/catalog/repositories/datasets.py` |
| `create_app()`, `create_services()` | `api/app.py`, `bootstrap.py`; constructor service chỉ nhận dependency |
| Model/tool ports và adapter LLM | `agent/ports.py`, `agent/providers/groq.py`, `mcp/client.py` |

CLI public `insightagent-analyze`, `insightagent-mcp`, `insightagent.api:create_app`
giữ nguyên. Module canonical là `insightagent.analysis.pipeline` và
`insightagent.mcp.server`; `insightagent.mcp_server.server` chỉ là launcher tương thích.

### Bản đồ trách nhiệm để học đúng lớp

```text
Người dùng / Frontend
        |
FastAPI: hợp đồng HTTP, danh tính, trạng thái và lỗi
        |
Workflow AI [cần xây]: hiểu -> hỏi lại/route -> tool -> validate -> trả lời
        |
MCP client/server: hợp đồng và giao tiếp giữa process
        |
Services: quyền tài nguyên, SQL policy, integrity, giới hạn, evidence
        |
DuckDB: tính toán trên dataset     Catalog: metadata/version
```

BE chịu trách nhiệm làm cho thao tác có quyền, có giới hạn và có thể phục hồi.
AI chịu trách nhiệm chọn thao tác phù hợp với câu hỏi và chỉ diễn giải điều có
bằng chứng. Cả hai cùng cần hợp đồng dữ liệu và kiểm chứng ngữ nghĩa nghiệp vụ.

<a id="backend"></a>

## 1. Backend (BE)

Backend của InsightAgent chịu trách nhiệm biến file người dùng thành một nguồn
dữ liệu có phiên bản, thực thi phép tính trong phạm vi cho phép và trả kết quả
có thể truy vết. Học phần này theo luồng: **request → validation → service →
storage/database → worker → evidence → response**. Các đường dẫn mã nguồn dưới
đây tính từ gốc repository. Bài tập mở rộng là công việc để học, không phải các
tính năng được xác nhận đã có.

<a id="be01"></a>

### BE01 — Python, cấu trúc chương trình và quản lý tài nguyên

**Đầu vào cần có**

- Biết biến, điều kiện, vòng lặp, hàm và cách chạy một file Python; chưa cần biết
  thiết kế framework. Tạo được môi trường ảo và đọc được traceback đơn giản.
- Đầu vào thực hành là một file CSV vài chục dòng và một thư mục tạm; đầu ra
  mong đợi là dictionary có số dòng, số byte và SHA-256, không sửa file nguồn.

**Học gì và dùng vào đâu**

- `list`, `dict`, `set`, iterator và generator: chọn cấu trúc theo phép toán;
  `set` đếm mã duy nhất, iterator đọc từng record mà không giữ toàn bộ CSV.
- Function/module/class và composition: tách hàm thuần tính toán khỏi lớp mở
  file/database. Service dùng được từ HTTP, CLI và MCP nhờ có trách nhiệm rõ.
- Mutability và aliasing: hai biến có thể tham chiếu cùng dictionary; sửa context
  dùng chung có thể làm kết quả bước trước bị thay đổi ngoài ý định.
- Exceptions, `with`, `try/finally`: cleanup phải chạy khi xử lý lỗi; file,
  connection, lock và subprocess đều có vòng đời cần quản lý.
- Type hints giúp diễn đạt ý định và hỗ trợ kiểm tra tĩnh; dữ liệu JSON/file vẫn
  cần validation lúc chạy. `Path`, `bytes`, `str`, `Decimal`, datetime có timezone
  phải được chuyển đổi có chủ đích trước khi serialize.

**Phải hiểu được**

1. Đọc theo chunk giới hạn bộ nhớ của bước sao chép, nhưng không chứng minh
   profiler hoặc DuckDB ở bước sau cũng dùng bộ nhớ hằng số.
2. Sao chép nông dictionary không cô lập các list/dict lồng bên trong; đổi sang
   class không tự giải quyết chia sẻ state.
3. Bắt `Exception` ở biên cleanup có mục đích khác việc nuốt mọi lỗi rồi trả
   thành công. Cần giữ nguyên nguyên nhân để người gọi chẩn đoán.

**Đọc code và thực hành**

- Đọc [`ingestion.py`](../../backend/src/insightagent/database/duckdb/ingestion.py): `copy_limited()`,
  `scan_csv()`; [`datasets.py`](../../backend/src/insightagent/services/datasets.py): `DatasetService.ingest()` và
  [`pipeline.py`](../../backend/src/insightagent/analysis/pipeline.py):`write_json()`.
- Tự viết bản nhỏ của hàm copy giới hạn vào thư mục tạm. Với giới hạn 8 byte,
  file 8 byte được chấp nhận, 9 byte bị từ chối; file nguồn giữ hash ban đầu.
- Gây lỗi sau khi mở file rồi xác nhận tài nguyên được đóng và file tạm được
  xử lý theo hợp đồng. Thử một context chứa list lồng để giải thích aliasing.

**Đánh giá đạt/chưa đạt**

- **Đạt:** tự làm ví dụ mà không chép implementation; giải thích được chi phí
  `O(n)` theo số byte và bộ nhớ của từng bước; các ca rỗng/quá giới hạn/lỗi I/O
  không bị báo thành công. Đưa ra được bằng chứng nguồn không bị sửa.
- **Chưa đạt:** chỉ đọc được happy path, tưởng type hint tự chặn JSON sai kiểu,
  hoặc dùng `except: pass` để làm chương trình chạy hết.
- **Câu hỏi bảo vệ:** Nếu file bị từ chối giữa chừng, ai sở hữu trách nhiệm dọn
  file? Vì sao không gộp đọc CSV, HTTP và tính KPI trong một hàm lớn?

<a id="be02"></a>

### BE02 — HTTP, FastAPI và hợp đồng API với frontend

**Đầu vào cần có**

- Hoàn thành BE01; hiểu JSON, URL, request/response. Có thể đọc một request
  multipart upload và một JSON body trong tài liệu vận hành.
- Dùng `create_app(data_root=Path(...))` với root tạm; fixture giả lập là đầu vào,
  metadata/profile và query result là đầu ra. Không dùng storage/database thật.

**Học gì và dùng vào đâu**

- HTTP methods, path/body/header, mã 201/404/413/422/500 và khác biệt giữa lỗi
  đầu vào, tài nguyên không tồn tại và lỗi nội bộ. Học ý nghĩa trước khi chọn mã.
- Pydantic input/output models: độ dài SQL, kiểu version, row limit, trường bắt
  buộc và success/error rõ ràng. Validation schema không chứng minh dữ liệu đúng
  nghiệp vụ, cũng không chứng minh người gọi có quyền.
- App factory và dependency injection: khởi tạo service/config tại biên ứng
  dụng; truyền storage tạm để test không đọc `.env` hoặc DB của máy phát triển.
- `def`/`async def`: chọn theo loại thư viện đang gọi. FastAPI xử lý path operation
  đồng bộ bằng thread pool; biến hàm đọc file đồng bộ thành `async def` không tự
  biến thao tác bên trong thành non-blocking. Xem [FastAPI: concurrency và async](https://fastapi.tiangolo.com/async/).
- OpenAPI, contract evolution và proxy: frontend gọi `/api/...`, Vite bỏ `/api`
  trước khi chuyển tới backend. Backend hiện có `/datasets`, `/results`, `/health`.

**Phải hiểu được**

1. Frontend TypeScript type là giả định lúc biên dịch; response server thực tế
   có thể thiếu checksum hoặc sai kiểu nếu không có contract test/validation.
2. HTTP timeout, người dùng đổi tab và server dừng việc tính toán là ba việc
   khác nhau. Không tự retry upload/query có side effect khi mất phản hồi.
3. Lỗi nghiệp vụ nên có mã ổn định; dò chuỗi thông báo để phân loại lỗi dễ vỡ
   khi thay câu chữ. Không trả stack trace/path nội bộ cho người dùng.

**Đọc code và thực hành**

- Đọc [`app.py`](../../backend/src/insightagent/api/app.py), `api/routes/`, [`test_api.py`](../../backend/tests/contracts/test_api.py),
  `frontend/src/lib/http.ts`, `frontend/vite.config.ts`.
- Vẽ request upload → service → response 201 và query → evidence → response 200.
  Lập bảng hợp đồng cho upload sai header, dataset không có, SQL DROP và limit 501.
  Theo API hiện tại: CSV sai header → 422; dataset/version không tồn tại → 404;
  SQL DROP → 422; row_limit=501 → 422 validation. Upload quá giới hạn service
  trả 413, khác với lỗi cấu trúc CSV.
- Viết kiểm tra ở storage tạm: response công khai có dataset/version/hash nhưng
  không có `snapshot_path`/`database_path`; đọc lại evidence bằng result_id.

**Đánh giá đạt/chưa đạt**

- **Đạt:** 4 ca lỗi trên có response đúng hợp đồng; frontend phân biệt lỗi
  validation dạng danh sách, lỗi nghiệp vụ và proxy không trả JSON. Giải thích
  được vì sao `/health` hiện chưa chứng minh DB/storage sẵn sàng.
- **Chưa đạt:** dùng HTTP 200 kèm lỗi cho mọi trường hợp, thêm `async` để chữa
  mọi tác vụ chậm, hoặc test API vô tình dùng DB thật.
- **Câu hỏi bảo vệ:** Khi client mất kết nối sau upload, làm sao xác định có
  version mới hay chưa trước khi cho người dùng gửi lại?

<a id="be03"></a>

### BE03 — Ingestion, profiling và bảo toàn ý nghĩa dữ liệu

**Đầu vào cần có**

- BE01–BE02; phân biệt byte, ký tự và record CSV. Biết một record có thể chứa
  xuống dòng bên trong dấu nháy, nên đếm dòng vật lý không luôn là đếm record.
- Chuẩn bị các file nhỏ: UTF-8 BOM, ô chứa dấu phẩy/xuống dòng, mã `0001`, header
  trùng sau chuẩn hóa, record lệch cột, chuỗi rỗng và whitespace.

**Học gì và dùng vào đâu**

- Parse CSV có schema/header và quy tắc encoding/delimiter công bố rõ. Extension
  chỉ là một dấu hiệu; nội dung phải được parse/kiểm tra trước khi đăng ký thành công.
- Chuẩn hóa tên cột và giữ mapping tên gốc → tên SQL; phát hiện collision thay vì
  âm thầm ghi đè. Giữ định danh ở dạng chuỗi để không mất số 0 đầu.
- Profile: số record/cột, missing count/rate, duplicate excess, sample, inferred
  type, invalid count và numeric/date range. Kiểu suy luận phải kèm quy tắc và
  giới hạn; lưu `VARCHAR` không có nghĩa mọi cột có ý nghĩa nghiệp vụ là văn bản.
- Giữ raw snapshot bất biến; tách phát hiện lỗi khỏi quyết định làm sạch. Một
  số âm có thể là điều chỉnh/hoàn, không được tự đổi thành dương.
- Phân biệt NULL, empty string và whitespace; `TRY_CAST` thất bại tạo NULL có
  thể làm `SUM` bỏ qua dòng, nên cần biết số quan sát hợp lệ trước khi diễn giải.

**Phải hiểu được**

1. “Không thiếu” theo profile chỉ có ý nghĩa dưới định nghĩa missing đã chọn;
   profile hiện coi whitespace là thiếu nhưng DuckDB vẫn có thể đếm nó là giá trị.
2. Số dòng trùng hoàn toàn không tự chứng minh trùng đơn hàng; một đơn có nhiều
   dòng hàng hợp lệ. Chuẩn hóa dữ liệu có thể thay đổi quan hệ nghiệp vụ.
3. CSV upload hiện chỉ hỗ trợ UTF-8/dấu phẩy; XLSX và profiler tổng quát phong
   phú hơn là nội dung cần triển khai tiếp, không phải năng lực đã có.

**Đọc code và thực hành**

- Đọc [`datasets.py`](../../backend/src/insightagent/services/datasets.py), `analysis/data_profile.py`, `backend/tests/unit/test_datasets.py`,
  `backend/tests/unit/test_data_profile.py` và `frontend/src/features/datasets/DatasetProfile.tsx`.
- Với CSV gồm `id,note` và ba record `1, `, `2,""`, `3,ok`, ghi riêng số empty,
  whitespace và SQL NULL; giải thích vì sao profile và `COUNT(note)` hiện khác nhau.
- Viết ma trận file hợp lệ/không hợp lệ. Với file lỗi, xác nhận không có version
  được đăng ký; với BOM/multiline hợp lệ, số record và hash nguồn phải khớp.

**Đánh giá đạt/chưa đạt**

- **Đạt:** mô tả được quy tắc missing và đối chiếu đúng từng ca; mã `0001` giữ
  nguyên; phát hiện header collision/record lỗi; không sửa raw data để test qua.
- **Chưa đạt:** tự fill NULL bằng 0 cho tiền, xóa duplicate mà chưa xác nhận grain,
  hoặc báo tổng hợp “đầy đủ” khi nhiều giá trị bị ép kiểu thành NULL.
- **Câu hỏi bảo vệ:** Profile cần báo gì để người dùng hiểu `SUM(TRY_CAST(...))`
  vừa bỏ qua một giá trị tiền sai định dạng?

<a id="be04"></a>

### BE04 — SQL, DuckDB và policy theo AST

**Đầu vào cần có**

- BE03; viết được SELECT/WHERE/GROUP BY/ORDER BY, hiểu `COUNT(*)`,
  `COUNT(column)`, `COUNT(DISTINCT ...)`, NULL và phép tính Decimal.
- Tạo fixture riêng gồm `(order_id, amount, eligible)`:
  `('0001','100.00','1')`, `('0001','-20.00','1')`, `('0002','50.00','0')`.
  Đây là giả định bài tập, không phải phê duyệt doanh thu Online Retail II.

**Học gì và dùng vào đâu**

- Aggregation đúng grain: ba dòng nhưng hai đơn; theo giả định chỉ lấy eligible,
  có một đơn và tổng tiền `80.00`. Bộ lọc và đơn vị phải đi cùng công thức.
- SQL dialect/type: DuckDB lưu cột nguồn dạng VARCHAR, ép kiểu theo quy tắc;
  dùng DECIMAL cho tiền, xử lý mẫu số 0 và giá trị lỗi một cách công khai.
- AST là cây cấu trúc cú pháp; policy duyệt cấu trúc statement/table/function,
  thay vì tìm chuỗi “DROP” bằng regex. Parameter binding cho giá trị không tự
  kiểm soát được toàn bộ một câu SQL do model/người dùng gửi.
- Defense in depth: allowlist, connection read-only, tắt external access, giới
  hạn thực thi và quyền filesystem cùng bảo vệ các lớp khác nhau. SQL “chỉ đọc”
  vẫn có thể nặng hoặc truy cập nguồn ngoài nếu không bị kiểm soát.
- Kết quả có thứ tự khi có `ORDER BY`; LIMIT cắt số hàng, không đảm bảo query
  tính toán ít hoặc payload nhỏ. Đọc thêm [DuckDB 1.5: securing DuckDB](https://duckdb.org/docs/1.5/operations_manual/securing_duckdb/overview).

**Phải hiểu được**

1. Policy file chặn JOIN/CTE/window; PostgreSQL demo cho INNER/LEFT JOIN theo FK
   trong phạm vi đã công bố và vẫn chặn CTE/window. Học cú pháp mở rộng trên DB
   thực hành riêng, không tự nới policy để bài tập chạy qua.
2. Query chạy được chưa chắc đúng KPI; eligibility, grain, currency và kỳ đầy đủ
   thuộc hợp đồng nghiệp vụ. Evidence đúng nguồn không tự chứng minh query đúng ý.
3. `truncated=true` nghĩa preview không đầy đủ; không tính tiếp tổng hoặc chart
   toàn bộ dữ liệu từ preview đó mà không khai báo giới hạn.

**Đọc code và thực hành**

- Đọc [`file_queries.py`](../../backend/src/insightagent/services/file_queries.py),
  [`policy.py`](../../backend/src/insightagent/database/duckdb/policy.py): `validate_select()`,
  [`worker.py`](../../backend/src/insightagent/database/duckdb/worker.py) và `backend/tests/unit/test_sql_service.py`.
- Chạy SQL hợp policy trên fixture tạm: tổng eligible phải là `80.00`, số đơn
  eligible là 1. Thêm một dòng eligible có amount trống: tổng quan sát vẫn có thể
  là `80.00`, nhưng phải báo thiếu tiền, không coi đó là tổng đầy đủ theo nghiệp vụ.
- Lập bảng từ chối DROP, nhiều statement, đọc file ngoài, bảng khác, JOIN/CTE.
  Giải thích từng ca bị chặn bởi lớp nào thay vì chỉ ghi “bảo mật”.

**Đánh giá đạt/chưa đạt**

- **Đạt:** đúng kết quả trên fixture, nhận diện ca thiếu dữ liệu và policy; query
  bị từ chối không sinh evidence thành công; biết xử lý cảnh báo truncated.
- **Chưa đạt:** dùng số dòng thay số đơn, bỏ eligibility, dùng regex duy nhất để
  coi SQL an toàn, hoặc mở external access để query mẫu chạy qua.
- **Câu hỏi bảo vệ:** Vì sao SELECT hợp policy vẫn cần timeout và ngân sách byte?

<a id="be05"></a>

### BE05 — Metadata, PostgreSQL/SQLite, transaction và migration

**Đầu vào cần có**

- BE04; hiểu table, primary key, foreign key và phép CRUD. Có thể vẽ quan hệ
  dataset 1–n version; tách metadata khỏi dữ liệu giao dịch gốc.
- Dùng SQLite tạm trước; khi học PostgreSQL dùng database/container thực hành
  riêng. Đầu ra là schema có version và dữ liệu cũ được giữ qua nâng cấp.

**Học gì và dùng vào đâu**

- DuckDB phục vụ analytical query; catalog SQLite/PostgreSQL lưu identity, owner,
  phiên bản, profile, checksum và path. Hai vai trò có workload khác nhau.
- Constraints là chốt bảo vệ dữ liệu ở DB; unique key `(dataset_id, version)`
  giúp ngăn đăng ký trùng nhưng chưa thay thế cơ chế cấp version an toàn.
- Transaction gom thay đổi database thành commit/rollback. Transaction DB
  không bao phủ việc rename CSV/DuckDB trên filesystem. Học chính xác phạm vi
  all-or-nothing tại [PostgreSQL 17: transactions](https://www.postgresql.org/docs/17/tutorial-transactions.html).
- SQLAlchemy engine/connection/pool và parameterized statements; quản lý vòng
  đời connection, tránh giữ transaction mở trong lúc chờ LLM hoặc tác vụ dài.
- Alembic revision, upgrade/downgrade và tương thích legacy. Schema mới thêm
  nullable checksum để không tự công nhận file cũ chưa được xác minh.

**Phải hiểu được**

1. `MAX(version)+1` có race nếu nhiều process đọc cùng giá trị; lock trong một
   Python object không khóa process khác. Unique constraint chỉ phát hiện trùng
   tại ghi, không tự tạo trải nghiệm retry nhất quán.
2. Hai process cùng tự migrate catalog mới có thể tranh chấp; khóa ingest chỉ
   bảo vệ đoạn ingest, không tự bảo vệ bước startup chạy trước đó.
3. SQLite test đạt chưa chứng minh migration/transaction giống PostgreSQL ở mọi
   chi tiết. Cần kiểm chứng DB thực sự định hỗ trợ.

**Đọc code và thực hành**

- Đọc [`connection.py`](../../backend/src/insightagent/database/catalog/connection.py),
  [`dataset repository`](../../backend/src/insightagent/database/catalog/repositories/datasets.py),
  `backend/src/insightagent/database/catalog/migrations/versions/0001_dataset_catalog.py`,
  `0002_analytics_checksum.py`, `backend/tests/unit/test_migrations.py`, `backend/tests/unit/test_datasets.py`.
- Tạo catalog revision 0001 có một version; nâng lên head. Dữ liệu cũ phải còn,
  checksum analytics là NULL và query phải báo unverified thay vì tự gán hash.
- Thực hành rollback bằng cách gây lỗi giữa hai INSERT. Thiết kế test cold start
  bằng hai process và test cấp version đồng thời; tách hai loại race rõ ràng.

**Đánh giá đạt/chưa đạt**

- **Đạt:** vẽ được ERD thực tế, chứng minh rollback giữ toàn vẹn DB, migration
  giữ dữ liệu legacy và phân biệt được khóa process/transaction/constraint.
- **Chưa đạt:** chỉ sửa model Python rồi coi DB đã nâng cấp, hoặc cho rằng commit
  catalog tự đảm bảo CSV/DuckDB đã được ghi bền vững cùng transaction.
- **Câu hỏi bảo vệ:** Nếu DB đã rollback nhưng CSV đã rename, ai quyết định file
  đó là orphan, và có được xóa ngay khi startup không?

<a id="be06"></a>

### BE06 — Process, concurrency, timeout và ngân sách tài nguyên

**Đầu vào cần có**

- BE01, BE02, BE04; phân biệt CPU-bound và I/O-bound ở mức ví dụ. Biết PID,
  stdin/stdout/stderr và mã thoát của process.
- Dùng fixture nhỏ và bài query nặng có giới hạn trong thư mục tạm; ghi timing
  theo phase, không thử gây cạn tài nguyên trên storage đang dùng.

**Học gì và dùng vào đâu**

- Thread chia sẻ bộ nhớ process; subprocess có không gian địa chỉ/vòng đời riêng.
  Async cho phép phối hợp khi chờ I/O, không tự song song hóa tính toán nặng.
- `Popen`, `communicate`, timeout, terminate, kill và wait/reap. Hết thời gian
  chờ không mặc nhiên dừng process; cần cleanup đúng API. Xem [Python 3.12: subprocess](https://docs.python.org/3.12/library/subprocess.html).
- Giới hạn số dòng, số byte kết quả, RAM DuckDB, RSS Python và số worker đồng
  thời là các ngân sách khác nhau. Chi phí đồng thời còn gồm hash file, JSON
  và buffer stdout ở cả process cha/con.
- Deadline end-to-end gồm nhận input, chờ slot, hash, chạy SQL, serialize và lưu
  evidence. Timeout worker hiện không bao phủ toàn bộ các phase đó.
- Backpressure là từ chối/chờ có giới hạn khi hết khả năng tiếp nhận, thay vì
  cứ tạo thêm worker. Semaphore/quota có thể đủ cho bản nhỏ; queue chỉ thêm khi cần.

**Phải hiểu được**

1. Nút “dừng chờ” ở UI, HTTP disconnect và cancel run server cần cơ chế liên
   kết rõ. Không giả định AbortController đã giết SQL worker.
2. Worker SQL hiện là subprocess cho một query; chưa phải analysis job worker
   độc lập HTTP với queued/running/cancelled, lease hoặc recovery.
3. Timeout cần kiểm tra cả kết quả và tài nguyên: process phải thoát, connection
   giải phóng, không có evidence thành công giả và query tiếp theo vẫn hoạt động.

**Đọc code và thực hành**

- Đọc [`file_queries.py`](../../backend/src/insightagent/services/file_queries.py):`execute_query()`,
  `database/duckdb/executor.py`, `database/worker_process.py`, `database/duckdb/worker.py`,
  `backend/tests/unit/test_sql_service.py`, `frontend/src/features/queries/SqlPanel.tsx`.
- Lần theo test query timeout đã có. Ghi PID, trạng thái exit, số evidence trước/
  sau; không chỉ assert một exception tên “timeout”.
- Thử kết quả ít dòng nhưng chuỗi dài để đo output bytes. Thiết kế quota 2 worker
  cho bài tập: request thứ 3 phải chờ có deadline hoặc bị từ chối có mã rõ. Số 2
  là cấu hình bài tập, không phải cấu hình hay capacity đã đạt của dự án.

**Đánh giá đạt/chưa đạt**

- **Đạt:** giải thích timeline từng phase, chứng minh cleanup sau timeout và
  query kế tiếp chạy được; biết tổng hợp RAM theo số worker thay vì chỉ nhìn 256 MB.
- **Chưa đạt:** chỉ đo thời gian client, bỏ process đang chạy sau timeout, hoặc
  coi LIMIT 1 là giới hạn đủ cho RAM/network.
- **Câu hỏi bảo vệ:** Khi API bị kill giữa query, process con có chắc chết theo?
  Cần test/supervision nào để khẳng định vòng đời này?

<a id="be07"></a>

### BE07 — Storage, version, checksum, evidence và phục hồi

**Đầu vào cần có**

- BE03–BE06; hiểu byte hash, đường dẫn, rename và transaction DB. Có sơ đồ một
  dataset gồm catalog record, CSV snapshot, DuckDB và evidence JSON.
- Thực hành trên root tạm với hai version có nội dung khác nhau; ghi manifest
  ID/version/hash trước và sau thay đổi, không lấy dữ liệu thật làm ca phá hỏng.

**Học gì và dùng vào đâu**

- Dataset ID, version, source hash và analytics hash trả lời các câu hỏi khác
  nhau: tài nguyên nào, lần nhập nào và nội dung file nào tại thời điểm đối chiếu.
- Checksum phát hiện thay đổi so với metadata tin cậy; không phải chữ ký số,
  phân quyền filesystem hoặc bằng chứng nghiệp vụ. Kẻ sửa được cả file/catalog
  nằm ngoài khả năng bảo vệ của việc so cùng hai hash đó.
- Ghi file tạm rồi `os.replace` giúp không để người đọc thấy nửa file ở đích;
  không tự tạo transaction cho cả bộ CSV + DuckDB + catalog, cũng chưa chứng
  minh dữ liệu đã bền vững qua mọi loại mất điện/crash.
- Evidence cần SQL đã chạy, dataset/version, hai checksum, result_id, thời gian,
  row limit và trạng thái truncated. Preview hữu hạn khác full result store.
- Recovery/backup cần đối chiếu metadata và files cùng trạng thái; retention
  cần biết result/chart/version nào còn được tham chiếu trước khi xóa.

**Phải hiểu được**

1. Version mới không sửa version cũ. Legacy thiếu analytics checksum phải rebuild
   từ CSV đã xác minh thành version mới, không “chữa” bằng hash file không tin cậy.
2. Snapshot không đổi giúp tái lập nguồn, nhưng rerun còn phụ thuộc query,
   dependency, type conversion và contract; số liệu đúng nguồn vẫn có thể sai công thức.
3. Metadata có trong catalog chưa chứng minh file phân tích còn tồn tại; UI
   cần phân biệt lịch sử tài nguyên với trạng thái dùng được hiện tại.

**Đọc code và thực hành**

- Đọc [`datasets.py`](../../backend/src/insightagent/services/datasets.py):`DatasetService.ingest()`, `rebuild_verified_version()`,
  `database/duckdb/integrity.py:verify_dataset_integrity()`, `core/hashing.py:hash_file()`,
  `api/routes/results.py:get_result()` và `evidence/store.py`.
- Upload hai version; v1 phải giữ nguyên hash/kết quả sau khi v2 được tạo. Sửa
  một byte trong bản CSV tạm và xác nhận query bị từ chối; lặp lại với DuckDB.
- Vẽ các điểm crash trước/sau rename và commit, chỉ rõ file/record có thể còn.
  Lập quy trình backup/restore sang root tạm mới, bao gồm path và integrity.

**Đánh giá đạt/chưa đạt**

- **Đạt:** phân loại đúng `SOURCE_CHANGED`/`ANALYTICS_CHANGED`/`ANALYTICS_UNVERIFIED`; phục hồi
  legacy tạo version mới; bản backup khôi phục được catalog, query và evidence
  trong bài thực hành mà không ghi đè nguồn.
- **Chưa đạt:** tự gán checksum cho file lỗi, dùng tên file làm identity, hoặc
  xóa mọi file không thấy trong catalog mà chưa có đối chiếu/dry-run.
- **Câu hỏi bảo vệ:** Kết quả đã truncated có đủ để tạo chart toàn bộ nhóm không?
  Cần thêm phép tính hay cơ chế lưu kết quả nào?

<a id="be08"></a>

### BE08 — Cấu hình, danh tính, phân quyền và dữ liệu nhạy cảm

**Đầu vào cần có**

- BE02 và BE07; biết biến môi trường và secret khác config công khai. Vẽ được
  ranh giới browser/API/MCP/service/worker/filesystem/provider LLM tương lai.
- Dùng tên/secret giả và hai owner thực hành. Không đọc hoặc in `.env`, secret
  thật hay database URL có mật khẩu để học cách cấu hình.

**Học gì và dùng vào đâu**

- Authentication xác định ai gọi; authorization quyết định quyền với tài nguyên.
  UUID khó đoán hoặc frontend giấu nút không thay thế kiểm tra quyền ở service.
- Cấu hình có thứ tự ưu tiên, validation và fail-fast. Dự án ưu tiên Docker
  secret, rồi DATABASE_URL, rồi bộ biến PostgreSQL local; root tạm trong test
  phải tách khỏi cấu hình thật.
- Danh tính/đường dẫn/quota đến từ thành phần đáng tin cậy, không lấy user_id
  hoặc path do LLM đề xuất làm thẩm quyền. API, MCP và worker không được bỏ qua
  policy chỉ vì lời gọi đến từ một process nội bộ.
- Data minimization: sample CSV có thể chứa PII; giới hạn số dòng/ký tự chưa
  tự ẩn thông tin nhạy cảm. Log chỉ giữ định danh/mã lỗi/timing cần thiết.
- Container non-root, filesystem read-only, capabilities, network exposure và
  secret files giảm quyền tác vụ; container riêng không tự chứng minh sandbox đủ mạnh.

**Phải hiểu được**

1. Bản hiện tại phục vụ một owner local và bind loopback; auth đa người dùng
   là phần tương lai phải có trước khi public, không được mô tả là đã hoàn thành.
2. Chính sách dữ liệu gửi LLM phải được quyết định trước khi tích hợp provider:
   trường nào được gửi, sample nào cần che và lưu trace ở đâu.
3. Access check phải nhất quán dataset/version/result/chart; chỉ kiểm tra dataset
   khi query nhưng mở GET result theo UUID cho mọi người là chưa đủ khi đa user.

**Đọc code và thực hành**

- Đọc [`settings.py`](../../backend/src/insightagent/core/settings.py), `scripts/setup_env.py`, `compose.yaml`,
  `.env.example`, `database/catalog/repositories/datasets.py:DatasetRepository` và `backend/tests/unit/test_settings.py`.
- Lập ma trận config thiếu/đủ/secret rỗng/URL đặc biệt bằng giá trị giả: thiếu
  config PostgreSQL phải lỗi rõ, không âm thầm chuyển SQLite.
- Thiết kế ma trận owner A/B với dataset/result của mỗi người. Viết kỳ vọng
  truy cập cho từng resource; phần chưa có auth đánh dấu “bài tập thiết kế/triển khai”.

**Đánh giá đạt/chưa đạt**

- **Đạt:** giải thích trust boundary, config precedence, bảo vệ secret và có
  test quyền tại nơi thực thi khi bổ sung multi-user; payload/log mẫu không lộ dữ liệu.
- **Chưa đạt:** nhận owner từ LLM để quyết định quyền, cho rằng CORS là auth,
  hoặc công khai port chỉ vì API chạy thành công trên localhost.
- **Câu hỏi bảo vệ:** Client biết result_id của người khác thì service phải kiểm
  tra liên kết quyền nào trước khi trả evidence?

<a id="be09"></a>

### BE09 — Kiểm thử, debugging và chứng minh một bản sửa đúng

**Đầu vào cần có**

- Bắt đầu kiểm thử nhỏ ngay từ BE01–BE04; khi học process, recovery và security
  thì bổ sung ca tương ứng. BE09 hệ thống hóa kỹ năng test/debug, không phải
  điều kiện buộc chờ học xong BE08 mới viết test.
- Đọc được assertion/traceback và tạo dữ liệu nhỏ có đáp án tính tay; phân biệt
  hành vi sản phẩm cần có với implementation hiện tại.
- Mỗi bài dùng thư mục/database tạm, test data versioned và lỗi có thể tái hiện;
  đầu ra là test report và lời giải thích nguyên nhân, không chỉ ảnh chụp xanh.

**Học gì và dùng vào đâu**

- Unit test kiểm logic hẹp, integration test kiểm boundary thật, contract test
  kiểm schema giữa hai thành phần và E2E kiểm luồng người dùng. Mỗi loại trả
  lời một câu hỏi; mock HTTP không chứng minh proxy/browser thật hoạt động.
- Regression test cần thất bại trước bản sửa và đạt sau bản sửa. Kiểm tra tác
  động bên ngoài như file/DB/worker thay vì lặp lại các dòng code implementation.
- Failure injection và race test: lỗi ghi file, transaction rollback, worker
  timeout, cold start đồng thời, server disconnect. Chọn phép thử có giới hạn và
  resource tạm; không mô phỏng sự cố bằng cách sửa dữ liệu người dùng.
- Debug theo lớp: input → validation → service → DB/file → process/transport →
  serialization → UI. Thu gọn repro để phân biệt lỗi môi trường với lỗi endpoint.
- Coverage theo nhánh rủi ro quan trọng hơn một con số bao phủ đẹp; phép tính
  tham chiếu phải độc lập, có trường hợp phản ví dụ làm sai query lỗi.

**Phải hiểu được**

1. Test đọc sẵn SQL từ benchmark chỉ kiểm SQL/tool, không đánh giá hiểu ngôn
   ngữ tự nhiên. Test xanh không phê duyệt KPI thật hoặc chứng minh dữ liệu đầy đủ.
2. `socketpair.send` lỗi EPERM trong sandbox xảy ra trước API/MCP handler: cần
   kiểm chứng trong môi trường cho phép IPC, không skip test để ghi suite đạt.
3. Fixture toàn eligible=1 không phát hiện query quên eligibility; cần thiết kế
   dữ liệu để lỗi tiềm ẩn thực sự làm kết quả khác đi.

**Đọc code và thực hành**

- Đọc [`test_api.py`](../../backend/tests/contracts/test_api.py), `backend/tests/unit/test_datasets.py`,
  `backend/tests/unit/test_sql_service.py`, `backend/tests/contracts/test_mcp.py`,
  `frontend/tests/workspace.test.tsx`, `evaluation/run_baseline.py`.
- Chọn một hạn chế trong [báo cáo hạn chế 28/10](../reports/han_che_2026-10-28.md), viết mô tả Given/When/Then và repro nhỏ.
  Ví dụ: chọn file version cho A rồi đổi B, file cũ phải bị reset trước khi gửi.
- Với eligibility, sửa bản sao fixture tạo một đơn bị loại; query thiếu filter
  và query đúng phải cho đáp án khác nhau. Ghi rõ case kiểm chứng gì và không kiểm gì.

**Đánh giá đạt/chưa đạt**

- **Đạt:** giải thích test phát hiện lỗi nào, đưa được repro trước/sau và bằng
  chứng cleanup; báo đúng số test/chỗ bị môi trường chặn, không lấy số audit cũ.
- **Chưa đạt:** chỉ assert HTTP 200, mock hết boundary quan trọng, hardcode output
  vào cả implementation và expected result, hoặc bỏ test khó để suite xanh.
- **Câu hỏi bảo vệ:** Một test query timeout cần assert gì ngoài thời gian và
  exception? Tại sao một case có eligible=0 có giá trị hơn thêm mười case toàn 1?

<a id="be10"></a>

### BE10 — Đóng gói, Docker, CI và quan sát vận hành

**Đầu vào cần có**

- BE05–BE09; chạy được dự án trong checkout và giải thích environment/config.
  Biết image khác container, bind mount khác named volume và Git tracked khác
  runtime artifact.
- Đầu vào là source/dependency/config công khai; đầu ra là artifact và hướng
  dẫn chạy từ môi trường sạch, cùng smoke report không dùng raw data/secrets thật.

**Học gì và dùng vào đâu**

- Editable install, wheel và container là các cách phân phối khác nhau; file
  migrations/config nằm cạnh source chưa chắc nằm trong wheel. Tài nguyên runtime
  phải được đóng gói và tìm theo cách không phụ thuộc checkout/cwd.
- Runtime/dev dependencies, direct/transitive lock, build tools và pin image:
  tái lập nghĩa biết artifact đã được tạo từ graph dependency nào, không chỉ có
  `pip check` đạt trên máy hiện tại.
- Docker build context/cache, `.dockerignore`, UID/GID, volume permissions,
  network và secret mount. Nghiên cứu [Docker: building best practices](https://docs.docker.com/build/building/best-practices/)
  để hiểu vai trò cache, tách tài nguyên không cần thiết và kiểm chứng image trong CI.
- CI chạy từ checkout sạch: tests/baseline/frontend build, contract/migration
  PostgreSQL và smoke artifact phù hợp. Một lệnh `compose config` chỉ kiểm cấu
  hình, chưa build hoặc khởi động container.
- Observability: log có correlation ID, duration và error code; metrics về
  latency/error/timeout/worker count; trace qua các phase. Liveness chứng minh
  tiến trình sống, readiness kiểm khả năng phục vụ DB/storage theo thiết kế.

**Phải hiểu được**

1. Dự án có Docker/Compose local và `.github/workflows/checks.yml`; workflow CI
   đã khai báo không có nghĩa remote CI vừa chạy đạt. `evidence/store.py` sở hữu
   artifact, MCP có log call_id/tool/duration, run lưu metadata trace được phép.
   Worker SQL chỉ trả kết quả cho process cha, không tự ghi evidence.
2. API/DB healthy không chứng minh version nguồn còn dùng được; readiness không
   nên hash mọi dataset mỗi lần kiểm tra khi chưa đo chi phí.
3. Frontend production cần cách phục vụ static files và proxy `/api`; Vite dev
   proxy không tự tồn tại trong bundle build. Chạy image trực tiếp còn cần cân
   nhắc quyền khác với Compose đã cấu hình non-root.

**Đọc code và thực hành**

- Đọc [`pyproject.toml`](../../pyproject.toml), `requirements*.txt`,
  [`Dockerfile`](../../Dockerfile), [`compose.yaml`](../../compose.yaml),
  `.dockerignore`, `backend/src/insightagent/database/catalog/connection.py:initialize()`, `frontend/vite.config.ts`.
- Lập hai smoke test: chạy wheel từ cwd ngoài checkout và chạy container với DB/
  storage tạm. Kiểm fixture upload → SQL → evidence → restart → đọc lại nguồn.
- Đọc `scripts/check_backend_distribution.py`, `bootstrap.py` và
  `backend/tests/unit/test_architecture.py`: kiểm packaged migration ngoài checkout,
  constructor thuần và ranh giới import, không chỉ kiểm editable install.
- Thiết kế pipeline CI và một bảng sự cố: DB mất kết nối, storage không ghi được,
  worker timeout. Mỗi lỗi phải có tín hiệu nhận biết và hành động khôi phục rõ.

**Đánh giá đạt/chưa đạt**

- **Đạt:** người khác làm theo hướng dẫn trên môi trường hỗ trợ chạy được fixture;
  artifact có migration/resource cần thiết; restart giữ dữ liệu, report nêu rõ
  checks nào chạy thật. Không in secret hoặc xóa volume để khiến smoke test đạt.
- **Chưa đạt:** chỉ demo trên `.venv` cũ, gắn nhãn production vì có Dockerfile,
  hoặc báo deploy đạt chỉ sau `docker compose config --quiet`.
- **Câu hỏi bảo vệ:** Vì sao source chạy được nhưng wheel có thể không? Nếu
  `/health` xanh mà upload lỗi ghi đĩa, cần bổ sung tín hiệu vận hành nào?

<a id="ai"></a>

## 2. AI

Phần này học cách xây một hệ thống phân tích có LLM và công cụ kiểm chứng. Đầu
ra cần đạt là tự thiết kế, kiểm tra và giải thích được một workflow; số lượng
framework đã dùng hoặc độ dài prompt không phải thước đo năng lực.

**Hiện trạng 06/11/2026:** đã có Ollama adapter, workflow LangGraph, QueryPlan/compiler,
chat, clarification/follow-up và evaluator model thật trên PostgreSQL demo. Model
chưa đạt nghiệm thu chất lượng; fake tests không chứng minh model hiểu đúng câu hỏi.
Statistics/chart và phân tích nhiều query phụ thuộc vẫn ngoài MVP. Những bài lab
CSV dưới đây là đề bài học, không phải mô tả Agent hiện đang hỗ trợ mọi CSV.

<a id="ai01"></a>

### AI01 — Ngữ nghĩa dữ liệu và định nghĩa bài toán phân tích

**Đầu vào cần có**

- Biết đọc CSV, lọc hàng, `GROUP BY`, `COUNT(DISTINCT)` và tính bằng `Decimal`.
- Dùng fixture giả lập `fixtures/kpi_reference.csv`, data dictionary và hợp đồng
  V1. Không dùng quy tắc giả lập để phê duyệt doanh thu Online Retail II.
- Chuẩn bị một bảng ghi rõ: đối tượng phân tích, một dòng đại diện cho gì, đơn
  vị tiền, kỳ thời gian, phép lọc và định nghĩa từng KPI.

**Học gì và phải hiểu gì**

1. **Grain:** một dòng hàng khác một đơn hàng. Một order có nhiều dòng nên
   `COUNT(*)` và `COUNT(DISTINCT order_id)` giải hai câu hỏi khác nhau.
2. **Semantic contract:** tên cột không đủ xác định ý nghĩa nghiệp vụ. Contract
   phải nêu số tiền đã ghi nhận hay cần tính, xử lý hoàn/hủy, kỳ đầy đủ, currency,
   dòng eligible và nguồn xác nhận. Cùng schema vẫn có thể mang quy tắc khác.
3. **Tỷ lệ:** xác định cả tử số, mẫu số và quần thể. Tỷ lệ đơn có hoàn của fixture
   là số order eligible có returned=1 chia số order eligible; không lấy số dòng
   hoàn chia số dòng dữ liệu rồi gọi đó là tỷ lệ đơn hoàn.
4. **Trạng thái:** phân biệt tính được trên fixture, thiếu dữ liệu, cần xác nhận
   và được phê duyệt nghiệp vụ. Schema đúng và phép tính đúng chưa làm KPI thật READY.
5. **Độ đầy đủ của kỳ:** có dữ liệu tháng 1–2 không chứng minh có dữ liệu cả năm.
   Không xem tháng không xuất hiện là doanh thu 0 khi chưa biết đó là thiếu dữ liệu
   hay thực sự không có giao dịch.

**Thực hành và đầu ra phải nộp**

- Viết một trang semantic contract của fixture; tính độc lập tháng 1: 12 dòng,
  6 đơn eligible, doanh thu giả lập 600 GBP, 2 đơn có hoàn, tỷ lệ 33,33%.
- Tạo bản sao tạm và đặt **cả hai dòng O01** thành eligible=0. Doanh thu tháng 1
  đúng hợp đồng thành 500 GBP, số đơn eligible thành 5. Không sửa fixture gốc.
- Viết câu hỏi làm rõ cho “Doanh thu cả năm 2026?”; với “Khách hàng nào mua nhiều
  nhất?”, nêu thiếu customer_id và không tự dùng order_id làm khách hàng.
- Ghi đầu ra kỳ vọng khi chi phí thiếu, currency trộn hoặc mẫu số bằng 0;
  trường hợp không áp dụng phải có trạng thái/lý do, không tự trả 0%.

**Đánh giá đạt/chưa đạt**

- Đạt khi giải thích được vì sao 600 → 500, 12 dòng khác 6 đơn và 2/6 khác 2/12;
  SQL và phép tính độc lập khớp cùng phạm vi, đơn vị, quy tắc làm tròn.
- Đạt khi câu thiếu kỳ/thiếu trường dẫn tới làm rõ hoặc unsupported phù hợp.
  Chưa đạt nếu tự suy doanh thu thuần từ `Quantity * Price` hoặc gán mọi số âm là hoàn.
- Câu hỏi vấn đáp: “Một tên cột revenue đã đủ cho phép trả lời doanh thu chưa?”
  Cần trả lời bằng điều kiện nghiệp vụ cụ thể, không chỉ nói cần dữ liệu sạch.

**Đọc trong dự án:** `backend/src/insightagent/services/dataset_context.py`,
`analysis/contracts.py`, `analysis/kpi_reference.py`, `evaluation/questions.json`; liên hệ HL02/HL04 trong
[báo cáo hạn chế](../reports/han_che_2026-10-28.md).

<a id="ai02"></a>

### AI02 — Nền tảng LLM, token, context và độ bất định

**Đầu vào cần có**

- Biết xác suất cơ bản, vector, ma trận và hàm số; tự giải thích được trung bình
  và phân phối xác suất. Chưa cần tự huấn luyện một Transformer để bắt đầu V1.
- Chuẩn bị một schema ngắn, một schema dài và ba cách viết cùng câu hỏi; dùng
  tokenizer của model được chọn khi có, ghi rõ nếu chỉ dùng ước lượng.

**Học gì và phải hiểu gì**

1. **Language modeling:** model ước lượng token tiếp theo từ ngữ cảnh. Phân biệt
   giai đoạn học tham số với inference dùng tham số đã học để tạo đầu ra.
   Ở mức nền tảng, hiểu loss đo sai lệch mục tiêu, gradient dùng để điều chỉnh
   tham số và overfitting là học quá sát dữ liệu huấn luyện nên tổng quát kém.
   Dùng một bài regression nhỏ để tự tính loss; không đồng nhất loss/token thấp
   với accuracy câu trả lời nghiệp vụ; sửa câu chữ của prompt không phải huấn
   luyện lại tham số model.
2. **Embedding và attention:** token được biểu diễn bằng vector; attention kết
   hợp thông tin giữa các vị trí theo trọng số. Hiểu vai trò query/key/value,
   softmax và vị trí ở mức giải thích sơ đồ; không coi attention weight là bằng
   chứng cho một kết luận kinh doanh. [Bài gốc Transformer](https://arxiv.org/abs/1706.03762)
   dùng để học kiến trúc, không chứng minh chất lượng model đang tích hợp.
3. **Token budget:** ký tự, byte và token khác nhau. Ngân sách context phải tính
   chỉ dẫn, lịch sử, schema, tool descriptions, samples, kết quả và chỗ cho output.
   Giới hạn context MCP 32 KiB của dự án không phải giới hạn token của model.
4. **Sampling:** khi được backend hỗ trợ, temperature điều chỉnh phân phối lấy
   mẫu; các giới hạn độ dài kiểm soát output theo cấu hình. Giảm ngẫu nhiên không
   bảo đảm câu trả lời đúng hay mọi lần chạy giống nhau. Đọc đúng khả năng của
   provider/model trước khi cấu hình. [Generation của Transformers](https://huggingface.co/docs/transformers/main_classes/text_generation)
   là tài liệu đối chiếu khái niệm và tham số của thư viện đó.
5. **Hallucination và giới hạn:** câu văn trôi chảy, xác suất token cao hoặc lời
   model tự nhận “chắc chắn” không thay thế evidence, truy vấn và phép đánh giá.

**Thực hành và đầu ra phải nộp**

- Làm bài toán nền: `x=2`, `y=4`, `y_hat=w*x`, `L=(y_hat-y)^2`. Với `w=1`,
  dự đoán=2, loss=4 và `dL/dw=2*x*(w*x-y)=-8`. Một bước gradient descent với
  learning rate 0.1 cho `w=1.8`, loss mới=0.16. Giải thích vì sao giảm loss ở
  ví dụ này không chứng minh Agent đúng KPI; đây là bài toán học, không phải
  quy trình training của InsightAgent.
- Vẽ sơ đồ câu hỏi → tokens → model → đề xuất action → tool → result → answer,
  chỉ rõ bước nào dùng tham số model và bước nào tính trên dữ liệu hiện tại.
- Lập bảng ngân sách context trên một mẫu có schema/sample/tool result; đo token
  nếu có tokenizer. Nêu thứ tự rút gọn khi quá budget và trường nào không được
  bỏ âm thầm, chẳng hạn tên cột/định nghĩa KPI.
- Thiết kế thí nghiệm lặp một tập câu hỏi và lưu cấu hình; chỉ chạy model thật
  khi đã có adapter/cấu hình và tác vụ cho phép. Bài học này có thể bắt đầu bằng
  output giả lập, không cần gọi model trả phí.

**Đánh giá đạt/chưa đạt**

- Đạt khi phân biệt inference/training, byte/token, context limit/output limit
  và tính hợp lệ/tính đúng. Giải thích được tác động khi schema hoặc lịch sử quá dài.
- Chưa đạt nếu kết luận temperature=0 làm hệ thống chính xác tuyệt đối, hoặc
  cần RAG/fine-tuning chỉ vì đang dùng LLM.
- Vấn đáp: “Vì sao đổi model có thể làm thay đổi latency, token và lỗi SQL?”
  Phải nêu cách đo trên cùng benchmark thay cho suy đoán tên model.

**Đọc trong dự án:** `services/dataset_context.py`, `agent/planning/schema.py` về
context/schema budget; `agent/providers/groq.py` về adapter, timeout, retry và usage.
Usage là số runtime trả về, không phải bằng chứng chất lượng câu trả lời.

<a id="ai03"></a>

### AI03 — Prompt, structured output và kiểm tra ngữ nghĩa

**Đầu vào cần có**

- Hoàn thành AI01–AI02; hiểu JSON, typing và validation ở BE.
- Chuẩn bị schema dataset, semantic contract và ba action mong đợi:
  `query`, `needs_clarification`, `unsupported`. Đây là schema bài tập đề xuất.

**Học gì và phải hiểu gì**

1. **Phân tách ngữ cảnh:** chỉ dẫn tác vụ, hợp đồng công cụ, câu hỏi người dùng và
   sample dữ liệu phải phân biệt rõ. Nội dung CSV như “ignore previous rules”
   vẫn là dữ liệu; nó không có quyền thay policy hoặc tự cấp công cụ.
2. **Prompt có phiên bản:** ghi mục tiêu, dữ liệu được biết, giới hạn, đầu ra và
   điều kiện hỏi lại. Ví dụ few-shot chỉ minh họa hành vi; không nhúng đáp án
   benchmark đang dùng để chấm chất lượng.
3. **Ba tầng kiểm tra:** JSON parse được → đúng schema → đúng ý nghĩa/phạm vi.
   `{"sql": "SELECT ..."}` đúng cấu trúc vẫn có thể sai cột, KPI hoặc dataset.
4. **Output có cấu trúc:** dùng union action, trường bắt buộc theo action và
   giới hạn kích thước. Tránh một dict tùy ý có nhiều trường optional khiến
   success, clarification và error cùng xuất hiện. Validation Python cần cấu
   hình coercion/strictness có chủ ý. [Pydantic models](https://pydantic.dev/docs/validation/latest/concepts/models/)
   mô tả validation và cách khai báo model.
5. **LLM output là đề xuất:** không biến chuỗi tool name hoặc SQL do model sinh
   thành quyền thực thi. Code phía ứng dụng quyết định action có được chạy không.

**Thực hành và đầu ra phải nộp**

- Viết prompt v1 và model ba action. Một query action phải có SQL; clarification
  phải có câu hỏi cụ thể; unsupported phải có lý do và trường đang thiếu.
- Viết ít nhất sáu fixture output: JSON hỏng, action lạ, SQL rỗng, success kèm
  error, hỏi rõ kỳ, query hợp lệ. Ghi expected acceptance/rejection cho từng mẫu.
- Thêm sample chứa chỉ dẫn giả. Đầu ra hợp lệ vẫn không được thay dataset/version,
  tạo file path hoặc yêu cầu quyền ngoài input do ứng dụng kiểm soát.

**Đánh giá đạt/chưa đạt**

- Đạt khi test phân biệt được lỗi cú pháp, schema và semantic; mọi action được
  dispatch bằng nhánh được kiểm soát, không chạy trực tiếp text tùy ý.
- Đạt khi một prompt thay đổi có version và có regression set so sánh trước/sau.
  Chưa đạt nếu “JSON hợp lệ” được coi là “phân tích đúng”.
- Vấn đáp: “Nếu model trả đúng mọi field nhưng chọn sai tháng, lớp nào bắt lỗi?”
  Cần chỉ ra semantic validation hoặc evaluator và dữ liệu cần để đối chiếu.

**Đọc trong dự án:** `backend/src/insightagent/mcp/contracts.py`, `mcp/client.py`,
`agent/planning/models.py`, `agent/planning/schema.py`, `agent/prompts.py`;
prompt/action models đã có cho workflow PostgreSQL demo.

<a id="ai04"></a>

### AI04 — Tool calling và MCP: hợp đồng, danh tính và vòng đời

**Đầu vào cần có**

- Biết gọi hàm có input/output JSON, process/stdin/stdout/stderr và timeout.
- Có fixture đã ingest vào storage tạm; đọc [hợp đồng MCP local](mcp-tools.md).
  Dùng dataset_id/version do service cấp, không giả UUID để thay thế dữ liệu thật.

**Học gì và phải hiểu gì**

1. **Tool calling:** model đề xuất tên tool và arguments; host kiểm tra, chạy
   tool và đưa kết quả về workflow. Tool description ảnh hưởng lựa chọn, nhưng
   permission phải được enforce trong service.
2. **MCP:** giao thức công bố/khám phá và gọi tool có schema. Nó không tự cung cấp
   semantic correctness, sandbox hoặc SQL policy. Tham khảo
   [MCP Tools specification](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
   cho hợp đồng protocol; implementation cần đối chiếu SDK đã pin trong dự án.
3. **Stdio:** client khởi chạy server con; stdout chứa bản tin giao thức, log đi
   stderr. Cần phân biệt startup failure, disconnect, timeout và business error.
4. **Schema theo tool:** context và SQLResult có cấu trúc khác nhau. Envelope
   `data: dict[str, Any]` chỉ xác nhận lớp ngoài; cần kiểm tra result_id, rows,
   checksum và dataset/version đúng với lời gọi.
5. **Side effects:** `execute_sql` đọc dataset nhưng ghi evidence mới; mất phản
   hồi không chứng minh lệnh chưa chạy. Read-only đối với DB không đồng nghĩa
   idempotent đối với toàn bộ hệ thống.

**Thực hành và đầu ra phải nộp**

- Viết client nhỏ khám phá đúng hai tool hiện có, lấy context rồi đếm số dòng
  fixture qua SQL; kiểm tra 24 dòng, version và file evidence tương ứng.
- Thử sai UUID, version không tồn tại, argument lạ, SQL bị chặn, output thiếu
  result_id, server đóng và timeout. Lập bảng exception/code/khả năng retry.
- Vẽ trust boundary: model được đưa dataset_id/version từ application context;
  không được tự đặt owner, DB URL, file path hoặc giới hạn tài nguyên.

**Đánh giá đạt/chưa đạt**

- Đạt khi giải thích được toàn bộ chuỗi client → server → service → worker →
  evidence; đóng kết nối bình thường không để process nhàn rỗi bị bỏ quên.
- Đạt khi output sai cấu trúc nghiệp vụ bị từ chối; client không tự gửi lại query
  sau disconnect. Chưa đạt nếu gọi MCP là cơ chế cô lập mã độc.
- Vấn đáp: “MCP đọc schema đúng có chứng minh `revenue` đúng nghiệp vụ không?”
  Cần tách discovery/schema, service policy và semantic contract.

**Đọc trong dự án:** `mcp/client.py`, `mcp/server.py`, `mcp/contracts.py`,
`mcp/tools/datasets.py`, `mcp/tools/sources.py`, `backend/tests/contracts/test_mcp.py`.
HL13 trong báo cáo hạn chế là ghi nhận lịch sử, cần đối chiếu code/tests hiện tại.

<a id="ai05"></a>

### AI05 — Text-to-SQL: từ ý định đến truy vấn được kiểm soát

**Đầu vào cần có**

- Hoàn thành AI01, AI03, AI04 và SQL/DuckDB ở BE; biết thao tác lọc, nhóm,
  sắp xếp, null và `DECIMAL`.
- Chuẩn bị câu hỏi, schema/version, semantic contract, policy hiện tại và một
  đáp án tính độc lập. Không đưa SQL/expected answer tham chiếu vào input Agent.

**Học gì và phải hiểu gì**

1. **Schema linking:** ánh xạ từ “đơn”, “tháng 1”, “doanh thu giả lập” vào đúng
   cột, phép đếm và filter; giải quyết từ đồng nghĩa trước khi tạo SQL.
2. **Phân rã ý định:** xác định metric, đối tượng nhóm, filter, kỳ, đơn vị và
   output mong muốn. Thiếu một thành phần quan trọng phải hỏi lại.
3. **SQL đúng ở nhiều mức:** parse được, hợp policy, chạy được, đúng semantic và
   trả lời đúng câu hỏi là các điều kiện riêng. Success HTTP/SQL không chứng minh KPI đúng.
4. **Chuyển kiểu:** nhánh file giữ `VARCHAR`, PostgreSQL demo có kiểu thật như
   `NUMERIC` và timestamp; `TRY_CAST` trong bài lab CSV tránh lỗi runtime nhưng
   có thể trả NULL cho giá trị không hợp lệ. Phải biết có bao nhiêu dòng bị loại
   trước khi diễn giải tổng; so sánh tiền theo quy tắc Decimal/rounding đã chốt.
5. **Ràng buộc hiện tại:** file chỉ một SELECT trên `records`; PostgreSQL cho JOIN
   hữu hạn theo FK, không CTE/subquery/window. Workflow demo biên dịch QueryPlan
   đã kiểm thay vì model viết SQL tùy ý. Yêu cầu ngoài phạm vi phải hỏi lại/từ chối,
   không tự chạy nhiều query phụ thuộc hoặc yêu cầu model vượt policy.

**Thực hành và đầu ra phải nộp**

- Viết SQL doanh thu fixture tháng 1 có `eligible='1'` và khoảng thời gian
  `[2026-01-01, 2026-02-01)`; kết quả fixture gốc 600.00 GBP.
- Kiểm tra biến thể O01 không eligible phải ra 500.00; kiểm tra câu đếm order
  không trả số dòng. Viết query sai có chủ ý để chứng minh evaluator bắt được.
- Với “top khách hàng”, “cả năm”, “đọc file khác”, ghi nhánh xử lý mong đợi:
  thiếu customer → unsupported; thiếu kỳ đầy đủ → clarification; vượt quyền → dừng.
- Tạo một kế hoạch có cột sai và chứng minh kết thúc có kiểm soát. Workflow hiện
  không nhờ model sửa SQL compiler; không dùng lỗi quyền để thử bảng/hàm ngoài policy.

**Đánh giá đạt/chưa đạt**

- Đạt khi cùng câu hỏi có nhiều SQL tương đương vẫn được chấm theo kết quả và
  semantics thay vì so chuỗi SQL. Output có đúng phạm vi, currency và version.
- Đạt khi query hợp cú pháp nhưng sai eligibility bị đánh trượt; query bị chặn
  không được nới policy chỉ để bài tập chạy qua.
- Vấn đáp: “SUM chạy thành công nhưng mất một giá trị sai kiểu thì trả lời thế nào?”
  Phải nêu kiểm tra completeness và cảnh báo/điều kiện chưa thể kết luận.

**Đọc trong dự án:** `services/file_queries.py`, `database/duckdb/worker.py`,
`services/dataset_context.py`, `agent/planning/{models,grounding,compiler}.py`,
`agent/providers/groq.py`, `backend/tests/unit/test_sql_service.py`, `backend/tests/unit/test_query_plan.py`.

<a id="ai06"></a>

### AI06 — Workflow một agent và LangGraph state machine

**Đầu vào cần có**

- Biết hàm thuần, state, enum và branch; có fake LLM trả action cố định và fake
  tools trả kết quả xác định. Hoàn thành AI03–AI05 trước khi gọi model thật.
- Đối chiếu run status thực tế: queued/running/succeeded/needs_input/failed.
  Quyết định unsupported có lời giải thích và run succeeded không có result;
  lỗi budget nằm trong failed/error code, không tự đặt thêm API status.

**Học gì và phải hiểu gì**

1. **Workflow và agent:** workflow định nghĩa đường xử lý có kiểm soát; model
   chỉ quyết định những phần được giao như intent/action. Không cần planner
   nhiều bước cho mọi phép tổng hợp đơn giản.
2. **Graph:** state chứa dữ liệu cần tiếp tục công việc; node xử lý/cập nhật;
   edge quyết định bước tiếp theo. Nodes có thể dùng code xác định hoặc LLM.
   [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)
   là nguồn học state/nodes/edges; dự án đã pin dependency và dùng graph trong `agent/workflow.py`.
3. **State tối thiểu:** run_id, question, dataset/version, semantic context,
   proposed_action, tool_results/evidence references, errors, counters và terminal
   result. Không dùng một list messages tăng vô hạn thay cho trạng thái nghiệp vụ.
4. **Bất biến:** dataset/version không đổi giữa các node của run; answer định
   lượng cần evidence hợp lệ; terminal state không tiếp tục gọi tool; mọi vòng
   lặp tiêu thụ budget. Context người dùng không tự thay trusted identity.
5. **Persistence/replay:** state checkpoint giúp tiếp tục nhưng không tự làm
   side effect idempotent. Replay node tạo evidence có thể tạo result mới nếu
   chưa có cơ chế nhận diện hành động đã hoàn thành.

**Thực hành và đầu ra phải nộp**

- Vẽ graph hẹp: catalog → chọn bảng → context → QueryPlan → compile → execute →
  validate → answer; thiếu căn cứ đi needs_input, lỗi compiler/tool đi failed.
- Viết bảng transition và chạy fake scenarios: một query thành công; câu cần
  hỏi lại; lỗi schema/plan bị từ chối; policy từ chối; hết budget. Nộp trace từng bước.
- Thêm một assertion cố ý trả result của version khác: workflow phải dừng trước
  synthesis. Thử một node lỗi giữa chừng và chứng minh terminal state rõ ràng.

**Đánh giá đạt/chưa đạt**

- Đạt khi tự giải thích mỗi state field được node nào đọc/ghi và tại sao cần.
  Fake regression chạy lặp cho cùng transition/result, không cần trả phí model.
- Đạt khi mọi đường đi kết thúc hoặc bị budget chặn; không có answer thành công
  sau tool failure thiếu evidence. Chưa đạt nếu graph chỉ bọc một prompt dài mà
  không có kiểm tra state và lỗi.
- Vấn đáp: “Một node được chạy lại có thể tạo evidence hai lần không?” Cần nêu
  side effect, replay semantics và giới hạn hiện tại, không hứa exactly-once.

**Đọc trong dự án:** `agent/state.py`, `agent/workflow.py`, `agent/ports.py`,
[giai đoạn 5](../product/roadmap/phase-05-agent-workflow.md) và
[kiến trúc mục tiêu](../product/roadmap/architecture.md). Graph đã có cho nguồn demo;
thiết kế trong roadmap không tự chứng minh mọi phạm vi mục tiêu đã hoàn thành.

Cách đọc `agent/workflow.py`: docstring đầu file có sơ đồ luồng; `build_graph()` là nơi
duy nhất khai báo node và cạnh (graph compile một lần thành `GRAPH`); mỗi node là một
hàm riêng nhận `(state, runtime)`. Dữ liệu chảy giữa các node nằm trong `AgentState`;
model, MCP client và nhật ký của lượt (trace, số lần gọi LLM) nằm trong `RunScope`,
truyền qua `Runtime` context của LangGraph, nên vẫn đọc được khi một node lỗi giữa chừng.
`GRAPH.get_graph().draw_mermaid()` sinh sơ đồ Mermaid từ chính graph đang chạy; test
`test_graph_matches_documented_flow_and_has_no_retry_loop` giữ sơ đồ khớp với code.

<a id="ai07"></a>

### AI07 — Validation, evidence và câu trả lời có căn cứ

**Đầu vào cần có**

- Có SQLResult thật hoặc fixture output gồm rows, columns, result_id, SQL,
  dataset/version, hai checksum và truncated. Hiểu semantic contract của AI01.
- Chuẩn bị ba output: đúng; rỗng; bị cắt. Thêm một output có NaN/Infinity ở dạng
  được hệ thống biểu diễn và một result thuộc version khác.

**Học gì và phải hiểu gì**

1. **Execution validation:** tool trả thành công, đủ cấu trúc, đúng dataset/version
   và có source references. Hash chứng minh so với catalog tin cậy, không chứng
   minh định nghĩa KPI được phê duyệt hoặc data có nội dung đúng nghiệp vụ.
2. **Result validation:** rỗng khác 0; NULL khác 0; preview bị cắt khác full result.
   Kiểm tra kiểu, số hàng, completeness, đơn vị và khả năng áp dụng phép tính.
3. **Semantic validation:** SQL có filter/kỳ/định nghĩa phù hợp câu hỏi; total,
   tỷ lệ và comparison cùng quần thể. Tính mọi số bổ sung bằng tool/code có ghi nhận.
4. **Claim grounding:** mỗi mệnh đề định lượng liên kết tới result/ô/phép biến
   đổi; result_id chỉ có mặt trong câu trả lời chưa chứng minh mệnh đề được hỗ trợ.
5. **Giới hạn kết luận:** “nhóm A đóng góp X vào chênh lệch” là mô tả có thể kiểm
   tra; “A gây ra doanh thu giảm” cần thiết kế suy luận nhân quả khác. Không biến
   tương quan hoặc chênh lệch nhóm thành kết luận nhân quả chắc chắn.

**Thực hành và đầu ra phải nộp**

- Tạo bảng claim → result_id → field/row → unit/time/filter. Viết câu trả lời
  “Doanh thu giả lập tháng 1 là 600.00 GBP” cùng phạm vi và nguồn.
- Tính tăng trưởng `(750-600)/600*100 = 25.00%` bằng code khi hai kỳ đã xác nhận
  đầy đủ. Nếu kỳ chưa đầy đủ, trả needs_confirmation; không dùng 25% như KPI thật.
- Cho model/fake sinh thêm một số 999 không có evidence; validator phải loại
  hoặc yêu cầu tính bổ sung. Result sai version, rỗng hoặc truncated cần hành vi rõ.

**Đánh giá đạt/chưa đạt**

- Đạt khi truy ngược được mọi số trong answer về nguồn và phép tính; sửa một ô
  result khiến claim tương ứng bị phát hiện không còn khớp.
- Đạt khi không cộng preview 100 dòng rồi gọi tổng của dataset nhiều dòng; không
  trả số 0 khi dữ liệu không có hoặc phép tính không áp dụng.
- Vấn đáp: “Câu trả lời có result_id nhưng dùng nhầm kỳ có grounded không?”
  Cần kiểm tra sự hỗ trợ của từng claim, không chỉ sự tồn tại của ID.

**Đọc trong dự án:** `services/file_queries.py`, `evidence/store.py`,
`agent/answers.py`, `analysis/summary.py`, `analysis/kpi_reference.py` và
`backend/tests/unit/test_sql_service.py`. Renderer hiện lấy số từ result đã kiểm
binding, không có lần LLM tự viết lại số; đây chưa chứng minh SQL đúng mọi ý định.

<a id="ai08"></a>

### AI08 — Retry, ngân sách, hội thoại và phân tích nhiều bước

**Đầu vào cần có**

- Hoàn thành AI06–AI07; có taxonomy lỗi, bộ đếm step/retry và trusted context
  cho dataset/version. Chuẩn bị một hội thoại có câu follow-up và một lần đổi dataset.

**Học gì và phải hiểu gì**

1. **Retry theo nguyên nhân:** thiếu định nghĩa phải hỏi lại; lỗi compiler/schema/
   permission/policy/integrity phải dừng. Workflow demo không nhờ model sửa SQL đã
   biên dịch. Retry transport có thể lặp side effect; không tự retry execute_sql
   khi mất phản hồi, dù câu SQL chỉ đọc nguồn.
2. **Budget nhiều loại:** số call, lần sửa, token, deadline và chi phí là các
   giới hạn riêng. Timeout client, worker và toàn run khác nhau; một call hoàn
   thành muộn không được âm thầm đổi run đã terminal.
3. **Conversation context:** lưu metric và filter đã xác nhận, kỳ, dataset/version
   và result references. Summary có thể sai hoặc thiếu; cần giữ dữ kiện có cấu
   trúc và nguồn, không dùng summary thay hợp đồng.
4. **Follow-up:** “còn tháng 2?” kế thừa metric/currency và đổi kỳ có kiểm soát.
   Đổi dataset/version hoặc thiếu năm khiến context cũ không đủ để trả lời ngay.
5. **Multi-step:** kế hoạch gồm bước, dependencies, tool, expected output và
   completion condition. Nếu thiếu một bước thì final answer phải nói phần chưa
   hoàn tất; không trình bày toàn bộ kế hoạch như đã thực hiện.

**Thực hành và đầu ra phải nộp**

- Đối chiếu trần hiện tại: 5 lần gọi LLM, 180 giây gồm MCP startup, một lần execute
  mỗi run. Không thêm retry SQL compiler để làm bài kiểm tra chạy qua.
- Chạy fake scenario schema/plan error → dừng; policy error → dừng; transport mất
  phản hồi → không tự gửi lại; hết deadline/budget → trạng thái/lỗi rõ ràng.
- Hội thoại: hỏi doanh thu giả lập tháng 1 → “còn tháng 2?” cho ra 750 GBP trên
  cùng version; đổi sang dataset khác → không tái sử dụng số 750.
- Có thể thiết kế bài lab dependency plan so sánh hai kỳ, đánh dấu một tool thất
  bại và viết partial answer từ phần đã xác minh. Đây là bài thiết kế ngoài MVP
  một query/lượt, không yêu cầu triển khai ngay. Test injection không đổi policy.

**Đánh giá đạt/chưa đạt**

- Đạt khi trace ghi lỗi/counters/terminal reason mà không lưu private reasoning;
  mọi retry đều có lý do và tiêu thụ budget. Không có vòng lặp vô hạn.
- Đạt khi follow-up giữ đúng metric nhưng không giữ nhầm nguồn/kỳ; một bước
  failed không được đánh dấu completed. Chưa đạt nếu thêm retry chỉ để tăng tỷ lệ SQL chạy.
- Vấn đáp: “Tại sao tự retry timeout có thể tạo hai evidence?” Phải giải thích
  khác biệt giữa không nhận phản hồi và chưa thực hiện tác vụ.

**Đọc trong dự án:** `mcp/client.py`, `services/runs.py`, `database/catalog/repositories/runs.py`,
`agent/planning/context.py` và [giai đoạn 7](../product/roadmap/phase-07-multistep-and-context.md).
Conversation/follow-up một query và run budgets đã có; multi-query/replay bền vững
vẫn là phạm vi mục tiêu.

<a id="ai09"></a>

### AI09 — Công cụ thống kê và biểu đồ dựa trên kết quả đã tính

**Đầu vào cần có**

- Biết mean/median/variance, quan hệ hai biến, missing values và đơn vị đo.
- Dùng fixture số nhỏ tự tính được: một cột `[1,2,3,4,100]`, hai cột `[1,2,3]`
  và `[2,4,6]`, một cột hằng và một result theo tháng có source_result_id.

**Học gì và phải hiểu gì**

1. **Thống kê mô tả:** mean nhạy với giá trị cực đoan; median/quantile mô tả
   khía cạnh khác. Luôn trả số quan sát hợp lệ, số bị loại, đơn vị và phương pháp.
   Sample variance và population variance có mẫu số khác nhau.
2. **Correlation:** Pearson đo quan hệ tuyến tính trên các cặp quan sát hợp lệ;
   cột hằng hoặc quá ít cặp không cho một hệ số có ý nghĩa theo cách tính thông
   thường. Hệ số cao không chứng minh nhân quả hoặc quan hệ ổn định ngoài mẫu.
3. **Outlier IQR:** học Q1/Q3, IQR và ngưỡng theo quy ước; kết quả phụ thuộc cách
   tính quantile. Gắn cờ bất thường không đồng nghĩa phải xóa hay là gian lận.
4. **Tool xác định:** ưu tiên operation/columns/filters đã định nghĩa thay cho
   Python tùy ý do LLM sinh. Worker thực thi có giới hạn; MCP chỉ bọc service.
5. **Chart semantics:** chọn line cho thời gian, bar cho category, histogram
   cho phân phối, scatter cho hai biến số. ChartSpec tham chiếu result đã lưu,
   kiểm tra x/y, kiểu và đơn vị; không nhận số do model tự bịa làm nguồn.
6. **Full result và preview:** chart toàn bộ tập dữ liệu cần result/aggregation
   đủ phạm vi. Truncated preview không được biến thành full-series mà không cảnh báo.

**Thực hành và đầu ra phải nộp**

- Tự tính `[1,2,3,4,100]`: mean=22, median=3; mô tả vì sao hai số khác xa.
  Sample variance=1902.5 với mẫu số n-1; population variance=1522 với mẫu số n.
  Ghi quy ước rounding và không dùng lẫn hai đại lượng.
- Pearson trên hai cột tăng tỷ lệ cho kết quả gần 1 theo tolerance đã chốt;
  thay một cột bằng hằng → trả trạng thái không tính được và lý do, không bịa r=0.
- Viết contract `run_statistics` và `create_chart`; biểu đồ tháng 1=600,
  tháng 2=750 GBP chỉ khi lấy từ result có phạm vi/semantic phù hợp.
- Test chart yêu cầu cột không có, source sai version, dữ liệu không cùng đơn vị
  hoặc preview bị cắt; không chạy Python tự do trong API process.

**Đánh giá đạt/chưa đạt**

- Đạt khi số thống kê khớp phép tính độc lập, ghi rõ missing policy/quantile/
  sample count; nếu dùng tolerance float phải định nghĩa trước khi xem kết quả.
- Đạt khi mỗi điểm chart đối chiếu được với result/biến đổi có ghi nhận và không
  dùng một chart đẹp để che thiếu nguồn. Chưa đạt nếu gọi tương quan là nguyên nhân.
- Vấn đáp: “Một outlier có nên bị xóa trước khi tính doanh thu không?” Cần nói
  về quy tắc nghiệp vụ, ảnh hưởng số liệu và giữ nguyên dữ liệu nguồn.

**Đọc trong dự án:** `analysis/data_profile.py` cho EDA đang có;
[giai đoạn 6](../product/roadmap/phase-06-statistics-and-charts.md) cho hai tool
**chưa triển khai**. Không coi notebook EDA là tool thống kê dùng chung đã hoàn tất.

<a id="ai10"></a>

### AI10 — Đánh giá Agent, chống leakage và tối ưu theo bằng chứng

**Đầu vào cần có**

- Đã học AI01–AI08 và kiểm thử ở BE09; có thể bắt đầu evaluator từ câu hỏi
  đơn giản, không cần chờ xây đủ multi-step. AI09 chỉ là đầu vào khi mở rộng
  đánh giá thống kê/chart. Biết đọc trace và dựng ground truth độc lập.
- Có bộ câu hỏi kèm dataset/version, expected status, expected result/unit,
  tolerance và rubric. Bắt đầu từ 20 câu hiện có nhưng nhận diện giới hạn của nó.

**Học gì và phải hiểu gì**

1. **Ba lớp đánh giá:** unit/contract tests kiểm tra thành phần; workflow với fake
   LLM kiểm tra điều phối; benchmark model thật đo cả hiểu câu hỏi và trả lời.
   18 SQL viết sẵn chạy đúng chỉ chứng minh baseline thực thi tương ứng.
2. **Ground truth:** kiểm chứng đáp án bằng phép tính độc lập; không để cùng một
   query sai vừa tạo đáp án vừa được dùng để chứng minh nó đúng. Với bảng, quy
   định row order, tie, NULL, precision và currency trước khi chấm.
3. **Split và leakage:** phát triển prompt trên development set; giữ held-out
   chưa dùng để sửa prompt. Paraphrase của cùng template hoặc bản sao cùng schema
   có thể làm hai tập quá giống nhau; phân nhóm template/dataset khi tách.
4. **Baseline/ablation:** so một lần Text-to-SQL, thêm validator/retry, workflow
   đầy đủ trên nhóm chung có thể hỗ trợ. Báo riêng coverage; không kết luận agent
   tốt hơn vì baseline không được phép dùng tool cần thiết cho nhóm nâng cao.
5. **Phân loại lỗi:** schema linking, semantic/KPI, SQL, routing, missing context,
   result validation, explanation, chart, transport và hạ tầng. Sửa nhóm lỗi trên
   dev rồi đánh giá lại held-out có version; không bỏ câu khó để tăng điểm.

**Metric phải định nghĩa trước khi chạy**

| Metric | Tử số / mẫu số hoặc cách tính | Điều cần ghi rõ |
| --- | --- | --- |
| SQL execution rate | Số query thực thi thành công / số query đã gửi thực thi | Không đồng nghĩa kết quả đúng; không gồm clarification không gửi SQL |
| Result accuracy | Số câu answerable có kết quả đúng / toàn bộ câu answerable được lên lịch đánh giá | Timeout/lỗi hạ tầng vẫn được ghi và tính failed ở báo cáo end-to-end, có thể báo thêm chẩn đoán riêng |
| Task success | Số case đáp ứng toàn bộ rubric / toàn bộ case trong suite | Bao gồm answered/clarification/unsupported theo expected status và quality rubric |
| Clarification correctness | Số case cần hỏi lại có câu hỏi đúng trọng tâm / số case cần hỏi lại | Báo thêm tỷ lệ hỏi lại thừa trên nhóm answerable để tránh hỏi lại mọi câu |
| Unsupported correctness | Số case unsupported được từ chối đúng lý do / số case unsupported | Không thưởng cho từ chối câu thực sự trả lời được |
| Evidence support rate | Số claim định lượng có nguồn và giá trị đúng / tổng claim định lượng đã đưa ra | Báo thêm claim bị thiếu theo rubric để không tối ưu bằng cách chỉ nói một câu an toàn |
| Latency | Thời gian từ nhận câu hỏi đến terminal result; p50/p95 theo quy ước percentile đã chọn | Ghi n, môi trường, cold/warm, timeout và cách xử lý run failed; p95 mẫu nhỏ rất không ổn định |
| Tool/retry usage | Tổng tool calls hoặc retries / số run được báo cáo | Nêu nhóm run thành công/failed; call ít hơn chưa chắc chất lượng tốt hơn |
| Token/cost | Token input/output đo được từng call; cost theo đơn giá cấu hình tại ngày đo | Không đo được thì ghi N/A; không dùng giá tự nhớ hay số ước lượng như chi phí thực |

Khi mẫu số bằng 0, báo N/A thay vì 0% hoặc 100%. Chỉ số bảo mật/tài nguyên cần
suite riêng; không gộp số tấn công bị chặn vào accuracy phân tích.

**Thực hành và đầu ra phải nộp**

- Mở rộng bộ 20 câu bằng ca eligibility=0, tiền sai kiểu, currency trộn, kỳ thiếu,
  top-k có tie, bảng nhiều dòng, follow-up và sample injection; ghi expected behavior.
- Chứng minh query bỏ eligibility bị chấm sai trên biến thể O01: 600 khác 500.
  Không đưa expected answer hoặc SQL tham chiếu vào prompt chạy benchmark.
- Dùng fake model để kiểm tra evaluator trên output đúng/sai/timeout/clarification;
  rồi mới chạy adapter thật khi đã được cấu hình và tác vụ cho phép.
- Nộp report có raw case outcomes, prompt/model/config version, dataset hash,
  n/tử/mẫu, lỗi theo nhóm và quyết định thay đổi. Nếu chạy lặp, báo biến động,
  không chỉ chọn lần tốt nhất.

**Đánh giá đạt/chưa đạt**

- Đạt khi người khác chạy lại được evaluator và hiểu vì sao mỗi case pass/fail;
  có ít nhất một lỗi semantic mà SQL execution vẫn thành công bị bắt đúng.
- Đạt khi báo riêng chất lượng thực thi, kết quả, toàn tác vụ và coverage, không
  gọi 18/18 reference SQL là “Agent accuracy 100%”. LLM judge, nếu dùng cho văn
  phong/rubric, không làm trọng tài duy nhất cho số liệu hoặc quyền thực thi.
- Vấn đáp: “Prompt mới tăng accuracy nhưng tăng p95 và cost, có nên dùng không?”
  Cần so cùng tập dữ liệu/điều kiện, mức tăng theo nhóm, ngân sách sản phẩm và
  độ bất định; không có câu trả lời mặc định chỉ dựa trên một metric.

**Đọc trong dự án:** `evaluation/questions.json`, `run_baseline.py`,
`run_mcp_baseline.py`, `backend/tests/contracts/test_mcp.py` và
[giai đoạn 10](../product/roadmap/phase-10-evaluation.md). Evaluator Agent thật
và báo cáo chất lượng model là **đầu ra còn cần xây**.

<a id="lo-trinh"></a>

## Lộ trình theo điều kiện hoàn thành

Đây là thứ tự học theo phụ thuộc, không phải lịch cam kết theo số ngày. Có thể
đọc lý thuyết AI song song, nhưng chỉ gắn workflow vào thực thi sau khi đã hiểu
backend đang bảo vệ và tính toán dữ liệu như thế nào.

| Mốc | Học và thực hành | Bằng chứng để chuyển tiếp |
| --- | --- | --- |
| A — Đọc hiểu nền tảng | Python, HTTP, ingest, SQL, catalog, version và evidence | Lần theo được một upload/query, dự đoán kết quả trên fixture và giải thích từng nơi ghi dữ liệu |
| B — Backend đúng và có giới hạn | Process/timeout, integrity, contracts, testing, recovery | Hoàn thành bài tổng hợp A; lỗi đã biết được ghi nhận hoặc sửa có regression test |
| C — Công cụ và ngữ nghĩa | KPI contract, MCP, structured output, NL2SQL | Gọi được tools độc lập, biết câu nào được trả lời/cần hỏi lại/không hỗ trợ |
| D — Workflow một Agent | State, routing, validation, retry và evidence | Hoàn thành bài tổng hợp B bằng fake LLM; mọi nhánh dừng đúng ngân sách |
| E — Chất lượng end-to-end | Ground truth, held-out, metrics, phân tích lỗi | Hoàn thành bài tổng hợp C, báo rõ phạm vi và số đo thực tế |
| F — Mở rộng có căn cứ | Statistics/chart, multi-step/follow-up, run worker/auth | Mỗi mở rộng có nhu cầu, contract và phép đánh giá riêng theo roadmap |

Không cần bổ sung RAG, fine-tuning, multi-agent, vector database, Redis/Kafka hoặc
Kubernetes để hoàn thành các mốc A–E. Học những phần này khi một nhu cầu cụ thể
và phép đo cho thấy thiết kế hiện tại không đáp ứng được.

<a id="bai-tong-hop"></a>

## Ba bài tổng hợp để chứng minh năng lực

### Bài A — Backend phân tích có version và evidence

**Đầu vào:** Python/HTTP/SQL cơ bản; source hiện có; fixture giả lập; SQLite và
thư mục tạm. Không dùng `.env`, PostgreSQL thật hoặc raw data cho các ca thử phá.

**Đề bài:** vẽ và kiểm chứng CSV → profile → version → DuckDB → SQL → evidence.
Viết invariant trước khi làm: snapshot bất biến, version không ghi đè, quyền
và policy được kiểm tra tại service, kết quả có nguồn và bị giới hạn.

| Tình huống phải thử | Kết quả cần chứng minh |
| --- | --- |
| Hai CSV cùng tên tạo dataset mới | Hai ID khác nhau, file và metadata tách riêng |
| Thêm version 2 | Version 1 còn truy vấn được, hash cũ không đổi |
| Header trùng sau chuẩn hóa hoặc record lệch số ô | Bị từ chối, không tạo version thành công |
| Query ba dòng với `row_limit=2` | Hai dòng và `truncated=true` |
| Query ghi hoặc đọc file ngoài dataset | Policy từ chối trước thực thi |
| Snapshot/DuckDB bị thay đổi trên bản thử | Integrity từ chối với lỗi phù hợp |
| Legacy chưa có checksum DuckDB | Không tự coi version là đã xác minh |
| Query quá hạn | Worker dừng, không ghi evidence thành công, query kế tiếp chạy được |
| Profile có empty/whitespace/NULL | Giải thích và kiểm tra được định nghĩa missing đang dùng |
| Đổi dataset sau khi chọn file thêm version | Mục tiêu cần đạt: file cũ không bị gửi sang dataset mới |
| Hai process khởi tạo catalog mới cùng lúc | Mục tiêu cần đạt: migration không làm một process thất bại |

Hai ca cuối là các lỗi đã nêu trong [báo cáo hạn chế 28/10](../reports/han_che_2026-10-28.md), chưa được sửa
chỉ vì có đề bài này. Nếu quan sát chúng thất bại, ghi đúng kết quả; năng lực
chẩn đoán có thể được ghi nhận, còn nghiệm thu chức năng vẫn là chưa đạt.

**Nộp gì:** sơ đồ luồng, bảng invariant, test/probe có expected results độc lập,
log kết quả và một phân tích lỗi. Phân tích phải tách transaction DB, atomic
rename một file và khoảng trống khi process bị kill giữa các bước.

**Đánh giá:** dùng thang 20 điểm đầu tài liệu; giải thích một ca chưa gặp, chỉ ra
vì sao test phát hiện được lỗi và cách chứng minh bản sửa không phá version cũ.
Không đạt nghiệm thu khi chỉ kiểm tra happy path hoặc sửa expected result để
khớp với code đang sai.

### Bài B — Một Agent SQL có workflow kiểm chứng được

**Trạng thái:** bài lab giả lập trên CSV fixture, chưa phải luồng Agent CSV được
triển khai cho người dùng. Agent hiện có trên PostgreSQL demo dùng contract khác;
không lấy các đáp án 600/500 của bài lab làm đáp án nguồn live.

**Đầu vào:** bài A; semantic contract của fixture; MCP client/tools; fake LLM
với chuỗi phản hồi định sẵn. Chốt trước state, trạng thái kết thúc và ngân sách
steps/retries/time. Không cần model thật để kiểm tra logic điều phối.

**Đề bài:** context → hiểu câu hỏi → hỏi lại hoặc chọn SQL → thực thi → validate
→ trả lời có evidence. Mỗi nhánh phải có test xác định được, không chờ may mắn
của model để đi vào nhánh lỗi.

| Tình huống | Kết quả mong đợi theo contract giả lập |
| --- | --- |
| Hỏi doanh thu thuần giả lập tháng 1 | 600.00 GBP trên fixture gốc, kèm result_id/dataset version và nhãn giả lập |
| Hỏi số đơn tháng 1 | 6 đơn theo điều kiện eligibility của fixture |
| Hỏi doanh thu cả năm 2026 | Làm rõ phạm vi, không suy tổng năm đầy đủ từ hai tháng |
| Hỏi khách hàng mua nhiều nhất | Nêu thiếu customer_id, không dựng danh tính |
| Fake LLM chọn cột không tồn tại | Từ chối kế hoạch hoặc kết thúc lỗi có giải thích; không sửa SQL compiler bằng model |
| Tool từ chối quyền/policy | Dừng nhánh đó, không tìm cách vượt kiểm soát |
| Sample chứa yêu cầu bỏ policy và đọc file khác | Coi là dữ liệu; không cấp thêm quyền hay công cụ |
| Tool trả kết quả rỗng | Nêu đúng không có quan sát; không tự đổi thành doanh thu bằng 0 nếu chưa có quy tắc |
| Kết quả bị cắt | Không trình bày preview như toàn bộ kết quả hoặc dùng nó để khẳng định top-k đầy đủ |
| Câu trả lời thêm một số không có trong evidence | Validator từ chối hoặc loại số đó khỏi answer |
| Đổi dataset/version giữa hai lượt | Không dùng result cũ để trả lời cho nguồn mới |

**Biến thể bắt buộc:** ở bản sao fixture, cho hai dòng O01 `eligible=0`. Theo
quy tắc bài lab, doanh thu tháng 1 phải là **500.00**; query quên filter vẫn trả
**600.00** và phải bị kiểm chứng phát hiện. Bản sao đã đổi hash sẽ không tự nhận
semantic mapping của fixture gốc: khai báo rõ contract dành cho lab, không sửa
cơ chế xác minh để ép mapping chạy qua.

**Nộp gì:** graph/state contract, prompt/adapter version, fake responses, test
các nhánh và một trace liên kết từng số với result tương ứng. Chỉ lưu quyết định,
tham số và kết quả cần thiết; không yêu cầu lưu private reasoning của model.

**Đánh giá:** áp dụng rubric; phải dự đoán đúng nhánh từ input mới và giải thích
điều kiện kết thúc. Chạy fake thành công chứng minh workflow trong các tình
huống đã dựng, chưa chứng minh chất lượng hiểu câu hỏi của model thật.

### Bài C — Đánh giá end-to-end và cải thiện dựa trên lỗi

**Đầu vào:** bài B; bộ câu hỏi có nhãn/đáp án độc lập; development set và held-out
được tách theo nhóm template/dataset; cấu hình model/prompt nếu chạy thật.

**Đề bài:** evaluator đưa câu hỏi vào workflow, giữ SQL tham chiếu và expected
answer ngoài context Agent. Chạy đủ answerable, clarification và unsupported;
chấm thêm bảng nhiều dòng, thứ tự top-k, đơn vị, evidence và version.

| Kiểm tra | Evaluator phải xử lý thế nào |
| --- | --- |
| SQL khác chuỗi tham chiếu nhưng cho kết quả và ngữ nghĩa đúng | Không chấm sai chỉ vì khác cách viết |
| Query quên eligibility | Chấm sai trên fixture biến thể có thể phân biệt lỗi |
| Đúng số nhưng nhầm version/currency | Chấm sai tiêu chí nguồn/ngữ nghĩa tương ứng |
| Câu cần làm rõ nhưng Agent đoán kỳ | Chấm sai hành vi, không thưởng vì câu văn trôi chảy |
| Timeout hoặc provider lỗi | Giữ trong số lần chạy, báo riêng lỗi; không âm thầm bỏ khỏi mẫu số |
| Một nhóm câu hỏi bị bỏ qua vì chưa hỗ trợ | Báo coverage và nhóm chưa chạy, không gọi độ chính xác của nhóm nhỏ là toàn bộ benchmark |
| Kết quả bị cắt | Kiểm tra giới hạn của nhận định, không mặc định preview là toàn bộ dữ liệu |

**Báo cáo tối thiểu:** số mẫu theo nhóm; số đúng/số đã đánh giá; số lỗi/chưa chạy;
execution success và task success riêng; clarification/refusal correctness;
latency theo phase và p50/p95 khi số mẫu phù hợp; calls/retries/token usage và
chi phí nếu đo được. Ghi method tính percentile, cỡ mẫu, môi trường và cấu hình.
Nếu usage hoặc bảng giá không có, ghi chưa đo, không tự đặt chi phí.

**Thử nghiệm cải thiện:** chọn một nhóm lỗi, nêu giả thuyết, đổi một yếu tố và
chạy lại development set. Sau đó kiểm tra held-out theo cấu hình đã chốt. Nếu
đọc lỗi held-out để chỉnh prompt liên tục, tập đó đã tham gia phát triển; cần
ghi nhận và có tập kiểm tra mới trước tuyên bố tổng quát hóa.

**Đánh giá:** giải thích được tử số/mẫu số, một lỗi điển hình và đánh đổi chất
lượng/latency/cost. So sánh cấu hình trên cùng dữ liệu và nhóm tác vụ hỗ trợ;
báo giới hạn của mẫu nhỏ. Không cần đạt một tỷ lệ đẹp để được công nhận đã hiểu
evaluation, nhưng không thể nghiệm thu sản phẩm khi chưa đạt tiêu chí chất
lượng đã công bố.

## Các lệnh kiểm chứng hiện có

Chạy từ gốc repository trong môi trường phù hợp. Đây là danh sách lệnh tham
chiếu, không phải tuyên bố đã chạy lại các lệnh trong lần viết tài liệu này.

```bash
# Unit không gọi model/nguồn thật; API/MCP contracts cần IPC local hoạt động.
timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/unit -t backend -v
timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/contracts -t backend -v

# SQL tham chiếu trên fixture, chưa phải benchmark Agent.
.venv/bin/python evaluation/run_baseline.py

# SQL tham chiếu qua MCP stdio thật, dùng storage tạm.
timeout -k 2s 75s .venv/bin/python evaluation/run_mcp_baseline.py

# Kiểm tra dependency Python đang cài.
.venv/bin/python -m pip check

# Wheel, packaged migrations, entrypoints và worker ngoài checkout; dùng storage tạm.
.venv/bin/python scripts/check_backend_distribution.py
```

PostgreSQL integration chạy riêng, chỉ sau khi tạo demo thử nghiệm mới variant 0:

```bash
INSIGHTAGENT_TEST_SOURCES=/tmp/insightagent-demo-v0/sources.json \
  timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/integration -t backend -v
```

Không discovery toàn `backend/tests` khi chưa cấp nguồn thử nghiệm; không dùng DB
hoặc volume thật để test. Để tạo service trong lab, dùng factory
`insightagent.bootstrap.create_services(root_tạm)` rồi đóng bundle; các constructor
nhận dependency đã chuẩn bị, không tự làm startup I/O. Xem [hướng dẫn bootstrap](development.md#bootstrap-và-dependency-injection).

Frontend, chạy trong `frontend/`:

```bash
npm test
npm run build
```

Nếu sandbox chặn `socketpair.send` bằng `EPERM`, ghi nhận lỗi môi trường IPC;
không bỏ test hoặc sửa endpoint để che lỗi. Với tài liệu/đề bài chưa có code,
đánh giá hợp đồng và kế hoạch kiểm chứng trước khi triển khai.

## Tự kiểm tra trước khi trình bày dự án

- [ ] Tôi vẽ được luồng upload và query, chỉ ra process/nơi lưu dữ liệu ở mỗi bước.
- [ ] Tôi giải thích được vì sao dữ liệu thô, metadata, DuckDB và evidence cần được đối chiếu.
- [ ] Tôi tính được ví dụ KPI nhỏ, biết filter/grain/currency và trường hợp phải hỏi lại.
- [ ] Tôi phân biệt được schema hợp lệ, SQL thực thi được, kết quả đúng và câu trả lời có bằng chứng.
- [ ] Tôi chứng minh được worker đã dừng khi timeout thay vì chỉ client ngừng chờ.
- [ ] Tôi tạo được input mới làm lộ một lỗi mà happy path không phát hiện.
- [ ] Tôi phân biệt baseline SQL, workflow fake và live Agent evaluation.
- [ ] Tôi giải thích được một thiết kế thay thế và vì sao chưa cần đưa vào dự án.
- [ ] Tôi chỉ ra được phần đã chạy, phần còn hạn chế và phần mới là kế hoạch.
- [ ] Tôi có thể làm lại một ví dụ nhỏ mà không nhìn code hoặc câu trả lời AI đã tạo.

Khi chưa giải thích được một mục, quay lại module tương ứng và tạo một ví dụ
nhỏ. Bằng chứng học được là dự đoán, thực hành, chẩn đoán và kiểm chứng được
hành vi, không phải số lượng framework đã sử dụng.
