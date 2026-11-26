# InsightAgent

[![CI](https://github.com/Tluan05/DATA_AGENT/actions/workflows/checks.yml/badge.svg)](https://github.com/Tluan05/DATA_AGENT/actions/workflows/checks.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-agent-1C3C3C)
![Ollama](https://img.shields.io/badge/LLM-Qwen3%204B%20local-000000?logo=ollama&logoColor=white)
![React](https://img.shields.io/badge/React-19%20%2B%20TypeScript-61DAFB?logo=react&logoColor=black)

**Agent phân tích dữ liệu bán lẻ bằng tiếng Việt, chạy hoàn toàn trên máy local. Mỗi con số trả lời đều
truy được về bằng chứng truy vấn.**

Người dùng hỏi bằng tiếng Việt, ví dụ "Số đơn hàng theo trạng thái", "Có bao nhiêu người bán ở tiểu bang SP?".
Agent trả lời bằng số liệu kèm SQL đã chạy, phiên bản schema, lần nạp dữ liệu và checksum của kết quả.
LLM chỉ lập kế hoạch truy vấn, còn backend kiểm chứng kế hoạch, sinh SQL và tính toán. Câu hỏi chưa đủ căn
cứ thì Agent hỏi lại thay vì đoán.

![Giao diện: hỏi Agent, câu trả lời kèm nút xem kết quả và evidence](assets/ui-demo.png)

## Vấn đề và cách tiếp cận

Text-to-SQL bằng LLM thường có hai lỗi nguy hiểm với dữ liệu kinh doanh:
- SQL đúng cú pháp nhưng sai nghĩa, ví dụ bỏ mất một điều kiện lọc nên ra con số của cả bảng.
- Model tự diễn giải số liệu, ra con số không có trong dữ liệu.

InsightAgent tách vai trò để model nhỏ chạy local (4B tham số) vẫn an toàn:

| Bước | Ai làm | Cách kiểm soát |
|---|---|---|
| Hiểu câu hỏi | LLM | Chỉ chọn bảng và điền `QueryPlan` có cấu trúc. JSON schema được ghim theo câu hỏi nên model không sinh được giá trị ngoài phạm vi. |
| Chứng minh kế hoạch | Backend (grounding) | Grammar tiếng Việt đối chiếu kế hoạch với câu hỏi theo hai chiều: không thêm, không bỏ điều kiện. Thiếu căn cứ thì hỏi lại. |
| Sinh SQL | Backend (compiler) | Dựng SQL từ AST (sqlglot), JOIN theo khóa ngoại đã xác minh. Model không viết SQL. |
| Thực thi | Worker cô lập | Role chỉ đọc, transaction read-only, timeout 5 giây, giới hạn 2 MiB kết quả. |
| Trả lời | Backend | Câu trả lời dựng từ evidence đã lưu, không qua LLM. |

## Điểm kỹ thuật nổi bật

- **Evidence-first:** mỗi kết quả là một artifact bất biến (`result_id`, SQL, `schema_revision`, phiên bản
  hợp đồng ngữ nghĩa, checksum SHA-256). Dữ liệu từ warehouse còn ghi lineage: lần nạp và manifest SHA-256
  của file nguồn, đọc cùng snapshot với truy vấn.
- **Semantic layer theo nguồn:** mỗi nguồn có một hợp đồng TOML mô tả thực thể, nhãn tiếng Việt, vai trò
  cột, metric KPI, điều kiện nghiệp vụ bắt buộc và câu hỏi lại. Grammar, compiler, SQL policy và prompt đều
  đọc hợp đồng, không gắn cứng schema. Thêm nguồn mới chỉ cần viết hợp đồng. Cấu hình nguồn ghim SHA-256 của
  hợp đồng nên sửa hợp đồng không thể âm thầm đổi nghĩa câu trả lời.
- **Pipeline ELT có kiểm chất lượng:** CLI `insightagent-load` nạp 8 file CSV Olist (8 bảng, khoảng 550 nghìn
  dòng; riêng bảng đơn hàng 99.441 dòng):
  - chỉ nhận file khớp SHA-256 và header đã ghim;
  - COPY nguyên văn vào `raw_*`, dựng bảng có kiểu kèm PK/FK;
  - kiểm số dòng, khóa, tỷ lệ khóa ngoại và miền giá trị;
  - đạt thì hoán đổi schema nguyên tử; nạp lại cùng bộ file thì bỏ qua.
- **SQL policy:** chỉ một `SELECT` trên 1–4 bảng của nguồn, JOIN đúng cạnh khóa ngoại, hàm theo allowlist,
  không subquery/CTE/window. Có guard KPI: metric tiền phải lọc đúng một tiền tệ; JOIN không được nhân bản
  dòng làm sai tổng; nguồn chưa phê duyệt KPI bị chặn mọi `SUM`/`AVG`.
- **Lưới an toàn chống trả số sai:** câu còn giá trị hoặc con số chưa được dùng làm điều kiện ("đánh giá 5
  sao", "từ 4 sao trở lên"), câu phủ định, câu nêu nhiều giá trị trên một cột hoặc dùng khái niệm ngoài phạm
  vi đều được hỏi lại hoặc trả lời "chưa hỗ trợ", không chạy một truy vấn rộng hơn yêu cầu.
- **LLM local, riêng tư:** Qwen3 4B Instruct qua Ollama, không API key, không fallback lên cloud. Model chỉ
  nhận câu hỏi, tên bảng/cột và kế hoạch, không nhận dòng dữ liệu. Ngân sách prompt được kiểm trước khi gửi.
  Mỗi lượt gọi model tối đa 2 lần, không có vòng tự sửa.
- **Kiến trúc có ranh giới:** API và MCP là adapter mỏng gọi chung service. Agent gọi tool qua MCP (stdio)
  và không mở database. Test kiến trúc kiểm ranh giới import giữa các tầng.

## Ví dụ một lượt hỏi

Chạy với model thật trên nguồn demo (`run_checks.py model-smoke`):

```text
Hỏi:  Doanh thu GBP tháng 1/2026?
SQL:  SELECT SUM("t0"."net_amount") AS "value"
      FROM "retail"."order_lines" AS "t0"
      INNER JOIN "retail"."orders" AS "t1" ON "t0"."order_id" = "t1"."id"
      WHERE "t1"."eligible" = TRUE AND "t0"."currency" = 'GBP'
        AND "t0"."recorded_at" >= '2026-01-01' AND "t0"."recorded_at" < '2026-02-01'
Đáp:  230.00 (evidence: result_id, schema_revision, semantic_version, artifact_sha256)

Hỏi:  Còn tháng 2/2026?        → giữ tiền tệ và metric của lượt trước, chỉ đổi kỳ
Hỏi:  Doanh thu?               → hỏi lại điều kiện còn thiếu (tiền tệ), không đoán
```

Điều kiện `eligible = TRUE` (đơn hợp lệ) do compiler thêm theo hợp đồng KPI của nguồn, model không tự viết.

## Kiến trúc

![Kiến trúc InsightAgent](assets/architecture.png)

Workflow của Agent (LangGraph):

```text
load_source_catalog → select_tables → load_selected_context → clarify_or_generate_sql → execute → validate → answer
                         │                                         │
                         └─ KPI chưa duyệt / ngoài phạm vi         └─ cần làm rõ: hỏi lại, không truy vấn
                            (trả lời ngay, không gọi model)
```

## Công nghệ

| Phần | Công nghệ |
|---|---|
| Agent và LLM | LangGraph, Model Context Protocol (MCP), Ollama, Qwen3 4B Instruct, structured output theo JSON schema |
| Backend | Python 3.12, FastAPI, Pydantic, sqlglot, SQLAlchemy + Alembic (catalog), psycopg 3 |
| Dữ liệu | PostgreSQL 17 (warehouse, role chỉ đọc), pipeline ELT có kiểm chất lượng và lineage |
| Frontend | React 19, TypeScript, Vite |
| Hạ tầng và kiểm thử | Docker Compose, GitHub Actions, unittest, Node test runner |

## Kiểm thử và chất lượng

| Bộ kiểm tra | Phạm vi | Kết quả gần nhất |
|---|---|---|
| Unit | Grammar, grounding, compiler, SQL policy, hợp đồng ngữ nghĩa, workflow với LLM/tool giả, migration, ranh giới kiến trúc | 223 test đạt |
| Contract | HTTP API và MCP (process thật qua stdio) | 13 test đạt |
| Integration | PostgreSQL thử nghiệm riêng: truy vấn nguồn, loader warehouse | 11 test (chạy trong CI) |
| Frontend | Luồng chat, lịch sử, xem dữ liệu, khả năng chịu lỗi | 16 test đạt |
| Model smoke | 6 lượt hỏi thật với Qwen3 4B local: truy vấn, follow-up, hỏi lại, sau restart | 6/6 đạt, 7–17 giây/lượt trên GPU 4 GB |

- Mỗi lỗi đã sửa có test tái hiện.
- Regression dùng LLM và tool giả; chất lượng model thật chỉ lấy từ smoke/benchmark.
- CI chạy toàn bộ regression trên mỗi lần push.

```bash
.venv/bin/python scripts/run_checks.py quick        # unit + frontend + typecheck
.venv/bin/python scripts/run_checks.py regression   # thêm contract, wheel, build, PostgreSQL integration (cần Docker)
.venv/bin/python scripts/run_checks.py model-smoke  # 6 lượt hỏi thật với model local trên PostgreSQL demo
```

## Chạy nhanh

Cần Python 3.12, Node 18+, Docker và [Ollama](https://ollama.com). Chạy từ gốc repository:

```bash
# 1. Môi trường
python3 -m venv .venv && .venv/bin/python -m pip install -r requirements-dev.txt
(cd frontend && npm ci)
ollama pull qwen3:4b-instruct
.venv/bin/python scripts/setup_env.py              # .env và mật khẩu trong .secrets/ (quyền 600)

# 2. Warehouse + nạp Olist (data/olist/*.csv)
docker compose up -d warehouse
.venv/bin/insightagent-load olist --source data/olist --port 5434 --database warehouse --user postgres \
    --password-file .secrets/warehouse_admin_password --reader-password-file .secrets/warehouse_reader_password

# 3. Đăng ký nguồn và chạy API + giao diện
.venv/bin/python backend/scripts/make_olist_sources.py --output var/sources/live.json
.venv/bin/python backend/scripts/run_api.py --sources var/sources/live.json --data-root var/live-olist --port 8000
(cd frontend && npm run dev)                        # mở http://127.0.0.1:5173
```

Câu hỏi nên thử trên Olist:
- "Số đơn hàng theo trạng thái"
- "Có bao nhiêu người bán ở tiểu bang SP?"
- "Có bao nhiêu đánh giá 5 sao?"
- "Số đơn hàng tháng 1/2018", rồi hỏi tiếp "Còn tháng 2/2018?"

Câu hỏi doanh thu sẽ được hỏi lại kèm định nghĩa đề xuất, vì KPI của Olist chưa được phê duyệt nghiệp vụ.

## Cấu trúc thư mục

| Thư mục | Nội dung |
|---|---|
| `backend/src/insightagent/agent/` | Workflow LangGraph, `planning/` (grammar, grounding, compiler, output schema), adapter Ollama |
| `backend/src/insightagent/database/` | SQL policy và worker PostgreSQL, loader warehouse, catalog (SQLAlchemy/Alembic) |
| `backend/src/insightagent/semantic/contracts/` | Hợp đồng ngữ nghĩa từng nguồn (`olist-v2`, `retail-demo-v1`) |
| `backend/src/insightagent/` (còn lại) | `api/`, `mcp/` (adapter), `services/`, `evidence/`, `domain/` |
| `backend/tests/` | `unit/`, `contracts/` (HTTP/MCP), `integration/` (PostgreSQL thử nghiệm) |
| `backend/scripts/` | Chạy API, PostgreSQL demo, tạo cấu hình nguồn Olist, smoke |
| `evaluation/` | Bộ câu hỏi benchmark, oracle tính độc lập, chấm điểm theo evidence |
| `frontend/` | Giao diện chọn nguồn, chat với Agent, xem dữ liệu và evidence |
| `scripts/` | Runner kiểm tra (`run_checks.py`), kiểm wheel, tạo `.env`/secret |
| `assets/` | Ảnh trong README; sơ đồ kiến trúc có nguồn SVG (`architecture.svg`) |

## Giới hạn hiện tại

- Bản 0.4, chưa đạt mục tiêu chất lượng V1. Chưa chạy benchmark đầy đủ với model local, và chưa chạy smoke
  model local trên Olist sau lần sửa hợp đồng `olist-v2`.
- KPI Olist (doanh thu, số đơn hợp lệ…) chờ phê duyệt nghiệp vụ. Định nghĩa đề xuất nằm trong
  `[metric_definitions]` của hợp đồng. Hiện Agent chỉ đọc, đếm, liệt kê, nhóm và lọc trên Olist.
- Grammar tiếng Việt là hữu hạn: cách hỏi chưa nhận ra thì Agent hỏi lại, nên độ phủ thấp hơn độ chính xác.
- Chưa có xác thực nhiều người dùng; API và warehouse chỉ bind localhost.

Hướng dẫn cho người đóng góp và agent lập trình: [AGENTS.md](AGENTS.md).
