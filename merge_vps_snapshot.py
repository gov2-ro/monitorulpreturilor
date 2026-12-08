"""Merge a restored VPS snapshot (and optional retention archives) into a full-history prices.db.

Run it on a COPY of the full DB, never on the only copy. It is idempotent: a re-run after an
interruption skips the rows that are already there.

  python merge_vps_snapshot.py --target full-copy.db --source vps.db \
      [--archive archive.db ...] --since-id 1010201522 [--gas-since-id 878149] [--apply]

Rules (docs/briefs/2026-12-05-local-merge-plan.md):
- The VPS and the full DB share one id sequence. Rows with id > --since-id are new. They keep their
  VPS ids, so the next merge can again start at the target's max(id).
- Dedup key = the UNIQUE key the writers use. On a key match the row is not added; only
  last_checked_at moves forward (the same rule as db.upsert_price).
- Reference tables: the VPS is newer (INSERT OR REPLACE). Local-only rows stay.
- Commits per batch, so the journal stays small; stops when free space < --min-free-gb.
Default is a dry run: it prints counts only.
"""

import argparse
import shutil
import sqlite3
import time

PRICE_COLS = ("id, product_id, store_id, price, price_date, promo, brand, unit, "
              "retail_categ_id, retail_categ_name, fetched_at, last_checked_at")
GAS_COLS = "id, product_id, station_id, price, price_date, fetched_at, last_checked_at"
LCA = "last_checked_at = MAX(COALESCE(last_checked_at, ''), COALESCE(excluded.last_checked_at, ''))"
REPLACE_TABLES = ["retail_networks", "uats", "categories", "products", "stores",
                  "gas_networks", "gas_products", "gas_stations", "official_cpi", "runs"]


def log(msg):
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def free_gb(path):
    return shutil.disk_usage(path).free / 1e9


def batched_insert(conn, src, table, cols, key, lo, hi, step, apply, min_free, path):
    """Insert src.table rows with lo < id <= hi in id windows; one commit per window."""
    total = 0
    for a in range(lo, hi, step):
        b = min(a + step, hi)
        where = (f"WHERE s.id > {a} AND s.id <= {b} "
                 f"AND NOT EXISTS (SELECT 1 FROM main.{table} t WHERE t.id = s.id)")
        if not apply:
            total += conn.execute(f"SELECT COUNT(*) FROM {src}.{table} s {where}").fetchone()[0]
            continue
        if free_gb(path) < min_free:
            raise SystemExit(f"STOP: free space {free_gb(path):.1f} GB < {min_free} GB at id {a}; re-run to resume")
        sel = ", ".join(f"s.{c.strip()}" for c in cols.split(","))
        cur = conn.execute(f"INSERT INTO main.{table} ({cols}) SELECT {sel} FROM {src}.{table} s {where} "
                           f"ORDER BY s.id ON CONFLICT({key}) DO UPDATE SET {LCA}")
        conn.commit()
        total += cur.rowcount
        log(f"  {src}.{table} ids ({a:,}, {b:,}]: {cur.rowcount:,} inserted or updated (sum {total:,})")
    return total


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--archive", action="append", default=[])
    ap.add_argument("--since-id", type=int, required=True, help="target prices max(id) before the first merge")
    ap.add_argument("--gas-since-id", type=int, default=0)
    ap.add_argument("--step", type=int, default=2_000_000, help="id window per commit")
    ap.add_argument("--min-free-gb", type=float, default=2.0)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    conn = sqlite3.connect(args.target)
    conn.execute("PRAGMA journal_size_limit = 268435456")
    conn.execute("PRAGMA cache_size = -1000000")
    conn.execute(f"ATTACH 'file:{args.source}?mode=ro' AS v")
    srcs = ["v"]
    for i, a in enumerate(args.archive):
        conn.execute(f"ATTACH 'file:{a}?mode=ro' AS a{i}")
        srcs.append(f"a{i}")
    log(f"{'APPLY' if args.apply else 'DRY RUN'}: target {args.target}, free {free_gb(args.target):.1f} GB")

    before = conn.execute("SELECT COUNT(*), MAX(id) FROM main.prices").fetchone()
    log(f"target prices before: {before[0]:,} rows, max id {before[1]:,}")

    # 1. reference tables (small)
    for t in REPLACE_TABLES:
        n = conn.execute(f"SELECT COUNT(*) FROM v.{t}").fetchone()[0]
        if args.apply:
            conn.execute(f"INSERT OR REPLACE INTO main.{t} SELECT * FROM v.{t}")
        log(f"{t}: {n:,} VPS rows {'replaced/added' if args.apply else 'to replace/add'}")
    if args.apply:
        conn.execute("""CREATE TABLE IF NOT EXISTS price_daily_min (
            price_date TEXT NOT NULL, product_id INTEGER NOT NULL, network_id TEXT NOT NULL,
            min_price REAL NOT NULL, PRIMARY KEY (price_date, product_id, network_id)) WITHOUT ROWID""")
        conn.execute("""INSERT INTO main.price_daily_min SELECT * FROM v.price_daily_min WHERE true
            ON CONFLICT(price_date, product_id, network_id) DO UPDATE SET min_price = MIN(min_price, excluded.min_price)""")
        conn.execute("INSERT OR IGNORE INTO main.price_flags SELECT * FROM v.price_flags")
        conn.commit()

    # 2. gas_prices: new rows, then last_checked_at on old rows (small table)
    hi = conn.execute("SELECT MAX(id) FROM v.gas_prices").fetchone()[0] or 0
    n = batched_insert(conn, "v", "gas_prices", GAS_COLS, "product_id, station_id, price_date",
                       args.gas_since_id, hi, 10_000_000, args.apply, args.min_free_gb, args.target)
    log(f"gas_prices: {n:,} new rows {'' if args.apply else '(would insert)'}")
    if args.apply:
        cur = conn.execute("""UPDATE main.gas_prices SET last_checked_at = s.last_checked_at
            FROM v.gas_prices s WHERE s.id = gas_prices.id AND s.last_checked_at > COALESCE(gas_prices.last_checked_at, '')""")
        conn.commit()
        log(f"gas_prices: last_checked_at moved forward on {cur.rowcount:,} old rows")

    # 3. prices: the VPS snapshot first, then each archive
    for s in srcs:
        hi = conn.execute(f"SELECT MAX(id) FROM {s}.prices").fetchone()[0] or 0
        n = batched_insert(conn, s, "prices", PRICE_COLS, "product_id, store_id, price_date",
                           args.since_id, hi, args.step, args.apply, args.min_free_gb, args.target)
        log(f"prices from {s}: {n:,} rows with a new id {'inserted or key-updated' if args.apply else '(candidates; key matches are not added)'}")

    # 4. prices_current: the VPS is the current state; local-only pairs stay
    # Full dump: replaces the whole table. Delta source (update.sh): only the delta rows are
    # replaced; the rest of the target stays. Both are INSERT OR REPLACE by primary key.
    lo, hi = conn.execute("SELECT MIN(product_id), MAX(product_id) FROM v.prices_current").fetchone()
    if lo is None:
        lo, hi = 0, -1  # empty source table: nothing to do
    step = max(1, (hi - lo) // 40 + 1)
    total = 0
    for a in range(lo, hi + 1, step):
        if not args.apply:
            break
        if free_gb(args.target) < args.min_free_gb:
            raise SystemExit(f"STOP: free space < {args.min_free_gb} GB at prices_current product {a}; re-run to resume")
        cur = conn.execute("INSERT OR REPLACE INTO main.prices_current SELECT * FROM v.prices_current "
                           "WHERE product_id >= ? AND product_id < ?", (a, a + step))
        conn.commit()
        total += cur.rowcount
    log(f"prices_current: {total:,} rows replaced/added" if args.apply else "prices_current: replace from VPS (skipped in dry run)")

    # 4b. Delta source only (update.sh): pc_lca holds (product_id, store_id, last_checked_at) of rows whose
    # price state did not change; move last_checked_at forward on the target rows.
    if conn.execute("SELECT 1 FROM v.sqlite_master WHERE name = 'pc_lca'").fetchone():
        n, lo2, hi2 = conn.execute("SELECT COUNT(*), MIN(product_id), MAX(product_id) FROM v.pc_lca").fetchone()
        if args.apply and n:
            moved = 0
            step2 = max(1, (hi2 - lo2) // 40 + 1)  # one commit per product window: a small journal
            for a in range(lo2, hi2 + 1, step2):
                if free_gb(args.target) < args.min_free_gb:
                    raise SystemExit(f"STOP: free space < {args.min_free_gb} GB at pc_lca product {a}; re-run to resume")
                cur = conn.execute("""UPDATE main.prices_current SET last_checked_at = s.last_checked_at
                    FROM v.pc_lca s WHERE s.product_id = prices_current.product_id AND s.store_id = prices_current.store_id
                    AND s.product_id >= ? AND s.product_id < ?
                    AND s.last_checked_at > COALESCE(prices_current.last_checked_at, '')""", (a, a + step2))
                conn.commit()
                moved += cur.rowcount
            log(f"prices_current: last_checked_at moved forward on {moved:,} of {n:,} narrow delta rows")
        elif not args.apply:
            log(f"prices_current: {n:,} narrow (last_checked_at only) delta rows would be applied")

    after = conn.execute("SELECT COUNT(*), MAX(id) FROM main.prices").fetchone()
    log(f"target prices after: {after[0]:,} rows (+{after[0] - before[0]:,}), max id {after[1]:,}; free {free_gb(args.target):.1f} GB")
    conn.close()


if __name__ == "__main__":
    main()
