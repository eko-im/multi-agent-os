#!/usr/bin/env bash
# test-res-guard-relay.sh: offline tests for res-guard-relay input handling.
# aws/gam/sleep are exported bash functions (they win over PATH lookups), ssh is a fake script
# (RES_GUARD_RELAY_SSH), HOME is a throwaway dir: no network, no fleet, no e-mail.
# Proves that host output cannot inject shell code into the fleet commands, cannot create
# files outside the relay state dir, and cannot move or hide another host's cursor.
set -eu
cd "$(dirname "$0")"
RELAY="$PWD/res-guard-relay"
T=$(mktemp -d "${TMPDIR:-/tmp}/rgr-test.XXXXXX"); trap 'rm -rf "$T"' EXIT
export T HOME="$T/home"
unset AWS_PROFILE AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
S="$HOME/.local/state/res-guard-relay"; mkdir -p "$HOME/.local/bin" "$HOME/.config/res-guard-relay" "$S"
printf '#!/bin/sh\nexit 0\n' > "$HOME/.local/bin/res-guard"; chmod +x "$HOME/.local/bin/res-guard"
printf 'RELAY_TO=relay-test@users.noreply.github.com\nSSH_HOSTS=ssh-host\n' > "$HOME/.config/res-guard-relay/env"
printf '#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s/ssh.log"\n[ -e "%s/ssh-hang" ] && exec sleep 30\nexit 0\n' "$T" "$T" > "$T/fake-ssh"
chmod +x "$T/fake-ssh"; export RES_GUARD_RELAY_SSH="$T/fake-ssh"
fail() { echo "FAIL: $*"; [ -f "$T/out" ] && sed 's/^/  out: /' "$T/out"; exit 1; }
HUB=$(hostname -s | tr 'A-Z' 'a-z')
export A=i-0000000a B=i-0000000b C=i-0000000c D=i-0000000d E=i-0000000e
# A, B, C carry no Name tag (aws prints None); D is tagged host-t; E has an unusable tag
printf '%s\tNone\n%s\tNone\n%s\tNone\n%s\thost-t\n%s\tbad tag!\n' $A $B $C $D $E > "$T/instances"

aws() {
  case "$*" in
    *"ec2 describe-instances"*) cat "$T/instances" ;;
    *"ssm send-command"*) echo CID ;;
    *"--details"*) cat "$T/ssm.json" 2>/dev/null || echo '[]' ;;
    *"list-command-invocations"*) echo 0 ;;
  esac
}
gam() { [ -e "$T/gam-fail" ] && return 1; echo sent >> "$T/mails"; }
sleep() { :; }
export -f aws gam sleep

# ssm <instance> <output> ... -> fake list-command-invocations JSON (the fake host ignores cursors)
ssm() { python3 -I -c 'import json,sys;a=sys.argv[1:];print(json.dumps([[a[i],a[i+1]] for i in range(0,len(a),2)]))' "$@" > "$T/ssm.json"; }
line() { printf '%s {"ts":"%s","severity":"warn","msg":"m"}' "$1" "$2"; }
run() { bash "$RELAY" "$@" > "$T/out" 2>&1; }
cursor() { cat "$S/cursor.$1" 2>/dev/null || echo none; }
PAY="'\$(touch\${IFS}$T/PWNED)'"         # breaks out of single quotes in the old cursor TABLE
PAY2="\$(touch\${IFS}$T/PWNED)"           # unquoted, for the old ssh remote command

# 1. injection through ts; a legit line is accepted; cursors advance only for valid data
ssm $A "$(line host-a "$PAY")
$(line host-a 2026-12-16T00:00:01Z)" $B "$(line host-b "$PAY2")"
run --send || fail "run 1"
[ "$(cursor host-a)" = 2026-12-16T00:00:01Z ] || fail "legit cursor not written"
[ "$(cursor host-b)" = none ] || fail "cursor written from an invalid ts"
grep -q touch "$S"/cursor.* && fail "payload stored in a cursor"
grep -q 'ts invalido' "$T/out" || fail "invalid ts not reported"

# 2. rejections are mailed once, not every run
ssm $A "$(line host-a "$PAY")" $B "$(line host-b "$PAY2")"
n=$(wc -l < "$T/mails"); run --send || fail "run 2"
[ "$(wc -l < "$T/mails")" = "$n" ] || fail "the same rejection was mailed twice"

# 3. path traversal and quoting in the host name
ssm $A "$(line ../../../ESCAPED 2026-12-16T00:00:00Z)" $B "$(line "x'\$(id)" 2026-12-16T00:00:00Z)"
run --send || fail "run 3"
[ -n "$(find "$T" -name 'ESCAPED*' -print -quit)" ] && fail "file created from a traversal name"
for f in "$S"/*; do case "$f" in *"'"*) fail "file with a quote in its name" ;; esac; done
grep -q 'nome de host invalido' "$T/out" || fail "invalid host not reported"

# 4. identity: no instance moves the hub's, an ssh host's (any case), a tagged host's,
#    a legacy (owner-less) cursor or another instance's cursor
echo 2026-01-01T00:00:00Z > "$S/cursor.ssh-host"; echo 2026-01-01T00:00:00Z > "$S/cursor.legacy"
ssm $A "$(line SSH-Host 2999-01-01T00:00:00Z)" $B "$(line "$HUB" 2999-01-01T00:00:00Z)" $C "$(line legacy 2999-01-01T00:00:00Z)"
run --send || fail "run 4a"
[ "$(cursor ssh-host)" = 2026-01-01T00:00:00Z ] || fail "SSM output moved an ssh host's cursor"
[ "$(cursor "$HUB")" = 2999-01-01T00:00:00Z ] && fail "SSM output moved the hub's cursor"
[ "$(cursor legacy)" = 2026-01-01T00:00:00Z ] || fail "an untagged instance took a legacy cursor"
ssm $D "$(line host-t 2026-12-16T00:00:03Z)" $B "$(line host-t 2999-01-01T00:00:00Z)"
run --send || fail "run 4b"
[ "$(cursor host-t)" = 2026-12-16T00:00:03Z ] || fail "tagged host lost its cursor to an untagged claim"
ssm $D "$(line host-z 2026-12-16T00:00:04Z)"
run --send || fail "run 4c"
[ "$(cursor host-z)" = none ] || fail "a tagged instance used a name other than its tag"
ssm $E "$(line host-e 2026-12-16T00:00:00Z)"
run --send || fail "run 4c2"
[ "$(cursor host-e)" = none ] || fail "an instance with an unusable Name tag fell back to trust on first use"
grep -q 'host-e' "$S/owners" 2>/dev/null && fail "unusable-tag instance got an owners binding"
ssm $A "$(line host-c 2026-12-16T00:00:00Z)
$(line host-d 2999-01-01T00:00:00Z)"
run --send || fail "run 4d"
[ "$(cursor host-d)$(cursor host-c)" = nonenone ] || fail "an invocation with two host names was accepted"
ssm $A "$(line host-c 2026-12-16T00:00:00Z)"
run --send || fail "run 4e"
[ "$(cursor host-c)" = 2026-12-16T00:00:00Z ] || fail "legit host-c cursor missing"
# host-c is bound to A: C claiming it, alone or next to A, is rejected and A keeps reporting
ssm $C "$(line host-c 2999-01-01T00:00:00Z)"
run --send || fail "run 4f"
[ "$(cursor host-c)" = 2026-12-16T00:00:00Z ] || fail "a silent host's cursor was taken over"
ssm $A "$(line host-c 2026-12-16T00:00:06Z)" $C "$(line host-c 2999-01-01T00:00:00Z)"
run --send || fail "run 4g"
[ "$(cursor host-c)" = 2026-12-16T00:00:06Z ] || fail "a false claim hid the real owner's alert"
ssm $A "$(line twin 2026-12-16T00:00:00Z)" $B "$(line twin 2026-12-16T00:00:00Z)"
run --send || fail "run 4h"
[ "$(cursor twin)" = none ] || fail "a new name claimed by two instances was accepted"
# a name ending in .tmp cannot collide with the relay's temporary files
ssm $B "$(line x.tmp 2026-12-16T00:00:02Z)"
run --send || fail "run 4i"
[ "$(cursor x.tmp)" = 2026-12-16T00:00:02Z ] && [ "$(cursor host-c)" = 2026-12-16T00:00:06Z ] || fail ".tmp name collided"

# 4j. a severity with a trailing newline cannot break the digest record
ssm $A "$(printf 'host-c {"ts":"2026-12-16T00:00:07Z","severity":"warn\\n","msg":"nl"}')"
run --send || fail "run 4j"
grep -q '^\[unknown\] host-c 2026-12-16T00:00:07Z - nl$' "$S/digest.txt" || fail "severity with newline not neutralised"

# 5. a failed e-mail keeps cursors (no alert is lost)
touch "$T/gam-fail"; ssm $A "$(line host-c 2026-12-16T00:00:09Z)"
run --send && fail "relay succeeded although gam failed"
[ "$(cursor host-c)" = 2026-12-16T00:00:07Z ] || fail "cursor advanced although the mail failed"
rm -f "$T/gam-fail"

# 6. a hanging ssh host cannot stall the run
touch "$T/ssh-hang"; echo '[]' > "$T/ssm.json"; t0=$(date +%s)
RES_GUARD_RELAY_SSH_TIMEOUT=2 run --dry-run || fail "run 6"
[ $(( $(date +%s) - t0 )) -lt 20 ] || fail "ssh hang was not bounded"
rm -f "$T/ssh-hang"

# 7. cursors already poisoned on disk (older relay) are not spliced into either command
printf '%s\n' "$PAY2" > "$S/cursor.ssh-host"; printf '%s\n' "$PAY" > "$S/cursor.host-a"
echo 2026-12-16T00:00:05Z > "$S/cursor.$HUB"
: > "$T/ssh.log"; echo '[]' > "$T/ssm.json"
G="$T/fake-guard"; printf '#!/bin/sh\necho "$*" > "%s/guard.args"\necho "{\\"ts\\":\\"x\\"}"\n' "$T" > "$G"; chmod +x "$G"
RES_GUARD_RELAY_REMOTE_BIN="$G" run --dry-run || fail "run 7a"
grep -q "alerts-since '1970-01-01T00:00:00Z'" "$T/ssh.log" || fail "ssh: poisoned cursor not replaced by epoch"
CMD=$(cat "$S/last-ssm-command")
case "$CMD" in *touch*) fail "SSM command carries the payload" ;; esac
# run the exact fleet command under every POSIX shell present: it must look up THIS host's
# cursor and prefix the output with the host name
for sh in /bin/sh /bin/dash /usr/bin/dash /bin/bash; do [ -x "$sh" ] || continue
  rm -f "$T/guard.args"; out=$(cd "$T" && "$sh" -c "$CMD") || fail "fleet command failed under $sh"
  [ "$(cat "$T/guard.args")" = "--alerts-since 2026-12-16T00:00:05Z" ] || fail "$sh: wrong cursor passed"
  [ "$out" = "$HUB {\"ts\":\"x\"}" ] || fail "$sh: output not prefixed with the host name"
done
RCMD=$(tail -1 "$T/ssh.log"); RCMD=${RCMD#*ssh-host }
(cd "$T" && /bin/sh -c "$RCMD" >/dev/null 2>&1) || true   # the fake remote res-guard path is absent
[ -e "$T/PWNED" ] && fail "payload executed"
cp "$S/cursor.host-a" "$S/cursor.$HUB"   # a poisoned cursor for this host: the host gets the epoch
RES_GUARD_RELAY_REMOTE_BIN="$G" run --dry-run || fail "run 7b"
(cd "$T" && /bin/sh -c "$(cat "$S/last-ssm-command")" >/dev/null) || fail "fleet command failed (7b)"
[ "$(cat "$T/guard.args")" = "--alerts-since 1970-01-01T00:00:00Z" ] || fail "poisoned cursor reached the host"
[ -e "$T/PWNED" ] && fail "payload executed"
RES_GUARD_RELAY_REMOTE_BIN='/x;id' run --dry-run && fail "bad remote bin override accepted"
RES_GUARD_RELAY_SSH='ssh;id' run --dry-run && fail "bad ssh override accepted"

echo "PASS res-guard-relay"
