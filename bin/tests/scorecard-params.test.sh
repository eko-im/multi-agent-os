#!/usr/bin/env bash
# Tests for bin/scorecard.py parameter loading (#263): sample data only with --demo.
# Bash 3.2-safe, self-contained. Run: bash bin/tests/scorecard-params.test.sh
set -uo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
SC="$DIR/../scorecard.py"
SKILL="$DIR/../../skills/postflight/SKILL.md"

pass=0 ; fail=0
ok() { pass=$((pass + 1)); printf '  ok   %s\n' "$1"; }
no() { fail=$((fail + 1)); printf '  FAIL %s\n' "$1"; }

TMP="$(mktemp -d)" || exit 1
trap 'rm -rf "$TMP"' EXIT
REAL='{"session":{"title":"REAL-SESSION-263"},"tickets":[{"id":"REAL-1","status":"open","title":"t"}]}'

# refused LABEL RC: non-zero exit, nothing on stdout, a message that names --demo.
refused() {
  if [ "$2" = 2 ] && [ ! -s "$TMP/out" ] && grep -q -- '--demo' "$TMP/err"; then ok "$1"; else no "$1 (rc=$2)"; fi
}

printf 'scorecard-params.test.sh\n'

printf '%s' "$REAL" | python3 "$SC" --model 1 --no-color >"$TMP/out" 2>"$TMP/err"
refused 'piped JSON without --params is refused, never replaced by sample data' "$?"

python3 "$SC" --model 1 --params - --no-color </dev/null >"$TMP/out" 2>"$TMP/err"
refused 'empty stdin is refused' "$?"

: > "$TMP/empty.json"
python3 "$SC" --model 1 --params "$TMP/empty.json" --no-color >"$TMP/out" 2>"$TMP/err"
refused 'empty params file is refused' "$?"

out="$(printf '%s' "$REAL" | python3 "$SC" --model 1 --params - --no-color 2>/dev/null)"
case "$out" in
  *PROJ-2*) no '--params - renders the piped session' ;;
  *REAL-SESSION-263*) ok '--params - renders the piped session' ;;
  *) no '--params - renders the piped session' ;;
esac

if python3 "$SC" --all --demo --no-color 2>/dev/null | grep 'PROJ-204' >/dev/null; then
  ok '--demo still renders the sample data'
else
  no '--demo still renders the sample data'
fi

# Every documented call that pipes the session must pass --params -. No call found is a failure too.
calls="$(grep -F '"$params" | bin/scorecard.py' "$SKILL" 2>/dev/null)"
if [ -n "$calls" ] && ! printf '%s\n' "$calls" | grep -v -e '--params -' >/dev/null; then
  ok 'postflight SKILL.md pipes the session with --params -'
else
  no 'postflight SKILL.md pipes the session with --params -'
fi

printf '\n%d passed, %d failed\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
