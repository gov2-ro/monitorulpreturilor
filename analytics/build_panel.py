#!/usr/bin/env python3
"""Build the compact analytics DB (postings, weekly network panel, aggregates).

Design: docs/briefs/2026-12-05-local-analytics.md. Method: docs/analytics-methods.md.

Stages (each timed; --debug adds row counts):
  stage   read `prices` and `prices_current` ONCE, sequentially, into a Mac-side stage DB
  postings  merge history + current into collapsed step functions (facts 2-6) + aggregates
  net_day   weekly (Monday) network panel, store_rel, prod_net_cv
Only stdlib. Python >= 3.10.
"""
import argparse
import csv
import datetime as dt
import json
import logging
import os
import sqlite3
import sys
import time
from collections import defaultdict
from contextlib import contextmanager

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import networks as nets  # noqa: E402

ORD0 = dt.date(2026, 1, 1).toordinal()
LAG_MAX = 3  # days; fact 3
PROMO_MAX_DAYS = 60  # v1.2: a promo posting is valid at most this many days (zombie promos)
log = logging.getLogger("panel")


# ---------------------------------------------------------------- helpers
@contextmanager
def timed(name):
    t = time.time()
    log.info("[%s] start", name)
    yield
    log.info("[%s] done in %.1fs", name, time.time() - t)


_day_cache = {}


def day_of(s):
    """'YYYY-MM-DD...' or 'DD.MM.YYYY...' -> int days since 2026-01-01 (None if bad)."""
    if not s:
        return None
    k = s[:10]
    d = _day_cache.get(k)
    if d is None:
        try:
            if k[4] == "-":
                y, m, dd = int(k[:4]), int(k[5:7]), int(k[8:10])
            elif k[2] in "./":
                y, m, dd = int(k[6:10]), int(k[3:5]), int(k[:2])
            else:
                return None
            d = dt.date(y, m, dd).toordinal() - ORD0
        except (ValueError, IndexError):
            return None
        _day_cache[k] = d
    return d


def minute_of(s):
    """Minutes since 2026-01-01 00:00 for a price_date string (None if bad)."""
    d = day_of(s)
    if d is None:
        return None
    hh = mm = 0
    if len(s) >= 16:
        try:
            hh, mm = int(s[11:13]), int(s[14:16])
        except ValueError:
            pass
    return d * 1440 + hh * 60 + mm


def day_str(d):
    return (dt.date.fromordinal(ORD0 + d)).isoformat()


def median(v):
    s = sorted(v)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def ro(path):
    return sqlite3.connect(f"file:{path}?immutable=1", uri=True)


# ---------------------------------------------------------------- reference
def load_stores(src):
    rows = src.execute(
        "SELECT id, network_id, uat_id, lat, lon, type_name, COALESCE(is_active,1) FROM stores"
    ).fetchall()
    return rows


def county_map(uat_ids):
    """uat_id (SIRUTA) -> county name via core-assets siruta-2025.csv + judete.csv."""
    geo = os.path.join(ROOT, "..", "core-assets", "data", "geo")
    try:
        with open(os.path.join(geo, "judete.csv"), encoding="utf-8") as f:
            by_siruta = {r["siruta"]: r["nume"] for r in csv.DictReader(f)}
        sir = {}
        jud_county = {}
        with open(os.path.join(geo, "siruta-2025.csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                sir[r["SIRUTA"]] = r
                if r["NIV"] == "1":
                    jud_county[r["JUD"]] = by_siruta.get(r["SIRUTA"])
        out = {}
        for u in uat_ids:
            r = sir.get(str(u))
            out[u] = jud_county.get(r["JUD"]) if r else None
        return out
    except OSError as e:
        log.warning("county map unavailable (%s); county = NULL", e)
        return {}


# ---------------------------------------------------------------- stage
def run_stage(src_path, stage_path, since_day):
    if os.path.exists(stage_path):
        os.remove(stage_path)
    src = ro(src_path)
    st = sqlite3.connect(stage_path)
    st.executescript(
        "PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA cache_size=-1500000;"
        "CREATE TABLE raw(product_id INT, store_id INT, start_day INT, pd_min INT, price REAL, promo INT);"
        "CREATE TABLE cur(product_id INT, store_id INT, price REAL, pd_min INT, promo INT,"
        " chk_day INT, chg_day INT, PRIMARY KEY(product_id, store_id)) WITHOUT ROWID;"
    )
    snet = {r[0]: r[1] for r in src.execute("SELECT id, network_id FROM stores")}
    flags = set()
    for pid, sid, pdt in src.execute(
        "SELECT product_id, store_id, price_date FROM price_flags WHERE flag_type IN ('outlier_price','price_spike')"
    ):
        flags.add((pid, sid, minute_of(pdt)))
    log.info("flags loaded: %d", len(flags))
    shares = defaultdict(lambda: [0, 0, 0])  # net -> [use price_date, use fetched_at, bad]
    lag_hist = defaultdict(list)
    n_in = n_out = n_bad = n_flag = n_nonpos = 0

    with timed("stage.prices"):
        cur = src.execute(
            "SELECT product_id, store_id, price, price_date, promo, fetched_at FROM prices"
        )
        batch = []
        for pid, sid, price, pdt, promo, fet in cur:
            n_in += 1
            net = snet.get(sid, "?")
            pdm = minute_of(pdt)
            fd = day_of(fet)
            if pdm is None or fd is None or price is None:
                n_bad += 1
                shares[net][2] += 1
                continue
            if price <= 0:
                n_nonpos += 1
                continue
            if flags and (pid, sid, pdm) in flags:
                n_flag += 1
                continue
            pdd = pdm // 1440
            if fd - pdd <= LAG_MAX:
                sd = pdd
                shares[net][0] += 1
            else:
                sd = fd
                shares[net][1] += 1
            if since_day is not None and sd < since_day:
                continue
            batch.append((pid, sid, sd, pdm, price, 1 if promo else 0))
            n_out += 1
            if len(batch) >= 200000:
                st.executemany("INSERT INTO raw VALUES (?,?,?,?,?,?)", batch)
                batch = []
                if n_in % 2000000 < 200000:
                    log.info("  prices: %d rows read", n_in)
        if batch:
            st.executemany("INSERT INTO raw VALUES (?,?,?,?,?,?)", batch)
        st.commit()
    log.info("prices: in=%d staged=%d bad=%d nonpos=%d flagged=%d", n_in, n_out, n_bad, n_nonpos, n_flag)

    with timed("stage.prices_current"):
        n = 0
        batch = []
        for pid, sid, price, pdt, promo, chk, chg in src.execute(
            "SELECT product_id, store_id, price, price_date, promo, last_checked_at, last_changed_at FROM prices_current"
        ):
            n += 1
            pdm = minute_of(pdt)
            cd = day_of(chk)
            if pdm is None or price is None or price <= 0:
                continue
            gd = day_of(chg)
            batch.append((pid, sid, price, pdm, 1 if promo else 0, cd, gd if gd is not None else pdm // 1440))
            if len(batch) >= 200000:
                st.executemany("INSERT OR REPLACE INTO cur VALUES (?,?,?,?,?,?,?)", batch)
                batch = []
        if batch:
            st.executemany("INSERT OR REPLACE INTO cur VALUES (?,?,?,?,?,?,?)", batch)
        st.commit()
    log.info("prices_current: %d rows read", n)

    st.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
    meta = {
        "source": src_path,
        "prices_rows_read": n_in,
        "prices_rows_staged": n_out,
        "prices_bad_date": n_bad,
        "prices_nonpositive": n_nonpos,
        "prices_flagged_dropped": n_flag,
        "rule_shares": json.dumps({k: v for k, v in shares.items()}),
        "prices_current_rows": n,
    }
    st.executemany("INSERT INTO meta VALUES (?,?)", [(k, str(v)) for k, v in meta.items()])
    st.commit()
    with timed("stage.index"):
        st.execute("CREATE INDEX raw_ord ON raw(product_id, store_id, start_day)")
        st.commit()
    st.close()
    src.close()


# ---------------------------------------------------------------- postings
BINS = [1, 2, 5, 10, 20, 50]  # |pct| upper edges; bin index = first edge > |pct|


def bin_of(a):
    for i, e in enumerate(BINS):
        if a < e:
            return i
    return len(BINS)


def merge_iter(raw_cur, cur_cur):
    """Yield (pid, sid, entries, curtuple) in key order; entries [(sd, pd, price, promo)]."""
    r = next(raw_cur, None)
    c = next(cur_cur, None)
    while r is not None or c is not None:
        rk = (r[0], r[1]) if r is not None else None
        ck = (c[0], c[1]) if c is not None else None
        key = rk if (ck is None or (rk is not None and rk <= ck)) else ck
        entries = []
        while r is not None and (r[0], r[1]) == key:
            entries.append((r[2], r[3], r[4], r[5]))
            r = next(raw_cur, None)
        cu = None
        if c is not None and (c[0], c[1]) == key:
            cu = c
            c = next(cur_cur, None)
        yield key[0], key[1], entries, cu


def month_tables(maxday):
    """day -> 'YYYY-MM' index list and month start days."""
    names, starts = [], []
    last = None
    for d in range(-400, maxday + 400):
        m = day_str(d)[:7] if d >= 0 else None
        if d < 0:
            continue
        if m != last:
            names.append(m)
            starts.append(d)
            last = m
    return names, starts


def run_postings(stage_path, out, sdim, pdim, sample):
    """sdim: store_id->(net, ...); pdim: product_id->categ_id. Returns agg dicts + counters."""
    st = sqlite3.connect(stage_path)
    st.execute("PRAGMA cache_size=-1000000")
    out.executescript(
        "CREATE TABLE postings(product_id INT, store_id INT, start_day INT, end_day INT,"
        " price REAL, promo_flag INT, PRIMARY KEY(product_id, store_id, start_day)) WITHOUT ROWID;"
    )
    maxday = st.execute("SELECT MAX(chk_day) FROM cur").fetchone()[0]
    mnames, mstarts = month_tables(maxday + 60)
    import bisect

    def month_idx(d):
        return bisect.bisect_right(mstarts, d) - 1

    c = defaultdict(int)  # counters
    chg = defaultdict(int)   # (net, categ, month, dir, bin) -> n
    expo = defaultdict(lambda: [0, 0])  # (net, categ, month) -> [pair_days, promo_days]
    promo_agg = defaultdict(lambda: [0, 0.0])  # (net, categ, month) -> [n_starts, depth_sum]
    prod_nets = defaultdict(set)
    prod_stores = defaultdict(int)
    snet = {s: v[0] for s, v in sdim.items()}
    b2b = {s: nets.is_b2b(v[0]) for s, v in sdim.items()}
    posts_by_net_day = defaultdict(int)  # (net, start_day) -> n postings starting
    min_start, max_end = 10 ** 9, -1

    where = ""
    raw_cur = st.execute(
        "SELECT product_id, store_id, start_day, pd_min, price, promo FROM raw INDEXED BY raw_ord "
        "ORDER BY product_id, store_id, start_day, rowid"
    )
    cur_cur = st.execute("SELECT product_id, store_id, price, pd_min, promo, chk_day, chg_day FROM cur")
    # iterator wrappers with optional sample filter
    def filt(it, idx0=0):
        for row in it:
            if sample is None or row[idx0] in sample:
                yield row

    batch = []
    t0 = time.time()
    for pid, sid, entries, cu in merge_iter(filt(raw_cur), filt(cur_cur)):
        c["groups"] += 1
        post = []
        for sd, pdm, pr, pm in entries:
            pr = round(pr, 2)
            if post and post[-1][0] == sd:
                post[-1] = [sd, pr, pm]
            else:
                post.append([sd, pr, pm])
        end_final = None
        if cu is not None:
            _, _, cp, cpd, cpm, chk, chg_d = cu
            cp = round(cp, 2)
            cd = cpd // 1440
            cstart = cd if chg_d - cd <= LAG_MAX else chg_d
            c["cur_rows"] += 1
            if not post:
                c["cur_only"] += 1
                post = [[cstart, cp, cpm]]
            else:
                last = post[-1]
                if (last[1], last[2]) != (cp, cpm):
                    if any(e[1] == cpd for e in entries):
                        c["lost_change"] += 1   # fact 6: same price_date, price/promo differs
                    else:
                        c["cur_mismatch_other"] += 1
                    s2 = max(cstart, last[0])
                    if s2 == last[0]:
                        post[-1] = [s2, cp, cpm]
                    else:
                        post.append([s2, cp, cpm])
            end_final = (chk if chk is not None else post[-1][0]) + 1
            net = snet.get(sid)
            if net is not None and not b2b.get(sid):
                prod_nets[pid].add(net)
            prod_stores[pid] += 1
        else:
            c["no_cur"] += 1
            end_final = post[-1][0] + 1
        # collapse equal consecutive
        col = [post[0]]
        for p in post[1:]:
            if (p[1], p[2]) != (col[-1][1], col[-1][2]):
                col.append(p)
            else:
                c["collapsed"] += 1
        c["postings_pre_collapse"] += len(post)
        n = len(col)
        net = snet.get(sid)
        categ = pdim.get(pid)
        consumer = net is not None and not b2b.get(sid)
        prev = None
        last_np = None
        for i, (sd, pr, pm) in enumerate(col):
            ed = col[i + 1][0] if i + 1 < n else max(end_final, sd + 1)
            batch.append((pid, sid, sd, ed, pr, pm))
            if sd < min_start:
                min_start = sd
            if ed > max_end:
                max_end = ed
            if consumer:
                posts_by_net_day[(net, sd)] += 1
                # exposure by month
                m0, m1 = month_idx(sd), month_idx(ed - 1)
                for m in range(m0, m1 + 1):
                    a = max(sd, mstarts[m])
                    b = min(ed, mstarts[m + 1] if m + 1 < len(mstarts) else ed)
                    if b > a:
                        e = expo[(net, categ, mnames[m])]
                        e[0] += b - a
                        if pm:
                            e[1] += b - a
                mk = mnames[month_idx(sd)]
                if prev is not None:
                    if prev[2] == pm:
                        pct = (pr - prev[1]) / prev[1] * 100
                        if pct != 0:
                            chg[(net, categ, mk, 1 if pct > 0 else -1, bin_of(abs(pct)))] += 1
                    elif pm and not prev[2]:
                        pa = promo_agg[(net, categ, mk)]
                        pa[0] += 1
                        pa[1] += pr / prev[1]
                prev = (sd, pr, pm)
        if len(batch) >= 200000:
            out.executemany("INSERT INTO postings VALUES (?,?,?,?,?,?)", batch)
            c["postings"] += len(batch)
            batch = []
            if c["groups"] % 1000000 < 200000:
                log.info("  postings: groups=%d postings=%d (%.0fs)", c["groups"], c["postings"], time.time() - t0)
    if batch:
        out.executemany("INSERT INTO postings VALUES (?,?,?,?,?,?)", batch)
        c["postings"] += len(batch)
    out.commit()

    out.executescript(
        "CREATE TABLE chg_agg(network_id TEXT, categ_id INT, month TEXT, dir INT, bin INT, n INT);"
        "CREATE TABLE expo(network_id TEXT, categ_id INT, month TEXT, pair_days INT, promo_days INT);"
        "CREATE TABLE promo_agg(network_id TEXT, categ_id INT, month TEXT, n_starts INT, depth_sum REAL);"
        "CREATE TABLE posts_day(network_id TEXT, day INT, n INT);"
    )
    out.executemany("INSERT INTO chg_agg VALUES (?,?,?,?,?,?)", [k + (v,) for k, v in chg.items()])
    out.executemany("INSERT INTO expo VALUES (?,?,?,?,?)", [k + tuple(v) for k, v in expo.items()])
    out.executemany("INSERT INTO promo_agg VALUES (?,?,?,?,?)", [k + tuple(v) for k, v in promo_agg.items()])
    out.executemany("INSERT INTO posts_day VALUES (?,?,?)", [(k[0], k[1], v) for k, v in posts_by_net_day.items()])
    out.commit()
    st.close()
    return c, prod_nets, prod_stores, min_start, max_end


# ---------------------------------------------------------------- net_day
def run_net_day(out, sdim, prod_nets, min_start, max_end, sample, promo_max=PROMO_MAX_DAYS):
    out.executescript(
        "CREATE TABLE net_day(product_id INT, network_id TEXT, day INT, n_stores INT, p_min REAL,"
        " p_med REAL, p_max REAL, promo_share REAL, p_med_reg REAL, n_reg INT,"
        " PRIMARY KEY(product_id, network_id, day)) WITHOUT ROWID;"
        "CREATE TABLE store_rel(store_id INT PRIMARY KEY, n_products INT, n_obs INT, mean_log REAL) WITHOUT ROWID;"
        "CREATE TABLE prod_net_cv(product_id INT, network_id TEXT, day INT, n_stores INT, cv REAL, spread REAL,"
        " PRIMARY KEY(product_id, network_id)) WITHOUT ROWID;"
    )
    from math import log as ln, sqrt
    w0 = min_start + ((4 - min_start) % 7)  # first Monday (2026-01-05 = day 4)
    maxday = max_end - 1
    W = (maxday - w0) // 7 + 1
    weeks = [w0 + 7 * i for i in range(W)]
    lastw = [i for i, d in enumerate(weeks) if d > maxday - 31]
    log.info("weekly grid: %d weeks %s..%s; store_rel weeks %s", W, day_str(w0), day_str(weeks[-1]),
             [day_str(weeks[i]) for i in lastw])
    snet = {s: v[0] for s, v in sdim.items()}
    b2b = {s: nets.is_b2b(v[0]) for s, v in sdim.items()}
    rel_log = defaultdict(float)
    rel_n = defaultdict(int)
    rel_prod = defaultdict(int)
    nd_batch, cv_batch = [], []
    stats = defaultdict(int)

    cur = out.execute(
        "SELECT product_id, store_id, start_day, end_day, price, promo_flag FROM postings ORDER BY product_id, store_id, start_day"
    )

    def groups():
        pid = sid = None
        rows = {}
        order = []
        for p, s, sd, ed, pr, pm in cur:
            if p != pid:
                if pid is not None:
                    yield pid, rows
                pid, rows = p, {}
            rows.setdefault(s, []).append((sd, ed, pr, pm))
        if pid is not None:
            yield pid, rows

    t0 = time.time()
    np_ = 0
    for pid, srows in groups():
        np_ += 1
        if sample is not None and pid not in sample:
            continue
        pn = prod_nets.get(pid)
        if not pn or len(pn) < 2:
            continue
        stats["panel_products"] += 1
        by_net = defaultdict(list)  # net -> [(sid, row)]
        for sid, plist in srows.items():
            net = snet.get(sid)
            if net is None or b2b.get(sid):
                continue
            row = [None] * W
            for sd, ed, pr, pm in plist:
                stats["n_post:" + net] += 1
                if pm:
                    stats["n_promo:" + net] += 1
                    if ed - sd > promo_max:
                        ed = sd + promo_max
                        stats["n_cut:" + net] += 1
                a = max(0, -((w0 - sd) // 7))
                b = min(W, -((w0 - ed) // 7))
                if a < b:
                    row[a:b] = [-pr if pm else pr] * (b - a)
            by_net[net].append((sid, row))
        if len(by_net) < 2:
            continue
        # pass 1: network medians per week
        cols = {}
        meds = {}
        for net, lst in by_net.items():
            cl = list(zip(*[r for _, r in lst]))
            cols[net] = cl
            meds[net] = [median([abs(v) for v in col if v is not None]) if any(v is not None for v in col) else None
                         for col in cl]
        cross = []
        for w in range(W):
            m = [meds[n][w] for n in meds if meds[n][w] is not None]
            cross.append(median(m) if len(m) >= 2 else None)
        # pass 2: filter + stats
        final_med = {}
        for net in by_net:
            fm = [None] * W
            for w in range(W):
                col = cols[net][w]
                cm = cross[w]
                if cm is None:
                    continue
                vals = [v for v in col if v is not None and 0.3 * cm <= abs(v) <= 3.0 * cm]
                stats["cells_dropped_outlier"] += sum(1 for v in col if v is not None) - len(vals)
                if not vals:
                    continue
                ab = sorted(abs(v) for v in vals)
                n = len(ab)
                md = ab[n // 2] if n % 2 else (ab[n // 2 - 1] + ab[n // 2]) / 2
                fm[w] = md
                rg = sorted(v for v in vals if v > 0)  # regular (non-promo) live prices
                nr = len(rg)
                mr = (rg[nr // 2] if nr % 2 else (rg[nr // 2 - 1] + rg[nr // 2]) / 2) if nr else None
                nd_batch.append((pid, net, weeks[w], n, round(ab[0], 3), round(md, 3), round(ab[-1], 3),
                                 round(sum(1 for v in vals if v < 0) / n, 3),
                                 round(mr, 3) if mr is not None else None, nr))
            final_med[net] = fm
        # store_rel (last ~30 days) and CV (latest week)
        for net, lst in by_net.items():
            fm = final_med[net]
            nst = [len(lst)]
            seen_store = set()
            for sid, row in lst:
                for w in lastw:
                    v = row[w]
                    cm = cross[w]
                    if v is None or cm is None or fm[w] is None:
                        continue
                    if not (0.3 * cm <= abs(v) <= 3.0 * cm):
                        continue
                    # reference only where the network has >= 3 stores that week
                    if sum(1 for _, r2 in lst if r2[w] is not None) < 3:
                        continue
                    rel_log[sid] += ln(abs(v) / fm[w])
                    rel_n[sid] += 1
                    if sid not in seen_store:
                        seen_store.add(sid)
                        rel_prod[sid] += 1
            w = W - 1
            cm = cross[w]
            if cm is not None:
                vals = [abs(r[w]) for _, r in lst if r[w] is not None and 0.3 * cm <= abs(r[w]) <= 3.0 * cm]
                if len(vals) >= 3:
                    mu = sum(vals) / len(vals)
                    sd_ = sqrt(sum((x - mu) ** 2 for x in vals) / (len(vals) - 1))
                    cv_batch.append((pid, net, weeks[w], len(vals), round(sd_ / mu, 4), round((max(vals) - min(vals)) / min(vals), 4)))
        if len(nd_batch) >= 100000:
            out.executemany("INSERT INTO net_day VALUES (?,?,?,?,?,?,?,?,?,?)", nd_batch)
            stats["net_day"] += len(nd_batch)
            nd_batch = []
            log.info("  net_day: products=%d rows=%d (%.0fs)", stats["panel_products"], stats["net_day"], time.time() - t0)
    if nd_batch:
        out.executemany("INSERT INTO net_day VALUES (?,?,?,?,?,?,?,?,?,?)", nd_batch)
        stats["net_day"] += len(nd_batch)
    out.executemany("INSERT INTO prod_net_cv VALUES (?,?,?,?,?,?)", cv_batch)
    out.executemany("INSERT INTO store_rel VALUES (?,?,?,?)",
                    [(s, rel_prod[s], rel_n[s], rel_log[s] / rel_n[s]) for s in rel_n])
    out.commit()
    return stats, weeks


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", required=True, help="source prices DB (opened immutable, read-only)")
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "analytics.db"))
    ap.add_argument("--stage", default=os.path.join(ROOT, "data", "analytics_stage.db"))
    ap.add_argument("--reuse-stage", action="store_true", help="reuse an existing stage DB (skip the slow read)")
    ap.add_argument("--stage-only", action="store_true")
    ap.add_argument("--since", help="YYYY-MM-DD: drop postings that start earlier")
    ap.add_argument("--limit-products", type=int, help="process N evenly spaced panel products only")
    ap.add_argument("--promo-max-days", type=int, default=PROMO_MAX_DAYS,
                    help="a promo posting is valid at most N days after its start (default %(default)s)")
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if a.debug else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    T0 = time.time()
    since_day = day_of(a.since) if a.since else None

    if not (a.reuse_stage and os.path.exists(a.stage)):
        with timed("stage"):
            run_stage(a.db, a.stage, since_day)
    if a.stage_only:
        return

    st = sqlite3.connect(a.stage)
    sm = dict(st.execute("SELECT key, value FROM meta"))
    if sm.get("source") != a.db and a.reuse_stage:
        log.warning("stage source %s differs from --db %s", sm.get("source"), a.db)

    if os.path.exists(a.out):
        os.remove(a.out)
    out = sqlite3.connect(a.out)
    out.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA cache_size=-500000;")

    src = ro(a.db)
    with timed("dims"):
        stores = load_stores(src)
        cmap = county_map({s[2] for s in stores})
        if not cmap:
            log.warning("no county map: stores_dim.county is NULL")
        out.executescript(
            "CREATE TABLE stores_dim(store_id INTEGER PRIMARY KEY, network_id TEXT, uat_id INT, county TEXT,"
            " lat REAL, lon REAL, type_name TEXT, is_active INT);"
        )
        out.executemany("INSERT INTO stores_dim VALUES (?,?,?,?,?,?,?,?)",
                        [(s[0], s[1], s[2], cmap.get(s[2]), s[3], s[4], s[5], s[6]) for s in stores])
        sdim = {s[0]: (s[1],) for s in stores}
        cats = {r[0]: r[1] for r in src.execute("SELECT id, name FROM categories")}
        prods = src.execute("SELECT id, name, categ_id FROM products").fetchall()
        pdim = {p[0]: p[2] for p in prods}
        out.execute("CREATE TABLE categories_dim(categ_id INTEGER PRIMARY KEY, name TEXT, parent_id INT)")
        out.executemany("INSERT INTO categories_dim VALUES (?,?,?)",
                        src.execute("SELECT id, name, parent_id FROM categories").fetchall())
        cpi = src.execute("SELECT source, coicop, period, index_value, rate_annual, rate_monthly, fetched_at FROM official_cpi").fetchall()
        out.execute("CREATE TABLE official_cpi(source TEXT, coicop TEXT, period TEXT, index_value REAL,"
                    " rate_annual REAL, rate_monthly REAL, fetched_at TEXT, UNIQUE(source, coicop, period))")
        out.executemany("INSERT INTO official_cpi VALUES (?,?,?,?,?,?,?)", cpi)
        src.close()

    sample = None
    if a.limit_products:
        with timed("sample"):
            snetm = {s[0]: s[1] for s in stores}
            pn = defaultdict(set)
            for pid, sid in st.execute("SELECT product_id, store_id FROM cur"):
                n = snetm.get(sid)
                if n and not nets.is_b2b(n):
                    pn[pid].add(n)
            panel = sorted(p for p, v in pn.items() if len(v) >= 2)
            step = max(1, len(panel) // a.limit_products)
            sample = set(panel[::step][: a.limit_products])
            log.info("sample: %d of %d panel products", len(sample), len(panel))

    with timed("postings"):
        c, prod_nets, prod_stores, min_start, max_end = run_postings(a.stage, out, sdim, pdim, sample)
    log.info("postings counters: %s", dict(c))
    log.info("postings: min_start=%s max_end=%s", day_str(min_start), day_str(max_end))

    with timed("products_dim"):
        out.execute("CREATE TABLE products_dim(product_id INTEGER PRIMARY KEY, name TEXT, categ_id INT,"
                    " categ_name TEXT, n_networks INT, n_stores INT)")
        out.executemany("INSERT INTO products_dim VALUES (?,?,?,?,?,?)",
                        [(p[0], p[1], p[2], cats.get(p[2]), len(prod_nets.get(p[0], ())), prod_stores.get(p[0], 0))
                         for p in prods if sample is None or p[0] in sample])
        out.commit()

    with timed("net_day"):
        nd_stats, weeks = run_net_day(out, sdim, prod_nets, min_start, max_end, sample, a.promo_max_days)
    log.info("net_day stats: %s", dict(nd_stats))

    with timed("build_meta"):
        out.execute("CREATE TABLE build_meta(key TEXT PRIMARY KEY, value TEXT)")
        meta = {
            "source": a.db,
            "built_at": dt.datetime.now().isoformat(timespec="seconds"),
            "limit_products": a.limit_products,
            "min_start_day": day_str(min_start),
            "max_end_day_exclusive": day_str(max_end),
            "net_day_grain": "weekly (Monday); product-network-week; PK (product_id, network_id, day)",
            "day_epoch": "days since 2026-01-01",
            "lag_max_days": LAG_MAX,
            "promo_max_days": a.promo_max_days,
            "counters": json.dumps(dict(c)),
            "net_day_stats": json.dumps(dict(nd_stats)),
            "weeks": json.dumps([weeks[0], weeks[-1]]),
        }
        meta.update({"stage_" + k: v for k, v in sm.items()})
        out.executemany("INSERT INTO build_meta VALUES (?,?)", [(k, str(v)) for k, v in meta.items()])
        for t in ("postings", "net_day", "stores_dim", "products_dim", "store_rel", "prod_net_cv"):
            n = out.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            out.execute("INSERT INTO build_meta VALUES (?,?)", (f"rows_{t}", str(n)))
            log.info("rows %s = %d", t, n)
        out.commit()
    out.close()
    log.info("total %.1fs; %s = %.1f MB", time.time() - T0, a.out, os.path.getsize(a.out) / 1e6)


if __name__ == "__main__":
    main()
