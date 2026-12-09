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
from build_json_l2 import write, r2, MAX_FILE, frozen_nets  # noqa: E402
from build_geo import TIER_A  # noqa: E402
import networks as nets  # noqa: E402
import scope  # noqa: E402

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
    frozen = frozen_nets(outdir)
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
            oth = [(o["r"][idx], n2) for n2, o in s.items() if n2 != net and n2 not in frozen and o["r"][idx] is not None]   # a frozen network is never the cheapest other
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
    m["n_categ_fixed"] = db.execute("SELECT COUNT(*) FROM products_attr WHERE categ_fixed IS NOT NULL").fetchone()[0] if db.execute("SELECT 1 FROM pragma_table_info('products_attr') WHERE name='categ_fixed'").fetchone() else 0
    write(outdir, "meta.json", m)
    log.info("meta: %s", {k: m[k] for k in ("n_stores", "n_networks", "n_products", "n_panel")})


def step_promo(db, outdir, attr):
    last = int(db.execute("SELECT value FROM build_meta WHERE key='l3_last_day'").fetchone()[0])
    names = {r[0]: (r[1], r[2]) for r in db.execute("SELECT product_id, name, categ_id FROM pdim_fix")}
    frozen = frozen_nets(outdir)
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
        others = [v for n2, v in reg[pid].items() if n2 != net and nname(n2) not in frozen]
        cheapest = None if not others or nname(net) in frozen else int(price <= min(others))   # a frozen network never gets "cel mai mic preț"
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

# ------------------------------------------------------------------ phase 3: explorer, brands, popular products
NETS_ORDER = ["Auchan", "Carrefour", "Cora", "Kaufland", "Lidl", "Mega", "Penny", "Profi", "Supeco"]   # bit order in the explorer
PL_OF = {"Kaufland": "Kaufland", "Carrefour": "Carrefour+Cora", "Cora": "Carrefour+Cora", "Mega": "Mega", "Profi": "Profi",
         "Lidl": "Lidl", "Auchan": "Auchan", "Penny": "Penny"}


def top_cat(db):
    par = {c: p for c, p in db.execute("SELECT categ_id, parent_id FROM categories_dim")}
    nm = {c: n for c, n in db.execute("SELECT categ_id, name FROM categories_dim")}
    def top(c):
        while par.get(c, 1) != 1 and c in par:
            c = par[c]
        return c
    return top, nm


def load_products(db, attr):
    """pid -> dict(name, cid, top, nn, ns, nets{net: (n_live, n_promo, p_reg, p_promo)}); consumer networks only."""
    top, nm = top_cat(db)
    P = {}
    for pid, name, cid in db.execute("SELECT product_id, name, categ_id FROM pdim_fix"):
        P[pid] = {"name": name, "cid": cid, "top": top(cid), "nets": {}}
    for pid, net, nl, npr, preg, ppro in db.execute("SELECT product_id, network_id, n_live, n_promo, p_reg, p_promo FROM prod_now"):
        if pid in P and not nets.is_b2b(net):
            P[pid]["nets"][nname(net)] = (nl, npr, preg, ppro)
    return {k: v for k, v in P.items() if v["nets"]}, nm


def step_explorer(db, outdir, attr):
    frozen = frozen_nets(outdir)
    P, nm = load_products(db, attr)
    real = set(r[0] for r in db.execute("SELECT product_id FROM promo_cand WHERE price <= 0.9 * base AND hist_ok = 1"))
    shards = defaultdict(list)
    for pid, p in P.items():
        a = attr.get(pid, {})
        u = unit_of(a)
        regs = [v[2] for v in p["nets"].values() if v[2] is not None]
        regs_live = [v[2] for n, v in p["nets"].items() if v[2] is not None and n not in frozen]   # price gap: without a frozen network
        price = median(regs) if regs else median([v[3] for v in p["nets"].values()])
        mask = sum(1 << NETS_ORDER.index(n) for n in p["nets"] if n in NETS_ORDER)
        gap = round(100 * (max(regs_live) / min(regs_live) - 1)) if len(regs_live) >= 2 and not a.get("pack_ambiguous") else None
        fl = (1 if a.get("private_label") else 0) | (2 if pid in real else 0) | (4 if a.get("pack_ambiguous") else 0)
        shards[p["top"]].append([pid, p["name"], a.get("brand"), fl, r2(price), r2(price / u[0]) if u else None, u[1] if u else None,
                                 round(u[0], 3) if u else None, len(p["nets"]), sum(v[0] for v in p["nets"].values()), mask, gap, clabel(p["cid"])])
    for f in glob.glob(os.path.join(outdir, "ex-*.json")):
        os.remove(f)
    man = []
    for tc, rows in sorted(shards.items(), key=lambda x: -len(x[1])):
        rows.sort(key=lambda r: (-r[8], -r[9]))
        files, i, k = [], 0, 0
        while i < len(rows):
            n = 1500
            while True:
                chunk = rows[i:i + n]
                sz = len(json.dumps(chunk, ensure_ascii=False, separators=(",", ":")).encode())
                if sz < MAX_FILE * 0.95 or n <= 100:
                    break
                n = int(n * 0.8)
            fn = f"ex-{tc}-{k}.json"
            write(outdir, fn, chunk)
            files.append(fn)
            i += len(chunk)
            k += 1
        man.append({"id": tc, "name": (nm.get(tc) or str(tc)).capitalize(), "n": len(rows), "files": files})
    write(outdir, "explorator.json", {"nets": NETS_ORDER, "cats": man, "n": sum(len(v) for v in shards.values()), "asof": day_str(int(db.execute("SELECT value FROM build_meta WHERE key='l3_last_day'").fetchone()[0]))})
    log.info("explorer: %d products, %d shards, %d top categories", sum(len(v) for v in shards.values()), sum(len(m["files"]) for m in man), len(man))


def step_brands(db, outdir, attr):
    P, nm = load_products(db, attr)
    # 1. price level of a brand per network: same product, current regular prices, ratio to the cross-network median
    byb = defaultdict(lambda: defaultdict(list))
    cnt = Counter()
    for pid, p in P.items():
        a = attr.get(pid, {})
        if not a.get("brand") or a.get("pack_ambiguous") or a.get("private_label"):
            continue
        reg = {n: v[2] for n, v in p["nets"].items() if v[2] is not None}
        if len(reg) < 2:
            continue
        cm = median(list(reg.values()))
        cnt[a["brand"]] += 1
        for n, v in reg.items():
            if 0.5 <= v / cm <= 2.0:
                byb[a["brand"]][n].append(math.log(v / cm))
    brands = []
    for b, c in cnt.most_common(40):
        lv = {n: [round(100 * math.exp(sum(x) / len(x)), 1), len(x)] for n, x in byb[b].items() if len(x) >= 5}
        brands.append({"brand": b, "n": c, "lv": lv})
    # 2. own private-label share per network
    live, own = Counter(), Counter()
    for pid, p in P.items():
        a = attr.get(pid, {})
        for n in p["nets"]:
            live[n] += 1
            own[n] += int(bool(a.get("private_label")) and a.get("pl_group") == PL_OF.get(n))
    plshare = {n: [own[n], live[n]] for n in NETS_ORDER if live[n]}
    # 3. private label against brands, same leaf category, median unit price (kg or l), trusted pack sizes only
    cats = defaultdict(lambda: {True: [], False: []})
    for pid, p in P.items():
        a = attr.get(pid, {})
        u = unit_of(a)
        if not u or u[1] == "buc" or a.get("pack_ambiguous"):
            continue
        regs = [v[2] for v in p["nets"].values() if v[2] is not None]
        if regs:
            cats[(p["cid"], u[1])][bool(a.get("private_label"))].append(median(regs) / u[0])
    plc = []
    for (cid, base), d in cats.items():
        if len(d[True]) >= 15 and len(d[False]) >= 15:
            a_, b_ = median(d[True]), median(d[False])
            plc.append({"cat": clabel(cid), "base": base, "pl": [r2(a_), len(d[True])], "br": [r2(b_), len(d[False])], "ratio": round(100 * a_ / b_)})
    plc.sort(key=lambda x: -(x["pl"][1] + x["br"][1]))
    write(outdir, "marci.json", {"brands": brands, "pl_share": plshare, "pl_cats": plc[:25], "nets": NETS_ORDER,
                                 "no_brand": ["Auchan", "Penny"], "asof": day_str(int(db.execute("SELECT value FROM build_meta WHERE key='l3_last_day'").fetchone()[0]))})
    log.info("brands: %d brands, %d pl categories, pl share %s", len(brands), len(plc), {n: round(v[0] / v[1], 3) for n, v in plshare.items()})


import re
# everyday categories: (key, label, base unit, name regex that must match, name regex that must not match, category-name filter)
EVERY = [
    ("oua", "Ouă (lei/ou)", "buc", r"\bou[aă]\b", r"cioc|paste|taitei|vopsea|prepel|dulce|sos|alba|liofiliz|faina|lichid|praf|glazura|decor|jucarie|surpriz", None),
    ("lapte", "Lapte (lei/l)", "l", r"^lapte\b|\blapte (uht|proasp|de vaca|integral|semidegresat|degresat|1|2|3)", r"condens|praf|batut|orez|cocos|migdale|ovaz|soia|bebelus|formula|crema|iaurt|cu |sos", None),
    ("paine", "Pâine (lei/kg)", "kg", r"\bpaine\b|\bfranzel", r"cu |pesmet|mix|faina|uscata|snack|crut|prajit|toast|aluat|pizza|ghimbir|sandwich|burger|hot|gem|unt|piper|taiat", None),
    ("cafea", "Cafea (lei/kg)", "kg", r"\bcafea\b|\bcafe\b", r"iaurt|muller|zmeura|lapte|prajitura|tiramisu|nuga|gust|capsul|instant|3in1|2in1|bautura|inghet|cu |racita|tort|bomboane|ciocolata|crema|biscuit|bauturi|sirop|filtru|pad|dolce|cappucc|latte|espresso machine", None),
    ("bere", "Bere (lei/l)", "l", r".", r"fara alcool|0[.,]0|malt", "BERE"),
    ("ulei", "Ulei de floarea-soarelui (lei/l)", "l", r"(?=.*\bulei\b)(?=.*(floarea|soarelui|rafinat))", r"ton|sardin|ansoa|motor|parfum|corp|par\b|bronz|esential|aroma|hidrat|crema|sampon|masline verzi|masline negre|cocos|uleiul|in ulei|cu ulei|fidea|rapita bio|spray|salata|sos|piele|de peste|cod|ficat|lemn|masaj|ricin|argan", None),
    ("zahar", "Zahăr (lei/kg)", "kg", r"\bzahar\b", r"fara|0%|sirop|bomboane|jeleu|cu |gum|inghet|ciocolata|biscuit|suc|bautura|vanilat|stevia|indulcitor|gem|dulceata|fructe|dr\.?oetker|aroma|sos|cereale|musli", None),
    ("faina", "Făină (lei/kg)", "kg", r"\bfaina\b", r"crema|biscuiti|paste|prajitura|pesti|pui|mix|pizza|cu |fara gluten|bere|aluat|panificatie|bebelus|cereale|gem|sos|migdale|cocos|nuca|alune", None),
    ("orez", "Orez (lei/kg)", "kg", r"\borez\b", r"lapte|crispy|cereale|cu |si |sos|vafe|rondele|prajitura|bautura|budinca|snack|chips|taitei|fidea|salata|gata|fiert|expres|plic|ulei|faina|paste|biscuiti|batoane|glut|napolitane|wafer|bere|soufflé|fulgi|pufos|crisp|inflat|bebelus|sushi rolls|fierbere|10 min|sac", None),
    ("unt", "Unt (lei/kg)", "kg", r"\bunt\b", r"arahide|alune|migdale|cocos|ciocolata|cacao|aluat|fistic|shea|corp|buze|cu |cantaloup|seu|cafea|biscuit|mere|fasole|pateu|tort|porc|ceafa|bisc", None),
    ("branza", "Brânză (lei/kg)", "kg", r".", r"^$", "BRANZETURI"),
    ("iaurt", "Iaurt (lei/kg)", "kg", r".", r"^$", "IAURTURI"),
    ("apa", "Apă plată (lei/l)", "l", r".", r"^$", "APA PLATA"),
    ("pui", "Carne de pasăre (lei/kg)", "kg", r".", r"^$", "PASARE"),
    ("cartofi", "Cartofi (lei/kg)", "kg", r"^cartofi\b|\bcartofi (albi|rosii|noi|spalati|de |aurii|galbeni|vrac|import|ro)", r"chips|crisp|prajit|piure|congel|snack|pufuleti|fulgi|taitei|cu |mix|wedges|rondele|bagheta|crochete|galuste|sote|mici|gata|aperitiv|gatit|crud pas", None),
]


def step_popular(db, outdir, attr):
    P, nm = load_products(db, attr)
    cn = {c: n for c, n in db.execute("SELECT categ_id, name FROM categories_dim")}
    out = {"cats": [], "rows": {}}
    for key, label, base, inc, exc, catf in EVERY:
        inc_re, exc_re = re.compile(inc, re.I), re.compile(exc, re.I)
        per = defaultdict(list)     # net -> [(unit price, pid)]
        seen = set()
        for pid, p in P.items():
            a = attr.get(pid, {})
            u = unit_of(a)
            if not u or u[1] != base or a.get("pack_ambiguous") or (catf and cn.get(p["cid"]) != catf):
                continue
            if catf is None and (not inc_re.search(p["name"] or "") or exc_re.search(p["name"] or "")):
                continue
            if catf and exc_re.search(p["name"] or "") and exc != r"^$":
                continue
            if base == "buc" and u[0] < 4:
                continue
            seen.add(pid)
            for n, v in p["nets"].items():
                pr = v[2] if v[2] is not None else v[3]
                per[n].append((pr / u[0], pid))
        rows = {}
        from build_json import pct
        allm = median([x for lst in per.values() for x, _ in lst]) if per else 0
        for n, lst in per.items():
            if len(lst) < 5:
                continue
            xs = sorted(x for x, _ in lst)
            lo = min([t for t in lst if t[0] >= 0.4 * allm] or lst)      # the cheapest product, without likely size errors (< 0.4 x the category median)
            rows[n] = {"n": len(xs), "p25": r2(pct(xs, 0.25)), "med": r2(pct(xs, 0.5)), "p75": r2(pct(xs, 0.75)), "min": r2(lo[0]), "min_id": lo[1], "min_name": P[lo[1]]["name"]}
        pl = sum(1 for pid in seen if attr.get(pid, {}).get("private_label"))
        out["cats"].append({"key": key, "label": label, "base": base, "n_products": len(seen), "pl": pl, "nets": rows,
                            "ge5": sum(1 for pid in seen if len(P[pid]["nets"]) >= 5)})
        log.info("popular %-8s products %5d, networks with >= 5 products: %d", key, len(seen), len(rows))
    # popularity statistics per source category (top level) and top products by breadth
    topc, nm2 = top_cat(db)
    stat = defaultdict(lambda: [0, 0, 0, 0, 0])
    topp = []
    for pid, p in P.items():
        a = attr.get(pid, {})
        s_ = stat[p["top"]]
        nn_, ns_ = len(p["nets"]), sum(v[0] for v in p["nets"].values())
        s_[0] += 1; s_[1] += nn_ >= 5; s_[2] += bool(a.get("private_label")); s_[3] += ns_; s_[4] += nn_
        if nn_ >= 2:
            topp.append((nn_, ns_, pid))
    topp.sort(reverse=True)
    out["stats"] = sorted(([nm2.get(c, str(c)).capitalize(), v[0], round(v[1] / v[0], 3), round(v[2] / v[0], 3), round(v[3] / v[0]), round(v[4] / v[0], 2)] for c, v in stat.items()), key=lambda x: -x[1])
    def trow(t):
        a = attr.get(t[2], {}); u = unit_of(a)
        p = P[t[2]]; regs = [v[2] for v in p["nets"].values() if v[2] is not None]
        pr = median(regs) if regs else None
        return [t[2], p["name"], clabel(p["cid"]), t[0], t[1], r2(pr), r2(pr / u[0]) if u and pr else None, u[1] if u else None]
    out["top"] = [trow(t) for t in topp[:40]]
    bycat = defaultdict(list)
    for t in topp:
        bycat[P[t[2]]["top"]].append(t)
    out["top_by_cat"] = {nm2.get(c, str(c)).capitalize(): [trow(t) for t in v[:8]] for c, v in sorted(bycat.items(), key=lambda x: -len(x[1])) if len(v) >= 20}
    out["asof"] = day_str(int(db.execute("SELECT value FROM build_meta WHERE key='l3_last_day'").fetchone()[0]))
    sz = write(outdir, "populare.json", out)
    log.info("popular.json %.0f KB", sz / 1024)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=os.path.join(ROOT, "data", "analytics.db"))
    ap.add_argument("--out", default=os.path.join(HERE, "site", "data"))
    ap.add_argument("--only", help="comma list of steps: products,search,promo,explorer,popular,off,meta (default all)")
    ap.add_argument("--limit-products", type=int)
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if a.debug else logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    steps = set(a.only.split(",")) if a.only else {"products", "search", "promo", "explorer", "brands", "popular", "off", "meta"}
    scope.ensure_food_only(a.db)
    db = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    scope.use_fixed_categ(db)
    load_cats(db)
    attr = load_attr(db)
    t = time.time()
    if "products" in steps:
        augment_products(a.out, attr, a.limit_products)
    if "search" in steps:
        rewrite_search(a.out, attr)
    for name in ("promo", "explorer", "brands", "popular", "off", "meta"):
        if name in steps and name in STEPS:
            STEPS[name](db, a.out, attr)
    log.info("done in %.0fs", time.time() - t)


STEPS = {"meta": step_meta, "promo": step_promo, "explorer": step_explorer, "brands": step_brands, "popular": step_popular}

if __name__ == "__main__":
    main()
