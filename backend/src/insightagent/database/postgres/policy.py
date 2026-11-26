"""SQL policy cho nguồn PostgreSQL; không nới policy để query/model chạy qua.

Guard KPI (điều kiện hợp lệ, một tiền tệ, phép tổng hợp đúng cột, không nhân grain) đọc từ hợp đồng
ngữ nghĩa của nguồn (`SourceContext.semantics`), không gắn cứng tên bảng/cột của nguồn demo.
"""
from sqlglot import exp, parse
from sqlglot.errors import ParseError
from insightagent.domain.limits import MAX_QUERY_TABLES, MAX_SQL_CHARS
from insightagent.domain.models import AppError, SourceContext
from insightagent.domain.semantics import GENERIC_METRICS, UNMAPPED, SemanticContract, contract_from

# Giới hạn hàm bằng allowlist và chặn các cấu trúc SQL ngoài phạm vi MVP.
FUNCTIONS = {"COUNT", "SUM", "AVG", "MIN", "MAX", "ROUND", "COALESCE", "NULLIF", "ABS", "LOWER", "UPPER", "CAST", "DATE_TRUNC", "TIMESTAMP_TRUNC", "EXTRACT", "AND", "OR", "NOT"}
BLOCKED = (exp.Subquery, exp.CTE, exp.With, exp.Window, exp.Union, exp.Except,
           exp.Intersect, exp.Into, exp.Lateral, exp.Unnest, exp.Lock, exp.Dot,
           exp.Operator, exp.TableSample)


def source_contract(context: SourceContext) -> SemanticContract | None:
    """Hợp đồng ngữ nghĩa đã ánh xạ và khớp `semantic_version` của nguồn; không có thì None.

    Workflow và policy cùng dựa vào điều kiện này: nguồn chưa ánh xạ (hoặc hợp đồng lệch phiên
    bản đã đăng ký) không được lập kế hoạch và không có metric KPI nào.
    """
    contract = contract_from(context.semantics)
    return contract if contract.mapped and contract.version == context.semantic_version else None


def _column_parts(qualified: str | None) -> tuple[str, str] | None:
    """Tách `bảng.cột` của hợp đồng; None khi hợp đồng không khai báo cột đó."""
    return tuple(qualified.split(".", 1)) if qualified else None  # type: ignore[return-value]


def _conjuncts(node) -> list:
    """Tách các conjunct AND ngoài cùng (bỏ ngoặc); vế nằm trong OR/NOT giữ nguyên một khối."""
    if isinstance(node, exp.Paren):
        return _conjuncts(node.this)
    if isinstance(node, exp.And):
        return _conjuncts(node.left) + _conjuncts(node.right)
    return [node]


def validate_sql(sql: str, context: SourceContext, metric: str = "inspect") -> str:
    """Chỉ SELECT, JOIN đẳng thức đúng FK và guard KPI theo hợp đồng ngữ nghĩa của nguồn.

    Metric KPI chỉ dùng được khi hợp đồng bật KPI (đã phê duyệt, hoặc nguồn giả lập để kiểm chứng).
    Mọi aggregate chạm cột của metric SUM bị coi là KPI dù được gắn nhãn khác. Nguồn chưa bật KPI
    không biết cột nào là tiền/số lượng đã duyệt, nên mọi SUM/AVG đều bị chặn với `METRIC_UNMAPPED`.
    """
    def reject(message: str, code: str = "QUERY_REJECTED") -> None:
        raise AppError(code, message)

    if not sql.strip() or len(sql) > MAX_SQL_CHARS:
        reject(f"SQL rỗng hoặc dài quá {MAX_SQL_CHARS} ký tự")
    try:
        statements = parse(sql, read="postgres")
    except (ParseError, RecursionError):
        reject("SQL sai cú pháp", "SQL_SYNTAX")
    if len(statements) != 1 or not isinstance(statements[0], exp.Select):
        reject("Chỉ nhận một SELECT")
    tree = statements[0]
    if any(isinstance(node, BLOCKED) for node in tree.walk()):
        reject("Cấu trúc SQL ngoài policy")
    if tree.args.get("distinct") or tree.args.get("offset"):
        reject("Chưa hỗ trợ SELECT DISTINCT/OFFSET; dùng COUNT(DISTINCT ...) khi đếm đơn")
    for node in tree.find_all(exp.Func):
        if node.sql_name() not in FUNCTIONS:
            reject("Hàm SQL ngoài allowlist")
    for node in tree.find_all(exp.DataType):
        if node.sql(dialect="postgres").upper() not in {"DATE", "TIMESTAMP", "TIMESTAMPTZ", "TEXT", "INT", "BIGINT", "DECIMAL", "BOOLEAN"}:
            reject("Kiểu CAST ngoài allowlist")
    # Resolve bảng/alias trước cột để không chấp nhận quan hệ ngoài context đã chọn.
    table_info = {table.name: table for table in context.tables}
    tables = list(tree.find_all(exp.Table))
    if not 1 <= len(tables) <= MAX_QUERY_TABLES:
        reject(f"Cần từ một đến {MAX_QUERY_TABLES} bảng")
    aliases: dict[str, str] = {}
    for table in tables:
        qualified = f"{table.db}.{table.name}"
        if (table.db in {"pg_catalog", "information_schema"} or table.db.startswith("pg_")
                or any(value for key, value in table.args.items() if key not in {"this", "db", "catalog", "alias"})
                or not isinstance(table.this, exp.Identifier) or table.catalog or qualified not in table_info
                or table.alias_or_name in aliases or qualified in aliases.values()):
            reject("Bảng không được phép hoặc alias/self-join không hợp lệ")
        aliases[table.alias_or_name] = qualified

    # Cột không ghi alias chỉ hợp lệ nếu xác định được duy nhất một bảng chứa nó.
    def column_key(column: exp.Column) -> tuple[str, str]:
        if column.is_star:
            reject("Chọn cột tường minh")
        if column.catalog:
            reject("Không truy cập catalog khác")
        qualified = f"{column.db}.{column.table}" if column.db else None
        candidates = ([qualified] if qualified in aliases.values() else []) if qualified else ([aliases[column.table]] if column.table in aliases else (
            list(aliases.values()) if not column.table else [])
        )
        matches = [name for name in candidates if column.name in {c.name for c in table_info[name].columns}]
        if len(matches) != 1:
            reject("Cột thiếu hoặc mơ hồ: " + column.name, "SQL_COLUMN")
        return matches[0], column.name

    # Alias đầu ra chỉ được bỏ qua bước resolve trong ORDER BY; cột khác vẫn phải tồn tại.
    output_aliases = {item.alias for item in tree.expressions if item.alias}
    for column in tree.find_all(exp.Column):
        if not column.table and column.name in output_aliases and column.find_ancestor(exp.Order):
            continue
        column_key(column)
    for star in tree.find_all(exp.Star):
        if not isinstance(star.parent, exp.Count):
            reject("Chỉ cho phép dấu * trong COUNT(*)")
    from_node = tree.args.get("from_")
    if not from_node or not isinstance(from_node.this, exp.Table):
        reject("FROM phải là bảng đã đăng ký")
    # Mỗi JOIN phải nối một bảng mới với phần đã duyệt qua đúng cạnh FK được công bố.
    visited = {f"{from_node.this.db}.{from_node.this.name}"}
    edges = {frozenset(((r.table, r.column), (r.target_table, r.target_column))) for r in context.relationships}
    for join in tree.args.get("joins") or []:
        if join.side not in {"", "LEFT"} or join.kind not in {"", "INNER"} or join.args.get("method"):
            reject("Chỉ hỗ trợ INNER/LEFT JOIN")
        on = join.args.get("on")
        if not isinstance(join.this, exp.Table) or not isinstance(on, exp.EQ) or not isinstance(on.left, exp.Column) or not isinstance(on.right, exp.Column):
            reject("JOIN cần một đẳng thức PK/FK")
        pair = (column_key(on.left), column_key(on.right))
        new_table = f"{join.this.db}.{join.this.name}"
        if frozenset(pair) not in edges or new_table not in {p[0] for p in pair} or not ({p[0] for p in pair} & visited):
            reject("JOIN không theo quan hệ đã xác nhận")
        visited.add(new_table)

    contract = source_contract(context) or UNMAPPED
    kpi_enabled = contract.kpi_enabled
    eligibility = _column_parts(contract.eligibility.column) if contract.eligibility else None
    currency_column = _column_parts(contract.currency_column)
    # Chỉ nhận guard bắt buộc ở các conjunct ngoài cùng, không bị OR/NOT vô hiệu hóa.
    predicates = _conjuncts(tree.args["where"].this) if tree.args.get("where") else []
    eligible = False
    currencies: set[str] = set()
    for predicate in predicates:
        if isinstance(predicate, (exp.EQ, exp.Is)):
            left, right = predicate.left, predicate.right
            if isinstance(right, exp.Column):
                left, right = right, left
            if isinstance(left, exp.Column):
                relation, column = column_key(left)
                if (eligibility and relation.endswith("." + eligibility[0]) and column == eligibility[1]
                        and isinstance(right, exp.Boolean) and right.this is True):
                    eligible = True
                if (currency_column and relation.endswith("." + currency_column[0]) and column == currency_column[1]
                        and isinstance(right, exp.Literal) and right.is_string):
                    currencies.add(right.this)
    # Guard bắt buộc không đủ: phép tổng hợp phải là chính biểu thức đầu ra,
    # không chấp nhận SUM(amount)*2, COUNT(*)+1 hoặc aggregate đặt trong HAVING.
    aggregations = list(tree.find_all(exp.AggFunc))
    aggregated = {c.name for a in aggregations for c in a.find_all(exp.Column)}
    sum_columns = {spec.column for spec in contract.metrics.values() if spec.aggregate == "sum"}
    money = bool(aggregated & {spec.column for spec in contract.metrics.values() if spec.money})
    measured = bool(aggregated & sum_columns)
    if not kpi_enabled:
        measured = measured or any(isinstance(a, (exp.Sum, exp.Avg)) for a in aggregations)
    spec = contract.metrics.get(metric)
    if metric not in GENERIC_METRICS and spec is None:
        reject("Metric chưa đăng ký", "METRIC_UNMAPPED")
    if spec or measured:
        if not kpi_enabled:
            reject("Chưa có contract KPI hỗ trợ cho nguồn", "METRIC_UNMAPPED")
        if eligibility and not eligible:
            reject(f"KPI cần WHERE {contract.eligibility.column} = TRUE", "METRIC_POLICY")
    if money and currency_column and len(currencies) != 1:
        reject("Tiền cần lọc đúng một currency", "METRIC_POLICY")
    if metric == "row_count" and measured:
        reject("Metric số dòng không được gắn nhãn cho tổng tiền/số lượng", "METRIC_POLICY")
    if spec and spec.aggregate == "sum" and not any(
            isinstance(a, exp.Sum) and isinstance(a.this, exp.Column) and a.this.name == spec.column for a in aggregations):
        reject(f"Metric {metric} phải SUM({spec.table}.{spec.column})", "METRIC_POLICY")
    if spec and spec.aggregate == "count_distinct":
        valid_count = any(isinstance(a, exp.Count) and isinstance(a.this, exp.Distinct)
                          and len(a.this.expressions) == 1 and isinstance(a.this.expressions[0], exp.Column)
                          and column_key(a.this.expressions[0])[0].endswith("." + spec.table)
                          and a.this.expressions[0].name == spec.column for a in aggregations)
        if not valid_count:
            reject(f"Metric {metric} phải COUNT(DISTINCT {spec.table}.{spec.column})", "METRIC_POLICY")
    if metric != "inspect":
        projections = [item.this if isinstance(item, exp.Alias) else item for item in tree.expressions]
        direct = [item for item in projections if isinstance(item, exp.AggFunc)]
        if len(direct) != 1 or len(aggregations) != 1 or tree.args.get("having"):
            reject("Metric cần đúng một aggregate trực tiếp, không bọc phép tính hoặc HAVING", "METRIC_POLICY")
        aggregate = direct[0]
        if spec and spec.aggregate == "sum":
            line_table = next((name for name in aliases.values() if name.endswith("." + spec.table)), "")
            if (not isinstance(aggregate, exp.Sum) or not isinstance(aggregate.this, exp.Column)
                    or column_key(aggregate.this) != (line_table, spec.column)):
                reject("Metric phải SUM trực tiếp cột ghi nhận tương ứng", "METRIC_POLICY")
            # Metric SUM chỉ JOIN từ bảng gốc (con) lên cha; đi xuống bảng con có thể nhân tiền.
            reachable = {line_table}
            changed = True
            while changed:
                changed = False
                for relation in context.relationships:
                    if relation.table in reachable and relation.target_table in aliases.values() and relation.target_table not in reachable:
                        reachable.add(relation.target_table); changed = True
            if set(aliases.values()) != reachable:
                reject("JOIN có thể nhân grain của metric ghi nhận", "METRIC_POLICY")
        if metric == "row_count":
            if len(tables) != 1 or not isinstance(aggregate, exp.Count):
                reject("Số dòng cần COUNT trên một bảng, không JOIN", "METRIC_POLICY")
            argument = aggregate.this
            if not (isinstance(argument, exp.Star) or (isinstance(argument, exp.Distinct)
                    and len(argument.expressions) == 1 and isinstance(argument.expressions[0], exp.Column))):
                reject("Đếm dòng dùng COUNT(*) hoặc COUNT(DISTINCT column)", "METRIC_POLICY")
        group = tree.args.get("group")
        dimensions = [item for item in projections if not isinstance(item, exp.AggFunc)]
        grouped = group.expressions if group else []
        if (any(not isinstance(item, exp.Column) for item in dimensions + grouped)
                or {column_key(item) for item in dimensions} != {column_key(item) for item in grouped}):
            reject("Dimension đầu ra phải khớp GROUP BY và là cột tường minh", "METRIC_POLICY")
    # Text trả về là text được thực thi: bỏ comment vì sqlglot không escape `*/` khi ghi lại,
    # và comment lồng `/* /* */ */` của PostgreSQL cho phép SQL ngoài policy lọt qua hai lượt kiểm.
    return tree.sql(dialect="postgres", comments=False)


def confirmed_context(sql: str, metric: str, contract: SemanticContract) -> dict:
    """Chỉ nhớ filter đọc từ SQL đã thực thi, không tin nhãn filter model tự khai.

    Cột filter được nhớ (`context_filter`), cột tiền tệ và cột thời gian lấy từ hợp đồng của nguồn.
    """
    filter_columns = {key.split(".", 1)[1] for key, field in contract.fields.items() if field.context_filter}
    currency_column = (_column_parts(contract.currency_column) or ("", ""))[1]
    time_column = (_column_parts(contract.time_column) or ("", ""))[1]
    tree = parse(sql, read="postgres")[0]
    result = {"metric": metric, "filters": {}, "tables": [f"{t.db}.{t.name}" for t in tree.find_all(exp.Table)],
              "period_start": None, "period_end": None, "currency": None}
    # Chỉ giữ một số filter literal và biên kỳ; chưa lưu grouping hay mọi dạng điều kiện.
    for term in _conjuncts(tree.args["where"].this) if tree.args.get("where") else []:
        if not isinstance(term, (exp.EQ, exp.GTE, exp.LT)) or not isinstance(term.left, exp.Column):
            continue
        value = term.right.this if isinstance(term.right, exp.Cast) else term.right
        if not isinstance(value, exp.Literal):
            continue
        column = term.left.name
        if column in filter_columns and isinstance(term, exp.EQ):
            result["filters"][column] = value.this
        elif currency_column and column == currency_column and isinstance(term, exp.EQ):
            result["currency"] = value.this
        elif time_column and column == time_column:
            if isinstance(term, exp.GTE): result["period_start"] = value.this
            if isinstance(term, exp.LT): result["period_end"] = value.this
    return result
