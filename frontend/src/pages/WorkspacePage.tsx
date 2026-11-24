import { useEffect, useRef, useState } from "react";
import { DatasetUpload } from "../features/datasets/DatasetUpload";
import { DatasetSelector } from "../features/datasets/DatasetSelector";
import { DatasetProfile } from "../features/datasets/DatasetProfile";
import { getVersion, uploadCsv } from "../features/datasets/api";
import type { DatasetVersion, RecentDataset } from "../features/datasets/types";
import { SqlPanel } from "../features/queries/SqlPanel";
import { EvidencePanel } from "../features/queries/EvidencePanel";
import type { QueryResult } from "../features/queries/types";
import { ErrorMessage } from "../components/ErrorMessage";
import { LoadingState } from "../components/LoadingState";
import { requestBefore, errorMessage } from "../lib/http";
import { readLocal, writeLocal } from "../lib/storage";

const RECENT_KEY = "insightagent.recent.v1";
const number = new Intl.NumberFormat("vi-VN");

// Đọc tối đa tám dataset gần đây từ trình duyệt; lỗi storage không chặn ứng dụng.
// Đây chỉ là danh sách tham chiếu local, không phải danh mục dataset từ server.
function readRecent(): RecentDataset[] {
  try {
    const value: unknown = JSON.parse(readLocal(RECENT_KEY) ?? "[]");
    return Array.isArray(value)
      ? value
          .filter(
            (item): item is RecentDataset =>
              item &&
              typeof item.id === "string" &&
              typeof item.label === "string" &&
              Number.isSafeInteger(item.version) &&
              item.version > 0,
          )
          .slice(0, 8)
      : [];
  } catch {
    return [];
  }
}

// Giữ vùng phân tích riêng theo dataset/version để state truy vấn không bị dùng lại sai nguồn.
// Giữ SqlPanel mounted khi đổi tab nhằm giữ bản nháp SQL và xử lý request đang chạy.
function DatasetWorkspace({
  dataset,
  label,
}: {
  dataset: DatasetVersion;
  label: string;
}) {
  const [tab, setTab] = useState<"profile" | "sql" | "evidence">("profile");
  const [result, setResult] = useState<QueryResult | null>(null);
  const tabs = [
    { id: "profile", label: "Tổng quan dữ liệu" },
    { id: "sql", label: "Truy vấn SQL" },
    { id: "evidence", label: "Bằng chứng" },
  ] as const;
  return (
    <>
      <div className="workspace-heading">
        <div>
          <div className="eyebrow">KHÔNG GIAN PHÂN TÍCH</div>
          <h1>{label}</h1>
          <p className="dataset-id">{dataset.dataset_id}</p>
        </div>
        <span className="version-badge">Phiên bản {dataset.version}</span>
      </div>
      <div className="metrics">
        <div className="metric">
          <span>Số dòng</span>
          <strong>{number.format(dataset.row_count)}</strong>
          <small>Record trong CSV</small>
        </div>
        <div className="metric">
          <span>Số cột</span>
          <strong>{number.format(dataset.profile.column_count)}</strong>
          <small>Đã chuẩn hóa tên</small>
        </div>
        <div className="metric">
          <span>Dòng trùng</span>
          <strong>
            {number.format(dataset.profile.exact_duplicate_excess_rows)}
          </strong>
          <small>Vượt lần xuất hiện đầu</small>
        </div>
        <div className="metric">
          <span>Dung lượng</span>
          <strong>
            {(dataset.byte_size / 1024 / 1024).toLocaleString("vi-VN", {
              maximumFractionDigits: 2,
            })}
            <em> MiB</em>
          </strong>
          <small>CSV nguồn</small>
        </div>
      </div>
      <div className="tabs" role="tablist" aria-label="Chức năng dataset">
        {tabs.map((item, index) => (
          <button
            key={item.id}
            role="tab"
            id={`tab-${item.id}`}
            aria-selected={tab === item.id}
            aria-controls={`panel-${item.id}`}
            tabIndex={tab === item.id ? 0 : -1}
            onClick={() => setTab(item.id)}
            onKeyDown={(event) => {
              const direction =
                event.key === "ArrowRight"
                  ? 1
                  : event.key === "ArrowLeft"
                    ? -1
                    : 0;
              const next =
                event.key === "Home"
                  ? 0
                  : event.key === "End"
                    ? tabs.length - 1
                    : direction
                      ? (index + direction + tabs.length) % tabs.length
                      : -1;
              if (next < 0) return;
              event.preventDefault();
              setTab(tabs[next].id);
              document.getElementById(`tab-${tabs[next].id}`)?.focus();
            }}
          >
            <span className="tab-number">0{index + 1}</span>
            {item.label}
            {item.id === "evidence" && result && (
              <span className="result-dot" />
            )}
          </button>
        ))}
      </div>
      <div
        role="tabpanel"
        id="panel-profile"
        aria-labelledby="tab-profile"
        hidden={tab !== "profile"}
      >
        <DatasetProfile dataset={dataset} />
      </div>
      <div
        role="tabpanel"
        id="panel-sql"
        aria-labelledby="tab-sql"
        hidden={tab !== "sql"}
      >
        <SqlPanel
          dataset={dataset}
          result={result}
          onResult={setResult}
          onEvidence={() => setTab("evidence")}
        />
      </div>
      <div
        role="tabpanel"
        id="panel-evidence"
        aria-labelledby="tab-evidence"
        hidden={tab !== "evidence"}
      >
        <EvidencePanel key={result?.result_id ?? "empty"} result={result} />
      </div>
    </>
  );
}

// Điều phối upload/mở dataset, trạng thái kết nối và lịch sử local.
// Chỉ giữ định danh/version/tên trong storage; không lưu nội dung CSV hay kết quả truy vấn.
export function WorkspacePage() {
  const [selected, setSelected] = useState<DatasetVersion | null>(null);
  const [label, setLabel] = useState("Dataset");
  const [recent, setRecent] = useState(readRecent);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [health, setHealth] = useState<"checking" | "online" | "offline">(
    "checking",
  );
  // Tách tác vụ dữ liệu và health để kiểm tra kết nối không hủy upload/mở version đang chạy.
  const action = useRef<AbortController | null>(null);
  const healthAction = useRef<AbortController | null>(null);
  useEffect(() => {
    checkHealth();
    return () => {
      action.current?.abort();
      healthAction.current?.abort();
    };
  }, []);

  // Health chỉ phản ánh API có trả lời; không khẳng định database/storage sẵn sàng.
  async function checkHealth() {
    healthAction.current?.abort();
    const current = new AbortController();
    healthAction.current = current;
    setHealth("checking");
    try {
      // Deadline 5 giây; quá hạn hay mất kết nối đều hiển thị offline.
      const response = await requestBefore<{ status: string }>(
        "/health",
        { signal: current.signal },
        5000,
      );
      if (!current.signal.aborted)
        setHealth(response.status === "ok" ? "online" : "offline");
    } catch {
      if (healthAction.current === current) setHealth("offline");
    }
  }

  // Chọn dữ liệu sau khi backend đã xác nhận; ghi lịch sử nếu trình duyệt cho phép.
  function selectDataset(dataset: DatasetVersion, name: string) {
    setSelected(dataset);
    setLabel(name);
    const next = [
      { id: dataset.dataset_id, version: dataset.version, label: name },
      ...recent.filter((item) => item.id !== dataset.dataset_id),
    ].slice(0, 8);
    setRecent(next);
    writeLocal(RECENT_KEY, JSON.stringify(next));
  }

  // Tuần tự hóa thao tác đổi dữ liệu để tránh ghi đè lựa chọn bởi phản hồi đến muộn.
  async function upload(file: File, datasetId?: string): Promise<boolean> {
    if (action.current) return false;
    const current = new AbortController();
    action.current = current;
    setBusy(
      datasetId ? "Đang tạo phiên bản mới…" : "Đang nhập và lập hồ sơ CSV…",
    );
    setError(null);
    try {
      const dataset = await uploadCsv(file, datasetId, current.signal);
      if (current.signal.aborted) return false;
      selectDataset(dataset, datasetId ? label : file.name);
      return true;
    } catch (failure) {
      if (!current.signal.aborted) setError(errorMessage(failure));
      return false;
    } finally {
      if (!current.signal.aborted) setBusy(null);
      if (action.current === current) action.current = null;
    }
  }

  // Đọc version cụ thể; nếu lỗi thì giữ nguyên dataset đang xem và hiện thông báo.
  async function open(id: string, version: number, name?: string) {
    if (action.current) return;
    const current = new AbortController();
    action.current = current;
    setBusy("Đang mở dataset…");
    setError(null);
    try {
      const dataset = await getVersion(id, version, current.signal);
      if (!current.signal.aborted)
        selectDataset(
          dataset,
          name ??
            recent.find((item) => item.id === id)?.label ??
            "Dataset đã lưu",
        );
    } catch (failure) {
      if (!current.signal.aborted) setError(errorMessage(failure));
    } finally {
      if (!current.signal.aborted) setBusy(null);
      if (action.current === current) action.current = null;
    }
  }

  return (
    <div className="app-shell">
      <a href="#workspace" className="skip-link">
        Đến nội dung chính
      </a>
      <header className="topbar">
        <a className="brand" href="/" aria-label="InsightAgent trang chủ">
          <span className="brand-mark" aria-hidden="true">
            i<span>·</span>
          </span>
          <span>
            Insight<span className="brand-light">Agent</span>
          </span>
          <span className="edition">LOCAL / 0.2</span>
        </a>
        <button
          className={`health ${health}`}
          onClick={checkHealth}
          disabled={health === "checking"}
          title="Kiểm tra tiến trình API; chưa kiểm tra database"
        >
          <span className="status-dot" />
          {health === "checking"
            ? "Đang kết nối…"
            : health === "online"
              ? "API đang phản hồi"
              : "API chưa kết nối"}
          <span aria-hidden="true">↻</span>
        </button>
      </header>
      <div className="app-body">
        <aside className="sidebar" aria-label="Quản lý dataset">
          <div className="sidebar-intro">
            <span className="eyebrow">THƯ VIỆN DỮ LIỆU</span>
            <h2>Bắt đầu từ dữ liệu.</h2>
            <p>Tải lên CSV để khám phá và kiểm chứng từng kết quả.</p>
          </div>
          <DatasetUpload disabled={!!busy} onUpload={(file) => upload(file)} />
          {busy && <LoadingState label={busy} />}
          <ErrorMessage message={error} />
          <div className="sidebar-section">
            <h3>Mở dataset đã lưu</h3>
            <DatasetSelector disabled={!!busy} onOpen={open} />
          </div>
          {selected && (
            <details className="sidebar-section">
              <summary>Thêm phiên bản cho dataset này</summary>
              <p className="footnote">
                Giữ nguyên phiên bản {selected.version}. CSV mới tạo một version
                riêng.
              </p>
              <DatasetUpload
                key={selected.dataset_id}
                disabled={!!busy}
                versionMode
                onUpload={(file) => upload(file, selected.dataset_id)}
              />
            </details>
          )}
          {recent.length > 0 && (
            <div className="sidebar-section">
              <h3>Gần đây trên trình duyệt này</h3>
              <div className="recent-list">
                {recent.map((item) => (
                  <button
                    key={item.id}
                    className={`recent-item ${selected?.dataset_id === item.id ? "selected" : ""}`}
                    disabled={!!busy}
                    onClick={() => open(item.id, item.version, item.label)}
                  >
                    <span className="file-icon" aria-hidden="true">
                      ▤
                    </span>
                    <span>
                      <strong>{item.label}</strong>
                      <small>
                        {item.id.slice(0, 8)} · v{item.version}
                      </small>
                    </span>
                    <span aria-hidden="true">↗</span>
                  </button>
                ))}
              </div>
            </div>
          )}
          <div className="sidebar-note">
            <span aria-hidden="true">◈</span>
            <p>
              Dữ liệu có phiên bản.
              <br />
              Kết quả có bằng chứng.
            </p>
          </div>
        </aside>
        <main id="workspace" className="workspace" tabIndex={-1}>
          {selected ? (
            <DatasetWorkspace
              key={`${selected.dataset_id}:${selected.version}`}
              dataset={selected}
              label={label}
            />
          ) : (
            <div className="welcome">
              <div className="eyebrow">TỪ DỮ LIỆU ĐẾN CÂU TRẢ LỜI</div>
              <h1>
                Hiểu dữ liệu.
                <br />
                <span>Kiểm chứng kết quả.</span>
              </h1>
              <p className="welcome-copy">
                Một không gian để khám phá CSV, chạy SQL và truy lại nguồn của
                từng kết quả phân tích.
              </p>
              <div className="data-illustration" aria-hidden="true">
                <div className="illustration-label">
                  <span className="status-dot" /> DATA WORKSPACE <span>↗</span>
                </div>
                <div className="illustration-grid">
                  <div />
                  <div />
                  <div />
                  <div />
                  <div />
                  <div />
                  <div />
                  <div />
                  <div />
                  <div />
                  <div />
                  <div />
                </div>
                <div className="illustration-footer">
                  <span>CSV → SQL</span>
                  <span className="tag green">Evidence ✓</span>
                </div>
              </div>
              <div className="welcome-steps">
                <div>
                  <b>01</b>
                  <h3>Tải dữ liệu</h3>
                  <p>CSV được giữ theo từng phiên bản.</p>
                </div>
                <div>
                  <b>02</b>
                  <h3>Khám phá & truy vấn</h3>
                  <p>Xem profile, chạy SQL trên dữ liệu.</p>
                </div>
                <div>
                  <b>03</b>
                  <h3>Kiểm tra bằng chứng</h3>
                  <p>Đối chiếu SQL, nguồn và kết quả.</p>
                </div>
              </div>
              <p className="footnote">
                Chọn file CSV ở bên trái để bắt đầu. Hỏi đáp tự nhiên và biểu đồ
                sẽ được bổ sung ở giai đoạn tiếp theo.
              </p>
            </div>
          )}
          <footer className="workspace-footer">
            <span>INSIGHTAGENT</span>
            <span>Phân tích có cơ sở, kết quả có nguồn.</span>
          </footer>
        </main>
      </div>
    </div>
  );
}
