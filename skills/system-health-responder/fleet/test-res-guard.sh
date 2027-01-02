#!/usr/bin/env bash
# test-res-guard.sh: dry-run smoke + alert path + debounce + --alerts-since.
# Never changes the machine: dry-run only, state in a throwaway dir next to this file.
set -eu
cd "$(dirname "$0")"
S="$PWD/.test-state.$$"; trap 'rm -rf "$S"' EXIT
export RES_GUARD_STATE="$S" BUS_OFF=1   # never post test alerts to the real bus
fail() { echo "FAIL: $*"; exit 1; }

./res-guard --dry-run --test-alert >/dev/null || fail "dry-run exit code"
grep -q '"event":"measure","action":"before"' "$S/log.jsonl" || fail "no before snapshot"
grep -q '"event":"measure","action":"after"' "$S/log.jsonl" || fail "no after snapshot"
grep -q '"mode":"apply"' "$S/log.jsonl" && fail "dry-run logged apply mode"
grep -q '"severity":"test"' "$S/alerts.jsonl" || fail "test alert not written"

# debounce: a real alert key written twice within DEBOUNCE_MIN appears once
printf 'DEBOUNCE_MIN=360\nMEM_AVAIL_WARN_PCT=101\n' > "$S/env"
./res-guard --dry-run >/dev/null || true
./res-guard --dry-run >/dev/null || true
[ "$(grep -c '"key":"mem"' "$S/alerts.jsonl")" = 1 ] || fail "debounce: mem alert count != 1"

# swap: needs SWAP_STREAK consecutive samples (first run no alert, second run alert)
printf 'SWAP_WARN_PCT=0\nSWAP_STREAK=2\n' > "$S/env"; rm -f "$S/swap.streak"
./res-guard --dry-run >/dev/null || true
grep -q '"key":"swap"' "$S/alerts.jsonl" && fail "swap alerted on first sample"
./res-guard --dry-run >/dev/null || true
grep -q '"key":"swap"' "$S/alerts.jsonl" || fail "swap not alerted after streak"

# --raise: external alert is written once and debounced like the others
./res-guard --raise pair-sync crit "teste" >/dev/null
./res-guard --raise pair-sync crit "teste" >/dev/null
[ "$(grep -c '"key":"ext:pair-sync"' "$S/alerts.jsonl")" = 1 ] || fail "raise: not debounced to 1"
./res-guard --raise 'bad key' crit x >/dev/null 2>&1 && fail "raise: bad key accepted"

# --alerts-since: future cursor prints nothing, epoch cursor prints all
[ -z "$(./res-guard --alerts-since 2999-01-01T00:00:00Z)" ] || fail "alerts-since future not empty"
[ "$(./res-guard --alerts-since 1970-01-01T00:00:00Z | wc -l | tr -d ' ')" = "$(wc -l < "$S/alerts.jsonl" | tr -d ' ')" ] || fail "alerts-since epoch incomplete"
# --alerts-since accepts only the ISO-8601 UTC cursor shape (the value crosses hosts)
./res-guard --alerts-since "2026-01-01T00:00:00Z;id" >/dev/null 2>&1 && fail "alerts-since: malformed cursor accepted"
./res-guard --alerts-since '$(id)' >/dev/null 2>&1 && fail "alerts-since: shell text accepted"
# env: only known threshold names are loaded (IFS=1 must not change word splitting)
printf 'IFS=1\n' > "$S/env"; ./res-guard --dry-run >/dev/null || fail "env: unknown name IFS broke the run"; : > "$S/env"
# agentic bus: a fake `bus` on PATH; --raise posts once (blocked), dry-run never posts, BUS_OFF=1 silences it
mkdir -p "$S/bin"; printf '#!/bin/sh\necho "$BUS_AGENT $*" >> "%s/bus.calls"\n' "$S" > "$S/bin/bus"; chmod 755 "$S/bin/bus"
rm -f "$S/alerts.jsonl"; : > "$S/env"
PATH="$S/bin:$PATH" BUS_OFF=0 ./res-guard --raise pair-sync crit "teste bus" >/dev/null
grep -q ' blocked pair-sync ext:pair-sync: teste bus$' "$S/bus.calls" || fail "bus: raise not posted as blocked"
grep -q '^svc-res-guard-' "$S/bus.calls" || fail "bus: wrong agent id"
printf 'MEM_AVAIL_WARN_PCT=101\n' > "$S/env"; n=$(wc -l < "$S/bus.calls")
PATH="$S/bin:$PATH" BUS_OFF=0 ./res-guard --dry-run >/dev/null || true
[ "$(wc -l < "$S/bus.calls")" = "$n" ] || fail "bus: dry-run posted"
rm -f "$S/alerts.jsonl"; PATH="$S/bin:$PATH" ./res-guard --raise pair-sync crit "x" >/dev/null
[ "$(wc -l < "$S/bus.calls")" = "$n" ] || fail "bus: BUS_OFF=1 posted"
echo "PASS res-guard"
