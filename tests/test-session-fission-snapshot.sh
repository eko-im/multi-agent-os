#!/usr/bin/env bash
# Regression for #399: snapshot.sh must not report a gitleaks scanner error as
# "findings". gitleaks exits 1 on BOTH a real finding and a fatal error; only a
# real finding writes a non-empty report. A PATH stub plays each gitleaks mode.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SNAPSHOT="$HERE/../plugin-scripts/session-fission/snapshot.sh"

SBX="$(mktemp -d)" || { echo "FAIL: mktemp"; exit 1; }
[ -n "$SBX" ] && [ -d "$SBX" ] || { echo "FAIL: sandbox"; exit 1; }
trap 'rm -rf "$SBX"' EXIT

mkdir -p "$SBX/bin"
cat > "$SBX/bin/gitleaks" <<'STUB'
#!/usr/bin/env bash
report=""
while [ $# -gt 0 ]; do
  case "$1" in --report-path) report="$2"; shift 2 ;; *) shift ;; esac
done
case "${GL_STUB_MODE:?}" in
  clean)    exit 0 ;;
  findings) [ -n "$report" ] && printf '[{"RuleID":"generic-api-key"}]\n' > "$report"; exit 1 ;;
  fatal)    echo "FTL bad source" >&2; exit 1 ;;
  emptyrep) [ -n "$report" ] && printf '[]\n' > "$report"; exit 1 ;;
  other)    exit 2 ;;
  partial)  [ -n "$report" ] && printf '[{"RuleID":"generic-api-key"}]\n' > "$report"
            echo "8:33PM ERR failed to scan file error=\"permission denied\"" >&2; exit 1 ;;
  errclean) echo "8:33PM ERR failed to scan file error=\"permission denied\"" >&2; exit 0 ;;
  errcolor) printf '8:33PM \033[31mERR\033[0m failed to scan file\n' >&2; exit 0 ;;
  warnonly) echo "8:33PM WRN partial scan of large file skipped" >&2; exit 0 ;;
  errbig)   { echo "8:33PM ERR failed to scan file error=\"permission denied\""
              i=0; while [ "$i" -lt 200000 ]; do echo "8:33PM INF scanning chunk $i"; i=$((i+1)); done; } >&2
            exit 0 ;;
esac
STUB
chmod +x "$SBX/bin/gitleaks"

PASS=0; FAIL=0
check() { # mode expected
  local mode="$1" want="$2" out dir got
  dir="$SBX/out-$mode"
  printf '{"n":1,"mode":"%s"}\n' "$mode" > "$SBX/t-$mode.jsonl"
  out="$(GL_STUB_MODE="$mode" PATH="$SBX/bin:$PATH" bash "$SNAPSHOT" "$SBX/t-$mode.jsonl" "$dir")" || {
    echo "  FAIL $mode: snapshot.sh exited non-zero ($out)"; FAIL=$((FAIL+1)); return; }
  got="$(sed -n 's/^gitleaks: "\(.*\)"$/\1/p' "$dir"/*.manifest.yaml)"
  if [ "$got" = "$want" ]; then echo "  PASS $mode -> $got"; PASS=$((PASS+1))
  else echo "  FAIL $mode: want $want, got '${got}'"; FAIL=$((FAIL+1)); fi
}

check clean    clean
check findings findings
check fatal    scan-error
check emptyrep scan-error
check other    scan-error
check partial  scan-error
check errclean scan-error
check errcolor scan-error
check warnonly clean
# SIGPIPE regression: ERR on the first line of a 200k-line log must not read as clean
# (a `| grep -q` consumer exits early, the writer gets 141 and pipefail hid the match).
check errbig   scan-error

# Cache regression: a manifest whose scan did not complete (scan-error) must never be
# reused; a retry with the same transcript re-scans. A completed scan IS reused.
cache_case() {
  local dir="$SBX/out-cache" t="$SBX/t-cache.jsonl" out n
  printf '{"n":1,"mode":"cache"}\n' > "$t"
  GL_STUB_MODE=errclean PATH="$SBX/bin:$PATH" bash "$SNAPSHOT" "$t" "$dir" >/dev/null
  sleep 1   # distinct UTC timestamp for the second snapshot file
  out="$(GL_STUB_MODE=clean PATH="$SBX/bin:$PATH" bash "$SNAPSHOT" "$t" "$dir")"
  case "$out" in
    *'"idempotent":true'*) echo "  FAIL cache: scan-error manifest was reused ($out)"; FAIL=$((FAIL+1)) ;;
    *'"gitleaks":"clean"'*) echo "  PASS cache: retry after scan-error re-scans -> clean"; PASS=$((PASS+1)) ;;
    *) echo "  FAIL cache: unexpected envelope ($out)"; FAIL=$((FAIL+1)) ;;
  esac
  out="$(GL_STUB_MODE=clean PATH="$SBX/bin:$PATH" bash "$SNAPSHOT" "$t" "$dir")"
  n="$(find "$dir" -name '*.manifest.yaml' | wc -l | tr -d ' ')"
  case "$out" in
    *'"idempotent":true'*'"cached":true'*'"gitleaks":"clean"'*)
      if [ "$n" = 2 ]; then echo "  PASS cache: completed scan reused (2 manifests)"; PASS=$((PASS+1))
      else echo "  FAIL cache: want 2 manifests, got $n"; FAIL=$((FAIL+1)); fi ;;
    *) echo "  FAIL cache: completed scan not reused ($out)"; FAIL=$((FAIL+1)) ;;
  esac
}
cache_case

# A reused snapshot whose recorded scan had findings must still say "findings", never a bare "cached".
cache_findings_case() {
  local dir="$SBX/out-cachef" t="$SBX/t-cachef.jsonl" out
  printf '{"n":1,"mode":"cachef"}\n' > "$t"
  GL_STUB_MODE=findings PATH="$SBX/bin:$PATH" bash "$SNAPSHOT" "$t" "$dir" >/dev/null
  out="$(GL_STUB_MODE=clean PATH="$SBX/bin:$PATH" bash "$SNAPSHOT" "$t" "$dir")"
  case "$out" in
    *'"idempotent":true'*'"cached":true'*'"gitleaks":"findings"'*)
      echo "  PASS cache: reused snapshot keeps its findings state"; PASS=$((PASS+1)) ;;
    *) echo "  FAIL cache: reuse hid the findings state ($out)"; FAIL=$((FAIL+1)) ;;
  esac
}
cache_findings_case

echo "session-fission snapshot: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
