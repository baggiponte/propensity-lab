"""Hands-on Delta Lake example: inspect _delta_log, update, append, and time-travel."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa

from propensity_lab.delta_io import (
    append_delta_rows,
    inspect_delta_table,
    read_delta_table,
    update_customer_segment_delta,
    write_delta_tables,
)
from propensity_lab.generator import GeneratorConfig, generate_dataset
from propensity_lab.schemas import SCHEMAS


def main() -> None:
    base_dir = Path("data/example_delta")
    tables = generate_dataset(GeneratorConfig(seed=42, scale="small"))
    write_delta_tables(tables, base_dir, clean=True)

    customers_path = base_dir / "customers"
    orders_path = base_dir / "orders"

    # 1. Inspect v0 metadata
    info_v0 = inspect_delta_table(customers_path)
    first_cust = read_delta_table(customers_path, version=0).to_pylist()[0]
    cid = str(first_cust["customer_id"])
    old_seg = str(first_cust["segment"])
    new_seg = "premium_member" if old_seg != "premium_member" else "tech_enthusiast"

    print(f"Initial Delta version: {info_v0['version']} | log files: {info_v0['delta_log_files']}")

    # 2. Update a single customer's segment -> creates v1
    update_customer_segment_delta(customers_path, cid, new_seg)
    info_v1 = inspect_delta_table(customers_path)
    v0_row = [r for r in read_delta_table(customers_path, version=0).to_pylist() if r["customer_id"] == cid][0]
    v1_row = [r for r in read_delta_table(customers_path, version=1).to_pylist() if r["customer_id"] == cid][0]

    print(f"Updated {cid}: v0 segment={v0_row['segment']!r} -> v1 segment={v1_row['segment']!r}")
    print(f"After update log files: {info_v1['delta_log_files']}")

    # 3. Append a late-arriving order -> creates orders v1
    v0_orders = read_delta_table(orders_path, version=0).num_rows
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
    new_ver = append_delta_rows(orders_path, late_order)
    v1_orders = read_delta_table(orders_path, version=new_ver).num_rows
    print(f"Orders time travel: v0={v0_orders:,d} rows vs v{new_ver}={v1_orders:,d} rows")


if __name__ == "__main__":
    main()
