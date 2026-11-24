import { WorkspacePage } from "./pages/WorkspacePage";
import { LivePage } from "./features/live/LivePage";
import { useState } from "react";

// Gắn trang làm việc chính; các chức năng được tách theo dataset và truy vấn.
export default function App() {
  const [mode, setMode] = useState<"database" | "file">("database");
  return <><nav className="mode-switch" aria-label="Chế độ phân tích">
    <button className="button" aria-pressed={mode === "database"} onClick={() => setMode("database")}>Database và Agent</button>
    <button className="button" aria-pressed={mode === "file"} onClick={() => setMode("file")}>Phân tích CSV</button>
  </nav>{mode === "database" ? <LivePage /> : <WorkspacePage />}</>;
}
