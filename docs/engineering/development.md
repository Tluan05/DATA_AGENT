# Chạy InsightAgent ở môi trường phát triển

Cần Python 3.11+; bản phát triển dùng Python 3.12 theo `.python-version`. Docker cần cho PostgreSQL
(warehouse, demo, integration). `README.md` ở gốc là trang giới thiệu và chạy nhanh; tài liệu vận hành chi tiết nằm tại đây.

Mã Python nằm trong `backend/src/insightagent/`, một package và một ứng dụng modular monolith. `api/` và
`mcp/` chuyển hợp đồng vào `services/`; `agent/` lập kế hoạch qua ports; `database/` sở hữu catalog,
connector/policy/worker PostgreSQL và loader warehouse; `semantic/` chứa hợp đồng ngữ nghĩa đóng gói;
`evidence/` quản lý artifact. Frontend, scripts vận hành và evaluator ở các thư mục riêng tại root.

Kiến trúc là **một luồng database** (25/11/2026): dữ liệu nạp vào warehouse PostgreSQL bằng CLI
`insightagent-load`, Agent đọc nguồn PostgreSQL chỉ đọc theo hợp đồng ngữ nghĩa. Luồng CSV (upload →
DuckDB → SQL tự viết) và module EDA Online Retail II đã gỡ; xem
[kế hoạch hợp nhất database](../product/ke_hoach_hop_nhat_database.md). Hướng dẫn riêng:
[warehouse và nạp Olist](warehouse.md), [nguồn demo và Agent](live-database.md).

## Chạy local

Chạy lệnh từ gốc repository trừ khi ghi rõ. Dùng `.venv` hiện có; chỉ tạo/cài khi cần.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
# Warehouse + nạp Olist (một lần), tạo cấu hình nguồn, rồi chạy API với cấu hình đó.
.venv/bin/python scripts/setup_env.py
docker compose up -d warehouse
.venv/bin/insightagent-load olist --source data/olist --port 5434 --database warehouse --user postgres \
    --password-file .secrets/warehouse_admin_password --reader-password-file .secrets/warehouse_reader_password
.venv/bin/python backend/scripts/warehouse_source.py --output var/sources/live.json
.venv/bin/python backend/scripts/run_live_api.py --sources var/sources/live.json --data-root var/live-olist --port 8000
```

API docs tương tác ở `http://127.0.0.1:8000/docs`. Các API: `GET /health`, `GET /sources`,
`GET /sources/{id}/tables`, `POST /sources/{id}/context`, `POST /sources/{id}/query`, hội thoại/run và
`GET /results/{id}` (đọc cả evidence CSV lịch sử). Metadata ở `var/.../catalog.sqlite3`, evidence ở
`var/`; thư mục này bị Git bỏ qua.

`uvicorn insightagent.api:create_app --factory` vẫn dùng được: API đọc `.env` ở gốc dự án một lần
(biến môi trường của tiến trình được ưu tiên), nguồn lấy từ `INSIGHTAGENT_SOURCES_CONFIG`. Nếu có
`DATABASE_URL`, catalog dùng URL đó; nếu không, cấu hình PostgreSQL local cần đủ `POSTGRES_USER`,
`POSTGRES_DB` và `POSTGRES_PASSWORD`. Test truyền thư mục dữ liệu tạm cho `create_app()` nên không đọc
`.env` của máy phát triển.

`requirements.txt` liệt kê trực tiếp thư viện runtime và phiên bản. `pyproject.toml` đọc danh sách đó khi
đóng gói; `requirements-dev.txt` cài package editable và thêm công cụ build/test. Docker chỉ nhận runtime
dependencies. Khi đổi `requirements.txt` hoặc thêm console script, cài lại editable
(`.venv/bin/python -m pip install --no-deps -e .`) hoặc rebuild image. Console scripts: `insightagent-mcp`,
`insightagent-load`; factory `insightagent.api:create_app`.

### Bootstrap và dependency injection

`create_services()` là composition root cho API/MCP/tests: chuẩn bị storage, chạy migration catalog tuần
tự rồi đăng ký metadata nguồn. Constructor của `SourceService`, `RunService` và `EvidenceStore` chỉ nhận
dependency, không tự mở nguồn, ghi file hoặc migrate. Script kiểm chứng dùng factory và luôn đóng bundle:

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from insightagent.bootstrap import create_services

with TemporaryDirectory() as directory:
    with create_services(Path(directory)) as services:
        print(services.sources.list_sources())
```

Truyền root tường minh không nạp `.env` hay nguồn live từ môi trường mặc định. Chỉ truyền `sources_config`
của instance được phép khi cần PostgreSQL; API tạo runner và inject model/client factories, MCP không tự
khởi tạo Agent. Các revision migration giữ nguyên dưới
`backend/src/insightagent/database/catalog/migrations/`; không sửa DB thật để đổi schema. Revision `0004`
đổi tên hai bảng dataset CSV cũ thành `legacy_csv_*` (lưu trữ, không xóa dòng).

## Chạy với Compose

`/health` chưa phải readiness của database/storage; cần kiểm chứng các thành phần này riêng.

```bash
python3 scripts/setup_env.py
docker compose config --quiet
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8000/health
```

Compose có ba service: `db` (catalog), `warehouse` (dữ liệu phân tích, cổng `127.0.0.1:${WAREHOUSE_PORT:-5434}`
cho CLI nạp) và `api` (chỉ publish trên `127.0.0.1`). Volume `postgres_data` giữ catalog, `warehouse_data`
giữ warehouse; `var/` trên host giữ evidence. Lệnh setup tạo `.env` chứa cấu hình không nhạy cảm và các
secret trong `.secrets/` (mật khẩu catalog, mật khẩu quản trị và role đọc warehouse), quyền `600`, không
commit hoặc đưa vào Docker build context; `.secrets/` có quyền `700`. Script không ghi đè secret đã có.

Mật khẩu không nằm trong `compose.yaml`, `.env`, `DATABASE_URL` hay output `docker compose config`. API
chạy bằng UID/GID của người dùng tạo cấu hình, filesystem chỉ đọc ngoài `var/` và `/tmp`, bỏ Linux
capabilities và chặn leo thang quyền. Cấu hình dành cho **local development**: API chưa có đăng nhập/phân
quyền, không publish ra mạng ngoài. Dừng service bằng `docker compose down` (giữ volume); **không** dùng
`docker compose down -v`. Khi đã có volume, không đổi riêng file secret mà phải đổi mật khẩu role trong
database đồng bộ.

## Kiểm chứng

Runner chung chọn mức kiểm tra và lưu JSON/log bền trong `outputs/test-runs/`:
`.venv/bin/python scripts/run_checks.py quick` hoặc `.venv/bin/python scripts/run_checks.py regression`.
Xem [hướng dẫn test và báo cáo](testing.md) cho smoke sáu lượt, browser thật, benchmark riêng, điều kiện
môi trường và artifact CI. Các lệnh riêng bên dưới dùng khi điều tra lỗi.

Tests/smoke tests dùng SQLite và `data_root`/thư mục tạm riêng. Cấu hình mặc định có thể đọc `.env` và
kết nối database thật; MCP dùng `--data-root` để cô lập storage (xem [hướng dẫn MCP](mcp-tools.md)).

| Thay đổi | Kiểm tra phù hợp |
| --- | --- |
| Unit/service/policy/migration/kiến trúc | `timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/unit -t backend -v` |
| API/MCP/run contracts, cần IPC | `timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/contracts -t backend -v` |
| PostgreSQL/warehouse integration | Đặt `INSIGHTAGENT_TEST_SOURCES` của demo riêng, rồi chạy `timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/integration -t backend -v` |
| Dependency Python | `.venv/bin/python -m pip check` |
| Đóng gói/entrypoint/worker/hợp đồng đóng gói | `.venv/bin/python scripts/check_backend_distribution.py` |
| Frontend | Trong `frontend/`: `npm test` và `npm run build` |
| Compose/config | `docker compose config --quiet`; runtime khi tác vụ yêu cầu |
| Chỉ tài liệu | Kiểm tra link, lệnh và tính nhất quán, không cần toàn bộ test suite |

Backend tests dùng unittest, frontend dùng Node test runner/Testing Library. Bộ câu hỏi trong
`evaluation/` là benchmark trên nguồn demo giả lập, chưa chứng minh chất lượng Agent trên Olist hay KPI
thật. Tests không cần raw data trong `data/`.

Giữ ba lệnh discovery riêng, không thay bằng discovery toàn `backend/tests` vì có thể kéo integration vào
lượt chưa cấu hình nguồn. `-t backend` ghim package `tests` đúng trong checkout; `backend/tests/helpers/`
chỉ dành cho test. Architecture tests kiểm ranh giới dependency, vòng import và constructor không làm I/O;
chúng không đo chất lượng model.

Script wheel build/cài vào thư mục tạm, chạy ngoài checkout với SQLite/storage tạm, kiểm packaged
migrations, hợp đồng ngữ nghĩa đóng gói, API, MCP, console scripts và launcher cũ. Nó cần IPC local nhưng
không cần PostgreSQL/Ollama và không dùng dữ liệu hoặc `.env` thật. Không lấy việc editable chạy được làm
bằng chứng wheel độc lập chạy được.

Worker truy vấn canonical là `insightagent.database.postgres.worker`; `insightagent.live_worker` chỉ
chuyển tiếp `main` để giữ launcher cũ, không có executor hoặc policy thứ hai.

## Frontend local

Frontend trong `frontend/`: React + TypeScript, chọn nguồn, chat Agent và xem dữ liệu/evidence. Sau khi
chạy API trên cổng 8000, mở terminal khác:

```bash
cd frontend
npm ci
npm run dev
```

Mở `http://127.0.0.1:5173`. Xem [hướng dẫn frontend](../../frontend/README.md) để biết cấu trúc, proxy,
kiểm thử và giới hạn. Chart vẫn ngoài phạm vi hiện tại. Chat cần Ollama đang chạy với model `qwen3:4b-instruct`.

### Khi TestClient bị treo trong sandbox

Đã tái hiện trên FastAPI tối giản: `socket.socketpair()` tạo được nhưng `send()` bị
`PermissionError: Operation not permitted`. asyncio không đánh thức được thread event loop, dẫn đến treo
tại `TestClient.__enter__`, trước endpoint. `backend/tests/contracts/test_api.py` kiểm tra IPC trước và
báo lỗi môi trường ngay, không skip. Nếu API/MCP tests lỗi `socketpair.send` với `EPERM`, giữ preflight,
báo lỗi môi trường và kiểm chứng ở môi trường cho phép IPC; không skip test/sửa endpoint để che lỗi.
