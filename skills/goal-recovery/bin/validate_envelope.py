#!/usr/bin/env python3
"""validate_envelope.py — deterministic validator + idempotency digest for the goal-loop
typed envelopes (handoff-as-prompt / dod-as-prompt / system-as-prompt).

Single responsibility: gate the SHAPE of the envelope (the deterministic half of the hybrid).
The CONTENT (what goal was recovered, what leaves the DoD has) is the LLM's probabilistic job and
is NOT judged here. Stdlib only — no jsonschema dependency (portable, AAIF cross-vendor).

Exit codes:
  0  valid
  2  unreadable   (bad path / bad JSON)
  3  SpecError    (a required key is absent, a range is violated, or a gate is broken -> refused)

Usage:
  validate_envelope.py <file.json> [--type handoff|dod|system|auto] [--conf-inconclusive 0.60]
  validate_envelope.py <file.json> --digest [--type handoff|dod|system|auto]

The --digest mode prints a canonical sha256 over the DETERMINISTIC envelope: every `confidence`
float (at any depth), the optional `evaluation` block, and the volatile leaf VALUES of a DoD's
measurement_spec (and a system's why_minimal prose) are stripped first. So two runs over the same
session-state that differ ONLY in the
probabilistic `confidence` produce the SAME digest — that is the precise idempotency claim
("same state -> same validated envelope, modulo the confidence float"). Deterministic content in;
deterministic digest out.
"""
import argparse
import copy
import hashlib
import json
import sys

DEFAULT_CONF_INCONCLUSIVE = 0.60


def die(code, msg):
    sys.stderr.write(msg.rstrip("\n") + "\n")
    sys.exit(code)


def load(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        die(2, f"[unreadable] no such file: {path}")
    except json.JSONDecodeError as exc:
        die(2, f"[unreadable] invalid JSON in {path}: {exc}")


def detect_type(obj):
    if not isinstance(obj, dict):
        return None
    data = obj.get("data")
    t = data.get("type") if isinstance(data, dict) else None
    if t in ("handoff-as-prompt", "dod-as-prompt", "system-as-prompt"):
        return {"handoff-as-prompt": "handoff", "dod-as-prompt": "dod", "system-as-prompt": "system"}[t]
    m = obj.get("method")
    if m == "session.goal_recovery":
        return "handoff"
    if m == "session.dod_derivation":
        return "dod"
    if m == "session.system_derivation":
        return "system"
    return None


def require(obj, keys, where, errs):
    """every key in `keys` must be present in dict obj (present, even if empty array)."""
    if not isinstance(obj, dict):
        errs.append(f"{where}: expected object, got {type(obj).__name__}")
        return
    for k in keys:
        if k not in obj:
            errs.append(f"{where}: missing required key '{k}'")


def in_unit(obj, key, where, errs):
    """key, if present, must be a number in [0,1]."""
    if key in obj:
        v = obj[key]
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not (0.0 <= v <= 1.0):
            errs.append(f"{where}.{key}: must be a number in [0,1], got {v!r}")


def const_eq(obj, key, expected, where, errs):
    """key, if present, must equal `expected` exactly (a schema `const`). Absence is caught by require()."""
    if isinstance(obj, dict) and key in obj and obj.get(key) != expected:
        errs.append(f"{where}.{key}: must be {expected!r}, got {obj.get(key)!r}")


def is_list(obj, key, where, errs):
    """key, if present, must be a list (fail-closed on a scalar/dict where a list is required)."""
    if isinstance(obj, dict) and key in obj and not isinstance(obj.get(key), list):
        errs.append(f"{where}.{key}: must be a list, got {type(obj.get(key)).__name__}")


# canonical const values per envelope kind (the typed-contract identity)
_KIND_CONSTS = {
    "handoff": {"method": "session.goal_recovery", "data.type": "handoff-as-prompt"},
    "dod":     {"method": "session.dod_derivation", "data.type": "dod-as-prompt"},
    "system":  {"method": "session.system_derivation", "data.type": "system-as-prompt"},
}


def check_identity_consts(obj, kind, where, errs):
    """Enforce the const contract identity: jsonrpc==2.0, method + data.type match the kind.
    Without this, an envelope with a wrong method/jsonrpc but a right data.type slips through."""
    const_eq(obj, "jsonrpc", "2.0", where, errs)
    const_eq(obj, "method", _KIND_CONSTS[kind]["method"], where, errs)
    data = obj.get("data") if isinstance(obj, dict) else None
    const_eq(data, "type", _KIND_CONSTS[kind]["data.type"], f"{where}.data", errs)


def validate_handoff(obj, conf_thresh):
    errs = []
    require(obj, ["jsonrpc", "method", "params", "data"], "handoff", errs)
    check_identity_consts(obj, "handoff", "handoff", errs)   # jsonrpc/method/data.type const contract
    p = obj.get("params")
    if not isinstance(p, dict):
        errs.append("handoff.params: expected object")
        return errs
    require(p, ["goal", "motivations", "DoR", "context", "scope", "objectives",
               "confidence", "hypotheses", "inconclusive", "recovered_from", "guardrails", "refs"],
            "handoff.params", errs)
    in_unit(p, "confidence", "handoff.params", errs)
    is_list(p, "recovered_from", "handoff.params", errs)

    inconc = p.get("inconclusive") or {}
    require(inconc, ["flag", "reasons"], "handoff.params.inconclusive", errs)
    flag = False  # fail-CLOSED: a non-object `inconclusive` is already reported by require(),
    # and leaving flag False keeps the goal gate STRICT rather than silently waiving it.
    if isinstance(inconc, dict):  # guard the deref — see the note in validate_system
        # flag MUST be a real boolean: bool("false") is True (any non-empty string is truthy), so a
        # string flag would fail-OPEN the gate. Reject non-bool, and never coerce a non-bool to a value.
        flag_raw = inconc.get("flag", False)
        if "flag" in inconc and not isinstance(flag_raw, bool):
            errs.append(f'handoff.params.inconclusive.flag: must be a boolean, got {flag_raw!r} '
                        f'(a truthy string like "false" would fail-OPEN the low-confidence gate)')
        flag = flag_raw if isinstance(flag_raw, bool) else False
        is_list(inconc, "reasons", "handoff.params.inconclusive", errs)

    scope = p.get("scope") or {}
    require(scope, ["in", "out"], "handoff.params.scope", errs)
    is_list(scope, "in", "handoff.params.scope", errs)
    is_list(scope, "out", "handoff.params.scope", errs)

    objectives = p.get("objectives") or {}
    require(objectives, ["originating", "primary", "secondary", "auxiliary"], "handoff.params.objectives", errs)

    # --- the gate rules (SpecError conditions) ---
    goal = p.get("goal", "")
    if isinstance(goal, str) and goal.strip() == "" and not flag:
        errs.append("handoff.params: empty goal requires inconclusive.flag=true (a no-goal recovery must DEFER)")

    conf = p.get("confidence")
    rec = p.get("recovered_from")
    if isinstance(conf, (int, float)) and not isinstance(conf, bool) and conf > 0:
        if isinstance(rec, list) and len(rec) == 0:
            errs.append("handoff.params: recovered_from is empty while confidence>0 (a confident recovery must cite its sources — anti-theater grounding)")
        # eko-backlog#364: citing only sources that were probed-but-absent (read:false) is the same theater
        # as citing none. A confident, non-deferred handoff must have READ at least one source.
        if isinstance(rec, list) and len(rec) > 0 and not flag and not any(isinstance(r, dict) and r.get("read") is True for r in rec):
            errs.append("handoff.params: every recovered_from entry has read!=true while confidence>0 (a confident recovery must cite at least one source it actually read; set inconclusive.flag=true to DEFER instead)")
        # Asymmetry on purpose: an EMPTY list is refused even when deferred (nothing was even probed),
        # while unread-only citations may DEFER (the sources were probed and found absent).

    if isinstance(conf, (int, float)) and not isinstance(conf, bool) and conf < conf_thresh and not flag:
        errs.append(f"handoff.params: confidence {conf} < conf_inconclusive {conf_thresh} requires inconclusive.flag=true (never drive a loop on a low-confidence goal)")

    # the chosen goal IS the top-ranked hypothesis (enforces the schema/SKILL invariant, not just prose)
    hyps = p.get("hypotheses") or []
    if isinstance(goal, str) and goal.strip() != "" and not flag and isinstance(hyps, list) and len(hyps) > 0 and isinstance(hyps[0], dict):
        top_goal = hyps[0].get("goal")
        if isinstance(top_goal, str) and top_goal.strip() != "" and top_goal.strip() != goal.strip():
            errs.append("handoff.params: goal must equal hypotheses[0].goal (the chosen goal IS the top-ranked hypothesis) unless inconclusive.flag=true")

    # ranked hypotheses' confidences
    for i, h in enumerate(p.get("hypotheses") or []):
        if isinstance(h, dict):
            require(h, ["goal", "confidence"], f"handoff.params.hypotheses[{i}]", errs)
            in_unit(h, "confidence", f"handoff.params.hypotheses[{i}]", errs)
    return errs


def validate_dod(obj, conf_thresh=DEFAULT_CONF_INCONCLUSIVE):
    errs = []
    require(obj, ["jsonrpc", "method", "params", "data"], "dod", errs)
    check_identity_consts(obj, "dod", "dod", errs)   # jsonrpc/method/data.type const contract
    p = obj.get("params")
    if not isinstance(p, dict):
        errs.append("dod.params: expected object")
        return errs
    # `confidence`, `recovered_from`, `inconclusive` MIRROR the handoff provenance gate: without them a
    # DoD fabricated from nothing validated with exit 0 (no anti-fabrication bar). They are REQUIRED here
    # for the same reason they are on the handoff — a DoD is derived FROM a recovered goal + read sources,
    # and a confident derivation that cites no source is theater.
    require(p, ["for_goal", "context_lock", "measurement_spec", "acceptance", "kpis", "termination_predicate",
               "confidence", "recovered_from", "inconclusive"],
            "dod.params", errs)
    in_unit(p, "confidence", "dod.params", errs)
    is_list(p, "recovered_from", "dod.params", errs)

    inconc = p.get("inconclusive") or {}
    require(inconc, ["flag", "reasons"], "dod.params.inconclusive", errs)
    flag = False  # fail-CLOSED: a non-object `inconclusive` is already reported by require(), and leaving
    # flag False keeps the derivation gate STRICT rather than silently waiving it (same idiom as handoff).
    if isinstance(inconc, dict):
        # flag MUST be a real boolean: bool("false") is True (any non-empty string is truthy), so a string
        # flag would fail-OPEN the gate. Reject non-bool, never coerce a non-bool to a value.
        flag_raw = inconc.get("flag", False)
        if "flag" in inconc and not isinstance(flag_raw, bool):
            errs.append(f'dod.params.inconclusive.flag: must be a boolean, got {flag_raw!r} '
                        f'(a truthy string like "false" would fail-OPEN the low-confidence gate)')
        flag = flag_raw if isinstance(flag_raw, bool) else False
        is_list(inconc, "reasons", "dod.params.inconclusive", errs)

    # --- the provenance gate rules (SpecError conditions), mirrored from validate_handoff ---
    conf = p.get("confidence")
    rec = p.get("recovered_from")
    if isinstance(conf, (int, float)) and not isinstance(conf, bool) and conf > 0:
        if isinstance(rec, list) and len(rec) == 0:
            errs.append("dod.params: recovered_from is empty while confidence>0 (a confident DoD must cite the sources it was derived from — anti-theater grounding; a DoD fabricated from nothing is refused)")
        # eko-backlog#364: citing only sources that were probed-but-absent (read:false) is the same theater
        # as citing none. A confident, non-deferred dod must have READ at least one source.
        if isinstance(rec, list) and len(rec) > 0 and not flag and not any(isinstance(r, dict) and r.get("read") is True for r in rec):
            errs.append("dod.params: every recovered_from entry has read!=true while confidence>0 (a confident DoD must cite at least one source it actually read; set inconclusive.flag=true to DEFER instead)")
        # Asymmetry on purpose: an EMPTY list is refused even when deferred (nothing was even probed),
        # while unread-only citations may DEFER (the sources were probed and found absent).

    if isinstance(conf, (int, float)) and not isinstance(conf, bool) and conf < conf_thresh and not flag:
        errs.append(f"dod.params: confidence {conf} < conf_inconclusive {conf_thresh} requires inconclusive.flag=true (never drive a loop on a low-confidence DoD)")

    for_goal = p.get("for_goal", "")
    # Empty for_goal is a SpecError UNLESS inconclusive.flag=true (DEFER to HITL), same as the handoff.
    if isinstance(for_goal, str) and for_goal.strip() == "" and not flag:
        errs.append("dod.params.for_goal: must be non-empty (a DoD divorced from its goal is a SpecError; an empty for_goal requires inconclusive.flag=true to DEFER)")

    tp = p.get("termination_predicate", "")
    if isinstance(tp, str) and tp.strip() == "":
        errs.append("dod.params.termination_predicate: must be non-empty (it is the driver's --condition)")

    cl = p.get("context_lock") or {}
    require(cl, ["context", "purpose", "stakeholder", "targets"], "dod.params.context_lock", errs)

    spec = p.get("measurement_spec") or {}
    require(spec, ["meta", "nodes"], "dod.params.measurement_spec", errs)
    if isinstance(spec, dict):  # guard the deref — see the note in validate_system
        meta = spec.get("meta") or {}
        if "context_lock" not in meta:
            errs.append("dod.params.measurement_spec.meta: missing context_lock (Prisma Step-0 hard gate — deeper validation is delegated to aggregate_spec.py)")
        if "construct" not in meta:
            errs.append("dod.params.measurement_spec.meta: missing construct")
        nodes = spec.get("nodes")
        if isinstance(nodes, list) and len(nodes) == 0:
            errs.append("dod.params.measurement_spec.nodes: must have >=1 node")

    ev = p.get("evaluation")
    if isinstance(ev, dict):
        require(ev, ["score", "band", "inconclusive"], "dod.params.evaluation", errs)  # match schema: evaluation, when present, is complete
        in_unit(ev, "score", "dod.params.evaluation", errs)
        in_unit(ev, "aggregate_confidence", "dod.params.evaluation", errs)
        if ev.get("band") not in (None, "HIGH", "MEDIUM", "LOW"):
            errs.append(f"dod.params.evaluation.band: must be HIGH|MEDIUM|LOW, got {ev.get('band')!r}")
    return errs


def validate_system(obj):
    """system-as-prompt — the MINIMAL RECURRING SYSTEM (the vehicle) that conducts to a goal.
    Law: knowledge-vault rules/derive-system-from-goal.md [C22] ("meta sem sistema e intencao sem acao");
    engine: skills/derive-system-from-goal (Hodos); position: ooda-loop ORIENT-b."""
    errs = []
    require(obj, ["jsonrpc", "method", "params", "data"], "system", errs)
    if errs:
        return errs
    check_identity_consts(obj, "system", "system", errs)

    p = obj.get("params")
    if not isinstance(p, dict):
        errs.append("system.params: expected object")
        return errs
    require(p, ["for_goal", "context_lock", "minimal_system", "adherence_signal", "revision_trigger"],
            "system.params", errs)

    for_goal = p.get("for_goal", "")
    if isinstance(for_goal, str) and for_goal.strip() == "":
        errs.append("system.params.for_goal: must be non-empty (a system divorced from its goal is not a "
                    "vehicle, it is a sequence of actions — the exact failure the law names)")

    cl = p.get("context_lock") or {}
    require(cl, ["context", "purpose", "stakeholder", "targets"], "system.params.context_lock", errs)

    ms = p.get("minimal_system") or {}
    require(ms, ["trigger", "action", "why_minimal", "cadence"], "system.params.minimal_system", errs)
    # require() REPORTS a non-object but cannot stop the caller; guard before dereferencing,
    # else a truthy non-object (list/str) raises AttributeError and the validator dies instead
    # of reporting why. Same idiom as the `evaluation` block in validate_dod.
    if isinstance(ms, dict):
        for key, why in (
            ("trigger", "the IF half of the implementation intention (Gollwitzer & Sheeran 2006)"),
            ("action", "the THEN half — the single minimal recurring step (P1)"),
            ("why_minimal", "the P1 honesty gate — an unfalsifiable 'it is small' is theater (anti-theater R2)"),
            ("cadence", "P2 — consistency over intensity, relative to the trigger"),
        ):
            v = ms.get(key, "")
            if isinstance(v, str) and v.strip() == "":
                errs.append(f"system.params.minimal_system.{key}: must be non-empty ({why})")

    sig = p.get("adherence_signal", "")
    if isinstance(sig, str) and sig.strip() == "":
        errs.append("system.params.adherence_signal: must be non-empty (P3 — Metron-admissible: "
                    "'does the mechanism still FIRE and does firing still MOVE the goal?')")

    rev = p.get("revision_trigger", "")
    if isinstance(rev, str) and rev.strip() == "":
        errs.append("system.params.revision_trigger: must be non-empty (REV — without it, 'track the system' "
                    "degenerates into driving a broken vehicle diligently; the Eliason guard)")

    return errs


def _strip_volatile(node, kind):
    """recursively remove the probabilistic degrees of freedom so the digest is over the
    DETERMINISTIC envelope only."""
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if k == "confidence":            # the one probabilistic float, at any depth
                continue
            if kind == "dod" and k == "evaluation":  # progress score — not part of the DoD DEFINITION
                continue
            if kind == "dod" and k in ("value", "raw", "aggregate_confidence"):  # DoD leaf VALUES change as work progresses
                continue
            if kind == "system" and k in ("why_minimal", "consumed_as"):  # prose justification + a wiring note:
                continue                     # both restate-able without changing the SYSTEM DEFINITION
            out[k] = _strip_volatile(v, kind)
        # order-invariance: hypotheses are RANKED by (now-stripped) confidence — a cross-run confidence
        # shift that re-orders them must NOT change the digest. Canonicalize their order for the digest only.
        if isinstance(out.get("hypotheses"), list):
            out["hypotheses"] = sorted(out["hypotheses"], key=lambda x: json.dumps(x, sort_keys=True))
        return out
    if isinstance(node, list):
        return [_strip_volatile(x, kind) for x in node]
    return node


def canonical_digest(obj, kind):
    stripped = _strip_volatile(copy.deepcopy(obj), kind)
    canon = json.dumps(stripped, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def main():
    ap = argparse.ArgumentParser(description="validate a handoff-as-prompt / dod-as-prompt / system-as-prompt envelope")
    ap.add_argument("file")
    ap.add_argument("--type", choices=["handoff", "dod", "system", "auto"], default="auto")
    ap.add_argument("--conf-inconclusive", type=float, default=DEFAULT_CONF_INCONCLUSIVE)
    ap.add_argument("--digest", action="store_true", help="print the canonical idempotency digest and exit")
    args = ap.parse_args()

    obj = load(args.file)
    kind = args.type if args.type != "auto" else detect_type(obj)
    if kind is None:
        die(3, "[SpecError] cannot detect envelope type (data.type must be handoff-as-prompt|dod-as-prompt|system-as-prompt, "
               "or method must be session.goal_recovery|session.dod_derivation|session.system_derivation)")

    if args.digest:
        print(canonical_digest(obj, kind))
        sys.exit(0)

    if kind == "handoff":
        errs = validate_handoff(obj, args.conf_inconclusive)
    elif kind == "dod":
        errs = validate_dod(obj, args.conf_inconclusive)
    else:
        errs = validate_system(obj)
    if errs:
        die(3, "[SpecError] " + f"{kind} envelope refused ({len(errs)}):\n  - " + "\n  - ".join(errs))
    print(f"[ok] {kind} envelope valid: {args.file}")
    sys.exit(0)


if __name__ == "__main__":
    main()
