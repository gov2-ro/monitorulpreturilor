# Brief: tab navigation, new site name, overview landing page

Date: 2026-12-10. Author: mp-local-1012 (Fable). Builder: Opus. Owner's request: 2026-12-10, after the local preview.

## Owner's words

- The two navigation rows "look a bit off": make them a tab-like system.
- Fit the site title in the first navigation row.
- Rename the site. Owner's draft: "Prețuri rețele supermarket". Fable's choice: **"Prețuri în supermarketuri"** (the draft is a cluster of three nouns; this form is shorter and reads as Romanian). The name is one constant: the owner can change it in one place.
- Landing page: an intro paragraph and the conclusions of the whole dashboard, very brief, with the main numbers and sparklines. Add an overview tab before "Prețuri".

## Rules for the builder

- Work only in your git worktree, on the branch `feat/nav-overview`. Your worktree can start behind local `main`: run `git reset --hard main` on the new branch before the first edit (local `main` holds unpushed work that you need). Commit in small chunks. Do not push. Do not deploy.
- Do not edit `docs/backlog.md` or `docs/activity-log.md`. Put the notes for them in your final report (Done / Hard / Decided).
- Site data is not in git. Copy it once: `cp -cR /Users/pax/devbox/gov2/monitorulpreturilor/analytics/site/data <worktree>/analytics/site/data`. No builder run is needed: the overview reads the JSON files that exist. If a number that you need is in no JSON file, leave that card out and report it; do not change a Python builder.
- No new library. Use the helpers of `analytics/site/app.js` and the tokens of `style.css`. Keep both themes and the phone width (< 640 px).
- UI copy is Romanian with diacritics: short sentences, active voice, one term for each concept. The owner wants few words.
- Do not read `.env`. Docs and code comments are in simple English.
- Check with `npx playwright` (or the `playwright` node module) against `python3 -m http.server -d analytics/site` on 127.0.0.1 and a free port (8843 and 8857 are taken): every page of the site at 1280 px and 390 px, light and dark; 0 console errors; no sideways scroll of the page body. Read the screenshots yourself and judge them as a designer would.

## 1. Navigation as tabs (`app.js::boot`, `style.css`)

Now: row 1 = brand + "experimental" badge + "Date până la"; row 2 = section links; row 3 = page links of the section. Three rows of plain text links.

Build:
- Row 1: brand (left), then the section tabs on the same row, then "Date până la …" (right). The "experimental" badge stays next to the brand, linked to the method page.
- Row 2: the pages of the active section, as a tab strip that visibly belongs to the active section tab (shared surface or a joined border; choose one treatment and keep it quiet). A section with one page shows no row 2.
- Active states must be clear without colour alone (weight or a border), with `aria-current` as now. Keyboard focus stays visible.
- Phone: the brand and the date take the first line; the section tabs scroll sideways on their own line without a scrollbar that breaks the layout; the active tab is scrolled into view. The page body never scrolls sideways.
- Keep the header height close to the present one on desktop: two rows, not three.

## 2. Site name

- One constant in `app.js` (for example `SITE = "Prețuri în supermarketuri"`), used by the brand. Replace "Prețuri în magazine" in every `<title>` of `analytics/site/*.html` and in any other visible text. Report every place that you changed.
- Do not rename files, the domain or the repository.

## 3. Overview landing page

Structure (decided):
- New first section tab **"Sinteză"** with one page: `index.html`. It is the landing page.
- The present content of `index.html` ("Pe scurt": the price index, the network levels, the food groups) stays on this page; it becomes the first blocks of the overview. The section "Prețuri" then starts with "Evoluție" (`cost.html`). There is no separate "Pe scurt" page: two summary pages would repeat each other.
- Fix every link that points to "Pe scurt".

Content of `index.html`, in this order:
1. **Intro** (one paragraph, at most 3 sentences): what the site is and what it covers. Take the counts and the date from `meta.json` (stores, networks, products, last day). Say that it compares regular prices of the same product across networks. No promise, no adjective.
2. **Conclusions**: a grid of small cards, at most 9. Each card = one sentence with its main number, one sparkline or one mini plot when a series exists, and a link to the page with the detail. Candidates, with the file that holds the data (read each file before you write the sentence):
   - Prices over time: the index change since the base week (`cost.json`, series "all") → `cost.html`.
   - Food groups: the group that rose most and the one that rose least or fell (`cost.json` `groups`) → `cost.html`.
   - Networks: the lowest and the highest network level (`retele.json`) → `retele.html`.
   - Basket: the cheapest network for "Coșul de Cămară" and its weekly cost, with the basket series (`cost.json` `baskets`) → `cost.html`.
   - Real promotions now: the count, and the network with most (`promotii.json`) → `promotii.html`.
   - Price changes: how often prices change in 30 days (`variabilitate.json`) → `variabilitate.html`.
   - Stores of one network: how much they differ; which networks are uniform (`magazine.json`) → `magazine.html`.
   - Geography: the town-size or county finding that `geografie.html` leads with (`geografie.json`) → `geografie.html`, and a link to `localitate.html` ("Localitatea mea").
   - Products: the number of products and the largest price gap between networks (`produse.json`) → `produse.html`.
   - Own labels: the share of own-label products (`marci.json`) → `marci.html`.
   Choose the cards whose data is solid; drop a weak one instead of hedging it.
3. The existing charts of "Pe scurt" below the cards, unchanged in method.
4. The data box as now (update the `BOX` entry of `index.html` if the content needs it).

Rules for the numbers:
- Every number comes from the JSON at render time. No figure is typed into the HTML.
- Reuse the rule of the detail page for each sentence: the same series, the same base, the same low-n exclusions (`LOW_N`, frozen Cora, the hatched gap weeks, Tier-A caveats). If the detail page computes its headline sentence in page code, move that computation to a small exported helper in `app.js` and use it in both places, so that the two pages cannot disagree. Keep such moves minimal.
- Do not claim that inflation is lower or higher than the official figure. The methods say that the comparison is of rates only (`docs/analytics-methods.md`, "Indices").
- A card whose data is missing or low-n does not render; the grid must still look right with fewer cards.

Design:
- The cards must read as one system with the rest of the site (same type scale, same card surface as `figure.cc`, sparkline in the ink colour, one accent at most). 3 columns on desktop, 1 on a phone. The whole card is not a link; the link is a clear "Vezi …" line, so that text can be selected.
- Sparklines: no axes; mark the last point and print its value; hatch the gap weeks as the large charts do, or cut the line there. A sparkline needs an `aria-label` with the first and last value.

## 4. Small fix in the same change

- `localitate.html`: the section headings "Coșuri" and "Magazine" sit too close to the card above them. Use the section spacing of the other pages.

## Done when

1. The navigation, the name and the overview work on every page at 1280 px and 390 px, light and dark, with 0 console errors.
2. The numbers on each overview card equal the numbers on the detail page (list the pairs that you compared in the report).
3. `docs/analytics-methods.md` has a short section "Overview page" that names the source of each card.
4. The final report gives: the branch and the last commit, the files changed, the cards that you built and the ones that you dropped (with the reason), the places where the name changed, what you verified in the browser and what you did not, what you assumed, and the lines for the backlog and the activity log.
