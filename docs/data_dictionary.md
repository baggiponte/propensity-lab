# Data Dictionary

All seven tables represent **raw operational and event data**. There are no precomputed feature snapshots, ML target/label columns, or aggregated metric tables.

## Table Summary & Grains

| Table | Grain (1 row per...) | Primary Key | Foreign Keys |
| :--- | :--- | :--- | :--- |
| `customers` | Customer | `customer_id` | — |
| `products` | Catalog product | `product_id` | — |
| `campaigns` | Marketing campaign | `campaign_id` | `target_product_id` -> `products.product_id` (nullable) |
| `campaign_events` | Raw campaign touchpoint event | `event_id` | `customer_id` -> `customers.customer_id`, `campaign_id` -> `campaigns.campaign_id`, `product_id` -> `products.product_id` (nullable) |
| `web_app_events` | Raw web/app interaction event | `event_id` | `customer_id` -> `customers.customer_id`, `campaign_id` -> `campaigns.campaign_id` (nullable), `product_id` -> `products.product_id` (nullable) |
| `orders` | Order header | `order_id` | `customer_id` -> `customers.customer_id`, `campaign_id` -> `campaigns.campaign_id` (nullable) |
| `order_items` | Order line item (`order_id` + `line_number`) | `order_item_id` | `order_id` -> `orders.order_id`, `product_id` -> `products.product_id` |

---

## Column Specifications

### `customers`
| Column | Type | Nullable | Description |
| :--- | :--- | :---: | :--- |
| `customer_id` | `string` | No | Unique customer identifier (`CUST-000001`). |
| `signup_date` | `date` | No | Date the customer created an account. |
| `region` | `string` | No | Geographic region (`NA`, `EU`, `APAC`, `LATAM`). |
| `segment` | `string` | No | Customer segment (`value_seeker`, `everyday_home`, `tech_enthusiast`, `premium_member`). |
| `acquisition_channel` | `string` | No | Initial acquisition source (`organic_search`, `paid_social`, `referral`, `affiliate`, `email_partner`). |
| `age_band` | `string` | No | Age bracket (`18-24`, `25-34`, `35-44`, `45-54`, `55+`). |
| `email_opt_in` | `boolean` | No | Whether the customer opted in to marketing emails. |

### `products`
| Column | Type | Nullable | Description |
| :--- | :--- | :---: | :--- |
| `product_id` | `string` | No | Unique product identifier (`PROD-001` .. `PROD-016`). |
| `product_name` | `string` | No | Human-readable product name. |
| `category` | `string` | No | Top-level category (`home_essentials`, `smart_devices`, `accessories`, `care_plans`). |
| `subcategory` | `string` | No | Product subcategory. |
| `unit_price_usd` | `double` | No | Standard list unit price in USD. |
| `price_tier` | `string` | No | Price tier (`budget`, `mid`, `premium`). |
| `launch_date` | `date` | No | Date the product became available in the catalog. |

### `campaigns`
| Column | Type | Nullable | Description |
| :--- | :--- | :---: | :--- |
| `campaign_id` | `string` | No | Unique campaign identifier (`CAMP-001`). |
| `campaign_name` | `string` | No | Descriptive campaign wave name. |
| `channel` | `string` | No | Marketing channel (`email`, `paid_social`, `push`, `display`, `search`). |
| `target_product_id` | `string` | Yes | Promoted product, or `NULL` for brand / multi-category campaigns. |
| `offer_type` | `string` | No | Offer structure (`none`, `free_shipping`, `percent_off`, `bundle_promo`). |
| `discount_pct` | `double` | No | Percentage discount offered (`0.0` to `25.0`). |
| `start_date` | `date` | No | Campaign start date. |
| `end_date` | `date` | No | Campaign end date (`>= start_date`). |
| `cost_per_send_usd` | `double` | No | Unit delivery/impression cost in USD for the channel. |
| `budget_usd` | `double` | No | Planned campaign budget in USD. |

### `campaign_events`
| Column | Type | Nullable | Description |
| :--- | :--- | :---: | :--- |
| `event_id` | `string` | No | Unique event identifier (`CEV-00000001`). |
| `event_ts` | `timestamp(us, UTC)` | No | Event timestamp in UTC. |
| `customer_id` | `string` | No | Targeted customer (`customers.customer_id`). |
| `campaign_id` | `string` | No | Campaign (`campaigns.campaign_id`). |
| `channel` | `string` | No | Channel matching `campaigns.channel`. |
| `product_id` | `string` | Yes | Promoted product (`campaigns.target_product_id`), `NULL` for brand campaigns. |
| `event_type` | `string` | No | Touchpoint event (`delivery`, `open`, `click` for email/push; `impression`, `click` for paid channels). |

### `web_app_events`
| Column | Type | Nullable | Description |
| :--- | :--- | :---: | :--- |
| `event_id` | `string` | No | Unique event identifier (`WEV-00000001`). |
| `event_ts` | `timestamp(us, UTC)` | No | Event timestamp in UTC. |
| `session_id` | `string` | No | Session identifier grouping sequential events (`SESS-00000001`). |
| `customer_id` | `string` | No | Customer (`customers.customer_id`). |
| `campaign_id` | `string` | Yes | Referring campaign (`campaigns.campaign_id`), or `NULL` for organic sessions. |
| `channel` | `string` | No | Client surface (`web`, `ios_app`, `android_app`). |
| `event_type` | `string` | No | Interaction type (`page_view`, `product_view`, `add_to_cart`, `checkout_start`). |
| `product_id` | `string` | Yes | Interacted product (`NULL` for generic `page_view` events). |

### `orders`
| Column | Type | Nullable | Description |
| :--- | :--- | :---: | :--- |
| `order_id` | `string` | No | Unique order identifier (`ORD-00000001`). |
| `customer_id` | `string` | No | Ordering customer (`customers.customer_id`). |
| `order_ts` | `timestamp(us, UTC)` | No | Order placement timestamp in UTC. |
| `channel` | `string` | No | Order surface (`web`, `ios_app`, `android_app`). |
| `campaign_id` | `string` | Yes | Referring campaign (`campaigns.campaign_id`), or `NULL` for organic orders. |
| `promo_code` | `string` | Yes | Promo code applied at checkout, if any. |
| `order_total_usd` | `double` | No | Order total in USD (equals the sum of `order_items.line_total_usd` for the order). |
| `currency` | `string` | No | ISO currency code (`USD`). |
| `status` | `string` | No | Order status (`completed`, `returned`, `cancelled`). |

### `order_items`
| Column | Type | Nullable | Description |
| :--- | :--- | :---: | :--- |
| `order_item_id` | `string` | No | Unique line-item identifier (`OI-00000001`). |
| `order_id` | `string` | No | Parent order (`orders.order_id`). |
| `line_number` | `int32` | No | 1-based line position within the order. |
| `product_id` | `string` | No | Purchased product (`products.product_id`). |
| `quantity` | `int32` | No | Units purchased (`>= 1`). |
| `unit_price_usd` | `double` | No | Catalog unit price at time of order. |
| `discount_usd` | `double` | No | Line-level discount amount in USD (`>= 0`). |
| `line_total_usd` | `double` | No | Net line total (`quantity * unit_price_usd - discount_usd`). |

---

## Temporal & Referential Integrity Guarantees

All generated tables are clean and internally consistent:
- Every foreign key references an existing primary key in its parent table (when non-null).
- `products.launch_date <= campaigns.start_date <= campaigns.end_date` for product-targeted campaigns.
- `customers.signup_date <= event_ts` for all `campaign_events` and `web_app_events`.
- `campaigns.start_date <= campaign_events.event_ts <= campaigns.end_date` (with `delivery`/`impression` preceding `open` and `click`).
- `customers.signup_date <= orders.order_ts`, and `products.launch_date <= orders.order_ts` for all ordered items.
- `orders.order_total_usd` equals the exact sum of `order_items.line_total_usd` for each `order_id`.

## Statistical Properties

The simulation models realistic commercial behavior without precomputing features or labels:
- **Long-tail product popularity:** Flagship items are bought by a large share of customers while premium/niche items have low prevalence (<1–2% of customers).
- **Segment & basket structure:** Customer segments have distinct category and price-tier preferences; companion products are frequently co-purchased in multi-item orders and repeat orders over time.
- **Uneven activity & seasonality:** Customer activity is heavy-tailed (dormant, moderate, and power buyers), with seasonal variation across the year and a mix of organic and campaign-driven sessions and orders.
