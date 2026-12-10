#!/usr/bin/env bash
# Driver for the SAP app-analysis pipeline of this repo (analysis/<BSP>/README.md).
# Wraps the scripts of the sibling skill application-analyzer (same plugin). Read-only against SAP (GET only).
#
#   driver.sh setup                       one-time: npm (mermaid-cli, jsdom, puppeteer) + Chrome libs/fonts into $WORK/tools
#   driver.sh apps '<pattern>'            list UI5/BSP apps via the destination (e.g. 'DS_*', '*STOCK*')
#   driver.sh fetch <BSP>                 download app source -> $WORK/src/<BSP>
#   driver.sh inventory <BSP>             first-pass inventory -> $WORK/inventory/<BSP>.json (prints summary)
#   driver.sh probe <BSP> [probe args]    live $metadata/annotations/count/sample -> $WORK/probe/<BSP>/probe.json
#   driver.sh render <analysis dir> [--force]  check + render diagrams/*.mmd -> *.svg, build README.md from README.src.md if present
#   driver.sh screenshot <analysis dir> [png] [--full]   README.md as HTML in headless Chrome -> PNG
#   driver.sh smoke [BSP]                 fetch + inventory + probe + render + screenshot (default DS_OPENINGHOUR1)
#
# Env: DEST (default OIDCLNT200), WORK (default ${TMPDIR:-/tmp}/run-app-analysis-work),
#      ANALYZER (default: ../application-analyzer next to this skill)
set -euo pipefail
DEST=${DEST:-OIDCLNT200}
WORK=${WORK:-${TMPDIR:-/tmp}/run-app-analysis-work}
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ANALYZER=${ANALYZER:-$(cd "$HERE/../application-analyzer" 2>/dev/null && pwd || echo "$HOME/.claude/skills/application-analyzer")}
SCRIPTS=$ANALYZER/scripts
TOOLS=$WORK/tools
mkdir -p "$WORK"

die() { echo "driver: $*" >&2; exit 2; }
[ -d "$SCRIPTS" ] || die "application-analyzer skill not found at $ANALYZER (set ANALYZER=)"

chrome_env() {  # libs/fonts that diagrams.py setup unpacked into $TOOLS/libs
  local root=$TOOLS/libs/root
  [ -d "$root" ] && export LD_LIBRARY_PATH="$root/usr/lib/x86_64-linux-gnu:$root/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  [ -f "$TOOLS/libs/fonts.conf" ] && export FONTCONFIG_FILE="$TOOLS/libs/fonts.conf"
  return 0
}

cmd=${1:-help}; shift || true
case "$cmd" in
  setup)
    python3 -I "$SCRIPTS/diagrams.py" setup --tools "$TOOLS"
    ;;
  apps)
    python3 -I "$SCRIPTS/fetch_bsp.py" --dest "$DEST" --list "${1:?pattern}"
    ;;
  fetch)
    bsp=${1:?BSP name}
    rm -rf "$WORK/src/$bsp"
    python3 -I "$SCRIPTS/fetch_bsp.py" --dest "$DEST" --app "$bsp" --out "$WORK/src/$bsp"
    ;;
  inventory)
    bsp=${1:?BSP name}; [ -d "$WORK/src/$bsp" ] || die "run: driver.sh fetch $bsp"
    mkdir -p "$WORK/inventory"
    python3 -I "$SCRIPTS/inventory.py" "$WORK/src/$bsp" --no-files --exclude SOURCE.txt > "$WORK/inventory/$bsp.json"
    python3 -c 'import json,sys
d=json.load(open(sys.argv[1])); m=(d["manifests"] or [{}])[0]
print("type:", d["app_type_guess"]); print("id:", m.get("id"), "| fiori:", (m.get("fiori") or {}).get("registrationIds"))
print("services:", {k: v.get("uri") for k, v in (m.get("dataSources") or {}).items()})
print("routes:", [r["name"] for r in (m.get("routing") or {}).get("routes", [])])
print("hits:", d["hit_counts"]); print("file:", sys.argv[1])' "$WORK/inventory/$bsp.json"
    ;;
  probe)
    bsp=${1:?BSP name}; shift; [ -f "$WORK/src/$bsp/manifest.json" ] || die "no manifest.json in $WORK/src/$bsp (fetch first; legacy apps: use --service)"
    python3 -I "$SCRIPTS/probe_service.py" --dest "$DEST" --manifest "$WORK/src/$bsp/manifest.json" --out "$WORK/probe/$bsp" "$@"
    ;;
  render)
    dir=${1:?analysis dir, e.g. analysis/DS_OPENINGHOUR1}; [ -d "$dir/diagrams" ] || die "$dir/diagrams missing"
    [ -x "$TOOLS/npm/node_modules/.bin/mmdc" ] || die "run: driver.sh setup (installs into $TOOLS; ask the user first)"
    python3 -I "$SCRIPTS/diagrams.py" check --tools "$TOOLS" "$dir/diagrams"
    python3 -I "$SCRIPTS/diagrams.py" render --tools "$TOOLS" "$dir/diagrams" ${2:-}
    if [ -f "$dir/README.src.md" ]; then python3 -I "$SCRIPTS/diagrams.py" build "$dir/README.src.md"; fi
    ;;
  screenshot)
    dir=${1:?analysis dir}; out=${2:-$WORK/screenshots/$(basename "$dir").png}; full=${3:-}
    [ -f "$dir/README.md" ] || die "$dir/README.md missing"
    [ -d "$TOOLS/npm/node_modules/puppeteer" ] || die "run: driver.sh setup"
    mkdir -p "$(dirname "$out")"; chrome_env
    NODE_PATH="$TOOLS/npm/node_modules" node "$HERE/screenshot.mjs" "$TOOLS/npm" "$(cd "$dir" && pwd)/README.md" "$out" $full
    ;;
  smoke)
    bsp=${1:-DS_OPENINGHOUR1}; dir=analysis/$bsp
    "$0" fetch "$bsp" | tail -4
    "$0" inventory "$bsp"
    entity=$(python3 -c 'import json,sys
m=json.load(open(sys.argv[1])); u=m.get("sap.ui5",{}); g=m.get("sap.ui.generic.app",{})
for t in (u.get("routing",{}).get("targets") or {}).values():
    st=(t.get("options") or {}).get("settings") or {}
    e=st.get("entitySet") or (st.get("contextPath") or "").strip("/")
    if e: print(e); break
else:
    for p in (g.get("pages") or {}).values():
        print(p.get("entitySet","")); break' "$WORK/src/$bsp/manifest.json" 2>/dev/null || true)
    if [ -n "$entity" ]; then "$0" probe "$bsp" --entity "$entity" --count | tail -12; else "$0" probe "$bsp" | tail -12; fi
    [ -d "$dir/diagrams" ] && "$0" render "$dir"
    [ -f "$dir/README.md" ] && "$0" screenshot "$dir"
    ;;
  *)
    sed -n '2,15p' "$0"
    ;;
esac
