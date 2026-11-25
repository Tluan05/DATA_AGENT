# Warehouse PostgreSQL và nạp dữ liệu Olist

Cập nhật 25/11/2026 (giai đoạn P2 của [kế hoạch hợp nhất một luồng database](../product/ke_hoach_hop_nhat_database.md)).

Warehouse là PostgreSQL riêng cho dữ liệu phân tích, tách khỏi DB catalog của ứng dụng (`db`).
Dữ liệu được nạp bằng CLI quản trị `insightagent-load`, không có upload trên giao diện. Agent đọc
warehouse như một nguồn live bằng role chỉ đọc `insight_reader`, theo hợp đồng ngữ nghĩa `olist-v1`
(xem [mục đăng ký nguồn](#đăng-ký-nguồn-olist-cho-agent)).

## Cấu trúc

| Schema | Nội dung | Ai đọc |
| --- | --- | --- |
| `raw_olist` | Bản sao nguyên văn từng file CSV (mọi cột `text`) kèm `_load_id`; giữ mọi lần nạp đã công bố | Chỉ quản trị |
| `olist` | Bảng có kiểu, PK/FK, index cột FK, dựng lại từ lần nạp đang công bố | `insight_reader` |
| `meta` | `load_batches` (lần nạp, trạng thái, manifest SHA-256), `load_files` (SHA-256, số byte, số dòng từng file), `dq_results` (kết quả kiểm chất lượng), view `current_loads` | `insight_reader` chỉ đọc view `current_loads` |

Bảng `olist`: `customers`, `sellers`, `product_categories` (từ file bản dịch ngành hàng),
`products`, `orders`, `order_items`, `order_payments`, `order_reviews`. Tên cột giữ nguyên như file
nguồn (kể cả lỗi chính tả `product_name_lenght`) để truy vết từng cột. `geolocation` chỉ nằm ở raw.

Quyết định kiểu dữ liệu nằm trong spec `backend/src/insightagent/database/warehouse/olist.py`: mã bưu
chính là `text` (giữ số 0 đầu); thời gian là `timestamp` không múi giờ vì file ghi giờ địa phương
Brazil, không kèm offset; tiền `numeric(12,2)` BRL; khóa chính đánh giá là `(review_id, order_id)`.

## Cách chạy

```bash
# 1. Tạo mật khẩu warehouse (quản trị và role đọc) nếu chưa có; không ghi đè file cũ.
.venv/bin/python scripts/setup_env.py
# 2. Chạy warehouse (Compose), publish 127.0.0.1:${WAREHOUSE_PORT:-5434}.
docker compose up -d warehouse
# 3. Nạp Olist; lần đầu tạo role insight_reader bằng file mật khẩu đọc.
.venv/bin/insightagent-load olist --source data/olist --port 5434 --database warehouse \
    --user postgres --password-file .secrets/warehouse_admin_password \
    --reader-password-file .secrets/warehouse_reader_password
```

CLI in báo cáo JSON: `status` (`published`/`skipped`), `load_id`, `manifest_sha256`, số dòng raw và
bảng đích, kết quả kiểm chất lượng. Không in dòng dữ liệu hay mật khẩu. Không dùng
`docker compose down -v` (xóa volume warehouse).

## Quy trình một lần nạp

1. Kiểm từng file: tồn tại, SHA-256 đúng bản đã ghim trong spec, header đúng thứ tự. File khác bản
   đã kiểm chứng bị từ chối (`LOAD_FILE_CHECKSUM`); bản dữ liệu mới phải cập nhật spec có review.
   `data/` chỉ được đọc.
2. Khóa advisory theo schema đích; lần nạp song song nhận `LOAD_BUSY`.
3. Bộ file trùng lần đã công bố (cùng `manifest_sha256`) thì `skipped`: nạp lại không tạo dữ liệu trùng.
4. Ghi `meta.load_batches` trạng thái `loading` (commit riêng).
5. Một transaction: COPY vào raw (hash lại đúng byte đang COPY), dựng bảng có kiểu trong
   `olist_build`, kiểm chất lượng, thêm ràng buộc, cấp quyền, đổi tên `olist_build` thành `olist`.
   Người đọc chỉ thấy bản cũ hoặc bản mới hoàn chỉnh.
6. Lỗi: rollback, bản đang công bố giữ nguyên; `load_batches` ghi `failed` + mã lỗi, `dq_results` ghi
   kết quả kiểm khi lỗi do chất lượng. Không tự retry.

Ô trống ở cột không phải text được hiểu là thiếu (`NULL`); cột text giữ nguyên giá trị nguồn. Giá
trị không chuyển được kiểu làm hỏng cả lần nạp (`LOAD_CAST`), không bị loại âm thầm.

### Luật chất lượng

| Luật | Mức | Ý nghĩa |
| --- | --- | --- |
| `row_count_matches_raw` | error | Số dòng bảng đích bằng số dòng raw của lần nạp |
| `not_null` | error | Cột bắt buộc không thiếu |
| `primary_key_unique` | error | Khóa chính duy nhất |
| `foreign_key_<bảng cha>` | error / warning | Dòng con có cha; quan hệ không ép buộc (products → product_categories) chỉ cảnh báo |
| `domain` | error / warning | Giá trị thuộc tập cho phép (trạng thái đơn, loại thanh toán) hoặc trong khoảng (giá ≥ 0, điểm 1–5) |

Lần nạp Olist thật ngày 25/11/2026 (khoảng 7 giây): số dòng bảng đích khớp file nguồn (99.441 đơn,
112.650 dòng hàng, 103.886 thanh toán, 99.224 đánh giá, 32.951 sản phẩm, 3.095 người bán, 71 ngành
hàng); một cảnh báo: 13 sản phẩm thuộc 2 ngành hàng chưa có bản dịch.

## Đăng ký nguồn Olist cho Agent

```bash
# Tạo sources.json mới (không ghi đè): Olist đứng đầu, có thể gộp nguồn demo sẵn có.
.venv/bin/python backend/scripts/warehouse_source.py --output var/sources/live.json \
    --include .secrets/retail-demo-20261105/sources.json
# Chạy API với nguồn này (frontend: cd frontend && npm run dev, chọn nguồn ở tab Database).
.venv/bin/python backend/scripts/run_live_api.py --sources var/sources/live.json --data-root var/live-olist --port 8000
```

Cấu hình nguồn ghim `semantic_version = "olist-v1"` và `semantic_sha256`; sửa hợp đồng thì registry
từ chối file cũ (`SOURCE_CONFIG`) cho tới khi tạo lại cấu hình. `warehouse_lineage = true` bật ghi lần
nạp vào evidence.

Hợp đồng `olist-v1` (`backend/src/insightagent/semantic/contracts/olist-v1.toml`):

- Trạng thái `MAPPED`, `business_approved = false`: Agent chỉ đọc, đếm dòng, liệt kê, nhóm theo chiều
  và lọc. Câu hỏi KPI (doanh thu, phí vận chuyển, tổng thanh toán, số đơn hợp lệ, số khách hàng) được
  nhận diện và hỏi lại kèm định nghĩa đề xuất, không gọi model và không truy vấn. Định nghĩa đề xuất
  chờ phê duyệt ở mục 5 của [kế hoạch](../product/ke_hoach_hop_nhat_database.md).
- "Số đơn hàng" là đếm mọi dòng bảng `orders` (mọi trạng thái); "đơn đã giao/đã hủy", trạng thái và
  loại thanh toán viết thường (vd. `boleto`) là điều kiện bắt buộc.
- "Thành phố"/"tiểu bang" thuộc bảng được hỏi (khách hàng hoặc người bán); "giá" chỉ là giá bán khi
  hỏi về dòng hàng. Kỳ tháng lọc `orders.order_purchase_timestamp` (giờ địa phương).
- Trung bình, tỷ lệ, lợi nhuận, dự báo, nhân quả: trả `unsupported`.

## Lineage trong evidence

Nguồn khai báo `"warehouse_lineage": true` trong `sources.json` thì worker truy vấn đọc
`meta.current_loads` trong cùng transaction `REPEATABLE READ` với câu SQL của người dùng, và evidence
có thêm `lineage` (`load_id`, `manifest_sha256`, `published_at`). Từ `load_id` tra được SHA-256 từng
file nguồn trong `meta.load_files`. Không đọc được lần nạp đang công bố thì truy vấn bị từ chối với
`SOURCE_LINEAGE`. `manifest_sha256` định danh bộ file đã nạp, không phải checksum toàn database.

## Mã lỗi của CLI

| Mã | Ý nghĩa |
| --- | --- |
| `LOAD_FILE_MISSING` | Thiếu file nguồn trong thư mục `--source` |
| `LOAD_FILE_CHECKSUM` | File khác bản đã kiểm chứng, hoặc thay đổi trong lúc nạp |
| `LOAD_HEADER` | Header file không khớp spec |
| `LOAD_RAW_SCHEMA` | Bảng raw đã có khác cột của spec; cần migration raw có review |
| `LOAD_CAST` | Giá trị không chuyển được sang kiểu của bảng đích |
| `LOAD_QUALITY` | Luật chất lượng mức error không đạt; không công bố |
| `LOAD_ROLE` | Role đọc chưa tồn tại (thiếu `--reader-password-file`) hoặc mật khẩu không hợp lệ |
| `LOAD_BUSY` | Lần nạp khác đang chạy, hoặc chờ khóa quá hạn |
| `LOAD_CONNECTION` | Không kết nối được warehouse hoặc không đọc được file mật khẩu |
| `LOAD_TIMEOUT`, `LOAD_PERMISSION`, `LOAD_FAILED` | Statement quá hạn, thiếu quyền, lỗi PostgreSQL khác |

## Kiểm thử

- Unit `backend/tests/unit/test_warehouse_spec.py`: spec Olist nhất quán, kiểm SHA-256/header, CLI
  không in secret.
- Integration `backend/tests/integration/test_warehouse.py` (chạy trong `regression`): tạo database và
  role tạm trong container demo cô lập, nạp file nhỏ ghi trong thư mục tạm; kiểm công bố, bỏ qua khi
  trùng, chặn công bố khi lỗi chất lượng/kiểu, quyền role đọc và lineage trong evidence.

## Giới hạn

- Raw giữ mọi lần nạp đã công bố, không tự dọn.
- Chỉ bộ dữ liệu có spec trong code (`olist`) mới nạp được; chưa có lịch nạp tự động hay nạp tăng dần.
- Warehouse Compose chưa có sao lưu; dữ liệu nằm trong volume `warehouse_data`.
