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
SELF="${BASH_SOURCE[0]}"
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
  if [ "$pid" -gt 0 ] && /bin/ps -p "$pid" >/dev/null 2>&1 && [ "$age" -lt "$LOCK_STALE_S" ]; then return 1; fi
  rm -f "$LOCK_DIR/pid"; rmdir "$LOCK_DIR" 2>/dev/null || return 1
  mkdir "$LOCK_DIR" 2>/dev/null || return 1
  printf '%s\n' "$$" >"$LOCK_DIR/pid"; log "LOCK-STOLEN stale lock (pid=$pid age=${age}s)"; return 0
}
release_lock() {
  [ "$(cat "$LOCK_DIR/pid" 2>/dev/null || true)" = "$$" ] || return 0
  rm -f "$LOCK_DIR/pid"; rmdir "$LOCK_DIR" 2>/dev/null || true
}
