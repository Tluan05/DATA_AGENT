# InsightAgent Frontend

Giao diện React + TypeScript cho một luồng duy nhất: chọn nguồn database đã đăng ký phía server
(warehouse Olist hoặc nguồn demo), hỏi Agent bằng tiếng Việt, xem dữ liệu bảng và evidence. Luồng
upload CSV đã gỡ (25/11/2026). Chưa có chart hoặc xác thực nhiều người dùng. Xem
[hướng dẫn nguồn live](../docs/engineering/live-database.md) và [warehouse](../docs/engineering/warehouse.md).

## Chạy local

Cài Node.js và npm. Dependency khóa trong `package-lock.json`; build đã kiểm tra trên Node 18.19.1 của
máy dự án. Vite 6 được chọn để tương thích môi trường này.

Tại gốc repository, chạy backend với cấu hình nguồn (xem [warehouse](../docs/engineering/warehouse.md#đăng-ký-nguồn-olist-cho-agent)):

```bash
.venv/bin/python backend/scripts/run_live_api.py --sources var/sources/live.json --data-root var/live-olist --port 8000
```

Trong terminal thứ hai:

```bash
cd frontend
npm ci
npm run dev
```

Mở **http://127.0.0.1:5173**. FE gửi `/api/...` cùng origin; Vite bỏ tiền tố `/api` rồi chuyển đến
FastAPI tại `127.0.0.1:8000`. Backend chạy cổng khác thì đặt `INSIGHTAGENT_API_TARGET=http://127.0.0.1:8001`.

Đây là cấu hình proxy lúc phát triển. `npm run build` tạo thư mục `dist/`; triển khai bản build cần
reverse proxy `/api` tới backend. `npm run preview` chỉ kiểm tra bản build tĩnh, không có proxy API.

## Chức năng

- Chọn nguồn đã đăng ký; trạng thái hợp đồng ngữ nghĩa hiển thị cạnh tên nguồn.
- Tab **Xem dữ liệu**: bấm tên bảng, xem cấu trúc rồi bấm **Đọc dữ liệu** (25/50/100/500 dòng); giữ NULL,
  mã chuỗi và Decimal từ backend, có cảnh báo cắt dòng và evidence. Mở tab/đổi bảng chỉ đọc schema; chỉ
  bấm nút mới chạy query. Đổi bảng/nguồn bỏ qua phản hồi đến muộn; refresh không gửi lại query.
- Tab **Hỏi Agent** dùng LLM local (Qwen3 4B Instruct qua Ollama); chất lượng phải đọc báo cáo đánh giá, không suy từ việc SQL chạy được.
  Câu hỏi KPI chưa phê duyệt được Agent hỏi lại.
- Chat đọc tối đa 50 run mới nhất lúc mở; **Tải hội thoại cũ hơn** đọc page trước, **Tải lại lịch sử** chỉ
  GET metadata. Bấm **Xem kết quả và evidence** mới đọc artifact của run được chọn.
- ID hội thoại lưu trên trình duyệt được xác minh lại với nguồn phía server. Trình duyệt chặn storage
  hoặc hết quota vẫn gửi câu hỏi được; UI báo khi không lưu được ID để khôi phục sau refresh.
- Polling trạng thái có deadline và tăng khoảng chờ khi lỗi mạng; **Đọc lại trạng thái** chỉ GET. POST mất
  phản hồi không tự gửi lại: dùng **Tải lại lịch sử** để kiểm tra trước khi gửi tiếp.

`/health` chỉ xác nhận tiến trình API phản hồi. Hủy request ở trình duyệt không đồng nghĩa với hủy truy
vấn đang chạy trên backend.

## Cấu trúc

```text
src/
├── App.tsx                       # Gắn trang Database
├── features/live/                # Chọn nguồn, chat, trạng thái run, xem bảng/schema và evidence
│   └── types.ts                 # Hợp đồng evidence chung cho chat và lần đọc bảng
├── components/                   # Bảng dữ liệu và thông báo lỗi dùng chung
├── lib/http.ts                   # Fetch và chuẩn hóa lỗi FastAPI
├── lib/storage.ts                # localStorage an toàn khi bị chặn/hết quota
├── lib/types.ts                  # CellValue của kết quả PostgreSQL
└── styles/global.css             # Layout responsive và trạng thái tương tác
```

TypeScript dùng comment `//` tiếng Việt trước hàm. Dữ liệu được render dưới dạng text, không dùng HTML động.

## Kiểm tra

```bash
npm run build
npm test
```

Node test runner, React Testing Library và jsdom; HTTP được mô phỏng, không phải E2E trình duyệt thật.
Ngày 25/11/2026 (sau khi gỡ luồng CSV): 3 file test, 16 kịch bản đạt; TypeScript và Vite build đạt. Các
kịch bản gồm đổi nguồn/bảng, phản hồi đến muộn, storage bị chặn/hết quota, polling phục hồi, POST mất
phản hồi không retry, hội thoại sai nguồn, phân trang lịch sử, evidence chỉ đọc khi mở. Chưa kiểm chứng
trực quan trên trình duyệt cho đợt này.
