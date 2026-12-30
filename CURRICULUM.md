# Learning Curriculum — From Raw Events to Unified Unity Catalog Governance

This curriculum is an **8-exercise progressive hands-on track** built around the raw synthetic marketing and commerce tables in `propensity-lab`. Its end goal is to build deep, practical intuition for **Unity Catalog** and how it unifies the **data, semantics, and model governance surface** — starting from local open-source tools (Delta Lake, Apache Iceberg, DuckDB, dbt Core, open-source MetricFlow) and progressing into **Databricks Free Edition**.

> **How to use this curriculum**
> - Every exercise builds on [`BUSINESS_BRIEF.md`](BUSINESS_BRIEF.md) and [`docs/data_dictionary.md`](docs/data_dictionary.md).
> - Code snippets below cover **neutral tooling setup only** (CLI commands, config skeletons, syntax pointers). There are **no metric formulas, dbt model solutions, or answers** to the marketing business questions — reasoning through grain, definitions, and modeling trade-offs is the point of the track.

---

## Exercise 1 — Business Requirements, Entities & Grains

### Prerequisites
- Read [`BUSINESS_BRIEF.md`](BUSINESS_BRIEF.md) and [`docs/data_dictionary.md`](docs/data_dictionary.md).

### Business Question / Goal
Decompose the stakeholder requests in `BUSINESS_BRIEF.md` against the seven raw tables (`customers`, `products`, `campaigns`, `campaign_events`, `web_app_events`, `orders`, `order_items`) before writing any transformation code.

### Concrete Learner Deliverable
Write a short design note (e.g., `notes/01_entities_and_grains.md`) containing:
1. An **entity-relationship map** listing each raw table's grain, primary key, foreign keys, and nullable join columns.
2. A **fan-out / double-counting risk table** identifying at least three dangerous joins (for example, joining `orders` directly to `order_items` or `campaign_events`) and what breaks if you aggregate naively after them.
3. A **decision log** listing the open business ambiguities you will need to resolve (e.g., order `status` handling, organic vs. campaign-referred attribution, brand campaigns with `target_product_id IS NULL`).
4. A **propensity framing sketch** proposing an observation cutoff date, a target horizon, and how you will avoid temporal leakage and handle low-prevalence long-tail products.

### Checks of Understanding
- Can you state the exact grain of all seven raw tables from memory without conflating `orders` and `order_items`?
- Can you explain why joining `orders` to `campaign_events` on `customer_id` or `campaign_id` can multiply order totals?
- Why is `monthly_feature_snapshots` intentionally absent from the raw layer, and what leakage occurs if features are built without a point-in-time cutoff?

### Official References
- [dbt Best Practices — How We Structure Our dbt Projects](https://docs.getdbt.com/best-practices/how-we-structure/1-guide-overview)
- [Dimensional Modeling Techniques (Kimball Group)](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/)

---

## Exercise 2 — Explore Raw Delta Lake, Apache Iceberg & DuckDB Locally

### Prerequisites
- `uv` installed locally.
- Completed Exercise 1.

### Business Question / Goal
Understand how modern lakehouse table formats (**Delta Lake** and **Apache Iceberg**) sit on top of Parquet files, how they handle updates, appends, and time travel, and how **DuckDB** queries them directly on local storage.

### Concrete Learner Deliverable
1. Generate the dataset in both formats and inspect the on-disk directory layout (`data/delta/` vs. `data/iceberg/`):
   ```bash
   uv sync
   uv run propensity-lab generate --seed 42 --scale small --format both
   uv run propensity-lab inspect --table customers
   ```
2. Run both mutation + time-travel walkthroughs and inspect the resulting `_delta_log/*.json` commit files and Iceberg `metadata/*.metadata.json` files:
   ```bash
   uv run propensity-lab demo-delta
   uv run propensity-lab demo-iceberg
   ```
3. Run raw inspection queries via DuckDB against both formats:
   ```bash
   uv run propensity-lab query --format delta
   uv run propensity-lab query --format iceberg
   duckdb < examples/duckdb_queries.sql
   ```
4. Write a short comparison note summarizing how Delta and Iceberg differed on disk during your update and append operations.

### Checks of Understanding
- After updating one customer row in Delta, why are there now two Parquet files in `data/delta/customers/` even though only one is active in the latest version?
- In Iceberg, what role does `data/iceberg/catalog.db` play compared to `data/delta/<table>/_delta_log/`?
- Why can DuckDB read a local Delta table from a directory path (`delta_scan('data/delta/orders')`), while local file-based `iceberg_scan()` needs the current `metadata.json` path when no REST catalog is attached?

### Official References
- [Delta Lake Transaction Log Protocol](https://github.com/delta-io/delta/blob/master/PROTOCOL.md)
- [delta-rs (`deltalake`) Python Documentation](https://delta-io.github.io/delta-rs/)
- [Apache Iceberg Table Spec](https://iceberg.apache.org/spec/)
- [PyIceberg Documentation](https://py.iceberg.apache.org/)
- [DuckDB Delta Extension](https://duckdb.org/docs/stable/core_extensions/delta)
- [DuckDB Iceberg Extension](https://duckdb.org/docs/stable/core_extensions/iceberg/overview)

---

## Exercise 3 — dbt Core (`dbt-duckdb`): Sources, `ref()`, DAG, Compiled SQL & Basic Tests

### Prerequisites
- Completed Exercises 1–2 with generated local Delta tables under `data/delta/`.

### Business Question / Goal
Build a clean, layered local **dbt Core** project on top of the raw Delta tables using `dbt-duckdb` so every downstream query reads from tested, grain-explicit models rather than raw files.

### Concrete Learner Deliverable
Create a separate local dbt project (for example in `dbt_local/` or your own scratch repo) using `dbt-core` + `dbt-duckdb`:
1. Configure a neutral `profiles.yml` with the DuckDB `delta` extension enabled:
   ```yaml
   propensity_local:
     target: dev
     outputs:
       dev:
         type: duckdb
         path: local_warehouse.duckdb
         extensions:
           - delta
   ```
2. Declare all seven raw Delta tables as dbt `sources` (using `delta_scan(...)` external locations or a raw schema view layer).
3. Build your own **staging (`stg_`)**, **intermediate (`int_`)**, and **mart (`dim_` / `fct_`)** layers reflecting the entities and grains you designed in Exercise 1.
4. Run `dbt compile`, `dbt run`, `dbt test`, and `dbt docs generate` (inspect `target/compiled/` SQL and the lineage DAG).
5. Add schema tests (`not_null`, `unique`, `relationships`, `accepted_values`) on keys and foreign keys.

### Checks of Understanding
- Can you trace any mart column back through `target/compiled/` SQL and the dbt lineage graph to its raw `source()`?
- What is the difference between `source()` and `ref()`, and how does dbt use them to build execution order?
- Did your tests verify the uniqueness of composite grains (such as `(order_id, line_number)` in `order_items`) as well as single-column PKs?

### Official References
- [dbt Core Documentation](https://docs.getdbt.com/docs/introduction)
- [dbt Sources](https://docs.getdbt.com/docs/build/sources)
- [dbt Data Tests](https://docs.getdbt.com/docs/build/data-tests)
- [`dbt-duckdb` Adapter Repository & Configuration](https://github.com/duckdb/dbt-duckdb)

---

## Exercise 4 — Plain SQL Business Metric Queries, Grain Comparison & Ambiguity

### Prerequisites
- Completed Exercise 3 (working local dbt marts in DuckDB).

### Business Question / Goal
Answer the stakeholder questions in [`BUSINESS_BRIEF.md`](BUSINESS_BRIEF.md) using **plain SQL** against your DuckDB marts, explicitly comparing results across grains and exposing places where reasonable analysts could disagree.

### Concrete Learner Deliverable
Write a set of standalone SQL scripts (e.g., `sql/04_*.sql`) answering the four areas of `BUSINESS_BRIEF.md` and accompany them with a short memo documenting:
1. At least two **grain-comparison experiments** (for example, comparing a metric computed at order grain vs. line-item grain, or customer grain vs. event grain) showing how naive joins distort results.
2. Every **semantic ambiguity** you had to decide (e.g., cancelled/returned orders, multi-touch campaign credit, brand campaigns without a `target_product_id`, repeat buyers vs. first-time buyers).
3. A **baseline results table** (your own numbers from plain SQL) to serve as the reconciliation benchmark for Exercise 5.

### Checks of Understanding
- If two stakeholders ask for the same high-level KPI sliced by different dimensions (e.g., by `region` vs. by `product.category`), do your queries stay consistent without double counting?
- Can you point to a specific SQL join in your experiment that *would* cause fan-out if written carelessly, and show how your query avoids it?
- Are your assumptions about `orders.status` and organic (`campaign_id IS NULL`) rows written down explicitly rather than hidden inside `WHERE` clauses?

### Official References
- [DuckDB SQL Reference](https://duckdb.org/docs/stable/sql/introduction)

---

## Exercise 5 — Open-Source Local MetricFlow / dbt Semantic Layer (No Paid dbt Cloud)

### Prerequisites
- Completed Exercises 3–4.

### Compatibility Note (Open-Source `dbt-metricflow` + `dbt-duckdb`)
Open-source MetricFlow (`dbt-metricflow`) compiles semantic models into native **DuckDB SQL** and runs locally via the `mf` CLI without dbt Cloud. Because `dbt-metricflow`, `dbt-core`, and `dbt-semantic-interfaces` share tight version bounds, install `dbt-metricflow` together with `dbt-duckdb` in a dedicated virtual environment (e.g., `uv venv` + `uv pip install dbt-metricflow dbt-duckdb`) so the resolver locks compatible versions cleanly. Note also that the `mf` CLI reads `DBT_PROFILES_DIR` and `DBT_TARGET` environment variables rather than dbt's `--target` flag.

### Business Question / Goal
Translate a subset of the metrics and dimensions you explored in Exercise 4 into **semantic models and metrics** using open-source MetricFlow, inspect the SQL it generates, and verify that its numbers reconcile with your plain SQL baseline.

### Concrete Learner Deliverable
1. Add semantic model YAML files (`entities`, `dimensions`, `measures`, and `metrics`) plus a metric time spine to your local dbt project.
2. Run `dbt parse` to build `target/semantic_manifest.json`, then validate with `mf validate-configs`.
3. Run `mf query` with `--explain` to inspect the generated DuckDB SQL, and execute queries across multiple dimensions and grains:
   ```bash
   DBT_PROFILES_DIR=. mf validate-configs
   DBT_PROFILES_DIR=. mf query --metrics <your_metric> --group-by <your_dimension> --explain
   ```
4. Write a short reconciliation note comparing MetricFlow's generated SQL and output numbers against your Exercise 4 plain SQL queries.

### Checks of Understanding
- How does MetricFlow use `entities` (`primary`, `foreign`) to decide whether two semantic models can be joined safely without fan-out?
- When you inspect `--explain` output, how does MetricFlow's generated SQL differ from the plain SQL you wrote in Exercise 4?
- Where did MetricFlow force you to make an implicit assumption explicit (time spine, aggregation type, entity grain)?

### Official References
- [dbt Semantic Layer & MetricFlow Overview](https://docs.getdbt.com/docs/build/build-metrics-intro)
- [MetricFlow CLI Commands (`mf query`, `mf validate-configs`)](https://docs.getdbt.com/docs/build/metricflow-commands)
- [MetricFlow GitHub Repository](https://github.com/dbt-labs/metricflow)
- [`dbt-metricflow` on PyPI](https://pypi.org/project/dbt-metricflow/)

---

## Exercise 6 — Move to Databricks Free Edition (`dbt-databricks` + Databricks Metric Views)

### Prerequisites
- Completed Exercises 3–5.
- A personal **Databricks Free Edition** workspace (replaces legacy Community Edition).

### Databricks Free Edition Notes
- Databricks Free Edition includes **Unity Catalog**, serverless notebooks, and a **2X-Small serverless SQL warehouse**, subject to fair-usage quotas and limited outbound networking.
- **Metric Views** (`CREATE VIEW ... WITH METRICS LANGUAGE YAML` + `MEASURE()`) are a Unity Catalog semantic layer feature supported on modern Databricks Runtimes / SQL warehouses. If your Free Edition SQL warehouse runtime does not yet expose `WITH METRICS LANGUAGE YAML` or if external `dbt-databricks` JDBC/ODBC connectivity is throttled by Free Edition quotas, treat the unavailable step as **read-only / conceptual** using the official docs below and document the exact gap you observed.

### Business Question / Goal
Port the same seven raw tables and your dbt transformations into **Databricks Free Edition**, then compare open-source MetricFlow (Exercise 5) against **Databricks Unity Catalog Metric Views**.

### Concrete Learner Deliverable
1. Load the seven raw tables into a Unity Catalog schema (e.g., `workspace.propensity_raw`) via a Unity Catalog Volume — see the import steps in [`README.md`](README.md#optional-importing-into-databricks-free-edition).
2. Configure a `dbt-databricks` profile target (neutral skeleton below; use a Personal Access Token or OAuth and keep credentials out of git) and run your staging/mart models against Databricks Free Edition (keep concurrency low, e.g., `--threads 2`, for the 2X-Small warehouse):
   ```yaml
   propensity_databricks:
     target: dev
     outputs:
       dev:
         type: databricks
         catalog: workspace
         schema: propensity_dev
         host: <your-workspace-host>
         http_path: <your-sql-warehouse-http-path>
         token: "{{ env_var('DATABRICKS_TOKEN') }}"
         threads: 2
   ```
3. Define at least one **Unity Catalog Metric View** using `CREATE OR REPLACE VIEW ... WITH METRICS LANGUAGE YAML` (or Catalog Explorer's visual Metric View editor) and query it with `MEASURE(...)` and `GROUP BY ALL`.
4. Write a short comparison note contrasting **MetricFlow** (dbt-managed YAML compiled at query time) vs. **Databricks Metric Views** (catalog-governed Unity Catalog objects queryable directly in SQL/BI/Genie).

### Checks of Understanding
- Why does a Databricks Metric View forbid `SELECT *` and require `MEASURE(...)` at query time?
- What changes when the semantic layer lives *inside* Unity Catalog (as a governed object with permissions and lineage) versus inside a dbt project repository?
- What SQL dialect or materialization adjustments were needed when moving your dbt project from `dbt-duckdb` to `dbt-databricks`?

### Official References
- [Databricks Free Edition Overview & Limitations](https://docs.databricks.com/aws/en/getting-started/free-edition)
- [dbt-databricks Setup & Configuration](https://docs.getdbt.com/docs/core/connect-data-platform/databricks-setup)
- [Unity Catalog Metric Views Overview](https://docs.databricks.com/aws/en/metric-views/)
- [Create Metric Views with SQL (`WITH METRICS LANGUAGE YAML`)](https://docs.databricks.com/aws/en/metric-views/create/sql)

---

## Exercise 7 — Deep Unity Catalog Governance & Discovery

### Prerequisites
- Completed Exercise 6 (raw tables, dbt marts, and a Metric View living in Unity Catalog on Databricks Free Edition).

### Databricks Free Edition Limitations (Important)
On **Databricks Free Edition**, some enterprise Unity Catalog capabilities are restricted by the single-user sandboxed tier and must be studied **conceptually / read-only** via the official docs:
- **Hands-on on Free Edition:** 3-level namespace (`catalog.schema.object`), managed tables, **Volumes** (unstructured files), standard views & Metric Views, table/column comments & tags, Catalog Explorer search, and interactive **table/column lineage** for your own queries and dbt runs.
- **Read-only / conceptual on Free Edition:** Account-level multi-workspace metastore administration, custom cloud IAM **External Locations / Storage Credentials**, multi-user/group `GRANT` testing across distinct principals, and full account-wide **System Tables** (`system.access.audit`, `system.billing.usage`, `system.access.table_lineage`) which may be unavailable or restricted on Free Edition.

### Business Question / Goal
Explore Unity Catalog as a single governance plane across structured tables, unstructured files (Volumes), views, and Metric Views.

### Concrete Learner Deliverable
1. **3-level namespace & asset types:** Inventory every asset you created (`catalog.schema.table`, Volumes, views, Metric Views) and inspect `DESCRIBE EXTENDED` on a managed table vs. a view vs. a Metric View.
2. **Discovery metadata:** Add table descriptions, column comments, and governance tags (e.g., `layer`, `domain`, `pii`) via SQL or Catalog Explorer, then test searching by tag/comment in Catalog Explorer.
3. **Lineage inspection:** Open the **Lineage** tab in Catalog Explorer on one of your downstream mart tables or Metric Views and trace both **table-level** and **column-level** lineage back to the raw landing tables.
4. **Permissions & audit model (hands-on where available, conceptual otherwise):** Run `SHOW GRANTS` on your schema/tables, inspect ownership, and write a 1-page architecture note explaining how Unity Catalog separates:
   - Metastore -> Catalog -> Schema -> Securable objects (Tables, Views, Metric Views, Volumes, Models)
   - Managed vs. External tables/locations
   - `USE CATALOG` / `USE SCHEMA` / `SELECT` / `READ VOLUME` / `EXECUTE` privilege inheritance
   - Audit & lineage observability via `system.access.*` system tables in a multi-user production account.

### Checks of Understanding
- Why does granting `SELECT` on `catalog.schema.table` *not* work unless the principal also has `USE CATALOG` and `USE SCHEMA`?
- What is the practical difference between a **managed table**, an **external table**, and a **Volume** in Unity Catalog?
- How does column-level lineage in Unity Catalog differ from dbt's compile-time DAG lineage?

### Official References
- [What is Unity Catalog?](https://docs.databricks.com/aws/en/data-governance/unity-catalog/)
- [Unity Catalog Volumes](https://docs.databricks.com/aws/en/volumes/)
- [Unity Catalog Privileges & Securable Objects](https://docs.databricks.com/aws/en/data-governance/unity-catalog/manage-privileges/privileges)
- [Capture and View Data Lineage in Unity Catalog](https://docs.databricks.com/aws/en/data-governance/unity-catalog/lineage)
- [Monitor Account Activity with System Tables](https://docs.databricks.com/aws/en/admin/system-tables/)
- [Apply Tags to Unity Catalog Securable Objects](https://docs.databricks.com/aws/en/database-objects/tags)

---

## Exercise 8 — Model Registry in Unity Catalog (Data-to-Model Governance)

### Prerequisites
- Completed Exercise 7 (Unity Catalog tables and lineage working in Databricks Free Edition).

### Scope Note — Use a Tiny Dummy Model Only
The goal of this exercise is to learn the **MLflow + Unity Catalog model governance lifecycle**, **not** to build a real propensity model. Use a trivial dummy classifier (e.g., `sklearn.dummy.DummyClassifier` or a 2-feature toy `LogisticRegression`) trained on a tiny slice of one of your Unity Catalog tables so you can focus entirely on registration, signatures, dataset lineage, aliases, and permissions.

### Databricks Free Edition Limitations
- Logging MLflow runs, inferring signatures, registering models in Unity Catalog (`catalog.schema.model`), assigning aliases (`@champion` / `@challenger`), and viewing data-to-model lineage work in Databricks Free Edition notebooks.
- Real-time **Model Serving** endpoints are strictly quota-limited (no GPU or provisioned throughput); test inference via **batch loading in a notebook** (`mlflow.pyfunc.load_model("models:/catalog.schema.model@champion")`).

### Business Question / Goal
Close the loop on the unified governance surface: see how an ML model becomes a first-class Unity Catalog securable (`catalog.schema.model`) linked by lineage to the exact Unity Catalog table used to train it.

### Concrete Learner Deliverable
In a Databricks Free Edition notebook:
1. Point MLflow to Unity Catalog (`mlflow.set_registry_uri("databricks-uc")`).
2. Read a small sample from one of your Unity Catalog tables, log it as an MLflow dataset input (`mlflow.data.from_spark(...)` / `mlflow.log_input(...)`), fit a tiny dummy model, infer its input/output **model signature** (`mlflow.models.infer_signature`), and log the model + a sample artifact.
3. Register **Version 1** and **Version 2** under a 3-level name (`workspace.propensity_dev.dummy_propensity_model`).
4. Assign aliases (`@champion` to v1, `@challenger` to v2), load the model back by alias (`models:/workspace.propensity_dev.dummy_propensity_model@champion`), and run batch prediction on a few rows.
5. Open the registered model in **Catalog Explorer** and inspect:
   - Versions, aliases, model signature, and logged artifacts
   - The **Lineage** tab showing the upstream Unity Catalog table feeding the registered model version
   - Permissions (`SHOW GRANTS` / `EXECUTE` privilege model for models in Unity Catalog).

### Checks of Understanding
- What is the difference between an **MLflow experiment run** and a **Unity Catalog registered model version**?
- Why does Unity Catalog require a **model signature** when registering a model, and why did aliases (`@champion` / `@challenger`) replace legacy fixed stages (`Staging` / `Production`)?
- After completing Exercises 1–8, can you explain in one paragraph how Unity Catalog unifies **tables, Volumes, views, Metric Views, and ML models** under a single namespace, permission model, and lineage graph?

### Official References
- [Manage Model Lifecycle in Unity Catalog](https://docs.databricks.com/aws/en/machine-learning/manage-model-lifecycle/)
- [MLflow Model Signatures](https://mlflow.org/docs/latest/models.html#model-signature)
- [MLflow Dataset Tracking (`mlflow.data`)](https://mlflow.org/docs/latest/tracking/data.html)
- [Model Aliases in Unity Catalog](https://docs.databricks.com/aws/en/machine-learning/manage-model-lifecycle/#use-aliases-to-manage-model-deployment)

---

## Future Optional Extensions (Out of Scope for Now)

Once the 8-exercise core track is complete, this same raw dataset can naturally support deeper follow-on tracks:
- **Advanced ML & Multilabel Propensity Modeling:** Point-in-time feature pipelines, multilabel training/calibration for long-tail rare products, uplift modeling, and offline/online evaluation.
- **Artifact & Feature-Store Versioning Strategies:** Feature Engineering in Unity Catalog, point-in-time feature lookups, and reproducible training-set snapshots across Delta/Iceberg versions.
- **Extensive Data-Quality & Shift-Left Frameworks:** Data contracts, anomaly detection, Soda/Great Expectations/dbt expectations, and CI/CD write-audit-publish patterns.
- **Analytics-Agent & AI Dashboard Implementation:** Wiring governed Metric Views into Databricks AI/BI Dashboards and Genie spaces or building an LLM analytics agent constrained to the semantic layer.
