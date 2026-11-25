# Hợp đồng sản phẩm V1 và trạng thái triển khai

**Tên sản phẩm:** InsightAgent. **Người dùng V1:** một người phân tích dữ liệu bán hàng trên máy local. **Mục tiêu V1:** dữ liệu được nạp vào warehouse PostgreSQL bằng pipeline quản trị có kiểm chất lượng và lineage; người dùng hỏi bằng tiếng Việt trên nguồn có hợp đồng ngữ nghĩa và nhận câu trả lời gắn với bằng chứng truy vấn. Olist là dữ liệu thật đầu tiên; nguồn `retail` giả lập dùng cho test/benchmark có đáp án chuẩn.

**Trạng thái hiện tại (25/11/2026): bản 0.4, một luồng database, đang nghiệm thu.** Luồng CSV (upload → DuckDB → SQL tự viết) và module EDA Online Retail II đã gỡ; chỉ còn warehouse PostgreSQL (CLI `insightagent-load`), semantic layer theo nguồn và Agent LangGraph/Groq. KPI Olist chưa phê duyệt nên Agent chỉ đọc/đếm/nhóm và hỏi lại câu KPI. Chưa tuyên bố đạt V1 chỉ vì code/tests hoạt động. Xem [kế hoạch hợp nhất database](ke_hoach_hop_nhat_database.md), [warehouse](../engineering/warehouse.md) và [hướng dẫn live](../engineering/live-database.md).

**Mốc lịch sử 21/10/2026:** Có frontend SQL cơ bản và MCP local stdio với hai tool CSV context/SQL, chưa có Agent tại mốc đó. Bản hiện tại chỉ còn ba tool nguồn database. Xem [hợp đồng MCP](../engineering/mcp-tools.md).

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

## Lịch sử triển khai (bản 0.2–0.3)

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

Luồng CSV của bản 0.2 (đã gỡ ngày 25/11/2026; mô tả giữ lại làm lịch sử):

1. Tải CSV UTF-8 có header, tối đa 128 MiB và 100 cột. Server tạo `dataset_id`, lưu file dưới đường dẫn do server cấp và ghi SHA-256. Tên cột được chuẩn hóa; tên trùng sau chuẩn hóa hoặc record lệch số ô bị từ chối.
2. Mỗi lần tải thêm vào cùng dataset tạo một version mới. Metadata nằm trong SQLite khi chạy local hoặc PostgreSQL khi chạy Compose; dữ liệu phân tích của mỗi version nằm trong DuckDB riêng. File nguồn được giữ nguyên byte.
3. Truy vấn V1 chỉ nhận một `SELECT` trên bảng `records`, không có JOIN, CTE, subquery, lệnh ghi hay hàm đọc file/network. Kết quả trả tối đa 500 dòng, mặc định 100, payload/evidence tối đa 2 MiB; vượt byte trả lỗi, không cắt ô. Có `result_id`, `dataset_version` và hash nguồn. Evidence JSON được lưu trên máy local.

## Quyết định nghiệp vụ còn mở

- `Quantity * Price` của Online Retail II chưa được phê duyệt là doanh thu thuần. Chính sách hủy/hoàn, thuế, giảm giá, giá vốn, múi giờ và kỳ đầy đủ vẫn chờ xác nhận. Pipeline cũ giữ `business_approved=false` và KPI thật `NOT_READY`.
- KPI Olist (đơn hợp lệ, doanh thu, phí vận chuyển, số khách hàng thật...) chờ phê duyệt theo mục 5 của [kế hoạch hợp nhất database](ke_hoach_hop_nhat_database.md); đến lúc đó `business_approved=false`.
- Bộ câu hỏi live (60 case/3 biến thể, coverage, release) chạy trên nguồn demo giả lập; bộ câu hỏi Olist có đáp án độc lập là giai đoạn P5. Mục tiêu chất lượng chưa phải thành tích. (Bộ 20 câu SQL tham chiếu của fixture CSV đã gỡ cùng luồng CSV.)
- Chưa có xác thực người dùng hoặc phân quyền nhiều người; API chỉ bind localhost. Không mở API này ra Internet.

## Tiêu chí nghiệm thu bản 0.2 (lịch sử, luồng CSV đã gỡ)

- File hợp lệ tải lên, profile đúng số dòng/cột/thiếu/trùng; file lỗi không có version `ready`.
- Hai file cùng tên tạo hai dataset khác nhau; version mới không ghi đè version cũ.
- Truy vấn ghi, đọc file ngoài dataset và nhiều statement bị từ chối; kết quả truy vấn có evidence và giới hạn dòng.
- Bộ test và baseline giả lập chạy đạt. Việc phê duyệt KPI thật và hỏi đáp ngôn ngữ tự nhiên là các mốc tiếp theo.

## Đường tới V1

1. Phê duyệt định nghĩa KPI Olist (mục 5 của kế hoạch hợp nhất database) rồi bật KPI trong hợp đồng `olist`; Online Retail II nạp qua warehouse khi KPI của bộ này được quyết định.
2. Sửa các phát hiện review của hợp đồng Olist và xây bộ câu hỏi Olist có đáp án tính độc lập từ file gốc, gồm phần câu hỏi người dùng tự viết và khóa hash trước khi chạy.
3. Đo đúng/sai theo đường đi của Agent, phân tích lỗi; mở rộng bộ câu hỏi trước khi coi V1 đạt chất lượng.
4. Thêm giao diện dùng được và kiểm soát quyền/tài nguyên trước khi mở cho người dùng khác hoặc triển khai công khai.
