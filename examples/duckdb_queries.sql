-- Beginner DuckDB entry points for inspecting local raw Delta Lake tables.
-- Run after generating data (`uv run propensity-lab generate`):
--   duckdb < examples/duckdb_queries.sql
-- Or via Python:
--   uv run propensity-lab query --format delta --sql "SELECT * FROM products LIMIT 5"

INSTALL delta;
LOAD delta;

-- Register local Delta tables as views
CREATE OR REPLACE VIEW customers       AS SELECT * FROM delta_scan('data/delta/customers');
CREATE OR REPLACE VIEW products        AS SELECT * FROM delta_scan('data/delta/products');
CREATE OR REPLACE VIEW campaigns       AS SELECT * FROM delta_scan('data/delta/campaigns');
CREATE OR REPLACE VIEW campaign_events AS SELECT * FROM delta_scan('data/delta/campaign_events');
CREATE OR REPLACE VIEW web_app_events  AS SELECT * FROM delta_scan('data/delta/web_app_events');
CREATE OR REPLACE VIEW orders          AS SELECT * FROM delta_scan('data/delta/orders');
CREATE OR REPLACE VIEW order_items     AS SELECT * FROM delta_scan('data/delta/order_items');

-- 1. Inspect raw table row counts
SELECT 'customers'       AS table_name, COUNT(*) AS row_count FROM customers
UNION ALL
SELECT 'products',        COUNT(*) FROM products
UNION ALL
SELECT 'campaigns',       COUNT(*) FROM campaigns
UNION ALL
SELECT 'campaign_events', COUNT(*) FROM campaign_events
UNION ALL
SELECT 'web_app_events',  COUNT(*) FROM web_app_events
UNION ALL
SELECT 'orders',          COUNT(*) FROM orders
UNION ALL
SELECT 'order_items',     COUNT(*) FROM order_items;

-- 2. Preview schemas and sample rows
SELECT * FROM customers LIMIT 5;
SELECT * FROM products ORDER BY product_id LIMIT 10;
SELECT * FROM campaigns ORDER BY start_date LIMIT 5;
SELECT * FROM campaign_events ORDER BY event_ts LIMIT 5;
SELECT * FROM web_app_events ORDER BY event_ts LIMIT 5;

-- 3. Inspect a multi-item order header alongside its line items
SELECT
    o.order_id,
    o.customer_id,
    o.order_ts,
    o.campaign_id,
    o.status,
    o.order_total_usd,
    oi.line_number,
    oi.product_id,
    oi.quantity,
    oi.line_total_usd
FROM orders o
JOIN order_items oi ON o.order_id = oi.order_id
WHERE o.order_id IN (
    SELECT order_id
    FROM order_items
    GROUP BY order_id
    HAVING COUNT(*) > 1
    LIMIT 3
)
ORDER BY o.order_id, oi.line_number;
