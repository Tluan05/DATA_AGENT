# MCP local của InsightAgent

Luồng CSV triển khai ngày 21/10/2026 dùng `mcp==2.3.0`, transport stdio, hai tool cũ.
Từ 03/11/2026, khi truyền `--sources-config`, server bổ sung `list_source_tables`,
`get_source_context`, `execute_source_sql` với schema output cụ thể. Workflow local
và chat dùng các tool mới; xem [hợp đồng live](live-database.md). Không có embeddings.

## Khởi động và kết nối

Cài dependency từ gốc repository:

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
```

Server dùng cùng cấu hình/storage với API khi không truyền `--data-root`:

```bash
.venv/bin/python -m insightagent.mcp.server
```

Đây là process giao thức, không phải giao diện nhập câu hỏi. MCP host/client cần
khởi chạy lệnh trên và giao tiếp qua stdin/stdout. Stdout chỉ chứa giao thức; log đi stderr. Để dùng SQLite
và storage cô lập, không đọc `.env` hay cấu hình PostgreSQL môi trường:

```bash
.venv/bin/python -m insightagent.mcp.server --data-root /tmp/insightagent-demo
```

Upload qua API hoặc DatasetService trước; MCP không có tool upload. Cả API và
MCP phải trỏ cùng storage/catalog nếu muốn xem cùng dataset. Ví dụ client dùng
cấu hình ứng dụng mặc định (chạy từ file Python hoặc notebook có event loop phù hợp):

```python
import asyncio
from insightagent.mcp.client import connect

async def main():
    async with connect() as client:
        args = {"dataset_id": "UUID-TỪ-UPLOAD", "version": 1}
        context = await client.call("get_dataset_context", args)
        result = await client.call("execute_sql", {
            **args,
            "sql": "SELECT COUNT(*) AS row_count FROM records",
            "row_limit": 1,
        })
        print(result["data"])

asyncio.run(main())
```

Console script `insightagent-mcp` giữ nguyên. Lệnh cũ
`python -m insightagent.mcp_server.server` vẫn chuyển tiếp vào `mcp.server:main`;
đây chỉ là launcher tương thích, không có server hoặc logic nghiệp vụ thứ hai.
`--data-root`, `--sources-config`, `--catalog-config` và `--query-timeout` giữ nguyên.

Factory API truyền storage tuyệt đối và URL catalog đã bootstrap vào client,
để MCP không tự chọn catalog khác khi cwd hoặc cấu hình SQLite tương đối khác
nhau. Client dùng env riêng của process con và flag nội bộ `--catalog-from-env`;
không đưa URL/credential vào argv, tool input, prompt hoặc trace. Dùng
`connect(root)` thông thường vẫn chỉ chọn SQLite cô lập; chỉ khi truyền
`catalog_url` tường minh hoặc `catalog_config` mới chọn catalog riêng. Catalog
SQLite in-memory không chia sẻ được giữa các process; dùng SQLite file hoặc
PostgreSQL cho API/MCP cùng catalog.

Để thử từ đầu với fixture và storage tạm tự dọn, chạy:

```bash
timeout -k 2s 75s .venv/bin/python evaluation/run_mcp_baseline.py
```

## Hợp đồng tools

| Tool | Input | Output data |
| --- | --- | --- |
| `get_dataset_context` | `dataset_id`: UUID, `version`: integer ≥ 1 | Schema VARCHAR, profile, sample, semantic context, SQL policy và hai checksum |
| `execute_sql` | Hai trường trên, `sql`: 1–4000 ký tự, `row_limit`: 1–500 (mặc định 100) | Kết quả SQL service: rows, columns, truncated, result_id, SQL, dataset/version, source/analytics SHA-256 |

SDK công bố input/output schema qua discovery. Client adapter kiểm tra input và
output; SDK kiểm tra tham số trước handler. Không có input owner, file path,
database URL hay timeout cho LLM. Timeout worker do process server cấu hình bằng
`--query-timeout`, mặc định 5 giây; timeout đọc client mặc định 25 giây.

Phản hồi nghiệp vụ có `structuredContent` và bản JSON tương đương trong text:

```json
{
  "ok": true,
  "call_id": "server-generated-uuid",
  "tool": "execute_sql",
  "duration_ms": 100.0,
  "data": {"result_id": "...", "rows": [{"row_count": 24}]},
  "error": null
}
```

Ví dụ trên rút gọn data. Khi thất bại, `isError=true`, `ok=false`, data=null và
error chứa code/message/retryable. Lỗi tham số trước handler dùng phản hồi chuẩn
SDK, có thể không có envelope; client quy đổi thành `MCPToolError`.

Client kiểm thêm đúng một trong data/error theo ok, tên tool trùng lượt gọi và
cờ `isError` nhất quán. Các validator chéo này phải chạy phía ứng dụng vì JSON
Schema không tự biểu diễn mọi ràng buộc Pydantic. Envelope mâu thuẫn trả
`INVALID_RESPONSE`, không chuyển success với data null vào Agent.

| Mã | Ý nghĩa |
| --- | --- |
| `INVALID_ARGUMENT` | Client/input schema không hợp lệ |
| `UNKNOWN_TOOL` | Tên tool không thuộc danh sách đã khám phá |
| `DATASET_NOT_FOUND` | Dataset/version không có hoặc không thuộc owner local; lỗi lập trình khác là `INTERNAL_ERROR` |
| `SOURCE_CHANGED` | CSV thiếu hoặc hash sai |
| `ANALYTICS_UNVERIFIED` | Version legacy chưa được xác minh |
| `ANALYTICS_MISSING` / `ANALYTICS_CHANGED` | DuckDB thiếu hoặc hash sai |
| `QUERY_REJECTED` | SQL vi phạm policy hoặc không chạy được; không lộ lỗi đường dẫn DuckDB |
| `QUERY_TIMEOUT` / `QUERY_WORKER_FAILED` | Worker quá hạn hoặc kết thúc lỗi |
| `CONTEXT_TOO_LARGE` | Context vượt 32 KiB |
| `RESULT_TOO_LARGE` | Payload/evidence vượt 2 MiB; không lưu kết quả thành công hoặc cắt nội dung ô |
| `RESULT_COLUMNS` | Cột kết quả trùng tên (DuckDB so không phân biệt hoa thường); cần alias tường minh |
| `RESULT_EXISTS` | Evidence cùng result_id đã tồn tại; không ghi đè artifact |
| `INTERNAL_ERROR` | Lỗi nội bộ, đối chiếu call_id |
| `INVALID_RESPONSE` | Client nhận output không đúng hợp đồng |

Ba tool nguồn live (`list_source_tables`, `get_source_context`, `execute_source_sql`) dùng
chung envelope trên với các mã riêng sau. `INVALID_ARGUMENT`, `QUERY_REJECTED`,
`QUERY_TIMEOUT`, `QUERY_WORKER_FAILED`, `CONTEXT_TOO_LARGE`, `RESULT_TOO_LARGE`,
`RESULT_COLUMNS`, `RESULT_EXISTS` và `INTERNAL_ERROR` giữ nghĩa như bảng trên, áp dụng
cho nguồn PostgreSQL.

| Mã | Ý nghĩa |
| --- | --- |
| `SOURCE_NOT_FOUND` | Nguồn không có trong cấu hình phía server hoặc không được phép |
| `SOURCE_CONFIG` | File cấu hình nguồn phía server không hợp lệ |
| `SOURCE_UNAVAILABLE` | Không kết nối được PostgreSQL hoặc không đọc được secret file |
| `SOURCE_PERMISSION` | Role đọc thiếu quyền, hoặc bảng được cấu hình không tồn tại/không được cấp quyền |
| `SOURCE_BUSY` | Nguồn đang có truy vấn khác hoặc bảng bị khóa; không tự gửi lại |
| `SOURCE_QUERY_FAILED` | PostgreSQL từ chối truy vấn vì lý do khác; không tự retry |
| `TABLE_NOT_ALLOWED` | Tập bảng yêu cầu nằm ngoài phạm vi nguồn |
| `SCHEMA_CHANGED` | `schema_revision` gửi lên không khớp schema/ngữ nghĩa hiện tại; cần lấy context mới |
| `CONTEXT_CHANGED` | Artifact context đã lưu không khớp revision |
| `SQL_SYNTAX` | SQL sai cú pháp, hoặc literal sai định dạng kiểu (ngày cần `YYYY-MM-DD`) |
| `SQL_COLUMN` | Cột thiếu hoặc mơ hồ so với context đã chọn |
| `METRIC_UNMAPPED` | Metric không có trong hợp đồng ngữ nghĩa của nguồn, hoặc nguồn chưa bật KPI (chưa ánh xạ, chưa phê duyệt, hay hợp đồng lệch `semantic_version`). Nguồn chưa bật KPI còn bị chặn mọi `SUM`/`AVG`, kể cả khi gắn nhãn `inspect` |
| `METRIC_POLICY` | SQL vi phạm guard KPI của hợp đồng (điều kiện hợp lệ, một currency, aggregate trực tiếp đúng cột, grain JOIN) |
| `SOURCE_LINEAGE` | Nguồn warehouse không đọc được lần nạp đang công bố (`meta.current_loads`); không ghi evidence thiếu nguồn gốc |
| `RESULT_TYPE` | Kết quả có kiểu cột chưa hỗ trợ serialize (vd. uuid, json, array, interval) |
| `RESULT_CHANGED` | Checksum artifact kết quả đã lưu không khớp nội dung |
| `RESULT_INVALID` | Artifact kết quả không đúng hợp đồng evidence |

Text SQL do policy trả về (DuckDB và PostgreSQL) không còn comment: text đó là text được
thực thi, nên comment trong SQL đầu vào bị bỏ khi chuẩn hóa.

Từ 25/11/2026, output của `list_source_tables` có thêm `semantics`: hợp đồng ngữ nghĩa của
nguồn, cùng nội dung với `semantics` của `get_source_context`. Agent cần hợp đồng ngay từ bước
chọn bảng (prompt và bảng gốc của metric). Guard KPI của policy PostgreSQL đọc từ hợp đồng này,
không gắn cứng tên bảng/cột của nguồn demo; xem
[quyết định kiến trúc](architecture-decisions.md).

Output của `execute_source_sql` có thêm `lineage` (có thể `null`): với nguồn warehouse
(`warehouse_lineage`), đó là lần nạp đã đọc (`load_id`, `manifest_sha256`, `published_at`); xem
[warehouse](warehouse.md#lineage-trong-evidence).

Khởi động/kết nối thất bại và tool call mất transport được client chuyển thành `MCPConnectionError`.
Không tự retry: execute_sql đọc dataset nhưng **ghi evidence mới**, vì vậy công bố
`readOnlyHint=false`, `idempotentHint=false`, `destructiveHint=false`. Mất phản hồi
không chứng minh lần chạy trước chưa thực hiện. Chưa có idempotency key.

## Ràng buộc thực thi SQL

Policy chỉ cho một `SELECT` trên `records`, tối đa 4.000 ký tự; chặn JOIN, CTE,
subquery, window, lệnh ghi và hàm ngoài allowlist. Không nới policy chỉ để query,
model hoặc test chạy qua; thay đổi policy cần hợp đồng và test tương ứng.
Cột DuckDB hiện là `VARCHAR`: ép kiểu có kiểm soát, dùng `DECIMAL` cho tiền theo
quy tắc đã xác nhận và không che dữ liệu sai kiểu.

Query/context dùng chung kiểm tra checksum CSV và DuckDB. Evidence phải truy được
`result_id`, dataset/version, SQL và hai checksum; giữ cảnh báo `truncated`.
Worker riêng giữ DuckDB read-only và tắt external access; timeout phải thu hồi
worker, không ghi evidence thành công. Xem [checksum và timeout worker](development.md#checksum-duckdb-và-timeout-worker-21102026)
để biết phạm vi deadline và cách rebuild version legacy đã xác minh nguồn.

## Semantic context và giới hạn

- Fixture được nhận diện bằng SHA-256 cố định của file đã kiểm chứng, không bằng
  tên file hoặc schema. File sửa một giá trị sẽ về `UNMAPPED`.
- Quy tắc chỉ dùng cho fixture giả lập: eligible, doanh thu/chi phí đã ghi nhận,
  order count DISTINCT, hoàn trả, AOV. Không kèm đáp án của 18 câu benchmark.
- Không có customer_id; phải hỏi rõ kỳ khi yêu cầu cả năm hoặc tăng trưởng.
- `business_approved=false` kể cả fixture: không phê duyệt KPI Online Retail II.
- Dataset khác không tự có semantic mapping. Agent sau này cần hỏi lại/đăng ký
  quy tắc được phê duyệt, không suy doanh thu thuần từ tên cột.
- Context kiểm tra integrity bằng cùng hàm với SQL. Sample tối đa 3 dòng, 128 ký
  tự/ô và được đánh dấu là dữ liệu không đáng tin, không phải chỉ dẫn cho model.
- Không đưa toàn bộ dataset hoặc đáp án benchmark vào prompt/context.
- Context data tối đa 32 KiB UTF-8; schema quá lớn trả lỗi, không âm thầm cắt tên cột.

## Kiểm chứng và giới hạn triển khai

```bash
timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/unit -t backend -v
timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/contracts -t backend -v
timeout -k 2s 75s .venv/bin/python evaluation/run_mcp_baseline.py
.venv/bin/python -m pip check
```

Integration tests khởi chạy MCP process thật: discovery/schema, 18 câu SQL, JSON
evidence, version cũ/mới, sai tham số, SQL bị cấm, owner khác, checksum sai/legacy,
context vượt ngân sách, query timeout, server bị kill và đóng process bình thường.
Nếu sandbox chặn socketpair.send, cần môi trường cho phép IPC local; test báo lỗi
môi trường thay vì treo hoặc bỏ qua.

Phạm vi local một owner. Chưa có auth đa người dùng, HTTP MCP, run lifecycle,
run_id từ Agent, cancel run, quota worker đồng thời hoặc phục hồi worker khi
server bị kill giữa query. Log có call_id/tool/dataset/version/duration/code và
result_id, không ghi CSV/SQL hay secret. Tests shutdown/kill server kiểm chứng
kết nối lúc không có query đang chạy. Hai câu hỏi làm rõ/thiếu dữ liệu vẫn chờ
đánh giá Agent, không tính là MCP đã trả lời đúng.

## Tổ chức module và bootstrap hiện tại

MCP thuộc cùng package Python với API, không phải service nghiệp vụ tách riêng:

| Module dưới `backend/src/insightagent/` | Trách nhiệm |
| --- | --- |
| `mcp/server.py` | Chọn cấu hình CLI, gọi bootstrap, đăng ký tools và mở transport stdio |
| `mcp/client.py` | Discovery, kiểm schema hai chiều, chuyển lỗi transport; không import implementation server |
| `mcp/contracts.py` | Input aliases và envelope file/live có kiểu |
| `mcp/tools/datasets.py` | Hai adapter file, gọi `services/dataset_context.py` và `services/file_queries.py` |
| `mcp/tools/sources.py` | Ba adapter PostgreSQL, gọi facade `services/source_queries.py` |
| `bootstrap.py` | Khởi tạo catalog/storage, migration và đăng ký nguồn một lần trước khi nhận tool calls |

Các constructor service không tự khởi tạo DB/storage. Script cần chuẩn bị fixture
thì dùng `create_services(Path(thư_mục_tạm))` và `bundle.datasets`, thay vì gọi
`DatasetService(root)` theo chữ ký cũ. Giữ bundle đến hết vòng đời sử dụng rồi đóng
pool; không import API hoặc gọi HTTP để lấy một service. Xem
[bootstrap và kiểm chứng wheel](development.md#bootstrap-và-dependency-injection).

## Cập nhật nguồn live và độ tin cậy 06/11/2026

Phần giới hạn triển khai phía trên mô tả đường CSV. Bản hiện tại có run/Agent và
ba tool PostgreSQL khi đăng ký nguồn: `list_source_tables`, `get_source_context`,
`execute_source_sql`. Xem [hợp đồng live](live-database.md#api-mcp-và-run).
Workflow mới biên dịch `QueryPlan` phía Agent, giữ nguyên input tool live; API/MCP
vẫn dùng chung service/policy và không gọi vòng qua HTTP. Nguồn được ghim theo
hội thoại; plan không có host/password/source tùy ý.

Đọc evidence live bắt buộc đúng kind/schema/checksum; thiếu hoặc đổi kind không
được rơi vào nhánh không kiểm tra. CSV legacy chỉ nhận dạng bằng schema file đã
biết, không sửa/backfill artifact cũ. Context công bố bằng file tạm và hard link
nguyên tử để hai process không đọc được bản đang viết. SQLite bật foreign keys
trên mọi connection; catalog legacy có orphan dừng với `CATALOG_INTEGRITY`, không
tự xóa metadata. Giới hạn 2 MiB được áp dụng cả CSV và PostgreSQL.

Nguồn SDK: https://github.com/modelcontextprotocol/python-sdk
