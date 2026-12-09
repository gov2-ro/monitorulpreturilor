# Where the networks open their stores: findings

Date: 2026-12-10. Brief: `docs/briefs/2026-12-10-store-location-research.md`. Researcher: Opus (research only; no code in the repository).

## Data and scope

- Stores: `stores_geo` (`data/analytics-geo.db`), `is_active = 1`, the 9 consumer networks. Selgros (23 stores, B2B) and 2 stores without a network are out. Result: **4,082 stores**, the same count as `loc-index.json`. Coordinates: `stores_dim` (`data/analytics.db`); every store has a lat and a lon.
- Population: `core-assets/data/geo/uat-populatie.csv` (INS, RPL 2021): 3,181 UATs, 19,053,815 people, 42 counties. Every store UAT is in the file. Coordinates of UATs: `core-assets/data/geo/uat-coords.csv`.
- Buckets and "rural" are the same as in `docs/analytics-methods.md` ("Geography and town size"): < 5k, 5–20k, 20–100k, 100–300k, > 300k (only București). Rural = the UAT is a commune.
- Cora (11 stores) is a stale list in the source: Carrefour rebranded the stores in 2024. I report Cora apart and keep it out of every ranking.
- The data holds only the stores that the source lists. Small independent shops and regional chains are not in it. Every statement is about these 9 networks, not about food retail in general.
- The data has no opening dates. No finding below says which network came first.
- Scripts (outside the repository): see "Scripts" at the end.

## 1. Town size: who is "big city", who reaches villages

Method: for each store, the population of its UAT. Quartiles are over stores (one value per store). Rank by the share of stores in localities under 20,000 people.

| Network | Stores | < 5k | 5–20k | 20–100k | 100–300k | București | Rural (commune) | Under 20k | Q1 | Median | Q3 | Smallest locality |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Penny | 463 | 23 | 193 | 150 | 71 | 26 | 85 (18.4 %) | **46.7 %** | 9,472 | 22,624 | 79,679 | Brânceni (TR), 2,688 |
| Profi | 1,534 | 312 | 349 | 303 | 467 | 103 | 500 (32.6 %) | **43.1 %** | 5,815 | 35,450 | 183,105 | Ghimpețeni (OT), 1,294 |
| Lidl | 410 | 0 | 102 | 136 | 121 | 51 | 32 (7.8 %) | 24.9 % | 20,144 | 66,648 | 234,140 | Tuzla (CT), 6,494 |
| Kaufland | 204 | 0 | 29 | 85 | 64 | 26 | 5 (2.5 %) | 14.2 % | 31,262 | 79,278 | 234,140 | Hațeg (HD), 8,793 |
| Carrefour | 384 | 3 | 47 | 109 | 162 | 63 | 40 (10.4 %) | 13.0 % | 52,359 | 145,078 | 271,692 | Măicănești (VN), 3,826 |
| Mega | 996 | 11 | 111 | 120 | 221 | 533 | 126 (12.7 %) | 12.2 % | 136,087 | 1,716,961 | 1,716,961 | Mihai Viteazu (CT), 3,155 |
| Auchan | 54 | 0 | 3 | 9 | 24 | 18 | 6 (11.1 %) | 5.6 % | 116,033 | 250,849 | 1,716,961 | Blejoi (PH), 9,254 |
| Supeco | 26 | 0 | 1 | 14 | 10 | 1 | 1 (3.8 %) | 3.8 % | 55,466 | 87,921 | 182,464 | Dragomirești-Vale (IF), 6,531 |
| *Cora (stale)* | *11* | *0* | *0* | *1* | *6* | *4* | *0* | *0 %* | | *263,688* | | *Drobeta-Turnu Severin, 79,865* |

- **Penny and Profi reach small places.** Almost half of their stores are in localities under 20,000 people (Penny 216 of 463; Profi 661 of 1,534). Profi has 312 stores in localities under 5,000 people; the next network, Penny, has 23.
- **Mega is a București network.** 533 of its 996 stores (54 %) are in București. Its median store is in București.
- **Auchan, Cora and Supeco are big-city networks.** Their median store is in a locality of 88,000 people or more. Kaufland and Lidl sit between: medium towns and cities, almost no villages, no store under 6,494 people.

### Rural is not always "village"

Method: distance from each rural store to the centroid of the nearest UAT with ≥ 100,000 people and with ≥ 20,000 people (`uat-coords.csv`).

| Network | Rural stores | ≤ 15 km from a city ≥ 100k | > 15 km from every town ≥ 20k | Median km to a town ≥ 20k |
|---|---|---|---|---|
| Profi | 500 | 92 (18 %) | **283 (57 %)** | 17.7 |
| Penny | 85 | 35 (41 %) | 23 (27 %) | 8.6 |
| Mega | 126 | 76 (60 %) | 19 (15 %) | 4.6 |
| Carrefour | 40 | 28 (70 %) | 6 (15 %) | 4.8 |
| Lidl | 32 | 23 (72 %) | 2 (6 %) | 5.6 |
| Kaufland | 5 | 4 | 0 | 3.3 |

- Most rural stores of Mega, Carrefour, Lidl and Kaufland are in suburban communes: 60–80 % of them lie within 15 km of a city of 100,000 people. Profi is the only network with many stores in real villages: 283 of its rural stores are more than 15 km from any town of 20,000 people.

## 2. Reach

Method: a locality is covered if it has at least one store of the network. Population share = people in covered UATs / 19,053,815. Check: the same share rebuilt from `geografie.json` (`c3.net_share` × bucket population) agrees to 0.1 point for every network.

| Network | Localities | Counties (of 42) | Population in a covered locality | Share |
|---|---|---|---|---|
| Profi | 689 | 42 | 11,514,012 | 60.4 % |
| Penny | 300 | 42 | 9,928,281 | 52.1 % |
| Lidl | 190 | 42 | 9,214,483 | 48.4 % |
| Kaufland | 109 | 42 | 8,045,160 | 42.2 % |
| Carrefour | 116 | 41 (not Harghita) | 7,879,567 | 41.4 % |
| Mega | 102 | 16 | 5,047,069 | 26.5 % |
| Auchan | 25 | 19 | 4,643,255 | 24.4 % |
| Supeco | 26 | 25 | 4,630,037 | 24.3 % |
| *Cora (stale)* | *7* | *7* | *2,772,498* | *14.6 %* |
| Any of the 9 | 793 | 42 | 12,609,855 | 66.2 % |

- One person in three (33.8 %) lives in a locality with none of the 9 networks.
- Mega reaches 26.5 % of the population with 996 stores; Supeco reaches 24.3 % with 26 stores. Store count is not reach.

## 3. Density: people per store

Method: county population (RPL 2021) / active stores of the network in the county. "Thin" = more than 3 × the national value of the network.

| Network | People per store (national) | County median | Counties absent | Densest counties | Thin counties |
|---|---|---|---|---|---|
| Profi | 12,421 | 12,931 | 0 | Timiș 4,680; Cluj 8,282; Sibiu 9,031 | Vâlcea 56,977; Ilfov 49,337 |
| Mega | 19,130 | 27,376 | 26 | București 3,221; Ilfov 3,594; Brașov 10,512 | Teleorman 323,544; Călărași 141,729; Bihor 91,883 |
| Penny | 41,153 | 40,611 | 0 | Ilfov 18,714; Giurgiu 23,824; Hunedoara 24,110 | none |
| Lidl | 46,473 | 53,162 | 0 | Ilfov 20,873; Sibiu 27,738; Brașov 30,368 | Călărași 141,729 |
| Carrefour | 49,619 | 67,062 | 1 (Harghita) | Cluj 19,404; Brașov 21,865; București 27,253 | Botoșani 392,821; Satu Mare 330,668; Giurgiu 262,066 and 4 more |
| Kaufland | 93,401 | 99,700 | 0 | Ilfov 54,270; Constanța 59,636; Brașov 60,735 | Gorj 314,685 |
| Auchan | 352,848 | 284,966 | 23 | București 95,387; Timiș 162,633; Cluj 169,785 | none |
| Supeco | 732,839 | 479,404 | 17 | Covasna 200,042; Neamț 227,102; Ialomița 250,816 | none |

All 9 networks together: 4,668 people per store. Densest counties: București 2,081, Ilfov 2,215, Timiș 2,917, Cluj 3,115, Brașov 3,395. Thinnest: Vâlcea 14,244, Botoșani 13,546, Harghita 13,270, Tulcea 11,374, Vaslui 11,355. So a store of these networks serves about 7 times more people in Vâlcea than in București.

- Penny and Lidl are the most even: no county is thin for Penny, one for Lidl.
- Profi is dense in the west (Timiș: one store for 4,680 people) and thin in Vâlcea. Mega is absent in 26 of 42 counties.

## 4. Format mix by town size

`geografie.json` (`c2`) already shows the Profi and Mega format split by bucket. New here: Carrefour and Auchan.

| Network, format | Stores | < 5k | 5–20k | 20–100k | 100–300k | București | Under 20k |
|---|---|---|---|---|---|---|---|
| Carrefour Market | 213 | 2 | 26 | 63 | 100 | 22 | 13 % |
| Carrefour Express | 103 | 1 | 11 | 26 | 41 | 24 | 12 % |
| Carrefour Hypermarket | 46 | 0 | 5 | 15 | 16 | 10 | 11 % |
| Carrefour Supermarket & Discounter | 22 | 0 | 5 | 5 | 5 | 7 | 23 % |
| Auchan Hypermarket | 31 | 0 | 2 | 3 | 17 | 9 | 6 % |
| Auchan Supermarket & Discounter | 23 | 0 | 1 | 6 | 7 | 9 | 4 % |
| Mega Image | 423 | 6 | 63 | 51 | 96 | 207 | 16 % |
| Shop&Go | 570 | 5 | 48 | 69 | 124 | 324 | 9 % |
| Profi, locality name | 531 | 159 | 130 | 76 | 122 | 44 | 54 % |
| Profi, "PROFI …" name | 1,003 | 153 | 219 | 227 | 345 | 59 | 37 % |

- Carrefour formats do not split by town size: every format has 11–23 % of its stores under 20,000 people. Express is not a small-town format; it is spread like Market.
- The Profi "format" is a naming pattern, not a store type (`docs/analytics-level2-findings.md`, section 4). Stores named after their locality are more often in small places (54 % against 37 %).

## 5. Co-location

Method: presence per UAT (793 UATs with a store). Lift = P(A and B) / (P(A) × P(B)) over the 793 UATs. Conditional presence = share of the localities of network A that also have network B. No opening dates: every statement is a snapshot, not an order in time.

Localities by the number of networks: 1 network 471; 2 → 135; 3 → 72; 4 → 35; 5 → 42; 6 → 21; 7 → 9; 8 → 4; 9 → 4.

Alone (the only one of the 9 in its locality):

| Network | Localities alone / localities | Share |
|---|---|---|
| Profi | 418 / 689 | 61 % |
| Penny | 30 / 300 | 10 % |
| Mega | 14 / 102 | 14 % |
| Carrefour | 5 / 116 | 4 % |
| Lidl | 4 / 190 | 2 % |
| Kaufland, Auchan, Supeco, Cora | 0 | 0 % |

Of the 471 one-network localities, Profi holds 418 (89 %).

Conditional presence (row: a locality has this network; column: share that also has the other):

| If it has → | Profi | Penny | Lidl | Kaufland | Carrefour | Mega | n |
|---|---|---|---|---|---|---|---|
| Profi | 100 | 33 | 22 | 14 | 13 | 8 | 689 |
| Penny | 76 | 100 | 54 | 34 | 31 | 20 | 300 |
| Lidl | 82 | **85** | 100 | 55 | 46 | 27 | 190 |
| Kaufland | 88 | 93 | **95** | 100 | 67 | 28 | 109 |
| Carrefour | 78 | 81 | 75 | 63 | 100 | 28 | 116 |
| Mega | 52 | 60 | 51 | 30 | 32 | 100 | 102 |

- **A nested ladder: Profi → Penny → Lidl → Kaufland.** 104 of the 109 Kaufland localities (95 %) also have Lidl. 162 of the 190 Lidl localities (85 %) also have Penny. The reverse does not hold: only 33 % of Profi localities have Penny. So a town with Kaufland almost always has the discounters too; a small town has only Profi, or Profi and Penny.
- In the 158 towns (oraș) of 5,000–20,000 people that have a store, the most common sets are Penny + Profi (43 towns), Lidl + Penny + Profi (30) and Profi alone (14).
- Mega does not follow the ladder: it is in suburbs and towns around București and in a few regions, with or without the others.
- Profi has a lift below 1 with every network (Profi–Mega 0.60, Profi–Penny 0.87). Reason: Profi is everywhere, the others only in towns. This is a size effect, not avoidance.
- High lifts for Auchan, Supeco and Cora (Auchan–Supeco 13.4, n = 11 shared localities) are weak: these networks are only in large cities, where every network is. I do not publish them.

## 6. Inside big cities

Stores per 10,000 people (all 9 networks), București and the 17 UATs with ≥ 100,000 people:

| City | People | Stores | Per 10k | Largest network |
|---|---|---|---|---|
| Timișoara | 250,849 | 143 | 5.70 | Profi 87 |
| Cluj-Napoca | 286,598 | 141 | 4.92 | Mega 58 |
| București | 1,716,961 | 825 | 4.81 | Mega 533 |
| Brașov | 237,589 | 107 | 4.50 | Mega 40 |
| Bacău | 136,087 | 60 | 4.41 | Profi 28 |
| Iași | 271,692 | 107 | 3.94 | Profi 39 |
| Oradea | 183,105 | 72 | 3.93 | Profi 38 |
| Sibiu | 134,309 | 51 | 3.80 | Profi 25 |
| Constanța | 263,688 | 98 | 3.72 | Profi 33, Mega 32 |
| Ploiești | 180,540 | 67 | 3.71 | Mega 31 |
| Arad | 145,078 | 47 | 3.24 | Profi 24 |
| Baia Mare | 108,759 | 33 | 3.03 | Profi 13 |
| Târgu Mureș | 116,033 | 31 | 2.67 | Profi 15 |
| Pitești | 141,275 | 35 | 2.48 | Profi 18 |
| Buzău | 103,481 | 25 | 2.42 | Profi 8 |
| Craiova | 234,140 | 52 | 2.22 | Profi 25 |
| Brăila | 154,686 | 33 | 2.13 | Profi 19 |
| Galați | 217,851 | 44 | 2.02 | Profi 16 |

- The big cities differ by almost 3 times: Timișoara 5.70 stores per 10,000 people, Galați 2.02. The gap is mostly proximity stores (Profi, Mega). Craiova, Galați and Brăila have no Mega store.

Spacing. Method: haversine distance from each store to the nearest store of the same network and to the nearest store of another network, in a box of about ±15 km around the store (any UAT). Median metres; Q1–Q3 in brackets.

| Network | București: same network | București: another network | 16 cities 100–300k: same network | another network |
|---|---|---|---|---|
| Mega | **210** (161–323), n = 533 | 297 (168–464) | 494 (302–725), n = 221 | 227 (128–403) |
| Profi | 404 (270–586), n = 103 | **89** (58–188) | 390 (266–630), n = 467 | 315 (180–469) |
| Carrefour | 656 (425–986), n = 63 | 206 (127–300) | 566 (384–956), n = 162 | 221 (137–340) |
| Lidl | 1,023 (750–1,459), n = 51 | 203 (143–296) | 1,410 (941–1,791), n = 121 | 252 (156–444) |
| Penny | 1,165 (810–1,630), n = 26 | 150 (110–245) | 1,293 (902–2,133), n = 70 | 237 (145–388) |
| Kaufland | 1,615 (1,183–2,216), n = 26 | 204 (168–293) | 2,060 (1,602–2,473), n = 64 | 282 (178–404) |
| Auchan | 2,278 (1,099–2,586), n = 18 | 190 (126–285) | 2,727 (1,882–4,611), n = 21 | 321 (248–430) |

- **Mega in București is a grid.** The median Mega store has another Mega 210 m away, closer than any store of another network (297 m). No other network is like this.
- Discounters keep about 1–2 km between their own stores (Lidl 1,023 m, Penny 1,165 m, Kaufland 1,615 m in București), but each has a store of another network within about 200 m. They space themselves out and cluster with rivals.
- 450 of the 4,082 stores (11.0 %) have a store of another network within 100 m (Profi 149, Mega 121, Penny 57, Carrefour 52, Lidl 47).
- Data note: 17 coordinate points hold two stores of the same network (Carrefour 9, Profi 3, Penny 3, Lidl 1, Auchan 1), for example "MARKET GALATI TIGLINA" twice (ids 591, 3097). These can be duplicates in the source. They change no number above by more than 1 %.

## 7. Purchasing power (weak; county level, n = 42)

External data, through the gov2.ro MCP server (Igor → INS+, https://ins.gov2.ro), 2024 values, the latest year in both series:
- Average net monthly earnings by county, 2024 (recipe `net_earnings_county`: the total that INS publishes). Source: INS, TEMPO-Online, FOM106E, updated 2025. Contains public information under the Open Government Licence v1.0 (Romania).
- Registered unemployment rate by county, 2024 (recipe `registered_unemployment_county`; not the ILO rate). Source: INS, TEMPO-Online, SOM103A, updated 2026. Contains public information under the Open Government Licence v1.0 (Romania).

Method: Spearman rank correlation (ρ) of the stores per 100,000 people of each county with the wage and with the unemployment rate. Urbanisation (share of the county population in towns, RPL 2021) is a confounder: it correlates with the wage (ρ = +0.41) and with unemployment (ρ = −0.42). So I also give the partial ρ with urbanisation held fixed. With n = 42, |ρ| below about 0.30 is not different from zero (p = 0.05).

| Stores per 100k of | ρ wage | ρ unemployment | ρ urban share | partial ρ wage (urban fixed) | Without București and Ilfov (n = 40): ρ wage |
|---|---|---|---|---|---|
| All 9 networks | **+0.64** | −0.51 | +0.49 | **+0.55** | +0.58 |
| Auchan | +0.71 | −0.47 | +0.56 | +0.63 | n/a (absent in 23 counties) |
| Mega | +0.57 | −0.61 | +0.13 | +0.57 | +0.49 |
| Carrefour | +0.57 | −0.37 | +0.56 | +0.45 | +0.52 |
| Lidl | +0.41 | −0.46 | +0.56 | +0.24 | +0.33 |
| Kaufland | +0.39 | −0.38 | +0.49 | +0.23 | +0.31 |
| Profi | +0.24 | −0.04 | +0.28 | +0.15 | +0.37 |
| Penny | −0.17 | +0.09 | −0.09 | −0.14 | −0.17 |
| Supeco | −0.10 | −0.04 | −0.17 | −0.03 | n/a |

- **Measured:** counties with higher wages have more of these stores per person (all 9: ρ = +0.64; +0.55 with urbanisation fixed; +0.58 without București and Ilfov). This is the only result here that I would publish, as a correlation.
- **Penny does not follow wages** (ρ = −0.17): it is spread evenly over rich and poor counties.
- **Weak, do not publish as strategy:** the per-network values. Auchan and Mega are absent in 23 and 26 counties, so their ρ mostly says where their regions are (Mega is in 16 counties; densest in București, Ilfov and Brașov). Lidl and Kaufland drop to about +0.23 once urbanisation is fixed. County averages hide the towns where the stores are; a locality-level income series would be needed. I did not find one in core-assets, and I did not search INS for one.

## 8. A store map: is it worth it?

Counts: Profi 1,534; Mega 996; Penny 463; Lidl 410; Carrefour 384; Kaufland 204; Auchan 54; Supeco 26; Cora 11 (stale). 1,070 stores (26 %) are in București and Ilfov.

What a national map would show (measured on the store coordinates, Romania about 9.5° of longitude wide):
- At 360 px wide (a phone), the 4,082 stores fall on 1,134 distinct pixels; one pixel holds up to 75 stores (București). At 800 px: 1,726 pixels, up to 25 stores on one pixel.
- So at national zoom, București and the big cities are solid blobs. The map shows the reach and the gaps (Section 2: Harghita, Vâlcea, Botoșani, Tulcea, Vaslui are thin; one person in three has no store in the locality) and, with a network filter, the footprints: Mega in the south and four regions, Profi everywhere, Penny even, Auchan/Supeco in big cities only. That is the real content of the map, and an SVG dot map shows it.
- At city zoom, the story is spacing (Section 6): the Mega grid in București, discounters 1–2 km apart. Dots without streets show the pattern, not the address. The locality page already links each store to openstreetmap.org, which covers the "where exactly" need.

| | (a) SVG dot map on `judete.geojson` | (b) Leaflet + OpenStreetMap tiles with logo markers |
|---|---|---|
| Data | 4,082 × [lat, lon, network] = 81 KB raw, 26 KB gzip (measured); `judete.geojson` exists (60 KB) | Same data |
| Library | none | Leaflet ≈ 40 KB gzip + CSS, plus a cluster plugin for 4,082 markers (estimates, not measured) |
| Third-party requests | none | Map tiles from an OSM tile server on every pan and zoom: the reader's IP goes to a third party. Needs a privacy note, OSM attribution, and respect of the OSM tile-usage policy |
| Clutter | dots, 9 colours, chips | 4,082 logos overlap at every zoom below street level; clustering hides the network mix, which is the point of the map |
| Phone | static, one tap per chip | pan and zoom fight the page scroll; logo markers are about 20 px each |
| Build cost | about one day: projection, dots, chips, legend with logos | more: plugin, clustering, tile policy, privacy text |

**Recommendation: (a).** The overseer's view holds. Logos belong in the legend and the chips. Add one thing to (a): a București + Ilfov inset at a larger scale, with the sector outlines from `core-assets/data/geo/ro_admin_lau_simplified_polygon.geojson` (it has the six sectors). The inset shows the only city-level pattern that the data supports (the Mega grid, 26 % of all stores). (b) is overkill: it adds a third party for a "find my store" need that the locality page already meets.

## What I could not check

- **Opening dates.** The source has none. The ladder (Section 5) is a snapshot. It does not say who opened first or whether a discounter "follows" the others.
- **Village stores can be missed.** `discover_stores.py` probed locality points with ≥ 2,500 people (1,367 probe points done, checkpoint of 2026-04-15, status "in_progress"; dedup 4 km; buffer 5 km; 50 stores per answer). Later passes find new stores only within 5 km of a known store. Measured: 1,085 of the 1,343 UATs under 2,500 people (81 %; 1.79 M people) have their centroid more than 5 km from every probe. Only 17 stores (all Profi) are in UATs under 2,500 people, and 16 of them are within 5 km of a probe. So Profi's village count is a lower bound; I cannot measure how many stores are missing. Every UAT of 5,000 people or more is within 5 km of a probe, so towns are covered.
- The 34 towns (oraș) of 5,000 or more people with no store (for example Săcueni 10,720, Rovinari 10,246, Salcea 9,513) may have no store of these networks, or the source may not list it. I did not check outside the source.
- Store size (m²), turnover and closures. 92 Profi stores are inactive in `stores_geo`; I did not check whether they closed or are only not fetched.
- Travel distance and catchment across UAT borders: presence is per UAT, as in `geografie.json`.
- Locality-level income. County averages only.
- The 17 same-network points with two stores: duplicates in the source or two stores on one site.
- Leaflet sizes in Section 8 are estimates, not measured.

## Proposal: page "Unde sunt magazinele"

Ranked by value to a reader. At most 6 items. Every count comes from the tables above.

1. **Town-size profile per network** (100 % stacked bar, one row per network, 5 buckets; label "sub 20.000 locuitori: X %").
   Sentence: "Penny și Profi au aproape jumătate din magazine în localități sub 20.000 de locuitori; Mega are 54 % din magazine în București."
   JSON `size`: `{net: {n, b: [5 counts], rural, village: rural stores > 15 km from a town ≥ 20k, q1, med, q3, min: [name, county, pop]}}`, 8 networks + Cora apart; about 1.5 KB.
2. **Store map, SVG** (national dots coloured by network, chips with logos, București + Ilfov inset).
   Sentence: "O persoană din trei trăiește într-o localitate fără niciun magazin din aceste 9 rețele."
   JSON `pts`: `[[lat, lon, net_index], …]`, 4,082 rows, 81 KB raw / 26 KB gzip; inset outline: București sectors and Ilfov from the LAU file, simplified (size not measured; aim < 30 KB). Reuse `judete.geojson`.
3. **The ladder** (9 × 9 conditional-presence heat table, plus "singura rețea din localitate" counts).
   Sentence: "În 418 localități Profi este singura dintre cele 9 rețele. Unde există Kaufland, există și Lidl în 95 % din cazuri."
   JSON `ladder`: `{nets: [...], m: 9×9 shares, n: [9], alone: {net: [alone, localities]}, k: [[1, 471], …]}`; about 1 KB.
4. **Reach and density table** (per network: localities, counties, population share, people per store, counties absent; a county selector with 42 × 9 counts).
   Sentence: "Profi ajunge în localitățile a 60 % din populație; Supeco, cu 26 de magazine, în ale a 24 %."
   JSON `reach`: 9 rows × 6 fields (≈ 1 KB) + `county`: 42 × {pop, 9 counts} (≈ 3 KB).
5. **Big cities** (table of 18 cities: stores per 10,000, counts per network; plus the spacing table for București).
   Sentence: "Timișoara are 5,7 magazine la 10.000 de locuitori, Galați 2,0. În București, un Mega are alt Mega la 210 m (mediană)."
   JSON `cities`: 18 × {name, pop, stores, per10k, 9 counts} (≈ 2 KB); `spacing`: 8 networks × 2 areas × {same: [q1, med, q3, n], other: [q1, med, q3]} (≈ 1 KB).
6. **Wage scatter, all networks only** (42 counties: stores per 100,000 people against the 2024 net wage; București labelled).
   Sentence: "Județele cu salarii mai mari au mai multe magazine la 100.000 de locuitori (corelație ρ = 0,64; 0,55 la urbanizare egală). Penny nu urmează salariul."
   JSON `wage`: 42 × {county, pop, stores, wage, unemp, urban} (≈ 3 KB), with the INS source lines (FOM106E, SOM103A) and the OGL v1.0 sentence.
   Weakest of the six: county averages, a correlation, n = 42.

Do not publish: per-network wage or unemployment correlations; the lifts of Auchan, Supeco and Cora; any "who came first" or "X follows Y" statement; Profi village counts as a complete count (say "cel puțin"); the Carrefour format split (no town-size pattern; `c2` already covers Profi and Mega).

## Scripts

Outside the repository, in `/private/tmp/claude-501/s/265514174537/scratchpad/location-research/`:
- `analyse.py` — questions 1–8 (output `out.txt`).
- `analyse2.py` — rural distance, discovery coverage, duplicates, towns without a store (output `out2.txt`).
- `ladder.py` — conditional presence.
- `ins_2024.json` — the INS values used in question 7 (from Igor).

Both databases were opened read-only (`mode=ro`); no table was created.
