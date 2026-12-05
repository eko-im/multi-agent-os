#!/usr/bin/env python3
"""proactive_hour.py — deterministic half of the `proactive-hour` preset (soul-name Kairos).

Two subcommands, stdlib only, no network of its own, no model call:

  inventory  Probe the declared worlds (read-only), mark each OK / DEGRADED / AUSENTE,
             hash the state, compare with the previous cycle and list eligible items.
             Verdict SILENT (no delta, no eligible item) or ACT. JSON on stdout.
  minds      Pick up to 3 dominant minds + 1 opposite for a task type and an OODA phase,
             reading references/minds.md (the SSOT). JSON on stdout.

Safety: commands come only from the operator's world manifest, run as argv (never a
shell) with a timeout; raw command output is never printed, only a sha256, a count and
the id/title fields the manifest names. Paths are fingerprinted by name, size and mtime;
file contents are never read. The state file is written atomically (tempfile in the same
directory) and only when --state-file is given and --no-write-state is absent.

Exit codes: 0 success · 2 usage/manifest/catalog error (fails closed).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "proactive-hour/inventory@1"
STATUSES = ("OK", "DEGRADED", "AUSENTE")
KINDS = ("path", "command", "compass", "declared")
MAX_ITEMS_PER_WORLD = 50
MAX_DIR_ENTRIES = 1000
DEFAULT_TIMEOUT = 30
MINDS_FILE = Path(__file__).resolve().parent.parent / "references" / "minds.md"
PHASES = {"observe": "observar", "orient": "orientar", "decide": "decidir",
          "act": "agir", "learn": "aprender", "p0": "estancar"}
MAX_DOMINANT = 3
FALLBACK_OPPOSITE = "Contrária"


class UsageError(Exception):
    """Bad manifest, catalog or argument: exit 2, never a partial answer."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ── inventory ────────────────────────────────────────────────────────────────
def load_manifest(path: str) -> list[dict]:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise UsageError(f"manifest unreadable: {exc}") from None
    worlds = doc.get("worlds") if isinstance(doc, dict) else None
    if not isinstance(worlds, list) or not worlds:
        raise UsageError("manifest needs a non-empty 'worlds' list")
    seen = set()
    for w in worlds:
        if not isinstance(w, dict) or not isinstance(w.get("id"), str) or not w["id"]:
            raise UsageError("every world needs a string 'id'")
        if w["id"] in seen:
            raise UsageError(f"duplicate world id: {w['id']}")
        seen.add(w["id"])
        if w.get("kind") not in KINDS:
            raise UsageError(f"world {w['id']}: kind must be one of {KINDS}")
        if w["kind"] in ("command", "compass"):
            argv = w.get("argv")
            if not (isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv)):
                raise UsageError(f"world {w['id']}: 'argv' must be a non-empty list of strings")
        if w["kind"] == "path" and not isinstance(w.get("path"), str):
            raise UsageError(f"world {w['id']}: 'path' required")
        if w["kind"] == "declared" and w.get("status") not in STATUSES:
            raise UsageError(f"world {w['id']}: declared 'status' must be one of {STATUSES}")
    return worlds


def _probe_path(w: dict) -> dict:
    p = Path(os.path.expanduser(w["path"]))
    if not p.exists():
        return {"status": "AUSENTE", "reason": "path not found", "fingerprint": ""}
    try:
        if p.is_dir():
            entries = sorted(os.scandir(p), key=lambda e: e.name)[:MAX_DIR_ENTRIES]
            rows = []
            for e in entries:
                st = e.stat(follow_symlinks=False)
                rows.append(f"{e.name}\t{st.st_size}\t{st.st_mtime_ns}")
            return {"status": "OK", "reason": f"{len(rows)} entries",
                    "fingerprint": _sha("\n".join(rows).encode())}
        st = p.stat()
        return {"status": "OK", "reason": "file",
                "fingerprint": _sha(f"{st.st_size}\t{st.st_mtime_ns}".encode())}
    except OSError as exc:
        return {"status": "DEGRADED", "reason": f"unreadable: {exc.strerror}", "fingerprint": ""}


def _run(argv: list[str], timeout: int) -> tuple[str, int, bytes, str]:
    """Return (status, rc, stdout, reason). Never raises for a missing or failing tool."""
    if shutil.which(argv[0]) is None and not Path(argv[0]).exists():
        return "AUSENTE", -1, b"", f"{argv[0]} not installed"
    try:
        r = subprocess.run(argv, capture_output=True, timeout=timeout, check=False,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return "DEGRADED", -1, b"", f"timeout after {timeout}s"
    except OSError as exc:
        return "DEGRADED", -1, b"", f"cannot run: {exc.strerror}"
    if r.returncode != 0:
        return "DEGRADED", r.returncode, b"", f"exit {r.returncode}"
    return "OK", 0, r.stdout, "ok"


def _pick_items(world_id: str, rows, id_key: str, title_key: str) -> list[dict]:
    items = []
    if not isinstance(rows, list):
        return items
    for row in rows[:MAX_ITEMS_PER_WORLD]:
        if isinstance(row, dict) and id_key in row:
            items.append({"world": world_id, "id": str(row[id_key]),
                          "title": str(row.get(title_key, ""))[:160]})
    return items


def _probe_command(w: dict, timeout: int) -> dict:
    status, _, out, reason = _run(w["argv"], int(w.get("timeout", timeout)))
    res = {"status": status, "reason": reason, "fingerprint": _sha(out) if status == "OK" else ""}
    if status == "OK" and w.get("items"):
        try:
            rows = json.loads(out.decode("utf-8", "replace") or "null")
        except ValueError:
            return {**res, "status": "DEGRADED", "reason": "output is not JSON"}
        res["items"] = _pick_items(w["id"], rows, w.get("id_key", "number"),
                                   w.get("title_key", "title"))
        res["reason"] = f"{len(res['items'])} items"
    return res


def _probe_compass(w: dict, timeout: int) -> dict:
    """Compose work-compass (`bin/work-compass-aggregate.py --json`); reimplement none of it."""
    status, _, out, reason = _run(w["argv"], int(w.get("timeout", timeout)))
    if status != "OK":
        return {"status": status, "reason": reason, "fingerprint": ""}
    try:
        graph = json.loads(out.decode("utf-8", "replace"))
    except ValueError:
        return {"status": "DEGRADED", "reason": "compass output is not JSON", "fingerprint": ""}
    items = graph.get("items", []) if isinstance(graph, dict) else []
    meta = graph.get("meta", {}) if isinstance(graph, dict) else {}
    unavailable = meta.get("unavailable", []) if isinstance(meta, dict) else []
    stable = sorted(f"{i.get('id')}\t{i.get('status')}\t{','.join(i.get('flags', []))}"
                    for i in items if isinstance(i, dict))
    flagged = [i for i in items if isinstance(i, dict) and i.get("flags")]
    picked = [{"world": w["id"], "id": str(i.get("id")), "title": str(i.get("title", ""))[:160],
               "flags": list(i.get("flags", []))} for i in flagged[:MAX_ITEMS_PER_WORLD]]
    return {"status": "DEGRADED" if unavailable else "OK",
            "reason": (f"{len(items)} items, {len(flagged)} flagged"
                       + (f", unavailable: {len(unavailable)}" if unavailable else "")),
            "fingerprint": _sha("\n".join(stable).encode()), "items": picked}


def probe(w: dict, timeout: int = DEFAULT_TIMEOUT) -> dict:
    kind = w["kind"]
    if kind == "declared":
        res = {"status": w["status"], "reason": str(w.get("reason", "declared")),
               "fingerprint": _sha(f"declared\t{w['status']}".encode())}
    elif kind == "path":
        res = _probe_path(w)
    elif kind == "command":
        res = _probe_command(w, timeout)
    else:
        res = _probe_compass(w, timeout)
    res.setdefault("items", [])
    return {"id": w["id"], "kind": kind, **res}


def state_hash(worlds: list[dict]) -> str:
    rows = sorted(f"{w['id']}\t{w['status']}\t{w['fingerprint']}" for w in worlds)
    return _sha("\n".join(rows).encode())


def read_state(path: str | None) -> dict:
    if not path or not Path(path).exists():
        return {}
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        return {}


def write_state(path: str, doc: dict) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".proactive-hour-", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, ensure_ascii=False, indent=2, sort_keys=True)
        os.replace(tmp, target)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def inventory(manifest: str, state_file: str | None, write: bool,
              timeout: int = DEFAULT_TIMEOUT, now: str | None = None) -> dict:
    worlds = [probe(w, timeout) for w in load_manifest(manifest)]
    prev = read_state(state_file)
    prev_fp = prev.get("fingerprints", {}) if isinstance(prev.get("fingerprints"), dict) else {}
    h = state_hash(worlds)
    changed = sorted(w["id"] for w in worlds
                     if f"{w['status']}\t{w['fingerprint']}" != prev_fp.get(w["id"]))
    delta = prev.get("state_hash") != h
    eligible = [i for w in worlds for i in w["items"]]
    seen = set(prev.get("item_keys", [])) if isinstance(prev.get("item_keys"), list) else set()
    keys = sorted({f"{i['world']}:{i['id']}" for i in eligible})
    counts = {s: sum(1 for w in worlds if w["status"] == s) for s in STATUSES}
    doc = {
        "schema": SCHEMA,
        "generated_at": now or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "state_hash": h,
        "previous_hash": prev.get("state_hash"),
        "delta": delta,
        "changed_worlds": changed if delta else [],
        "counts": counts,
        "worlds": [{k: v for k, v in w.items() if k != "items"} | {"item_count": len(w["items"])}
                   for w in worlds],
        "eligible_items": eligible,
        "new_items": [k for k in keys if k not in seen] if prev else keys,
        "verdict": "ACT" if (delta or eligible) else "SILENT",
    }
    if state_file and write:
        write_state(state_file, {"state_hash": h, "fingerprints": {
            w["id"]: f"{w['status']}\t{w['fingerprint']}" for w in worlds}, "item_keys": keys})
    return doc


# ── minds ────────────────────────────────────────────────────────────────────
def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s.lower()).strip()


def _base(name: str) -> str:
    return _norm(re.sub(r"\(.*?\)", "", name))


def _tables(text: str) -> dict[str, list[list[str]]]:
    """Markdown tables keyed by the normalized first header cell."""
    tables: dict[str, list[list[str]]] = {}
    key = None
    for line in text.splitlines():
        if not line.startswith("|"):
            key = None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if key is None:
            key = _norm(cells[0])
            tables[key] = []
        elif not set("".join(cells)) <= set("-: "):
            tables[key].append(cells)
    return tables


def load_catalog(path: Path = MINDS_FILE) -> dict:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise UsageError(f"catalog unreadable: {exc}") from None
    t = _tables(text)
    for need in ("#", "dominante", "fase", "tipo"):
        if need not in t:
            raise UsageError(f"catalog missing table '{need}'")
    minds = [{"n": int(r[0]), "name": r[1], "role": r[2], "when": r[3]} for r in t["#"]]
    cat = {"minds": minds, "oppositions": [], "phases": {}, "tasks": {}}

    def resolve(token: str) -> str:
        tok = _base(token)
        exact = [m["name"] for m in minds
                 if tok in [_norm(a) for a in _base(m["name"]).split("/")]]
        if len(exact) == 1:
            return exact[0]
        loose = [m["name"] for m in minds
                 if any(tok.startswith(a) or a.startswith(tok)
                        for a in (_norm(x) for x in _base(m["name"]).split("/")))]
        if len(loose) != 1:
            raise UsageError(f"catalog: cannot resolve mind '{token}' ({len(loose)} matches)")
        return loose[0]

    split = lambda cell: [resolve(x) for x in cell.split(",") if x.strip()]  # noqa: E731
    cat["resolve"] = resolve
    for r in t["dominante"]:
        cat["oppositions"].append((split(r[0]), split(r[1])))
    for r in t["fase"]:
        cat["phases"][_norm(r[0]).split(" ")[0]] = split(r[1])
    for r in t["tipo"]:
        cat["tasks"][_norm(r[0])] = resolve(r[1])
    missing = [p for p in PHASES.values() if p not in cat["phases"]]
    if missing:
        raise UsageError(f"catalog missing phases: {missing}")
    return cat


def select_minds(task: str, phase: str, catalog: dict | None = None) -> dict:
    cat = catalog or load_catalog()
    if phase not in PHASES:
        raise UsageError(f"phase must be one of {sorted(PHASES)}")
    task_key = _norm(task)
    if task_key not in cat["tasks"]:
        raise UsageError(f"task type must be one of {sorted(cat['tasks'])}")
    picks = [cat["tasks"][task_key]] if phase != "p0" else []
    for m in cat["phases"][PHASES[phase]]:
        if m not in picks:
            picks.append(m)
    dominant = picks[:MAX_DOMINANT]
    opposite, because = None, None
    for d in dominant:
        for doms, opps in cat["oppositions"]:
            if d in doms:
                opposite = next((o for o in opps if o not in dominant), None)
                if opposite:
                    because = d
                    break
        if opposite:
            break
    if opposite is None:
        opposite, because = cat["resolve"](FALLBACK_OPPOSITE), "fallback"
    by_name = {m["name"]: m for m in cat["minds"]}
    return {
        "task": task_key, "phase": phase,
        "dominant": [{"name": n, "role": by_name[n]["role"]} for n in dominant],
        "opposite": {"name": opposite, "role": by_name[opposite]["role"], "balances": because},
        "catalog_size": len(cat["minds"]),
    }


# ── CLI ──────────────────────────────────────────────────────────────────────
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="proactive_hour.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    inv = sub.add_parser("inventory", help="world inventory + delta (read-only probes)")
    inv.add_argument("--worlds", required=True, help="world manifest JSON")
    inv.add_argument("--state-file", default=None, help="previous-cycle state (JSON)")
    inv.add_argument("--no-write-state", action="store_true", help="do not update the state")
    inv.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    mi = sub.add_parser("minds", help="up to 3 dominant minds + 1 opposite")
    mi.add_argument("--task", required=True)
    mi.add_argument("--phase", required=True, choices=sorted(PHASES))
    mi.add_argument("--catalog", default=str(MINDS_FILE))
    args = ap.parse_args(argv)
    try:
        if args.cmd == "inventory":
            out = inventory(args.worlds, args.state_file, not args.no_write_state, args.timeout)
        else:
            out = select_minds(args.task, args.phase, load_catalog(Path(args.catalog)))
    except UsageError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
