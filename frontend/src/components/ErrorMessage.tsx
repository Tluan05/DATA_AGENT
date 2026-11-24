// Đưa lỗi vào vùng thông báo cho trình đọc màn hình và giữ nguyên hướng dẫn khắc phục.
export function ErrorMessage({ message }: { message: string | null }) {
  return message ? (
    <div className="notice error" role="alert">
      {message}
    </div>
  ) : null;
}
