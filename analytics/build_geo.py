#!/usr/bin/env python3
"""Level 2 data: geography, town size, sentinel copies, truncation exposure, availability.

Brief: docs/briefs/2026-12-06-analytics-level2.md. Findings: docs/analytics-level2-findings.md.
Writes data/analytics-geo.db (analytics.db stays as build_panel.py wrote it).

Stages:
  scan    one sequential pass over the source `prices` in rowid (= insert) order. Rowid order keeps
          the blocks that sentinel propagation writes: one network, ~all its stores, one after the
          other. A Tier-A run of rows that touches >= COPY_SHARE of the network's stores is a copy.
          Writes pass_stats, pass_store, run_hist, a_obs (Tier-A API rows with the price before
          them), first_seen (first API day per product x network), store_src (names, population order).
  derive  local only (analytics.db + analytics-geo.db + core-assets): stores_geo (population,
          town-size bucket, format, API reads per 30 days, truncation exposure),
          store_ta (Tier-A store index on read prices only: API rows and copies that a later read confirmed).
Only stdlib. Use --debug for verbose logging.
"""
import argparse
import csv
import datetime as dt
import json
import logging
import math
import os
import re
import sqlite3
import sys
import time
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from build_panel import day_of, day_str, timed, median, ORD0  # noqa: E402
import scope  # noqa: E402

log = logging.getLogger("geo")
TIER_A = ("PENNY", "4055329000008", "KAUFLAND", "SUPECO")
COPY_SHARE = 0.3   # a Tier-A run is a copy if it touches >= this share of the network's active stores
COPY_MIN = 10      # ... and at least this many stores (API runs touch <= 7 stores, probe 2026-12-06)
OBS_SINCE = "2026-08-01"  # keep Tier-A API rows from this fetch day on
BUCKETS = [(5000, "<5k"), (20000, "5–20k"), (100000, "20–100k"), (300000, "100–300k"), (10 ** 9, ">300k")]
GEO = os.path.join(os.environ.get("CORE_ASSETS", os.path.join(ROOT, "..", "core-assets")), "data", "geo")   # CORE_ASSETS: path of core-assets, for a git worktree
LAG_MAX = 3


def bucket(pop):
    for hi, lab in BUCKETS:
        if pop < hi:
            return lab
    return BUCKETS[-1][1]


# ------------------------------------------------------------------ scan
def run_scan(src_path, out, since_day, max_rows=None):
    src = sqlite3.connect(f"file:{src_path}?immutable=1", uri=True)
    rows = src.execute("SELECT id, name, network_id, uat_id, lat, lon, surrounding_population, "
                       "COALESCE(is_active,1), type_name FROM stores").fetchall()
    out.executescript(
        "DROP TABLE IF EXISTS store_src; DROP TABLE IF EXISTS pass_stats; DROP TABLE IF EXISTS pass_store;"
        "DROP TABLE IF EXISTS run_hist; DROP TABLE IF EXISTS a_obs; DROP TABLE IF EXISTS first_seen;"
        "DROP TABLE IF EXISTS fa_dim; DROP TABLE IF EXISTS scan_meta;"
        "CREATE TABLE store_src(store_id INTEGER PRIMARY KEY, name TEXT, network_id TEXT, uat_id INT, lat REAL,"
        " lon REAL, spop REAL, is_active INT, type_name TEXT);"
        "CREATE TABLE fa_dim(fa INTEGER PRIMARY KEY, fetched_at TEXT, day INT);"
        "CREATE TABLE pass_stats(fa INT, network_id TEXT, n_rows INT, n_copy INT, n_promo INT, n_api_stores INT,"
        " n_copy_stores INT);"
        "CREATE TABLE pass_store(fa INT, store_id INT, n_api INT, n_copy INT);"
        "CREATE TABLE run_hist(network_id TEXT, n_stores INT, n_runs INT, n_rows INT, copy INT);"
        "CREATE TABLE a_obs(product_id INT, store_id INT, fa INT, fday INT, sday INT, price REAL, promo INT,"
        " prev_price REAL, prev_promo INT, prev_copy INT);"
        "DROP TABLE IF EXISTS a_state;"
        "CREATE TABLE a_state(product_id INT, store_id INT, price REAL, promo INT, day INT, status INT);"
        "CREATE TABLE first_seen(product_id INT, network_id TEXT, day_api INT, day_any INT,"
        " PRIMARY KEY(product_id, network_id)) WITHOUT ROWID;"
        "CREATE TABLE scan_meta(key TEXT PRIMARY KEY, value TEXT);"
    )
    out.executemany("INSERT INTO store_src VALUES (?,?,?,?,?,?,?,?,?)", rows)
    snet = {r[0]: r[2] for r in rows}
    act = defaultdict(int)
    for r in rows:
        if r[7]:
            act[r[2]] += 1
    thr = {n: max(COPY_MIN, int(COPY_SHARE * act[n])) for n in TIER_A}
    log.info("copy thresholds (stores per run): %s", thr)

    fa_idx, fa_rows = {}, []
    stats = defaultdict(lambda: [0, 0, 0, set(), set()])  # (fa, net) -> rows, copy, promo, api stores, copy stores
    pstore = defaultdict(lambda: [0, 0])  # (fa, sid) -> api, copy
    hist = defaultdict(lambda: [0, 0])  # (net, n_stores, copy) -> runs, rows
    cur = {}  # Tier-A pair key -> (price, promo, seq, is_copy, fday): state as the DB saw it
    last_read = {}  # Tier-A store -> (seq, fday) of its last API row
    first = {}  # (pid, net) -> [day_api, day_any]
    obs = []
    n_obs = 0
    run_key, run = None, []

    def close_run():
        nonlocal n_obs
        if not run:
            return
        net = run_key[0]
        stores = {r[1] for r in run}
        copy = len(stores) >= thr[net]
        h = hist[(net, min(len(stores), 999), copy)]
        h[0] += 1
        h[1] += len(run)
        st = stats[run_key[::-1]]
        for pid, sid, price, promo, fday, sday, fa, seq in run:
            k = pid * 100000 + sid
            prev = cur.get(k)
            cur[k] = (price, promo, seq, copy, fday)
            if not copy:
                last_read[sid] = (seq, fday)
            if copy:
                st[1] += 1
                st[4].add(sid)
                pstore[(fa, sid)][1] += 1
            else:
                st[3].add(sid)
                pstore[(fa, sid)][0] += 1
                f = first.get((pid, net))
                if f is None:
                    first[(pid, net)] = [fday, fday]
                elif f[0] is None:
                    f[0] = fday
                if fday >= since_day:
                    obs.append((pid, sid, fa, fday, sday, price, promo,
                                prev[0] if prev else None, prev[1] if prev else None, prev[3] if prev else None))
            if copy:
                f = first.get((pid, net))
                if f is None:
                    first[(pid, net)] = [None, fday]
        if len(obs) >= 200000:
            out.executemany("INSERT INTO a_obs VALUES (?,?,?,?,?,?,?,?,?,?)", obs)
            n_obs += len(obs)
            obs.clear()
        run.clear()

    t0 = time.time()
    n = 0
    last_fet, fa, fday = None, None, None
    q = "SELECT product_id, store_id, price, price_date, promo, fetched_at FROM prices"
    for pid, sid, price, pdt, promo, fet in src.execute(q):
        n += 1
        if max_rows and n > max_rows:
            break
        if fet != last_fet:
            last_fet = fet
            fa = fa_idx.get(fet)
            if fa is None:
                fa = fa_idx[fet] = len(fa_idx)
                fa_rows.append((fa, fet, day_of(fet)))
            fday = day_of(fet)
        if price is None or price <= 0 or fday is None:
            continue
        net = snet.get(sid)
        pm = 1 if promo else 0
        pdd = day_of(pdt)
        sday = pdd if (pdd is not None and fday - pdd <= LAG_MAX) else fday
        if net in TIER_A:
            key = (net, fa)
            if key != run_key:
                close_run()
                run_key = key
            run.append((pid, sid, price, pm, fday, sday, fa, n))
            st = stats[(fa, net)]
            st[0] += 1
            st[2] += pm
            continue
        if run:
            close_run()
            run_key = None
        st = stats[(fa, net)]
        st[0] += 1
        st[2] += pm
        st[3].add(sid)
        pstore[(fa, sid)][0] += 1
        if net is not None:
            f = first.get((pid, net))
            if f is None:
                first[(pid, net)] = [fday, fday]
        if n % 5000000 == 0:
            log.info("  scan: %d rows (%.0fs) tierA pairs=%d obs=%d", n, time.time() - t0, len(cur), n_obs + len(obs))
    close_run()
    if obs:
        out.executemany("INSERT INTO a_obs VALUES (?,?,?,?,?,?,?,?,?,?)", obs)
        n_obs += len(obs)
    # final Tier-A state: status 2 = last write is an API row; 1 = a copy that a later API read of the
    # same store confirmed (unchanged prices write no row); 0 = a copy no API read has confirmed
    st_n = [0, 0, 0]
    batch = []
    for k, (price, promo, seq, is_copy, fd) in cur.items():
        sid = k % 100000
        lr = last_read.get(sid)
        status = 2 if not is_copy else (1 if lr and lr[0] > seq else 0)
        st_n[status] += 1
        batch.append((k // 100000, sid, price, promo, lr[1] if status and lr else fd, status))
        if len(batch) >= 200000:
            out.executemany("INSERT INTO a_state VALUES (?,?,?,?,?,?)", batch)
            batch = []
    out.executemany("INSERT INTO a_state VALUES (?,?,?,?,?,?)", batch)
    log.info("Tier-A final state: api=%d confirmed copy=%d unconfirmed copy=%d", st_n[2], st_n[1], st_n[0])
    out.executemany("INSERT INTO fa_dim VALUES (?,?,?)", fa_rows)
    out.executemany("INSERT INTO pass_stats VALUES (?,?,?,?,?,?,?)",
                    [(k[0], k[1], v[0], v[1], v[2], len(v[3]), len(v[4])) for k, v in stats.items()])
    out.executemany("INSERT INTO pass_store VALUES (?,?,?,?)", [(k[0], k[1], v[0], v[1]) for k, v in pstore.items()])
    out.executemany("INSERT INTO run_hist VALUES (?,?,?,?,?)", [(k[0], k[1], v[0], v[1], int(k[2])) for k, v in hist.items()])
    out.executemany("INSERT INTO first_seen VALUES (?,?,?,?)", [(k[0], k[1], v[0], v[1]) for k, v in first.items()])
    out.executemany("INSERT INTO scan_meta VALUES (?,?)", [
        ("source", src_path), ("rows_read", str(n)), ("a_state_status_0_1_2", json.dumps(st_n)), ("a_obs", str(n_obs)), ("tierA_pairs", str(len(cur))),
        ("copy_thresholds", json.dumps(thr)), ("obs_since", day_str(since_day)),
        ("scanned_at", dt.datetime.now().isoformat(timespec="seconds")), ("seconds", f"{time.time() - t0:.0f}")])
    out.execute("CREATE INDEX a_obs_fa ON a_obs(fa, store_id)")
    out.commit()
    log.info("scan: %d rows, %d passes, a_obs %d, Tier-A pairs %d, %.0fs", n, len(fa_idx), n_obs, len(cur), time.time() - t0)
    src.close()


# ------------------------------------------------------------------ derive
def load_pop():
    """siruta -> (name, county, tip, population)."""
    out = {}
    with open(os.path.join(GEO, "uat-populatie.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[int(r["siruta"])] = (r["nume"], r["judet"], r["tip"], int(r["populatie"]))
    return out


def store_format(net, name, type_name):
    """Store format from the name (fact 5). Unknown -> type_name."""
    nm = (name or "").strip().upper()
    if net == "PROFI":
        return "Profi (nume «PROFI …»)" if nm.startswith("PROFI") else "Profi (nume de localitate)"
    if net == "5940475870003":
        if nm.startswith("SG "):
            return "Shop&Go"
        if nm.startswith("MI "):
            return "Mega Image"
        return "Mega (alt nume)"
    if net == "5940475006709":
        if nm.startswith(("EXPRESS", "EXPR")):
            return "Carrefour Express"
        if nm.startswith("MARKET"):
            return "Carrefour Market"
        if "ORASUL MEU" in nm:
            return "Carrefour Orașul meu"
        return "Carrefour " + (type_name or "alt")
    return type_name or "–"


def haversine(a, b, c, d):
    r = math.pi / 180
    x = math.sin((c - a) * r / 2) ** 2 + math.cos(a * r) * math.cos(c * r) * math.sin((d - b) * r / 2) ** 2
    return 12742000 * math.asin(math.sqrt(x))


def truncation_exposure(stores):
    """Recompute fetch_prices clustering on active stores; per store: max stores in a covering buffer.

    stores: [(id, name, lat, lon, pop)]. Returns {sid: (anchor_radius, min_pool)} where min_pool is the
    smallest number of active stores within the buffer of any anchor that covers the store.
    """
    import fetch_prices as fp  # clustering only; importing has no side effects beyond api's CA bundle
    st = sorted(stores, key=lambda s: (-(s[4] or 0), s[0]))
    anchors, covers, radius = fp._cluster_anchors(st, radius_m=fp.BUFFER_M)
    pos = {s[0]: (s[2], s[3]) for s in stores}
    out = {}
    pools = []
    for a in anchors:
        aid = a[0]
        r = radius[aid]
        la, lo = pos[aid]
        pool = sum(1 for s in stores if abs(s[2] - la) < r / 111000 + 0.01 and haversine(la, lo, s[2], s[3]) <= r)
        pools.append((aid, r, pool, len(covers[aid])))
        for sid in covers[aid]:
            prev = out.get(sid)
            if prev is None or pool < prev[1]:
                out[sid] = (r, pool)
    return out, pools


def run_derive(geo, adb_path):
    geo.execute(f"ATTACH DATABASE 'file:{adb_path}?mode=ro' AS a")
    pop = load_pop()
    maxday = geo.execute("SELECT MAX(end_day) FROM a.postings").fetchone()[0] - 1
    srows = geo.execute("SELECT s.store_id, s.network_id, s.uat_id, s.county, s.lat, s.lon, s.type_name, s.is_active,"
                        " c.name, c.spop FROM a.stores_dim s LEFT JOIN store_src c USING(store_id)").fetchall()

    with timed("truncation"):
        active = [(r[0], r[8], r[4], r[5], r[9]) for r in srows if r[7] and r[4] is not None and r[5] is not None]
        expo, pools = truncation_exposure(active)
        geo.executescript("DROP TABLE IF EXISTS anchors; CREATE TABLE anchors(anchor_id INT, radius INT, pool INT, covered INT);")
        geo.executemany("INSERT INTO anchors VALUES (?,?,?,?)", pools)
        log.info("anchors %d; with pool > 50: %d (stores covered %d)", len(pools), sum(1 for p in pools if p[2] > 50),
                 sum(p[3] for p in pools if p[2] > 50))

    with timed("stores_geo"):
        geo.executescript(
            "DROP TABLE IF EXISTS stores_geo;"
            "CREATE TABLE stores_geo(store_id INTEGER PRIMARY KEY, network_id TEXT, name TEXT, uat_id INT, uat_name TEXT,"
            " county TEXT, rural INT, pop INT, bucket TEXT, fmt TEXT, is_active INT, reads_30d INT, radius INT, pool INT,"
            " last_api_day INT, n_api_30d INT);")
        last_api = dict(geo.execute("SELECT p.store_id, MAX(f.day) FROM pass_store p JOIN fa_dim f USING(fa) WHERE p.n_api > 0 GROUP BY 1"))
        api30 = {r[0]: r[1:] for r in geo.execute(
            "SELECT p.store_id, SUM(p.n_api), SUM(p.n_api > 0) FROM pass_store p JOIN fa_dim f USING(fa) WHERE f.day > ? GROUP BY 1",
            (maxday - 30,))}
        out, miss = [], 0
        for sid, net, uat, county, lat, lon, typ, is_act, name, spop in srows:
            p = pop.get(uat)
            if p is None:
                miss += is_act
            ex = expo.get(sid, (None, None))
            a30 = api30.get(sid, (0, 0))
            out.append((sid, net, name, uat, p[0] if p else None, county, (p[2] == "comuna") if p else None,
                        p[3] if p else None, bucket(p[3]) if p else None, store_format(net, name, typ), is_act,
                        a30[1], ex[0], ex[1], last_api.get(sid), a30[0]))
        geo.executemany("INSERT INTO stores_geo VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", out)
        log.info("stores_geo: %d stores; active without population match: %d", len(out), miss)

    with timed("store_ta"):
        build_store_ta(geo, maxday)
    geo.commit()


def build_store_ta(geo, maxday, min_products=50):
    """Tier-A store index on read prices only (fact 3).

    a_state keeps the last state of each Tier-A store-product: status 2 = API row, 1 = copy confirmed by a later
    API read of the same store, 0 = copy never confirmed. Index = 100 * exp(mean ln(price / reference)) over the
    store's regular prices with status >= 1 read in the last 30 days; reference = median of the same prices over
    the network's stores (>= 3 stores). Column idx_all uses every state (copies included), for comparison.
    """
    geo.executescript("DROP TABLE IF EXISTS store_ta;"
                      "CREATE TABLE store_ta(store_id INTEGER PRIMARY KEY, network_id TEXT, n_read INT, n_all INT,"
                      " idx REAL, idx_all REAL, share_unconf REAL);")
    snet = dict(geo.execute("SELECT store_id, network_id FROM store_src"))
    by = defaultdict(list)  # (net, pid) -> [(sid, price, ok)]
    unconf = defaultdict(lambda: [0, 0])
    for pid, sid, price, promo, day, status in geo.execute("SELECT product_id, store_id, price, promo, day, status FROM a_state"):
        u = unconf[sid]
        u[1] += 1
        u[0] += status == 0
        if promo:
            continue
        by[(snet.get(sid), pid)].append((sid, price, status >= 1 and day > maxday - 30))
    acc = defaultdict(lambda: [0.0, 0, 0.0, 0])
    for (net, pid), lst in by.items():
        ok = [p for _, p, k in lst if k]
        if len(ok) >= 3:
            ref = median(ok)
            for sid, p, k in lst:
                if k and 0.5 <= p / ref <= 2.0:
                    a = acc[sid]
                    a[0] += math.log(p / ref)
                    a[1] += 1
        if len(lst) >= 3:
            ref = median([p for _, p, _ in lst])
            for sid, p, _ in lst:
                if 0.5 <= p / ref <= 2.0:
                    a = acc[sid]
                    a[2] += math.log(p / ref)
                    a[3] += 1
    rows = []
    for sid, a in acc.items():
        u = unconf[sid]
        rows.append((sid, snet.get(sid), a[1], a[3], round(100 * math.exp(a[0] / a[1]), 2) if a[1] >= min_products else None,
                     round(100 * math.exp(a[2] / a[3]), 2) if a[3] >= min_products else None, round(u[0] / u[1], 4) if u[1] else None))
    geo.executemany("INSERT INTO store_ta VALUES (?,?,?,?,?,?,?)", rows)
    log.info("store_ta: %d stores, %d with a read-price index (>= %d products)", len(rows), sum(1 for r in rows if r[4]), min_products)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", help="source prices DB (opened immutable); needed for --scan")
    ap.add_argument("--analytics", default=os.path.join(ROOT, "data", "analytics.db"))
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "analytics-geo.db"))
    ap.add_argument("--scan", action="store_true", help="run the source pass")
    ap.add_argument("--derive", action="store_true", help="run the local derive stage")
    ap.add_argument("--max-rows", type=int, help="scan only the first N rows (prototype)")
    ap.add_argument("--obs-since", default=OBS_SINCE)
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if a.debug else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    geo = sqlite3.connect(a.out)
    geo.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA cache_size=-500000;")
    if a.scan:
        if not a.db:
            ap.error("--scan needs --db")
        with timed("scan"):
            run_scan(a.db, geo, day_of(a.obs_since), a.max_rows)
    if a.derive:
        with timed("derive"):
            geo.close()
            scope.ensure_food_only(a.analytics)
            log.info("scope: %d geo rows of non-food products dropped", scope.prune_geo(a.out, a.analytics))
            geo = sqlite3.connect(a.out)
            geo.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA cache_size=-500000;")
            run_derive(geo, a.analytics)
    geo.close()
    log.info("%s = %.1f MB", a.out, os.path.getsize(a.out) / 1e6)


if __name__ == "__main__":
    main()
