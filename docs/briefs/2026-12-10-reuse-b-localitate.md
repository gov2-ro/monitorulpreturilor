# Brief: reuse B — locality page "În localitatea mea"

Date: 2026-12-10. Author: mp-local-1012 (Fable). Builder: Opus. Owner's yes: 2026-12-10.
Context: `docs/basket-ui-reuse-proposal.md` (idea B). Methods: `docs/analytics-methods.md` (read "Level 2" first).

Owner decisions (2026-12-10): no GPS for now; the reader chooses the locality (UAT) from a selector. No fuel.

## Goal

A reader chooses a locality and sees, for that locality: which networks have stores there, which present network is the cheapest, how each store compares with its own network, and what the baskets cost there. `geografie.html` answers this only for counties and town sizes.

## Rules for the builder

- Work only in your git worktree, on your branch. Commit in small chunks. Do not push. Do not deploy.
- Do not edit `docs/backlog.md` or `docs/activity-log.md`. Put the notes for them in your final report (Done / Hard / Decided, with the measured numbers).
- You can add a section to `docs/analytics-methods.md`. Do not change an existing rule. If the design below cannot hold against the data, stop and report what you measured.
- Databases: read `data/analytics.db` and `data/analytics-geo.db` of the main checkout (`/Users/pax/devbox/gov2/monitorulpreturilor/data/`) through `--db` and `--geo`. Do not create, drop or alter a persistent table in them (TEMP tables are fine). Another agent reads them at the same time. No source pass: the full prices database is not available.
- Site data is not in git. Copy it once: `cp -cR /Users/pax/devbox/gov2/monitorulpreturilor/analytics/site/data <worktree>/analytics/site/data`. Write output there (`--out`), never into the main checkout.
- Python: `source /Users/pax/devbox/gov2/monitorulpreturilor/.venv/bin/activate` (or `venv/`). Do not read `.env`. `build_geo.py::load_pop` reads `../core-assets`, which a worktree does not have; you do not need it (`stores_geo` has `pop`, `bucket`, `county`, `uat_name`).
- UI copy is Romanian: short sentences, active voice, one term for each concept. The owner wants few words: name and number first, caveats in the foot line or in the data box (`BOX` in `app.js`).
- Use the helpers of `analytics/site/app.js`. No new library, no map tiles, no geolocation. Keep both themes and the phone width (< 640 px).
- Take no figure and no code from `generate_site.py`, `build_baskets.py` or `build_stores_index.py`.
- Another agent edits `cost.html`, `produse.html`, `metodologie.html`, `build_json.py` (`build_baskets`) and `build_json_l2.py` (`build_savings`) on another branch. Keep your edits to shared files small and local: one new function plus one call in `build_json_l2.py`, one nav entry and one `BOX` entry in `app.js`.

## Data that exists (measured 2026-12-10)

- `analytics-geo.db`: `stores_geo` (store, network, name, `uat_id`, `uat_name`, `county`, `rural`, `pop`, `bucket`, `fmt`, `is_active`; 4,107 active stores), `store_ta` (Tier-A store index from read prices, `idx`; 1,077 stores), `a_state` (final state of each Tier-A store-product with `status`: 2 API row, 1 confirmed copy, 0 unconfirmed copy).
- `analytics.db`: `stores_dim` (lat, lon; 4,238 stores in 845 UATs), `store_rel` (non-Tier-A store index, `mean_log`), `postings` (product, store, `start_day`, `end_day`, price, `promo_flag`; live = in force on the last day), `net_day` and the temp table `nd` logic of `build_json.py` (national network medians).
- `geografie.json` has `levels` (national level of each network, 100 = median) and `cheap_nets`; `build_geo_json` in `build_json_l2.py` shows how they are computed and how the two store indices are read. Reuse that code path; do not compute a second version of the store index.

## Design

### Files
- `loc-index.json`: one row for each UAT with at least one active store: `[uat_id, name, county, pop, n_stores, network bit mask]`. Must stay below 300 KB.
- `loc/<county key>.json`: the detail of every UAT of the county. Each file below 300 KB; split București if needed. Use ASCII file names (see `geo_names` in `geografie.json` for the county keys).
- The builder is one new function in `build_json_l2.py` (for example `build_localities`), called from `main`. It runs in the existing `json_l2` stage of `analytics/refresh.sh`; no new stage.

### Detail of one UAT
1. Header facts: name, county, population, number of active stores, networks present.
2. Cheapest network present: the present network with the lowest national level (`levels`), and its level. Same rule as `geografie.json` ("cheapest network present"). Show the national level of each present network as a small dot plot or a row of numbers.
3. Stores: name, network, format, store index (100 = the median of its network), number of compared products. Sort by network, then index. Add a link "hartă" to `https://www.openstreetmap.org/?mlat=<lat>&mlon=<lon>#map=17/<lat>/<lon>` (a plain link; no embedded map). A store with no index (below the product minimum) shows "date puține". For Tier-A stores use `store_ta.idx` (read prices only), as `geografie.html` does.
4. Baskets in the locality (the 4 baskets of `config/baskets.json`):
   - Store price of a product = its regular posting in force on the last day (`promo_flag = 0`). For Tier-A stores use only states with `status >= 1` if `a_state` gives them; say in the report which source you used and why.
   - Apply rule A (drop a store price outside 0.30–3.0 × the cross-network median of the product, last week).
   - Network price of a product in the UAT = median over the network's stores in the UAT. Item price = the lowest over the substitute `product_ids` (the national rule of `build_baskets`).
   - Cost for a network = Σ `qty_per_week` × item price. Rank only the networks with at least half of the items, on the items common to them (reuse the national loop: drop the network with the fewest items until ≥ 60 % of the items are common, or 3 networks remain). Give `items_found`, `items_common`, `items_total`.
   - Next to each local cost, show the national cost of the same network on the same items, so that the reader sees "here against the country".
   - A UAT with fewer than 2 rankable networks shows only the list of networks and stores, and one line "Prea puține date pentru coș".
5. Honest limits, in the foot line or the data box: Penny, Lidl, Kaufland and Supeco copy prices between stores, so their basket is close to the national one; the baskets hold pantry products only; one store in a locality is one observation, not an average.

### Page
- `analytics/site/localitate.html`, nav section "Rețele și magazine", label "Localitatea mea" (after "Geografie").
- Selector: one search input over `loc-index.json` (diacritics ignored, same `norm` as `produse.html`), result list with name, county and number of stores; sorted by population. The choice is kept in the hash (`#uat=<id>`), so that a link opens the locality. With no hash, show the selector and the 10 largest localities as shortcuts. Do not preselect a locality.
- Many communes share a name: always show the county next to the name.
- Phone: tables scroll sideways inside their card; the page body does not.
- Add a link from `geografie.html` to the new page (one line).

### Measure before you build the basket part
Count, on the real data: UATs with ≥ 1 store; UATs with ≥ 2 rankable networks for the "camara" basket; the median `items_common` there; the share of UAT × network basket prices that come from Tier-A stores. If fewer than 100 UATs have a rankable basket, stop after the stores part and report: the basket part would then need another rule.

## Checks

- For 3 UATs (București, one town of 20–100k, one commune with 1–2 stores): compare the page numbers with direct SQL on the two databases, by hand.
- The local basket of a Tier-A-only pair of networks is close to the national one (state the measured gap).
- `npx playwright` against `python3 -m http.server -d analytics/site` (127.0.0.1): no console error; the page works at 1280 px and 390 px; the hash link works on a cold load. Read the screenshots yourself.
- `--debug` on `build_json_l2.py` prints the counts above and the file sizes.

## Done when

1. The page works for every UAT in `loc-index.json`.
2. `docs/analytics-methods.md` has a section "Locality page" with the rules above as built, and the known limits.
3. The final report gives: the branch and the last commit, the measured counts, the run time added to `build_json_l2.py`, the file sizes, what you assumed, and the lines for the backlog and the activity log.
