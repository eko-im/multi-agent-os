#!/usr/bin/env bash
# disk-guardian-test.sh — unit + contract tests for collectors/disk-health-guardian.sh (v2).
# Pure decision cores run through `--core`. The end-to-end contract runs the real script under
# /bin/bash 3.2 with stub binaries on PATH (df diskutil sysctl tmutil ps lsof osascript lsappinfo
# mdfind), a fake HOME and a temp state dir: no real probe, no notification, no write outside $TMP.
# macOS only (BSD stat/date), like the sibling suites.
# shellcheck disable=SC2088  # '~/...' strings are the contract's literal path form
set -uo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
G="${DG_GUARDIAN:-$DIR/../collectors/disk-health-guardian.sh}"
COLLECTOR="$DIR/../collectors/system-health-guardian.sh"
[ -f "$G" ] || { echo "FATAL: guardian not found: $G" >&2; exit 2; }
command -v jq >/dev/null 2>&1 || { echo "FATAL: jq required" >&2; exit 2; }
PASS=0; FAIL=0
ck() { if [ "$2" = "$3" ]; then PASS=$((PASS + 1)); else FAIL=$((FAIL + 1)); echo "  FAIL: $1 -> got '$2' want '$3'"; fi; }
core() { /bin/bash "$G" --core "$@" 2>/dev/null; }
TMP="$(mktemp -d -t dg-test.XXXXXX)"; trap 'rm -rf "$TMP"' EXIT
series() { # series STEPS START_GB DELTA_GB_PER_STEP [ALT_GB] -> "epoch avail_kb swap_mb", one per 10 min
  awk -v n="$1" -v s="$2" -v d="$3" -v a="${4:-0}" 'BEGIN { for (i = 0; i < n; i++) {
    g = s + i * d + ((i % 2) ? -a : a); printf "%d %d %d\n", 1700000000 + i * 600, g * 1048576, 9000 + i * 50 } }'; }
fc() { core forecast 20 15 8 6 5 30 36; }
shift_t() { awk -v d="$1" '{ $1 += d; print }'; }

echo "-- df-parse (fails closed to unknown)"
H='Filesystem 1024-blocks Used Available Capacity Mounted on'
ck "valid df line" "$(printf '%s\n/dev/d 1000 400 600 40%% /x\n' "$H" | core df-parse)" "600 40 1000 400"
ck "garbage -> unknown" "$(printf '%s\n/dev/d a b c d%% /x\n' "$H" | core df-parse)" "unknown"
ck "empty -> unknown" "$(printf '' | core df-parse)" "unknown"
ck "avail > total -> unknown" "$(printf '%s\n/dev/d 10 0 99 0%% /x\n' "$H" | core df-parse)" "unknown"

echo "-- forecast (OLS after the last reclaim jump, explicit inconclusive)"
J="$(series 8 40 -0.8333333 | fc)"
ck "steady drain -> draining" "$(jq -r .state <<<"$J")" "draining"
ck "eta to LOW ~3.8 h" "$(jq -r '.eta_h.low | floor' <<<"$J")" "3"
ck "eta to zero ~6.8 h" "$(jq -r '.eta_h.zero | floor' <<<"$J")" "6"
ck "confidence in (0,1]" "$(jq -r '.confidence > 0 and .confidence <= 1' <<<"$J")" "true"
ck "swap co-predictor slope" "$(jq -r '.swap_slope_mb_per_h | floor' <<<"$J")" "300"
ck "method + samples reported" "$(jq -r '"\(.method) \(.samples)"' <<<"$J")" "ols-post-reclaim 8"
J="$({ series 4 30 -1; series 2 60 -1 | shift_t 2400; } | fc)"
ck "short post-reclaim tail -> inconclusive" "$(jq -r '"\(.state) \(.reason)"' <<<"$J")" "inconclusive post-reclaim-tail-short"
ck "inconclusive has no eta" "$(jq -r '.eta_h' <<<"$J")" "null"
J="$({ series 4 30 -1; series 7 60 -1 | shift_t 2400; } | fc)"
ck "reclaim jump is not read as recovery" "$(jq -r .state <<<"$J")" "draining"
ck "slope uses the post-jump tail only" "$(jq -r .samples <<<"$J")" "7"
ck "flat -> stable, eta null" "$(series 8 40 0 | fc | jq -r '"\(.state) \(.eta_h)"')" "stable null"
ck "noisy -> inconclusive low-fit" "$(series 8 40 -0.1 2 | fc | jq -r '"\(.state) \(.reason)"')" "inconclusive low-fit"
ck "too few samples -> inconclusive" "$(series 3 40 -1 | fc | jq -r .reason)" "insufficient-samples"
ck "sampling gap > 1 h restarts the tail" "$({ series 6 40 -1; series 3 34 -1 | shift_t 7200; } | fc | jq -r .reason)" "post-reclaim-tail-short"

echo "-- alert level (hysteresis; unknown is never healthy)"
al() { core alert "$1" "$2" "$3" 20 15 8 2 "${4:-0}"; }
ck "df failed -> unknown" "$(al healthy 0 99)" "unknown"
ck "escalation is immediate" "$(al healthy 1 7)" "crit"
ck "crit holds inside the band (9 < 8+2)" "$(al crit 1 9)" "crit"
ck "crit leaves at 10 to low" "$(al crit 1 10)" "low"
ck "low holds at 16 (< 15+2)" "$(al low 1 16)" "low"
ck "low steps down at 17" "$(al low 1 17)" "early"
ck "recovery to healthy above 22" "$(al crit 1 40)" "healthy"
ck "predicted breach lifts healthy to early" "$(al healthy 1 40 1)" "early"

echo "-- notification dedupe and rate limit"
nt() { core notify "$@" 21600 "${P:-0}"; }   # level last_level last_epoch last_gb now avail_gb
ck "first crit notifies" "$(nt crit healthy 0 - 1000 7 | cut -d' ' -f1)" "notify"
ck "same crit is deduped" "$(nt crit crit 900 7 1000 6)" "quiet deduped"
ck "crit worse by 2 GiB re-notifies" "$(nt crit crit 900 7 1000 5)" "notify worsened"
ck "repeat after 6 h" "$(nt low low 0 12 30000 12)" "notify repeat"
ck "near zero every 30 min" "$(nt crit crit 0 2 1900 2)" "notify near-zero"
ck "early alone is quiet" "$(nt early healthy 0 - 1000 18)" "quiet below-notify-level"
ck "early with predicted breach notifies" "$(P=1 nt early healthy 0 - 1000 18)" "notify escalated"
ck "measurement failure notifies once" "$(nt unknown healthy 0 - 1000 0)" "notify measure-failed"
ck "measurement failure then deduped" "$(nt unknown unknown 900 - 1000 0)" "quiet deduped"

echo "-- classification (precedence and fail-closed)"
cl() { core classify "$@"; }
ck "model cache -> operator-decision" "$(cl auto huggingface 0 n/a)" "operator-decision"
ck "model cache lm-studio -> operator-decision" "$(cl auto lm-studio 0 n/a)" "operator-decision"
ck "live holder -> gated-live-holder" "$(cl auto uv 3 n/a)" "gated-live-holder"
ck "running app by bundle id -> gated" "$(cl auto com.meta.endo 0 running)" "gated-live-holder"
ck "installed, not running -> regenerable" "$(cl auto com.example.app 0 installed)" "regenerable"
ck "bundle lookup failed -> operator-decision" "$(cl auto com.example.app 0 unknown)" "operator-decision"
ck "sensitive app -> protected" "$(cl regenerable com.1password.x 0 absent)" "protected"
ck "operator-decision beats live holder" "$(cl operator-decision tmp 4 n/a)" "operator-decision"
ck "open files unknown (lsof failed) -> operator-decision" "$(cl auto uv unknown n/a)" "operator-decision"
ck "open files unknown but app running -> gated" "$(cl auto com.example.app unknown running)" "gated-live-holder"
ck "unknown spec class -> operator-decision" "$(cl weird x 0 n/a)" "operator-decision"
ck "unknown spec class beats a live holder" "$(cl weird x 1 n/a)" "operator-decision"
ck "failed bundle lookup beats a live holder" "$(cl auto com.foo.bar 1 unknown)" "operator-decision"
ck "sensitive app anywhere in the path -> protected" "$(cl auto Cache 0 n/a "Library/Application Support/1Password/Cache")" "protected"
ck "agent state by any path component -> operator-decision" "$(cl auto projects 0 n/a ".claude/projects/x")" "operator-decision"
ck "~/.codex itself -> operator-decision" "$(cl auto .codex 0 n/a ".codex")" "operator-decision"

echo "-- argument parsing terminates"
/bin/bash "$G" --bogus >/dev/null 2>&1; ck "unknown option -> exit 2" "$?" "2"
/bin/bash "$G" --core >/dev/null 2>&1; ck "--core without a name -> exit 2" "$?" "2"
/bin/bash "$G" --core nope >/dev/null 2>&1; ck "unknown core -> exit 2" "$?" "2"
ck "--version" "$(/bin/bash "$G" --version)" "2.0.0"
t0=$SECONDS; /bin/bash "$G" --core bounded 1 /bin/sleep 29.0731; ck "bounded: deadline -> rc 124" "$?" "124"
ck "bounded: returns by the deadline" "$(( SECONDS - t0 <= 3 ))" "1"
ck "bounded: exit code passes through" "$(/bin/bash "$G" --core bounded 5 /bin/sh -c 'exit 3'; echo $?)" "3"
# The guardian's parent must reap it, as launchd does: a killed guardian left as a zombie still answers
# kill(0), so its probes then end only at the deadline (+2 s backup alarm). /bin/bash -c reaps it here.
/bin/bash -c '/bin/bash "$1" --core bounded 30 /bin/sleep 29.0732 & BP=$!; sleep 0.6; kill -9 "$BP"; wait "$BP" 2>/dev/null; sleep 1' _ "$G"
ck "bounded: guardian killed -> its probe ends (no orphan)" "$(pgrep -f 'sleep 29[.]0732' | wc -l | tr -d ' ')" "0"
/bin/bash -c '/usr/bin/perl -e "setpgrp(0,0); exec @ARGV" /bin/bash "$1" --core bounded 2 /bin/sleep 29.0733 & BP=$!; sleep 0.6; kill -9 -- -"$BP"; wait "$BP" 2>/dev/null' _ "$G"; sleep 4.5
ck "bounded: guardian and supervisor killed -> backup alarm ends the probe" "$(pgrep -f 'sleep 29[.]0733' | wc -l | tr -d ' ')" "0"
/bin/bash "$G" --core bounded 5 /bin/sh -c '/bin/sleep 29.0734 & exit 0'; ck "bounded: probe exit code 0 passes" "$?" "0"
sleep 0.3; ck "bounded: what the probe left behind ends with it" "$(pgrep -f 'sleep 29[.]0734' | wc -l | tr -d ' ')" "0"
MB="$TMP/measure-bin"; MS="$TMP/measure-state"; mkdir -p "$MB" "$MS"; chmod 700 "$MS"
mfind() { printf '#!/bin/sh\necho "1700000000 8 -rw-r--r--"\n%s\n' "$1" >"$MB/find"; chmod +x "$MB/find"
  env PATH="$MB:/usr/bin:/bin:/usr/sbin:/sbin" DHG_STATE_DIR="$MS" /bin/bash "$G" --core measure "$TMP" 5 | awk '{ print $NF }'; }
ck "measure: only vanished-file errors -> complete" "$(mfind 'echo "find: /x/gone: No such file or directory" >&2; exit 1')" "0"
ck "measure: fts_read error (walk given up) -> partial" "$(mfind 'echo "find: fts_read: No such file or directory" >&2; exit 1')" "2"
ck "measure: find killed after a vanished-file error -> partial" "$(mfind 'echo "find: /x/gone: No such file or directory" >&2; kill -9 $$')" "2"
ck "measure: unreadable dir -> partial" "$(mfind 'echo "find: /x/locked: Permission denied" >&2; exit 1')" "2"
ck "measure: leaves no .find-err temp" "$(find "$MS" -name '.find-err.*' | wc -l | tr -d ' ')" "0"
ln -s "$MS" "$TMP/measure-link"
env PATH="$MB:/usr/bin:/bin:/usr/sbin:/sbin" DHG_STATE_DIR="$TMP/measure-link" /bin/bash "$G" --core measure "$TMP" 5 >/dev/null 2>&1
ck "measure core refuses a symlinked state dir" "$?" "1"

echo "-- contract: real script, /bin/bash 3.2, stubbed probes on PATH, fake HOME"
SB="$TMP/stubs"; H="$TMP/home"; S="$TMP/state"; NL="$TMP/notify.log"; mkdir -p "$SB" "$H" "$TMP/tmpdir"
stub() { printf '#!/bin/sh\n%s\n' "$2" >"$SB/$1"; chmod +x "$SB/$1"; }
stub df '[ -z "${T_FDCHK:-}" ] || /usr/sbin/lsof -a -p $$ -Fn 2>/dev/null | grep -c "guardian[.]flock$" >"$T_FDCHK"
case "${T_DF:-ok}" in ok|rcfail) printf "Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/d 971350180 1 %s 90%% /x\n" "$T_AVAIL_KB"; [ "$T_DF" != rcfail ] || exit 1 ;; *) printf "Filesystem\n/dev/d garbage\n" ;; esac'
stub diskutil 'printf "<?xml version=\"1.0\"?><plist version=\"1.0\"><dict><key>APFSContainerFree</key><integer>%s</integer><key>APFSContainerSize</key><integer>994662584320</integer></dict></plist>\n" "$((T_AVAIL_KB * 1024 + 1048576))"'
stub sysctl 'case "$2" in vm.swapusage) echo "total = 10240.00M  used = 8740.44M  free = 1499.56M  (encrypted)";; *) echo 2;; esac'
stub tmutil 'printf "Snapshots:\ncom.apple.os.update-A\ncom.apple.os.update-B\n"'
stub osascript 'if [ "$1" = "-l" ]; then echo $((T_AVAIL_KB * 1024 + 2097152)); else echo "$*" >>"$T_NOTIFY"; fi'
stub lsappinfo '[ "${T_LSAPP:-ok}" = ok ] || exit 1; printf "  bundleID=\"com.example.running\"\n"'
stub mdfind 'case "$1" in *com.example.installed*) echo /Applications/Example.app;; *com.example.broken*) exit 1;; esac'
stub lsof 'printf "p4242\nn%s/.cache/uv/lockfile\n" "$HOME"'
stub mktemp 'if [ -n "${T_MKFAIL:-}" ]; then case "$*" in *"$T_MKFAIL"*) exit 1;; esac; fi; exec /usr/bin/mktemp "$@"'
stub ps '[ "${T_PS:-ok}" = ok ] || exit 1
case "$*" in
  "-Ao pid=,args=") printf "4242 /usr/local/bin/uv tool uvx demo-mcp --token=SECRETVALUE\n 777 git clone https://example.invalid/r %s/.codex/.tmp/marketplaces/.staging/marketplace-upgrade-1\n" "$HOME"; [ -z "${T_PSX:-}" ] || cat "$T_PSX";;
  "-Ao pid=,comm=") printf "4242 uv --leaked-title SECRETVALUE\n 777 /usr/bin/git\n";;
  "-Ao pid=,ucomm=") printf "4242 uv   \n 777 git\n";;
  "-Ao pid=,ppid=,ucomm=") printf "4242 1 uv\n 777 1 git\n";;
  -p*) [ "$2" = 4242 ];;
esac'
mkdir -p "$H/.cache/uv" "$H/.cache/huggingface" "$H/.npm/_npx/abc" "$H/.codex/.tmp/marketplaces/.staging/marketplace-upgrade-1" \
  "$H/Library/Caches/com.example.running" "$H/Library/Caches/com.example.installed" "$H/Library/Caches/com.example.broken"
for d in .cache/uv .cache/huggingface .codex/.tmp/marketplaces/.staging/marketplace-upgrade-1 Library/Caches/com.example.running \
  Library/Caches/com.example.installed Library/Caches/com.example.broken; do dd if=/dev/zero of="$H/$d/blob" bs=1024 count=64 2>/dev/null; done
printf '{}' >"$H/.npm/_npx/abc/package.json"; touch -t 202001020304.05 "$H/.npm/_npx/abc/package.json"
NPX_EPOCH="$(date -j -f '%Y%m%d%H%M.%S' 202001020304.05 +%s)"
tree_sum() { find "$H" -type f -exec stat -f '%N %z %m' {} + | sort | shasum | cut -c1-40; }
BEFORE="$(tree_sum)"
run() { env -i PATH="$SB:/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin" HOME="$H" TMPDIR="$TMP/tmpdir" \
  DHG_STATE_DIR="$S" T_NOTIFY="$NL" T_AVAIL_KB="${AV:-52428800}" T_DF="${DF:-ok}" ${EXTRA:-} /bin/bash "$G" "$@" >/dev/null 2>&1; }
cj() { jq -r "$1" "$S/disk-health.json"; }
ent() { jq -r --arg p "$1" ".census.entries[] | select(.path == \$p) | $2" "$S/disk-health.json"; }

run --dry-run --census; ck "healthy dry-run exits 0" "$?" "0"
ck "contract schema" "$(cj .schema)" "disk-health-guardian.v2"
ck "script sha256 is the file sha" "$(cj .script_sha256)" "$(shasum -a 256 "$G" | awk '{print $1}')"
ck "level healthy at 50 GiB" "$(cj .alert.level)" "healthy"
ck "purgeable estimate from important-usage" "$(cj .disk.purgeable_est_bytes)" "2097152"
ck "swap + pressure context" "$(cj '"\(.memory.swap_used_mb) \(.memory.pressure)"')" "8740 warn"
ck "local snapshots counted" "$(cj .disk.local_snapshots)" "2"
ck "exactly one free=<N>G line" "$(grep -c 'free=[0-9]*G' "$S/guardian.log")" "1"
BD="$(HOME="$TMP/chome" DISK_GUARDIAN_LOG="$S/guardian.log" bash "$COLLECTOR" --burndown 2>/dev/null)"
ck "sibling compute_burndown parses the v2 log" "$(jq -r .reason <<<"$BD")" "insufficient-samples"
ck "uv with live holder -> gated-live-holder" "$(ent '~/.cache/uv' .class)" "gated-live-holder"
ck "holder recorded as pid:comm" "$(ent '~/.cache/uv' '.holders[0]')" "4242:uv"
ck "lsof open count recorded" "$(ent '~/.cache/uv' .lsof_open)" "1"
ck "model cache -> operator-decision" "$(ent '~/.cache/huggingface' .class)" "operator-decision"
ck "_npx -> regenerable" "$(ent '~/.npm/_npx' .class)" "regenerable"
ck "newest file mtime stored as epoch" "$(ent '~/.npm/_npx' .newest_file_mtime_epoch)" "$NPX_EPOCH"
ck "running app by bundle id -> gated" "$(ent '~/Library/Caches/com.example.running' .class)" "gated-live-holder"
ck "installed app cache -> regenerable" "$(ent '~/Library/Caches/com.example.installed' .class)" "regenerable"
ck "failed bundle lookup -> operator-decision" "$(ent '~/Library/Caches/com.example.broken' .class)" "operator-decision"
ck "staging clone loop detected" "$(cj '.offenders[] | select(.name == "codex-marketplace-staging") | "\(.matches) \(.live_producers)"')" "1 1"
ck "every recommendation names who decides" "$(cj '[.recommendations[] | select((.who_decides // "") == "")] | length')" "0"
ck "no argv or secret in contract/log" "$(cat "$S/disk-health.json" "$S/guardian.log" | grep -cE 'SECRETVALUE|demo-mcp|example[.]invalid')" "0"
ck "dry-run: no notification" "$([ -s "$NL" ] && echo sent || echo none)" "none"
ck "dry-run: no seed" "$(find "$S" -maxdepth 1 -name 'NEEDS-AGENT-*' | wc -l | tr -d ' ')" "0"
AV=7340032 run --dry-run   # crit: the dry-run gate is the only thing that stops notify and seed here
ck "dry-run at crit: no notification" "$([ -s "$NL" ] && echo sent || echo none)" "none"
ck "dry-run at crit: no seed" "$(find "$S" -maxdepth 1 -name 'NEEDS-AGENT-*' | wc -l | tr -d ' ')" "0"
rm -f "$S/alert-state"; : >"$NL"
ck "fake HOME unchanged (nothing deleted or written)" "$(tree_sum)" "$BEFORE"

echo "-- contract: fail-closed measurement, config validation, lock"
NFREE="$(grep -c 'free=[0-9]*G' "$S/guardian.log")"
DF=bad run --dry-run; ck "unparsable df -> exit 0" "$?" "0"
ck "unparsable df -> level unknown (never healthy)" "$(cj .alert.level)" "unknown"
ck "unparsable df -> avail null" "$(cj .disk.avail_gb)" "null"
ck "unparsable df -> no free= sample logged" "$(grep -c 'free=[0-9]*G' "$S/guardian.log")" "$NFREE"
DF=rcfail run --dry-run; ck "df exit != 0 with a valid row -> level unknown" "$(cj .alert.level)" "unknown"
ck "df exit != 0 -> no free= sample logged" "$(grep -c 'free=[0-9]*G' "$S/guardian.log")" "$NFREE"
: >"$NL"; DF=bad run; ck "df failed -> notification says unknown, not 0 GiB" "$(grep -c 'Free unknown (df failed)' "$NL") $(grep -c 'Free 0 GiB' "$NL")" "1 0"
DF=bad run --escalate-now; ck "df failed -> seed says free_gb unknown, not 0" "$(grep -h '^free_gb:' "$S"/NEEDS-AGENT-*.md | head -1)" "free_gb: unknown"
rm -f "$S"/NEEDS-AGENT-*.md "$S/alert-state"; : >"$NL"
rm -f "$S/alert-state"; AV=7340032 run --dry-run; DF=bad run --dry-run; AV=9437184 run --dry-run
ck "df failure between ticks keeps the hysteresis (crit stays crit at 9 GiB)" "$(cj .alert.level)" "crit"
rm -f "$S/alert-state"; AV=52428800 run --dry-run; AV=52326400 run --dry-run
ck "100 MB drop a few seconds apart -> no burn" "$(cj '"\(.burn_rate.active) \(.alert.level)"')" "0 healthy"
AS="$TMP/acl-state"; mkdir -p "$AS"; chmod 700 "$AS"; /bin/chmod +a "group:staff allow add_file" "$AS"
EXTRA="DHG_STATE_DIR=$AS" run --dry-run; ck "state dir with an ACL entry for another group -> refused" "$?" "1"
/bin/chmod -a# 0 "$AS"; /bin/chmod +a "user:$(id -un) allow add_file" "$AS"
EXTRA="DHG_STATE_DIR=$AS" run --dry-run; ck "ACL entry for the owner only -> accepted" "$?" "0"
EXTRA="DHG_CRIT_FREE_GB=30" run --dry-run
ck "CRIT>=LOW rejected" "$(cj '.config_errors | map(select(startswith("order:"))) | length')" "1"
ck "invalid order falls back to defaults" "$(cj .config.crit_free_gb)" "8"
EXTRA="DHG_LOW_FREE_GB=abc" run --dry-run
ck "non-numeric rejected" "$(cj '.config_errors | index("non-numeric:LOW_FREE_GB") != null')" "true"
printf 'offender rel|*|(|relative glob\npath auto|relative/*|x\noffender badre|%s/.cache/*|(|invalid ERE\n' "$H" >"$TMP/r17.conf"
_L0="$(wc -l <"$S/guardian.log" | tr -d ' ')"
EXTRA="DHG_CONFIG=$TMP/r17.conf" run --dry-run --census; ck "config with a bad offender ERE -> tick still exits 0" "$?" "0"
ck "relative config globs rejected" "$(cj '[.config_errors[] | select(startswith("relative-glob"))] | length')" "2"
ck "census failure or not, the tick logs its free= sample" "$(tail -n +"$(( _L0 + 1 ))" "$S/guardian.log" | grep -c 'free=')" "1"
printf 'path protected|%s/.cache/huggingface|mine\npath protected|%s/.cache/huggingface/blob|mine\n' "$H" "$H" >"$TMP/r23.conf"
EXTRA="DHG_CONFIG=$TMP/r23.conf" run --dry-run --census
ck "path listed twice -> one entry, most restrictive class" "$(cj '[.census.entries[] | select(.path == "~/.cache/huggingface") | .class] | join(",")')" "protected"
ck "protected path under a default entry is never recommended" "$(cj '[.recommendations[] | select(.path == "~/.cache/huggingface")] | length')" "0"
printf 'path protected|%s/Library/Caches/com.example.installed/blob|mine\n' "$H" >"$TMP/r24a.conf"
EXTRA="DHG_CONFIG=$TMP/r24a.conf" run --dry-run --census
ck "entry containing a protected path -> operator-decision, flagged" "$(ent '~/Library/Caches/com.example.installed' '"\(.class) \(.contains_protected)"')" "operator-decision true"
printf 'path protected|%s/.npm|mine\n' "$H" >"$TMP/r24b.conf"
EXTRA="DHG_CONFIG=$TMP/r24b.conf DHG_CENSUS_EVERY=997" run --dry-run
ck "entry under a protected path -> protected at once (no new census)" "$(cj '"\(.census.ran) \([.census.entries[] | select(.path == "~/.npm/_npx") | .class][0])"')" "false protected"
ck "entry under a protected path is never recommended" "$(cj '[.recommendations[] | select(.path | startswith("~/.npm"))] | length')" "0"
printf 'path protected|%s/.cache/huggingface/|mine\nexclude ~/.cache/x\n' "$H" >"$TMP/r24c.conf"
EXTRA="DHG_CONFIG=$TMP/r24c.conf" run --dry-run --census
ck "trailing slash -> one entry, protected" "$(cj '[.census.entries[] | select(.path | startswith("~/.cache/huggingface")) | .class] | join(",")')" "protected"
ck "relative exclude rejected" "$(cj '.config_errors | index("relative-glob:exclude") != null')" "true"
printf '5151 docker run -v %s/Library/Caches/com.example.installed:/x img\n' "$H" >"$TMP/psx-colon"
EXTRA="T_PSX=$TMP/psx-colon" run --dry-run --census
ck "holder path ended by ':' -> gated-live-holder" "$(ent '~/Library/Caches/com.example.installed' .class)" "gated-live-holder"
printf '5151 tool %s/Library/Caches/com.example.installed-extra/y\n' "$H" >"$TMP/psx-sib"
EXTRA="T_PSX=$TMP/psx-sib" run --dry-run --census
ck "sibling path with a longer name is not a holder" "$(ent '~/Library/Caches/com.example.installed' .class)" "regenerable"
printf 'path protected|%s/.codex|x\n' "$H" >"$TMP/r25a.conf"
EXTRA="DHG_CONFIG=$TMP/r25a.conf" run --dry-run --census
ck "producer pattern under a protected path is not recommended" "$(cj '[.recommendations[] | select(.path | startswith("pattern:codex"))] | length')" "0"
printf 'path protected|%s//.cache/huggingface/./|x\n' "$H" >"$TMP/r25b.conf"
EXTRA="DHG_CONFIG=$TMP/r25b.conf" run --dry-run --census
ck "'//' and '/./' in a config path -> one entry, protected" "$(cj '[.census.entries[] | select(.path | test("huggingface")) | .class] | join(",")')" "protected"
printf 'path protected|%s/.cache/huggingface\r\n' "$H" >"$TMP/r25c.conf"   # no hint: the \r would end the glob itself
EXTRA="DHG_CONFIG=$TMP/r25c.conf" run --dry-run --census
ck "CRLF config line without a hint still protects" "$(ent '~/.cache/huggingface' .class)" "protected"
printf 'EARLY_FREE_GB=20\n' >"$TMP/r25d.conf"; chmod 000 "$TMP/r25d.conf"; _L0="$(wc -l <"$S/guardian.log" | tr -d ' ')"
EXTRA="DHG_CONFIG=$TMP/r25d.conf" run --dry-run; ck "unreadable config -> tick exits 0" "$?" "0"
ck "unreadable config -> listed, free= still logged" "$(cj '.config_errors | index("config-unreadable") != null') $(tail -n +"$(( _L0 + 1 ))" "$S/guardian.log" | grep -c 'free=')" "true 1"
chmod 600 "$TMP/r25d.conf"
mkdir -p "$H/.openclaw/logs/run1"; dd if=/dev/zero of="$H/.openclaw/logs/run1/blob" bs=1024 count=64 2>/dev/null
printf 'offender oc-logs|%s/.openclaw/logs/*||openclaw logs\n' "$H" >"$TMP/r26a.conf"
EXTRA="DHG_CONFIG=$TMP/r26a.conf" run --dry-run --census
ck "producer pattern inside a sensitive app dir is not recommended" "$(cj '[.recommendations[] | select(.path == "pattern:oc-logs")] | length')" "0"
printf 'path protected|%s|x\n' "$(dirname "$H")" >"$TMP/r26b.conf"
EXTRA="DHG_CONFIG=$TMP/r26b.conf" run --dry-run --census
ck "protected path above HOME -> nothing recommended" "$(cj '.recommendations | length')" "0"
{ for _i in $(seq 1 60); do echo "bogus line $_i"; done; } >"$TMP/r26c.conf"
EXTRA="DHG_CONFIG=$TMP/r26c.conf" run --dry-run
ck "config errors capped at 50 plus a marker" "$(cj '"\(.config_errors | length) \(.config_errors[-1])"')" "51 more-errors-not-listed"
rm -rf "$H/.openclaw"
EXTRA="DHG_LOG_MAX_BYTES=60" run --dry-run; ck "LOG_MAX_BYTES below 64 KiB -> default" "$(cj '.config.log_max_bytes')" "4194304"
ck "regenerable spec with unknown app state -> operator-decision" "$(cl regenerable com.example.app 0 unknown)" "operator-decision"
EXTRA="T_LSAPP=fail" run --dry-run --census
ck "lsappinfo failed -> running app cache not proven idle" "$(ent '~/Library/Caches/com.example.running' .class)" "operator-decision"
EXTRA="T_PS=fail" run --dry-run --census
ck "ps failed, no open file -> operator-decision" "$(ent '~/Library/Caches/com.example.installed' .class)" "operator-decision"
ck "ps failed but an open file is proven -> gated" "$(ent '~/.cache/uv' .class)" "gated-live-holder"
_L0="$(wc -l <"$S/guardian.log" | tr -d ' ')"
EXTRA="T_MKFAIL=.offenders." run --dry-run --census; ck "offenders temp file fails -> tick exits 0" "$?" "0"
ck "offenders temp file fails -> CENSUS-FAILED and free= logged" "$(tail -n +"$(( _L0 + 1 ))" "$S/guardian.log" | grep -cE 'CENSUS-FAILED|free=')" "2"
_c0="$(shasum "$S/census.tsv" | cut -c1-40)"; _o0="$(shasum "$S/offenders.tsv" | cut -c1-40)"
EXTRA="T_MKFAIL=.census-order." run --dry-run --census
ck "order temp file fails -> both census tables kept" "$(shasum "$S/census.tsv" | cut -c1-40) $(shasum "$S/offenders.tsv" | cut -c1-40)" "$_c0 $_o0"
ck "failed census leaves no temp file" "$(find "$S" -maxdepth 1 -name '.*.??????' ! -name '.guardian.flock' | wc -l | tr -d ' ')" "0"
AV=52428800 run; AV=52428800 run --escalate-now
ck "--escalate-now while healthy keeps its seed" "$(find "$S" -maxdepth 1 -name 'NEEDS-AGENT-*.md' | wc -l | tr -d ' ')" "1"
rm -f "$S"/NEEDS-AGENT-*.md "$S/alert-state"; : >"$NL"
mkfifo "$TMP/notify.fifo"; ( exec 3<>"$TMP/notify.fifo"; exec cat <&3 >"$TMP/notify.fifo.out" ) & _RP=$!   # exec: $_RP is cat itself, so the kill below leaves no orphan holding the caller's pipe
( trap '' XFSZ; ulimit -f 0; NL="$TMP/notify.fifo"; AV=7340032 run --escalate-now ); ck "full disk (ulimit -f 0) crit tick exits 0" "$?" "0"
sleep 0.5; kill "$_RP" 2>/dev/null; wait "$_RP" 2>/dev/null
ck "full disk crit tick still notifies" "$(grep -c . "$TMP/notify.fifo.out")" "1"
ck "full disk leaves no empty seed" "$(find "$S" -maxdepth 1 -name 'NEEDS-AGENT-*.md' -size 0 | wc -l | tr -d ' ')" "0"
rm -f "$S"/NEEDS-AGENT-*.md "$S/alert-state" "$TMP/notify.fifo" "$TMP/notify.fifo.out"; : >"$NL"
HO="$TMP/holder.out"; : >"$HO"
/usr/bin/perl -e 'use Fcntl qw(:flock); open(my $f, ">>", $ARGV[0]) or exit 2; flock($f, LOCK_EX) or exit 3; $| = 1; print "held\n"; sleep 30' "$S/.guardian.flock" >"$HO" & HP=$!
for _i in $(seq 1 50); do [ -s "$HO" ] && break; sleep 0.1; done
NL0="$(wc -l <"$S/guardian.log")"
run --dry-run; ck "held lock -> exit 0" "$?" "0"
ck "held lock -> run skipped" "$(tail -n 1 "$S/guardian.log" | grep -c 'SKIP another run holds the lock')" "1"
ck "held lock -> nothing else logged" "$(( $(wc -l <"$S/guardian.log") - NL0 ))" "1"
kill "$HP" 2>/dev/null; wait "$HP" 2>/dev/null
NL1="$(wc -l <"$S/guardian.log")"; run --dry-run
ck "holder gone -> next run not skipped (no stale lock)" "$(tail -n +"$((NL1 + 1))" "$S/guardian.log" | grep -c 'SKIP')" "0"
ck "holder gone -> next run logs its one sample" "$(tail -n +"$((NL1 + 1))" "$S/guardian.log" | grep -c 'free=[0-9]*G')" "1"
ck "lock free after run" "$(/usr/bin/perl -e 'use Fcntl qw(:flock); open(my $f, ">>", $ARGV[0]) or exit 2; flock($f, LOCK_EX | LOCK_NB) or exit 75; exit 0' "$S/.guardian.flock"; echo $?)" "0"

EXTRA="T_FDCHK=$TMP/fdchk" run --dry-run
ck "no probe holds the run-lock descriptor" "$(cat "$TMP/fdchk" 2>/dev/null)" "0"
/bin/bash -c 'exec 9>>"$1"; T_FDCHK="$2" T_AVAIL_KB=1 T_DF=ok "$3/df"' _ "$S/.guardian.flock" "$TMP/fdchk-ctl" "$SB" >/dev/null 2>&1
ck "control: an inherited lock descriptor is detected" "$(cat "$TMP/fdchk-ctl" 2>/dev/null)" "1"

echo "-- contract: state dir safety (symlinked names, permissions, forged names)"
OUT="$TMP/outside.txt"; rm -f "$S/SUGGESTIONS.md"; ln -s "$OUT" "$S/SUGGESTIONS.md"
AV=52428800 run; ck "symlinked state name -> refuses (exit 1)" "$?" "1"
ck "symlink target outside the state dir untouched" "$([ -e "$OUT" ] && echo written || echo absent)" "absent"
rm -f "$S/SUGGESTIONS.md"
HL="$TMP/outside-hl.txt"; printf 'keep\n' >"$HL"; rm -f "$S/.healthy-streak"; ln "$HL" "$S/.healthy-streak"
AV=52428800 run; ck "hard-linked state name -> refuses (exit 1)" "$?" "1"
ck "hard-link target outside the state dir untouched" "$(cat "$HL")" "keep"
rm -f "$S/.healthy-streak"
EXTRA="_DHG_LOCKED=1" run --dry-run; ck "worker not under lockf -> refuses (exit 1)" "$?" "1"
chmod 770 "$S"; run --dry-run; ck "group-writable state dir -> refuses (exit 1)" "$?" "1"; chmod 700 "$S"
env -i PATH="$SB:/usr/bin:/bin:/usr/sbin:/sbin" HOME="$H" DHG_STATE_DIR="$TMP/nl"$'\n'"/state" /bin/bash "$G" --dry-run >/dev/null 2>&1
ck "state dir with a newline -> refuses (exit 2)" "$?" "2"   # direct call: run() word-splits EXTRA, which would split the newline
env -i PATH="$SB:/usr/bin:/bin:/usr/sbin:/sbin" HOME="$H" DHG_STATE_DIR="$S"$'\n' /bin/bash "$G" --dry-run >/dev/null 2>&1
ck "state dir with a trailing newline -> refuses (exit 2)" "$?" "2"
[ ! -e "$S/offenders.tsv" ] || mv "$S/offenders.tsv" "$TMP/offenders.keep"; mkfile -n 17m "$S/offenders.tsv"
run --dry-run; ck "state file over 16 MiB -> refuses (exit 1)" "$?" "1"
rm -f "$S/offenders.tsv"; [ ! -e "$TMP/offenders.keep" ] || mv "$TMP/offenders.keep" "$S/offenders.tsv"
ln -s "$S" "$TMP/state-link"
EXTRA="DHG_STATE_DIR=$TMP/state-link/" run --dry-run; ck "symlinked state dir given with a trailing slash -> refuses (exit 1)" "$?" "1"
EXTRA="DHG_STATE_DIR=$TMP/state-link/." run --dry-run; ck "state dir with a . component -> refuses (exit 2)" "$?" "2"
EXTRA="DHG_STATE_DIR=relative/state" run --dry-run; ck "relative state dir -> refuses (exit 2)" "$?" "2"
rm -f "$TMP/state-link"
FORGED="$S/NEEDS-AGENT-free=99G.md"; : >"$FORGED"
AV=52428800 run; AV=52428800 run
ck "forged seed name not treated as a seed" "$([ -f "$FORGED" ] && echo kept || echo moved)" "kept"
ck "no forged free= sample in the log" "$(grep -c 'free=99G' "$S/guardian.log")" "0"
rm -f "$FORGED"
mkdir -p "$TMP/outdir"; _m0=$(date +%s)   # take every seed name of this minute and the next: the run may cross a minute
for _e in "$_m0" $(( _m0 + 60 )); do SEEDLINK="$S/NEEDS-AGENT-$(date -r "$_e" +%Y%m%dT%H%M)"
for _s in 00 01 02 03 04 05 06 07 08 09 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 40 41 42 43 44 45 46 47 48 49 50 51 52 53 54 55 56 57 58 59; do ln -s "$TMP/outdir" "$SEEDLINK$_s.md"; done; done
AV=7340032 run --escalate-now
ck "seed name that is a symlink to a dir -> nothing written outside" "$(find "$TMP/outdir" -type f | wc -l | tr -d ' ')" "0"
ck "seed name taken -> seed skipped and logged" "$(grep -c 'AGENT-SEED-SKIPPED' "$S/guardian.log")" "1"
rm -f "$S"/NEEDS-AGENT-*.md "$S/alert-state"; : >"$NL"   # fresh alert state for the next section

echo "-- contract: live notifications, seed dedupe and clearing (non-dry-run, stubbed osascript)"
AV=7340032 run; ck "crit live run exits 0" "$?" "0"
ck "crit -> one notification" "$(wc -l <"$NL" | tr -d ' ')" "1"
ck "crit -> one seed" "$(find "$S" -maxdepth 1 -name 'NEEDS-AGENT-*.md' | wc -l | tr -d ' ')" "1"
ck "seed carries no argv" "$(cat "$S"/NEEDS-AGENT-*.md | grep -cE 'SECRETVALUE|demo-mcp')" "0"
AV=7340032 run
ck "same crit -> deduped, no 2nd notification" "$(wc -l <"$NL" | tr -d ' ')" "1"
ck "same crit -> no 2nd seed" "$(find "$S" -maxdepth 1 -name 'NEEDS-AGENT-*.md' | wc -l | tr -d ' ')" "1"
AV=52428800 run; AV=52428800 run
ck "2 healthy runs -> seed moved to consumed/" "$(find "$S" -maxdepth 1 -name 'NEEDS-AGENT-*.md' | wc -l | tr -d ' ') $(find "$S/consumed" -name 'NEEDS-AGENT-*.md' | wc -l | tr -d ' ')" "0 1"
ck "fake HOME still unchanged after live runs" "$(tree_sum)" "$BEFORE"

echo
echo "disk-guardian-test: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
