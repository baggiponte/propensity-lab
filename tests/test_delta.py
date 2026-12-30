"""Tests for local Delta Lake write, update, append, and time travel."""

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


def test_delta_write_update_append_and_time_travel(tmp_path: Path) -> None:
    tables = generate_dataset(GeneratorConfig(seed=42, customers=100, months=6))
    delta_dir = tmp_path / "delta"
    write_delta_tables(tables, delta_dir)

    customers_path = delta_dir / "customers"
    orders_path = delta_dir / "orders"

    v0_customers = read_delta_table(customers_path, version=0)
    assert v0_customers.num_rows == 100
    first_cust = v0_customers.to_pylist()[0]
    cid = str(first_cust["customer_id"])
    old_seg = str(first_cust["segment"])
    new_seg = "premium_member" if old_seg != "premium_member" else "tech_enthusiast"

    update_customer_segment_delta(customers_path, cid, new_seg)
    info = inspect_delta_table(customers_path)
    assert info["version"] == 1
    assert len(info["delta_log_files"]) == 2

    v0_row = [r for r in read_delta_table(customers_path, version=0).to_pylist() if r["customer_id"] == cid][0]
    v1_row = [r for r in read_delta_table(customers_path, version=1).to_pylist() if r["customer_id"] == cid][0]
    assert v0_row["segment"] == old_seg
    assert v1_row["segment"] == new_seg

    v0_orders_count = read_delta_table(orders_path, version=0).num_rows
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
    new_ver = append_delta_rows(orders_path, extra_order)
    assert new_ver == 1
    assert read_delta_table(orders_path, version=0).num_rows == v0_orders_count
    assert read_delta_table(orders_path, version=1).num_rows == v0_orders_count + 1
