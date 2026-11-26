"""Schema giả lập cho test policy/workflow, không kết nối database thật."""
from insightagent.database.postgres.demo import semantic_contract
from insightagent.domain.models import SourceContext, TableInfo, ColumnInfo, RelationInfo

# UUID cố định của nguồn demo trong test (instance thật do demo_database.py tạo UUID riêng).
SOURCE_ID = "d7bb3bda-f3f1-4e8d-9a7b-587b523315bf"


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


def olist_context(version: str = "olist-v2"):
    """Context nguồn Olist dựng từ spec warehouse (tên bảng/cột/khóa) và hợp đồng Olist, không cần DB.

    Mặc định là hợp đồng hiện hành; truyền "olist-v1" để kiểm bản cũ vẫn đóng gói cho cấu hình đã ghim SHA.
    """
    from insightagent.database.warehouse.olist import OLIST
    from insightagent.semantic import load_contract
    tables = [TableInfo(name="olist." + table.name, primary_key=list(table.primary_key),
                        columns=[ColumnInfo(name=column.name, data_type=column.type, nullable=column.nullable)
                                 for column in table.columns]) for table in OLIST.tables]
    relationships = [RelationInfo(table="olist." + table.name, column=relation.column, target_table="olist." + relation.target_table,
                                  target_column=relation.target_column)
                     for table in OLIST.tables for relation in table.foreign_keys if relation.enforced]
    return SourceContext(source_id="5f0c1d2e-0000-4000-8000-0000000000aa", schema_revision="c" * 64,
                         semantic_version=version, semantics=load_contract(version),
                         tables=tables, relationships=relationships)
