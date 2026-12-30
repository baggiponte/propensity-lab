"""PyArrow schemas and table metadata for the raw marketing & commerce event dataset."""

from __future__ import annotations

import pyarrow as pa

TABLE_ORDER: tuple[str, ...] = (
    "customers",
    "products",
    "campaigns",
    "campaign_events",
    "web_app_events",
    "orders",
    "order_items",
)

SCHEMAS: dict[str, pa.Schema] = {
    "customers": pa.schema(
        [
            pa.field("customer_id", pa.string()),
            pa.field("signup_date", pa.date32()),
            pa.field("region", pa.string()),
            pa.field("segment", pa.string()),
            pa.field("acquisition_channel", pa.string()),
            pa.field("age_band", pa.string()),
            pa.field("email_opt_in", pa.bool_()),
        ]
    ),
    "products": pa.schema(
        [
            pa.field("product_id", pa.string()),
            pa.field("product_name", pa.string()),
            pa.field("category", pa.string()),
            pa.field("subcategory", pa.string()),
            pa.field("unit_price_usd", pa.float64()),
            pa.field("price_tier", pa.string()),
            pa.field("launch_date", pa.date32()),
        ]
    ),
    "campaigns": pa.schema(
        [
            pa.field("campaign_id", pa.string()),
            pa.field("campaign_name", pa.string()),
            pa.field("channel", pa.string()),
            pa.field("target_product_id", pa.string()),
            pa.field("offer_type", pa.string()),
            pa.field("discount_pct", pa.float64()),
            pa.field("start_date", pa.date32()),
            pa.field("end_date", pa.date32()),
            pa.field("cost_per_send_usd", pa.float64()),
            pa.field("budget_usd", pa.float64()),
        ]
    ),
    "campaign_events": pa.schema(
        [
            pa.field("event_id", pa.string()),
            pa.field("event_ts", pa.timestamp("us", tz="UTC")),
            pa.field("customer_id", pa.string()),
            pa.field("campaign_id", pa.string()),
            pa.field("channel", pa.string()),
            pa.field("product_id", pa.string()),
            pa.field("event_type", pa.string()),
        ]
    ),
    "web_app_events": pa.schema(
        [
            pa.field("event_id", pa.string()),
            pa.field("event_ts", pa.timestamp("us", tz="UTC")),
            pa.field("session_id", pa.string()),
            pa.field("customer_id", pa.string()),
            pa.field("campaign_id", pa.string()),
            pa.field("channel", pa.string()),
            pa.field("event_type", pa.string()),
            pa.field("product_id", pa.string()),
        ]
    ),
    "orders": pa.schema(
        [
            pa.field("order_id", pa.string()),
            pa.field("customer_id", pa.string()),
            pa.field("order_ts", pa.timestamp("us", tz="UTC")),
            pa.field("channel", pa.string()),
            pa.field("campaign_id", pa.string()),
            pa.field("promo_code", pa.string()),
            pa.field("order_total_usd", pa.float64()),
            pa.field("currency", pa.string()),
            pa.field("status", pa.string()),
        ]
    ),
    "order_items": pa.schema(
        [
            pa.field("order_item_id", pa.string()),
            pa.field("order_id", pa.string()),
            pa.field("line_number", pa.int32()),
            pa.field("product_id", pa.string()),
            pa.field("quantity", pa.int32()),
            pa.field("unit_price_usd", pa.float64()),
            pa.field("discount_usd", pa.float64()),
            pa.field("line_total_usd", pa.float64()),
        ]
    ),
}
