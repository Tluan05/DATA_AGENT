# Đánh giá và nhận xét dự án InsightAgent

Ngày đánh giá: **09/10/2026**.

> **Lưu ý hiện trạng:** Đây là bản đánh giá tại thời điểm 09/10, trước khi có mã nguồn và API. Những câu như “chưa có luồng chạy được”, “chưa có fixture” và “chưa có kiểm thử” ở các mục đầu là nhận xét lịch sử, không còn mô tả trạng thái hôm nay. Xem [hợp đồng V1 và trạng thái 0.2](v1_contract.md) cùng [báo cáo rà soát repository](../engineering/audit.md) trước khi chọn việc tiếp theo. Giữ nội dung gốc để theo dõi sự thay đổi của dự án.

## 1. Nhận định tổng quan

**InsightAgent có nền tảng thiết kế tốt cho một dự án portfolio AI Engineer, nhưng mức hoàn thiện hiện tại còn ở giai đoạn lập kế hoạch.** Điểm mạnh nằm ở tư duy xây hệ thống phân tích có kiểm soát; điểm yếu lớn nhất là chưa có sản phẩm chạy được để chứng minh thiết kế.

Đánh giá này dựa trên việc đọc `plan.md`, toàn bộ tài liệu trong `docs/product/roadmap/` và kiểm tra các file hiện có trong thư mục dự án.

Thư mục hiện chỉ có tài liệu, README trống; chưa có mã nguồn, dataset, cấu hình chạy hoặc kiểm thử. Trạng thái này cũng được ghi rõ trong [roadmap](roadmap/index.md).

Vì vậy, các điểm mạnh dưới đây thuộc về **thiết kế và kế hoạch**, chưa phải năng lực đã được chứng minh bằng hệ thống chạy thực tế. Chưa có cơ sở để kết luận về chất lượng code, độ chính xác, hiệu năng, chi phí hoặc mức an toàn thực tế.

## 2. Điểm mạnh

### 2.1. Bài toán tương đối rõ và có giới hạn

Dự án tập trung vào dữ liệu bán hàng, doanh thu, đơn hàng và ngành hàng. V1 dùng một agent, một dataset trong mỗi cuộc hội thoại, không bổ sung multi-agent hay vector database khi chưa có nhu cầu.

Điều này giúp kiểm soát phạm vi và tránh biến dự án thành một agent phân tích mọi loại dữ liệu ngay từ đầu.

Tham khảo: [Phạm vi V1](roadmap/scope.md).

### 2.2. Chú trọng định nghĩa nghiệp vụ trước khi xây agent

Kế hoạch yêu cầu xác định một dòng dữ liệu đại diện cho gì, cách tính doanh thu, hoàn trả và AOV. Chi tiết kiểm tra `COUNT(*)` khác số đơn thực tế là điểm tốt: SQL chạy thành công vẫn có thể trả lời sai câu hỏi kinh doanh.

Việc yêu cầu fixture tính tay được và đáp án xác minh độc lập tạo nền tảng kiểm tra tính đúng của hệ thống.

Tham khảo: [Giai đoạn 0 — Chốt bài toán và dữ liệu](roadmap/phase-00-problem-and-data.md).

### 2.3. Phân chia trách nhiệm hợp lý

LLM hiểu câu hỏi và diễn giải; tools tính toán; services kiểm tra quyền; MCP cung cấp giao thức gọi tools. DuckDB và PostgreSQL cũng có vai trò riêng: một bên phục vụ truy vấn phân tích, một bên lưu metadata và trạng thái ứng dụng.

Thiết kế này tạo điều kiện kiểm thử từng phần độc lập, thay vì gắn toàn bộ logic vào prompt hoặc MCP handler.

Tham khảo: [Kiến trúc và hợp đồng dữ liệu](roadmap/architecture.md).

### 2.4. Thiết kế bằng chứng và an toàn khá kỹ

Kế hoạch có dataset version, result ID, phân biệt preview với kết quả đầy đủ và yêu cầu biểu đồ lấy dữ liệu từ result đã lưu.

SQL policy còn xét AST, bảng tham chiếu, truy cập file ngoài phạm vi và timeout phải dừng thực thi thật. Đây đều là yêu cầu thiết kế tốt, chưa phải cơ chế đã triển khai.

Những yêu cầu này giúp tránh các lỗi như biểu đồ được tạo từ preview bị cắt hoặc query vẫn chạy sau khi HTTP request đã hết thời gian chờ.

Tham khảo: [Giai đoạn 3 — Bộ công cụ SQL an toàn](roadmap/phase-03-sql-tools.md) và [Giai đoạn 6 — Thống kê và biểu đồ](roadmap/phase-06-statistics-and-charts.md).

### 2.5. Kế hoạch đánh giá có chiều sâu

Có ground truth độc lập, tập giữ lại để đánh giá, chống trùng template và so sánh baseline trong cùng điều kiện. Kế hoạch cũng tách query chạy thành công khỏi câu trả lời đúng.

Dự án phân biệt đóng góp vào biến động doanh thu với bằng chứng về nguyên nhân. Đây là điểm quan trọng để tránh diễn giải quá mức từ dữ liệu mô tả.

Tham khảo: [Giai đoạn 10 — Benchmark và tối ưu chất lượng](roadmap/phase-10-evaluation.md) và [Phạm vi và nguyên tắc](roadmap/scope.md).

## 3. Điểm yếu hiện tại

Các điểm yếu dưới đây được sắp xếp theo mức ưu tiên xử lý.

| Điểm yếu | Ảnh hưởng |
| --- | --- |
| **Chưa có luồng chạy được** | Chưa thể đánh giá chất lượng code, độ chính xác, hiệu năng, chi phí hoặc mức an toàn thực tế. Hiện chỉ có thể đánh giá thiết kế. |
| **Chưa hoàn thành nền tảng dữ liệu** | Dataset, data dictionary, fixture và 20 câu hỏi chuẩn đều chưa tồn tại. Vì vậy chưa xác minh dữ liệu có đủ thông tin cho những câu demo hay không. |
| **Cơ chế kiểm chứng câu trả lời chưa cụ thể** | Yêu cầu tham chiếu `result_id` giúp truy vết, nhưng chưa bảo đảm số liệu, đơn vị, thời gian và cách diễn giải trong câu trả lời đều đúng. |
| **Phạm vi triển khai vẫn rộng** | Ingestion, SQL policy, MCP, agent, chart, worker, auth, UI, evaluation và deployment đều cần hoàn thành. Lịch 10 tuần × 15–20 giờ tương đương khoảng 150–200 giờ, còn ít khoảng đệm cho học công nghệ và sửa lỗi tích hợp. |
| **Một số quyết định kỹ thuật chưa chốt** | Chưa rõ cách lưu result, truyền danh tính tin cậy qua MCP, giới hạn RAM/thời gian cho profiling và chính sách dữ liệu mẫu gửi tới LLM. |
| **Tài liệu chưa thuận tiện cho người mới đọc** | README trống; `plan.md` và roadmap khác nhau về MVP và lịch trình. Roadmap đã có quy tắc ưu tiên, nhưng người đọc trực tiếp `plan.md` vẫn dễ hiểu lệch phạm vi. |

Các khoảng trống trên phản ánh mức sẵn sàng triển khai hiện tại; chúng không phải bằng chứng về lỗi hoặc lỗ hổng trong một hệ thống đã chạy.

Tham khảo:

- [Sản phẩm dữ liệu cần bàn giao ở giai đoạn 0](roadmap/phase-00-problem-and-data.md).
- [Workflow và yêu cầu evidence ở giai đoạn 5](roadmap/phase-05-agent-workflow.md).
- [Lịch trình tham khảo](roadmap/schedule.md).
- [Quyết định tích hợp MCP và hợp đồng dữ liệu](roadmap/architecture.md).
- [Tiếp nhận dữ liệu và profiling](roadmap/phase-02-ingestion-and-profiling.md).
- [Kế hoạch tổng thể](plan.md) và [quy tắc ưu tiên roadmap](roadmap/index.md).

## 4. Khoảng trống quan trọng nhất về thiết kế: kiểm chứng kết luận

**“Có bằng chứng” chưa đồng nghĩa với “kết luận đúng”.**

Ví dụ, agent có thể thực thi SQL thành công và dẫn đúng `result_id`, nhưng tính doanh thu bằng `SUM(unit_price)` khi định nghĩa doanh thu yêu cầu nhân thêm số lượng.

Trong tình huống này:

- Query chạy được.
- Kết quả có nguồn truy vết.
- Câu trả lời vẫn có thể sai về nghiệp vụ.

Cần kiểm tra cả định nghĩa chỉ số, bộ lọc và từng giá trị được đưa vào câu trả lời. Mỗi số liệu nên liên kết được tới trường kết quả hoặc phép tính đã thực thi; đồng thời cần kiểm tra đơn vị, phạm vi thời gian và dataset version.

Yêu cầu hiện tại mới nêu ở mức nguyên tắc, chưa chốt hợp đồng và cách kiểm tra cụ thể.

Tham khảo: [Giai đoạn 5 — Agent và workflow cơ bản](roadmap/phase-05-agent-workflow.md).

## 5. Thứ tự ưu tiên đề xuất

### 5.1. Hoàn thành giai đoạn 0

Chọn dataset, viết data dictionary, tạo fixture tính tay được và 20 câu hỏi có đáp án độc lập.

Đầu ra cần có là một nền tảng dữ liệu đủ rõ để người khác tính lại được doanh thu, số đơn và AOV, đồng thời phân biệt câu trả lời được, câu cần làm rõ và câu ngoài phạm vi.

### 5.2. Chứng minh một luồng nhỏ chạy đúng

Triển khai luồng:

```text
CSV → profile → SQL được kiểm tra → kết quả → câu trả lời có nguồn
```

Đo baseline trước khi mở rộng chart và multi-step. Ưu tiên chứng minh tính đúng trên fixture và bộ câu hỏi ban đầu thay vì mở nhiều tính năng cùng lúc.

### 5.3. Chốt cách kiểm chứng câu trả lời

Mỗi số liệu phải liên kết được tới trường kết quả hoặc phép tính đã thực thi. Kiểm tra đơn vị, thời gian, dataset version và định nghĩa nghiệp vụ tương ứng.

Phân biệt việc kiểm tra query hợp lệ/an toàn với việc kiểm tra query và câu trả lời có thực sự đáp ứng câu hỏi hay không.

### 5.4. Viết README ngắn ngay

README nên có trạng thái hiện tại, mục tiêu, link roadmap chuẩn và mốc tiếp theo. Điều này giúp người mới đọc hiểu ngay dự án đang ở đâu và tài liệu nào là nguồn triển khai hiện hành.

Dùng phương án giảm phạm vi đã có trong [lịch trình](roadmap/schedule.md) nếu thời gian hạn chế: tập trung vào MVP, biểu đồ cơ bản, UI tối giản và kiểm thử/benchmark cho đúng những gì đã triển khai.

## 6. Định hướng phát triển giá trị portfolio

Dự án sẽ tăng giá trị portfolio rõ nhất khi có **một luồng nhỏ chạy được, kết quả tính lại được và báo cáo lỗi thật**.

Mục tiêu trước mắt nên là tạo bằng chứng đó từ thiết kế hiện có. Những nhận định về độ chính xác, tốc độ, chi phí hoặc an toàn cần được cập nhật sau khi có mã nguồn, kiểm thử và kết quả đo thực tế.

## 7. Đánh giá bổ sung theo mục tiêu sản phẩm và học tập

### 7.1. Mục tiêu được làm rõ

Người xây dựng dự án muốn **ra một sản phẩm dùng được thật và học sâu trong quá trình thực hiện**, vượt ra ngoài mục tiêu có một portfolio để giới thiệu.

Với mục tiêu này, thiết kế hiện có là nền tảng kỹ thuật tốt nhưng **chưa đủ cơ sở để gọi là một sản phẩm tốt**. Cần bổ sung bằng chứng về người dùng, công việc họ cần hoàn thành, trải nghiệm sử dụng và giá trị thực tế.

Đánh giá dưới đây tạm lấy **bản pilot cho một nhóm nhỏ dùng thật** làm mốc đầu tiên. Đây là giả định để đề xuất lộ trình, chưa phải lựa chọn đã được người dùng xác nhận. Nếu mục tiêu là SaaS công khai có thu phí, cần xác định thêm phạm vi tài khoản, thanh toán, hỗ trợ và yêu cầu vận hành trước khi chốt kế hoạch phát hành.

### 7.2. Những nền tảng product đã có

- Có nhóm người dùng và câu hỏi nghiệp vụ ban đầu: doanh thu, số đơn, ngành hàng, khu vực và biến động theo kỳ.
- Có định nghĩa chỉ số, bước hỏi lại và nguồn số liệu, phù hợp với nhu cầu kiểm tra kết quả phân tích.
- Có khả năng hình thành một công việc cụ thể: làm báo cáo bán hàng định kỳ và phân rã đóng góp vào biến động doanh thu.
- Có giới hạn V1 giúp tập trung xây một luồng sử dụng hoàn chỉnh.

Tham khảo: [Phạm vi và nguyên tắc](roadmap/scope.md).

### 7.3. Những khoảng trống product cần bổ sung

| Khoảng trống | Câu hỏi cần trả lời hoặc thay đổi cần làm |
| --- | --- |
| **Người dùng còn rộng** | Chọn một nhóm có thể tiếp cận để thử: ai lập báo cáo, dùng file nào, báo cáo cho ai, theo tuần hay tháng? Nhân viên cửa hàng và vận hành thương mại điện tử không nhất thiết có cùng quy trình. |
| **Giá trị mới là giả thuyết** | Người dùng đang làm việc bằng cách nào, mất bao lâu, khó ở đâu? Sản phẩm giúp giảm thời gian, thao tác hay sai sót nào? Chưa có bằng chứng để khẳng định họ cần dùng thường xuyên. |
| **Onboarding dữ liệu chưa đủ cụ thể** | Cần luồng xác nhận mapping cột, ý nghĩa một dòng dữ liệu, ngày, đơn vị tiền, doanh thu và hoàn trả. Người dùng phải biết file dùng được chưa, thiếu gì và sửa thế nào. |
| **Đầu ra hoàn thành công việc chưa chốt** | Chat và chart đã có trong kế hoạch, nhưng cần xác minh người dùng cần lưu, mở lại, xuất hay chia sẻ báo cáo bằng cách nào. Chỉ bổ sung cách xuất/chia sẻ phù hợp với công việc đã quan sát. |
| **Phản hồi người dùng chưa được đưa vào sớm** | Frontend chủ yếu ở giai đoạn 9. Nên thử mock hoặc một luồng UI nhỏ từ sớm để kiểm chứng cách dùng và cách hiểu kết quả. |
| **Chưa đo giá trị và khả năng sử dụng lại** | Benchmark đúng SQL chưa cho biết người dùng có hoàn thành báo cáo, tiết kiệm thời gian, hiểu số liệu hoặc quay lại ở kỳ tiếp theo hay không. |

Các nhu cầu trên cần được kiểm chứng bằng việc quan sát công việc thực tế. Hướng dẫn của GOV.UK khuyến nghị tìm hiểu người dùng, mục tiêu, cách họ làm hiện tại và khó khăn họ gặp, đồng thời coi các ý kiến chưa đến từ người dùng là giả định cần kiểm chứng. Đây là nguyên tắc tham khảo cho dự án, không phải tuyên bố dự án đã đáp ứng một tiêu chuẩn chứng nhận. [Learning about users and their needs](https://www.gov.uk/service-manual/user-research/start-by-learning-user-needs).

### 7.4. Giả thuyết sản phẩm đầu tiên

Một giả thuyết có thể thử là:

> Người vận hành tải file bán hàng theo tuần hoặc tháng, xác nhận định nghĩa chỉ số và nhận báo cáo doanh thu, số đơn, AOV cùng đóng góp của ngành hàng vào biến động để sử dụng trong công việc.

Đây là đề xuất xuất phát từ phạm vi hiện có, chưa phải nhu cầu đã được xác nhận. Trước khi chốt, cần quan sát một công việc lặp lại của nhóm người dùng có thể tiếp cận và xem mẫu file được phép sử dụng.

Luồng MVP product đề xuất:

```text
Chọn/tải file
    → Kiểm tra chất lượng và xác nhận định nghĩa
    → Chọn kỳ báo cáo
    → Xem KPI, so sánh kỳ và đóng góp theo nhóm
    → Hỏi tiếp trong phạm vi được hỗ trợ
    → Kiểm tra nguồn và điều chỉnh khi cần
    → Lưu/mở lại báo cáo; xuất nếu công việc cần
```

Giao diện cần thể hiện file/kỳ thời gian, đơn vị, định nghĩa chỉ số và cảnh báo liên quan bằng ngôn ngữ người dùng hiểu. Trace kỹ thuật hỗ trợ debug; người dùng phải hoàn thành công việc mà không cần đọc trace.

Khi AI hiểu sai, người dùng cần sửa được mapping, khoảng thời gian hoặc định nghĩa và chạy lại phân tích. Các nguyên tắc làm rõ khả năng, hỗ trợ chỉnh sửa và hỏi lại khi không chắc cũng xuất hiện trong hướng dẫn tương tác với AI của Microsoft Research. [Human-AI Interaction Design Guidelines](https://www.microsoft.com/en-us/research/?p=564561).

## 8. Tiêu chí cho bản pilot dùng được thật

Các tiêu chí dưới đây là **đề xuất nghiệm thu ban đầu**, chưa phải thành tích đã đạt và không đủ để tuyên bố sản phẩm sẵn sàng phục vụ mọi người dùng hoặc mọi loại dữ liệu.

| Tiêu chí | Cách kiểm tra đề xuất |
| --- | --- |
| **Đúng công việc cần giải quyết** | Bắt đầu bằng trao đổi và quan sát 3–5 người trong cùng nhóm, xem báo cáo và file họ đang dùng. Mẫu nhỏ này giúp tìm vấn đề ban đầu, chưa chứng minh nhu cầu thị trường. |
| **Dùng được từ đầu đến cuối** | Thử một vòng với 5 người phù hợp; mục tiêu tạm thời là 4/5 tự hoàn thành báo cáo mà không cần developer thao tác giúp. Ghi lại chỗ vướng và thử lại sau khi sửa. |
| **Nhập dữ liệu đúng** | Kiểm thử mẫu file đã cam kết hỗ trợ, mapping cột, ngày, null, dòng trùng, hoàn trả và nhiều mặt hàng trong một đơn. Trường hợp thiếu thông tin phải yêu cầu xác nhận hoặc báo không đủ dữ liệu. |
| **Số liệu đáng tin** | Các KPI cốt lõi trong fixture phải khớp phép tính độc lập theo quy tắc đã chốt. Đánh giá câu hỏi thật riêng bằng benchmark giữ lại; không dùng một tỷ lệ accuracy tổng để bỏ qua lỗi KPI cốt lõi. |
| **Kết quả hiểu và kiểm tra được** | Mỗi báo cáo có file/version, kỳ thời gian, định nghĩa chỉ số, bộ lọc và nguồn phù hợp. Người dùng hiểu phạm vi kết quả và sửa được đầu vào khi cần. |
| **Lỗi có đường xử lý** | File sai, thiếu cột, kết quả rỗng và timeout đều có thông báo cùng bước tiếp theo. Hệ thống không trình bày phân tích thất bại như đã hoàn thành. |
| **Có giá trị đo được** | Đo thời gian và thao tác của cùng công việc trước/sau. Chốt ngưỡng cải thiện sau khi có baseline, chưa tự tuyên bố nhanh hơn một tỷ lệ cụ thể. |
| **Có thể dùng ở kỳ tiếp theo** | Người dùng thử với file của kỳ kế tiếp; kiểm tra mapping, định nghĩa và ngữ cảnh còn đúng. Ghi nhận ai tự quay lại, ai cần được nhắc và lý do. |
| **Hoạt động ổn trong phạm vi pilot** | Refresh không nhân đôi tác vụ, run có trạng thái và cơ chế hủy; nhiều tài khoản có kiểm tra quyền. Chốt và đo giới hạn file, tải đồng thời, độ trễ và ngân sách sử dụng phù hợp với pilot. |
| **Có thể phục hồi và hỗ trợ** | Kiểm tra restart/crash, dữ liệu nào còn tồn tại, cách khôi phục theo chính sách đã chọn và cách người dùng báo lỗi. Có thông tin đủ để tái hiện lỗi mà không ghi dữ liệu nhạy cảm không cần thiết. |

Những tiêu chí kỹ thuật tốt trong [Definition of Done hiện tại](roadmap/definition-of-done.md) vẫn cần giữ. Bảng trên bổ sung tiêu chí về hoàn thành công việc và giá trị sử dụng.

## 9. Cách vừa xây sản phẩm vừa học sâu

Học theo từng luồng sử dụng hoàn chỉnh giúp gắn kiến thức kỹ thuật với một vấn đề cụ thể và một đầu ra kiểm chứng được.

| Mốc sản phẩm | Kiến thức có thể học sâu | Bằng chứng cần tạo |
| --- | --- | --- |
| **File thực tế trở thành dữ liệu đúng** | Data modeling, grain, chất lượng dữ liệu, parsing, profiling, SQL và định nghĩa chỉ số. | Data dictionary, fixtures, loader và kết quả tính độc lập. |
| **Một báo cáo cơ bản chạy trọn luồng** | API contracts, database migrations, frontend, lỗi và trạng thái, integration testing. | Người khác tự upload và xem báo cáo qua UI. |
| **Hỏi đáp có nguồn và hỏi lại được** | Structured output, tool calling, context, workflow state, semantic validation và evaluation. | Bộ câu hỏi có đáp án; trace và ví dụ đúng/sai/thiếu thông tin. |
| **So sánh nhiều bước và hỏi tiếp** | Planning, phụ thuộc giữa các bước, invariants, quản lý phiên bản và ngữ cảnh hội thoại. | Kịch bản nhiều bước và follow-up được kiểm chứng. |
| **Một nhóm nhỏ dùng thường xuyên** | Auth, ownership, worker, idempotency, cancellation, quotas, observability, triển khai và phục hồi. | Pilot có nhật ký sử dụng, lỗi, chi phí, độ trễ và phản hồi. |
| **Cải thiện dựa trên dữ liệu** | Thiết kế benchmark, so sánh baseline, phân tích lỗi và đánh đổi giữa chất lượng/chi phí/độ trễ. | Báo cáo thay đổi trước/sau và quyết định tiếp tục hoặc hoãn tính năng. |

Mỗi mốc nên ghi lại: vấn đề, lựa chọn thiết kế, phương án đã cân nhắc, cách kiểm chứng và điều học được. Với MCP, planner hoặc cấu hình model mới, cần xác định giả thuyết cần thử và phép so sánh phù hợp.

Các thử nghiệm công nghệ có giá trị học tập nhưng chưa phục vụ luồng chính có thể làm trong nhánh thử nghiệm, sau đó tích hợp khi có kết quả phù hợp. Cách này vẫn cho phép học rộng mà giữ tiến độ của sản phẩm dùng được.

## 10. Điều chỉnh lộ trình theo mục tiêu mới

1. **Bắt đầu bằng công việc và file thật:** chọn một nhóm người dùng, một báo cáo lặp lại và mẫu dữ liệu được phép sử dụng; hoàn thành giai đoạn 0 bằng bằng chứng thực tế.
2. **Đưa UI tối giản vào sớm:** thử luồng upload, xác nhận dữ liệu và xem báo cáo trước khi hoàn thiện mọi công cụ. Khung UI có thể dùng mock; dữ liệu phân tích trong bản chạy thật phải được tính và kiểm chứng.
3. **Tạo một lát cắt chạy trọn hệ thống:** nhập dữ liệu → tính KPI → trình bày → kiểm tra nguồn → lưu/mở lại; bổ sung chat có giới hạn cho những câu hỏi đã chọn.
4. **Đánh giá kỹ thuật và sử dụng song song:** chạy fixtures/benchmark, quan sát người dùng và sửa những lỗi chặn công việc. Không chờ tới cuối roadmap mới kiểm chứng trải nghiệm.
5. **Hoàn thiện vận hành trước pilot nhiều tài khoản:** quyền dữ liệu, run lifecycle, giới hạn tài nguyên, xử lý sự cố và hỗ trợ phải được kiểm tra trong phạm vi đã công bố.
6. **Mở rộng từ kết quả pilot:** chọn multi-step, XLSX, thống kê, connector hoặc tính năng khác dựa trên nhu cầu và lỗi đã quan sát; mỗi thay đổi có mục tiêu học tập và tiêu chí sản phẩm rõ ràng.

Mục tiêu phát hành đầu tiên là **một sản phẩm có phạm vi rõ, giúp người thật hoàn thành công việc, tính đúng số liệu, giải thích được giới hạn và xử lý được lỗi**. Mốc SaaS công khai có thu phí cần được thiết kế và đánh giá riêng theo người dùng, tải và cam kết vận hành cụ thể.

## 11. Kiến thức cần học để chuẩn bị phỏng vấn

### 11.1. Đích học tập

InsightAgent có thể làm trục thực hành cho nền tảng **Fresher/Junior AI Engineer thiên về ứng dụng và backend**. Để sẵn sàng phỏng vấn, cần đánh giá năng lực tự viết, giải thích, sửa lỗi và lựa chọn thiết kế, bên cạnh việc hoàn thiện sản phẩm.

Đây là định hướng học tập theo phạm vi dự án; yêu cầu cụ thể vẫn cần đối chiếu với mô tả công việc của vị trí ứng tuyển. Dự án chưa tự chứng minh năng lực nghiên cứu mô hình, huấn luyện quy mô lớn hoặc vận hành ở tải lớn.

### 11.2. Mức hiểu cần đạt ở mỗi chủ đề

1. **Giải thích:** diễn đạt khái niệm bằng lời của mình và một ví dụ cụ thể.
2. **Thực hiện:** tự viết một ví dụ nhỏ hoặc phần logic cốt lõi.
3. **Sửa lỗi:** nhận ra khi nào cách làm sai, tái hiện lỗi và kiểm tra bản sửa.
4. **Lựa chọn:** giải thích vì sao chọn cách này, đánh đổi gì và khi nào nên đổi.

Việc nhớ tên thư viện hay chạy thành công một ví dụ chưa đủ để đạt bốn mức này.

### 11.3. Các nhóm kiến thức và bài tự kiểm tra

| Nhóm kiến thức | Cần học và hiểu | Bài tự kiểm tra gắn với InsightAgent |
| --- | --- | --- |
| **Python và cấu trúc dữ liệu** | Functions, scope, mutability, list/dict/set/tuple, classes, exceptions, type hints, iterators/generators, context managers; Big O và lựa chọn cấu trúc dữ liệu. | Tự xử lý một fixture bán hàng: đọc file, kiểm tra cột, phát hiện dòng lỗi, nhóm doanh thu và đếm số đơn duy nhất; giải thích bộ nhớ và thời gian xử lý. |
| **Concurrency và hệ điều hành cơ bản** | Process/thread, bộ nhớ, I/O-bound và CPU-bound, async/await, blocking, timeout, cancellation và vòng đời process con. | Giải thích luồng gọi LLM và chạy SQL; thử timeout và chứng minh tác vụ thực thi dừng. Xác định bước nào có thể làm nghẽn API. |
| **SQL và database** | Grain, khóa, quan hệ, NULL, JOIN, aggregation, CTE, window functions; schema, constraints, migrations, transactions, indexes và query plans. | Tính doanh thu/AOV khi một đơn có nhiều mặt hàng; phát hiện JOIN làm nhân bản số liệu; giải thích cách tránh hai request tạo hai run trùng. |
| **HTTP và backend** | Request/response, methods, status codes, API contracts, validation, pagination; authentication/authorization; retry và idempotency. | Thiết kế request/response tạo run, trả lỗi input và kiểm tra owner. Giải thích vì sao gửi lại request không nên tạo công việc trùng. |
| **Dữ liệu và thống kê** | Mean/median, variance, distributions, missing/duplicates, sampling, outliers, đơn vị và mẫu số; phần trăm thay đổi, correlation và giới hạn kết luận nhân quả. | Kiểm chứng KPI bằng tay; giải thích một biến động doanh thu và chỉ rõ phần nào là phân rã đóng góp, phần nào chưa có bằng chứng nguyên nhân. |
| **ML nền tảng** | Regression/classification, features/labels, loss, optimization, train/validation/test, overfitting, regularization, leakage và metrics. | Làm một bài mô hình nhỏ ngoài luồng sản phẩm; tự chọn baseline, cách chia dữ liệu và metric; giải thích kết quả cùng giới hạn. |
| **LLM nền tảng** | Tokens, embeddings, context window, attention/Transformer ở mức khái niệm, sinh đầu ra theo xác suất; prompting, structured output, tool calling; phân biệt inference và training. | Giải thích luồng từ câu hỏi tới tool call và câu trả lời; chỉ rõ schema hợp lệ chưa bảo đảm SQL đúng nghiệp vụ hoặc kết luận đúng. |
| **Workflow, agent và MCP** | State machine, routing, planning, điều kiện dừng, retries, error classification, phụ thuộc bước, context/version; protocol, stdio, discovery và tool contracts. | Vẽ workflow câu đơn giản/câu nhiều bước/câu cần hỏi lại. Chỉ rõ quyền được kiểm tra ở đâu và điều gì xảy ra khi MCP server chết. |
| **Testing và evaluation** | Unit/integration/E2E, fixtures, mocks/fakes, regression; ground truth, held-out, tolerance, baseline, độ biến động và phân tích lỗi. | Viết kiểm thử bắt được lỗi double counting; phân biệt query chạy được với câu trả lời đúng; so sánh hai cấu hình mà không chỉnh đáp án để làm đẹp kết quả. |
| **An toàn và độ tin cậy** | Trust boundaries, ownership, SQL policy, prompt injection, upload limits, resource limits, secret handling, log redaction và kiểm soát tác dụng phụ. | User A không truy cập tài nguyên của B; nội dung trong file không đổi được quyền; query ngoài phạm vi bị chặn và timeout được kiểm chứng. |
| **Kỹ thuật phần mềm và vận hành** | Phân lớp, dependency boundaries, Git, configuration, dependency locks, Docker, CI, health checks, logs/traces, latency, quotas, persistence và phục hồi. | Chạy từ môi trường sạch; trace một lỗi qua UI/API/worker/tool; thử restart và chứng minh dữ liệu được lưu/khôi phục theo thiết kế. |
| **Product và giao tiếp kỹ thuật** | Nhu cầu người dùng, phạm vi MVP, acceptance criteria, thử trải nghiệm, đo giá trị, quyết định ưu tiên và trình bày đánh đổi. | Giải thích ai dùng sản phẩm, việc gì được hoàn thành, cách đã đo và vì sao hoãn một tính năng. Trình bày một lỗi thật cùng quá trình xử lý. |

Tài liệu Python mô tả `asyncio` là công cụ viết mã concurrent bằng `async/await`, phù hợp với nhiều tác vụ I/O. Khi học, cần phân biệt điều này với cách thực thi và giới hạn tác vụ tính toán nặng trong thiết kế của dự án. [asyncio — Asynchronous I/O](https://docs.python.org/3/library/asyncio.html).

### 11.4. Các phần cần học chủ động ngoài dự án

**Thuật toán và coding độc lập:** luyện các bài nhỏ về array/string, hash map, stack/queue, sorting, binary search và độ phức tạp. Bổ sung tree/graph cơ bản theo vị trí ứng tuyển. Thực hành trình bày cách giải, edge cases và tự kiểm tra mà không phụ thuộc AI viết hộ.

**Toán và ML cơ bản:** vector, ma trận, dot product, xác suất, kỳ vọng, variance và đạo hàm/gradient ở mức hiểu tối ưu mô hình. Làm một bài regression hoặc classification nhỏ với train/validation/test, baseline và metric phù hợp. Dự án dùng LLM có sẵn không tự tạo ra kinh nghiệm huấn luyện mô hình.

**Networking và OS:** học đường đi của request, DNS/TCP/HTTPS ở mức nền tảng, process/thread, memory, file permissions và signal. Gắn mỗi khái niệm với lỗi hoặc lựa chọn thực tế trong upload, API, worker và MCP stdio.

**Nền tảng LLM bổ sung:** hiểu embedding, attention, tokenization, pretraining/fine-tuning và khi nào cân nhắc retrieval. Chỉ tích hợp RAG hoặc fine-tuning vào sản phẩm khi có bài toán và cách đánh giá phù hợp.

**Đọc tài liệu và giao tiếp:** đọc được docs, error messages và logs; giải thích kiến trúc, nêu giả định, trình bày điều đã đo và giới hạn. Chuẩn bị cách mô tả dự án bằng tiếng Việt và tiếng Anh phù hợp với vị trí ứng tuyển.

### 11.5. Học theo từng giai đoạn của roadmap

| Giai đoạn triển khai | Kiến thức ưu tiên | Điều kiện chuyển tiếp về học tập |
| --- | --- | --- |
| **0 — Bài toán và dữ liệu** | Grain, định nghĩa KPI, SQL cơ bản, thống kê mô tả, user needs. | Tính lại được KPI và giải thích câu hỏi nào thiếu thông tin. |
| **1 — Foundation** | Python, modules, exceptions, HTTP, config, Git, schema/migrations. | Tự giải thích startup, request, validation và persistence. |
| **2 — Ingestion** | Parsing, types, null/duplicates, streaming, memory và versioning. | Giải thích cách xử lý file sai và kiểm chứng profile. |
| **3 — SQL tools** | SQL sâu hơn, AST/policy, resource limits và result contracts. | Phân biệt tính đúng nghiệp vụ với tính hợp lệ/an toàn của query. |
| **4 — MCP** | Protocols, IPC/stdio, process lifecycle, schemas và trust context. | Giải thích luồng tool call và xử lý server ngắt kết nối. |
| **5 — Agent MVP** | LLM output, tool calling, state machine, validation, retries và tests. | Vẽ, thực hiện và debug được một câu hỏi chạy trọn luồng. |
| **6 — Statistics/chart** | Phương pháp thống kê, null/sample size, chart semantics và provenance. | Kiểm chứng số liệu và biểu đồ bằng kết quả độc lập. |
| **7 — Multi-step/context** | Planning, dependencies, invariants, context và dataset versions. | Giải thích lỗi một bước ảnh hưởng toàn bộ kết luận thế nào. |
| **8 — Worker/security** | Transactions, concurrency, idempotency, leases, auth và cancellation. | Tái hiện và xử lý duplicate request, worker crash và lỗi quyền. |
| **9 — Frontend** | UI state, async requests, error recovery và usability. | Người khác dùng được luồng chính; giải thích cách tránh hành vi sai khi refresh. |
| **10 — Evaluation** | Baselines, held-out, leakage, metrics, variability và error analysis. | Trình bày báo cáo có thể tái lập và lý do chọn cấu hình. |
| **11 — Deployment** | Containers, networking, CI, secrets, storage và observability. | Tự triển khai, tìm lỗi và kiểm tra phục hồi theo phạm vi đã chọn. |

Đây là bản đồ học theo phụ thuộc, không yêu cầu chờ hoàn thành một giai đoạn mới được học chủ đề khác. Theo định hướng product ở mục 10, UI tối giản, nghiên cứu người dùng và evaluation cần được thực hành sớm trong các luồng nhỏ.

### 11.6. Quy trình vừa làm vừa học cho mỗi task

1. **Viết yêu cầu và dự đoán luồng:** input/output, trạng thái, edge cases và kiến thức chưa hiểu.
2. **Đọc tài liệu đúng phần cần dùng:** thử một ví dụ nhỏ để kiểm tra hiểu biết trước khi đưa vào sản phẩm.
3. **Tự triển khai hoặc giải thích phần cốt lõi:** nếu dùng AI hỗ trợ, kiểm tra từng quyết định quan trọng và tự làm lại một đoạn nhỏ.
4. **Kiểm chứng:** chọn test, phép tính độc lập hoặc thử tình huống lỗi phù hợp; giải thích vì sao bằng chứng đó đủ cho phạm vi task.
5. **Ghi lại bài học:** vấn đề, phương án, lựa chọn, kết quả đo, lỗi gặp và điều sẽ đổi khi yêu cầu thay đổi.

Mỗi tuần nên có một lần tự trình bày một phần hệ thống và một bài Python/SQL mới để kiểm tra khả năng áp dụng kiến thức ngoài code quen thuộc. Điều chỉnh khối lượng theo nền tảng và thời gian thực tế.

### 11.7. Câu hỏi phỏng vấn nên tự trả lời được

1. Người dùng của InsightAgent là ai, công việc nào được giải quyết và có bằng chứng gì về giá trị?
2. Vì sao dùng DuckDB và PostgreSQL? Khi nào thiết kế hiện tại không còn phù hợp?
3. Một dòng là một mặt hàng trong đơn thì tính số đơn và AOV thế nào?
4. JOIN có thể làm sai doanh thu trong trường hợp nào? Cách phát hiện và sửa?
5. `async/await` giúp phần nào trong luồng hiện tại? Phần nào cần xử lý ở process/worker riêng?
6. SQL chạy thành công có bảo đảm trả lời đúng không? Validator kiểm tra được gì và chưa kiểm tra được gì?
7. Agent cần state, routing, hỏi lại và giới hạn bước như thế nào?
8. MCP giải quyết điều gì trong dự án? Quyền, sandbox và SQL policy được thực hiện ở đâu?
9. Một ô trong CSV chứa chỉ dẫn cho AI thì hệ thống xử lý thế nào?
10. Khi request được gửi hai lần hoặc worker chết, run và artifact có trạng thái gì?
11. Có hai user thì bằng chứng nào cho thấy họ không đọc được dữ liệu của nhau?
12. Benchmark được tạo và giữ lại thế nào? Cách tránh dùng câu hỏi đã tối ưu prompt để tuyên bố chất lượng tổng quát?
13. Nếu latency hoặc chi phí tăng, sẽ đo và tối ưu phần nào trước?
14. Nếu dữ liệu lớn hơn phạm vi đã kiểm thử, cần đo gì trước khi thay đổi kiến trúc?
15. Một lỗi thật từng gặp là gì, nguyên nhân, cách tái hiện, bản sửa và regression test ra sao?

### 11.8. Bài tự kiểm tra trước khi đi phỏng vấn

- [ ] Vẽ và giải thích kiến trúc cùng một request chạy trọn hệ thống trong khoảng 10 phút.
- [ ] Tự làm bài Python và SQL mới, nêu edge cases và kiểm tra đáp án.
- [ ] Tính lại KPI trên fixture có NULL, hoàn trả và nhiều dòng mỗi đơn.
- [ ] Giải thích và xử lý được lỗi quyền, lỗi double counting và lỗi timeout/concurrency.
- [ ] Giải thích một số lựa chọn thiết kế bằng yêu cầu, đánh đổi và bằng chứng đã đo.
- [ ] Trình bày được baseline, benchmark, nhóm lỗi và giới hạn chất lượng của agent.
- [ ] Phân biệt nền tảng ML đã học với những phần inference/orchestration thực sự triển khai trong dự án.
- [ ] Có thể chạy, debug và sửa một phần hệ thống khi không có AI viết hộ.
- [ ] Mô tả chính xác phạm vi đã kiểm thử; nêu các phần chưa làm và chưa có bằng chứng.
- [ ] Đối chiếu những khoảng trống còn lại với mô tả công việc sẽ ứng tuyển.

Đây là bộ tự kiểm tra đề xuất cho việc chuẩn bị, không phải cam kết vượt qua mọi vòng phỏng vấn.

### 11.9. Tài liệu học gắn với các chủ đề

- [The Python Tutorial](https://docs.python.org/3/tutorial/): data structures, functions, modules, exceptions, classes và generators. Tài liệu giả định đã có hiểu biết lập trình cơ bản; nếu bắt đầu từ con số không, cần học và thực hành biến, điều kiện, vòng lặp, hàm trước.
- [Python asyncio](https://docs.python.org/3/library/asyncio.html): nền tảng `async/await`, concurrent I/O và quản lý tác vụ.
- [PostgreSQL — Transactions](https://www.postgresql.org/docs/current/tutorial-transactions.html): giao dịch và cách nhóm các thay đổi liên quan.
- [Google Machine Learning Crash Course](https://developers.google.com/machine-learning/crash-course): regression, classification, loss/gradient descent, overfitting, neural networks, embeddings và phần giới thiệu LLM.
- [scikit-learn — Common pitfalls](https://scikit-learn.org/stable/common_pitfalls.html): preprocessing và data leakage khi huấn luyện/đánh giá mô hình.
- [Hugging Face — How do Transformers work?](https://huggingface.co/learn/llm-course/chapter1/4): attention, các loại kiến trúc Transformer và mục tiêu language modeling.

Chọn tài liệu theo task đang thực hiện và lỗ hổng đã nhận ra qua bài tự kiểm tra. Không cần hoàn thành toàn bộ các tài liệu trước khi bắt đầu xây luồng sản phẩm nhỏ đầu tiên.
