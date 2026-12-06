# Brief — analytics level 2: products, geography, availability

Status: READY. Written 2026-12-06 by Opus (session mp-local-analytics).
The owner asked: "browse products, see where they are cheaper; geographical price differences; town size; product
availability across networks and shops. You ask the questions, based on the data, then let Opus answer/build."
Builder: an Opus agent (the owner asked for Opus on this one). Same rules as `docs/briefs/2026-12-05-local-analytics.md`.

## What exists (read these first)

- `analytics/build_panel.py` → `data/analytics.db` (1.7 GB): `postings` (49.7M collapsed step functions,
  product×store), `net_day` (weekly, panel products, p_med/p_med_reg/promo_share), `stores_dim` (4,238 stores; `uat_id`
  is SIRUTA; county from core-assets), `products_dim` (111,004), `store_rel`, `prod_net_cv`, `promo_agg`, `build_meta`.
- `analytics/build_json.py` → `analytics/site/data/*.json` (small, untracked). `analytics/site/` = 6 pages, the
  "shelf label" design: `docs/briefs/2026-12-06-analytics-ui-design.md` (follow it for every new page).
- `docs/analytics-methods.md` — the methods. Rule B outliers, regular prices for level comparisons, median headlines.
- Source: `/Volumes/DCx2/tmp/prices-full-merge.db` (18.8 GB, verified; open `?immutable=1`; USB 2, about 40 MB/s).

## Measured facts for this brief (2026-12-06)

1. All 4,107 active stores join `core-assets/data/geo/uat-populatie.csv` on `stores_dim.uat_id = siruta` (0 unmatched).
   Stores by town size: <5k 349, 5–20k 838, 20–100k 932, 100–300k 1,160, >300k 828. Rural communes: 798 stores.
2. Within-network store index (`store_rel`, last 30 days, median of stores with ≥ 50 products), by town size:
   PROFI <5k **103.4** (310 stores) vs 99.7–100.0 elsewhere. Mega 5–20k **98.1** vs 100.4 in cities.
   Carrefour >300k **102.3** vs 99.0 in 5–20k. Kaufland, Penny, Lidl, Supeco ≈ 100.0 everywhere.
3. The flat Tier-A result (Kaufland, Penny, Lidl, Supeco) is an artefact: `fetch_prices.py` copies 2–3 sentinel
   stores' prices to all other stores, except on the weekly ISO full-scan run. **Store-level geography for Tier-A
   networks is valid only on observations from full-scan runs.** `postings` does not keep `fetched_at`; a full-scan
   subset needs one more sequential pass over the source (allowed, see Disk).
4. `fetch_prices.py` asks every anchor for all products in batches of 200 (a "ghost filter" drops never-seen products
   except on full-scan runs). The API returns at most 50 stores per response, **ordered by price**. Dense clusters are
   split, but a truncated response drops the most expensive stores first. So "not seen" ≠ "not sold", and truncation
   can make big cities look cheaper. Measure this before you trust city-level or availability numbers.
5. Store format is in `stores_dim.type_name` (Supermarket & Discounter / Supermarket / Hypermarket / Cash & Carry) and
   probably in the store name (Profi Loco/City/Super, Mega Image Shop&Go). Town size and format are confounded.

## The questions (answer each with numbers, n and coverage; say what is an artefact)

### A. Products: "where is it cheaper?"
- A1. For one product: what does it cost in each network now (regular and promo), and how did that move week by week?
- A2. Which network is cheapest for this product most of the time (share of weeks cheapest, on regular prices)?
- A3. Within a network, which stores or counties are cheapest for it, and by how much (lei and %)?
- A4. How often is it on promo, how deep, and in which network? Is the promo price lower than the cheapest regular price
  elsewhere?
- A5. Products with the largest gap between networks (median regular price, ≥ 3 networks): a "best savings" list per
  category, with the gap in lei and %.

### B. Geography
- B1. Within one network, does the same product cost more in some counties or regions? Use non-Tier-A networks
  directly; use Tier-A only on full-scan observations (fact 3). Show a county map and a ranked list per network.
- B2. Bucharest vs other large cities vs the rest — per network.
- B3. Is the spread regional (counties) or local (stores in one town)? Decompose the variance of the store index.
- B4. Consumer view: what does a fixed basket cost at the cheapest network present in each county (or UAT)? Which
  areas pay more because the cheap networks are absent?

### C. Town size
- C1. Within each network, does the store index change with town size (5 buckets, fact 1)? Confirm or reject fact 2.
- C2. Is it town size or store format? Split PROFI and Mega by format (name, `type_name`) and compare within a bucket.
- C3. Which networks are present by town size, and what is the cheapest network available in a typical village vs a
  city? ("the price of living small")

### D. Availability (assortment)
- D1. How many products does each network carry (seen in the last 30 days), and how large is the overlap between
  networks (pairwise common products, Jaccard)? How many are exclusive to one network?
- D2. Within a network, what share of its stores carry a given product (breadth)? Is it uniform (national assortment)
  or does it depend on format and town size? Use only stores fetched well in the same full-scan week (fact 4).
- D3. Assortment churn: products listed and delisted per network per month; median life of a product in a network.
- D4. Is a product "everywhere" (≥ 5 networks, ≥ 50 % of stores) or "niche"? Category profile of each class.

Out of scope: name, bundle and pack matching across `product_id`s (phase 3); notebooks; publishing.

## What to build

1. **Measure first (a short report, `docs/analytics-level2-findings.md`):** facts 3–5 quantified (truncation share by
   cluster size, full-scan observation share per Tier-A network, format vs town size). Decide per question if the data
   supports it. Drop or caveat what it does not support. Record each decision.
2. **Data:** extend `build_panel.py` or add `analytics/build_geo.py` (your choice; give the reason). Add the
   population and town-size bucket to `stores_dim`. If you need full-scan observations or `fetched_at`, do one
   sequential pass over the source into a new derived table.
3. **JSON:** extend `build_json.py`, or add a module beside it. Per-product data is sharded: one small file per panel
   product (or per id bucket) plus one search index. Keep every file < 300 KB and `analytics/site/data/` < 300 MB.
   Store-level detail per product: per network × county aggregates plus the 20 cheapest stores — not every store.
4. **Pages** (same design system, Romanian copy, n and coverage beside every chart, mobile first):
   - `produse.html` — search (name, id; client-side) → product page (`produs.html#id=`): A1–A4. Link products from the
     existing pages where a product is named (volatile list, savings list).
   - `geografie.html` — B1–B4 and C1–C3 (county map from `core-assets/data/geo/romania-counties-simplified.geojson`,
     plain SVG; no map tiles, no new CDN dependency).
   - `disponibilitate.html` — D1–D4.
   - Add the new pages to the nav and the home page. Add the methods to `docs/analytics-methods.md` and
     `metodologie.html`.
5. Optional: ask Fable (Agent tool, model "fable") for UI hints on the product page and the map, as in the first
   redesign. Opus decides.

## Disk and safety rules

- Open every source DB read-only. Write nothing to DCx2 (8.4 GB free). Never open `/Volumes/geana`. Do not touch the VPS.
- Mac internal disk: 19 GB free. Stop if free space would go below 8 GB. Keep `data/analytics.db` < 2.5 GB, or put new
  tables in `data/analytics-geo.db`. At most one sequential pass over the source at a time.
- Do not change `db.py`, the fetchers, `generate_site.py` or `site/`. No push, deploy or publish: those need the
  owner's yes. Commit locally on `main` when a chunk works; do not commit `analytics/site/data/`.
- Prototype with `--limit-products` first; then the full run. Record the timings.

## Verification

- Spot-check 5 products by hand against `postings` (one per Tier-A and non-Tier-A network, one promo-heavy).
- The C1 numbers reproduce fact 2 within ±0.5 points for the non-Tier-A networks, or you explain the change.
- `python3 -m http.server` in `analytics/site/` + Playwright screenshots (mobile 390 px and desktop 1280 px, light and
  dark) of every new page. No console errors. Search works offline on the local server.
- `docs/activity-log.md` entry (Done / Hard / Decided, with the measured numbers); open items in `docs/backlog.md`.
- At the end: beep and `say` a short message. Report in ≤ 15 lines: answers to the headline questions (one line each
  for A, B, C, D), what is an artefact, what is not supported, commits.
