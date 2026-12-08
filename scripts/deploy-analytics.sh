#!/usr/bin/env bash
# Upload analytics/site/ (HTML + data/, data not in git) as a new release, then switch
# the `current` symlink to it. DRY RUN unless --go is given.
# Never run with --go without the owner's explicit authorization.
# Adapted from tempo-ins-dump/scripts/deploy-static.sh (the GOV2 model, per Zeus 2026-12-06).
#
#   scripts/deploy-analytics.sh [--go]                       # host and root from .env
#   scripts/deploy-analytics.sh <user@host|local> <root> [--go]
#
# .env (gitignored): ANALYTICS_SSH=user@host, ANALYTICS_ROOT=alimente.gov2.ro
# Target "local" with an absolute root makes no SSH call (for tests).
#
# Remote layout (DreamHost: set the web directory of the subdomain to <root>/current):
#   <root>/releases/<YYYYMMDD-HHMM>-<commit12>/   one release; unchanged files are hard links to the previous one
#   <root>/current -> releases/<…>               switched atomically (ln -sfn + mv -T)
# Rollback: re-point `current` at the previous release. The script keeps two releases.
# DreamHost has a process limit: run one upload at a time.
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
site="${ANALYTICS_SITE:-$here/analytics/site}"   # override for tests
[[ -f "$here/.env" ]] && { set -a; . "$here/.env"; set +a; }
if [[ $# -ge 2 && "$1" != "--go" ]]; then target=$1; root=$2; shift 2
else target=${ANALYTICS_SSH:-}; root=${ANALYTICS_ROOT:-}; fi
go=${1:-}
[[ -n "$target" && -n "$root" ]] || { echo "need <user@host|local> <root>, or ANALYTICS_SSH and ANALYTICS_ROOT in .env" >&2; exit 2; }

# --- gate -------------------------------------------------------------------
fail() { echo "GATE FAIL: $*" >&2; exit 1; }
cd "$site"
pages=(index cost retele magazine variabilitate metodologie produse produs geografie disponibilitate promotii explorator populare marci)
for p in "${pages[@]}"; do [[ -f "$p.html" ]] || fail "missing $p.html"; done
[[ -f data/meta.json ]] || fail "missing data/meta.json"
code_ts=$(stat -f %m "$here"/analytics/*.py 2>/dev/null | sort -n | tail -1)   # newest builder file; JSON must be built after it
data_ts=$(stat -f %m data/meta.json 2>/dev/null || stat -c %Y data/meta.json)
(( data_ts >= code_ts )) || fail "data/meta.json is older than the newest builder analytics/*.py (rebuild the JSON)"
missing=$( { grep -ohE "get\\([\"'][A-Za-z0-9_-]+[\"']\\)" ./*.html app.js || true; } | sed -E "s/get\\([\"']//; s/[\"']\\)//" | sort -u \
  | while read -r f; do [[ -f "data/$f.json" ]] || echo "data/$f.json"; done)
[[ -z "$missing" ]] || fail "JSON loaded with get() but missing: $missing"
big=$(find . -type f -size +1024k)
[[ -z "$big" ]] || fail "file > 1 MB: $big"
nfiles=$(find . -type f | wc -l | tr -d ' ')
size=$(du -sk . | cut -f1)
echo "gate ok: ${#pages[@]} pages, $nfiles files, $((size / 1024)) MB"
cd "$here"

# --- release ----------------------------------------------------------------
commit=$(git rev-parse --short=12 HEAD)
[[ -z "$(git status --porcelain -- analytics/ ':!analytics/site/data')" ]] || echo "warning: uncommitted changes in analytics/"
rel="releases/$(date +%Y%m%d-%H%M)-$commit"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
python3 - "$site/data/meta.json" "$commit" "$nfiles" "$size" > "$stage/release.json" <<'EOF'
import json, sys, datetime
meta = json.load(open(sys.argv[1]))
print(json.dumps({"commit": sys.argv[2], "built_at": datetime.datetime.now().isoformat(timespec="seconds"),
                  "data_max_date": meta.get("last_day"), "files": int(sys.argv[3]),
                  "size_kb": int(sys.argv[4])}, indent=1))
EOF

if [[ "$target" == "local" ]]; then
  rsh() { bash -c "$1"; }; dest="$root"
else
  rsh() { ssh "$target" "$1"; }; dest="$target:$root"
fi
run() { if [[ "$go" == "--go" ]]; then echo "+ $*"; "$@"; else echo "(dry run) $*"; fi; }

prev=$(rsh "readlink '$root/current' 2>/dev/null || true")
echo "current release: ${prev:-none}; new: $rel"
run rsh "mkdir -p '$root/releases'"
# Hard-link unchanged files to the previous release: only changed files cross the wire.
# --checksum compares content, so a rebuild that only rewrites mtimes sends nothing;
# and unchanged files take no extra disk. The path is relative to the new release dir.
link=(); [[ -n "$prev" && "$prev" != "$rel" ]] && link=(--link-dest="../$(basename "$prev")")
run rsync -a --checksum --delete --stats ${link[@]+"${link[@]}"} "$site/" "$dest/$rel/"
run rsync -a "$stage/release.json" "$dest/$rel/release.json"
# Cloudflare keeps .js and .css for 30 days: give them a new URL in each release.
# perl -i writes a new file, so the hard links of the previous release stay intact.
run rsh "cd '$root/$rel' && perl -pi -e 's{\"\\./app\\.js\"}{\"./app.js?v=${rel#releases/}\"}g; s{href=\"style\\.css\"}{href=\"style.css?v=${rel#releases/}\"}g' *.html"
# mv -T is GNU; on a BSD local target fall back to ln -sfn (not atomic, test only).
run rsh "cd '$root' && ln -sfn '$rel' current.new && { mv -T current.new current 2>/dev/null || { rm -f current && mv current.new current; }; } && ls -l current"
if [[ -n "$prev" && "$prev" != "$rel" ]]; then
  run rsh "cd '$root/releases' && for d in *; do [ \"releases/\$d\" = '$rel' ] || [ \"releases/\$d\" = '$prev' ] || rm -rf -- \"\$d\"; done; ls -1"
fi
[[ "$go" == "--go" ]] || echo "dry run only: add --go to upload (needs the owner's explicit authorization)"
