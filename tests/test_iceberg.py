"""Tests for local Apache Iceberg write, overwrite, append, and snapshot time travel."""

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


def test_iceberg_write_overwrite_append_and_time_travel(tmp_path: Path) -> None:
    tables = generate_dataset(GeneratorConfig(seed=42, customers=100, months=6))
    iceberg_dir = tmp_path / "iceberg"
    write_iceberg_tables(tables, iceberg_dir)

    cust_info_0 = inspect_iceberg_table(iceberg_dir, "customers")
    assert len(cust_info_0["snapshots"]) == 1
    s0 = cust_info_0["snapshots"][0]["snapshot_id"]

    first_cust = read_iceberg_table(iceberg_dir, "customers", snapshot_id=s0).to_pylist()[0]
    cid = str(first_cust["customer_id"])
    old_seg = str(first_cust["segment"])
    new_seg = "premium_member" if old_seg != "premium_member" else "tech_enthusiast"

    s1 = update_customer_segment_iceberg(iceberg_dir, cid, new_seg)
    assert s1 != s0

    v0_row = [r for r in read_iceberg_table(iceberg_dir, "customers", snapshot_id=s0).to_pylist() if r["customer_id"] == cid][0]
    v1_row = [r for r in read_iceberg_table(iceberg_dir, "customers", snapshot_id=s1).to_pylist() if r["customer_id"] == cid][0]
    assert v0_row["segment"] == old_seg
    assert v1_row["segment"] == new_seg

    ord_s0 = inspect_iceberg_table(iceberg_dir, "orders")["snapshots"][0]["snapshot_id"]
    ord_count_0 = read_iceberg_table(iceberg_dir, "orders", snapshot_id=ord_s0).num_rows
    extra_order = pa.Table.from_pylist(
        [
            {
                "order_id": "ORD-TEST-0001",
                "customer_id": cid,
                "order_ts": datetime(2025, 12, 31, 23, 0, 0, tzinfo=timezone.utc),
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
    ord_s1 = append_iceberg_rows(iceberg_dir, "orders", extra_order)
    assert read_iceberg_table(iceberg_dir, "orders", snapshot_id=ord_s0).num_rows == ord_count_0
    assert read_iceberg_table(iceberg_dir, "orders", snapshot_id=ord_s1).num_rows == ord_count_0 + 1
