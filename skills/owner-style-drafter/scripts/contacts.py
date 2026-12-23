#!/usr/bin/env python3
"""Contact identity and per-contact erase for owner-style-drafter.

contact_hmac = HMAC-SHA256(key, "owner-style-drafter/contact/v1:" + contact_id), 64 hex
characters. It is computed over the local opaque id, so one person with several addresses has
one value. The key comes only from OWNER_STYLE_DRAFTER_HMAC_KEY.

  hmac    --contact-id ID   print the contact_hmac of a known contact
  resolve                   stdin: every To/Cc/Bcc handle of ONE message, one per line
  erase   --contact-id ID|all [--apply]   plan by default; --apply changes files

Exit codes: 0 = done, nothing left; 2 = resolve: not attributable, erase: `remaining` or
`unverifiable_edit_entries` need the owner; 1 = refused, nothing was changed; 3 = failed part
way, run the same command again. Output never contains a handle, a label or message text.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from disclosure_policy import (  # noqa: E402
    InputError, _read_text, load_optout, parse_yaml_subset,
)

KEY_ENV = "OWNER_STYLE_DRAFTER_HMAC_KEY"
DOMAIN = b"owner-style-drafter/contact/v1:"
ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
HMAC_RE = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{64}(?![0-9a-fA-F])")
STALE = "stale: relearn"


def contact_hmac(contact_id: str) -> str:
    key = os.environ.get(KEY_ENV, "").encode()
    if len(key) < 32:
        raise InputError(f"{KEY_ENV} is missing or shorter than 32 bytes")
    return hmac.new(key, DOMAIN + contact_id.encode(), hashlib.sha256).hexdigest()


class Partial(Exception):
    """A file operation failed after the first change."""


def _parse_contacts(text: str) -> dict:
    try:
        return parse_yaml_subset(text)
    except InputError:  # the parser quotes the line, which may hold an address
        raise InputError("contacts.yaml could not be parsed") from None


def load_contacts(cfg: Path) -> dict:
    contacts = _parse_contacts(_read_text(str(cfg / "contacts.yaml"), "contacts")).get("contacts")
    if contacts is None:
        return {}
    if not isinstance(contacts, dict) or not all(isinstance(c, dict) for c in contacts.values()):
        raise InputError("contacts.yaml: 'contacts' must map ids to mappings")
    if any(not ID_RE.fullmatch(cid) or cid.casefold() == "all" for cid in contacts):
        raise InputError("contacts.yaml: invalid contact id")
    if len({cid.casefold() for cid in contacts}) != len(contacts):
        raise InputError("contacts.yaml: two contact ids differ only by case")
    if any(not isinstance(c.get("match") or [], list) for c in contacts.values()):
        raise InputError("contacts.yaml: 'match' must be a list")
    return contacts


def _handles(contact: dict) -> set[str]:
    found = {str(m).strip().casefold() for m in contact.get("match") or [] if m is not None}
    return {m for m in found if m and "{" not in m}


def resolve(contacts: dict, handles: list[str]) -> list[str] | None:
    """Ids for every handle, or None when there is no handle or any handle is unknown."""
    index: dict[str, str] = {}
    for cid, contact in contacts.items():
        for handle in _handles(contact):
            if index.setdefault(handle, cid) != cid:
                raise InputError("contacts.yaml: the same match value is in two contacts")
    ids = [index.get(h) for h in handles]
    return sorted(set(ids)) if ids and None not in ids else None


def _cells(row: str) -> list[str]:
    return [c.strip() for c in re.split(r"(?<!\\)\|", row.strip())[1:-1]]


def _listed(cell: str) -> set[str] | None:
    """The contact_hmacs in a cell, or None when the list is missing or in another format."""
    items = [t.strip() for t in cell.split(",") if t.strip()]
    ok = items and all(HMAC_RE.fullmatch(t) for t in items)
    return {t.lower() for t in items} if ok else None


def _hashes(text: str) -> set[str]:
    return {m.lower() for m in HMAC_RE.findall(text)}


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
            head, *items = _chunks(sec, re.compile(r"(?:\d+\.|[-*])\s"))
            keep = [it for it in items
                    if h not in (found := _hashes("\n".join(it))) and found]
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


def _yaml(value, indent: int = 0) -> list[str]:
    """Render the subset that parse_yaml_subset reads. The caller checks the round trip."""
    pad, out = " " * indent, []
    for k, v in value.items():
        if isinstance(v, dict) and v:
            out += [f"{pad}{k}:"] + _yaml(v, indent + 2)
        elif isinstance(v, list):
            out.append(f"{pad}{k}: [{', '.join(json.dumps(x, ensure_ascii=False) for x in v)}]")
        elif v is None or v == {}:
            out.append(f"{pad}{k}:")
        else:
            out.append(f"{pad}{k}: {json.dumps(v, ensure_ascii=False)}")
    return out


def _without_contacts(text: str, ids: set[str]) -> str:
    """contacts.yaml minus `ids`, rendered from the data: comments may describe a person, so
    none is carried over."""
    data = _parse_contacts(text)
    data["contacts"] = {k: v for k, v in data["contacts"].items() if k not in ids} or None
    new = "# Comments are dropped when a contact is erased.\n" + "\n".join(_yaml(data)) + "\n"
    if _parse_contacts(new) != data:
        raise InputError("contacts.yaml layout is not supported; nothing was changed")
    return new


def _tree(root: Path) -> dict[Path, str]:
    """Every file under root. Links are refused: an erase would miss or leave the real file."""
    out = {}
    for folder, dirs, files in os.walk(root):
        for name in dirs + files:
            p = Path(folder, name)
            if p.is_symlink():
                raise InputError("a symbolic link was found under the config or state folder")
            if name in files:
                out[p] = p.read_bytes().decode("utf-8", "replace")
    return out


def _owned_by(ids: set[str], hashes: set[str]) -> re.Pattern:
    """Matches the ids and hashes that say whose record it is."""
    return _words(set(ids), hashes)


def _mentions(contacts: dict, ids: set[str], hashes: set[str]) -> re.Pattern:
    """Also matches handles and labels. Used to report, never to delete: a draft to someone
    else may name this contact."""
    words = set(ids)
    for cid in ids:
        label = str(contacts[cid].get("label") or "").strip()
        words |= _handles(contacts[cid])
        if len(label) >= 3 and "{" not in label:
            words.add(label)
    return _words(words, hashes)


def _words(words: set[str], hashes: set[str]) -> re.Pattern:
    # Draft names are "<ts>-<hash>.md", so only another hex digit may hide a hash. An id keeps
    # the hyphen in its boundary: c-1 is neither c-10 nor abc-1.
    alts = [rf"(?<![0-9a-f]){h}(?![0-9a-f])" for h in sorted(hashes)]
    alts += [rf"(?<![\w-]){re.escape(w)}(?![\w-])" for w in sorted(words, key=len, reverse=True)]
    return re.compile("|".join(alts) or r"(?!)", re.IGNORECASE)


def _erase_edits(text: str, owned: re.Pattern, known: re.Pattern) -> tuple[str, int, int]:
    """(new text, removed, unverifiable). A heading that names the contact owns its items."""
    out, removed, unverifiable = [], 0, 0
    for sec in _chunks(text.splitlines(), re.compile(r"#")):
        if sec and sec[0].startswith("#") and owned.search(sec[0]):
            removed += 1
            continue
        head, *items = _chunks(sec, re.compile(r"[-*] "))
        out += head
        for it in items:
            body = "\n".join(it)
            if owned.search(body):
                removed += 1
                continue
            unverifiable += not known.search(body)
            out += it
    return "\n".join(out) + "\n", removed, unverifiable


def _replace_all(writes: dict[Path, str]) -> None:
    """Write every new version first, then swap them in."""
    ready: list[tuple[str, Path]] = []
    try:
        for p, text in writes.items():
            fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".erase-")  # 0600, never a link
            ready.append((tmp, p))
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(text)
        while ready:
            os.replace(*ready[0])
            ready.pop(0)
    finally:
        for tmp, _ in ready:
            os.unlink(tmp)


def erase(cfg: Path, state: Path, target: str, apply: bool) -> tuple[int, dict]:
    contacts = load_contacts(cfg)
    everyone = target == "all"
    if not everyone and target not in contacts:
        raise InputError("unknown contact id")
    ids = set(contacts) if everyone else {target}
    optout, book = state / "optout.jsonl", cfg / "contacts.yaml"
    if not optout.is_file():
        raise InputError("optout.jsonl is missing; opt-outs cannot be checked")
    # Someone who opted out must still be recognized later, so their contact entry stays.
    keep = {cid for cid in ids if load_optout(str(optout), cid)}

    files = {**_tree(cfg), **_tree(state)}
    profiles, outbox = cfg / "profiles", state / "outbox"
    ledger, edits = state / "ledger.jsonl", state / "edits-ledger.md"
    drafts = [p for p in files if outbox in p.parents]
    writes: dict[Path, str] = {}
    report: dict = {"target": target, "applied": apply, "shared_profiles": {},
                    "unverifiable_edit_entries": 0,
                    "contact_entries_kept_for_optout": sorted(keep)}

    if everyone:
        trace = _mentions(contacts, ids, set())
        deletes = [p for p in files if profiles in p.parents or p in drafts or p in (ledger, edits)]
    else:
        by_hash = {contact_hmac(cid): cid for cid in contacts}
        h = contact_hmac(target)
        trace, owned = _mentions(contacts, ids, {h}), _owned_by(ids, {h})
        rows = [r for r in files.get(ledger, "").splitlines() if r.strip()]
        try:
            owners = [str(json.loads(r)["contact_hmac"]).lower() for r in rows]
        except (json.JSONDecodeError, KeyError, TypeError):
            raise InputError("ledger.jsonl has a line without a readable contact_hmac") from None
        # A hash of nobody means a rotated or wrong key, or the format used before 0.3.0.
        # Guessing would report success and leave that data behind.
        stored = set(owners)
        for p, text in files.items():
            if profiles in p.parents:
                stored |= _hashes(text)
        for p in drafts:
            stored |= _hashes(p.name) or {"unnamed"}
        if stored - set(by_hash):
            raise InputError("stored contact hashes do not match contacts.yaml under this key; "
                             "load the right key, or use 'all'")
        deletes = [p for p in drafts if h in _hashes(p.name)]
        deletes += [p for p in files
                    if profiles / "contacts" in p.parents and p.name == f"{target}.md"]
        for p, text in files.items():
            if p.suffix == ".md" and p.parent in (profiles, profiles / "categories"):
                new, counts = erase_from_shared(text, h)
                if any(counts.values()):
                    writes[p] = new
                    report["shared_profiles"][str(p.relative_to(profiles))] = counts
        kept = [r for r, o in zip(rows, owners) if o != h]
        report["ledger_lines"] = len(rows) - len(kept)
        if len(kept) != len(rows):
            writes[ledger] = "".join(r + "\n" for r in kept)
        if edits in files:
            known = _owned_by(set(contacts), set(by_hash))
            new, gone, unknown = _erase_edits(files[edits], owned, known)
            report["edit_entries"], report["unverifiable_edit_entries"] = gone, unknown
            if gone:
                writes[edits] = new

    new_book = _without_contacts(files[book], ids - keep) if ids - keep else files[book]

    def remaining(tree: dict[Path, str]) -> list[str]:
        """Files that still name an erased contact, in the name or the text."""
        out = []
        for p, text in tree.items():
            rel = str(p.relative_to(cfg if cfg in p.parents else state))
            if p == book:  # judged by its final content; a kept entry is allowed there
                hit = not (ids & keep) and trace.search(new_book)
            else:
                hit = p != optout and (trace.search(rel) or trace.search(text))
            if hit:
                out.append(trace.sub("<erased>", rel))
        return sorted(out)

    after = {p: writes.get(p, t) for p, t in files.items() if p not in deletes}
    report["files_deleted"] = len(deletes)
    report["remaining"] = remaining(after)
    if apply:
        try:
            _replace_all(writes)
            for p in deletes:
                p.unlink()
            report["remaining"] = remaining({**_tree(cfg), **_tree(state)})
            # The entry goes last, and only when nothing else is left, so a run can be repeated.
            if ids - keep and not report["remaining"]:
                _replace_all({book: new_book})
        except (OSError, InputError) as exc:
            raise Partial(exc.__class__.__name__) from exc
    report["contact_entries_removed"] = 0 if report["remaining"] else len(ids - keep)
    return (2 if report["remaining"] or report["unverifiable_edit_entries"] else 0), report


def _roots(args) -> tuple[Path, Path]:
    env, home = os.environ, Path.home()
    cfg = args.config_dir or env.get("OWNER_STYLE_DRAFTER_HOME") or \
        Path(env.get("XDG_CONFIG_HOME") or home / ".config") / "owner-style-drafter"
    state = args.state_dir or \
        Path(env.get("XDG_STATE_HOME") or home / ".local/state") / "owner-style-drafter"
    return Path(cfg).resolve(), Path(state).resolve()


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
    except Partial as exc:
        sys.stderr.write(json.dumps({"error": "partial", "message": f"{exc}: some files were "
                                     "already changed; run the same command again"}) + "\n")
        return 3
    except (InputError, OSError, UnicodeDecodeError) as exc:
        msg = str(exc) if isinstance(exc, InputError) else exc.__class__.__name__
        sys.stderr.write(json.dumps({"error": "bad_input", "message": msg}) + "\n")
        return 1
    print(json.dumps(out, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
