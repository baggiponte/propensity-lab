"""Smoke tests for DuckDB querying local Delta Lake and Apache Iceberg tables."""

from __future__ import annotations

from pathlib import Path

from propensity_lab.delta_io import write_delta_tables
from propensity_lab.duckdb_io import connect_with_tables, list_table_row_counts
from propensity_lab.generator import GeneratorConfig, generate_dataset
from propensity_lab.iceberg_io import write_iceberg_tables


def test_duckdb_reads_delta_and_iceberg_identically(tmp_path: Path) -> None:
    tables = generate_dataset(GeneratorConfig(seed=42, customers=150, months=6))
    write_delta_tables(tables, tmp_path / "delta")
    write_iceberg_tables(tables, tmp_path / "iceberg")

    delta_counts = list_table_row_counts(tmp_path, fmt="delta")
    iceberg_counts = list_table_row_counts(tmp_path, fmt="iceberg")
    assert delta_counts == iceberg_counts

    expected = {name: tbl.num_rows for name, tbl in tables.items()}
    assert {r["table_name"]: r["row_count"] for r in delta_counts} == expected

    # Verify a simple raw join across orders and order_items works in DuckDB
    con = connect_with_tables(tmp_path, fmt="delta")
    mismatches = con.execute(
        """
        SELECT COUNT(*)
        FROM orders o
        JOIN (
            SELECT order_id, ROUND(SUM(line_total_usd), 2) AS sum_lines
            FROM order_items
            GROUP BY order_id
        ) oi ON o.order_id = oi.order_id
        WHERE ABS(o.order_total_usd - oi.sum_lines) > 1e-6;
        """
    ).fetchone()[0]
    assert mismatches == 0
