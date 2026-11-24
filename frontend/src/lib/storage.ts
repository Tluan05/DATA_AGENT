// Storage chỉ giữ định danh giao diện; trình duyệt chặn hoặc hết quota không được làm hỏng tác vụ DB.
export function readLocal(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

// Trả trạng thái để UI báo lịch sử chỉ còn trong phiên hiện tại; không thử ghi lặp tự động.
export function writeLocal(key: string, value: string | null): boolean {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
    return true;
  } catch {
    return false;
  }
}
