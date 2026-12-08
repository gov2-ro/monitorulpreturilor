"""Point-to-point regular-price change between fresh reference days (skips the Jun-Sep gap).
Item = product x network; item relative = geometric mean of store relatives (same store, regular price
in force on both days, store has a price change within +-7 days of each day). Jevons over items.
Usage: python3 p2p.py analytics.db"""
import math, sqlite3, sys, time
from collections import defaultdict

DB = sys.argv[1]
DAYS = {"may": 137, "oct": 291, "nov": 326}  # 2026-05-18, 2026-10-19, 2026-11-23 (days since 2026-01-01)
db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
db.execute("PRAGMA temp_store=FILE")
t = time.time()
for k, d in DAYS.items():
    db.execute(f"CREATE TEMP TABLE p_{k} AS SELECT product_id pid, store_id sid, price FROM postings "
               f"WHERE start_day <= {d} AND end_day > {d} AND promo_flag = 0")
    db.execute(f"CREATE INDEX temp.i_{k} ON p_{k}(pid, sid)")
    db.execute(f"CREATE TEMP TABLE f_{k} AS SELECT DISTINCT store_id sid FROM postings WHERE start_day BETWEEN {d-7} AND {d+7}")
    print(k, "rows", db.execute(f"SELECT COUNT(*) FROM p_{k}").fetchone()[0],
          "fresh stores", db.execute(f"SELECT COUNT(*) FROM f_{k}").fetchone()[0], f"{time.time()-t:.0f}s", flush=True)

# top-level category per product
par = {c: p for c, p in db.execute("SELECT categ_id, parent_id FROM categories_dim")}
cname = dict(db.execute("SELECT categ_id, name FROM categories_dim"))
def top(c):
    seen = 0
    while c in par and par[c] not in (None, 0, 1) and seen < 6:
        c, seen = par[c], seen + 1
    return c
pcat = {p: top(c) for p, c in db.execute("SELECT product_id, categ_id FROM products_dim")}
snet = dict(db.execute("SELECT store_id, network_id FROM stores_dim"))

def run(a, b):
    items = db.execute(f"""SELECT x.pid, x.sid, y.price / x.price FROM p_{a} x JOIN p_{b} y USING(pid, sid)
        WHERE x.sid IN (SELECT sid FROM f_{a}) AND x.sid IN (SELECT sid FROM f_{b})
          AND y.price / x.price BETWEEN 0.5 AND 2.0""")
    acc = defaultdict(lambda: [0.0, 0])
    npairs = 0
    for pid, sid, r in items:
        net = snet.get(sid)
        if net is None:
            continue
        e = acc[(pid, net)]
        e[0] += math.log(r); e[1] += 1
        npairs += 1
    tot, n = 0.0, 0
    bycat, bynet = defaultdict(lambda: [0.0, 0]), defaultdict(lambda: [0.0, 0])
    unchanged = 0
    for (pid, net), (s, c) in acc.items():
        l = s / c
        tot += l; n += 1
        unchanged += abs(l) < 1e-9
        for d_, k in ((bycat, pcat.get(pid)), (bynet, net)):
            d_[k][0] += l; d_[k][1] += 1
    pct = lambda s, c: 100 * (math.exp(s / c) - 1)
    print(f"\n== {a} -> {b}: {npairs} store pairs, {n} product x network items, all {pct(tot, n):+.2f} %, unchanged items {100*unchanged/n:.0f} %")
    for k, (s, c) in sorted(bycat.items(), key=lambda x: -x[1][1]):
        if c >= 200:
            print(f"   cat {str(cname.get(k, k))[:34]:34} n={c:6d} {pct(s, c):+6.2f} %")
    for k, (s, c) in sorted(bynet.items(), key=lambda x: -x[1][1]):
        print(f"   net {str(k)[:14]:14} n={c:6d} {pct(s, c):+6.2f} %")
    return {k: (pct(s, c), c) for k, (s, c) in bycat.items()}

res = {(a, b): run(a, b) for a, b in (("may", "oct"), ("may", "nov"), ("oct", "nov"))}
print(f"total {time.time()-t:.0f}s")
