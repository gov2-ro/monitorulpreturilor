# Brief: page "Unde sunt magazinele" (store map and location patterns)

Date: 2026-12-10. Author: mp-local-1012 (Fable). Builder: Opus. Owner's request: 2026-12-10 (a store map; what the store locations say about each network).
Research: `docs/analytics-location-findings.md` (read all of it first; it has every number, method and limit). Research scripts, for reference only: `/private/tmp/claude-501/s/265514174537/scratchpad/location-research/` (`analyse.py`, `analyse2.py`, `ladder.py`).

## Decisions (Fable)

- One new page `analytics/site/locatii.html`, nav label "Unde sunt magazinele", in the section "Rețele și magazine", after "Geografie".
- The map is an SVG dot map on the county outline (`judete.geojson`), no tiles, no library, no third-party request. Logos go in the filter chips and the legend, not on the map. A tile map with 4,082 logo markers is rejected (clutter, third-party requests, scroll conflict on phones).
- The page states patterns, not strategy or intent. The source has no opening dates: no sentence says who came first or who follows whom.
- Cora is a stale list in the source: it is drawn as weaker data (grey ring) and is in no ranking and no sentence. Selgros (B2B) is out.

## Page content, in this order

1. **Opener**: one sentence with the strongest contrast (share of stores in localities under 20,000 people: the highest and the lowest network, from the data).
2. **Map** ("Harta magazinelor"): all active stores as dots, colour = network (`netColor`). Chips with logos filter by network (reuse `chipRow` and the selection state of `app.js`, so that a chip choice behaves as on the other pages). With one network selected, its dots are on top and the others are faint. An inset beside or below the map shows București and Ilfov at a larger scale with the sector outlines (26 % of all stores are there). The take line gives the count of stores and localities of the selection. Dots have no tooltip per store at national scale (too dense); the foot line links to "Localitatea mea" for the stores of one locality. Phone: map on top at full width, inset below; no pan or zoom.
3. **Town-size profile** ("Orașe mari sau localități mici"): one 100 % stacked bar for each network over the five population buckets, sorted by the share under 20,000 people; n beside each bar. Table view with the median locality population and the smallest locality.
4. **Villages** inside the same section or a small table: rural stores, and the share of them more than 15 km from any town of 20,000 people (Profi 57 % against suburban rural for the others). State the lower-bound limit for villages.
5. **Who is alone, who comes together** ("Singure sau împreună"): the count of localities where a network is the only one of the 9, and a 9 × 9 conditional table "of the localities with row network, the share that also have column network" as a heat table with the numbers printed. Take: Profi is the only network in 418 of the 471 single-network localities. No lift values; no time order.
6. **Reach and density** ("Câți oameni au magazinul aproape"): table for each network: stores, localities, counties, share of the population living in a locality with a store; one line for "none of the 9" (33.8 %). It must agree with `geografie.json` `c3` to 0.1 point.
7. **Big cities** ("În orașele mari"): stores per 10,000 people for București and the cities above 100,000 (dot plot or table), and the median distance to the nearest store of the same network in București (Mega 210 m against 1.0–1.6 km for the discounters).
8. **Wages** ("Salarii și magazine", last, small): scatter of the 42 counties, x = mean net wage 2024, y = stores of the 9 networks per 100,000 people, with ρ printed (Spearman, all networks together only). Foot line: correlation, not cause; county means hide the towns; INS source lines exactly as the findings file cites them (INS TEMPO FOM106E, 2024; licence sentence as given there).
9. **Data box** (`BOX` entry): result, method in one sentence, limits: only the 9 networks; small villages are a lower bound (store discovery probed localities of 2,500 people or more); no opening dates; București is one locality; Cora.

Drop item 7 or 8 if the page becomes too long to scan; say so in the report. The owner wants few words: one take sentence per card, caveats in foot lines.

## Builder

- One new function in `analytics/build_json_l2.py` (for example `build_locations`), called from `main` after `build_localities`, plus a switch `--only-locations` like `--only-loc`. It writes `locatii.json` (all the tables above and `pts`: `[lat, lon, network index]` for each active store, coordinates rounded to 4 decimals) and `bucuresti.geojson` or an inline key with the simplified outline of the București sectors and Ilfov (target below 30 KB; simplify the LAU polygons with a small Douglas-Peucker in the builder, or reuse what `judete.geojson` was built with).
- Inputs: `analytics-geo.db` (`stores_geo`), `analytics.db` (`stores_dim` lat, lon), core-assets (`data/geo/uat-populatie.csv` for all UAT populations and coordinates, `data/geo/ro_admin_lau_simplified_polygon.geojson` for the sectors), `config/ins_county_2024.json` (committed with this brief: county wage and unemployment 2024 with their INS source lines), and the frozen list (`meta.json`).
- Core-assets path: take it from an environment variable `CORE_ASSETS` with the present default (`../core-assets` from the repository root), in one helper used by every reader of core-assets in `build_json_l2.py` and `build_geo.py`. In your worktree set `CORE_ASSETS=/Users/pax/devbox/gov2/core-assets`. Do not edit core-assets.
- Reproduce the research numbers: your `locatii.json` must give the same values as the findings file (Penny 46.7 % under 20,000; Profi alone in 418 localities; Mega 533 of 996 in București; reach Profi 60.4 %, none 33.8 %; Mega nearest-Mega median 210 m; ρ = +0.64). Print them in `--debug` and list each pair (findings, yours) in the report. If one differs, find out why before you go on.
- Add both new files to the "Date deschise" list in `metodologie.html` and a card or a link on the overview only if it fits without crowding (optional; say what you did).
- `docs/analytics-methods.md`: a section "Store locations page" with each measure, its source and the limits.

## Rules

- Work in your git worktree on the branch `feat/locatii`; first run `git reset --hard main` on it (local `main` is ahead of your start point). Small commits; no push; no deploy; do not read `.env`; do not edit `docs/backlog.md` or `docs/activity-log.md`.
- Databases: read-only, by absolute path (`/Users/pax/devbox/gov2/monitorulpreturilor/data/analytics.db`, `analytics-geo.db`); no persistent table. Site data: `cp -cR /Users/pax/devbox/gov2/monitorulpreturilor/analytics/site/data <worktree>/analytics/site/data`; output only there. Python: `/Users/pax/devbox/gov2/monitorulpreturilor/.venv/bin/python` by path.
- Another agent works on the branch `feat/frozen-rule` in `app.js`, several detail pages, `build_json.py::build_baskets` and `build_json_l2.py` (`build_geo_json`, `build_localities`). Keep your edits to shared files small and local (new function, one call, one nav entry, one `BOX` entry, the core-assets helper).
- No new library. Helpers of `app.js`, tokens of `style.css` (cards use `var(--card)`), both themes, phone width. Colour is never the only signal: with one network selected, say its name and count in the take.
- Check with Playwright on a free port (8843 and 8857 are taken): the new page and the pages you touched at 1280 and 390 px, light and dark; 0 console errors; no sideways scroll. Look hard at the map screenshots: Romania must not look stretched (use a projection with the cos(latitude) correction, as the county map of `geografie.html` does), dots must be legible at 390 px, and the inset must read as an inset.

## Done when

The page works with every chip selection; the numbers equal the findings; the methods section exists; the report gives the branch and last commit, the files changed, the number pairs, the JSON sizes, the run time added to `build_json_l2.py`, what you verified and what you did not, what you assumed or dropped, and the lines for the backlog and the activity log.
