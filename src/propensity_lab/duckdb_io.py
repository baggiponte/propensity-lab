"""DuckDB local query helpers for raw Delta Lake and Apache Iceberg table inspection."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import duckdb

from propensity_lab.iceberg_io import DEFAULT_NAMESPACE, load_iceberg_table
from propensity_lab.schemas import TABLE_ORDER

FormatName = Literal["delta", "iceberg"]


def connect_with_tables(
    data_dir: Path,
    *,
    fmt: FormatName = "delta",
    namespace: str = DEFAULT_NAMESPACE,
) -> duckdb.DuckDBPyConnection:
    """Open an in-memory DuckDB connection with views registered over raw Delta or Iceberg tables."""
    con = duckdb.connect()
    data_dir = data_dir.resolve()

    if fmt == "delta":
        con.execute("LOAD delta;")
        delta_root = data_dir / "delta"
        for name in TABLE_ORDER:
            table_path = delta_root / name
            if table_path.exists():
                con.execute(
                    f"CREATE VIEW {name} AS SELECT * FROM delta_scan('{table_path.as_posix()}');"
                )
    elif fmt == "iceberg":
        con.execute("LOAD iceberg;")
        iceberg_root = data_dir / "iceberg"
        for name in TABLE_ORDER:
            tbl = load_iceberg_table(iceberg_root, name, namespace=namespace)
            metadata_loc = tbl.metadata_location
            if metadata_loc.startswith("file://"):
                metadata_loc = metadata_loc.removeprefix("file://")
            con.execute(
                f"CREATE VIEW {name} AS SELECT * FROM iceberg_scan('{metadata_loc}');"
            )
    else:
        raise ValueError(f"Unsupported format: {fmt}")

    return con


def list_table_row_counts(
    data_dir: Path,
    *,
    fmt: FormatName = "delta",
) -> list[dict[str, object]]:
    """Return raw table names and row counts via DuckDB."""
    con = connect_with_tables(data_dir, fmt=fmt)
    results: list[dict[str, object]] = []
    for name in TABLE_ORDER:
        count = con.execute(f"SELECT COUNT(*) FROM {name};").fetchone()[0]
        results.append({"table_name": name, "row_count": int(count)})
    return results
