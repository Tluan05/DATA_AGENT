"""Chỉ giữ kế hoạch đã thực thi thành công làm ngữ cảnh có cấu trúc cho lượt sau."""
from insightagent.agent.planning.models import QueryPlan

# Khóa ngữ cảnh có cấu trúc được chuyển sang lượt sau (output của plan_context và
# confirmed_context baseline); RunService lọc context hội thoại đã lưu theo đúng tập này.
CONTEXT_KEYS = frozenset({"plan_version", "query_plan", "metric", "currency", "period_start", "period_end", "filters", "tables"})


def plan_context(plan: QueryPlan, tables: list[str]) -> dict:
    """Giữ cả phép chiếu, grouping, filter/operator và sort cho follow-up mới."""
    return {"plan_version": 1, "query_plan": plan.model_dump(), "metric": plan.metric,
            "currency": plan.currency, "period_start": plan.period_start, "period_end": plan.period_end,
            "filters": [item.model_dump() for item in plan.filters], "tables": tables}
