#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# Test: test-session-end.sh
# Purpose: plugin-scripts/session-end.sh (Stop hook) must print valid JSON with the
#   right error count, also when the session log has no failed entry (#412).
# Usage: bash tests/governance/test-session-end.sh [path/to/session-end.sh]
#   Synthetic data in a temporary HOME. Needs python3. Compatible with bash 3.2.
#   The script under test runs with the same bash that runs this file.
# ═══════════════════════════════════════════════════════════════════════════════

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="${1:-$SCRIPT_DIR/../../plugin-scripts/session-end.sh}"
[ -f "$SCRIPT" ] || { echo "script not found: $SCRIPT"; exit 2; }

ROOT="$(mktemp -d)" || exit 2
trap 'rm -rf "$ROOT"' EXIT
FAILED=0

# check NAME EXPECTED_ERRORS EXPECTED_SCORE [LOG_LINE...]   (no log line = no log file)
check() {
  local name="$1" errors="$2" score="$3" home="$ROOT/$1"
  shift 3
  mkdir -p "$home/.claude/audit"
  [ $# -eq 0 ] || printf '%s\n' "$@" > "$home/.claude/audit/session_t.jsonl"
  if HOME="$home" CLAUDE_SESSION_ID=t "$BASH" "$SCRIPT" > "$home/out" 2> "$home/err" \
    && [ ! -s "$home/err" ] \
    && python3 -I -c '
import json, sys
s = json.load(open(sys.argv[1]))["summary"]
sys.exit((s["errors"], s["health_score"]) != (int(sys.argv[2]), int(sys.argv[3])))
' "$home/out" "$errors" "$score" 2> /dev/null; then
    echo "PASS $name"
  else
    echo "FAIL $name"
    cat "$home/out" "$home/err"
    FAILED=1
  fi
}

check no-log     0 100
check no-errors  0 100 '{"success":true}'
check two-errors 2  80 '{"success":false}' '{"success":false}'

exit "$FAILED"
