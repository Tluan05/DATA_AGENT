import { afterEach, beforeEach, test } from "node:test";
import assert from "node:assert/strict";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../src/App";

// HTTP được mô phỏng hoàn toàn; mỗi test hoàn nguyên fetch và không gửi yêu cầu tới DB thật.
const originalFetch = globalThis.fetch;
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
beforeEach(() => localStorage.clear());
afterEach(() => { cleanup(); globalThis.fetch = originalFetch; });

// Đếm POST qua hai lần mount để phân biệt đọc lại lịch sử với vô tình thực thi lại câu hỏi.
test("nguồn DB → hỏi → polling → evidence; refresh không POST lại", async () => {
  let posts = 0;
  const run = { run_id: "run-1", question: "Có bao nhiêu đơn?", status: "succeeded", answer: "Số đơn: 4", result_id: "result-1", error: null };
  globalThis.fetch = async (input, options) => {
    const path = String(input);
    if (path === "/api/sources") return json([{ source_id: "source-1", name: "Demo", semantic_status: "SYNTHETIC_ONLY" }]);
    if (path.endsWith("/tables")) return json({ tables: ["retail.orders"] });
    if (path === "/api/conversations") return json({ conversation_id: "conversation-1" }, 201);
    if (path === "/api/conversations/conversation-1") return json({ conversation_id: "conversation-1", source_id: "source-1" });
    if (path.startsWith("/api/conversations/conversation-1/runs")) {
      if (options?.method === "POST") { posts++; return json({ ...run, status: "queued", result_id: null, answer: null }, 202); }
      return json(posts ? [run] : []);
    }
    if (path === "/api/runs/run-1") return json(run);
    if (path === "/api/results/result-1") return json({ result_id: "result-1", source_id: "source-1", columns: ["orders"], rows: [{ orders: 4 }], sql: "SELECT COUNT(*) FROM retail.orders", created_at: "2026-11-03", schema_revision: "a", semantic_version: "v1", artifact_sha256: "b", upstream_updated_at: null, truncated: true, row_limit: 1 });
    throw new Error(path);
  };
  const user = userEvent.setup();
  const view = render(<App />);
  await screen.findByRole("heading", { name: "Demo" });
  await user.type(screen.getByLabelText("Câu hỏi phân tích"), run.question);
  await user.click(screen.getByRole("button", { name: "Gửi câu hỏi" }));
  await screen.findByText("Số đơn: 4", {}, { timeout: 3000 });
  await user.click(screen.getByRole("button", { name: "Xem kết quả và evidence" }));
  await screen.findByText(/Kết quả bị cắt/);
  view.unmount();
  render(<App />);
  await screen.findByText("Số đơn: 4");
  assert.equal(posts, 1);
});

// State nháp phải reset theo source_id; không còn chế độ phân tích CSV.
test("đổi nguồn tạo vùng hội thoại riêng; không còn chế độ CSV", async () => {
  globalThis.fetch = async (input) => {
    const path = String(input);
    if (path === "/api/sources") return json([{ source_id: "a", name: "Nguồn A" }, { source_id: "b", name: "Nguồn B" }]);
    if (path.includes("/sources/a/")) return json({ tables: ["a.orders"] });
    if (path.includes("/sources/b/")) return json({ tables: ["b.products"] });
    if (path === "/api/health") return json({ status: "ok" });
    throw new Error(path);
  };
  const user = userEvent.setup();
  render(<App />);
  await screen.findByText("a.orders");
  await user.type(screen.getByLabelText("Câu hỏi phân tích"), "Câu của A");
  await user.selectOptions(screen.getByLabelText("Nguồn database"), "b");
  await screen.findByText("b.products");
  assert.equal((screen.getByLabelText("Câu hỏi phân tích") as HTMLTextAreaElement).value, "");
  assert.equal(screen.queryByText("a.orders"), null);
  assert.equal(screen.queryByRole("button", { name: "Phân tích CSV" }), null);
  assert.equal(screen.queryByLabelText("File CSV mới"), null);
});
