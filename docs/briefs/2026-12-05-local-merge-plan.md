# Merge plan — VPS dump 2026-12-05 → local full `prices.db`

Status: DRAFT, waiting for measurements and owner approval. Method (SSD merge + file swap) agreed with clbdk-dev-0512; the swap needs owner approval. Written 2026-12-05 by session mp-local-0512.

## Inputs

| Role | Path | Notes |
|---|---|---|
| Full history (target) | `/Volumes/geana/bckpz/WRK/gov2/monitorulpreturilor/data/prices.db` | 15.7 GB, WAL mode, no `-wal`/`-shm` present, last written 2026-10-29 01:29. Zip of the same state beside it. |
| VPS snapshot (source) | `/Volumes/DCx2/backup/gov2-1/2026-12-05/sqlite-dumps/monitorulpreturilor_data_prices.db.sql.gz` | `.dump \| gzip`, ~1 GB. Restore from this SSD copy, not from the geana copy. |
| Scratch (SSD) | `/Volumes/DCx2/tmp/` | 58 GB free. |

Read-only access to the target: `sqlite3 "file:<path>?immutable=1"`. `mode=ro` and `-readonly` fail
because the file is in WAL mode and SQLite will not create the `-shm` file in read-only mode.
`immutable=1` is safe only while nothing writes the file.

## Schema facts (local, from `.schema`)

- `prices`: `id INTEGER PRIMARY KEY AUTOINCREMENT`, `UNIQUE(product_id, store_id, price_date)`, index `idx_prices_date`. There is no index on `fetched_at`.
- `prices_current`: PK `(product_id, store_id)`; `first_seen_at`, `last_checked_at`, `last_changed_at`.
- `gas_prices`: `UNIQUE(product_id, station_id, price_date)`.
- `price_daily_min` does **not** exist locally (added on the VPS after the slim). It is a small rollup that `build_cpi.py` reads.
- Writers in `db.py` use `ON CONFLICT(product_id, store_id, price_date) DO UPDATE SET last_checked_at = excluded.last_checked_at`. So on the VPS, a re-observed unchanged price updates `last_checked_at` on the existing row. It does not add a row.

## Disk constraint

geana is a USB HDD (HFS+, 90 % full). During the dump write it gave about 1 MB/s at 8–17 IOPS to SQLite. A merge into the 15.7 GB file in place does about 10M+ random unique-index lookups on that disk. That can take many hours, and an interruption leaves a large hot journal on the only full copy.

## Recommended method: merge on the SSD, then swap the file

1. **Restore** the dump to `DCx2/tmp/prices-vps-2026-12-05.db` (`-cmd "PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF"`). Run `PRAGMA quick_check`, row counts, `min/max(price_date)`, `max(fetched_at)`, `max(id)`.
2. **Copy** the local full DB to `DCx2/tmp/prices-full-merge.db` (one sequential read of geana; the original is not changed). Run `quick_check` on the copy.
3. **Measure** (read-only, on the SSD): rows to add, rows to update, the id overlap, and the `price_date` formats. See "Dedup rules".
4. **Owner approves** the numbers.
5. **Merge** into the SSD copy in one transaction (SQL below).
6. **Verify** on the SSD copy.
7. **Copy back** to geana as `prices.db.merged-2026-12-05`, compare sha256, then rename: `prices.db` → `prices.db.pre-merge-2026-10-29`, `prices.db.merged-2026-12-05` → `prices.db`. The old file stays as the safety copy until the owner deletes it.

Cost: geana needs about 20 GB more (195 GB free), and DCx2 needs about 35 GB at the peak (scratch 10.6 + copy 15.7 + growth + journal).
The original file is not opened for writing at any step.

## Dedup rules

- **Key:** `prices` rows match on `(product_id, store_id, price_date)`, the same UNIQUE key that the writers use. The merge never uses `price_date` for a range filter.
- **`price_date` format check (step 3):** the backlog says that legacy `DD.MM.YYYY` rows were migrated to ISO with `UPDATE OR REPLACE` (2026-07-07), and the HDD manifest shows ISO values (`2026-04-17 04:00`). Count the legacy-format rows on both sides. If one side has the legacy format and the other has the ISO twin, the UNIQUE key does not catch the pair. In that case, normalize the key before the anti-join.
- **The ~3.5M re-inserted rows (fetched_at 2026-10-30, price_date Apr–Aug):** most have the same key as an existing local row, so the merge only updates `last_checked_at`. Rows without a local twin are propagated copies (sentinel → store). Before `b5d7e56`, propagation wrote the same kind of row every day, so the local history already holds rows of this kind. Measure the count; see decision D3.
- **ids:** the VPS and local DB share one id sequence up to the slim. If every new VPS row has `id > local max(id)` and no id collides, keep the VPS ids (future merges can then use `id > last merged id`). If not, let the local DB assign new ids.

## Merge SQL (on the SSD copy; `v` = attached scratch DB)

```sql
ATTACH '/Volumes/DCx2/tmp/prices-vps-2026-12-05.db' AS v;
BEGIN;
-- reference tables: the VPS is newer
INSERT OR REPLACE INTO main.retail_networks SELECT * FROM v.retail_networks;
INSERT OR REPLACE INTO main.uats           SELECT * FROM v.uats;
INSERT OR REPLACE INTO main.categories     SELECT * FROM v.categories;
INSERT OR REPLACE INTO main.products       SELECT * FROM v.products;
INSERT OR REPLACE INTO main.stores (<explicit column list>) SELECT <same> FROM v.stores;
-- same for gas_networks, gas_products, gas_stations, official_cpi

-- prices: add new keys, keep the newest last_checked_at on existing keys
INSERT INTO main.prices (<cols incl. id if D2 = keep ids>)
  SELECT <cols> FROM v.prices ORDER BY product_id, store_id, price_date
  ON CONFLICT(product_id, store_id, price_date)
  DO UPDATE SET last_checked_at = MAX(COALESCE(last_checked_at,''), COALESCE(excluded.last_checked_at,''));
-- gas_prices: same pattern on (product_id, station_id, price_date)

-- prices_current: the VPS is the current state; keep local-only pairs (see D5)
INSERT OR REPLACE INTO main.prices_current SELECT * FROM v.prices_current;

-- runs, price_flags: append
INSERT OR IGNORE INTO main.runs SELECT * FROM v.runs;          -- same id lineage
INSERT OR IGNORE INTO main.price_flags (<cols>) SELECT <cols> FROM v.price_flags;

-- price_daily_min: create (db.init_db DDL) and fill, see D4
COMMIT;
```

The exact column lists come from the restored schema. SQLite requires a WHERE clause before `ON CONFLICT` in `INSERT … SELECT`, so the real statement uses `WHERE true`.

## Verification

- `PRAGMA quick_check` = ok (`integrity_check` too if time allows; it is fast on the SSD).
- `count(prices)` after = before + inserted; inserted = the measured number.
- Anti-join: every VPS `prices` key and `gas_prices` key exists in the merged DB (count = 0 missing).
- `max(fetched_at)` and `max(last_checked_at)` in the merged DB = the VPS values.
- Spot check: 5 random (product, store) pairs over the whole history, old + new rows in order.
- `count(prices_current)` ≥ VPS count; `price_daily_min` row count = VPS.
- After the copy back: sha256 of the geana file = sha256 of the SSD file.

## Measurements (2026-12-05, 17:30–19:20)

Restored VPS scratch: `/Volumes/DCx2/tmp/prices-vps-2026-12-05.db` (9.0 GB, restore 17 min, `quick_check` ok).
Schemas match column for column; only `price_daily_min` is missing locally.

| Item | Local full DB | VPS dump |
|---|---:|---:|
| `prices` max(id) | 1,010,201,522 | 1,107,027,046 |
| `prices` rows | (not counted yet) | 23,541,576 (ids from 946,524,808) |
| `prices` fetched_at | to 2026-10-28 | 2026-10-06 … 2026-12-05 |
| `gas_prices` max(id) | 878,149 | 1,052,080 (467,426 rows, not trimmed) |
| `runs` max(id) | 2,403 | 3,724 |

- **One id lineage:** the local max id equals the last VPS id with fetched_at 2026-10-28. So new rows = VPS `id > 1,010,201,522`: **15,601,564 rows** (1,876,902 with price_date < 2026-10-06).
- **Overlap:** 7,940,012 VPS rows have `id ≤ local max` (fetched 10-06…10-28). None has a newer `last_checked_at` than the local cutoff (the writers bump `prices_current`, not unchanged `prices` rows). D6 is moot.
- **price_date format:** all VPS values are ISO `YYYY-MM-DD HH:MM` (0 legacy rows). The local check needs the SSD copy.
- gas_prices: 84,613 new rows (`id > 878,149`); 127 old rows re-checked. runs: 1,321 new. prices_current: 727,058 pairs first seen after the cutoff.
- **Retention gap:** `retention_state.json` = `{cutoff 2026-10-06, max_id 1,100,462,672, 2026-11-20T17:34}`; `retention.lock` (pid 348679) from 17:32 is stale. A run with `--apply` probably deleted archived rows. Archived rows with `id > 1,010,201,522` are new to the local DB and are not in the dump. They come from the 7 archive files (20261120T1542). Measure: restore the archives to a scratch DB, then count `id > local max AND id NOT IN dump`.
- **geana link:** USB 1.1 Full Speed ("Up to 12 Mb/s"), ~1 MB/s. The owner removes the hub to fix it.

### Final measurements (SSD copy, 19:48–21:39, read-only)

The copy of the full DB: `/Volumes/DCx2/tmp/prices-full-merge.db`. Its `quick_check` = ok. sha256 of the original on geana:
`8d4584bbd495e13a99f55d6cc8b245a0e06a92e3ef9515434c24d47eb624ccaa`.

| Measure | Rows |
|---|---:|
| Local `prices` (ids 2,740 … 1,010,201,522; all ISO, 0 legacy `DD.MM.YYYY`) | 53,626,542 |
| Local `prices_current` / `gas_prices` / `stores` / `products` | 17,590,785 / 382,813 / 4,208 / 109,284 |
| Dump rows with a new id | 15,601,564 |
| … of which the key already exists locally (not added; 790,173 fetched 10-30 = sentinel re-inserts) | 1,834,634 |
| **Net new rows from the dump** | **13,766,930** |
| Archive rows with a new id | 3,495,995 |
| … not in the dump (deleted on the VPS) | 1,849,840 |
| … of these, key already exists locally (re-inserts that retention deleted again) | 1,843,042 |
| **Net new rows from the archive** (some can still match a dump key) | **≤ 6,798** |
| Archive rows whose key is in the dump under another id (churn) | 223,232 |
| Dump overlap rows (id ≤ local max) missing locally | 0 |
| New gas rows whose key exists locally | 0 |

Result: about **+13.77M `prices` rows → about 67.4M**. The ~3.5M re-inserted rows (1.83M in the dump + 1.84M in the archive) all have a local twin, so they add no duplicates. The merge only moves their `last_checked_at` forward. D3 and D6 are moot.

## Script: `merge_vps_snapshot.py`

Dry run by default; `--apply` writes. It commits per id window and stops if free space < `--min-free-gb`. A re-run is idempotent. It was tested on synthetic DBs that cover all cases above, including a re-run. Command for this merge:

```bash
.venv/bin/python3 merge_vps_snapshot.py --target /Volumes/DCx2/tmp/prices-full-merge.db \
  --source /Volumes/DCx2/tmp/prices-vps-2026-12-05.db --archive /Volumes/DCx2/tmp/prices-archive-20261120.db \
  --since-id 1010201522 --gas-since-id 878149 --apply
```

Space: the merge adds about 4 GB (13.8M rows at ~290 B/row with the indexes) plus a WAL of at most a few hundred MB per batch.

## Result (2026-12-05 22:06 → 2026-12-06 00:45; verified 02:29)

Merged copy: `/Volumes/DCx2/tmp/prices-full-merge.db` (18,770,460,672 B, WAL checkpointed). Log: `/Volumes/DCx2/tmp/merge-2026-12-05.log`.

| Check | Result |
|---|---|
| `quick_check` | ok |
| `prices` rows | 67,399,765 = 53,626,542 + 13,773,223 (13,766,930 dump + 6,293 archive) |
| `prices` ids / non-ISO `price_date` | 2,740 … 1,107,027,046 / 0 |
| max `fetched_at` / `last_checked_at` | 2026-12-05T00:00:50 = VPS |
| VPS keys missing / archive keys missing | 0 / 0 |
| `gas_prices` | 467,426 rows = VPS, 0 keys missing |
| `prices_current` | 18,317,843 = VPS, 0 rows differ (no local-only pairs existed) |
| `price_daily_min` / `stores` / `products` / `runs` | 12,933 / 4,238 / 111,004 / 3,724 |

Next (waits for the owner): copy to geana as `prices.db.merged-2026-12-05`, compare sha256, rename (keep the old file), then delete the two scratch DBs.
