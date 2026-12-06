# Analytics level 2: findings (measure first)

Date: 2026-12-06. Brief: `docs/briefs/2026-12-06-analytics-level2.md`. Method: `docs/analytics-methods.md`, section "Level 2".
Source: `/Volumes/DCx2/tmp/prices-full-merge.db` (67,399,765 `prices` rows, 207 fetch passes, 2026-04-14 → 2026-12-05), read once in rowid order by `analytics/build_geo.py --scan` (573 s). Derived: `data/analytics-geo.db` (671 MB).

## 1. Copied prices (fact 3), quantified

### How copies were found
- Sentinel propagation writes one block per network: rows of one Tier-A network, store after store, in consecutive rowids. A run of one network in one pass is a copy if it touches ≥ 30 % of the network's active stores (minimum 10).
- The run sizes are bimodal, so the threshold is safe. API runs touch 1–13 stores of one network; copy runs touch 22–24 (Supeco, 26 stores), 61–202 (Kaufland), 178–407 (Lidl) and 452 (Penny). Kaufland also has 25 runs of 31–60 stores (below its threshold of 61, kept as API) and 11 runs of 61–100 stores (counted as copies, 1,203 rows). These are marginal; I did not check their dates.

### Share of rows that are copies (whole history)
| Network | Rows | Copies | Share |
|---|---|---|---|
| Kaufland | 18.0 M | 12.1 M | 67.3 % |
| Supeco | 0.38 M | 0.25 M | 66.4 % |
| Lidl | 8.27 M | 3.99 M | 48.3 % |
| Penny | 6.72 M | 2.63 M | 39.2 % |

Copies start in June 2026 (sentinel mode, 2026-06-23). Penny had almost no copies in Aug–Oct and in Dec (I did not check why; the sentinel guard for frozen dates is one candidate). Monthly table: `pass_stats` in `analytics-geo.db`.

### The brief's assumption was wrong: Tier-A stores are read often, not only on the weekly full scan
- Sentinel mode skips an anchor only if its whole cluster is non-sentinel Tier-A stores. Mixed clusters (with Profi, Mega or Carrefour) still call the API, and the API returns every store in the buffer. In the last 30 days, the median Tier-A store has API rows in 9–10 of 29 passes. Never read in 30 days: Penny 17, Lidl 8, Supeco 1, Kaufland 0 stores.
- So "full-scan observations only" was the wrong filter. Most passes reach ≥ 30 % of a Tier-A network's stores through the API.
- The decision: keep the final state of each Tier-A store-product with a status. Status 2 means the last write is an API row. Status 1 means a copy, followed by a later API row of the same store (an unchanged price writes no row, so the read confirmed the copy). Status 0 means a copy that no read confirmed. Final state, all 5.54 M Tier-A pairs: API 19.4 %, confirmed copy 77.8 %, unconfirmed copy 2.8 %. Per network, the unconfirmed share is Penny 2.5 %, Lidl 3.0 %, Kaufland 2.8 % and Supeco 5.7 %.

### What the reads show
- 2.78 M API rows overwrite a copy. 634 k of them change the regular price by more than 0.5 %. In November, 91–99 % of these corrections set the store to the price that most stores of the network had in the same pass. So the corrections are timing (a stale sentinel price), not regional prices.
- Store index on read prices only (`store_ta`, regular prices, status ≥ 1, read in the last 30 days): p5–p95 is 99.9–100.0 (Penny), 100.0–100.1 (Lidl), 100.0–100.0 (Kaufland), 99.9–100.0 (Supeco). With copies (method of the Magazine page): Penny 99.2–100.2, Lidl 99.7–100.2.
- **Conclusion:** Penny, Lidl, Kaufland and Supeco have national prices in our data. The flat result is real, not a copy artefact. The copies add noise, not uniformity.

## 2. Truncation (fact 4), quantified
- `fetch_prices._cluster_anchors` rerun on the 4,107 active stores gives 913 anchors. The pool is the number of active stores inside the anchor's buffer, any network. Pools ≤ 20: 722 anchors; 21–50: 181; 51–80: 7; > 80: 3 (all at 1.25–2.5 km radius, București).
- Only 5 active stores (all Mega, București) lie only in buffers with a pool > 50. Every other store is in at least one buffer that the API returns in full.
- **Conclusion:** with the current clustering, the 50-store cap does not bias city prices. Limit: the clustering of earlier months (before the adaptive split) may differ; this check uses today's store list.
- The ghost filter is real: products never seen are asked only on full-scan runs. The October spike of new listings (Auchan 12,098 in one month) is discovery, not new products.

## 3. A product is never marked as gone (new; affects D)
- `db.propagate_last_checked` (since 2026-05-23 for skipped stores, and since 2026-07-06 after every API call) moves `last_checked_at` for every product of every store in a fetched cluster. Nothing deletes from `prices_current`.
- So a posting stays live until the store stops being fetched. "Active" means "listed once, and the store is still fetched", not "on the shelf".
- **Decision:** D3 delistings and the life of a product are not measurable; the page says so. D1, D2 and D4 use "active" with this caveat. Active = the store's last posting reaches the last 4 days (every active store was checked within 4 days; the last pass on 2026-12-05 did not reach all stores).
- Tier-A breadth is a copy artefact: Lidl, Kaufland and Supeco products are in a median 100 % of stores, and Penny products in 84 %. D2 shows only the networks without copies.

## 4. Format and town size (fact 5)
- Only București has more than 300,000 inhabitants (1.72 M, RPL 2021). So the "> 300k" bucket is București. Cluj-Napoca, Timișoara, Iași and Constanța are in 100–300k.
- Profi: the 310 stores in localities under 5,000 inhabitants have index 103.4. The split by name gives 103.4 for both "PROFI …" names (n = 152) and locality names (n = 158). So for Profi it is the size of the locality, not the name format. Profi with a locality name in 100–300k: 102.7 (n = 119).
- Mega: Mega Image 97.5–97.9 and Shop&Go 100.6–101.4 in every bucket. The 98.1 of Mega in small towns (fact 2) is the format mix (more Mega Image there), not the town size.
- Carrefour: Express 105.3–106.7 in cities, hypermarkets 96.9–97.3. The 102.3 in București is the Express share.

## 5. Decisions per question
| Question | Supported? | Decision |
|---|---|---|
| A1–A4 | Yes, per `product_id` | Weekly regular median from `net_day` (rule B); live prices on the last 4 days (rule A); promo episodes counted once per network, start day and price (copies count once). A generic name (for example "Bere Blonda", id 1010550) can hold several packs, and its promo discount then comes out negative; the page shows "date neclare". |
| A5 | Yes, with care | Gap ≥ 100 % can be a pack error under one id (for example "Salam De Iarna 400g" +407 %). The footnote says so. |
| B1, B2, B3 | Yes | Non-Tier-A: `store_rel` (≥ 50 products). Tier-A: `store_ta` (read prices). B3 is not drawn for networks with a standard deviation below 0.2 % (all four Tier-A networks: the split of noise is meaningless). |
| B4 | Partly | Presence is per UAT, not travel distance. Shown as "population with a cheap network (level ≤ 98) in its own locality". |
| C1 | Yes | Reproduces fact 2 exactly for the non-Tier-A networks (same `store_rel`): Profi < 5k 103.4, Mega 5–20k 98.1, Carrefour > 300k 102.3 and 5–20k 99.0. Tier-A on read prices: 100.0 in every bucket. |
| C2 | Yes for Profi, Mega, Carrefour | Format from the store name. |
| C3 | Yes | Population per UAT, RPL 2021. |
| D1 | Partly | "Active" ≠ "on the shelf" (section 3). |
| D2 | Non-Tier-A only | Stores with an API row in the last 30 days. |
| D3 | Listings only | Delistings and product life: not supported. |
| D4 | Yes, with the D1 caveat | Classes in `docs/analytics-methods.md`. |

## 6. Headline answers (all from the JSON files)
- **A.** Across 21,690 panel products with ≥ 4 comparable weeks, Cora is the cheapest network most of the time for 60 % of the products it carries, then Penny 45 %, Supeco 42 %, Auchan 33 % and Profi 33 %; Mega 11 % and Carrefour 14 %. Example: Jacobs Kronung 250 g, Cora 23,99 lei against Penny 34,99 lei.
- **B.** Inside one network, county differences are small. Profi county medians span 98.7 (Hunedoara) to 103.1 (Cluj, Timiș). Share of store variance between counties: Auchan 59 %, Carrefour 19 %, Profi 7 %, Mega 4 %; the rest is between and inside localities. 52 % of the population has Cora, Penny or Supeco in its own locality; in Vrancea only 27 %, in Dâmbovița 29 % and in Botoșani 30 %.
- **C.** The only clear town-size effect is Profi in localities under 5,000 inhabitants (+3.4 %). Mega and Carrefour differences are store format. In localities under 5,000 inhabitants, 81 % of people have no tracked store in their locality. Where a store exists, it is mostly Profi (level 100.1); in București the cheapest present network is Cora (96.4).
- **D.** 74 % of the 89,100 active products are in one network only. Only 4.0 % are "everywhere". The largest overlap is Carrefour–Cora (11,165 products, Jaccard 37 %). Mega Image stores have a median of 5,449 products; Shop&Go stores have 2,774.

## 7. Timings (Mac, USB 2 source)
- `build_geo.py --scan`: 551 s (first run), 573 s (second run, with the final state). The first run used the full-scan logic, which proved wrong (section 1), so the scan ran twice.
- `build_geo.py --derive`: 12 s. `build_json_l2.py`: 95–102 s (22,784 product files, 129 MB; largest 18 KB; search index in 6 shards of at most 263 KB).
- Prototypes: scan `--max-rows 3000000` 16 s; JSON `--limit-products 300` 57 s.
