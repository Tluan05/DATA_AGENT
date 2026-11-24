# Kiến trúc và hợp đồng dữ liệu

### Vai trò của từng thành phần

| Thành phần | Trách nhiệm | Không thay thế cho |
| --- | --- | --- |
| FastAPI | Nhận request, xác thực, upload, quản lý conversation/run và trả artifact | Bộ thực thi phân tích |
| LangGraph workflow | Quản lý state, chọn nhánh, ngân sách bước, kiểm tra và retry | Quyền truy cập tại nơi thực thi tool |
| Agent/LLM | Hiểu câu hỏi, đề xuất kế hoạch và tham số tool, diễn giải kết quả | Cơ chế tính toán số liệu |
| MCP client/server | Khám phá và gọi tools theo giao thức thống nhất | Sandbox, SQL policy hoặc bộ lập kế hoạch |
| Tool services | Kiểm tra đầu vào/quyền, thực thi SQL/thống kê/biểu đồ | Các câu trả lời do LLM suy đoán |
| DuckDB | Truy vấn dữ liệu phân tích đã đăng ký | Cơ sở dữ liệu metadata ứng dụng |
| PostgreSQL | Users, dataset versions, conversations, runs và tool logs | Công cụ phân tích chính trên file |
| Worker | Thực thi run ngoài vòng đời HTTP, xử lý timeout/hủy | Khả năng tự động phục hồi mọi bước sau sự cố |

```text
React UI
   |
FastAPI ------------------------------ PostgreSQL
   |                                  metadata / runs / conversations
   | tạo run
Analysis Worker
   |
LangGraph: context -> plan/route -> execute -> validate -> answer
   |                                      ^
   |                                      | retry / bước tiếp theo
MCP Client                                |
   |                                      |
MCP Server -------------------------------+
   |
   +-- get_dataset_context -> metadata + định nghĩa nghiệp vụ
   +-- execute_sql         -> SQL policy -> DuckDB
   +-- run_statistics      -> các hàm đã định nghĩa -> dữ liệu được cấp quyền
   +-- create_chart        -> kết quả đã lưu -> chart artifact
```

Ở MVP, workflow có thể chạy đồng bộ với giới hạn thời gian. Giai đoạn 8 chuyển việc thực thi sang worker. Thiết kế worker V1 chỉ cần một worker; chưa cần đưa Redis/Kafka vào mặc định.

### Quyết định tích hợp MCP

- V1 dự kiến dùng **stdio** cho kết nối giữa tiến trình chạy workflow và MCP server trên cùng máy/container. Xác minh vòng đời process, timeout và concurrency trước khi chốt thư viện/phiên bản.
- MCP server không ghi log ứng dụng vào stdout của kênh giao thức; log đi qua stderr hoặc log sink riêng.
- Logic nghiệp vụ nằm trong services, không viết trực tiếp toàn bộ trong MCP handler. Kiểm thử services độc lập, sau đó kiểm thử xuyên qua MCP.
- Danh tính người dùng đến từ lớp xác thực đáng tin cậy. Không tin `user_id` do LLM tự điền; mỗi tool phải kiểm tra quyền tài nguyên trong ngữ cảnh đã xác thực.
- Giai đoạn 4 có thể dùng một tài khoản local cố định; giai đoạn 8 phải thay bằng luồng xác thực thực trước khi bật nhiều người dùng.

### Tools mục tiêu

| Tool | Đầu vào nghiệp vụ | Đầu ra chính |
| --- | --- | --- |
| `get_dataset_context` | `dataset_id`, `dataset_version` | Schema, profile giới hạn, grain và định nghĩa chỉ số |
| `execute_sql` | `dataset_id`, `dataset_version`, `sql` | `result_id`, schema kết quả, preview có giới hạn và metadata |
| `run_statistics` | `dataset_id`, `dataset_version`, `operation`, `columns`, `filters` | `result_id`, thống kê, số quan sát hợp lệ và cảnh báo |
| `create_chart` | `source_result_id`, `chart_spec` | `chart_id`, `source_result_id`, specification và artifact reference |

Các tham số như đường dẫn filesystem, giới hạn RAM hoặc danh tính xác thực do server quyết định, không giao cho LLM. Các phép biến đổi dùng trong chart phải được kiểm soát và ghi nhận; không âm thầm tính chart từ preview đã bị cắt.

Hợp đồng trả về chung dự kiến:

```json
{
  "status": "success",
  "run_id": "run_demo",
  "tool_call_id": "call_demo",
  "result_id": "result_demo",
  "dataset_version": "version_demo",
  "data": {},
  "warnings": [],
  "truncated": false,
  "error": null
}
```

Trường không áp dụng có thể là `null`, theo schema của từng tool. Lỗi có cấu trúc gồm `code`, `message`, `retryable`; không trả stack trace hoặc đường dẫn nhạy cảm cho LLM/người dùng. Chốt schema bằng Pydantic ở giai đoạn 3–4.

### Workflow mục tiêu

```text
START -> load_context -> understand
                          |
                          +-- thiếu định nghĩa/thông tin -> needs_input -> END
                          |
                          +-- câu đơn giản -> route
                          +-- câu nhiều bước -> plan -> route
                                                        |
                                              execute_tool
                                                        |
                                                    validate
                          +-----------------------------+------------------+
                          |                             |                  |
                     lỗi sửa được                 còn bước             đã đủ
                          |                             |                  |
                  retry có giới hạn                  route             synthesize
                          |                                                |
                        route                                        kiểm tra evidence
                                                                           |
                                                                          END
```

State tối thiểu: `run_id`, `conversation_id`, danh tính tin cậy, `dataset_id`, `dataset_version`, `question`, `context`, `plan`, `current_step`, `tool_results`, `evidence`, `errors`, `retry_count`, `step_count`, `budget`, `final_answer`.

Giới hạn khởi đầu để thử nghiệm: 2 lần sửa lỗi cho một bước và 10 tool calls cho một run. Đây là cấu hình đề xuất, cần điều chỉnh theo benchmark và ghi lại; không phải số liệu chất lượng đã đạt.

---

[Mục lục lộ trình](index.md)
