"""Hands-on Apache Iceberg example: inspect snapshots, overwrite, append, and time-travel."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa

from propensity_lab.generator import GeneratorConfig, generate_dataset
from propensity_lab.iceberg_io import (
    append_iceberg_rows,
    inspect_iceberg_table,
    read_iceberg_table,
    update_customer_segment_iceberg,
    write_iceberg_tables,
)
from propensity_lab.schemas import SCHEMAS


def main() -> None:
    iceberg_dir = Path("data/example_iceberg")
    tables = generate_dataset(GeneratorConfig(seed=42, scale="small"))
    write_iceberg_tables(tables, iceberg_dir, clean=True)

    # 1. Inspect initial snapshot
    info_before = inspect_iceberg_table(iceberg_dir, "customers")
    s0 = info_before["snapshots"][0]["snapshot_id"]
    first_cust = read_iceberg_table(iceberg_dir, "customers", snapshot_id=s0).to_pylist()[0]
    cid = str(first_cust["customer_id"])
    old_seg = str(first_cust["segment"])
    new_seg = "premium_member" if old_seg != "premium_member" else "tech_enthusiast"

    print(f"Initial Iceberg snapshot: {s0}")
    print(f"Metadata file: {info_before['metadata_location']}")

    # 2. Overwrite customers with updated segment -> creates new snapshot
    s1 = update_customer_segment_iceberg(iceberg_dir, cid, new_seg)
    v0_row = [r for r in read_iceberg_table(iceberg_dir, "customers", snapshot_id=s0).to_pylist() if r["customer_id"] == cid][0]
    v1_row = [r for r in read_iceberg_table(iceberg_dir, "customers", snapshot_id=s1).to_pylist() if r["customer_id"] == cid][0]

    print(f"Updated {cid}: snapshot {s0} segment={v0_row['segment']!r} -> snapshot {s1} segment={v1_row['segment']!r}")

    # 3. Append a late-arriving order -> creates new orders snapshot
    ord_s0 = inspect_iceberg_table(iceberg_dir, "orders")["snapshots"][0]["snapshot_id"]
    ord_s0_count = read_iceberg_table(iceberg_dir, "orders", snapshot_id=ord_s0).num_rows
    late_order = pa.Table.from_pylist(
        [
            {
                "order_id": "ORD-LATE-9999",
                "customer_id": cid,
                "order_ts": datetime(2025, 12, 31, 23, 50, 0, tzinfo=timezone.utc),
                "channel": "web",
                "campaign_id": None,
                "promo_code": None,
                "order_total_usd": 24.00,
                "currency": "USD",
                "status": "completed",
            }
        ],
        schema=SCHEMAS["orders"],
    )
    ord_s1 = append_iceberg_rows(iceberg_dir, "orders", late_order)
    ord_s1_count = read_iceberg_table(iceberg_dir, "orders", snapshot_id=ord_s1).num_rows
    print(f"Orders time travel: snapshot {ord_s0}={ord_s0_count:,d} rows vs snapshot {ord_s1}={ord_s1_count:,d} rows")


if __name__ == "__main__":
    main()
