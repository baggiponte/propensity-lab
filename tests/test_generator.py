"""Tests for deterministic raw synthetic dataset generation, integrity, and realism."""

from __future__ import annotations

import collections

from propensity_lab.generator import GeneratorConfig, generate_dataset
from propensity_lab.schemas import TABLE_ORDER


def test_deterministic_generation() -> None:
    cfg = GeneratorConfig(seed=42, customers=200, months=6)
    first = generate_dataset(cfg)
    second = generate_dataset(cfg)

    assert tuple(first.keys()) == TABLE_ORDER
    for name in TABLE_ORDER:
        assert first[name].equals(second[name]), f"Non-deterministic output in {name}"


def test_primary_keys_referential_integrity_and_temporal_coherence() -> None:
    tables = generate_dataset(GeneratorConfig(seed=42, customers=400, months=12))

    customers = tables["customers"].to_pylist()
    products = tables["products"].to_pylist()
    campaigns = tables["campaigns"].to_pylist()
    camp_events = tables["campaign_events"].to_pylist()
    web_events = tables["web_app_events"].to_pylist()
    orders = tables["orders"].to_pylist()
    order_items = tables["order_items"].to_pylist()

    # Primary key uniqueness
    cust_by_id = {c["customer_id"]: c for c in customers}
    prod_by_id = {p["product_id"]: p for p in products}
    camp_by_id = {c["campaign_id"]: c for c in campaigns}
    ord_by_id = {o["order_id"]: o for o in orders}

    assert len(cust_by_id) == len(customers)
    assert len(prod_by_id) == len(products)
    assert len(camp_by_id) == len(campaigns)
    assert len({e["event_id"] for e in camp_events}) == len(camp_events)
    assert len({e["event_id"] for e in web_events}) == len(web_events)
    assert len(ord_by_id) == len(orders)
    assert len({oi["order_item_id"] for oi in order_items}) == len(order_items)
    assert len({(oi["order_id"], oi["line_number"]) for oi in order_items}) == len(order_items)

    # Campaigns temporal & FK checks
    for c in campaigns:
        assert c["start_date"] <= c["end_date"]
        if c["target_product_id"] is not None:
            prod = prod_by_id[c["target_product_id"]]
            assert prod["launch_date"] <= c["start_date"]

    # Campaign events temporal & FK checks
    for e in camp_events:
        cust = cust_by_id[e["customer_id"]]
        camp = camp_by_id[e["campaign_id"]]
        assert cust["signup_date"] <= e["event_ts"].date()
        assert camp["start_date"] <= e["event_ts"].date() <= camp["end_date"]
        if e["product_id"] is not None:
            assert e["product_id"] in prod_by_id

    # Web/app events temporal & FK checks
    for e in web_events:
        cust = cust_by_id[e["customer_id"]]
        assert cust["signup_date"] <= e["event_ts"].date()
        if e["campaign_id"] is not None:
            assert e["campaign_id"] in camp_by_id
        if e["product_id"] is not None:
            prod = prod_by_id[e["product_id"]]
            assert prod["launch_date"] <= e["event_ts"].date()

    # Orders & order_items coherence (exact sum of line_total_usd == order_total_usd)
    line_sums: dict[str, float] = collections.defaultdict(float)
    for oi in order_items:
        order = ord_by_id[oi["order_id"]]
        prod = prod_by_id[oi["product_id"]]
        assert oi["quantity"] >= 1
        assert oi["discount_usd"] >= 0.0
        assert prod["launch_date"] <= order["order_ts"].date()
        expected_line = round(oi["quantity"] * oi["unit_price_usd"] - oi["discount_usd"], 2)
        assert abs(oi["line_total_usd"] - expected_line) < 1e-6
        line_sums[oi["order_id"]] = round(line_sums[oi["order_id"]] + oi["line_total_usd"], 2)

    for oid, order in ord_by_id.items():
        cust = cust_by_id[order["customer_id"]]
        assert cust["signup_date"] <= order["order_ts"].date()
        if order["campaign_id"] is not None:
            assert order["campaign_id"] in camp_by_id
        assert abs(order["order_total_usd"] - line_sums[oid]) < 1e-6


def test_statistical_realism_long_tail_baskets_and_organic_mix() -> None:
    tables = generate_dataset(GeneratorConfig(seed=42, scale="small"))
    n_cust = tables["customers"].num_rows
    orders = tables["orders"].to_pylist()
    items = tables["order_items"].to_pylist()

    ord_to_cust = {o["order_id"]: o["customer_id"] for o in orders}
    prod_buyers: dict[str, set[str]] = collections.defaultdict(set)
    ord_lines: collections.Counter[str] = collections.Counter()
    cust_orders: collections.Counter[str] = collections.Counter(o["customer_id"] for o in orders)

    for it in items:
        prod_buyers[it["product_id"]].add(ord_to_cust[it["order_id"]])
        ord_lines[it["order_id"]] += 1

    # Long-tail spread: flagship product >> niche product
    prevalences = sorted(len(prod_buyers[p["product_id"]]) / n_cust for p in tables["products"].to_pylist())
    assert prevalences[-1] >= 0.15, "Expected flagship product to reach >=15% of customers"
    assert prevalences[0] <= 0.03, "Expected niche long-tail product to have <=3% prevalence"

    # Multi-item baskets and repeat buyers exist
    assert sum(1 for n in ord_lines.values() if n >= 2) > 0
    assert sum(1 for n in cust_orders.values() if n >= 2) > 0

    # Mix of organic (campaign_id IS NULL) and campaign-referred orders
    organic_orders = sum(1 for o in orders if o["campaign_id"] is None)
    campaign_orders = len(orders) - organic_orders
    assert organic_orders > 0
    assert campaign_orders > 0
