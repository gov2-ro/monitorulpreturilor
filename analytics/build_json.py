#!/usr/bin/env python3
"""Read data/analytics.db (build_panel.py) and write small JSON files for analytics/site/.

Method for every index: docs/analytics-methods.md. Only stdlib.
"""
import argparse
import datetime as dt
import json
import logging
import math
import os
import sqlite3
import sys
import time
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import networks as nets  # noqa: E402
import scope  # noqa: E402

ORD0 = dt.date(2026, 1, 1).toordinal()
log = logging.getLogger("json")
TIER_A = ["PENNY", "4055329000008", "KAUFLAND", "SUPECO"]  # fact 7: Penny, Lidl, Kaufland, Supeco
MIN_N_ALL, MIN_N_SUB = 300, 100
REL_BOUNDS = (0.5, 2.0)  # weekly price relative guard
BASKET_CARRY = 14
BAND = (0.5, 2.0)  # rule B: network p_med vs cross-network median
LOW_ALL, LOW_SUB = 2000, 300  # weeks with fewer matched items are low coverage
JUMP = 0.15
BASKET_MIN_COV = 0.80


def day_str(d):
    return dt.date.fromordinal(ORD0 + d).isoformat()


def month_of(d):
    return day_str(d)[:7]


def median(v):
    s = sorted(v)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def pct(sorted_v, q):
    if not sorted_v:
        return None
    i = (len(sorted_v) - 1) * q
    lo, hi = int(math.floor(i)), int(math.ceil(i))
    return sorted_v[lo] + (sorted_v[hi] - sorted_v[lo]) * (i - lo)


# Weeks before this day have low collection coverage (UI hatches them; headline numbers and the base 100 start here).
# Measured 2026-12-08: from the week of 2026-09-28 >= 88 % of stores post a price each week (Aug 31-Sep 21: 8-26 %),
# and the first full re-fetch lands on 2026-09-29, so the first Monday state that is fresh is 2026-10-05.
# The link 09-28 -> 10-05 mixes stale carried prices with fresh ones (Mega +1.5 %, 43 % of items "changed").
# See docs/analytics-methods.md.
LOW_COVERAGE_UNTIL = "2026-10-05"
PROMO_DEPTH_BAND = (0.4, 1.0)  # valid promo price / previous regular price (depth 0-60 %)


def nname(n):
    return nets.short(n)


def write(outdir, name, obj):
    p = os.path.join(outdir, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    sz = os.path.getsize(p)
    log.info("wrote %s (%.0f KB)", name, sz / 1024)
    if sz > 2 * 1024 * 1024:
        log.warning("%s exceeds 2 MB", name)


def chain(weeks, sums, ns, min_n):
    """Chained Jevons: sums[w] = sum ln relative (w-1 -> w), ns[w] = matched items.
    Base 100 at the first ok week on or after LOW_COVERAGE_UNTIL (earlier weeks are drawn, on the same scale).
    A series with no ok week from that day keeps its first ok week as base."""
    raw = [None] * len(weeks)
    cur = None
    for i in range(len(weeks)):
        n = ns[i]
        if n >= min_n:
            cur = 1.0 if cur is None else cur * math.exp(sums[i] / n)
            raw[i] = cur
    low = (dt.date.fromisoformat(LOW_COVERAGE_UNTIL) - dt.date(2026, 1, 1)).days
    base = next((raw[i] for i in range(len(weeks)) if weeks[i] >= low and raw[i] is not None),
                next((v for v in raw if v is not None), None))
    return [None if v is None else round(100 * v / base, 1) for v in raw]


_CAT = {}


def load_cats(db):
    for cid, name, parent in db.execute("SELECT categ_id, name, parent_id FROM categories_dim"):
        _CAT[cid] = (name or str(cid), parent)
    cnt = defaultdict(int)
    for n, _ in _CAT.values():
        cnt[n] += 1
    _CAT["_dup"] = {n for n, c in cnt.items() if c > 1}


def clabel(cid):
    """Category name; duplicates get the parent name and the id."""
    name, parent = _CAT.get(cid, (str(cid), None))
    lab = name.capitalize()
    if name in _CAT["_dup"]:
        par = _CAT.get(parent, (None,))[0]
        lab += f" ({par.capitalize() + ' ' if par else ''}#{cid})"
    return lab


def make_clean(db):
    """Rule B: temp table nd = net_day (p_med := p_med_reg, regular prices only; no regular price = no row) without network p_med outside BAND x cross-network median."""
    db.execute("CREATE TEMP TABLE nd(product_id INT, network_id TEXT, day INT, n_stores INT, p_min REAL, p_med REAL,"
               " p_max REAL, promo_share REAL, PRIMARY KEY(product_id, network_id, day)) WITHOUT ROWID")  # p_med here = regular (non-promo) median
    kept = dropped = 0
    by_net = defaultdict(lambda: [0, 0])
    batch = []

    def flush(rows):
        nonlocal kept, dropped
        byday = defaultdict(list)
        for r in rows:
            byday[r[2]].append(r)
        for d, lst in byday.items():
            cm = median([r[5] for r in lst]) if len(lst) >= 2 else None
            for r in lst:
                by_net[r[1]][1] += 1
                if cm is not None and not (BAND[0] * cm <= r[5] <= BAND[1] * cm):
                    dropped += 1
                    by_net[r[1]][0] += 1
                else:
                    kept += 1
                    batch.append(r)
        if len(batch) > 200000:
            db.executemany("INSERT INTO nd VALUES (?,?,?,?,?,?,?,?)", batch)
            batch.clear()

    pid, rows = None, []
    for r in db.execute("SELECT product_id, network_id, day, n_reg, p_min, p_med_reg, p_max, promo_share FROM main.net_day WHERE p_med_reg IS NOT NULL"):
        if r[0] != pid:
            flush(rows)
            pid, rows = r[0], []
        rows.append(r)
    flush(rows)
    db.executemany("INSERT INTO nd VALUES (?,?,?,?,?,?,?,?)", batch)
    log.info("rule B: kept %d, dropped %d network cells", kept, dropped)
    return {"kept": kept, "dropped": dropped, "per_network": {nname(k): v for k, v in by_net.items()}}


# ------------------------------------------------------------------ cost
def build_cost(db, meta):
    weeks = [r[0] for r in db.execute("SELECT DISTINCT day FROM nd ORDER BY day")]
    widx = {d: i for i, d in enumerate(weeks)}
    rows = db.execute(
        """SELECT b.day, b.network_id, p.categ_id, SUM(ln(b.p_med / a.p_med)), COUNT(*)
           FROM nd a JOIN nd b ON b.product_id = a.product_id AND b.network_id = a.network_id
                AND b.day = a.day + 7
           JOIN pdim_fix p ON p.product_id = a.product_id
           WHERE b.p_med / a.p_med BETWEEN ? AND ?
           GROUP BY 1, 2, 3""", REL_BOUNDS).fetchall()
    W = len(weeks)
    allS, allN = [0.0] * W, [0] * W
    netS, netN = defaultdict(lambda: [0.0] * W), defaultdict(lambda: [0] * W)
    catS, catN = defaultdict(lambda: [0.0] * W), defaultdict(lambda: [0] * W)
    cat_total = defaultdict(int)
    for d, net, cat, s, n in rows:
        i = widx[d]
        allS[i] += s
        allN[i] += n
        netS[net][i] += s
        netN[net][i] += n
        catS[cat][i] += s
        catN[cat][i] += n
        cat_total[cat] += n
    top_cats = [c for c, _ in sorted(cat_total.items(), key=lambda x: -x[1])[:12]]
    cname = dict(db.execute("SELECT categ_id, name FROM categories_dim"))
    series = [{"id": "all", "name": "Toate rețelele", "kind": "all", "v": chain(weeks, allS, allN, MIN_N_ALL), "n": allN,
               "low": [n < LOW_ALL for n in allN]}]
    for net in sorted(netS, key=lambda x: nname(x)):
        series.append({"id": net, "name": nname(net), "kind": "network",
                       "v": chain(weeks, netS[net], netN[net], MIN_N_SUB), "n": netN[net],
                       "low": [n < LOW_SUB for n in netN[net]]})
    for c in top_cats:
        series.append({"id": f"cat{c}", "name": clabel(c), "kind": "category",
                       "v": chain(weeks, catS[c], catN[c], MIN_N_SUB), "n": catN[c],
                       "low": [n < LOW_SUB for n in catN[c]]})

    # monthly fixed panel
    mon = defaultdict(dict)  # (product, net) -> {month: avg}
    cnt_m = defaultdict(int)
    for pid, net, m, p in db.execute(
        "SELECT product_id, network_id, strftime('%Y-%m', date('2026-01-01', '+' || day || ' days')), AVG(p_med) "
        "FROM nd GROUP BY 1, 2, 3"):
        mon[(pid, net)][m] = p
        cnt_m[m] += 1
    mx = max(cnt_m.values())
    months = sorted(m for m, c in cnt_m.items() if c >= 0.10 * mx)
    fixed = [v for v in mon.values() if all(m in v for m in months)]
    fixed_idx = []
    if months and fixed:
        for m in months:
            fixed_idx.append(round(100 * math.exp(sum(math.log(v[m] / v[months[0]]) for v in fixed) / len(fixed)), 1))
    # monthly index from the weekly chain (mean of weekly values per month)
    chain_m = defaultdict(list)
    for d, v in zip(weeks, series[0]["v"]):
        if v is not None:
            chain_m[month_of(d)].append(v)
    chain_monthly = {m: round(sum(v) / len(v), 1) for m, v in chain_m.items()}

    # HICP overlay
    hicp = defaultdict(list)
    for src, coicop, period, idx, ann, mom in db.execute(
            "SELECT source, coicop, period, index_value, rate_annual, rate_monthly FROM official_cpi "
            "WHERE source='HICP' AND coicop IN ('CP00','CP01') ORDER BY period"):
        hicp[coicop].append({"period": period, "mom": mom})

    baskets = build_baskets(db, meta)
    return {
        "weeks": [day_str(d) for d in weeks],
        "series": series,
        "fixed_panel": {"months": months, "index": fixed_idx, "n_items": len(fixed)},
        "chain_monthly": chain_monthly,
        "hicp": hicp,
        "baskets": baskets,
        "min_n": {"all": MIN_N_ALL, "sub": MIN_N_SUB}, "low_n": {"all": LOW_ALL, "sub": LOW_SUB},
        "base_week": day_str(next(w for w in weeks if w >= (dt.date.fromisoformat(LOW_COVERAGE_UNTIL) - dt.date(2026, 1, 1)).days)),
        "base_note": "Baza 100 = prima săptămână comparabilă a fiecărei serii, de la data de acoperire.",
    }, series, months, fixed_idx


def build_baskets(db, meta):
    cfg = json.load(open(os.path.join(ROOT, "config", "baskets.json"), encoding="utf-8"))["baskets"]
    pids = sorted({p for b in cfg for it in b["items"] for p in it["product_ids"]})
    q = ",".join(map(str, pids))
    price = {}
    nets_seen = set()
    for pid, net, d, p in db.execute(f"SELECT product_id, network_id, day, p_med FROM nd WHERE product_id IN ({q})"):
        price[(pid, net, d)] = p
        nets_seen.add(net)
    wk = [r[0] for r in db.execute("SELECT DISTINCT day FROM nd ORDER BY day")]
    carry = BASKET_CARRY // 7

    def item_price(it, net, i):
        for k in range(carry + 1):
            if i - k < 0:
                break
            c = [price[(pid, net, wk[i - k])] for pid in it["product_ids"] if (pid, net, wk[i - k]) in price]
            if c:
                return min(c)
        return None

    out = []
    for b in cfg:
        items = b["items"]
        # network ranking, latest week, on items that every ranked network has
        i = len(wk) - 1
        per = {}
        for n in nets_seen:
            per[n] = {j: item_price(it, n, i) for j, it in enumerate(items) if item_price(it, n, i) is not None}
        cand = [n for n in per if len(per[n]) >= 0.5 * len(items)]
        common = set(range(len(items)))
        while cand:
            common = set.intersection(*[set(per[n]) for n in cand])
            if len(common) >= 0.6 * len(items) or len(cand) <= 3:
                break
            cand.remove(min(cand, key=lambda n: len(per[n])))
        # series start: first week in which every ranked network has >= BASKET_MIN_COV of the items it has in the latest week
        start = next((k for k in range(len(wk)) if all(
            sum(1 for it in items if item_price(it, n, k) is not None) >= BASKET_MIN_COV * len(per[n]) for n in cand)), 0)
        series = []
        for i, d in enumerate(wk):
            if i < start:
                continue
            tot, ok = 0.0, True
            for it in items:
                c = [x for x in (item_price(it, n, i) for n in nets_seen) if x is not None]
                if not c:
                    ok = False
                    break
                tot += it["qty_per_week"] * min(c)
            if ok:
                series.append([day_str(d), round(tot, 2), len(items)])
        jumps = [{"date": series[k][0], "pct": round(100 * (series[k][1] / series[k - 1][1] - 1), 1)}
                 for k in range(1, len(series)) if abs(series[k][1] / series[k - 1][1] - 1) > JUMP]
        ranked = []
        for n in cand:
            ranked.append({"network": nname(n), "id": n,
                           "cost_week": round(sum(items[j]["qty_per_week"] * per[n][j] for j in common), 2),
                           "items_common": len(common), "items_found": len(per[n]), "items_total": len(items)})
        ranked.sort(key=lambda x: x["cost_week"])
        unranked = [{"network": nname(n), "items_found": len(per[n])} for n in per if n not in cand]
        out.append({"id": b["id"], "name": b["name_ro"], "items_total": len(items), "series": series,
                    "per_network_latest": ranked, "unranked": unranked, "common_items": len(common),
                    "jumps": jumps, "as_of": day_str(wk[-1])})
    return out


# ------------------------------------------------------------------ retele
def build_retele(db, cname_map):
    # monthly mean per (month, product, net)
    prod_m = defaultdict(lambda: defaultdict(dict))  # month -> product -> {net: price}
    categ = dict(db.execute("SELECT product_id, categ_id FROM pdim_fix"))
    for pid, net, m, p in db.execute(
        "SELECT product_id, network_id, strftime('%Y-%m', date('2026-01-01', '+' || day || ' days')), AVG(p_med) "
        "FROM nd GROUP BY 1, 2, 3"):
        prod_m[m][pid][net] = p
    months, level, nlev = [], defaultdict(dict), defaultdict(dict)
    mlev = defaultdict(dict)
    for m in sorted(prod_m):
        S, N = defaultdict(float), defaultdict(int)
        R = defaultdict(list)
        for pid, d in prod_m[m].items():
            if len(d) < 2:
                continue
            cm = median(list(d.values()))
            for net, p in d.items():
                S[net] += math.log(p / cm)
                N[net] += 1
                R[net].append(p / cm)
        if sum(N.values()) < 500:
            continue
        months.append(m)
        for net in N:
            if N[net] >= 30:
                level[net][m] = round(100 * math.exp(S[net] / N[net]), 1)
                nlev[net][m] = N[net]
                mlev[net][m] = round(100 * median(R[net]), 1)
    # latest 4 weeks: pairwise + per category
    days = [r[0] for r in db.execute("SELECT DISTINCT day FROM nd ORDER BY day DESC LIMIT 4")]
    cur = defaultdict(lambda: defaultdict(list))
    for pid, net, p in db.execute(
            f"SELECT product_id, network_id, p_med FROM nd WHERE day IN ({','.join(map(str, days))})"):
        cur[pid][net].append(p)
    cur = {pid: {n: sum(v) / len(v) for n, v in d.items()} for pid, d in cur.items()}
    nlist = sorted({n for d in cur.values() for n in d}, key=nname)
    pair = {}
    for a in nlist:
        for b in nlist:
            if a == b:
                continue
            s = c = 0
            rr = []
            for d in cur.values():
                if a in d and b in d:
                    s += math.log(d[a] / d[b])
                    c += 1
                    rr.append(d[a] / d[b])
            if c >= 30:
                # [geometric mean %, n, median of the ratios %]
                pair[f"{a}|{b}"] = [round((math.exp(s / c) - 1) * 100, 1), c, round((median(rr) - 1) * 100, 1)]
    catS, catN = defaultdict(float), defaultdict(int)
    catR = defaultdict(list)
    catTot = defaultdict(int)
    for pid, d in cur.items():
        if len(d) < 2:
            continue
        cm = median(list(d.values()))
        for net, p in d.items():
            catS[(categ.get(pid), net)] += math.log(p / cm)
            catN[(categ.get(pid), net)] += 1
            catR[(categ.get(pid), net)].append(p / cm)
            catTot[categ.get(pid)] += 1
    top = [c for c, _ in sorted(catTot.items(), key=lambda x: -x[1])[:12]]
    bycat = []
    for c in top:
        bycat.append({"categ": clabel(c),
                      "levels": {net: [round(100 * math.exp(catS[(c, net)] / catN[(c, net)]), 1), catN[(c, net)], round(100 * median(catR[(c, net)]), 1)]
                                 for net in nlist if catN.get((c, net), 0) >= 15}})
    overall_latest = {}
    S, N = defaultdict(float), defaultdict(int)
    R = defaultdict(list)
    for pid, d in cur.items():
        if len(d) < 2:
            continue
        cm = median(list(d.values()))
        for net, p in d.items():
            S[net] += math.log(p / cm)
            N[net] += 1
            R[net].append(p / cm)
    for net in N:
        overall_latest[net] = [round(100 * math.exp(S[net] / N[net]), 1), N[net], round(100 * median(R[net]), 1)]
    return {
        "networks": [{"id": n, "name": nname(n)} for n in nlist],
        "months": months,
        "monthly_level": {n: [level[n].get(m) for m in months] for n in level},
        "monthly_n": {n: [nlev[n].get(m) for m in months] for n in level},
        "monthly_median": {n: [mlev[n].get(m) for m in months] for n in level},
        "latest_weeks": [day_str(d) for d in sorted(days)],
        "latest_level": overall_latest,
        "pairwise": pair,
        "by_category": bycat,
        "note": "Nivel = media geometrică a raportului preț rețea / mediana între rețele, pe produse comune (100 = mediană).",
    }, overall_latest


# ------------------------------------------------------------------ magazine
def build_magazine(db):
    stores = {r[0]: r for r in db.execute("SELECT store_id, network_id, county, type_name, uat_id FROM stores_dim")}
    rel = defaultdict(list)
    per_store = []
    for sid, npd, nobs, ml in db.execute("SELECT store_id, n_products, n_obs, mean_log FROM store_rel WHERE n_products >= 30"):
        s = stores.get(sid)
        if not s or nets.is_b2b(s[1]):
            continue
        v = 100 * math.exp(ml)
        rel[s[1]].append(v)
        per_store.append((sid, s, v, npd))
    dist = []
    for net, v in rel.items():
        v.sort()
        dist.append({"id": net, "name": nname(net), "n_stores": len(v), "p5": round(pct(v, .05), 1), "p25": round(pct(v, .25), 1),
                     "p50": round(pct(v, .5), 1), "p75": round(pct(v, .75), 1), "p95": round(pct(v, .95), 1),
                     "min": round(v[0], 1), "max": round(v[-1], 1), "tier_a_caveat": net in TIER_A})
    dist.sort(key=lambda x: x["name"])
    # classification from product spread at the latest week
    cls = []
    spreads = defaultdict(list)
    for net, sp in db.execute("SELECT network_id, spread FROM prod_net_cv"):
        spreads[net].append(sp)
    for net, v in spreads.items():
        n = len(v)
        if n < 30 or nets.is_b2b(net):
            continue
        s1 = sum(1 for x in v if x <= 0.01) / n
        s5 = sum(1 for x in v if x <= 0.05) / n
        o10 = sum(1 for x in v if x > 0.10) / n
        tier = "A" if s1 > 0.80 else ("C" if (s5 < 0.50 or o10 > 0.20) else "B")
        cls.append({"id": net, "name": nname(net), "n_products": n, "share_le_1": round(s1, 3), "share_le_5": round(s5, 3),
                    "share_gt_10": round(o10, 3), "tier": tier,
                    "label": {"A": "uniformă", "B": "mixtă", "C": "regională"}[tier],
                    "tier_a_caveat": net in TIER_A})
    cls.sort(key=lambda x: x["name"])
    cty = defaultdict(list)
    for sid, s, v, npd in per_store:
        if s[2]:
            cty[s[2]].append(v)
    county = sorted(({"county": c, "n_stores": len(v), "median": round(median(v), 1)} for c, v in cty.items() if len(v) >= 3),
                    key=lambda x: x["median"])
    ps = sorted(per_store, key=lambda x: x[2])
    def row(x):
        return {"store_id": x[0], "network": nname(x[1][1]), "county": x[1][2], "type": x[1][3], "rel": round(x[2], 1), "n": x[3]}
    return {
        "distribution": dist,
        "classification": cls,
        "county": county,
        "cheapest_stores": [row(x) for x in ps[:15]],
        "dearest_stores": [row(x) for x in ps[::-1][:15]],
        "n_stores": len(per_store),
        "caveat_tier_a": "Pentru Penny, Lidl, Kaufland și Supeco prețurile unor magazine sunt copiate de la magazine-santinelă. "
                         "Diferențele dintre magazine sunt deci subestimate.",
        "note": "Raport = media geometrică a prețului magazinului / mediana rețelei, ultimele 30 de zile, minim 30 de produse.",
    }, cls


# ------------------------------------------------------------------ variabilitate
def build_var(db, cname_map):
    cn = dict(db.execute("SELECT categ_id, name FROM categories_dim"))
    expo_n = defaultdict(lambda: [0, 0])
    expo_c = defaultdict(lambda: [0, 0])
    for net, cat, m, pdays, prd in db.execute("SELECT network_id, categ_id, month, pair_days, promo_days FROM expo"):
        e = expo_n[net]
        e[0] += pdays
        e[1] += prd
        e = expo_c[cat]
        e[0] += pdays
        e[1] += prd
    ch_n = defaultdict(lambda: [0, 0])  # up, down
    ch_c = defaultdict(int)
    bins = defaultdict(lambda: defaultdict(int))
    for net, cat, m, d, b, n in db.execute("SELECT network_id, categ_id, month, dir, bin, n FROM chg_agg"):
        ch_n[net][0 if d > 0 else 1] += n
        ch_c[cat] += n
        bins[net][b] += n
    # promo depth: promo posting that follows a regular one, price / previous regular price. Valid only inside
    # PROMO_DEPTH_BAND (depth 0-60 %); outside it the promo price is above the regular price or on another basis
    # (pack, unit price): excluded and counted. Replaces the unbounded promo_agg sum (Cora ratio 1.57).
    promo = defaultdict(lambda: [0, 0.0, 0])  # net -> [valid starts, ratio sum, excluded starts]
    lo, hi = PROMO_DEPTH_BAND
    for net, n_all, n_ok, rs in db.execute(
            """SELECT s.network_id, COUNT(*), SUM(r BETWEEN ? AND ?), SUM(CASE WHEN r BETWEEN ? AND ? THEN r END)
               FROM (SELECT store_id, promo_flag, price / LAG(price) OVER w AS r, LAG(promo_flag) OVER w AS pf
                     FROM postings WINDOW w AS (PARTITION BY product_id, store_id ORDER BY start_day)) p
               JOIN stores_dim s USING(store_id)
               WHERE p.promo_flag = 1 AND p.pf = 0 AND p.r IS NOT NULL GROUP BY 1""", (lo, hi, lo, hi)):
        promo[net] = [n_ok or 0, rs or 0.0, n_all - (n_ok or 0)]
    per_net = []
    for net in sorted(expo_n, key=nname):
        pdays, prd = expo_n[net]
        if pdays < 1000:
            continue
        up, dn = ch_n[net]
        tot = up + dn
        depth = (promo[net][1] / promo[net][0]) if promo[net][0] else None
        bn = bins[net]
        per_net.append({
            "id": net, "name": nname(net),
            "changes_per_30d": round(tot / pdays * 30, 3), "n_changes": tot,
            "up_share": round(up / tot, 3) if tot else None,
            "bins": [round(bn[i] / tot, 3) if tot else 0 for i in range(7)],
            "promo_share": round(prd / pdays, 4),
            "promo_depth": round(depth, 3) if depth else None, "n_promo_starts": promo[net][0],
            "n_promo_excluded": promo[net][2],
            "pair_days": pdays,
        })
    cats = []
    for cat, (pdays, prd) in expo_c.items():
        if pdays >= 100000:
            cats.append({"categ": clabel(cat), "changes_per_30d": round(ch_c[cat] / pdays * 30, 3),
                         "promo_share": round(prd / pdays, 4), "pair_days": pdays})
    cats.sort(key=lambda x: -x["changes_per_30d"])
    # within-network spread (latest week)
    cvs = defaultdict(list)
    for net, cv in db.execute("SELECT network_id, cv FROM prod_net_cv"):
        cvs[net].append(cv)
    within = []
    for net in sorted(cvs, key=nname):
        v = sorted(cvs[net])
        if len(v) < 30 or nets.is_b2b(net):
            continue
        within.append({"id": net, "name": nname(net), "n_products": len(v), "p25": round(pct(v, .25), 4),
                       "p50": round(pct(v, .5), 4), "p75": round(pct(v, .75), 4), "p90": round(pct(v, .9), 4)})
    # monthly promo share overall
    mp = defaultdict(lambda: [0, 0])
    for net, cat, m, pdays, prd in db.execute("SELECT network_id, categ_id, month, pair_days, promo_days FROM expo"):
        mp[m][0] += pdays
        mp[m][1] += prd
    promo_month = [[m, round(v[1] / v[0], 4), v[0]] for m, v in sorted(mp.items()) if v[0] >= 100000]
    # top 50 volatile products: CV of p_med over time (last 26 weeks, >= 8 weeks, >= 2 networks)
    maxd = db.execute("SELECT MAX(day) FROM nd").fetchone()[0]
    cutoff = maxd - 7 * 25
    ser = defaultdict(lambda: defaultdict(list))  # pid -> net -> [(day, p)]
    for pid, net, d, p in db.execute(
            "SELECT product_id, network_id, day, p_med FROM nd WHERE day >= ? ORDER BY product_id, network_id, day", (cutoff,)):
        ser[pid][net].append((d, p))
    cand = []
    for pid, d in ser.items():
        cvl = []
        for net, v in d.items():
            if len(v) >= 8:
                ps = [x[1] for x in v]
                mu = sum(ps) / len(ps)
                sd = math.sqrt(sum((x - mu) ** 2 for x in ps) / (len(ps) - 1))
                cvl.append(sd / mu)
        if len(cvl) >= 2:
            cand.append((sum(cvl) / len(cvl), pid, len(cvl)))
    cand.sort(reverse=True)
    names = dict(db.execute("SELECT product_id, name FROM products_dim"))
    wk = sorted({x[0] for d in ser.values() for v in d.values() for x in v})
    top = []
    for cv, pid, nn in cand[:50]:
        acc = defaultdict(list)
        for net, v in ser[pid].items():
            for d, p in v:
                acc[d].append(p)
        base = None
        s = []
        for d in wk:
            if d in acc:
                m = sum(acc[d]) / len(acc[d])
                base = base or m
                s.append(round(m / base * 100, 1))
            else:
                s.append(None)
        top.append({"product_id": pid, "name": names.get(pid), "cv": round(cv, 3), "n_networks": nn, "series": s})
    return {
        "per_network": per_net, "per_category": cats[:20], "within_network_cv": within, "promo_month": promo_month,
        "bin_labels": ["<1%", "1-2%", "2-5%", "5-10%", "10-20%", "20-50%", ">50%"],
        "top_volatile": top, "top_weeks": [day_str(d) for d in wk],
        "note": "Schimbări de preț fără promoții; frecvența = schimbări pe pereche produs-magazin pe 30 de zile.",
    }, within


# ------------------------------------------------------------------ calitate
def build_quality(db, meta, cost, ruleb):
    pd_ = defaultdict(lambda: defaultdict(int))
    for net, d, n in db.execute("SELECT network_id, day, n FROM posts_day"):
        pd_[net][d] += n
    days = sorted({d for v in pd_.values() for d in v})
    posts_day = {"days": [day_str(d) for d in days],
                 "series": {nname(n): [v.get(d, 0) for d in days] for n, v in pd_.items()}}
    # active pairs per day (diff array) per network, consumer only
    diff = defaultdict(lambda: defaultdict(int))
    for net, sd, ed, n in db.execute(
            "SELECT s.network_id, p.start_day, p.end_day, COUNT(*) FROM postings p JOIN stores_dim s USING(store_id) GROUP BY 1,2,3"):
        diff[net][sd] += n
        diff[net][ed] -= n
    # active pairs: only meaningful at day grain from a start; compute cumulative
    if diff:
        dmin = min(min(v) for v in diff.values())
        dmax = max(max(v) for v in diff.values())
    cover = {"days": [], "series": {}}
    if diff:
        alld = list(range(dmin, dmax))
        cover["days"] = [day_str(d) for d in alld]
        for net, v in diff.items():
            c, out = 0, []
            for d in alld:
                c += v.get(d, 0)
                out.append(c)
            cover["series"][nname(net)] = out
    # panel coverage per week
    panel = [[day_str(d), n, m] for d, n, m in db.execute(
        "SELECT day, COUNT(DISTINCT product_id), COUNT(*) FROM nd GROUP BY day ORDER BY day")]
    # stores active per day: between first and last observation
    st = db.execute("SELECT MIN(start_day), MAX(end_day) FROM postings GROUP BY store_id").fetchall()
    sdiff = defaultdict(int)
    for a, b in st:
        sdiff[a] += 1
        sdiff[b] -= 1
    stores_day = {"days": [], "n": []}
    if sdiff:
        c = 0
        for d in range(min(sdiff), max(sdiff)):
            c += sdiff.get(d, 0)
            stores_day["days"].append(day_str(d))
            stores_day["n"].append(c)
    return {
        "basket_jumps": [{"basket": b["name"], **j} for b in cost["baskets"] for j in b["jumps"]],
        "rule_b": ruleb,
        "posts_per_day": posts_day, "active_pairs_per_day": cover, "panel_per_week": panel,
        "stores_active_per_day": stores_day,
        "rule_shares": {(k if k == "null" else nname(k)): v
                        for k, v in json.loads(meta.get("stage_rule_shares", "{}")).items()},
        "counters": json.loads(meta.get("counters", "{}")),
        "net_day_stats": json.loads(meta.get("net_day_stats", "{}")),
        "meta": {k: meta[k] for k in ("source", "built_at", "min_start_day", "max_end_day_exclusive", "net_day_grain",
                                      "limit_products") if k in meta},
        "stage": {k[6:]: v for k, v in meta.items() if k.startswith("stage_") and k != "stage_rule_shares"},
        "rows": {k[5:]: v for k, v in meta.items() if k.startswith("rows_")},
    }


# ------------------------------------------------------------------ checks
def sanity(series, months, fixed_idx, cost, retele_latest, cls, outdir):
    lines = []
    for s in series:
        v = [x for x in s["v"] if x is not None]
        lines.append(f"base100 {s['id']}: first={v[0] if v else None}")
    bi = cost["weeks"].index(cost["base_week"])
    ok = all(s["v"][bi] == 100.0 for s in series)
    lines.append(f"all series are 100.0 at base week {cost['base_week']}: {ok}")
    # basket ranking vs camara.json
    try:
        cam = json.load(open(os.path.join(ROOT, "site", "data", "baskets", "camara.json"), encoding="utf-8"))["national"]
        old = {v["network"]: v["cost_month"] for v in cam.values() if v.get("comparable")}
        mine = {x["network"]: x["cost_week"] for b in cost["baskets"] if b["id"] == "camara" for x in b["per_network_latest"]}
        common = [n for n in old if n in mine]
        lines.append(f"camara old ranking: {sorted(common, key=lambda n: old[n])}")
        lines.append(f"camara new ranking: {sorted(common, key=lambda n: mine[n])}")
        # spearman
        ro = {n: i for i, n in enumerate(sorted(common, key=lambda n: old[n]))}
        rn = {n: i for i, n in enumerate(sorted(common, key=lambda n: mine[n]))}
        k = len(common)
        if k > 2:
            d2 = sum((ro[n] - rn[n]) ** 2 for n in common)
            lines.append(f"spearman(old camara, new camara) = {1 - 6 * d2 / (k * (k * k - 1)):.2f} (k={k})")
        lat = sorted(retele_latest.items(), key=lambda x: x[1][0])
        lines.append("retele latest level (cheap->dear): " + ", ".join(f"{nname(n)} {v[0]} (med {v[2]})" for n, v in lat))
    except Exception as e:  # noqa: BLE001
        lines.append(f"camara check failed: {e}")
    lines.append("tiers: " + ", ".join(f"{c['name']}={c['tier']}({c['share_le_1']:.2f})" for c in cls))
    # our monthly MoM vs HICP
    cm = cost["chain_monthly"]
    ms = sorted(cm)
    h = {r["period"]: r["mom"] for r in cost["hicp"].get("CP01", [])}
    h0 = {r["period"]: r["mom"] for r in cost["hicp"].get("CP00", [])}
    for a, b in zip(ms, ms[1:]):
        lines.append(f"MoM {b}: ours(chain)={100 * (cm[b] / cm[a] - 1):+.2f}%  HICP CP01={h.get(b)}  CP00={h0.get(b)}")
    if months and fixed_idx:
        for a, b, x, y in zip(months, months[1:], fixed_idx, fixed_idx[1:]):
            lines.append(f"MoM fixed-panel {b}: {100 * (y / x - 1):+.2f}%")
    txt = "\n".join(lines)
    log.info("SANITY\n%s", txt)
    with open(os.path.join(outdir, "sanity.txt"), "w", encoding="utf-8") as f:
        f.write(txt + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=os.path.join(ROOT, "data", "analytics.db"))
    ap.add_argument("--out", default=os.path.join(HERE, "site", "data"))
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if a.debug else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    os.makedirs(a.out, exist_ok=True)
    scope.ensure_food_only(a.db)
    db = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    scope.use_fixed_categ(db)
    db.create_function("ln", 1, math.log, deterministic=True)
    meta = dict(db.execute("SELECT key, value FROM build_meta"))
    maxend = db.execute("SELECT MAX(end_day) FROM postings").fetchone()[0]
    meta["max_end_day_exclusive_i"] = str(maxend)
    cname_map = dict(db.execute("SELECT categ_id, name FROM categories_dim"))
    load_cats(db)
    ruleb = make_clean(db)
    t = time.time()
    cost, series, months, fixed_idx = build_cost(db, meta)
    write(a.out, "cost.json", cost)
    log.info("cost %.1fs", time.time() - t)
    t = time.time()
    ret, latest = build_retele(db, cname_map)
    write(a.out, "retele.json", ret)
    log.info("retele %.1fs", time.time() - t)
    mag, cls = build_magazine(db)
    write(a.out, "magazine.json", mag)
    var, _ = build_var(db, cname_map)
    write(a.out, "variabilitate.json", var)
    write(a.out, "calitate.json", build_quality(db, meta, cost, ruleb))
    write(a.out, "meta.json", {"built_at": meta.get("built_at"), "source": os.path.basename(meta.get("source", "")),
                               "last_day": day_str(maxend - 1), "low_coverage_until": LOW_COVERAGE_UNTIL, "limit_products": None if meta.get("limit_products") in (None, "None") else meta["limit_products"]})
    sanity(series, months, fixed_idx, cost, latest, cls, a.out)


if __name__ == "__main__":
    main()
