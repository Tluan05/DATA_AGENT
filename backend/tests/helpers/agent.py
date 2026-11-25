"""Model và MCP giả dùng chung, không kết nối dịch vụ thật."""
from uuid import uuid4
from insightagent.agent.workflow import TableSelection, QueryDecision
from insightagent.agent.planning import QueryPlan, QueryPlanDraft
from insightagent.database.postgres.demo import SOURCE_ID
from tests.helpers.live import context, REVENUE_SQL

def revenue_plan(**changes):
    return QueryPlan(status="ready", metric="revenue", table="retail.order_lines", currency="GBP", **changes)


class FakeModel:
    """Trả kế hoạch cho workflow hoặc SQL cho baseline; ghi payload để kiểm follow-up."""
    model = "fake"
    def __init__(self, plans=None):
        self.plans = plans or [revenue_plan()]
        self.payloads = []

    async def generate(self, request):
        kind, payload = request.output_type, request.payload
        self.payloads.append(payload)
        if kind is TableSelection:
            return TableSelection(tables=[t.name for t in context().tables])
        if kind is QueryPlanDraft:
            return QueryPlanDraft.model_validate(self.plans.pop(0).model_dump(exclude={"status", "clarification"}))
        return QueryDecision(status="ready", metric="revenue", sql=REVENUE_SQL)


class FakeClient:
    """Mỗi execute trả binding đúng SQL/run; đây không phải artifact kiểm hash thật."""
    def __init__(self, failure=None):
        self.calls = []; self.failure = failure

    async def call(self, name, args):
        self.calls.append((name, args))
        if name == "list_source_tables":
            data = {"tables": [t.name for t in context().tables], "semantic_version": context().semantic_version,
                    "semantics": context().semantics}
        elif name == "get_source_context":
            data = context().model_dump()
        else:
            if self.failure:
                error, self.failure = self.failure, None
                raise error
            data = {"result_id": str(uuid4()), "source_id": SOURCE_ID, "schema_revision": "a"*64,
                    "semantic_version": "retail-demo-v1", "run_id": args["run_id"], "sql": args["sql"],
                    "rows": [{"value": "330.00"}], "truncated": False}
        return {"data": data, "call_id": str(uuid4())}


