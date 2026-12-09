# Brief: research — where the networks open their stores

Date: 2026-12-10. Author: mp-local-1012 (Fable). Researcher: Opus. Owner's request: 2026-12-10.

## Owner's questions

- "Could we derive some strategy from where the stores of each network are open? Are there networks that prefer big cities?"
- "Could we add a map view with logos for all the shops in the network? Would that be overkill?"
- The owner allows INS or data.gov.ro data through the gov2.ro MCP server (`https://mcp.gov2.ro/mcp`, tools named `…gov2_ro_Igor…`: `describe_source`, then `call_source`). That server records each call: send no personal data.

## What exists

- `data/analytics-geo.db`: `stores_geo` (4,107 active stores: network, name, `uat_id` = SIRUTA, `uat_name`, `county`, `rural`, `pop`, `bucket`, `fmt` = store format). `data/analytics.db`: `stores_dim` (lat, lon). Both in `/Users/pax/devbox/gov2/monitorulpreturilor/data/`; open them read-only.
- `geografie.json` / `geografie.html` already show: the share of the population that has each network in its own locality, by town-size bucket (`c3`), and the cheapest network present. Read `docs/analytics-methods.md` ("Geography and town size") and `docs/analytics-level2-findings.md` first, so that you do not repeat them.
- Reference data: `/Users/pax/devbox/gov2/core-assets/` (read `docs/projects.md` there first: it is the map of which project holds which data; population by UAT is in `data/geo/uat-populatie.csv`). Use it before any download.
- Facts to respect: Selgros is B2B and out. Cora is a stale list in the source (rebranded to Carrefour in 2024): report it apart. A store exists in the data only if the source lists it; coverage of small independent shops is nil, so every statement is about these 9 networks, not about retail in general. `fetch_prices.py` discovers stores around anchors; ask yourself whether rural stores can be missed, and say what you can and cannot check.

## Research questions (measure each; give the number, the n and the method)

1. Town size: for each network, the split of its stores by population bucket and rural / urban; the median and the quartiles of the locality population of its stores; the smallest locality where it has a store. Which networks are "big city", which reach villages? Use a clear measure (for example the share of stores in localities under 20,000 people) and rank the networks.
2. Reach: for each network, the number of localities and counties with a store, and the share of Romania's population that lives in a locality with a store (compare with `c3`; it must agree).
3. Density: people per store, by network and county; counties where a network is absent or thin.
4. Format mix: how the formats (`fmt`: hypermarket, supermarket, proximity, discounter) split by town size, per network (Carrefour and Profi have several formats).
5. Co-location: in which localities is a network alone among the 9; which pairs of networks appear together more often than chance (state the measure, for example lift or Jaccard); does a discounter follow the others or open first in small towns? The data has no opening dates: say so, and do not infer time order.
6. Within big cities: stores per 10,000 people in București and the cities above 100,000; distance to the nearest store of the same network and of another network (haversine on `stores_dim`), as a measure of spacing.
7. Purchasing power (only if a clean county or locality series exists in core-assets or through the gov2.ro MCP; otherwise skip and say why): does the store count per person of each network follow the county mean net wage or the unemployment rate? Report the correlation with n = 42 and say plainly when it is weak. Name the dataset, the year and the source for each external number.
8. Map: is a store map worth it? Count the stores per network; judge two forms: (a) an SVG dot map on the existing `judete.geojson` outline, dots coloured by network, with network filter chips, no third-party tiles; (b) a tile map (Leaflet + OpenStreetMap) with logo markers. Give the costs: page weight, third-party requests and privacy text, clutter with 4,082 logos, phone use. Recommend one. The overseer's present view: (a) is enough, logos belong in the legend and chips, and (b) is overkill; test that view against what the data would show at national and at city zoom.

## Output

- One file: `docs/analytics-location-findings.md`, in simple English (short sentences, active voice), with a table for each question, the method in one or two lines, and "What I could not check". Keep the measured numbers exact.
- At its end: a proposal for one page ("Unde sunt magazinele") — at most 6 charts or tables, each with the sentence it would support and the JSON it needs (fields and rough size). Rank them by value to a reader. Mark the statements that are too weak to publish.
- Keep every script that you used in a scratch folder outside the repository and list its path in the report; do not add code to the repository. Do not change any site file or builder.

## Rules

- Work in your git worktree on the branch `research/store-location`; first run `git reset --hard main` on it. Commit only the findings file. No push; do not read `.env`; do not edit `docs/backlog.md` or `docs/activity-log.md`.
- If the gov2.ro MCP tools are not available to you (search your deferred tools for "Igor" or "gov2"), use core-assets only, and say so. Do not scrape INS by hand.
- Report what you measured and what you assumed. A finding with a caveat is better than a confident guess.
