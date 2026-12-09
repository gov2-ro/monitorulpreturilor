# Proposal: what the dashboard reuses from the old basket UI

Date: 2026-12-10. Author: mp-local-1012 (Fable). Brief: `docs/briefs/2026-12-10-zeus-basket-ui-reuse.md`.
Status: **decided by the owner on 2026-12-10**. Build A, C, D (brief `docs/briefs/2026-12-10-reuse-acd.md`) and B (brief `docs/briefs/2026-12-10-reuse-b-localitate.md`). Fuel (E): out for now. Source name: "ANPC / Consiliul Concurenței". B: no GPS for now, a locality (UAT) selector instead. The text below is the proposal as first written.

- Old site: branch `origin/gh-pages` (`bb86dfd`, last edition 2026-09-03), generators `generate_site.py` and `build_*.py`. It stays; this proposal deletes nothing.
- Dashboard: `analytics/site/` (alimente.gov2.ro), 14 pages, methods in `docs/analytics-methods.md`.
- Rule: the dashboard takes an idea or a view. It takes no figure from the old generators.

Sizes: S = less than half a day of a Sonnet agent. M = about one day. L = two days or more.

## Summary

| # | Old page | Verdict | Size |
|---|---|---|---|
| A | `cos.html` (basket) | **Rework**: add the item detail and the monthly cost to "Coșuri" | S |
| B | `aproape.html`, `harta.html`, `stores_map.html` | **Rework**: one new page "Lângă mine" (locality view) | M–L |
| C | `date-deschise.html` | **Reuse**: a "Date deschise" section on the method page | S |
| D | `anomalii.html`, `categorii.html` | **Reuse 2 filters** on the savings list; leave the pages | S |
| E | `fuel.html`, `gas_map.html` | **Owner decision**: fuel is outside the scope of alimente.gov2.ro | M |
| F | `povesti.html` | Leave (optional: 3 cards on "Pe scurt") | S |
| – | `compare.html`, `price-index.html`, `trends.html`, `inflatie.html`, `index.html`, `tablou.html`, `analytics.html`, `pipeline*.html`, `metodologie.html` | **Leave**: the dashboard has a better version | – |

Recommended order: A, C, D (small, no new data), then B. E only if the owner wants fuel.

## What is wrong with the old figures

I read these in the code. I did not run the old builders.

- **Network index** (`index.html`, `price-index.html`): `generate_site.py::load_price_index` averages all the history, with no date filter (open backlog item). The headline "SUPECO 59 % below CORA" comes from it. Do not reuse.
- **Basket, anomalies, categories** (`build_baskets.py`, `build_anomalies.py`, `build_categories.py`): they read only the rows of the last `price_date` and take the lowest store price of a network, promotions included. The table `prices` holds changes, not daily observations, so one date sees a part of the prices. The dashboard uses the price in force and regular prices (rule v1.3).
- **Inflation** (`build_cpi.py`): basket coverage is biased before 2026-09-28 (open backlog item). The dashboard has the chained index with the bridge (v1.4).
- The old pages name two different sources (Consiliul Concurenței in the banner, ANPC on `date-deschise.html`). Check the name before any reuse of the attribution text.

## The ideas

### A. Basket: item detail and monthly cost — rework, S
- Old: choose a basket and a locality; ranking of networks by monthly cost; table of items with the cheapest product in each network.
- Dashboard now: `cost.html` "Coșuri" has 4 baskets, a weekly national series and the latest cost for each network. It has no item table and no locality.
- Proposal: add the item table (item, product chosen, regular price in each network, link to `produs.html`) and a monthly figure (weekly × 52/12). Keep the dashboard rules: regular prices, common items only for the ranking.
- Data: `nd` in `build_json.py` already has the prices; `cost.json` needs the item rows. No new source pass.
- Not in A: the locality selector. It is in B.

### B. "Lângă mine": locality page — rework, M–L
- Old: three pages. `aproape.html` lists the stores near a GPS point with the basket cost of the UAT. `harta.html` is a UAT map (networks present, basket cost, store count). `stores_map.html` shows all stores (615 KB inline).
- Dashboard now: `geografie.html` works at county and town-size level. No page answers "what do I have in my town?".
- Proposal: one page. The reader chooses a locality (search box; GPS optional, the position stays in the browser). The page shows: the networks present, each store with its index against the network median (`store_rel`, `store_ta`), the cheapest network present (already computed for each UAT in `build_geo.py`), and the basket cost in that locality (phase 2).
- Data: `stores_dim` (lat, lon, UAT), store indices, `geografie` inputs. New output: one small JSON for each county, split by UAT. Phase 2 needs a basket price for each UAT and network: median of the regular prices in force in the stores of the UAT.
- Limits to show: Penny, Lidl, Kaufland and Supeco have copied prices, so their basket is the same in every locality. Many UATs have 1–2 stores.
- UAT map (the `harta.html` idea): phase 3, only if the page proves useful. Polygons come from `core-assets`.
- Decision for the owner: GPS in the browser needs one line in the privacy text.

### C. Open data — reuse, S
- Old: `date-deschise.html` lists each data file with its fields, date and licence (CC BY 4.0).
- Dashboard now: the JSON files are public at `data/*.json`, but no page lists them.
- Proposal: a section on `metodologie.html`: file, content, fields, build date. No new file is built.
- Decision for the owner: the licence line and the exact source name.

### D. Savings filters — reuse, S
- Old: `anomalii.html` and `categorii.html` filter the price gaps by "cheapest at network X", minimum ratio and number of networks.
- Dashboard now: `produse.html` has the savings list (mean of 4 weekly regular medians, ≥ 3 networks); `explorator.html` sorts by gap.
- Proposal: add the filters "cel mai ieftin la" and "diferență minimă" to the savings list. Leave both old pages: their method (lowest store price of one day, promotions included) is weaker.

### E. Fuel — owner decision, M
- Old: `fuel.html` (ranking by network and fuel type) and `gas_map.html` (stations).
- Dashboard now: nothing. The scope is "food and drinks from supermarkets" (`analytics/scope.py`).
- Data: `gas_prices` and `gas_stations` are in the full database. I did not check their freshness (the database did not open in this session).
- My recommendation: keep fuel out of alimente.gov2.ro. If the owner wants it, make it a separate small site on the same builders, not a section of the food dashboard.

### F. Data stories — leave, optional S
- Old: `povesti.html` builds short daily insights in the browser from the anomalies, baskets and categories files.
- Dashboard now: "Pe scurt" has headline sentences. The owner asked for fewer words on this site.
- Proposal: leave. Option: 3 cards on "Pe scurt" (largest real promotion, group with the largest change, cheapest network this month) from the existing JSON.

### Leave
- `compare.html`: `produs.html` covers it (weekly price for each network, store prices, verdict).
- `price-index.html`: figures are wrong (see above); `retele.html` replaces it.
- `trends.html`, `inflatie.html`: `cost.html` covers them (index, food groups, monthly rate against HICP). The INS headline of `inflatie.html` is already an open backlog item ("show the official food rate next to the headline").
- `index.html` ("ediția zilei"), `tablou.html`, `analytics.html`: replaced by "Pe scurt" and `populare.html`.
- `pipeline.html`, `pipeline-health.html`: internal health; not for the public dashboard.

## Not checked
- The backlog says that the upstream price endpoint is down since 2026-11-06. The dashboard data is fresh to 2026-11-30 (99 % of the stores have a new posting each week). One of the two is out of date; I did not probe the API.
- I did not open the old pages in a browser; I read their text, their data files and the generators.

## Waits for the owner
1. Yes or no for the build of A, C, D, then B.
2. Fuel (E): out, or a separate site.
3. Open data (C): the licence line and the source name.
4. "Lângă mine" (B): GPS in the browser, yes or no.
