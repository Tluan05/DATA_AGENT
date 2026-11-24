"""Policy SQL DuckDB thuần; không mở database hoặc ghi evidence."""
import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError
from insightagent.domain.errors import QueryRejected


ALLOWED_FUNCTIONS = {
    "COUNT", "SUM", "AVG", "MIN", "MAX", "ROUND", "TRY_CAST", "CAST",
    "COALESCE", "LOWER", "UPPER", "SUBSTRING", "ABS", "NULLIF",
    "AND", "OR", "NOT",
}
BLOCKED_NODES = (
    exp.Join, exp.Subquery, exp.CTE, exp.With, exp.Union, exp.Except,
    exp.Intersect, exp.Window, exp.Lateral, exp.Unnest, exp.Into,
)


# Phân tích SQL thành AST và chỉ nhận một SELECT trên bảng records của dataset.
# Chặn JOIN, CTE, truy vấn con, bảng khác và hàm không có trong danh sách cho phép.
# Trả SQL chuẩn hóa theo DuckDB hoặc báo QueryRejected trước khi thực thi.
def validate_select(sql: str) -> str:
    if not sql.strip() or len(sql) > 4000:
        raise QueryRejected("SQL rỗng hoặc quá 4000 ký tự.")
    try:
        statements = sqlglot.parse(sql, read="duckdb")
    except (ParseError, RecursionError) as exc:
        raise QueryRejected("SQL không phân tích được.") from exc
    if len(statements) != 1 or not isinstance(statements[0], exp.Select):
        raise QueryRejected("Chỉ nhận một câu SELECT.")
    tree = statements[0]
    if any(isinstance(node, BLOCKED_NODES) for node in tree.walk()):
        raise QueryRejected("V1 chưa cho phép JOIN, subquery, CTE hoặc window.")
    if sum(isinstance(node, exp.Select) for node in tree.walk()) != 1:
        raise QueryRejected("Chỉ nhận một SELECT đơn.")
    tables = list(tree.find_all(exp.Table))
    if len(tables) != 1 or tables[0].name.lower() != "records" or tables[0].db or tables[0].catalog:
        raise QueryRejected("Chỉ được truy vấn bảng records của dataset này.")
    for node in tree.walk():
        if isinstance(node, exp.Func) and node.sql_name().upper() not in ALLOWED_FUNCTIONS:
            raise QueryRejected(f"Hàm SQL chưa được phép: {node.sql_name()}.")
        if isinstance(node, exp.Column) and node.table and node.table.lower() != "records":
            raise QueryRejected("Không được tham chiếu bảng khác.")
    # Worker chạy chính text này, nên bỏ comment: sqlglot ghi lại comment mà không escape
    # `*/`, khiến `-- x */ UNION ...` sống lại thành SQL thật sau khi AST đã được kiểm.
    return tree.sql(dialect="duckdb", comments=False)


