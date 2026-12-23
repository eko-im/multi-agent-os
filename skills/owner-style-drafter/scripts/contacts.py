#!/usr/bin/env python3
"""Contact identity and per-contact erase for owner-style-drafter.

contact_hmac = HMAC-SHA256(key, "owner-style-drafter/contact/v1:" + contact_id), 64 hex
characters. It is computed over the local opaque id, so one person with several addresses has
one value. The key comes only from OWNER_STYLE_DRAFTER_HMAC_KEY.

  hmac    --contact-id ID   print the contact_hmac of a known contact
  resolve                   stdin: every To/Cc/Bcc handle of ONE message, one per line
  erase   --contact-id ID|all [--apply]   plan by default; --apply changes files

Exit codes: 0 = done (or plan printed); 2 = resolve: not attributable, erase: records remain;
1 = bad input, nothing was changed. Output never contains a handle, a label or message text.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from disclosure_policy import (  # noqa: E402
    InputError, _read_text, load_optout, parse_yaml_subset,
)

KEY_ENV = "OWNER_STYLE_DRAFTER_HMAC_KEY"
DOMAIN = b"owner-style-drafter/contact/v1:"
ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
HMAC_RE = re.compile(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")
STALE = "stale: relearn"


def contact_hmac(contact_id: str) -> str:
    key = os.environ.get(KEY_ENV, "").encode()
    if len(key) < 32:
        raise InputError(f"{KEY_ENV} is missing or shorter than 32 bytes")
    return hmac.new(key, DOMAIN + contact_id.encode(), hashlib.sha256).hexdigest()


def load_contacts(cfg: Path) -> dict:
    text = _read_text(str(cfg / "contacts.yaml"), "contacts")
    try:
        contacts = parse_yaml_subset(text).get("contacts")
    except InputError:  # the parser quotes the line, which may hold an address
        raise InputError("contacts.yaml could not be parsed") from None
    if contacts is None:
        return {}
    if not isinstance(contacts, dict) or not all(isinstance(c, dict) for c in contacts.values()):
        raise InputError("contacts.yaml: 'contacts' must map ids to mappings")
    if any(not ID_RE.fullmatch(cid) or cid == "all" for cid in contacts):
        raise InputError("contacts.yaml: invalid contact id")
    return contacts


def resolve(contacts: dict, handles: list[str]) -> list[str] | None:
    """Ids for every handle, or None when there is no handle or any handle is unknown."""
    index: dict[str, str] = {}
    for cid, contact in contacts.items():
        for m in contact.get("match") or []:
            handle = str(m).strip().casefold()
            if not handle or "{" in handle:
                continue
            if index.setdefault(handle, cid) != cid:
                raise InputError("contacts.yaml: the same match value is in two contacts")
    ids = [index.get(h) for h in handles]
    return sorted(set(ids)) if ids and None not in ids else None


def _cells(row: str) -> list[str]:
    return [c.strip() for c in re.split(r"(?<!\\)\|", row.strip())[1:-1]]


def _listed(cell: str) -> set[str] | None:
    """The contact_hmacs in a cell, or None when the list is missing or in another format."""
    items = [t.strip() for t in cell.split(",") if t.strip()]
    return set(items) if items and all(HMAC_RE.fullmatch(t) for t in items) else None


def _chunks(lines: list[str], start: re.Pattern) -> list[list[str]]:
    """Split into chunks that begin at `start`; the first chunk is whatever precedes it."""
    out: list[list[str]] = [[]]
    for ln in lines:
        if start.match(ln):
            out.append([])
        out[-1].append(ln)
    return out


def _is_data_row(section: list[str], i: int) -> bool:
    rows = [k for k, ln in enumerate(section) if ln.lstrip().startswith("|")]
    return i in rows[2:]  # header and separator come first


def erase_from_shared(text: str, h: str) -> tuple[str, dict]:
    """Remove one contact from a global or category profile.

    A block whose contributors cannot be checked is removed too. Any removed block makes every
    pooled field stale: a median cannot be un-pooled.
    """
    n = {"blocks": 0, "exemplars": 0, "provenance_rows": 0, "stale_fields": 0}
    sections = _chunks(text.splitlines(), re.compile(r"## "))
    gone: set[tuple[str, str]] = set()
    for sec in sections:
        if sec and sec[0].startswith("## Measured"):
            head, *blocks = _chunks(sec, re.compile(r"### source:"))
            kept = head
            for b in blocks:
                row = next((r for r in b if re.match(r"\s*\|\s*contacts\b", r)), "")
                listed = _listed(_cells(row)[-1]) if row else None
                if listed is None or h in listed:
                    n["blocks"] += 1
                    m = re.match(r"### source:\s*(.*?)\s*·\s*learned_at:\s*(\S+)", b[0])
                    gone.add((m.group(1), m.group(2)) if m else ("", ""))
                else:
                    kept = kept + b
            sec[:] = kept
    for sec in sections:
        title = sec[0] if sec else ""
        if title.startswith("## Pooled"):
            for i, ln in enumerate(sec):
                if not _is_data_row(sec, i):
                    continue
                c = _cells(ln)
                listed = _listed(c[-1]) if len(c) >= 3 else None
                if gone or listed is None or h in listed:
                    rest = ", ".join(sorted((listed or set()) - {h}))
                    n["stale_fields"] += 1
                    sec[i] = f"| {c[0] if c else ''} | {STALE} | {rest} |"
        elif title.startswith("## Exemplars"):
            head, *items = _chunks(sec, re.compile(r"\s*(?:\d+\.|[-*])\s"))
            keep = [it for it in items
                    if HMAC_RE.search("\n".join(it)) and h not in "\n".join(it)]
            n["exemplars"] += len(items) - len(keep)
            sec[:] = head + [ln for it in keep for ln in it]
            if sec[-1].strip():
                sec.append("")
        elif title.startswith("## Provenance"):
            drop = set()
            for i, ln in enumerate(sec):
                if _is_data_row(sec, i):
                    c = _cells(ln)
                    listed = _listed(c[-1]) if c else None
                    if listed is None or h in listed or tuple(c[:2]) in gone:
                        drop.add(i)
            n["provenance_rows"] += len(drop)
            sec[:] = [ln for i, ln in enumerate(sec) if i not in drop]
    return "\n".join(ln for sec in sections for ln in sec).rstrip("\n") + "\n", n


def _drop_contact_entries(text: str, ids: set[str]) -> str:
    out, skipping = [], False
    for ln in text.splitlines():
        m = re.match(r"( +)\"?([A-Za-z0-9_-]+)\"?:\s*(?:#.*)?$", ln)
        if m and m.group(2) in ids:
            skipping, depth = True, len(m.group(1))
            continue
        if skipping and ln.strip() and len(ln) - len(ln.lstrip(" ")) <= depth:
            skipping = False
        if not skipping:
            out.append(ln)
    return "\n".join(out) + "\n"


def _md(folder: Path) -> list[Path]:
    return sorted(p for p in folder.glob("*.md") if p.is_file()) if folder.is_dir() else []


def _write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def erase(cfg: Path, state: Path, target: str, apply: bool) -> tuple[int, dict]:
    contacts = load_contacts(cfg)
    everyone = target == "all"
    if not everyone and target not in contacts:
        raise InputError("unknown contact id; nothing was changed")
    ids = set(contacts) if everyone else {target}
    optout = state / "optout.jsonl"
    if not optout.is_file():
        raise InputError("optout.jsonl is missing; opt-outs cannot be checked")
    # Someone who opted out must still be recognized later, so their contact entry stays.
    keep = {cid for cid in ids if load_optout(str(optout), cid)}

    profiles, outbox = cfg / "profiles", state / "outbox"
    shared = _md(profiles) + _md(profiles / "categories")
    ledger, edits = state / "ledger.jsonl", state / "edits-ledger.md"
    writes: dict[Path, str] = {}
    deletes: list[Path] = []
    report: dict = {"target": target, "applied": apply, "shared_profiles": {},
                    "contact_entries_kept_for_optout": sorted(keep)}

    if everyone:
        h = None
        deletes += shared + _md(profiles / "contacts") + _md(outbox)
        deletes += [p for p in (ledger, edits) if p.is_file()]
    else:
        h = contact_hmac(target)
        names = re.compile(rf"(?<![\w-]){re.escape(target)}(?![\w-])|{h}")
        for p in shared:
            old = _read_text(str(p), "profile")
            new, counts = erase_from_shared(old, h)
            if any(counts.values()):
                writes[p] = new
                report["shared_profiles"][str(p.relative_to(profiles))] = counts
        own = profiles / "contacts" / f"{target}.md"
        deletes += [own] if own.is_file() else []
        deletes += [p for p in _md(outbox) if h in p.name or h in _read_text(str(p), "outbox")]
        if ledger.is_file():
            rows = [r for r in _read_text(str(ledger), "ledger").splitlines() if r.strip()]
            try:
                kept = [r for r in rows if json.loads(r).get("contact_hmac") != h]
            except (json.JSONDecodeError, AttributeError):
                raise InputError("ledger.jsonl has an invalid line; nothing was changed") from None
            report["ledger_lines"] = len(rows) - len(kept)
            if len(kept) != len(rows):
                writes[ledger] = "".join(r + "\n" for r in kept)
        if edits.is_file():
            head, *items = _chunks(_read_text(str(edits), "edits").splitlines(),
                                   re.compile(r"[-*] |#"))
            left = [it for it in items if not names.search("\n".join(it))]
            report["edit_entries"] = len(items) - len(left)
            if len(left) != len(items):
                writes[edits] = "\n".join(head + [ln for it in left for ln in it]) + "\n"

    report["files_deleted"] = len(deletes)
    if ids - keep:
        cy = cfg / "contacts.yaml"
        new = _drop_contact_entries(_read_text(str(cy), "contacts"), ids - keep)
        left = parse_yaml_subset(new).get("contacts") or {}
        if set(left) != set(contacts) - (ids - keep):
            raise InputError("contacts.yaml layout is not supported; nothing was changed")
        writes[cy] = new  # last: a failed run can be repeated with the same id
    report["contact_entries_removed"] = len(ids - keep)
    if not apply:
        return 0, report

    for p in deletes:
        p.unlink()
    for p, text in writes.items():
        _write(p, text)

    remaining = []
    for p in _md(profiles) + _md(profiles / "categories") + _md(profiles / "contacts") \
            + _md(outbox) + [q for q in (ledger, edits) if q.is_file()]:
        if everyone or names.search(p.name + "\n" + _read_text(str(p), "file")):
            remaining.append(p.name if everyone else p.name.replace(h, "<hmac>"))
    report["remaining"] = remaining
    return (2 if remaining else 0), report


def _roots(args) -> tuple[Path, Path]:
    env, home = os.environ, Path.home()
    cfg = args.config_dir or env.get("OWNER_STYLE_DRAFTER_HOME") or \
        Path(env.get("XDG_CONFIG_HOME") or home / ".config") / "owner-style-drafter"
    state = args.state_dir or \
        Path(env.get("XDG_STATE_HOME") or home / ".local/state") / "owner-style-drafter"
    return Path(cfg), Path(state)


class _Args(argparse.ArgumentParser):
    def error(self, message):
        raise InputError("invalid or missing CLI arguments")


def main(argv=None) -> int:
    p = _Args(description=__doc__.splitlines()[0])
    p.add_argument("command", choices=["hmac", "resolve", "erase"])
    p.add_argument("--contact-id", dest="contact_id")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--config-dir")
    p.add_argument("--state-dir")
    try:
        args = p.parse_args(argv)
        cfg, state = _roots(args)
        cid = args.contact_id
        if args.command != "resolve" and not (cid and ID_RE.fullmatch(cid)):
            raise InputError("--contact-id is missing or invalid")
        if args.command == "erase":
            code, out = erase(cfg, state, cid, args.apply)
        elif args.command == "hmac":
            if cid not in load_contacts(cfg):
                raise InputError("unknown contact id")
            code, out = 0, {"contact_id": cid, "contact_hmac": contact_hmac(cid)}
        else:
            handles = [ln.strip().casefold() for ln in sys.stdin.read().splitlines() if ln.strip()]
            ids = resolve(load_contacts(cfg), handles)
            code = 0 if ids else 2
            out = {"attributable": bool(ids),
                   "contacts": [{"contact_id": i, "contact_hmac": contact_hmac(i)}
                                for i in ids or []]}
    except (InputError, OSError, UnicodeDecodeError) as exc:
        msg = str(exc) if isinstance(exc, InputError) else exc.__class__.__name__
        sys.stderr.write(json.dumps({"error": "bad_input", "message": msg}) + "\n")
        return 1
    print(json.dumps(out, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
