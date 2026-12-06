# Brief — analytics level 3: unit prices, explorer, popular products, Open Food Facts

Status: READY. Written 2026-12-06 by Opus (session mp-local-analytics). Builder: Sonnet (default).
Owner request (2026-12-06):
- price per kg or litre;
- a data box on each page;
- a "Merită acum?" verdict;
- a list of real promotions;
- an explorer by category, attributes and brand;
- integration with Open Food Facts (OFF), with more analyses;
- a comparison of the most popular products (eggs, coffee, beer), with popularity statistics per product and per category.

Context: the review of zgarcit.ro, radarpreturi.ro and monitordepret.ro, in the session of 2026-12-06. All three sites lead with the price per kg or litre and with explicit data caveats.

Read first:
- `docs/briefs/2026-12-05-local-analytics.md` (data facts, disk rules);
- `docs/briefs/2026-12-06-analytics-level2.md`;
- `docs/analytics-level2-findings.md`;
- `docs/briefs/2026-12-06-analytics-ui-design.md` (the design system; follow it on every page);
- `docs/analytics-methods.md`;
- `analytics/build_geo.py`, `analytics/build_json_l2.py`, `analytics/site/app.js`.

## Measured facts (2026-12-06)

1. **The source has no barcode.**
   - The API product record has only `Id`, `Name` and `Prodcateg`.
   - The price record adds `Brand`, `Unit`, `Retailcategid`, `Retailcategname` and `Promo`, per network.
   - `products(id, name, categ_id)` is all the local DB keeps per product.
   - `brand`, `unit` and `retail_categ_name` are in `prices_current`. They are not in `data/analytics.db` yet.
2. **Pack size in the name.** A simple regex (`number + g|kg|ml|l|cl|buc|pcs`) finds a size in:
   - 61.6 % of all 89,207 products;
   - 82.8 % of the panel products (≥ 2 networks);
   - 54.3 % of the single-network products.

   Multipacks exist: "Nescafe 3in1 24x16.5g", "6x0.5l". `unit` is dirty (fact 8 of the first brief). Do not trust it alone.
3. **One `product_id` can hold several pack sizes.** Example: "Salam De Iarna 400g" shows a +407 % gap between networks (level-2 findings). The unit price makes this visible, so flag it. Do not hide it.
4. **Eggs are almost all private label.** "Proxi Oua 10 Buc", "O&O Oua 10 Buc" and the cofraj 20 buc are each in 1 network and in about 1,500 stores. Only quail eggs are in 7 networks. So "popular products" (eggs, milk, bread, beer) must be compared **at category level, by unit price**, not by the same `product_id`.
5. **The source category is coarse.**
   - "ALTELE" holds 1,212 of the products that are in ≥ 5 networks.
   - The next categories are SNACKS 549, SEMIPREPARATA 428, CONDIMENTE 391, CAFEA 215 and BERE 143.
   - `retail_categ_name` (the category of each network) may be finer. Measure it.
6. **"Popular" means breadth, not sales.** We have no sales data. Popularity = the number of networks and the share of stores that carry a product (`products_dim.n_networks`, `n_stores`). Say this on every page that uses the word.

## Phase 1 — unit price (the foundation; do this first)

- Parse the pack size from the name, as `qty`, `unit_base` (`kg`, `l`, `buc`) and `n_pack` for multipacks.
- Cross-check the result with `prices_current.unit` and with the price ratio between networks.
- Write the result to `products_attr(product_id, brand, qty, unit_base, n_pack, parse_rule, confidence, pack_ambiguous)` in `data/analytics.db`.
- Add the modal brand across networks, and a flag for a private-label brand.
- Get brand and unit with one sequential pass over `prices_current` (18.3M rows, about 3 min on DCx2).
- `pack_ambiguous` = a product whose regular network medians are bimodal, or differ by more than 1.8×, for ≥ 4 weeks. Record the rule.
- Show the unit price (lei/kg, lei/l, lei/buc) beside every price on the product page. Show it in search results.
- Show a warning on `pack_ambiguous` products.
- Report the parse rate per category, and a hand check of 50 random parses (precision).

## Phase 2 — product page: data box, "Merită acum?", real promotions

1. **"Datele acestei pagini" box** on each page. It holds:
   - Rezultat;
   - Data (the last observation);
   - Acoperire (n stores, n networks);
   - Cum comparăm (one line);
   - Limite (for example: copied prices, pack ambiguity, Mega has no promo flag).

   Use one shared component in `app.js`. Replace the scattered footnotes where the box says the same thing.
2. **"Merită acum?"** per network on `produs.html`. The verdict compares the current price with:
   - the 30-day minimum and the 90-day median of the same network;
   - the cheapest regular price in another network.

   The verdict has three levels: "preț bun" / "preț obișnuit" / "mai scump decât de obicei". Write the rule in `docs/analytics-methods.md`. Show no verdict with < 7 weeks of data.
3. **`promotii.html` — real promotions**, adapted from the monitordepret.ro rule. A promotion appears only if every condition is true:
   - The product has `promo_flag` now, or it is a drop without a flag. Mega has no promo flag.
   - The price is ≥ 10 % below the 30-day median regular price of the same network.
   - The product has ≥ 7 weeks of regular history.
   - It was seen in the last 7 days.
   - It is not `pack_ambiguous`.
   - The price is ≤ the cheapest regular price in any other network. Show this as a separate badge, not as a filter.

   Drops of more than 60 % go to a "de verificat" list, not to the main list (Cora and Penny artefacts). Sort by saving in lei and in %, with filters for network and category.

## Phase 3 — explorer and popular products

1. **`explorator.html`.** Facets, all on the client:
   - the category tree (source) and the network category (`retail_categ_name`), if Phase 1 shows that it is cleaner;
   - brand;
   - private label yes or no;
   - network;
   - pack size range;
   - unit price range;
   - "on promotion now";
   - the OFF attributes, after Phase 4.

   Sort by unit price, by the gap between networks, and by breadth. Shard the facet data per top category. Each file must be < 300 KB.
2. **Brands.**
   - The price level of a brand per network (same `product_id`, regular prices).
   - The private-label share per network.
   - The private label against brands in the same category, by unit price (median lei/kg).
3. **`populare.html` — the most popular products and categories.**
   - Top products by breadth: overall, and per category.
   - For about 15 everyday categories, a comparison by unit price per network: eggs (lei/egg), milk, bread, coffee, beer, oil, sugar, flour, rice, butter, cheese, yogurt, water, chicken, potatoes.
   - Pick the categories from the data: the categories with the largest breadth. Record the list.
   - Per category and network, show:
     - the median, p25 and p75 unit price of the products carried;
     - the cheapest product and its lei/kg.
   - Caveat: this is a product-mix comparison, not the same product. Say so in the data box.
   - Popularity statistics per category:
     - the number of products;
     - the share in ≥ 5 networks;
     - the private-label share;
     - the mean store breadth.

## Phase 4 — Open Food Facts (spike first, then go or no-go)

- **Data:** use the OFF export at https://world.openfoodfacts.org/data (the CSV or JSONL dump, or the Parquet on Hugging Face).
  - Check the size with a HEAD request first.
  - **Stop and ask if the download exceeds 2 GB.**
  - Stream-filter to `countries_tags` containing `en:romania`, with no full decompress on disk.
  - Keep only the filtered file (`data/off/off-ro.parquet` or `.csv.gz`, gitignored).
  - Record the date and the row count.
- **Licence:** ODbL for the database, CC BY-SA for images.
  - Attribute OFF on every page that uses it.
  - A derived DB that we publish must stay ODbL.
  - Do not hotlink images in v1.
- **Matching (no barcode, fact 1):**
  - Match by normalized brand + name tokens + pack size.
  - Score each candidate, and keep only matches with high confidence.
  - Hand-check 100 matches and report the precision.
  - Write `off_match(product_id, code, score, rule)`.
- **Go or no-go:**
  - If ≥ 15 % of the panel products match with precision ≥ 90 %, build the analyses below.
  - If not, write the findings and stop Phase 4. Then propose the next step (for example a barcode source).
- **Analyses on matched products:**
  - Nutri-Score, NOVA group and Eco-Score against price per kg: is healthier more expensive, per category?
  - The price per 100 g of protein, or per 1,000 kcal, for staples.
  - Product origin (`origins`, `manufacturing_places`, the "produs în România" label) against price.
  - Facets in the explorer.

  Show n and the match coverage beside every number.

## Disk, safety and process

- Same rules as the level-2 brief:
  - Open sources read-only, and write nothing to DCx2.
  - Never open `/Volumes/geana`, and do not touch the VPS.
  - Do not change `db.py`, the fetchers, `generate_site.py` or `site/`.
- Mac disk: 17 GB free. Stop if free space would go below 8 GB.
- Keep `analytics/site/data/` < 400 MB. Each JSON file must be < 300 KB.
- Commit locally on `main` after each phase. Do not commit `analytics/site/data/` or `data/off/`. No push, deploy or publish.
- Use `--limit-products` for the prototypes. Then do full runs, and record the timings.

## Verification

- Phase 1: the parse precision on 50 hand-checked products is ≥ 95 %. Jacobs 250 g gives the same lei/kg in every network. The "Salam De Iarna" product is flagged.
- Phase 2: 5 promotions checked by hand against `postings`. No promotion appears with depth > 60 % in the main list.
- Phase 3: the egg comparison uses lei/egg and states n products per network.
- Phase 4: the precision and the coverage are reported, and the go or no-go decision is recorded.
- Playwright screenshots of every new or changed page (390 and 1280 px, light and dark), in `/private/tmp/claude-501/s/613301870458/scratchpad/level3-shots/`. No console errors.
- Add an entry to `docs/activity-log.md` per phase (Done / Hard / Decided, with the measured numbers). Add the open items to `docs/backlog.md`.
- At the end: beep, `say`, and a report in ≤ 15 lines.
