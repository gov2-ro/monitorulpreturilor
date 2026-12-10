#!/usr/bin/env python3
"""Level 2 JSON for analytics/site/: products (search + one file per panel product), geography, availability.

Reads data/analytics.db (build_panel.py), data/analytics-geo.db (build_geo.py) and site/data/retele.json
(build_json.py; run it first). Method: docs/analytics-methods.md, section "Level 2". Only stdlib.
"""
import argparse
import glob
import json
import logging
import math
import os
import shutil
import sqlite3
import sys
import time
from collections import defaultdict, Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from build_json import load_cats, clabel, median, pct, nname, day_str  # noqa: E402
from build_geo import TIER_A, BUCKETS, GEO  # noqa: E402
import scope  # noqa: E402
import networks as nets  # noqa: E402

log = logging.getLogger("l2")
BAND = (0.5, 2.0)      # rule B on network medians (same as build_json)
RULE_A = (0.3, 3.0)    # store price vs cross-network median (same as build_panel)
RECENT = 60            # days: "seen recently" = a posting started in the last 60 days
LIVE_DAYS = 4          # a store-product is active if its last posting reaches the last 4 days (every active store is checked within 4 days)
CHEAP = 98.0           # a "cheap" network has a national level (median ratio) <= this
MAX_FILE = 300 * 1024
SEARCH_SHARDS = 6
BKT = [b for _, b in BUCKETS]


def write(outdir, name, obj, warn=True):
    p = os.path.join(outdir, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    sz = os.path.getsize(p)
    if warn and sz > MAX_FILE:
        log.warning("%s is %.0f KB (> 300 KB)", name, sz / 1024)
    return sz


def r2(x):
    return None if x is None else round(x, 2)


# ------------------------------------------------------------------ products + availability (one postings pass)
def build_products(db, outdir, sg, wf, limit, last, frozen=frozenset()):
    weeks = [r[0] for r in db.execute("SELECT DISTINCT day FROM net_day ORDER BY day")]
    widx = {d: i for i, d in enumerate(weeks)}
    W = len(weeks)
    w0 = weeks[0]
    names = {}
    cat = {}
    for pid, name, cid in db.execute("SELECT product_id, name, categ_id FROM pdim_fix"):
        names[pid] = name
        cat[pid] = cid
    panel = sorted(r[0] for r in db.execute("SELECT DISTINCT product_id FROM net_day"))
    if limit:
        step = max(1, len(panel) // limit)
        panel = panel[::step][:limit]
    panel_set = set(panel)
    pdir = os.path.join(outdir, "p")
    if os.path.isdir(pdir):
        shutil.rmtree(pdir)
    os.makedirs(pdir)

    # availability accumulators
    live_nets = {}            # pid -> {net: n live stores}
    recent_nets = {}          # pid -> set(net)
    wf_live = {}              # pid -> {net: n live in well-fetched stores} (non-Tier-A)
    store_live = Counter()    # sid -> live products
    search, savings_src = [], []
    sizes = []
    t0 = time.time()
    snet = {s: v[0] for s, v in sg.items()}
    b2b = {s for s, v in sg.items() if nets.is_b2b(v[0])}

    def product_json(pid, srows):
        nd = defaultdict(dict)  # net -> {week idx: row}
        for net, day, n_st, pmin, pmed, psh, preg, nreg in db.execute(
                "SELECT network_id, day, n_stores, p_min, p_med, promo_share, p_med_reg, n_reg FROM net_day WHERE product_id=?", (pid,)):
            nd[net][widx[day]] = (n_st, pmin, pmed, psh, preg, nreg)
        # rule B per week on regular medians
        reg = defaultdict(dict)
        for w in range(W):
            vals = [(n, nd[n][w][4]) for n in nd if w in nd[n] and nd[n][w][4] is not None]
            if len(vals) >= 2:
                cm = median([v for _, v in vals])
                for n, v in vals:
                    if BAND[0] * cm <= v <= BAND[1] * cm:
                        reg[n][w] = v
            elif vals:
                reg[vals[0][0]][w] = vals[0][1]
        series = {}
        for n in sorted(nd, key=nname):
            series[nname(n)] = {
                "r": [r2(reg[n].get(w)) for w in range(W)],
                "a": [r2(nd[n][w][2]) if w in nd[n] else None for w in range(W)],
                "p": [round(nd[n][w][3], 2) if w in nd[n] else None for w in range(W)],
                "n": [nd[n][w][5] if w in nd[n] else None for w in range(W)],
            }
        # A2: share of weeks cheapest (regular, >= 2 networks)
        cheap = defaultdict(lambda: [0, 0])
        for w in range(W):
            vals = [(reg[n][w], n) for n in reg if w in reg[n] and nname(n) not in frozen]
            if len(vals) >= 2:
                lo = min(v for v, _ in vals)
                for v, n in vals:
                    cheap[n][1] += 1
                    if v == lo:
                        cheap[n][0] += 1
        # latest cross-network reference for rule A
        lw = max((w for n in reg for w in reg[n]), default=None)
        cm_last = median([reg[n][lw] for n in reg if lw in reg[n]]) if lw is not None else None
        # A3 live store prices (regular) + A4 promo episodes
        live = defaultdict(list)  # net -> [(price, sid, start)]
        live_promo = defaultdict(list)
        epis = defaultdict(dict)  # net -> {(start, price): depth}
        for sid, plist in srows.items():
            net = snet.get(sid)
            if net is None or sid in b2b:
                continue
            prev_reg = None
            for sd, ed, pr, pm in plist:
                if pm and prev_reg and sd >= w0:
                    epis[net].setdefault((sd, pr), pr / prev_reg)
                if not pm:
                    prev_reg = pr
            sd, ed, pr, pm = plist[-1]
            if ed > last - LIVE_DAYS and not (cm_last and not (RULE_A[0] * cm_last <= pr <= RULE_A[1] * cm_last)):
                (live_promo if pm else live)[net].append((pr, sid, sd))
        livej, cty, groups = {}, {}, []
        for n, lst in live.items():
            ps = sorted(p for p, _, _ in lst)
            pp = sorted(p for p, _, _ in live_promo.get(n, []))
            livej[nname(n)] = {"n": len(ps), "med": r2(median(ps)), "min": r2(ps[0]), "max": r2(ps[-1]),
                               "pn": len(pp), "pmed": r2(median(pp)) if pp else None,
                               "copied": n in TIER_A}
            byc = defaultdict(list)
            for p, sid, _ in lst:
                byc[sg[sid][3] or "?"].append(p)
            cty[nname(n)] = sorted([[c, len(v), r2(median(v)), r2(min(v))] for c, v in byc.items()], key=lambda x: x[2])
            if nname(n) in frozen:
                continue   # a frozen network is not in the list of the cheapest prices
            # groups of (network, price) for the cheapest list
            byp = defaultdict(list)
            for p, sid, sd in lst:
                byp[p].append((sid, sd))
            for p, ss in byp.items():
                ss.sort(key=lambda x: -x[1])
                ex = [[sg[s][1] or "", sg[s][2] or "", sg[s][3] or ""] for s, _ in ss[:3]]
                groups.append([r2(p), nname(n), len(ss), ex, day_str(min(sd for _, sd in ss)),
                               int(n in TIER_A), len({sg[s][3] for s, _ in ss})])
        groups.sort(key=lambda g: (g[0], -g[2]))
        promo = {}
        for n, ep in epis.items():
            if not ep:
                continue
            below = 0
            tot = 0
            for (sd, pr), dep in ep.items():
                w = (sd - w0) // 7
                others = [reg[m][w] for m in reg if m != n and w in reg[m] and nname(m) not in frozen]
                if others:
                    tot += 1
                    below += pr < min(others)
            last_ep = max(ep)
            promo[nname(n)] = {"n": len(ep), "disc": round(100 * (1 - median(list(ep.values()))), 1),
                               "below": round(below / tot, 3) if tot and nname(n) not in frozen else None, "nb": tot,
                               "last": [day_str(last_ep[0]), r2(last_ep[1])],
                               "share": round(sum(v[3] for v in nd[n].values()) / len(nd[n]), 3) if nd[n] else None}
        obj = {"id": pid, "name": names.get(pid), "cat": clabel(cat.get(pid)), "asof": day_str(last),
               "s": series, "cheap": {nname(n): v for n, v in cheap.items()}, "live": livej, "cty": cty,
               "top": groups[:20], "ngroups": len(groups), "promo": promo}
        return obj, reg, lw

    def flush(pid, srows):
        ln_, wl = {}, {}
        rn = set()
        for sid, plist in srows.items():
            net = snet.get(sid)
            if net is None or sid in b2b:
                continue
            last_p = plist[-1]
            if last_p[1] > last - LIVE_DAYS:
                ln_[net] = ln_.get(net, 0) + 1
                store_live[sid] += 1
                if sid in wf:
                    wl[net] = wl.get(net, 0) + 1
            if any(p[0] >= last - RECENT for p in plist):
                rn.add(net)
        if ln_:
            live_nets[pid] = ln_
            wf_live[pid] = wl
        if rn:
            recent_nets[pid] = rn
        if pid in panel_set:
            obj, reg, lw = product_json(pid, srows)
            sizes.append(write(pdir, f"{pid}.json", obj))
            lastv = {nname(n): v[max(v)] for n, v in reg.items() if v}
            lastv = {k: v for k, v in lastv.items() if k not in frozen} or lastv   # "De la": not the price of a frozen network
            search.append([pid, names.get(pid) or "", clabel(cat.get(pid)), len(obj["live"]),
                           r2(min(lastv.values())) if lastv else None])
            # A5 source: last 4 weeks, regular, rule B
            if lw is not None:
                m4 = {}
                for n, v in reg.items():
                    xs = [v[w] for w in range(lw - 3, lw + 1) if w in v]
                    if xs:
                        if nname(n) not in frozen:
                            m4[nname(n)] = sum(xs) / len(xs)
                if len(m4) >= 3:
                    savings_src.append((cat.get(pid), pid, m4))

    cur_pid, srows = None, defaultdict(list)
    n = 0
    for pid, sid, sd, ed, pr, pm in db.execute(
            "SELECT product_id, store_id, start_day, end_day, price, promo_flag FROM postings ORDER BY product_id, store_id, start_day"):
        if pid != cur_pid:
            if cur_pid is not None:
                flush(cur_pid, srows)
            cur_pid, srows = pid, defaultdict(list)
            n += 1
            if n % 20000 == 0:
                log.info("  products: %d (%.0fs), panel files %d", n, time.time() - t0, len(sizes))
        srows[sid].append((sd, ed, pr, pm))
    if cur_pid is not None:
        flush(cur_pid, srows)
    log.info("products pass: %d products, %d panel files, %.1f MB, max %.0f KB, %.0fs", n, len(sizes),
             sum(sizes) / 1e6, max(sizes) / 1024 if sizes else 0, time.time() - t0)
    return dict(weeks=weeks, search=search, savings_src=savings_src, live_nets=live_nets, recent_nets=recent_nets,
                wf_live=wf_live, store_live=store_live, sizes=sizes, cat=cat, names=names)


def write_search(outdir, P):
    s = sorted(P["search"], key=lambda x: x[0])
    k = SEARCH_SHARDS
    while True:
        size = math.ceil(len(s) / k)
        parts = [s[i:i + size] for i in range(0, len(s), size)]
        sz = [len(json.dumps(p, ensure_ascii=False, separators=(",", ":")).encode()) for p in parts]
        if max(sz) < MAX_FILE or k > 40:
            break
        k += 1
    for i, p in enumerate(parts):   # write the new shards first: a failed run must not leave the site with no search index
        write(outdir, f"search-{i}.json", p)
    for f in glob.glob(os.path.join(outdir, "search-*.json")):   # then drop stale shards of a former run (build_json_l3 would read them twice)
        if int(os.path.basename(f)[7:-5]) >= len(parts):
            os.remove(f)
    log.info("search index: %d products in %d shards (max %.0f KB)", len(s), len(parts), max(sz) / 1024)
    return len(parts)


SAVINGS_CAP = 150   # items per category in produse.json (filters on the page need rows to work on)


def build_savings(P, db=None):
    bycat = defaultdict(list)
    # a code that holds several packs (pack_ambiguous) shows a false gap: leave it out
    amb = {r[0] for r in db.execute("SELECT product_id FROM products_attr WHERE pack_ambiguous = 1")} if db is not None else set()
    n_amb = 0
    for cid, pid, m4 in P["savings_src"]:
        if pid in amb:
            n_amb += 1
            continue
        lo = min(m4, key=m4.get)
        hi = max(m4, key=m4.get)
        gap = m4[hi] - m4[lo]
        bycat[cid].append({"id": pid, "name": P["names"].get(pid), "lo": [lo, r2(m4[lo])], "hi": [hi, r2(m4[hi])],
                           "gap": r2(gap), "pct": round(100 * gap / m4[lo], 1), "nn": len(m4)})
    top = sorted(bycat, key=lambda c: -len(bycat[c]))[:12]
    out = []
    for c in top:
        lst = sorted(bycat[c], key=lambda x: -x["gap"])[:SAVINGS_CAP]
        out.append({"cat": clabel(c), "n": len(bycat[c]), "items": lst})
    log.info("savings: %d rows removed (pack_ambiguous), %d categories, %d items", n_amb, len(out), sum(len(c["items"]) for c in out))
    return out


# ------------------------------------------------------------------ availability
def build_avail(db, geo, P, sg, wf, last):
    live_nets, recent_nets, wf_live = P["live_nets"], P["recent_nets"], P["wf_live"]
    consumer = [n for n in {v[0] for v in sg.values()} if n and not nets.is_b2b(n)]
    sets = {n: {p for p, d in live_nets.items() if n in d} for n in consumer}
    rsets = {n: {p for p, d in recent_nets.items() if n in d} for n in consumer}
    order = sorted(consumer, key=lambda n: -len(sets[n]))
    per_net = []
    for n in order:
        excl = sum(1 for p in sets[n] if len(live_nets[p]) == 1)
        per_net.append({"name": nname(n), "live": len(sets[n]), "recent": len(rsets[n]), "excl": excl,
                        "copied": n in TIER_A})
    pairs = {}
    for a in order:
        for b in order:
            if a < b:
                c = len(sets[a] & sets[b])
                u = len(sets[a] | sets[b])
                pairs[f"{nname(a)}|{nname(b)}"] = [c, round(c / u, 3) if u else None]
    # D2 breadth (non-Tier-A, well-fetched stores only)
    wf_n = Counter(sg[s][0] for s in wf)
    breadth = {}
    for n in order:
        if n in TIER_A or wf_n[n] < 5:
            continue
        v = sorted(wf_live[p].get(n, 0) / wf_n[n] for p in sets[n] if p in wf_live)
        hist = [0] * 10
        for x in v:
            hist[min(9, int(x * 10))] += 1
        breadth[nname(n)] = {"stores": wf_n[n], "n": len(v), "med": round(median(v), 3) if v else None,
                             "ge50": round(sum(1 for x in v if x >= 0.5) / len(v), 3) if v else None,
                             "lt10": round(sum(1 for x in v if x < 0.1) / len(v), 3) if v else None, "hist": hist}
    # Tier-A breadth for the artefact note
    ta_breadth = {}
    for n in TIER_A:
        stn = sum(1 for s, v in sg.items() if v[0] == n and v[5])
        v = [live_nets[p].get(n, 0) / stn for p in sets.get(n, ()) if stn]
        if v:
            ta_breadth[nname(n)] = {"stores": stn, "med": round(median(v), 3), "ge90": round(sum(1 for x in v if x >= .9) / len(v), 3)}
    # live products per store by bucket and format (well-fetched, non-Tier-A)
    sl = P["store_live"]
    byb = defaultdict(list)
    byf = defaultdict(list)
    for s in wf:
        net, _, _, _, b, act, fmt = sg[s][:7]
        if net in TIER_A or not act or nets.is_b2b(net):
            continue
        byb[(nname(net), b)].append(sl.get(s, 0))
        byf[(nname(net), fmt)].append(sl.get(s, 0))
    size_b = [{"net": k[0], "bucket": k[1], "n": len(v), "med": median(v)} for k, v in byb.items() if len(v) >= 3]
    size_f = [{"net": k[0], "fmt": k[1], "n": len(v), "med": median(v)} for k, v in byf.items() if len(v) >= 3]
    # D3 listings per month (API rows only)
    lst = defaultdict(Counter)
    for net, d in geo.execute("SELECT network_id, day_api FROM first_seen WHERE day_api IS NOT NULL"):
        if net in consumer:
            lst[nname(net)][day_str(d)[:7]] += 1
    months = sorted({m for c in lst.values() for m in c})
    listings = {"months": months, "series": {n: [c.get(m, 0) for m in months] for n, c in lst.items()}}
    # D4 classes
    cat = P["cat"]
    cls = Counter()
    ccls = defaultdict(Counter)
    for p, d in live_nets.items():
        k = len(d)
        br = [wf_live[p].get(n, 0) / wf_n[n] for n in d if n not in TIER_A and wf_n[n] >= 5]
        mb = median(br) if br else None
        if k >= 5 and mb is not None and mb >= 0.5:
            c = "peste tot"
        elif k >= 5:
            c = "multe rețele, puține magazine"
        elif k == 1:
            c = "o singură rețea"
        else:
            c = "2–4 rețele"
        cls[c] += 1
        ccls[cat.get(p)][c] += 1
    topc = sorted(ccls, key=lambda c: -sum(ccls[c].values()))[:12]
    classes = {"total": dict(cls), "by_cat": [{"cat": clabel(c), "n": sum(ccls[c].values()), "k": dict(ccls[c])} for c in topc]}
    return {"asof": day_str(last), "recent_days": RECENT, "per_network": per_net, "pairs": pairs, "breadth": breadth,
            "tierA_breadth": ta_breadth, "size_bucket": size_b, "size_fmt": size_f, "listings": listings,
            "classes": classes, "n_products": len(live_nets), "wf_stores": dict((nname(k), v) for k, v in wf_n.items())}


# ------------------------------------------------------------------ geography
def ssq(groups):
    """Sum of squares around group means; groups = list of lists."""
    return sum(sum((x - sum(g) / len(g)) ** 2 for x in g) for g in groups if g)


def frozen_nets(outdir):
    """Frozen networks (short names), as build_json.py wrote them to meta.json (stale list in the source: never cheapest or dearest)."""
    return set(json.load(open(os.path.join(outdir, "meta.json"), encoding="utf-8")).get("frozen") or [])


def net_levels(outdir):
    """National level of each network (median ratio, the headline of retele.json), by short name."""
    ret = json.load(open(os.path.join(outdir, "retele.json"), encoding="utf-8"))
    nm = {n["id"]: n["name"] for n in ret["networks"]}
    return {nm[k]: v[2] for k, v in ret["latest_level"].items()}


def store_indices(db, geo):
    """Store index, 100 = network median: {sid: (idx, n products)}. rel = store_rel (>= 50 products); ta = Tier-A read prices."""
    rel = {sid: (100 * math.exp(ml), npd) for sid, npd, ml in
           db.execute("SELECT store_id, n_products, mean_log FROM store_rel WHERE n_products >= 50")}
    ta = {sid: (idx, n) for sid, idx, n in geo.execute("SELECT store_id, idx, n_read FROM store_ta WHERE idx IS NOT NULL")}
    return rel, ta


def build_geo_json(db, geo, sg, outdir, P):
    level, frozen = net_levels(outdir), frozen_nets(outdir)
    rel, ta = store_indices(db, geo)
    ta = {sid: v[0] for sid, v in ta.items()}
    # store value: non-Tier-A -> store_rel; Tier-A -> full-scan index
    stores = []
    for sid, v in sg.items():
        net, name, town, county, b, act, fmt, rural, pop, sent, pool, uat = v
        if not act or nets.is_b2b(net) or net is None:
            continue
        if net in TIER_A:
            val = ta.get(sid)
            basis = "read"
        else:
            r = rel.get(sid)
            val = r[0] if r else None
            basis = "rel"
        stores.append(dict(sid=sid, net=nname(net), county=county, b=b, fmt=fmt, val=val, basis=basis, uat=uat,
                           pool=pool, rel=rel.get(sid, (None,))[0], town=town, pop=pop, rural=rural))
    nets_ord = sorted({s["net"] for s in stores})
    # B1 network x county
    b1 = {}
    for n in nets_ord:
        g = defaultdict(list)
        for s in stores:
            if s["net"] == n and s["val"] is not None:
                g[s["county"]].append(s["val"])
        b1[n] = sorted([[c, len(v), round(median(v), 1)] for c, v in g.items()], key=lambda x: x[2])
    # B2 Bucharest / other cities >= 100k / rest
    def area(s):
        if s["county"] == "București":
            return "București"
        return "Orașe peste 100.000" if (s["pop"] or 0) >= 100000 else "Restul țării"
    b2 = {}
    for n in nets_ord:
        g = defaultdict(list)
        for s in stores:
            if s["net"] == n and s["val"] is not None:
                g[area(s)].append(s["val"])
        b2[n] = {k: [len(v), round(median(v), 1)] for k, v in g.items()}
    # B3 variance decomposition of ln(index)
    b3 = {}
    for n in nets_ord:
        xs = [s for s in stores if s["net"] == n and s["val"] is not None]
        if len(xs) < 20:
            continue
        lv = [math.log(s["val"] / 100) for s in xs]
        mu = sum(lv) / len(lv)
        tot = sum((x - mu) ** 2 for x in lv)
        byc = defaultdict(list)
        byu = defaultdict(list)
        for s, x in zip(xs, lv):
            byc[s["county"]].append(x)
            byu[s["uat"]].append(x)
        within_c = ssq(byc.values())
        within_u = ssq(byu.values())
        sd = math.sqrt(tot / (len(lv) - 1)) if len(lv) > 1 else 0
        b3[n] = {"n": len(xs), "sd_pct": round(100 * sd, 2), "county": round(1 - within_c / tot, 3) if tot else None,
                 "uat": round((within_c - within_u) / tot, 3) if tot else None,
                 "within": round(within_u / tot, 3) if tot else None,
                 "n_uat_multi": sum(1 for v in byu.values() if len(v) > 1)}
    # C1 network x bucket (both bases for Tier-A)
    c1 = {}
    for n in nets_ord:
        g, gr = defaultdict(list), defaultdict(list)
        for s in stores:
            if s["net"] != n:
                continue
            if s["val"] is not None:
                g[s["b"]].append(s["val"])
            if s["rel"] is not None:
                gr[s["b"]].append(s["rel"])
        c1[n] = {b: {"n": len(g[b]), "med": round(median(g[b]), 1) if g[b] else None,
                     "rel_n": len(gr[b]), "rel_med": round(median(gr[b]), 1) if gr[b] else None} for b in BKT}
    # C2 format x bucket for Profi, Mega, Carrefour
    c2 = {}
    for n in ("Profi", "Mega", "Carrefour"):
        g = defaultdict(list)
        for s in stores:
            if s["net"] == n and s["val"] is not None:
                g[(s["fmt"], s["b"])].append(s["val"])
        fm = sorted({k[0] for k in g})
        c2[n] = {f: {b: [len(g[(f, b)]), round(median(g[(f, b)]), 1)] for b in BKT if g.get((f, b))} for f in fm}
    # truncation exposure: dense buffer (pool > 50) vs not, non-Tier-A, same bucket
    tr = {}
    for n in nets_ord:
        if n in [nname(x) for x in TIER_A]:
            continue
        g = defaultdict(list)
        for s in stores:
            if s["net"] == n and s["val"] is not None and s["pool"] is not None:
                g[(s["b"], s["pool"] > 50)].append(s["val"])
        tr[n] = {b: {"dense": [len(g[(b, True)]), round(median(g[(b, True)]), 1) if g[(b, True)] else None],
                     "sparse": [len(g[(b, False)]), round(median(g[(b, False)]), 1) if g[(b, False)] else None]}
                 for b in BKT if g.get((b, True)) or g.get((b, False))}
    # B4 / C3 presence: per UAT (population), networks present, cheapest network by national level
    pops = {}
    import csv
    with open(os.path.join(GEO, "uat-populatie.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            pops[int(r["siruta"])] = (r["nume"], r["judet"], r["tip"], int(r["populatie"]))
    present = defaultdict(set)
    for s in stores:
        present[s["uat"]].add(s["net"])
    lv_rank = {n: level[n] for n in level if n not in frozen}   # a frozen network is never the cheapest one present
    def cheapest(ns):
        c = [(lv_rank[n], n) for n in ns if n in lv_rank]
        return min(c) if c else None
    c3 = {b: {"uats": 0, "pop": 0, "uats_store": 0, "pop_store": 0, "net_pop": Counter(), "cheap_pop": Counter(),
              "lvl_w": 0.0, "lvl_pop": 0} for b in BKT}
    from build_geo import bucket as bk
    for u, (name, jud, tip, pp) in pops.items():
        b = bk(pp)
        c = c3[b]
        c["uats"] += 1
        c["pop"] += pp
        ns = present.get(u)
        if ns:
            c["uats_store"] += 1
            c["pop_store"] += pp
            for n in ns:
                c["net_pop"][n] += pp
            ch = cheapest(ns)
            if ch:
                c["cheap_pop"][ch[1]] += pp
                c["lvl_w"] += ch[0] * pp
                c["lvl_pop"] += pp
    c3j = {b: {"uats": c["uats"], "pop": c["pop"], "uats_store": c["uats_store"], "pop_store": c["pop_store"],
               "net_share": {n: round(v / c["pop"], 3) for n, v in c["net_pop"].items()},
               "cheap_share": {n: round(v / c["pop_store"], 3) for n, v in c["cheap_pop"].items()} if c["pop_store"] else {},
               "cheap_level": round(c["lvl_w"] / c["lvl_pop"], 1) if c["lvl_pop"] else None} for b, c in c3.items()}
    # B4 per county: share of the population whose own UAT has a cheap network; cheapest level present
    cpop = defaultdict(lambda: [0, 0, 0, 0.0, 0])  # county -> pop, pop with a store, pop with a cheap network, level*pop, pop with a ranked network
    cnets = defaultdict(set)
    cst = Counter()
    for s in stores:
        cnets[s["county"]].add(s["net"])
        cst[s["county"]] += 1
    for u, (name, jud, tip, pp) in pops.items():
        c = cpop[jud]
        c[0] += pp
        ns = present.get(u)
        if ns:
            c[1] += pp
            ch = cheapest(ns)
            if ch:
                c[3] += ch[0] * pp
                c[4] += pp
                c[2] += pp if ch[0] <= CHEAP else 0
    b4 = []
    for c, (pp, ps, pc_, lw, pl) in cpop.items():
        b4.append({"county": c, "pop": pp, "store_share": round(ps / pp, 3), "cheap_share": round(pc_ / pp, 3),
                   "level": round(lw / pl, 1) if pl else None, "nets": sorted(cnets.get(c, ())), "stores": cst[c]})
    b4.sort(key=lambda x: x["cheap_share"])
    # Tier-A summary: how much of the final state is read, not copied
    stat = defaultdict(lambda: [0, 0, 0])
    for net, status, n in geo.execute("SELECT s.network_id, a.status, COUNT(*) FROM a_state a JOIN store_src s USING(store_id) GROUP BY 1, 2"):
        stat[net][status] += n
    reads = defaultdict(list)
    for net, r in geo.execute("SELECT network_id, reads_30d FROM stores_geo WHERE is_active = 1"):
        reads[net].append(r or 0)
    fsum = {}
    for net in TIER_A:
        st = [s for s in stores if s["net"] == nname(net)]
        fv = sorted(s["val"] for s in st if s["val"] is not None)
        rv = sorted(s["rel"] for s in st if s["rel"] is not None)
        t = stat[net]
        fsum[nname(net)] = {"stores": len(st), "stores_idx": len(fv), "reads_med": median(reads[net]) if reads[net] else None,
                            "never_read": sum(1 for x in reads[net] if x == 0), "pairs": sum(t),
                            "api": round(t[2] / sum(t), 3) if sum(t) else None, "confirmed": round(t[1] / sum(t), 3) if sum(t) else None,
                            "unconfirmed": round(t[0] / sum(t), 3) if sum(t) else None,
                            "med": round(median(fv), 1) if fv else None, "p5": round(pct(fv, .05), 1) if fv else None,
                            "p95": round(pct(fv, .95), 1) if fv else None,
                            "rel_p5": round(pct(rv, .05), 1) if rv else None, "rel_p95": round(pct(rv, .95), 1) if rv else None}
    # county geometry for the map (copied as is)
    shutil.copy(os.path.join(GEO, "romania-counties-simplified.geojson"), os.path.join(outdir, "judete.geojson"))
    jud = {}
    with open(os.path.join(GEO, "judete.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            jud[r["nume_ascii"]] = r["nume"]
    return {"networks": nets_ord, "levels": level, "b1": b1, "b2": b2, "b3": b3, "c1": c1, "c2": c2, "c3": c3j, "b4": b4,
            "trunc": tr, "tierA": fsum, "cheap_nets": sorted(n for n, v in level.items() if v <= CHEAP and n not in frozen), "cheap_max": CHEAP, "buckets": BKT, "geo_names": jud,
            "n_stores": sum(1 for s in stores if s["val"] is not None),
            "anchors": dict(zip(("n", "dense", "dense_stores"), geo.execute(
                "SELECT COUNT(*), SUM(pool > 50), SUM(CASE WHEN pool > 50 THEN covered END) FROM anchors").fetchone()))}


# ------------------------------------------------------------------ locality page (localitate.html)
LOC_MIN_COMMON = 0.5   # a locality basket needs this share of the items common to the ranked networks
def build_localities(db, geo, sg, outdir, last):
    """loc-index.json (one row per UAT with an active store) and loc/<county>.json (detail of each UAT).
    Method: docs/analytics-methods.md, section "Locality page"."""
    t0 = time.time()
    level, frozen = net_levels(outdir), frozen_nets(outdir)
    rel, ta = store_indices(db, geo)
    ll = {sid: (lat, lon) for sid, lat, lon in db.execute("SELECT store_id, lat, lon FROM stores_dim")}
    st = {}   # active consumer stores: sid -> (net short name, net id, uat)
    uat = {}  # uat -> (name, county, pop)
    for sid, v in sg.items():
        net, name, town, county, b, act, fmt, rural, pop, sent, pool, u = v
        if act and net and not nets.is_b2b(net):
            st[sid] = (nname(net), net, u)
            uat[u] = (town, county, pop)
    cfg = json.load(open(os.path.join(ROOT, "config", "baskets.json"), encoding="utf-8"))["baskets"]
    pids = sorted({p for b in cfg for it in b["items"] for p in it["product_ids"]})
    q = ",".join(map(str, pids))
    # rule A reference (as build_products): cross-network median of the regular network medians after rule B, latest week with data
    cells = defaultdict(list)
    for pid, net, d, p in db.execute(f"SELECT product_id, network_id, day, p_med_reg FROM net_day"
                                     f" WHERE p_med_reg IS NOT NULL AND product_id IN ({q})"):
        cells[(pid, d)].append(p)
    cm_last = {}  # pid -> cross-network median of the latest week
    for (pid, d), lst in sorted(cells.items(), key=lambda x: x[0][1]):
        cm = median(lst) if len(lst) >= 2 else None
        cm_last[pid] = median([p for p in lst if cm is None or BAND[0] * cm <= p <= BAND[1] * cm])
    # store prices: regular posting live on the last day; Tier-A only with a read state (a_state status >= 1)
    ast = {(p, s): k for p, s, k in geo.execute(f"SELECT product_id, store_id, status FROM a_state WHERE product_id IN ({q})")}
    lastp = {}
    for pid, sid, ed, pr, pm in db.execute(f"SELECT product_id, store_id, end_day, price, promo_flag FROM postings"
                                           f" WHERE product_id IN ({q}) ORDER BY product_id, store_id, start_day"):
        lastp[(pid, sid)] = (ed, pr, pm)
    sp = defaultdict(list)    # (uat, net id, pid) -> store prices
    allp = defaultdict(list)  # (net id, pid) -> store prices in the whole country (same rules)
    cnt = Counter()
    for (pid, sid), (ed, pr, pm) in lastp.items():
        if sid not in st or ed <= last - LIVE_DAYS:
            continue
        if pm:
            cnt["promo"] += 1
            continue
        _, net, u = st[sid]
        if net in TIER_A and ast.get((pid, sid), 0) < 1:
            cnt["tier_a_unread"] += 1
            continue
        c = cm_last.get(pid)
        if c and not (RULE_A[0] * c <= pr <= RULE_A[1] * c):
            cnt["rule_a"] += 1
            continue
        cnt["kept"] += 1
        sp[(u, net, pid)].append(pr)
        allp[(net, pid)].append(pr)
    upn = defaultdict(lambda: defaultdict(dict))  # uat -> net id -> pid -> median of the stores
    for (u, n, p), v in sp.items():
        upn[u][n][p] = median(v)
    natp = {k: median(v) for k, v in allp.items()}

    def nat_item(it, net):
        c = [natp[(net, p)] for p in it["product_ids"] if (net, p) in natp]
        return min(c) if c else None

    def basket(u, b):
        items = b["items"]
        per = {}
        for n, pp in upn[u].items():
            per[n] = {j: min(pp[p] for p in it["product_ids"] if p in pp)
                      for j, it in enumerate(items) if any(p in pp for p in it["product_ids"])}
        # ranking loop of build_baskets: networks with >= half of the items; drop the one with the fewest items
        cand = [n for n in per if len(per[n]) >= 0.5 * len(items) and nname(n) not in frozen]
        common = set()
        while cand:
            common = set.intersection(*[set(per[n]) for n in cand])
            if len(common) >= 0.6 * len(items) or len(cand) <= 3:
                break
            cand.remove(min(cand, key=lambda n: len(per[n])))
        # a frozen network is listed after the ranked ones (flag 1), on the common items, when it has all of them
        fz = [n for n in per if nname(n) in frozen and cand and common and common <= set(per[n])]
        out = {"id": b["id"], "t": len(items), "c": 0, "r": [],
               "u": sorted([nname(n), len(per[n])] for n in per if (n not in cand and n not in fz) or len(cand) < 2 or len(common) < LOC_MIN_COMMON * len(items))}
        if len(cand) < 2 or len(common) < LOC_MIN_COMMON * len(items):
            return out
        r = []
        for n in cand + fz:
            loc = sum(items[j]["qty_per_week"] * per[n][j] for j in common)
            nv = [nat_item(items[j], n) for j in common]
            natc = None if None in nv else sum(items[j]["qty_per_week"] * x for j, x in zip(common, nv))
            r.append([nname(n), round(loc, 2), r2(natc), len(per[n])] + ([1] if n in fz else []))
        out.update(c=len(common), r=sorted(r, key=lambda x: (len(x) > 4, x[1])))   # ranked first, frozen last
        return out

    # files
    keys = {v: k.lower().replace(" ", "-") for k, v in json.load(open(os.path.join(outdir, "geografie.json"), encoding="utf-8"))["geo_names"].items()}
    by_u = defaultdict(list)
    for sid, (n, nid, u) in st.items():
        by_u[u].append(sid)
    order = sorted(level)  # bit k of the mask = network order[k]
    rows, det = [], defaultdict(dict)
    stats = {b["id"]: [0, [], 0, 0] for b in cfg}  # rankable UATs, items_common, cells, Tier-A cells
    gaps = defaultdict(list)                      # (basket, network) -> local / national - 1
    tan = {nname(x) for x in TIER_A}
    for u, sids in by_u.items():
        name, county, pop = uat[u]
        present = sorted({st[s][0] for s in sids})
        stores = []
        for s in sids:
            n, nid, _ = st[s]
            ix = (ta if nid in TIER_A else rel).get(s)
            lat, lon = ll.get(s, (None, None))
            stores.append([sg[s][1] or "", n, sg[s][6] or "", round(ix[0], 1) if ix else None, ix[1] if ix else None,
                           None if lat is None else round(lat, 5), None if lon is None else round(lon, 5)])
        stores.sort(key=lambda x: (x[1], x[3] is None, x[3] or 0, x[0]))
        ch = min(((level[n], n) for n in present if n in level and n not in frozen), default=None)
        bks = [basket(u, b) for b in cfg]
        for bk in bks:
            if bk["r"]:
                z = stats[bk["id"]]
                z[0] += 1
                z[1].append(bk["c"])
                for net, loc, natc, *_ in bk["r"]:
                    z[2] += 1
                    z[3] += net in tan
                    if natc:
                        gaps[(bk["id"], net)].append(loc / natc - 1)
        det[keys.get(county, "x")][str(u)] = {"name": name, "county": county, "pop": pop,
                                              "cheap": [ch[1], ch[0]] if ch else None, "stores": stores, "baskets": bks}
        rows.append([u, name, county, pop, len(sids), sum(1 << k for k, n in enumerate(order) if n in present)])
    rows.sort(key=lambda r: -(r[3] or 0))
    ldir = os.path.join(outdir, "loc")
    if os.path.isdir(ldir):
        shutil.rmtree(ldir)
    os.makedirs(ldir)
    sizes = {k: write(ldir, f"{k}.json", v) for k, v in det.items()}
    isz = write(outdir, "loc-index.json", {"asof": day_str(last), "nets": order, "levels": level, "cheap_max": CHEAP,
                                           "files": {c: k for c, k in keys.items() if k in det},
                                           "baskets": [{"id": b["id"], "name": b["name_ro"], "t": len(b["items"])} for b in cfg],
                                           "rows": rows})
    log.info("localities: %d UATs, %d stores, index %.0f KB, %d county files (max %.0f KB, %s), %.1fs",
             len(rows), len(st), isz / 1024, len(sizes), max(sizes.values()) / 1024, max(sizes, key=sizes.get), time.time() - t0)
    log.debug("localities: store prices %s", dict(cnt))
    for k, (n, cs, c, a) in stats.items():
        log.debug("localities: basket %s: %d UATs with >= 2 ranked networks, median items_common %s, Tier-A share of UAT x network prices %.3f",
                  k, n, median(cs) if cs else None, a / c if c else 0)
    for (k, net), v in sorted(gaps.items()):
        av = sorted(abs(x) for x in v)
        log.debug("localities: gap %s %s%s: n=%d, median |local/national - 1| %.2f %%, p90 %.2f %%, max %.2f %%",
                  k, net, " (Tier-A)" if net in tan else "", len(v), 100 * median(av), 100 * pct(av, .9), 100 * av[-1])
    return len(rows)


# ------------------------------------------------------------------ store locations (locatii.html)
NEAR_KM = 15   # a rural store is "suburban" within this distance of a city >= 100k, a "village" store beyond it from every town >= 20k


def hav_km(a, b, c, d):
    p1, p2 = math.radians(a), math.radians(c)
    x = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(x))


def spearman(x, y):
    def ranks(v):
        o = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[o[j + 1]] == v[o[i]]:
                j += 1
            for k in range(i, j + 1):
                r[o[k]] = (i + j) / 2
            i = j + 1
        return r
    a, b = ranks(x), ranks(y)
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    num = sum((p - ma) * (q - mb) for p, q in zip(a, b))
    return num / math.sqrt(sum((p - ma) ** 2 for p in a) * sum((q - mb) ** 2 for q in b))


def dp_simplify(pts, tol):
    """Douglas-Peucker on [lon, lat] points (closed ring kept closed)."""
    if len(pts) < 4:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        (x1, y1), (x2, y2) = pts[i], pts[j]
        dx, dy = x2 - x1, y2 - y1
        nrm = math.hypot(dx, dy)
        best, k = -1.0, None
        for m in range(i + 1, j):
            x0, y0 = pts[m]
            d = abs(dy * x0 - dx * y0 + x2 * y1 - y2 * x1) / nrm if nrm else math.hypot(x0 - x1, y0 - y1)
            if d > best:
                best, k = d, m
        if k is not None and best > tol:
            keep[k] = True
            stack += [(i, k), (k, j)]
    return [p for p, f in zip(pts, keep) if f]


def bucharest_geojson(outdir, tol=0.002):
    """bucuresti.geojson: the six București sectors and the Ilfov UATs from the LAU file, simplified: Douglas-Peucker 0.002° and 3 decimals (about 100–200 m, below one pixel of the inset)."""
    g = json.load(open(os.path.join(GEO, "ro_admin_lau_simplified_polygon.geojson"), encoding="utf-8"))
    feats = []
    for f in g["features"]:
        p = f["properties"]
        if p.get("countyMn") not in ("B", "IF"):
            continue
        geo = f["geometry"]
        polys = [geo["coordinates"]] if geo["type"] == "Polygon" else geo["coordinates"]
        polys = [[[[round(x, 3), round(y, 3)] for x, y in dp_simplify(r, tol)] for r in poly] for poly in polys]
        feats.append({"type": "Feature", "properties": {"name": p["name"].replace("București ", ""), "siruta": p["natCode"],
                                                        "kind": "sector" if p["countyMn"] == "B" else "uat"},
                      "geometry": {"type": "MultiPolygon", "coordinates": polys}})
    return write(outdir, "bucuresti.geojson", {"type": "FeatureCollection", "features": feats})


def build_locations(db, geo, sg, outdir, last):
    """locatii.json (store map and location patterns of each network) and bucuresti.geojson.
    Method: docs/analytics-methods.md, section "Store locations page". Findings: docs/analytics-location-findings.md."""
    import csv
    t0 = time.time()
    ll = {sid: (lat, lon) for sid, lat, lon in db.execute("SELECT store_id, lat, lon FROM stores_dim")}
    S = []   # active consumer stores with coordinates
    for sid, v in sg.items():
        net, name, town, county, b, act, fmt, rural, pop, sent, pool, u = v
        if act and net and not nets.is_b2b(net) and ll.get(sid, (None,))[0] is not None:
            S.append(dict(id=sid, net=nname(net), county=county, b=b, rural=bool(rural), pop=pop, uat=u, town=town,
                          lat=ll[sid][0], lon=ll[sid][1]))
    order = sorted({s["net"] for s in S})
    try:
        stale = json.load(open(os.path.join(outdir, "meta.json"), encoding="utf-8")).get("frozen") or []
    except OSError:
        stale = []
    U = {}
    with open(os.path.join(GEO, "uat-populatie.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            U[int(r["siruta"])] = dict(name=r["nume"], county=r["judet"], tip=r["tip"], pop=int(r["populatie"]))
    with open(os.path.join(GEO, "uat-coords.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            k = int(r["siruta"])
            if k in U and r["lat"]:
                U[k]["lat"], U[k]["lon"] = float(r["lat"]), float(r["lon"])
    POP = sum(u["pop"] for u in U.values())
    cpop, curb = Counter(), Counter()
    for u in U.values():
        cpop[u["county"]] += u["pop"]
        curb[u["county"]] += u["pop"] if u["tip"] == "oras" else 0
    by = defaultdict(list)
    for s in S:
        by[s["net"]].append(s)

    # town size and villages
    big = [u for u in U.values() if u["pop"] >= 100000 and "lat" in u]
    towns = [u for u in U.values() if u["pop"] >= 20000 and "lat" in u]
    near = lambda s, L: min(hav_km(s["lat"], s["lon"], u["lat"], u["lon"]) for u in L)
    size = {}
    for n in order:
        L = by[n]
        ps = sorted(s["pop"] for s in L)
        c = Counter(s["b"] for s in L)
        mn = min(L, key=lambda s: s["pop"])
        R = [s for s in L if s["rural"]]
        d20 = [near(s, towns) for s in R]
        size[n] = {"n": len(L), "b": [c[b] for b in BKT], "rural": len(R), "u20": sum(p < 20000 for p in ps),
                   "q": [round(pct(ps, .25)), round(pct(ps, .5)), round(pct(ps, .75))], "min": [mn["town"], mn["county"], mn["pop"]],
                   "sub": sum(near(s, big) <= NEAR_KM for s in R), "vil": sum(d > NEAR_KM for d in d20),
                   "km20": round(median(d20), 1) if d20 else None}
    # presence per UAT: alone, ladder, reach
    un = defaultdict(set)
    for s in S:
        un[s["uat"]].add(s["net"])
    ln = {n: {u for u in un if n in un[u]} for n in order}
    lord = sorted(order, key=lambda n: (n in stale, -len(ln[n])))
    ladder = {"nets": lord, "n": [len(ln[a]) for a in lord],
              "m": [[round(len(ln[a] & ln[b]) / len(ln[a]), 3) for b in lord] for a in lord],
              "alone": {n: sum(1 for u in ln[n] if len(un[u]) == 1) for n in order},
              "k": sorted(Counter(len(v) for v in un.values()).items())}
    reach = {}
    for n in order:
        p = sum(U[u]["pop"] for u in ln[n])
        reach[n] = [len(by[n]), len(ln[n]), len({s["county"] for s in by[n]}), p, round(p / POP, 5)]
    pany = sum(U[u]["pop"] for u in un)
    # big cities and spacing in București
    cities = []
    for u in sorted({s["uat"] for s in S if (s["pop"] or 0) >= 100000}, key=lambda u: -U[u]["pop"]):
        c = Counter(s["net"] for s in S if s["uat"] == u)
        k = sum(c.values())
        cities.append([U[u]["name"], U[u]["pop"], k, round(1e4 * k / U[u]["pop"], 2), dict(c)])
    buc = [s for s in S if s["county"] == "București"]
    pool = [t for t in S if abs(t["lat"] - 44.43) < 0.5 and abs(t["lon"] - 26.1) < 0.6]
    spacing = {}
    for n in order:
        G = [s for s in buc if s["net"] == n]
        sd, od = [], []
        for s in G:
            cand = [t for t in pool if t["id"] != s["id"] and abs(t["lat"] - s["lat"]) < 0.15 and abs(t["lon"] - s["lon"]) < 0.2]
            a = [hav_km(s["lat"], s["lon"], t["lat"], t["lon"]) for t in cand if t["net"] == n]
            o = [hav_km(s["lat"], s["lon"], t["lat"], t["lon"]) for t in cand if t["net"] != n]
            if a:
                sd.append(1000 * min(a))
            if o:
                od.append(1000 * min(o))
        if len(sd) >= 3:
            sd.sort()
            od.sort()
            spacing[n] = [len(G), round(median(sd)), round(pct(sd, .25)), round(pct(sd, .75)), round(median(od))]
    # wages (county level, n = 42)
    ins = json.load(open(os.path.join(ROOT, "config", "ins_county_2024.json"), encoding="utf-8"))
    cst = Counter(s["county"] for s in S)
    cs = sorted(cpop)
    missing = set(cs) ^ set(ins["wage"])
    if missing:
        log.warning("locations: county names differ between uat-populatie.csv and ins_county_2024.json: %s", missing)
    cs = [c for c in cs if c in ins["wage"]]
    dens = [1e5 * cst[c] / cpop[c] for c in cs]
    W = [ins["wage"][c] for c in cs]
    URB = [curb[c] / cpop[c] for c in cs]
    rw, ru, rwu = spearman(dens, W), spearman(dens, URB), spearman(W, URB)
    part = (rw - ru * rwu) / math.sqrt((1 - ru ** 2) * (1 - rwu ** 2))
    ix = [i for i, c in enumerate(cs) if c not in ("București", "Ilfov")]
    rw40 = spearman([dens[i] for i in ix], [W[i] for i in ix])
    wage = {"rows": [[c, cpop[c], cst[c], ins["wage"][c], round(URB[i], 3)] for i, c in enumerate(cs)],
            "rho": round(rw, 2), "rho_urban": round(part, 2), "rho_40": round(rw40, 2), "src": ins["_source"]["wage"]}

    mask = {n: 1 << i for i, n in enumerate(order)}
    out = {"asof": day_str(last), "nets": order, "stale": stale, "buckets": BKT, "near_km": NEAR_KM,
           "n_stores": len(S), "n_loc": len(un), "n_bif": sum(s["county"] in ("București", "Ilfov") for s in S), "pop": POP, "pop_any": pany, "n_counties": len(cpop),
           "pts": [[round(s["lat"], 4), round(s["lon"], 4), order.index(s["net"])] for s in sorted(S, key=lambda s: s["id"])],
           "umask": sorted(sum(mask[n] for n in v) for v in un.values()),
           "size": size, "ladder": ladder, "reach": reach, "cities": cities, "spacing": spacing, "wage": wage}
    sz = write(outdir, "locatii.json", out)
    gsz = bucharest_geojson(outdir)
    # the findings numbers (docs/analytics-location-findings.md), for the check at each run
    log.debug("locations: stores %d, localities %d, population %d", len(S), len(un), POP)
    for n in order:
        z = size[n]
        log.debug("locations: %-9s n=%4d under 20k %.1f %%  rural %d  village %d  suburban %d  reach %.1f %%  localities %d  alone %d",
                  n, z["n"], 100 * z["u20"] / z["n"], z["rural"], z["vil"], z["sub"], 100 * reach[n][4], reach[n][1], ladder["alone"][n])
    log.debug("locations: none of the networks %.1f %% of the population; one-network localities %s",
              100 - 100 * pany / POP, dict(ladder["k"]).get(1))
    log.debug("locations: București Mega %s; spacing (n, median same m, q1, q3, median other m) %s",
              next((c[4].get("Mega") for c in cities if c[0] == "București"), None), spacing)
    log.debug("locations: rho wage %+.2f, partial (urban fixed) %+.2f, without B and IF %+.2f", rw, part, rw40)
    try:   # reach must agree with geografie.json c3 (net_share x bucket population) to 0.1 point
        c3 = json.load(open(os.path.join(outdir, "geografie.json"), encoding="utf-8"))["c3"]
        for n in order:
            d = abs(sum(c3[b]["pop"] * c3[b]["net_share"].get(n, 0) for b in BKT) / POP - reach[n][4])
            if d > 0.001:
                log.warning("locations: reach of %s differs from geografie.json c3 by %.2f points", n, 100 * d)
    except (OSError, KeyError) as e:
        log.debug("locations: no c3 check (%s)", e)
    log.info("locations: %d stores, locatii.json %.0f KB, bucuresti.geojson %.0f KB, %.1fs", len(S), sz / 1024, gsz / 1024, time.time() - t0)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=os.path.join(ROOT, "data", "analytics.db"))
    ap.add_argument("--geo", default=os.path.join(ROOT, "data", "analytics-geo.db"))
    ap.add_argument("--out", default=os.path.join(HERE, "site", "data"))
    ap.add_argument("--limit-products", type=int, help="write product files for N evenly spaced panel products only")
    ap.add_argument("--only-loc", action="store_true", help="write only the locality files (needs retele.json and geografie.json)")
    ap.add_argument("--only-locations", action="store_true", help="write only locatii.json and bucuresti.geojson (needs meta.json and geografie.json)")
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if a.debug else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    T = time.time()
    if not (a.only_loc or a.only_locations):   # the locality and location files read only stores; these switches open the DBs read-only
        scope.ensure_food_only(a.db)
    db = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    scope.use_fixed_categ(db)
    geo = sqlite3.connect(f"file:{a.geo}?mode=ro", uri=True)
    load_cats(db)
    last = db.execute("SELECT MAX(end_day) FROM postings").fetchone()[0] - 1
    sg = {}
    for r in geo.execute("SELECT store_id, network_id, name, uat_name, county, bucket, is_active, fmt, rural, pop,"
                         " reads_30d, pool, uat_id, n_api_30d FROM stores_geo"):
        sg[r[0]] = r[1:13]
    wf = {r[0] for r in geo.execute("SELECT store_id FROM stores_geo WHERE n_api_30d > 0 AND is_active = 1")}
    if a.only_loc:
        build_localities(db, geo, sg, a.out, last)
        return
    if a.only_locations:
        build_locations(db, geo, sg, a.out, last)
        return
    P = build_products(db, a.out, sg, wf, a.limit_products, last, frozen_nets(a.out))
    nshards = write_search(a.out, P)
    write(a.out, "produse.json", {"weeks": [day_str(d) for d in P["weeks"]], "asof": day_str(last), "shards": nshards,
                                  "n": len(P["search"]), "savings": build_savings(P, db),
                                  "tier_a": [nname(n) for n in TIER_A]})
    t = time.time()
    write(a.out, "disponibilitate.json", build_avail(db, geo, P, sg, wf, last))
    log.info("availability %.0fs", time.time() - t)
    write(a.out, "geografie.json", build_geo_json(db, geo, sg, a.out, P))
    build_localities(db, geo, sg, a.out, last)
    build_locations(db, geo, sg, a.out, last)
    total = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(a.out) for f in fs)
    log.info("site/data total %.1f MB; done in %.0fs", total / 1e6, time.time() - T)


if __name__ == "__main__":
    main()
