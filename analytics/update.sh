#!/usr/bin/env bash
# One command: new VPS rows -> full-history DB -> analytics site (dry-run deploy).
#
#   analytics/update.sh [--go] [--geana] [--from STAGE] [--to STAGE] [--target PATH] [--src-local PATH]
#                       [--delta PATH] [--step N] [--no-quick-check] [--debug]
#
# Stages: export merge verify refresh geana
#   export   Read only the new rows from the VPS (read-only, short windows, nothing written on the
#            VPS) into data/update/vps-delta-<date>.db on the Mac. --src-local PATH reads a local
#            SQLite file instead of the VPS (tests). It also copies the VPS retention archives of
#            every run since the cut into data/update/archive/ (kept) and restores them into
#            vps-delta-<date>-archive.db: retention deletes some new ids before the next pull.
#   merge    merge_vps_snapshot.py into the full DB. Dry run unless --go.
#   verify   quick_check, delta keys missing in the target (must be 0), max(fetched_at), counts.
#   refresh  analytics/refresh.sh --src <full DB>. The deploy there is a dry run, never --deploy.
#   geana    (only with --geana) copy the full DB to geana with sha256 and swap names. Dry run
#            unless --go. Deletes nothing on geana.
# --from STAGE resumes at STAGE; --to STAGE stops after STAGE. Without --go the script stops after the merge dry run.
# The VPS is read through ssh with `sqlite3 -readonly`. Host and path come from .env, never printed:
#   VPS_SSH=   (user@host)        VPS_DATA=   (directory of the VPS prices.db)
# Guards: / needs >= 8 GB free; the target volume needs delta size x 3 + 2 GB; nothing may hold the
# target open (lsof). --debug prints more.
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
cd "$here"

target=/Volumes/DCx2/tmp/prices-full-merge.db
geana_dir=/Volumes/geana/bckpz/WRK/gov2/monitorulpreturilor/data
from=export; to=geana; go=0; geana=0; src_local=""; delta=""; step=1000000; qcheck=1; dbg=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --go) go=1; shift ;;
    --geana) geana=1; shift ;;
    --from) from=${2:-}; shift 2 ;;
    --to) to=${2:-}; shift 2 ;;
    --target) target=${2:-}; shift 2 ;;
    --src-local) src_local=${2:-}; shift 2 ;;
    --delta) delta=${2:-}; shift 2 ;;
    --step) step=${2:-}; shift 2 ;;
    --geana-dir) geana_dir=${2:-}; shift 2 ;;
    --no-quick-check) qcheck=0; shift ;;
    --debug) dbg=1; shift ;;
    -h|--help) sed -n '2,22p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
py="$here/.venv/bin/python"
[[ -x "$py" ]] || { echo "no $py (create the venv first)" >&2; exit 2; }
[[ -f "$here/.env" ]] && { set -a; . "$here/.env"; set +a; }
stages="export merge verify refresh geana"
for x in "$from" "$to"; do
  case " $stages " in *" $x "*) ;; *) echo "unknown stage: $x (one of: $stages)" >&2; exit 2 ;; esac
done
[[ -f "$target" ]] || { echo "target DB not found: $target" >&2; exit 2; }

log() { echo "$(date +%H:%M:%S) $*" >&2; }
dbg() { (( dbg )) && log "[debug] $*" || true; }
die() { log "STOP: $*"; exit 1; }
free_gb() { df -k "$1" | awk 'NR==2 {print int($4/1048576)}'; }
need_root_space() { (( $(free_gb /) >= 8 )) || die "$(free_gb /) GB free on /, need 8 GB"; }
tgt() { sqlite3 "file:$target?immutable=1" "$1"; }   # only while nothing writes the target
tgt_rw() { sqlite3 -readonly "$target" "$1"; }

mkdir -p data/update
[[ -n "$delta" ]] || delta="data/update/vps-delta-$(date +%F).db"
archive_db="${delta%.db}-archive.db"   # rows that VPS retention already deleted (see export_archives)

check_target_closed() {
  local open; open=$(lsof "$target" "$target-wal" 2>/dev/null | tail -n +2 || true)
  [[ -z "$open" ]] || die "the target DB is open: $(echo "$open" | awk '{print $1, $2}' | head -3 | tr '\n' ';')"
}

# ---- source access: run an SQL script (stdin) on the VPS DB (read-only) or on a local file ----
vps_sql() {
  if [[ -n "$src_local" ]]; then
    sqlite3 -readonly "$src_local"
  else
    [[ -n "${VPS_SSH:-}" && -n "${VPS_DATA:-}" ]] || die "set VPS_SSH and VPS_DATA in .env (or use --src-local PATH)"
    local err; err=$(mktemp)
    if ! ssh -C -o BatchMode=yes -o ConnectTimeout=15 "$VPS_SSH" "sqlite3 -readonly '$VPS_DATA/prices.db'" 2>"$err"; then
      log "VPS read failed: $(sed -e "s|$VPS_SSH|<vps>|g" -e "s|${VPS_SSH#*@}|<vps>|g" -e "s|$VPS_DATA|<data>|g" "$err" | head -3)"
      rm -f "$err"; return 1
    fi
    rm -f "$err"
  fi
}
vps_val() { printf '%s\n' "$1" | vps_sql; }

# export_window <table> <select-sql> [nohdr] : stream INSERT statements into the delta in one
# transaction. With headers the INSERT names its columns (safe for SELECT *); "nohdr" is for explicit
# column lists in the delta's column order and saves ~40 % of the bytes (pc_lca has ~18M rows).
export_window() {
  local table=$1 sql=$2 hdr=on t0 n
  [[ "${3:-}" == nohdr ]] && hdr=off
  need_root_space
  t0=$(date +%s)
  dbg "window $table: $sql"
  ( echo "BEGIN;"
    printf '.headers %s\n.mode insert %s\n%s\n' "$hdr" "$table" "$sql" | vps_sql || { echo "ROLLBACK;"; exit 1; }
    echo "COMMIT;" ) | sqlite3 -bail "$part"
  n=$(sqlite3 "$part" "SELECT COUNT(*) FROM $table")
  log "  $table: $(( $(date +%s) - t0 ))s, delta now $n rows"
}

# export_archives <run id YYYYMMDDTHHMM>: VPS retention deletes rows with an old price_date the day
# after they arrive (for example sentinel re-inserts), so some new ids exist only in the retention
# archives data/archive/prices-YYYY-MM.<run>.sql.gz. Copy the files of every run since the cut into
# <delta dir>/archive/ (kept: they are the only copy of those rows) and restore them into one DB.
# A file holds CREATE TABLE IF NOT EXISTS + INSERT OR IGNORE, so a re-load is harmless.
export_archives() {
  local since_run=$1 dir files f sdir="" adb="$archive_db.part"
  dir="$(dirname "$delta")/archive"
  mkdir -p "$dir"; rm -f "$adb" "$archive_db"
  if [[ -n "$src_local" ]]; then
    sdir="$(dirname "$src_local")/archive"
    [[ -d "$sdir" ]] || { log "  archives: none ($sdir does not exist)"; return 0; }
    files=$(cd "$sdir" && ls prices-*.sql.gz 2>/dev/null || true)
  else
    files=$(ssh -C -o BatchMode=yes -o ConnectTimeout=15 "$VPS_SSH" "cd '$VPS_DATA/archive' && ls prices-*.sql.gz" 2>/dev/null) \
      || die "VPS archive listing failed"
  fi
  # prices-2026-10.20261206T1200.sql.gz -> field 2 is the run id
  files=$(echo "$files" | awk -F. -v s="$since_run" 'NF == 4 && $2 >= s')
  [[ -n "$files" ]] || { log "  archives: no retention run since $since_run"; return 0; }
  log "  archives: $(echo "$files" | wc -l | tr -d ' ') files from retention runs since $since_run"
  if [[ -n "$src_local" ]]; then
    echo "$files" | rsync -a --ignore-existing --files-from=- "$sdir/" "$dir/"
  else
    echo "$files" | rsync -a -z --ignore-existing --files-from=- -e "ssh -o BatchMode=yes" \
      "$VPS_SSH:$VPS_DATA/archive/" "$dir/" 2>/dev/null || die "VPS archive copy failed"
  fi
  while read -r f; do
    gzip -cd "$dir/$f" | sqlite3 -bail "$adb" || die "restore of $dir/$f failed"
  done <<< "$files"
  mv -f "$adb" "$archive_db"
  log "  archive DB ready: $archive_db, $(sqlite3 "$archive_db" 'SELECT COUNT(*) FROM prices') rows"
}

stage_export() {
  check_target_closed
  need_root_space
  local since gas_since tail_max cut gas_cut
  since=$(tgt "SELECT MAX(id) FROM prices")
  gas_since=$(tgt "SELECT COALESCE(MAX(id),0) FROM gas_prices")
  # Newest write time in the target tail (an id range, so it is fast). The prices_current delta uses
  # it minus 1 day as a safe margin. A scan of target prices_current for MAX(last_checked_at) would
  # read ~3 GB from the USB disk on every run.
  tail_max=$(tgt "SELECT MAX(MAX(fetched_at), MAX(COALESCE(last_checked_at,''))) FROM prices WHERE id > $since - 2000000")
  cut=$(date -j -v-1d -f '%Y-%m-%dT%H:%M:%S' "${tail_max:0:19}" '+%Y-%m-%dT%H:%M:%S')
  gas_cut=$(tgt "SELECT COALESCE(MAX(COALESCE(last_checked_at, fetched_at)),'') FROM gas_prices WHERE id > $gas_since - 100000")
  log "target: prices max id $since, gas max id $gas_since, tail time $tail_max, prices_current cut $cut"
  part="$delta.part"; rm -f "$part" "$part-wal" "$part-shm"
  "$py" -c "import db; db.init_db('$part').close()"
  sqlite3 "$part" "PRAGMA journal_mode=OFF" >/dev/null
  sqlite3 "$part" "DROP INDEX IF EXISTS idx_prices_current_store; DROP INDEX IF EXISTS idx_prices_date;" 2>/dev/null || true
  sqlite3 "$part" "CREATE TABLE IF NOT EXISTS pc_lca (product_id INTEGER NOT NULL, store_id INTEGER NOT NULL, last_checked_at TEXT, PRIMARY KEY (product_id, store_id)) WITHOUT ROWID"

  local pcols="id, product_id, store_id, price, price_date, promo, brand, unit, retail_categ_id, retail_categ_name, fetched_at, last_checked_at"
  local gcols="id, product_id, station_id, price, price_date, fetched_at, last_checked_at"
  local vmax; vmax=$(vps_val "SELECT COALESCE(MAX(id),0) FROM prices;")
  log "source: prices max id $vmax (window $step ids)"
  # 1. small tables, whole
  for t in retail_networks uats categories products stores gas_networks gas_products gas_stations official_cpi runs price_daily_min price_flags; do
    export_window "$t" "SELECT * FROM $t;"
  done
  # 2. gas_prices: new rows + old rows re-checked since the target's newest check
  export_window gas_prices "SELECT $gcols FROM gas_prices WHERE id > $gas_since OR COALESCE(last_checked_at,'') > '$gas_cut';"
  # 3. prices: new ids, in short windows (one read transaction per window on the VPS)
  local a=$since b
  while (( a < vmax )); do
    b=$(( a + step )); (( b > vmax )) && b=$vmax
    export_window prices "SELECT $pcols FROM prices WHERE id > $a AND id <= $b;" nohdr
    a=$b
  done
  # 4. prices_current. A store fetch bumps last_checked_at on every product of the store, so the
  #    last_checked_at delta is most of the table. Rows whose price state is unchanged since the cut
  #    (last_changed_at and first_seen_at <= cut) go as 3 narrow columns into pc_lca; the others as
  #    full rows. Windows by product_id.
  local lo hi pstep pa
  read -r lo hi < <(vps_val "SELECT MIN(product_id) || ' ' || MAX(product_id) FROM prices_current;")
  pstep=$(( (hi - lo) / 40 + 1 ))
  for (( pa = lo; pa <= hi; pa += pstep )); do
    export_window prices_current "SELECT * FROM prices_current WHERE product_id >= $pa AND product_id < $pa + $pstep AND COALESCE(last_checked_at,'') > '$cut' AND (COALESCE(last_changed_at,'') > '$cut' OR COALESCE(first_seen_at,'') > '$cut' OR last_changed_at IS NULL OR first_seen_at IS NULL);"
    export_window pc_lca "SELECT product_id, store_id, last_checked_at FROM prices_current WHERE product_id >= $pa AND product_id < $pa + $pstep AND COALESCE(last_checked_at,'') > '$cut' AND COALESCE(last_changed_at,'') <= '$cut' AND COALESCE(first_seen_at,'') <= '$cut' AND last_changed_at IS NOT NULL AND first_seen_at IS NOT NULL;" nohdr
  done
  sqlite3 "$part" "PRAGMA journal_mode=DELETE" >/dev/null
  # 5. retention archives of every run since the cut (rows already deleted on the VPS)
  export_archives "${cut:0:4}${cut:5:2}${cut:8:2}T${cut:11:2}${cut:14:2}"
  mv -f "$part" "$delta"
  log "delta ready: $delta ($(du -h "$delta" | cut -f1)); prices $(sqlite3 "$delta" 'SELECT COUNT(*) FROM prices'), prices_current full $(sqlite3 "$delta" 'SELECT COUNT(*) FROM prices_current') + narrow $(sqlite3 "$delta" 'SELECT COUNT(*) FROM pc_lca')"
}

since_prices() { tgt "SELECT MAX(id) FROM prices"; }

stage_merge() {
  [[ -f "$delta" ]] || die "no delta file: $delta (run the export stage)"
  check_target_closed
  need_root_space
  local dsize tfree since gas_since flag=""
  dsize=$(( $(stat -f %z "$delta") / 1073741824 + 1 ))
  tfree=$(free_gb "$target")
  (( tfree >= dsize * 3 + 2 )) || die "$tfree GB free on the target volume, need $(( dsize * 3 + 2 )) GB (delta $dsize GB x 3 + 2)"
  since=$(since_prices); gas_since=$(tgt "SELECT COALESCE(MAX(id),0) FROM gas_prices")
  (( go )) && flag="--apply"
  log "merge $([[ -n $flag ]] && echo APPLY || echo 'DRY RUN') (since-id $since, gas $gas_since, target volume ${tfree} GB free)"
  mkdir -p data/update
  local arch=(); [[ -f "$archive_db" ]] && arch=(--archive "$archive_db")
  "$py" merge_vps_snapshot.py --target "$target" --source "$delta" ${arch[@]+"${arch[@]}"} --since-id "$since" \
        --gas-since-id "$gas_since" --min-free-gb 2 $flag | tee "data/update/merge-$(date +%F).log"
  if (( ! go )); then
    log "dry run: nothing was merged. Add --go to merge, verify and refresh."
    exit 0
  fi
}

stage_verify() {
  [[ -f "$delta" ]] || die "no delta file: $delta"
  local t0 r
  if (( qcheck )); then
    t0=$(date +%s)
    r=$(tgt_rw "PRAGMA quick_check" | head -1)
    log "quick_check: $r ($(( $(date +%s) - t0 ))s)"
    [[ "$r" == "ok" ]] || die "quick_check failed"
  else
    log "quick_check skipped (--no-quick-check)"
  fi
  # Delta keys missing in the target must be 0; so must differing prices_current rows.
  r=$(sqlite3 -readonly "$target" "ATTACH '$delta' AS d;
    SELECT 'prices_missing', COUNT(*) FROM d.prices s WHERE NOT EXISTS (SELECT 1 FROM main.prices t WHERE t.product_id=s.product_id AND t.store_id=s.store_id AND t.price_date=s.price_date);
    SELECT 'gas_missing', COUNT(*) FROM d.gas_prices s WHERE NOT EXISTS (SELECT 1 FROM main.gas_prices t WHERE t.product_id=s.product_id AND t.station_id=s.station_id AND t.price_date=s.price_date);
    SELECT 'pc_missing', COUNT(*) FROM d.prices_current s WHERE NOT EXISTS (SELECT 1 FROM main.prices_current t WHERE t.product_id=s.product_id AND t.store_id=s.store_id);
    SELECT 'pc_differs', COUNT(*) FROM d.prices_current s JOIN main.prices_current t USING (product_id, store_id) WHERE t.price IS NOT s.price OR t.last_checked_at IS NOT s.last_checked_at;
    SELECT 'pc_lca_missing', COUNT(*) FROM d.pc_lca s WHERE NOT EXISTS (SELECT 1 FROM main.prices_current t WHERE t.product_id=s.product_id AND t.store_id=s.store_id);
    SELECT 'pc_lca_behind', COUNT(*) FROM d.pc_lca s JOIN main.prices_current t USING (product_id, store_id) WHERE COALESCE(t.last_checked_at,'') < COALESCE(s.last_checked_at,'');")
  if [[ -f "$archive_db" ]]; then
    r="$r
$(sqlite3 -readonly "$target" "ATTACH '$archive_db' AS a;
    SELECT 'archive_missing', COUNT(*) FROM a.prices s WHERE NOT EXISTS (SELECT 1 FROM main.prices t WHERE t.product_id=s.product_id AND t.store_id=s.store_id AND t.price_date=s.price_date);")"
  fi
  echo "$r" | sed 's/^/  /'
  echo "$r" | awk -F'|' '$2 != 0 {bad=1} END {exit bad}' || die "verify found missing or differing rows (above); the refresh did not run"
  local dmax tmax
  dmax=$(sqlite3 "$delta" "SELECT MAX(fetched_at) FROM prices")
  tmax=$(tgt_rw "SELECT MAX(fetched_at) FROM prices WHERE id > $(sqlite3 "$delta" 'SELECT MIN(id) FROM prices') - 1")
  log "max(fetched_at): delta $dmax, target $tmax"
  [[ -z "$dmax" || "$dmax" == "$tmax" ]] || die "max(fetched_at) differs"
  log "rows: target prices $(tgt_rw 'SELECT COUNT(*) FROM prices'), max id $(tgt_rw 'SELECT MAX(id) FROM prices'); merge log: $(grep -h 'target prices' "data/update/merge-$(date +%F).log" 2>/dev/null | tr '\n' ' ')"
  log "verify OK"
}

stage_refresh() {
  analytics/refresh.sh --src "$target" $( (( dbg )) && echo --debug || true )
}

stage_geana() {
  (( geana )) || { log "geana stage skipped (add --geana)"; return 0; }
  local g=$geana_dir new prev
  new=$g/prices.db.new; prev=$g/prices.db.prev
  [[ -d "$g" ]] || die "geana directory not found: $g"
  check_target_closed
  for f in "$g/prices.db" "$g/prices.db-wal" "$g/prices.db-shm"; do
    [[ -z "$(lsof "$f" 2>/dev/null)" ]] || die "$f is open"
  done
  [[ ! -s "$target-wal" ]] || die "the target has an unmerged WAL file; run the verify stage first"
  [[ ! -e "$new" ]] || die "$new exists (an older copy was cut short); the owner deletes it, then --from geana"
  [[ ! -e "$g/prices.db-wal" && ! -e "$g/prices.db-shm" ]] || die "WAL or shm file beside geana prices.db; the owner decides"
  if [[ -e "$prev" ]]; then
    die "an older previous copy exists: $prev ($(du -h "$prev" | cut -f1)). The owner deletes it, then runs --from geana. Nothing was deleted."
  fi
  local size gfree; size=$(stat -f %z "$target"); gfree=$(free_gb "$g")
  (( gfree * 1073741824 > size + 5368709120 )) || die "geana has $gfree GB free, needs $(( size / 1073741824 + 5 ))"
  if (( ! go )); then
    log "geana DRY RUN: would copy $(du -h "$target" | cut -f1) to $new (one read, sha256 on the fly), verify,"
    log "  then rename $g/prices.db -> prices.db.prev and the new file -> prices.db. Nothing deleted. Add --go."
    return 0
  fi
  log "geana copy $(du -h "$target" | cut -f1) (one read of the target, sha256 on the fly)"
  local t0 sha_src sha_new
  t0=$(date +%s)
  sha_src=$(cat "$target" | tee "$new" | shasum -a 256 | cut -d' ' -f1)
  log "copy done in $(( $(date +%s) - t0 ))s; sha256 $sha_src"
  t0=$(date +%s)
  sha_new=$(shasum -a 256 "$new" | cut -d' ' -f1)
  log "geana sha256 $sha_new ($(( $(date +%s) - t0 ))s)"
  [[ "$sha_src" == "$sha_new" && "$(stat -f %z "$target")" == "$(stat -f %z "$new")" ]] \
    || die "sha256 or size differs; nothing renamed, nothing deleted ($new stays; the owner deletes it)"
  echo "$sha_src  prices.db (full history, $(date +%F), merged by analytics/update.sh)" > "$g/sha256-prices.db.txt"
  mv "$g/prices.db" "$prev"
  mv "$new" "$g/prices.db"
  log "swap done: $(ls "$g" | grep -c prices.db) prices.db files on geana (prices.db, prices.db.prev, older copies untouched)"
}

t_all=$(date +%s); started=0; summary=""
for st in $stages; do
  [[ "$st" == "$from" ]] && started=1
  [[ $started == 1 ]] || continue
  need_root_space
  echo "=== $st ($(date +%H:%M:%S), $(free_gb /) GB free on /)"
  t0=$(date +%s)
  "stage_$st"
  dt=$(( $(date +%s) - t0 ))
  summary="$summary$(printf '  %-8s %5ds\n' "$st" "$dt")
"
  echo "=== $st done in ${dt}s"
  [[ "$st" == "$to" ]] && break
done
printf 'TIMINGS\n%s  %-8s %5ds\n' "$summary" total "$(( $(date +%s) - t_all ))"
