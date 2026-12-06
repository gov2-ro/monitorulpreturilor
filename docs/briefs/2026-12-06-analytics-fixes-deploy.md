# Brief — analytics fixes after level 3, food-only scope, deploy script

Status: READY. Written 2026-12-06 by Opus (session mp-local-analytics). Builder: Sonnet.
The owner approved on 2026-12-06:
- the three fixes from the level-3 review;
- a deploy script in the style of the other GOV2 projects.

The site data is not part of the repo.
The site gets its own `.gov2.ro` subdomain for food prices from supermarkets. The name and DNS wait for the owner.

Read first:
- `docs/briefs/2026-12-06-analytics-level3.md`;
- `docs/briefs/2026-12-06-analytics-ui-design.md`;
- `analytics/site/app.js`;
- `analytics/build_l3.py` and `analytics/build_json_l3.py`;
- `../tempo-ins-dump/scripts/deploy-static.sh` (the model for the deploy script; read it, do not change it).

## 1. Navigation: 14 items do not fit

At 1280 px, "Geografie" and the items after it are cut off.
- Group the pages into 4 sections:
  - **Prețuri**: Pe scurt, Evoluție, Promoții reale, Schimbări și promoții.
  - **Produse**: Caută, Explorator, Populare, Mărci.
  - **Rețele și magazine**: Rețele, Magazine, Geografie, Disponibilitate.
  - **Metodă**: Metodă și date.
- Use a two-level nav or a dropdown, as the design system allows. Desktop shows every section without a cut. Mobile keeps the current pattern.
- Keep it in `app.js`, in one place. No new dependency.

## 2. Wrong source categories

Examples: Orbit chewing gum and Redis L-Carnitin are in "Brânzeturi". Ministicle wine and Kit Kat are in "Panificație".
- Measure first. Use a keyword rule on the name (for example `vin`, `bere`, `guma`, `ciocolat`, `cafea`), plus the network category (`retail_categ`) where most networks agree. Count how many products the rule would move, per category.
- Write `products_attr.categ_fixed` and `categ_fix_rule`. Keep the source category beside it. Never overwrite it.
- Hand-check 50 moved products, and report the precision. Apply a rule only if its precision is ≥ 90 %. Drop the other rules and record them.
- Use `categ_fixed` in the explorer, the popular products, the brands and the category comparisons.
- Say in the data box that the category is corrected, and give the rule.

## 3. Low-n warning

- On any comparison per network (category × network, popular products, brands), mark a cell with < 10 products as "date puține". Show it in grey, with the n. Leave it out of headline sentences and "cheapest" claims.
- Example: eggs at Penny, n = 5.

## 4. Food-only scope

The new subdomain is for food from supermarkets. The source category `MASTI, MANUSI, DEZINFECTANTI` (4,216 products) is not food.
- Drop it from every JSON builder, including the indices, levels, baskets, variability, explorer, search and product pages.
- Use one shared constant, so that a rebuild cannot miss a place.
- Keep drinks, including alcohol.
- Record how much the headline numbers move: the index, the network levels and the counts.

## 5. Deploy script — `scripts/deploy-analytics.sh`

Adapt the model in `tempo-ins-dump/scripts/deploy-static.sh`:
- The script does a dry run by default. It uploads only with `--go`. Never run it with `--go`: the upload needs the owner's yes in session.
- The host and the root come from `.env` (`ANALYTICS_SSH`, `ANALYTICS_ROOT`). Add the keys to `.env.example`, if the file exists, without values. Check that `.env` is gitignored.
- The remote layout is `<root>/releases/<date>-<commit>/` and `<root>/current`, a symlink that the script switches atomically. The script keeps two releases.
- Upload each release as a full copy, as tempo does. Zeus says (2026-12-06): ins.gov2.ro ships 46k files / 748 MB this way, and nobody has tested `--link-dest` on DreamHost. Run one upload at a time, because DreamHost has a process limit. Copy the script into this repo; do not call it across repos.
- Gate before the upload. The gate fails if:
  - an HTML page is missing;
  - `data/meta.json` is missing or older than the last commit of `analytics/`;
  - a JSON file named in `app.js` or in a page is missing;
  - the site holds a file > 1 MB.
- Write `release.json` (commit, build time, data max date, file count, size) into the release.
- Document it in `docs/analytics-methods.md` under "Publicare". The document root of the subdomain must point to `<root>/current`. On DreamHost, the owner sets the web directory in the panel.
- Test the script with a dry run against a local target directory, so that the script makes no SSH call.

## Rules

- These are the same disk and safety rules as level 3:
  - Open the source read-only. Write nothing to DCx2. Do not touch the VPS.
  - Do not change `db.py`, the fetchers, `generate_site.py` or `site/`.
  - No push and no deploy.
- Rebuild the JSON, then take Playwright screenshots at 390 and 1280 px, in light and dark, into `/private/tmp/claude-501/s/613301870458/scratchpad/fix-shots/`. Expect no console errors, and no cut-off nav at 1280 px.
- Commit locally on `main`. Make one commit per item, or group the small ones. Add an entry to the activity log and to the backlog.
- At the end: beep, `say`, and a report in ≤ 12 lines, with the measured numbers.
