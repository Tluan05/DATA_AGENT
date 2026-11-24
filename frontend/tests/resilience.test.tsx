import { afterEach, beforeEach, test } from "node:test";
import assert from "node:assert/strict";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../src/App";
import { requestBefore } from "../src/lib/http";

// Lỗi trình duyệt và mạng đều được mô phỏng; các test không gọi API/DB thật.
const originalFetch = globalThis.fetch;
const storageDescriptor = Object.getOwnPropertyDescriptor(globalThis, "localStorage")!;
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const source = { source_id: "a", name: "Demo A", semantic_status: "SYNTHETIC_ONLY" };
const run = (index: number, status = "succeeded") => ({
  run_id: `run-${index}`, source_id: "a", conversation_id: "chat-a", question: `Câu hỏi ${index}`,
  created_at: new Date(Date.UTC(2026, 10, 1, 0, index)).toISOString(),
  status, answer: status === "succeeded" ? `Đáp án ${index}` : null,
  result_id: status === "succeeded" ? `result-${index}` : null, error: null,
});
beforeEach(() => localStorage.clear());
afterEach(() => {
  Object.defineProperty(globalThis, "localStorage", storageDescriptor);
  cleanup(); globalThis.fetch = originalFetch;
});

// Storage có thể throw ngay lúc truy cập hoặc khi ghi; câu hỏi vẫn được gửi đúng một lần.
test("storage bị chặn không làm hỏng chat hay chặn gửi run", async () => {
  Object.defineProperty(globalThis, "localStorage", { configurable: true, get() { throw new Error("storage blocked"); } });
  let posts = 0;
  globalThis.fetch = async (input, options) => {
    const path = String(input);
    if (path === "/api/sources") return json([source]);
    if (path === "/api/conversations/chat-a") return json({ conversation_id: "chat-a", source_id: "a" });
    if (path.endsWith("/tables")) return json({ tables: ["retail.orders"] });
    if (path === "/api/conversations") return json({ conversation_id: "chat-a" });
    if (path.startsWith("/api/conversations/chat-a/runs")) {
      if (options?.method === "POST") { posts++; return json(run(1)); }
      return json([]);
    }
    throw new Error(path);
  };
  const user = userEvent.setup(); render(<App />);
  await user.type(await screen.findByLabelText("Câu hỏi phân tích"), "Đếm đơn");
  await user.click(screen.getByRole("button", { name: "Gửi câu hỏi" }));
  await screen.findByText("Đáp án 1");
  assert.ok(screen.getByText(/Không lưu được ID hội thoại/));
  assert.equal(posts, 1);
});

test("quota ghi storage không biến run thành lỗi hoặc gửi trùng", async () => {
  const actual = localStorage;
  Object.defineProperty(globalThis, "localStorage", { configurable: true, value: {
    getItem: actual.getItem.bind(actual),
    setItem() { throw new Error("QuotaExceededError"); },
    removeItem() { throw new Error("SecurityError"); },
  } });
  let posts = 0;
  globalThis.fetch = async (input, options) => {
    const path = String(input);
    if (path === "/api/sources") return json([source]);
    if (path === "/api/conversations/chat-a") return json({ conversation_id: "chat-a", source_id: "a" });
    if (path.endsWith("/tables")) return json({ tables: [] });
    if (path === "/api/conversations") return json({ conversation_id: "chat-a" });
    if (path.startsWith("/api/conversations/chat-a/runs")) {
      if (options?.method === "POST") { posts++; return json(run(2)); }
      return json([]);
    }
    throw new Error(path);
  };
  const user = userEvent.setup(); render(<App />);
  await user.type(await screen.findByLabelText("Câu hỏi phân tích"), "Đếm dòng");
  await user.click(screen.getByRole("button", { name: "Gửi câu hỏi" }));
  await screen.findByText("Đáp án 2");
  await user.click(screen.getByRole("button", { name: "Hội thoại mới" }));
  assert.ok(screen.getByText(/refresh có thể mở lại hội thoại cũ/));
  assert.equal(posts, 1);
});

// Retry chỉ áp dụng GET trạng thái; sau lỗi mạng không xuất hiện POST câu hỏi thay thế.
test("polling phục hồi sau lỗi GET và refresh chỉ đọc lại", async () => {
  localStorage.setItem("insightagent:conversation:a", "chat-a");
  let polls = 0; let posts = 0;
  globalThis.fetch = async (input, options) => {
    const path = String(input);
    if (options?.method === "POST") posts++;
    if (path === "/api/sources") return json([source]);
    if (path === "/api/conversations/chat-a") return json({ conversation_id: "chat-a", source_id: "a" });
    if (path.endsWith("/tables")) return json({ tables: [] });
    if (path.startsWith("/api/conversations/chat-a/runs")) return json([run(3, polls > 1 ? "succeeded" : "queued")]);
    if (path === "/api/runs/run-3") {
      if (++polls === 1) throw new TypeError("connection lost");
      return json(run(3));
    }
    throw new Error(path);
  };
  const user = userEvent.setup(); const view = render(<App />);
  await screen.findByText(/Đang thử đọc lại trạng thái/, {}, { timeout: 3000 });
  await user.click(screen.getByRole("button", { name: "Đọc lại trạng thái" }));
  await screen.findByText("Đáp án 3", {}, { timeout: 3000 });
  assert.equal(screen.queryByText(/Đang thử đọc lại trạng thái/), null);
  view.unmount(); render(<App />);
  await screen.findByText("Đáp án 3");
  assert.equal(posts, 0);
});

test("đổi nguồn khi tạo hội thoại đang chờ không gửi run cho nguồn cũ", async () => {
  let finish!: (response: Response) => void;
  let posts = 0;
  globalThis.fetch = async (input, options) => {
    const path = String(input);
    if (path === "/api/sources") return json([source, { source_id: "b", name: "Demo B" }]);
    if (path.endsWith("/tables")) return json({ tables: [] });
    if (path === "/api/conversations") return new Promise(resolve => { finish = resolve; });
    if (options?.method === "POST") posts++;
    throw new Error(path);
  };
  const user = userEvent.setup(); render(<App />);
  await user.type(await screen.findByLabelText("Câu hỏi phân tích"), "Câu của A");
  await user.click(screen.getByRole("button", { name: "Gửi câu hỏi" }));
  await user.selectOptions(screen.getByLabelText("Nguồn database"), "b");
  await act(async () => finish(json({ conversation_id: "chat-a" })));
  assert.ok(screen.getByRole("heading", { name: "Demo B" }));
  assert.equal(posts, 0);
  assert.equal(localStorage.getItem("insightagent:conversation:a"), null);
  assert.equal((screen.getByLabelText("Câu hỏi phân tích") as HTMLTextAreaElement).value, "");
});

// Lịch sử dài phân trang metadata; evidence chỉ đọc khi bấm, thứ tự vẫn đúng sau reload.
test("lịch sử phân trang và evidence được đọc khi người dùng mở", async () => {
  localStorage.setItem("insightagent:conversation:a", "chat-a");
  const history = Array.from({ length: 52 }, (_, index) => run(index));
  let evidenceReads = 0;
  globalThis.fetch = async (input) => {
    const path = String(input);
    if (path === "/api/sources") return json([source]);
    if (path === "/api/conversations/chat-a") return json({ conversation_id: "chat-a", source_id: "a" });
    if (path.endsWith("/tables")) return json({ tables: [] });
    if (path.startsWith("/api/conversations/chat-a/runs")) {
      const offset = Number(new URL(path, "http://localhost").searchParams.get("offset"));
      return json(offset ? history.slice(0, 2) : history.slice(2));
    }
    if (path.startsWith("/api/results/")) {
      evidenceReads++;
      return json({ result_id: path.split("/").at(-1), source_id: "a", columns: ["id"], rows: [{ id: "001" }], truncated: false });
    }
    throw new Error(path);
  };
  const user = userEvent.setup(); const view = render(<App />);
  await screen.findByText("Đáp án 51");
  assert.equal(screen.queryByText("Đáp án 0"), null); assert.equal(evidenceReads, 0);
  await user.click(screen.getByRole("button", { name: "Tải hội thoại cũ hơn" }));
  await screen.findByText("Đáp án 0");
  await user.click(screen.getByRole("button", { name: "Tải lại lịch sử" }));
  await waitFor(() => assert.equal((screen.getByRole("button", { name: "Tải lại lịch sử" }) as HTMLButtonElement).disabled, false));
  assert.equal(view.container.querySelector("article h3")?.textContent, "Câu hỏi 0");
  await user.click(screen.getAllByRole("button", { name: "Xem kết quả và evidence" })[0]);
  await screen.findByText("001"); assert.equal(evidenceReads, 1);
});

test("mất phản hồi POST chỉ phục hồi bằng GET lịch sử", async () => {
  localStorage.setItem("insightagent:conversation:a", "chat-a");
  let posts = 0;
  globalThis.fetch = async (input, options) => {
    const path = String(input);
    if (path === "/api/sources") return json([source]);
    if (path === "/api/conversations/chat-a") return json({ conversation_id: "chat-a", source_id: "a" });
    if (path.endsWith("/tables")) return json({ tables: [] });
    if (path.startsWith("/api/conversations/chat-a/runs")) {
      if (options?.method === "POST") { posts++; throw new TypeError("response lost"); }
      return json(posts ? [run(4)] : []);
    }
    throw new Error(path);
  };
  const user = userEvent.setup(); render(<App />);
  await waitFor(() => assert.equal((screen.getByLabelText("Câu hỏi phân tích") as HTMLTextAreaElement).disabled, false));
  await user.type(screen.getByLabelText("Câu hỏi phân tích"), "Đếm dòng");
  await user.click(screen.getByRole("button", { name: "Gửi câu hỏi" }));
  await screen.findByText(/Có thể server đã nhận câu hỏi/);
  await user.click(screen.getByRole("button", { name: "Tải lại lịch sử" }));
  await screen.findByText("Đáp án 4"); assert.equal(posts, 1);
});

test("deadline HTTP không retry POST kể cả fetch không phản hồi", async () => {
  let calls = 0; let signal: AbortSignal | null | undefined;
  globalThis.fetch = async (_input, options) => {
    calls++; signal = options?.signal;
    return new Promise(() => {});
  };
  await assert.rejects(requestBefore("/conversations/chat-a/runs", { method: "POST" }, 5), /quá hạn/);
  assert.equal(calls, 1); assert.equal(signal?.aborted, true);
});

// Hội thoại rỗng chưa có run cũng phải kiểm nguồn trước khi sử dụng ID đọc từ storage.
test("ID hội thoại trong storage thuộc nguồn khác không được hỏi tiếp", async () => {
  localStorage.setItem("insightagent:conversation:a", "chat-other");
  let reads = 0; let posts = 0;
  globalThis.fetch = async (input, options) => {
    const path = String(input);
    if (options?.method === "POST") posts++;
    if (path === "/api/sources") return json([source]);
    if (path.endsWith("/tables")) return json({ tables: [] });
    if (path === "/api/conversations/chat-other") return json({ source_id: "b" });
    if (path.includes("/runs")) reads++;
    throw new Error(path);
  };
  const user = userEvent.setup(); render(<App />);
  await screen.findByText(/Hội thoại đã lưu không thuộc nguồn/);
  assert.equal((screen.getByLabelText("Câu hỏi phân tích") as HTMLTextAreaElement).disabled, true);
  assert.equal(reads, 0); assert.equal(posts, 0);
  await user.click(screen.getByRole("button", { name: "Hội thoại mới" }));
  assert.equal((screen.getByLabelText("Câu hỏi phân tích") as HTMLTextAreaElement).disabled, false);
  assert.equal(localStorage.getItem("insightagent:conversation:a"), null);
});

test("response polling đến muộn không hiện ở nguồn mới", async () => {
  localStorage.setItem("insightagent:conversation:a", "chat-a");
  let finish!: (response: Response) => void;
  let polling = false;
  globalThis.fetch = async (input) => {
    const path = String(input);
    if (path === "/api/sources") return json([source, { source_id: "b", name: "Demo B" }]);
    if (path.endsWith("/tables")) return json({ tables: [] });
    if (path === "/api/conversations/chat-a") return json({ source_id: "a" });
    if (path.startsWith("/api/conversations/chat-a/runs")) return json([run(8, "queued")]);
    if (path === "/api/runs/run-8") { polling = true; return new Promise(resolve => { finish = resolve; }); }
    throw new Error(path);
  };
  const user = userEvent.setup(); render(<App />);
  await waitFor(() => assert.equal(polling, true), { timeout: 3000 });
  await user.selectOptions(screen.getByLabelText("Nguồn database"), "b");
  await act(async () => finish(json(run(8))));
  assert.ok(screen.getByRole("heading", { name: "Demo B" }));
  assert.equal(screen.queryByText("Đáp án 8"), null);
  assert.equal(screen.queryByText("Câu hỏi 8"), null);
});

test("tải lại lịch sử cập nhật được run vừa hoàn tất", async () => {
  localStorage.setItem("insightagent:conversation:a", "chat-a");
  let histories = 0;
  globalThis.fetch = async (input) => {
    const path = String(input);
    if (path === "/api/sources") return json([source]);
    if (path.endsWith("/tables")) return json({ tables: [] });
    if (path === "/api/conversations/chat-a") return json({ source_id: "a" });
    if (path.startsWith("/api/conversations/chat-a/runs")) return json([run(9, ++histories === 1 ? "queued" : "succeeded")]);
    if (path === "/api/runs/run-9") return json(run(9, "queued"));
    throw new Error(path);
  };
  const user = userEvent.setup(); render(<App />);
  await screen.findByText("Câu hỏi 9");
  await user.click(screen.getByRole("button", { name: "Tải lại lịch sử" }));
  await screen.findByText("Đáp án 9");
  assert.equal(screen.queryByText("Đang chờ"), null);
});

// GET lịch sử có thể phục hồi trạng thái khi GET run lỗi; không giữ lỗi/retry vô tác dụng.
test("hoàn tất qua lịch sử xóa lỗi polling tạm mà không gửi lại câu hỏi", async () => {
  localStorage.setItem("insightagent:conversation:a", "chat-a");
  let finished = false; let posts = 0;
  globalThis.fetch = async (input, options) => {
    const path = String(input);
    if (options?.method === "POST") posts++;
    if (path === "/api/sources") return json([source]);
    if (path.endsWith("/tables")) return json({ tables: [] });
    if (path === "/api/conversations/chat-a") return json({ source_id: "a" });
    if (path.startsWith("/api/conversations/chat-a/runs")) return json([run(10, finished ? "succeeded" : "queued")]);
    if (path === "/api/runs/run-10") throw new TypeError("isolated polling failure");
    throw new Error(path);
  };
  const user = userEvent.setup(); render(<App />);
  await screen.findByText(/Đang thử đọc lại trạng thái/, {}, { timeout: 3000 });
  finished = true;
  await user.click(screen.getByRole("button", { name: "Tải lại lịch sử" }));
  await screen.findByText("Đáp án 10");
  await waitFor(() => assert.equal(screen.queryByText(/Đang thử đọc lại trạng thái/), null));
  assert.equal(screen.queryByRole("button", { name: "Đọc lại trạng thái" }), null);
  assert.equal(posts, 0);
});
