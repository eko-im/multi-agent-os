#!/usr/bin/env python3
"""resource-gate — map a per-component health contract to a work posture.

Reads ONE health-contract JSON file and prints a posture verdict:

    {"posture": "full"|"light"|"read-only"|"unavailable",
     "reasons": [...], "components": {<name>: <status>}, "fresh": bool,
     "age_sec": int|null}

Expected contract shape (extra keys are ignored):

    {"meta": {"generated": "<ISO-8601 UTC>", "interval_sec": <int>},
     "system": {"status": "ok|warn|crit",
                "branches": {"<comp>": {"status": "ok|warn|crit|informational"}}},
     "burn_down": {"status": "ok|warn|crit"}}

Rules (most severe wins):
  - contract missing, unreadable, malformed, stale or generated in the future
    -> "unavailable" (never "full");
  - any status that is not a known value -> "unavailable" (fail closed);
  - any of system / burn_down / a component in "crit" -> "read-only";
  - any "warn" -> "light" (no heavy work: suites, builds, installs, fan-out);
  - everything "ok" (or "informational" for a component) -> "full".

Freshness: age = now - meta.generated; stale when age > --max-age-sec
(default 2 x meta.interval_sec). The clock is injected with --now so the
verdict is reproducible.

Exit codes: 0 full/light · 3 read-only · 4 unavailable · 2 usage error.

Read-only and stdlib-only: it never runs `df` or any other process, never
writes, never notifies, never heals. A free-disk reading alone can never
release the gate, because the gate only consumes the contract.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_READ_ONLY = 3
EXIT_UNAVAILABLE = 4

KNOWN = {"ok", "warn", "crit"}
COMPONENT_EXTRA_OK = {"informational"}
SEVERITY = {"full": 0, "light": 1, "read-only": 2, "unavailable": 3}


def parse_iso(value: str) -> dt.datetime:
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = dt.datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError(f"timestamp without timezone: {value!r}")
    return parsed


def verdict(posture: str, reasons: list[str], components: dict | None = None,
            fresh: bool = False, age_sec: int | None = None) -> dict:
    return {"posture": posture, "reasons": reasons,
            "components": components or {}, "fresh": fresh, "age_sec": age_sec}


def evaluate(contract: object, now: dt.datetime, max_age_sec: float | None) -> dict:
    if not isinstance(contract, dict):
        return verdict("unavailable", ["contract is not a JSON object"])
    meta = contract.get("meta")
    system = contract.get("system")
    burn = contract.get("burn_down")
    reasons: list[str] = []
    if not isinstance(meta, dict):
        return verdict("unavailable", ["meta missing or not an object"])
    if not isinstance(system, dict):
        return verdict("unavailable", ["system missing or not an object"])
    if not isinstance(burn, dict):
        return verdict("unavailable", ["burn_down missing or not an object"])

    try:
        generated = parse_iso(str(meta["generated"]))
    except (KeyError, ValueError) as exc:
        return verdict("unavailable", [f"meta.generated invalid: {exc}"])
    age = (now - generated).total_seconds()
    age_sec = int(age)

    if max_age_sec is None:
        interval = meta.get("interval_sec")
        if (isinstance(interval, bool) or not isinstance(interval, (int, float))
                or not math.isfinite(interval) or interval <= 0):
            return verdict("unavailable",
                           ["meta.interval_sec missing, non-finite or <= 0 and no --max-age-sec"],
                           age_sec=age_sec)
        max_age_sec = 2 * interval

    fresh = 0 <= age <= max_age_sec
    if age < 0:
        reasons.append(f"contract generated in the future ({-age_sec}s ahead)")
    elif not fresh:
        # ceil(age) > floor(max) always holds when age > max, so the printed comparison is true
        reasons.append(f"contract stale: age {math.ceil(age)}s > max {math.floor(max_age_sec)}s")

    components: dict[str, str] = {}
    posture = "full"

    def weigh(name: str, status: object, extra_ok: frozenset | set = frozenset()) -> None:
        nonlocal posture
        components[name] = status if isinstance(status, str) else repr(status)
        if not isinstance(status, str):
            level = "unavailable"
            reasons.append(f"{name}: non-string status {components[name]}")
        elif status in extra_ok or status == "ok":
            level = "full"
        elif status == "warn":
            level = "light"
            reasons.append(f"{name}: warn")
        elif status == "crit":
            level = "read-only"
            reasons.append(f"{name}: crit")
        else:
            level = "unavailable"
            reasons.append(f"{name}: unknown status {components[name]}")
        if SEVERITY[level] > SEVERITY[posture]:
            posture = level

    weigh("system", system.get("status"))
    weigh("burn_down", burn.get("status"))
    branches = system.get("branches")
    if not isinstance(branches, dict) or not branches:
        reasons.append("system.branches missing, empty or not an object")
        posture = "unavailable"
    else:
        for name in sorted(branches):
            entry = branches[name]
            status = entry.get("status") if isinstance(entry, dict) else None
            weigh(f"system.branches.{name}", status, COMPONENT_EXTRA_OK)

    if not fresh:
        posture = "unavailable"
    return verdict(posture, reasons, components, fresh, age_sec)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--contract", required=True, help="path to the health-contract JSON")
    parser.add_argument("--now", help="ISO-8601 clock with timezone (default: current UTC)")
    parser.add_argument("--max-age-sec", type=float,
                        help="max contract age in seconds (default: 2 x meta.interval_sec)")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return EXIT_USAGE if exc.code else EXIT_OK

    try:
        now = parse_iso(args.now) if args.now else dt.datetime.now(dt.timezone.utc)
    except ValueError as exc:
        print(f"resource-gate: invalid --now: {exc}", file=sys.stderr)
        return EXIT_USAGE
    if args.max_age_sec is not None and (not math.isfinite(args.max_age_sec)
                                         or args.max_age_sec <= 0):
        print("resource-gate: --max-age-sec must be finite and > 0", file=sys.stderr)
        return EXIT_USAGE

    try:
        with open(args.contract, encoding="utf-8") as handle:
            contract = json.load(handle)
    except FileNotFoundError:
        result = verdict("unavailable", ["contract file not found"])
    except (OSError, UnicodeDecodeError) as exc:
        result = verdict("unavailable", [f"contract unreadable: {exc.__class__.__name__}"])
    except json.JSONDecodeError as exc:
        result = verdict("unavailable", [f"contract is not valid JSON: line {exc.lineno}"])
    else:
        result = evaluate(contract, now, args.max_age_sec)

    print(json.dumps(result, indent=2, sort_keys=True))
    return {"full": EXIT_OK, "light": EXIT_OK,
            "read-only": EXIT_READ_ONLY}.get(result["posture"], EXIT_UNAVAILABLE)


if __name__ == "__main__":
    sys.exit(main())
