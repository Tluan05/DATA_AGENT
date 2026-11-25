# Hợp đồng sản phẩm V1 và trạng thái triển khai

**Tên sản phẩm:** InsightAgent. **Người dùng V1:** một người phân tích dữ liệu bán hàng trên máy local. **Mục tiêu V1:** tải CSV, xem hồ sơ chất lượng, đặt câu hỏi bằng ngôn ngữ tự nhiên trên dataset đã đăng ký và nhận câu trả lời gắn với bằng chứng truy vấn. Online Retail II là bộ demo; fixture 24 dòng là dữ liệu giả lập dùng để kiểm chứng phép tính.

**Trạng thái hiện tại (03/11/2026): bản triển khai 0.3 đang nghiệm thu.** Giữ nền tảng CSV 0.2; bổ sung nguồn PostgreSQL demo, khám phá schema/PK/FK, policy JOIN có giới hạn, evidence live, workflow LangGraph/Ollama local, run và giao diện chat. Chất lượng `qwen3:4b` phải được đo riêng; chưa tuyên bố đạt V1 chỉ vì code/tests hoạt động. Xem [hướng dẫn live](../engineering/live-database.md).

**Mốc lịch sử 21/10/2026:** Có frontend SQL cơ bản và MCP local stdio với hai tool context/SQL, chưa có Agent tại mốc đó. Bản hiện tại bổ sung ba tool nguồn live khi cấu hình nguồn. Xem [hợp đồng MCP](../engineering/mcp-tools.md).

**Cập nhật 05/11/2026:** bổ sung tab xem bảng/schema PostgreSQL trực tiếp, batch 100 dòng
giả lập có kiểm chứng và chế độ demo volume riêng để giữ dữ liệu qua stop/start.
Workflow local tách ý định khỏi sinh SQL, giữ policy và ngân sách cũ. Đây là thay đổi
triển khai; mức chất lượng vẫn cần báo cáo model thật, chưa tuyên bố MVP đạt nghiệm thu.

**Cập nhật 06/11/2026:** workflow `postgres-plan-v13` dùng `QueryPlan` có kiểu rồi
biên dịch SQL xác định; model không viết biểu thức SQL trong workflow này. Kiểm tra
căn cứ từ câu hỏi/context trước khi query, giữ ngữ cảnh phép chiếu, nhóm, filter,
operator và thứ tự cho follow-up. Baseline sinh SQL một lần vẫn dùng để đối chiếu.
SQL KPI bắt buộc aggregate trực tiếp đúng grain; không chấp nhận `SUM(amount)*2`
hoặc gắn nhãn số dòng cho hằng số. Không tự sửa/retry SQL đã biên dịch khi tool lỗi.
Evaluator v2 chấm từng lượt, giữ vai trò/kiểu/thứ tự và xác minh fixture DB thật.
Chất lượng model và tập challenge mới cần đọc trong báo cáo lần chạy tương ứng;
không so trực tiếp điểm cũ với evaluator mới hoặc tự đánh dấu MVP đạt chất lượng.
Lần đo v13 đã khóa: workflow đúng 36/60 case lịch sử, nhưng chỉ 2/16 case trả lời
được trong held-out; challenge đúng 3/20. Chưa đạt mục tiêu 80%. Bản sửa guard
grouping sau benchmark có regression riêng, chưa được gán lại điểm toàn suite;
xem [báo cáo cải tiến và kiểm chứng](../reports/cai_tien_2026-11-06.md).

## Luồng đã triển khai ở bản 0.2

**Tổ chức module 06/11/2026:** runtime nằm trong `backend/src/insightagent/`, chia
API/services/Agent/MCP/database/evidence/domain/core/analysis; bootstrap quản lý
dependency và catalog migration theo package resource. API/MCP contracts và
nghiệp vụ giữ nguyên. Xem [cấu trúc hiện tại](../engineering/project-structure.md)
và [kiểm chứng refactor](../reports/tai_cau_truc_2026-11-06.md); không dùng thay đổi
folder để suy ra chất lượng AI hoặc phần trăm hoàn thành.

**Rà soát sau tái cấu trúc 06/11/2026:** giữ nguyên literal và mã dữ liệu khi
chứng minh filter, hỏi lại đối với logic/kỳ chưa được grammar biểu diễn đầy đủ,
kiểm đúng vai trò cột sort. API ghim storage/catalog đã resolve cho MCP; client
kiểm outcome data/error và tên tool. Evidence không ghi đè ID đã tồn tại.
Các guard mới thay đổi hành vi của những trường hợp sai trước đó; chưa đo lại
chất lượng Ollama. Xem [báo cáo rà soát và đối chiếu](../reports/ra_soat_sau_tai_cau_truc_2026-11-06.md).

**Kiểm chứng 07/11/2026:** tests/baseline/wheel chạy mới đạt; luồng Vite proxy →
API → MCP → PostgreSQL/Ollama, restart và clarification được thử thật bằng nguồn
demo riêng. Sáu lượt model đạt các đáp án/trạng thái được kiểm, khoảng 23–42 giây
mỗi lượt. Đây là smoke nhỏ, chưa thay điểm benchmark frozen hoặc chứng minh đạt
held-out 80%. Xem [báo cáo runtime](../reports/kiem_chung_runtime_2026-11-07.md).

**Cập nhật 25/11/2026:** LLM của Agent chuyển từ Ollama `qwen3:4b` local sang Groq
`openai/gpt-oss-20b` qua API; Ollama và Gemini đã gỡ khỏi code. Model chỉ nhận câu hỏi,
schema và kế hoạch, không nhận dòng dữ liệu; key nằm trong `.secrets/groq_api_key`. Output
vi phạm schema dẫn tới hỏi lại thay vì báo lỗi. Thêm bộ câu hỏi độ phủ (52 case: hỏi tự nhiên,
câu hỏi hệ thống, prompt injection) và chỉ số đánh giá kèm khoảng tin cậy. Trên bộ này Groq
không trả sai số liệu nào (16/16), độ phủ 52%; chưa đạt mục tiêu 80%. Xem
[báo cáo đánh giá](../reports/danh_gia_llm_api_2026-11-25.md).

1. Tải CSV UTF-8 có header, tối đa 128 MiB và 100 cột. Server tạo `dataset_id`, lưu file dưới đường dẫn do server cấp và ghi SHA-256. Tên cột được chuẩn hóa; tên trùng sau chuẩn hóa hoặc record lệch số ô bị từ chối.
2. Mỗi lần tải thêm vào cùng dataset tạo một version mới. Metadata nằm trong SQLite khi chạy local hoặc PostgreSQL khi chạy Compose; dữ liệu phân tích của mỗi version nằm trong DuckDB riêng. File nguồn được giữ nguyên byte.
3. Truy vấn V1 chỉ nhận một `SELECT` trên bảng `records`, không có JOIN, CTE, subquery, lệnh ghi hay hàm đọc file/network. Kết quả trả tối đa 500 dòng, mặc định 100, payload/evidence tối đa 2 MiB; vượt byte trả lỗi, không cắt ô. Có `result_id`, `dataset_version` và hash nguồn. Evidence JSON được lưu trên máy local.

## Quyết định nghiệp vụ còn mở

- `Quantity * Price` của Online Retail II chưa được phê duyệt là doanh thu thuần. Chính sách hủy/hoàn, thuế, giảm giá, giá vốn, múi giờ và kỳ đầy đủ vẫn chờ xác nhận. Pipeline cũ giữ `business_approved=false` và KPI thật `NOT_READY`.
- Bộ [20 câu hỏi tham chiếu](../../evaluation/questions.json) chỉ áp dụng cho fixture giả lập: 18 câu SQL viết trước, một câu làm rõ kỳ và một câu thiếu trường khách hàng. Nó không đo Agent. Bộ live riêng có 60 case/3 biến thể, evaluator chạy model thật và lưu lỗi; mục tiêu chất lượng chưa phải thành tích.
- Chưa có xác thực người dùng hoặc phân quyền nhiều người; API chỉ bind localhost. Không mở API này ra Internet.

## Tiêu chí nghiệm thu bản 0.2

- File hợp lệ tải lên, profile đúng số dòng/cột/thiếu/trùng; file lỗi không có version `ready`.
- Hai file cùng tên tạo hai dataset khác nhau; version mới không ghi đè version cũ.
- Truy vấn ghi, đọc file ngoài dataset và nhiều statement bị từ chối; kết quả truy vấn có evidence và giới hạn dòng.
- Bộ test và baseline giả lập chạy đạt. Việc phê duyệt KPI thật và hỏi đáp ngôn ngữ tự nhiên là các mốc tiếp theo.

## Đường tới V1

1. Chốt schema ngữ nghĩa và các phép tính được phép cho fixture; với Online Retail II, giữ KPI doanh thu/hoàn hủy `PENDING` đến khi có quyết định nghiệp vụ.
2. Bổ sung luồng nhận câu hỏi, hỏi lại khi thiếu ngữ cảnh, sinh hoặc chọn SQL, chạy qua policy hiện có và tạo câu trả lời chỉ từ evidence. Ghi phiên bản prompt/model và lỗi từng bước.
3. Chạy 20 câu hỏi tham chiếu theo đường đi của Agent, đo đúng/sai và phân tích lỗi; mở rộng bộ câu hỏi trước khi coi V1 đạt chất lượng.
4. Thêm giao diện dùng được và kiểm soát quyền/tài nguyên trước khi mở cho người dùng khác hoặc triển khai công khai.
