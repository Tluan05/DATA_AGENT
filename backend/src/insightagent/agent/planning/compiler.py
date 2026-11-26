"""Biên dịch kế hoạch hữu hạn thành AST rồi qua cùng SQL policy PostgreSQL."""
from collections import deque
from datetime import date

from sqlglot import exp

from insightagent.domain.errors import AppError
from insightagent.domain.models import SourceContext
from insightagent.domain.semantics import GENERIC_METRICS, contract_from
from insightagent.database.postgres.policy import validate_sql
from insightagent.agent.planning.plan import QueryPlan


def _contract_columns(plan: QueryPlan, context: SourceContext) -> tuple[str, str, str]:
    """Cột tiền tệ, thời gian và điều kiện hợp lệ (`schema.bảng.cột`) mà kế hoạch dùng tới; rỗng nếu không dùng.

    Bảng của cột hợp đồng không có trong context thì phần bảng là chuỗi rỗng (vd. `.recorded_at`), để bên
    gọi thấy thiếu bảng. Nguồn không khai báo cột cần dùng thì từ chối kế hoạch.
    """
    contract = contract_from(context.semantics)
    spec = contract.metrics.get(plan.metric or "")
    by_suffix = {table.name.rsplit(".", 1)[1]: table.name for table in context.tables}

    def contract_column(qualified: str | None, purpose: str) -> str:
        if not qualified:
            raise AppError("PLAN_REJECTED", f"Nguồn không có cột {purpose} trong hợp đồng ngữ nghĩa")
        table, column = qualified.split(".", 1)
        return by_suffix.get(table, "") + "." + column

    return (contract_column(contract.currency_column, "tiền tệ") if plan.currency else "",
            contract_column(contract.time_column, "thời gian") if plan.period_start or plan.period_end else "",
            contract_column(contract.eligibility.column, "điều kiện hợp lệ") if spec and contract.eligibility else "")


def required_tables(plan: QueryPlan, context: SourceContext) -> set[str]:
    """Các bảng kế hoạch cần: bảng gốc, bảng của mọi cột được chiếu/nhóm/lọc/đếm/sắp xếp và bảng chứa cột
    tiền tệ/thời gian/điều kiện hợp lệ. Chuỗi rỗng trong tập nghĩa là một cột hợp đồng nằm ngoài context.

    Compiler dựng đường JOIN từ tập này; grounding dùng cùng hàm để hỏi lại khi kế hoạch cần bảng chưa
    chọn hoặc phép đếm dòng cần JOIN, thay vì để compiler từ chối làm run thất bại.
    """
    requested = plan.columns + plan.group_by + [item.column for item in plan.filters]
    if plan.count_distinct:
        requested.append(plan.count_distinct)
    requested.extend(order.column for order in plan.order_by if order.column != "value")
    requested.extend(column for column in _contract_columns(plan, context) if column)
    # Cột luôn gồm schema.table.column; không nhận SQL fragment trong identifier.
    return {plan.table} | {column.rsplit(".", 1)[0] for column in requested}


def compile_plan(plan: QueryPlan, context: SourceContext) -> tuple[str, list[str]]:
    """Biên dịch AST từ kế hoạch hữu hạn; JOIN chỉ qua FK, không nhân grain KPI.

    Chỉ thêm đường đi ngắn nhất trong các quan hệ đã được service công bố. Phép tính KPI, bảng gốc,
    điều kiện hợp lệ và cột tiền tệ/thời gian lấy từ hợp đồng ngữ nghĩa của nguồn. Với metric SUM
    (vd. revenue/quantity), đường JOIN đi từ bảng gốc sang chiều cha nên không nhân số tiền. Đếm
    dòng chỉ trên một bảng; metric đếm phân biệt (vd. order_count) luôn DISTINCT khóa của hợp đồng.
    """
    if plan.status != "ready" or plan.metric is None:
        raise AppError("PLAN_REJECTED", "Chỉ biên dịch kế hoạch sẵn sàng")
    contract = contract_from(context.semantics)
    spec = contract.metrics.get(plan.metric)
    if plan.metric not in GENERIC_METRICS and spec is None:
        raise AppError("METRIC_UNMAPPED", "Metric chưa đăng ký trong hợp đồng ngữ nghĩa của nguồn")
    tables = {t.name: t for t in context.tables}
    if plan.table not in tables:
        raise AppError("PLAN_REJECTED", "Bảng gốc không thuộc schema được chọn")
    base = plan.table
    if spec and not base.endswith("." + spec.table):
        raise AppError("METRIC_POLICY", f"Grain của metric {plan.metric} phải là {spec.table}")
    if plan.metric == "inspect" and (not plan.columns or plan.group_by or plan.count_distinct):
        raise AppError("PLAN_REJECTED", "Đọc chi tiết cần cột tường minh, không có grouping/aggregate")
    if plan.metric != "inspect" and plan.columns:
        raise AppError("PLAN_REJECTED", "Tổng hợp chỉ chọn dimensions và value")
    if plan.count_distinct and plan.metric != "row_count":
        raise AppError("PLAN_REJECTED", "count_distinct chỉ dùng cho đếm giá trị trên một bảng")
    currency_column, time_column, eligible_column = _contract_columns(plan, context)
    required = required_tables(plan, context)
    if not required <= tables.keys():
        raise AppError("PLAN_REJECTED", "Thiếu bảng cần thiết trong schema được chọn")
    if plan.metric == "row_count" and required != {base}:
        raise AppError("METRIC_POLICY", "Đếm dòng không JOIN để tránh thay đổi grain")
    graph: dict[str, list] = {name: [] for name in tables}
    for relation in context.relationships:
        graph[relation.table].append((relation.target_table, relation))
        graph[relation.target_table].append((relation.table, relation))
    joined, joins = {base}, []
    for target in sorted(required - {base}):
        queue = deque([(base, [])]); seen = {base}; path = None
        while queue:
            name, edges = queue.popleft()
            if name == target:
                path = edges; break
            for neighbor, relation in graph[name]:
                if neighbor not in seen:
                    seen.add(neighbor); queue.append((neighbor, edges + [(neighbor, relation)]))
        if path is None:
            raise AppError("PLAN_REJECTED", "Không có đường JOIN qua FK đã cho phép")
        for name, relation in path:
            if name in joined:
                continue
            if spec and spec.aggregate == "sum" and name == relation.table:
                raise AppError("METRIC_POLICY", "JOIN từ cha xuống con có thể nhân metric")
            joined.add(name); joins.append((name, relation))
    aliases = {name: "t" + str(i) for i, name in enumerate([base] + [name for name, _ in joins])}

    def col(value: str) -> exp.Column:
        # rpartition: tên thiếu phần bảng (vd. "value" khi không có aggregate) bị từ chối có mã.
        table, _, column = value.rpartition(".")
        if table not in aliases or column not in {c.name for c in tables[table].columns}:
            raise AppError("PLAN_REJECTED", "Cột không thuộc kế hoạch đã kiểm")
        return exp.column(column, table=aliases[table], quoted=True)

    def physical(table: str) -> exp.Table:
        schema, name = table.split(".", 1)
        return exp.Table(this=exp.to_identifier(name, quoted=True), db=exp.to_identifier(schema, quoted=True),
                         alias=exp.TableAlias(this=exp.to_identifier(aliases[table], quoted=True)))

    output_columns = plan.columns if plan.metric == "inspect" else plan.group_by
    if len(output_columns) != len(set(output_columns)):
        raise AppError("PLAN_REJECTED", "Cột đầu ra bị trùng")
    names = [column.rsplit(".", 1)[1] for column in output_columns]
    if len(names) != len(set(names)) or "value" in names:
        raise AppError("PLAN_REJECTED", "Tên cột kết quả không được trùng nhau")
    expressions = [exp.alias_(col(column), name, quoted=True) for column, name in zip(output_columns, names)]
    if spec and spec.aggregate == "sum":
        aggregate = exp.Sum(this=col(base + "." + spec.column))
    elif spec and spec.aggregate == "count_distinct":
        aggregate = exp.Count(this=exp.Distinct(expressions=[col(base + "." + spec.column)]))
    elif plan.metric == "row_count":
        aggregate = exp.Count(this=exp.Distinct(expressions=[col(plan.count_distinct)])) if plan.count_distinct else exp.Count(this=exp.Star())
    else:
        aggregate = None
    if aggregate is not None:
        expressions.append(exp.alias_(aggregate, "value", quoted=True))
    tree = exp.select(*expressions).from_(physical(base))
    for name, relation in joins:
        tree = tree.join(physical(name), on=exp.EQ(this=col(relation.table+"."+relation.column),
                                                 expression=col(relation.target_table+"."+relation.target_column)), join_type="INNER")
    conditions = []
    if eligible_column:
        conditions.append(exp.EQ(this=col(eligible_column), expression=exp.Boolean(this=True)))
    if plan.currency:
        conditions.append(exp.EQ(this=col(currency_column), expression=exp.Literal.string(plan.currency)))
    for bound, operator in ((plan.period_start, exp.GTE), (plan.period_end, exp.LT)):
        if bound:
            try:
                date.fromisoformat(bound)
            except ValueError:
                raise AppError("PLAN_REJECTED", "Biên kỳ phải là ngày ISO hợp lệ") from None
            conditions.append(operator(this=col(time_column), expression=exp.Literal.string(bound)))
    operators = {"eq": exp.EQ, "ne": exp.NEQ, "lt": exp.LT, "lte": exp.LTE, "gt": exp.GT, "gte": exp.GTE}
    for item in plan.filters:
        left = col(item.column)
        if item.op in {"is_null", "not_null"}:
            node = exp.Is(this=left, expression=exp.Null())
            conditions.append(exp.Not(this=node) if item.op == "not_null" else node)
        else:
            if item.value is None:
                raise AppError("PLAN_REJECTED", "Filter so sánh cần giá trị")
            conditions.append(operators[item.op](this=left, expression=exp.Literal.string(item.value)))
    if conditions:
        tree = tree.where(*conditions)
    if plan.group_by:
        tree = tree.group_by(*[col(column) for column in plan.group_by])
    for order in plan.order_by:
        expression = exp.column("value", quoted=True) if order.column == "value" and aggregate is not None else col(order.column)
        if order.column != "value" and order.column not in output_columns:
            # Có thể xếp record theo ngày rồi chỉ trả mã; cột vẫn phải có trong bảng đã JOIN.
            if plan.metric != "inspect":
                raise AppError("PLAN_REJECTED", "Xếp tổng hợp chỉ theo dimension/value")
        tree = tree.order_by(exp.Ordered(this=expression, desc=order.direction == "desc", nulls_first=False))
    # Mặc định để executor đọc 100+1 dòng và giữ truncated=true khi còn dữ liệu.
    # LIMIT 100 ở đây sẽ che mất dòng thứ 101 và làm mất cảnh báo trên nguồn PostgreSQL.
    if plan.limit != 100:
        tree = tree.limit(plan.limit)
    return validate_sql(tree.sql(dialect="postgres"), context, plan.metric), list(aliases)
