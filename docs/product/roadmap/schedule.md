# Lịch trình và cách quản lý công việc

### Lịch tham khảo 10 tuần

Đây là ước lượng cho một người đã có nền tảng Python/SQL/backend và dành khoảng 15–20 giờ mỗi tuần. Nếu phải học mới các thành phần hoặc vướng kiểm thử an toàn, kéo dài lịch thay vì bỏ tiêu chí nghiệm thu.

| Tuần | Trọng tâm | Mốc kiểm tra cuối tuần |
| --- | --- | --- |
| 1 | Giai đoạn 0–1 | Dataset, 20 câu hỏi chuẩn, API và database chạy |
| 2 | Giai đoạn 2 | CSV upload/profile/version đúng |
| 3 | Giai đoạn 3 | SQL service và policy có tests |
| 4 | Giai đoạn 4–5 | Hai tools qua MCP và MVP hỏi đáp |
| 5 | Giai đoạn 6 | Statistics, chart, XLSX |
| 6 | Giai đoạn 7 | Multi-step, follow-up và evidence |
| 7 | Giai đoạn 8 | Worker, run lifecycle, ownership |
| 8 | Giai đoạn 9 | UI nối API thật và E2E |
| 9 | Giai đoạn 10 | Benchmark, baseline, sửa nhóm lỗi lớn |
| 10 | Giai đoạn 11 | CI, clean setup, demo và tài liệu |

### Nếu chỉ có 6 tuần

Ưu tiên hoàn thành MVP giai đoạn 0–5, thêm bar/line chart, UI tối giản và đóng gói/tests/benchmark cho **đúng phạm vi đã có**. Hoãn XLSX, thống kê nâng cao, multi-step sâu và hosted multi-user demo. Vẫn giữ kiểm tra SQL, evidence và giới hạn retry; ghi rõ tính năng chưa làm trong README/CV.

### Cách chia task hàng ngày

Mỗi task nên có một đầu ra kiểm chứng được, thường hoàn thành trong 0,5–2 ngày; tách tiếp nếu lớn hơn.

```text
Tên task: Chặn truy vấn truy cập bảng ngoài dataset
Giai đoạn: 3
Đầu vào: SQL policy + dataset registry
Việc làm: Parse bảng tham chiếu và kiểm tra quyền
Đầu ra: Validator + mã lỗi + regression tests
Nghiệm thu: Bảng hợp lệ chạy được; bảng ngoài quyền bị chặn
Bằng chứng: Test command/result + ví dụ request/response
```

Cuối mỗi tuần: chạy lại demo hiện có, cập nhật checklist, ghi các lỗi còn mở và chọn task tuần sau theo phụ thuộc. Không đánh dấu một giai đoạn xong chỉ vì đã có file hoặc endpoint.

---

[Mục lục lộ trình](index.md)
