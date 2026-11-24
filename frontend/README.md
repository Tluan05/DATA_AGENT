# InsightAgent Frontend

Workspace React + TypeScript có hai chế độ: database → Agent/chat → evidence live, và upload CSV → profile → SQL → evidence file. Luồng live dùng API thật và model local; chất lượng model đang được nghiệm thu. Chưa có chart hoặc xác thực nhiều người dùng. Xem [cách chạy PostgreSQL/Ollama](../docs/engineering/live-database.md).

## Chạy local

Cài Node.js và npm. Dependency hiện được khóa trong `package-lock.json`; build đã kiểm tra trên Node 18.19.1 của máy dự án. Vite 6 được chọn để tương thích môi trường này.

Tại gốc repository, chạy backend trong terminal thứ nhất:

```bash
.venv/bin/uvicorn insightagent.api:create_app --factory --host 127.0.0.1 --port 8000
```

Backend đọc cấu hình `.env` hiện có; xem `docs/engineering/development.md` nếu cần thiết lập database.

Trong terminal thứ hai:

```bash
cd frontend
npm ci
npm run dev
```

Mở **http://127.0.0.1:5173**. FE gửi `/api/...` cùng origin; Vite bỏ tiền tố `/api` rồi chuyển đến FastAPI tại `127.0.0.1:8000`. Không cần sửa CORS backend khi dùng proxy này.

Nếu backend chạy cổng khác:

```bash
INSIGHTAGENT_API_TARGET=http://127.0.0.1:8001 npm run dev
```

Đây là cấu hình proxy lúc phát triển. `npm run build` tạo thư mục `dist/`; triển khai bản build cần reverse proxy `/api` tới backend. `npm run preview` chỉ phục vụ kiểm tra bản build tĩnh, không được cấu hình proxy API trong dự án này.

## Chức năng

- Database: chọn nguồn đã đăng ký, bấm tên bảng hoặc tab **Xem dữ liệu**, xem cấu trúc rồi bấm **Đọc dữ liệu**. Chọn giới hạn 25/50/100/500 dòng; giữ NULL, mã chuỗi và Decimal từ backend, có cảnh báo cắt dòng và evidence.
- Mở tab/đổi bảng chỉ đọc schema; chỉ bấm nút mới chạy query. Đổi bảng/nguồn bỏ qua phản hồi đến muộn; refresh không gửi lại query. Lần đọc mới lấy dữ liệu mới đã commit.
- Tab **Hỏi Agent** dùng model local; chất lượng phải đọc báo cáo đánh giá, không suy từ việc SQL chạy thành công.
- Chat đọc tối đa 50 run mới nhất lúc mở; **Tải hội thoại cũ hơn** đọc page trước, **Tải lại lịch sử** chỉ GET metadata. Bấm **Xem kết quả và evidence** mới đọc artifact của run được chọn.
- ID hội thoại lưu trên trình duyệt được xác minh lại với nguồn phía server, kể cả khi chưa có run. Trình duyệt chặn storage hoặc hết quota vẫn gửi câu hỏi được; UI báo khi không lưu được ID để khôi phục sau refresh.
- Polling trạng thái có deadline và tăng khoảng chờ khi lỗi mạng; **Đọc lại trạng thái** chỉ GET. POST mất phản hồi không tự gửi lại: dùng **Tải lại lịch sử** để kiểm tra trước khi gửi tiếp. Deadline HTTP chỉ dừng chờ, không chứng minh backend đã hủy query.
- Upload CSV UTF-8 tối đa 128 MiB; hiển thị lỗi trả từ backend.
- Xem số dòng/cột, dòng trùng, tên cột gốc/chuẩn hóa, số ô thiếu và mẫu dữ liệu.
- Mở dataset bằng ID và version cụ thể; thêm phiên bản mà không ghi đè dữ liệu cũ.
- Lịch sử tối đa tám dataset trên trình duyệt này, chỉ lưu ID/version/tên. Đây không phải danh sách dataset đầy đủ từ server.
- Nhập SELECT trên `records`, chọn giới hạn 1–500 dòng, đọc kết quả và cảnh báo bị cắt.
- Xem evidence, đọc lại evidence đã lưu trên backend và tải JSON.
- Đổi dataset/version sẽ reset vùng truy vấn và bỏ qua response đến muộn. Không tự gửi lại query/upload khi refresh.

`/health` chỉ xác nhận tiến trình API phản hồi, chưa kiểm tra database/storage. Cột được giữ dạng chuỗi trong DuckDB; dùng `TRY_CAST` khi tính toán. Hủy request ở trình duyệt không đồng nghĩa với hủy truy vấn đang chạy trên backend.

## Cấu trúc và cách đọc

```text
src/
├── App.tsx                       # Gắn trang làm việc
├── pages/WorkspacePage.tsx        # Dataset đang chọn, tabs, lịch sử local
├── features/datasets/            # Upload, mở version, profile, API và types
├── features/queries/             # SQL, kết quả, evidence, API và types
├── features/live/                # Chat, trạng thái run, xem bảng/schema và evidence DB
│   └── types.ts                 # Hợp đồng evidence chung cho chat và lần đọc bảng
├── components/                   # Table, loading và thông báo lỗi dùng chung
├── lib/http.ts                   # Fetch và chuẩn hóa lỗi FastAPI
├── lib/types.ts                  # CellValue dùng chung giữa file và database
└── styles/global.css             # Layout responsive và trạng thái tương tác
```

Đọc `WorkspacePage.tsx` → `features/datasets/api.ts` → `SqlPanel.tsx` → `features/queries/api.ts` → `EvidencePanel.tsx`. TypeScript dùng comment `//` tiếng Việt trước hàm. Dữ liệu CSV/SQL được render dưới dạng text, không dùng HTML động.

## Kiểm tra

```bash
npm run build
npm test
```

Bộ test dùng Node test runner, React Testing Library và jsdom. Các ca kiểm tra: upload/profile/query/evidence/version; lỗi CSV/SQL; response query đến muộn khi đổi dataset; lỗi validation/proxy. Đây là kiểm thử DOM với HTTP mô phỏng, không phải E2E trình duyệt thật.

Cập nhật 06/11/2026: bốn file test (21 kịch bản) đạt khi chạy đầy đủ Node/tsx với IPC; TypeScript/Vite build đạt, bao gồm kiểm tra biến/import và tham số không dùng. Bổ sung regression storage bị chặn/hết quota, polling phục hồi, POST mất phản hồi không retry, hội thoại sai nguồn, response chat đến muộn, phân trang lịch sử và evidence chỉ đọc khi mở. Trong sandbox chặn IPC, Node có thể chỉ báo tên bốn file; không dùng kết quả đó thay cho 21 kịch bản thực. Chưa có kiểm chứng trực quan trình duyệt cho đợt này.

Đợt gom kiểu dữ liệu dùng chung đã đối chiếu JavaScript sau khi bỏ type/comment của bốn file đang dùng: kết quả biên dịch giữ nguyên. Thay đổi chỉ tổ chức type/import và kiểm tra tĩnh, không đổi request, polling hoặc cách hiển thị.

Cập nhật 05/11/2026: ba file test (10 kịch bản) đạt; bổ sung kiểm tra tab data không tự query/retry, evidence/NULL/mã, response đến muộn khi đổi bảng/nguồn. Build TypeScript/Vite đạt. Proxy Vite → API → PostgreSQL thật đã đọc 50 dòng có cảnh báo cắt và đọc lại evidence khớp. Công cụ trình duyệt không kết nối được trong lần này nên chưa xác minh trực quan tab data.

Đã smoke-test proxy Vite với FastAPI/database tạm: trang FE, health, CSV lỗi, CSV hợp lệ/profile, SQL bị chặn, kết quả bị cắt, đọc lại evidence và giữ version cũ. Dữ liệu người dùng trong `var/` và PostgreSQL không bị dùng cho smoke test. Chưa có phiên trình duyệt kết nối để xác minh trực quan desktop/mobile.

## Kiểm thử thủ công

1. Upload `fixtures/kpi_reference.csv`, xem profile và mẫu dữ liệu.
2. Mở tab SQL, chạy `SELECT COUNT(*) AS row_count FROM records`: nhận 24.
3. Chạy `SELECT * FROM records` với giới hạn 1: bảng hiển thị một dòng và cảnh báo kết quả bị cắt.
4. Mở Bằng chứng, chọn Đọc lại từ backend và Tải JSON.
5. Chạy `DROP TABLE records`: hiển thị lỗi, không có kết quả thành công cũ.
6. Thêm version mới; mở lại version 1 bằng ID để kiểm tra dữ liệu cũ còn nguyên.
7. Kiểm tra bố cục ở màn hình hẹp và thao tác bằng bàn phím. Các tab hỗ trợ phím mũi tên/Home/End.
