"""Schema giả lập cho test policy/workflow, không kết nối database thật."""
from insightagent.database.postgres.demo import SOURCE_ID, semantic_contract
from insightagent.domain.models import SourceContext, TableInfo, ColumnInfo, RelationInfo


# Dựng đủ tên cột và FK để kiểm policy/workflow; kiểu text đơn giản hóa này
# không thay thế kiểm chứng kiểu dữ liệu hoặc quyền trên PostgreSQL thật.
def context():
    columns = {"customers": ["id", "name", "region"], "products": ["id", "name", "category"],
               "orders": ["id", "customer_id", "status", "eligible"],
               "order_lines": ["id", "order_id", "product_id", "recorded_at", "quantity", "net_amount", "currency"]}
    relationships = [("orders", "customer_id", "customers"), ("order_lines", "order_id", "orders"), ("order_lines", "product_id", "products")]
    return SourceContext(source_id=SOURCE_ID, schema_revision="a"*64, semantic_version="retail-demo-v1", semantics=semantic_contract(),
        tables=[TableInfo(name="retail."+name, columns=[ColumnInfo(name=c, data_type="text", nullable=False) for c in cols], primary_key=["id"]) for name, cols in columns.items()],
        relationships=[RelationInfo(table="retail."+a, column=b, target_table="retail."+c, target_column="id") for a,b,c in relationships])


# SQL chuẩn cho fake/test: giữ eligibility và một currency, không suy tiền từ quantity.
REVENUE_SQL = "SELECT SUM(l.net_amount) AS value FROM retail.order_lines l JOIN retail.orders o ON l.order_id=o.id WHERE o.eligible=TRUE AND l.currency='GBP'"
