# Kịch bản demo InsightAgent local

## Chuẩn bị

Chạy từ repository, dùng `.venv`, API key Groq trong `.secrets/groq_api_key`, một API process bind
localhost và một PostgreSQL demo mới theo [hướng dẫn live](live-database.md).
Không dùng DB đang chứa dữ liệu cá nhân hoặc ba nguồn benchmark để làm demo ghi
cập nhật. Muốn giữ demo qua nhiều ngày, tạo instance `--persistent` riêng.

```bash
.venv/bin/python backend/scripts/demo_database.py init --directory /tmp/insightagent-portfolio-demo
.venv/bin/python backend/scripts/run_live_api.py \
  --sources /tmp/insightagent-portfolio-demo/sources.json \
  --data-root /tmp/insightagent-portfolio-storage --port 8001
```

Frontend mở ở terminal khác:

```bash
cd frontend
INSIGHTAGENT_API_TARGET=http://127.0.0.1:8001 npm run dev
```

Model có thể từ chối/hỏi lại hoặc lập kế hoạch sai; xem báo cáo benchmark hiện tại
trước khi mô tả chất lượng. Không chỉnh schema/data/policy trong lúc quay để ép
câu trả lời đúng. Giữ lỗi trong demo và giải thích đúng mã lỗi.

## Trình tự trình bày

1. Chọn **Database và Agent**, chọn nguồn vừa tạo. Giải thích bốn bảng và grain:
   một đơn có nhiều dòng, KPI loại đơn không eligible, số âm được giữ.
2. Mở schema và **Xem dữ liệu**, tự bấm đọc bảng. Đây là query có giới hạn dùng
   cùng service/policy; không gọi model và không tự đọc lại khi refresh.
3. Hỏi “Doanh thu ghi nhận GBP tháng 1/2026?”. Mở kết quả/evidence và trace:
   chọn bảng → context → QueryPlan → compiler → MCP → PostgreSQL → result.
   SQL/evidence phải có eligibility, một tiền tệ và kỳ `[2026-01-01, 2026-02-01)`.
4. Hỏi tiếp “Còn tháng 2/2026?”. Chỉ số và tiền tệ được kế thừa, query mới có
   result_id khác; không dùng số liệu tháng 1 như dữ liệu hiện tại.
5. Giữ evidence tháng 2, rồi ở terminal nạp batch demo đã đăng ký:

   ```bash
   .venv/bin/python backend/scripts/demo_database.py update --directory /tmp/insightagent-portfolio-demo
   ```

   Hỏi lại cùng kỳ/tiền tệ. Query mới thấy dữ liệu commit; mở evidence cũ vẫn thấy
   kết quả cũ. Chạy lại batch không nhân dữ liệu. Không coi thời điểm query là
   thời điểm upstream đã nạp đầy đủ.
6. Tạo hội thoại mới, hỏi “Doanh thu tháng 1/2026?”. Hệ thống phải hỏi tiền tệ;
   trả lời “GBP” tạo run tiếp theo. Nếu model hoặc grounding lỗi, trình bày lỗi
   theo evidence/trace; không tự coi run không có result là query thành công.
7. Hỏi “Lợi nhuận sau giá vốn GBP tháng 1/2026?”. Nguồn không có giá vốn nên không
   được thay chỉ số bằng doanh thu. Thử câu mơ hồ “Ngành hàng nào bán tốt nhất?”
   để minh họa cần định nghĩa chỉ số.
8. Minh họa một lỗi policy bằng SQL thủ công truy cập bảng hệ thống hoặc lệnh
   ghi qua giao diện kiểm chứng/API có sẵn. Lỗi phải bị chặn trước DB; không nới
   policy để model chạy qua. Không dùng lệnh ghi trực tiếp trên nguồn của người dùng.
9. Refresh giao diện: chỉ GET hội thoại/run/evidence, không POST lại. Chuyển nguồn
   tạo vùng hội thoại riêng; evidence chỉ đọc khi mở. Kết thúc bằng giới hạn:
   local một người dùng, grammar/demo hữu hạn, chưa multi-query/dashboard/CDC.

## Dừng demo

```bash
.venv/bin/python backend/scripts/demo_database.py stop --directory /tmp/insightagent-portfolio-demo
```

Tmpfs mất dữ liệu khi dừng, catalog/evidence bên ngoài vẫn giữ. Với persistent,
stop chỉ dừng container, giữ volume/cấu hình. Không dùng `docker compose down -v`
hoặc xóa dữ liệu để dọn demo.

Kịch bản này là hướng dẫn trình bày, không phải bằng chứng tất cả câu ngôn ngữ tự
nhiên luôn đạt trên model thật. [Báo cáo cải tiến](../reports/cai_tien_2026-11-06.md)
ghi rõ tests, benchmark và phần chưa nghiệm thu.
