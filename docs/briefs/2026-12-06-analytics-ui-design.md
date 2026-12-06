# Brief — analytics site UI design (v1)

Status: READY for Sonnet. Written 2026-12-06 by the design advisor (Fable); reviewed by Opus (section 8 overrides earlier sections).
Scope: `analytics/site/` only (six HTML pages, `style.css`, `app.js`). The JSON files stay as they are, except the two small requests in section 7.
Method source: `docs/analytics-methods.md`. Screenshots of the current state: `analytics-shots/*.png` in the session scratchpad.

## 1. Design direction: "Eticheta de raft" (the shelf label)

- The subject is the price on the shelf. The site takes three things from a shelf label: ink on white, one yellow highlight, and a large number with small decimals.
- Tone: a statistical bulletin for the public. Each page opens with one plain sentence that states the finding. The chart proves it. The footnote gives n and the limit.
- Yellow has one job: it marks the single headline number of a page. Yellow is never a data colour.
- Hatching has one job: it marks weaker data. The same hatch is on the caveat callout, on the low-coverage band of a time chart, and on the rows of the networks with copied prices.
- Network colours are neutral and deliberately avoid red, green and each brand's own hue. Colour is never the only identity channel: every network mark also has a text label.
- Everything else is quiet: no shadows, no gradients, no cards around text, no motion except the response to a user action.
- Why it fits: journalists need a sentence to quote and a number to trust. The public needs a phone-readable answer. The design gives the caveat the same visual rank as the claim.

## 2. Design tokens

### 2.1 Fonts
- Text and headings: `IBM Plex Sans` 400, 500, 600.
- Data (tables, axis ticks, chips, KPI values): `IBM Plex Sans Condensed` 500, 600. The condensed width lets a 9-column table fit on a phone.
- Load both from Google Fonts with `subset=latin-ext` and `display=swap`. Fallback: `system-ui, sans-serif`.
- Check that ș and ț show with a comma below, in both families, before you continue.
- `font-variant-numeric: tabular-nums` on tables and axis ticks only. KPI values use proportional figures.

### 2.2 Type scale (px / line height)
| Token | Desktop | Phone (< 640 px) | Use |
|---|---|---|---|
| `--t-kpi` | 44 / 1.0, Condensed 600 | 36 | KPI value |
| `--t-h1` | 32 / 1.15, 600 | 26 | the page takeaway sentence |
| `--t-h2` | 21 / 1.25, 600 | 19 | section title |
| `--t-h3` | 17 / 1.3, 600 | 16 | chart card title |
| `--t-body` | 16 / 1.55, 400 | 16 | text; maximum line length 68ch |
| `--t-small` | 14 / 1.45, 400 | 14 | takeaway line, table cells |
| `--t-note` | 13 / 1.45, 400 | 13 | footnote, axis ticks, chips |
No text below 13 px. No all-caps labels. No letter-spacing changes.

### 2.3 Spacing and shape
- Spacing steps: 4, 8, 12, 16, 24, 32, 48, 64 px. Section gap 48 (32 on phone). Card padding 16. Page gutter 16 on phone, 24 above 640 px.
- Content width: 1040 px maximum. Text blocks: 68ch maximum, left-aligned.
- Radius: 3 px on cards, tiles and inputs. Chips: 3 px also. No shadow. Border: 1 px `--line`.

### 2.4 Colour: surfaces and text
| Token | Light | Dark | Note |
|---|---|---|---|
| `--page` | `#f3f5f7` | `#0f1318` | page plane |
| `--surface` | `#ffffff` | `#171b21` | chart cards, tiles, tables. Charts always sit on this. |
| `--ink` | `#14202b` | `#e8ecf0` | text; also the "all networks" series. 16.5:1 / 14.6:1 |
| `--ink-2` | `#55616e` | `#9aa5b1` | secondary text, axis text. 6.3:1 / 6.9:1 |
| `--line` | `#dde2e7` | `#2b323b` | borders, grid lines |
| `--axis` | `#b4bcc5` | `#46505c` | baseline, the 100 reference line |
| `--tag` | `#ffd60a` | `#ffd60a` | headline highlight; text on it is always `#14202b` (11.7:1) |
| `--muted-series` | `#c3cad2` | `#3a434e` | non-selected lines and dots |
| `--b2b` | `#8a929b` | `#8a929b` | Selgros / "other", only on Metodologie. 3.2:1 / 5.5:1 |
| `--up` | `#b3261e` | `#ff8a80` | text of a price increase, always with the sign "+" |
| `--down` | `#1a6e3c` | `#6fcf97` | text of a price decrease, always with the sign "−" |
- There is no accent hue. Links are `--ink` with an underline. The active nav item has a 3 px `--ink` underline.
- Dark mode: declare the dark values under `@media (prefers-color-scheme: dark)` on `:root:not([data-theme="light"])` and again under `:root[data-theme="dark"]`.
- Hatch: `repeating-linear-gradient(135deg, var(--axis) 0 1px, transparent 1px 6px)`. In SVG use a `<pattern>` with the same geometry.

### 2.5 Colour: the nine networks (fixed, alphabetical order)
| Network | Hue | Light | Dark |
|---|---|---|---|
| Auchan | petrol blue | `#006a9e` | `#0660ff` |
| Carrefour | olive gold | `#857505` | `#cf9000` |
| Cora | teal | `#0f9b89` | `#00a48e` |
| Kaufland | violet | `#5730b1` | `#7856a8` |
| Lidl | sand orange | `#d77e49` | `#f75874` |
| Mega | periwinkle | `#5b79f7` | `#31a4fb` |
| Penny | lilac | `#bb7cca` | `#bb7fcb` |
| Profi | brown | `#833b02` | `#a85800` |
| Supeco | crimson | `#b0175f` | `#bc2771` |

Measured with the dataviz validator (`validate_palette.js`, OKLab ΔE × 100, protan and deutan simulation), on the real surfaces:
- Light on `#ffffff`: all pairs pass. Worst colour-blind pair 8.1 (target ≥ 8). Worst normal-vision pair 15.4 (floor ≥ 15). All nine ≥ 3:1 contrast.
- Dark on `#171b21`: all pairs pass. Worst colour-blind pair 8.2. Worst normal-vision pair 15.4. All nine ≥ 3:1 contrast.
- The margins are small. Therefore the rule in section 1 is mandatory: a text label goes with every network mark.
- Two contrast values are below 3:1 on `--page` (Lidl, Penny in light mode). Never draw a network mark directly on `--page`.
- No network has its brand hue. Do not "correct" the mapping toward brand colours.
- A colour follows the network on every page. A filter never repaints the remaining networks.

### 2.6 Colour: value scales
- Diverging (pair matrix, category levels; cheaper ↔ dearer): `#1f6fb2` ← `#eef1f4` → `#b5561d` (light); `#4a9be0` ← `#262c34` → `#d9853f` (dark). Midpoint = 0 % or 100. Clamp at ±15 %. The cell text stays `--ink`.
- Ordinal (size of a price change, 7 bins): one hue, light to dark: `#dbe6f0`, `#b9cfe3`, `#94b6d5`, `#6d9bc5`, `#4a80b3`, `#2f6599`, `#1b4a7a`. In dark mode use the same list in reverse order.

## 3. Shared components

### 3.1 Header and nav
- Line 1: the site name "Prețuri în magazine" (600) and, at the right, "Date până la 30.11.2026" from `meta.json`.
- Line 2: the six links. New labels: `Pe scurt`, `Evoluție`, `Rețele`, `Magazine`, `Schimbări și promoții`, `Metodă și date`. The file names stay.
- Phone: one row that scrolls sideways, no wrap, 44 px tap height, a fade at the right edge. The header is not sticky.
- Footer: source name with a link to monitorulpreturilor.info, the last day, the build date as `06.12.2026`. Remove the database file name.

### 3.2 Page opener
- `h1` is the takeaway sentence (section 4). The page name is in `<title>` and the nav; it is not repeated above the `h1`.
- The headline number inside the `h1` has the `--tag` background (`padding: 0 .15em`, `box-decoration-break: clone`). One highlight per page.
- One paragraph below (`--ink-2`, 68ch): what is compared, the period, "prețuri obișnuite, fără promoții".

### 3.3 KPI tile
- Structure, top to bottom: label (14 px, `--ink-2`, sentence case), value, one context line (13 px) with n or the period.
- Value: Condensed 600, 44 px. The decimals and the unit are 55 % size, aligned to the top of the digits, like a shelf label. Example: `100`, small raised `,9`.
- `--surface`, 1 px border, 3 px radius. Maximum four tiles. Grid: 4 columns, 2 × 2 on a phone.
- A tile shows a finding, not a volume. Row counts go to Metodă și date.

### 3.4 Chart card
`<figure>` on `--surface`, 1 px border, padding 16. Order inside:
1. Title (`--t-h3`): what the chart shows. Example: "Nivelul de preț al rețelelor".
2. Takeaway line (`--t-small`, `--ink`): one sentence with the finding. Example: "Penny este cu 9 % sub mediană; Mega cu 5 % peste."
3. Controls, if there are any, in one row.
4. The chart. Grid lines `--line`; axis text `--ink-2` 13 px; no axis title when the title already names the unit; month ticks in Romanian (`ian`, `feb`, … through `Intl`).
5. Footnote (`--t-note`, `--ink-2`): `n` first, then the period, then the limit. Pattern: "n = 522–14.288 produse comune pe rețea · 9–30.11.2026 · Lidl are puține produse comune; valoarea este mai puțin sigură."
6. `<details>` "Vezi datele ca tabel" with the same numbers. Every chart has one.

### 3.5 Caveat callout
- `--surface`, 1 px border, and a 10 px hatch strip on the left edge. No yellow, no icon font.
- Starts with a bold word that names the limit: "Limită:" or "Atenție la citire:". Then at most two sentences.
- Place it directly above the chart it limits, not at the top of the page.

### 3.6 Tables
- Header row: 13 px, 600, `--ink-2`, bottom border 2 px `--ink`. Rows: 14 px Condensed, 1 px `--line`, 8 px cell padding, row height ≥ 36 px.
- Numbers right-aligned, tabular. Text left-aligned. The n value is in its own column or on a second line in `--ink-2`; never in brackets beside the value.
- Wrapper scrolls sideways; the first column is sticky with a `--surface` background.
- More than 15 rows: show 15, then a button "Arată toate (50)".
- Rows of Penny, Lidl, Kaufland, Supeco on store-level tables: a hatch strip in the first cell and the footnote "prețuri parțial copiate".

### 3.7 Network chip and legend
- Chip: a 10 px colour square, then the name in `--ink` (Condensed 500, 13 px), 1 px border, height 32 px (44 px tap area on a phone).
- States: default (border `--line`), selected (border 2 px `--ink`), dimmed (40 % opacity). The chip is a `<button aria-pressed>`.
- The chip row is the legend. Do not also render the Plot legend.
- Charts with one mark per network row (dot plots, bars) need no legend: the row label is the identity.

## 4. Pages

### 4.1 index.html — Pe scurt
- `h1` pattern: "Prețurile obișnuite au crescut cu **0,9 %** în șapte luni." Paragraph: period, 9 rețele, n of products.
- Sections:
  1. Four KPI tiles: change of the index (+0,9 %, "27.04–30.11.2026"); the cheapest network (Penny, 91,1); the dearest network (Mega, 104,6); the distance between them ("13,5 puncte", "pe produse comune").
  2. Chart card "Indicele de preț": the same chart as 4.2 block 1, 260 px high.
  3. Chart card "Nivelul rețelelor": the dot plot of 4.3 block 1, compact.
  4. Four text links to the other pages, each with one sentence of finding. Plain list, no cards.
- Drop: the tiles "Săptămâni comparabile", "Perechi produs-magazin", "Magazine"; the grid of five navigation cards.

### 4.2 cost.html — Evoluție
- `h1` pattern: "Din aprilie până în noiembrie 2026, prețurile obișnuite au crescut cu **0,9 %**."
- Sections:
  1. "Indicele de preț, toate rețelele": line (2 px, `--ink`), no dot on every point; one end dot with the direct label "100,9". Y domain fixed at 98–104, so that 0,9 % looks like 0,9 %. Hatch band from the first week to 2026-09-28 with the in-chart label "acoperire redusă a colectării". Caveat callout above: the flat part is missing data, not stable prices.
  2. "Pe rețele": small multiples, 3 × 3 (2 columns on a phone), one network per panel in its colour, the other eight in `--muted-series`, shared y domain, hatch band as above. Each panel title is the network name plus the end value. This replaces the 9-line chart. Footnote: each network has its own base 100; the chart does not show which network is cheaper.
  3. "Pe categorii": the same chart as block 1 with a category select (12 categories). Move the category entries out of the current "Serie" select.
  4. "Ritm lunar față de inflația oficială": grouped bars per month, two series: our chained index (`--ink`) and IAPC alimente CP01 (`--b2b`), in % month on month, zero line. Legend with two direct labels. The fixed panel and CP00 are in the table under `<details>`. Footnote: the baskets differ; compare the rhythm only, not the level. Hatch the months before October.
  5. "Coșuri": one card with four small multiples (2 × 2; 1 column on a phone), lei per week, each y domain = panel median ±15 %. End value as a direct label. Below: one dot plot per basket (select "Coș"), networks sorted by cost, value label at the right, x in lei. Footnote: "comparat pe 7 din 11 articole, cele pe care le au toate rețelele"; name the unranked networks.
- Drop: the four separate basket tables (they move into `<details>`); the red jump dots (the jump count goes in the footnote).

### 4.3 retele.html — Rețele
- `h1` pattern: "Pe aceleași produse, Penny este cu **9 %** sub mediana rețelelor, iar Mega cu 5 % peste."
- Sections:
  1. "Nivelul de preț, ultimele 4 săptămâni": horizontal dot plot, one row per network, sorted cheapest first. Filled dot (r 6, network colour) = geometric mean. Vertical tick in `--ink` = median of the ratios. A thin `--axis` line joins the two. Vertical reference at 100 labelled "mediana rețelelor". X domain 88–108. At the right of each row: the value (Condensed 600) and "n = 2.351" in `--ink-2`. Footnote explains dot against tick: when they are far apart (Penny 91,1 against 96,7), a part of the products is much cheaper and the typical product is closer to the median.
  2. "Cum s-a schimbat nivelul": slope chart, first month against last month, with a direct label at both ends (name and value); labels must not overlap (nudge by 14 px). Tap or hover highlights one network. The monthly table is in `<details>`. This replaces the 8-point, 9-line chart, whose lines are almost flat.
  3. "Pe categorii": heatmap, 12 category rows × 9 network columns, diverging scale around 100, value in the cell, n in the tooltip and in the table view. Cells with n < 30 get the hatch; cells without data are empty. Columns in the order of block 1. Phone: a category select plus the dot plot of block 1 for that category.
  4. "Rețea față de rețea": 9 × 9 heatmap, diverging scale around 0 %, row = "this network", column = "compared with". Value in the cell, n in the tooltip. Order of block 1 on both axes, so the colour forms a gradient. Phone: a select "Rețea" plus a sorted bar list of the eight comparisons with n.
- Drop: the current bar chart that starts at 100 with overprinted labels.

### 4.4 magazine.html — Magazine
- `h1` pattern: "La Carrefour și Profi, prețul aceluiași produs diferă de la un magazin la altul; la Kaufland aproape deloc." No headline number here unless the data gives a clear one; then use the share of products with spread > 10 %.
- The caveat callout about copied prices is directly below the opener and repeats in the footnote of block 1.
- Sections:
  1. "Cât diferă magazinele aceleiași rețele": horizontal range plot per network: thin line 5–95 %, thick bar (8 px) 25–75 % in the network colour, `--ink` tick at the median, reference at 100. X domain clamped to 90–110 with an arrow mark and the true value as text where a whisker is cut (Auchan, Cora). The four copied-price networks have a hatched bar and "*" on the label. Sort by the width of the 25–75 % bar.
  2. "Uniformă sau regională?": merge the classification table into one chart: one row per network, a stacked bar of three ordinal segments (spread ≤ 1 %, 1–10 %, > 10 %; ordinal ramp steps 1, 4, 7), 2 px gaps, the class as text at the right ("uniformă", "mixtă", "regională"). Drop the letters A/B/C. Table in `<details>`.
  3. "Pe județe": keep the dot plot only if the x domain is 98–102; else the dots sit on one line. Show the 5 cheapest and the 5 dearest counties, with a button "Toate județele". Footnote: n of stores per county in the table view.
  4. "Magazine la extreme": two tables, 10 rows each. Add the store town; hide the internal store id from the label (keep it in the table view). Footnote: the ratio is against the store's own network, not against all stores.
- Flag to the owner before the build: Penny is in the class "regională" and also in the copied-price list. Show both facts with one explanation, or leave Penny unclassified.

### 4.5 variabilitate.html — Schimbări și promoții
- `h1` pattern: "Un preț din rețelele urmărite se schimbă în medie o dată la **N** luni." Compute N from the all-network change frequency. If the builder cannot compute one honest number, use the network extremes: "La Mega, prețurile se schimbă de trei ori mai des decât la Cora."
- Sections:
  1. "Cât de des se schimbă prețul": horizontal bars, one row per network, sorted, all bars in `--ink` at 80 % opacity (the value is not an identity), value label at the bar end, n in the footnote and the table.
  2. "În sus sau în jos": one diverging stacked bar per network: share of decreases to the left (`--down` hue as a fill is not allowed; use the diverging blue), increases to the right (diverging orange), centre line at 50 %. Label both ends with the percentage.
  3. "Cât de mari sunt schimbările": stacked 100 % bar per network with 4 bins, not 7 (< 2 %, 2–10 %, 10–20 %, > 20 %), ordinal ramp, 2 px gaps, percentages for segments wider than 40 px. The 7-bin detail is in the table.
  4. "Promoții": (a) dot plot per network, promo share of product-days, sorted; (b) the same for promo depth as "reducere medie" = 100 − depth. One card, two panels side by side (stacked on a phone). The monthly promo line becomes a small line under them, y from 0.
  5. "Produsele cu cele mai mari variații": table, 15 rows then "Arată toate (50)". Columns: product, CV, networks, sparkline (80 × 20 px, `--ink`, last point as a dot).
  6. "Pe categorii": table, 10 rows then "Arată toate".
- Drop from this page: "Dispersia prețurilor între magazinele unei rețele". It repeats block 1 of Magazine; move it there as the table view.
- Flag to the owner before the build: Cora promo depth is 162 % (the promo price is above the regular price) and Mega promo share is 0,0 % with 0 entries. Do not chart these two cells; show "date insuficiente" with a footnote.

### 4.6 metodologie.html — Metodă și date
- `h1`: "Cum calculăm și cât de sigure sunt datele." No highlight.
- Sections: 1. "Ce comparăm" (5 short points). 2. "Cum calculăm" as a definition list: one term, two sentences, one worked example. 3. "Limite", each as a caveat callout: copied prices; low coverage before 28.09.2026; promo rule of 60 days; units not used. 4. "Calitatea datelor": KPI tiles and coverage charts.
- Coverage charts: "Magazine active" and "Perechi cu preț activ" as lines with y from 0. Cut the last incomplete day. Use small multiples per network for "Postări noi pe zi"; the 9-line spike chart is not readable.
- The table "Reguli pentru ziua de început": show network names, not barcodes; hide the row `null`.

## 5. Mobile and interaction

- Breakpoints: 640 px and 900 px. Design the phone layout first (360 px wide).
- Charts fill the card width. Height: 260 px for time series, 28 px per row for dot plots and bars, 150 px per small-multiple panel. No chart scrolls sideways; heatmaps switch to the phone form in 4.3.
- X axis on a phone: at most 4 month ticks. Y axis: at most 5 ticks.
- Redraw on resize with a 150 ms debounce.
- Tooltips: Plot `tip` on every mark. Content order: network or date, value with unit, `n = …`, then the caveat word when it applies ("acoperire redusă", "prețuri copiate"). Romanian number format. On touch, a tap shows the tip and a tap outside hides it.
- Time series: a vertical crosshair rule with the tip; the pointer snaps to the nearest week.
- Network filter: one chip row below the opener on Evoluție, Rețele and Schimbări și promoții. Tap a chip to highlight that network on every chart of the page; the other networks go to `--muted-series` (lines) or 40 % opacity (dots, bars). Several chips can be on. "Toate" clears the selection. Rows are never removed and colours never change.
- The selection is in the URL hash (`#r=penny,mega`), so that a journalist can share the view. No `localStorage`.
- Hover on a mark or a row label gives the same highlight, for that chart only, until the pointer leaves.
- Keyboard: chips, selects, `<details>` and "Arată toate" are focusable; focus ring 2 px `--ink` with 2 px offset.
- Motion: opacity change in 120 ms on highlight. No entrance animation. Respect `prefers-reduced-motion`.

## 6. Remove or fix first (in this order)

1. The index chart misleads. Its y axis runs 100,0–100,9, so 0,9 % looks like a steep climb, and the flat June–September part looks like stable prices. Fix the y domain (98–104) and add the hatch band with the callout.
2. The opening tiles show volumes (18.317.843 pairs, 4.061 stores), not findings. Replace them with the four finding tiles and move the volumes to Metodă și date.
3. The nine-line charts (Evoluție "Rețele, comparate", Rețele "Nivel pe lună", Metodă "Postări noi") depend on colour alone and use red and green together. Replace them with small multiples or the slope chart, with the new palette and direct labels.
4. The bar chart of network levels has labels printed over the bars and over the 100 line. Replace it with the dot plot (gm dot, median tick, n at the right).
5. Raw internals reach the reader: barcodes and `null` as network names, store ids as names, the database file name in the footer, English month names, clipped y labels ("0,000"), and a last-day drop in the coverage charts. Clean all of them.

Also fix, after the five: bars coloured by network where the colour carries no information (Schimbări și promoții); the top-50 table shown in full; the page title "Prețuri · analiză locală".

## 7. Rules for the builder

- Order of work: tokens and components in `style.css` and `app.js`; then index, Rețele, Evoluție, Magazine, Schimbări și promoții, Metodă și date. Each page must work after its step.
- Put the palette, the Romanian date format and the chart helpers (`dotPlot`, `smallMultiples`, `hatchBand`, `chartCard`) in `app.js`. Do not add a library.
- Stop and ask the owner before these two data changes, because they touch `analytics/build_json.py`: (a) a field `meta.low_coverage_until = "2026-09-28"`; until it exists, keep the date as one constant in `app.js`; (b) network names in `calitate.json` `rule_shares`.
- Do not change a number, a threshold or a method. If a takeaway sentence needs a number that the JSON does not have, ask.
- Every takeaway sentence must come from the JSON at load time. Do not hard-code "0,9 %" or "Penny".
- Check each page with `npx playwright` at 360 px and 1100 px, in light and dark mode. Run `validate_palette.js` again if any network colour changes.
- Report what you measured and what you assumed.

## 8. Opus review — decisions (these override sections 1–7)

1. **Headline = median ratio, not the geometric mean.** The Penny geometric mean (91,1) is pulled down by low prices that we cannot explain yet; the median (96,7) is the credible number.
   - Dot plot (4.3 block 1): filled dot = median ratio (primary), hollow ring = geometric mean, thin line joins them.
   - All takeaway sentences, the `h1` of Rețele and the KPI tiles use the median ratio. Example: "Penny este cu 3 % sub mediană; Mega cu 3 % peste."
   - The KPI "distance" tile uses the medians too.
2. **Y domain of time series:** 98–104 by default. If a series leaves that range, widen the domain symmetrically around 100 to the next whole number. Never clip data.
3. **Index page (`index.html`):** the `h1` claims a 7-month change while coverage was low before 2026-09-28. Put the caveat callout directly under the opener paragraph on `index.html` as well, not only on Evoluție.
4. **Penny on Magazine:** show both facts with one sentence: "Penny apare «regională» după prețurile pe care le vedem, dar o parte din prețurile din magazinele Penny sunt copiate; diferențele reale pot fi altele." Keep the class; add the hatch.
5. **Cora promo depth 162 % and Mega promo share 0 %:** agreed, show "date insuficiente" with a footnote. Opus adds the backlog items.
6. **The two data changes in section 7 are approved by Opus.** They are inside `analytics/`, so the owner is not needed: add `meta.low_coverage_until = "2026-09-28"` and the network names in `calitate.json` `rule_shares` in `analytics/build_json.py`, then rerun `build_json.py` (about 90 s). Do not run `build_panel.py`.
7. Any other change to a number, a threshold or a method: stop and ask Opus (not the owner).
