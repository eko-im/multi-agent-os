#!/usr/bin/env python3
"""Contact identity and per-contact erase for owner-style-drafter.

contact_hmac = HMAC-SHA256(key, "owner-style-drafter/contact/v1:" + contact_id), 64 hex
characters. It is computed over the local opaque id, so one person with several addresses has
one value. The key comes only from OWNER_STYLE_DRAFTER_HMAC_KEY.

  hmac    --contact-id ID   print the contact_hmac of a known contact
  resolve                   stdin: every To/Cc/Bcc handle of ONE message, one per line
  erase   --contact-id ID|all [--apply] [--labels-reviewed] [--rules-reviewed]
                            plan by default; --apply changes files; --labels-reviewed says the
                            owner checked the files where only a label, or an id that may be
                            a common word, matched;
                            --rules-reviewed says the same of `rules_to_review_in`
  write   --path P (--append | --expect SHA256|new | --delete --expect SHA256)
                            stdin: the text to add, or the whole new file. Takes the same lock as
                            erase. SHA256 is of the version that was read; "new" = no file yet;
                            --delete is only for outbox drafts

Exit codes: 0 = done, nothing left; 2 = resolve: not attributable, erase: `remaining`,
`label_only`, `rules_to_review_in` or an `unverifiable_*` count needs the owner; 1 = refused,
nothing was changed; 3 = failed part way, run the same command again. Output never contains a handle, a label or message text.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import hmac
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
from collections import Counter
from itertools import chain
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from disclosure_policy import (  # noqa: E402
    InputError, _read_text, _strip_comment, load_optout, parse_yaml_subset,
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
    return _contacts_in(_read_text(str(cfg / "contacts.yaml"), "contacts"))


def _contacts_in(text: str) -> dict:
    contacts = _parse_contacts(text).get("contacts")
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
    if any(not isinstance(c.get("label") or "", str) for c in contacts.values()):
        raise InputError("contacts.yaml: quote every 'label' value")
    if any(not isinstance(m, str) for c in contacts.values() for m in c.get("match") or []):
        raise InputError("contacts.yaml: quote every 'match' value (a bare number loses zeros)")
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


def _items(lines: list[str]) -> list[list[str]]:
    """Split into list items; the first chunk is whatever precedes them. As in Markdown, a
    marker indented up to the item's text is nested, and one to its left is a sibling."""
    out: list[list[str]] = [[]]
    text_at = 4
    for ln in lines:
        m = re.match(r"( *)(?:\d+[.)]|[-*+])\s+", ln)
        if m and len(m.group(1)) < text_at:
            out.append([])
            text_at = m.end()
        out[-1].append(ln)
    return out


def _is_data_row(section: list[str], i: int) -> bool:
    rows = [k for k, ln in enumerate(section) if ln.lstrip().startswith("|")]
    return i in rows[2:]  # header and separator come first


_REF = re.compile(r"\(ledger: *(\d+(?: *, *\d+)*) *\)")
# Template text that mentions the ledger without citing a line.
_TEMPLATE_TEXT = re.compile(r"\(promoted from the edits ledger\)|\{rule\} \(ledger: \{n, n\}\)")


def _cited(text: str) -> tuple[list[set[str]], bool]:
    """(line ids of each "(ledger: 1, 2)", whether the ledger is mentioned in any other way).

    Only the exact form is a reference. No pattern can tell "see ledger entry 1" from ordinary
    text in every case, so the owner reads any other mention."""
    refs = [set(re.findall(r"\d+", r)) for r in _REF.findall(text)]
    return refs, "ledger" in _TEMPLATE_TEXT.sub("", _REF.sub("", text)).casefold()


def erase_from_shared(text: str, h: str, edit_ids: set[str],
                      kept_ids: set[str], rules_only: bool = False,
                      rules_ok: bool = False) -> tuple[str, dict, int, int]:
    """Remove one contact from a global or category profile.

    A block whose contributors cannot be checked is removed too. Any removed block makes every
    pooled field stale: a median cannot be un-pooled. A rule promoted from an erased edit
    (`edit_ids`) goes too. The last two values count references whose source edit cannot be
    established (a line that no longer exists, an id used by two edits) or items that group rules
    of several edits, and texts that mention the ledger in another way or outside a rule. `rules_only` is for another
    contact's own profile, where everything else belongs to that contact.
    """
    n = {"blocks": 0, "exemplars": 0, "provenance_rows": 0, "stale_fields": 0,
         "rules": 0}
    sections = _chunks(text.split("\n"), re.compile(r"## "))
    gone: set[tuple[str, str]] = set()
    unverifiable = to_review = 0

    def not_a_rule(lines: list[str]) -> None:
        nonlocal to_review
        refs, mention = _cited("\n".join(lines))
        to_review += bool(refs) or mention

    for sec in sections:  # before anything is removed; a misplaced rule may be in one of these
        if sec and sec[0].startswith(("## Measured", "## Pooled", "## Exemplars", "## Provenance")):
            not_a_rule(sec)

    for sec in sections:
        if sec and sec[0].startswith("## Measured") and not rules_only:
            head, *blocks = _chunks(sec, re.compile(r"### source:"))
            kept = head
            for b in blocks:
                row = next((r for r in b if re.match(r"\s*\|\s*contacts\b", r)), "")
                listed = _listed((_cells(row) or [""])[-1])
                if listed is None or h in listed:
                    n["blocks"] += 1
                    m = re.match(r"### source:\s*(.*?)\s*·\s*learned_at:\s*(\S+)", b[0])
                    gone.add((m.group(1), m.group(2)) if m else ("", ""))
                else:
                    kept = kept + b
            sec[:] = kept
    for sec in sections:
        title = sec[0] if sec else ""
        if rules_only and title.startswith(("## Pooled", "## Exemplars", "## Provenance")):
            continue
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
            head, *items = _items(sec)
            loose = [ln for ln in head[1:] if ln.strip() and ln.strip().casefold() != "none"]
            head = [ln for ln in head if ln not in loose]
            keep = [it for it in items
                    if h not in (found := _hashes("\n".join(it))) and found]
            n["exemplars"] += len(items) - len(keep) + len(loose)
            sec[:] = head + [ln for it in keep for ln in it]
            if sec[-1].strip():
                sec.append("")
        elif title.startswith("## Rules"):
            kept_rules = []
            for part in _chunks(sec, re.compile(r"#{3,6}\s")):  # a subheading is not a rule's text
                head, *items = _items(part)
                kept_rules += head
                for it in items:
                    # An unindented paragraph after a blank line is a note, not the rule's text.
                    end = next((k for k in range(1, len(it))
                                if it[k][:1].strip() and not it[k - 1].strip()), len(it))
                    refs, mention = _cited("\n".join(it[:end]))
                    not_a_rule(it[end:])
                    to_review += mention
                    cited = {i for r in refs for i in r}
                    hits = [bool(r & edit_ids) for r in refs]
                    # The owner fixes a reused id, grouped rules of several edits, or a missing id
                    # (which does not matter when every reference lists an erased edit).
                    if cited & edit_ids & kept_ids or \
                            not all(hits) and (any(hits) or cited - kept_ids):
                        unverifiable += 1
                        kept_rules += it
                    elif any(hits) and (rules_ok or not mention):
                        n["rules"] += 1
                        kept_rules += it[end - 1:] if end < len(it) else []  # with its blank line
                    else:
                        kept_rules += it
                not_a_rule(head)
            sec[:] = kept_rules
            if sec[-1].strip():
                sec.append("")
        elif not title.startswith(("## Provenance", "## Measured")):
            not_a_rule(sec)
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
    return "\n".join(ln for sec in sections for ln in sec).rstrip("\n") + "\n", n, unverifiable, to_review


def _without_contacts(text: str, ids: set[str]) -> str:
    """contacts.yaml minus `ids` and minus every comment, since a comment may describe a person.
    The other lines keep their source text."""
    lines = [c for c in map(_strip_comment, text.splitlines()) if c.strip()]
    depth = [len(ln) - len(ln.lstrip(" ")) for ln in lines]
    out, inside, child, skipping, seen = [], False, None, False, []
    for ln, d in zip(lines, depth):
        key = ln.strip().split(":", 1)[0].strip('"')
        if d == depth[0]:
            inside, child, skipping = key == "contacts", None, False
            seen.append(("", key))
        elif inside:
            child = d if child is None else child
            if d == child:
                skipping = key in ids
                seen.append(("contacts", key))
        if not skipping:
            out.append(ln)
    new = "\n".join(out) + "\n"
    data = _parse_contacts(text)
    if data.get("contacts"):
        data["contacts"] = {k: v for k, v in data["contacts"].items() if k not in ids} or None
    if len(set(seen)) != len(seen) or _parse_contacts(new) != data:
        raise InputError("contacts.yaml has a repeated key or a layout that is not supported")
    return new


class Tree:
    """Every file and folder under the roots. Anything that cannot be read stops the run."""

    def __init__(self, *roots: Path):
        self.text: dict[Path, str] = {}
        self.folders: list[Path] = []
        self.not_utf8: set[Path] = set()
        self.roots = roots
        for root in roots:
            for folder, dirs, files in os.walk(root, onerror=self._stop):
                for name in dirs + files:
                    p = Path(folder, name)
                    if p.is_symlink():
                        raise InputError("a symbolic link was found under the config or state folder")
                    if name in dirs:
                        self.folders.append(p)
                    else:
                        self._read(p)

    @staticmethod
    def _stop(exc: OSError):
        raise InputError("a folder under the config or state folder cannot be read") from exc

    def _read(self, p: Path) -> None:
        raw = p.read_bytes()
        try:
            if b"\0" in raw:  # UTF-16 without a BOM is valid UTF-8, but hides every word
                raise ValueError
            self.text[p] = raw.decode("utf-8")
        except ValueError:  # searchable text only; such a file is never rewritten
            self.not_utf8.add(p)
            self.text[p] = raw.decode("utf-8", "replace") + "\n" + \
                raw.replace(b"\0", b"").decode("latin-1")

    def as_wide(self, p: Path):
        """A file that is not UTF-8, read as UTF-16 and UTF-32, one at a time: only for finding
        names, never parsed. A name glued to other letters in a binary file can still be missed."""
        if p in self.not_utf8:
            raw = p.read_bytes()
            for enc, width in (("utf-16-le", 2), ("utf-16-be", 2), ("utf-32-le", 4), ("utf-32-be", 4)):
                for start in range(width):
                    yield raw[start:].decode(enc, "replace")

    def rel(self, p: Path) -> str:
        return str(next(p.relative_to(r) for r in self.roots if r in p.parents))


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", text).casefold())


def _plain(text: str) -> str:
    """For labels: no accents, no case, any run of spaces or line breaks as one space."""
    nfkd = unicodedata.normalize("NFKD", text.casefold())
    return " ".join("".join(c for c in nfkd if not unicodedata.combining(c)).split())


def _any_of(words) -> re.Pattern:
    # "_" is not part of a word here: "_Ana_" is emphasis.
    alts = "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)) or "(?!)"
    return re.compile(rf"(?<![^\W_])(?:{alts})(?![^\W_])")


# Epoch seconds, milliseconds or microseconds (2023 to 2033), or a date with an optional time
# written with one separator. Other long numbers may be phone numbers.
_DRAFT_TS = re.compile(
    r"outbox/(?:1[789]\d{8}(?:\d{3}){0,2}|20\d\d-?[01]\d-?[0-3]\d(?:"
    r"t?[0-2]\d([:.-]?)[0-5]\d(?:\1[0-5]\d(?:[.,]?\d{3}(?:\d{3})?)?)?"
    r"|[ _-][0-2]\d([:.-]?)[0-5]\d(?:\2[0-5]\d(?:[.,]\d{3}(?:\d{3})?)?)?)?z?)(?!\d)")


# The documented id form (c-0007). Any other id may be a common word such as "contacts".
_OPAQUE_ID = re.compile(r"[a-z]+-\d+")


class Names:
    """Finds which contacts a text names. Ids, hashes and handles are certain and are matched
    together, longest first, so "c-1" is not found in "c-1-x". Labels are searched apart: they
    may be common words, and one label may contain another contact's name."""

    def __init__(self, contacts: dict, hashes: dict[str, str]):
        self.owner = {h: {cid} for h, cid in hashes.items()}
        for cid in contacts:
            self.owner.setdefault(_norm(cid), set()).add(cid)
        self.records = set(self.owner)  # ids and hashes say whose record it is
        handles = {(cid, _norm(h)) for cid, c in contacts.items() for h in _handles(c)}
        for cid, handle in handles:
            self.owner.setdefault(handle, set()).add(cid)
        self.words = {(cid, _norm(cid)) for cid in contacts
                      if not _OPAQUE_ID.fullmatch(_norm(cid))} - handles
        labels = {cid: _plain(str(c.get("label") or "")) for cid, c in contacts.items()}
        self.labels = {cid: v for cid, v in labels.items() if v and "{" not in v}
        self.certain = _any_of(self.owner)
        self.in_paths = self._path_pattern(set(self.labels))
        self.by_ids: dict[frozenset, re.Pattern] = {}

    def record_owners(self, text: str) -> set[str]:
        found = set(self.certain.findall(_norm(text))) & self.records
        return {c for w in found for c in self.owner[w]}

    def _label_pattern(self, ids: set[str]) -> re.Pattern:
        key = frozenset(ids)
        if key not in self.by_ids:
            self.by_ids[key] = _any_of({v for cid, v in self.labels.items() if cid in ids})
        return self.by_ids[key]

    def _path_pattern(self, ids: set[str]) -> re.Pattern:
        # A file name may write "Beto Exemplo" as "Beto_Exemplo", and the reverse.
        words = [[w for w in re.split(r"[ _]+", v) if w]
                 for cid, v in self.labels.items() if cid in ids]
        alts = "|".join(sorted(("[ _]+".join(map(re.escape, w)) for w in words if w),
                               key=len, reverse=True)) or "(?!)"
        return re.compile(rf"(?<![^\W_])(?:{alts})(?![^\W_])")

    def mentions(self, text: str, ids: set[str], path: bool = False) -> str:
        """'' when the text names none of `ids`; 'label' when only a label matched, or an id that
        may be a common word."""
        hits = {(cid, w) for w in set(self.certain.findall(_norm(text)))
                for cid in self.owner[w] & ids}
        if hits - self.words:
            return "sure"
        labels = self._path_pattern(ids) if path else self._label_pattern(ids)
        return "label" if hits or labels.search(_plain(text)) else ""

    def mask(self, rel: str) -> str:
        rel = HMAC_RE.sub("<contact>", self.certain.sub("<contact>", _norm(rel)))
        rel = re.sub(r"(?<![^\s/<>])[^\s/<>]+@[^\s/<>]+", "<unknown>", rel)  # not in contacts.yaml
        ts = _DRAFT_TS.match(rel)  # stays readable, so the owner can find the draft
        cut = ts.end() if ts else 0
        rel = rel[:cut] + re.sub(
            r"\+?\(?\d(?:[\s()._\-\u2010-\u2015\u2212]*\d){9,}", "<unknown>", rel[cut:])
        parts = [(x, _plain(x)) for x in rel.split("/")]
        return "/".join(self.in_paths.sub("<contact>", y) if self.in_paths.search(y) else x
                        for x, y in parts)


def _first_line(lines: list[str]) -> str:
    return next((ln for ln in lines if ln.strip()), "")


def _line_id(line: str, names: Names) -> set[str]:
    """The id in "- <n> <contact> <edit>". Any other leading number is part of the edit."""
    m = re.match(r"\s*[-*+]\s+(\d+)\s+(\S+)", line)
    return {m.group(1)} if m and names.record_owners(m.group(2)) else set()


def _erase_edits(text: str, names: Names, target: str,
                 others: set[str]) -> tuple[str, int, int, set[str]]:
    """(new text, removed, unverifiable, line ids removed). An entry belongs to the contact it
    names; one that names nobody belongs to the headings above it, by level. When the owner of
    any entry is in doubt the text is returned unchanged, so a second run finds the same doubt."""
    out, removed, unverifiable, ids = [], 0, 0, set()
    above: list[tuple[int, set[str]]] = []
    for sec in _chunks(text.split("\n"), re.compile(r"#{1,6}\s")):
        m = re.match(r"(#{1,6})\s", sec[0]) if sec else None
        if m:
            level = len(m.group(1))
            above = [a for a in above if a[0] < level] + [(level, names.record_owners(sec[0]))]
        inherited = {c for _, owners in above for c in owners}
        head, *items = _items(sec[1:] if m else sec)
        kept: list[str] = []
        for i, entry in enumerate([head, *items]):
            body = "\n".join(entry)
            if not body.strip():
                kept += entry
                continue
            own = names.record_owners(body)
            named = own or inherited
            if named == {target} and not (inherited and not own and names.mentions(body, others)):
                removed += 1
                ids |= _line_id(_first_line(entry), names)
                continue
            # In doubt: nobody named, or both the target and someone else are involved.
            keyed = own and names.record_owners(" ".join(body.split()[:3])) == own
            unverifiable += not named or (target in inherited | own and not keyed)
            kept += entry
        if m and names.record_owners(sec[0]) == {target}:
            if any(ln.strip() for ln in kept):  # still separates what follows from what precedes
                out += [f"{m.group(1)} (erased contact)"] + kept
        else:
            out += (sec[:1] if m else []) + kept
    if unverifiable:
        return text, 0, unverifiable, set()
    return "\n".join(out).rstrip("\n") + "\n", removed, 0, ids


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
            try:
                os.replace(*ready[0])
            except OSError as exc:
                if len(ready) < len(writes):  # an earlier file was already swapped in
                    raise Partial(exc.__class__.__name__) from exc
                raise
            ready.pop(0)
    finally:
        for tmp, _ in ready:
            with contextlib.suppress(OSError):  # must not hide Partial; the next run removes it
                os.unlink(tmp)


def _check_records(tree: Tree, profiles: Path, drafts: list[Path], owners: list, known: set[str]):
    """Refuse when a stored record cannot be tied to a contact: guessing would report success
    and leave that data behind. A rotated or wrong key, or the format before 0.3.0, ends here."""
    stored = set(owners)
    for p, text in tree.text.items():
        if profiles in p.parents:
            stored |= _hashes(text).union(*map(_hashes, tree.as_wide(p)))
    for p in drafts:
        found = _hashes(p.name)
        if not found:
            raise InputError("an outbox file name has no contact hash; rename it "
                             "'<ts>-<contact_hmac>.md' or delete it")
        stored |= found
    if stored - known:
        raise InputError("stored contact hashes do not match contacts.yaml under this key; "
                         "load the right key, or use 'all'")


def _ledger_owners(rows: list[str]) -> list[str]:
    try:
        return [json.loads(r)["contact_hmac"].lower() for r in rows]
    except (json.JSONDecodeError, KeyError, TypeError, AttributeError):
        raise InputError("ledger.jsonl has a line without a readable contact_hmac") from None


def erase(cfg: Path, state: Path, target: str, apply: bool, labels_ok: bool,
          rules_ok: bool = False) -> tuple[int, dict]:
    tree = Tree(cfg, state)  # first: whatever is read later and differs from it stops the run
    files = tree.text
    contacts = load_contacts(cfg)
    everyone = target == "all"
    if not everyone and target not in contacts:
        raise InputError("unknown contact id")
    ids = set(contacts) if everyone else {target}
    optout, book = state / "optout.jsonl", cfg / "contacts.yaml"
    if not optout.is_file():
        raise InputError("optout.jsonl is missing; opt-outs cannot be checked")
    if not {book, optout} <= files.keys():
        raise InputError("contacts.yaml or optout.jsonl disappeared during the run")
    # Someone who opted out must still be recognized later, so their contact entry stays. Read
    # after the snapshot: an opt-out added later is a change, and stops the run below.
    keep = {cid for cid in ids if load_optout(str(optout), cid)}
    profiles, outbox = cfg / "profiles", state / "outbox"
    ledger, edits = state / "ledger.jsonl", state / "edits-ledger.md"
    finder = [p for p in files if p.name == ".DS_Store"]  # a cache that may hold file names
    drafts = [p for p in files if outbox in p.parents and p not in finder]
    by_hash = {} if everyone else {contact_hmac(cid): cid for cid in contacts}
    names = Names(contacts, by_hash)
    writes: dict[Path, str] = {}
    report: dict = {"target": target, "applied": apply, "shared_profiles": {},
                    "unverifiable_edit_entries": 0, "unverifiable_rules": 0,
                    "rules_to_fix_in": [], "rules_to_review_in": [],
                    "contact_entries_kept_for_optout": sorted(keep)}

    mark, contact_mark = state / LAST_ID, state / LAST_CONTACT
    reserved = _reserve(files.get(contact_mark), _numbers(ids - keep), LAST_CONTACT)
    if everyone:
        if edits in files:
            writes[mark] = _reserve(files.get(mark), _edit_ids(files[edits], contacts))
        deletes = [p for p in files if profiles in p.parents or outbox in p.parents
                   or p in (ledger, edits) or p in finder]
    else:
        h = contact_hmac(target)
        rows = [r for r in files.get(ledger, "").split("\n") if r.strip()]
        owners = _ledger_owners(rows)
        _check_records(tree, profiles, drafts, owners, set(by_hash))
        deletes = finder + [p for p in drafts if h in _hashes(p.name)]
        deletes += [p for p in files
                    if profiles / "contacts" in p.parents and p.name == f"{target}.md"]
        new_edits, edit_ids, kept_ids = None, set(), set()
        if edits in files:
            new, gone, unknown, edit_ids = _erase_edits(files[edits], names, target,
                                                        set(contacts) - ids)
            report["edit_entries"], report["unverifiable_edit_entries"] = gone, unknown
            new_edits = new if new != files[edits] else None
            for ln in new.split("\n"):
                kept_ids |= _line_id(ln, names)
        for p, text in files.items():
            if profiles not in p.parents or p in deletes:
                continue
            rel = p.relative_to(profiles)
            own = rel.parts[0] == "contacts"  # an edit may be promoted to any profile
            if p.suffix == ".md" and str(rel.parent) in (".", "categories", "contacts"):
                new, counts, unknown, mentions = erase_from_shared(
                    text, h, edit_ids, kept_ids, own, rules_ok)
            else:  # not a documented profile: read it, never edit it
                refs, mention = _cited(text)
                new, counts, unknown = text, {}, int(any(r & edit_ids for r in refs))
                mentions = int(bool(refs) or mention)
            if own:  # ids are not private; any other name may be a handle
                known = len(rel.parts) == 2 and p.suffix == ".md" and p.stem in contacts
                shown = str(rel) if known else "contacts/<unknown>"
            else:
                shown = names.mask(str(rel))
            report["unverifiable_rules"] += unknown
            if unknown:
                report["rules_to_fix_in"].append(shown)
            if mentions:
                report["rules_to_review_in"].append(shown)
            if any(counts.values()):
                writes[p] = new
                seen = report["shared_profiles"].setdefault(shown, dict.fromkeys(counts, 0))
                for key, v in counts.items():
                    seen[key] += v
        kept = [r for r, o in zip(rows, owners) if o != h]
        report["ledger_lines"] = len(rows) - len(kept)
        if len(kept) != len(rows):
            writes[ledger] = "".join(r + "\n" for r in kept)
        if report["unverifiable_rules"] or (report["rules_to_review_in"] and not rules_ok):
            # The edits are the evidence; keep them for the rerun.
            new_edits, report["edit_entries"] = None, 0
        if new_edits is not None:  # after the profiles: they need its line ids on a rerun
            writes[mark] = _reserve(files.get(mark), _edit_ids(files[edits], contacts))
            writes[edits] = new_edits

    new_book = _without_contacts(files[book], ids - keep)
    if bad := tree.not_utf8 & {book, optout, *writes}:
        raise InputError("a file that must be rewritten is not UTF-8 or has a NUL byte: " +
                         ", ".join(sorted(
                             "profiles/contacts/<unknown>"
                             if profiles / "contacts" in p.parents and p.stem not in contacts
                             else names.mask(tree.rel(p)) for p in bad)))

    def remaining(tree: Tree, paths: dict[Path, str]) -> tuple[list[str], list[str]]:
        """(certain, label only): what still names an erased contact, in its name or text."""
        found: dict[str, list[str]] = {"sure": [], "label": []}
        for p, text in [*paths.items(), *((f, "") for f in tree.folders)]:
            rel = tree.rel(p)
            who = ids
            if p == book:  # judged by its final content, where a kept entry is allowed
                text, who = new_book, ids - keep
            elif p == optout or p in (mark, contact_mark) and _MARK.fullmatch(text):  # a number names nobody
                continue
            kinds = {names.mentions(rel, who, path=True)}
            for t in chain((rel, text), tree.as_wide(p)):
                kinds.add(names.mentions(t, who))
                if everyone and _hashes(t):  # no key needed to see a hash
                    kinds.add("sure")
            kind = "sure" if "sure" in kinds else "label" if "label" in kinds else ""
            if kind:
                found[kind].append(names.mask(rel))
        return sorted(found["sure"]), sorted(found["label"])

    def judge(tree: Tree, paths: dict[Path, str]) -> bool:
        sure, label = remaining(tree, paths)
        report["remaining"], report["label_only"] = sure, label
        return not (sure or report["unverifiable_edit_entries"]
                    or report["unverifiable_rules"] or (label and not labels_ok)
                    or (report["rules_to_review_in"] and not rules_ok))

    deletes = list(dict.fromkeys(deletes))
    report["files_deleted"] = len(deletes)
    clean = judge(tree, {p: writes.get(p, t) for p, t in files.items() if p not in deletes})
    if apply:
        # The lock keeps other runs out; this catches an editor that does not take it.
        if Tree(cfg, state).text != files:
            raise InputError("a file changed during the run; run the same command again")
        try:
            _replace_all(writes)
            for p in deletes:
                p.unlink()
            now = Tree(cfg, state)
            clean = judge(now, now.text)
            # The entry goes last, and only when nothing else is left, so a run can be repeated.
            expected = {p: t for p, t in {**files, **writes}.items() if p not in deletes}
            if clean and Tree(cfg, state).text != expected:  # read again: the search takes time
                raise InputError("changed during the run")
            if clean and new_book != files[book]:
                _replace_all({contact_mark: reserved, book: new_book})
        except (OSError, InputError) as exc:
            raise Partial(exc.__class__.__name__) from exc
    report["contact_entries_removed"] = len(ids - keep) if clean else 0
    return (0 if clean else 2), report


LOCK_WAIT = 10.0  # seconds


@contextlib.contextmanager
def _locked(cfg: Path, state: Path):
    """One writer at a time: erase --apply and write hold this on both folders. It leaves no file
    behind, and the system releases it when the process ends."""
    fds: list[int] = []
    limit = time.monotonic() + LOCK_WAIT
    try:
        for folder in sorted({cfg, state}):
            try:
                fds.append(os.open(folder, os.O_RDONLY | os.O_DIRECTORY))
            except OSError:
                raise InputError("the config or state folder cannot be opened") from None
            while True:
                try:
                    fcntl.flock(fds[-1], fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= limit:
                        raise InputError("another run is writing; try again") from None
                    time.sleep(0.05)
        for folder in {cfg, state}:  # copies left by a run that was killed
            for where, _, files in os.walk(folder):
                for name in files:
                    if re.fullmatch(r"\.erase-[a-z0-9_]{8}", name):
                        os.unlink(os.path.join(where, name))
        yield
    finally:
        for fd in fds:
            os.close(fd)


_CFG_FILE = re.compile(r"contacts\.yaml|profiles/(?:global|categories/[\w-]+|contacts/[\w-]+)\.md")
_STATE_FILE = re.compile(r"optout\.jsonl|ledger\.jsonl|edits-ledger\.md|outbox/[^/\\\0]+\.md")


def _edit_owners(text: str, contacts: dict) -> list[tuple[str, str]]:
    """(line id, contact hash or id) of every edit. As in erase, only the first line of an item
    counts, and only when a contact follows the number: "- <n> <contact> <edit>"."""
    known, found = _any_of({_norm(cid) for cid in contacts}), []
    for sec in _chunks(text.split("\n"), re.compile(r"#{1,6}\s")):
        for item in _items(sec[1:] if sec and re.match(r"#{1,6}\s", sec[0]) else sec):
            m = re.match(r"\s*[-*+]\s+(\d+)\s+(\S+)", _first_line(item))
            who = m and (HMAC_RE.search(m[2]) or known.search(_norm(m[2])))
            if who:
                found.append((m[1], who[0].lower()))
    return found


def _edit_ids(text: str, contacts: dict) -> Counter:
    return Counter(i for i, _ in _edit_owners(text, contacts))


LAST_ID = "last-edit-id"  # in $STATE: the highest line id in use when an edit was removed


_MARK = re.compile(r"[0-9]{1,18}\s*")


def _last_id(text: str | None, name: str = LAST_ID) -> int:
    if text is None:
        return 0
    if not _MARK.fullmatch(text):
        raise InputError(f"{name} is damaged; replace it with one number, at or above every "
                         "id of that kind ever used")
    return int(text)


def _reserve(mark: str | None, ids, name: str = LAST_ID) -> str:
    """The new content of LAST_ID or LAST_CONTACT: a removed id must never be given again, or late
    data of an erased contact would count as someone else's. A longer id is refused by write."""
    return f"{max([_last_id(mark, name), *(int(i) for i in ids if len(i) <= 18)])}\n"


LAST_CONTACT = "last-contact-id"  # in $STATE: the highest n of a removed contact id "c-<n>"
_CONTACT_ID = re.compile(r"c-([0-9]{1,18})")


def _numbers(cids) -> list[str]:
    return [m[1] for cid in cids if (m := _CONTACT_ID.fullmatch(cid))]


def _bare(line: str) -> str:
    """A YAML line without its comment and quoted values; a quoted key loses only the quotes."""
    return re.sub(r"([\"'])(.*?)\1(\s*:)?", lambda m: m[2].strip() + ":" if m[3] else "",
                  _strip_comment(line))


def _keys(text: str) -> Counter:
    """How often each mapping key appears, at any depth, even where the parser would miss it."""
    return Counter(k for ln in text.splitlines()
                   for k in re.findall(r"(?:^|[{\[,]|-\s)\s*([\w-]+)\s*:(?=[\s{\[]|$)", _bare(ln)))


def _repeats_a_key(text: str) -> bool:
    """Whether one mapping has a key twice, as when the id line between two entries is deleted. The
    parser keeps only the last one."""
    above, seen = [], set()
    for ln in text.splitlines():
        if m := re.match(r"( *)([^\s:][^:]*?)\s*:(?:\s|$)", _bare(ln)):
            above = [a for a in above if a[0] < len(m[1])] + [(len(m[1]), m[2])]
            if tuple(above) in seen:
                return True
            seen.add(tuple(above))
    return False


def _misplaced(text: str) -> dict[tuple, str]:
    """Where a readable file may hold an entry outside its place, and the content there."""
    data = _parse_contacts(text)
    found = {(k,): repr(v) for k, v in data.items() if k != "contacts"}
    for cid, contact in (data.get("contacts") or {}).items():
        if any(_CONTACT_ID.fullmatch(k) for k in contact):
            found[cid,] = repr(contact)
        for k, v in contact.items():
            if k == "match" and any(
                    re.search(r":\s|\{", re.sub(r"\{\w+\}", "", str(x))) for x in v or []):
                found[cid, k] = repr(v)
            if isinstance(v, dict) or isinstance(v, str) and v[:1] in ("{", "[") \
                    or k != "match" and isinstance(v, list) and any(":" in str(x) for x in v):
                found[cid, k] = repr(v)
    return found


def _visible_ids(text: str) -> Counter:
    """How often each "c-<n>" appears outside comments and quoted values, for a damaged file."""
    return Counter(k for ln in text.splitlines()
                   for k in re.findall(r"(?<![\w-])c-\d+(?![\w-])", _bare(ln)))


def _leading_ids(text: str) -> Counter:
    """How often each "c-<n>" starts a line, where an entry may have lost its colon."""
    return Counter(m[1] for ln in text.splitlines()
                   if (m := re.match(r"\W*(c-\d+)(?![\w-])", _strip_comment(ln))))


def _rule_ids(text: str) -> set[str]:
    return {i for ref in _REF.findall(text) for i in re.findall(r"\d+", ref)}


def _new_rule_ids(old: str, new: str) -> set[str]:
    """Edits cited by lines that the old text does not have under the same headings, at every
    level. A renumbered list item is the same line."""
    def lines(t: str) -> Counter:
        found, above = Counter(), ()
        for ln in map(str.strip, t.split("\n")):
            if m := re.match(r"(#{1,6})\s", ln):
                above = (*(a for a in above if a[0] < len(m[1])), (len(m[1]), _norm(ln)))
            found[above, re.sub(r"^\d+([.)])", r"1\1", ln)] += 1
        return found
    return {i for _, ln in lines(new) - lines(old) for i in _rule_ids(ln)}


# A contact id where an edit or a heading says whose it is.
_EDIT_CONTACT = re.compile(
    r"^\s*(?:#{1,6}\s.*?|[-*+]\s+(?:\d+\s+)?[^\w\s]*)(?<![\w-])(c-\d+)(?![\w-])")


def _edit_contacts(text: str) -> Counter:
    return Counter((m[1], ln) for ln in _norm(text).split("\n") if (m := _EDIT_CONTACT.match(ln)))


def _have_records(cfg: Path, state: Path, cids: set[str]) -> bool:
    """Whether a profile, draft, ledger line or edit still belongs to one of these contacts."""
    tree, stored = Tree(cfg, state), set()
    known = _any_of({_norm(cid) for cid in cids})
    for p, text in tree.text.items():
        stored |= _hashes(p.name + "\n" + text).union(*map(_hashes, tree.as_wide(p)))
        if p.parent == cfg / "profiles/contacts" and p.stem in cids \
                or p == state / "edits-ledger.md" and known.search(_norm(text)):
            return True
    return bool(stored and stored & {contact_hmac(cid) for cid in cids})


def _has_state(cfg: Path, state: Path) -> bool:
    """Whether the skill was already in use, so that a missing optout.jsonl is a loss. The name of
    a contact profile or a draft says whose it is, even when the file is empty."""
    kept = ("ledger.jsonl", "edits-ledger.md", LAST_ID, LAST_CONTACT)
    return any(not p.name.startswith(".") and (
        p.parent == cfg / "profiles/contacts" or state / "outbox" in p.parents
        or bool(text.strip()) and (cfg / "profiles" in p.parents
                                   or p.parent == state and p.name in kept))
        for p, text in Tree(cfg, state).text.items())


def _no_emphasis(text: str) -> str:
    """"_c-0001_" is emphasis, but an id may end in "_": only a pair around a word is removed."""
    return re.sub(r"(?<![^\W_])(_+)([^\W_].*?)\1(?![\w-])", r"\2", text)


def _owns(title: str, ids: set[str]) -> bool | None:
    """Whether a heading names a known contact as the owner of the edits below it. None when it
    names nobody, so that the heading above it decides."""
    if named := set(re.findall(r"(?<![\w-])c-\d+(?![\w-])", title)):
        return named <= ids
    first = re.match(r"[\w-]+", title)
    return True if _hashes(title) or first and first[0] in ids else None


def _orphans(cfg: Path, state: Path, contacts: dict) -> list[str]:
    """Where a stored record belongs to none of these contacts, or does not say whose it is. The ledger may be damaged too, so
    its lines are searched and not parsed."""
    tree, ids = Tree(cfg, state), {_norm(cid) for cid in contacts}
    where: dict[str, set[str]] = {}  # place -> hashes that own a record there
    found = set()
    for p, text in tree.text.items():
        if p.name == ".DS_Store":
            continue
        if p == state / "ledger.jsonl":
            where["ledger.jsonl"] = set()
            for ln in filter(str.strip, text.split("\n")):
                owner = re.findall(r'"contact_hmac"\s*:\s*"([0-9a-fA-F]{64})"', ln)
                where["ledger.jsonl"].update(h.lower() for h in owner)
                if not owner:  # it may be about the contact that is being lost
                    found.add("ledger.jsonl")
        elif state / "outbox" in p.parents:
            where.setdefault("outbox", set()).update(_hashes(p.name))
            if not _hashes(p.name) and not p.name.startswith("."):
                found.add("outbox")
        elif p == state / "edits-ledger.md":
            where["edits-ledger.md"] = _hashes(text).union(*map(_hashes, tree.as_wide(p)))
            above: list[tuple[int, bool | None]] = []  # as in erase, a heading owns what is below
            for sec in _chunks(text.split("\n"), re.compile(r"#{1,6}\s")):
                titled = bool(sec and re.match(r"#{1,6}\s", sec[0]))
                title = re.sub(r"^\W+|\W+$", "", _norm(sec[0])) if titled else ""
                title = _no_emphasis(title)
                if titled:
                    level = len(sec[0]) - len(sec[0].lstrip("#"))
                    above = [a for a in above if a[0] < level]
                    above.append((level, _owns(title, ids)))
                if (m := re.match(r"c-\d+(?![\w-])", title)) and m[0] not in ids:
                    found.add("edits-ledger.md")
                heir = next((owned for _, owned in reversed(above) if owned is not None), None)
                for item in _items(sec[1:] if titled else sec):
                    m = re.match(r"\s*[-*+]\s+(\d+\s+)?(\S+)", _first_line(item))
                    if not m:
                        continue
                    raw = _norm(m[2])  # may be decorated: "[c-0001](contact)"
                    # An id never starts with "_": what is left there opens a longer italic phrase.
                    who = re.sub(r"(?<![\w-])_+", "", _no_emphasis(raw))
                    exact, word = (re.search(r"[^\W_][\w-]*", t) for t in (raw, who))
                    first = exact[0] if exact and exact[0] in ids else word[0] if word else ""
                    cids = set(re.findall(r"(?<![\w-])c-\d+(?![\w-])", who))
                    named = cids or first in ids or _hashes(who)
                    if cids - ids or first.endswith("_") and first not in ids \
                            or not named and (heir is False or (m[1] and heir is None)):
                        found.add("edits-ledger.md")
        elif cfg / "profiles" in p.parents:
            if p.parent == cfg / "profiles/contacts" and p.stem not in contacts:
                found.add("profiles/contacts")
            where.setdefault("profiles", set()).update(
                _hashes(text).union(*map(_hashes, tree.as_wide(p))))
    if any(where.values()):
        known = {contact_hmac(cid) for cid in contacts}
        found |= {place for place, hashes in where.items() if hashes - known}
    return sorted(found)


def write(cfg: Path, state: Path, rel: str, text: str, append: bool, expect: str | None,
          delete: bool = False, restore: frozenset = frozenset(),
          records_ok: bool = False) -> dict:
    """Add to, replace or delete one documented file. The caller holds the lock."""
    root = cfg if _CFG_FILE.fullmatch(rel) else state if _STATE_FILE.fullmatch(rel) else None
    if root is None:
        raise InputError("--path is not a documented contacts, profile, ledger or outbox file")
    if append == bool(expect):
        raise InputError("use either --append or --expect")
    if rel == "optout.jsonl" and not append:
        raise InputError("optout.jsonl only accepts --append")
    if (restore or records_ok) and rel != "contacts.yaml":
        raise InputError("--restore and --records-reviewed are only for contacts.yaml")
    p = root / rel
    if p.resolve() != p:
        raise InputError("a symbolic link was found under the config or state folder")
    old = p.read_bytes() if p.exists() else None
    if delete:
        if not rel.startswith("outbox/") or append or text:
            raise InputError("--delete takes only an outbox draft and --expect, with empty stdin")
        if old is None or expect != hashlib.sha256(old).hexdigest():
            raise InputError("the file changed since it was read; read it again")
        p.unlink()
        return {"deleted": True}
    added = text
    if append:
        if old is None:
            raise InputError("the file to append to does not exist; use --expect new")
        before = old.decode("utf-8")
        text = before + ("\n" if before and not before.endswith("\n") else "") + added
    elif expect != ("new" if old is None else hashlib.sha256(old).hexdigest()):
        raise InputError("the file changed since it was read; read it again")
    # The last row of a ledger can be removed, which leaves it empty.
    may_empty = old is not None and not append and rel in ("ledger.jsonl", "edits-ledger.md")
    if "\0" in added or not added.strip() and not may_empty:
        raise InputError("the text is empty or has a NUL byte")
    text = text.rstrip("\n") + "\n" if text.strip() else ""
    changes = {p: text}
    if rel == "contacts.yaml":
        new = _contacts_in(text)
        _without_contacts(text, set())  # refuses a repeated id, which the parser would merge
        resolve(new, [])  # refuses one address in two contacts
        optout = state / "optout.jsonl"
        was = (old or b"").decode("utf-8", "replace")
        try:
            before = _contacts_in(old.decode("utf-8")) if old else {}
            had, readable = set(before), True
        except (InputError, UnicodeDecodeError):  # being repaired: only the text tells
            before, had, readable = {}, set(_keys(was)), False
        # Any key that disappears may have been an entry: a damaged id line can still parse.
        lost_keys = set() if append else set(_keys(was) - _keys(text))
        seen = set(lost_keys)
        if not readable:  # a mention in the new text does not keep an entry
            seen |= set(_visible_ids(was) - _visible_ids(text))
            seen |= set(_leading_ids(was) - _leading_ids(text) - _keys(text))
        gone = {k for k in seen if _CONTACT_ID.fullmatch(k)} - set(new)
        if readable and not append:
            gone |= had - set(new)
        # The lines of an entry whose id line was deleted may go to a new id or to another entry.
        owner = {h: cid for cid, c in before.items() for h in _handles(c)}
        moved = any(owner.get(h, cid) != cid for cid, c in new.items() for h in _handles(c))
        moved |= any(before[cid].keys() - new[cid].keys() for cid in before.keys() & new.keys())
        was_label, now_label = ({cid: _plain(c.get("label") or "") for cid, c in book.items()}
                                for book in (before, new))
        left = {v for cid, v in was_label.items() if v and now_label.get(cid) != v}
        moved |= any(v in left and was_label.get(cid) != v for cid, v in now_label.items())
        # An entry in the wrong place is not in `before`: compare whatever may hold one.
        hidden = readable and old and bool(_misplaced(was).items() - _misplaced(text).items())
        lossy = not append and (not old or not readable or moved or hidden or _repeats_a_key(was)
                                or bool(lost_keys or gone or set(new) - had))
        if lossy and (optout.is_file() or old or _has_state(cfg, state)):
            if not optout.is_file():
                raise InputError("optout.jsonl is missing; opt-outs cannot be checked; ask the owner "
                                 "to restore it from a backup, or, without one, to create an empty "
                                 "file as in setup and record the known opt-outs again")
            recorded = set()
            for ln in filter(str.strip, _read_text(str(optout), "optout").splitlines()):
                try:
                    cid = json.loads(ln)["contact_id"]
                except (json.JSONDecodeError, KeyError, TypeError):
                    cid = None
                if not isinstance(cid, str):  # it may be about an entry that is being lost
                    raise InputError("optout.jsonl has a line that cannot be read; ask the owner to "
                                     "repair that line by hand")
                recorded.add(cid)
            out = [cid for cid in sorted(recorded - set(new)) if load_optout(str(optout), cid)]
            if out:
                shown = ", ".join(cid if ID_RE.fullmatch(cid) else "<invalid id>" for cid in out[:5])
                raise InputError(f"the entry of a contact who opted out must stay: {shown}; if it was "
                                 "lost, put it back with --restore <id>")
        mark = state / LAST_CONTACT
        last = mark.read_text(encoding="utf-8", errors="replace") if mark.exists() else None
        if restore - set(new):
            raise InputError("--restore names an id that is not in the new text")
        if any(not _CONTACT_ID.fullmatch(cid) or int(cid[2:]) <= _last_id(last, LAST_CONTACT)
               for cid in set(new) - had - restore):
            free = _reserve(last, _numbers(new.keys() & had), LAST_CONTACT).strip()
            raise InputError(f"a new contact id must be c-<number>, above {free}; if the entry was "
                             "lost and is the same person, repeat with --restore <id>")
        fresh = set(new) - had - restore
        if fresh and _have_records(cfg, state, fresh):
            raise InputError("a new contact id already has stored records; use another id, or if the "
                             "entry was lost and is the same person, repeat with --restore <id>")
        if gone and _have_records(cfg, state, gone):
            raise InputError("a removed contact still has stored records; keep the entry and use "
                             "'erase' to remove the contact")
        if lossy and not records_ok and (places := _orphans(cfg, state, new)):
            raise InputError(f"stored records match no contact in the new text, or do not say whose they are ({', '.join(places)}); "
                             "put the missing entry back or load the right key; if the owner "
                             "confirms that no entry is missing, repeat with --records-reviewed")
        if lost := _numbers(gone):
            changes = {mark: _reserve(last, lost, LAST_CONTACT), p: text}
    else:  # a contact erased meanwhile must not come back through a late write
        contacts = load_contacts(cfg)
        rows = [ln for ln in added.split("\n") if ln.strip()]
        # A ledger line also has sent_text_hash, so there only contact_hmac names a contact.
        stored = _hashes(rel) | set(_ledger_owners(rows) if rel == "ledger.jsonl" else _hashes(added))
        if stored and stored - {contact_hmac(cid) for cid in contacts}:
            raise InputError("the text or file name has the hash of an unknown contact")
        if rel.startswith("profiles/contacts/") and p.stem not in contacts:
            raise InputError("unknown contact id")
        if rel == "edits-ledger.md":  # two runs may have picked the same next id
            named = _edit_contacts(text) - _edit_contacts((old or b"").decode("utf-8", "replace"))
            if {cid for cid, _ in named} - {_norm(cid) for cid in contacts}:
                raise InputError("an edit names an unknown contact id")
            before_ids = _edit_ids((old or b"").decode("utf-8", "replace"), contacts)
            now_ids, mark = _edit_ids(text, contacts), state / LAST_ID
            last = mark.read_text(encoding="utf-8", errors="replace") if mark.exists() else None
            if any(len(i) > 18 for i in now_ids.keys() - before_ids.keys()):
                raise InputError("an edit id has more than 18 digits")
            if any(n > max(1, before_ids[i]) or not before_ids[i] and int(i) <= _last_id(last)
                   for i, n in now_ids.items()):
                free = _reserve(last, before_ids).strip()
                raise InputError(f"an edit id is already used; use one above {free}")
            hashed = {_norm(cid): cid for cid in contacts}
            was_of, now_of = ({(i, contact_hmac(hashed[w]) if w in hashed else w)
                               for i, w in _edit_owners(t, contacts)}
                              for t in ((old or b"").decode("utf-8", "replace"), text))
            if any(i in before_ids for i, _ in now_of - was_of):
                raise InputError("an edit id cannot move to another contact; use a new id")
            if before_ids.keys() - now_ids.keys():
                changes = {mark: _reserve(last, before_ids), p: text}
        if rel.startswith("profiles/"):
            edits = state / "edits-ledger.md"
            lines = edits.read_text(encoding="utf-8").split("\n") if edits.is_file() else []
            known_ids = set(_edit_ids("\n".join(lines), contacts))
            if _new_rule_ids((old or b"").decode("utf-8", "replace"), text) - known_ids:
                raise InputError("a rule cites an edit that is not in edits-ledger.md")
        if rel == "optout.jsonl":
            try:
                known = all(r["contact_id"] in contacts and isinstance(r["ai_disabled"], bool)
                            for r in map(json.loads, rows))
            except (json.JSONDecodeError, KeyError, TypeError):
                known = False
            if not known:
                raise InputError("an opt-out line needs a known contact_id and ai_disabled")
    p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    _replace_all(changes)
    return {"written": True, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}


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
    p.add_argument("command", choices=["hmac", "resolve", "erase", "write"])
    p.add_argument("--contact-id", dest="contact_id")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--labels-reviewed", dest="labels_reviewed", action="store_true")
    p.add_argument("--rules-reviewed", dest="rules_reviewed", action="store_true")
    p.add_argument("--path", default="")
    p.add_argument("--append", action="store_true")
    p.add_argument("--expect")
    p.add_argument("--delete", action="store_true")
    p.add_argument("--restore", action="append", default=[])
    p.add_argument("--records-reviewed", dest="records_reviewed", action="store_true")
    p.add_argument("--config-dir")
    p.add_argument("--state-dir")
    try:
        args = p.parse_args(argv)
        cfg, state = _roots(args)
        cid = args.contact_id
        if args.command in ("hmac", "erase") and not (cid and ID_RE.fullmatch(cid)):
            raise InputError("--contact-id is missing or invalid")
        if args.command == "erase":
            with _locked(cfg, state) if args.apply else contextlib.nullcontext():
                code, out = erase(cfg, state, cid, args.apply, args.labels_reviewed,
                                  args.rules_reviewed)
        elif args.command == "write":
            text = sys.stdin.buffer.read().decode("utf-8")
            with _locked(cfg, state):
                code, out = 0, write(cfg, state, args.path, text, args.append, args.expect,
                                args.delete, frozenset(args.restore), args.records_reviewed)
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
        sys.stderr.write(json.dumps({"error": "partial", "message": f"{exc}: some files may "
                                     "have changed; run the same command again"}) + "\n")
        return 3
    except (InputError, OSError, UnicodeDecodeError) as exc:
        msg = str(exc) if isinstance(exc, InputError) else exc.__class__.__name__
        sys.stderr.write(json.dumps({"error": "bad_input", "message": msg}) + "\n")
        return 1
    print(json.dumps(out, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
