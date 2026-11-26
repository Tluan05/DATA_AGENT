import { useEffect, useRef, useState } from "react";
import { requestBefore, errorMessage } from "../../lib/http";
import { readLocal, writeLocal } from "../../lib/storage";
import { DataTable } from "../../components/DataTable";
import { ErrorMessage } from "../../components/ErrorMessage";
import type { QueryEvidence } from "./types";
import { SourceDataView } from "./SourceDataView";

// Chỉ nhận định danh và trạng thái công khai; thông tin kết nối được giữ phía server.
type Source = { source_id: string; name: string; semantic_status: string };
type Run = {
  run_id: string; question: string; status: string; answer: string | null;
  result_id: string | null; error: { code: string; message: string } | null;
  created_at?: string; source_id?: string; conversation_id?: string;
};
// Đọc kết quả theo ID bất biến; nút đọc lại không thực thi lại SQL trên nguồn.
function EvidenceView({ id, sourceId }: { id: string; sourceId: string }) {
  const [result, setResult] = useState<QueryEvidence | null>(null);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setResult(null); setError(""); setLoading(true);
    requestBefore<QueryEvidence>(`/results/${id}`, { signal: controller.signal })
      .then((data) => {
        if (controller.signal.aborted) return;
        if (data.result_id !== id || data.source_id !== sourceId) throw new Error("Evidence không thuộc kết quả và nguồn đã chọn.");
        setResult(data);
      })
      .catch((e) => { if (!controller.signal.aborted) setError(errorMessage(e)); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [id, sourceId, refresh]);
  return <section className="db-evidence" aria-label="Bằng chứng nguồn database">
    <ErrorMessage message={error} />
    {loading && <p role="status">Đang đọc evidence đã lưu…</p>}
    <button className="button" disabled={loading} onClick={() => setRefresh((v) => v + 1)}>Đọc lại evidence</button>
    {result && <>
      <DataTable columns={result.columns} rows={result.rows} caption="Kết quả PostgreSQL" />
      {result.truncated && <p role="status">Kết quả bị cắt ở {result.row_limit} dòng; không phải toàn bộ dữ liệu.</p>}
      <details><summary>SQL và bằng chứng</summary>
        <pre>{result.sql}</pre>
        <dl><dt>Result ID</dt><dd>{result.result_id}</dd>
          <dt>Nguồn</dt><dd>{result.source_id}</dd>
          <dt>Thời điểm truy vấn</dt><dd>{result.created_at}</dd>
          <dt>Schema revision</dt><dd>{result.schema_revision}</dd>
          <dt>Semantic version</dt><dd>{result.semantic_version}</dd>
          <dt>Checksum artifact</dt><dd>{result.artifact_sha256}</dd></dl>
        <p>Checksum xác minh kết quả đã lưu. Độ mới upstream: {result.upstream_updated_at ?? "chưa xác định"}.</p>
      </details>
    </>}
  </section>;
}

// Lịch sử chỉ nạp metadata; mở một kết quả mới GET artifact, không đọc mọi evidence cùng lúc.
function RunEvidence({ id, sourceId }: { id: string; sourceId: string }) {
  const [open, setOpen] = useState(false);
  return <div>
    <button className="button" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Ẩn kết quả và evidence" : "Xem kết quả và evidence"}</button>
    {open && <EvidenceView id={id} sourceId={sourceId} />}
  </div>;
}

// Page cũ đứng trước page mới; bản đang polling giữ quyền cập nhật nếu GET lịch sử đến muộn.
function mergeHistory(older: Run[], current: Run[]): Run[] {
  const byId = new Map(older.map((run) => [run.run_id, run]));
  current.forEach((run) => {
    const incoming = byId.get(run.run_id);
    const progress = (item: Run) => item.status === "queued" ? 0 : item.status === "running" ? 1 : 2;
    // Trạng thái kết thúc bất biến; GET cũ không được kéo run thành công về queued/running.
    if (!incoming || progress(run) >= progress(incoming)) byId.set(run.run_id, run);
  });
  return [...byId.values()].sort((left, right) => left.created_at && right.created_at ? left.created_at.localeCompare(right.created_at) : 0);
}

// Số run mỗi page lịch sử; page đủ cỡ nghĩa là có thể còn run cũ hơn.
const HISTORY_PAGE = 50;

// Chỉ GET metadata run theo page; không mở artifact hay thực thi lại query.
function readHistoryPage(conversationId: string, offset: number, signal: AbortSignal) {
  return requestBefore<Run[]>(`/conversations/${conversationId}/runs?limit=${HISTORY_PAGE}&offset=${offset}`, { signal });
}

// Định danh nguồn/hội thoại được server trả cùng run; không gắn response của vùng cũ vào chat mới.
function checkScope(runs: Run[], sourceId: string, conversationId: string) {
  if (runs.some((run) => (run.source_id && run.source_id !== sourceId) || (run.conversation_id && run.conversation_id !== conversationId))) {
    throw new Error("Lịch sử hoặc trạng thái không thuộc nguồn/hội thoại đang chọn.");
  }
}

// Mỗi nguồn có vùng hội thoại riêng; key tại component cha reset state khi đổi nguồn.
function SourceChat({ source }: { source: Source }) {
  // Trình duyệt chỉ lưu ID để đọc lại lịch sử; câu hỏi và evidence nằm phía backend.
  const key = `insightagent:conversation:${source.source_id}`;
  const [conversation, setConversation] = useState<string | null>(() => readLocal(key));
  const [verifiedConversation, setVerifiedConversation] = useState<string | null>(null);
  const [tables, setTables] = useState<string[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [question, setQuestion] = useState("");
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(!!conversation);
  const [historyRefresh, setHistoryRefresh] = useState(0);
  const [historyOffset, setHistoryOffset] = useState(0);
  const [hasOlder, setHasOlder] = useState(false);
  const [pollError, setPollError] = useState("");
  const [pollRefresh, setPollRefresh] = useState(0);
  const [storageWarning, setStorageWarning] = useState("");
  const [tab, setTab] = useState<"chat" | "data">("chat");
  const [selectedTable, setSelectedTable] = useState("");
  const action = useRef<AbortController | null>(null);
  const historyAction = useRef<AbortController | null>(null);
  const historyPending = useRef(false);
  const last = runs.at(-1);
  const active = sending || loadingHistory || last?.status === "queued" || last?.status === "running";
  const busy = active || (!!conversation && verifiedConversation !== conversation);
  useEffect(() => {
    const controller = new AbortController();
    requestBefore<{ tables: string[] }>(`/sources/${source.source_id}/tables`, { signal: controller.signal })
      .then((data) => { if (!controller.signal.aborted) setTables(data.tables); })
      .catch((e) => { if (!controller.signal.aborted) setError(errorMessage(e)); });
    return () => controller.abort();
  }, [source.source_id]);
  useEffect(() => () => { action.current?.abort(); historyAction.current?.abort(); }, []);
  // Áp một page lịch sử đã đọc: kiểm phạm vi, gộp theo run_id rồi dời offset.
  function applyHistory(history: Run[], conversationId: string, offset: number) {
    checkScope(history, source.source_id, conversationId);
    setRuns((current) => mergeHistory(history, current));
    setHistoryOffset(offset + history.length); setHasOlder(history.length === HISTORY_PAGE); setError("");
  }
  // Offset đếm các run đã đọc từ mới nhất; mỗi page do API trả theo thứ tự thời gian tăng.
  // GET thất bại có thể đọc lại; tuyệt đối không tạo POST thay thế khi khôi phục lịch sử.
  useEffect(() => {
    historyAction.current?.abort();
    if (!conversation) { setLoadingHistory(false); setHistoryOffset(0); setHasOlder(false); return; }
    const controller = new AbortController();
    historyAction.current = controller;
    historyPending.current = true;
    setLoadingHistory(true);
    // ID trong storage cũng là đầu vào không tin cậy: xác minh nguồn trước khi cho hỏi tiếp,
    // kể cả hội thoại rỗng không có run để đối chiếu source_id.
    async function readHistory() {
      if (verifiedConversation !== conversation) {
        const metadata = await requestBefore<{ source_id: string }>(`/conversations/${conversation}`, { signal: controller.signal });
        if (controller.signal.aborted) return [];
        if (metadata.source_id !== source.source_id) throw new Error("Hội thoại đã lưu không thuộc nguồn đang chọn. Hãy tạo hội thoại mới.");
        setVerifiedConversation(conversation);
      }
      return readHistoryPage(conversation!, 0, controller.signal);
    }
    readHistory()
      .then((history) => {
        if (controller.signal.aborted) return;
        applyHistory(history, conversation, 0);
      })
      .catch((e) => { if (!controller.signal.aborted) setError(errorMessage(e)); })
      .finally(() => {
        if (!controller.signal.aborted) { setLoadingHistory(false); historyPending.current = false; }
      });
    return () => controller.abort();
  }, [conversation, historyRefresh]);
  // Polling chỉ GET với backoff khi lỗi; deadline giới hạn chờ, không xác nhận query đã hủy.
  useEffect(() => {
    if (!last || !["queued", "running"].includes(last.status)) {
      // Lịch sử có thể xác nhận run đã xong dù endpoint polling trước đó lỗi mạng.
      // Khi dừng polling cũng phải bỏ lỗi tạm, tránh nút retry không còn tác dụng.
      setPollError("");
      return;
    }
    const controller = new AbortController();
    const id = last.run_id;
    let failures = 0;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const run = await requestBefore<Run>(`/runs/${id}`, { signal: controller.signal });
        if (controller.signal.aborted) return;
        if (run.run_id !== id) throw new Error("Phản hồi trạng thái không thuộc run đang chờ.");
        checkScope([run], source.source_id, conversation!);
        setRuns((old) => old.map((item) => item.run_id === id ? run : item));
        setPollError(""); failures = 0;
        if (!["queued", "running"].includes(run.status)) return;
      } catch (e) {
        if (controller.signal.aborted) return;
        failures++;
        setPollError(`${errorMessage(e)} Đang thử đọc lại trạng thái; không gửi lại câu hỏi.`);
      }
      if (!controller.signal.aborted) timer = setTimeout(poll, Math.min(800 * 2 ** failures, 10_000));
    }
    timer = setTimeout(poll, 800);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [last?.run_id, last?.status, pollRefresh]);

  // Lịch sử dài được đọc thêm từng page; không mở artifact hay thực thi query cho page cũ.
  async function loadOlder() {
    if (!conversation || historyPending.current || !hasOlder) return;
    const controller = new AbortController();
    historyAction.current = controller; historyPending.current = true;
    setLoadingHistory(true);
    try {
      const history = await readHistoryPage(conversation, historyOffset, controller.signal);
      if (controller.signal.aborted) return;
      applyHistory(history, conversation, historyOffset);
    } catch (e) { if (!controller.signal.aborted) setError(errorMessage(e)); }
    finally { if (!controller.signal.aborted) { setLoadingHistory(false); historyPending.current = false; } }
  }
  // POST chỉ được gọi từ thao tác gửi; refresh chỉ đọc lịch sử/trạng thái.
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy || action.current || !question.trim()) return;
    const controller = new AbortController();
    action.current = controller;
    setSending(true); setError("");
    let submitted = false;
    try {
      let id = conversation;
      if (!id) {
        const created = await requestBefore<{ conversation_id: string }>("/conversations", {
          signal: controller.signal,
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ source_id: source.source_id }),
        });
        if (controller.signal.aborted) return;
        id = created.conversation_id;
        setVerifiedConversation(id);
        setConversation(id);
        if (!writeLocal(key, id)) setStorageWarning("Không lưu được ID hội thoại trên trình duyệt. Lịch sử chỉ được mở trong phiên hiện tại.");
      }
      submitted = true;
      const run = await requestBefore<Run>(`/conversations/${id}/runs`, {
        signal: controller.signal,
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: question.trim() }),
      });
      if (controller.signal.aborted) return;
      checkScope([run], source.source_id, id);
      setRuns((old) => [...old.filter((item) => item.run_id !== run.run_id), run]); setQuestion("");
    } catch (e) {
      if (!controller.signal.aborted) {
        setError(`${errorMessage(e)}${submitted ? " Có thể server đã nhận câu hỏi. Hãy tải lại lịch sử để kiểm tra trước khi gửi lại." : ""}`);
      }
    } finally {
      if (!controller.signal.aborted) setSending(false);
      if (action.current === controller) action.current = null;
    }
  }
  // Reset chỉ đổi vùng hội thoại; không hủy hay gửi lại run đã được backend tiếp nhận.
  function newConversation() {
    historyAction.current?.abort(); historyPending.current = false;
    if (!writeLocal(key, null)) setStorageWarning("Trình duyệt không cho cập nhật ID hội thoại đã lưu; refresh có thể mở lại hội thoại cũ.");
    else setStorageWarning("");
    setConversation(null); setVerifiedConversation(null); setRuns([]); setError(""); setPollError(""); setQuestion("");
  }
  return <div className="db-chat">
    <aside><h2>{source.name}</h2><p>{source.semantic_status} · LLM local (Ollama)</p>
      <h3>Bảng được phép khám phá</h3><ul className="source-table-list">{tables.map((name) => <li key={name}>
        <button className="source-table-button" title={`Xem dữ liệu ${name}`} onClick={() => { setSelectedTable(name); setTab("data"); }}><code>{name}</code></button>
      </li>)}</ul>
      <p>Mỗi lượt hỏi đọc lại nguồn. Định nghĩa chưa rõ sẽ cần làm rõ trước khi tính KPI.</p>
      <button className="button" disabled={active} onClick={newConversation}>Hội thoại mới</button>
    </aside>
    <div className="db-main">
    <div className="db-content-tabs" role="tablist" aria-label="Nội dung database" onKeyDown={(event) => {
      if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
      event.preventDefault();
      const next = event.key === "Home" ? "chat" : event.key === "End" ? "data" : tab === "chat" ? "data" : "chat";
      setTab(next);
      event.currentTarget.querySelector<HTMLButtonElement>(`#db-${next}-tab`)?.focus();
    }}>
      <button id="db-chat-tab" role="tab" aria-controls="db-chat-panel" aria-selected={tab === "chat"} tabIndex={tab === "chat" ? 0 : -1} onClick={() => setTab("chat")}>Hỏi Agent</button>
      <button id="db-data-tab" role="tab" aria-controls="db-data-panel" aria-selected={tab === "data"} tabIndex={tab === "data" ? 0 : -1} onClick={() => setTab("data")}>Xem dữ liệu</button>
    </div>
    <div id="db-data-panel" role="tabpanel" aria-labelledby="db-data-tab" hidden={tab !== "data"}>
      {tab === "data" && <SourceDataView sourceId={source.source_id} tables={tables} selectedTable={selectedTable || tables[0] || ""}
        onSelectTable={setSelectedTable} agentBusy={!!busy} />}
    </div>
    <section id="db-chat-panel" role="tabpanel" aria-labelledby="db-chat-tab" hidden={tab !== "chat"}>
      {conversation && <div className="actions">
        <button className="button" disabled={loadingHistory || sending} onClick={() => setHistoryRefresh((value) => value + 1)}>Tải lại lịch sử</button>
        {hasOlder && <button className="button" disabled={loadingHistory || sending} onClick={loadOlder}>Tải hội thoại cũ hơn</button>}
      </div>}
      {loadingHistory && <p role="status">Đang đọc lịch sử hội thoại…</p>}
      {/* Gợi ý trung tính cho mọi nguồn: KPI chỉ tính khi hợp đồng của nguồn đã bật. */}
      {!runs.length && <p>Hỏi đếm, liệt kê hoặc nhóm theo chiều trên các bảng của nguồn. KPI chưa được phê duyệt sẽ được hỏi lại, không tự tính.</p>}
      {runs.map((run) => <article className="db-message" key={run.run_id}>
        <h3>{run.question}</h3>
        <p role="status">{({ queued: "Đang chờ", running: "Đang khám phá và truy vấn", needs_input: "Cần làm rõ", succeeded: "Đã hoàn tất", failed: "Thất bại" } as Record<string, string>)[run.status]}</p>
        {run.answer && <p>{run.answer}</p>}
        {run.error && <ErrorMessage message={`${run.error.code}: ${run.error.message}`} />}
        {run.result_id && <RunEvidence id={run.result_id} sourceId={source.source_id} />}
        <details><summary>Thông tin run</summary><code>{run.run_id}</code><TraceView id={run.run_id} /></details>
      </article>)}
      <ErrorMessage message={error} />
      <ErrorMessage message={pollError} />
      {pollError && <button className="button" onClick={() => setPollRefresh((value) => value + 1)}>Đọc lại trạng thái</button>}
      {storageWarning && <p role="status">{storageWarning}</p>}
      <form onSubmit={submit} className="db-form">
        <label htmlFor="db-question">Câu hỏi phân tích</label>
        <textarea id="db-question" value={question} maxLength={1500} onChange={(e) => setQuestion(e.target.value)} disabled={busy} />
        <button className="button primary" disabled={busy || !question.trim()}>Gửi câu hỏi</button>
      </form>
    </section>
    </div>
  </div>;
}

// Chỉ tải trace khi được yêu cầu, tránh đọc thêm metadata cho từng run khi mở lịch sử.
function TraceView({ id }: { id: string }) {
  const [trace, setTrace] = useState<unknown>(null);
  const [error, setError] = useState("");
  const action = useRef<AbortController | null>(null);
  useEffect(() => () => action.current?.abort(), []);
  // Đổi nguồn/unmount bỏ response cũ; đây chỉ là GET metadata, không thực thi lại workflow.
  async function readTrace() {
    action.current?.abort();
    const controller = new AbortController();
    action.current = controller;
    try {
      const data = await requestBefore(`/runs/${id}/trace`, { signal: controller.signal });
      if (!controller.signal.aborted) { setTrace(data); setError(""); }
    } catch (e) { if (!controller.signal.aborted) setError(errorMessage(e)); }
  }
  return <div><button className="button" onClick={readTrace}>Đọc trace</button>
    <ErrorMessage message={error} />{trace !== null && <pre>{JSON.stringify(trace, null, 2)}</pre>}</div>;
}

// Lấy nguồn đã đăng ký từ server; đổi nguồn sẽ mount lại vùng hội thoại tương ứng.
export function DatabasePage() {
  const [sources, setSources] = useState<Source[]>([]);
  const [selected, setSelected] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    requestBefore<Source[]>("/sources", { signal: controller.signal }).then((data) => {
      if (!controller.signal.aborted) { setSources(data); setSelected(data[0]?.source_id ?? ""); }
    })
      .catch((e) => { if (!controller.signal.aborted) setError(errorMessage(e)); });
    return () => controller.abort();
  }, []);
  const source = sources.find((item) => item.source_id === selected);
  return <main className="db-page"><h1>InsightAgent · Database</h1>
    <p>Khám phá nguồn, hỏi đáp và kiểm chứng kết quả.</p>
    <ErrorMessage message={error} />
    <label>Nguồn dữ liệu <select aria-label="Nguồn database" value={selected} onChange={(e) => setSelected(e.target.value)}>
      {sources.map((item) => <option key={item.source_id} value={item.source_id}>{item.name}</option>)}
    </select></label>
    {!sources.length && <p>Chưa có nguồn database được đăng ký trên server.</p>}
    {source && <SourceChat key={source.source_id} source={source} />}
  </main>;
}
