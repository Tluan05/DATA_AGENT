# Kế hoạch hợp nhất về một luồng database — 25/11/2026

## 1. Mục tiêu

Bỏ luồng CSV (tải file → DuckDB → người dùng tự viết SQL), chỉ giữ **một luồng database**: dữ liệu
được nạp vào PostgreSQL bằng pipeline quản trị, người dùng hỏi đáp tiếng Việt với Agent trên dữ liệu
thật có hợp đồng nghiệp vụ, mọi con số truy được về evidence và về file nguồn đã nạp.

**Quyết định đã chốt (25/11/2026):**

| Câu hỏi | Lựa chọn |
| --- | --- |
| Dữ liệu nạp trước | **Olist** (9 bảng, có khóa ngoại). Online Retail II để giai đoạn sau, khi KPI được phê duyệt |
| Cách Agent hiểu dữ liệu mới | **Semantic layer cấu hình** theo từng nguồn, không hard-code thêm |
| Cách nạp dữ liệu | **Pipeline admin bằng CLI** (ELT có kiểm chất lượng và lineage); bỏ upload trên giao diện |
| Database demo `retail` giả lập | **Giữ làm nguồn test/benchmark** có đáp án chuẩn; Olist là dữ liệu thật để dùng và demo |

## 2. Kiến trúc đích

```
data/olist/*.csv (giữ nguyên byte, chỉ đọc)
   │  insightagent-load olist   (CLI admin; kiểm SHA-256 theo manifest)
   ▼
PostgreSQL "warehouse" (tách khỏi DB catalog của ứng dụng)
   ├─ meta.load_batches / meta.dq_results  ← lineage: file, SHA-256, số dòng, kết quả kiểm chất lượng
   ├─ raw_olist.*   ← nạp nguyên văn (cột text), thêm _load_id
   └─ olist.*       ← kiểu dữ liệu chuẩn, PK/FK, index; role insight_reader chỉ đọc schema này
   ▲
semantic/contracts/olist-v1.toml ← hợp đồng ngữ nghĩa: thực thể, nhãn tiếng Việt, cột, metric KPI (ghim SHA-256)
   │
Agent (LLM local Qwen3 4B Instruct qua Ollama) → grammar/grounding/compiler/policy đọc hợp đồng → MCP → worker chỉ đọc → evidence
   (evidence ghi thêm load_id + SHA-256 file nguồn của lần nạp đang dùng)
```

Nguồn `retail` demo vẫn chạy cùng cơ chế, với hợp đồng `semantic/contracts/retail-demo-v1.toml`.

## 3. Hiện trạng cần xử lý

**Agent gắn cứng vào schema demo.** Khoảng 140 chỗ trong `grammar.py` (36), `postgres/policy.py` (19),
`grounding.py` (15), `compiler.py` (11), `prompts.py` (8), `answers.py` (4), `models.py` (enum metric):
tên bảng `order_lines`/`orders`, cột `net_amount`, `eligible`, `currency`, mã GBP/USD, từ vựng
"khu vực", "ngành hàng"… Đây là phần việc lớn và rủi ro nhất.

**Luồng CSV cần gỡ** (khoảng 1.240 dòng backend):
- `services/datasets.py`, `file_queries.py`, `dataset_context.py`;
- `database/duckdb/*`, launcher `sql_worker.py`;
- `mcp/tools/datasets.py`, `api/routes/datasets.py`; MCP client đang bắt buộc 2 tool CSV;
- frontend `features/datasets`, `features/queries`, tab CSV trong `WorkspacePage`;
- `evaluation/run_baseline.py`, `run_mcp_baseline.py`, `questions.json`, `fixtures/kpi_reference.csv`;
- bảng catalog `datasets`/`dataset_versions`; các test/tài liệu tương ứng.

**Chất lượng dữ liệu Olist** (đo ngày 25/11/2026):

| Vấn đề | Số liệu | Cách xử lý |
| --- | --- | --- |
| Mã bưu chính có số 0 đầu | 23.995 khách | Kiểu `text`, không ép số |
| `review_id` trùng | 814 | PK `(review_id, order_id)` |
| Đơn có nhiều review | 551 | Metric review tính theo đơn phải định nghĩa rõ |
| Tọa độ trùng theo mã bưu chính | 981.148 dòng | Chỉ giữ ở `raw`; Agent chưa dùng ở giai đoạn này |
| Sản phẩm thiếu ngành hàng | 610 / 32.951 | Giữ `NULL`, hiển thị "chưa phân loại" |
| Ngành hàng thiếu bản dịch | 2 | Bổ sung trong hợp đồng ngữ nghĩa, không sửa file gốc |
| Đơn không có dòng hàng | 775 | Ảnh hưởng định nghĩa "số đơn"/doanh thu |
| "Khách hàng" có 2 nghĩa | 99.441 `customer_id` / 96.096 `customer_unique_id` | Hợp đồng phải chốt nghĩa |
| Kỳ dữ liệu | 09/2016 → 10/2018; tháng đầu/cuối không đầy đủ | Ghi giới hạn kỳ trong hợp đồng |
| Khóa ngoại `order_items` → orders/products/sellers | 0 dòng mồ côi | Tạo FK thật |

## 4. Các giai đoạn

Thứ tự đảm bảo ứng dụng luôn có một đường dữ liệu hoạt động: Agent chạy được trên Olist **trước**
khi gỡ luồng CSV.

### P0 — Chuẩn bị (nhỏ)

- Commit hiện trạng; ghi quyết định kiến trúc (ADR) trong `docs/engineering/architecture-decisions.md`.
- Cập nhật AGENTS.md: bỏ quy tắc về DuckDB/CSV và launcher `sql_worker.py` (theo quyết định gỡ luồng CSV).

### P1 — Semantic layer, giữ nguyên hành vi (lớn, rủi ro cao nhất)

**Trạng thái: hoàn thành 25/11/2026.** Hợp đồng đặt ở `backend/src/insightagent/semantic/contracts/`
(`retail-demo-v1.toml`); `semantic_sha256` trong `sources.json` là tùy chọn để cấu hình cũ vẫn chạy.
Bằng chứng nghiệm thu: test hiện có đạt không đổi kỳ vọng (chỉ thêm tham số hợp đồng ở lời gọi
helper), đối chiếu trước/sau trên kế hoạch đã lưu trùng khớp, `regression` và `model-smoke` 6/6 đạt;
xem [lịch sử thay đổi](../history/changelog.md). Benchmark coverage không chạy lại vì request gửi
model không đổi.

- Định nghĩa `SemanticContract` (Pydantic, `domain/`) và file `semantic/retail_demo.toml` mô tả đúng
  những gì đang hard-code: thực thể và nhãn, vai trò cột, metric (SUM/COUNT DISTINCT, bảng gốc, điều
  kiện bắt buộc như `eligible`, luật tiền tệ, cột thời gian), giới hạn ("không có giá vốn").
- `sources.json` trỏ tới file hợp đồng và ghim SHA-256 (đúng quy tắc AGENTS.md về semantic mapping).
- Chuyển grammar, grounding, compiler, SQL policy, answers và enum metric sang đọc hợp đồng. Prompt chỉ
  đổi nếu bắt buộc (khi đó tăng `PROMPT_VERSION`).
- **Cổng nghiệm thu:** toàn bộ test hiện có đạt **không sửa expectation**; chạy lại offline mọi kế hoạch
  đã lưu (63 kế hoạch đúng) cho kết quả y hệt; `model-smoke` 6/6; benchmark `coverage` không tệ hơn.

### P2 — Warehouse và pipeline nạp Olist (vừa)

**Trạng thái: hoàn thành 25/11/2026.** Khác dự kiến: cổng warehouse mặc định 5434 (5433 thường bị dùng);
role đọc do CLI tạo bằng `--reader-password-file`; lineage nằm trong trường `lineage` của evidence. Xem
[warehouse và nạp Olist](../engineering/warehouse.md).

- Service `warehouse` trong Docker Compose (PostgreSQL 17, volume riêng); tách hẳn khỏi DB catalog.
- CLI `insightagent-load olist --source data/olist`:
  1. Kiểm SHA-256 từng file theo manifest; trùng lần nạp thành công trước thì bỏ qua (idempotent).
  2. Tạo `meta.load_batches` (load_id, file, SHA-256, số dòng, thời điểm, trạng thái).
  3. `COPY` nguyên văn vào `raw_olist.*` (cột text + `_load_id`).
  4. Biến đổi sang `olist.*` có kiểu, PK/FK, index trên cột khóa ngoại; xây bảng mới rồi đổi tên
     trong một transaction để người đọc không thấy dữ liệu dở.
  5. Kiểm chất lượng (số dòng khớp, PK duy nhất, tỷ lệ FK, giá trị bắt buộc, miền giá trị trạng thái),
     ghi `meta.dq_results`; lỗi nghiêm trọng thì không công bố lần nạp.
- Role `insight_reader` chỉ đọc schema `olist`, `statement_timeout`, `default_transaction_read_only`.
- Evidence của nguồn live ghi thêm `load_id` và SHA-256 file nguồn của lần nạp đang dùng.
- **Cổng nghiệm thu:** nạp lại cùng file không tạo dữ liệu trùng; số dòng `olist.*` khớp CSV (trừ dòng
  bị loại có ghi lý do); integration test trên PostgreSQL tạm; không ghi đè `data/`.

### P3 — Hợp đồng Olist và Agent trên dữ liệu thật (vừa)

**Trạng thái: đã triển khai 25/11/2026, chưa nghiệm thu.** Smoke trên Olist chưa chạy lại đủ (Groq hết hạn mức
ngày; Agent nay dùng model local) và còn 14 phát hiện review cần sửa, trong đó 4 phát hiện có thể trả số sai trên Olist.

- `semantic/olist.toml`: nhãn tiếng Việt (đơn hàng, dòng hàng, sản phẩm, ngành hàng, người bán, khách
  hàng, thanh toán, đánh giá, bang, thành phố…), vai trò cột, giới hạn kỳ.
- Đăng ký nguồn Olist; bắt đầu với phép đọc **không phải KPI** (đếm, liệt kê, nhóm theo chiều) trong
  lúc chờ phê duyệt KPI (mục 5). KPI chưa duyệt giữ `business_approved=false`, Agent hỏi lại.
- Giao diện: tab Database chọn được nguồn Olist.
- **Cổng nghiệm thu:** smoke với model local trên Olist; không có câu trả lời số liệu sai trên bộ câu hỏi mới.

### P4 — Gỡ luồng CSV (vừa)

**Trạng thái: hoàn thành 25/11/2026.** Khác dự kiến: theo quyết định của người dùng, module EDA Online
Retail II (`analysis/`, notebook, `insightagent-analyze`, `run_analysis.py`) cũng bị gỡ thay vì giữ tạm.
Metadata catalog CSV được **đổi tên** thành bảng `legacy_csv_*` (migration `0004`) thay vì xuất ra file:
không mất dòng nào, migration không đọc/ghi file. Evidence CSV lịch sử vẫn đọc được qua `/results`.
Baseline SQL CSV không có bản thay thế trên database demo trong đợt này (benchmark live vẫn chạy trên demo).

- Xóa code, route, tool MCP, frontend, test và baseline CSV liệt kê ở mục 3; MCP client chỉ còn yêu cầu
  3 tool nguồn live; cập nhật contract test và `docs/engineering/mcp-tools.md` (bảng mã lỗi).
- Migration Alembic mới bỏ bảng `datasets`/`dataset_versions` (không sửa revision cũ); xuất metadata
  hiện có ra file lưu trữ trước khi bỏ. **Không xóa** `var/datasets`, `data/`, `outputs/` lịch sử.
- Evidence CSV cũ: giữ khả năng đọc artifact lịch sử hoặc ghi rõ là ngừng hỗ trợ (chốt khi làm).
- Thay baseline SQL CSV bằng baseline SQL tham chiếu trên database demo.
- `analysis/` (EDA Online Retail II đọc CSV): giữ tạm cho giai đoạn Online Retail II, tách khỏi luồng
  sản phẩm; quyết định gỡ hay chuyển sang đọc warehouse khi làm Online Retail II.
- **Cổng nghiệm thu:** `regression` đầy đủ đạt; không còn import DuckDB trong runtime; wheel và
  Compose hợp lệ.

### P5 — Đánh giá và tài liệu (vừa)

- Bộ câu hỏi Olist với đáp án chuẩn tính bằng Python từ CSV gốc (độc lập với SQL của hệ thống), có
  nhóm hỏi tự nhiên, câu hỏi hệ thống và prompt injection như bộ `coverage`.
- **Một phần câu hỏi do người dùng tự viết và khóa hash trước khi chạy**, để có tập mù thật.
- Cập nhật hợp đồng V1, hướng dẫn live, cấu trúc dự án, README (khi được yêu cầu).

## 5. Quyết định nghiệp vụ cần chốt (trước khi bật KPI Olist)

Đề xuất mặc định, **chưa phê duyệt** cho tới khi người dùng xác nhận:

| KPI | Đề xuất | Lựa chọn khác |
| --- | --- | --- |
| Đơn hợp lệ | Trạng thái khác `canceled`, `unavailable` | Chỉ `delivered` (96.478 đơn) |
| Số đơn | `COUNT(DISTINCT order_id)` của đơn hợp lệ | — |
| Doanh thu | `SUM(order_items.price)` của đơn hợp lệ, BRL, không gồm phí vận chuyển | `SUM(payment_value)` (gồm phí và lãi trả góp) |
| Phí vận chuyển | Metric riêng `SUM(order_items.freight_value)` | Gộp vào doanh thu |
| Số lượng bán | Số dòng `order_items` (mỗi dòng là 1 đơn vị) | — |
| Số khách hàng | `COUNT(DISTINCT customer_unique_id)` (người thật) | `customer_id` (theo đơn) |
| Thời gian | `order_purchase_timestamp` | Ngày giao hàng |
| Điểm đánh giá | `AVG(review_score)` theo đơn (cần thêm phép AVG vào grammar/policy) | Để sau |

## 6. Rủi ro và cách giảm

| Rủi ro | Giảm thiểu |
| --- | --- |
| Tách semantic layer làm đổi hành vi Agent | P1 chỉ di chuyển, không đổi; gate bằng toàn bộ test + chạy lại offline kế hoạch đã lưu + benchmark |
| Grammar tiếng Việt chưa đủ từ vựng cho Olist | Từ vựng nằm trong hợp đồng; lưới an toàn `unbound_literals` hỏi lại thay vì trả số sai |
| Truy vấn chậm trên bảng 100K+ dòng | Index khóa ngoại, `statement_timeout`, giới hạn 4 bảng/JOIN như hiện tại |
| Context gửi model lớn hơn (9 bảng) | Bước chọn bảng chỉ nạp schema bảng được chọn; ngân sách 7.000 byte của model local kiểm trước khi gửi |
| Model local nhỏ (4B) kém hơn model cloud | Ràng buộc schema cứng, grammar/hợp đồng nhận điều kiện; đo bằng benchmark riêng |
| Dữ liệu cá nhân (thành phố, mã bưu chính) | Chỉ chạy local, không gửi dòng dữ liệu cho LLM (đã đúng theo thiết kế) |

## 7. Ngoài phạm vi lần này

Online Retail II (chờ KPI), dữ liệu tọa độ, xác thực đa người dùng, lịch nạp tự động, CDC/streaming,
kho dữ liệu cloud.

## 8. Ước lượng tương đối

P1 lớn nhất (khoảng 40% công sức), P2 và P3 mỗi phần khoảng 20%, P4 khoảng 15%, P0 và P5 phần còn lại.
Mỗi giai đoạn là một hoặc vài commit riêng, có cổng nghiệm thu trước khi sang giai đoạn sau.
