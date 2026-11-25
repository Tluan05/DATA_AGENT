"""Spec nạp bộ dữ liệu Olist (Brazilian E-Commerce, Kaggle) vào warehouse.

SHA-256 ghim theo bản file đã kiểm chứng ngày 25/11/2026 trong `data/olist/`; file khác bản này bị
từ chối thay vì nạp âm thầm. Bản dữ liệu mới phải cập nhật spec (hash, header, luật chất lượng) có
review, giống quy tắc ghim SHA-256 của semantic mapping.

Quyết định kiểu dữ liệu (theo khảo sát chất lượng trong kế hoạch hợp nhất database):
- Mã bưu chính là `text` để giữ số 0 đầu; mã định danh là `text`.
- Thời gian là `timestamp` không múi giờ: file ghi giờ địa phương Brazil, không kèm offset; không
  tự gán UTC.
- Tiền `numeric(12,2)`, đơn vị BRL theo nguồn; không quy đổi.
- `geolocation` (1 triệu dòng, tọa độ trùng theo mã bưu chính) chỉ nằm ở raw, chưa dựng bảng đích.
- Hai ngành hàng thiếu bản dịch: quan hệ products → product_categories không ép ràng buộc, chỉ đo.
- `review_id` không duy nhất: khóa chính bảng đánh giá là (review_id, order_id).
"""
from insightagent.database.warehouse.spec import (Column, DatasetSpec, DomainCheck, ForeignKey, SourceFile,
                                                  TableSpec)

ORDER_STATUSES = ("approved", "canceled", "created", "delivered", "invoiced", "processing", "shipped", "unavailable")
PAYMENT_TYPES = ("boleto", "credit_card", "debit_card", "not_defined", "voucher")
MONEY = "numeric(12,2)"


def _required(*names: str, type: str = "text") -> tuple[Column, ...]:
    return tuple(Column(name, type, nullable=False) for name in names)


OLIST = DatasetSpec(
    name="olist",
    raw_schema="raw_olist",
    target_schema="olist",
    files=(
        SourceFile("olist_customers_dataset.csv", "983a422239e1712ded753b3bf9ecf47dc73f144d306029dcfa99e70a226883d2",
                   "customers", ("customer_id", "customer_unique_id", "customer_zip_code_prefix", "customer_city",
                                 "customer_state")),
        SourceFile("olist_geolocation_dataset.csv", "b514f6fc991b9566aeba02aa5d67e2c3630f034b60a0e05aa0d082a3b66d88d6",
                   "geolocation", ("geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng",
                                   "geolocation_city", "geolocation_state")),
        SourceFile("olist_order_items_dataset.csv", "0bc4d068c4fe38cbb01bd90e8746e3c613fe7b4baef75fab7b0e329701c3e279",
                   "order_items", ("order_id", "order_item_id", "product_id", "seller_id", "shipping_limit_date",
                                   "price", "freight_value")),
        SourceFile("olist_order_payments_dataset.csv", "4f713964f2815dbbaa40b9488268c55aac3627bfce5aa96cf58d1f3616de3cc0",
                   "order_payments", ("order_id", "payment_sequential", "payment_type", "payment_installments",
                                      "payment_value")),
        SourceFile("olist_order_reviews_dataset.csv", "012b61c7593e34f51fa614efdf802b9c7056ce6aae5307ddb93236e7cfc797d7",
                   "order_reviews", ("review_id", "order_id", "review_score", "review_comment_title",
                                     "review_comment_message", "review_creation_date", "review_answer_timestamp")),
        SourceFile("olist_orders_dataset.csv", "8df58ef3d2d7e9944010f7beecd9b75367f5588ec6e3c91cec19ae3345ef9ecf",
                   "orders", ("order_id", "customer_id", "order_status", "order_purchase_timestamp", "order_approved_at",
                              "order_delivered_carrier_date", "order_delivered_customer_date",
                              "order_estimated_delivery_date")),
        SourceFile("olist_products_dataset.csv", "3e6569628a17fbc75fd206ee357b59e20364b9afa90f5b6cd5b4d624c58aa9cc",
                   "products", ("product_id", "product_category_name", "product_name_lenght",
                                "product_description_lenght", "product_photos_qty", "product_weight_g",
                                "product_length_cm", "product_height_cm", "product_width_cm")),
        SourceFile("olist_sellers_dataset.csv", "1f643d2b950373b85735e7794b20986f528d7a000432e7c6f9bcbb44d0846a0e",
                   "sellers", ("seller_id", "seller_zip_code_prefix", "seller_city", "seller_state")),
        SourceFile("product_category_name_translation.csv",
                   "a81f0d1f27b27e7293f761bc79e3ce8f348ee39c4b3ed3e49bde38f478586278",
                   "category_translation", ("product_category_name", "product_category_name_english")),
    ),
    tables=(
        TableSpec("customers", "customers",
                  _required("customer_id", "customer_unique_id", "customer_zip_code_prefix", "customer_city",
                            "customer_state"),
                  ("customer_id",)),
        TableSpec("sellers", "sellers",
                  _required("seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"), ("seller_id",)),
        TableSpec("product_categories", "category_translation",
                  _required("product_category_name", "product_category_name_english"), ("product_category_name",)),
        TableSpec("products", "products",
                  (Column("product_id", nullable=False), Column("product_category_name"),
                   *(Column(name, "integer") for name in ("product_name_lenght", "product_description_lenght",
                                                          "product_photos_qty", "product_weight_g", "product_length_cm",
                                                          "product_height_cm", "product_width_cm"))),
                  ("product_id",),
                  (ForeignKey("product_category_name", "product_categories", "product_category_name", enforced=False),),
                  tuple(DomainCheck(name, minimum=0) for name in ("product_photos_qty", "product_weight_g"))),
        TableSpec("orders", "orders",
                  (*_required("order_id", "customer_id", "order_status"),
                   Column("order_purchase_timestamp", "timestamp", nullable=False),
                   Column("order_approved_at", "timestamp"), Column("order_delivered_carrier_date", "timestamp"),
                   Column("order_delivered_customer_date", "timestamp"),
                   Column("order_estimated_delivery_date", "timestamp", nullable=False)),
                  ("order_id",),
                  (ForeignKey("customer_id", "customers", "customer_id"),),
                  (DomainCheck("order_status", allowed=ORDER_STATUSES),)),
        TableSpec("order_items", "order_items",
                  (Column("order_id", nullable=False), Column("order_item_id", "integer", nullable=False),
                   *_required("product_id", "seller_id"), Column("shipping_limit_date", "timestamp", nullable=False),
                   Column("price", MONEY, nullable=False), Column("freight_value", MONEY, nullable=False)),
                  ("order_id", "order_item_id"),
                  (ForeignKey("order_id", "orders", "order_id"), ForeignKey("product_id", "products", "product_id"),
                   ForeignKey("seller_id", "sellers", "seller_id")),
                  (DomainCheck("order_item_id", minimum=1), DomainCheck("price", minimum=0),
                   DomainCheck("freight_value", minimum=0))),
        TableSpec("order_payments", "order_payments",
                  (Column("order_id", nullable=False), Column("payment_sequential", "integer", nullable=False),
                   Column("payment_type", nullable=False), Column("payment_installments", "integer", nullable=False),
                   Column("payment_value", MONEY, nullable=False)),
                  ("order_id", "payment_sequential"),
                  (ForeignKey("order_id", "orders", "order_id"),),
                  (DomainCheck("payment_type", allowed=PAYMENT_TYPES, severity="warning"),
                   DomainCheck("payment_installments", minimum=0), DomainCheck("payment_value", minimum=0))),
        TableSpec("order_reviews", "order_reviews",
                  (*_required("review_id", "order_id"), Column("review_score", "smallint", nullable=False),
                   Column("review_comment_title"), Column("review_comment_message"),
                   Column("review_creation_date", "timestamp", nullable=False),
                   Column("review_answer_timestamp", "timestamp", nullable=False)),
                  ("review_id", "order_id"),
                  (ForeignKey("order_id", "orders", "order_id"),),
                  (DomainCheck("review_score", minimum=1, maximum=5),)),
    ),
)

# Bộ dữ liệu CLI biết nạp; thêm bộ mới bằng một spec có review, không đoán từ tên file.
DATASETS = {OLIST.name: OLIST}
