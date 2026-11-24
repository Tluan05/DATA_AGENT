# Phạm vi và nguyên tắc

### Người dùng và bài toán

Người dùng mục tiêu là nhân viên vận hành cửa hàng hoặc thương mại điện tử cần phân tích doanh thu, đơn hàng, ngành hàng và khu vực từ dữ liệu xuất CSV/XLSX.

Các câu hỏi ưu tiên:

1. Doanh thu thuần trong tháng là bao nhiêu?
2. Ngành hàng nào đóng góp nhiều doanh thu nhất?
3. Số đơn và giá trị đơn trung bình thay đổi như thế nào?
4. Vẽ doanh thu theo tháng.
5. Ngành hàng/khu vực nào đóng góp vào mức giảm doanh thu tháng 8 so với tháng 7?
6. Còn tháng 9 thì sao?

Với câu hỏi “tại sao”, hệ thống phân biệt **phân rã đóng góp**, **mối tương quan** và **nguyên nhân**; không kết luận nhân quả chỉ từ dữ liệu mô tả.

### Phạm vi theo mốc sản phẩm

| Mốc | Phạm vi | Điều kiện đạt |
| --- | --- | --- |
| MVP kỹ thuật — hết giai đoạn 5 | CSV, profile, SQL tool, MCP, workflow một agent, API và evidence | Câu hỏi đơn giản chạy trọn luồng; có kiểm tra SQL, hỏi lại, retry giới hạn và trace cơ bản |
| Bản phân tích — hết giai đoạn 7 | XLSX, thống kê, chart, multi-step và follow-up | Một bài toán so sánh nhiều bước có bằng chứng; biểu đồ dùng đúng kết quả đã tính |
| Bản ứng dụng — hết giai đoạn 9 | Worker, persistence đầy đủ, phân quyền, frontend | Người dùng thao tác qua UI; run có thể được theo dõi/hủy; tài nguyên được kiểm tra quyền |
| Bản portfolio — hết giai đoạn 11 | Benchmark, baseline, CI, Docker, demo và báo cáo | Có số liệu đánh giá thật, hướng dẫn chạy từ máy sạch và giới hạn được công bố |

### Giới hạn V1

- Một agent điều phối nhiều tools; planner/router/validator là các bước trong workflow.
- Một dataset hoạt động trong mỗi cuộc hội thoại; chưa hỗ trợ JOIN tùy ý giữa nhiều dataset.
- Python chỉ chạy các hàm phân tích có tham số cấu trúc do developer viết. Sinh và chạy Python tùy ý nằm ngoài V1.
- Một MCP server dùng trong hệ thống. Chưa mở public MCP endpoint và chưa xây hệ thống phân quyền MCP cho bên thứ ba.
- Không thêm multi-agent, fine-tuning hoặc vector database nếu chưa có bài toán và phép đo chứng minh nhu cầu.
- Phát triển local trước; chỉ mở demo có người dùng khi hoàn thành kiểm tra quyền và giới hạn tài nguyên.

---

[Mục lục lộ trình](index.md)
