"""Local Apache Iceberg I/O helpers using PyIceberg and a local SQLite SQL catalog."""

from __future__ import annotations

from pathlib import Path
import shutil
from typing import Any

import pyarrow as pa
from pyiceberg.catalog import Catalog, load_catalog
from pyiceberg.table import Table

from propensity_lab.schemas import TABLE_ORDER

DEFAULT_NAMESPACE = "raw"


def open_local_catalog(iceberg_dir: Path) -> Catalog:
    """Open (or initialize) a local SQLite-backed PyIceberg catalog."""
    iceberg_dir = iceberg_dir.resolve()
    warehouse_dir = iceberg_dir / "warehouse"
    warehouse_dir.mkdir(parents=True, exist_ok=True)
    catalog_db = iceberg_dir / "catalog.db"
    return load_catalog(
        "local",
        **{
            "type": "sql",
            "uri": f"sqlite:///{catalog_db}",
            "warehouse": f"file://{warehouse_dir}",
        },
    )


def write_iceberg_tables(
    tables: dict[str, pa.Table],
    iceberg_dir: Path,
    *,
    namespace: str = DEFAULT_NAMESPACE,
    clean: bool = True,
) -> dict[str, str]:
    """Write all raw tables to a local Iceberg catalog under `iceberg_dir`."""
    iceberg_dir = iceberg_dir.resolve()
    if clean and iceberg_dir.exists():
        shutil.rmtree(iceberg_dir)
    iceberg_dir.mkdir(parents=True, exist_ok=True)

    catalog = open_local_catalog(iceberg_dir)
    catalog.create_namespace_if_not_exists(namespace)

    written: dict[str, str] = {}
    for name in TABLE_ORDER:
        if name not in tables:
            continue
        identifier = f"{namespace}.{name}"
        if catalog.table_exists(identifier):
            catalog.drop_table(identifier)
        tbl = catalog.create_table(identifier, schema=tables[name].schema)
        tbl.append(tables[name])
        written[name] = tbl.metadata_location

    return written


def load_iceberg_table(
    iceberg_dir: Path,
    table_name: str,
    *,
    namespace: str = DEFAULT_NAMESPACE,
) -> Table:
    """Load an Iceberg table from the local SQLite catalog."""
    catalog = open_local_catalog(iceberg_dir)
    return catalog.load_table(f"{namespace}.{table_name}")


def read_iceberg_table(
    iceberg_dir: Path,
    table_name: str,
    *,
    snapshot_id: int | None = None,
    namespace: str = DEFAULT_NAMESPACE,
) -> pa.Table:
    """Read a local Iceberg table at the latest snapshot or a specific snapshot_id."""
    tbl = load_iceberg_table(iceberg_dir, table_name, namespace=namespace)
    return tbl.scan(snapshot_id=snapshot_id).to_arrow()


def inspect_iceberg_table(
    iceberg_dir: Path,
    table_name: str,
    *,
    namespace: str = DEFAULT_NAMESPACE,
) -> dict[str, Any]:
    """Return metadata location, snapshots, and snapshot summaries for an Iceberg table."""
    tbl = load_iceberg_table(iceberg_dir, table_name, namespace=namespace)
    snapshots = []
    for snap in tbl.snapshots():
        summary = dict(snap.summary.additional_properties) if snap.summary else {}
        operation = snap.summary.operation.value if snap.summary and snap.summary.operation else None
        snapshots.append(
            {
                "snapshot_id": snap.snapshot_id,
                "parent_snapshot_id": snap.parent_snapshot_id,
                "timestamp_ms": snap.timestamp_ms,
                "operation": operation,
                "summary": summary,
            }
        )
    return {
        "identifier": f"{namespace}.{table_name}",
        "metadata_location": tbl.metadata_location,
        "current_snapshot_id": tbl.current_snapshot().snapshot_id if tbl.current_snapshot() else None,
        "snapshots": snapshots,
    }


def update_customer_segment_iceberg(
    iceberg_dir: Path,
    customer_id: str,
    new_segment: str,
    *,
    namespace: str = DEFAULT_NAMESPACE,
) -> int:
    """Update a single customer's segment via Iceberg overwrite, returning the new snapshot_id."""
    tbl = load_iceberg_table(iceberg_dir, "customers", namespace=namespace)
    arrow_tbl = tbl.scan().to_arrow()
    rows = arrow_tbl.to_pylist()
    for row in rows:
        if row["customer_id"] == customer_id:
            row["segment"] = new_segment
    updated = pa.Table.from_pylist(rows, schema=arrow_tbl.schema)
    tbl.overwrite(updated)
    current = tbl.current_snapshot()
    assert current is not None
    return current.snapshot_id


def append_iceberg_rows(
    iceberg_dir: Path,
    table_name: str,
    new_rows: pa.Table,
    *,
    namespace: str = DEFAULT_NAMESPACE,
) -> int:
    """Append rows to a local Iceberg table and return the new snapshot_id."""
    tbl = load_iceberg_table(iceberg_dir, table_name, namespace=namespace)
    tbl.append(new_rows)
    current = tbl.current_snapshot()
    assert current is not None
    return current.snapshot_id
