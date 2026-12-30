# Parquet vs. Delta Lake vs. Apache Iceberg

`propensity-lab` writes the exact same seven raw tables to both **Delta Lake** (via `deltalake` / `delta-rs`) and **Apache Iceberg** (via `pyiceberg` + a local SQLite catalog) on your local filesystem, with no JVM or external services required.

## Quick Comparison

| Dimension | Plain Parquet | Delta Lake | Apache Iceberg |
| :--- | :--- | :--- | :--- |
| **Data files** | `.parquet` files in a directory | `.parquet` files | `.parquet` (or ORC/Avro) files |
| **Metadata layer** | None (directory listing) | `_delta_log/00000000000000000000.json` sequential commit log + Parquet checkpoints | `metadata/*.metadata.json` -> manifest lists -> manifest files |
| **Catalog requirement** | None | Optional locally (path-based tables work directly; Unity Catalog / Hive Metastore in production) | Catalog-first by design (SQLite SQL catalog locally; REST / Glue / Nessie / Polaris in production) |
| **ACID transactions** | No (partial writes visible) | Yes (atomic JSON commits) | Yes (atomic metadata pointer swap in catalog) |
| **Updates & deletes** | Manual full rewrite | Built-in `UPDATE` / `DELETE` / `MERGE` (copy-on-write or deletion vectors) | Built-in `overwrite` / `delete` / row-level deletes (copy-on-write or merge-on-read) |
| **Time travel** | No | By integer version (`version=0`) or timestamp | By `snapshot_id` or timestamp |
| **Schema evolution** | Fragile across files | Supported via transaction log | First-class field-ID-based evolution (safe column renames/reordering) |
| **Local DuckDB read** | `read_parquet('...')` | `delta_scan('data/delta/orders')` | `iceberg_scan('<path-to-current.metadata.json>')` |

## What Happens On Disk in `propensity-lab`

### Delta Lake (`data/delta/<table>/`)
```text
data/delta/customers/
├── _delta_log/
│   ├── 00000000000000000000.json   # v0: initial overwrite
│   └── 00000000000000000001.json   # v1: segment update (remove old parquet, add new parquet)
├── part-00000-...parquet           # referenced by v0
└── part-00000-...parquet           # referenced by v1
```
- Notice how a path alone (`data/delta/customers`) is enough for `deltalake` or DuckDB's `delta_scan()` to discover the latest version by reading `_delta_log/`.

### Apache Iceberg (`data/iceberg/`)
```text
data/iceberg/
├── catalog.db                      # SQLite catalog storing current metadata_location per table
└── warehouse/raw/customers/
    ├── data/
    │   └── *.parquet               # immutable data files
    └── metadata/
        ├── 00001-....metadata.json # snapshot 1 (initial append)
        ├── 00002-....metadata.json # snapshot 2 (after overwrite)
        ├── snap-....avro           # manifest list per snapshot
        └── ....avro                # manifest file(s) listing data files + column stats
```
- Notice how Iceberg separates the **catalog** (`catalog.db`, which atomically tracks which `metadata.json` is current) from the **table files** (`warehouse/raw/<table>/`).
- When reading with DuckDB's `iceberg_scan()` without an Iceberg REST catalog attached, you pass the current `metadata.json` path (which `propensity-lab` resolves automatically from `catalog.db`).

## Practical Takeaways

1. **Parquet** is a file format, not a table format — it has no atomic commits, no snapshot history, and no safe concurrent writers.
2. **Delta Lake** is especially ergonomic for path-based local experimentation and Databricks/Spark ecosystems, with human-readable JSON commit logs in `_delta_log/`.
3. **Apache Iceberg** shines in multi-engine lakehouses (DuckDB, Trino, Spark, Snowflake, Flink) where a catalog coordinates atomic metadata swaps and field-ID schema evolution decouples column names from physical Parquet positions.
