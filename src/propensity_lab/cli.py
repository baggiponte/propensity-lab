"""Command-line interface for propensity-lab."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Sequence

import pyarrow as pa

from propensity_lab.delta_io import (
    append_delta_rows,
    inspect_delta_table,
    read_delta_table,
    update_customer_segment_delta,
    write_delta_tables,
)
from propensity_lab.duckdb_io import connect_with_tables, list_table_row_counts
from propensity_lab.generator import GeneratorConfig, generate_dataset
from propensity_lab.iceberg_io import (
    append_iceberg_rows,
    inspect_iceberg_table,
    read_iceberg_table,
    update_customer_segment_iceberg,
    write_iceberg_tables,
)
from propensity_lab.schemas import SCHEMAS, TABLE_ORDER


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="propensity-lab",
        description="Generate raw synthetic marketing & commerce tables in Delta Lake and Apache Iceberg, and inspect them with DuckDB.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # generate
    gen = sub.add_parser("generate", help="Generate the raw synthetic dataset.")
    gen.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed (default: 42).")
    gen.add_argument(
        "--scale",
        choices=("small", "medium", "large"),
        default="small",
        help="Dataset size preset (default: small).",
    )
    gen.add_argument("--customers", type=int, default=None, help="Override customer count.")
    gen.add_argument("--months", type=int, default=None, help="Override simulation window in months.")
    gen.add_argument(
        "--format",
        choices=("delta", "iceberg", "both"),
        default="both",
        help="Output table format(s) (default: both).",
    )
    gen.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data"),
        help="Base output directory (default: data).",
    )

    # inspect
    insp = sub.add_parser("inspect", help="Inspect table metadata, history, and snapshots.")
    insp.add_argument("--data-dir", type=Path, default=Path("data"), help="Base data directory.")
    insp.add_argument("--table", choices=TABLE_ORDER, default="customers", help="Table to inspect.")
    insp.add_argument(
        "--format",
        choices=("delta", "iceberg", "both"),
        default="both",
        help="Format(s) to inspect.",
    )

    # demo-delta
    dd = sub.add_parser(
        "demo-delta",
        help="Run a Delta Lake update + append + time-travel walkthrough (v0 vs latest).",
    )
    dd.add_argument("--data-dir", type=Path, default=Path("data"), help="Base data directory.")

    # demo-iceberg
    di = sub.add_parser(
        "demo-iceberg",
        help="Run an Apache Iceberg overwrite + append + snapshot time-travel walkthrough.",
    )
    di.add_argument("--data-dir", type=Path, default=Path("data"), help="Base data directory.")

    # query
    q = sub.add_parser("query", help="Inspect raw Delta or Iceberg tables using DuckDB.")
    q.add_argument("--data-dir", type=Path, default=Path("data"), help="Base data directory.")
    q.add_argument(
        "--format",
        choices=("delta", "iceberg"),
        default="delta",
        help="Table format to query (default: delta).",
    )
    q.add_argument(
        "--sql",
        type=str,
        default=None,
        help="Optional custom SQL query to execute against registered raw table views.",
    )

    return parser


def _cmd_generate(args: argparse.Namespace) -> int:
    cfg = GeneratorConfig(
        seed=args.seed,
        scale=args.scale,
        customers=args.customers,
        months=args.months,
    )
    tables = generate_dataset(cfg)
    output_dir: Path = args.output_dir

    print(
        f"Generated raw marketing & commerce dataset "
        f"(seed={cfg.seed}, scale={cfg.scale}, customers={cfg.num_customers}, months={cfg.num_months}):"
    )
    for name in TABLE_ORDER:
        print(f"  - {name:18s} {tables[name].num_rows:>9,d} rows")

    if args.format in ("delta", "both"):
        delta_dir = output_dir / "delta"
        write_delta_tables(tables, delta_dir, clean=True)
        print(f"Wrote Delta tables to {delta_dir}")

    if args.format in ("iceberg", "both"):
        iceberg_dir = output_dir / "iceberg"
        write_iceberg_tables(tables, iceberg_dir, clean=True)
        print(f"Wrote Iceberg tables to {iceberg_dir} (SQLite catalog: {iceberg_dir / 'catalog.db'})")

    return 0


def _cmd_inspect(args: argparse.Namespace) -> int:
    data_dir: Path = args.data_dir
    table: str = args.table

    if args.format in ("delta", "both"):
        delta_path = data_dir / "delta" / table
        if delta_path.exists():
            info = inspect_delta_table(delta_path)
            print(f"[Delta] {table} (version={info['version']})")
            print(f"  Path:            {info['table_path']}")
            print(f"  _delta_log JSON: {info['delta_log_files']}")
            print(f"  Active files:    {len(info['files'])}")
            for h in info["history"]:
                print(f"  - v{h.get('version')}: op={h.get('operation')} params={h.get('operationParameters')}")
        else:
            print(f"[Delta] Not found at {delta_path}")

    if args.format in ("iceberg", "both"):
        iceberg_dir = data_dir / "iceberg"
        if (iceberg_dir / "catalog.db").exists():
            info = inspect_iceberg_table(iceberg_dir, table)
            print(f"[Iceberg] {info['identifier']} (current_snapshot_id={info['current_snapshot_id']})")
            print(f"  Metadata file: {info['metadata_location']}")
            print(f"  Snapshots:     {len(info['snapshots'])}")
            for s in info["snapshots"]:
                print(
                    f"  - snapshot={s['snapshot_id']} op={s['operation']} "
                    f"added_records={s['summary'].get('added-records')} "
                    f"total_records={s['summary'].get('total-records')}"
                )
        else:
            print(f"[Iceberg] Catalog not found at {iceberg_dir / 'catalog.db'}")

    return 0


def _late_order_tables(customer_id: str) -> tuple[pa.Table, pa.Table]:
    order_id = "ORD-LATE-0001"
    order_tbl = pa.Table.from_pylist(
        [
            {
                "order_id": order_id,
                "customer_id": customer_id,
                "order_ts": datetime(2025, 12, 31, 23, 45, 0, tzinfo=timezone.utc),
                "channel": "web",
                "campaign_id": None,
                "promo_code": None,
                "order_total_usd": 38.50,
                "currency": "USD",
                "status": "completed",
            }
        ],
        schema=SCHEMAS["orders"],
    )
    items_tbl = pa.Table.from_pylist(
        [
            {
                "order_item_id": "OI-LATE-0001",
                "order_id": order_id,
                "line_number": 1,
                "product_id": "PROD-001",
                "quantity": 1,
                "unit_price_usd": 24.00,
                "discount_usd": 0.00,
                "line_total_usd": 24.00,
            },
            {
                "order_item_id": "OI-LATE-0002",
                "order_id": order_id,
                "line_number": 2,
                "product_id": "PROD-002",
                "quantity": 1,
                "unit_price_usd": 14.50,
                "discount_usd": 0.00,
                "line_total_usd": 14.50,
            },
        ],
        schema=SCHEMAS["order_items"],
    )
    return order_tbl, items_tbl


def _cmd_demo_delta(args: argparse.Namespace) -> int:
    delta_dir = args.data_dir / "delta"
    customers_path = delta_dir / "customers"
    orders_path = delta_dir / "orders"
    items_path = delta_dir / "order_items"

    if not customers_path.exists():
        print(f"Delta tables not found in {delta_dir}. Run `propensity-lab generate` first.", file=sys.stderr)
        return 1

    v0_customers = read_delta_table(customers_path, version=0)
    first_cust = v0_customers.to_pylist()[0]
    cid = str(first_cust["customer_id"])
    old_seg = str(first_cust["segment"])
    new_seg = "premium_member" if old_seg != "premium_member" else "tech_enthusiast"

    print(f"=== Delta Lake Time-Travel Walkthrough ({delta_dir}) ===")
    print(f"1. Updating {cid} segment: {old_seg!r} -> {new_seg!r}")
    update_customer_segment_delta(customers_path, cid, new_seg)

    v0_row = [r for r in read_delta_table(customers_path, version=0).to_pylist() if r["customer_id"] == cid][0]
    latest_row = [r for r in read_delta_table(customers_path).to_pylist() if r["customer_id"] == cid][0]
    cust_info = inspect_delta_table(customers_path)
    print(f"   customers v0 segment:       {v0_row['segment']}")
    print(f"   customers v{cust_info['version']} segment:       {latest_row['segment']}")
    print(f"   _delta_log commits:         {cust_info['delta_log_files']}")

    late_order, late_items = _late_order_tables(cid)
    v0_orders_count = read_delta_table(orders_path, version=0).num_rows
    v0_items_count = read_delta_table(items_path, version=0).num_rows
    ord_ver = append_delta_rows(orders_path, late_order)
    item_ver = append_delta_rows(items_path, late_items)
    latest_orders_count = read_delta_table(orders_path).num_rows
    latest_items_count = read_delta_table(items_path).num_rows
    print("2. Appending 1 late-arriving multi-item order (1 order, 2 order_items):")
    print(f"   orders v0 -> v{ord_ver}:           {v0_orders_count:,d} -> {latest_orders_count:,d} (+{latest_orders_count - v0_orders_count})")
    print(f"   order_items v0 -> v{item_ver}:      {v0_items_count:,d} -> {latest_items_count:,d} (+{latest_items_count - v0_items_count})")
    return 0


def _cmd_demo_iceberg(args: argparse.Namespace) -> int:
    iceberg_dir = args.data_dir / "iceberg"
    if not (iceberg_dir / "catalog.db").exists():
        print(f"Iceberg catalog not found in {iceberg_dir}. Run `propensity-lab generate` first.", file=sys.stderr)
        return 1

    cust_before = inspect_iceberg_table(iceberg_dir, "customers")
    first_snap_id = cust_before["snapshots"][0]["snapshot_id"]
    first_cust = read_iceberg_table(iceberg_dir, "customers", snapshot_id=first_snap_id).to_pylist()[0]
    cid = str(first_cust["customer_id"])
    old_seg = str(first_cust["segment"])
    new_seg = "premium_member" if old_seg != "premium_member" else "tech_enthusiast"

    print(f"=== Apache Iceberg Time-Travel Walkthrough ({iceberg_dir}) ===")
    print(f"1. Overwriting `customers` with {cid} segment: {old_seg!r} -> {new_seg!r}")
    new_snap_id = update_customer_segment_iceberg(iceberg_dir, cid, new_seg)

    v0_row = [
        r
        for r in read_iceberg_table(iceberg_dir, "customers", snapshot_id=first_snap_id).to_pylist()
        if r["customer_id"] == cid
    ][0]
    latest_row = [
        r
        for r in read_iceberg_table(iceberg_dir, "customers", snapshot_id=new_snap_id).to_pylist()
        if r["customer_id"] == cid
    ][0]
    cust_after = inspect_iceberg_table(iceberg_dir, "customers")
    print(f"   customers snapshot {first_snap_id} segment: {v0_row['segment']}")
    print(f"   customers snapshot {new_snap_id} segment: {latest_row['segment']}")
    print(f"   current metadata.json:      {cust_after['metadata_location']}")

    late_order, late_items = _late_order_tables(cid)
    ord_s0 = inspect_iceberg_table(iceberg_dir, "orders")["snapshots"][0]["snapshot_id"]
    items_s0 = inspect_iceberg_table(iceberg_dir, "order_items")["snapshots"][0]["snapshot_id"]
    ord_s0_count = read_iceberg_table(iceberg_dir, "orders", snapshot_id=ord_s0).num_rows
    items_s0_count = read_iceberg_table(iceberg_dir, "order_items", snapshot_id=items_s0).num_rows

    ord_s1 = append_iceberg_rows(iceberg_dir, "orders", late_order)
    items_s1 = append_iceberg_rows(iceberg_dir, "order_items", late_items)
    ord_s1_count = read_iceberg_table(iceberg_dir, "orders", snapshot_id=ord_s1).num_rows
    items_s1_count = read_iceberg_table(iceberg_dir, "order_items", snapshot_id=items_s1).num_rows
    print("2. Appending 1 late-arriving multi-item order (1 order, 2 order_items):")
    print(f"   orders snapshot {ord_s0} -> {ord_s1}: {ord_s0_count:,d} -> {ord_s1_count:,d} (+{ord_s1_count - ord_s0_count})")
    print(f"   order_items snapshot {items_s0} -> {items_s1}: {items_s0_count:,d} -> {items_s1_count:,d} (+{items_s1_count - items_s0_count})")
    return 0


def _cmd_query(args: argparse.Namespace) -> int:
    if args.sql:
        con = connect_with_tables(args.data_dir, fmt=args.format)
        rel = con.execute(args.sql)
        cols = [d[0] for d in rel.description]
        rows = rel.fetchall()
        print(" | ".join(cols))
        print("-" * max(20, len(" | ".join(cols))))
        for row in rows:
            print(" | ".join(str(v) for v in row))
        return 0

    rows = list_table_row_counts(args.data_dir, fmt=args.format)
    print(f"DuckDB raw table row counts ({args.format}):")
    print(f"{'table_name':<20} {'row_count':>10}")
    print("-" * 32)
    for r in rows:
        print(f"{str(r['table_name']):<20} {int(r['row_count']):>10,d}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    handlers = {
        "generate": _cmd_generate,
        "inspect": _cmd_inspect,
        "demo-delta": _cmd_demo_delta,
        "demo-iceberg": _cmd_demo_iceberg,
        "query": _cmd_query,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
