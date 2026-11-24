# InsightAgent — AI Data Analyst Agent

Kế hoạch thiết kế và triển khai dự án từ đầu đến cuối.

> Đây là thiết kế mục tiêu, không phải danh sách tính năng đã hoàn thành. [Hợp đồng V1 và trạng thái 0.2](v1_contract.md) ghi rõ chức năng đang chạy và điều kiện còn thiếu.

**Phiên bản:** 1.0  
**Phạm vi:** Portfolio cho vị trí Intern/Fresher AI Engineer.

**Mục tiêu:** Xây dựng một dự án AI agent đủ chiều sâu cho portfolio, thể hiện khả năng điều phối agent, xử lý dữ liệu bằng SQL/Python, kỹ thuật backend, bảo mật, đánh giá và triển khai; vượt ra ngoài việc xây dựng chatbot chỉ gọi LLM.

## Mục lục

1. [Tổng quan và bài toán](#muc-1)
2. [Mục tiêu và tiêu chí thành công](#muc-2)
3. [Phạm vi triển khai: MVP, Advanced và Final](#muc-3)
4. [Nhu cầu người dùng và luồng sử dụng](#muc-4)
5. [Kiến trúc hệ thống](#muc-5)
6. [Kiến trúc và trạng thái agent](#muc-6)
7. [Tiếp nhận dữ liệu và lập hồ sơ dữ liệu](#muc-7)
8. [Quy trình phân tích bằng SQL](#muc-8)
9. [Môi trường cách ly cho phân tích bằng Python](#muc-9)
10. [Trực quan hóa dữ liệu](#muc-10)
11. [Lập kế hoạch, định tuyến và tự sửa lỗi](#muc-11)
12. [Kiểm tra kết quả và hạn chế bịa đặt số liệu](#muc-12)
13. [Bộ nhớ và ngữ cảnh hội thoại](#muc-13)
14. [Thiết kế cơ sở dữ liệu](#muc-14)
15. [API backend](#muc-15)
16. [Giao diện người dùng](#muc-16)
17. [Bảo mật và các ràng buộc an toàn](#muc-17)
18. [Quan sát hệ thống và ghi log](#muc-18)
19. [Khung đánh giá](#muc-19)
20. [Chiến lược kiểm thử](#muc-20)
21. [Docker, CI/CD và triển khai](#muc-21)
22. [Cấu trúc repository](#muc-22)
23. [Roadmap triển khai](#muc-23)
24. [Tiêu chí hoàn thành (Definition of Done)](#muc-24)
25. [Demo và README](#muc-25)
26. [CV và phỏng vấn](#muc-26)
27. [Rủi ro và hướng mở rộng](#muc-27)

<a id="muc-1"></a>

## 1. Tổng quan và bài toán

InsightAgent là một hệ thống AI Data Analyst cho phép người dùng tải CSV/XLSX hoặc làm việc với nguồn dữ liệu đã đăng ký, sau đó đặt câu hỏi bằng ngôn ngữ tự nhiên. Hệ thống không yêu cầu LLM tự đoán câu trả lời từ dữ liệu thô; Agent phải lập kế hoạch, chọn công cụ, thực thi SQL/Python, kiểm tra kết quả và chỉ tổng hợp câu trả lời từ bằng chứng đã thực thi.

```text
User Question
     ↓
FastAPI
     ↓
LangGraph Agent
     ↓
Understand → Plan → Route
     ↓
SQL Tool / Python Tool / Chart Tool
     ↓
Execution Result
     ↓
Validator
  ↙ FAIL   PASS ↘
Retry       Synthesize
                ↓
       Answer + Chart + Evidence
```

### 1.1. Vấn đề cần giải quyết

- Người dùng không cần biết SQL/Python vẫn có thể phân tích dữ liệu.
- LLM không được tự bịa số liệu; mọi kết luận định lượng phải xuất phát từ kết quả tool.
- Câu hỏi phức tạp phải được phân rã thành nhiều bước thay vì chỉ sinh một query.
- Code/SQL do model tạo ra phải được kiểm soát về quyền, thời gian chạy và tài nguyên.
- Mỗi analysis run cần có trace để debug, đánh giá và giải thích hành vi Agent.

<a id="muc-2"></a>

## 2. Mục tiêu và tiêu chí thành công

| Mục tiêu | Tiêu chí thành công |
| --- | --- |
| Data understanding | Tự nhận diện schema, datatype, missing, duplicate, sample/statistics. |
| Natural language analytics | Trả lời đúng câu hỏi aggregation, filter, comparison, trend. |
| Agentic workflow | Có planner, router, tools, validator, retry/self-correction. |
| Visualization | Tạo chart đúng loại và đúng dữ liệu đã tính. |
| Safety | SQL read-only; Python không chạy trực tiếp trong FastAPI process. |
| Evaluation | Có benchmark và metrics thực tế, không ghi số tự đặt. |
| Engineering | API, database metadata, tests, logs, Docker và README hoàn chỉnh. |

<a id="muc-3"></a>

## 3. Phạm vi triển khai: MVP, Advanced và Final

| Giai đoạn | Phạm vi bắt buộc |
| --- | --- |
| MVP | CSV/XLSX upload; profiling; DuckDB; Text-to-SQL; SQL validation; FastAPI; chat tối giản. |
| Advanced Agent | LangGraph state; planner/router; Python/statistics; chart; multi-step; validator; bounded retry; conversation context. |
| Final Fresher Portfolio | PostgreSQL metadata; sandbox; observability; benchmark; tests; React UI; Docker Compose; CI; demo/README. |

Không đưa Multi-Agent, Kubernetes, Kafka, fine-tuning hoặc vector database vào V1 nếu chưa có nhu cầu kỹ thuật rõ ràng.

<a id="muc-4"></a>

## 4. Nhu cầu người dùng và luồng sử dụng

| ID | Nhu cầu người dùng | Hành vi mong đợi |
| --- | --- | --- |
| US01 | Upload dataset | Người dùng upload CSV/XLSX và xem profile. |
| US02 | Simple analytics | Hỏi tổng doanh thu, số đơn hàng, trung bình... |
| US03 | Filtering/grouping | Top category, doanh thu theo region/tháng. |
| US04 | Visualization | Yêu cầu vẽ trend, distribution, comparison. |
| US05 | Statistical analysis | Correlation, outlier, descriptive statistics. |
| US06 | Multi-step diagnosis | Hỏi 'Tại sao doanh thu tháng 8 giảm?' và Agent tự phân rã. |
| US07 | Follow-up | Hỏi 'Còn tháng 9?' và Agent giữ context. |
| US08 | Trace | Người dùng/developer xem tool calls, latency, retry, error. |

<a id="muc-5"></a>

## 5. Kiến trúc hệ thống

```text
┌──────────────────────────────────────────────┐
│ React / Next.js                              │
│ Chat • Dataset • Trace                       │
└──────────────────────┬───────────────────────┘
                       │ REST
                       ▼
┌──────────────────────────────────────────────┐
│ FastAPI                                      │
│ Auth/API • Dataset Service • Agent Service    │
└──────────────┬───────────────────────────────┘
               │
               ▼
        ┌───────────────┐
        │ LangGraph     │
        │ Agent Runtime │
        └──────┬────────┘
               │
      ┌────────┼─────────────┐
      ▼        ▼             ▼
  SQL Tool  Python Tool   Chart Tool
      │        │             │
   DuckDB   Sandbox       Plot Engine
      │
 User Dataset

Supporting:
PostgreSQL → metadata/conversations/runs
Tracing     → tool calls/latency/errors/cost
```

### 5.1. Lựa chọn công nghệ

| Thành phần | Công nghệ đề xuất | Lý do |
| --- | --- | --- |
| Backend | FastAPI | Python-native, async-friendly, OpenAPI. |
| Agent | LangGraph | Stateful graph, conditional routing, retry/workflow control. |
| Analytical DB | DuckDB | Phù hợp local analytical query trên CSV/Parquet; SQL nhanh, setup nhẹ. |
| Processing | Pandas/Polars | Profiling và statistical transformations. |
| App DB | PostgreSQL | Lưu users, dataset metadata, conversations, runs, tool logs. |
| Frontend | React/Next.js | UI portfolio rõ ràng; tách khỏi backend. |
| Validation | Pydantic | Structured output và contract giữa LLM/tools. |
| Testing | Pytest | Unit/integration/evaluation automation. |
| Container | Docker Compose | Reproducible local/demo environment. |

<a id="muc-6"></a>

## 6. Kiến trúc và trạng thái agent

### 6.1. Đồ thị thực thi

```text
START
  ↓
Load Dataset Context
  ↓
Understand Question
  ↓
Planner
  ↓
Router
  ├── SQL ───────┐
  ├── Python ────┤
  └── Chart ─────┤
                 ↓
              Validator
             ↙         ↘
          FAIL          PASS
           ↓             ↓
     Error Handler    More Steps?
           │          ↙       ↘
           └────→ Router      Synthesis
                               ↓
                              END
```

### 6.2. Trạng thái `AgentState`

```text
AgentState
- run_id
- user_question
- dataset_id
- schema
- dataset_profile
- conversation_context
- plan[]
- current_step
- selected_tool
- tool_calls[]
- tool_results[]
- errors[]
- retry_count
- charts[]
- evidence[]
- final_answer
```

Nguyên tắc: state chứa dữ liệu cần thiết để graph tiếp tục xử lý; không dùng prompt/history vô hạn như một bộ nhớ duy nhất.

<a id="muc-7"></a>

## 7. Tiếp nhận dữ liệu và lập hồ sơ dữ liệu

1. Kiểm tra phần mở rộng, MIME type và kích thước tệp.
2. Xác định encoding, dấu phân cách của CSV và sheet của tệp Excel.
3. Chuẩn hóa tên cột khi cần và lưu ánh xạ với tên gốc.
4. Suy luận kiểu dữ liệu: numeric, categorical, boolean, datetime và text.
5. Thống kê số hàng/cột, tỷ lệ giá trị thiếu, số hàng trùng lặp và số giá trị duy nhất; tính min/max/mean/median cho cột số.
6. Đăng ký dataset vào DuckDB và lưu metadata vào PostgreSQL.
7. Chỉ gửi schema, hồ sơ dữ liệu và mẫu dữ liệu có kiểm soát cho LLM; không đưa toàn bộ tệp vào ngữ cảnh.

### 7.1. Cấu trúc đầu ra

```text
DatasetProfile {
  dataset_id,
  table_name,
  row_count,
  column_count,
  columns: [
    {name, dtype, null_count, unique_count, sample_values}
  ],
  duplicate_rows,
  created_at
}
```

<a id="muc-8"></a>

## 8. Quy trình phân tích bằng SQL

```text
Question → Schema Context → SQL Generation
        → SQL Parser/Validator
        → Read-only Policy
        → Timeout/Row Limit
        → DuckDB Execute
        → Structured Result
```

### 8.1. Các ràng buộc an toàn cho SQL

- Chỉ cho phép câu lệnh `SELECT` và CTE phục vụ truy vấn đọc dữ liệu.
- Chặn `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE` và các câu lệnh ngoài danh sách cho phép.
- Giới hạn số row trả về và thời gian query.
- Không cho model tự chọn file path hoặc truy cập filesystem tùy ý.
- Khi lỗi column/table, cung cấp schema + error tối thiểu cho self-correction.
- Giới hạn số lần thử lại bằng `MAX_RETRY` (mặc định 2–3 lần); khi vượt giới hạn, trả về lỗi kèm giải thích.

<a id="muc-9"></a>

## 9. Môi trường cách ly cho phân tích bằng Python

Python dùng cho correlation, distribution, outlier, thống kê và biến đổi mà SQL không thuận tiện. Không thực thi code model sinh bằng `exec()` trực tiếp trong tiến trình API.

```text
LLM/Planner
   ↓
Structured Analysis Request / Generated Code
   ↓
Static Validation
   ↓
Isolated Sandbox
   ├─ timeout
   ├─ memory/CPU limit
   ├─ no network by default
   ├─ restricted filesystem
   └─ approved libraries
   ↓
stdout/result/chart/error
   ↓
Validator
```

### 9.1. V1 an toàn hơn

Ưu tiên công cụ có tham số cấu trúc cho các tác vụ correlation, describe, outlier và group comparison. Chỉ bổ sung khả năng sinh mã Python tùy ý khi sandbox đáp ứng các yêu cầu cách ly và kiểm soát tài nguyên.

<a id="muc-10"></a>

## 10. Trực quan hóa dữ liệu

| Mục đích | Biểu đồ gợi ý |
| --- | --- |
| Trend theo thời gian | Line |
| So sánh category | Bar |
| Phân phối | Histogram/Box plot |
| Quan hệ hai biến | Scatter |
| Correlation matrix | Heatmap |

LLM nên trả chart specification có cấu trúc; renderer chịu trách nhiệm tạo chart. Chart phải dùng dữ liệu tool result, không dùng số model tự sinh.

```text
ChartSpec {
  chart_type,
  x,
  y,
  aggregation,
  title,
  source_result_id
}
```

<a id="muc-11"></a>

## 11. Lập kế hoạch, định tuyến và tự sửa lỗi

### 11.1. Bộ lập kế hoạch (planner)

Planner chỉ dùng cho câu hỏi cần nhiều bước. Câu hỏi đơn giản có thể route thẳng sang SQL để giảm latency/cost.

```text
Question: "Tại sao doanh thu tháng 8 giảm so với tháng 7?"

Plan:
1. Compare revenue
2. Compare order count
3. Compare average order value
4. Analyze category contribution
5. Analyze region contribution
6. Check discount changes
7. Synthesize supported drivers
```

### 11.2. Bộ định tuyến (router)

- SQL: aggregation, filtering, grouping, joins, time-series aggregation.
- Python: statistics, correlation, outlier, complex transformation.
- Chart: khi user yêu cầu chart hoặc visualization giúp trả lời rõ hơn.
- Schema: khi thiếu thông tin về table/column.

### 11.3. Cơ chế tự sửa lỗi

```text
Execute → Error?
           │
       YES ▼
Analyze error
   ↓
Refresh schema if needed
   ↓
Generate corrected action
   ↓
Retry (bounded)
```

<a id="muc-12"></a>

## 12. Kiểm tra kết quả và hạn chế bịa đặt số liệu

- Final answer phải tham chiếu evidence/tool results trong state.
- Không cho LLM tự tạo số liệu không có trong bằng chứng thực thi.
- Kiểm tra result rỗng, NaN/Inf, datatype bất thường và mismatch với câu hỏi.
- Nếu evidence chưa đủ, Agent phải chạy thêm step hoặc nói chưa đủ dữ liệu.
- Có thể lưu `result_id` để truy vết mỗi nhận định về kết quả công cụ tương ứng.

Nguyên tắc cốt lõi: LLM chịu trách nhiệm lập kế hoạch và diễn giải; database/Python chịu trách nhiệm tính toán.

<a id="muc-13"></a>

## 13. Bộ nhớ và ngữ cảnh hội thoại

| Loại ngữ cảnh | Nội dung | Cách sử dụng |
| --- | --- | --- |
| Short-term conversation | Các turn gần nhất | Hiểu follow-up như 'còn tháng 9?' |
| Conversation summary | Tóm tắt mục tiêu/định nghĩa đã thống nhất | Giảm context dài. |
| Dataset context | dataset_id, schema, profile | Không phải inspect lại mỗi turn. |
| Analysis history | Các result/chart quan trọng | Cho phép follow-up dựa trên analysis trước. |

<a id="muc-14"></a>

## 14. Thiết kế cơ sở dữ liệu

### 14.1. Metadata ứng dụng trong PostgreSQL

```text
users
- id
- email/name (nếu có auth)
- created_at

datasets
- id
- user_id
- name
- storage_path
- table_name
- row_count
- column_count
- schema_json
- created_at

conversations
- id
- user_id
- dataset_id
- created_at

messages
- id
- conversation_id
- role
- content
- created_at

analysis_runs
- id
- conversation_id
- question
- status
- latency_ms
- retry_count
- created_at

tool_calls
- id
- run_id
- tool_name
- input_json
- output_summary
- status
- duration_ms
- error

charts
- id
- run_id
- spec_json
- artifact_path
```

DuckDB xử lý analytical dataset; PostgreSQL lưu metadata và trạng thái ứng dụng. Hai vai trò được tách rõ.

<a id="muc-15"></a>

## 15. API backend

| Phương thức | Endpoint | Chức năng |
| --- | --- | --- |
| `POST` | `/api/datasets/upload` | Upload + register dataset |
| `GET` | `/api/datasets/{id}` | Dataset metadata/profile |
| `GET` | `/api/datasets/{id}/schema` | Schema |
| `POST` | `/api/conversations` | Create conversation |
| `POST` | `/api/chat` | Run Agent |
| `GET` | `/api/runs/{run_id}` | Run status/result |
| `GET` | `/api/runs/{run_id}/trace` | Execution trace |
| `GET` | `/api/charts/{chart_id}` | Chart artifact/spec |
| `GET` | `/health` | Health check |

`POST /api/chat` nên nhận `conversation_id`, `dataset_id` và `message`; trả về `run_id` cùng câu trả lời cuối hoặc luồng phản hồi (stream), tùy cách triển khai.

<a id="muc-16"></a>

## 16. Giao diện người dùng

- Dataset sidebar: upload, select dataset, rows/columns.
- Chat panel: question/answer, chart và evidence summary.
- Dataset tab: schema, profile, missing/duplicate statistics.
- Execution Trace tab: plan, tool calls, success/error, retries, latency.
- Optional developer toggle: xem generated SQL nhưng không bắt buộc cho end user.

<a id="muc-17"></a>

## 17. Bảo mật và các ràng buộc an toàn

| Rủi ro | Biện pháp kiểm soát |
| --- | --- |
| Malicious file | MIME/extension/size validation; controlled storage. |
| Destructive SQL | Read-only parser/allowlist; dedicated connection. |
| Long-running query | Timeout, row/result limits. |
| Unsafe Python | Sandbox, resource limit, no network, restricted filesystem. |
| Prompt injection in data | Treat cell/document content as untrusted data, not instructions. |
| Secret leakage | Environment variables/secrets manager; redact logs. |
| Infinite agent loop | MAX_STEPS/MAX_RETRY. |
| Sensitive logging | Không log API keys/password/raw sensitive rows. |

<a id="muc-18"></a>

## 18. Quan sát hệ thống và ghi log

```text
Run Trace
- run_id
- question
- selected plan
- node transitions
- LLM calls
- tool calls
- duration per node/tool
- retry/error
- token usage
- estimated cost (optional)
- final status
```

Trace là phần quan trọng để demo rằng hệ thống có orchestration thực sự, đồng thời giúp debug và evaluation.

<a id="muc-19"></a>

## 19. Khung đánh giá

### 19.1. Bộ câu hỏi đánh giá (benchmark)

| Nhóm câu hỏi | Số câu gợi ý | Ví dụ |
| --- | --- | --- |
| Simple aggregation | 20 | Total revenue? Number of orders? |
| Filter/grouping | 20 | Revenue in August? Top categories? |
| Comparison/trend | 15 | July vs August. |
| Statistics | 15 | Correlation/outlier/distribution. |
| Visualization | 15 | Plot monthly revenue. |
| Multi-step diagnosis | 15 | Why did revenue decrease? |

### 19.2. Các chỉ số đánh giá

- SQL Execution Accuracy: query chạy thành công.
- Result Accuracy: kết quả cuối khớp ground truth/tolerance.
- Tool Selection Accuracy: chọn đúng loại tool.
- Task Success Rate: hoàn thành toàn bộ yêu cầu.
- Multi-step Completion Rate.
- Chart correctness (spec/data).
- Average retries / tool calls.
- Latency p50/p95.
- Token usage và estimated cost.

### 19.3. Định dạng đáp án chuẩn (ground truth)

```json
{
  "id": "q_001",
  "question": "What is total revenue?",
  "difficulty": "simple",
  "expected_tool": ["sql"],
  "expected_value": 1420500,
  "tolerance": 0.01
}
```

Mọi metric đưa vào README/CV phải được chạy thật trên benchmark cố định.

<a id="muc-20"></a>

## 20. Chiến lược kiểm thử

| Loại kiểm thử | Nội dung |
| --- | --- |
| Unit | Loader, profiler, SQL validator, chart spec, state helpers. |
| Integration | DuckDB execution, upload API, PostgreSQL persistence. |
| Agent workflow | Routing, retry, max steps, tool result propagation. |
| Security | Destructive SQL, timeout, malicious file, unsafe code. |
| Evaluation regression | Subset benchmark chạy trong CI để phát hiện giảm chất lượng. |

```text
tests/
├── test_loader.py
├── test_profiler.py
├── test_sql_validator.py
├── test_sql_tool.py
├── test_python_tool.py
├── test_chart_tool.py
├── test_agent_graph.py
├── test_api.py
└── test_security.py
```

<a id="muc-21"></a>

## 21. Docker, CI/CD và triển khai

```text
docker-compose
├── frontend
├── backend
├── postgres
└── optional redis

CI:
Push / Pull Request
   ↓
Lint / Type Check
   ↓
Unit Tests
   ↓
Evaluation Smoke Set
   ↓
Docker Build
```

Deployment V1 có thể là một VM/container platform. Không cần Kubernetes cho portfolio Fresher nếu chưa có nhu cầu scale thực tế.

<a id="muc-22"></a>

## 22. Cấu trúc repository

```text
insight-agent/
├── frontend/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── agent/
│   │   │   ├── graph.py
│   │   │   ├── state.py
│   │   │   ├── planner.py
│   │   │   ├── router.py
│   │   │   ├── validator.py
│   │   │   └── synthesizer.py
│   │   ├── tools/
│   │   │   ├── schema_tool.py
│   │   │   ├── sql_tool.py
│   │   │   ├── python_tool.py
│   │   │   └── chart_tool.py
│   │   ├── data/
│   │   ├── sandbox/
│   │   ├── database/
│   │   ├── llm/
│   │   └── observability/
│   └── tests/
├── evaluation/
│   ├── benchmark.json
│   ├── evaluator.py
│   └── metrics.py
├── datasets/
├── docs/
├── docker-compose.yml
├── .env.example
├── README.md
└── LICENSE
```

<a id="muc-23"></a>

## 23. Roadmap triển khai

| Giai đoạn | Nội dung triển khai | Tiêu chí hoàn thành |
| --- | --- | --- |
| Phase 0 - Foundation | Khởi tạo repo, env/config, sample dataset, coding conventions. | Repo chạy được; health endpoint. |
| Phase 1 - Data | Upload CSV/XLSX, profiling, DuckDB registration. | Xem schema/profile từ API. |
| Phase 2 - SQL Analyst | Text-to-SQL, validator, execute, answer. | Simple/filter/grouping questions. |
| Phase 3 - Agent Graph | State, planner/router, tool contracts, LangGraph. | Agent tự route và giữ state. |
| Phase 4 - Python + Chart | Statistics tools, sandbox foundation, visualization. | Correlation/outlier/chart. |
| Phase 5 - Advanced Reasoning | Multi-step plan, validator, self-correction, bounded retry. | Diagnosis question end-to-end. |
| Phase 6 - Product Layer | PostgreSQL, conversation, runs, tracing, security hardening. | Trace/persistence ổn định. |
| Phase 7 - Evaluation | 100-question benchmark, evaluator, metrics report. | Có baseline thật. |
| Phase 8 - Frontend/Deploy | React UI, Docker Compose, CI, README, demo. | Portfolio-ready. |

### 23.1. Lịch trình gợi ý trong 6 tuần

| Tuần | Mục tiêu |
| --- | --- |
| 1 | Phase 0-1: foundation, ingestion, DuckDB, profiling. |
| 2 | Phase 2: Text-to-SQL + validator + API. |
| 3 | Phase 3: LangGraph state/planner/router. |
| 4 | Phase 4-5: Python/chart + multi-step + retry. |
| 5 | Phase 6-7: PostgreSQL, trace, security, evaluation. |
| 6 | Phase 8: frontend, Docker, CI, README, demo và luyện interview. |

<a id="muc-24"></a>

## 24. Tiêu chí hoàn thành (Definition of Done)

- [ ] Upload ít nhất CSV/XLSX và profile đúng.
- [ ] Simple SQL questions có execution result chính xác.
- [ ] Agent route được SQL/Python/Chart.
- [ ] Có ít nhất một multi-step diagnosis chạy end-to-end.
- [ ] SQL destructive bị block; retry/steps có giới hạn.
- [ ] Python execution không chạy trực tiếp trong API process ở bản final.
- [ ] Có trace cho từng run.
- [ ] Có benchmark + report metrics thực tế.
- [ ] Có unit/integration/security tests.
- [ ] Khởi chạy được hệ thống bằng `docker compose up`.
- [ ] README có architecture, setup, demo, evaluation, limitations.
- [ ] Video demo thể hiện cả happy path và một self-correction/error case.

<a id="muc-25"></a>

## 25. Demo và README

### 25.1. Năm câu demo

1. Describe this dataset.
2. Which category generated the highest revenue?
3. Plot monthly revenue.
4. Is discount correlated with order value?
5. Why did revenue decrease in August compared with July?

### 25.2. Các mục trong README

```markdown
# InsightAgent
## Problem
## Features
## Demo
## Architecture
## Agent Workflow
## Tech Stack
## Installation
## API
## Dataset
## Evaluation
## Results
## Security
## Limitations
## Future Work
```

<a id="muc-26"></a>

## 26. CV và phỏng vấn

### 26.1. Mô tả trong CV sau khi hoàn thành

InsightAgent - Agentic AI Data Analyst: Developed an agentic data analytics system that converts natural-language questions into validated SQL/Python analysis and visualizations. Implemented stateful planning, tool routing, execution validation and bounded self-correction; added secure analytical execution, tracing, benchmark evaluation, FastAPI APIs and Docker deployment.

### 26.2. Điểm khác biệt so với Claude/Codex

Không khẳng định hệ thống 'thông minh hơn' general-purpose assistants. Giá trị nằm ở application layer: workflow chuyên biệt, database integration, permissions, controlled execution, audit trace, evaluation và business/data rules. Nếu nhu cầu chỉ là phân tích ad-hoc một file, dùng assistant có sẵn có thể hợp lý hơn; project chứng minh khả năng xây hệ thống AI có kiểm soát khi cần tích hợp sản phẩm.

### 26.3. Câu hỏi cần luyện

- Agent khác chatbot ở đâu? Vì sao cần LangGraph?
- Vì sao DuckDB và PostgreSQL cùng tồn tại?
- Làm sao hạn chế hallucination số liệu?
- LLM sinh SQL sai/destructive thì xử lý thế nào?
- Python generated code chạy an toàn ra sao?
- Làm sao tránh loop vô hạn và kiểm soát cost?
- Agent được đánh giá như thế nào?
- Nếu dataset lớn hơn RAM hoặc có nhiều user thì thiết kế thay đổi gì?
- Vì sao chưa dùng Multi-Agent?
- Khi nào nên mua Claude/Codex thay vì tự build?

<a id="muc-27"></a>

## 27. Rủi ro và hướng mở rộng

| Rủi ro hoặc giới hạn | Cách xử lý hoặc hướng mở rộng |
| --- | --- |
| Dataset quá lớn | Parquet/object storage; query pushdown; warehouse connector. |
| Schema phức tạp nhiều bảng | Semantic layer, schema retrieval, join graph. |
| LLM cost/latency | Route simple queries, caching, smaller model, prompt minimization. |
| Ambiguous questions | Clarification step trước khi execute. |
| Quality drift khi đổi model/prompt | Versioned benchmark + regression evaluation. |
| Enterprise data access | RBAC, row-level security, audit log, connector-specific permissions. |
| Scale nhiều users | Job queue, worker isolation, connection pooling, async execution. |
| Multi-agent | Chỉ tách agent khi responsibility/tool/context thực sự độc lập. |

## Kết luận

Scope tối ưu cho Fresher là một Single Agent có stateful workflow, nhiều specialized tools, execution validation, self-correction có giới hạn, sandbox, observability và evaluation. Điểm mạnh của dự án không nằm ở số lượng agent mà ở khả năng chứng minh rằng mỗi câu trả lời được tạo từ một quy trình phân tích có kiểm soát, có bằng chứng và đo lường được.

**Thứ tự ưu tiên triển khai:** Tính đúng đắn → An toàn → Đánh giá → Khả năng quan sát → Trải nghiệm người dùng → Tính năng nâng cao.

> **Ghi chú cần bổ sung:** Xác định dự án tham chiếu và tiêu chí để phân tích, so sánh với InsightAgent.
