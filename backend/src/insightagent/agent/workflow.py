"""Workflow LangGraph của Agent: trả lời một câu hỏi trên nguồn PostgreSQL bằng một truy vấn.

Luồng cố định, compile một lần khi import (xem `build_graph`):

    load_source_catalog → select_tables ─┬─ có bảng → load_selected_context → clarify_or_generate_sql
                                         │                                        ├─ ready → execute → validate → answer → END
                                         │                                        └─ khác  ──────────────────────→ answer → END
                                         └─ ngoài phạm vi / KPI chưa duyệt (không gọi model) ───────────────→ answer → END

Phân vai:
- Model chỉ chọn bảng và điền `QueryPlanDraft` (chế độ baseline: sinh SQL một lần để đối chiếu).
- Backend quyết định: grounding chọn ready/needs_input/unsupported, compiler sinh SQL,
  policy kiểm lại, tool chạy truy vấn và ghi evidence.
- Mỗi lượt chạy tối đa một truy vấn; không retry, không có vòng nhờ model sửa SQL.

Hai loại dữ liệu:
- `AgentState` (state.py): dữ liệu chảy giữa các node.
- `RunScope`: dependency và nhật ký riêng của lượt, truyền qua `Runtime` của LangGraph.
  Nhật ký đặt ở đây vì khi một node lỗi, graph không trả state nhưng run vẫn cần
  trace, số lần gọi LLM và quyết định gần nhất.
"""
import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
import time
from typing import Literal

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context

from insightagent.domain.errors import AppError, MCPConnectionError, MCPToolError
from insightagent.domain.limits import MAX_QUERY_TABLES
from insightagent.domain.models import SourceContext
from insightagent.domain.semantics import SemanticContract, contract_from
from insightagent.database.postgres.policy import confirmed_context, source_contract, validate_sql
from insightagent.agent.ports import ModelPort, ToolPort
from insightagent.agent.state import AgentState
from insightagent.agent.planning import (QueryPlan, QueryPlanDraft, compile_plan, ground_plan, plan_context,
                                         planning_bounds, planning_line_scope)
from insightagent.agent.planning.plan import MAX_COLUMNS, MAX_GROUP_BY, QueryDecision, TableSelection
from insightagent.agent.planning.grammar import (expected_base, expected_count_distinct, expected_metric,
                                                 filter_columns, plain, requested_groups, requested_projection,
                                                 unsupported_request)
from insightagent.agent.planning.output_schema import prepare_request
from insightagent.agent.prompts import PROMPT_VERSION, baseline_sql_prompt, query_plan_prompt, select_tables_prompt
from insightagent.agent.answers import render_decision_answer, render_result_answer, validate_evidence_binding

# Giữ facade nội bộ nhỏ cho chỗ khởi tạo model/workflow; provider không phụ thuộc graph.
__all__ = ["LocalAgent", "QueryDecision", "TableSelection", "PROMPT_VERSION"]

# Trần số lần gọi model trong một lượt; workflow thường dùng 2 (chọn bảng + lập kế hoạch).
MAX_LLM_CALLS = 5
# Số dòng tối đa tool trả về cho một kết quả của Agent.
ROW_LIMIT = 100
# Câu hỏi lại khi nguồn chưa có hợp đồng ngữ nghĩa khớp phiên bản đã đăng ký.
UNMAPPED_CLARIFICATION = "Nguồn chưa có định nghĩa chỉ số được xác nhận."


def catalog_contract(state: AgentState) -> SemanticContract:
    """Hợp đồng ngữ nghĩa server công bố cùng danh mục bảng (chưa ánh xạ thì là UNMAPPED)."""
    return contract_from(state["catalog"].get("semantics"))


# ---------------------------------------------------------------------------
# Phạm vi một lượt: dependency + nhật ký
# ---------------------------------------------------------------------------

@dataclass
class RunScope:
    """Dependency và nhật ký riêng của một lượt; vẫn đọc được sau khi graph lỗi giữa chừng."""
    model: ModelPort
    client: ToolPort
    baseline: bool
    trace: list[dict] = field(default_factory=list)
    llm_calls: int = 0
    last_decision: dict = field(default_factory=dict)
    last_intent: dict = field(default_factory=dict)

    async def call_tool(self, name: str, arguments: dict) -> dict:
        """Gọi một tool MCP đúng một lần và ghi metadata vào trace.

        Lỗi tool được ghi mã rồi ném tiếp; lỗi transport không được gửi lại vì truy vấn
        có thể đã ghi evidence. `result_id` được gắn vào trace ngay khi tool trả về để run
        vẫn truy được artifact nếu bước kiểm/render sau đó thất bại.
        """
        started = time.monotonic()
        try:
            response = await self.client.call(name, arguments)
        except MCPToolError as exc:
            self.trace.append({"step": name, "code": exc.code})
            raise
        step = {"step": name, "duration_ms": round((time.monotonic() - started) * 1000, 3),
                "code": "OK", "call_id": response.get("call_id")}
        if isinstance(response["data"], dict) and response["data"].get("result_id"):
            step["result_id"] = response["data"]["result_id"]
        self.trace.append(step)
        return response["data"]

    async def generate(self, output_type, instruction: str, payload: dict):
        """Gọi model với structured output; mọi lần gọi trong lượt dùng chung ngân sách."""
        self.llm_calls += 1
        if self.llm_calls > MAX_LLM_CALLS:
            raise AppError("LLM_BUDGET", "Hết ngân sách gọi model")
        return await self.model.generate(prepare_request(output_type, instruction, payload))


# ---------------------------------------------------------------------------
# Các node của graph (theo thứ tự chạy)
# ---------------------------------------------------------------------------

async def load_source_catalog(state: AgentState, runtime: Runtime[RunScope]) -> dict:
    """Đọc danh mục bảng server công bố; model không bao giờ nhận thông tin kết nối."""
    catalog = await runtime.context.call_tool("list_source_tables", {"source_id": state["source_id"]})
    return {"catalog": catalog}


async def select_tables(state: AgentState, runtime: Runtime[RunScope]) -> dict:
    """Model chọn tập bảng cần dùng (baseline lấy cả danh mục để so sánh).

    Model nhỏ có thể lặp một bảng: bỏ trùng (giữ thứ tự) vẫn đúng tập đã chọn, tránh
    service từ chối cả run. Bảng ngoài danh mục bị chặn trước khi đọc schema.
    """
    run = runtime.context
    allowed = state["catalog"]["tables"]
    if run.baseline:
        # Baseline đưa cả danh mục vào context, mà context chỉ nhận tối đa MAX_QUERY_TABLES bảng: báo rõ thay
        # vì để get_source_context từ chối giữa chừng (vd. Olist có 8 bảng).
        if len(allowed) > MAX_QUERY_TABLES:
            raise AppError("TABLE_NOT_ALLOWED", f"Baseline chỉ chạy trên nguồn tối đa {MAX_QUERY_TABLES} bảng")
        return {"tables": allowed}
    contract = catalog_contract(state)
    if unsupported_request(plain(state["question"]), contract):
        # Khái niệm nguồn không có dữ liệu (trung bình, lợi nhuận...): trả lời ngay, không gọi model. Kiểm
        # trước KPI chưa duyệt, để "doanh thu trung bình" nhận đúng lời giải thích ngoài phạm vi.
        run.trace.append({"step": "select_tables_unsupported"})
        decision = QueryDecision(status="unsupported", clarification=contract.unsupported.message)
        run.last_decision = decision.model_dump()
        return {"tables": [], "decision": run.last_decision, "status": decision.status}
    metric = expected_metric(state["question"], state["previous"], contract)
    if contract.locked_metric(metric):
        # KPI có định nghĩa đề xuất nhưng chưa phê duyệt: hỏi lại ngay, không gọi model, không đọc
        # schema. Không để câu hỏi doanh thu rơi về phép đếm dòng chỉ vì có chữ "bao nhiêu".
        run.trace.append({"step": "select_tables_locked_metric", "metric": metric})
        decision = QueryDecision(status="needs_input", clarification=contract.locked_metric_message(metric))
        run.last_decision = decision.model_dump()
        return {"tables": [], "decision": run.last_decision, "status": decision.status}
    # Output được ràng buộc theo schema lúc giải mã (Ollama `format`); output sai schema là lỗi
    # LLM_INVALID_OUTPUT của adapter, làm run thất bại chứ không bị đổi thành câu hỏi lại.
    selection = await run.generate(TableSelection, select_tables_prompt(contract),
                                   {"question": state["question"], "previous": state["previous"], "allowed_tables": allowed})
    tables = list(dict.fromkeys(selection.tables))
    if not set(tables) <= set(allowed):
        raise AppError("TABLE_NOT_ALLOWED", "Model chọn bảng ngoài nguồn")
    # Grammar đã biết chắc bảng gốc (vd. "loại tiền tệ" → order_lines) mà model không chọn thì vẫn
    # nạp schema của bảng đó; chỉ thêm context trong danh mục, grounding/policy vẫn kiểm như cũ.
    # Đã đủ trần context thì không thêm; grounding sẽ hỏi lại nếu bảng gốc thiếu.
    base = expected_base(state["question"], state["previous"], contract)
    base_table = next((table for table in allowed if base and table.endswith("." + base)), None)
    if base_table and base_table not in tables and len(tables) < MAX_QUERY_TABLES:
        tables.append(base_table)
    run.trace.append({"step": "select_tables", "tables": tables})
    return {"tables": tables}


def route_after_table_selection(state: AgentState) -> Literal["load_selected_context", "answer"]:
    """Đã quyết định hỏi lại/ngoài phạm vi ở bước chọn bảng thì trả lời ngay, không đọc schema."""
    return "answer" if state.get("status") in {"needs_input", "unsupported"} else "load_selected_context"


async def load_selected_context(state: AgentState, runtime: Runtime[RunScope]) -> dict:
    """Chỉ đọc schema/PK/FK/ngữ nghĩa của tập bảng đã chọn, kèm revision để query kiểm lại."""
    context = await runtime.context.call_tool("get_source_context",
                                              {"source_id": state["source_id"], "tables": state["tables"]})
    return {"context": context}


async def clarify_or_generate_sql(state: AgentState, runtime: Runtime[RunScope]) -> dict:
    """Quyết định lượt này chạy truy vấn hay hỏi lại; nếu chạy thì có SQL đã qua policy.

    Nguồn chưa có hợp đồng ngữ nghĩa khớp phiên bản đã đăng ký thì hỏi lại ngay, không gọi model.
    """
    source_context = SourceContext.model_validate(state["context"])
    contract = source_contract(source_context)
    if contract is None:
        return {"status": "needs_input", "decision": {"status": "needs_input", "clarification": UNMAPPED_CLARIFICATION}}
    if runtime.context.baseline:
        return await _generate_baseline_sql(state, runtime.context, source_context, contract)
    return await _plan_and_compile(state, runtime.context, source_context, contract)


async def execute(state: AgentState, runtime: Runtime[RunScope]) -> dict:
    """Chạy đúng một truy vấn qua tool; tool ghi evidence khi thành công.

    Compiler sinh SQL xác định, nên lỗi cú pháp/cột là lỗi implementation hoặc schema:
    không nhờ model sửa biểu thức rồi âm thầm đổi nghĩa kế hoạch, không chạy lại.
    """
    decision = state["decision"]
    try:
        result = await runtime.context.call_tool("execute_source_sql", {
            "source_id": state["source_id"], "sql": decision["sql"],
            "schema_revision": state["context"]["schema_revision"], "tables": state["tables"],
            "metric": decision["metric"], "row_limit": ROW_LIMIT, "run_id": state["run_id"]})
    except MCPToolError as exc:
        raise AppError(exc.code, "Tool từ chối truy vấn; xem mã lỗi và trace") from None
    return {"result": result}


async def validate(state: AgentState, runtime: Runtime[RunScope]) -> dict:
    """Kiểm kết quả gắn đúng SQL/run/nguồn/revision rồi dựng câu trả lời từ evidence.

    Context xác nhận cho follow-up lấy từ kế hoạch đã grounding (workflow) hoặc đọc lại
    từ SQL đã chạy (baseline), không tin nhãn filter model tự khai.
    """
    result, decision = state["result"], state["decision"]
    validate_evidence_binding(result, state["source_id"], state["run_id"], state["context"], decision)
    contract = contract_from(state["context"]["semantics"])
    answer_text = render_result_answer(result, decision["metric"], state.get("intent", {}), contract)
    if runtime.context.baseline:
        confirmed = confirmed_context(result["sql"], decision["metric"], contract)
    else:
        confirmed = plan_context(QueryPlan.model_validate(state["intent"]), state["tables"])
    return {"answer": answer_text, "status": "succeeded", "confirmed": confirmed}


async def answer(state: AgentState) -> dict:
    """Lượt có kết quả giữ câu trả lời đã render; lượt không query thì giải thích/hỏi lại."""
    if state.get("result"):
        return {}
    return render_decision_answer(state["decision"], state["status"])


def route_after_decision(state: AgentState) -> Literal["execute", "answer"]:
    """Chỉ kế hoạch `ready` mới được thực thi; needs_input/unsupported đi thẳng tới trả lời."""
    return "execute" if state["status"] == "ready" else "answer"


# ---------------------------------------------------------------------------
# Hai cách ra quyết định của node clarify_or_generate_sql
# ---------------------------------------------------------------------------

async def _plan_and_compile(state: AgentState, run: RunScope, source_context: SourceContext,
                            contract: SemanticContract) -> dict:
    """Workflow chính: model điền kế hoạch → grounding → compiler sinh SQL.

    Model không được tự quyết hỏi lại: draft luôn bắt đầu ở `ready`, chỉ grounding mới
    hạ xuống needs_input/unsupported sau khi kiểm toàn bộ trường. Lỗi grounding khác
    PLAN_NEEDS_INPUT (vd. PLAN_REJECTED) được ném tiếp để run thất bại có mã.
    """
    question, previous = state["question"], state["previous"]
    # Giá trị grammar đã xác định chắc chắn; schema chỉ cho model chọn đúng các giá trị này.
    metric, base = expected_metric(question, previous, contract), expected_base(question, previous, contract)
    base_table = next((table["name"] for table in state["context"]["tables"] if base and table["name"].endswith("." + base)), None)
    projection = sorted(requested_projection(question, base_table, source_context)) if base_table and metric == "inspect" else []
    # Chiều nhóm, đếm phân biệt và cột lọc grounding chấp nhận; schema chỉ cho đúng các giá trị này.
    groups = sorted(requested_groups(question, base_table, source_context)) if base_table and metric not in (None, "inspect") else []
    # Helper grammar trả cột theo hợp đồng, kể cả cột của bảng model không chọn. Ghim schema chỉ bằng cột có
    # trong context: cột ngoài context bị qualify_columns từ chối (PLAN_REJECTED), làm run thất bại.
    available = {table["name"] + "." + column["name"] for table in state["context"]["tables"] for column in table["columns"]}
    clarification = _clarify_before_model(projection, groups, available)
    if clarification:
        run.trace.append({"step": "clarify_before_model", "code": "PLAN_NEEDS_INPUT"})
        decision = QueryDecision(status="needs_input", clarification=clarification)
        run.last_decision = decision.model_dump()
        return {"decision": run.last_decision, "status": decision.status}
    distinct = expected_count_distinct(question, previous, base_table, source_context, metric) if base_table else None
    if distinct is not None:
        # Cột cần đếm nằm ngoài context thì chỉ còn `null`; grounding sẽ hỏi lại.
        distinct = [column for column in distinct if column is None or column in available] or [None]
    # None: chưa biết bảng gốc, không ghim; [] : không cột lọc nào grounding chấp nhận được, cấm filter.
    filters = sorted(filter_columns(question, previous, base_table, source_context, metric) & available) if base_table else None
    draft = await run.generate(QueryPlanDraft, query_plan_prompt(contract), {
        "question": question,
        "previous": _previous_plan_for_prompt(previous),
        "columns": {table["name"]: [column["name"] for column in table["columns"]] for table in state["context"]["tables"]},
        # Các khóa `_` là ràng buộc schema cho structured output, không được gửi vào prompt.
        "_bounds": planning_bounds(question, previous, source_context),
        "_line_scope": planning_line_scope(question, previous, source_context),
        "_metrics": contract.metric_names(),
        "_metric": metric,
        "_base": base_table,
        "_columns": projection,
        "_groups": groups,
        "_count_distinct": distinct,
        "_filter_columns": filters,
    })
    plan = QueryPlan(status="ready", **draft.model_dump())
    run.last_intent = plan.model_dump()
    try:
        plan = ground_plan(plan, question, previous, source_context, today=datetime.now(timezone.utc).date())
        if plan.status == "ready":
            sql, used_tables = compile_plan(plan, source_context)
            decision = QueryDecision(status="ready", metric=plan.metric, sql=sql)
            run.trace.append({"step": "compile_query_plan", "tables": used_tables, "code": "OK"})
        else:
            decision = QueryDecision(status=plan.status, metric=plan.metric or "inspect", clarification=plan.clarification)
    except AppError as exc:
        if exc.code != "PLAN_NEEDS_INPUT":
            raise
        plan = plan.model_copy(update={"status": "needs_input", "clarification": exc.message})
        decision = QueryDecision(status="needs_input", clarification=exc.message)
    run.last_intent, run.last_decision = plan.model_dump(), decision.model_dump()
    return {"intent": run.last_intent, "decision": run.last_decision, "status": decision.status}


def _clarify_before_model(projection: list[str], groups: list[str], available: set[str]) -> str | None:
    """Câu hỏi lại khi cột chiếu/chiều nhóm câu hỏi đòi không biểu diễn được trong kế hoạch; None nếu ổn.

    Schema ghim đúng số phần tử theo các cột này: vượt trần của `QueryPlanDraft` thì output bị Pydantic từ
    chối (LLM_INVALID_OUTPUT), cột ngoài context thì bị từ chối ở qualify_columns. Cả hai làm run thất bại,
    trong khi grounding vốn hỏi lại cho các trường hợp này, nên hỏi lại ngay và không gọi model.
    """
    if len(groups) > MAX_GROUP_BY:
        return f"Mỗi truy vấn tổng hợp tối đa {MAX_GROUP_BY} chiều nhóm; hãy bớt chiều hoặc tách câu hỏi."
    if len(projection) > MAX_COLUMNS:
        return f"Mỗi lượt liệt kê tối đa {MAX_COLUMNS} cột; hãy bớt cột cần xem."
    if not set(projection) | set(groups) <= available:
        return "Câu hỏi cần cột của bảng chưa được chọn (chiều nhóm hoặc cột cần xem); hãy nêu rõ đối tượng cần hỏi."
    return None


async def _generate_baseline_sql(state: AgentState, run: RunScope, source_context: SourceContext,
                                 contract: SemanticContract) -> dict:
    """Baseline đối chiếu: model sinh quyết định + SQL trong một lần gọi, không có vòng sửa.

    SQL vẫn qua cùng policy; giữ SQL đã chuẩn hóa để so evidence theo chính SQL được gửi.
    """
    context = state["context"]
    decision = await run.generate(QueryDecision, baseline_sql_prompt(contract), {
        "question": state["question"], "previous": state["previous"],
        "today_utc": datetime.now(timezone.utc).date().isoformat(),
        "schema": {table["name"]: {column["name"]: column["data_type"] for column in table["columns"]} for table in context["tables"]},
        "fk": [[f"{r['table']}.{r['column']}", f"{r['target_table']}.{r['target_column']}"] for r in context["relationships"]],
        "error": None,
        "_metrics": contract.metric_names(),
    })
    if decision.status == "ready":
        if not decision.sql:
            raise AppError("LLM_INVALID_OUTPUT", "Model không cung cấp SQL")
        decision.sql = validate_sql(decision.sql, source_context, decision.metric)
    run.last_decision = decision.model_dump()
    return {"decision": run.last_decision, "status": decision.status}


def _previous_plan_for_prompt(previous: dict) -> dict:
    """Kế hoạch lượt trước đưa cho model: bỏ trường rỗng và trạng thái/câu hỏi lại.

    Hội thoại legacy chưa có `query_plan` thì dùng chính context cũ.
    """
    plan = previous.get("query_plan", previous)
    return {key: value for key, value in plan.items()
            if value not in (None, [], {}, "") and key not in {"status", "clarification"}}


# ---------------------------------------------------------------------------
# Graph và điểm vào
# ---------------------------------------------------------------------------

def build_graph():
    """Dựng graph cố định của workflow; đây là nơi duy nhất mô tả thứ tự các bước."""
    graph = StateGraph(AgentState, context_schema=RunScope)
    graph.add_node("load_source_catalog", load_source_catalog)
    graph.add_node("select_tables", select_tables)
    graph.add_node("load_selected_context", load_selected_context)
    graph.add_node("clarify_or_generate_sql", clarify_or_generate_sql)
    graph.add_node("execute", execute)
    graph.add_node("validate", validate)
    graph.add_node("answer", answer)

    graph.add_edge(START, "load_source_catalog")
    graph.add_edge("load_source_catalog", "select_tables")
    graph.add_conditional_edges("select_tables", route_after_table_selection,
                                {"load_selected_context": "load_selected_context", "answer": "answer"})
    graph.add_edge("load_selected_context", "clarify_or_generate_sql")
    graph.add_conditional_edges("clarify_or_generate_sql", route_after_decision,
                                {"execute": "execute", "answer": "answer"})
    # Không có cạnh quay lại: một truy vấn thành công đi thẳng tới END, không replay.
    graph.add_edge("execute", "validate")
    graph.add_edge("validate", "answer")
    graph.add_edge("answer", END)
    return graph.compile()


GRAPH = build_graph()


class LocalAgent:
    """Chạy graph cho một lượt hỏi với model/tool đã inject; constructor không làm I/O."""

    def __init__(self, model: ModelPort, client: ToolPort, *, baseline: bool = False):
        self.model, self.client, self.baseline = model, client, baseline

    async def run(self, question: str, source_id: str, run_id: str, previous: dict | None = None,
                  *, deadline: float = 180) -> dict:
        """Chạy một lượt trong deadline và luôn trả outcome có kiểm soát, kể cả khi lỗi.

        Outcome là state cuối của graph cộng trace, số lần gọi LLM và phiên bản prompt.
        Mọi lỗi đều kết thúc ở `failed` với mã ổn định; không tự chạy lại vì truy vấn
        có thể đã ghi evidence (xem `result_id` trong trace).
        """
        run = RunScope(model=self.model, client=self.client, baseline=self.baseline)
        initial: AgentState = {"question": question, "source_id": source_id, "run_id": run_id, "previous": previous or {}}
        try:
            # Không dùng tracing cloud kể cả khi môi trường đã bật LangSmith.
            with tracing_context(enabled=False):
                outcome = await asyncio.wait_for(
                    GRAPH.ainvoke(initial, context=run, config={"recursion_limit": 25}), deadline)
        except asyncio.TimeoutError:
            outcome = {"status": "failed", "error": {"code": "RUN_TIMEOUT", "message": "Run quá hạn; không tự chạy lại"}}
        except (AppError, MCPToolError) as exc:
            outcome = {"status": "failed", "error": {"code": exc.code, "message": str(exc)}}
        except MCPConnectionError:
            outcome = {"status": "failed", "error": {"code": "MCP_CONNECTION_ERROR", "message": "Mất phản hồi tool; không tự retry"}}
        except Exception as exc:
            # Lỗi ngoài dự kiến (compiler, validate Pydantic, render) vẫn kết thúc có kiểm soát.
            # Chỉ ghi tên loại lỗi: message có thể chứa dữ liệu.
            run.trace.append({"step": "internal_error", "code": "AGENT_INTERNAL_ERROR", "error_type": type(exc).__name__})
            outcome = {"status": "failed", "error": {"code": "AGENT_INTERNAL_ERROR", "message": "Lỗi nội bộ của workflow; xem trace, không tự retry"}}
        return _with_run_log(outcome, run)


def _with_run_log(outcome: dict, run: RunScope) -> dict:
    """Gắn nhật ký của lượt vào outcome; lượt lỗi giữa chừng vẫn giữ quyết định gần nhất."""
    outcome["trace"] = run.trace
    if "decision" not in outcome and run.last_decision:
        outcome["decision"] = run.last_decision
    if "intent" not in outcome and run.last_intent:
        outcome["intent"] = run.last_intent
    outcome["llm_calls"] = run.llm_calls
    outcome["prompt_version"] = PROMPT_VERSION
    return outcome
