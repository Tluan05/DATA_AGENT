type ValidationIssue = { loc?: Array<string | number>; msg?: string };

// Gửi request cùng origin qua proxy /api và chuẩn hóa lỗi FastAPI cho giao diện.
// Không retry tự động vì query và lượt hỏi Agent đều ghi evidence/run trên backend.
export async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new Error(
      "Không kết nối được backend. Kiểm tra API đang chạy ở cổng 8000.",
    );
  }
  // Proxy có thể trả HTML/lỗi rỗng; không đưa nội dung đó thẳng vào vùng dữ liệu JSON.
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body?.detail;
    const message =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail
              .map(
                (item: ValidationIssue) =>
                  `${item.loc?.join(".") ?? "Đầu vào"}: ${item.msg ?? "Không hợp lệ"}`,
              )
              .join("; ")
          : `Yêu cầu thất bại (HTTP ${response.status}). Kiểm tra backend rồi thử lại.`;
    throw new Error(message);
  }
  if (body === null)
    throw new Error("Backend trả phản hồi không phải JSON hợp lệ.");
  return body as T;
}

// Deadline chỉ chấm dứt việc chờ HTTP, không chứng minh backend đã hủy query.
// Không retry ở đây: POST mất phản hồi phải được kiểm tra bằng GET lịch sử/trạng thái.
export async function requestBefore<T>(
  path: string,
  options: RequestInit = {},
  timeoutMs = 10_000,
): Promise<T> {
  if (options.signal?.aborted) throw new Error("Đã dừng chờ phản hồi.");
  const controller = new AbortController();
  const parent = options.signal;
  let stop!: (error: Error) => void;
  const cancelled = new Promise<never>((_, reject) => { stop = reject; });
  const abort = () => {
    controller.abort();
    stop(new Error("Đã dừng chờ phản hồi."));
  };
  if (parent?.aborted) abort();
  else parent?.addEventListener("abort", abort, { once: true });
  const timer = setTimeout(() => {
    controller.abort();
    stop(new Error("Backend phản hồi quá hạn. Chỉ đọc lại trạng thái trước khi gửi câu hỏi mới."));
  }, timeoutMs);
  try {
    return await Promise.race([
      cancelled,
      request<T>(path, { ...options, signal: controller.signal }),
    ]);
  } finally {
    clearTimeout(timer);
    parent?.removeEventListener("abort", abort);
  }
}

// Chuyển ngoại lệ thành thông báo; không hiển thị stack trace cho người dùng.
export function errorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : "Có lỗi xảy ra. Vui lòng thử lại.";
}
