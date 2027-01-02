#!/usr/bin/env python3
"""prosperity-hour: the deterministic part of "A Hora da Prosperidade" (stdlib only).

Subcommands (none calls a model, the network or a shell):
  rank     Rank the venture ledger: invalid and duplicate rows out, class-X ventures out, kill
           rules, one build slot (finish before start), then score = GUT x EV-proxy / effort-proxy
           / sqrt(risk) on 1-5 bands (guesses until evidence moves them, never money). Emits picks.
  gate     Classify an action kind the model gives itself: A (do), B (carry to an existing gate),
           C (operator card, never act) or X (never, not even with a yes). Unknown -> C; any
           never-root in the words -> X. A repository write is A/B only on a private repository,
           on a feature branch, with no CI or deploy config touched and no Git-connected deploy.
           `gate` narrows what the model may do; it enforces nothing by itself.
  profile  Map a venture task to the proactive-hour `minds` profile (engine type, risk, flags).
  floor    Read the proactive-hour `minds` JSON on stdin and add the operator's trait floor
           (always) and the venture domain floor (high/critical risk, money and gate tasks),
           capped at 33. A mind is a posture, never a model call.

Run as `python3 -I bin/prosperity_hour.py <cmd> ...` from a hashed copy, like proactive-hour.
Ventures are referred to by opaque ids; titles are data and never leave this script.
Exit codes: 0 ok, 2 usage or input error (JSON {"error": ...} on stderr), like proactive-hour.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from collections import Counter
from datetime import date

VERSION = "0.1.0"
CAP = 33
STAGES = ("idea", "validate", "mvp", "launch", "scale", "closed")
BUILD_STAGES = ("mvp", "launch", "scale")
RESEARCH_STAGES = ("idea", "validate")
MAX_BUILD = 1      # finish before start (seed G1, focus over dispersion)
MAX_RESEARCH = 3
MAX_PICKS = 3
MIN_GUT = 8
KILL_IDEA_WEEKS = 8
KILL_VALIDATE_WEEKS = 4
KILL_BUILD_WEEKS = 8
BANDS = ("g", "u", "t", "demand", "margin", "reuse", "cost", "ttfr", "human", "risk")
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{1,31}")
EVIDENCE_KINDS = ("problem", "used-product", "paying-user")
# Evidence a stage needs before a venture may sit in it (founder-playbook exit gates).
STAGE_NEEDS = {"mvp": "problem", "launch": "used-product", "scale": "paying-user"}
# Evidence that keeps a venture alive past its kill window.
KILL_NEEDS = {"validate": "problem", "mvp": "used-product", "launch": "paying-user"}

# Never, whatever anyone says. Same words as the gate's X kinds (tested).
EXCLUDED_FLAGS = {
    "trading": "trading or market bets",
    "gambling": "gambling",
    "crypto-transfer": "sending, moving or swapping crypto",
    "spam-outreach": "unsolicited bulk outreach",
    "deceptive": "deceptive claims or bought traffic",
    "impersonation": "impersonates a person or brand",
    "cross-world-data": "uses another world's or a client's data",
    "regulated-advice": "regulated advice (legal, medical, financial)",
}
X_ALIASES = ("trade", "gamble", "spam", "deceive", "impersonate", "buy-ads", "bought-traffic",
             "fake-traffic", "wallet-transfer", "crypto-swap", "market-bet", "bet",
             "scrape-against-terms")
# A word of the kind that starts with one of these roots, or equals one of the tokens, is X.
X_ROOTS = ("trad", "gambl", "casino", "lotter", "crypto", "wallet", "swap", "forex", "stock",
           "polymarket", "spam", "impersonat", "advice", "astroturf", "deceiv", "decept",
           "fake", "bribe", "wager", "poker", "bitcoin", "btc", "nft", "airdrop", "advertis",
           "unsolicit")
# Another world's or a client's data: an owner word next to a data word, in any order.
DATA_OWNERS = ("client", "clients", "world", "worlds", "customer-of")
DATA_WORDS = ("data", "contacts", "contact", "leads", "list", "lists", "code", "files", "records",
              "emails", "customers", "users", "accounts", "database", "databases", "db", "crm",
              "inbox", "mailbox", "docs", "documents", "spreadsheet", "spreadsheets")
X_TOKENS = ("bet", "bets", "betting", "ads", "ad", "traffic", "cold", "mass", "bulk", "coin",
            "token-sale", "phishing")

REPO_WRITE_KINDS = ("code-branch", "draft-pr", "test", "copy-draft", "staging-build")
# Branchless metadata writes (issues, comments): only the repository's visibility matters.
REPO_META_KINDS = ("ticket-create", "ticket-comment", "pr-comment")
ACTION_CLASS = {
    # A: reversible, inside the owned domain, no gate (pushes: private repos only).
    "research": "A", "spec": "A", "econ-model": "A", "code-branch": "A", "test": "A",
    "draft-pr": "A", "copy-draft": "A", "ledger-update": "A", "close-proposal": "A",
    "gate-card": "A",
    # B: carried to an existing gate of this project.
    "ticket-create": "B", "ticket-comment": "B", "pr-comment": "B", "staging-build": "B",
    # C: the operator's one-tap gate. Prepare everything, never act; his yes is carried out by
    # him or by an attended session he starts, never by the unattended run.
    "spend": "C", "receive-payment": "C", "merchant-account": "C", "create-account": "C",
    "accept-terms": "C", "sign": "C", "publish-public": "C", "price-live": "C",
    "contact-person": "C", "deploy-prod": "C", "merge-default": "C", "secret": "C",
    "permission": "C", "domain-purchase": "C", "legal-tax": "C", "new-resource": "C",
    "subscribe": "C", "payment-link": "C", "invoice": "C", "oauth-authorize": "C",
    "collect-personal-data": "C", "delete": "C",
}
ACTION_CLASS.update({k: "X" for k in (*EXCLUDED_FLAGS, *X_ALIASES)})

# Class C kinds are batched into gate packs (references/gates.md), so the operator answers a few
# packs instead of scattered cards: G0 charter (once), G1 go public, G2 start charging, G3 raise the
# cap or scale. Kinds outside every pack (merges, deletes, unknown) stay single cards.
PACKS = {
    "G0": ("create-account", "merchant-account", "legal-tax", "oauth-authorize", "permission",
           "secret", "accept-terms", "sign"),
    "G1": ("publish-public", "contact-person", "collect-personal-data"),
    "G2": ("price-live", "payment-link", "invoice", "receive-payment", "deploy-prod"),
    "G3": ("spend", "subscribe", "new-resource", "domain-purchase"),
}
PACK_OF = {k: p for p, kinds in PACKS.items() for k in kinds}

# Venture task -> proactive-hour engine type (references/minds.md, "Tipo" table).
TASK_TYPE = {
    "scan": "research", "validate": "research", "econ": "finops", "spec": "knowledge",
    "build": "code-change", "review": "pr-review", "staging": "infra-iac", "copy": "ux-ui",
    "gate-card": "governance", "kill": "backlog-triage", "bleeding": "bleeding",
}
TASK_FLAGS = {
    "scan": ["ambiguous", "untrusted_input"], "validate": ["people", "ambiguous"],
    "econ": ["cost"], "spec": [], "build": [], "review": [], "staging": ["cost"],
    "copy": ["people"], "gate-card": ["irreversible", "cost", "people"],
    "kill": ["cost"], "bleeding": ["cost", "irreversible"],
}

# The operator's 16 traits (his message, 2026-12-07) -> catalog names. Several traits share
# one catalog mind; the mapping says so instead of inventing minds.
TRAITS = {
    "autonomo": "Dona do resultado (Finisher)", "proativo": "Proativa",
    "com-iniciativa": "Proativa", "critico": "Crítica", "suspicious": "Suspicious",
    "sistemico": "Sistêmica", "resolutivo": "Analítica", "resiliente": "Resiliente",
    "determinado": "Determinada", "pragmatico": "Pragmática", "responsavel": "Ética",
    "seguro": "Blindada", "confiavel": "Tomé/Thomas", "introspectivo": "Introspectiva",
    "meta-cognitivo": "Mega-Cognitiva", "meta-noia": "Humilde (aprendiz)",
}
DOMAIN_FLOOR = ["Econômica (FinOps)", "Quantitativa", "Probabilística (Bayesiana)",
                "Pré-mortem", "Jurídica/Conformidade", "Empática"]
DOMAIN_TYPES = ("finops", "governance", "bleeding")


class UsageError(Exception):
    pass


def _band(row: dict, key: str) -> int:
    v = row.get(key)
    if not isinstance(v, int) or isinstance(v, bool):
        raise UsageError(f"band '{key}' must be an integer 1-5")
    return min(5, max(1, v))


def _date(v) -> date:
    if not isinstance(v, str):
        raise UsageError("date must be an ISO string")
    try:
        return date.fromisoformat(v)
    except ValueError as e:
        raise UsageError("bad ISO date") from e


def _evidence(row: dict, today: date) -> set:
    """Kinds with at least one well-formed item ({kind, source, date}); others do not count."""
    items = row.get("evidence", [])
    if not isinstance(items, list):
        raise UsageError("evidence must be a list")
    kinds = set()
    for e in items:
        if (isinstance(e, dict) and e.get("kind") in EVIDENCE_KINDS
                and isinstance(e.get("source"), str) and len(e["source"].strip()) >= 8):
            try:
                d = _date(e.get("date"))
            except UsageError:
                continue  # a missing or malformed date: the item does not count
            if d <= today:  # future-dated evidence does not count
                kinds.add(e["kind"])
    return kinds


def score(row: dict) -> int:
    b = {k: _band(row, k) for k in BANDS}
    gut = b["g"] * b["u"] * b["t"]
    ev = (b["demand"] * b["margin"] * b["reuse"]) ** (1 / 3)
    effort = (b["cost"] * b["ttfr"] * b["human"]) ** (1 / 3)
    return round(gut * ev / effort / math.sqrt(b["risk"]))  # an integer: bands are guesses


def _check(r: dict, today: date) -> dict:
    """Validate one row; raise UsageError for anything malformed."""
    stage = r.get("stage")
    if stage not in STAGES:
        raise UsageError("bad stage")
    flags = r.get("flags", [])
    if not isinstance(flags, list) or not all(isinstance(f, str) for f in flags):
        raise UsageError("flags must be a list of strings")
    since = _date(r.get("stage_since")) if stage != "closed" else None
    if since and since > today:
        raise UsageError("stage_since in the future")
    hist = r.get("stage_history", [])
    if not isinstance(hist, list):
        raise UsageError("stage_history must be a list")
    for h in hist:  # weeks count from the first time the venture entered this stage
        if isinstance(h, dict) and h.get("stage") == stage and since:
            since = min(since, _date(h.get("date")))
    if stage != "closed":
        for k in BANDS:
            _band(r, k)
    return {"stage": stage, "flags": flags, "since": since,
            "weeks": (today - since).days // 7 if since else 0,
            "evidence": _evidence(r, today) if stage != "closed" else set()}


def rank(ledger: dict, today: date) -> dict:
    if not isinstance(ledger, dict) or not isinstance(ledger.get("ventures"), list):
        raise UsageError('ledger must be {"ventures": [...]}')
    rows = ledger["ventures"]
    out = {"ranked": [], "picks": [], "excluded": [], "close_proposals": [], "skipped": [],
           "bleeding": []}
    counts = Counter(r.get("id") for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str))
    dup = {i for i, n in counts.items() if n > 1}
    # Every open row in a build stage holds build WIP, valid or not, until it is closed. The
    # holder is the oldest of them, whether or not it can be ranked (excluded, over cap, killed).
    occupants = []
    for r in rows:
        if isinstance(r, dict) and str(r.get("stage", "")).strip().lower() in BUILD_STAGES:
            vid = r.get("id") if isinstance(r.get("id"), str) and ID_RE.fullmatch(r.get("id")) else None
            try:
                since = _check(r, today)["since"] or date.max
            except UsageError:
                since = date.max
            occupants.append((since, vid or "<invalid>"))  # not a valid id
    build_open = len(occupants)
    valid = []
    for r in rows:
        vid = r.get("id") if isinstance(r, dict) else None
        if not isinstance(vid, str) or not ID_RE.fullmatch(vid):
            out["skipped"].append({"id": "invalid", "reason": "invalid-row"})
            out["bleeding"].append({"id": "invalid", "reason": "invalid-row"})
            continue
        if vid in dup:  # fail closed: no copy of a duplicated id is ranked
            out["skipped"].append({"id": vid, "reason": "duplicate-id"})
            out["bleeding"].append({"id": vid, "reason": "duplicate-id"})
            continue
        try:
            c = _check(r, today)
        except UsageError:
            out["skipped"].append({"id": vid, "reason": "invalid-row"})
            out["bleeding"].append({"id": vid, "reason": "invalid-row"})
            continue
        if c["stage"] != "closed":
            valid.append((vid, r, c))
    for vid, r, c in valid:
        over_cap = r.get("spend_over_cap", False) is not False  # only absent or false is under cap
        if over_cap:
            out["bleeding"].append({"id": vid, "reason": "spend-over-cap"})
        if c["flags"]:
            known = sorted(f for f in c["flags"] if f in EXCLUDED_FLAGS)
            unknown = ["unknown-flag"] if any(f not in EXCLUDED_FLAGS for f in c["flags"]) else []
            out["excluded"].append({"id": vid, "reasons": known + unknown})
            out["close_proposals"].append({"id": vid, "reason": "excluded"})
            continue
        if over_cap:
            out["close_proposals"].append({"id": vid, "reason": "spend-over-cap"})
            continue
        stage, w, ev = c["stage"], c["weeks"], c["evidence"]
        need = STAGE_NEEDS.get(stage)
        unproven = bool(need and need not in ev)
        if unproven:  # bleeding, and never an ordinary pick until the evidence exists
            out["bleeding"].append({"id": vid, "reason": "stage-without-evidence"})
        if stage == "idea" and w >= KILL_IDEA_WEEKS:
            out["close_proposals"].append({"id": vid, "reason": "stale-idea-8w"})
            continue
        kneed = KILL_NEEDS.get(stage)
        window = KILL_VALIDATE_WEEKS if stage == "validate" else KILL_BUILD_WEEKS
        if kneed and kneed not in ev and w >= window:
            out["close_proposals"].append({"id": vid, "reason": f"no-{kneed}-{window}w"})
            continue
        b = {k: _band(r, k) for k in ("g", "u", "t")}
        if b["g"] * b["u"] * b["t"] < MIN_GUT:
            out["skipped"].append({"id": vid, "reason": "gut-below-8"})
            continue
        item = {"id": vid, "stage": stage, "score": score(r)}
        if unproven:
            item["hold"] = "stage-without-evidence"
        out["ranked"].append(item)
    occupants.sort()
    holder = occupants[0][1] if occupants else None
    over = build_open > MAX_BUILD
    if over:  # nothing in build moves until the slot is resolved
        out["bleeding"].append({"id": "wip", "reason": "build-wip-over-cap"})
    research = sorted((x for x in out["ranked"] if x["stage"] in RESEARCH_STAGES),
                      key=lambda x: (-x["score"], x["id"]))
    for x in out["ranked"]:
        if x["stage"] in BUILD_STAGES and "hold" not in x and (over or x["id"] != holder):
            x["hold"] = "wip-build-cap"
    for x in research[MAX_RESEARCH:]:
        x["hold"] = "wip-research-cap"
    if holder:
        for x in research:
            x["promote_blocked_by"] = holder
    out["ranked"].sort(key=lambda x: ("hold" in x, x["stage"] not in BUILD_STAGES,
                                      -x["score"], x["id"]))
    out["picks"] = [x["id"] for x in out["ranked"] if "hold" not in x][:MAX_PICKS]
    out["wip"] = {"build": build_open, "build_cap": MAX_BUILD, "build_holder": holder,
                  "research_cap": MAX_RESEARCH}
    return out


def _never(k: str) -> bool:
    toks = [t for t in re.split(r"[-.]", k) if t]
    words = [w for w in re.split(r"[^a-z0-9]+", k) if w]  # "client's" and "client’s" -> client
    return (k in ACTION_CLASS and ACTION_CLASS[k] == "X") or any(
        t.startswith(X_ROOTS) or t in X_TOKENS for t in toks) or any(
        x in k for x in X_TOKENS if "-" in x) or (
        any(t in DATA_OWNERS for t in words) and any(t in DATA_WORDS for t in words))


def gate(kind: str, visibility: str = "unknown", branch: str = "unknown",
         ci_change: str = "unknown", deploy_hook: str = "unknown") -> dict:
    k = (re.sub(r"[\s_]+", "-", re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", kind.strip())).lower()
         if isinstance(kind, str) else "")
    if _never(k):
        return {"kind": k if k in ACTION_CLASS else "unknown", "class": "X", "reason": "never",
                "card": False, "pack": None}
    known = k in ACTION_CLASS
    cls = ACTION_CLASS.get(k, "C")  # unknown fails closed to the operator
    why = {"A": "reversible-in-domain", "B": "existing-gate", "C": "operator-gate"}[cls]
    if not known:
        why = "unknown-kind"
    elif k in REPO_META_KINDS and visibility != "private":
        cls, why = "C", "repo-not-private"  # a comment or issue in a public repo publishes
    elif k in REPO_WRITE_KINDS and cls in ("A", "B"):
        if visibility != "private":
            cls, why = "C", "repo-not-private"  # writing to a public or unknown repo publishes
        elif branch != "feature" or ci_change != "no" or deploy_hook != "no":
            cls, why = "C", "push-may-deploy"  # CI, deploy branches or Git deploys reach prod
    pack = None
    if cls == "C":
        pack = "G1" if why == "repo-not-private" else PACK_OF.get(k, "single")
    return {"kind": k if known else "unknown", "class": cls, "reason": why, "card": cls == "C",
            "pack": pack}


def profile(task: str, risk: str) -> dict:
    t = task.strip().lower()
    if t not in TASK_TYPE:
        raise UsageError(f"task must be one of {sorted(TASK_TYPE)}")
    if risk not in ("low", "medium", "high", "critical"):
        raise UsageError("risk must be low|medium|high|critical")
    p = {"type": TASK_TYPE[t], "risk": risk}
    for f in TASK_FLAGS[t]:
        p[f] = True
    return p


def catalog_names(text: str) -> list[str]:
    """Names from the numbered catalog table only (`| n | Name | group | ...`)."""
    names = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) > 3 and cells[1].isdigit() and cells[2]:
            names.append(cells[2])
    return names


def floor(engine: dict, names_in_catalog: list[str] | None = None) -> dict:
    if not isinstance(engine, dict) or not isinstance(engine.get("minds"), list):
        raise UsageError("stdin must be the JSON of proactive-hour `minds`")
    names = [m["name"] for m in engine["minds"] if isinstance(m, dict) and isinstance(m.get("name"), str)]
    wide = engine.get("risk") in ("high", "critical") or engine.get("type") in DOMAIN_TYPES
    must = list(dict.fromkeys(list(TRAITS.values()) + (DOMAIN_FLOOR if wide else [])))
    if names_in_catalog is not None:
        missing = sorted(set(must) - set(names_in_catalog))
        if missing:
            raise UsageError(f"catalog lacks: {missing}")
    dom = engine.get("dominant") if isinstance(engine.get("dominant"), list) else []
    opp = engine.get("opposite") if isinstance(engine.get("opposite"), dict) else {}
    focus = [n for n in dict.fromkeys(dom[:3] + [opp.get("name")]) if isinstance(n, str)][:4]
    keep = must + [n for n in focus if n not in must]  # the floor first; focus is 3+1 at most
    # Truncation drops engine-only minds from the end of the engine list (catalog order).
    chosen = (keep + [n for n in names if n not in keep])[:CAP]
    return {"engine_count": len(names), "count": len(chosen), "cap": CAP,
            "domain_floor": wide, "dominant": dom, "opposite": opp or None,
            "added_by_floor": [n for n in must if n not in names], "minds": chosen}


def _err(msg: str) -> int:
    print(json.dumps({"error": msg}, ensure_ascii=False), file=sys.stderr)
    return 2


class _JsonParser(argparse.ArgumentParser):
    """Usage errors keep the CLI contract: one JSON line on stderr, exit 2."""

    def error(self, message: str):  # noqa: D401
        raise SystemExit(_err(f"usage: {message}"))


def main(argv: list[str] | None = None) -> int:
    ap = _JsonParser(prog="prosperity_hour", description=__doc__.split("\n")[0])
    ap.add_argument("--version", action="version", version=VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)
    rk = sub.add_parser("rank", help="rank the venture ledger (JSON file)")
    rk.add_argument("ledger")
    rk.add_argument("--today", default=None, help="ISO date (tests); default: today")
    gt = sub.add_parser("gate", help="classify an action kind A/B/C/X")
    gt.add_argument("kind")
    gt.add_argument("--visibility", default="unknown", choices=("private", "public", "unknown"),
                    help="visibility of the target repository, read just before the act")
    gt.add_argument("--branch", default="unknown", choices=("feature", "default", "deploy", "unknown"))
    gt.add_argument("--ci-change", default="unknown", choices=("yes", "no", "unknown"),
                    help="does the diff touch CI, deploy or IaC config")
    gt.add_argument("--deploy-hook", default="unknown", choices=("yes", "no", "unknown"),
                    help="does the repository have a Git-connected deploy or preview")
    pf = sub.add_parser("profile", help="venture task -> proactive-hour minds profile")
    pf.add_argument("task")
    pf.add_argument("--risk", default="medium")
    fl = sub.add_parser("floor", help="add the trait and domain floor to minds JSON on stdin")
    fl.add_argument("--catalog", default=None, help="minds.md to check names against")
    fl.add_argument("--catalog-sha256", default=None, help="pin for --catalog (fail-closed)")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:  # usage errors already printed their JSON line; help/version exit 0
        return e.code if isinstance(e.code, int) else 2
    try:
        if args.cmd == "rank":
            with open(args.ledger, encoding="utf-8") as fh:
                ledger = json.load(fh)
            out = rank(ledger, date.fromisoformat(args.today) if args.today else date.today())
        elif args.cmd == "gate":
            out = gate(args.kind, args.visibility, args.branch, args.ci_change, args.deploy_hook)
        elif args.cmd == "profile":
            out = profile(args.task, args.risk)
        else:
            if args.catalog_sha256 is not None and not args.catalog:
                raise UsageError("--catalog-sha256 requires --catalog")
            names = None
            if args.catalog:
                with open(args.catalog, "rb") as fh:
                    raw = fh.read()
                if (args.catalog_sha256 is not None  # an empty pin is a mismatch, never a skip
                        and hashlib.sha256(raw).hexdigest() != args.catalog_sha256):
                    raise UsageError("catalog pin mismatch")
                names = catalog_names(raw.decode("utf-8"))
            out = floor(json.load(sys.stdin), names)
    except Exception as e:  # noqa: BLE001  every failure is one JSON error line, exit 2
        return _err(f"{type(e).__name__}: {e}")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
