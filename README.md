# propensity-lab

A lightweight, local-first sandbox for **raw synthetic marketing & commerce event data**, written to both **Delta Lake** and **Apache Iceberg** and queryable directly with **DuckDB** — zero Spark, JVM, or cloud infrastructure required.

Use it to:
- Explore **Parquet vs. Delta Lake vs. Apache Iceberg** table mechanics locally (transaction logs, snapshots, updates/appends, time travel).
- Practice analytics engineering, semantic modeling (dbt / DuckDB / MetricFlow), and multilabel next-product propensity framing starting strictly from **low-granularity raw tables** — see [`BUSINESS_BRIEF.md`](BUSINESS_BRIEF.md).

---

## Quickstart

Requires [`uv`](https://docs.astral.sh/uv/) (Python 3.12 is pinned in `.python-version`).

```bash
# 1. Install dependencies
uv sync

# 2. Generate the raw dataset in both Delta Lake and Apache Iceberg formats
uv run propensity-lab generate

# 3. Inspect table metadata, _delta_log commits, and Iceberg snapshots
uv run propensity-lab inspect --table customers

# 4. Query raw table row counts directly via DuckDB
uv run propensity-lab query --format delta
uv run propensity-lab query --format iceberg
```

### Generator Options

```bash
# Deterministic seed & scale presets (small=1,000 customers, medium=5,000, large=20,000)
uv run propensity-lab generate --seed 42 --scale small --format both

# Explicit overrides
uv run propensity-lab generate --seed 7 --customers 2500 --months 12 --format delta
```

Generated files live under `data/` (gitignored):
- `data/delta/<table>/` — local Delta Lake tables (`deltalake` / `delta-rs`)
- `data/iceberg/catalog.db` + `data/iceberg/warehouse/` — local Apache Iceberg SQLite catalog (`pyiceberg`)

---

## Raw Dataset Overview

All seven tables are clean, temporally coherent, and strictly **raw** — no precomputed feature snapshots, ML target/label columns, or metric aggregates.

| Table | Grain (1 row per...) | Key Columns |
| :--- | :--- | :--- |
| `customers` | Customer | `customer_id`, `signup_date`, `region`, `segment`, `acquisition_channel`, `age_band`, `email_opt_in` |
| `products` | Catalog product | `product_id`, `product_name`, `category`, `subcategory`, `unit_price_usd`, `price_tier`, `launch_date` |
| `campaigns` | Marketing campaign | `campaign_id`, `campaign_name`, `channel`, `target_product_id` (nullable), `offer_type`, `discount_pct`, `start_date`, `end_date`, `cost_per_send_usd`, `budget_usd` |
| `campaign_events` | Raw campaign touchpoint | `event_id`, `event_ts`, `customer_id`, `campaign_id`, `channel`, `product_id` (nullable), `event_type` |
| `web_app_events` | Raw web/app event | `event_id`, `event_ts`, `session_id`, `customer_id`, `campaign_id` (nullable), `channel`, `event_type`, `product_id` (nullable) |
| `orders` | Order header | `order_id`, `customer_id`, `order_ts`, `channel`, `campaign_id` (nullable), `promo_code`, `order_total_usd`, `currency`, `status` |
| `order_items` | Order line item | `order_item_id`, `order_id`, `line_number`, `product_id`, `quantity`, `unit_price_usd`, `discount_usd`, `line_total_usd` |

See [`docs/data_dictionary.md`](docs/data_dictionary.md) for full column types, nullability, and temporal coherence guarantees.

---

## Delta Lake vs. Apache Iceberg Walkthrough

Run the built-in CLI walkthroughs (or standalone scripts under `examples/`) to see how both table formats handle updates, appends, metadata, and time travel on the same raw tables:

```bash
# Delta Lake: update a customer segment + append a late order + time travel v0 vs v1
uv run propensity-lab demo-delta

# Apache Iceberg: overwrite customers + append a late order + time travel by snapshot_id
uv run propensity-lab demo-iceberg

# Standalone runnable scripts
uv run python examples/delta_time_travel.py
uv run python examples/iceberg_time_travel.py
```

Key differences at a glance (full guide in [`docs/delta_vs_iceberg.md`](docs/delta_vs_iceberg.md)):
- **Delta Lake** tracks state in sequential JSON commit logs inside `_delta_log/` right next to the Parquet files, making path-based local tables effortless (`delta_scan('data/delta/orders')`).
- **Apache Iceberg** uses a catalog (`data/iceberg/catalog.db` locally) to atomically swap pointers to immutable `metadata.json` -> manifest list -> manifest trees, decoupling logical table state from directory listing.

---

## DuckDB Local Entry Points

DuckDB reads both generated formats natively via its `delta` and `iceberg` extensions:

```bash
# List raw table row counts from Delta or Iceberg
uv run propensity-lab query --format delta
uv run propensity-lab query --format iceberg

# Run an ad-hoc raw SQL inspection query
uv run propensity-lab query --format delta \
  --sql "SELECT order_id, COUNT(*) AS lines FROM order_items GROUP BY 1 LIMIT 5"
```

You can also run [`examples/duckdb_queries.sql`](examples/duckdb_queries.sql) directly in the DuckDB CLI:

```bash
duckdb < examples/duckdb_queries.sql
```

> **Note on DuckDB + local Iceberg:** Without an external Iceberg REST catalog attached, DuckDB's `iceberg_scan()` takes the path to the table's current `metadata.json` file. `propensity-lab query --format iceberg` resolves that path automatically from `data/iceberg/catalog.db`.

---

## Optional: Importing into Databricks Free Edition

If you want to explore the same raw tables as managed Delta tables in your personal **Databricks Free Edition** workspace (no cloud resources are modified by this repo):

1. Generate the dataset locally:
   ```bash
   uv run propensity-lab generate --format delta --scale small
   ```
2. In Databricks Free Edition, create a Unity Catalog schema and a Volume (for example `workspace.propensity_raw` and `/Volumes/workspace/propensity_raw/landing/`).
3. Upload the `.parquet` data files from each `data/delta/<table>/` folder into `/Volumes/workspace/propensity_raw/landing/<table>/` via the Databricks Catalog UI (**Add data** -> **Upload files to a Volume**).
4. Materialize managed Delta tables in a Databricks SQL Editor or notebook:
   ```sql
   CREATE SCHEMA IF NOT EXISTS workspace.propensity_raw;

   CREATE OR REPLACE TABLE workspace.propensity_raw.customers AS
   SELECT * FROM read_files('/Volumes/workspace/propensity_raw/landing/customers/*.parquet', format => 'parquet');

   CREATE OR REPLACE TABLE workspace.propensity_raw.products AS
   SELECT * FROM read_files('/Volumes/workspace/propensity_raw/landing/products/*.parquet', format => 'parquet');

   CREATE OR REPLACE TABLE workspace.propensity_raw.campaigns AS
   SELECT * FROM read_files('/Volumes/workspace/propensity_raw/landing/campaigns/*.parquet', format => 'parquet');

   CREATE OR REPLACE TABLE workspace.propensity_raw.campaign_events AS
   SELECT * FROM read_files('/Volumes/workspace/propensity_raw/landing/campaign_events/*.parquet', format => 'parquet');

   CREATE OR REPLACE TABLE workspace.propensity_raw.web_app_events AS
   SELECT * FROM read_files('/Volumes/workspace/propensity_raw/landing/web_app_events/*.parquet', format => 'parquet');

   CREATE OR REPLACE TABLE workspace.propensity_raw.orders AS
   SELECT * FROM read_files('/Volumes/workspace/propensity_raw/landing/orders/*.parquet', format => 'parquet');

   CREATE OR REPLACE TABLE workspace.propensity_raw.order_items AS
   SELECT * FROM read_files('/Volumes/workspace/propensity_raw/landing/order_items/*.parquet', format => 'parquet');
   ```

---

## Where to Go Next

- Start with [`BUSINESS_BRIEF.md`](BUSINESS_BRIEF.md) for the fictional stakeholder brief (commercial reporting, grain/fan-out traps, campaign efficiency, and multilabel propensity framing).
- Follow [`CURRICULUM.md`](CURRICULUM.md) for the **8-exercise progressive hands-on track** — from raw Delta/Iceberg/DuckDB exploration through dbt Core, open-source MetricFlow, Databricks Free Edition Metric Views, deep Unity Catalog governance, and Unity Catalog Model Registry.

## Development & Tests

```bash
uv run pytest
```
