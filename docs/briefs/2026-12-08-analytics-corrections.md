# Brief — analytics corrections: index start, first basket week, Cora promo depth, Mega jump

Status: READY. Written 2026-12-08 by Opus (session mp-local-analytics). Builder: Sonnet.
The owner approved on 2026-12-08 ("da-i bataie"). These four numbers on alimente.gov2.ro can mislead a reader. Each one is a backlog line (`docs/backlog.md`, the four "Analytics:" lines from 2026-12-06).

Read first:
- `docs/analytics-methods.md`, `docs/data-notes.md` ("Basket coverage before 2026-09-28");
- `analytics/build_json.py` (`build_cost`, `build_baskets`, the network promo block near `promo_depth`);
- `analytics/build_panel.py` (`promo_agg`);
- `analytics/site/cost.html`, `analytics/site/retele.html`, `analytics/site/app.js` (`dataBox`);
- the memory rule: minimal UI words. Caveats go in the "Datele acestei pagini" box. Do not add lead paragraphs.

## Method for every item

Measure first, then fix, then record. For each item, write the number before and after into the activity log. If the measurement shows that the number is right, do not change it. Record why, and close the backlog line `[-]` with the reason.

## 1. Index flat Jun–Sep

Fetch coverage was low before 2026-09-28, so the index saw few changes.
- Measure the matched products per week in the chained index, per network. Find the first week from which coverage is stable.
- Fix:
  - The chart keeps the full series. The weeks before that date are grey, with one short label (for example "acoperire mică").
  - Headline numbers (the change since X, the takes on `index.html` and `cost.html`) use only the period from that week.
  - Put the date and the reason in the data box.

## 2. First basket week (late April) is high

Every basket drops 5–10 % after week 1.
- Measure the networks and items priced per basket in weeks 1–3.
- Fix: start each basket series at the first week in which all ranked networks have prices. Use the coverage rule that exists (≥ 80 %).

## 3. Cora promo depth 162 %

The promo price is on average above the last regular price.
- Find the cause:
  - the depth formula (sign, base);
  - the Cora promo flag, which may never clear (the 60-day rule cut 67 % of Cora promo postings);
  - the pack mix behind one `product_id`.
- Fix the formula, or exclude the invalid postings with a named rule. Check the depth of every network after the fix: a valid depth is between 0 % and 60 %.
- If the fix needs `promo_agg` to change, you may rerun `build_panel.py --db /Volumes/DCx2/tmp/prices-full-merge.db` (~45 min, one read of DCx2, about 4 GB on `/` while it runs). Delete `data/analytics_stage.db` after it. Run the panel only once, after every change to it is ready.

## 4. Mega index +1.5 % in one week (start of Oct 2026)

- Count the Mega products per week, and the products that enter and leave the chain in that week.
- If the jump comes from coverage, not from prices, fix the chain: for example a minimum overlap of matched products per week, or a cut of that link. Record the rule.
- If the prices really moved, keep the number and give 3 example products in the log.

## Rules

- Rebuild only what you change: `build_json.py`, `build_json_l2.py`, `build_json_l3.py` (the `json`, `json_l2` and `json_l3` stages), plus `build_panel.py` only for item 3 if needed.
- Do not run `analytics/update.sh`, `merge_vps_snapshot.py` or `refresh.sh`. Another agent builds the update cycle in parallel (brief `2026-12-08-update-cycle.md`). Do not edit its files.
- Do not write to `/Volumes/DCx2/tmp/prices-full-merge.db`. Open it read-only (`immutable=1`).
- Do not change `db.py`, the fetchers, `generate_site.py` or `site/`. No push, no deploy.
- Update `docs/analytics-methods.md` for each changed rule.
- Take Playwright screenshots of `cost.html`, `index.html` and `retele.html` at 390 and 1280 px, in light and dark mode. Save them in `/private/tmp/claude-501/s/613301870458/scratchpad/corr-shots/`. No console errors.
- Commit locally on `main`, only your files. Name each path in `git add`; never use `git add -A`. Close the backlog lines, and add one activity-log entry (Done / Hard / Decided, with before and after numbers).
- At the end: beep, `say`, and a report in ≤ 12 lines.
