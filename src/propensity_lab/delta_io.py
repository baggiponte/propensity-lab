"""Local Delta Lake I/O helpers powered by deltalake (delta-rs)."""

from __future__ import annotations

from pathlib import Path
import shutil
from typing import Any

from deltalake import DeltaTable, write_deltalake
import pyarrow as pa

from propensity_lab.schemas import TABLE_ORDER


def write_delta_tables(
    tables: dict[str, pa.Table],
    output_dir: Path,
    *,
    clean: bool = True,
) -> dict[str, Path]:
    """Write all raw tables as local Delta tables under `output_dir`."""
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}

    for name in TABLE_ORDER:
        if name not in tables:
            continue
        table_path = output_dir / name
        if clean and table_path.exists():
            shutil.rmtree(table_path)
        write_deltalake(str(table_path), tables[name], mode="overwrite")
        written[name] = table_path

    return written


def read_delta_table(table_path: Path, *, version: int | None = None) -> pa.Table:
    """Read a local Delta table at the latest version or a specific historical version."""
    dt = DeltaTable(str(table_path), version=version)
    return dt.to_pyarrow_table(engine="datafusion")


def inspect_delta_table(table_path: Path) -> dict[str, Any]:
    """Return version, history, active Parquet files, and `_delta_log` JSON files."""
    dt = DeltaTable(str(table_path))
    log_dir = table_path / "_delta_log"
    log_files = sorted(p.name for p in log_dir.glob("*.json")) if log_dir.exists() else []
    return {
        "table_path": str(table_path),
        "version": dt.version(),
        "files": dt.file_uris(),
        "delta_log_files": log_files,
        "history": dt.history(),
    }


def update_customer_segment_delta(
    customers_path: Path,
    customer_id: str,
    new_segment: str,
) -> dict[str, Any]:
    """Update a single customer's segment in place, creating a new Delta commit version."""
    dt = DeltaTable(str(customers_path))
    return dt.update(
        predicate=f"customer_id = '{customer_id}'",
        updates={"segment": f"'{new_segment}'"},
    )


def append_delta_rows(table_path: Path, new_rows: pa.Table) -> int:
    """Append rows to an existing Delta table and return the new table version."""
    write_deltalake(str(table_path), new_rows, mode="append")
    return DeltaTable(str(table_path)).version()
