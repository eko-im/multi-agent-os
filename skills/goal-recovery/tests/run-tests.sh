#!/usr/bin/env bash
# run-tests.sh — real (not theater) deterministic tests for the goal-loop typed envelopes.
# Proves: (1) both example envelopes VALIDATE, (2) an invalid envelope is REFUSED (gate fires),
# (3) the idempotency digest is INVARIANT under a confidence jitter (same state -> same envelope,
# modulo the probabilistic confidence float). Stdlib only; exit 0 iff all pass.
# NOTE: expected-FAILURE checks (validator exit 3) use if/then/else, not `A && B || C`, so they
# neither abort under `set -e` nor mask a failure via SC2015.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILLS="$(cd "$HERE/../.." && pwd)"                       # .../skills
VALIDATE="$SKILLS/goal-recovery/bin/validate_envelope.py"
HANDOFF="$SKILLS/goal-recovery/templates/handoff-as-prompt.example.json"
DOD="$SKILLS/ooda-loop/templates/dod-as-prompt.example.json"
SYSTEM="$SKILLS/derive-system-from-goal/templates/system-as-prompt.example.json"
INVALID="$SKILLS/goal-recovery/tests/handoff-as-prompt.invalid.example.json"

PY="$(command -v python3 || command -v python || true)"   # || true: let the check below emit the clean error under set -e
[ -n "$PY" ] || { echo "FAIL: no python found"; exit 1; }

pass=0 fail=0
ok()   { echo "  ok   — $1"; pass=$((pass+1)); }
bad()  { echo "  FAIL — $1"; fail=$((fail+1)); }

echo "== goal-loop envelope tests =="

# 1. valid handoff -> exit 0
if "$PY" "$VALIDATE" "$HANDOFF" >/dev/null 2>&1; then
  ok "valid handoff-as-prompt validates (exit 0)"
else
  bad "valid handoff-as-prompt should validate"
fi

# 2. valid dod -> exit 0
if "$PY" "$VALIDATE" "$DOD" >/dev/null 2>&1; then
  ok "valid dod-as-prompt validates (exit 0)"
else
  bad "valid dod-as-prompt should validate"
fi

# 3. invalid handoff -> SpecError (exit 3)  [expected-failure: capture rc, don't abort under set -e]
if "$PY" "$VALIDATE" "$INVALID" >/dev/null 2>&1; then rc=0; else rc=$?; fi
if [ "$rc" -eq 3 ]; then
  ok "invalid handoff is REFUSED (SpecError exit 3 — low-confidence gate fires)"
else
  bad "invalid handoff should be refused with exit 3"
fi

# 4. idempotency: digest invariant under a confidence jitter
D1="$("$PY" "$VALIDATE" "$HANDOFF" --digest 2>/dev/null || true)"   # empty on failure -> caught by [ -n ] below
JITTER="$(mktemp)"; trap 'rm -f "$JITTER"' EXIT
"$PY" - "$HANDOFF" "$JITTER" <<'PYEOF'
import json, sys
src, dst = sys.argv[1], sys.argv[2]
o = json.load(open(src))
# perturb ONLY the probabilistic confidence floats (aggregate + each hypothesis) — nothing else
o["params"]["confidence"] = 0.72
for h in o["params"]["hypotheses"]:
    h["confidence"] = round(h["confidence"] * 0.8, 3)
json.dump(o, open(dst, "w"))
PYEOF
D2="$("$PY" "$VALIDATE" "$JITTER" --digest 2>/dev/null || true)"
if [ -n "$D1" ] && [ "$D1" = "$D2" ]; then
  ok "idempotency digest invariant under confidence jitter ($D1)"
else
  bad "idempotency digest changed under confidence jitter ($D1 vs $D2)"
fi

# 5. sanity: a MEANINGFUL change (the goal itself) MUST change the digest (digest isn't trivially constant)
JITTER2="$(mktemp)"; trap 'rm -f "$JITTER" "$JITTER2"' EXIT
"$PY" - "$HANDOFF" "$JITTER2" <<'PYEOF'
import json, sys
o = json.load(open(sys.argv[1]))
o["params"]["goal"] = "A DIFFERENT recovered goal."
json.dump(o, open(sys.argv[2], "w"))
PYEOF
D3="$("$PY" "$VALIDATE" "$JITTER2" --digest 2>/dev/null || true)"
if [ "$D1" != "$D3" ]; then
  ok "digest DOES change when the deterministic content (goal) changes (not trivially constant)"
else
  bad "digest should change when the goal changes"
fi

# 6-8. full gate coverage: every SpecError gate must REFUSE (exit 3), each from a distinct violation
gate_test_on() {   # $1=source example  $2=label  $3=python mutation of `o`
  local src="$1" label="$2" body="$3" tmp
  tmp="$(mktemp)"
  "$PY" - "$src" "$tmp" "$body" <<'PYEOF'
import json, sys
o = json.load(open(sys.argv[1]))
exec(sys.argv[3])
json.dump(o, open(sys.argv[2], "w"))
PYEOF
  if "$PY" "$VALIDATE" "$tmp" >/dev/null 2>&1; then rc=0; else rc=$?; fi
  if [ "$rc" -eq 3 ]; then ok "gate fires: $label (exit 3)"; else bad "gate should refuse: $label"; fi
  rm -f "$tmp"
}
gate_test() { gate_test_on "$HANDOFF" "$1" "$2"; }   # back-compat for the handoff call sites below
gate_test "empty goal without inconclusive flag"        'o["params"]["goal"]=""'
gate_test "recovered_from empty while confidence>0"     'o["params"]["recovered_from"]=[]'
gate_test "goal != hypotheses[0].goal (no flag)"        'o["params"]["hypotheses"][0]["goal"]="a different top hypothesis"'
# const-contract + type gates (fail-CLOSED — a wrong const or a type-coerced flag must be refused)
gate_test "inconclusive.flag as string (fail-OPEN guard)" 'o["params"]["inconclusive"]["flag"]="false"'
gate_test "wrong method const"                            'o["method"]="session.WRONG"'
gate_test "wrong jsonrpc const"                           'o["jsonrpc"]="1.0"'
gate_test "wrong data.type const"                         'o["data"]["type"]="bogus-type"'
gate_test "inconclusive.reasons not a list"              'o["params"]["inconclusive"]["reasons"]="oops"'
gate_test "recovered_from not a list"                    'o["params"]["recovered_from"]="oops"'

# EKO-103 (eko-backlog#119): a goal recovered ONLY from the lower rungs (ci/tests) is a legitimate,
# lower-confidence recovery. The validator must ACCEPT it (exit 0) when it cites those sources and sits
# above the inconclusive threshold, and must still REFUSE the same envelope once the citation is removed.
# DoD 1-2 pinned at the source of truth: the schema enum lists ci and tests, both AFTER ticket.
SCHEMA="$SKILLS/goal-recovery/templates/handoff-as-prompt.schema.json"
if "$PY" - "$SCHEMA" <<'PY'
import json, sys
def find_enum(n):
    if isinstance(n, dict):
        e = n.get("enum")
        if isinstance(e, list) and "ticket" in e:
            return e
        for v in n.values():
            r = find_enum(v)
            if r: return r
    elif isinstance(n, list):
        for v in n:
            r = find_enum(v)
            if r: return r
e = find_enum(json.load(open(sys.argv[1]))) or []
sys.exit(0 if ("ci" in e and "tests" in e and e.index("ticket") < e.index("ci") < e.index("tests")) else 1)
PY
then
  ok "schema: recovered_from.source enum has ticket < ci < tests"
else
  bad "schema: recovered_from.source enum should list ci and tests after ticket"
fi
TMPT="$(mktemp)"; trap 'rm -f "$JITTER" "$JITTER2" "$TMPT"' EXIT
"$PY" - "$HANDOFF" "$TMPT" <<'PY'
import json, sys
o = json.load(open(sys.argv[1]))
p = o["params"]
p["recovered_from"] = [{"source": "tests", "read": True, "ref": "skills/goal-recovery/tests (suite pinning the goal-loop contract)"}]
p["confidence"] = 0.65          # below a ticket-backed recovery (0.9 in the example), above the 0.60 gate
p["hypotheses"] = [{"goal": p["goal"], "confidence": 0.65, "evidence": ["tests: suite names the contract"]}]
json.dump(o, open(sys.argv[2], "w"))
PY
if "$PY" "$VALIDATE" "$TMPT" >/dev/null 2>&1; then
  ok "handoff recovered only from tests (confidence 0.65) validates (exit 0)"
else
  bad "handoff recovered only from tests should validate"
fi
gate_test_on "$TMPT" "tests-only handoff with the tests citation removed" 'o["params"]["recovered_from"]=[]'
rm -f "$TMPT"

# --- system-as-prompt (ORIENT-b, the third envelope) ---
if "$PY" "$VALIDATE" "$SYSTEM" >/dev/null 2>&1; then
  ok "valid system-as-prompt validates (exit 0)"
else
  bad "valid system-as-prompt should validate"
fi
# REGRESSION LOCK: a truthy non-object reached .get() and raised AttributeError — the validator
# died instead of reporting why. It must REPORT (exit 3), never crash (exit 1).
gate_test_on "$SYSTEM" "system: minimal_system as a list (REPORT, never crash)" 'o["params"]["minimal_system"]=["not","an","object"]'
gate_test_on "$SYSTEM" "system: empty for_goal (a system divorced from its goal)" 'o["params"]["for_goal"]="   "'
gate_test_on "$SYSTEM" "system: empty revision_trigger (the Eliason guard)"       'o["params"]["revision_trigger"]=""'
gate_test_on "$SYSTEM" "system: empty minimal_system.why_minimal (P1 honesty)"   'o["params"]["minimal_system"]["why_minimal"]=""'
gate_test_on "$SYSTEM" "system: wrong method const"                              'o["method"]="session.WRONG"'

# --- dod-as-prompt PROVENANCE GATE (EKO-101) — the DoD must carry the SAME anti-fabrication bar
# as the sibling handoff. Before this gate a DoD fabricated from nothing validated with exit 0. ---
DOD_INVALID="$SKILLS/ooda-loop/tests/dod-as-prompt.invalid.example.json"
# whole fixture: a confident DoD with empty recovered_from (fabricated from nothing) -> REFUSED
if "$PY" "$VALIDATE" "$DOD_INVALID" >/dev/null 2>&1; then rc=0; else rc=$?; fi
if [ "$rc" -eq 3 ]; then
  ok "fabricated DoD (confidence>0, recovered_from empty) is REFUSED (SpecError exit 3 — provenance gate fires)"
else
  bad "fabricated DoD should be refused with exit 3 (provenance gate)"
fi
# mutation-check: the valid DoD example must FAIL the moment provenance is removed, and the gate must
# distinguish good from bad (a guard that passes with AND without the defect proves nothing).
gate_test_on "$DOD" "dod: recovered_from empty while confidence>0 (anti-fabrication)" 'o["params"]["recovered_from"]=[]'
gate_test_on "$DOD" "dod: confidence below threshold without inconclusive.flag"        'o["params"]["confidence"]=0.4'
gate_test_on "$DOD" "dod: missing confidence required key"                             'del o["params"]["confidence"]'
gate_test_on "$DOD" "dod: missing recovered_from required key"                         'del o["params"]["recovered_from"]'
gate_test_on "$DOD" "dod: missing inconclusive required key"                           'del o["params"]["inconclusive"]'
gate_test_on "$DOD" "dod: inconclusive.flag as string (fail-OPEN guard)"               'o["params"]["inconclusive"]["flag"]="false"'
# eko-backlog#364: citations that were never read (read:false only) are refused like no citation at all;
# the SAME envelope deferred with inconclusive.flag=true is the honest way out and must validate.
gate_test "only read:false citations while confidence>0"      'o["params"]["recovered_from"]=[{"source":"tests","read":False,"ref":"absent"}]'
gate_test_on "$DOD" "dod: only read:false citations while confidence>0" 'o["params"]["recovered_from"]=[{"source":"ticket","read":False,"ref":"absent"}]'
gate_test "read as string \"true\" is not a read (fail-CLOSED)" 'o["params"]["recovered_from"]=[{"source":"tests","read":"true","ref":"x"}]'
gate_test "non-object recovered_from entry (REPORT, never crash)" 'o["params"]["recovered_from"]=["tests"]'
gate_test "recovered_from entry without read key"                'o["params"]["recovered_from"]=[{"source":"tests","ref":"x"}]'
TMPR="$(mktemp)"
"$PY" - "$HANDOFF" "$TMPR" <<'PY'
import json, sys
o = json.load(open(sys.argv[1])); p = o["params"]
p["recovered_from"] = [{"source": "tests", "read": False, "ref": "absent"}]
p["inconclusive"] = {"flag": True, "reasons": ["no_source_read"]}
json.dump(o, open(sys.argv[2], "w"))
PY
if "$PY" "$VALIDATE" "$TMPR" >/dev/null 2>&1; then
  ok "read:false-only recovery WITH inconclusive.flag=true DEFERS (validates)"
else
  bad "read:false-only recovery with inconclusive.flag=true should validate (DEFER)"
fi
rm -f "$TMPR"
TMPR2="$(mktemp)"
"$PY" - "$DOD" "$TMPR2" <<'PY'
import json, sys
o = json.load(open(sys.argv[1])); p = o["params"]
p["recovered_from"] = [{"source": "ticket", "read": False, "ref": "absent"}]
p["inconclusive"] = {"flag": True, "reasons": ["no_source_read"]}
json.dump(o, open(sys.argv[2], "w"))
PY
if "$PY" "$VALIDATE" "$TMPR2" --type dod >/dev/null 2>&1; then
  ok "dod: read:false-only WITH inconclusive.flag=true DEFERS (validates)"
else
  bad "dod: read:false-only with inconclusive.flag=true should validate (DEFER)"
fi
rm -f "$TMPR2"
# positive control: the SAME example WITH provenance must still PASS (gate is not trivially always-refuse)
if "$PY" "$VALIDATE" "$DOD" >/dev/null 2>&1; then
  ok "dod: valid example WITH provenance still validates (gate not trivially always-refuse)"
else
  bad "dod: valid example with provenance should still validate"
fi
gate_test_on "$DOD" "dod: empty for_goal without inconclusive.flag"                    'o["params"]["for_goal"]="  "'
# DEFER waiver: empty for_goal WITH inconclusive.flag=true is valid (mirrors the handoff).
TMPD="$(mktemp)"
"$PY" - "$DOD" "$TMPD" <<'PY'
import json, sys
o = json.load(open(sys.argv[1])); o["params"]["for_goal"] = ""
o["params"]["inconclusive"] = {"flag": True, "reasons": ["no_goal_anchor"]}
json.dump(o, open(sys.argv[2], "w"))
PY
if "$PY" "$VALIDATE" "$TMPD" --type dod >/dev/null 2>&1; then
  ok "dod: empty for_goal WITH inconclusive.flag=true DEFERS (waiver honored)"
else
  bad "dod: empty for_goal with inconclusive.flag=true should validate (DEFER waiver)"
fi
rm -f "$TMPD"
# The renderer must emit the provenance fields the gate now requires (its self-gate would refuse otherwise).
RENDER="$SKILLS/ooda-loop/bin/render_dod_as_prompt.py"
if "$PY" "$RENDER" --spec "$DOD" --for-goal "regression goal" >/dev/null 2>&1; then
  ok "render_dod_as_prompt.py output passes the provenance gate"
else
  bad "render_dod_as_prompt.py output is refused by the provenance gate"
fi

echo "-- $pass passed, $fail failed --"
[ "$fail" -eq 0 ]
