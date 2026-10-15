# BÁO CÁO KỸ THUẬT & KHÁM PHÁ DỮ LIỆU — DATAPILOT (TUẦN 1)

> **Dự án:** DataPilot / DA_agent  
> **Trạng thái Kỹ thuật:** `PASSED` (6/6 kiểm tra nhất quán EDA đạt, 11/11 phép tính tay khớp, 13/13 ca biên đạt)  
> **Trạng thái Nghiệp vụ:** `CHỜ RÀ SOÁT / XÁC NHẬN` (Chưa phê duyệt chính thức chính sách doanh thu, hoàn đơn và thuế)  
> **Môi trường xác thực:** Python 3.12.3 · Pandas 2.3.3 · JupyterLab 4.6.4 · SHA-256 đối chiếu nguồn tự động  

---

## MỤC LỤC
1. [Tổng quan dự án & Bài toán kinh doanh](#1-tổng-quan-dự-án--bài-toán-kinh-doanh)
2. [Kiến trúc luồng xử lý (Workflow Pipeline)](#2-kiến-trúc-luồng-xử-lý-workflow-pipeline)
3. [Kết quả khám phá dữ liệu thực nghiệm (EDA)](#3-kết-quả-khám-phá-dữ-liệu-thực-nghiệm-eda)
4. [Hợp đồng KPI & Điều kiện áp dụng](#4-hợp-đồng-kpi--điều-kiện-áp-dụng)
5. [Kiểm chứng tính toán & Danh mục ca biên (Edge Cases)](#5-kiểm-chứng-tính-toán--danh-mục-ca-biên-edge-cases)
6. [Nhận xét chuyên sâu từ Senior: Điểm mạnh & Điểm yếu](#6-nhận-xét-chuyên-sâu-từ-senior-điểm-mạnh--điểm-yếu)
7. [Hướng dẫn cài đặt & Tái lập kết quả](#7-hướng-dẫn-cài-đặt--tái-lập-kết-quả)
8. [Checklist bàn giao & Backlog tuần 2](#8-checklist-bàn-giao--backlog-tuần-2)

---

## 1. TỔNG QUAN DỰ ÁN & BÀI TOÁN KINH DOAN

### 1.1. Đối tượng thụ hưởng & Mục tiêu
Dự án **DataPilot** xây dựng giải pháp phân tích dữ liệu bán lẻ đa kênh chuẩn xác, hướng tới 3 nhóm đối tượng:
* **Ban Giám đốc (Leadership):** Giám sát tình hình tài chính thực chất thông qua Doanh thu thuần, Lợi nhuận gộp và Tăng trưởng theo tháng (MoM).
* **Bộ phận Vận hành & Kinh doanh (Ops/Sales):** Giám sát tỷ lệ đơn hoàn, tỷ lệ đơn hủy, xác định thị trường và mặt hàng trọng điểm.
* **Đội ngũ Phân tích Dữ liệu & AI (DA/BI/Agent):** Sở hữu một hợp đồng dữ liệu (Data Contract) sạch, có thể tái lập (reproducible) làm nền tảng phát triển trợ lý ảo phân tích tự động.

### 1.2. 5 câu hỏi kinh doanh cốt lõi (Core Questions)
| Mã | Câu hỏi kinh doanh | Notebook phụ trách | Mục tiêu đầu ra |
| :---: | :--- | :---: | :--- |
| **Q01** | Ai cần dùng số liệu này và dùng để ra quyết định gì? | `00` | Xác định rõ persona và ranh giới trách nhiệm |
| **Q02** | Dữ liệu hiện có gồm bao nhiêu dòng, cột, chất lượng và phân bố thế nào? | `01` | Hồ sơ chất lượng dữ liệu (Data Quality Profile) |
| **Q03** | Dữ liệu có thể tổng hợp theo grain (độ mịn) nào một cách an toàn? | `01` | Đánh giá grain dòng, mã đơn `Invoice`, và cặp `Invoice - StockCode` |
| **Q04** | Doanh thu, Lợi nhuận, Tỷ lệ hoàn và Tăng trưởng có đủ điều kiện tính ngay không? | `02` | Hợp đồng KPI với các trạng thái nghiệp vụ rõ ràng |
| **Q05** | Công thức KPI có đúng trên tập dữ liệu biết trước đáp án không? | `03` & `04` | Bộ kiểm thử tính tay trên 24 dòng fixture và kế hoạch tuần 2 |

### 1.3. Ranh giới phạm vi giai đoạn 1 (Scope Boundaries)
* **Trong phạm vi (In-Scope):**
  * Đọc toàn bộ tập dữ liệu bán lẻ `online_retail_II.csv` (~1,06 triệu dòng), bảo toàn dữ liệu gốc.
  * Thống kê mô tả toàn diện, phát hiện giá trị thiếu, sai kiểu, dòng trùng và bất thường âm/zero.
  * Xây dựng định nghĩa công thức cho 4 KPI và công bố lý do các KPI chưa đủ điều kiện tính.
  * Kiểm thử toán học bằng bộ dữ liệu giả lập (synthetic fixture) với các ca biên phức tạp.
  * Đóng gói kết quả dạng hợp đồng JSON tại `outputs/tuan_01/`.
* **Ngoài phạm vi (Out-of-Scope):**
  * Không tự ý xóa dòng trùng, không tự ý điền giá trị thiếu (imputation) hoặc đảo dấu số lượng âm.
  * Không tự suy diễn doanh thu thực tế khi chưa có chính sách thuế, chiết khấu và phí vận chuyển.
  * Chưa kết nối Database (PostgreSQL), chưa xây dựng API/CLI hay AI Agent tự hành.

---

## 2. KIẾN TRÚC LUỒNG XỬ LÝ (WORKFLOW PIPELINE)

Quy trình vận hành theo mô hình chuỗi phân tích 5 bước độc lập, trao đổi trạng thái thông qua các hợp đồng dữ liệu chuẩn hóa dạng JSON:

```mermaid
flowchart TD
    Raw[("Raw Data: online_retail_II.csv<br/>1.067.371 dòng")] --> N01["Task 01: EDA & Thống kê mô tả<br/>01_kham_pha_du_lieu_dau_vao.ipynb"]
    Scope["Task 00: Bài toán & Phạm vi<br/>00_bai_toan_va_pham_vi.ipynb"] --> N02["Task 02: Định nghĩa KPI<br/>02_dinh_nghia_kpi.ipynb"]
    
    N01 -->|"Tạo"| EDA_JSON[("outputs/tuan_01/<br/>eda_summary.json")]
    N02 -->|"Tạo"| KPI_JSON[("outputs/tuan_01/<br/>kpi_contract.json")]
    
    Fixture[("Fixture giả lập: 24 dòng / 12 đơn")] --> N03["Task 03: Kiểm chứng tính tay<br/>03_kiem_chung_kpi_tinh_tay.ipynb"]
    N03 -->|"Tạo"| GOLD_JSON[("outputs/tuan_01/<br/>gold_results.json")]
    
    EDA_JSON --> N04["Task 04: Kết luận & Bàn giao<br/>04_ket_luan_va_ban_giao.ipynb"]
    KPI_JSON --> N04
    GOLD_JSON --> N04
    Raw -.->|"Đối chiếu SHA-256"| N04
    
    N04 --> Report["Báo cáo Bàn giao Nghiệp vụ<br/>& Checklist Quyết định"]
```

### Danh mục nhiệm vụ theo từng Notebook
| STT | Tên Notebook | Nội dung chính | Tiêu chuẩn hoàn thành |
| :---: | :--- | :--- | :--- |
| **00** | [00_bai_toan_va_pham_vi.ipynb](notebooks/00_bai_toan_va_pham_vi.ipynb) | Thiết lập bài toán, đối tượng thụ hưởng và in/out scope | Project Owner rà soát và chấp thuận phạm vi |
| **01** | [01_kham_pha_du_lieu_dau_vao.ipynb](notebooks/01_kham_pha_du_lieu_dau_vao.ipynb) | Đọc CSV an toàn, thống kê mô tả, kiểm tra cấu trúc | Đọc đủ 1.067.371 dòng, 6 kiểm tra nhất quán đạt |
| **02** | [02_dinh_nghia_kpi.ipynb](notebooks/02_dinh_nghia_kpi.ipynb) | Thiết lập công thức, đơn vị, grain và trạng thái 4 KPI | Đủ định nghĩa và lý do cho các KPI chưa sẵn sàng |
| **03** | [03_kiem_chung_kpi_tinh_tay.ipynb](notebooks/03_kiem_chung_kpi_tinh_tay.ipynb) | Kiểm chứng công thức trên fixture 24 dòng giả lập | 11 phép so sánh tính tay và 13 ca biên đạt 100% |
| **04** | [04_ket_luan_va_ban_giao.ipynb](notebooks/04_ket_luan_va_ban_giao.ipynb) | Tổng hợp kết luận từ bằng chứng, rà soát checklist | Kiểm tra hash nguồn đạt, xác định rõ backlog tuần 2 |

---

## 3. KẾT QUẢ KHÁM PHÁ DỮ LIỆU THỰC NGHIỆM (EDA)

### 3.1. Thông số tổng quan & Toàn vẹn nguồn
* **Tệp dữ liệu:** `data/online_retail_II.csv`
* **Mã băm SHA-256:** `32569a66f3842a82b0d8c4d63b263c5d98a76bde5d1f65c6c01bf457e541d3a9`
* **Quy mô:** **1.067.371** dòng dữ liệu và **8** cột.
* **Thời gian quan sát:** Từ `01/12/2009 07:45:00` đến `09/12/2011 12:50:00`.
* **Đơn vị định danh:** 53.628 mã hóa đơn (`Invoice`) duy nhất; 1.021.424 cặp `Invoice - StockCode` duy nhất.

### 3.2. Bảng phân tích chất lượng dữ liệu (Data Quality Profile)
| Cột | Kiểu đọc | Số ô trống | Tỷ lệ thiếu (%) | Số giá trị sai kiểu | Ghi chú kỹ thuật |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `Invoice` | Chuỗi | 0 | 0.00% | 0 | Mã đơn hàng; tiền tố 'C' đại diện cho giao dịch hủy/hoàn |
| `StockCode` | Chuỗi | 0 | 0.00% | 0 | Mã sản phẩm; chứa cả mã điều chỉnh ký tự |
| `Description`| Chuỗi | 4.382 | 0.41% | 0 | Tên mặt hàng; ô trống thường đi kèm giao dịch điều chỉnh kho |
| `Quantity` | Số nguyên | 0 | 0.00% | 0 | Không có NaN/Inf; chứa số âm đại diện cho hàng trả/hủy |
| `InvoiceDate`| Ngày giờ | 0 | 0.00% | 0 | Chuẩn định dạng `%Y-%m-%d %H:%M:%S`; chưa rõ múi giờ |
| `Price` | Số thực | 0 | 0.00% | 0 | Đơn giá sản phẩm; có 5 dòng âm và 6.202 dòng bằng 0 |
| `Customer ID`| Chuỗi | 243.007 | **22.77%** | 0 | Thiếu nghiêm trọng; không được tự ý drop khi tính doanh số |
| `Country` | Chuỗi | 0 | 0.00% | 0 | Quốc gia đặt hàng; Vương quốc Anh chiếm đa số tuyệt đối |

### 3.3. Các dấu hiệu nghiệp vụ bất thường cần lưu ý
| Dấu hiệu bất thường | Số dòng | Tỷ lệ (%) | Ý nghĩa nghiệp vụ & Khuyến nghị |
| :--- | :---: | :---: | :--- |
| **Dòng trùng lặp hoàn toàn** | 34.335 | 3.22% | Trùng toàn bộ 8 cột. Chưa có `Line_ID` nên chưa thể kết luận là lỗi nhập hay khách mua lặp lại. Cần xác minh trước khi dedup. |
| **Số lượng âm (`Quantity < 0`)** | 22.950 | 2.15% | Thường liên quan đến hàng trả về hoặc xuất trả kho. Tuyệt đối không tự đổi thành số dương. |
| **Hóa đơn tiền tố 'C'** | 19.494 | 1.83% | Các hóa đơn hủy (Cancellation). Cần lưu ý: số dòng `Invoice` bắt đầu bằng 'C' không bằng chính xác số lượng dòng âm (22.950). |
| **Đơn giá bằng 0 (`Price = 0`)** | 6.202 | 0.58% | Các mặt hàng khuyến mãi, quà tặng kèm hoặc điều chỉnh kế toán nội bộ. |
| **Đơn giá âm (`Price < 0`)** | 5 | < 0.01% | Các dòng điều chỉnh công nợ/chiết khấu đặc biệt (cần xem xét thủ công). |

---

## 4. HỢP ĐỒNG KPI & ĐIỀU KIỆN ÁP DỤNG

Dự án thiết lập hợp đồng quản trị KPI với 4 cấp trạng thái:
* `READY`: Đầy đủ trường dữ liệu, công thức đã chốt, sẵn sàng tính toán.
* `NEEDS_CONFIRMATION`: Có trường dữ liệu tiềm năng nhưng cần phê duyệt quy tắc nghiệp vụ.
* `UNSUPPORTED`: Thiếu trường dữ liệu bản chất, không thể tính toán trung thực.
* `NOT_APPLICABLE`: Kết quả trả về của phép tính không hợp lệ (ví dụ chia cho 0, thiếu kỳ liền kề).

### Bảng trạng thái 4 KPI mục tiêu
| KPI | Trạng thái hiện tại | Đơn vị | Công thức mục tiêu | Lý do kỹ thuật & Nghiệp vụ còn thiếu |
| :--- | :---: | :---: | :--- | :--- |
| **Doanh thu (Revenue)** | `NEEDS_CONFIRMATION` | Tiền tệ | $\sum (\text{Quantity} \times \text{Price})$ trên các đơn hợp lệ | `Quantity * Price` chưa được chốt là Gross hay Net Revenue; chưa có chính sách trừ thuế (VAT), chiết khấu, phí ship và xử lý đơn hủy. |
| **Lợi nhuận (Profit)** | `UNSUPPORTED` | Tiền tệ | $\sum (\text{Revenue} - \text{Cost})$ | Tập dữ liệu hoàn toàn **không có cột Giá vốn (COGS)** hoặc chi phí vận hành. Nghiêm cấm giả định Cost = 0. |
| **Tỷ lệ trả hàng (Return Rate)** | `UNSUPPORTED` | % | $\frac{\text{Số đơn có hoàn}}{\text{Tổng số đơn đủ điều kiện}} \times 100$ | Dữ liệu thiếu trường khóa ngoại liên kết dòng trả hàng về hóa đơn mua gốc. Không được dùng tỷ lệ số dòng âm để thay thế tỷ lệ đơn hoàn. |
| **Tăng trưởng tháng (MoM)** | `NEEDS_CONFIRMATION` | % | $\frac{\text{Rev}_t - \text{Rev}_{t-1}}{\text{Rev}_{t-1}} \times 100$ | Phụ thuộc vào định nghĩa Doanh thu; cần xác nhận múi giờ và dữ liệu 2 tháng liền kề phải là tháng đầy đủ (tháng 12/2011 bị ngắt ngày 09/12). |

---

## 5. KIỂM CHỨNG TÍNH TOÁN & DANH MỤC CA BIÊN (EDGE CASES)

Task 03 sử dụng bộ fixture chuẩn gồm **24 dòng dữ liệu giả lập** (12 đơn hàng phân bổ trong 2 tháng `2026-01` và `2026-02`).

### 5.1. Kết quả đối chiếu với đáp án tính tay (Hand Checks)
Tất cả 11 chỉ số kiểm thử đều khớp 100% với đáp án tính tay:
* **Tháng 2026-01:** Doanh thu = `600`, Lợi nhuận = `240`, Số đơn hợp lệ = `6`, Số đơn hoàn = `2`, Tỷ lệ hoàn = `33.33%`.
* **Tháng 2026-02:** Doanh thu = `750`, Lợi nhuận = `300`, Số đơn hợp lệ = `6`, Số đơn hoàn = `1`, Tỷ lệ hoàn = `16.67%`.
* **Tăng trưởng MoM (Tháng 2 so với Tháng 1):** `+25.00%` (Trạng thái: `READY`).

### 5.2. Danh mục 13 Ca biên (Edge Cases) đã vượt qua
1. `dem_order_khong_dem_line`: Đếm đúng 6 order từ 12 dòng record, không nhầm lẫn giữa line và order.
2. `partial_return_mot_don`: Đơn hàng hoàn 1 phần vẫn chỉ tính là 1 đơn hoàn trong mẫu số đơn hàng.
3. `thieu_cost_chi_chan_profit`: Khi thiếu giá vốn, Doanh thu vẫn tính bình thường, chỉ riêng Lợi nhuận trả về `UNSUPPORTED`.
4. `khong_co_order_khong_tra_0_phan_tram`: Mẫu số bằng 0 trả về `NOT_APPLICABLE`, không trả về `0%` gây hiểu lầm.
5. `thieu_thang_truoc`: Không có tháng trước trả về `NOT_APPLICABLE` thay vì văng exception.
6. `mau_so_0`: Doanh thu tháng trước bằng 0 xử lý an toàn, trả lời rõ ràng lý do.
7. `thang_khong_lien_tiep`: So sánh giữa 2 tháng không liên tiếp (ví dụ T1 và T3) bị từ chối hợp lệ.
8. `ky_chua_day_du`: Tháng chưa kết thúc trả về `NEEDS_CONFIRMATION`.
9. `trung_line`: Phát hiện và từ chối bảng chứa duplicate `line_id`.
10. `khac_currency`: Ngăn chặn việc cộng dồn tiền tệ khác loại mà không qua quy đổi tỷ giá.
11. `tien_khong_huu_han`: Bắt lỗi và từ chối các giá trị `NaN`, `Inf` trong trường tiền tệ.
12. `eligibility_khong_nhat_quan`: Chặn đứng đơn hàng có trạng thái hợp lệ mâu thuẫn giữa các dòng con.
13. `nhieu_thang`: Hàm tính KPI tháng từ chối bảng đầu vào chứa dữ liệu của nhiều tháng hỗn tạp.

---

## 6. NHẬN XÉT CHUYÊN SÂU TỪ SENIOR: ĐIỂM MẠNH & ĐIỂM YẾU

### 6.1. Điểm mạnh nổi bật
* **Quản trị dữ liệu chặt chẽ (Data Governance):** Kiểm tra mã băm `SHA-256` trước và sau khi đọc file để loại bỏ nguy cơ silent data corruption.
* **Bảo tồn tính nguyên trạng của dữ liệu gốc:** Giữ `df_raw` bất biến, toàn bộ biến đổi ép kiểu đều thực hiện trên biến phái sinh hoặc Series mới.
* **Tư duy kế toán chuẩn xác:** Dùng `decimal.Decimal` thay cho `float` trong tính toán tài chính giúp triệt tiêu sai số làm tròn.

### 6.2. Điểm yếu & Rủi ro kỹ thuật cần cải tiến
1. **Double I/O Scan trên dữ liệu lớn:** Task 01 đọc file CSV 2 lần (`csv.reader` rồi `pd.read_csv`), gây áp lực I/O không cần thiết nếu dữ liệu tăng quy mô lên hàng chục GB.
2. **Code bị lặp và giam cầm trong Notebook:** Hàm `tim_thu_muc_du_an()` bị sao chép ở 3 notebook. Các hàm kiểm thử tinh gọn ở Task 03 (`tinh_kpi_thang`, `tinh_tang_truong`) chỉ sống trong cell của notebook, chưa thể tái sử dụng cho tuần 2 nếu không copy-paste.
3. **Cạm bẫy sai số float trong hàm `chuyen_cot_so`:** Câu lệnh `mod(1).eq(0)` trên float có nguy cơ sai lệch số học trong biểu diễn IEEE 754 đối với các số cực lớn.
4. **Khoảng cách thực tế với tên gọi `DA_agent`:** Hệ thống hiện tại hoàn toàn là pipeline Data Analysis / Data Validation truyền thống; chưa có thành phần của một AI Agent (Prompt loop, LLM Orchestration, Function calling).

---

## 7. HƯỚNG DẪN CÀI ĐẶT & TÁI LẬP KẾT QUẢ

### 7.1. Cài đặt môi trường
```bash
# 1. Khởi tạo virtual environment
python3 -m venv .venv

# 2. Kích hoạt môi trường ảo
source .venv/bin/activate

# 3. Cài đặt các thư viện phụ thuộc đã khóa phiên bản
pip install -r requirements.txt
```

### 7.2. Quy trình chạy tuần tự
Khởi chạy JupyterLab:
```bash
jupyter lab notebooks/
```
Thực hiện lần lượt trên JupyterLab (kernel `.venv/bin/python`):
1. Mở `notebooks/00_bai_toan_va_pham_vi.ipynb` $\rightarrow$ **Restart Kernel and Run All Cells**.
2. Mở `notebooks/01_kham_pha_du_lieu_dau_vao.ipynb` $\rightarrow$ **Restart Kernel and Run All Cells** (Tạo `outputs/tuan_01/eda_summary.json`).
3. Mở `notebooks/02_dinh_nghia_kpi.ipynb` $\rightarrow$ **Restart Kernel and Run All Cells** (Tạo `outputs/tuan_01/kpi_contract.json`).
4. Mở `notebooks/03_kiem_chung_kpi_tinh_tay.ipynb` $\rightarrow$ **Restart Kernel and Run All Cells** (Tạo `outputs/tuan_01/gold_results.json`).
5. Mở `notebooks/04_ket_luan_va_ban_giao.ipynb` $\rightarrow$ **Restart Kernel and Run All Cells** (Đọc 3 JSON, kiểm tra đối chiếu hash và in báo cáo bàn giao).

---

## 8. CHECKLIST BÀN GIAO & BACKLOG TUẦN 2

### 8.1. Checklist dành cho Project Owner / Business Stakeholder
- [ ] Xác nhận bài toán và 5 câu hỏi mục tiêu tại Task 00 là chính xác với nhu cầu doanh nghiệp.
- [ ] Chốt định nghĩa Doanh thu: Có trừ các dòng có `Invoice` bắt đầu bằng 'C' không? Đơn giá đã bao gồm thuế chưa?
- [ ] Thống nhất phương án xử lý 34.335 dòng trùng lặp: Giữ nguyên hay loại bỏ (deduplicate)?
- [ ] Cung cấp bảng dữ liệu bổ sung nếu muốn đo lường Lợi nhuận (cần bảng COGS) và Tỷ lệ hoàn (cần bảng mapping đơn gốc).

### 8.2. Kế hoạch công việc Tuần 2 (Backlog)
| Ưu tiên | Hạng mục công việc | Kết quả đầu ra kỳ vọng | Tiêu chí nghiệm thu |
| :---: | :--- | :--- | :--- |
| **Ưu tiên 1** | **Tách Core Modules** | Thư mục `src/datapilot/` chứa các hàm đọc dữ liệu, tính toán KPI | Tái sử dụng code sạch sẽ, không copy-paste giữa các notebook |
| **Ưu tiên 2** | **Bộ dữ liệu lỗi có nhãn** | File `data/labeled_errors.csv` gồm các dòng lỗi mẫu | Từng dòng có nhãn giải thích lý do lỗi (âm, null, sai logic) |
| **Ưu tiên 3** | **Thuật toán Data Cleaning** | Module làm sạch dữ liệu có đối chứng trước/sau | Giữ nguyên dữ liệu gốc, chỉ transform trên view phái sinh |
| **Ưu tiên 4** | **Tích hợp DA Agent Loop** | Prompt template + Tool schema cho LLM truy vấn KPI | Agent tự động trả lời đúng theo quy tắc hợp đồng KPI |

---
*Báo cáo được biên soạn độc lập bởi Senior Reviewer — Hoàn tất giai đoạn Tuần 1 và sẵn sàng chuyển giao.*
