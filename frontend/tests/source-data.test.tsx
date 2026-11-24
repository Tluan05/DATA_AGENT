import { afterEach, beforeEach, test } from "node:test";
import assert from "node:assert/strict";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../src/App";

// Lưu fetch gốc để cleanup; fixture chỉ mô phỏng hợp đồng API và không truy cập nguồn thật.
const originalFetch = globalThis.fetch;
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const calls: { path: string; body: any }[] = [];
const table = (name: string) => ({ name, primary_key: ["id"], columns: [
  { name: "id", data_type: "text", nullable: false },
  { name: "name", data_type: "text", nullable: true },
] });
// Mã có số 0 đầu, NULL và cảnh báo cắt là dữ liệu cố ý để phát hiện việc ép kiểu/mất evidence.
const result = (id = "0007") => ({ result_id: "result-preview", source_id: "a", schema_revision: "revision-a",
  semantic_version: "retail-demo-v1", upstream_updated_at: null, sql: "SELECT id, name FROM retail.customers",
  columns: ["id", "name"], rows: [{ id, name: null }], truncated: true, row_limit: 25,
  created_at: "2026-11-05T00:00:00Z", artifact_sha256: "artifact-hash" });

// Ghi lại mọi request; riêng nhánh query được thay thế để điều khiển lỗi hoặc thời điểm phản hồi.
function mock(query: (options?: RequestInit) => Promise<Response>) {
  globalThis.fetch = async (input, options) => {
    const path = String(input);
    const body = options?.body ? JSON.parse(String(options.body)) : null;
    calls.push({ path, body });
    if (path === "/api/sources") return json([{ source_id: "a", name: "Demo A" }, { source_id: "b", name: "Demo B" }]);
    if (path.endsWith("/tables")) return json({ tables: ["retail.customers", "retail.products"] });
    if (path.endsWith("/context")) return json({ source_id: path.includes("/a/") ? "a" : "b", schema_revision: "revision-a", tables: body.tables.map(table) });
    if (path.endsWith("/query")) return query(options);
    throw new Error(path);
  };
}
beforeEach(() => { localStorage.clear(); calls.length = 0; });
afterEach(() => { cleanup(); globalThis.fetch = originalFetch; });

test("xem schema không tự query; bấm đọc giữ mã/NULL, cảnh báo cắt và evidence; refresh không gửi lại", async () => {
  mock(async () => json(result()));
  const user = userEvent.setup();
  const view = render(<App />);
  await user.click(await screen.findByRole("button", { name: "retail.customers" }));
  const read = await screen.findByRole("button", { name: "Đọc dữ liệu" });
  await waitFor(() => assert.equal((read as HTMLButtonElement).disabled, false));
  assert.equal(calls.filter(c => c.path.endsWith("/query")).length, 0);
  await user.selectOptions(screen.getByLabelText("Số dòng tối đa"), "25");
  await user.click(read);
  await screen.findByText("0007");
  assert.ok(screen.getByText("NULL"));
  assert.ok(screen.getByText(/Kết quả bị cắt ở 25 dòng/));
  await user.click(screen.getByText("Bằng chứng lần đọc"));
  assert.ok(screen.getByText("result-preview"));
  assert.ok(screen.getByText(/không phải toàn bộ DB/));
  const sent = calls.find(c => c.path.endsWith("/query"))!.body;
  assert.deepEqual(sent, { sql: 'SELECT "id", "name" FROM "retail"."customers" ORDER BY "id"',
    tables: ["retail.customers"], schema_revision: "revision-a", metric: "inspect", row_limit: 25 });
  view.unmount();
  render(<App />);
  await screen.findByRole("heading", { name: "Demo A" });
  assert.equal(calls.filter(c => c.path.endsWith("/query")).length, 1);
});

// Mock cố ý vẫn resolve sau abort: component phải tự bỏ response thuộc lựa chọn đã cũ.
test("response đọc đến muộn không hiện khi đổi bảng hoặc đổi nguồn", async () => {
  let finish!: (value: Response) => void;
  mock(() => new Promise(resolve => { finish = resolve; }));
  const user = userEvent.setup();
  render(<App />);
  await user.click(await screen.findByRole("button", { name: "retail.customers" }));
  await waitFor(() => assert.equal((screen.getByRole("button", { name: "Đọc dữ liệu" }) as HTMLButtonElement).disabled, false));
  await user.click(screen.getByRole("button", { name: "Đọc dữ liệu" }));
  await user.selectOptions(screen.getByLabelText("Bảng dữ liệu"), "retail.products");
  await act(async () => finish(json(result("STALE-TABLE"))));
  assert.equal(screen.queryByText("STALE-TABLE"), null);
  await waitFor(() => assert.equal((screen.getByRole("button", { name: "Đọc dữ liệu" }) as HTMLButtonElement).disabled, false));
  await user.click(screen.getByRole("button", { name: "Đọc dữ liệu" }));
  await user.selectOptions(screen.getByLabelText("Nguồn database"), "b");
  await act(async () => finish(json(result("STALE-SOURCE"))));
  assert.equal(screen.queryByText("STALE-SOURCE"), null);
  assert.ok(screen.getByRole("heading", { name: "Demo B" }));
});

test("lỗi query được hiện và không tự retry", async () => {
  mock(async () => json({ detail: "SCHEMA_CHANGED: schema đã thay đổi" }, 409));
  const user = userEvent.setup();
  render(<App />);
  await user.click(await screen.findByRole("button", { name: "retail.customers" }));
  await waitFor(() => assert.equal((screen.getByRole("button", { name: "Đọc dữ liệu" }) as HTMLButtonElement).disabled, false));
  await user.click(screen.getByRole("button", { name: "Đọc dữ liệu" }));
  await screen.findByText(/SCHEMA_CHANGED/);
  assert.equal(calls.filter(c => c.path.endsWith("/query")).length, 1);
  assert.equal(screen.queryByText("result-preview"), null);
});
