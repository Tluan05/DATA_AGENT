# Cấu trúc sản phẩm và ranh giới module

Cập nhật 06/11/2026. InsightAgent dùng một Python package và một backend local,
có MCP server stdio và worker truy vấn cách ly. `backend/` chứa phần chạy phía
server, bao gồm API, Agent, MCP và các thành phần làm việc với database.

```text
DA_agent/
├── backend/
│   ├── src/insightagent/
│   │   ├── bootstrap.py             # Tạo dependency và quản lý startup
│   │   ├── api/                     # App, schemas, dependencies, routes HTTP
│   │   ├── services/                # Dataset, nguồn, schema, query, run
│   │   ├── agent/                   # Workflow, state, ports, prompts, answers
│   │   │   ├── planning/            # Models, grammar, grounding, compiler, context
│   │   │   └── providers/           # Adapter Groq
│   │   ├── mcp/                     # Client, server, contracts, tools
│   │   ├── database/
│   │   │   ├── catalog/             # Connection, schema, repositories, migrations
│   │   │   ├── postgres/            # Metadata, policy, executor, worker nguồn live
│   │   │   ├── warehouse/           # Spec bộ dữ liệu (Olist), loader ELT, CLI insightagent-load
│   │   │   └── duckdb/              # CSV ingest, integrity, policy, executor, worker
│   │   ├── evidence/                # Store và validation artifact
│   │   ├── semantic/                # Hợp đồng ngữ nghĩa đóng gói (contracts/*.toml) và loader
│   │   ├── domain/                  # DTO công khai, hợp đồng ngữ nghĩa (semantics.py) và lỗi nghiệp vụ
│   │   ├── core/                    # Settings, paths, hash, JSON, clock
│   │   └── analysis/                # EDA, pipeline và KPI tham chiếu
│   ├── tests/
│   │   ├── unit/
│   │   ├── contracts/               # HTTP/MCP/lifecycle, cần IPC local
│   │   ├── integration/             # PostgreSQL riêng, cấu hình tường minh
│   │   └── helpers/                 # Factory storage tạm và model/tool giả
│   └── scripts/                    # Chạy API/EDA, demo DB, seed, verify, smoke, benchmark
├── frontend/
├── evaluation/                     # Oracle, scoring, source verifier, benchmark
├── scripts/                        # Setup, runner/check adapters và kiểm wheel toàn repository
├── fixtures/
├── notebooks/
├── docs/
├── pyproject.toml                  # Package discovery trong backend/src
├── requirements.txt                # Một danh sách runtime dependencies
├── requirements-dev.txt            # Editable, test/notebook, công cụ build
├── Dockerfile
├── compose.yaml
└── alembic.ini
```

`sql_worker.py`, `live_worker.py` và `mcp_server/server.py` trong package chỉ còn
launcher tương thích. Implementation nằm trong `database/*/worker.py` và
`mcp/server.py`. Launcher chuyển tiếp `main`, không sao chép nghiệp vụ.

## Luồng và quy tắc phụ thuộc

```text
HTTP routes → application services → repositories / connectors / evidence
                    │
                    └─ RunService → Agent → MCP client
                                               │ stdio
                                         MCP server/tools
                                               │
                                        cùng các service
                                               │
                                    policy → worker → DB nguồn
```

- HTTP/MCP chuyển đổi hợp đồng và lỗi. Service không import FastAPI, MCP SDK hoặc
  trực tiếp phát SQLAlchemy SQL; repository sở hữu truy vấn catalog.
- Agent nhận model/tool qua port. Planner chuẩn bị schema/payload; provider xử lý
  HTTP/runtime/Pydantic. Agent được dùng policy PostgreSQL thuần, không mở DB,
  đọc credentials hoặc truy cập catalog.
- Registry giữ nguồn cho phép; schema service đọc metadata; query service giữ
  lock, kiểm policy, gọi executor rồi lưu evidence. `SourceService` là facade
  ghép ba use case, không nhân bản logic.
- Chỉ process cha ghi evidence sau phản hồi worker được xác nhận. Mất phản hồi
  không tự thực thi lại query. Catalog hoàn tất run/context/message/trace trong
  một transaction. MCP không gọi vòng qua HTTP.
- Public DTO không chứa kết nối; `SourceConfig` private ở `database/config.py`.
  Shared modules không tạo engine, đọc `.env` hoặc chạy process khi import.
- Hợp đồng ngữ nghĩa (`domain/semantics.py`) là dữ liệu thuần. Chỉ phía server (registry,
  demo, evaluation) đọc file hợp đồng qua `insightagent.semantic`; Agent nhận hợp đồng qua
  `semantics` của danh mục bảng/context và không import loader (test kiến trúc kiểm).

## Bootstrap và database

`bootstrap.create_services()` tạo storage, migrate catalog tuần tự, đăng ký nguồn
và inject dependency. Constructor service không tạo thư mục hoặc chạy migration.
Bundle sở hữu pool, có `close()` và dùng được như context manager:

```python
from pathlib import Path
from insightagent.bootstrap import create_services

# Root tường minh dùng SQLite cô lập, không đọc .env mặc định.
with create_services(Path("/tmp/insightagent-example-storage")) as services:
    print(services.sources.list_sources())
```

Migration đi cùng package database, hoạt động khi cài wheel ngoài checkout. Các
revision lịch sử giữ nguyên ID/nội dung. Không thêm schema hoặc di chuyển dữ liệu
catalog trong đợt này. `alembic.ini` là cấu hình phát triển; runner dùng connection
do catalog cung cấp.

Workspace root nhận marker InsightAgent, có thể chỉ định bằng
`INSIGHTAGENT_PROJECT_ROOT`. Storage được resolve riêng. Với wheel ngoài checkout,
truyền cấu hình và đường dẫn tuyệt đối tường minh.

| Thành phần DB | Nội dung |
| --- | --- |
| Catalog SQLite/PostgreSQL | Dataset/version, nguồn, conversation/run/message/trace |
| PostgreSQL nguồn `retail_demo` | Bốn bảng bán hàng và dữ liệu đã commit |
| DuckDB theo version | Bản phân tích của snapshot CSV đã xác minh |

`database/` chỉ chứa mã nguồn. Dữ liệu, `var/`, `outputs/`, secrets và volume giữ
vị trí/chính sách ignore cũ, không đưa vào package. README gốc tiếp tục rỗng.

## Chạy và kiểm chứng

Giữ `insightagent-analyze`, `insightagent-mcp`, `insightagent.api:create_app` và
launcher MCP/worker cũ. Module canonical: `insightagent.analysis.pipeline` và
`insightagent.mcp.server`. Các lệnh bên dưới chạy từ gốc repository.

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/unit -t backend -v
timeout -k 2s 120s .venv/bin/python -m unittest discover -s backend/tests/contracts -t backend -v
.venv/bin/python scripts/check_backend_distribution.py
```

PostgreSQL integration chạy riêng theo [hướng dẫn live](live-database.md); không
discover toàn `backend/tests` khi chưa cấu hình nguồn test. Wheel checker build/cài
trong venv `/tmp` riêng, không nạp `.pth` source editable; cả process MCP/worker con
dùng interpreter đó. Kiểm CLI/API/migration/worker/MCP và mượn runtime dependencies
đã có trong `.venv`, không tải dependency từ Internet.

AST tests chặn phụ thuộc sai tầng và vòng import tĩnh. Refactor giữ endpoint, MCP
payload, SQL policy, evidence, prompt version và ngân sách model. Đổi vị trí file
làm implementation hash thay đổi; không sửa metadata benchmark lịch sử hoặc gán
điểm cũ cho bản mới. Xem [báo cáo tái cấu trúc](../reports/tai_cau_truc_2026-11-06.md).

Sau bước chuyển module, đợt rà soát bổ sung kiểm literal/logic/kỳ/sort của Agent,
envelope model/MCP, binding catalog và vòng đời demo/UI. Đây là các sửa lỗi có
regression riêng, không phải thay đổi folder đơn thuần. Chi tiết và đối chiếu
kết quả tại [báo cáo rà soát](../reports/ra_soat_sau_tai_cau_truc_2026-11-06.md).

## Phân nhóm file hỗ trợ sau rà soát toàn repository

Các script riêng backend nằm ở `backend/scripts/`, gọi runtime qua package đã
cài editable. Không thêm bản sao/wrapper ở root:

| Vị trí | File và trách nhiệm |
| --- | --- |
| `backend/scripts/` | `run_live_api.py`, `run_analysis.py`: chạy API/EDA bằng cấu hình tường minh |
| `backend/scripts/` | `demo_database.py`, `seed_retail_samples.py`, `verify_retail_samples.py`: vòng đời demo và kiểm chứng dữ liệu mẫu |
| `backend/scripts/` | `smoke_local_agent.py`, `benchmark_ingestion.py`: kiểm luồng Agent thật và đo ingest theo yêu cầu |
| `scripts/` | `run_checks.py`, `checks/`: điều phối kiểm chứng toàn repository và báo cáo; xem [hướng dẫn](testing.md) |
| `scripts/` | `setup_env.py`: chuẩn bị cấu hình Compose của repository |
| `scripts/` | `check_backend_distribution.py`: build/cài wheel ngoài checkout, dùng metadata/fixtures chung |

Ví dụ xem tùy chọn mà không khởi động API, model hoặc database:

```bash
.venv/bin/python backend/scripts/run_live_api.py --help
.venv/bin/python backend/scripts/demo_database.py --help
```

CI và tests dùng đường dẫn mới. Các câu lệnh trong báo cáo lịch sử giữ vị trí
tại mốc đã ghi; hướng dẫn chạy hiện tại nằm trong `docs/engineering/`.

Frontend giữ mã theo feature; `src/lib/types.ts` chứa kiểu ô dữ liệu dùng chung,
`src/features/live/types.ts` chứa hợp đồng evidence live. `DataTable` không cần
import kiểu từ feature CSV. TypeScript kiểm cả import/parameter không dùng.

`evaluation/` giữ oracle/scoring riêng, không được đóng vào wheel runtime.
`fixtures/` dùng chung cho tests/analysis/benchmark; `notebooks/` trình bày EDA.
Pyproject, requirements, Docker/Compose, CI và Alembic config vẫn ở root vì phục
vụ cả workspace/package. Báo cáo hạn chế bản 0.2 trước đây tên `fiixloi.md` đã
chuyển về [reports/han_che_2026-10-28.md](../reports/han_che_2026-10-28.md); nội dung
lịch sử giữ nguyên, chỉ sửa bốn đường dẫn link theo vị trí mới.

Không dọn `data/`, `var/`, `outputs/`, secrets, volume hoặc artifacts lịch sử để
làm cây thư mục ngắn hơn. `.venv`, cache Python, `node_modules`, `dist` và metadata
tool được giữ theo vòng đời của chúng; các sản phẩm sinh tự động đã có ignore.
