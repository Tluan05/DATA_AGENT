# MCP local của InsightAgent

Server MCP (`mcp==2.3.0`, transport stdio) công bố đúng ba tool nguồn database: `list_source_tables`,
`get_source_context`, `execute_source_sql`. Hai tool CSV cũ (`get_dataset_context`, `execute_sql`) đã gỡ
cùng luồng CSV ngày 25/11/2026. Workflow Agent và chat dùng ba tool này; xem
[hợp đồng live](live-database.md). Không có embeddings.

## Khởi động và kết nối

Cài dependency từ gốc repository:

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
```

Server dùng cùng cấu hình/storage với API khi không truyền `--data-root`. Nguồn được đăng ký bằng
`--sources-config` (file `sources.json` phía server):

```bash
.venv/bin/python -m insightagent.mcp.server --sources-config var/sources/live.json
```

Đây là process giao thức, không phải giao diện nhập câu hỏi. MCP host/client khởi chạy lệnh trên và giao
tiếp qua stdin/stdout. Stdout chỉ chứa giao thức; log đi stderr. `--data-root` chọn SQLite và storage cô
lập, không đọc `.env` hay cấu hình PostgreSQL của môi trường. Không truyền `--sources-config` thì server
vẫn chạy nhưng không có nguồn nào (mọi tool trả `SOURCE_NOT_FOUND`).

```python
import asyncio
from pathlib import Path
from insightagent.mcp.client import connect

async def main():
    async with connect(sources_config=Path("var/sources/live.json")) as client:
        source = {"source_id": "UUID-NGUỒN-TRONG-SOURCES-JSON"}
        tables = await client.call("list_source_tables", source)
        context = await client.call("get_source_context", {**source, "tables": ["olist.orders"]})
        result = await client.call("execute_source_sql", {
            **source, "tables": ["olist.orders"], "schema_revision": context["data"]["schema_revision"],
            "sql": "SELECT COUNT(*) AS value FROM olist.orders o", "metric": "row_count"})
        print(result["data"]["rows"], result["data"]["lineage"])

asyncio.run(main())
```

Console script `insightagent-mcp` giữ nguyên. Lệnh cũ `python -m insightagent.mcp_server.server` chuyển
tiếp vào `mcp.server:main`; đây chỉ là launcher tương thích. Flag `--query-timeout` (của tool CSV) đã bỏ;
timeout truy vấn nguồn do service phía server giữ (mặc định 5 giây), timeout đọc client mặc định 25 giây.

Factory API truyền storage tuyệt đối và URL catalog đã bootstrap vào client, để MCP không tự chọn catalog
khác khi cwd hoặc cấu hình SQLite tương đối khác nhau. Client dùng env riêng của process con và flag nội
bộ `--catalog-from-env`; không đưa URL/credential vào argv, tool input, prompt hoặc trace. `connect(root)`
thông thường chỉ chọn SQLite cô lập; chỉ khi truyền `catalog_url` hoặc `catalog_config` mới chọn catalog
riêng. Catalog SQLite in-memory không chia sẻ được giữa các process.

## Hợp đồng tools

| Tool | Input | Output data |
| --- | --- | --- |
| `list_source_tables` | `source_id`: UUID | `source_id`, `tables`, `semantic_version`, `semantics` (hợp đồng ngữ nghĩa) |
| `get_source_context` | `source_id`, `tables`: 1–4 bảng | `schema_revision`, bảng/cột/PK, FK trong tập đã chọn, `semantics` |
| `execute_source_sql` | `source_id`, `sql` (1–4000 ký tự), `schema_revision`, `tables` (1–4), `metric`, `row_limit` 1–500 (mặc định 100), `run_id` tùy chọn | Evidence: `result_id`, rows/columns/types, `truncated`, SQL đã chuẩn hóa, revision, `lineage`, `artifact_sha256` |

SDK công bố input/output schema qua discovery. Client chỉ chấp nhận server công bố đúng ba tool trên,
kiểm input trước khi gửi và output sau khi nhận; tham số ngoài hợp đồng bị từ chối. Không có input file
path, database URL, credential hay timeout cho LLM.

Phản hồi nghiệp vụ có `structuredContent` và bản JSON tương đương trong text:

```json
{
  "ok": true,
  "call_id": "server-generated-uuid",
  "tool": "execute_source_sql",
  "duration_ms": 100.0,
  "data": {"result_id": "...", "rows": [{"value": 99441}]},
  "error": null
}
```

Ví dụ trên rút gọn data. Khi thất bại, `isError=true`, `ok=false`, data=null và error chứa
code/message/retryable. Lỗi tham số trước handler dùng phản hồi chuẩn SDK, có thể không có envelope;
client quy đổi thành `MCPToolError`. Client kiểm thêm đúng một trong data/error theo ok, tên tool trùng
lượt gọi và cờ `isError` nhất quán; envelope mâu thuẫn trả `INVALID_RESPONSE`.

| Mã | Ý nghĩa |
| --- | --- |
| `INVALID_ARGUMENT` | Client/input schema không hợp lệ hoặc tham số ngoài hợp đồng |
| `UNKNOWN_TOOL` | Tên tool không thuộc danh sách đã khám phá |
| `INVALID_RESPONSE` | Client nhận output không đúng hợp đồng |
| `INTERNAL_ERROR` | Lỗi nội bộ, đối chiếu call_id |
| `SOURCE_NOT_FOUND` | Nguồn không có trong cấu hình phía server hoặc không được phép |
| `SOURCE_CONFIG` | File cấu hình nguồn phía server không hợp lệ (gồm `semantic_sha256` lệch hợp đồng đóng gói) |
| `SOURCE_UNAVAILABLE` | Không kết nối được PostgreSQL hoặc không đọc được secret file |
| `SOURCE_PERMISSION` | Role đọc thiếu quyền, hoặc bảng được cấu hình không tồn tại/không được cấp quyền |
| `SOURCE_BUSY` | Nguồn đang có truy vấn khác hoặc bảng bị khóa; không tự gửi lại |
| `SOURCE_QUERY_FAILED` | PostgreSQL từ chối truy vấn vì lý do khác; không tự retry |
| `SOURCE_LINEAGE` | Nguồn warehouse không đọc được lần nạp đang công bố (`meta.current_loads`); không ghi evidence thiếu nguồn gốc |
| `TABLE_NOT_ALLOWED` | Tập bảng yêu cầu nằm ngoài phạm vi nguồn |
| `SCHEMA_CHANGED` | `schema_revision` gửi lên không khớp schema/ngữ nghĩa hiện tại; cần lấy context mới |
| `CONTEXT_CHANGED` | Artifact context đã lưu không khớp revision |
| `CONTEXT_TOO_LARGE` | Context vượt 32 KiB; không âm thầm cắt tên cột |
| `QUERY_REJECTED` | SQL vi phạm policy (không phải một SELECT, cấu trúc/hàm ngoài allowlist, bảng ngoài phạm vi...) |
| `QUERY_TIMEOUT` / `QUERY_WORKER_FAILED` | Worker quá hạn hoặc kết thúc lỗi; không retry |
| `SQL_SYNTAX` | SQL sai cú pháp, hoặc literal sai định dạng kiểu (ngày cần `YYYY-MM-DD`) |
| `SQL_COLUMN` | Cột thiếu hoặc mơ hồ so với context đã chọn |
| `METRIC_UNMAPPED` | Metric không có trong hợp đồng ngữ nghĩa của nguồn, hoặc nguồn chưa bật KPI (chưa ánh xạ, chưa phê duyệt, hay hợp đồng lệch `semantic_version`). Nguồn chưa bật KPI còn bị chặn mọi `SUM`/`AVG`, kể cả khi gắn nhãn `inspect` |
| `METRIC_POLICY` | SQL vi phạm guard KPI của hợp đồng (điều kiện hợp lệ, một currency, aggregate trực tiếp đúng cột, grain JOIN) |
| `RESULT_TOO_LARGE` | Payload/evidence vượt 2 MiB; không lưu kết quả thành công hoặc cắt nội dung ô |
| `RESULT_COLUMNS` | Cột kết quả trùng tên; cần alias tường minh |
| `RESULT_TYPE` | Kết quả có kiểu cột chưa hỗ trợ serialize (vd. uuid, json, array, interval) |
| `RESULT_EXISTS` | Evidence cùng result_id đã tồn tại; không ghi đè artifact |
| `RESULT_CHANGED` | Checksum artifact kết quả đã lưu không khớp nội dung |
| `RESULT_INVALID` | Artifact kết quả không đúng hợp đồng evidence |

Text SQL do policy trả về không còn comment: text đó là text được thực thi, nên comment trong SQL đầu
vào bị bỏ khi chuẩn hóa.

`list_source_tables` và `get_source_context` trả `semantics`: hợp đồng ngữ nghĩa của nguồn (25/11/2026).
Agent cần hợp đồng ngay từ bước chọn bảng (prompt và bảng gốc của metric). Guard KPI của policy đọc từ
hợp đồng này, không gắn cứng tên bảng/cột của nguồn demo; xem
[quyết định kiến trúc](architecture-decisions.md). `execute_source_sql` trả `lineage` (có thể `null`):
với nguồn warehouse (`warehouse_lineage`), đó là lần nạp đã đọc; xem
[warehouse](warehouse.md#lineage-trong-evidence).

Khởi động/kết nối thất bại và tool call mất transport được client chuyển thành `MCPConnectionError`.
Không tự retry: `execute_source_sql` đọc nguồn nhưng **ghi evidence mới**, vì vậy công bố
`readOnlyHint=false`, `idempotentHint=false`, `destructiveHint=false`. Mất phản hồi không chứng minh
lần chạy trước chưa thực hiện. Chưa có idempotency key.

## Evidence

Đọc evidence bắt buộc đúng kind/schema/checksum; thiếu hoặc đổi kind không được rơi vào nhánh không
kiểm tra. Evidence CSV lịch sử (trước khi gỡ luồng CSV) chỉ nhận dạng bằng schema file đã biết và vẫn đọc
được qua `GET /results/{id}`, không sửa/backfill. Context công bố bằng file tạm và hard link nguyên tử để
hai process không đọc được bản đang viết. Giới hạn 2 MiB áp dụng cho mọi kết quả.

## Kiểm chứng

```bash
timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/unit -t backend
timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/contracts -t backend
```

Contract test khởi chạy MCP process thật: discovery đúng ba tool có output schema, tham số sai/ngoài hợp
đồng bị từ chối, nguồn không đăng ký trả `SOURCE_NOT_FOUND`, lỗi khởi động, server bị kill và đóng
process bình thường. Truy vấn nguồn PostgreSQL thật (context, evidence, quyền role, lineage) nằm ở
integration test với PostgreSQL thử nghiệm riêng. Nếu sandbox chặn socketpair.send, cần môi trường cho
phép IPC local; test báo lỗi môi trường thay vì treo hoặc bỏ qua.

Phạm vi local một owner. Chưa có auth đa người dùng, HTTP MCP, cancel run hoặc phục hồi worker khi server
bị kill giữa query. Log có call_id/tool/source/duration/code và result_id, không ghi SQL, dữ liệu hay secret.

## Tổ chức module

| Module dưới `backend/src/insightagent/` | Trách nhiệm |
| --- | --- |
| `mcp/server.py` | Chọn cấu hình CLI, gọi bootstrap, đăng ký tools và mở transport stdio |
| `mcp/client.py` | Discovery, kiểm schema hai chiều, chuyển lỗi transport; không import implementation server |
| `mcp/contracts.py` | Input aliases và envelope có kiểu |
| `mcp/tools/sources.py` | Ba adapter nguồn database, gọi facade `services/source_queries.py` |
| `bootstrap.py` | Khởi tạo catalog/storage, migration và đăng ký nguồn một lần trước khi nhận tool calls |

Các constructor service không tự khởi tạo DB/storage. Script cần dịch vụ thì dùng
`create_services(Path(thư_mục_tạm))` và giữ bundle đến hết vòng đời rồi đóng pool; không import API hoặc
gọi HTTP để lấy một service. Xem [bootstrap và kiểm chứng wheel](development.md#bootstrap-và-dependency-injection).

Nguồn SDK: https://github.com/modelcontextprotocol/python-sdk
