"""Giới hạn dùng chung của hợp đồng truy vấn: API, MCP, Agent, service và SQL policy cùng đọc ở đây.

Mỗi giới hạn chỉ khai báo một lần; trước đây số 4 bảng/4000 ký tự được chép ở nhiều tầng nên một bản
đổi mà bản khác không đổi thì chọn bảng và đọc context lệch nhau (vd. Agent gửi 5 bảng rồi bị từ chối).
"""

# Số bảng tối đa trong một context/truy vấn (danh mục nguồn có thể nhiều hơn, xem `SourceConfig.tables`).
MAX_QUERY_TABLES = 4
# Độ dài tối đa của một câu SQL nhận vào hoặc sinh ra.
MAX_SQL_CHARS = 4000
