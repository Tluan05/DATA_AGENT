import { DatabasePage } from "./features/database/DatabasePage";

// Một luồng duy nhất: hỏi đáp và xem dữ liệu trên nguồn database đã đăng ký phía server.
export default function App() {
  return <DatabasePage />;
}
