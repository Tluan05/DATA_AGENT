# InsightAgent

Trợ lý phân tích dữ liệu bán lẻ chạy hoàn toàn trên máy local: hỏi bằng tiếng Việt, nhận câu trả lời có số
liệu gắn **bằng chứng truy vấn** (SQL, revision schema, lần nạp dữ liệu, checksum). LLM chỉ lập kế hoạch;
backend kiểm chứng, sinh SQL và tính toán, nên model không tự "bịa" số.

## Kiến trúc

```text
data/olist/*.csv ──insightagent-load──► Warehouse PostgreSQL
  (chỉ đọc, ghim SHA-256)                ├─ raw_olist.*   bản sao nguyên văn
                                         ├─ olist.*       bảng có kiểu, PK/FK, đã kiểm chất lượng
                                         └─ meta.*        lineage: lần nạp, SHA-256 file, kết quả kiểm
                                                │ role chỉ đọc
Frontend React ──► FastAPI ──► RunService ──► Agent LangGraph ──MCP stdio──► SQL policy ──► worker đọc
                                                │                                    │
                              Qwen3 4B Instruct (Ollama, local)          evidence bất biến (var/results)
                              hợp đồng ngữ nghĩa theo nguồn (semantic/contracts/*.toml)
```

- **Một luồng database:** dữ liệu được nạp bằng pipeline quản trị (không upload trên giao diện), kiểm SHA-256
  file nguồn, header, khóa, khóa ngoại, miền giá trị; chỉ công bố khi đạt, hoán đổi nguyên tử.
- **Semantic layer:** mỗi nguồn có hợp đồng ngữ nghĩa (thực thể, nhãn tiếng Việt, metric KPI, điều kiện bắt
  buộc). Grammar, grounding, compiler, SQL policy và prompt đọc hợp đồng thay vì gắn cứng schema.
- **Agent an toàn:** model chỉ chọn bảng và điền `QueryPlan` có cấu trúc; backend quyết định chạy/hỏi lại,
  sinh SQL qua policy chỉ-SELECT, JOIN theo FK. Câu hỏi thiếu căn cứ hoặc KPI chưa phê duyệt thì hỏi lại.
- **LLM local:** Qwen3 4B Instruct qua Ollama; không API key, không gửi dữ liệu ra ngoài. Model chỉ nhận câu
  hỏi, tên bảng/cột và kế hoạch, không nhận dòng dữ liệu.

Nguồn hiện có: **Olist** (thương mại điện tử Brazil 2016–2018, dữ liệu thật; KPI chưa phê duyệt nên Agent
đọc/đếm/nhóm/lọc) và **retail demo** (PostgreSQL giả lập có đáp án chuẩn, dùng cho test/benchmark).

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
.venv/bin/python backend/scripts/warehouse_source.py --output var/sources/live.json
.venv/bin/python backend/scripts/run_live_api.py --sources var/sources/live.json --data-root var/live-olist --port 8000
(cd frontend && npm run dev)                        # mở http://127.0.0.1:5173
```

Ví dụ câu hỏi: "Số đơn hàng theo trạng thái", "Có bao nhiêu người bán ở tiểu bang SP?", "Số đơn hàng tháng
1/2018" rồi "Còn tháng 2/2018?". Câu hỏi doanh thu sẽ được hỏi lại vì KPI Olist chưa được phê duyệt.

## Kiểm thử

```bash
.venv/bin/python scripts/run_checks.py quick        # unit + frontend + typecheck
.venv/bin/python scripts/run_checks.py regression   # thêm contract, wheel, build, PostgreSQL integration (cần Docker)
.venv/bin/python scripts/run_checks.py model-smoke  # 6 lượt hỏi thật với model local trên PostgreSQL demo
```

## Cấu trúc

| Thư mục | Nội dung |
| --- | --- |
| `backend/src/insightagent/` | API, MCP, services, Agent (`planning/`, `providers/`), database (`catalog/`, `postgres/`, `warehouse/`), semantic layer, evidence |
| `backend/tests/` | `unit/`, `contracts/` (HTTP/MCP), `integration/` (PostgreSQL thử nghiệm) |
| `backend/scripts/` | Chạy API, PostgreSQL demo, cấu hình nguồn warehouse, smoke |
| `evaluation/` | Bộ câu hỏi, oracle, chấm điểm và benchmark model |
| `frontend/` | Giao diện chọn nguồn, chat Agent, xem dữ liệu và evidence |
| `docs/` | Tài liệu, mục lục ở [docs/index.md](docs/index.md) |

## Trạng thái và giới hạn

Bản 0.4 đang nghiệm thu: chưa đạt mục tiêu chất lượng V1, chưa có xác thực nhiều người dùng (API chỉ bind
localhost), KPI Olist chờ phê duyệt, còn phát hiện review của hợp đồng Olist cần sửa. Chi tiết:
[hợp đồng V1](docs/product/v1_contract.md), [kế hoạch hợp nhất database](docs/product/ke_hoach_hop_nhat_database.md).

Hướng dẫn cho người đóng góp và agent: [AGENTS.md](AGENTS.md).
