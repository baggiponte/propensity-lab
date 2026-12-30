# Business Brief — Vespera Commerce Marketing & Growth

**From:** Marketing & Growth Leadership, Vespera Commerce  
**To:** Analytics Engineering & Data Science  
**Subject:** Commercial Reporting, Campaign Efficiency, and Next-Product Propensity

---

## Context

Vespera Commerce sells consumer home essentials, smart devices, accessories, and optional device care plans across web and mobile apps. Our operational systems land seven raw tables: customer profiles, the product catalog, campaign metadata, raw campaign touchpoint events, raw web/app interaction events, order headers, and order line items.

We want to build a trustworthy analytics foundation and eventually support a multilabel next-product propensity model. Today, different teams pull ad-hoc extracts from the raw tables and routinely disagree on numbers.

---

## Stakeholder Questions

### 1. Customer Acquisition & Engagement Trends
- How is customer acquisition evolving over time across regions, segments, and acquisition channels?
- How does ongoing customer activity (browsing, product views, cart activity, repeat ordering) vary across segments and throughout the year?
- How much of our site/app traffic and ordering activity is organic versus tied to marketing campaigns?

### 2. Campaign Efficiency Across Segments, Channels, and Time
- Which channels, offer types, and campaign waves drive incremental engagement and purchases, and how does efficiency vary across customer segments and seasons?
- How should we evaluate campaign spend against commercial outcomes when some campaigns target a specific product and others are brand/multi-category promotions?
- How should cancelled and returned orders be treated when reporting commercial performance?

### 3. Grain Discipline & Avoiding Double Counting
- Orders can contain multiple line items (`orders` vs. `order_items`), and a single customer can receive multiple touches from multiple campaigns (`campaign_events`) and generate many sessions (`web_app_events`) before purchasing.
- We have previously seen reports inflate order totals by joining order headers directly to line items or campaign events. How should the core models and semantic layer be structured so analysts can slice by product, category, channel, campaign, and customer segment without fan-out or double counting?

### 4. Multilabel Next-Product Propensity Framing
- The lifecycle team wants to rank customers by their likelihood to purchase each product (or product family) over an upcoming window, so we can target campaigns more selectively instead of blasting everyone.
- Before training any model, we need a clear, leak-free modeling design:
  - What observation dates / point-in-time feature cutoffs make sense given our seasonality and repeat-purchase cadence?
  - What target horizon should define a positive purchase outcome, and how should prior ownership or repeat purchases be handled?
  - Our catalog has a strong long tail — a few flagship products are bought by many customers, while premium hardware and protection plans are bought by only a small fraction of the base. How should we think about class prevalence, evaluation, and product grouping for rare items?

---

## Scope Note

This brief intentionally states **business questions, not technical specifications**. Defining the exact metric semantics, staging/mart layers, attribution rules, feature cutoffs, and semantic models is part of the modeling exercise.
