# Cấu trúc repository

**Cập nhật 06/11/2026:** runtime Python đã chuyển vào `backend/src/insightagent/`,
tests vào `backend/tests/`, một package và một backend local. Các nhóm API,
services, Agent, MCP, database, evidence, domain, core và analysis được tách theo
trách nhiệm. Script riêng backend nằm trong `backend/scripts/`; root `scripts/`
giữ setup môi trường và kiểm distribution. Frontend/evaluation/fixtures/notebooks/docs
giữ ở root theo vai trò dùng chung hoặc kiểm chứng độc lập.

Xem [cây thư mục, quy tắc phụ thuộc và cách chạy hiện tại](../../engineering/project-structure.md)
và [báo cáo kiểm chứng refactor](../../reports/tai_cau_truc_2026-11-06.md).

Các mục trong kế hoạch tổng thể vẫn là kiến trúc mục tiêu; không tạo thêm package,
service hoặc thư mục rỗng chỉ để giống sơ đồ. Dữ liệu, secrets và runtime artifacts
không nằm trong package hoặc được commit. README gốc tiếp tục rỗng.

---

[Mục lục lộ trình](index.md)
