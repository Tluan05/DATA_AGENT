import { afterEach, beforeEach, test } from "node:test";
import assert from "node:assert/strict";
import {
  act,
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { WorkspacePage as App } from "../src/pages/WorkspacePage";
import { request } from "../src/lib/http";
import type { DatasetVersion } from "../src/features/datasets/types";
import type { QueryResult } from "../src/features/queries/types";

const dataset: DatasetVersion = {
  dataset_id: "dataset-a",
  version: 1,
  sha256: "a".repeat(64),
  byte_size: 70,
  row_count: 2,
  columns: [{ source: "Amount", name: "amount", missing: 0 }],
  profile: {
    row_count: 2,
    column_count: 1,
    columns: [{ source: "Amount", name: "amount", missing: 0 }],
    sample: [{ amount: "10" }, { amount: "20" }],
    exact_duplicate_excess_rows: 0,
  },
  created_at: "2026-10-17T00:00:00+00:00",
};
const result: QueryResult = {
  result_id: "result-a",
  dataset_id: "dataset-a",
  dataset_version: 1,
  source_sha256: dataset.sha256,
  sql: "SELECT amount FROM records",
  columns: ["amount"],
  rows: [{ amount: "10" }],
  truncated: true,
  row_limit: 1,
  created_at: dataset.created_at,
};
const originalFetch = globalThis.fetch;
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status });
beforeEach(() => localStorage.clear());
afterEach(() => {
  cleanup();
  globalThis.fetch = originalFetch;
});

// File đang chờ upload version phải bị bỏ khi đổi dataset, tránh gửi vào nhầm định danh mới.
test("đổi dataset bỏ file version đã chọn cho dataset cũ", async () => {
  globalThis.fetch = async (input) => {
    const path = String(input);
    if (path === "/api/health") return json({ status: "ok" });
    if (path.includes("/datasets/a/")) return json({ ...dataset, dataset_id: "a" });
    if (path.includes("/datasets/b/")) return json({ ...dataset, dataset_id: "b" });
    throw new Error(path);
  };
  const user = userEvent.setup();
  render(<App />);
  await user.type(screen.getByLabelText("Dataset ID"), "a");
  await user.click(screen.getByRole("button", { name: "Mở dataset" }));
  await screen.findByText("Thêm phiên bản cho dataset này");
  await user.click(screen.getByText("Thêm phiên bản cho dataset này"));
  await user.upload(screen.getByLabelText("File CSV phiên bản mới"), new File(["id\n1\n"], "for-a.csv", { type: "text/csv" }));
  assert.equal((screen.getByRole("button", { name: "Tạo phiên bản mới" }) as HTMLButtonElement).disabled, false);
  await user.clear(screen.getByLabelText("Dataset ID"));
  await user.type(screen.getByLabelText("Dataset ID"), "b");
  await user.click(screen.getByRole("button", { name: "Mở dataset" }));
  await waitFor(() => assert.equal((screen.getByRole("button", { name: "Tạo phiên bản mới" }) as HTMLButtonElement).disabled, true));
  assert.equal(screen.queryByText("for-a.csv"), null);
});

// Kiểm tra luồng UI chính với hợp đồng API thật: multipart, query JSON và đọc lại evidence.
test("upload → profile → query giới hạn → evidence → version mới", async () => {
  let uploads = 0;
  globalThis.fetch = async (input, options) => {
    const path = String(input);
    if (path === "/api/health") return json({ status: "ok" });
    if (
      path === "/api/datasets" ||
      path === "/api/datasets/dataset-a/versions"
    ) {
      assert.ok(options?.body instanceof FormData);
      assert.ok(options.body.get("file") instanceof File);
      assert.equal(options.headers, undefined);
      uploads++;
      return json({ ...dataset, version: uploads }, 201);
    }
    if (path.endsWith("/query")) {
      assert.deepEqual(JSON.parse(options?.body as string), {
        sql: "SELECT amount FROM records",
        row_limit: 1,
      });
      return json(result);
    }
    if (path === "/api/results/result-a") return json(result);
    throw new Error(`Unexpected URL: ${path}`);
  };
  const user = userEvent.setup();
  render(<App />);
  await user.upload(
    screen.getByLabelText("File CSV mới"),
    new File(["Amount\n10\n20\n"], "sales.csv", { type: "text/csv" }),
  );
  await user.click(screen.getByRole("button", { name: /Tải lên & khám phá/ }));
  await screen.findByRole("heading", { name: "sales.csv" });
  assert.equal(
    within(
      screen.getByRole("region", { name: "Mẫu dữ liệu nguồn" }),
    ).getAllByRole("row").length,
    3,
  );
  await user.click(screen.getByRole("tab", { name: /Truy vấn SQL/ }));
  await user.clear(screen.getByLabelText("Câu lệnh SQL"));
  await user.type(
    screen.getByLabelText("Câu lệnh SQL"),
    "SELECT amount FROM records",
  );
  await user.clear(screen.getByLabelText("Giới hạn dòng"));
  await user.type(screen.getByLabelText("Giới hạn dòng"), "1");
  await user.click(screen.getByRole("button", { name: /Chạy truy vấn/ }));
  await screen.findByText(/Kết quả đã bị cắt ở 1 dòng/);
  await user.click(screen.getByRole("button", { name: /Xem bằng chứng/ }));
  assert.ok(screen.getByText("result-a"));
  await user.click(screen.getByRole("button", { name: "Đọc lại từ backend" }));
  await screen.findByText("Đã đọc lại từ server");
  await user.click(screen.getByText("Thêm phiên bản cho dataset này"));
  await user.upload(
    screen.getByLabelText("File CSV phiên bản mới"),
    new File(["Amount\n30\n"], "sales.csv", { type: "text/csv" }),
  );
  await user.click(screen.getByRole("button", { name: "Tạo phiên bản mới" }));
  await screen.findByText("Phiên bản 2");
  await user.click(screen.getByRole("tab", { name: /Bằng chứng/ }));
  assert.ok(screen.getByText("Chạy một truy vấn SQL để tạo bằng chứng."));
});

// Xác nhận nội dung lỗi CSV/SQL từ server được hiển thị và người dùng có thể thử lại.
test("hiển thị lỗi upload và SQL bị từ chối", async () => {
  let rejectUpload = true;
  globalThis.fetch = async (input) => {
    const path = String(input);
    if (path === "/api/health") return json({ status: "ok" });
    if (path === "/api/datasets")
      return rejectUpload
        ? json({ detail: "Record 1 thiếu cột." }, 422)
        : json(dataset);
    if (path.endsWith("/query"))
      return json({ detail: "Chỉ nhận một câu SELECT." }, 422);
    throw new Error(path);
  };
  const user = userEvent.setup();
  render(<App />);
  await user.upload(
    screen.getByLabelText("File CSV mới"),
    new File(["bad"], "bad.csv", { type: "text/csv" }),
  );
  await user.click(screen.getByRole("button", { name: /Tải lên & khám phá/ }));
  assert.equal(
    (await screen.findByRole("alert")).textContent,
    "Record 1 thiếu cột.",
  );
  rejectUpload = false;
  await user.click(screen.getByRole("button", { name: /Tải lên & khám phá/ }));
  await screen.findByRole("heading", { name: "bad.csv" });
  await user.click(screen.getByRole("tab", { name: /Truy vấn SQL/ }));
  await user.clear(screen.getByLabelText("Câu lệnh SQL"));
  await user.type(screen.getByLabelText("Câu lệnh SQL"), "DROP TABLE records");
  await user.click(screen.getByRole("button", { name: /Chạy truy vấn/ }));
  assert.equal(
    (await screen.findByRole("alert")).textContent,
    "Chỉ nhận một câu SELECT.",
  );
});

// Mô phỏng response cũ đến sau khi đổi dataset; không được gắn evidence vào nguồn mới.
test("đổi dataset không hiển thị response query đến muộn", async () => {
  let completeQuery: (value: Response) => void = () => {};
  let querySignal: AbortSignal | null | undefined;
  globalThis.fetch = async (input, options) => {
    const path = String(input);
    if (path === "/api/health") return json({ status: "ok" });
    if (path === "/api/datasets/dataset-a/versions/1") return json(dataset);
    if (path === "/api/datasets/dataset-b/versions/1")
      return json({ ...dataset, dataset_id: "dataset-b" });
    if (path.endsWith("/query")) {
      querySignal = options?.signal;
      return new Promise<Response>((resolve) => {
        completeQuery = resolve;
      });
    }
    throw new Error(path);
  };
  const user = userEvent.setup();
  render(<App />);
  await user.type(screen.getByLabelText("Dataset ID"), "dataset-a");
  await user.click(screen.getByRole("button", { name: "Mở dataset" }));
  await screen.findByRole("tab", { name: /Truy vấn SQL/ });
  await user.click(screen.getByRole("tab", { name: /Truy vấn SQL/ }));
  await user.click(screen.getByRole("button", { name: /Chạy truy vấn/ }));
  await user.clear(screen.getByLabelText("Dataset ID"));
  await user.type(screen.getByLabelText("Dataset ID"), "dataset-b");
  await user.click(screen.getByRole("button", { name: "Mở dataset" }));
  await waitFor(() => assert.ok(screen.getByText("dataset-b")));
  assert.equal(querySignal?.aborted, true);
  await act(async () => completeQuery(json(result)));
  await user.click(screen.getByRole("tab", { name: /Bằng chứng/ }));
  assert.ok(screen.getByText("Chạy một truy vấn SQL để tạo bằng chứng."));
  assert.equal(screen.queryByText("result-a"), null);
});

// Bao phủ lỗi validation dạng danh sách và lỗi proxy không có JSON.
test("HTTP client chuẩn hóa lỗi validation và lỗi proxy", async () => {
  globalThis.fetch = async () =>
    json(
      { detail: [{ loc: ["body", "row_limit"], msg: "Must be <= 500" }] },
      422,
    );
  await assert.rejects(request("/query"), /body.row_limit: Must be <= 500/);
  globalThis.fetch = async () => new Response("Bad Gateway", { status: 502 });
  await assert.rejects(request("/query"), /HTTP 502/);
});
