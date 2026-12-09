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
- Cost index: chained Jevons index inside runs of fresh weeks, bridged across gaps (v1.4, 2026-12-08).
  - Fresh week: a Monday state `d` is fresh when at least 85 % (`FRESH_MIN`) of the consumer stores (`store_rel`) have a posting start in `[d-7, d)`. A store that is not re-fetched keeps its last price, and the carried price counts as "unchanged": the chain would stay flat. `cost.json` has `fresh` (bool per week) and `fresh_share`. Measured 2026-12-08: fresh 2026-05-04 to 2026-06-08 (78-97 %), not fresh 2026-06-15 to 2026-09-28 (8-83 %), fresh from 2026-10-05 (92-99 %). `LOW_COVERAGE_UNTIL` (2026-10-05) is now only a check: the build stops if the first fresh Monday after the gap is another day, or if there is more than one gap.
  - Weekly link: geometric mean of `p_med(t) / p_med(t-1)` over matched product-network items (`nd`, regular prices), only when both weeks are fresh. Relatives outside 0.5-2.0 are dropped. Weeks with fewer than 2,000 matched items (all) or 300 (network, group, category) are marked low; no link below 300 (all) or 100 (the rest).
  - Bridge: from the last fresh Monday `L` to the first fresh Monday `F` after a gap, level(F) = level(L) x bridge. Bridge = direct store-level comparison on days `L` and `F`: same product, same store, regular price in force on both days, and the store has a posting start within +-7 days of each day. Item = product x network; its relative is the geometric mean of its store relatives (0.5-2.0). Jevons over items of the panel products. Weeks inside the gap are `null`. Example (2026-12-08): 2026-06-08 -> 2026-10-05, 50,525 items, factor 1.0057 (+0.57 %). Each series (all, network, group, category) has its own bridge (`bridge`, `bridge_n` in `cost.json`).
  - Frozen network: a network with at least 98 % of its items unchanged over a bridge of at least 90 days is left out of "all", the groups and the categories (`FROZEN_MIN_SHARE`). It keeps its own network series, marked `frozen`. Measured: Cora 98.99 % (12,426 items); the next highest is Kaufland 74.6 %. Cora's regular prices did not change in the feed since the base week.
  - Base 100 = the first fresh week (2026-05-04). The headline and "change since" start there.
  - Food groups (`GROUPS` in `build_json.py`): top categories (child of category 1, after the category correction) map to 11 groups. Category 2 (babies) is only in "all". Each group has a Eurostat comparator (HICP, `official_cpi`, I25): `official` = change from the base month to the latest month Eurostat has; `ours_same` = our level at the last fresh week of that month, minus 100. The months are in the JSON because Eurostat lags one month. The two do not agree (our groups rise less; fruit and vegetables fall far less than Eurostat); the cause is not known. The site shows both and does not claim that inflation is lower.
  - The 12 `cat*` series of `cost.json` are the 12 largest leaf categories (not top categories); they use the same chain and bridge.
- Monthly fixed panel: monthly mean of `p_med`; items present in every month with at least 10 % of the peak item count; geometric mean relative to the first month.
- Basket (weekly, from `nd`): the price of an item in a network is its `p_med`. The national line is the cheapest network `p_med` per item. A week counts only when every basket item has a price (carry-forward at most 14 days). The series starts at the first week in which every ranked network has at least 80 % (`BASKET_MIN_COV`) of the items it has in the latest week; before it, networks are missing and the cheapest-network line is too high (week of 2026-04-20: no Cora, Kaufland). The cost is not scaled. Network ranking uses the latest week and only the items that all ranked networks have (networks with fewer than half the items, then the one with the fewest items, are dropped until at least 60 % of the items are common). `calitate.json` lists week-to-week jumps above 15 %.
- HICP: Eurostat `official_cpi` (CP00, CP01, and CP0111-CP0119, CP012, CP021 for the food groups; `fetch_official_cpi.py`). The total is compared as month-on-month rate only; groups as change between two named months.
- Network level: per month, geometric mean of `p / cross-network median` over products in at least 2 networks (monthly mean of weekly `p_med`). 100 = median. Pairwise matrix: last 4 weeks, common products only, with counts.
- Store level: geometric mean of store price / network `p_med` over the Mondays of the last 30 days. The reference needs at least 3 stores of the network that week. Stores need 30 products.
- Network class from the latest-week product spread (max-min)/min: A "uniform" > 80 % within 1 %. C "regional" < 50 % within 5 % or > 20 % above 10 %. B "mixed" otherwise (thresholds of `docs/price-similarity-2026-06-22.md`).
- Variability: price changes (same promo state) per product-store per 30 days; up/down share; size bins; promo share (promo days / observed days); promo depth = promo price / previous non-promo price at promo start, counted only when the ratio is 0.4 to 1.0 (depth 0-60 %; `PROMO_DEPTH_BAND`, computed in `build_json.py` from `postings`; other starts are excluded and counted in `n_promo_excluded`: promo price above the regular price, or on another basis such as pack or unit price, mostly Cora); CV of store prices per product-network (latest week); top 50 products by mean CV of network `p_med` (26 weeks, >= 8 weeks, >= 2 networks).

## Known limits
- Tier-A networks (Penny, Lidl, Kaufland, Supeco) have propagated copies. Store dispersion is understated. The copies cannot be found through `fetched_at`.
- `unit` is not used.
- History before the VPS retention cutoff (45 days) is missing in the VPS restore. Pairs unchanged since then have only the `prices_current` row.
- HICP: after `build_panel.py`, run `fetch_official_cpi.py --db data/analytics.db` (it accepts `--db`; Eurostat, no auth). `official_cpi` in `analytics.db` has a UNIQUE key for this.
- Zombie promos: a promo price that no fetch changed for months stays in `prices_current`. The 60-day promo rule removes them from `net_day`; `postings` keeps them.
- Category names repeat; duplicates show "Name (Parent #id)".
- Basket items without any price in the data get weight 0 (small samples only).
- Basket item table (2026-12-10): `build_baskets` also writes `items` for each basket in `cost.json`: label, `qty_per_week`, `common` (in the common set of the ranking), and for each ranked network `[price, product id]` of the cheapest substitute in the latest week (same carry-forward as `item_price`). `cost.html` shows them as a table; the last row is `cost_week`, the sum of `qty_per_week × price` over the common items (checked in `--debug`, ± 0.01). Monthly cost = weekly × 52/12, computed in the page. The baskets hold pantry products only.

## Level 2: products, geography, availability
Code: `analytics/build_geo.py` (→ `data/analytics-geo.db`), `analytics/build_json_l2.py` (→ `produse.json`, `search-*.json`, `p/<id>.json`, `geografie.json`, `disponibilitate.json`, `judete.geojson`, `locatii.json`, `bucuresti.geojson`). Brief: `docs/briefs/2026-12-06-analytics-level2.md`. Findings: `docs/analytics-level2-findings.md`.
Order: `build_panel.py` → `build_json.py` → `build_geo.py --db SRC --scan --derive` → `build_json_l2.py`.

### Copies and read prices (Tier-A: Penny, Lidl, Kaufland, Supeco)
- `build_geo.py --scan` reads `prices` once in rowid order. Sentinel propagation writes one block per network: the same network, store after store. A run of consecutive rows of one Tier-A network and one fetch pass that touches at least 30 % of the network's active stores (minimum 10) is a copy. Almost all API runs touch at most 13 stores of one network (Kaufland: 25 runs of 31–58 stores, 1,943 rows); copy runs touch 22–452.
- The scan keeps the final state of each Tier-A store-product with a status: 2 = the last write is an API row; 1 = the last write is a copy and a later API row of the same store exists (an unchanged price writes no row, so the copy is confirmed); 0 = a copy that no read confirmed.
- Tier-A store index (`store_ta`): regular prices with status ≥ 1, read in the last 30 days; reference = median of the same prices over the network's stores (≥ 3 stores); store index = 100 × geometric mean of price / reference; ≥ 50 products. `idx_all` uses every state, for comparison.
- Non-Tier-A store index: `store_rel` of `build_panel.py` (Mondays of the last 30 days, ≥ 50 products here). The two indices use different windows; both have 100 = the network median.

### Geography and town size
- Population: `core-assets/data/geo/uat-populatie.csv` (RPL 2021), joined on `stores_dim.uat_id = siruta`. Buckets: < 5k, 5–20k, 20–100k, 100–300k, > 300k (only București). Rural = `tip = comuna`.
- Format: from the store name (Profi "PROFI …" vs a locality name; Mega "MI" vs "SG" Shop&Go; Carrefour Express / Market / `type_name`).
- County and bucket values: median of the store indices. Variance split: sum of squares of ln(index) between counties, between UATs inside a county, and inside a UAT.
- Cheapest network present: the lowest national network level (median ratio, `retele.json`) among networks with a store in the UAT or county; population-weighted per bucket.
- Truncation exposure: `fetch_prices._cluster_anchors` rerun on the active stores (population order). Pool = active stores inside an anchor's buffer. A store is "dense" if every buffer that covers it has a pool > 50.

### Products
- One file per panel product (`p/<id>.json`): weekly regular median per network (rule B: drop a network median outside 0.5–2.0 × the cross-network median of the week), all-price median, promo share, store counts.
- Cheapest share: weeks where the network has the lowest regular median, over weeks with ≥ 2 networks (ties count for both).
- Live store prices: postings live on the last day, regular, rule A (0.3–3.0 × the cross-network median of the last week). Stores with the same network and price are grouped.
- Promo episode: a promo posting after a regular posting in the same store; counted once per network, start day and price (so copies count once). Discount = 1 − promo price / previous regular price. "Below" = promo price below the lowest regular median of the other networks that week.
- Savings list: mean of the last 4 weekly regular medians per network; products with ≥ 3 networks; gap = max − min.
- Savings list cap and filters (2026-12-10): `build_savings` keeps up to 150 items per category (`SAVINGS_CAP`; was 15) and the 12 largest categories. It drops products with `products_attr.pack_ambiguous = 1` (read with one SELECT; no new pass). The page filters in the browser: "Cel mai ieftin la" (`lo[0]`) and "Diferență minimă" (`pct` ≥ 25, 50, 100 %). The headline sentence (`take`) stays on the unfiltered list. Method unchanged: mean of the last 4 weeks, ≥ 3 networks, rule B.
- Search index: `search-<k>.json` shards (each < 300 KB); the page loads all shards and filters in the browser.

### Availability
- "Active" = a posting live on the last day. The source never records that a product is gone: `propagate_last_checked` moves `last_checked_at` for every product of every store in a fetched cluster. So active means "listed once, and the store is still fetched", not "on the shelf".
- Breadth (non-Tier-A only): active stores / stores with an API row in the last 30 days. Tier-A breadth is a copy artefact (the sentinel's list is copied to every store).
- New listings: first API row of a product in a network, per month. Delistings and product life are not measurable.
- Classes: "peste tot" = ≥ 5 networks and median non-Tier-A breadth ≥ 50 %; "multe rețele, puține magazine" = ≥ 5 networks, below 50 %; "2–4 rețele"; "o singură rețea".

### Locality page (`localitate.html`)
Code: `build_json_l2.py::build_localities` (stage `json_l2`; `--only-loc` builds only these files). Brief: `docs/briefs/2026-12-10-reuse-b-localitate.md`.
- Files: `loc-index.json` (one row for each UAT with an active consumer store: id, name, county, population, stores, network bit mask; plus the national levels and the county file keys) and `loc/<county key>.json` (the detail of each UAT; key = ASCII county name of `geo_names`, lower case, spaces as `-`). București is one UAT (sectors are not separate UATs).
- Stores: active stores of `stores_geo`, without B2B. Store index: `store_rel` (≥ 50 products) for non-Tier-A, `store_ta.idx` (read prices) for Tier-A; the same helper (`store_indices`) feeds `geografie.json`. No index: "date puține". Map link: `stores_dim` lat, lon to openstreetmap.org.
- Cheapest network present: the present network with the lowest national level (median ratio, `retele.json`), as in "Geography and town size".
- Baskets (`config/baskets.json`):
  - Store price = the last posting of the store-product, live (end day after the last day − 4, as "active") and regular (`promo_flag = 0`). Tier-A: only store-products with `a_state.status` ≥ 1 (read or confirmed). The price comes from `postings`, not from `a_state`; `a_state` only filters. Reason: one source for all networks, the same "live" rule as the product pages. Measured 2026-12-10: for the basket products, `a_state` and the live posting agree on 22,406 Tier-A store-products and differ on 2,215 (mostly status 2, where the posting is newer or the promo flag differs).
  - Rule A: drop a store price outside 0.30–3.0 × the cross-network median of the product (regular network medians after rule B, latest week with data). Measured: 728 store prices dropped (mostly pack mismatches: Mega sugar 31.99 against 4.49; Penny instant coffee 23.75 against 1.00).
  - Network price in the UAT = median of its stores; item price = the lowest over the substitute products.
  - Ranking: the loop of `build_baskets` (networks with ≥ half of the items; drop the network with the fewest items until ≥ 60 % of the items are common, or 3 networks remain). A UAT needs ≥ 2 ranked networks and at least half of the items common to them (`LOC_MIN_COMMON`, set at review 2026-12-10: a ranking on 2 of 11 items misleads); otherwise the page shows "Prea puține date pentru coș".
  - "În țară" = the same calculation on all the network's stores in the country (same filters, same common items). It is not the weekly basket of `cost.json`: that one uses the Monday medians of `net_day` and can be a week older (measured: Kaufland bread 9.59 on the last Monday, 10.59 on the last day).
- Measured 2026-12-10: 793 UATs, 4,082 stores. UATs with ≥ 2 ranked networks: camara 315, student 314, copt 313, sarbatori 296. Median common items: 7 of 11, 5 of 8, 6 of 8, 6 of 9. Tier-A share of the UAT × network basket prices: 43–47 %. In 55 UATs (camara) fewer than half of the items are common: the loop stops at 3 networks. The page shows "X din Y produse".
- Local against national (camara, median |local / national − 1|): Lidl, Kaufland, Penny, Supeco 0.00 % (p90 0–2.7 %); Profi 0.9 %, Mega 1.9 %, Carrefour 2.8 %, Auchan 1.7 % (p90 up to 14.5 %).
- Limits: Tier-A prices are copied between stores, so their local basket is close to the national one; baskets hold pantry products only; one store is one observation, not an average; the UAT of a store comes from the source (some store names name another town).

### Store locations page (`locatii.html`, "Unde sunt magazinele", 2026-12-10)
Code: `build_json_l2.py::build_locations` (called after `build_localities`; `--only-locations` builds only these files; 0.7 s). Brief: `docs/briefs/2026-12-10-page-unde-sunt-magazinele.md`. Findings and every reference number: `docs/analytics-location-findings.md`.
- Files: `locatii.json` and `bucuresti.geojson` (the six București sectors and the Ilfov UATs of `core-assets/data/geo/ro_admin_lau_simplified_polygon.geojson`; Douglas-Peucker 0.002°, 3 decimals; 25 KB).
- Stores: active stores of `stores_geo`, without B2B, with lat and lon of `stores_dim` (4,082 on 2026-12-10). Population and rural (`tip = comuna`): `uat-populatie.csv` (RPL 2021). UAT centroids: `uat-coords.csv`. Core-assets path: `CORE_ASSETS` (environment), default `../core-assets` from the repository root (`build_geo.GEO`, used by every core-assets reader).
- Map: `pts` = [lat, lon, network index] for each store (4 decimals). Equirectangular projection with the cos(latitude) correction, as the county map. Inset: the București sectors plus about 7 km of Ilfov (the outer Ilfov communes fall outside the frame). `umask` (network bit mask for each UAT with a store) gives the locality count of a chip selection.
- Town size (`size`): store counts by bucket ("Geography and town size"); share under 20,000; Q1, median, Q3 of the UAT population over stores; the smallest UAT. Villages: a rural store is "la sat" if it is more than 15 km (`NEAR_KM`, haversine to the UAT centroid) from every UAT of ≥ 20,000 people, and "lângă oraș mare" if it is at most 15 km from a UAT of ≥ 100,000.
- Presence (`ladder`, `reach`): a network is present in a UAT with at least one store. Alone = the only network of the 9 in the UAT. Conditional presence = share of the UATs of the row network that also have the column network. Reach = population of the UATs with the network / national population; it agrees with `geografie.json` `c3` to 0.1 point (checked at each run; a warning names a network that differs).
- Big cities (`cities`): stores of all networks per 10,000 people, București and the UATs of ≥ 100,000 people. Spacing (`spacing`, București only): haversine distance from each store to the nearest store of the same network and of another network, in a box of about ±15 km (any UAT); median, Q1, Q3; networks with ≥ 3 such distances (the page shows ≥ 10 stores).
- Wages (`wage`): county stores of the 9 networks per 100,000 people against the 2024 mean net wage (`config/ins_county_2024.json`, INS TEMPO FOM106E). Spearman ρ (average ranks for ties), the partial ρ with the urban share fixed (share of the county population in towns), and ρ without București and Ilfov. All networks together only: per-network values are not published (findings, section 7).
- Stale list: the networks of `meta.json` `frozen` (Cora) are a grey ring on the map, hatched in the presence table and out of every ranking and sentence.
- Measured 2026-12-10 (equal to the findings): Penny 46.7 % and Supeco 3.8 % of stores under 20,000; Profi alone in 418 of the 471 one-network UATs; Mega 533 of 996 in București; reach Profi 60.4 %, none of the 9 33.8 %; Mega nearest Mega in București 210 m (median); ρ = +0.64 (+0.55 urban fixed, +0.58 without B and IF).
- Limits: only the 9 networks of the source; village stores are a lower bound (store discovery probed localities of ≥ 2,500 people); no opening dates, so no statement on who came first; București is one UAT; distances are straight lines to UAT centroids; county wages hide the towns.

## Level 3: unit price, "Merită acum?", promotions, explorer, popular products, OFF
Code: `analytics/build_l3.py` (`--scan` source `prices_current`; `--posts`; `--attr`; tables in `data/analytics.db`), `analytics/build_json_l3.py` (edits `p/*.json`, search shards; writes the level-3 files). Brief: `docs/briefs/2026-12-06-analytics-level3.md`. Order: level 2 builders, then `build_l3.py --scan --posts --attr`, then `build_json_l3.py`.

### Pack size and unit price (`products_attr`)
- Parser `parse_pack(name)`: `number + g|kg|ml|cl|dl|l|buc` (also "400gbest" and "5%0.33l"); multipack `6x0.33l` and `500ml x 6` (qty = total, `n_pack` = count); `1000g+200g` is summed (`size_plus`); a name with several different sizes keeps the last one (`size_multi`, medium); "Vrac" or a name ending in "Kg" is 1 kg (`loose_name`, medium); a count ("10 Buc") is `count` (medium). Sizes above 25 kg or 25 l are ignored (calibers, codes).
- Fallback `unit_kg`: no size in the name and the modal network `unit` is kg: qty = 1 kg, confidence low (about half are wrong). Low confidence is never shown.
- Confidence: high = a size rule and `unit` does not contradict it (kg against l lowers it to medium); medium = count, loose, size_multi or a unit conflict; low = unit_kg, or an implausible unit price. A unit price is implausible if it is more than 8x above or below the median of its category (>= 20 products with the same base unit).
- `pack_ambiguous`: at least 4 weeks in which the regular network medians of a product (>= 2 networks) differ by more than 1.8x. The page shows a warning; promotions skip these products.
- Brand: one vote per network (junk values removed); display = most frequent spelling. If the API has none, the first one or two words of the name when they are a known brand (>= 15 products); `brand_src` says which. Auchan and Penny send no brand.
- Private label: hand-reviewed brand patterns per owner group (Carrefour and Cora share labels), plus the words "auchan", "pouce" and "penny" in the name. Brands sold in only one network are not enough: small suppliers are exclusive too.

### "Merită acum?" (`produs.html`, `v` in `p/<id>.json`)
- Per network: now = weekly median of all live prices (promo included) in the last week with data (or the one before). History = the 13 weeks before it. No verdict with fewer than 7 weeks of history.
- "preț bun" if now <= 0.95 x median of the history; "mai scump decât de obicei" if now >= 1.05 x median; otherwise "preț obișnuit". The 30-day minimum (last 4 weeks) and the cheapest regular price in another network are shown beside the verdict; they do not change the level.
- Weekly grain: the 30-day minimum has 4 values. The first weeks (before 2026-09-28) have few stores; they are in the history.

### Real promotions (`promotii*.json`)
- Source: `postings` (all products, not only the panel). `build_l3.py --posts`: a store-product is a candidate if its live posting is a promo that started in the last 60 days, or a regular price at least 10 % below its previous regular price that started in the last 30 days. The network price = median of the candidate stores; the baseline = median of 5 weekly samples (7, 14, 21, 28, 35 days back) of the network median regular price.
- Kept if: price <= 0.9 x baseline; at least one regular posting older than 49 days; live in the last 4 days (seen in the last 7); not `pack_ambiguous`. A drop deeper than 60 % goes to the "de verificat" list. Badges: promo flag or not (Mega has none), cheapest regular live median in any other network (price <= it), Tier-A copied.
- Limit: top 1,200 per network by saving in lei are shown; counts are in `promotii.json`.

### Explorer, brands, popular products
- Explorer (`ex-<top category>-<k>.json`, `explorator.json`): all products with a live consumer price (89,100). Row: id, name, brand, flags (1 = own label, 2 = real promotion now, 4 = ambiguous pack), price (median of network regular medians; promo if none), unit price and base (high or medium confidence only), pack, networks, stores, network bit mask, gap (max/min regular price over networks - 1, panel products, not ambiguous), leaf category. Top category = the ancestor whose parent is 1. Shards: at most 95 % of 300 KB, sorted by networks then stores.
- Brands (`marci.json`): level = geometric mean of price / cross-network median over the brand's panel products (current regular prices, ratio 0.5-2.0, private labels and ambiguous packs excluded), shown with >= 5 products per network. Own-label share = products of the network whose label group equals the network's group / products live in the network. Label against brands: leaf category and base unit with >= 15 products on each side; median of price / pack size.
- Popular (`populare.json`): "popular" = breadth (networks, then stores); there are no sales data. 15 everyday categories, defined by a name regex and a source category (`EVERY`); trusted pack size, base unit fixed (eggs: lei/egg, packs of >= 4); per network: n, p25, median, p75 of the unit price of the network's products; cheapest product = lowest unit price at or above 0.4 x the category median (all networks). It is a product-mix comparison, not the same product. Statistics per top category: products, share in >= 5 networks, own-label share, mean stores and networks per product.

### Open Food Facts (spike, no-go)
`analytics/off_fetch.py` filters the OFF CSV dump to Romania (ODbL data; attribute OFF on any page that uses it; images are CC BY-SA and are not used). `build_l3.py --off` writes `off_match(product_id, code, score, rule)` and `off_attr`. Rule: same brand key and base unit, pack size within 2 %, at least 60 % of our name words found in the OFF name, no equal second candidate. Result: 4.7 % of panel products at about 81 % precision, below the go/no-go (15 % at 90 %). No page uses OFF data. See the activity log, 2026-12-06 phase 4.

## Scope and category correction (2026-12-06)
- Scope: food and drinks from supermarkets. `analytics/scope.py` holds `NON_FOOD_TOP` (source top category `MASTI, MANUSI, DEZINFECTANTI`). `ensure_food_only()` runs at the start of `build_json.py`, `build_json_l2.py`, `build_json_l3.py` and in `build_geo.py --derive`. It deletes those products from the derived tables (idempotent). Alcohol stays.
- Category correction: `build_l3.py --categ` (local, 1 s) writes `products_attr.categ_fixed` and `categ_fix_rule`. Rules (`CATEG_RULES`): gum, wine, beer, chocolate bar, coffee, by a strong name signal. A product already in a plausible top category stays. The source category stays in `products_dim.categ_id`. Builders read `pdim_fix` (`scope.use_fixed_categ`). The variability page still uses the source category.
- Order: level 2 builders, `build_l3.py --scan --posts --attr --categ`, `build_json.py` (reads `categ_fixed` when it exists), `build_geo.py --derive`, `build_json_l2.py`, `build_json_l3.py`.
- Low n: a network cell with fewer than 10 products is grey with "date puține". It is out of headline sentences and "cel mai ieftin" claims (`LOW_N` in `app.js`).

## Overview page (`index.html`, tab "Sinteză", 2026-12-10)
Brief: `docs/briefs/2026-12-10-nav-tabs-overview.md`. The page reads the JSON at render time; no number is typed into the HTML.
- Intro: `meta.json` (`n_networks`, `n_stores`, `n_products`, `last_day`).
- Cards. Each card uses the helper of its detail page in `app.js`, so the two pages cannot disagree. A card whose file is missing does not render.
  - Prices over time: `cost.json` series "all", `idxInfo` (change since the base week; the gap weeks are hatched in the sparkline) → `cost.html`. Not shown when the last week is low.
  - Food groups: `cost.json` groups, `idxInfo` per group; the largest rise and the lowest change (ties at one decimal are named together). Groups with a low last week or fewer than `low_n.sub` items are out → `cost.html`.
  - Networks: `retele.json`, `levelRows` + `levelEnds` (median of ratios; a frozen network is never cheapest or dearest) → `retele.html`.
  - Real promotions: `promotii.json`, `promoTotal`; the network with the largest count → `promotii.html`.
  - Price changes: `variabilitate.json`, `changeEvery` (whole months) → `variabilitate.html`.
  - Stores of one network: `magazine.json`, `storeSpread` (largest share of products more than 10 % apart between stores) → `magazine.html`.
  - Town size: `geografie.json`, `townTop` (networks without copied prices, buckets with at least 30 stores) → `geografie.html`, `localitate.html`.
  - Availability: `disponibilitate.json`, `availShares` (share in one network only) → `disponibilitate.html`.
  - Own label: `marci.json`, `ownLabel` (largest own-label share) → `marci.html`.
- Left out: the basket card (the cheapest network for "Coșul de Cămară" in `cost.json` is Cora, the frozen network) and the largest product gap (`produse.json`: the top item has its highest price at Cora).
- Below the cards: the price index, the network levels and the food groups, unchanged.

## Open data list (2026-12-10)
- `metodologie.html`, section "Date deschise": one JS array `FILES` lists every public file of `site/data/` with its content and main fields. A new file is one new line. Licence line (owner 2026-12-10): CC BY 4.0 only for the calculations of this project (indices, medians, rankings); the source prices stay under the terms of the source. Reason: the terms of consiliulconcurentei.ro allow reproduction with the source named (section 7), but section 8 forbids copying and distribution and commercial use, so the project cannot give a CC BY licence on the source prices. Those terms name consiliulconcurentei.ro, not monitorulpreturilor.info. Not a legal opinion; source: monitorulpreturilor.info (ANPC / Consiliul Concurenței). The build date is `META.built_at`.

## Actualizare
- One command: `analytics/update.sh [--go] [--geana] [--from STAGE] [--to STAGE] [--debug]`. It takes the new VPS rows to the full-history DB and rebuilds the site. It has 5 stages; it prints the time of each stage and the total.
  1. `export`: reads only the new rows from the VPS (`sqlite3 -readonly` over ssh, in short id windows; nothing is written on the VPS) into `data/update/vps-delta-<date>.db` on the Mac. `--src-local PATH` reads a local SQLite file instead (tests).
  2. `merge`: `merge_vps_snapshot.py` into the full DB. The since-ids are `max(id)` of the target, read at run time. Dry run unless `--go`.
  3. `verify`: `quick_check`, 0 delta keys missing in the target, `max(fetched_at)` equal, row counts. A failure stops the cycle before the refresh. `--no-quick-check` skips the first check.
  4. `refresh`: `analytics/refresh.sh --src <full DB>`. The deploy there is a dry run. This script never deploys.
  5. `geana` (only with `--geana`): copies the full DB to geana (one read, sha256 on the fly, a second sha256 on geana), keeps `prices.db` and one `prices.db.prev`. If a `prices.db.prev` exists, it stops and names the file for the owner to delete. It deletes nothing.
- Without `--go` the script runs `export`, then prints the merge dry run and stops. `--from STAGE` resumes; `--to STAGE` stops after a stage.
- Setup (once): add `VPS_SSH` (user@host) and `VPS_DATA` (the VPS data directory) to `.env`. The script never prints them. Default target: `/Volumes/DCx2/tmp/prices-full-merge.db` (`--target` changes it).
- First run (owner): `analytics/update.sh` (export and merge dry run; check the numbers), then `analytics/update.sh --go --geana` (resumes with a fresh export; merge, verify, refresh dry run, geana copy). Drop `--geana` to skip the copy.
- What the export reads (the VPS and the full DB share one id sequence):
  - `prices` and `gas_prices` with `id` above the target max, plus `gas_prices` rows re-checked since the target's newest check;
  - the small tables in full (`REPLACE_TABLES` of `merge_vps_snapshot.py`, `price_daily_min`, `price_flags`);
  - `prices_current` rows with `last_checked_at` after the cut (target tail time minus 1 day). Measured on 2026-12-08 on the target: 98.6 % of the 18.3 M rows were checked in the last 7 days, but only 1.55 M changed (`last_changed_at`). The fetcher bumps `last_checked_at` for every product of a fetched store. So rows with a changed price state go as full rows; the rest go as 3 columns (`pc_lca`: product, store, `last_checked_at`) and the merge only moves `last_checked_at` forward. A scan of the target `prices_current` costs 6 min on USB 2, so the cut comes from the id tail of `prices`, not from a scan.
- Limit: `prices` rows with an old id are not re-read, so their `last_checked_at` does not move. The analytics read `prices_current` for freshness; the `prices` column is history only.
- Guards: `/` needs 8 GB; the target volume needs delta size x 3 + 2 GB; nothing may hold the target open (`lsof`); a window or a stage stops when `/` falls below 8 GB.
- Rebuild only: `analytics/refresh.sh --src PATH [--from STAGE] [--deploy] [--debug]` (stages `panel`, `cpi`, `l3_scan`, `l3_posts`, `l3_attr`, `l3_categ`, `json`, `geo_scan`, `geo_derive`, `json_l2`, `json_l3`, `deploy`). `--deploy` adds `--go` (real upload): use it only with the owner's yes.
- Retention archives: VPS retention deletes rows with an old `price_date` a day after they arrive, so some new ids exist only in `data/archive/prices-YYYY-MM.<run>.sql.gz` on the VPS. The export stage copies the files of every run since the cut into `data/update/archive/` (kept on the Mac: the only copy of those rows) and merges them with `--archive`. Verify checks `archive_missing` = 0.

