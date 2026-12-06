# Brief — local price analytics on the full history (v1)

Status: READY for Sonnet. Written 2026-12-05 by Opus (session mp-local-analytics).
Plan: cost over time, differences between networks and stores, price variability.
Scope v1: "clear data" only. The same `product_id` is the same item. Name, bundle and pack matching are out of scope.

## Goal

Build a fresh local analytics tool in `analytics/`:
1. `analytics/build_panel.py` reads one source DB and writes a compact derived DB.
2. `analytics/build_json.py` reads the derived DB and writes small JSON files.
3. `analytics/site/` holds six static pages that read the JSON files.

Do not extend `generate_site.py` or `site/`. They are the old site. The owner allowed a fresh start.

## Inputs and disk rules

| Role | Path | Open with |
|---|---|---|
| Prototype source (VPS restore, 2026-10-06 → 2026-12-05 observations) | `/Volumes/DCx2/tmp/prices-vps-2026-12-05.db` | `file:…?immutable=1` |
| Final source (full history, 2026-04-17 → 2026-12-05) | `/Volumes/DCx2/tmp/prices-full-merge.db` | **Only after session mp-local-0512 says "merge verified".** Then `file:…?mode=ro` (or `immutable=1` if nothing writes it). |
| Derived DB | `data/analytics.db` (Mac internal disk, gitignored) | read-write |

- DCx2 is a USB 2 SSD (about 40 MB/s). It has about 12 GB free while the merge runs. **Write nothing to DCx2.**
- The Mac disk has about 24 GB free. Keep `data/analytics.db` below 2 GB. Keep SQLite temp files below 5 GB. Stop and ask if a step needs more.
- Read each source table **sequentially, once**. A full scan of `prices_current` (18.3M rows) took 2 min 51 s. Lookups by `product_id` cause random reads: 8 products (91k rows) took 85 s. Do not stream `prices` in index order.
- Do not touch the VPS. Do not open `/Volumes/geana`.

## Data facts (measured 2026-12-05; these are the design basis)

1. **`prices` holds changes, not daily observations.** `db.insert_price` (`db.py:406`) writes a row only when the price or promo differs from `prices_current`. An unchanged price only bumps `prices_current.last_checked_at`. `prices.last_checked_at` equals `fetched_at` in 99.7 % of rows, so it carries no information.
2. **The price on day D** is the latest posting for that product×store that started on or before D. The last posting ends at `prices_current.last_checked_at`. After that day the product is "not seen" in that store (delisted, or the store was not fetched).
3. **Posting start day.** Lag = `date(fetched_at) − date(price_date)`:
   - For PROFI, Mega, Carrefour, Auchan, Cora and Selgros, p50 is 0 days and p90 is 1 day.
   - For LIDL, p90 is 127 days and 15 % of rows exceed 7 days (the known frozen `price_date`, `docs/backlog.md`).
   - For PENNY and SUPECO, 9 % of rows exceed 7 days.
   - Old rows that sentinel propagation re-inserted on 2026-10-30 carry an Apr–Aug `price_date` with a late `fetched_at`.

   **Rule: `start_day = date(price_date)` if lag ≤ 3 days, else `date(fetched_at)`.** This places stale and copied rows on the day they were observed. Record the share of rows that use each branch, per network.
4. **Collapse** consecutive postings of one product×store that have the same price and promo. In the sample, 27 % of consecutive postings had the same price.
5. **`price_date` formats.** The VPS restore has only `YYYY-MM-DD HH:MM`, with two slots per day (04:00 and 20:00). The full history can also hold `DD.MM.YYYY HH:MM`. Parse both. Never sort or compare `price_date` as text.
6. **Lost changes.** If the price changes and `price_date` does not, `ON CONFLICT … DO UPDATE` keeps the old price in `prices` (`db.py:440`). In the sample, 471 of 29,922 current rows (1.6 %) differ from the history row with the same `price_date`. Use `prices_current` as the last posting when it differs. Count these cases.
7. **Propagated copies cannot be found through `fetched_at`.** All stores in one API response share one `fetched_at`, so real rows and copied rows look the same. Consequence: store-level dispersion in Tier-A networks (PENNY, LIDL, KAUFLAND, SUPECO) is understated. Label the store pages for those networks with this caveat. Do not try to separate copies in v1.
8. **`unit` is dirty.** For example, Jacobs 250 g is `pcs` at PENNY and `kg` at PROFI. Do not filter on `unit`. Trust `product_id`, and drop price outliers instead (fact 10).
9. **`promo` is a network-specific text flag** (`OFERTA SPECIALA`, `Promo`, `Este in promotie`, `Promotion`). There is no old price. `promo_flag = promo <> ''`. Promo depth = promo price / the last non-promo price of the same product×store.
10. **Outliers.** Use the median rule of the old build: drop a network price outside 0.30–3.0× the cross-network median for that product and day. Also drop rows that `price_flags` marks (`outlier_price`, `price_spike`).
11. **Panel size** (`prices_current`): 93,145 products have a price. 69,211 are in one network only. 23,930 are in ≥ 2 networks, 6,054 are in ≥ 5, and 96 are in all 10. Network ids are barcodes for LIDL, Carrefour, Mega and Cora. Use `networks.py` (`short`, `is_b2b`) and `config/networks.json` for names. Exclude SELGROS (B2B) from all consumer comparisons.

## Step 1 — `analytics/build_panel.py`

Flags: `--db PATH` (required), `--out data/analytics.db`, `--since YYYY-MM-DD`, `--limit-products N`, `--debug`. Debug mode logs row counts and timings per stage.

Tables (store days as integers, days since 2026-01-01; store prices as REAL):
- `postings(product_id, store_id, start_day, end_day, price, promo_flag)`, WITHOUT ROWID, PK `(product_id, store_id, start_day)`. These are the collapsed step functions (facts 2–6). `end_day` is exclusive. Measure the size. If it exceeds about 1.2 GB, keep only panel products (≥ 2 consumer networks).
- `stores_dim(store_id, network_id, uat_id, county, lat, lon, type_name, is_active)`. Take the county from `core-assets` if a UAT → county map exists there (read `../core-assets/docs/projects.md` first). Otherwise leave it NULL and log it.
- `products_dim(product_id, name, categ_id, categ_name, n_networks, n_stores)`.
- `net_day(day, product_id, network_id, n_stores, p_min, p_med, p_max, promo_share)` for panel products. If the daily grain is too large, use weekly (Monday) and record the choice.
- `build_meta(key, value)`: source path, source max dates, rule shares (fact 3), lost-change count (fact 6), and row counts.

## Step 2 — `analytics/build_json.py` → `analytics/site/data/*.json`

Use the same method for every index, and write it down in `docs/analytics-methods.md`.
1. **Cost over time (`cost.json`)**
   - Build a chained Jevons index: the geometric mean of the day-to-day price relatives of `p_med`, over matched products (products present on both days). Make one index overall, one per network and one for each of the top 12 categories. Base = 100 on the first comparable day.
   - Add a monthly fixed-panel check: products present in every month.
   - Add the basket cost per basket in `config/baskets.json`, computed with the logic of `build_cpi.py` (`score_basket_cheapest`). Add a carry-forward of each item's price for at most 14 days. A day counts only if cost-weighted coverage is ≥ 80 %.
   - Overlay Eurostat HICP from `official_cpi` as the month-on-month rate of change only.
2. **Network differences (`retele.json`)**
   - The price level per network per month is the geometric mean of `p_med / cross-network median` on common products.
   - Make one level overall and one per category.
   - Build a pairwise matrix (A vs B, common products only). Put the count of common products beside each number.
3. **Store differences (`magazine.json`)**
   - Per store, compute the geometric mean of the store price / network `p_med` over the last 30 days.
   - Show the distribution per network, plus a median per county.
   - Classify each network as "uniform" or "regional". Use the 2026-06-22 thresholds in `docs/price-similarity-2026-06-22.md`.
   - Add the Tier-A caveat (fact 7).
4. **Variability (`variabilitate.json`)**
   - Change frequency: postings per product×store per 30 days, per network and per category.
   - Changes: up vs down share, and the size distribution.
   - Promo: promo share and promo depth per network.
   - Within-network spread: the CV of store prices.
   - Top 50 most volatile panel products, with a product's CV over time.
5. **Data quality (`calitate.json`)**: postings per day per network, the rule shares, lost changes, panel coverage per day, and the stores seen per day.

Keep every JSON file below about 2 MB. Round prices to 2 decimals and indices to 1.

## Step 3 — `analytics/site/`

Build six pages: `index.html`, `cost.html`, `retele.html`, `magazine.html`, `variabilitate.html` and `metodologie.html`.
- Use plain HTML, one shared `style.css` and one small `app.js` (fetch helpers, number formatting with `ro-RO`, nav).
- Draw charts with Observable Plot from a CDN (ESM).
- Write all copy in Romanian: short sentences, active voice, one term for each concept.
- Show `n` (products, stores) and the coverage beside every chart.
- `metodologie.html` explains the methods and shows `calitate.json`.

Out of scope: the product explorer (phase 2), notebooks (phase 2) and publishing (needs the owner's yes).

## Verification

1. Run `--limit-products 500` on the VPS restore. It must finish in minutes. Then do a full run on the restore. Record the timings and the row counts.
2. Run these checks:
   - Every index is 100 on its base day.
   - The Tier-A networks show a small store spread.
   - The network ranking points the same way as the current `site/data/baskets/camara.json`.
   - Our food index and HICP CP01 move by the same order of size per month.
3. Serve `analytics/site/` with `python -m http.server`. Take a `npx playwright` screenshot of each page. No console errors are allowed.
4. After mp-local-0512 reports "merge verified", do a full run on `prices-full-merge.db`. Report the timings.

## Stop and ask

Stop and report if any of these happens:
- A step would change `db.py`, the fetchers, `generate_site.py`, the VPS or another project.
- `data/analytics.db` would exceed 2 GB.
- Fact 3 or fact 6 proves wrong on the full history.

In the report, say what you measured and what you assumed. Add an entry to `docs/activity-log.md` (Done / Hard / Decided). Add the open items to `docs/backlog.md`.
