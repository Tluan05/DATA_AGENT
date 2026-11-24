// Hiển thị tác vụ đang thực hiện; không giả lập phần trăm tiến độ khi API chưa cung cấp.
export function LoadingState({ label }: { label: string }) {
  return (
    <span className="loading" role="status">
      <span className="spinner" aria-hidden="true" />
      {label}
    </span>
  );
}
