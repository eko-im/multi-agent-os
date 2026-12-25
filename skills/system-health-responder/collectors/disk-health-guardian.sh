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
# processes (signals go only to its own probe's process group), uses no network and no sudo, and logs
# no argv (holder = pid + executable basename; paths as ~/...). --dry-run also
# suppresses notifications, seeds, seed moves and SUGGESTIONS.md.
#
# Usage: disk-health-guardian.sh [--dry-run] [--census] [--print] [--self-test] [--version]
#        disk-health-guardian.sh --core <forecast|alert|notify|classify|df-parse|bounded|measure> ARGS  (tests)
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
# normalized so every check below sees the real final component: repeated and trailing slashes
# collapse; a relative path or a . / .. component is refused (a trailing "/" or "/." would let -L miss a symlink)
_SD_RAW="${DHG_STATE_DIR:-$HOME/.local/state/disk-health-guardian}"   # checked raw: $( ) below strips trailing newlines
case "$_SD_RAW" in *[[:cntrl:]]*) emit_err -32602 "state dir must not contain control characters (newline, tab)"; exit 2 ;; esac   # find output is newline-delimited
STATE_DIR="$(printf '%s' "$_SD_RAW" | tr -s /)"
[ "$STATE_DIR" = / ] || STATE_DIR="${STATE_DIR%/}"
case "$STATE_DIR" in /*) ;; *) emit_err -32602 "state dir must be an absolute path"; exit 2 ;; esac
case "$STATE_DIR/" in */./*|*/../*) emit_err -32602 "state dir must not contain . or .. components"; exit 2 ;; esac
LOG="$STATE_DIR/guardian.log"; CONTRACT="$STATE_DIR/disk-health.json"
CENSUS_TSV="$STATE_DIR/census.tsv"; OFFENDER_TSV="$STATE_DIR/offenders.tsv"
SAMPLES_V2="$STATE_DIR/samples.v2"; LOCK_FILE="$STATE_DIR/.guardian.flock"
CONFIG_FILE="${DHG_CONFIG:-${XDG_CONFIG_HOME:-$HOME/.config}/disk-health-guardian/guardian.conf}"
umask 077
export LC_ALL=C   # deterministic numbers (a pt_BR decimal comma broke the forecast JSON), sorting and globs; ps and lsof get UTF-8 explicitly
ts()  { date +'%Y-%m-%dT%H:%M:%S%z'; }
# one line per call; the token `free=` is reserved for the single per-tick sample line (log_free),
# so no path, process name or file name can forge a sample for compute_burndown()
# Every builtin write to a file runs in a subshell: when a write fails (ENOSPC, EFBIG), bash keeps the
# unwritten bytes in its stdout buffer and flushes them into the next command substitution; a subshell
# discards them with itself.
log() { local m="$*"; m="${m//$'\n'/ }"; m="${m//$'\r'/ }"; m="${m//free=/free_}"
  ( printf '%s  %s\n' "$(ts)" "$m" ) >>"$LOG" 2>/dev/null || true; }  # ENOSPC must not abort
log_free() {  # $1=integer GiB $2=prefix $3=suffix: the one `free=<N>G` line per tick
  local p="${2//free=/free_}" s="${3//free=/free_}"
  ( printf '%s  %s free=%dG %s\n' "$(ts)" "$p" "$1" "$s" ) >>"$LOG" 2>/dev/null || true; }
# shellcheck disable=SC2088
tilde() { case "$1" in "$HOME"/*) printf '~/%s' "${1#"$HOME"/}" ;; *) printf '%s' "$1" ;; esac; }

# bounded SECONDS CMD...: process-group supervisor (rc 124 = timed out). A perl reaper leads a new
# process group and runs the probe in it. Signals go to that group only, never to a pid, so a reused
# pid is never hit. When the probe exits, the reaper ends whatever it left in the group; at the
# deadline, on TERM/INT/HUP, or when the guardian is gone (parent changed or guardian pid gone,
# checked every 0.2 s), the supervisor ends the group; the
# reaper's own alarm (deadline + 2 s) ends it even if the guardian and the supervisor were killed.
bounded() { /usr/bin/perl -e '
  use Time::HiRes ();
  my $gp = shift; my $s = shift; $s = 1 unless $s >= 1; my $pp = getppid();
  pipe(my $r, my $w) or exit 126;
  my $c = fork; exit 126 unless defined $c;
  if (!$c) {   # reaper: group leader; its group holds the probe and everything the probe starts
    close $r; setpgrp(0, 0); $SIG{PIPE} = "IGNORE";   # a dead supervisor must not stop the group cleanup below
    my $sweep = sub { $SIG{TERM} = "IGNORE"; kill "TERM", -$$; Time::HiRes::sleep(0.2); kill "KILL", -$$ };
    $SIG{ALRM} = sub { syswrite $w, "124\n"; $sweep->() };
    $SIG{$_} = $sweep for qw(TERM INT HUP);
    alarm($s + 2);
    my $g = fork; if (!defined $g) { syswrite $w, "126\n"; exit 0 }
    if (!$g) { close $w; $SIG{$_} = "DEFAULT" for qw(ALRM TERM INT HUP PIPE); exec { $ARGV[0] } @ARGV; exit 127 }
    waitpid($g, 0); my $st = $?;
    syswrite $w, ((($st & 127) ? 128 + ($st & 127) : $st >> 8) . "\n"); alarm 0;
    kill "KILL", -$$;   # last act: what the probe left in the group ends with the reaper
    exit 0;
  }
  close $w; setpgrp($c, $c);
  my ($cs, $to) = (-1, 0);   # the group is signalled only while its leader is unreaped
  my $live = sub { return 0 if $cs >= 0; my $x = waitpid($c, 1); if ($x == $c || $x < 0) { $cs = $?; return 0 } 1 };   # 1 = WNOHANG
  my $end = sub { $live->() or return; kill "TERM", -$c; my $t = Time::HiRes::time();
    while ($live->() && Time::HiRes::time() - $t < 1) { Time::HiRes::sleep(0.05) }
    kill "KILL", -$c if $live->(); waitpid($c, 0) if $cs < 0 };
  $SIG{$_} = sub { $end->(); exit 143 } for qw(TERM INT HUP);
  $SIG{CHLD} = sub { }; my $t0 = Time::HiRes::time();
  while ($live->()) {
    if (getppid() != $pp || !kill(0, $gp)) { $end->(); exit 143 }   # guardian gone (direct parent or via a subshell)
    if (Time::HiRes::time() - $t0 >= $s) { $to = 1; $end->(); last }
    select(undef, undef, undef, 0.2);
  }
  exit 124 if $to;
  my $line = ""; sysread($r, $line, 64);
  exit($1 + 0) if $line =~ /^(\d+)/;
  exit(($cs & 127) ? 128 + ($cs & 127) : $cs >> 8)' "$$" "$@"; }
is_timeout() { [ "$1" -eq 124 ] || [ "$1" -eq 142 ]; }
LOWPRIO=()   # background QoS throttles I/O as well as CPU; nice is the fallback
if [ -x /usr/sbin/taskpolicy ]; then LOWPRIO=(/usr/sbin/taskpolicy -b); elif [ -x /usr/bin/nice ]; then LOWPRIO=(/usr/bin/nice -n 19); fi

# ── config: defaults < config file (key=value, never sourced) < DHG_<KEY> env ────
NUM_KEYS="PRED_ALERT_H PRED_MIN_CONF_PCT EARLY_FREE_GB LOW_FREE_GB CRIT_FREE_GB BURN_DROP_GB BURN_TTZ_MIN HYSTERESIS_GB FORECAST_MIN_SAMPLES FORECAST_WINDOW RECLAIM_JUMP_GB R2_MIN_PCT CENSUS_EVERY CENSUS_BUDGET_S CENSUS_PATH_TIMEOUT_S ANOMALY_MB_PER_H NOTIFY_REPEAT_S SEED_TTL_H LOG_MAX_BYTES"
# shellcheck disable=SC2034  # DEF_* are read through ${!d} in resolve_config
DEF_EARLY_FREE_GB=20 DEF_LOW_FREE_GB=15 DEF_CRIT_FREE_GB=8 DEF_BURN_DROP_GB=3 DEF_BURN_TTZ_MIN=30 \
DEF_HYSTERESIS_GB=2 DEF_FORECAST_MIN_SAMPLES=6 DEF_FORECAST_WINDOW=36 DEF_RECLAIM_JUMP_GB=5 DEF_R2_MIN_PCT=30 \
DEF_CENSUS_EVERY=3 DEF_CENSUS_BUDGET_S=50 DEF_CENSUS_PATH_TIMEOUT_S=15 DEF_ANOMALY_MB_PER_H=1024 \
DEF_PRED_ALERT_H=3 DEF_PRED_MIN_CONF_PCT=50 DEF_NOTIFY_REPEAT_S=21600 DEF_SEED_TTL_H=24 DEF_LOG_MAX_BYTES=4194304
CFG_PATHS=(); CFG_OFFENDERS=(); CFG_EXCLUDES=(); CONFIG_ERRORS=""
CFG_ERR_N=0
cfg_err() {  # config error list, capped: many bad lines must not make each tick slower (bash copies the string per append)
  CFG_ERR_N=$(( CFG_ERR_N + 1 ))
  if [ "$CFG_ERR_N" -le 50 ]; then CONFIG_ERRORS="$CONFIG_ERRORS $1"; elif [ "$CFG_ERR_N" -eq 51 ]; then CONFIG_ERRORS="$CONFIG_ERRORS more-errors-not-listed"; fi
}
load_config() {  # lines: KEY=N · "path CLASS|GLOB|HINT" · "offender NAME|GLOB|ARGS_ERE|NOTE" · "exclude GLOB"
  local line k v
  [ -f "$CONFIG_FILE" ] || return 0
  [ -r "$CONFIG_FILE" ] || { CONFIG_ERRORS="$CONFIG_ERRORS config-unreadable"; return 0; }   # defaults, not a failed tick
  [ "$(stat -L -f %z "$CONFIG_FILE" 2>/dev/null || echo 0)" -le 1048576 ] || { CONFIG_ERRORS="$CONFIG_ERRORS config-too-large"; return 0; }
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"   # a CRLF config reads like an LF one
    case "$line" in
      ''|'#'*) continue ;;
      'path '*) v="${line#path }"; k="${v#*|}"   # globs must be absolute: a relative one could hand find a name such as -delete
        case "${k%%|*}" in /*) CFG_PATHS+=("$v") ;; *) cfg_err relative-glob:path ;; esac; continue ;;
      'offender '*) v="${line#offender }"; k="${v#*|}"
        case "${k%%|*}" in /*) CFG_OFFENDERS+=("$v") ;; *) cfg_err relative-glob:offender ;; esac; continue ;;
      'exclude '*) v="${line#exclude }"; while [ "${#v}" -gt 1 ] && [ "${v%/}" != "$v" ]; do v="${v%/}"; done   # census paths carry no trailing slash
        case "$v" in /*) CFG_EXCLUDES+=("$v") ;; *) cfg_err relative-glob:exclude ;; esac; continue ;;
      *=*) ;;
      *) cfg_err bad-line; continue ;;
    esac
    k="${line%%=*}"; v="${line#*=}"
    case "$k" in ''|*[!A-Z0-9_]*) cfg_err bad-key; continue ;; esac
    case " $NUM_KEYS " in *" $k "*) printf -v "CFG_$k" '%s' "$v" ;; *) cfg_err "unknown-key:$k" ;; esac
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
  [ "$FORECAST_MIN_SAMPLES" -ge 3 ] || { CONFIG_ERRORS="$CONFIG_ERRORS min:FORECAST_MIN_SAMPLES>=3"; FORECAST_MIN_SAMPLES=$DEF_FORECAST_MIN_SAMPLES; }
  [ "$FORECAST_WINDOW" -ge "$FORECAST_MIN_SAMPLES" ] || { CONFIG_ERRORS="$CONFIG_ERRORS order:FORECAST_WINDOW>=MIN"; FORECAST_MIN_SAMPLES=$DEF_FORECAST_MIN_SAMPLES FORECAST_WINDOW=$DEF_FORECAST_WINDOW; }
  [ "$CENSUS_EVERY" -ge 1 ] || { CONFIG_ERRORS="$CONFIG_ERRORS min:CENSUS_EVERY>=1"; CENSUS_EVERY=$DEF_CENSUS_EVERY; }
  { [ "$CENSUS_BUDGET_S" -le 60 ] && [ "$CENSUS_PATH_TIMEOUT_S" -ge 1 ] && [ "$CENSUS_PATH_TIMEOUT_S" -le "$CENSUS_BUDGET_S" ]; } \
    || { CONFIG_ERRORS="$CONFIG_ERRORS bound:1<=PATH_TIMEOUT<=BUDGET<=60"; CENSUS_BUDGET_S=$DEF_CENSUS_BUDGET_S CENSUS_PATH_TIMEOUT_S=$DEF_CENSUS_PATH_TIMEOUT_S; }
  [ "$R2_MIN_PCT" -le 100 ] || { CONFIG_ERRORS="$CONFIG_ERRORS bound:R2_MIN_PCT<=100"; R2_MIN_PCT=$DEF_R2_MIN_PCT; }
  [ "$PRED_MIN_CONF_PCT" -le 100 ] || { CONFIG_ERRORS="$CONFIG_ERRORS bound:PRED_MIN_CONF_PCT<=100"; PRED_MIN_CONF_PCT=$DEF_PRED_MIN_CONF_PCT; }
  [ "$LOG_MAX_BYTES" -ge 65536 ] || { CONFIG_ERRORS="$CONFIG_ERRORS min:LOG_MAX_BYTES>=65536"; LOG_MAX_BYTES=$DEF_LOG_MAX_BYTES; }
  case "$CONFIG_ERRORS" in *order:CRIT*) EARLY_FREE_GB=$DEF_EARLY_FREE_GB LOW_FREE_GB=$DEF_LOW_FREE_GB CRIT_FREE_GB=$DEF_CRIT_FREE_GB ;; esac
  return 0
}

# ── state safety: owner-only dir; persistent names must be absent or a regular file with one link.
# Whole-file writes go through a fresh mktemp file (O_EXCL) and an atomic rename, so an existing
# link at a state name is replaced, never written through; appends (log, seeds) need a single-link
# regular file. The run lock (.guardian.flock) is held by lockf(1) around the worker (see main).
STATE_NAMES="guardian.log disk-health.json census.tsv offenders.tsv samples.v2 alert-state SUGGESTIONS.md .census-cursor .census-tick .healthy-streak .guardian.flock"
STATE_MAX_BYTES=16777216   # every state file but the log stays far below this; it bounds each unsupervised read
FIND_ERR_MAX_KB=1024       # cap on one walk's find stderr (.find-err), read by grep without a supervisor
BURN_MIN_INTERVAL_S=120    # burn rule and census growth need samples at least this far apart (launchd ticks every 600 s)
PROTECTED_MAX_PATHS=4096   # protected paths passed to the contract; over it, no recommendation is made (fail closed)
CENSUS_MAX_ENTRIES=2000; OFFENDER_MAX_MATCHES=500; CENSUS_TRUNCATED=0   # per tick: expanded census paths; matches per offender pattern (keeps find argv under ARG_MAX)
regular_single() { [ ! -L "$1" ] && [ -f "$1" ] && [ "$(stat -f %l "$1" 2>/dev/null)" = 1 ]; }
state_integrity() {
  local m n
  { [ -d "$STATE_DIR" ] && [ ! -L "$STATE_DIR" ] && [ -O "$STATE_DIR" ]; } || return 1
  m="$(stat -L -f %Lp "$STATE_DIR" 2>/dev/null)" || return 1
  case "$m" in ''|*[!0-7]*) return 1 ;; esac
  [ $(( 8#$m & 8#022 )) -eq 0 ] || return 1
  [ ! -L "$STATE_DIR/consumed" ] || return 1
  [ ! -e "$STATE_DIR/consumed" ] || [ -d "$STATE_DIR/consumed" ] || return 1
  # an ACL that lets another user or group create or remove entries breaks the owner-only boundary as much as
  # mode bits do. ls output is read whole first: a failed ls refuses, and a long ACL cannot end a pipeline early
  local acl; acl="$(ls -lde "$STATE_DIR" 2>/dev/null)" || return 1
  ! printf '%s\n' "$acl" | awk -v u="user:$(id -un)" 'NR > 1 && $2 != u && / allow / && /(write|add_file|add_subdirectory|delete_child|append)/ { f = 1 }
    END { exit !f }' || return 1
  for n in $STATE_NAMES; do
    if [ -e "$STATE_DIR/$n" ] || [ -L "$STATE_DIR/$n" ]; then
      regular_single "$STATE_DIR/$n" || return 1
      [ "$n" = guardian.log ] || [ "$(stat -f %z "$STATE_DIR/$n" 2>/dev/null || echo $(( STATE_MAX_BYTES + 1 )))" -le "$STATE_MAX_BYTES" ] || return 1
    fi
  done
}
put() {  # $1=target; stdin → fresh mktemp file → atomic rename onto the target
  local t; t="$(mktemp "$STATE_DIR/.put.XXXXXX")" || return 1
  if cat >"$t" && mv -fh "$t" "$1"; then return 0; fi
  rm -f "$t"; return 1
}

# ── sampling (read-only probes, each bounded) ──────────────────────────────────
# pure core: `df -kP` output on stdin → "avail_kb cap_pct total_kb used_kb", or "unknown" (fail closed)
core_df_parse() {
  awk 'NR==2 { a=$4; c=$5; t=$2; u=$3; sub(/%$/,"",c)
         if (a ~ /^[0-9]+$/ && c ~ /^[0-9]+$/ && t ~ /^[0-9]+$/ && u ~ /^[0-9]+$/ && t+0 > 0 && a+0 <= t+0) { print a, c, t, u; ok=1 } }
       END { if (!ok) print "unknown" }'
}
num_or_empty() { case "$1" in ''|*[!0-9]*) printf '' ;; *) printf '%s' "$1" ;; esac; }
sample_disk() {  # DF_OK AVAIL_KB AVAIL_GB CAP_PCT TOTAL_KB USED_KB CTR_FREE_B CTR_SIZE_B IMPORTANT_B PURGE_EST_B
  local out p rc=0
  out="$(bounded 10 df -kP "$DATA_VOL" 2>/dev/null)" || rc=$?
  if [ "$rc" -eq 0 ]; then out="$(printf '%s\n' "$out" | core_df_parse)"; else out=unknown; fi   # df rc != 0 fails closed
  DF_OK=0; AVAIL_KB=0; AVAIL_GB=0; CAP_PCT=0; TOTAL_KB=0; USED_KB=0
  case "$out" in
    unknown|'') ;;
    *) { read -r AVAIL_KB CAP_PCT TOTAL_KB USED_KB || true; } < <(printf '%s\n' "$out"); DF_OK=1; AVAIL_GB=$(( AVAIL_KB / 1048576 )) ;;   # no here-string: it needs a temp file, which a full disk refuses
  esac
  CTR_FREE_B=""; CTR_SIZE_B=""; IMPORTANT_B=""; PURGE_EST_B=""
  p="$(mktemp "$STATE_DIR/.diskutil.XXXXXX" 2>/dev/null || true)"
  if [ -n "$p" ] && bounded 10 diskutil info -plist "$DATA_VOL" >"$p" 2>/dev/null; then
    CTR_FREE_B="$(num_or_empty "$(bounded 5 plutil -extract APFSContainerFree raw -o - "$p" 2>/dev/null || true)")"
    CTR_SIZE_B="$(num_or_empty "$(bounded 5 plutil -extract APFSContainerSize raw -o - "$p" 2>/dev/null || true)")"
  fi
  [ -z "$p" ] || rm -f "$p"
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
core_classify() {  # $1=spec-class $2=name $3=holders (count, or "unknown" when lsof failed) $4=app_state(running|installed|absent|unknown|n/a) [$5=path under HOME]
  local n fp h="${3:-0}"; n="$(printf '%s' "$2" | tr '[:upper:]' '[:lower:]')"; fp="$(printf '%s' "${5:-$2}" | tr '[:upper:]' '[:lower:]')"
  case "$h" in unknown) ;; ''|*[!0-9]*) h=0 ;; esac
  case "$fp" in *1password*|*openclaw*|*omniroute*|*keychain*|*gnupg*|*op-service*) echo protected; return 0 ;; esac   # anywhere in the path: 1Password/Cache too
  case "$1" in protected) echo protected; return 0 ;; operator-decision) echo operator-decision; return 0 ;; auto|regenerable) ;; *) echo operator-decision; return 0 ;; esac   # an unknown spec class fails closed first
  # model data and agent state, by any component of the path (a `path auto` line on ~/.codex or ~/.claude/projects/* too)
  case "/$fp/" in */lm-studio/*|*/whisper/*|*/qmd/*|*/huggingface/*|*/codex-runtimes/*|*/claude*|*/.claude/*|*/.codex/*) echo operator-decision; return 0 ;; esac
  [ "$4" != unknown ] || { echo operator-decision; return 0; }   # a failed bundle-ID lookup outranks a live holder, as the contract orders them
  if { [ "$h" != unknown ] && [ "$h" -gt 0 ]; } || [ "$4" = running ]; then echo gated-live-holder; return 0; fi
  [ "$h" != unknown ] || { echo operator-decision; return 0; }   # open files not proven absent
  case "$1:$4" in *:unknown) echo operator-decision ;; auto:*|regenerable:*) echo regenerable ;; *) echo operator-decision ;; esac
}
PS_ARGS=""; PS_COMM=""; APPS_RUNNING=""; LSOF_SNAP=""; OFF_NEW=""; PS_OK=0; APPS_OK=0; LSOF_OK=0   # per-census snapshots, memory only (argv never written)
holder_total() {  # $1=ps holders (count|unknown) $2=lsof count ("" = unknown) → count, or unknown when no holder is proven and a source failed
  local h="${1:-unknown}" l="${2:-unknown}"
  case "$h" in *[!0-9]*) h=unknown ;; esac; case "$l" in *[!0-9]*) l=unknown ;; esac
  if [ "$h" != unknown ] && [ "$l" != unknown ]; then echo $(( h + l )); return 0; fi
  if [ "$h" != unknown ] && [ "$h" -gt 0 ]; then echo "$h"; return 0; fi
  if [ "$l" != unknown ] && [ "$l" -gt 0 ]; then echo "$l"; return 0; fi
  echo unknown
}
holders() {  # $1=path $2=extra ERE → "count|pid:comm,..." (comm = executable basename, never argv)
  local pids p out="" n=0 c
  [ "$PS_OK" = 1 ] || { printf 'unknown|'; return 0; }   # ps failed: holders not proven absent
  # paths and EREs reach awk through ENVIRON: awk -v would interpret backslashes in them
  # a holder's args name the path itself or something under it ("~/.cache/uv-extra" is not under "~/.cache/uv")
  pids="$(printf '%s\n' "$PS_ARGS" | DHG_PRE="$1" DHG_RE="$2" awk -v me="$$" 'function under(s, p,   i, c) { while ((i = index(s, p)) > 0) {
             c = substr(s, i + length(p), 1); if (c !~ /[A-Za-z0-9._+@%-]/ || substr(p, length(p)) == "/") return 1; s = substr(s, i + 1) } return 0 }
           BEGIN { pre = ENVIRON["DHG_PRE"]; re = ENVIRON["DHG_RE"] } $1 != me { a = $0; sub(/^ *[0-9]+ /, "", a)
           if (under(a, pre) || (re != "" && a ~ re)) print $1 }')"
  for p in $pids; do
    n=$((n + 1)); [ "$n" -le 3 ] || continue
    c="$(printf '%s\n' "$PS_COMM" | awk -v p="$p" '$1 == p { sub(/^ *[0-9]+ /, ""); sub(/ +$/, ""); k = split($0, x, "/"); print x[k]; exit }')"
    out="${out:+$out,}$p:${c:-?}"
  done
  printf '%s|%s' "$n" "$out"
}
app_state() {  # $1=cache dir name [$2=seconds left in the census budget] → running|installed|absent|unknown|n/a, by bundle ID only
  local id="$1" hits rc t="${2:-5}"
  printf '%s\n' "$id" | grep -E '^[A-Za-z0-9-]+([.][A-Za-z0-9-]+)+$' >/dev/null || { echo n/a; return 0; }
  [ "$APPS_OK" = 1 ] || { echo unknown; return 0; }   # lsappinfo failed: a running app is not proven absent
  printf '%s\n' "$APPS_RUNNING" | grep -Fxi -- "$id" >/dev/null && { echo running; return 0; }
  [ "$t" -le 5 ] || t=5; [ "$t" -ge 1 ] || { echo unknown; return 0; }   # the lookup counts against the census budget
  hits="$(bounded "$t" mdfind "kMDItemCFBundleIdentifier == '$id'" 2>/dev/null)" && rc=0 || rc=$?
  [ "$rc" -eq 0 ] || { echo unknown; return 0; }
  if [ -n "$hits" ]; then echo installed; else echo absent; fi
}
measure() {  # $1=path [$2=timeout] → "kb newest_file_mtime files path_mtime rc"; allocated = st_blocks
  # rc: 0 complete (files that vanished mid-walk do not count), 124/142 timed out, 2 find stopped or could not read part of it
  local rc=0 ef
  ef="$(mktemp "$STATE_DIR/.find-err.XXXXXX" 2>/dev/null)" || ef=""
  # find's stderr is capped as it is written (ulimit -f, regular files only): at the cap find gets SIGXFSZ, so the walk is partial
  if ( ulimit -f "$FIND_ERR_MAX_KB" 2>/dev/null; bounded "${2:-$CENSUS_PATH_TIMEOUT_S}" ${LOWPRIO[@]+"${LOWPRIO[@]}"} find "$1" -xdev -exec stat -f '%m %b %Sp' {} + 2>"${ef:-/dev/null}" ) \
    | awk 'NR == 1 { d = $1 } substr($3, 1, 1) == "-" { b += $2; if ($1 > m) m = $1; n++ } END { printf "%d %d %d %d", b / 2, m, n, d }'; then rc=0; else rc=$?; fi
  # find exits 1 when an entry failed; it is complete only when every error names a path that vanished.
  # "find: fts_read: ..." means find gave up the walk; any other exit (a signal) is partial, and so is a
  # stderr that reached the cap, even when the cut fell exactly at the end of a line
  if [ -n "$ef" ] && [ "$(stat -f %z "$ef" 2>/dev/null || echo 0)" -ge $(( FIND_ERR_MAX_KB * 1024 )) ]; then [ "$rc" -eq 0 ] || is_timeout "$rc" || rc=2
  elif [ "$rc" -eq 1 ] && [ -n "$ef" ] && [ -s "$ef" ] && ! grep -Ev '^(find|stat): /.*: No such file or directory$' "$ef" >/dev/null 2>&1; then rc=0
  elif [ "$rc" -ne 0 ] && ! is_timeout "$rc"; then rc=2; fi
  rm -f ${ef:+"$ef"}
  printf ' %s' "$rc"
}
lsof_count() {  # $1=path → open files under it (from the census lsof snapshot) or "" when unknown
  local f="$1" r d
  [ "$LSOF_OK" = 1 ] || { printf ''; return 0; }   # lsof failed, timed out or was cut at the cap: unknown, not zero
  # lsof reports real paths, and the snapshot keeps only those under $HOME or $TMPDIR: resolve symlinks, and
  # a path whose real location is outside those roots has unknown open files, not zero
  if [ -d "$f" ]; then r="$(cd "$f" 2>/dev/null && pwd -P)" || r=""
  else r="$(/usr/bin/perl -MCwd=abs_path -e 'my $p = abs_path($ARGV[0]); print $p if defined $p' "$f" 2>/dev/null)" || r=""; fi   # follows a symlink to a file too
  [ -n "$r" ] || { printf ''; return 0; }
  case "$r" in /private/var/*) r="${r#/private}" ;; esac
  case "$r/" in "$HOME"/*|"$_T"/*) ;; *) printf ''; return 0 ;; esac
  [ -s "$LSOF_SNAP" ] || { echo 0; return 0; }
  DHG_P="$f" DHG_R="$r" awk 'BEGIN { f = ENVIRON["DHG_P"]; r = ENVIRON["DHG_R"] } substr($0,1,1) == "n" { p = substr($0, 2)
    if (p == f || index(p, f "/") == 1 || p == r || index(p, r "/") == 1) c++ } END { print c + 0 }' "$LSOF_SNAP"
}
holder_re() { case "$1" in uv) echo '(^|/)uvx?( |$)' ;; _npx|_cacache) echo '(^|/)(npx|npm)( |$)' ;; *) echo '' ;; esac; }
# shellcheck disable=SC2254  # exclude entries are globs by design
excluded() { local x; for x in ${CFG_EXCLUDES[@]+"${CFG_EXCLUDES[@]}"}; do case "$1" in $x) return 0 ;; esac; done; return 1; }
normp() {  # $1=path → NP without repeated slashes, "/./" or a trailing slash ("dir/", "a//b" and "a/./b" are one path)
  local s=/ d=// d2=/./; NP="$1"
  while [ "${NP#*//}" != "$NP" ]; do NP="${NP//$d/$s}"; done
  while [ "${NP#*/./}" != "$NP" ]; do NP="${NP//$d2/$s}"; done
  while [ "${#NP}" -gt 1 ] && [ "${NP%/}" != "$NP" ]; do NP="${NP%/}"; done
}
census_expand_raw() {  # → E_P E_C E_H, deterministic glob order; paths with a tab are skipped
  local spec cls rest glob hint p IFS
  E_P=(); E_C=(); E_H=()
  for spec in ${CFG_PATHS[@]+"${CFG_PATHS[@]}"} "${DEFAULT_PATHS[@]}"; do   # config lines first: the entry cap must not drop them
    cls="${spec%%|*}"; rest="${spec#*|}"; glob="${rest%%|*}"; hint="${rest#*|}"
    IFS=$'\n'
    for p in $glob; do
      [ -e "$p" ] || continue
      normp "$p"; p="$NP"; case "$p" in */.|*/..) continue ;; esac   # a ".*" glob also yields "~/." and "~/..": not entries
      case "$p" in *$'\t'*|*$'\n'*) continue ;; esac
      excluded "$p" && continue
      E_P+=("$p"); E_C+=("$cls"); E_H+=("$hint")
      [ "${#E_P[@]}" -lt "$CENSUS_MAX_ENTRIES" ] || { CENSUS_TRUNCATED=1; unset IFS; return 0; }
    done
    unset IFS
  done
}
census_expand() {  # one entry per path: a path listed twice (a config `path` line under a default glob) keeps the most restrictive class
  local p c h; local -a P=() C=() H=()
  census_expand_raw
  [ "${#E_P[@]}" -gt 0 ] || return 0
  while IFS=$'\t' read -r p c h; do P+=("$p"); C+=("$c"); H+=("$h"); done < <(
    for (( k = 0; k < ${#E_P[@]}; k++ )); do printf '%s\t%s\t%s\n' "${E_P[$k]}" "${E_C[$k]}" "${E_H[$k]}"; done | awk -F'\t' '
      function rk(x) { return x == "protected" ? 3 : x == "operator-decision" ? 2 : x == "regenerable" ? 1 : x == "auto" ? 0 : 2 }
      { if (!($1 in c)) { o[++n] = $1; c[$1] = $2; h[$1] = $3 } else if (rk($2) > rk(c[$1])) { c[$1] = $2; h[$1] = $3 } }
      END { for (i = 1; i <= n; i++) printf "%s\t%s\t%s\n", o[i], c[o[i]], h[o[i]] }')
  [ "${#P[@]}" -gt 0 ] || return 1   # the merge failed: the caller logs CENSUS-FAILED and keeps the tick
  E_P=("${P[@]}"); E_C=("${C[@]}"); E_H=("${H[@]}")
}
protected_paths() {  # every existing path a `protected` spec names under the current config, one per line (for the contract)
  local spec glob rest p IFS
  for spec in ${CFG_PATHS[@]+"${CFG_PATHS[@]}"} "${DEFAULT_PATHS[@]}"; do
    [ "${spec%%|*}" = protected ] || continue
    rest="${spec#*|}"; glob="${rest%%|*}"; IFS=$'\n'
    for p in $glob; do
      [ -e "$p" ] || continue
      case "$p" in *$'\t'*|*$'\n'*) continue ;; esac
      normp "$p"; p="$NP"; case "$p" in */.|*/..) continue ;; esac
      printf '%s\n' "$p"
    done; unset IFS
  done
  # directories named for a sensitive app (the names core_classify protects) count as protected paths too, so an
  # entry containing one is operator-decision and a producer pattern inside one is never recommended
  local r nm
  for r in "$HOME" "$HOME/.config" "$HOME/.cache" "$HOME/Library" "$HOME/Library/Application Support" \
           "$HOME/Library/Group Containers" "$HOME/Library/Containers" "$HOME/Library/Caches"; do
    [ -d "$r" ] || continue
    for p in "$r"/* "$r"/.*; do
      [ -e "$p" ] || continue
      nm="$(printf '%s' "${p##*/}" | tr '[:upper:]' '[:lower:]')"
      case "$nm" in .|..) continue ;; *1password*|*openclaw*|*omniroute*|*keychain*|*gnupg*|*op-service*) ;; *) continue ;; esac
      case "$p" in *$'\t'*|*$'\n'*) continue ;; esac
      printf '%s\n' "$p"
    done
  done
}
census_offenders() {  # known producer patterns: match count, allocated KB, live producer processes, partial flag
  local spec name rest glob re note p cnt kb live rem ot ob IFS
  local -a hits
  ot="$(mktemp "$STATE_DIR/.offenders.XXXXXX")" || return 1
  for spec in "${DEFAULT_OFFENDERS[@]}" ${CFG_OFFENDERS[@]+"${CFG_OFFENDERS[@]}"}; do
    name="${spec%%|*}"; rest="${spec#*|}"; glob="${rest%%|*}"; rest="${rest#*|}"; re="${rest%%|*}"; note="${rest#*|}"
    name="${name//$'\t'/ }"; note="${note//$'\t'/ }"   # a tab would shift the offenders.tsv columns
    ob="${glob%%[*?[]*}"; [ "$ob" = "$glob" ] || ob="${ob%/*}"; normp "$ob"; ob="$NP"   # the fixed dir above the wildcards (the contract checks it against protected paths)
    hits=(); IFS=$'\n'
    for p in $glob; do
      case "$p" in *$'\n'*) continue ;; esac
      if [ -e "$p" ] && ! excluded "$p"; then hits+=("$p"); [ "${#hits[@]}" -lt "$OFFENDER_MAX_MATCHES" ] || { CENSUS_TRUNCATED=1; break; }; fi
    done; unset IFS
    cnt=${#hits[@]}; kb=0; live=0; op=0
    rem=$(( CENSUS_BUDGET_S - (SECONDS - CENSUS_T0) )); [ "$rem" -le 10 ] || rem=10
    if [ "$cnt" -gt 0 ] && [ "$rem" -ge 1 ]; then
      kb="$(bounded "$rem" ${LOWPRIO[@]+"${LOWPRIO[@]}"} find "${hits[@]}" -xdev -type f -exec stat -f '%b' {} + 2>/dev/null | awk '{ b += $1 } END { printf "%d", b / 2 }')" || op=1   # a lower bound
    elif [ "$cnt" -gt 0 ]; then op=1   # no budget left to measure
    fi
    if [ -n "$re" ]; then if [ "$PS_OK" = 1 ]; then live="$(printf '%s\n' "$PS_ARGS" | DHG_RE="$re" awk 'BEGIN { re = ENVIRON["DHG_RE"] } { a = $0; sub(/^ *[0-9]+ /, "", a); if (a ~ re) c++ } END { print c + 0 }')"; else live=-; fi; fi
    ( printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$name" "$cnt" "${kb:-0}" "$live" "$note" "$op" "$ob" ) >>"$ot" 2>/dev/null || { rm -f "$ot"; return 1; }
  done
  # left for run_census to install together with census.tsv, never a table the next tick would refuse
  if [ "$(stat -f %z "$ot" 2>/dev/null || echo $(( STATE_MAX_BYTES + 1 )))" -le "$STATE_MAX_BYTES" ]; then OFF_NEW="$ot"; return 0; fi
  rm -f "$ot"; return 1
}
brem() {  # $1=cap seconds → a census probe deadline: the cap or the budget left, at least 1 s
  local r=$(( CENSUS_BUDGET_S - (SECONDS - CENSUS_T0) )); [ "$r" -le "$1" ] || r=$1; [ "$r" -ge 1 ] || r=1; echo "$r"; }
census_abort() {  # removes what a census tick left: its temp files, the unset offenders table, the lsof snapshot
  rm -f ${cn:+"$cn"} ${co:+"$co"} ${ct:+"$ct"} ${cb:+"$cb"} ${OFF_NEW:+"$OFF_NEW"} ${LSOF_SNAP:+"$LSOF_SNAP"}; OFF_NEW=""; LSOF_SNAP=""; }
run_census() {  # round-robin, budget-bounded; unmeasured entries keep their previous row
  local n i j cur rem pt p m kb nm files rc dm hold hn hl lo app cls pa gk gr done_n=0 now base cn="" co="" ct="" cb="" hc ar ok off_ok=1
  CENSUS_T0=$SECONDS; now=$(date +%s); census_expand || return 1; n=${#E_P[@]}; [ -e "$CENSUS_TSV" ] || put "$CENSUS_TSV" </dev/null
  # ucomm is the kernel's executable name; comm can show a title the process rewrote (argv, secrets)
  PS_OK=0; PS_ARGS=""; PS_COMM=""
  if PS_ARGS="$(bounded "$(brem 5)" env LC_ALL=en_US.UTF-8 ps -Ao pid=,args= 2>/dev/null)" && PS_COMM="$(bounded "$(brem 5)" env LC_ALL=en_US.UTF-8 ps -Ao pid=,ucomm= 2>/dev/null)"; then PS_OK=1; else PS_ARGS=""; PS_COMM=""; fi   # UTF-8: without a locale ps escapes non-ASCII bytes
  LSOF_SNAP="$(mktemp "$STATE_DIR/.lsof.XXXXXX")" || LSOF_SNAP=""; LSOF_OK=0
  APPS_OK=0; APPS_RUNNING=""
  if APPS_RUNNING="$(bounded "$(brem 5)" lsappinfo list 2>/dev/null)"; then APPS_OK=1; APPS_RUNNING="$(printf '%s\n' "$APPS_RUNNING" | sed -n 's/.*bundleID="\([^"]*\)".*/\1/p')"; else APPS_RUNNING=""; fi
  # a UTF-8 locale: without one (launchd sets none) lsof escapes non-ASCII bytes and the paths no longer match
  if [ -n "$LSOF_SNAP" ] && bounded "$(brem 10)" env LC_ALL=en_US.UTF-8 lsof -nP -w -F n -u "$(id -u)" 2>/dev/null | awk -v h="$HOME/" -v t="$_T/" \
    '{ sub(/^n\/private\/var\//, "n/var/") } substr($0,1,1) == "n" && (index($0, "n" h) == 1 || index($0, "n" t) == 1)' 2>/dev/null \
    | head -c "$STATE_MAX_BYTES" >"$LSOF_SNAP" 2>/dev/null; then LSOF_OK=1; fi   # pipefail: any failure or timeout leaves it unknown
  [ "$LSOF_OK" != 1 ] || [ "$(stat -f %z "$LSOF_SNAP" 2>/dev/null || echo "$STATE_MAX_BYTES")" -lt "$STATE_MAX_BYTES" ] || LSOF_OK=0   # at the cap = cut
  census_offenders || off_ok=0
  cur="$(head -c 64 "$STATE_DIR/.census-cursor" 2>/dev/null || echo 0)"; case "$cur" in ''|*[!0-9]*) cur=0 ;; esac
  [ "$n" -gt 0 ] && cur=$(( cur % n ))
  cn="$(mktemp "$STATE_DIR/.census-new.XXXXXX")" || { cn=""; census_abort; return 1; }
  for (( i = 0; i < n; i++ )); do
    rem=$(( CENSUS_BUDGET_S - (SECONDS - CENSUS_T0) )); [ "$rem" -ge 2 ] || break
    j=$(( (cur + i) % n )); p="${E_P[$j]}"; base="$(basename "$p")"
    pt=$CENSUS_PATH_TIMEOUT_S; [ "$pt" -le "$rem" ] || pt=$rem
    m="$(measure "$p" "$pt")"; { read -r kb nm files dm rc || true; } < <(printf '%s\n' "$m")
    hold="$(holders "$p" "$(holder_re "$base")")"; hn="${hold%%|*}"; hl="${hold#*|}"
    ar=$(( CENSUS_BUDGET_S - (SECONDS - CENSUS_T0) )); lo="$(lsof_count "$p")"; app="$(app_state "$base" "$ar")"
    hc="$(holder_total "$hn" "$lo")"
    cls="$(core_classify "${E_C[$j]}" "$base" "$hc" "$app" "${p#"$HOME"/}")"
    pa=0; [ "${rc:-0}" -eq 0 ] || pa=1   # timed out, or find could not read part of it: the size is a lower bound
    gk=-; gr=-
    # growth needs a previous complete measurement at least BURN_MIN_INTERVAL_S old: a few seconds apart, noise reads as a rate
    { read -r gk gr || true; } < <(DHG_P="$p" awk -F'\t' -v kb="$kb" -v now="$now" -v pa="$pa" -v mi="$BURN_MIN_INTERVAL_S" 'BEGIN { p = ENVIRON["DHG_P"] } $1 == p && $9 == "0" && pa == "0" && $8 + mi <= now + 0 {
        d = kb - $4; printf "%d %.1f", d, (d / 1024) / ((now - $8) / 3600); f = 1; exit } END { if (!f) print "- -" }' "$CENSUS_TSV" 2>/dev/null || echo '- -')
    ( printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$p" "$cls" "${E_H[$j]}" "${kb:-0}" "${files:-0}" \
      "${nm:-0}" "$dm" "$now" "$pa" "$hn" "${hl:--}" "${lo:--}" "$app" "${gk:--}" "${gr:--}" ) >>"$cn" 2>/dev/null || { census_abort; return 1; }
    done_n=$(( done_n + 1 ))
  done
  co="$(mktemp "$STATE_DIR/.census-order.XXXXXX")" || co=""; ct="$(mktemp "$STATE_DIR/.census.XXXXXX")" || ct=""; ok=0
  # install both tables only when every step wrote in full; otherwise the previous census.tsv and
  # offenders.tsv stay (e.g. ENOSPC). A table over the cap is never installed: the next tick would refuse it.
  # census.tsv goes first, from a kept copy of the previous one, so a failed second rename can put it back.
  if [ "$off_ok" -eq 1 ] && [ -n "$co" ] && [ -n "$ct" ] && { [ "$n" -eq 0 ] || ( printf '%s\n' "${E_P[@]}" ) >"$co" 2>/dev/null; } \
     && awk -F'\t' 'FILENAME == ARGV[1] { nw[$1] = $0; next } FILENAME == ARGV[2] { od[$1] = $0; next }
              { if ($0 in nw) print nw[$0]; else if ($0 in od) print od[$0] }' "$cn" "$CENSUS_TSV" "$co" >"$ct" 2>/dev/null \
     && [ "$(stat -f %z "$ct" 2>/dev/null || echo $(( STATE_MAX_BYTES + 1 )))" -le "$STATE_MAX_BYTES" ] \
     && cb="$(mktemp "$STATE_DIR/.census-prev.XXXXXX")" && cp "$CENSUS_TSV" "$cb" 2>/dev/null && mv -fh "$ct" "$CENSUS_TSV"; then
    if mv -fh "$OFF_NEW" "$OFFENDER_TSV" 2>/dev/null; then ok=1; OFF_NEW=""
    else mv -fh "$cb" "$CENSUS_TSV" 2>/dev/null || true; fi
  fi
  # the cursor moves only with an installed census, so entries measured by a failed one are measured again
  if [ "$ok" -eq 1 ] && [ "$n" -gt 0 ]; then printf '%s\n' $(( (cur + done_n) % n )) | put "$STATE_DIR/.census-cursor" || true; fi
  census_abort
  CENSUS_MEASURED=$done_n; CENSUS_TOTAL=$n; CENSUS_DURATION_S=$(( SECONDS - CENSUS_T0 ))
  [ "$ok" -eq 1 ]   # the caller logs CENSUS-FAILED
}

# ── pure cores: alert level with hysteresis, notification dedupe ────────────────
lvl_rank() { case "$1" in crit) echo 3 ;; low) echo 2 ;; early) echo 1 ;; *) echo 0 ;; esac; }
# args: prev_level df_ok avail_gb early low crit hyst predicted → unknown|healthy|early|low|crit.
# Escalation is immediate; leaving a level needs avail >= its threshold + hyst (no flapping).
# A failed or unparsable df yields unknown, never healthy. predicted=1 lifts healthy to early.
core_alert() {
  local ok="$2" g="$3" E="$4" L="$5" C="$6" H="$7" pr="$8" raw lv t
  [ "$ok" = 1 ] || { echo unknown; return 0; }
  if [ "$g" -lt "$C" ]; then raw=3; elif [ "$g" -lt "$L" ]; then raw=2; elif [ "$g" -lt "$E" ]; then raw=1; else raw=0; fi
  lv="$(lvl_rank "$1")"
  while [ "$lv" -gt "$raw" ]; do
    case "$lv" in 3) t=$C ;; 2) t=$L ;; *) t=$E ;; esac
    [ "$g" -ge $(( t + H )) ] || break
    lv=$(( lv - 1 ))
  done
  [ "$lv" -ge "$raw" ] || lv=$raw
  [ "$pr" = 1 ] && [ "$lv" -lt 1 ] && lv=1
  case "$lv" in 3) echo crit ;; 2) echo low ;; 1) echo early ;; *) echo healthy ;; esac
}
# args: level last_level last_epoch last_gb now avail_gb repeat_s predicted → "notify|quiet REASON".
# Notify-worthy: low, crit, unknown, or a predicted breach. Deduped per episode; re-notify on
# escalation, after repeat_s, when crit worsens by >= 2 GiB, or near zero every 30 min.
core_notify() {
  local lv="$1" ll="$2" le="$3" lg="$4" now="$5" g="$6" rep="$7" pr="$8" el
  case "$le" in ''|*[!0-9]*) le=0 ;; esac; case "$lg" in ''|*[!0-9]*) lg=999999 ;; esac
  el=$(( now - le ))
  if [ "$lv" = unknown ]; then
    if [ "$ll" != unknown ]; then echo "notify measure-failed"; elif [ "$el" -ge "$rep" ]; then echo "notify repeat"; else echo "quiet deduped"; fi
    return 0
  fi
  case "$lv" in low|crit) ;; *) [ "$pr" = 1 ] || { echo "quiet below-notify-level"; return 0; } ;; esac
  if [ "$(lvl_rank "$lv")" -gt "$(lvl_rank "$ll")" ] || { [ "$ll" = unknown ] && [ "$lv" != unknown ]; }; then echo "notify escalated"
  elif [ "$el" -ge "$rep" ]; then echo "notify repeat"
  elif [ "$lv" = crit ] && [ "$g" -le $(( lg - 2 )) ]; then echo "notify worsened"
  elif [ "$lv" = crit ] && [ "$g" -le 2 ] && [ "$el" -ge 1800 ]; then echo "notify near-zero"
  else echo "quiet deduped"; fi
}

# ── side effects (all skipped under --dry-run) ──────────────────────────────────
notify() {  # $1=message $2=subtitle; built from numbers and class names, never argv
  local m s; m="$(printf '%s' "$1" | tr -d '"\\' | cut -c1-200)"; s="$(printf '%s' "$2" | tr -d '"\\')"
  bounded 10 osascript -e "display notification \"$m\" with title \"Disk Health Guardian\" subtitle \"$s\"" >/dev/null 2>&1 || true
}
SEED_GLOB='NEEDS-AGENT-[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]T[0-9][0-9][0-9][0-9][0-9][0-9].md'
seed_created() { date -j -f '%Y%m%dT%H%M%S' "$(basename "$1" .md | sed 's/^NEEDS-AGENT-//')" +%s 2>/dev/null || echo 0; }
recent_seed() {  # a seed, open or in consumed/, created (by its name) less than SEED_TTL_H ago
  local f now; now=$(date +%s)
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    [ $(( now - $(seed_created "$f") )) -ge $(( SEED_TTL_H * 3600 )) ] || return 0
  done < <(bounded 10 find "$STATE_DIR" "$STATE_DIR/consumed" -maxdepth 1 -type f -links 1 -name "$SEED_GLOB" 2>/dev/null)
  return 1
}
write_seed() {
  local seed t; seed="$STATE_DIR/NEEDS-AGENT-$(date +%Y%m%dT%H%M%S).md"
  t="$(mktemp "$STATE_DIR/.seed.XXXXXX")" || { log "AGENT-SEED-FAILED no temp file for the seed (disk full?); no seed"; return 0; }   # fresh file, then link(2): EEXIST on any existing name, never follows
  ( printf -- '---\nkind: disk-cleanup-agent-delegation-seed\ncreated: %s\nfree_gb: %s\ncap_pct: %s\nlevel: %s\nguardian_version: %s\n---\n\n' \
      "$(ts)" "$FREE_GB_V" "$CAP_PCT_V" "$LEVEL" "$DHG_VERSION"
    printf '# Disk reserve %s: diagnose with a macOS specialist\n\n' "$LEVEL"
    printf 'Free: %s (cap %s). Forecast: %s. Contract: %s\n\n' "$FREE_TXT" "$CAP_TXT" "$FC_SUMMARY" "$(tilde "$CONTRACT")"
    printf 'This seed is a diagnostic request, NOT authorization to delete, stop processes or alter services.\n'
    printf 'Each operation needs explicit operator selection and confirmation; preserve sessions, models, databases, credentials and VM/swap.\n\n'
    printf '%s\n' "$RENDERED_MD"
  ) >"$t" 2>/dev/null && [ -s "$t" ] || { rm -f "$t"; log "AGENT-SEED-FAILED the seed could not be written (disk full?); no seed"; return 0; }
  if /usr/bin/perl -e 'link($ARGV[0], $ARGV[1]) or exit 1' "$t" "$seed" 2>/dev/null; then log "AGENT-SEED written $(basename "$seed") (diagnostic handoff; no cleanup authorization)"
  else log "AGENT-SEED-SKIPPED name exists: $(basename "$seed")"; fi
  rm -f "$t"
}
handle_seed() {  # dedupe: refresh the newest seed younger than SEED_TTL_H; expire older ones
  local f age keep="" now; now=$(date +%s); mkdir -p "$STATE_DIR/consumed" 2>/dev/null || true
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    age=$(( now - $(seed_created "$f") ))
    if [ "$age" -lt $(( SEED_TTL_H * 3600 )) ]; then keep="$f"; continue; fi
    ( printf '\n---\nEXPIRED %s: older than %sh; superseded by a fresh seed while the condition persists.\n' "$(ts)" "$SEED_TTL_H" ) >>"$f" 2>/dev/null || true
    if mv -fh "$f" "$STATE_DIR/consumed/" 2>/dev/null; then log "SEED-EXPIRED $(basename "$f")"; fi
  done < <(bounded 10 find "$STATE_DIR" -maxdepth 1 -type f -links 1 -name "$SEED_GLOB" 2>/dev/null | sort)
  if [ -n "$keep" ]; then
    ( printf -- '\n- UPDATE %s level=%s free_gb=%s (deduped, no new seed)\n' "$(ts)" "$LEVEL" "$FREE_GB_V" ) >>"$keep" 2>/dev/null || true
    log "SEED-DEDUPED $(basename "$keep")"; return 0
  fi
  write_seed
}
resolve_seeds() {  # capacity healthy for 2 consecutive runs → seeds to consumed/ (root cause unverified)
  local hs="$STATE_DIR/.healthy-streak" n f
  n="$(head -c 64 "$hs" 2>/dev/null || true)"; case "$n" in ''|*[!0-9]*) n=0 ;; esac
  n=$(( 10#$n + 1 )); printf '%s\n' "$n" | put "$hs" 2>/dev/null || true
  [ "$n" -ge 2 ] || return 0
  mkdir -p "$STATE_DIR/consumed" 2>/dev/null || true
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    ( printf '\n---\nCAPACITY-CONDITION-CLEARED %s: healthy for %s runs; root cause not verified.\n' "$(ts)" "$n" ) >>"$f" 2>/dev/null || true
    if mv -fh "$f" "$STATE_DIR/consumed/" 2>/dev/null; then log "SEED-CAPACITY-CLEARED $(basename "$f")"; fi
  done < <(bounded 10 find "$STATE_DIR" -maxdepth 1 -type f -links 1 -name "$SEED_GLOB" 2>/dev/null | sort)
  return 0   # a seed that cannot move stays; that must not end the tick
}
fanout_top() {  # top-3 parents by child count → "ppid:children:ucomm" list (kernel executable name, never argv)
  bounded 5 ps -Ao pid=,ppid=,ucomm= 2>/dev/null | awk '{ c[$2]++; n = $3; for (i = 4; i <= NF; i++) n = n " " $i; k = split(n, x, "/"); nm[$1] = x[k] }
    END { for (p in c) if (p > 1) printf "%d\t%s\t%s\n", c[p], p, nm[p] }' | sort -rn | head -3 \
    | awk -F'\t' '{ gsub(/[,:]/, "", $3); printf "%s%s:%s:%s", (NR > 1 ? "," : ""), $2, $1, $3 }'
}

# ── self-test, contract (versioned JSON, atomic tmp+mv) and markdown rendering ──
self_test() {
  local fails=0 out="" t
  st() { out="$out{\"check\":\"$1\",\"ok\":$2},"; [ "$2" = true ] || fails=$((fails + 1)); }
  for t in df diskutil plutil sysctl ps lsof tmutil osascript find stat awk shasum lockf mktemp; do
    if command -v "$t" >/dev/null 2>&1; then st "tool:$t" true; else st "tool:$t" false; fi
  done
  if [ -x "$JQ" ]; then st tool:jq true; else st tool:jq false; fi
  if [ -z "$CONFIG_ERRORS" ]; then st config-valid true; else st config-valid false; fi
  if [ "$(printf 'x\n/dev/x a b c d%%\n' | core_df_parse)" = unknown ]; then st df-parse-fails-closed true; else st df-parse-fails-closed false; fi
  if [ "$(core_alert healthy 0 99 20 15 8 2 0)" = unknown ]; then st alert-unknown-not-healthy true; else st alert-unknown-not-healthy false; fi
  case "$(printf '1 1073741824 1\n' | core_forecast 20 15 8 6 5 30 36)" in *'"inconclusive"'*) st forecast-inconclusive true ;; *) st forecast-inconclusive false ;; esac
  if state_integrity; then st state-safe true
    if t="$(mktemp "$STATE_DIR/.selftest.XXXXXX" 2>/dev/null)"; then st state-writable true; rm -f "$t"; else st state-writable false; fi
  else st state-safe false; fi
  printf '{"self_test":"%s","guardian_version":"%s","failed":%d,"config_errors":"%s","checks":[%s]}\n' \
    "$([ "$fails" -eq 0 ] && echo pass || echo fail)" "$DHG_VERSION" "$fails" "${CONFIG_ERRORS# }" "${out%,}"
  [ "$fails" -eq 0 ]
}
cfg_json() {
  local k s=""
  for k in $NUM_KEYS; do s="$s\"$(printf '%s' "$k" | tr '[:upper:]' '[:lower:]')\":${!k},"; done
  printf '{%s}' "${s%,}"
}
build_contract() {
  local sha snaps pf pt=0 pn rc=0
  # protected paths reach jq through a capped file, not argv (ARG_MAX); over the cap no recommendation is made
  pf="$(mktemp "$STATE_DIR/.protected.XXXXXX" 2>/dev/null)" || pf=""
  if [ -n "$pf" ]; then
    { protected_paths || true; } | head -n $(( PROTECTED_MAX_PATHS + 1 )) >"$pf" 2>/dev/null || pt=1
    pn="$(wc -l <"$pf" | tr -d ' ')"; [ "${pn:-0}" -le "$PROTECTED_MAX_PATHS" ] || pt=1
  else pt=1; fi
  [ "$pt" -eq 0 ] || log "PROTECTED-OVERSIZE more than $PROTECTED_MAX_PATHS protected paths, or the list could not be written; recommendations withheld"
  sha="$(bounded 10 shasum -a 256 "$SELF" 2>/dev/null | awk '{print $1}')"
  snaps="$(bounded 10 tmutil listlocalsnapshots / 2>/dev/null | grep -c 'com[.]apple' || true)"
  [ -e "$CENSUS_TSV" ] || put "$CENSUS_TSV" </dev/null; [ -e "$OFFENDER_TSV" ] || put "$OFFENDER_TSV" </dev/null
  local cf="$CENSUS_TSV" of="$OFFENDER_TSV"   # jq reads them whole: over the cap they count as empty, and the log says so
  [ "$(stat -f %z "$cf" 2>/dev/null || echo 0)" -le "$STATE_MAX_BYTES" ] || { cf=/dev/null; log "CENSUS-OVERSIZE census.tsv over $STATE_MAX_BYTES bytes; contract shows no census"; }
  [ "$(stat -f %z "$of" 2>/dev/null || echo 0)" -le "$STATE_MAX_BYTES" ] || { of=/dev/null; log "CENSUS-OVERSIZE offenders.tsv over $STATE_MAX_BYTES bytes; contract shows no offenders"; }
  "$JQ" -n --arg schema "$DHG_SCHEMA" --arg ver "$DHG_VERSION" --arg sha "${sha:-unknown}" --arg gen "$(ts)" \
    --argjson epoch "$NOW" --argjson dry "$DRY_RUN" --arg home "$HOME" --argjson cfg "$(cfg_json)" --arg cerr "${CONFIG_ERRORS# }" \
    --argjson dfok "$DF_OK" --argjson akb "$AVAIL_KB" --argjson agb "$AVAIL_GB" --argjson cap "$CAP_PCT" --argjson tkb "$TOTAL_KB" --argjson ukb "$USED_KB" \
    --arg cfree "$CTR_FREE_B" --arg csize "$CTR_SIZE_B" --arg imp "$IMPORTANT_B" --arg purge "$PURGE_EST_B" --arg snaps "$(num_or_empty "$snaps")" \
    --arg swt "$SWAP_TOTAL_MB" --arg swu "$SWAP_USED_MB" --arg press "$PRESSURE" --argjson fc "$FC_JSON" \
    --argjson burn "{\"active\":$BURN,\"drop_gb\":$DROP_GB,\"interval_s\":$DT,\"ttz_min\":$TTZ_MIN}" \
    --arg level "$LEVEL" --arg prev "$PREV_LEVEL" --argjson pred "$PREDICTED" --arg ndec "$NOTIFY_DEC" \
    --argjson cran "$CENSUS_RAN" --argjson cmeas "${CENSUS_MEASURED:-0}" --argjson ctot "${CENSUS_TOTAL:-0}" --argjson cdur "${CENSUS_DURATION_S:-0}" --argjson ctrunc "${CENSUS_TRUNCATED:-0}" \
    --argjson anom "$ANOMALY_MB_PER_H" --argjson seeds "$(bounded 10 find "$STATE_DIR" -maxdepth 1 -type f -links 1 -name "$SEED_GLOB" 2>/dev/null | wc -l | tr -d ' ')" \
    --rawfile protcfg "${pf:-/dev/null}" --argjson ptrunc "$pt" --rawfile census "$cf" --rawfile off "$of" "$CONTRACT_JQ" || rc=$?
  rm -f ${pf:+"$pf"}; return "$rc"
}
CONTRACT_JQ='
def tl: if . == $home then "~" elif startswith($home + "/") then "~/" + .[($home | length) + 1:] else . end;
def tlp: tl, (if . == "/" or (. as $q | $home | startswith($q + "/")) then "~" else empty end);   # a protected path above HOME protects all of HOME too
def lc: ascii_downcase;
def anc: split("/") as $s | [range(1; ($s | length) + 1) as $i | $s[:$i] | join("/")];   # the path and its ancestors
def num: tonumber? // null;
def nn: if . == "" then null else (tonumber? // null) end;
def weight: {"regenerable": 1, "gated-live-holder": 0.5, "operator-decision": 0.25}[.] // 0;
def who: if . == "regenerable" then "operator (an agent may propose and run it after explicit confirmation)"
  elif . == "gated-live-holder" then "operator, only after the live holders exit" else "operator" end;
def action($e): ($e.path | split("/") | last) as $b
  | if $e.class == "gated-live-holder" then
      (if $b == "uv" then "wait until no uv/uvx process is alive, then run `uv cache prune` under a timeout; never --force"
       else "wait until the live holders exit, then use the cleanup of the owning tool" end)
    elif $e.class == "regenerable" then
      (if $b == "uv" then "run `uv cache prune` under a timeout after a fresh ps/lsof gate shows no uv/uvx process; never --force"
       elif $b == "_npx" then "remove unreferenced ~/.npm/_npx/<hash> dirs after a fresh ps/lsof gate"
       elif $b == "_cacache" then "run `npm cache verify` after a fresh ps gate"
       elif $b == "DerivedData" then "remove Xcode DerivedData while Xcode is closed"
       else "native cleanup of a regenerable cache after a fresh ps/lsof gate" end)
    else "operator review: model data, agent state, VM image or temp space of live tools; never a blind cleanup" end;
def why($e): "class=\($e.class) holders=\($e.holders_count) lsof_open=\($e.lsof_open // "unknown") app=\($e.app_state)"
  + " newest_file_age_h=\(if ($e.newest_file_mtime_epoch // 0) > 0 then ((($epoch - $e.newest_file_mtime_epoch) / 3600) | floor) else "n/a" end)"
  + (if $e.partial then " (partial measurement: size is a lower bound)" else "" end);
($census | split("\n") | map(select(length > 0) | split("\t") | select(length >= 15) | {
    path: (.[0] | tl), class: .[1], hint: .[2], allocated_kb: (.[3] | num), files: (.[4] | num),
    newest_file_mtime_epoch: (.[5] | num), dir_mtime_epoch: (.[6] | num), measured_at_epoch: (.[7] | num),
    partial: (.[8] == "1"), holders_count: (.[9] | num),
    holders: (if .[10] == "-" or .[10] == "" then [] else (.[10] | split(",")) end),
    lsof_open: (.[11] | num), app_state: .[12], growth_kb: (.[13] | num), growth_mb_per_h: (.[14] | num) }
  | .anomaly = ((.growth_mb_per_h // 0) >= $anom))) as $entries
# protected wins by path, under the current config and case-insensitively (APFS): an entry at or under a protected
# path is protected (rows keep the class of their last measurement, so a new `protected` line applies at once); an
# entry above one is operator-decision. Lookups go through objects, so the cost grows with path depth, not list size.
| ((($entries | map(select(.class == "protected") | .path)) + ($protcfg | split("\n") | map(select(length > 0) | tlp))) | map(lc) | unique) as $pl
| ($pl | map({key: ., value: true}) | from_entries) as $pset
| ($pl | map(anc | .[:-1][]) | map({key: ., value: true}) | from_entries) as $panc
| ($entries | map(. as $e | ($e.path | lc) as $k
    | if any($k | anc[]; $pset[.] // false) then .class = "protected"
      elif ($panc[$k] // false) then .class = "operator-decision" | .contains_protected = true
      else . end)) as $entries
| ($off | split("\n") | map(select(length > 0) | split("\t") | select(length >= 5)
    | {name: .[0], matches: (.[1] | num), allocated_kb: (.[2] | num), live_producers: (.[3] | num), note: .[4], partial: (.[5] == "1"), dir: ((.[6] // "") | tl)})) as $offs
| (($entries | map(select(.class != "protected" and (.allocated_kb // 0) > 0)
      | {path, class, reclaimable_kb_upper_bound: .allocated_kb, partial, anomaly, action: action(.), who_decides: (.class | who),
         why: why(.), score: ((.allocated_kb // 0) * (.class | weight) * (if .anomaly then 2 else 1 end))}))
   + ($offs | map(select((.matches // 0) > 0)
      | select((.dir | lc) as $d | ($d != "" and (any($d | anc[]; $pset[.] // false) or ($panc[$d] // false))) | not)   # a producer at, under or above a protected path is not recommended
      | {path: ("pattern:" + .name), class: "operator-decision", reclaimable_kb_upper_bound: .allocated_kb, partial: .partial,
         anomaly: ((.live_producers // 0) > 0), action: ("known producer: " + .note + "; stop the producer before any cleanup"),
         who_decides: "operator", why: "matches=\(.matches) live_producers=\(.live_producers)", score: ((.allocated_kb // 0) * 0.25 * (if (.live_producers // 0) > 0 then 2 else 1 end))}))
  | sort_by(-.score) | .[:10] | to_entries | map(.value + {rank: (.key + 1)} | del(.score))) as $recs
| (if $ptrunc == 1 then [] else $recs end) as $recs
| { schema: $schema, guardian_version: $ver, script_sha256: $sha, generated: $gen, epoch: $epoch, dry_run: ($dry == 1),
    config: $cfg, config_errors: ($cerr | if . == "" then [] else split(" ") end),
    disk: { df_ok: ($dfok == 1), avail_kb: (if $dfok == 1 then $akb else null end), avail_gb: (if $dfok == 1 then $agb else null end),
            cap_pct: (if $dfok == 1 then $cap else null end), total_kb: (if $dfok == 1 then $tkb else null end), used_kb: (if $dfok == 1 then $ukb else null end),
            apfs_container_free_bytes: ($cfree | nn), apfs_container_size_bytes: ($csize | nn),
            important_usage_available_bytes: ($imp | nn), purgeable_est_bytes: ($purge | nn), local_snapshots: ($snaps | nn) },
    memory: { swap_total_mb: ($swt | nn), swap_used_mb: ($swu | nn), pressure: $press },
    forecast: $fc, burn_rate: $burn,
    alert: { level: $level, previous_level: $prev, predicted_breach: ($pred == 1), notification: $ndec },
    census: { ran: ($cran == 1), measured_this_tick: $cmeas, entries_total: $ctot, duration_s: $cdur, truncated_at_max_entries: ($ctrunc == 1),
              protected_list_truncated: ($ptrunc == 1),
              anomaly_mb_per_h: $anom, entries: $entries },
    offenders: $offs, recommendations: $recs, seeds_unconsumed: $seeds,
    invariants: { deletes_outside_state_dir: false, signals_other_processes: false, network: false, sudo: false } }
'   # a plain string, not a heredoc: a heredoc needs a temp file, which a full disk refuses

# ── main ─────────────────────────────────────────────────────────────────────────
if [ -n "$CORE" ]; then   # pure decision cores, no state (driven by bin/disk-guardian-test.sh)
  case "$CORE" in
    df-parse) core_df_parse ;; forecast) core_forecast "$@" ;; alert) core_alert "$@" ;;
    notify) core_notify "$@" ;; classify) core_classify "$@" ;;
    bounded) _rc=0; _out="$(bounded "$@")" || _rc=$?; [ -z "$_out" ] || printf '%s\n' "$_out"; exit "$_rc" ;;   # in a subshell, as in the census
    measure) state_integrity || exit 1; measure "$@"; echo; exit 0 ;;   # "kb newest files dir_mtime rc"; its .find-err temp goes to the checked DHG_STATE_DIR
    *) emit_err -32601 "unknown core: $CORE"; exit 2 ;;
  esac
  exit 0
fi
JQ="$(command -v jq 2>/dev/null || true)"; [ -n "$JQ" ] || JQ=/usr/bin/jq
mkdir -p "$STATE_DIR" 2>/dev/null || { emit_err -32001 "state dir not writable"; exit 1; }
load_config; resolve_config
if [ "$SELF_TEST" -eq 1 ]; then if self_test; then exit 0; else exit 1; fi; fi
state_integrity || { emit_err -32002 "state dir unsafe: a symlink, not owned by the user, group/other-writable (mode bits or an ACL entry for another user or group), or a state name that is not a single-link regular file"; exit 1; }
if [ "${_DHG_LOCKED:-}" != 1 ]; then   # run lock: lockf(1) holds it around the worker, so no probe inherits it
  [ -x /usr/bin/lockf ] || { emit_err -32003 "run lock unavailable: /usr/bin/lockf missing"; exit 1; }
  _lk=0; _DHG_LOCKED=1 /usr/bin/lockf -s -k -t 0 "$LOCK_FILE" "${BASH:-/bin/bash}" "$SELF" ${1+"$@"} || _lk=$?
  case "$_lk" in 75) log "SKIP another run holds the lock"; exit 0 ;; esac   # 75 = EX_TEMPFAIL: lock held
  exit "$_lk"
fi
worker_exit() { local x=$?; [ "$x" -ne 75 ] || exit 70; }   # the worker never exits 75: from lockf, 75 means only "lock held"
trap worker_exit EXIT
case "$(bounded 5 /bin/ps -o comm= -p "$PPID" 2>/dev/null || true)" in   # the lock is real only under lockf
  */lockf|lockf) ;; *) emit_err -32003 "run lock not held: the worker must run under lockf"; exit 1 ;;
esac
# leftovers of a killed run: this run holds the lock, so none of these is live
rm -f "$STATE_DIR"/.put.?????? "$STATE_DIR"/.diskutil.?????? "$STATE_DIR"/.lsof.?????? "$STATE_DIR"/.census-new.?????? \
  "$STATE_DIR"/.census-order.?????? "$STATE_DIR"/.census.?????? "$STATE_DIR"/.offenders.?????? "$STATE_DIR"/.contract.?????? \
  "$STATE_DIR"/.seed.?????? "$STATE_DIR"/.selftest.?????? "$STATE_DIR"/.census-prev.?????? "$STATE_DIR"/.find-err.?????? "$STATE_DIR"/.protected.?????? 2>/dev/null \
  || log "CLEANUP-FAILED a leftover temp name in the state dir could not be removed (a directory?)"
if [ -f "$LOG" ] && [ "$(stat -f %z "$LOG" 2>/dev/null || echo 0)" -gt "$LOG_MAX_BYTES" ]; then   # size from stat
  # tail -c reads at most LOG_MAX_BYTES from the end; the first, possibly cut, line is dropped
  tail -c "$LOG_MAX_BYTES" "$LOG" 2>/dev/null | sed 1d | tail -n 2000 | put "$LOG" || true
fi
[ -z "$CONFIG_ERRORS" ] || log "CONFIG-INVALID${CONFIG_ERRORS} (invalid keys use defaults)"
NOW=$(date +%s)
sample_disk; sample_vm
FREE_TXT="${AVAIL_GB} GiB"; FREE_GB_V="$AVAIL_GB"; CAP_PCT_V="$CAP_PCT"; CAP_TXT="${CAP_PCT}%"   # never "0 GiB" when nothing was measured
[ "$DF_OK" -eq 1 ] || { FREE_TXT="unknown (df failed)"; FREE_GB_V=unknown; CAP_PCT_V=unknown; CAP_TXT=unknown; }
# warm start: migrate v1 free-samples ("epoch gb") once, swap unknown. Only a single-link regular
# file of at most 1 MiB is read (v1 keeps ~2000 short lines), so a FIFO or a huge file is skipped.
if [ ! -s "$SAMPLES_V2" ] && regular_single "$STATE_DIR/free-samples" \
   && [ "$(stat -f %z "$STATE_DIR/free-samples" 2>/dev/null || echo 0)" -le 1048576 ] && [ -s "$STATE_DIR/free-samples" ]; then
  awk '$1 ~ /^[0-9]+$/ && $2 ~ /^[0-9]+$/ { printf "%s %d -\n", $1, $2 * 1048576 }' "$STATE_DIR/free-samples" | put "$SAMPLES_V2" || true
fi
PREV_LINE="$(tail -n 1 "$SAMPLES_V2" 2>/dev/null || true)"
PREV_EPOCH="$(num_or_empty "${PREV_LINE%% *}")"; _r="${PREV_LINE#* }"; PREV_KB="$(num_or_empty "${_r%% *}")"
DROP_GB=0; DT=0; TTZ_MIN=9999; BURN=0
if [ "$DF_OK" -eq 1 ] && [ -n "$PREV_EPOCH" ] && [ -n "$PREV_KB" ]; then
  DT=$(( NOW - PREV_EPOCH )); DROP_GB=$(( (PREV_KB - AVAIL_KB) / 1048576 ))
  # v1's rule, with a minimum interval: two samples a few seconds apart turn noise into a breach
  if [ "$DT" -ge "$BURN_MIN_INTERVAL_S" ] && [ "$PREV_KB" -gt "$AVAIL_KB" ]; then TTZ_MIN=$(( AVAIL_KB * DT / (PREV_KB - AVAIL_KB) / 60 )); fi
  if [ "$DT" -ge "$BURN_MIN_INTERVAL_S" ] && [ "$DT" -le 3600 ] && { [ "$DROP_GB" -ge "$BURN_DROP_GB" ] || [ "$TTZ_MIN" -lt "$BURN_TTZ_MIN" ]; }; then BURN=1; fi
fi
if [ "$DF_OK" -eq 1 ]; then   # never record an unknown as a sample
  { tail -n 143 "$SAMPLES_V2" 2>/dev/null || true; printf '%s %s %s\n' "$NOW" "$AVAIL_KB" "${SWAP_USED_MB:--}"; } | put "$SAMPLES_V2" || true
fi
FC_JSON="$(core_forecast "$EARLY_FREE_GB" "$LOW_FREE_GB" "$CRIT_FREE_GB" "$FORECAST_MIN_SAMPLES" "$RECLAIM_JUMP_GB" "$R2_MIN_PCT" "$FORECAST_WINDOW" <"$SAMPLES_V2" 2>/dev/null || true)"
printf '%s' "$FC_JSON" | "$JQ" -e . >/dev/null 2>&1 || FC_JSON='{"method":"ols-post-reclaim","state":"inconclusive","reason":"forecast-failed","samples":0}'
{ IFS=$'\t' read -r FC_STATE FC_CONF FC_LOW FC_SLOPE FC_SWAP || true; } < <(printf '%s' "$FC_JSON" | "$JQ" -r '[.state, (.confidence // 0), (.eta_h.low // "null"), (.slope_gb_per_h // "null"), (.swap_slope_mb_per_h // "null")] | @tsv')
PREDICTED="$(awk -v s="$FC_STATE" -v c="$FC_CONF" -v l="$FC_LOW" -v h="$PRED_ALERT_H" -v m="$PRED_MIN_CONF_PCT" 'BEGIN { print (s == "draining" && l != "null" && l + 0 <= h + 0 && c * 100 >= m + 0) ? 1 : 0 }')"
{ [ "$BURN" -eq 1 ] && [ "$TTZ_MIN" -lt "$BURN_TTZ_MIN" ]; } && PREDICTED=1
FC_SUMMARY="$FC_STATE conf=$FC_CONF slope_gb_per_h=$FC_SLOPE eta_low_h=$FC_LOW swap_mb_per_h=$FC_SWAP"
{ read -r PREV_LEVEL N_EPOCH N_GB N_LEVEL || true; } < <(head -c 256 "$STATE_DIR/alert-state" 2>/dev/null || true)
PREV_LEVEL="${PREV_LEVEL:-healthy}"; N_LEVEL="${N_LEVEL:-healthy}"
LEVEL="$(core_alert "$PREV_LEVEL" "$DF_OK" "$AVAIL_GB" "$EARLY_FREE_GB" "$LOW_FREE_GB" "$CRIT_FREE_GB" "$HYSTERESIS_GB" "$PREDICTED")"
if [ "$LEVEL" = healthy ]; then N_EPOCH=0; N_GB=""; N_LEVEL=healthy; fi
NOTIFY_DEC="$(core_notify "$LEVEL" "$N_LEVEL" "$N_EPOCH" "$N_GB" "$NOW" "$AVAIL_GB" "$NOTIFY_REPEAT_S" "$PREDICTED")"
[ "$ESCALATE_NOW" -eq 0 ] || NOTIFY_DEC="notify forced"
[ "$DRY_RUN" -eq 0 ] || NOTIFY_DEC="${NOTIFY_DEC} (suppressed: dry-run)"
CENSUS_RAN=0; TICK="$(head -c 64 "$STATE_DIR/.census-tick" 2>/dev/null || echo 0)"; case "$TICK" in ''|*[!0-9]*) TICK=0 ;; esac
if [ "$FORCE_CENSUS" -eq 1 ] || [ $(( TICK % CENSUS_EVERY )) -eq 0 ]; then   # a failed census must not cost the tick its sample and alert
  if run_census; then CENSUS_RAN=1; else log "CENSUS-FAILED rc=$? (previous census kept; sample, contract and alert continue)"; fi
fi
printf '%s\n' $(( TICK + 1 )) | put "$STATE_DIR/.census-tick" || true
_ct="$(mktemp "$STATE_DIR/.contract.XXXXXX" 2>/dev/null || true)"
if [ -n "$_ct" ] && build_contract >"$_ct" 2>/dev/null; then   # JSON escaping can grow it past the census inputs: cap before install
  if [ "$(stat -f %z "$_ct" 2>/dev/null || echo $(( STATE_MAX_BYTES + 1 )))" -gt "$STATE_MAX_BYTES" ]; then
    rm -f "$_ct"; log "CONTRACT-OVERSIZE new contract over $STATE_MAX_BYTES bytes; previous $(tilde "$CONTRACT") kept"
  elif ! mv -fh "$_ct" "$CONTRACT" 2>/dev/null; then rm -f "$_ct"; log "CONTRACT-FAILED could not install $(tilde "$CONTRACT"); previous kept"; fi
else [ -z "$_ct" ] || rm -f "$_ct"; log "CONTRACT-FAILED jq could not build $(tilde "$CONTRACT")"; fi
# exactly one `free=<N>G` line per tick: collectors/system-health-guardian.sh compute_burndown() parses it
[ "$BURN" -eq 0 ] || log "BURN-RATE drop=${DROP_GB}G in ${DT}s ttz≈${TTZ_MIN}min"
case "$LEVEL" in
  unknown) log "UNKNOWN measure-failed df=unparsable action=none" ;;
  healthy) log_free "$AVAIL_GB" "HEARTBEAT healthy" "cap=${CAP_PCT}% — no action" ;;
  *) log_free "$AVAIL_GB" "MONITOR" "cap=${CAP_PCT}% action=none level=${LEVEL}" ;;
esac
log "FORECAST $FC_SUMMARY predicted=$PREDICTED level=$LEVEL notify=[$NOTIFY_DEC]"
log "CONTEXT container_avail_b=${CTR_FREE_B:-?} purgeable_est_b=${PURGE_EST_B:-?} swap_used_mb=${SWAP_USED_MB:-?} pressure=$PRESSURE census=${CENSUS_RAN}:${CENSUS_MEASURED:-0}/${CENSUS_TOTAL:-0}"
RENDERED_MD="$("$JQ" -r '"## Ranked recommendations (monitor-only; nothing was deleted)", (.recommendations[]? | "\(.rank). \(.path) [\(.class)] ~\(((.reclaimable_kb_upper_bound // 0) / 1048576 * 10 | floor) / 10) GiB: \(.action). Decides: \(.who_decides). Evidence: \(.why)")' "$CONTRACT" 2>/dev/null || true)"
if [ "$LEVEL" != healthy ]; then
  log "ATTRIB fanout=[$(fanout_top)] top=[$("$JQ" -r '[.recommendations[:3][] | "\(.path):\(.class)"] | join(" ")' "$CONTRACT" 2>/dev/null || true)]"
  printf '0\n' | put "$STATE_DIR/.healthy-streak" || true
fi
if [ "$DRY_RUN" -eq 0 ]; then
  SEED_DUE=0; { [ "$LEVEL" = crit ] || [ "$ESCALATE_NOW" -eq 1 ] || { [ "$LEVEL" = low ] && [ "$PREDICTED" -eq 1 ]; }; } && SEED_DUE=1
  case "$NOTIFY_DEC" in notify*)
    notify "Free ${FREE_TXT} (level ${LEVEL}); forecast ${FC_STATE}, low in ${FC_LOW} h. Review disk-health.json; nothing was deleted." "Disk ${LEVEL}"
    N_EPOCH=$NOW; N_GB=$AVAIL_GB; N_LEVEL=$LEVEL
    if [ "$SEED_DUE" -eq 1 ]; then handle_seed; fi; SEED_DUE=0 ;;
  esac
  # due but not notified (e.g. low already notified, then a breach is predicted): written only when no seed was
  # created, open or consumed, in the last SEED_TTL_H (age from the name: appending a note renews the mtime), so
  # moving a seed to consumed/ does not bring one back each tick
  if [ "$SEED_DUE" -eq 1 ] && ! recent_seed; then handle_seed; fi
  [ "$LEVEL" != healthy ] || [ "$ESCALATE_NOW" -eq 1 ] || resolve_seeds   # a forced seed must survive its own tick
  { printf '# Disk Health — Suggestions (%s)\n\nFree %s, level %s. Forecast: %s\n\n%s\n' "$(ts)" "$FREE_TXT" "$LEVEL" "$FC_SUMMARY" "$RENDERED_MD"; } | put "$STATE_DIR/SUGGESTIONS.md" 2>/dev/null || true
fi
# a tick whose df failed keeps the last known level for the hysteresis of the next tick; the notify state records the failure
SAVE_LEVEL="$LEVEL"; [ "$LEVEL" != unknown ] || SAVE_LEVEL="$PREV_LEVEL"
printf '%s %s %s %s\n' "$SAVE_LEVEL" "${N_EPOCH:-0}" "${N_GB:--}" "${N_LEVEL:-healthy}" | put "$STATE_DIR/alert-state" || true
[ "$PRINT" -eq 0 ] || cat "$CONTRACT" 2>/dev/null || true
exit 0
