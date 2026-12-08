# Brief: price index across the summer gap, food groups, sparklines on "Pe scurt"

Date: 2026-12-08. Author: Opus (session with the owner). Builder: Sonnet.
Owner request: "estimare pe ultimele 6 luni" and "dinamica pe grupe de alimente în timp; în prima pagină
sparklines pe ce date avem, cu disclaimer pentru când lipsesc date".

## Why

The live headline is now "+0,3 % în două luni" (base 2026-10-05). Before 2026-10-05 the weekly chain is
not valid: in Jun–Sep few stores were fetched, carried prices count as "unchanged", and the chain stays flat.
But May was fetched well. A direct comparison between two fresh days skips the gap and is valid.

## Measured (Opus, 2026-12-08, `data/analytics.db`, built 2026-12-07)

Stores with at least one posting start (price change) per 7-day bucket, out of 4,064 stores in `store_rel`:

| Buckets | Stores |
|---|---|
| 04-30 … 06-04 | 3,794–4,052 (≥ 93 %) |
| 06-11 | 2,745 |
| 06-18 … 09-17 | 747–3,198 (mostly < 75 %) |
| 09-24 | 3,665 |
| 10-01 … 11-26 | 3,797–4,035 |

Direct comparison, store level (probe script: `docs/briefs/2026-12-08-p2p-probe.py`;
move the logic into `analytics/build_json.py`, do not import the probe). Pair = same product, same store, regular price in force on both days, store
has a posting start within ±7 days of each day. Item = product × network, geometric mean of its store
relatives (0.5–2.0). Jevons over items. All networks, Selgros and Cora included:

| Window | Items | Change | Items unchanged |
|---|---|---|---|
| 2026-05-18 → 2026-11-23 | 116,749 | +0.52 % | 66 % |
| 2026-05-18 → 2026-10-19 | 116,527 | +0.43 % | 68 % |
| 2026-10-19 → 2026-11-23 | 122,756 | +0.08 % | 84 % |

May → Nov by network: Mega +1.52, Auchan +0.69, Selgros +0.62, Carrefour +0.58, Kaufland +0.42, Lidl +0.36,
Profi +0.27, Penny +0.26, Supeco +0.19, **Cora −0.00 (18,217 items)**. Without Cora and Selgros: ≈ +0.6 %.

May → Nov by top category: Băuturi nealcoolice +1.10, Conserve +1.01, Cereale +0.88, Lactate +0.80,
Panificație +0.78, Mâncare gătită +0.64, Alimente de bază +0.61, Carne +0.04, Mezeluri +0.10,
Legume −1.19, Fructe −1.40.

Eurostat HICP Romania (`prc_hicp_minr`, I25), 2026-05 → 2026-10: CP01 −1.4 %, CP0111 cereals +1.6,
CP0112 meat +1.1, CP0113 fish +1.7, CP0114 milk/eggs +2.4, CP0115 oils +2.5, **CP0116 fruit −13.4,
CP0117 vegetables −12.6**, CP0118 sugar/sweets +1.5, CP0119 other food +1.1, CP012 soft drinks +2.2,
CP021 alcohol +1.4. The official food fall is only fruit and vegetables (seasonal).

**Known limit (state it in the data box, do not fix here):** same months (May → Oct), our groups rise far
less than Eurostat: dairy +0.44 vs +2.4, meat +0.07 vs +1.1, bread +0.68 vs +1.6, soft drinks +0.95 vs +2.2;
fruit −1.4 vs −13.4, vegetables −1.7 vs −12.6. 68 % of our items keep the same regular price for five months.
Possible causes: retailers do not update regular prices in the feed, or the official basket (markets, small
shops, fresh produce by weight) moves more. Unknown which. The UI shows the Eurostat comparator so readers see
the difference; it must not say that inflation is lower.

## Decisions (Opus)

1. **Freshness is measured per week, not a constant.** A Monday state `d` is fresh when at least 85 % of
   consumer stores have a posting start in `[d−7, d)`. Write `fresh` (list of bool per week) to `cost.json`.
   Keep `LOW_COVERAGE_UNTIL` only as a check: the first fresh Monday after the gap must be 2026-10-05 (the
   earlier analysis); if it is not, stop and report.
2. **Chain inside fresh runs; bridge across gaps.** Weekly Jevons chain as now, but only between two fresh
   weeks. Across a gap from the last fresh Monday `L` to the next fresh Monday `F`: level(F) = level(L) ×
   bridge, where bridge = the store-level direct comparison above (days `L` and `F`, freshness window ±7 days).
   Weeks inside the gap are `null`. Do this for every series (all, network, group).
   Cost: one more scan of `postings` per gap (≈ 30 s per day measured).
3. **Base 100 = first fresh week of the series** (expected 2026-04-27 or 2026-05-04). The headline then
   covers about seven months again, with the gap named.
4. **Frozen networks leave the index.** Measure for each network the share of items with an unchanged
   regular price over the bridge. Cora: 0.00 % change on 18,217 items, and its weekly series is 100.0 for
   seven months. Rule: a network with ≥ 98 % unchanged items over a bridge of ≥ 3 months is left out of the
   index series ("all", groups) and keeps its own network series, marked. Report the shares for all
   networks. **Stop and ask** if the rule catches a network other than Cora.
   Selgros is B2B: use the same consumer-network filter that `nd` uses now.
5. **Food groups.** Map top-level categories (walk `categories_dim.parent_id` up to the child of 1):

   | Group (UI name) | Top categories (id) | Eurostat |
   |---|---|---|
   | Pâine și cereale | 4, 174 | CP0111 |
   | Carne și mezeluri | 6, 11 | CP0112 |
   | Pește | 9 | CP0113 |
   | Lactate și ouă | 12, 17 | CP0114 |
   | Alimente de bază | 8 | — |
   | Fructe | 13 | CP0116 |
   | Legume | 10 | CP0117 |
   | Dulciuri | 7 | CP0118 |
   | Mâncare gata, conserve, snacks | 16, 15, 175, 184, 178 | CP0119 |
   | Băuturi fără alcool, cafea | 14, 5 | CP012 |
   | Băuturi alcoolice | 3 | CP021 |

   Category 2 (bebeluși) stays only in "all". Keep the existing 12 top-category series in `cost.json`
   (cost.html uses them), but compute them with the same chain-plus-bridge.
6. **Official comparator.** Extend `fetch_official_cpi.py` with the Eurostat codes above (store the code as
   the `coicop` label), run it once against `data/analytics.db`. Per group, write to `cost.json`:
   `official: {coicop, from, to, change}` = Eurostat I25 change from the base month to the latest month it
   has, and `ours_same: change` = our level at the last fresh week of that month ÷ base. The months must be
   explicit, because Eurostat lags one month.

## UI (`analytics/site/`)

Follow the owner rule: few words, caveats in the "Datele acestei pagini" box (memory `ui-fewer-words`).

- **index.html, new section "Pe grupe"** after the KPI row: one row per group: name · sparkline · our change
  since base (`fmt.sg`) · "Eurostat <luna>–<luna>: x %" (small, muted) · n items. Sort by our change.
  First row: "Toate".
- **`sparkline()` in `app.js`:** break the path at `null`; draw the gap as a dashed segment between the last
  value before and the first value after it. The dashed segment means "lipsesc date". Keep the default size;
  make it wider here (≈ 120 × 24).
- **Main index chart:** hatch only the gap weeks (not everything before 2026-10-05), connect across the gap with
  a dashed line. `lineChart` gets a list of hatched spans instead of `hatchTo`.
- **Headline:** stays derived from `idxInfo`; months now count from the new base. Opener subtitle adds "fără
  iun.–sept." (or the real gap months from `fresh`).
- **cost.html:** the category selector switches to the groups (bridged). Keep the network chart.
- **Data box (`BOX` in app.js, line ~476):** replace the hatch sentence with: the gap months (from `fresh`);
  "Peste gol comparăm direct prețurile din aceleași magazine, la capetele golului."; "Cora nu intră în indice:
  prețurile ei nu s-au schimbat din <luna>." (only if rule 4 excludes it).
- **metodologie.html and `docs/analytics-methods.md`:** define "săptămână proaspătă" and "punte peste gol",
  with one example.

## Done when

- `analytics/build_json.py` rebuilds without errors; `sanity.txt` shows the base week, the gap weeks, the
  bridge factor per series, and the frozen-network shares.
- "all" over 2026-05-18 → 2026-11-23 is within ±0.2 points of the measured +0.6 % (without Cora, Selgros);
  if not, explain the difference.
- Playwright screenshots of index.html and cost.html at 1280 px and 375 px: sparklines show the dashed gap;
  no overflow on mobile.
- Activity log entry (measured numbers, decisions), backlog items closed or added.
- **Do not upload.** The upload needs the owner's yes in the Opus session.

## Stop and ask

- The rule in decision 4 catches more than Cora.
- The first fresh week after the gap is not 2026-10-05, or there is more than one gap.
- A group has fewer than 100 items in a fresh week.
