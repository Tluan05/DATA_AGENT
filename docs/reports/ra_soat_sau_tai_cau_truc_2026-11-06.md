# Rà soát toàn dự án sau tái cấu trúc — 06/11/2026

## Phạm vi và cách đọc kết quả

Đợt này hoàn tất việc tổ chức backend theo module rồi rà soát code, cấu hình,
đóng gói, tests, frontend và tài liệu đang có. Không triển khai thêm roadmap,
đổi model, sửa dữ liệu thật, volume, snapshot hoặc artifact lịch sử. Không tự
commit/push. [Báo cáo tái cấu trúc](tai_cau_truc_2026-11-06.md) ghi riêng kết quả
của bước chuyển folder; báo cáo này ghi các lỗi phát hiện và sửa sau bước đó.

Có hai loại thay đổi cần phân biệt:

- **Tái cấu trúc:** giữ luồng hợp lệ, phép tính, prompt, SQL policy và hợp đồng
  evidence; chuyển trách nhiệm về đúng module.
- **Sửa lỗi sau rà soát:** chặn một số kế hoạch trước đây có thể truy vấn sai ý,
  cố định catalog giữa API/MCP và xử lý lỗi vòng đời. Các trường hợp lỗi này
  cố ý có hành vi khác trước, không được gọi là hoàn toàn tương đương.

Rà soát dùng đọc code, kiểm import/AST, tái hiện bằng model/SDK giả, kiểm thử
HTTP/MCP thực và PostgreSQL cô lập. Không dùng dữ liệu hay đáp án benchmark làm
context cho model. Đây không phải bằng chứng rằng mọi lỗi tiềm ẩn đã được tìm hết.

## Kiến trúc và trách nhiệm hiện tại

Runtime là một Python package trong `backend/src/insightagent/`, theo kiểu
modular monolith: một ứng dụng local, các module có trách nhiệm riêng; MCP stdio
và worker SQL chạy process riêng. `backend/` chứa toàn bộ phần chạy phía server,
bao gồm Agent và database adapters, không chỉ chứa HTTP API.

| Nhóm | Chức năng hiện tại | Kết quả rà soát |
| --- | --- | --- |
| `bootstrap.py` | Tạo storage, migrate catalog tuần tự, đăng ký nguồn, inject dependency và dispose pool | Bootstrap sở hữu khởi tạo storage/catalog/nguồn; constructor service thuần |
| `api/` | Factory/lifecycle, dependencies, request schemas và HTTP routes | Giữ 17 route/method/status; cấu hình MCP được gắn cùng storage/catalog của API |
| `services/` | Upload/version, registry, context/schema, query và conversation/run | Nghiệp vụ không nằm ở router; bỏ tham số runner không còn được dùng |
| `agent/` | LangGraph, model/tool ports, prompt, typed plan, grounding, compiler và renderer | Bổ sung kiểm điều kiện câu hỏi; không giao quyền kết nối DB cho model |
| `mcp/` | SDK client, server, contracts và năm tool theo cấu hình nguồn | Kiểm envelope ở client, không retry tool ghi evidence |
| `database/catalog/` | Schema, migration và repository dataset/source/run | Giữ revision lịch sử; run/context/message/trace hoàn tất cùng transaction |
| `database/postgres/` | Demo, metadata, SQL policy, worker/executor live | Giữ read-only, allowlist/FK, UTC, timeout DB và giới hạn kết quả |
| `database/duckdb/` | Ingest CSV, checksum, policy, worker/executor file | Giữ raw bytes, version bất biến, checksum CSV/DuckDB và external access bị tắt |
| `evidence/` | Lưu/đọc artifact, dispatch legacy/live, validation/checksum | Kiểm binding và bổ sung chống ghi đè ID đã tồn tại |
| `domain/`, `core/` | DTO/lỗi công khai, settings, paths, JSON, clock và hash | Không lộ credentials trong DTO; sửa nhận diện marker TOML sai hình dạng |
| `analysis/`, `notebooks/` | EDA, KPI contract/reference và tổng hợp báo cáo | Notebook gọi engine; KPI thật vẫn chưa được phê duyệt |
| `evaluation/` | Oracle, verifier nguồn, evaluator và benchmark local | Giữ tách evaluation khỏi prompt; từ chối limit không hợp lệ |
| `scripts/`, Docker/CI | Demo DB, smoke, seed/verify, distribution và kiểm chứng tự động | Sửa cleanup khi khởi tạo demo thất bại giữa chừng |
| `frontend/` | File analysis, chọn nguồn, chat, xem dữ liệu và evidence | Sửa trạng thái lỗi polling còn sót sau khi tải lịch sử thành công |
| `docs/`, fixtures | Hợp đồng, hướng dẫn, báo cáo lịch sử và dữ liệu kiểm chứng | Cập nhật hiện trạng; giữ báo cáo/fixture lịch sử và README gốc rỗng |

Xem cây thư mục và quy tắc import tại
[cấu trúc sản phẩm](../engineering/project-structure.md). Tests kiến trúc kiểm
phụ thuộc sai tầng, vòng import tĩnh, constructor không I/O và launcher tương thích.
Chúng không phát hiện được mọi phụ thuộc động hoặc mọi lỗi nghiệp vụ.

## Các lỗi đã tái hiện trong đợt rà soát

P1 là nguy cơ trả lời sai hoặc dùng lệch catalog trong cấu hình được hỗ trợ.
P2 là lỗi hợp đồng/khôi phục/vận hành có điều kiện kích hoạt cụ thể. P3 là tăng
cường tính bất biến khi caller nội bộ cấp trùng ID, chưa chứng minh va chạm UUID
từ API thực tế.

| Mã | Mức | Vấn đề trước khi sửa | Nguồn gốc |
| --- | --- | --- | --- |
| A01 | P1 | Literal bị lowercase/bỏ dấu khi chứng minh filter; `North` có thể chấp nhận `NORTH`, `P01-X` có thể bị hiểu thành `P01` | Có từ trước refactor |
| A02 | P1 | Plan chỉ giữ một nhánh `North hoặc South`, bỏ một predicate lặp cùng cột, hoặc đảo `không thuộc Books` thành `= Books` vẫn có thể qua grounding | Có từ trước refactor |
| A03 | P1 | Kỳ chưa hiểu như `năm 1999`, `7 ngày qua`, `tháng một` có thể biến thành query toàn thời gian | Có từ trước refactor |
| A04 | P1 | Nhãn chung `tên` có thể chứng minh sort theo tên khách dù câu hỏi yêu cầu tên sản phẩm, kéo thêm JOIN sai mục đích | Có từ trước refactor |
| A05 | P1 | API chạy từ cwd khác hoặc dùng catalog URL riêng có thể khiến MCP mở catalog khác và không tìm thấy dataset vừa upload | Có từ trước refactor |
| A06 | P2 | Ollama trả JSON root `[]`/`null` gây `AttributeError` trước khi được chuyển thành lỗi model có mã | Có từ trước refactor |
| A07 | P2 | Client MCP tin JSON Schema nhưng không kiểm validator chéo; `ok=true,data=null,error=null` có thể lọt qua | Có từ trước refactor |
| A08 | P2 | Tạo `DatasetService(root,catalog)` thiếu evidence vẫn upload được nhưng query thất bại sau khi worker đã chạy | Phát sinh khi tách dependency |
| A09 | P2 | TOML hợp lệ dạng `project='foreign'` gây lỗi resolver thay vì bỏ qua marker của dự án khác | Phát sinh khi thêm resolver |
| A10 | P2 | Polling lỗi, sau đó tải lịch sử thành công vẫn giữ `pollError`; nút đọc lại có thể không còn tác dụng | Có từ trước refactor |
| A11 | P2 | `docker run` thành công nhưng bước lấy port thất bại trước khi ghi state để lại container không có đường cleanup | Có từ trước refactor |
| A12 | P2 | Benchmark `--limit 0` chạy toàn suite, `--limit -1` chạy gần toàn suite thay vì từ chối | Có từ trước refactor |
| A13 | P3 | Caller cấp cùng `result_id` lần hai có thể ghi đè artifact vì store dùng replace | Có từ trước refactor |

Các sửa lỗi giới hạn ở điều kiện đã chứng minh và có regression. Không nới SQL
policy để model/test chạy qua, không thêm cơ chế tự retry và không đổi semantic
contract hoặc schema catalog.

### Agent và hợp đồng tool

[Grammar](../../backend/src/insightagent/agent/planning/grammar.py) và
[grounding](../../backend/src/insightagent/agent/planning/grounding.py) phải giữ
nguyên literal dùng trong SQL: case, dấu tiếng Việt, số 0 đầu và toàn bộ mã. Chuẩn
hóa từ khóa tiếng Việt không đồng nghĩa được chuẩn hóa giá trị dữ liệu.
Điều kiện logic/kỳ chưa được grammar biểu diễn đầy đủ cần hỏi lại; không bỏ một
nhánh để trả kết quả thành công. Cột sort phải có đúng vai trò được yêu cầu.

[Provider Ollama](../../backend/src/insightagent/agent/providers/ollama.py) kiểm
hình dạng JSON trước khi truy cập fields.
[MCP client](../../backend/src/insightagent/mcp/client.py) kiểm cả outcome
data/error, tên tool và cờ lỗi transport. JSON Schema không tự thể hiện mọi
Pydantic validator, nên vẫn cần validation phía ứng dụng. Phản hồi hợp lệ giữ
payload hiện có; phản hồi mâu thuẫn trả `INVALID_RESPONSE`, không được dùng làm evidence.

### Cấu hình, storage và vòng đời

API phải truyền storage tuyệt đối và danh tính catalog đã resolve sang MCP,
không để process con diễn giải lại đường dẫn theo cwd riêng. URL chứa secret chỉ
được chuyển qua cấu hình process phía server, không qua argv, model hoặc trace.
Explicit test root thông thường tiếp tục cách ly cấu hình DB ambient.

Evidence có ID đã tồn tại cần bị từ chối khi publish, thay vì ghi đè. Thay đổi
này không thêm checksum DB, không đổi thuật toán/định dạng checksum artifact và không biến thời điểm
query thành độ mới upstream. Cleanup demo chỉ được tác động container có dấu
nhận diện sở hữu của chính lần init; không dùng `down -v` hoặc xóa container khác.

## Code dư và trùng lặp

Đã dọn import không dùng tại PostgreSQL adapter/demo, file-query service và các
re-export vô tình ở source-query service. Caller nội bộ import evidence/registry
từ module sở hữu chúng. Bỏ `sources_config`/`mcp_root` khỏi `RunService` vì factory
đã được inject; runner không còn cần giữ hai cấu hình này.
`ServiceBundle` cũng không giữ cờ `explicit_data_root` sau khi API chuyển sang
truyền storage/catalog đã resolve trong mọi trường hợp.
Cụm từ vựng/hàm `TERMS`, `mentioned`, `column_mentioned` không còn caller sau khi
sort chuyển sang vai trò cột cụ thể đã được bỏ, tránh giữ hai cách chứng minh
tên cột với mức kiểm tra khác nhau.

Những phần sau được giữ có chủ đích:

- `domain/models.py`, planning facade và `SourceService` giúp giữ contract/import
  trong quá trình chuyển module; chúng chuyển tiếp, không sao chép engine.
- `mcp_server/server.py`, `sql_worker.py`, `live_worker.py` là launcher tương thích.
- Kiểm SQL ở parent và worker là hai ranh giới tin cậy. Xóa một bên để giảm lặp
  sẽ làm yếu policy/integrity.
- DuckDB và PostgreSQL có executor, policy và cách biểu diễn kiểu riêng. Chưa
  có căn cứ gộp chúng vào một abstraction tổng quát chỉ để giảm số file.
- Fixture, báo cáo benchmark đóng băng, migration cũ và notebook là bằng chứng
  lịch sử/kiểm chứng, không phải rác để xóa khi đổi folder.

Kiểm AST trên các hàm dài ít nhất chín dòng, bỏ migration và docstring, không tìm
thấy thân hàm giống hệt nhau ở runtime tại thời điểm rà soát. Điều này không
chứng minh không còn trùng ý tưởng hoặc không thể đơn giản hóa code.

## Kết quả trước và sau

Phải đối chiếu dữ liệu/ý nghĩa, không so byte toàn artifact mới: mỗi query mới
có result ID, thời điểm và checksum artifact tương ứng. Hash DuckDB xác minh file
của từng version, không phải yêu cầu hai file build độc lập có cùng byte.

Snapshot trước bước sửa lỗi sau audit được giữ trong `/tmp`, chỉ có code/tooling
công khai, không chứa `.env`, secret, raw data hoặc runtime storage. Snapshot
toàn bộ trước refactor của phiên cũ không còn; không tuyên bố đã diff toàn byte
với snapshot bị mất đó.

| Đối tượng so sánh | Cách kết luận |
| --- | --- |
| CSV/DuckDB và MCP baseline | So 18 đáp án viết tay, columns/rows/SQL, truncation và quy tắc evidence; hai câu làm rõ/thiếu dữ liệu không được tính là câu SQL đúng |
| Agent trên câu hợp lệ | 5 typed plan/SQL khớp trực tiếp snapshot trước audit; replay 4 HTTP request capture trước tách Agent giữ nguyên prompt/JSON Schema/options; fake model/follow-up đạt |
| HTTP/MCP | Tests schema/status/route, discovery và lifecycle; envelope sai bị chặn chặt hơn |
| PostgreSQL | Instance mới tách biệt; quyền đọc, eligibility, currency, UTC, timeout thật, update/rollback và evidence cũ |
| Những lỗi trong bảng A01–A13 | Cố ý đổi từ hành vi sai/thiếu kiểm tra sang clarification hoặc lỗi rõ ràng; không coi đây là giảm tương thích nghiệp vụ |
| Chất lượng AI thực tế | Chưa chạy lại Ollama thật; không suy chất lượng tương đương hoặc tốt hơn từ số tests |

## Giới hạn và phần cần làm tiếp

- Prompt vẫn `postgres-plan-v13`, model vẫn `qwen3:4b`; implementation hash thay
  đổi. Điểm 36/60 lịch sử, 2/16 held-out trả lời được, 3/20 challenge thuộc bản
  frozen trước đó. Không gán các điểm này cho source mới. MVP chưa đạt mục tiêu
  chất lượng 80%; cần chạy đánh giá model thật riêng, không đổi model âm thầm.
- Grammar là hữu hạn. Các regression vừa thêm chặn lỗi đã biết, không chứng minh
  hiểu đúng mọi câu tiếng Việt. Nhiều predicate cùng cột hiện cần làm rõ, kể cả
  khoảng so sánh hợp lệ nhưng chưa được grammar chứng minh đầy đủ. Hỏi lại nhiều
  hơn là giới hạn cần đo cùng độ đúng.
- API chỉ localhost/một runner, chưa có auth nhiều người, queue bền vững hoặc
  resume. Restart không replay SQL. Đây là phạm vi MVP, không phải phần đã làm.
- Catalog SQLite in-memory không chia sẻ được giữa API và MCP ở process khác;
  cấu hình dùng chung phải chọn SQLite file hoặc PostgreSQL.
- Wheel checker chứng minh package/migration/CLI/API/MCP/worker chạy ngoài source
  checkout, nhưng mượn dependencies đã có; chưa chứng minh cài toàn bộ dependency
  từ một môi trường sạch hoặc có lock đầy đủ transitive dependencies.
- CI mới kiểm bằng lệnh local tương ứng, chưa push/chạy remote. Docker mới kiểm
  Compose config, chưa build image. Frontend có tests/build, chưa QA trình duyệt
  thật. Không chạy lại EDA toàn raw data hoặc benchmark model thật trong đợt này.
- Không xóa dữ liệu/artifact lịch sử để làm sạch thư mục. Muốn dọn compatibility
  facades sau này cần kiểm caller, xác định chính sách import public và cập nhật
  tests/docs trước khi bỏ.

## Kiểm chứng cuối đợt sửa lỗi

| Kiểm tra thực sự đã chạy | Kết quả |
| --- | --- |
| Backend unit | **161/161 đạt**, gồm 31 regression mới so với bước refactor |
| HTTP/MCP/lifecycle contracts | **16/16 đạt**, thêm 3 ca MCP thực cho catalog binding |
| PostgreSQL integration | **9/9 đạt** trên container tmpfs mới với cấu hình tường minh |
| Frontend | **21/21 tests đạt**, TypeScript/Vite build đạt |
| Đối chiếu source trước audit với source cuối | **18 CSV result payloads và 5 grounded plan/SQL khớp**; không so ID/thời điểm/hash DuckDB giữa hai lần build độc lập |
| Capture trước tách Agent với source cuối | **4 HTTP request khớp**, gồm prompt, JSON Schema, options; chỉ HTTP giả |
| MCP baseline | **18 đáp án khớp**, 2 câu làm rõ/thiếu dữ liệu vẫn tách riêng |
| Distribution | Wheel build/cài trong venv `/tmp`, migration/API/upload/query/worker/MCP và console scripts ngoài checkout đạt |
| Kiểm tra nền | `pip check`, compileall, `git diff --check`, Compose config và 157 liên kết/anchor trong 15 tài liệu đạt; README gốc 0 byte |

Tests cần socket/event loop/process chạy trong môi trường cho phép IPC; không
skip để báo đạt. PostgreSQL integration dùng instance vừa tạo, không đọc `.env`
mặc định hoặc dùng volume thật. Sau tests, verifier độc lập kiểm lại đúng bốn
bảng seed: 3 customers, 3 products, 5 orders, 7 order_lines. Container tmpfs thử
nghiệm được dừng/gỡ theo đúng token sở hữu; cấu hình tạm vẫn giữ.

Nguồn bằng chứng trong phiên nằm ở `/tmp/insightagent-post-audit-*-final.log`,
hai JSON `insightagent-layout-comparison-before/after.json`, capture request
trước tách Agent và snapshot source trước audit. Đây là artifacts tạm, không
đưa vào repository hay xem là bản benchmark model thật mới.

## Tối ưu folder/file tiếp theo trong ngày 06/11/2026

Sau yêu cầu rà toàn bộ cây thư mục, đã hoàn tất thêm các thay đổi tổ chức:

| Phần | Kết quả |
| --- | --- |
| Script backend | 7 file về `backend/scripts/`; root giữ setup môi trường và kiểm distribution. CI, tests và hướng dẫn chạy dùng đường dẫn mới |
| Kiểu frontend | `CellValue` về `lib/types.ts`, evidence live về `features/live/types.ts`; DataTable dùng tầng chung. Bỏ import dư và bật noUnusedLocals/noUnusedParameters |
| Import Python | Hash/JSON/clock/Ollama/prompt đi thẳng module sở hữu; giữ các facade tương thích |
| Báo cáo tại root | `fiixloi.md` về `docs/reports/han_che_2026-10-28.md`, giữ nội dung/ngày tháng và chỉ rebase bốn đích link |
| Link toàn bộ tài liệu | Sửa ba link source cũ và một anchor hỏng trong báo cáo lịch sử; ghi rõ link source đã ánh xạ sang vị trí hiện tại |

Không có file logic trùng byte trong các nhóm code được rà; một số `__init__.py`
cùng docstring được giữ đúng vai trò package. Không chia nhỏ tiếp các file chỉ
vì số dòng. Evaluation/oracle, fixtures, notebooks và cấu hình toàn workspace
giữ ở root; dữ liệu/runtime/cache/tool metadata giữ nguyên, không xóa để làm cây
thư mục ngắn hơn.

Kiểm chứng riêng cho đợt bố trí file này: **161 unit, 16 HTTP/MCP contracts,
21 frontend tests**, build, wheel ngoài checkout, **18 đáp án CSV** và **7 CLI
`--help`** đạt. Kiểm **49 Markdown/311 link nội bộ và anchor** đạt. Mã JavaScript
biên dịch của bốn file frontend sửa types/import giống byte trước–sau; chín file
Python đổi import giữ nguyên toàn bộ AST ngoài import, các symbol là cùng object.
Bảy script lúc di chuyển giữ nguyên SHA-256; sau đó ba script đổi riêng import
về module canonical.

Đợt này không chạy lại model hay PostgreSQL integration vì không đổi query,
driver hoặc policy; kết quả PostgreSQL 9/9 phía trên thuộc đợt sửa lỗi trước.
Không gán kiểm chứng bố trí file thành điểm chất lượng AI mới.
