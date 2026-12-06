#!/usr/bin/env python3
"""Level 3 JSON for analytics/site/: unit prices (search + product files), "Merită acum?" verdicts, promotions,
explorer shards, brands, popular products. Run after build_json_l2.py and build_l3.py.

It rewrites the search shards and the p/<id>.json files in place (adds keys), so it is idempotent.
Method: docs/analytics-methods.md, section "Level 3". Only stdlib.
"""
import argparse
import glob
import json
import logging
import math
import os
import sqlite3
import sys
import time
from collections import defaultdict, Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from build_json import load_cats, clabel, median, nname, day_str  # noqa: E402
from build_json_l2 import write, r2, MAX_FILE  # noqa: E402
from build_geo import TIER_A  # noqa: E402
import networks as nets  # noqa: E402

log = logging.getLogger("l3json")
GOOD, DEAR = 0.95, 1.05      # "Merită acum?": now / 90-day median
MIN_WEEKS = 7                # no verdict with fewer weeks of history
HIST, RECENT_W = 13, 4       # 90 days = 13 weeks; 30 days = 4 weeks
VERIFY = 0.60                # a drop deeper than this goes to the "de verificat" list
TOP_PROMO = 1200             # per network, by saving in lei
BASE_CODE = {"kg": "kg", "l": "l", "buc": "buc"}


def unit_of(a):
    """products_attr row -> (qty, base) when the pack size is trustworthy (high or medium), else None."""
    return (a["qty"], a["unit_base"]) if a and a["qty"] and a["confidence"] in ("high", "medium") else None


def load_attr(db):
    db.row_factory = sqlite3.Row
    out = {r["product_id"]: dict(r) for r in db.execute("SELECT * FROM products_attr")}
    db.row_factory = None
    return out


# ------------------------------------------------------------------ phase 1+2: product files and search shards
def verdict(a_series, now_idx):
    """Weekly all-price medians of one network -> (level, now, min30, med90, n_weeks) or None."""
    now = a_series[now_idx]
    if now is None:
        return None
    hist = [v for v in a_series[max(0, now_idx - HIST):now_idx] if v is not None]
    if len(hist) < MIN_WEEKS:
        return None
    last4 = [v for v in a_series[max(0, now_idx - RECENT_W):now_idx] if v is not None]
    med90 = median(hist)
    lvl = "bun" if now <= GOOD * med90 else "scump" if now >= DEAR * med90 else "obisnuit"
    return [lvl, r2(now), r2(min(last4)) if last4 else None, r2(med90), len(hist)]


def augment_products(outdir, attr, limit):
    files = sorted(glob.glob(os.path.join(outdir, "p", "*.json")))
    if limit:
        files = files[:limit]
    cnt = Counter()
    for f in files:
        with open(f, encoding="utf-8") as fh:
            p = json.load(fh)
        a = attr.get(p["id"])
        u = unit_of(a)
        p["u"] = [a["qty"], a["unit_base"], a["n_pack"], a["confidence"]] if u else None
        p["amb"] = int(bool(a and a["pack_ambiguous"]))
        p["pl"] = a["pl_group"] if a else None
        p["brand"] = a["brand"] if a else None
        s = p["s"]
        W = len(next(iter(s.values()))["a"]) if s else 0
        v = {}
        for net, q in s.items():
            idx = next((i for i in range(W - 1, W - 3, -1) if q["a"][i] is not None), None)   # now = last week, or the one before
            if idx is None:
                continue
            r = verdict(q["a"], idx)
            if r is None:
                cnt["no_verdict"] += 1
                continue
            oth = [(o["r"][idx], n2) for n2, o in s.items() if n2 != net and o["r"][idx] is not None]
            if oth:
                m = min(oth)
                r += [r2(m[0]), m[1]]
            v[net] = r
            cnt[r[0]] += 1
        p["v"] = v
        with open(f, "w", encoding="utf-8") as fh:
            json.dump(p, fh, ensure_ascii=False, separators=(",", ":"))
    log.info("product files: %d, verdicts %s", len(files), dict(cnt))


def rewrite_search(outdir, attr):
    rows = []
    for f in sorted(glob.glob(os.path.join(outdir, "search-*.json")), key=lambda x: int(x.split("-")[-1][:-5])):
        with open(f, encoding="utf-8") as fh:
            rows += json.load(fh)
        os.remove(f)
    out = []
    for r in rows:
        r = r[:5]
        u = unit_of(attr.get(r[0]))
        up = r2(r[4] / u[0]) if u and r[4] else None
        out.append(r + [up, u[1] if u else None, int(bool(attr.get(r[0]) and attr[r[0]]["pack_ambiguous"]))])
    k = 6
    while True:
        size = math.ceil(len(out) / k)
        parts = [out[i:i + size] for i in range(0, len(out), size)]
        mx = max(len(json.dumps(p, ensure_ascii=False, separators=(",", ":")).encode()) for p in parts)
        if mx < MAX_FILE or k > 40:
            break
        k += 1
    for i, p in enumerate(parts):
        write(outdir, f"search-{i}.json", p)
    pj = os.path.join(outdir, "produse.json")
    P = json.load(open(pj, encoding="utf-8"))
    P["shards"] = len(parts)
    write(outdir, "produse.json", P)
    log.info("search: %d rows in %d shards (max %.0f KB)", len(out), len(parts), mx / 1024)

# ------------------------------------------------------------------ phase 2: meta, promotions
def step_meta(db, outdir, attr):
    pj = os.path.join(outdir, "meta.json")
    m = json.load(open(pj, encoding="utf-8"))
    cons = [r[0] for r in db.execute("SELECT DISTINCT network_id FROM stores_dim") if r[0] and not nets.is_b2b(r[0])]
    m["n_stores"] = db.execute("SELECT COUNT(*) FROM stores_dim WHERE is_active=1 AND network_id NOT IN ('SELGROS')").fetchone()[0]
    m["n_networks"] = len(cons)
    m["n_products"] = db.execute("SELECT COUNT(DISTINCT product_id) FROM prod_now").fetchone()[0]
    m["n_panel"] = db.execute("SELECT COUNT(DISTINCT product_id) FROM net_day").fetchone()[0]
    write(outdir, "meta.json", m)
    log.info("meta: %s", {k: m[k] for k in ("n_stores", "n_networks", "n_products", "n_panel")})


def step_promo(db, outdir, attr):
    last = int(db.execute("SELECT value FROM build_meta WHERE key='l3_last_day'").fetchone()[0])
    names = {r[0]: (r[1], r[2]) for r in db.execute("SELECT product_id, name, categ_id FROM products_dim")}
    reg = defaultdict(dict)   # pid -> {net: regular live median}
    for pid, net, preg in db.execute("SELECT product_id, network_id, p_reg FROM prod_now WHERE p_reg IS NOT NULL"):
        reg[pid][net] = preg
    by_net = defaultdict(list)
    verify = []
    cnt = Counter()
    for pid, net, price, base, n, flagged, hist_ok in db.execute("SELECT product_id, network_id, price, base, n_stores, flagged, hist_ok FROM promo_cand"):
        if nets.is_b2b(net):
            continue
        cnt["cand"] += 1
        a = attr.get(pid, {})
        if price > (1 - 0.10) * base:
            continue
        cnt["drop10"] += 1
        if not hist_ok:
            cnt["short_history"] += 1
            continue
        if a.get("pack_ambiguous"):
            cnt["ambiguous"] += 1
            continue
        others = [v for n2, v in reg[pid].items() if n2 != net]
        cheapest = None if not others else int(price <= min(others))
        u = unit_of(a)
        depth = 1 - price / base
        nm, cid = names.get(pid, (None, None))
        row = [pid, nm, clabel(cid), nname(net), r2(price), r2(base), r2(base - price), round(100 * depth, 1), n, flagged, cheapest,
               int(net in TIER_A), r2(price / u[0]) if u else None, u[1] if u else None]
        (verify if depth > VERIFY else by_net[nname(net)]).append(row)
        cnt["verify" if depth > VERIFY else "main"] += 1
    shown = {}
    for net, rows in by_net.items():
        rows.sort(key=lambda r: -r[6])
        shown[net] = [len(rows), min(len(rows), TOP_PROMO)]
        write(outdir, "promotii-" + net.lower() + ".json", rows[:TOP_PROMO])
    verify.sort(key=lambda r: -r[6])
    write(outdir, "promotii-verificat.json", verify[:600])
    write(outdir, "promotii.json", {"asof": day_str(last), "networks": shown, "n_verify": len(verify), "counts": dict(cnt),
                                    "top_per_network": TOP_PROMO})
    log.info("promotions: %s; per network %s", dict(cnt), shown)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=os.path.join(ROOT, "data", "analytics.db"))
    ap.add_argument("--out", default=os.path.join(HERE, "site", "data"))
    ap.add_argument("--only", help="comma list of steps: products,search,promo,explorer,popular,off,meta (default all)")
    ap.add_argument("--limit-products", type=int)
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if a.debug else logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    steps = set(a.only.split(",")) if a.only else {"products", "search", "promo", "explorer", "popular", "off", "meta"}
    db = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    load_cats(db)
    attr = load_attr(db)
    t = time.time()
    if "products" in steps:
        augment_products(a.out, attr, a.limit_products)
    if "search" in steps:
        rewrite_search(a.out, attr)
    for name in ("promo", "explorer", "popular", "off", "meta"):
        if name in steps and name in STEPS:
            STEPS[name](db, a.out, attr)
    log.info("done in %.0fs", time.time() - t)


STEPS = {"meta": step_meta, "promo": step_promo}

if __name__ == "__main__":
    main()
