#!/usr/bin/env bash
# Rebuild the whole analytics site from a source DB, then run the deploy DRY RUN.
#
#   analytics/refresh.sh --src PATH [--from STAGE] [--deploy] [--debug]
#
# Source only: this script does NOT merge new VPS rows into the full-history DB.
# That step needs the owner and `merge_vps_snapshot.py`. Pass the merged DB as --src.
# The builders open --src read-only. The script writes nothing outside data/ and analytics/site/.
#
# Stages (order from docs/analytics-methods.md, "Scope and category correction"):
#   panel cpi l3_scan l3_posts l3_attr l3_categ json geo_scan geo_derive json_l2 json_l3 deploy
# --from STAGE resumes at STAGE after a failure (all stages from there on run).
# --deploy passes --go to scripts/deploy-analytics.sh (real upload). Run it only with the owner's yes.
# Without --deploy the last stage is a dry run. Host and root come from .env; they are never printed.
# A stage stops when free space on / is below MIN_FREE_GB (default 8).
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
cd "$here"

src=""; from="panel"; go=""; dbg=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --src) src=${2:-}; shift 2 ;;
    --from) from=${2:-}; shift 2 ;;
    --deploy) go="--go"; shift ;;
    --debug) dbg="--debug"; shift ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
[[ -n "$src" && -f "$src" ]] || { echo "need --src PATH to an existing source DB" >&2; exit 2; }
min_free_gb=${MIN_FREE_GB:-8}
py="$here/.venv/bin/python"   # direct path: the venv activate script may hold a stale path
[[ -x "$py" ]] || { echo "no $py (create the venv first)" >&2; exit 2; }

stages="panel cpi l3_scan l3_posts l3_attr l3_categ json geo_scan geo_derive json_l2 json_l3 deploy"
case " $stages " in *" $from "*) ;; *) echo "unknown stage: $from (one of: $stages)" >&2; exit 2 ;; esac

run_stage() {
  case "$1" in
    # The stage DB (~4 GB) is only a cache for build_panel.py --reuse-stage: free the disk.
    panel)      "$py" analytics/build_panel.py --db "$src" $dbg && rm -f data/analytics_stage.db ;;
    cpi)        "$py" fetch_official_cpi.py --db data/analytics.db $dbg ;;
    l3_scan)    "$py" analytics/build_l3.py --db "$src" --scan $dbg ;;
    l3_posts)   "$py" analytics/build_l3.py --posts $dbg ;;
    l3_attr)    "$py" analytics/build_l3.py --attr $dbg ;;
    l3_categ)   "$py" analytics/build_l3.py --categ $dbg ;;
    json)       "$py" analytics/build_json.py $dbg ;;
    geo_scan)   "$py" analytics/build_geo.py --db "$src" --scan $dbg ;;
    geo_derive) "$py" analytics/build_geo.py --derive $dbg ;;
    json_l2)    "$py" analytics/build_json_l2.py $dbg ;;
    json_l3)    "$py" analytics/build_json_l3.py $dbg ;;
    deploy)     scripts/deploy-analytics.sh $go ;;
  esac
}

t_all=$(date +%s); started=0; summary=""
for st in $stages; do
  [[ "$st" == "$from" ]] && started=1
  [[ $started == 1 ]] || continue
  free_gb=$(df -k / | awk 'NR==2 {print int($4/1048576)}')
  (( free_gb >= min_free_gb )) || { echo "STOP before $st: ${free_gb} GB free on /, need $min_free_gb GB" >&2; exit 1; }
  echo "=== $st ($(date +%H:%M:%S), ${free_gb} GB free)"
  t0=$(date +%s)
  run_stage "$st"
  dt=$(( $(date +%s) - t0 ))
  summary="$summary$(printf '  %-11s %5ds\n' "$st" "$dt")
"
  echo "=== $st done in ${dt}s"
done
printf 'TIMINGS\n%s  %-11s %5ds\n' "$summary" total "$(( $(date +%s) - t_all ))"
