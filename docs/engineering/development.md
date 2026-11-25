# Chạy InsightAgent ở môi trường phát triển

Cần Python 3.11+; bản phát triển dùng Python 3.12 theo `.python-version`. Docker Compose chỉ cần khi chạy PostgreSQL. `README.md` ở gốc được giữ rỗng theo yêu cầu; tài liệu vận hành nằm tại đây.

Mã Python hiện nằm trong `backend/src/insightagent/`, vẫn là một package và một
ứng dụng modular monolith. `api/` và `mcp/` chuyển hợp đồng vào `services/`;
`agent/` lập kế hoạch qua ports, `database/` sở hữu connector/policy/worker và
catalog, `evidence/` quản lý artifact, `analysis/` giữ pipeline EDA. Frontend,
scripts vận hành và evaluator vẫn ở các thư mục riêng tại root repository.

Nguồn PostgreSQL demo và Agent (LLM Groq) có [hướng dẫn riêng](live-database.md), dùng
script cấu hình tường minh để không chạm `.env`/catalog thật. Regression hiện có
thêm fake LLM; integration nguồn live chạy riêng với PostgreSQL thử nghiệm.

## Chạy local

Chạy lệnh từ gốc repository trừ khi ghi rõ. Dùng `.venv` hiện có; chỉ tạo/cài khi cần.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/uvicorn insightagent.api:create_app --factory --host 127.0.0.1 --port 8000
```

Mặc định metadata ở `var/catalog.sqlite3`, CSV/DuckDB/evidence ở `var/`; toàn bộ thư mục này bị Git bỏ qua. API docs tương tác ở `http://127.0.0.1:8000/docs`. Gửi thử một CSV:

Khi khởi động local, API đọc `.env` ở gốc dự án một lần; biến môi trường của tiến trình được ưu tiên. Nếu có `DATABASE_URL`, catalog dùng URL đó; nếu không, cấu hình PostgreSQL local cần đủ `POSTGRES_USER`, `POSTGRES_DB` và `POSTGRES_PASSWORD`. Trong Compose, secret file được ưu tiên cao nhất và host PostgreSQL là `db`. Test truyền thư mục dữ liệu tạm cho `create_app()` nên không đọc `.env` của máy phát triển.

`requirements.txt` liệt kê trực tiếp thư viện runtime và phiên bản. `pyproject.toml` đọc danh sách đó khi đóng gói InsightAgent; không cần duy trì hai danh sách trùng nhau. `requirements-dev.txt` cài package editable và thêm notebook/test. Docker cài package từ `pyproject.toml`, nên chỉ nhận runtime dependencies. Khi đổi `requirements.txt`, cài lại môi trường local hoặc rebuild image.

Sau khi đổi layout, cài lại editable để Python trỏ đến `backend/src`. Hai console
scripts `insightagent-analyze`, `insightagent-mcp` và factory
`insightagent.api:create_app` giữ nguyên. Module canonical tương ứng là
`insightagent.analysis.pipeline`, `insightagent.mcp.server`, `insightagent.api.app`.

### Bootstrap và dependency injection

`create_services()` là composition root cho API/MCP/tests: chuẩn bị storage, chạy
migration catalog tuần tự rồi đăng ký metadata nguồn. Constructor của
`DatasetService`, `SourceService`, `RunService` và `EvidenceStore` chỉ nhận dependency,
không tự mở nguồn, ghi file hoặc migrate. Không tạo `DatasetService(root)` như
hướng dẫn cũ; với script kiểm chứng dùng factory và luôn đóng bundle:

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from insightagent.bootstrap import create_services

with TemporaryDirectory() as directory:
    with create_services(Path(directory)) as services:
        datasets = services.datasets
        # Chỉ ingest/query khi chủ động gọi use case trên storage tạm.
```

Truyền root tường minh không nạp `.env` hay nguồn live từ môi trường mặc định.
Chỉ truyền `sources_config` của instance được phép khi cần PostgreSQL; API tạo
runner và inject model/client factories, MCP không tự khởi tạo Agent. Các revision
migration giữ nguyên và được đóng gói dưới
`backend/src/insightagent/database/catalog/migrations/`; không sửa DB thật để đổi schema.

```bash
curl -F 'file=@fixtures/kpi_reference.csv' http://127.0.0.1:8000/datasets
```

Lấy `dataset_id` từ phản hồi rồi truy vấn version 1:

```bash
curl -H 'Content-Type: application/json' \
  -d '{"sql":"SELECT COUNT(*) AS value FROM records"}' \
  http://127.0.0.1:8000/datasets/DATASET_ID/versions/1/query
```

Các cột sau chuẩn hóa được trả trong profile. Tiền đang giữ dạng chuỗi; phép tính demo phải dùng `TRY_CAST` và chỉ được áp dụng khi định nghĩa nghiệp vụ của fixture cho phép. Các API còn có `GET /health`, `GET /datasets/{id}`, `GET /datasets/{id}/versions/{version}` và `GET /results/{result_id}`.

## Chạy với Compose

`/health` chưa phải readiness của database/storage; cần kiểm chứng các thành phần này riêng.

```bash
python3 scripts/setup_env.py
docker compose config --quiet
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8000/health
```

Compose chạy PostgreSQL và API, chỉ publish API trên `127.0.0.1`. Volume `postgres_data` giữ metadata; `var/` trên host giữ CSV, DuckDB và evidence. Lệnh setup tạo `.env` chứa cấu hình không nhạy cảm và `.secrets/postgres_password` chứa mật khẩu ngẫu nhiên 64 ký tự hex. Cả hai file có quyền `600`, không được commit hoặc đưa vào Docker build context; `.secrets/` có quyền `700`. Script không ghi đè cấu hình đã có.

Compose gắn secret vào đúng hai service cần dùng; mật khẩu không nằm trong `compose.yaml`, `.env`, `DATABASE_URL` hay output `docker compose config`. API chạy bằng UID/GID của người dùng tạo cấu hình, dùng filesystem chỉ đọc ngoài `var/` và `/tmp`, bỏ Linux capabilities và chặn leo thang quyền. PostgreSQL không mở cổng ra host. Cấu hình này dành cho **local development**: API chưa có đăng nhập/phân quyền người dùng, nên không publish cổng ra mạng ngoài hoặc Internet. Dừng service bằng `docker compose down`; lệnh này giữ volume dữ liệu. Khi đã có volume PostgreSQL, không đổi riêng file secret: cần đổi mật khẩu của role trong database đồng bộ với secret.

Compose dùng `INSIGHTAGENT_POSTGRES_DB` và `INSIGHTAGENT_POSTGRES_USER` (mặc định `insightagent`) để tránh va chạm với cấu hình PostgreSQL local. `scripts/setup_env.py` tạo `APP_UID`/`APP_GID` của máy; nếu dùng `.env` cũ thiếu hai biến này, Compose mặc định `1000:1000`, cần kiểm tra quyền ghi `var/` trên máy khác. Không ghi mật khẩu DB vào `.env` khi chạy Compose; giữ mật khẩu trong `.secrets/postgres_password`.

## Kiểm chứng

Có runner chung để chọn mức kiểm tra và lưu JSON/log bền trong `outputs/test-runs/`:
`.venv/bin/python scripts/run_checks.py quick` hoặc
`.venv/bin/python scripts/run_checks.py regression`. Xem [hướng dẫn test và báo cáo](testing.md)
cho smoke sáu lượt, browser thật, benchmark riêng, điều kiện môi trường và artifact CI.
Các lệnh riêng bên dưới vẫn dùng được khi điều tra lỗi.

Tests/smoke tests dùng SQLite và `data_root`/thư mục tạm riêng, không ghi fixture
vào storage thật. Cấu hình mặc định có thể đọc `.env` và kết nối database thật;
MCP dùng `--data-root` để cô lập storage (xem [hướng dẫn MCP](mcp-tools.md)).

| Thay đổi | Kiểm tra phù hợp |
| --- | --- |
| Unit/service/policy/migration/kiến trúc | `timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/unit -t backend -v` |
| API/MCP/run contracts, cần IPC | `timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/contracts -t backend -v` |
| PostgreSQL integration | Đặt `INSIGHTAGENT_TEST_SOURCES` của demo riêng, rồi chạy `timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/integration -t backend -v` |
| SQL/KPI/ingest ảnh hưởng phép tính | `.venv/bin/python evaluation/run_baseline.py` |
| MCP/context/service MCP | `timeout -k 2s 75s .venv/bin/python evaluation/run_mcp_baseline.py` |
| Dependency Python | `.venv/bin/python -m pip check` |
| Đóng gói/entrypoint/worker | `.venv/bin/python scripts/check_backend_distribution.py` |
| Frontend | Trong `frontend/`: `npm test` và `npm run build` |
| Compose/config | `docker compose config --quiet`; runtime khi tác vụ yêu cầu |
| Chỉ tài liệu | Kiểm tra link, lệnh và tính nhất quán, không cần toàn bộ test suite |

Backend tests dùng unittest, frontend dùng Node test runner/Testing Library;
không mặc định dùng pytest chỉ vì kế hoạch đề xuất. Bộ câu hỏi trong `evaluation/`
là benchmark kỹ thuật trên fixture giả lập, chưa chứng minh chất lượng Agent
hoặc kiểm định KPI của Online Retail II. Tests và baseline không cần raw data.

Giữ ba lệnh discovery riêng, không thay bằng discovery toàn `backend/tests` vì
có thể kéo PostgreSQL integration vào lượt chưa cấu hình nguồn. `-t backend`
ghim package `tests` đúng trong checkout; `backend/tests/helpers/` là helper kiểm thử,
không được import vào runtime. Architecture tests kiểm ranh giới dependency,
vòng import và constructor không làm I/O; chúng không đo chất lượng model.

Script wheel build/cài vào thư mục tạm, chạy ngoài checkout với SQLite/storage
tạm, kiểm packaged migrations, API, CLI, MCP, worker DuckDB và launcher cũ. Nó cần
IPC local nhưng không cần PostgreSQL/Groq và không dùng dữ liệu hoặc `.env` thật.
Không lấy việc editable chạy được làm bằng chứng wheel độc lập chạy được.

EDA cần `data/online_retail_II.csv`; khi kiểm chứng, thay `<thu_muc_tam>` bằng thư mục
đầu ra tạm riêng:

```bash
.venv/bin/python -m insightagent.analysis.pipeline --output-dir <thu_muc_tam>
```

Không cần chạy EDA toàn bộ hoặc gọi model trả phí cho sửa tài liệu/UI đơn thuần.
Khi chạy nguồn lớn, dùng `.venv/bin/python backend/scripts/benchmark_ingestion.py --source path.csv`
để đo thời gian/RAM trước khi thay đổi cách đọc. Script chỉ ghi vào thư mục tạm và xóa khi xong.

Trên máy phát triển hiện tại, bản CSV demo 90,5 MiB / 1.067.371 record được nạp trong 2,21 giây, RAM tiến trình đỉnh 441,4 MiB (Linux `ru_maxrss`). Đây là một phép đo tham khảo, không phải cam kết hiệu năng đa máy hoặc đa request. Chi phí tạo DuckDB và đếm trùng vẫn đáng kể; cần đo lại khi thay đổi schema hoặc tăng giới hạn upload.

## Frontend local

Frontend cơ bản nằm trong `frontend/`: React + TypeScript, kết nối API thật cho upload CSV, profile, version, SQL và evidence. Sau khi chạy API trên cổng 8000, mở terminal khác:

```bash
cd frontend
npm ci
npm run dev
```

Mở `http://127.0.0.1:5173`. Xem [hướng dẫn frontend](../../frontend/README.md) để biết cấu trúc, proxy, kiểm thử và giới hạn. Giao diện có cả CSV và chat/xem dữ liệu PostgreSQL; chart vẫn ngoài MVP hiện tại. Luồng live cần đăng ký nguồn và API key Groq theo hướng dẫn riêng.

## Checksum DuckDB và timeout worker (21/10/2026)

Migration `0002` thêm `analytics_sha256` (nullable cho version cũ). Ingest mới tính
SHA-256 sau CHECKPOINT/đóng DuckDB. Truy vấn kiểm tra cả CSV và DuckDB; evidence
mới chứa cả `source_sha256` và `analytics_sha256`. File DuckDB bị sửa trả
`ANALYTICS_CHANGED`; version chưa có checksum trả `ANALYTICS_UNVERIFIED`.
Checksum phát hiện thay đổi so với catalog tin cậy, không thay thế phân quyền
filesystem; không hỗ trợ sửa trực tiếp file phân tích trong lúc truy vấn.

Không backfill hash từ DuckDB cũ chưa được xác minh. Để khôi phục, gọi
`service.rebuild_verified_version(dataset_id, version)` trên `DatasetService`
được cấu hình đúng storage/catalog. Hàm xác minh CSV nguồn rồi ingest thành
**version mới**, giữ nguyên file và metadata version cũ. Người dùng cần chuyển
sang version mới. CSV không khớp hash bị từ chối. Việc cập nhật này không tự chạy
rebuild trên dữ liệu hiện có. API upload thêm version cũng có thể dùng để nhập lại
CSV nguồn tin cậy.

SQL chạy bằng subprocess Python riêng, DuckDB read-only, external access bị tắt,
RAM 256 MB và hai threads. Deadline mặc định 5 giây bao gồm khởi động worker,
SQL, fetch/serialize và nhận kết quả; không bao gồm kiểm tra policy/hash ở process
cha. Quá hạn: terminate, chờ tối đa 0,5 giây, kill nếu cần và thu hồi worker.
Chỉ process cha ghi evidence khi nhận kết quả thành công; timeout trả
`QUERY_TIMEOUT` (HTTP 422 theo hợp đồng lỗi query hiện có). Đây chưa phải hệ thống
job/queue, hủy run theo người dùng hoặc giới hạn tổng số worker đồng thời.

Worker canonical là `insightagent.database.duckdb.worker` và
`insightagent.database.postgres.worker`. Các module `insightagent.sql_worker`,
`insightagent.live_worker` chỉ chuyển tiếp `main` để giữ launcher cũ, không có
executor hoặc policy thứ hai.

### Khi TestClient bị treo trong sandbox

Đã tái hiện trên FastAPI tối giản: `socket.socketpair()` tạo được nhưng `send()`
bị `PermissionError: Operation not permitted`. asyncio không đánh thức được
thread event loop, dẫn đến treo tại `TestClient.__enter__`, trước endpoint.
`backend/tests/contracts/test_api.py` hiện kiểm tra IPC trước và báo lỗi môi trường ngay, không skip
hai test API. Nếu API/MCP tests lỗi `socketpair.send` với `EPERM`, giữ preflight,
báo lỗi môi trường và kiểm chứng ở môi trường cho phép IPC khi có thể; không skip
test/sửa endpoint để che lỗi hoặc báo suite đạt khi chưa chạy đạt. Chạy bộ test
trong môi trường cho phép IPC local:

```bash
timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/unit -t backend -v
timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/contracts -t backend -v
.venv/bin/python evaluation/run_baseline.py
```

Tests dùng SQLite/file tạm, không dùng `.env` hay PostgreSQL thật. Timeout ngoài
của runner ngăn một lỗi treo mới làm kẹt cả phiên kiểm thử. Test SQL quá hạn dùng
CSV có 80.000 giá trị khác nhau và truy vấn chuỗi nặng; kiểm tra worker đã thoát,
không có evidence thành công và truy vấn kế tiếp hoạt động.
