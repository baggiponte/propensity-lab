"""Deterministic synthetic raw marketing & commerce event generator.

Generates low-granularity raw tables (customers, products, campaigns, campaign_events,
web_app_events, orders, order_items) with realistic statistical and business distributions:
- Long-tail product popularity (flagship ~20-35% customer reach down to niche <1-2% reach)
- Segment-level category/price preferences and correlated co-purchased baskets
- Heavy-tailed user activity (dormant, moderate, and power buyers)
- Monthly seasonality, campaign waves, and organic vs campaign-referred interactions
- Strict temporal coherence and referential integrity (no precomputed features, targets, or metrics)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import math
import random
from typing import Literal

import pyarrow as pa

from propensity_lab.schemas import SCHEMAS

ScaleName = Literal["small", "medium", "large"]

# (num_customers, num_months)
SCALE_PRESETS: dict[ScaleName, tuple[int, int]] = {
    "small": (1_000, 12),
    "medium": (5_000, 12),
    "large": (20_000, 18),
}

REGIONS = ("NA", "EU", "APAC", "LATAM")
REGION_WEIGHTS = (0.42, 0.31, 0.17, 0.10)

SEGMENTS = ("value_seeker", "everyday_home", "tech_enthusiast", "premium_member")
SEGMENT_WEIGHTS = (0.32, 0.33, 0.23, 0.12)

ACQUISITION_CHANNELS = ("organic_search", "paid_social", "referral", "affiliate", "email_partner")
ACQUISITION_WEIGHTS = (0.34, 0.26, 0.18, 0.12, 0.10)

AGE_BANDS = ("18-24", "25-34", "35-44", "45-54", "55+")
AGE_WEIGHTS = (0.14, 0.31, 0.26, 0.18, 0.11)

WEB_CHANNELS = ("web", "ios_app", "android_app")
WEB_CHANNEL_WEIGHTS = (0.52, 0.28, 0.20)

CAMPAIGN_CHANNELS = ("email", "paid_social", "push", "display", "search")
CHANNEL_COST_PER_SEND = {
    "email": 0.015,
    "push": 0.008,
    "display": 0.035,
    "paid_social": 0.065,
    "search": 0.110,
}

# Monthly demand seasonality multipliers (1=Jan .. 12=Dec)
MONTH_SEASONALITY = {
    1: 0.85,
    2: 0.82,
    3: 0.95,
    4: 1.02,
    5: 1.08,
    6: 0.96,
    7: 0.88,
    8: 0.90,
    9: 1.04,
    10: 1.12,
    11: 1.38,
    12: 1.48,
}

# 16 synthetic products across 4 categories with a strong long-tail base popularity weight
# (base_weight is internal to the simulation, not emitted as a column).
_PRODUCT_SPECS: tuple[dict[str, object], ...] = (
    # Flagship / high-prevalence products
    {
        "product_id": "PROD-001",
        "product_name": "Everyday Thermal Bottle",
        "category": "home_essentials",
        "subcategory": "drinkware",
        "unit_price_usd": 24.00,
        "price_tier": "budget",
        "launch_date": date(2023, 1, 10),
        "base_weight": 58.0,
    },
    {
        "product_id": "PROD-002",
        "product_name": "USB-C Fast Cable 2m",
        "category": "accessories",
        "subcategory": "cables",
        "unit_price_usd": 14.50,
        "price_tier": "budget",
        "launch_date": date(2023, 1, 10),
        "base_weight": 48.0,
    },
    {
        "product_id": "PROD-003",
        "product_name": "Smart Plug Mini",
        "category": "smart_devices",
        "subcategory": "power",
        "unit_price_usd": 29.00,
        "price_tier": "budget",
        "launch_date": date(2023, 2, 1),
        "base_weight": 38.0,
    },
    {
        "product_id": "PROD-004",
        "product_name": "Microfiber Care Kit",
        "category": "home_essentials",
        "subcategory": "cleaning",
        "unit_price_usd": 16.00,
        "price_tier": "budget",
        "launch_date": date(2023, 3, 15),
        "base_weight": 30.0,
    },
    # Mid-tier popularity products
    {
        "product_id": "PROD-005",
        "product_name": "LED Desk Lamp",
        "category": "home_essentials",
        "subcategory": "lighting",
        "unit_price_usd": 49.00,
        "price_tier": "mid",
        "launch_date": date(2023, 4, 1),
        "base_weight": 13.0,
    },
    {
        "product_id": "PROD-006",
        "product_name": "Portable Power Bank 20K",
        "category": "accessories",
        "subcategory": "charging",
        "unit_price_usd": 54.00,
        "price_tier": "mid",
        "launch_date": date(2023, 5, 1),
        "base_weight": 12.0,
    },
    {
        "product_id": "PROD-007",
        "product_name": "Smart Bulb 2-Pack",
        "category": "smart_devices",
        "subcategory": "lighting",
        "unit_price_usd": 38.00,
        "price_tier": "mid",
        "launch_date": date(2023, 6, 1),
        "base_weight": 10.5,
    },
    {
        "product_id": "PROD-008",
        "product_name": "Wireless Earbuds Lite",
        "category": "smart_devices",
        "subcategory": "audio",
        "unit_price_usd": 79.00,
        "price_tier": "mid",
        "launch_date": date(2023, 7, 15),
        "base_weight": 9.0,
    },
    {
        "product_id": "PROD-009",
        "product_name": "Travel Cable Organizer",
        "category": "accessories",
        "subcategory": "storage",
        "unit_price_usd": 28.00,
        "price_tier": "budget",
        "launch_date": date(2023, 9, 1),
        "base_weight": 8.0,
    },
    {
        "product_id": "PROD-010",
        "product_name": "Ergonomic Desk Mat",
        "category": "home_essentials",
        "subcategory": "workspace",
        "unit_price_usd": 34.00,
        "price_tier": "mid",
        "launch_date": date(2023, 10, 1),
        "base_weight": 7.0,
    },
    # Long-tail / niche low-prevalence products (<1-3% customer reach)
    {
        "product_id": "PROD-011",
        "product_name": "Device Care Plan 2Y",
        "category": "care_plans",
        "subcategory": "warranty",
        "unit_price_usd": 45.00,
        "price_tier": "mid",
        "launch_date": date(2023, 8, 1),
        "base_weight": 2.2,
    },
    {
        "product_id": "PROD-012",
        "product_name": "Home Mesh Router Kit",
        "category": "smart_devices",
        "subcategory": "networking",
        "unit_price_usd": 219.00,
        "price_tier": "premium",
        "launch_date": date(2024, 1, 15),
        "base_weight": 1.6,
    },
    {
        "product_id": "PROD-013",
        "product_name": "Air Quality Monitor Pro",
        "category": "smart_devices",
        "subcategory": "sensors",
        "unit_price_usd": 165.00,
        "price_tier": "premium",
        "launch_date": date(2024, 3, 1),
        "base_weight": 1.2,
    },
    {
        "product_id": "PROD-014",
        "product_name": "Whole-Home Protection Plan",
        "category": "care_plans",
        "subcategory": "warranty",
        "unit_price_usd": 119.00,
        "price_tier": "premium",
        "launch_date": date(2024, 4, 1),
        "base_weight": 0.9,
    },
    {
        "product_id": "PROD-015",
        "product_name": "Smart Door Lock Pro",
        "category": "smart_devices",
        "subcategory": "security",
        "unit_price_usd": 249.00,
        "price_tier": "premium",
        "launch_date": date(2024, 6, 1),
        "base_weight": 0.7,
    },
    {
        "product_id": "PROD-016",
        "product_name": "Solar Backup Power Dock",
        "category": "accessories",
        "subcategory": "charging",
        "unit_price_usd": 329.00,
        "price_tier": "premium",
        "launch_date": date(2024, 9, 1),
        "base_weight": 0.5,
    },
)

# Segment -> category preference multipliers
_SEGMENT_CATEGORY_AFFINITY: dict[str, dict[str, float]] = {
    "value_seeker": {
        "home_essentials": 1.25,
        "accessories": 1.20,
        "smart_devices": 0.70,
        "care_plans": 0.45,
    },
    "everyday_home": {
        "home_essentials": 1.55,
        "accessories": 0.95,
        "smart_devices": 0.80,
        "care_plans": 0.75,
    },
    "tech_enthusiast": {
        "home_essentials": 0.65,
        "accessories": 1.35,
        "smart_devices": 1.85,
        "care_plans": 1.15,
    },
    "premium_member": {
        "home_essentials": 1.00,
        "accessories": 1.10,
        "smart_devices": 1.45,
        "care_plans": 2.40,
    },
}

_SEGMENT_TIER_AFFINITY: dict[str, dict[str, float]] = {
    "value_seeker": {"budget": 1.50, "mid": 0.85, "premium": 0.30},
    "everyday_home": {"budget": 1.15, "mid": 1.10, "premium": 0.65},
    "tech_enthusiast": {"budget": 0.90, "mid": 1.25, "premium": 1.40},
    "premium_member": {"budget": 0.75, "mid": 1.20, "premium": 2.20},
}

# Co-purchase affinities: primary product_id -> list of (companion_product_id, weight)
_COPURCHASE_GRAPH: dict[str, tuple[tuple[str, float], ...]] = {
    "PROD-001": (("PROD-004", 0.55), ("PROD-009", 0.25), ("PROD-002", 0.20)),
    "PROD-002": (("PROD-006", 0.45), ("PROD-009", 0.35), ("PROD-003", 0.20)),
    "PROD-003": (("PROD-007", 0.55), ("PROD-002", 0.25), ("PROD-012", 0.12), ("PROD-015", 0.08)),
    "PROD-004": (("PROD-001", 0.50), ("PROD-005", 0.30), ("PROD-010", 0.20)),
    "PROD-005": (("PROD-010", 0.60), ("PROD-007", 0.25), ("PROD-002", 0.15)),
    "PROD-006": (("PROD-002", 0.55), ("PROD-009", 0.35), ("PROD-016", 0.10)),
    "PROD-007": (("PROD-003", 0.60), ("PROD-005", 0.25), ("PROD-012", 0.15)),
    "PROD-008": (("PROD-011", 0.45), ("PROD-002", 0.35), ("PROD-006", 0.20)),
    "PROD-009": (("PROD-002", 0.50), ("PROD-006", 0.35), ("PROD-001", 0.15)),
    "PROD-010": (("PROD-005", 0.55), ("PROD-002", 0.30), ("PROD-004", 0.15)),
    "PROD-011": (("PROD-008", 0.50), ("PROD-012", 0.25), ("PROD-013", 0.25)),
    "PROD-012": (("PROD-003", 0.45), ("PROD-007", 0.35), ("PROD-014", 0.20)),
    "PROD-013": (("PROD-003", 0.45), ("PROD-011", 0.35), ("PROD-014", 0.20)),
    "PROD-014": (("PROD-012", 0.40), ("PROD-015", 0.35), ("PROD-013", 0.25)),
    "PROD-015": (("PROD-003", 0.45), ("PROD-014", 0.35), ("PROD-012", 0.20)),
    "PROD-016": (("PROD-006", 0.50), ("PROD-002", 0.35), ("PROD-011", 0.15)),
}


@dataclass(frozen=True)
class GeneratorConfig:
    seed: int = 42
    scale: ScaleName = "small"
    customers: int | None = None
    months: int | None = None
    window_end: date = date(2025, 12, 31)

    @property
    def num_customers(self) -> int:
        return self.customers if self.customers is not None else SCALE_PRESETS[self.scale][0]

    @property
    def num_months(self) -> int:
        return self.months if self.months is not None else SCALE_PRESETS[self.scale][1]


def _add_months(d: date, offset: int) -> date:
    total = (d.year * 12 + (d.month - 1)) + offset
    year, month_idx = divmod(total, 12)
    return date(year, month_idx + 1, 1)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def _build_product_weights(segment: str, eligible_products: list[dict[str, object]]) -> list[float]:
    cat_mult = _SEGMENT_CATEGORY_AFFINITY[segment]
    tier_mult = _SEGMENT_TIER_AFFINITY[segment]
    return [
        float(p["base_weight"])
        * cat_mult[str(p["category"])]
        * tier_mult[str(p["price_tier"])]
        for p in eligible_products
    ]


def _weighted_choice(rng: random.Random, items: list[dict[str, object]], weights: list[float]) -> dict[str, object]:
    return rng.choices(items, weights=weights, k=1)[0]


def generate_dataset(config: GeneratorConfig | None = None) -> dict[str, pa.Table]:
    """Generate all seven raw tables as PyArrow tables."""
    cfg = config or GeneratorConfig()
    rng = random.Random(cfg.seed)

    window_end = cfg.window_end
    window_start = _add_months(date(window_end.year, window_end.month, 1), -(cfg.num_months - 1))

    # 1. Products (strip internal base_weight before emitting)
    product_specs = [dict(p) for p in _PRODUCT_SPECS]
    products_by_id = {str(p["product_id"]): p for p in product_specs}
    products_rows = [
        {k: v for k, v in p.items() if k != "base_weight"}
        for p in product_specs
    ]

    # 2. Customers with heavy-tailed latent activity rate
    customers_rows: list[dict[str, object]] = []
    customer_meta: dict[str, dict[str, object]] = {}

    earliest_signup = _add_months(window_start, -18)
    pre_window_days = max(1, (window_start - earliest_signup).days)
    total_signup_days = max(1, (window_end - timedelta(days=14) - earliest_signup).days)

    for idx in range(1, cfg.num_customers + 1):
        cid = f"CUST-{idx:06d}"
        # ~68% existing customers before window_start, ~32% newly acquired during the window
        if rng.random() < 0.68:
            signup_dt = earliest_signup + timedelta(days=rng.randint(0, pre_window_days))
        else:
            signup_dt = earliest_signup + timedelta(days=rng.randint(0, total_signup_days))

        region = rng.choices(REGIONS, weights=REGION_WEIGHTS, k=1)[0]
        segment = rng.choices(SEGMENTS, weights=SEGMENT_WEIGHTS, k=1)[0]
        acq_channel = rng.choices(ACQUISITION_CHANNELS, weights=ACQUISITION_WEIGHTS, k=1)[0]
        age_band = rng.choices(AGE_BANDS, weights=AGE_WEIGHTS, k=1)[0]
        email_opt_in = rng.random() < (0.82 if segment == "premium_member" else 0.70)

        # Heavy-tailed activity propensity: ~22% dormant, ~58% moderate, ~20% heavy buyers
        tier_roll = rng.random()
        if tier_roll < 0.22:
            activity_rate = rng.uniform(0.05, 0.25)
        elif tier_roll < 0.80:
            activity_rate = rng.lognormvariate(-0.15, 0.45)
        else:
            activity_rate = rng.lognormvariate(0.75, 0.40)

        if segment == "premium_member":
            activity_rate *= 1.35
        elif segment == "tech_enthusiast":
            activity_rate *= 1.15
        activity_rate = _clamp(activity_rate, 0.04, 5.5)

        customers_rows.append(
            {
                "customer_id": cid,
                "signup_date": signup_dt,
                "region": region,
                "segment": segment,
                "acquisition_channel": acq_channel,
                "age_band": age_band,
                "email_opt_in": email_opt_in,
            }
        )
        customer_meta[cid] = {
            "signup_date": signup_dt,
            "segment": segment,
            "email_opt_in": email_opt_in,
            "activity_rate": activity_rate,
            "preferred_channel": rng.choices(WEB_CHANNELS, weights=WEB_CHANNEL_WEIGHTS, k=1)[0],
            "purchased_products": set(),
        }

    # 3. Campaigns (mix of product-specific campaigns and NULL-target brand/seasonal waves)
    campaigns_rows: list[dict[str, object]] = []
    num_campaigns = max(12, min(30, cfg.num_months * 2))
    offer_specs = (
        ("none", 0.0, None),
        ("free_shipping", 0.0, "FREESHIP"),
        ("percent_off", 10.0, "SAVE10"),
        ("percent_off", 15.0, "SAVE15"),
        ("bundle_promo", 20.0, "BUNDLE20"),
        ("percent_off", 25.0, "FLASH25"),
    )

    for idx in range(1, num_campaigns + 1):
        camp_id = f"CAMP-{idx:03d}"
        channel = CAMPAIGN_CHANNELS[(idx - 1) % len(CAMPAIGN_CHANNELS)]
        # ~30% brand / multi-product campaigns (target_product_id = None)
        is_brand_campaign = (idx % 3 == 0)
        if is_brand_campaign:
            target_prod_id: str | None = None
            earliest_start = window_start
            label = "Seasonal Multi-Category"
        else:
            prod = product_specs[(idx - 1) % len(product_specs)]
            target_prod_id = str(prod["product_id"])
            earliest_start = max(window_start, prod["launch_date"])  # type: ignore[arg-type]
            label = str(prod["product_name"])

        latest_start = max(earliest_start, window_end - timedelta(days=18))
        span_days = max(0, (latest_start - earliest_start).days)
        start_dt = earliest_start + timedelta(days=rng.randint(0, span_days))
        duration = rng.randint(10, 35)
        end_dt = min(window_end, start_dt + timedelta(days=duration))

        offer_type, discount_pct, _ = offer_specs[rng.randrange(len(offer_specs))]
        # Boost holiday / Q4 discounts slightly
        if start_dt.month in (11, 12) and discount_pct < 15.0:
            offer_type, discount_pct = "percent_off", 20.0

        cost_per_send = CHANNEL_COST_PER_SEND[channel]
        # Budget scales with customer count and channel reach
        reach_factor = rng.uniform(0.18, 0.55)
        est_sends = max(50, int(cfg.num_customers * reach_factor))
        budget_usd = round(est_sends * cost_per_send * rng.uniform(1.05, 1.30), 2)

        campaigns_rows.append(
            {
                "campaign_id": camp_id,
                "campaign_name": f"{label} {channel.replace('_', ' ').title()} W{idx:02d}",
                "channel": channel,
                "target_product_id": target_prod_id,
                "offer_type": offer_type,
                "discount_pct": discount_pct,
                "start_date": start_dt,
                "end_date": end_dt,
                "cost_per_send_usd": cost_per_send,
                "budget_usd": budget_usd,
            }
        )

    # Counters for IDs
    cev_counter = 0
    wev_counter = 0
    sess_counter = 0
    ord_counter = 0
    oi_counter = 0

    campaign_events_rows: list[dict[str, object]] = []
    web_app_events_rows: list[dict[str, object]] = []
    orders_rows: list[dict[str, object]] = []
    order_items_rows: list[dict[str, object]] = []

    def _emit_session_and_maybe_order(
        *,
        cid: str,
        session_start_ts: datetime,
        campaign_id: str | None,
        campaign_discount: float,
        campaign_promo: str | None,
        seed_product_id: str | None,
        purchase_boost: float,
    ) -> None:
        nonlocal wev_counter, sess_counter, ord_counter, oi_counter

        meta = customer_meta[cid]
        segment = str(meta["segment"])
        channel = str(meta["preferred_channel"])
        sess_date = session_start_ts.date()

        eligible = [p for p in product_specs if p["launch_date"] <= sess_date]  # type: ignore[operator]
        if not eligible:
            return

        sess_counter += 1
        session_id = f"SESS-{sess_counter:08d}"

        # 1) Landing page_view (product_id is NULL)
        wev_counter += 1
        web_app_events_rows.append(
            {
                "event_id": f"WEV-{wev_counter:08d}",
                "event_ts": session_start_ts,
                "session_id": session_id,
                "customer_id": cid,
                "campaign_id": campaign_id,
                "channel": channel,
                "event_type": "page_view",
                "product_id": None,
            }
        )

        # Pick 1..4 viewed products weighted by segment affinity & long-tail popularity
        weights = _build_product_weights(segment, eligible)
        n_views = rng.choices((1, 2, 3, 4), weights=(0.35, 0.35, 0.20, 0.10), k=1)[0]
        viewed_products: list[dict[str, object]] = []
        if seed_product_id is not None and seed_product_id in products_by_id:
            seed_prod = products_by_id[seed_product_id]
            if seed_prod["launch_date"] <= sess_date:  # type: ignore[operator]
                viewed_products.append(seed_prod)

        while len(viewed_products) < n_views:
            cand = _weighted_choice(rng, eligible, weights)
            if cand["product_id"] not in {p["product_id"] for p in viewed_products}:
                viewed_products.append(cand)
            else:
                break

        cur_ts = session_start_ts
        for prod in viewed_products:
            cur_ts = cur_ts + timedelta(seconds=rng.randint(25, 240))
            wev_counter += 1
            web_app_events_rows.append(
                {
                    "event_id": f"WEV-{wev_counter:08d}",
                    "event_ts": cur_ts,
                    "session_id": session_id,
                    "customer_id": cid,
                    "campaign_id": campaign_id,
                    "channel": channel,
                    "event_type": "product_view",
                    "product_id": prod["product_id"],
                }
            )

        # Decide whether customer adds primary viewed product to cart
        season_mult = MONTH_SEASONALITY[sess_date.month]
        activity_rate = float(meta["activity_rate"])
        cart_logit = (
            -1.30
            + 0.48 * math.log(activity_rate + 0.35)
            + 0.35 * (season_mult - 1.0)
            + 0.025 * campaign_discount
            + purchase_boost
        )
        if rng.random() >= _sigmoid(cart_logit):
            return

        primary_prod = viewed_products[0]
        basket: list[dict[str, object]] = [primary_prod]

        # Co-purchase / multi-item basket generation
        companions = _COPURCHASE_GRAPH.get(str(primary_prod["product_id"]), ())
        if companions and rng.random() < (0.38 if segment in ("premium_member", "tech_enthusiast") else 0.28):
            comp_ids = [c[0] for c in companions]
            comp_weights = [c[1] for c in companions]
            comp_id = rng.choices(comp_ids, weights=comp_weights, k=1)[0]
            comp_prod = products_by_id[comp_id]
            if comp_prod["launch_date"] <= sess_date:  # type: ignore[operator]
                basket.append(comp_prod)

        # Occasional 3rd item for heavier baskets
        if len(viewed_products) >= 2 and rng.random() < 0.14:
            extra = viewed_products[1]
            if extra["product_id"] not in {p["product_id"] for p in basket}:
                basket.append(extra)

        for prod in basket:
            cur_ts = cur_ts + timedelta(seconds=rng.randint(20, 180))
            wev_counter += 1
            web_app_events_rows.append(
                {
                    "event_id": f"WEV-{wev_counter:08d}",
                    "event_ts": cur_ts,
                    "session_id": session_id,
                    "customer_id": cid,
                    "campaign_id": campaign_id,
                    "channel": channel,
                    "event_type": "add_to_cart",
                    "product_id": prod["product_id"],
                }
            )

        # Checkout start & order completion
        if rng.random() >= _sigmoid(0.35 + 0.02 * campaign_discount + 0.30 * purchase_boost):
            return

        cur_ts = cur_ts + timedelta(seconds=rng.randint(30, 240))
        wev_counter += 1
        web_app_events_rows.append(
            {
                "event_id": f"WEV-{wev_counter:08d}",
                "event_ts": cur_ts,
                "session_id": session_id,
                "customer_id": cid,
                "campaign_id": campaign_id,
                "channel": channel,
                "event_type": "checkout_start",
                "product_id": primary_prod["product_id"],
            }
        )

        # Place order
        if rng.random() >= 0.72:
            return

        order_ts = cur_ts + timedelta(seconds=rng.randint(45, 300))
        ord_counter += 1
        order_id = f"ORD-{ord_counter:08d}"

        order_total = 0.0
        for line_no, prod in enumerate(basket, start=1):
            unit_price = float(prod["unit_price_usd"])
            qty = 1 if prod["price_tier"] == "premium" else rng.choices((1, 2, 3), weights=(0.82, 0.14, 0.04), k=1)[0]
            gross = round(unit_price * qty, 2)
            discount_usd = round(gross * (campaign_discount / 100.0), 2) if campaign_discount > 0 else 0.0
            line_total = round(gross - discount_usd, 2)
            order_total = round(order_total + line_total, 2)

            oi_counter += 1
            order_items_rows.append(
                {
                    "order_item_id": f"OI-{oi_counter:08d}",
                    "order_id": order_id,
                    "line_number": line_no,
                    "product_id": prod["product_id"],
                    "quantity": qty,
                    "unit_price_usd": unit_price,
                    "discount_usd": discount_usd,
                    "line_total_usd": line_total,
                }
            )
            purchased_set: set[str] = meta["purchased_products"]  # type: ignore[assignment]
            purchased_set.add(str(prod["product_id"]))

        status = rng.choices(("completed", "returned", "cancelled"), weights=(0.91, 0.06, 0.03), k=1)[0]
        orders_rows.append(
            {
                "order_id": order_id,
                "customer_id": cid,
                "order_ts": order_ts,
                "channel": channel,
                "campaign_id": campaign_id,
                "promo_code": campaign_promo,
                "order_total_usd": order_total,
                "currency": "USD",
                "status": status,
            }
        )

    # 4. Simulate Campaign Waves -> campaign_events + campaign-referred web/app sessions & orders
    all_customer_ids = [str(c["customer_id"]) for c in customers_rows]
    promo_map = {
        ("free_shipping", 0.0): "FREESHIP",
        ("percent_off", 10.0): "SAVE10",
        ("percent_off", 15.0): "SAVE15",
        ("percent_off", 20.0): "HOLIDAY20",
        ("bundle_promo", 20.0): "BUNDLE20",
        ("percent_off", 25.0): "FLASH25",
    }

    for camp in campaigns_rows:
        camp_id = str(camp["campaign_id"])
        channel = str(camp["channel"])
        target_prod_id: str | None = camp["target_product_id"]  # type: ignore[assignment]
        offer_type = str(camp["offer_type"])
        discount_pct = float(camp["discount_pct"])
        start_dt: date = camp["start_date"]  # type: ignore[assignment]
        end_dt: date = camp["end_date"]  # type: ignore[assignment]
        promo_code = promo_map.get((offer_type, discount_pct))

        eligible_cids = [
            cid
            for cid in all_customer_ids
            if customer_meta[cid]["signup_date"] <= end_dt  # type: ignore[operator]
            and (channel != "email" or bool(customer_meta[cid]["email_opt_in"]))
        ]
        if not eligible_cids:
            continue

        # Varying campaign reach (15% to 45% of eligible customers)
        reach_frac = rng.uniform(0.15, 0.45)
        n_target = max(20, int(len(eligible_cids) * reach_frac))
        targeted = rng.sample(eligible_cids, k=min(len(eligible_cids), n_target))

        for cid in targeted:
            meta = customer_meta[cid]
            signup_dt: date = meta["signup_date"]  # type: ignore[assignment]
            eff_start = max(start_dt, signup_dt)
            span = max(0, (end_dt - eff_start).days)
            touch_date = eff_start + timedelta(days=rng.randint(0, span))
            touch_ts = datetime(
                touch_date.year,
                touch_date.month,
                touch_date.day,
                rng.randint(7, 20),
                rng.randint(0, 59),
                rng.randint(0, 59),
                tzinfo=timezone.utc,
            )

            activity_rate = float(meta["activity_rate"])
            segment = str(meta["segment"])
            is_messaging = channel in ("email", "push")

            # Initial delivery or impression event
            cev_counter += 1
            campaign_events_rows.append(
                {
                    "event_id": f"CEV-{cev_counter:08d}",
                    "event_ts": touch_ts,
                    "customer_id": cid,
                    "campaign_id": camp_id,
                    "channel": channel,
                    "product_id": target_prod_id,
                    "event_type": "delivery" if is_messaging else "impression",
                }
            )

            # Open event for email/push
            opened = False
            cur_ts = touch_ts
            if is_messaging:
                open_prob = _sigmoid(-1.1 + 0.55 * math.log(activity_rate + 0.3) + 0.02 * discount_pct)
                if rng.random() < open_prob:
                    opened = True
                    cur_ts = touch_ts + timedelta(minutes=rng.randint(5, 360))
                    cev_counter += 1
                    campaign_events_rows.append(
                        {
                            "event_id": f"CEV-{cev_counter:08d}",
                            "event_ts": cur_ts,
                            "customer_id": cid,
                            "campaign_id": camp_id,
                            "channel": channel,
                            "product_id": target_prod_id,
                            "event_type": "open",
                        }
                    )

            # Click event
            base_click_logit = -2.7 if not is_messaging else (-1.3 if opened else -9.0)
            seg_boost = 0.25 if (segment == "value_seeker" and discount_pct >= 15.0) else 0.0
            click_prob = _sigmoid(
                base_click_logit
                + 0.45 * math.log(activity_rate + 0.3)
                + 0.03 * discount_pct
                + seg_boost
            )
            if rng.random() < click_prob:
                click_ts = cur_ts + timedelta(seconds=rng.randint(15, 600))
                cev_counter += 1
                campaign_events_rows.append(
                    {
                        "event_id": f"CEV-{cev_counter:08d}",
                        "event_ts": click_ts,
                        "customer_id": cid,
                        "campaign_id": camp_id,
                        "channel": channel,
                        "product_id": target_prod_id,
                        "event_type": "click",
                    }
                )
                # Click leads to a campaign-referred web/app session shortly after
                _emit_session_and_maybe_order(
                    cid=cid,
                    session_start_ts=click_ts + timedelta(seconds=rng.randint(5, 90)),
                    campaign_id=camp_id,
                    campaign_discount=discount_pct,
                    campaign_promo=promo_code,
                    seed_product_id=target_prod_id,
                    purchase_boost=0.85,
                )

    # 5. Simulate Organic Web/App Sessions & Repeat Purchases across the time window
    # Generate organic sessions proportional to customer's activity_rate and active window length
    for cid in all_customer_ids:
        meta = customer_meta[cid]
        signup_dt = meta["signup_date"]
        eff_start = max(window_start, signup_dt)  # type: ignore[type-var]
        active_days = max(1, (window_end - eff_start).days)
        active_months = active_days / 30.0
        activity_rate = float(meta["activity_rate"])

        # Expected organic sessions over the active window (heavy-tailed across users)
        expected_sessions = activity_rate * active_months * 0.85
        n_sessions = int(expected_sessions) + (1 if rng.random() < (expected_sessions % 1.0) else 0)
        n_sessions = min(n_sessions, 36)

        for _ in range(n_sessions):
            sess_date = eff_start + timedelta(days=rng.randint(0, active_days))
            # Apply seasonal thinning so Q4 has naturally higher session density
            if rng.random() > MONTH_SEASONALITY[sess_date.month] / 1.48:
                continue
            sess_ts = datetime(
                sess_date.year,
                sess_date.month,
                sess_date.day,
                rng.randint(6, 23),
                rng.randint(0, 59),
                rng.randint(0, 59),
                tzinfo=timezone.utc,
            )
            # Occasional sequential affinity: if customer already bought something, seed a companion product
            purchased: set[str] = meta["purchased_products"]  # type: ignore[assignment]
            seed_pid: str | None = None
            if purchased and rng.random() < 0.35:
                prev_pid = rng.choice(sorted(purchased))
                comps = _COPURCHASE_GRAPH.get(prev_pid, ())
                if comps:
                    seed_pid = rng.choices([c[0] for c in comps], weights=[c[1] for c in comps], k=1)[0]

            _emit_session_and_maybe_order(
                cid=cid,
                session_start_ts=sess_ts,
                campaign_id=None,
                campaign_discount=0.0,
                campaign_promo=None,
                seed_product_id=seed_pid,
                purchase_boost=0.0,
            )

    # Sort event and order tables chronologically for clean inspection & compression
    campaign_events_rows.sort(key=lambda r: (r["event_ts"], r["event_id"]))
    web_app_events_rows.sort(key=lambda r: (r["event_ts"], r["event_id"]))
    orders_rows.sort(key=lambda r: (r["order_ts"], r["order_id"]))
    order_items_rows.sort(key=lambda r: (r["order_id"], r["line_number"]))

    raw_tables = {
        "customers": customers_rows,
        "products": products_rows,
        "campaigns": campaigns_rows,
        "campaign_events": campaign_events_rows,
        "web_app_events": web_app_events_rows,
        "orders": orders_rows,
        "order_items": order_items_rows,
    }
    return {
        name: pa.Table.from_pylist(rows, schema=SCHEMAS[name])
        for name, rows in raw_tables.items()
    }
