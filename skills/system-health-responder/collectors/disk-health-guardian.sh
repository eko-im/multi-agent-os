#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════════
# disk-health-guardian.sh v2 — monitor-only, predictive disk early-warning (macOS/APFS)
#
# Successor of the machine-local v1: same path, same launchd invocation, same
# `free=<N>G` log lines that collectors/system-health-guardian.sh compute_burndown()
# parses. Adds container/purgeable/swap/pressure context, an OLS forecast with a
# confidence value and an explicit inconclusive state, a bounded round-robin producer
# census with liveness evidence and safety classes, ranked recommendations, alert
# hysteresis, deduped notifications and seeds, config validation, a run lock and a
# versioned JSON contract (references/disk-health-guardian-contract.md).
#
# SAFETY: monitor-only. Outside STATE_DIR it writes nothing. Inside STATE_DIR it only
# rotates/trims its own log and samples, replaces its own state files atomically,
# manages its lock and writes/moves its own NEEDS-AGENT seeds. It never signals other
# processes (timeouts end only its own children), uses no network and no sudo, and logs
# no argv (holder = pid + executable basename; paths as ~/...). --dry-run also
# suppresses notifications, seeds, seed moves and SUGGESTIONS.md.
#
# Usage: disk-health-guardian.sh [--dry-run] [--census] [--print] [--self-test] [--version]
#        disk-health-guardian.sh --core <forecast|alert|notify|classify|df-parse> ARGS  (tests)
# ══════════════════════════════════════════════════════════════════════════════
set -euo pipefail
DHG_VERSION="2.0.0"; DHG_SCHEMA="disk-health-guardian.v2"
SELF="${BASH_SOURCE[0]}"; PATH="${PATH:+$PATH:}/usr/bin:/bin:/usr/sbin:/sbin"
emit_err() { printf '{"jsonrpc":"2.0","error":{"code":%s,"message":"%s"}}\n' "$1" \
  "$(printf '%s' "$2" | tr -d '\000-\037' | tr '"\\' '??')" >&2; }

DRY_RUN=0; ESCALATE_NOW=0; SELF_TEST=0; FORCE_CENSUS=0; PRINT=0; CORE=""
if [ "${1:-}" = "--core" ]; then
  [ $# -ge 2 ] || { emit_err -32602 "--core needs a name"; exit 2; }
  CORE="$2"; shift 2
else
  for _a in "$@"; do
    case "$_a" in
      --dry-run) DRY_RUN=1 ;; --escalate-now) ESCALATE_NOW=1 ;; --self-test) SELF_TEST=1 ;;
      --census) FORCE_CENSUS=1 ;; --print) PRINT=1 ;;
      --version) printf '%s\n' "$DHG_VERSION"; exit 0 ;;
      *) emit_err -32602 "unknown option: $_a"; exit 2 ;;
    esac
  done
fi

DATA_VOL="${DHG_DATA_VOL:-/System/Volumes/Data}"
STATE_DIR="${DHG_STATE_DIR:-$HOME/.local/state/disk-health-guardian}"
LOG="$STATE_DIR/guardian.log"; CONTRACT="$STATE_DIR/disk-health.json"
CENSUS_TSV="$STATE_DIR/census.tsv"; OFFENDER_TSV="$STATE_DIR/offenders.tsv"
SAMPLES_V2="$STATE_DIR/samples.v2"; LOCK_DIR="$STATE_DIR/.guardian.lock"
CONFIG_FILE="${DHG_CONFIG:-${XDG_CONFIG_HOME:-$HOME/.config}/disk-health-guardian/guardian.conf}"
umask 077
ts()  { date +'%Y-%m-%dT%H:%M:%S%z'; }
log() { printf '%s  %s\n' "$(ts)" "$*" >>"$LOG" 2>/dev/null || true; }  # ENOSPC must not abort
# shellcheck disable=SC2088
tilde() { case "$1" in "$HOME"/*) printf '~/%s' "${1#"$HOME"/}" ;; *) printf '%s' "$1" ;; esac; }

# bounded SECONDS CMD...: GNU timeout when present, else perl alarm (rc 124 or 142 = timed out)
TIMEOUT_BIN=""
for _c in /opt/homebrew/bin/timeout /opt/homebrew/bin/gtimeout /usr/local/bin/timeout /usr/local/bin/gtimeout /usr/bin/timeout; do
  [ -x "$_c" ] && { TIMEOUT_BIN="$_c"; break; }
done
bounded() { local s="$1"; shift
  if [ -n "$TIMEOUT_BIN" ]; then "$TIMEOUT_BIN" "$s" "$@"; else /usr/bin/perl -e 'alarm shift; exec @ARGV' "$s" "$@"; fi; }
is_timeout() { [ "$1" -eq 124 ] || [ "$1" -eq 142 ]; }
LOWPRIO=()   # background QoS throttles I/O as well as CPU; nice is the fallback
if [ -x /usr/sbin/taskpolicy ]; then LOWPRIO=(/usr/sbin/taskpolicy -b); elif [ -x /usr/bin/nice ]; then LOWPRIO=(/usr/bin/nice -n 19); fi

# ── config: defaults < config file (key=value, never sourced) < DHG_<KEY> env ────
NUM_KEYS="EARLY_FREE_GB LOW_FREE_GB CRIT_FREE_GB BURN_DROP_GB BURN_TTZ_MIN HYSTERESIS_GB FORECAST_MIN_SAMPLES FORECAST_WINDOW RECLAIM_JUMP_GB R2_MIN_PCT CENSUS_EVERY CENSUS_BUDGET_S CENSUS_PATH_TIMEOUT_S ANOMALY_MB_PER_H NOTIFY_REPEAT_S SEED_TTL_H LOCK_STALE_S LOG_MAX_BYTES"
DEF_EARLY_FREE_GB=20 DEF_LOW_FREE_GB=15 DEF_CRIT_FREE_GB=8 DEF_BURN_DROP_GB=3 DEF_BURN_TTZ_MIN=30
DEF_HYSTERESIS_GB=2 DEF_FORECAST_MIN_SAMPLES=6 DEF_FORECAST_WINDOW=36 DEF_RECLAIM_JUMP_GB=5 DEF_R2_MIN_PCT=30
DEF_CENSUS_EVERY=3 DEF_CENSUS_BUDGET_S=50 DEF_CENSUS_PATH_TIMEOUT_S=15 DEF_ANOMALY_MB_PER_H=1024
DEF_NOTIFY_REPEAT_S=21600 DEF_SEED_TTL_H=24 DEF_LOCK_STALE_S=900 DEF_LOG_MAX_BYTES=4194304
CFG_PATHS=(); CFG_OFFENDERS=(); CONFIG_ERRORS=""
load_config() {  # lines: KEY=N · "path CLASS|GLOB|HINT" · "offender NAME|GLOB|ARGS_ERE|NOTE"
  local line k v
  [ -f "$CONFIG_FILE" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
      ''|'#'*) continue ;;
      'path '*) CFG_PATHS+=("${line#path }"); continue ;;
      'offender '*) CFG_OFFENDERS+=("${line#offender }"); continue ;;
      *=*) ;;
      *) CONFIG_ERRORS="$CONFIG_ERRORS bad-line"; continue ;;
    esac
    k="${line%%=*}"; v="${line#*=}"
    case "$k" in ''|*[!A-Z0-9_]*) CONFIG_ERRORS="$CONFIG_ERRORS bad-key"; continue ;; esac
    case " $NUM_KEYS " in *" $k "*) printf -v "CFG_$k" '%s' "$v" ;; *) CONFIG_ERRORS="$CONFIG_ERRORS unknown-key:$k" ;; esac
  done <"$CONFIG_FILE"
}
resolve_config() {  # validate: numeric, CRIT<LOW<EARLY, bounded census; errors fail closed
  local k v e c d
  for k in $NUM_KEYS; do
    e="DHG_$k"; c="CFG_$k"; d="DEF_$k"
    v="${!e-}"; [ -n "$v" ] || v="${!c-}"; [ -n "$v" ] || v="${!d}"
    case "$v" in ''|*[!0-9]*) CONFIG_ERRORS="$CONFIG_ERRORS non-numeric:$k"; v="${!d}" ;; esac
    [ "${#v}" -le 12 ] || { CONFIG_ERRORS="$CONFIG_ERRORS too-large:$k"; v="${!d}"; }
    printf -v "$k" '%s' "$((10#$v))"
  done
  { [ "$CRIT_FREE_GB" -lt "$LOW_FREE_GB" ] && [ "$LOW_FREE_GB" -lt "$EARLY_FREE_GB" ]; } || CONFIG_ERRORS="$CONFIG_ERRORS order:CRIT<LOW<EARLY"
  [ "$FORECAST_MIN_SAMPLES" -ge 3 ] || CONFIG_ERRORS="$CONFIG_ERRORS min:FORECAST_MIN_SAMPLES>=3"
  [ "$FORECAST_WINDOW" -ge "$FORECAST_MIN_SAMPLES" ] || CONFIG_ERRORS="$CONFIG_ERRORS order:FORECAST_WINDOW>=MIN"
  [ "$CENSUS_EVERY" -ge 1 ] || CONFIG_ERRORS="$CONFIG_ERRORS min:CENSUS_EVERY>=1"
  { [ "$CENSUS_BUDGET_S" -le 60 ] && [ "$CENSUS_PATH_TIMEOUT_S" -ge 1 ] && [ "$CENSUS_PATH_TIMEOUT_S" -le "$CENSUS_BUDGET_S" ]; } \
    || CONFIG_ERRORS="$CONFIG_ERRORS bound:1<=PATH_TIMEOUT<=BUDGET<=60"
  [ "$R2_MIN_PCT" -le 100 ] || CONFIG_ERRORS="$CONFIG_ERRORS bound:R2_MIN_PCT<=100"
  return 0
}

# ── run lock: mkdir mutex; a lock older than LOCK_STALE_S or of a dead pid is stolen ──
acquire_lock() {
  local pid age
  if mkdir "$LOCK_DIR" 2>/dev/null; then printf '%s\n' "$$" >"$LOCK_DIR/pid"; return 0; fi
  pid="$(cat "$LOCK_DIR/pid" 2>/dev/null || true)"; case "$pid" in ''|*[!0-9]*) pid=0 ;; esac
  age=$(( $(date +%s) - $(stat -f %m "$LOCK_DIR" 2>/dev/null || echo 0) ))
  if [ "$pid" -gt 0 ] && ps -p "$pid" >/dev/null 2>&1 && [ "$age" -lt "$LOCK_STALE_S" ]; then return 1; fi
  rm -f "$LOCK_DIR/pid"; rmdir "$LOCK_DIR" 2>/dev/null || return 1
  mkdir "$LOCK_DIR" 2>/dev/null || return 1
  printf '%s\n' "$$" >"$LOCK_DIR/pid"; log "LOCK-STOLEN stale lock (pid=$pid age=${age}s)"; return 0
}
release_lock() {
  [ "$(cat "$LOCK_DIR/pid" 2>/dev/null || true)" = "$$" ] || return 0
  rm -f "$LOCK_DIR/pid"; rmdir "$LOCK_DIR" 2>/dev/null || true
}

# ── sampling (read-only probes, each bounded) ──────────────────────────────────
# pure core: `df -kP` output on stdin → "avail_kb cap_pct total_kb", or "unknown" (fail closed)
core_df_parse() {
  awk 'NR==2 { a=$4; c=$5; t=$2; sub(/%$/,"",c)
         if (a ~ /^[0-9]+$/ && c ~ /^[0-9]+$/ && t ~ /^[0-9]+$/ && t+0 > 0 && a+0 <= t+0) { print a, c, t; ok=1 } }
       END { if (!ok) print "unknown" }'
}
num_or_empty() { case "$1" in ''|*[!0-9]*) printf '' ;; *) printf '%s' "$1" ;; esac; }
sample_disk() {  # DF_OK AVAIL_KB AVAIL_GB CAP_PCT TOTAL_KB CTR_FREE_B CTR_SIZE_B IMPORTANT_B PURGE_EST_B
  local out p
  out="$(bounded 10 df -kP "$DATA_VOL" 2>/dev/null | core_df_parse || true)"
  DF_OK=0; AVAIL_KB=0; AVAIL_GB=0; CAP_PCT=0; TOTAL_KB=0
  case "$out" in
    unknown|'') ;;
    *) read -r AVAIL_KB CAP_PCT TOTAL_KB <<<"$out"; DF_OK=1; AVAIL_GB=$(( AVAIL_KB / 1048576 )) ;;
  esac
  CTR_FREE_B=""; CTR_SIZE_B=""; IMPORTANT_B=""; PURGE_EST_B=""
  p="$STATE_DIR/.diskutil.plist.tmp"
  if bounded 10 diskutil info -plist "$DATA_VOL" >"$p" 2>/dev/null; then
    CTR_FREE_B="$(num_or_empty "$(plutil -extract APFSContainerFree raw -o - "$p" 2>/dev/null || true)")"
    CTR_SIZE_B="$(num_or_empty "$(plutil -extract APFSContainerSize raw -o - "$p" 2>/dev/null || true)")"
  fi
  rm -f "$p"
  # diskutil -plist has no purgeable key on this macOS (measured); Foundation's "important usage"
  # capacity = available + what the system may purge, so purgeable_est = important − available.
  IMPORTANT_B="$(num_or_empty "$(bounded 10 osascript -l JavaScript -e 'function run(a){ObjC.import("Foundation");var k="NSURLVolumeAvailableCapacityForImportantUsageKey";var e=Ref();var d=$.NSURL.fileURLWithPath(a[0]).resourceValuesForKeysError($.NSArray.arrayWithObject(k),e);if(!d)return "";var v=d.objectForKey(k);return v?String(v.js):""}' "$DATA_VOL" 2>/dev/null | tr -d '[:space:]' || true)")"
  if [ -n "$IMPORTANT_B" ] && [ "$DF_OK" -eq 1 ]; then
    PURGE_EST_B=$(( IMPORTANT_B - AVAIL_KB * 1024 )); [ "$PURGE_EST_B" -ge 0 ] || PURGE_EST_B=0
  fi
}
sample_vm() {  # SWAP_TOTAL_MB SWAP_USED_MB PRESSURE (read-only sysctl)
  local s r
  s="$(bounded 5 sysctl -n vm.swapusage 2>/dev/null || true)"
  SWAP_TOTAL_MB="$(printf '%s' "$s" | awk '{for(i=1;i+2<=NF;i++) if($i=="total"){v=$(i+2); u=substr(v,length(v)); n=v+0; if(u=="G")n*=1024; printf "%d", n; exit}}')"
  SWAP_USED_MB="$(printf '%s' "$s" | awk '{for(i=1;i+2<=NF;i++) if($i=="used"){v=$(i+2); u=substr(v,length(v)); n=v+0; if(u=="G")n*=1024; printf "%d", n; exit}}')"
  SWAP_TOTAL_MB="$(num_or_empty "$SWAP_TOTAL_MB")"; SWAP_USED_MB="$(num_or_empty "$SWAP_USED_MB")"
  r="$(bounded 5 sysctl -n kern.memorystatus_vm_pressure_level 2>/dev/null || true)"
  case "$r" in 1) PRESSURE=normal ;; 2) PRESSURE=warn ;; 4) PRESSURE=critical ;; *) PRESSURE=unknown ;; esac
}

# ── pure core: forecast. stdin = "epoch avail_kb swap_used_mb" lines, oldest first ──────
# OLS over the tail after the last reclaim up-jump (> J GiB) or sampling gap (> 1 h), the same
# reclaim filter as compute_burndown(). Too few post-reclaim samples, a degenerate time axis or a
# poor fit (R² < R%) yield state "inconclusive" with eta = null: never a fabricated number.
core_forecast() {  # args: early low crit min_samples reclaim_jump_gb r2_min_pct window
  tail -n "$7" | awk -v E="$1" -v L="$2" -v C="$3" -v M="$4" -v J="$5" -v R="$6" '
  function eta(thr) { return (last <= thr) ? 0 : (last - thr) / drain }
  $1 ~ /^[0-9]+$/ && $2 ~ /^[0-9]+$/ { n++; t[n]=$1; g[n]=$2/1048576; s[n]=($3 ~ /^[0-9]+$/) ? $3 : -1 }
  END {
    head = "{\"method\":\"ols-post-reclaim\",\"window\":" n+0
    if (n < 1) { printf "%s,\"state\":\"inconclusive\",\"reason\":\"no-samples\",\"samples\":0}", head; exit }
    start = 1
    for (i = 2; i <= n; i++) if (g[i] - g[i-1] > J || t[i] - t[i-1] > 3600) start = i
    k = n - start + 1
    if (k < M) { printf "%s,\"state\":\"inconclusive\",\"reason\":\"%s\",\"samples\":%d}", head, (start > 1) ? "post-reclaim-tail-short" : "insufficient-samples", k; exit }
    x0 = t[start]; sx = sy = sxx = sxy = syy = 0; ss = sxs = 0; sok = 1
    for (i = start; i <= n; i++) { x = (t[i] - x0) / 3600; y = g[i]; sx += x; sy += y; sxx += x*x; sxy += x*y; syy += y*y
      if (s[i] < 0) sok = 0; else { ss += s[i]; sxs += x * s[i] } }
    den = k * sxx - sx * sx
    if (den <= 0) { printf "%s,\"state\":\"inconclusive\",\"reason\":\"degenerate-time\",\"samples\":%d}", head, k; exit }
    b = (k * sxy - sx * sy) / den; a = (sy - b * sx) / k; sse = 0
    for (i = start; i <= n; i++) { x = (t[i] - x0) / 3600; e = g[i] - (a + b * x); sse += e * e }
    sst = syy - sy * sy / k; r2 = (sst > 1e-9) ? 1 - sse / sst : 0; if (r2 < 0) r2 = 0
    rmse = sqrt(sse / k); sf = k / (2 * M); if (sf > 1) sf = 1
    sw = sok ? (k * sxs - sx * ss) / den : "null"
    last = g[n]; drain = -b
    body = sprintf(",\"samples\":%d,\"slope_gb_per_h\":%.3f,\"r2\":%.3f,\"rmse_gb\":%.3f,\"swap_slope_mb_per_h\":%s", k, b, r2, rmse, (sw == "null") ? "null" : sprintf("%.1f", sw))
    if (b >= -0.05) { printf "%s,\"state\":\"stable\",\"confidence\":%.2f%s,\"eta_h\":null,\"swap_share_pct\":null}", head, sf, body; exit }
    if (r2 * 100 < R) { printf "%s,\"state\":\"inconclusive\",\"reason\":\"low-fit\",\"confidence\":%.2f%s,\"eta_h\":null,\"swap_share_pct\":null}", head, r2 * sf, body; exit }
    share = "null"; if (sw != "null" && sw > 0) { share = (sw / 1024) / drain * 100; if (share > 100) share = 100; share = sprintf("%.0f", share) }
    printf "%s,\"state\":\"draining\",\"confidence\":%.2f%s,\"eta_h\":{\"early\":%.2f,\"low\":%.2f,\"crit\":%.2f,\"zero\":%.2f},\"swap_share_pct\":%s}", head, r2 * sf, body, eta(E), eta(L), eta(C), eta(0), share
  }'
}
