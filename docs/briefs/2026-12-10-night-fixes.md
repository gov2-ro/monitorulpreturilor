# Brief: night bundle — seven small items on the dashboard

Date: 2026-12-10 (night). Author: mp-local-1012 (Fable). Builder: Sonnet. Authority: the owner's relay through zeus-0812 ("develop as much as possible without my assistance"); no push, no upload.

Do the items in this order, one commit for each. If an item fights you for more than about 30 minutes, write down what you found, skip it and take the next one.

## Rules

- Work in your git worktree on the branch `feat/night-fixes`; first run `git reset --hard main` on it. No push; no deploy; do not read `.env`; do not edit `docs/backlog.md` or `docs/activity-log.md` (draft the lines in your report).
- Databases: read-only use by absolute path (`/Users/pax/devbox/gov2/monitorulpreturilor/data/analytics.db`, `analytics-geo.db`); no persistent table. Site data: `cp -cR /Users/pax/devbox/gov2/monitorulpreturilor/analytics/site/data <worktree>/analytics/site/data`; output only there. Python: `/Users/pax/devbox/gov2/monitorulpreturilor/.venv/bin/python` by path. For builders that read core-assets, set `CORE_ASSETS=/Users/pax/devbox/gov2/core-assets`.
- `build_json.py` takes about 9 minutes: run it at most twice. `scope.ensure_food_only` opens the database read-write; it is idempotent; if you want no write at all, bypass it in your test wrapper, not in the code.
- UI copy in Romanian, few words, number first, caveats in foot lines or the data box. Docs and comments in simple English. No new library. Both themes, phone width.
- Check each changed page with Playwright on a free port (8843 and 8857 are taken; stop only your own server) at 1280 and 390 px: 0 console errors, no sideways scroll. Read the screenshots.
- Stop and report if a step would change a method rule that this brief does not name.

## Items

1. **Notes (Pinz) on locality and location pages.** `routeKey` in `app.js` keeps only `id=` from the hash, so every locality shares one note route. Keep `uat=` too. Check what `locatii.html` writes in the hash and decide whether its route needs anything (a network filter is a view, not a page: probably not).
2. **`locatii.html`: a link with a preselected network.** Opening `locatii.html#net=Mega` on a cold load showed all networks. Find the hash format that the chips write; make a cold load with that hash select the network; say in the report which link form works.
3. **`build_json_l2.py`: a failed run must not lose the search shards.** `write_search` (or its caller) deletes the old `search-*.json` before the run is sure to finish. Write the new shards first, then delete only the stale ones with a higher index.
4. **Basket card on the overview.** The frozen-network rule is now in place, so the basket card can return: "Coșul de Cămară", the cheapest ranked network and its weekly cost, with the sparkline of the national basket series; link to `cost.html`. Use a shared helper with `cost.html` for the sentence, as the other cards do. The grid stays 3 × 3: the basket card takes the place of the "Disponibilitate" card.
5. **A way from the overview to the new page.** Add the link "Unde sunt magazinele" (`locatii.html`) to the card "Mărimea localității", beside "Localitatea mea". No new card.
6. **Official food rate beside our headline.** Readers compare our change (regular prices of supermarket products since May) with the annual all-items inflation. Show the official food change for the same months next to it: on `cost.html` under the h1, and in the foot or second line of the overview card "Evoluția prețurilor". Source: `official_cpi` as already exported in `cost.json` (`hicp`, CP01); compute the change between the same two months as our window, with the months named, because Eurostat lags by one month. Wording: say "produse din supermarket" for ours and "alimente, Eurostat (IAPC)" for the official one; show both numbers; do not say that one is right, and do not say that inflation is lower. If the months needed are not in `cost.json`, add them in `build_json.py` from `official_cpi` (small change) and say so. Read `docs/analytics-methods.md` ("Indices", HICP lines) first.
7. **Monthly fixed panel on fresh months only.** `fixed_panel` in `build_json.py` still spans the June–September gap on carried prices. Restrict it to the months whose weeks are fresh (the `fresh` list); months inside the gap become `null`, and the chart "Ritm lunar față de inflația oficială" hatches or omits them as it does for the chained index. Add the rule to the methods doc.

## Also check, without changing code unless it is one line

- The overview at 700 px and 800 px wide (two card columns): overlaps, orphan card in the last row.
- Keyboard: Tab through the header tabs and the chips on `locatii.html`; the focus ring must be visible in both themes.

## Report

Worktree, branch, last commit; for each item: done / skipped, files, what you measured, what you verified in the browser and what you did not; the builders that the overseer must rerun in the main checkout and their order; what you assumed; draft lines for the backlog and the activity log.
