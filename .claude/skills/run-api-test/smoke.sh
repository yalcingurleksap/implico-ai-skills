#!/usr/bin/env bash
# Smoke check of the run-api-test plugin (and the app-analysis link to it) before a push.
# Read-only: never passes --allow-write, never prints credentials.
#
# usage: .claude/skills/run-api-test/smoke.sh [TESTS] [OUT_DIR]
#   TESTS    test file or folder (default: the plugin's examples folder)
#   OUT_DIR  where the viewer and JSON land (default: /tmp/run-api-test-smoke)
#   LIVE=0   skip the live read-only run (offline checks only)
set -uo pipefail
export PYTHONDONTWRITEBYTECODE=1
cd "$(git rev-parse --show-toplevel)" || exit 2

R=plugins/run-api-test/skills/odata-test/odata_test.py
F=plugins/app-analysis/skills/application-analyzer/scripts/fetch_bsp.py
TESTS=${1:-plugins/run-api-test/skills/odata-test/examples}
OUT=${2:-/tmp/run-api-test-smoke}
mkdir -p "$OUT"
fail=0

step() {   # step <label> <command...>: prints ok / FAIL, keeps the output in $OUT/<n>.log
  local label=$1; shift
  local log="$OUT/$(printf '%s' "$label" | tr -c 'a-zA-Z0-9' '_').log"
  printf '%-36s' "$label"
  if "$@" >"$log" 2>&1; then echo "ok"; else echo "FAIL (exit $?) -> $log"; fail=1; fi
}

CLAUDE_BIN=$(command -v claude || ls -d ~/.vscode*/extensions/anthropic.claude-code-*/resources/native-binary/claude 2>/dev/null | tail -1)
if [ -n "$CLAUDE_BIN" ]; then
  step "validate plugin run-api-test" "$CLAUDE_BIN" plugin validate ./plugins/run-api-test
  step "validate plugin app-analysis" "$CLAUDE_BIN" plugin validate ./plugins/app-analysis
  step "validate marketplace" "$CLAUDE_BIN" plugin validate .
else
  echo "validate                            skipped (no claude binary found)"
fi

step "python syntax" python3 -c 'import ast, sys; [ast.parse(open(f).read(), f) for f in sys.argv[1:]]' "$R" "$F"
step "--systems" python3 "$R" --systems
echo "tests: $TESTS"
step "--list" python3 "$R" "$TESTS" --list

writes=$(python3 "$R" "$TESTS" --list 2>/dev/null | awk '/write step\(s\)/ {n += $1} END {print n + 0}')
if [ "$writes" -gt 0 ]; then
  step "write guard (exit 3 without flag)" bash -c "python3 '$R' '$TESTS' >/dev/null 2>&1; [ \$? -eq 3 ]"
fi

step "app-analysis finds the profiles" python3 -c "
import sys; sys.argv = ['x']; sys.path.insert(0, '$(dirname "$F")')
import fetch_bsp
found = sorted(fetch_bsp.load_systems())
print(found); assert 'oid200' in found, found"

if [ "${LIVE:-1}" = 1 ]; then
  step "read-only run (live)" python3 "$R" "$TESTS" --read-only \
       --html-out "$OUT/index.html" --json-out "$OUT/last-run.json"
  grep -h -E "^System|suite\(s\)|passed," "$OUT"/read_only_run__live_.log | sort -u | sed 's/^/    /'
  echo "    viewer: $OUT/index.html"
fi

[ $fail = 0 ] && echo "ALL OK" || echo "SOMETHING FAILED"
exit $fail
