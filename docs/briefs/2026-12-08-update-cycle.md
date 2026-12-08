# Brief — update cycle: VPS rows → full-history DB → site

Status: READY. Written 2026-12-08 by Opus (session mp-local-analytics). Builder: Sonnet.
The owner approved on 2026-12-08 ("da-i bataie") a one-command cycle that keeps alimente.gov2.ro fresh.

Today the site data stops at 2026-12-05. Each update is a chain of manual steps (see `docs/briefs/2026-12-05-local-merge-plan.md`): a full VPS dump, a 17-min restore, the merge, the refresh, a copy to geana.

Read first:
- `docs/briefs/2026-12-05-local-merge-plan.md` (the merge rules, the id lineage, the measured numbers);
- `merge_vps_snapshot.py`, `scripts/sync_from_vps.sh`, `analytics/refresh.sh`, `scripts/deploy-analytics.sh`;
- `docs/backlog.md`, the `retention.lock` line (Waits for owner);
- the swap script that ran on 2026-12-07: `/private/tmp/claude-501/s/613301870458/scratchpad/swap/swap.sh`.

## Facts (2026-12-08)

- Full history, the merge target: `/Volumes/DCx2/tmp/prices-full-merge.db`. It holds 18.8 GB, 67.4M `prices` rows and data to 2026-12-05. `prices` max(id) = 1,107,027,046. DCx2 is USB 2 (~30 MB/s) and has 20 GB free.
- The same file is on geana as `…/monitorulpreturilor/data/prices.db` (sha256 `fe21cf21…cbb4a09`). geana is USB 3, but it reads at ~29 MB/s and has 151 GB free.
- The VPS and the full DB share one id sequence. New rows = VPS `prices.id > target max(id)`. The same holds for `gas_prices`.
- The VPS `prices.db` is in WAL mode, and the fetcher writes to it all day. A long read transaction blocks the WAL checkpoint, so the WAL grows on a tight disk.
- The VPS retention job (45 days) is blocked by a stale `retention.lock`. After the owner removes the lock, retention deletes old rows and archives them in `data/archive/prices-YYYY-MM.<run>.sql.gz`. A weekly cycle merges the rows long before the 45-day cutoff. The archives are a safety net only.
- In this session, the auto-mode classifier denied SSH to the VPS. **You do not connect to the VPS.** The owner runs the first real pull.

## Design (decided)

Write `analytics/update.sh`. It has 5 stages. `--from STAGE` resumes. Each stage prints its time, and the script prints a total at the end.

1. **export.** Read only the new rows from the VPS, and stream them to the Mac. Write nothing on the VPS.
   - `prices` and `gas_prices` with `id > target max(id)`.
   - `prices_current` rows with `last_checked_at` > the max `last_checked_at` of the target. Caution: `db.propagate_last_checked` bumps `last_checked_at` for every product of a fetched store, so this delta can be most of the 18.3M rows. Measure on the target the share of rows checked in the last 7 days. If the delta is large, compare the cost with an export of only the columns that the analytics reads. Record the choice.
   - The full small tables (`REPLACE_TABLES` in `merge_vps_snapshot.py`, plus `price_daily_min` and `price_flags`).
   - Format: one SQLite file on the Mac, `data/update/vps-delta-<date>.db` (gitignored). Use `sqlite3 -readonly` on the VPS with `.mode insert`, or an equal streaming method that you measure. Do not create a temp file on the VPS.
   - Keep each read short. Export per table and per id window, so that no single transaction is long. Measure the time per window.
   - The host and the path come from `.env` keys `VPS_SSH` and `VPS_DATA`. Never print them. The owner adds the values. Write the keys without values in the header comment of the script, and in the methods doc.
   - `--src-local PATH` replaces the SSH step with a local SQLite file. Use it for every test.
2. **merge.** Run `merge_vps_snapshot.py --target <full DB> --source <delta> --since-id <target max id> --gas-since-id <…> --apply`.
   - Read the since-ids from the target at run time. Never hard-code them.
   - `merge_vps_snapshot.py` replaces `prices_current` from the source. With a delta source, that step must upsert only the delta rows. Check this, and change the script if it deletes or misses rows. Keep the full-dump path working.
3. **verify.** Use the checks of the merge plan:
   - `quick_check` (or a cheaper check that you measure and justify);
   - 0 delta keys missing in the target;
   - max(`fetched_at`) = the delta max;
   - row counts before and after.
   On a failure, stop before the refresh.
4. **refresh.** Run `analytics/refresh.sh --src <full DB>`. This is a dry-run deploy, never `--deploy` from this script.
5. **geana** (opt-in, `--geana`). Copy the full DB to geana with sha256, as `swap.sh` does: one read, `tee`, then a second sha256 on geana, compare, rename.
   - Keep `prices.db` and one previous copy (`prices.db.prev`). Before the rename, if an older previous copy exists, stop and print what the owner must delete. Never delete a file on geana.
   - The `prices.db.pre-merge-2026-10-29` file stays. The owner decides about it.

Guards:
- Stop if free space on DCx2 < delta size × 3 + 2 GB, or if `/` < 8 GB.
- Stop if `lsof` shows the target open.
- `--debug` gives verbose logs.
- Dry run by default for the merge and the geana stages: without `--go` they print what they would do.

## Tests (no VPS)

- Make a synthetic delta from the target itself. Copy a small set of rows with ids > max into a test DB, then merge it into a **small synthetic target**. Never merge test data into `prices-full-merge.db`.
- Check idempotency: a second run adds 0 rows.
- Check `--from` resume after a forced failure in merge and verify.
- Check the export SQL with `--src-local` on a test DB. Measure the time per window on a copy that has a realistic size (for example 2M rows). Do not read the full 18.8 GB DB more than once.
- Do **not** run the `refresh` stage. Another agent changes the analytics builders in parallel (brief `2026-12-08-analytics-corrections.md`). Opus runs the full refresh after both agents finish.

## Docs and process

- Replace the "Actualizare" section of `docs/analytics-methods.md` with the cycle, and give the first-run command for the owner.
- Add `data/update/` to `.gitignore`.
- Backlog:
  - `[~]` for the cycle, until the owner's first real pull;
  - a `Waits for owner:` line: add `VPS_SSH` and `VPS_DATA` to `.env`, then run `analytics/update.sh --go` once;
  - an open line: schedule the cycle (launchd, weekly), after the first manual run.
- Add an activity-log entry with Done / Hard / Decided and the measured times.
- Rules:
  - Do not change `db.py`, the fetchers, `generate_site.py` or `site/`.
  - No push, no deploy, no SSH.
  - Commit locally on `main`, only your files. Name each path in `git add`; never use `git add -A`.
- At the end: beep, `say`, and a report in ≤ 12 lines.
