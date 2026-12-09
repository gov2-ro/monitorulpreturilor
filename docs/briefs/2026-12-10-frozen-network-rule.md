# Brief: one rule for the frozen network (Cora) in every sentence and ranking

Date: 2026-12-10. Author: mp-local-1012 (Fable). Builder: Sonnet. Owner's request: 2026-12-10 ("Cora has been bought by Carrefour; do we have recent signals?").

## Facts (measured 2026-12-10 on `data/analytics.db` and `data/analytics-geo.db`)

- Carrefour took over Cora Romania; the hypermarkets were rebranded to Carrefour in 2024 (press, 2024).
- The source still lists 11 stores named "CORA …". The fetcher read all 11 between 2026-12-02 and 2026-12-05.
- New postings of Cora by month: 2026-04 182,481 (first load, 20,489 products); then 19,449 (May), 9,669, 8,023, 6,963, 3,758, 21,920 (Oct), 17,338 (Nov), on only 300–460 products a month. About a quarter of them are promo postings.
- 98.99 % of the Cora regular prices did not change between May and October (the `frozen` rule of `build_json.py`; `meta.json` has `"frozen": ["Cora"]`).
- Conclusion: the source answers for Cora, but its prices are a stale list. The site must not name Cora as cheapest, dearest, lowest or highest anywhere.

## Now

`levelEnds` in `app.js` already leaves frozen networks out of the overview card. These places still name Cora as an extreme:
- `cost.html`: the take of "Pe rețele" ("Cora, cea mai mică (0,0 %)") and the basket take and ranking (Cora cheapest).
- `variabilitate.html` and `magazine.html`: takes ("…decât la Cora", "Cele mai mici: Cora").
- `localitate.html`: "Cea mai ieftină rețea" and the take of the level chart; the basket take "Cel mai ieftin aici".
- `geografie.html` / `geografie.json`: `cheap_nets` and "cheapest network present" (`build_json_l2.py::build_geo_json`), and the same rule in `build_localities` (`cheap`).
- Find the others: search every page for sentences built from a minimum or maximum over networks.

## Build

1. One helper in `app.js` (for example `isFrozen(name)` from `META.frozen`) and one rule: a frozen network stays in tables and charts, drawn as weaker data (ring or grey, with the label "prețuri neschimbate în sursă", as the overview strip and `cost.html` already do), but it is never the subject of a "cel mai ieftin / cel mai scump / cea mai mică / cea mai mare" sentence, never the bold minimum of a row, and never in a ranking position. In a ranked list it goes below the ranked networks, marked.
2. Builders: `build_json_l2.py` reads the frozen list (from `meta.json` or `cost.json`, the same source that `build_json.py` writes; do not compute it a second time) and leaves frozen networks out of `cheap_nets`, of "cheapest network present" and of the locality `cheap` value. Locality basket ranking: a frozen network is listed after the ranked ones with its cost, flagged, and is not "cel mai ieftin aici". Do the same in `build_json.py::build_baskets` (`per_network_latest` keeps the row with a flag `frozen: true`; the common-item set is computed without the frozen network).
3. One sentence in the data box (`BOX`) of each page that shows Cora: "Cora: prețuri neschimbate în sursă din mai 2026 (rețea preluată de Carrefour); nu intră în clasamente." Use one constant.
4. `docs/analytics-methods.md`: extend the "Frozen network" rule with the above and the measured facts.

## Rules

- Work in your git worktree on the branch `feat/frozen-rule`; first run `git reset --hard main` on it (local `main` can be ahead of your start point). Small commits; no push; no deploy; do not read `.env`; do not edit `docs/backlog.md` or `docs/activity-log.md`.
- Databases: read-only use of `/Users/pax/devbox/gov2/monitorulpreturilor/data/analytics.db` and `analytics-geo.db` through `--db` / `--geo`; no persistent table. Site data: `cp -cR /Users/pax/devbox/gov2/monitorulpreturilor/analytics/site/data <worktree>/analytics/site/data`; output only there.
- Python: `/Users/pax/devbox/gov2/monitorulpreturilor/.venv/bin/python` (call it by path).
- `build_json_l2.py` cannot run fully in a worktree (it needs `../core-assets`). Test `build_localities` with `--only-loc`; for `build_geo_json`, test the function by a small script or make the core-assets path come from an environment variable `CORE_ASSETS` with the present default (a few lines; say so in the report). `build_json.py` takes about 9 minutes; run it once at the end with `--debug` and check the basket sums still print OK.
- UI copy in Romanian, few words. Docs and comments in simple English.
- Check every changed page with Playwright (free port; 8843 and 8857 are taken) at 1280 and 390 px: 0 console errors, no sideways scroll. Read the screenshots.

## Done when

No page sentence, bold minimum or ranking names a frozen network; the list of changed sentences (before → after) is in the report; the report says which builders the overseer must rerun in the main checkout, in which order, and gives the lines for the backlog and the activity log.
