# InsightAgent — tái cấu trúc backend ngày 06/11/2026

## Kết quả triển khai

Mã Python runtime đã chuyển vào `backend/src/insightagent/`, tests chuyển vào
`backend/tests/`. Giữ một package, một backend local và kiến trúc MCP/worker hiện
có. Xem [cấu trúc sản phẩm](../engineering/project-structure.md).

| Nhóm | Thay đổi |
| --- | --- |
| API | App, dependencies, schemas và routes riêng; giữ 17 route/method/status |
| Services | Dataset, registry, schema, file/source query và run; constructor inject dependency |
| Agent | Workflow/state/ports/prompts/answers, planning và provider Ollama tách biệt |
| MCP | Client/server/contracts/tools gom một nhóm; năm tool và wire format giữ nguyên |
| Database | Catalog/repositories/migrations, PostgreSQL và DuckDB theo đúng vai trò |
| Evidence | Store/validation dùng chung nguồn file/live, giữ artifact legacy |
| Bootstrap | Composition root tạo storage, migrate, đăng ký nguồn và sở hữu pool |
| Tooling | Package discovery, Docker, CI, scripts, notebook import và benchmark hash path được cập nhật |

Không thêm endpoint, đổi schema catalog, sửa nội dung revision migration lịch sử
hoặc thay semantic contract. Dữ liệu/volume/snapshot/evidence cũ giữ nguyên.
Không tự commit/push, đổi model hay chạy benchmark Ollama thật trong đợt này.
KPI Online Retail II vẫn `business_approved=false`, `NOT_READY`.

## Tương thích

- Giữ CLI `insightagent-analyze`, `insightagent-mcp`, `insightagent.api:create_app`;
  launcher MCP/worker cũ chỉ chuyển tiếp sang implementation canonical.
- HTTP status/payload/error, MCP tên tool/envelope/schema và no-retry giữ nguyên.
- CSV/version/checksum và mapping fixture theo hash; PostgreSQL eligibility,
  currency, grain, UTC, read-only, timeout và giới hạn kết quả vẫn được kiểm.
- Evidence giữ binding result/source/run/SQL/schema/semantic revision, truncated
  và checksum artifact. Kết quả cũ vẫn được đọc theo hợp đồng tương ứng.
- Hoàn tất run/context/message/trace cùng transaction; restart không replay SQL.

## Đối chiếu Agent trước/sau

Bốn HTTP request giả trước/sau bằng byte: chọn bảng, baseline SQL, draft cơ bản
và draft có bounds/follow-up. Đối chiếu gồm messages, JSON Schema và options,
không gọi model thật hoặc dùng private reasoning. 22 class/hàm planning giữ AST;
graph/budget/exception flow, binding và renderer tương đương sau chuẩn hóa phần
tách hàm và port mới.

Prompt vẫn `postgres-plan-v13`. Điểm 36/60 lịch sử, 2/16 held-out có thể trả lời và
3/20 challenge thuộc bản frozen trước refactor, xem [báo cáo cải tiến](cai_tien_2026-11-06.md).
Implementation hash thay đổi theo source path; artifact/metadata benchmark lịch
sử không bị sửa, chấm lại hoặc gán thành kết quả đo mới.

## Kiểm chứng thực tế

| Kiểm tra đã chạy | Kết quả |
| --- | --- |
| Unit | 130/130 đạt, gồm 7 guard kiến trúc, migration legacy, settings/workspace, fake model, evaluator, SQL/integrity/evidence |
| HTTP/MCP/lifecycle contracts | 13/13 đạt; giữ 17 route, discovery/schema, history, restart, no-retry và baseline MCP |
| PostgreSQL integration cô lập | 9/9 đạt trên container mới; compiler/follow-up, schema, quyền đọc, timeout hủy thật, update/rollback và evidence |
| Frontend | 20/20 tests đạt; TypeScript/Vite build đạt |
| SQL reference và MCP baseline | Mỗi runner khớp 18 đáp án; hai câu clarification/thiếu dữ liệu không tính là SQL trả lời đúng |
| Distribution | Editable install đạt; wheel build/cài trong `/tmp` chạy được migration, actual HTTP upload/query, CSV worker, MCP và CLI ngoài checkout |
| Kiểm tra nền | `pip check`, compileall và `docker compose --env-file .env.example config --quiet` đạt; README gốc 0 byte |

Các kiểm tra cần asyncio/socket/process chạy ở môi trường cho phép IPC; không skip
để báo đạt. PG dùng cấu hình test tường minh, không đọc `.env` mặc định. Fixture
cuối đã xác minh độc lập khớp ban đầu và container test đã dừng/gỡ; cấu hình/báo cáo
tạm vẫn giữ. Cảnh báo psycopg pipeline trong ca cố ý tạo collision không làm mất
assertion rollback/fixture; suite thực sự kết thúc `OK`.

Đã cài lại editable trong `.venv` hiện có. Wheel checker tạo venv riêng, cài wheel
thật và mượn thư viện runtime hiện có qua một directory entry, không nạp `.pth`
editable. MCP SDK không kế thừa `PYTHONPATH`, nên dùng interpreter mới bảo đảm cả
MCP server/worker con không fallback sang source. Môi trường con không có cấu hình
DB thật; không tải/cài runtime dependencies từ Internet. CI đã cập nhật ba lệnh
discovery riêng, baseline, wheel và frontend.

## Giới hạn

- Cần cài editable lại sau đổi đường dẫn source. Runtime dependencies không đổi;
  requirements-dev thêm setuptools/wheel cho kiểm chứng distribution lặp lại.
- CI tách unit, contracts, PostgreSQL integration và frontend; chưa chạy CI remote
  vì không push. Docker mới kiểm cấu hình, chưa build image; chưa kiểm UI bằng
  trình duyệt hoặc chạy EDA toàn raw data.
- API vẫn localhost/một runner; chưa thêm auth, queue bền vững hoặc resume.
- Không đo lại chất lượng/latency model thật; refactor không chứng minh điểm AI tăng.
- Snapshot `/tmp` của lượt trước không còn sau phiên bị gián đoạn; không tuyên bố
  đã diff toàn bộ byte source với snapshot đó. Bằng chứng dựa trên regression,
  capture thành phần trước/sau trong lượt hiện tại và smoke distribution.
