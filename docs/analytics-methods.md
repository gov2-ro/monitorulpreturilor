# Analytics methods (local analytics, v1)

Code: `analytics/build_panel.py`, `analytics/build_json.py`, `analytics/site/`. Brief: `docs/briefs/2026-12-05-local-analytics.md`.
Scope: products with the same `product_id` are the same item. The tool does not match names or packs.

## Data model
- `prices` holds changes, not daily observations. The price on day D is the last posting that started on or before D. The last posting ends at `prices_current.last_checked_at` (end day is exclusive).
- Start day of a posting: `date(price_date)` if `date(fetched_at) - date(price_date)` is at most 3 days. Otherwise `date(fetched_at)`. The shares of both branches are in `calitate.json` and `build_meta`.
- A posting with the same price and promo as the one before it is merged.
- `prices_current` is the last posting when it differs from history. Same `price_date` with another price is a "lost change" (counted). Other differences are counted as `cur_mismatch_other`.
- `price_date` parser accepts `YYYY-MM-DD HH:MM` and `DD.MM.YYYY HH:MM`.
- Rows flagged `outlier_price` or `price_spike` and rows with price <= 0 are dropped. Selgros (B2B) is excluded from all consumer series.
- Days are integers since 2026-01-01.

## Network panel (`net_day`)
- Zombie-promo rule (v1.2): a posting with `promo_flag = 1` is valid for at most 60 days after its start day (`build_panel.py --promo-max-days`, constant `PROMO_MAX_DAYS`). After that the product-store counts as "not seen" until the next posting. Non-promo postings are unchanged. The rule applies where postings become `net_day`, `store_rel` and `prod_net_cv`; baskets and indices read `net_day`. The `postings` table stays raw. Cost: a real promo longer than 60 days is dropped after day 60.
- Grain: weekly (Monday). A daily grain is too large (about 20 M rows). Chosen to keep `analytics.db` small.
- Per product, network and week: store count, min, median, max, promo share. Panel products: at least 2 consumer networks in `prices_current`.
- Outlier rule A (panel build): drop a store price outside 0.30-3.0 times the cross-network median (median of network medians) for the product and week.

## Indices
- v1.3: network comparisons use regular (non-promo) prices. `net_day` keeps `p_med` (all live postings) and adds `p_med_reg` and `n_reg` (live non-promo postings). Levels, the pairwise matrix, the chain index and baskets read `p_med_reg`; a network with no regular price for a product that week has no cell (no fallback). Promo frequency and depth stay on the variability page (promo price / previous regular price of the same product-store). Reason: Penny promo prices of 0.3-0.4 times the median (card or multi-buy unit prices) cannot be interpreted.
- Rule B (build_json, applies to every level, pair, index and basket): drop a network `p_med` outside 0.5-2.0 times the cross-network median of the same product and week. It lives in the temp table `nd`. `retele.json` shows the geometric mean and the median of the ratios.
- Cost index: chained Jevons index. Each week: geometric mean of `p_med(t) / p_med(t-1)` over matched product-network items. Relatives outside 0.5-2.0 are dropped. Weeks with fewer than 2,000 matched items (all) or 300 (network, category) are marked low coverage and drawn grey. Base 100 = first week with at least 300 matched items (all) or 100 (network, category). Top 12 categories by matched items.
- Monthly fixed panel: monthly mean of `p_med`; items present in every month with at least 10 % of the peak item count; geometric mean relative to the first month.
- Basket (weekly, from `nd`): the price of an item in a network is its `p_med`. The national line is the cheapest network `p_med` per item. A week counts only when every basket item has a price (carry-forward at most 14 days). The cost is not scaled. Network ranking uses the latest week and only the items that all ranked networks have (networks with fewer than half the items, then the one with the fewest items, are dropped until at least 60 % of the items are common). `calitate.json` lists week-to-week jumps above 15 %.
- HICP: Eurostat `official_cpi` (CP00, CP01). Compared as month-on-month rate only.
- Network level: per month, geometric mean of `p / cross-network median` over products in at least 2 networks (monthly mean of weekly `p_med`). 100 = median. Pairwise matrix: last 4 weeks, common products only, with counts.
- Store level: geometric mean of store price / network `p_med` over the Mondays of the last 30 days. The reference needs at least 3 stores of the network that week. Stores need 30 products.
- Network class from the latest-week product spread (max-min)/min: A "uniform" > 80 % within 1 %. C "regional" < 50 % within 5 % or > 20 % above 10 %. B "mixed" otherwise (thresholds of `docs/price-similarity-2026-06-22.md`).
- Variability: price changes (same promo state) per product-store per 30 days; up/down share; size bins; promo share (promo days / observed days); promo depth = promo price / previous non-promo price at promo start; CV of store prices per product-network (latest week); top 50 products by mean CV of network `p_med` (26 weeks, >= 8 weeks, >= 2 networks).

## Known limits
- Tier-A networks (Penny, Lidl, Kaufland, Supeco) have propagated copies. Store dispersion is understated. The copies cannot be found through `fetched_at`.
- `unit` is not used.
- History before the VPS retention cutoff (45 days) is missing in the VPS restore. Pairs unchanged since then have only the `prices_current` row.
- HICP: after `build_panel.py`, run `fetch_official_cpi.py --db data/analytics.db` (it accepts `--db`; Eurostat, no auth). `official_cpi` in `analytics.db` has a UNIQUE key for this.
- Zombie promos: a promo price that no fetch changed for months stays in `prices_current`. The 60-day promo rule removes them from `net_day`; `postings` keeps them.
- Category names repeat; duplicates show "Name (Parent #id)".
- Basket items without any price in the data get weight 0 (small samples only).
