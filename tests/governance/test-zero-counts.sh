#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# Test: test-zero-counts.sh
# Purpose: a count of zero must be one number, not "0" twice (#702), in
#   agentic-decide, dogfood-tally and the sync-status lines of sync-to-git.
# Usage: bash tests/governance/test-zero-counts.sh [path/to/repo]
#   Synthetic data in a temporary folder. Needs git and jq. Compatible with bash 3.2.
#   The code under test runs with the same bash that runs this file.
# ═══════════════════════════════════════════════════════════════════════════════

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${1:-$SCRIPT_DIR/../..}" && pwd)" || exit 2
DECIDE="$REPO/skills/agentic-session-harness/bin/agentic-decide"
TALLY="$REPO/bin/dogfood-tally"
SYNC="$REPO/skills/sync-to-git/SKILL.md"
for f in "$DECIDE" "$TALLY" "$SYNC"; do
  [ -f "$f" ] || { echo "not found: $f"; exit 2; }
done
for c in git jq; do
  command -v "$c" > /dev/null || { echo "missing command: $c"; exit 2; }
done

# Inside a git hook these point at the real repository; the test must not touch it.
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY GIT_PREFIX

ROOT="$(mktemp -d)" || exit 2
trap 'rm -rf "$ROOT"' EXIT
FAILED=0

# eq NAME EXPECTED ACTUAL
eq() {
  if [ "$2" = "$3" ]; then
    echo "PASS $1"
  else
    printf 'FAIL %s\n  expected: %s\n  actual:   %s\n' "$1" "$2" "$3"
    FAILED=1
  fi
}

# ── agentic-decide: id of the new decision, and stderr with only the final line ──
decide() {
  CLAUDE_PROJECT_DIR="$ROOT/$1" "$BASH" "$DECIDE" --decision synthetic --session s1 \
    2> "$ROOT/err" || echo "exit $?" >> "$ROOT/err"
}
ids() { jq -r '.id // "none"' "$ROOT/$1/.claude/audit/staging/s1.decisions.jsonl" | tr '\n' ' '; }

for state in absent empty; do
  mkdir -p "$ROOT/$state/.claude/audit/staging"
  [ "$state" = absent ] || : > "$ROOT/$state/.claude/audit/staging/s1.decisions.jsonl"
  decide "$state"
  eq "agentic-decide $state file: first id" "DEC-1 " "$(ids "$state")"
  eq "agentic-decide $state file: stderr lines" 1 "$(awk 'END{print NR}' "$ROOT/err")"
  decide "$state"
  eq "agentic-decide $state file: second id" "DEC-1 DEC-2 " "$(ids "$state")"
done

# ── dogfood-tally: result, exit code and stderr ──
tally() {
  OUT="$(DOGFOOD_LEDGER_DIR="$ROOT" "$BASH" "$TALLY" "$@" 2> "$ROOT/err")"
  RC=$?
}
LEDGER="$ROOT/dogfood-cycles.jsonl"
: > "$LEDGER"
tally
eq "dogfood-tally empty ledger: table" "0 (no cycles recorded)" "$RC $OUT"
eq "dogfood-tally empty ledger: stderr" "" "$(cat "$ROOT/err")"
tally --json
eq "dogfood-tally empty ledger: json" "0 []" "$RC $OUT"
eq "dogfood-tally empty ledger: json stderr" "" "$(cat "$ROOT/err")"
printf '%s\n' '{"tool":"t","cycle_id":"c","ts":"2026-01-01T00:00:00Z","status":"in-progress"}' 'broken' > "$LEDGER"
tally --json
eq "dogfood-tally one good and one broken line" "0 1" "$RC $(printf '%s' "$OUT" | jq '.[0].in_progress')"
eq "dogfood-tally broken line is still reported" 1 "$(grep -c 'skipped 1 malformed' "$ROOT/err")"

# ── sync-to-git: the documented lines, run as written in SKILL.md ──
SNIPPET="$(grep -E '^(UNCOMMITTED|UNTRACKED)=|^echo "Uncommitted' "$SYNC")"
eq "sync-to-git: three documented lines found" 3 "$(printf '%s\n' "$SNIPPET" | awk 'END{print NR}')"
git init -q "$ROOT/git"
status() { (cd "$ROOT/git" && "$BASH" -c "$SNIPPET" 2>&1); }
eq "sync-to-git clean repository" "Uncommitted: 0 | Untracked: 0" "$(status)"
: > "$ROOT/git/a"
eq "sync-to-git one untracked file" "Uncommitted: 0 | Untracked: 1" "$(status)"
git -C "$ROOT/git" add a
eq "sync-to-git one staged file" "Uncommitted: 1 | Untracked: 0" "$(status)"
: > "$ROOT/git/b"
: > "$ROOT/git/c"
eq "sync-to-git one staged and two untracked files" "Uncommitted: 1 | Untracked: 2" "$(status)"

exit "$FAILED"
