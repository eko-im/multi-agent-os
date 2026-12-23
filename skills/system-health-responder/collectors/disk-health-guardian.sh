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
NUM_KEYS="PRED_ALERT_H PRED_MIN_CONF_PCT EARLY_FREE_GB LOW_FREE_GB CRIT_FREE_GB BURN_DROP_GB BURN_TTZ_MIN HYSTERESIS_GB FORECAST_MIN_SAMPLES FORECAST_WINDOW RECLAIM_JUMP_GB R2_MIN_PCT CENSUS_EVERY CENSUS_BUDGET_S CENSUS_PATH_TIMEOUT_S ANOMALY_MB_PER_H NOTIFY_REPEAT_S SEED_TTL_H LOCK_STALE_S LOG_MAX_BYTES"
DEF_EARLY_FREE_GB=20 DEF_LOW_FREE_GB=15 DEF_CRIT_FREE_GB=8 DEF_BURN_DROP_GB=3 DEF_BURN_TTZ_MIN=30
DEF_HYSTERESIS_GB=2 DEF_FORECAST_MIN_SAMPLES=6 DEF_FORECAST_WINDOW=36 DEF_RECLAIM_JUMP_GB=5 DEF_R2_MIN_PCT=30
DEF_CENSUS_EVERY=3 DEF_CENSUS_BUDGET_S=50 DEF_CENSUS_PATH_TIMEOUT_S=15 DEF_ANOMALY_MB_PER_H=1024
DEF_PRED_ALERT_H=3 DEF_PRED_MIN_CONF_PCT=50 DEF_NOTIFY_REPEAT_S=21600 DEF_SEED_TTL_H=24 DEF_LOCK_STALE_S=900 DEF_LOG_MAX_BYTES=4194304
CFG_PATHS=(); CFG_OFFENDERS=(); CFG_EXCLUDES=(); CONFIG_ERRORS=""
load_config() {  # lines: KEY=N · "path CLASS|GLOB|HINT" · "offender NAME|GLOB|ARGS_ERE|NOTE" · "exclude GLOB"
  local line k v
  [ -f "$CONFIG_FILE" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
      ''|'#'*) continue ;;
      'path '*) CFG_PATHS+=("${line#path }"); continue ;;
      'offender '*) CFG_OFFENDERS+=("${line#offender }"); continue ;;
      'exclude '*) CFG_EXCLUDES+=("${line#exclude }"); continue ;;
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
  [ "$PRED_MIN_CONF_PCT" -le 100 ] || CONFIG_ERRORS="$CONFIG_ERRORS bound:PRED_MIN_CONF_PCT<=100"
  case "$CONFIG_ERRORS" in *order:CRIT*) EARLY_FREE_GB=$DEF_EARLY_FREE_GB LOW_FREE_GB=$DEF_LOW_FREE_GB CRIT_FREE_GB=$DEF_CRIT_FREE_GB ;; esac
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

# ── census: producer paths, liveness evidence, safety class ─────────────────────
# spec "CLASS|GLOB|HINT" (CLASS auto = classify per entry). Measured, never acted on.
_T="${TMPDIR:-$(getconf DARWIN_USER_TEMP_DIR 2>/dev/null || echo /tmp)}"; _T="${_T%/}"
DEFAULT_PATHS=(
  "auto|$HOME/.cache/*|cache"
  "auto|$HOME/Library/Caches/*|app-cache"
  "regenerable|$HOME/.npm/_npx|npx"
  "regenerable|$HOME/.npm/_cacache|npm"
  "operator-decision|$HOME/.codex/.tmp|codex"
  "operator-decision|$_T|tmpdir"
  "regenerable|$HOME/Library/Developer/Xcode/DerivedData|xcode"
  "operator-decision|$HOME/Library/Group Containers/*.dev.orbstack/data/data.img*|orbstack"
  "protected|$HOME/.omp/wt|omp-worktrees"
)
# spec "NAME|GLOB|ARGS_ERE|NOTE": known producer patterns (counted, sized, live-producer count)
DEFAULT_OFFENDERS=(
  "codex-marketplace-staging|$HOME/.codex/.tmp/marketplaces/.staging/marketplace-*|git.*clone.*marketplaces/[.]staging|Codex marketplace upgrade clone loop re-clones into .staging"
  "codex-marketplace-backup|$HOME/.codex/.tmp/marketplaces/marketplace-backup-*||Codex marketplace backup dirs accumulate"
)
# pure core. precedence: protected > operator-decision > gated-live-holder > regenerable;
# an app whose bundle-ID lookup failed (unknown) or an unknown spec class fails closed to operator-decision.
core_classify() {  # $1=spec-class $2=name $3=holders $4=app_state(running|installed|absent|unknown|n/a)
  local n h="${3:-0}"; n="$(printf '%s' "$2" | tr '[:upper:]' '[:lower:]')"
  case "$h" in ''|*[!0-9]*) h=0 ;; esac
  case "$n" in *1password*|*openclaw*|*omniroute*|*keychain*|*gnupg*|*op-service*) echo protected; return 0 ;; esac
  case "$1" in protected) echo protected; return 0 ;; operator-decision) echo operator-decision; return 0 ;; esac
  case "$n" in lm-studio|whisper|qmd|huggingface|codex-runtimes|claude*) echo operator-decision; return 0 ;; esac
  if [ "$h" -gt 0 ] || [ "$4" = running ]; then echo gated-live-holder; return 0; fi
  case "$1:$4" in auto:unknown) echo operator-decision ;; auto:*|regenerable:*) echo regenerable ;; *) echo operator-decision ;; esac
}
PS_ARGS=""; PS_COMM=""; APPS_RUNNING=""   # per-census snapshots, memory only (argv never written)
holders() {  # $1=path $2=extra ERE → "count|pid:comm,..." (comm = executable basename, never argv)
  local pids p out="" n=0 c
  pids="$(printf '%s\n' "$PS_ARGS" | awk -v pre="$1" -v re="$2" -v me="$$" '$1 != me { a = $0; sub(/^ *[0-9]+ /, "", a)
           if (index(a, pre) || (re != "" && a ~ re)) print $1 }')"
  for p in $pids; do
    n=$((n + 1)); [ "$n" -le 3 ] || continue
    c="$(printf '%s\n' "$PS_COMM" | awk -v p="$p" '$1 == p { sub(/^ *[0-9]+ /, ""); k = split($0, x, "/"); print x[k]; exit }')"
    out="${out:+$out,}$p:${c:-?}"
  done
  printf '%s|%s' "$n" "$out"
}
app_state() {  # $1=cache dir name → running|installed|absent|unknown|n/a, by bundle ID only
  local id="$1" hits rc
  printf '%s' "$id" | grep -Eq '^[A-Za-z0-9-]+([.][A-Za-z0-9-]+)+$' || { echo n/a; return 0; }
  printf '%s\n' "$APPS_RUNNING" | grep -Fxiq -- "$id" && { echo running; return 0; }
  hits="$(bounded 5 mdfind "kMDItemCFBundleIdentifier == '$id'" 2>/dev/null)" && rc=0 || rc=$?
  [ "$rc" -eq 0 ] || { echo unknown; return 0; }
  if [ -n "$hits" ]; then echo installed; else echo absent; fi
}
measure() {  # $1=path [$2=timeout] → "kb newest_mtime files rc"; allocated = st_blocks; rc 124/142 = partial
  local rc=0
  if bounded "${2:-$CENSUS_PATH_TIMEOUT_S}" ${LOWPRIO[@]+"${LOWPRIO[@]}"} find "$1" -xdev -type f -exec stat -f '%m %b' {} + 2>/dev/null \
    | awk '{ b += $2; if ($1 > m) m = $1; n++ } END { printf "%d %d %d", b / 2, m, n }'; then rc=0; else rc=$?; fi
  printf ' %s' "$rc"
}
lsof_count() {  # $1=path → open files under it (from the census lsof snapshot) or "" when unknown
  [ -s "$STATE_DIR/.lsof.tmp" ] || { printf ''; return 0; }
  awk -v pre="$1/" -v f="$1" 'substr($0,1,1) == "n" { p = substr($0, 2); if (p == f || index(p, pre) == 1) c++ } END { print c + 0 }' "$STATE_DIR/.lsof.tmp"
}
holder_re() { case "$1" in uv) echo '(^|/)uvx?( |$)' ;; _npx|_cacache) echo '(^|/)(npx|npm)( |$)' ;; *) echo '' ;; esac; }
excluded() { local x; for x in ${CFG_EXCLUDES[@]+"${CFG_EXCLUDES[@]}"}; do case "$1" in $x) return 0 ;; esac; done; return 1; }
census_expand() {  # → E_P E_C E_H, deterministic glob order; paths with a tab are skipped
  local spec cls rest glob hint p IFS
  E_P=(); E_C=(); E_H=()
  for spec in "${DEFAULT_PATHS[@]}" ${CFG_PATHS[@]+"${CFG_PATHS[@]}"}; do
    cls="${spec%%|*}"; rest="${spec#*|}"; glob="${rest%%|*}"; hint="${rest#*|}"
    IFS=$'\n'
    for p in $glob; do
      [ -e "$p" ] || continue
      case "$p" in *$'\t'*) continue ;; esac
      excluded "$p" && continue
      E_P+=("$p"); E_C+=("$cls"); E_H+=("$hint")
    done
    unset IFS
  done
}
census_offenders() {  # known producer patterns: match count, allocated KB, live producer processes
  local spec name rest glob re note p cnt kb live rem IFS
  local -a hits
  : >"$OFFENDER_TSV.tmp"
  for spec in "${DEFAULT_OFFENDERS[@]}" ${CFG_OFFENDERS[@]+"${CFG_OFFENDERS[@]}"}; do
    name="${spec%%|*}"; rest="${spec#*|}"; glob="${rest%%|*}"; rest="${rest#*|}"; re="${rest%%|*}"; note="${rest#*|}"
    hits=(); IFS=$'\n'; for p in $glob; do [ -e "$p" ] && hits+=("$p"); done; unset IFS
    cnt=${#hits[@]}; kb=0; live=0
    rem=$(( CENSUS_BUDGET_S - (SECONDS - CENSUS_T0) )); [ "$rem" -le 10 ] || rem=10
    if [ "$cnt" -gt 0 ] && [ "$rem" -ge 1 ]; then
      kb="$(bounded "$rem" ${LOWPRIO[@]+"${LOWPRIO[@]}"} find "${hits[@]}" -xdev -type f -exec stat -f '%b' {} + 2>/dev/null | awk '{ b += $1 } END { printf "%d", b / 2 }' || true)"
    fi
    [ -z "$re" ] || live="$(printf '%s\n' "$PS_ARGS" | awk -v re="$re" '{ a = $0; sub(/^ *[0-9]+ /, "", a); if (a ~ re) c++ } END { print c + 0 }')"
    printf '%s\t%s\t%s\t%s\t%s\n' "$name" "$cnt" "${kb:-0}" "$live" "$note" >>"$OFFENDER_TSV.tmp"
  done
  mv -f "$OFFENDER_TSV.tmp" "$OFFENDER_TSV"
}
run_census() {  # round-robin, budget-bounded; unmeasured entries keep their previous row
  local n i j cur rem pt p m kb nm files rc dm hold hn hl lo app cls pa gk gr done_n=0 now base
  CENSUS_T0=$SECONDS; now=$(date +%s); census_expand; n=${#E_P[@]}; [ -f "$CENSUS_TSV" ] || : >"$CENSUS_TSV"
  PS_ARGS="$(ps -Ao pid=,args= 2>/dev/null || true)"; PS_COMM="$(ps -Ao pid=,comm= 2>/dev/null || true)"
  APPS_RUNNING="$(bounded 5 lsappinfo list 2>/dev/null | sed -n 's/.*bundleID="\([^"]*\)".*/\1/p' || true)"
  { bounded 10 lsof -nP -w -F n -u "$(id -u)" 2>/dev/null || true; } | awk -v h="$HOME/" -v t="$_T/" \
    'substr($0,1,1) == "n" && (index($0, "n" h) == 1 || index($0, "n" t) == 1)' >"$STATE_DIR/.lsof.tmp" 2>/dev/null || true
  census_offenders
  cur="$(cat "$STATE_DIR/.census-cursor" 2>/dev/null || echo 0)"; case "$cur" in ''|*[!0-9]*) cur=0 ;; esac
  [ "$n" -gt 0 ] && cur=$(( cur % n ))
  : >"$STATE_DIR/.census-new.tmp"
  for (( i = 0; i < n; i++ )); do
    rem=$(( CENSUS_BUDGET_S - (SECONDS - CENSUS_T0) )); [ "$rem" -ge 2 ] || break
    j=$(( (cur + i) % n )); p="${E_P[$j]}"; base="$(basename "$p")"
    pt=$CENSUS_PATH_TIMEOUT_S; [ "$pt" -le "$rem" ] || pt=$rem
    m="$(measure "$p" "$pt")"; read -r kb nm files rc <<<"$m"
    dm="$(stat -f %m "$p" 2>/dev/null || echo 0)"
    hold="$(holders "$p" "$(holder_re "$base")")"; hn="${hold%%|*}"; hl="${hold#*|}"
    lo="$(lsof_count "$p")"; app="$(app_state "$base")"
    cls="$(core_classify "${E_C[$j]}" "$base" "$(( hn + ${lo:-0} ))" "$app")"
    pa=0; ! is_timeout "${rc:-0}" || pa=1
    gk=-; gr=-
    read -r gk gr <<<"$(awk -F'\t' -v p="$p" -v kb="$kb" -v now="$now" -v pa="$pa" '$1 == p && $9 == "0" && pa == "0" && $8 + 0 < now + 0 {
        d = kb - $4; printf "%d %.1f", d, (d / 1024) / ((now - $8) / 3600); f = 1; exit } END { if (!f) print "- -" }' "$CENSUS_TSV" 2>/dev/null || echo '- -')"
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$p" "$cls" "${E_H[$j]}" "${kb:-0}" "${files:-0}" \
      "${nm:-0}" "$dm" "$now" "$pa" "$hn" "${hl:--}" "${lo:--}" "$app" "${gk:--}" "${gr:--}" >>"$STATE_DIR/.census-new.tmp"
    done_n=$(( done_n + 1 ))
  done
  [ "$n" -gt 0 ] && printf '%s\n' $(( (cur + done_n) % n )) >"$STATE_DIR/.census-cursor"
  { [ "$n" -gt 0 ] && printf '%s\n' "${E_P[@]}"; } >"$STATE_DIR/.census-order.tmp" || true
  awk -F'\t' 'FILENAME == ARGV[1] { nw[$1] = $0; next } FILENAME == ARGV[2] { od[$1] = $0; next }
              { if ($0 in nw) print nw[$0]; else if ($0 in od) print od[$0] }' \
    "$STATE_DIR/.census-new.tmp" "$CENSUS_TSV" "$STATE_DIR/.census-order.tmp" >"$CENSUS_TSV.tmp" 2>/dev/null || true
  mv -f "$CENSUS_TSV.tmp" "$CENSUS_TSV"
  rm -f "$STATE_DIR/.census-new.tmp" "$STATE_DIR/.census-order.tmp" "$STATE_DIR/.lsof.tmp"
  CENSUS_MEASURED=$done_n; CENSUS_TOTAL=$n; CENSUS_DURATION_S=$(( SECONDS - CENSUS_T0 ))
}
