#!/usr/bin/env python3
"""synopsis-panel — fuse the work-compass pendencies N-Tree + the HITL punch-list
into ONE view, and render it for a human (markdown-tree · mermaid-mindmap · HTML)
AND for an agent (ONE unified JSON envelope).

> Greek sún ("together") + ópsis ("a seeing") = a seeing-of-the-whole-together.

ANTI-OVER-ENG CONTRACT (the whole point of this artifact):
  This script REIMPLEMENTS NOTHING. It CALLS the two SSOT engines and fuses +
  renders their output. The engines stay the single source of truth:
    - pendencies N-Tree  <- work-compass-aggregate.py --json   (SSOT: aggregation + 7 CPT domains + 10 heuristics)
    - priority (Q1..Q4)  <- work-compass   --sort eisenhower   (SSOT: Eisenhower classification)
    - HITL ledger        <- hitl-punch-list.py (reads punch-list.md, the SSOT, 5 types)
  The ONLY net-new logic here is: (a) the fusion model that joins a pendency item
  to its HITL flag, and (b) three renderers + one JSON envelope over that model.

Usage
  synopsis-fuse.py [--compass-json F|-] [--hitl-md F] [--hitl-json F|-]
                   [--format tree|mermaid|html|json]
                   [--scope current|session|repo|vault|all]
                   [--session-id ID[,ID]] [--this-session-only]
                   [--include pending|all] [--hitl-only] [--pending-only]
                   [--title TEXT] [--self-heal]

  --compass-json  path to a pre-captured `work-compass-aggregate.py --json` payload,
                  or '-' for stdin. If omitted, the script CALLS the engine itself
                  (slower: it runs the live collectors).
  --hitl-md       path to the HITL SSOT markdown (default: HITL_LEDGER, then the active
                  ~/Projects/eko-engram/hitl/punch-list.md). Reads the WORKING-TREE copy
                  as is, preserving human edits. Every render therefore NAMES the file it
                  read, and WARNS when that file is modified relative to HEAD or its repo
                  is behind its upstream — an item count can match while the items differ.
  --hitl-json     path to a pre-parsed HITL JSON array, or '-' for stdin (skips the md parse).
  --format        which render to emit (default tree).
  --scope         two jobs, deliberately kept apart:
                    · pendency scope (current|session|repo|vault|all), forwarded to
                      work-compass. UNCHANGED — it means "where the pendency lives",
                      not "this conversation".
                    · in --hitl-only mode it ALSO selects the HITL ledger scope: the
                      default is SESSION (only the items whose ledger provenance names
                      this conversation) and an explicit `--scope all` widens it to the
                      whole ledger, legacy items included. Any other value narrows to
                      session, because only `all` may widen.
  --session-id    identity of the INVOKING conversation, comma-separated for a set.
                  Default: MAOS_SELF_SESSION_ID, then CLAUDE_CODE_SESSION_ID, then
                  CLAUDE_SESSION_ID, then native PI_SESSION_FILE headers. A worker
                  uses the adjacent root file; recovered roots include only ancestors
                  explicitly named by parentSession. Overrides stay exact. Cyclic or
                  conflicting native headers leave the session scope unresolved.
  --this-session-only
                  ALIAS of `--scope session` for the HITL ledger slice: only the items
                  whose ledger provenance names this conversation, in EVERY mode (the
                  general panel included). It only narrows, so it never widens the
                  ledger; combined with `--scope all` the contradiction is refused
                  with a usage error (exit 2) instead of silently picking one.
  --self-heal     on a renderer/parse error, print a structured repair-request
                  envelope to stderr instead of a bare traceback (hybrid self-heal M.O.).

Exit codes: 0 ok · 1 error (engine/parse) · 2 usage.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html as _html
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

# ── engine discovery (SSOT paths; glob + fallback, self-locating) ──────────────────
HERE = Path(__file__).resolve()
# skills/synopsis-panel/bin/synopsis-fuse.py -> repo root is 3 parents up from bin/
REPO_ROOT = HERE.parents[3] if len(HERE.parents) >= 4 else HERE.parents[-1]


def _first_existing(paths: list[Path]) -> Path | None:
    for p in paths:
        if p and p.is_file():
            return p
    return None


def find_work_compass() -> Path | None:
    cands = [
        REPO_ROOT / "bin" / "work-compass-aggregate.py",
        Path.home() / "Projects" / "multi-agent-os" / "bin" / "work-compass-aggregate.py",
    ]
    hit = _first_existing(cands)
    if hit:
        return hit
    # last resort: glob under the repo root
    for g in REPO_ROOT.glob("**/work-compass-aggregate.py"):
        return g
    return None


def find_hitl_script() -> Path | None:
    cands = [
        Path.home() / "Projects" / "notes-vault" / "scripts" / "hitl-punch-list.py",
    ]
    hit = _first_existing(cands)
    if hit:
        return hit
    for base in (Path.home() / "Projects",):
        for g in base.glob("**/hitl-punch-list.py"):
            return g
    return None


def find_hitl_md() -> Path:
    # The active vault is authoritative even when absent: never discover a
    # different clone or backup and present its queue as the operator's.
    return Path.home() / "Projects" / "eko-engram" / "hitl" / "punch-list.md"


# ── ledger PROVENANCE (say which file was read; warn when it is not the tracked one) ─
# WHY: find_hitl_md() resolves the WORKING-TREE copy of the ledger. That is the right
# default — a human editing the ledger on purpose must see their own edits, and this
# engine is read-only, so it must never substitute a different file behind their back.
# But a working-tree copy can be dirty or the repo behind its upstream, and then an
# AGENT measures a stale queue and does not know it. Measured 2026-10-26: a vault 21
# commits behind, with a dirty ledger, rendered 16 open items — the same count as the
# tracked one, with three closed items shown and three real ones hidden. The count
# matching is what hid the error. So: never swap the file, always NAME it, and WARN
# when it diverges from the tracked version.
def _git(cwd: Path, *args: str) -> str | None:
    """Run a read-only git command. Returns stripped stdout, or None if unavailable."""
    if not shutil.which("git"):
        return None
    try:
        p = subprocess.run(["git", "-C", str(cwd), *args],
                           capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0:
        return None
    return p.stdout.strip()


def ledger_provenance(path: Path | None, kind: str = "md") -> dict:
    """Describe WHERE the HITL ledger was read from and whether it is the tracked copy.

    Pure observation: runs only read-only git queries and never rewrites, stages or
    substitutes anything. Degrades to a bare path when git, the repo or the upstream
    is unavailable — an absent signal is reported as unknown, never as "clean".
    """
    prov: dict = {"kind": kind, "path": str(path) if path else None,
                  "available": path.is_file() if path else kind == "json-stdin",
                  "in_git": False, "dirty": None, "behind": None, "warning": None}
    if not prov["available"]:
        prov["warning"] = "HITL ledger not found — source unavailable; this is NOT an empty queue"
        return prov
    if not path:
        return prov  # explicit JSON stdin is an available source without a file
    d = path.parent
    top = _git(d, "rev-parse", "--show-toplevel")
    if not top:
        return prov  # not in a git repo (or no git): the absolute path is all we can say
    prov["in_git"] = True
    prov["repo"] = top
    rel = _git(d, "ls-files", "--full-name", "--error-unmatch", str(path))
    if rel is None:
        prov["dirty"] = None
        prov["warning"] = (f"ledger read from {path} is NOT TRACKED by the repo at {top} "
                           f"— nothing to compare it against")
        return prov
    prov["tracked_as"] = rel
    # dirty = the working-tree copy differs from HEAD for this path
    porcelain = _git(d, "status", "--porcelain", "--", str(path))
    prov["dirty"] = bool(porcelain)
    # behind = commits the current branch is missing from its upstream
    counts = _git(d, "rev-list", "--left-right", "--count", "@{upstream}...HEAD")
    if counts:
        parts = counts.split()
        if len(parts) == 2 and parts[0].isdigit():
            prov["behind"] = int(parts[0])
    bits = []
    if prov["dirty"]:
        bits.append("MODIFIED relative to HEAD")
    if prov["behind"]:
        bits.append(f"the repo is {prov['behind']} commit(s) BEHIND its upstream")
    if bits:
        prov["warning"] = (
            f"ledger read from the WORKING TREE and it diverges from the tracked version: "
            f"{'; '.join(bits)}. The item count can match while the items differ. "
            f"To measure the tracked version: "
            f"git -C {top} show @{{upstream}}:{rel} > /tmp/ledger.md "
            f"&& --hitl-md /tmp/ledger.md"
        )
    return prov


# ── HITL ledger parse (reuses the SSOT column contract from hitl-punch-list.py) ────
# OPEN_COLS and the markers are the hitl-punch-list.py contract (kept in sync; we READ,
# never recompute severity — that is the engine's job).
HITL_OPEN_COLS = ["ID", "Sev", "Tipo", "R", "Decidir", "Pediu", "Aberto",
                  "Idade", "Prazo", "Status", "Link"]
HITL_OPEN_MARK = ("<!-- hitl:open:start -->", "<!-- hitl:open:end -->")
HITL_TYPES = {"credencial", "gasto", "irreversivel", "envio", "negocio"}

# ── session provenance (WHICH conversation owns a ledger item) ─────────────────────
# WHY: the ledger is a single global queue — one file, every conversation's gates.
# Rendering all of it as "what needs me now" is wrong: most items belong to other
# conversations. The ledger records the owner in its own "Sessão" column (the
# writer's contract, kept in sync with hitl-punch-list.py): the id of the
# conversation that opened the item, or "-" when there is none. An item with no
# provenance is LEGACY (owner unknown) — it is never silently attributed to the
# caller; it shows only in the explicit global scope.
SESSION_ID_RE = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
OMP_SESSION_NAME_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}-\d{3}Z_("
    + SESSION_ID_RE.pattern + r")")
# The header spelling is normalized (case and accent) so a ledger written as
# "Sessão" and one written as "Sessao" read the same. This is a fixed, known
# set of names — NOT a casefold applied to the opaque ids themselves.
SESSION_COL_NAMES = ("sessao", "session")
# What the writer writes when there is no provenance. Compared EXACTLY.
SESSION_MISSING = {"", "-", "--", "—", "–"}


def _norm_col(name: str) -> str:
    """Normalize a COLUMN NAME: lowercase, without accents, without separators."""
    s = (name or "").strip().lower()
    s = "".join(c for c in unicodedata.normalize("NFD", s)
                if unicodedata.category(c) != "Mn")
    return "".join(c for c in s if c.isalnum())


def _session_ids(raw) -> list[str]:
    """The owning session ids of a ledger cell: '-' (or empty) means NONE.

    The ids are kept EXACTLY as written (only surrounding whitespace stripped):
    a session id is an opaque token, so A and a are different ids and a
    casefold here would silently match the wrong conversation.
    """
    if raw is None:
        return []
    if not isinstance(raw, str):
        raw = ",".join(str(x) for x in raw)
    out = []
    for tok in raw.split(","):
        t = tok.strip()
        if not t or t in SESSION_MISSING:
            continue
        out.append(t)
    return out


def _native_session_file(path: Path) -> tuple[Path, str] | None:
    """Locate the native root file; a worker uses its adjacent root JSONL."""
    if path.suffix != ".jsonl":
        return None
    match = OMP_SESSION_NAME_RE.fullmatch(path.stem)
    if match:
        return path, match.group(1)
    match = OMP_SESSION_NAME_RE.fullmatch(path.parent.name)
    if match:
        return Path(str(path.parent) + ".jsonl"), match.group(1)
    return None


def _native_session_identity(raw_path: str) -> dict:
    """Read only native session headers and explicitly referenced ancestors."""
    source = "env:PI_SESSION_FILE (native headers)"

    def unresolved(reason: str) -> dict:
        return {"ids": [], "source": source, "resolved": False, "note": reason}

    current = _native_session_file(Path(raw_path).expanduser())
    if current is None:
        return unresolved("PI_SESSION_FILE has no unambiguous native session layout")
    ids: list[str] = []
    while current is not None:
        path, session_id = current
        if session_id in ids:
            return unresolved("cycle in native parentSession references")
        ids.append(session_id)
        try:
            with path.open(encoding="utf-8") as stream:
                header = json.loads(stream.readline())
                if isinstance(header, dict) and header.get("type") == "title":
                    header = json.loads(stream.readline())
        except FileNotFoundError:
            # The native filename/reference still explicitly identifies this id.
            # There is no evidence of further ancestors: do not search for any.
            break
        except (OSError, ValueError):
            return unresolved("native session header is unreadable or malformed")
        if (not isinstance(header, dict) or header.get("type") != "session"
                or header.get("id") != session_id):
            return unresolved("native session header conflicts with its filename identity")
        parent = header.get("parentSession")
        if parent is None:
            break
        if not isinstance(parent, str) or not parent.strip():
            return unresolved("ambiguous native parentSession reference")
        parent = parent.strip()
        if SESSION_ID_RE.fullmatch(parent):
            if parent in ids:
                return unresolved("cycle in native parentSession references")
            # Resolve this exact UUID only inside the current native collection.
            # Do not inspect bodies, sibling collections, cwd or prompt-cache keys.
            parents = []
            for candidate in path.parent.glob(f"*_{parent}.jsonl"):
                match = OMP_SESSION_NAME_RE.fullmatch(candidate.stem)
                if match and match.group(1) == parent:
                    parents.append(candidate)
            if len(parents) > 1:
                return unresolved("ambiguous native files for parentSession id")
            if not parents:
                ids.append(parent)
                break
            current = (parents[0], parent)
            continue
        parent_path = Path(parent).expanduser()
        if not parent_path.is_absolute():
            parent_path = path.parent / parent_path
        current = _native_session_file(parent_path)
        if current is None:
            return unresolved("parentSession does not reference a native session id or file")
    return {"ids": ids, "source": source, "resolved": True, "note": None}


def resolve_session_identity(explicit: str | None, env: dict | None = None) -> dict:
    """Resolve the identity of the INVOKING conversation.

    Precedence: --session-id > MAOS_SELF_SESSION_ID > CLAUDE_CODE_SESSION_ID >
    CLAUDE_SESSION_ID > native PI_SESSION_FILE headers. Only the latter follows
    explicit parentSession references, preserving immutable item provenance when
    OMP recovers a conversation under a new id. No cwd/title/cache-key inference.
    Unreadable, conflicting or cyclic headers fail closed, never widen to all.
    """
    env = os.environ if env is None else env

    def _ids(raw: str) -> list[str]:
        # exact tokens: a session id is opaque, so only whitespace is stripped.
        # The markers the ledger uses for "no provenance" mean the same here, and
        # "unknown" is the repo's own spelling of "absent".
        return [t for t in _session_ids(raw) if t != "unknown"]

    if explicit is not None:
        ids = _ids(explicit)
        if ids:
            return {"ids": ids, "source": "--session-id", "resolved": True, "note": None}
        # An EMPTY (or marker-only) --session-id carries no identity claim: it must
        # not shadow the environment (a caller that always passes the flag would
        # otherwise get "unresolved" while the environment knows the answer).
        explicit = None
    for var in ("MAOS_SELF_SESSION_ID", "CLAUDE_CODE_SESSION_ID", "CLAUDE_SESSION_ID"):
        raw = (env.get(var) or "").strip()
        if not raw or raw == "unknown":
            continue
        ids = _ids(raw)
        # A value that is only separators (" , ") or only a marker ("-") carries no
        # identity: reporting it as RESOLVED would show an empty queue with no
        # warning, which is exactly the "unknown is not nothing" case.
        if ids:
            return {"ids": ids, "source": f"env:{var}", "resolved": True, "note": None}
    raw_path = (env.get("PI_SESSION_FILE") or "").strip()
    if raw_path:
        return _native_session_identity(raw_path)
    return {"ids": [], "source": None, "resolved": False,
            "note": ("no session identity available (--session-id, MAOS_SELF_SESSION_ID, "
                     "CLAUDE_CODE_SESSION_ID, CLAUDE_SESSION_ID, PI_SESSION_FILE)")}


def filter_by_session(items: list[dict], identity: dict) -> list[dict]:
    """Keep only the items whose ledger provenance names this conversation.

    An item with no provenance (legacy) is NOT kept: ownership is proven by the
    ledger, never inferred from the fact that the caller mentioned it. The ids
    are compared EXACTLY — a session id is an opaque token.
    """
    wanted = set(identity.get("ids", []))
    return [it for it in items if set(it.get("session") or []) & wanted]


def resolve_hitl_scope(args) -> tuple[str, str]:
    """Which HITL ledger items this render may show: 'session' or 'all'.

    The DEFAULT in --hitl-only mode is 'session': the digest answers "what needs
    me in THIS conversation". Only an explicit `--scope all` widens it to the whole
    ledger (legacy items included). Every other --scope value narrows to session,
    because widening must be asked for and never inferred. Outside --hitl-only the
    general panel keeps its historical behaviour: the whole ledger.

    `--this-session-only` is the ALIAS of `--scope session`: the same slice, in
    every mode. It only ever narrows, so it can never widen the ledger by
    accident — and it is the one spelling that means "this conversation" even
    where the general panel would otherwise show the whole queue.
    """
    if getattr(args, "this_session_only", False):
        return "session", ("--this-session-only: this conversation's items only "
                           "(alias of --scope session)")
    if not args.hitl_only:
        # The general panel is a landscape: the ledger slice stays whole UNLESS the
        # caller explicitly asks for this conversation's items (--scope session,
        # or its alias --this-session-only).
        if args.scope == "session":
            return "session", "--scope session: this conversation's items only"
        return "all", "general panel: whole ledger (unchanged behaviour)"
    if args.scope == "all":
        return "all", "explicit --scope all: whole ledger, legacy items included"
    if args.scope == "session":
        return "session", "--scope session: this conversation's items only"
    if args.scope is None:
        return "session", "default: this conversation's items only"
    return "session", (f"default: this conversation's items only "
                       f"(--scope {args.scope} is a pendency scope, not a widening)")


def _md_block(text: str, marks: tuple[str, str]) -> str:
    a, b = marks
    try:
        i = text.index(a) + len(a)
        j = text.index(b)
    except ValueError:
        return ""
    return text[i:j]


def _md_rows(body: str, cols: list[str]) -> list[list[str]]:
    out = []
    for line in body.splitlines():
        if not line.startswith("|") or set(line) <= set("|- :"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0] == cols[0]:  # header
            continue
        out.append(cells)
    return out


def _md_header(body: str) -> list[str]:
    """The header cells of a markdown table, or [] when there is no table."""
    for line in body.splitlines():
        if not line.startswith("|") or set(line) <= set("|- :"):
            continue
        return [c.strip() for c in line.strip().strip("|").split("|")]
    return []


def _session_col_index(header: list[str]) -> int:
    """Index of the "Sessão" column in the header, or -1 when the ledger has none.

    The column is OPTIONAL: a ledger written before the writer gained it has the
    original 11 columns, and every item in it is legacy (no provenance). The
    header is what decides, never a guess about the row width.
    """
    for i, name in enumerate(header):
        if _norm_col(name) in SESSION_COL_NAMES:
            return i
    return -1


def _base_col_index(header: list[str]) -> list[int] | None:
    """Index of each base column in the header, or None when the header is not ours.

    The base columns are the vault's fixed contract (OPEN_COLS), so the usual
    case is the header listing them in order and the mapping being positional.
    But the "Sessão" column may be written anywhere, and a positional zip would
    then shift every base value by one — a silent corruption. So: when the header
    names the base columns, they are located BY NAME; when it does not (a ledger
    we do not know), the row is read positionally as before.
    """
    if not header:
        return None
    normalized = [_norm_col(name) for name in header]
    wanted = [_norm_col(name) for name in HITL_OPEN_COLS]
    if normalized[:len(wanted)] == wanted:
        return list(range(len(wanted)))
    index = []
    for name in wanted:
        try:
            index.append(normalized.index(name))
        except ValueError:
            return None
    return index


def parse_hitl_md(path: Path) -> list[dict]:
    """Parse the OPEN table of the punch-list.md SSOT into dicts. READ-only.

    Each item also carries `session`: the id of the conversation that owns it,
    read from the ledger's own "Sessão" column. Empty means LEGACY (owner
    unknown) — never attributed to the caller.
    """
    text = path.read_text(encoding="utf-8")
    body = _md_block(text, HITL_OPEN_MARK)
    rows = _md_rows(body, HITL_OPEN_COLS)
    header = _md_header(body)
    sess_idx = _session_col_index(header)
    base_idx = _base_col_index(header)
    items = []
    for r in rows:
        if len(r) < len(HITL_OPEN_COLS):
            continue  # malformed row -> skip (the engine's `check` command flags it)
        if base_idx is None:
            d = dict(zip(HITL_OPEN_COLS, r))
        else:
            d = {name: (r[i] if i < len(r) else "")
                 for name, i in zip(HITL_OPEN_COLS, base_idx)}
        tipo = d.get("Tipo", "").split()[-1].lower() if d.get("Tipo") else ""
        # a row may carry MORE cells than the base columns (the Sessão column) or
        # exactly the base ones (a legacy ledger); both are valid
        session = _session_ids(r[sess_idx]) if 0 <= sess_idx < len(r) else []
        items.append({
            "id": d.get("ID", ""),
            "sev": d.get("Sev", ""),
            "tipo": tipo,
            "risk": d.get("R", ""),
            "decidir": d.get("Decidir", ""),
            "pediu": d.get("Pediu", ""),
            "aberto": d.get("Aberto", ""),
            "idade": d.get("Idade", ""),
            "prazo": d.get("Prazo", ""),
            "status": d.get("Status", ""),
            "link": d.get("Link", ""),
            "session": session,
        })
    return items


def _session_ids_of(item: dict) -> list[str]:
    """The owning session ids of a ledger item, from the writer's `session_id`.

    One field, one name: the writer's export contract. A missing or '-' value
    means LEGACY — no provenance.
    """
    return _session_ids(item.get("session_id"))


# ── engine callers (COMPOSE; never reimplement) ──────────────────────────────────
def call_work_compass(scope: str, include: str, extra: list[str] | None = None) -> dict:
    wc = find_work_compass()
    if not wc:
        raise RuntimeError("work-compass-aggregate.py not found (SSOT aggregation engine missing)")
    cmd = [sys.executable, str(wc), "--json",
           "--pendency-scope", scope, "--include", include,
           "--sort", "eisenhower"]
    if extra:
        cmd += extra
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0 and not proc.stdout.strip():
        raise RuntimeError(f"work-compass failed (rc={proc.returncode}): {proc.stderr.strip()[:300]}")
    return json.loads(proc.stdout)


def load_compass(args) -> dict:
    if args.compass_json == "-":
        return json.load(sys.stdin)
    if args.compass_json:
        return json.loads(Path(args.compass_json).read_text(encoding="utf-8"))
    # an unspecified --scope keeps the historical pendency scope: all
    return call_work_compass(args.scope or "all", args.include)


def load_hitl(args) -> tuple[list[dict], dict]:
    """Return (items, provenance). Provenance always names the source that was read."""
    if args.hitl_json == "-":
        raw = sys.stdin.read().strip()
        items = json.loads(raw) if raw else []
        return _with_sessions(items), ledger_provenance(None, kind="json-stdin")
    if args.hitl_json:
        p = Path(args.hitl_json)
        raw = p.read_text(encoding="utf-8").strip()
        # An available empty JSON file is a valid empty queue.
        items = json.loads(raw) if raw else []
        return _with_sessions(items), ledger_provenance(p, kind="json")
    md = Path(args.hitl_md) if args.hitl_md else find_hitl_md()
    explicit = bool(args.hitl_md)
    prov = ledger_provenance(md, kind="md-explicit" if explicit else "md-discovered")
    if not prov["available"]:
        # Preserve the general panel's nonfatal degradation, not an empty-queue claim.
        return [], prov
    return parse_hitl_md(md), prov


def _with_sessions(items: list) -> list[dict]:
    """Normalize the owning-session ids of every item to a list of exact ids.

    The case is PRESERVED: a session id is an opaque token, so `A` and `a` are
    different conversations and a casefold here would match the wrong one.
    """
    out = []
    for it in items:
        if isinstance(it, dict):
            it = dict(it)
            it["session"] = _session_ids_of(it)
        out.append(it)
    return out


# ── FUSION (the net-new model) ─────────────────────────────────────────────────────
# A HITL item is matched to a pendency node when the pendency's refs/title mention the
# HITL Link or ID; otherwise it lives under a dedicated HITL branch. Either way every
# HITL item is PRESENT and FLAGGED — the panel never drops a human-gate.
SEV_GLYPH = {"URGENTE": "\U0001F534", "ALTA": "\U0001F7E0", "NORMAL": "\U0001F7E1"}
HITL_FLAG = "\u23EB"   # ⏫ high-priority / human-gate marker (hitl-digest house-style)
HUMAN_FLAG = "\U0001F464"  # 👤 human-domain marker


def _sev_word(sev: str) -> str:
    s = (sev or "").upper()
    for w in ("URGENTE", "ALTA", "NORMAL"):
        if w in s:
            return w
    return "NORMAL"


def _hitl_links_index(hitl: list[dict]) -> dict[str, dict]:
    """Index HITL items by any token (ID, link tail) usable to attach to a pendency."""
    idx = {}
    for h in hitl:
        for key in (h.get("id", ""), h.get("link", "")):
            if key and key not in ("-", ""):
                idx[key.strip().lower()] = h
                tail = key.rstrip("/").rsplit("/", 1)[-1].lower()
                if tail:
                    idx[tail] = h
    return idx


def _item_tokens(it: dict) -> list[str]:
    toks = [str(it.get("id", "")), str(it.get("title", ""))]
    refs = it.get("refs", {}) or {}
    for v in refs.values():
        toks.append(str(v))
    return [t.lower() for t in toks if t]


def fuse(compass: dict, hitl: list[dict], *, hitl_only: bool, pending_only: bool,
         hitl_prov: dict | None = None, hitl_scope: dict | None = None) -> dict:
    meta = compass.get("meta", {}) or {}
    by_domain = compass.get("by_domain", {}) or {}
    items = compass.get("items", []) or []

    hidx = _hitl_links_index(hitl)
    attached_ids: set[str] = set()

    # attach HITL to pendency nodes where a token matches
    tree_domains: dict[str, list[dict]] = {}
    for dom, rows in by_domain.items():
        out_rows = []
        for it in rows:
            matched = []
            for tok in _item_tokens(it):
                if tok in hidx:
                    h = hidx[tok]
                    matched.append(h)
                    attached_ids.add(h.get("id", ""))
            node = {
                "id": it.get("id", ""),
                "title": it.get("title", ""),
                "domain": dom,
                "status": it.get("status", ""),
                "flags": it.get("flags", []) or [],
                "age_d": it.get("age_d", it.get("age", None)),
                "refs": it.get("refs", {}) or {},
                "hitl": [_hitl_norm(h) for h in matched],
            }
            if pending_only and not node["flags"] and not node["hitl"]:
                # pending-only keeps flagged or HITL-bearing nodes
                pass
            out_rows.append(node)
        if out_rows:
            tree_domains[dom] = out_rows

    # HITL items not attached to any pendency -> their own branch, never dropped
    orphan_hitl = [h for h in hitl if h.get("id", "") not in attached_ids]

    fused = {
        "meta": {
            "generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "compass_count": meta.get("count", len(items)),
            "compass_candidates": meta.get("candidate_count", 0),
            "hitl_count": len(hitl),
            "hitl_attached": len(attached_ids),
            "hitl_orphan": len(orphan_hitl),
            "scope": meta.get("scope", ""),
            "compass_unavailable": meta.get("unavailable", []),
            # provenance of the HITL ledger: WHICH file was read, and whether it
            # diverges from the tracked version. Never omitted — an agent reading
            # this envelope must be able to tell a stale queue from a fresh one.
            "hitl_source": (hitl_prov or {}).get("path"),
            "hitl_source_kind": (hitl_prov or {}).get("kind"),
            "hitl_source_available": (hitl_prov or {}).get("available"),
            "hitl_source_dirty": (hitl_prov or {}).get("dirty"),
            "hitl_source_behind": (hitl_prov or {}).get("behind"),
            "hitl_warning": (hitl_prov or {}).get("warning"),
            # WHICH ledger slice this render shows, and WHY. Never omitted: an agent
            # reading this envelope must be able to tell "this conversation has no
            # gates" from "the scope could not be resolved" from "the whole ledger".
            "hitl_scope": (hitl_scope or {}).get("scope", "all"),
            "hitl_scope_reason": (hitl_scope or {}).get("reason"),
            "hitl_session_ids": (hitl_scope or {}).get("session_ids", []),
            "hitl_session_resolved": (hitl_scope or {}).get("session_resolved", False),
            "hitl_session_source": (hitl_scope or {}).get("session_source"),
            "hitl_scope_unresolved": (hitl_scope or {}).get("unresolved"),
            # how many items the LEDGER holds, before the scope narrowed it: a
            # session scope showing 0 of 19 must not read as "there is nothing"
            "hitl_ledger_total": (hitl_scope or {}).get("ledger_total", len(hitl)),
            # whether this render is the HITL-only digest: it decides whether the
            # pendency scope is meaningful at all (in the pure digest there is none)
            "hitl_only": hitl_only,
            "sources": {
                "pendencies": "work-compass-aggregate.py --json (SSOT)",
                "priority": "work-compass --sort eisenhower (SSOT)",
                "hitl": "hitl-punch-list.py / punch-list.md (SSOT)",
            },
        },
        "domains": tree_domains if not hitl_only else {},
        "hitl_unattached": [_hitl_norm(h) for h in orphan_hitl],
    }
    return fused


def _hitl_norm(h: dict) -> dict:
    sev = _sev_word(h.get("sev", ""))
    return {
        # Downstream routing/options consume these fields with their original
        # types. An allowlist keeps raw metadata out of canonical scope/flags.
        **{k: h[k] for k in ("title", "titulo", "options", "idade") if k in h},
        "id": h.get("id", ""),
        "sev": sev,
        "tipo": h.get("tipo", ""),
        "risk": h.get("risk", ""),
        "decidir": h.get("decidir", ""),
        "pediu": h.get("pediu", ""),
        "prazo": h.get("prazo", ""),
        "status": h.get("status", ""),
        "link": h.get("link", ""),
        "glyph": SEV_GLYPH.get(sev, SEV_GLYPH["NORMAL"]),
        "flag": HITL_FLAG,
        "human": HUMAN_FLAG,
    }


# ── RENDERERS ──────────────────────────────────────────────────────────────────────
def _flag_suffix(node: dict) -> str:
    parts = []
    if node.get("hitl"):
        worst = max((h["sev"] for h in node["hitl"]), key=lambda s: ["NORMAL", "ALTA", "URGENTE"].index(s) if s in ("NORMAL", "ALTA", "URGENTE") else 0)
        parts.append(f"{HITL_FLAG}{SEV_GLYPH.get(worst, '')}")
    if node.get("flags"):
        parts.append("\u00b7 " + ",".join(node["flags"]))
    return ("  " + " ".join(parts)) if parts else ""


def render_tree(fused: dict, title: str) -> str:
    m = fused["meta"]
    out = [f"# {title}", ""]
    # the pendency scope is meaningless in the pure digest (there is no pendency
    # tree there), so it is not printed — the HITL scope line below says what applies
    scope_txt = "" if m.get("hitl_only") else f" · pendency scope={m['scope'] or 'all'}"
    out.append(f"> {m['compass_count']} pendencies "
               f"({m['compass_candidates']} flagged) · {m['hitl_count']} HITL "
               f"({m['hitl_attached']} attached, {m['hitl_orphan']} standalone)"
               f"{scope_txt}")
    if m["compass_unavailable"]:
        out.append(f"> unavailable: {', '.join(m['compass_unavailable'])}")
    if m.get("hitl_source"):
        out.append(f"> HITL ledger: `{m['hitl_source']}`")
    if m.get("hitl_scope") and m.get("hitl_scope") != "all":
        ids = ", ".join(m.get("hitl_session_ids") or []) or "unresolved"
        out.append(f"> HITL scope: {m['hitl_scope']} ({ids}) — {m.get('hitl_scope_reason')}")
        total = m.get("hitl_ledger_total")
        # The ownership split is only claimable when the identity RESOLVED. With an
        # unresolved identity "this conversation" is unknown, so counting what is not
        # ours would assert a fact we do not have — the warning below says it instead.
        if (m.get("hitl_session_resolved")
                and isinstance(total, int) and total > m.get("hitl_count", 0)):
            out.append(f"> {m.get('hitl_count', 0)} of {total} ledger items are this "
                       f"conversation's — the other {total - m.get('hitl_count', 0)} belong "
                       f"to other conversations or carry no provenance. `--scope all` shows "
                       f"the whole ledger.")
    if m.get("hitl_scope_unresolved"):
        out.append(f">")
        out.append(f"> ⚠ session scope unresolved: {m['hitl_scope_unresolved']}. "
                   f"No HITL item is shown because the calling conversation could not be "
                   f"identified — this is NOT an empty queue. Pass --session-id, or ask "
                   f"for the whole ledger with --scope all.")
    if m.get("hitl_warning"):
        out.append(f">")
        out.append(f"> ⚠ {m['hitl_warning']}")
    out.append("")
    for dom, rows in fused["domains"].items():
        out.append(f"- **{dom}** ({len(rows)})")
        for n in rows:
            age = f"[{n['age_d']:.0f}d]" if isinstance(n.get("age_d"), (int, float)) and n["age_d"] >= 0 else ""
            out.append(f"  - {n['id']}  {n['title']}{_flag_suffix(n)}  {age}".rstrip())
            for h in n.get("hitl", []):
                out.append(f"    - {h['flag']}{h['glyph']} HITL {h['id']} "
                           f"[{h['tipo']}/{h['risk']}] {h['decidir']}")
    orphan = fused.get("hitl_unattached", [])
    if orphan:
        out.append(f"- **HITL (human-domain {HUMAN_FLAG})** ({len(orphan)})")
        for h in orphan:
            out.append(f"  - {h['flag']}{h['glyph']} {h['id']} "
                       f"[{h['tipo']}/{h['risk']}] {h['decidir']}  "
                       f"(pediu {h['pediu'] or '?'} · prazo {h['prazo'] or '-'})")
    return "\n".join(out) + "\n"


def render_mermaid(fused: dict, title: str) -> str:
    def _mm(s: str) -> str:
        return (s or "").replace("(", "[").replace(")", "]").replace('"', "'")

    m = fused["meta"]
    out = []
    # provenance goes OUTSIDE the fence: a mindmap node cannot carry a sentence safely
    if m.get("hitl_source"):
        out.append(f"> HITL ledger: `{m['hitl_source']}`")
    if m.get("hitl_scope") and m.get("hitl_scope") != "all":
        ids = ", ".join(m.get("hitl_session_ids") or []) or "unresolved"
        out.append(f"> HITL scope: {m['hitl_scope']} ({ids}) — {m.get('hitl_scope_reason')}")
    if m.get("hitl_scope_unresolved"):
        out.append(f"> ⚠ session scope unresolved: {m['hitl_scope_unresolved']}. "
                   f"No HITL item is shown because the calling conversation could not be "
                   f"identified — this is NOT an empty queue.")
    if m.get("hitl_warning"):
        out.append(f"> ⚠ {m['hitl_warning']}")
    if out:
        out.append("")
    out += ["```mermaid", "mindmap", f"  root(({_mm(title)}))"]
    for dom, rows in fused["domains"].items():
        out.append(f"    {_mm(dom)}")
        for n in rows:
            cls = ":::hitl" if n.get("hitl") else (":::flag" if n.get("flags") else "")
            out.append(f"      {_mm(n['id'])} {_mm(n['title'][:40])}{cls}")
            for h in n.get("hitl", []):
                out.append(f"        {h['flag']} {_mm(h['id'])} {_mm(h['decidir'][:30])}:::hitl")
    orphan = fused.get("hitl_unattached", [])
    if orphan:
        out.append("    HITL")
        for h in orphan:
            out.append(f"      {h['flag']} {_mm(h['id'])} {_mm(h['decidir'][:30])}:::hitl")
    out.append("```")
    # mermaid is experimental for mindmap icons/classes (per DDR lesson): degrade-safe.
    return "\n".join(out) + "\n"


def render_html(fused: dict, title: str) -> str:
    m = fused["meta"]
    e = _html.escape

    def node_li(n: dict) -> str:
        badge = ""
        if n.get("hitl"):
            worst = n["hitl"][0]["sev"]
            badge = f'<span class="b hitl">{HITL_FLAG} HITL</span>'
        elif n.get("flags"):
            badge = f'<span class="b flag">{e(",".join(n["flags"]))}</span>'
        inner = f'<span class="id">{e(n["id"])}</span> {e(n["title"])} {badge}'
        kids = ""
        if n.get("hitl"):
            kids = "<ul>" + "".join(
                f'<li class="hl {h["sev"].lower()}">{h["glyph"]} {e(h["sev"])} {e(h["id"])} '
                f'<em>[{e(h["tipo"])}/{e(h["risk"])}]</em> {e(h["decidir"])}</li>'
                for h in n["hitl"]) + "</ul>"
        return f"<li>{inner}{kids}</li>"

    domains_html = ""
    for dom, rows in fused["domains"].items():
        lis = "".join(node_li(n) for n in rows)
        domains_html += f'<details open><summary>{e(dom)} <small>({len(rows)})</small></summary><ul>{lis}</ul></details>'
    orphan = fused.get("hitl_unattached", [])
    if orphan:
        lis = "".join(
            f'<li class="hl {h["sev"].lower()}">{h["glyph"]} {e(h["sev"])} {e(h["id"])} '
            f'<em>[{e(h["tipo"])}/{e(h["risk"])}]</em> {e(h["decidir"])} '
            f'<small>pediu {e(h["pediu"] or "?")} · prazo {e(h["prazo"] or "-")}</small></li>'
            for h in orphan)
        domains_html += f'<details open><summary>{HUMAN_FLAG} HITL human-domain <small>({len(orphan)})</small></summary><ul>{lis}</ul></details>'

    source_html = ""
    # the pendency scope is meaningless in the pure digest (no pendency tree there)
    scope_html = "" if m.get("hitl_only") else f" &middot; scope={e(m['scope'] or 'all')}"
    if m.get("hitl_source"):
        source_html += f'<p class="sub">HITL ledger: <code>{e(str(m["hitl_source"]))}</code></p>'
    if m.get("hitl_scope") and m.get("hitl_scope") != "all":
        ids = ", ".join(m.get("hitl_session_ids") or []) or "unresolved"
        source_html += (f'<p class="sub">HITL scope: <code>{e(str(m["hitl_scope"]))}</code> '
                        f'({e(ids)}) — {e(str(m.get("hitl_scope_reason") or ""))}</p>')
    if m.get("hitl_scope_unresolved"):
        source_html += (f'<p class="warn">&#9888; session scope unresolved: '
                        f'{e(str(m["hitl_scope_unresolved"]))}. No HITL item is shown because '
                        f'the calling conversation could not be identified — this is NOT an '
                        f'empty queue.</p>')
    if m.get("hitl_warning"):
        source_html += f'<p class="warn">&#9888; {e(str(m["hitl_warning"]))}</p>'

    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<style>
 :root{{--bg:#0d1117;--fg:#e6edf3;--mut:#8b949e;--line:#21262d;--hitl:#f85149;--alta:#d29922;--flag:#58a6ff;--on-badge:#0d1117}}
 @media(prefers-color-scheme:light){{:root{{--bg:#fff;--fg:#1f2328;--mut:#656d76;--line:#d0d7de;--hitl:#cf222e;--alta:#9a6700;--flag:#0969da;--on-badge:#fff}}}}
 body{{background:var(--bg);color:var(--fg);font:14px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;margin:0;padding:2rem}}
 h1{{font-size:1.2rem;margin:0 0 .25rem}} .sub{{color:var(--mut);margin:0 0 1.5rem;font-size:.85rem}}
 details{{border:1px solid var(--line);border-radius:8px;margin:.5rem 0;padding:.5rem .75rem}}
 summary{{cursor:pointer;font-weight:600}} ul{{list-style:none;margin:.4rem 0;padding-left:1.1rem}}
 li{{margin:.2rem 0}} .id{{color:var(--flag);font-weight:600}}
 .b{{font-size:.72rem;padding:.05rem .4rem;border-radius:999px;margin-left:.3rem}}
 .b.hitl{{background:var(--hitl);color:var(--on-badge)}} .b.flag{{background:var(--flag);color:var(--on-badge)}}
 .hl{{color:var(--mut)}} .hl.urgente{{color:var(--hitl)}} .hl.alta{{color:var(--alta)}}
 em{{color:var(--mut);font-style:normal}} small{{color:var(--mut)}}
 .warn{{border:1px solid var(--alta);border-left:4px solid var(--alta);border-radius:6px;
   padding:.5rem .75rem;margin:0 0 1rem;color:var(--fg);font-size:.85rem}}
 code{{color:var(--flag)}}
</style></head><body>
<h1>{e(title)}</h1>
<p class="sub">{m['compass_count']} pend&ecirc;ncias ({m['compass_candidates']} flagged) &middot;
{m['hitl_count']} HITL ({m['hitl_attached']} attached / {m['hitl_orphan']} standalone){scope_html} &middot;
gerado {e(m['generated_utc'][:19])}Z</p>
{source_html}
{domains_html}
<p class="sub">Fontes (SSOT, n&atilde;o reimplementadas): work-compass &middot; eisenhower &middot; hitl punch-list.</p>
</body></html>
"""


# ── envelope (ONE unified JSON for agents) ─────────────────────────────────────────
def render_json(fused: dict, title: str) -> str:
    env = {
        "artifact": "synopsis-panel",
        "title": title,
        "schema": "synopsis-panel/v1",
        "meta": fused["meta"],
        "tree": {"domains": fused["domains"], "hitl_unattached": fused["hitl_unattached"]},
    }
    return json.dumps(env, ensure_ascii=False, indent=2)


# ── AskUserQuestion mode (hitl-digest, consumer-gated) ────────────────────────────
# Renders the HITL digest cards as an AskUserQuestion-ready payload for a HUMAN-LIVE
# consumer in a harness that has the tool (Claude Code or compatible). The CONSUMER
# decision is the agent's (end-of-action-briefing-protocol §7.0): this script cannot
# observe the tool or the reader, so the caller passes --consumer. Contract source:
# hitl-digest spec §0 (one answer surface), §2 (code, header, count,
# record line), §3 (A = recommendation only with an evidence pointer), §4 (≤3 cards,
# a 4th only for ⏫). Deterministic: identical input + args ⇒ identical payload.
AUQ_FORMAT = "ask-user-question"
AUQ_SCHEMA = "hitl-digest/ask-user-question/v1"
SEV_ORDER = {"URGENTE": 0, "ALTA": 1, "NORMAL": 2}
SEV_URGENCY = {"URGENTE": "⏫ ALTA", "ALTA": "\U0001F53C MÉDIA", "NORMAL": "\U0001F53D BAIXA"}
AUQ_HEADER_MAX = 12
AUQ_LABEL_MAX = 60
AUQ_RECORD_TITLE_MAX = 18   # keeps the record line within 80 columns (spec §2)
TYPE_OPTIONS = {
    "credencial": ("Fornecer ou rotacionar", "Voc\u00ea fornece ou rotaciona a credencial no cofre aprovado; o agente s\u00f3 usa a refer\u00eancia, nunca o valor.",
                   "N\u00e3o fornecer", "O trabalho que depende da credencial fica bloqueado; o agente registra a recusa no ledger."),
    "gasto": ("Autorizar o gasto", "O agente executa dentro do valor registrado e anota o custo real no ledger.",
              "N\u00e3o autorizar", "Nenhum gasto; o agente procura uma alternativa sem custo ou encerra o item."),
    "irreversivel": ("Executar", "A a\u00e7\u00e3o irrevers\u00edvel \u00e9 feita, com a refer\u00eancia de resgate verificada imediatamente antes.",
                     "N\u00e3o executar", "Nada \u00e9 apagado nem alterado; o item \u00e9 fechado como recusado."),
    "envio": ("Aprovar o envio", "A mensagem sai como est\u00e1 no rascunho; envio externo n\u00e3o se desfaz.",
              "Pedir ajustes", "Nada \u00e9 enviado; o agente revisa o rascunho com o que voc\u00ea indicar em Other."),
    "negocio": ("Aprovar", "O agente segue com a op\u00e7\u00e3o descrita no item e registra a decis\u00e3o.",
                "Recusar", "O agente n\u00e3o segue; o item \u00e9 fechado como recusado no ledger."),
    "": ("Aprovar", "O agente segue com o que o item descreve e registra a decis\u00e3o.",
         "Recusar", "O agente n\u00e3o segue; o item \u00e9 fechado como recusado no ledger."),
}
_OPCOES_RE = re.compile(r"op[çc][õo]es\s*:\s*(.+?)(?:[.;]\s|[.;]?$)", re.IGNORECASE)


def _clip(text: str, n: int) -> str:
    text = " ".join((text or "").split())
    if len(text) <= n:
        return text
    cut = text[: n - 1].rsplit(" ", 1)[0] or text[: n - 1]
    return cut.rstrip(" ,;:") + "…"


def _ledger_options(decidir: str) -> list[str]:
    """Options the ledger row itself lists ('opções: a, b, ou c'). Never invented."""
    m = _OPCOES_RE.search(decidir or "")
    if not m:
        return []
    parts = re.split(r"(?<!\d),\s*(?:ou\s+)?|,(?!\d)\s*(?:ou\s+)?|\s+ou\s+", m.group(1))
    return [p.strip(" .") for p in parts if p.strip(" .")]


def _dedupe_labels(opts: list[dict]) -> list[dict]:
    """AskUserQuestion needs distinct labels; clipping can collide them."""
    seen: set[str] = set()
    for o in opts:
        base = o["label"]
        label, n = base, 1
        while label in seen:
            n += 1
            suffix = f" ({n})"
            label = _clip(base, AUQ_LABEL_MAX - len(suffix)) + suffix
        o["label"] = label
        seen.add(label)
    return opts


def _card_options(h: dict, raw: dict) -> tuple[list[dict], bool, str]:
    """Return (options, has_recommendation, source). Recommended option first."""
    structured = raw.get("options") if isinstance(raw.get("options"), list) else None
    if structured:
        opts, rec = [], None
        for o in structured:
            if not isinstance(o, dict) or not o.get("label"):
                continue
            item = {"label": _clip(str(o["label"]), AUQ_LABEL_MAX),
                    "description": " ".join(str(o.get("description", "")).split())}
            evidence = o.get("evidence")
            evidence = evidence.strip() if isinstance(evidence, str) else ""
            if o.get("recommended") and evidence and rec is None:
                conf = o.get("confidence", "")
                ptr = f"{conf} · {evidence}".strip(" ·")
                item["label"] = _clip(str(o["label"]), AUQ_LABEL_MAX - 14) + " (recomendado)"
                item["description"] = (item["description"] + f" Evidência: {ptr}.").strip()
                rec = item
            else:
                opts.append(item)
        opts = ([rec] if rec else []) + opts
        if len(opts) == 1:
            idade = raw.get("idade") or h.get("idade") or "?"
            opts.append({"label": "Manter pendente",
                         "description": f"Nada muda agora; o item segue aberto (idade {idade})."})
        if len(opts) >= 2:
            return _dedupe_labels(opts[:4]), rec is not None, "structured"
    link = h.get("link") or "-"
    listed = _ledger_options(h.get("decidir", ""))
    if len(listed) >= 2:
        return (_dedupe_labels([{"label": _clip(x, AUQ_LABEL_MAX),
                  "description": f"Opção registrada no ledger; a consequência não foi registrada (ver {link})."}
                 for x in listed[:4]]), False, "ledger-text")
    # Fallback: dispositions intrinsic to the HITL TYPE (the 5 SSOT types), never
    # item-specific inventions. Free-form decisions go through the tool's auto "Other".
    idade = raw.get("idade") or h.get("idade") or "?"
    yes, yes_d, no, no_d = TYPE_OPTIONS.get(h.get("tipo", ""), TYPE_OPTIONS[""])
    return ([{"label": yes, "description": yes_d},
             {"label": no, "description": no_d},
             {"label": "Manter pendente",
              "description": f"Nada muda agora; o item segue aberto (idade {idade}) e continua travando o que depende dele."}],
            False, "type-generic")


def _cols(text: str) -> int:
    """Display columns, the only measure of every digest surface (bin/hitl-scorecard.py
    uses it as `cols`); spec §2: an emoji counts as 2, box drawing stays 1, and
    combining marks, VS16 and ZWJ count 0."""
    n = 0
    for ch in text:
        if unicodedata.combining(ch) or ch in "\ufe0f\u200d":
            continue
        wide = unicodedata.east_asian_width(ch) in "WF"
        emoji = unicodedata.category(ch) == "So" and not "\u2500" <= ch <= "\u257f"
        n += 2 if (wide or emoji) else 1
    return n


def _wrap_cols(text: str, n: int = 80) -> list[str]:
    """Wrap without dropping content, including long paths and wide glyphs."""
    lines, line = [], ""
    for c in " ".join(text.split()):
        if line and _cols(line + c) > n:
            lines.append(line)
            line = ""
        line += c
    if line:
        lines.append(line)
    return lines


def _clip_cols(text: str, n: int) -> str:
    text = " ".join(text.split())
    if _cols(text) <= n:
        return text
    return _wrap_cols(text, n - _cols("…"))[0].rstrip() + "…"


def _overflow_line(overflow: list[dict]) -> str:
    """⏭ line within 80 columns (spec §2); ids that do not fit are counted, never dropped."""
    prefix = "\u23ED pr\u00f3ximo digest (sem n\u00famero, n\u00e3o respond\u00edvel agora): "
    toks = [f"{(SEV_URGENCY.get(h.get('sev'), '') or '?').split()[0]} {h.get('id', '')}" for h in overflow]
    shown = []
    for i, t in enumerate(toks):
        rest = len(toks) - i - 1
        cand = prefix + ", ".join(shown + [t]) + (f" +{rest}" if rest else "")
        if _cols(cand) > 80:
            break
        shown.append(t)
    hidden = len(toks) - len(shown)
    return prefix + ", ".join(shown) + (f" +{hidden}" if hidden else "")


def _instant(now: int | None) -> dt.datetime:
    return dt.datetime.fromtimestamp(now if now is not None else dt.datetime.now(dt.timezone.utc).timestamp(),
                                     tz=dt.timezone.utc)


def _digest_code(now: int | None, session_id: str | None) -> str | None:
    """spec §2: `K<YYMMDD>-<HHMM>-<s8>`, date and minute in UTC. The only code generator:
    bin/hitl-scorecard.py imports it."""
    if not session_id or len(session_id) < 8:
        return None  # spec §2: root session id unknown ⇒ no code (AUQ binds the answer)
    return f"K{_instant(now).strftime('%y%m%d-%H%M')}-{session_id[-8:]}"


def _local_time(now: int | None) -> str:
    """spec §2 `<local>`: the same instant in the host zone, `HH:MM ±HH[MM]`; correlation only."""
    return re.sub(r"([+-]\d{2})00$", r"\1", _instant(now).astimezone().strftime("%H:%M %z"))


def _digest_head(code: str | None, now: int | None) -> str:
    """spec §2 header `══ 🟠 HITL DIGEST · <code> (<local>) ══`; `(<local>)` dropped past 80 columns."""
    if not code:
        return "══ \U0001F7E0 HITL DIGEST ══"
    head = f"══ \U0001F7E0 HITL DIGEST · {code} ({_local_time(now)}) ══"
    return head if _cols(head) <= 80 else f"══ \U0001F7E0 HITL DIGEST · {code} ══"


def render_ask_user_question(fused: dict, title: str, raw_hitl: list[dict], *,
                             consumer: str, now: int | None, session_id: str | None,
                             harness: str | None, repo: str | None) -> str:
    # §7.0 consumer gate: only human-live gets the AskUserQuestion payload.
    if consumer == "machine":
        return render_json(fused, title)   # never a text digest for a machine consumer
    if consumer == "human-deferred":
        return render_tree(fused, title)   # existing text digest stays the default
    raw_by_id = {r.get("id", ""): r for r in raw_hitl}
    # main passes ONLY the post-session-filter ledger slice. Fused domains may
    # hide attached items in --hitl-only mode; raw preserves every selected gate.
    items = [_hitl_norm(r) for r in raw_hitl]
    seen, uniq = set(), []
    for h in items:
        if h.get("id") not in seen:
            seen.add(h.get("id"))
            uniq.append(h)
    uniq.sort(key=lambda h: (SEV_ORDER.get(h.get("sev"), 9),
                             raw_by_id.get(h.get("id", ""), {}).get("aberto", "") or "9999",
                             h.get("id", "")))
    urgent = sum(1 for h in uniq if h.get("sev") == "URGENTE")
    ncards = 4 if urgent > 3 else 3
    cards, overflow = uniq[:ncards], uniq[ncards:]
    code = _digest_code(now, session_id)
    questions, card_meta, record = [], [], []
    for i, h in enumerate(cards, 1):
        raw = raw_by_id.get(h.get("id", ""), {})
        opts, has_rec, source = _card_options(h, raw)
        urg = SEV_URGENCY.get(h.get("sev"), SEV_URGENCY["NORMAL"])
        questions.append({
            "question": f"{h.get('decidir') or ''} — como decide?",
            "header": (h.get("id") or f"item-{i}")[:AUQ_HEADER_MAX],
            "multiSelect": False,
            "options": opts,
        })
        card_meta.append({"n": i, "id": h.get("id", ""), "sev": h.get("sev", ""),
                          "has_recommendation": has_rec, "options_source": source,
                          "link": h.get("link", "")})
        prefix = f"· {urg} · \U0001F464 SÓ VOCÊ — {h.get('id', '')} "
        suffix = " · aberta no AskUserQuestion"
        budget = min(AUQ_RECORD_TITLE_MAX, 80 - _cols(prefix + suffix))
        line = prefix + _clip_cols(h.get("decidir", ""), budget) + suffix
        record.append(line)
        if not has_rec:
            record.append("    sem recomendação: falta ponteiro de evidência")
    head = _digest_head(code, now)
    count = f"{len(cards)} + 0 estac." + (f" + {len(overflow)} próximo digest" if overflow else "")
    pre = [head, count, *record]
    meta = fused.get("meta", {})
    if meta.get("hitl_scope") == "session":
        pre.extend(_wrap_cols(f"HITL scope: session — {meta.get('hitl_scope_reason')}"))
    if meta.get("hitl_scope_unresolved"):
        pre.extend(_wrap_cols(f"⚠ session scope unresolved: {meta['hitl_scope_unresolved']}"))
    elif meta.get("hitl_source_available") is False:
        pre.append("fonte HITL indisponível — fila não verificada; não abra AskUserQuestion")
    elif not cards:
        pre.append("nenhuma decisão pendente — não abra AskUserQuestion")
        # "0 shown" must never read as "0 exist": an empty slice of a full ledger
        # says how many the ledger holds, and why none of them is this one's.
        total = meta.get("hitl_ledger_total")
        shown = meta.get("hitl_count", 0)
        if (meta.get("hitl_scope") == "session" and meta.get("hitl_session_resolved")
                and isinstance(total, int) and total > shown):
            pre.extend(_wrap_cols(
                f"{shown} of {total} ledger items are this conversation's — the other "
                f"{total - shown} belong to other conversations or carry no provenance. "
                f"`--scope all` shows the whole ledger."))
    if meta.get("hitl_source"):
        pre.extend(_wrap_cols(f"HITL ledger: {meta['hitl_source']}"))
    if meta.get("hitl_warning"):
        pre.extend(_wrap_cols(f"\u26a0 {meta['hitl_warning']}"))
    if overflow:
        pre.append(_overflow_line(overflow))
    tail = [f"harness: {harness}" if harness else None, f"repo: {repo}" if repo else None,
            f"sessão: {session_id[-8:]}" if code else None]
    tail = [t for t in tail if t]
    if tail:
        pre.extend(_wrap_cols(" · ".join(tail)))
    env = {
        "artifact": "hitl-digest",
        "schema": AUQ_SCHEMA,
        "consumer": consumer,
        "code": code,
        "preamble": pre,
        "ask_user_question": {"questions": questions} if questions else None,
        "no_decisions": (not questions and not meta.get("hitl_scope_unresolved")
                         and meta.get("hitl_source_available") is not False),
        "cards": card_meta,
        "overflow": [h.get("id", "") for h in overflow],
        "hitl_source": meta.get("hitl_source"),
        "hitl_source_kind": meta.get("hitl_source_kind"),
        "hitl_source_available": meta.get("hitl_source_available"),
        "hitl_source_dirty": meta.get("hitl_source_dirty"),
        "hitl_source_behind": meta.get("hitl_source_behind"),
        "hitl_warning": meta.get("hitl_warning"),
        **{k: v for k, v in meta.items() if k.startswith("hitl_scope")
           or k.startswith("hitl_session") or k == "hitl_ledger_total"},
    }
    return json.dumps(env, ensure_ascii=False, indent=2) + "\n"


RENDERERS = {
    "tree": render_tree,
    "mermaid": render_mermaid,
    "html": render_html,
    "json": render_json,
}


# ── self-heal (hybrid M.O.: on failure emit a repair-request, not a bare trace) ────
def self_heal_envelope(exc: Exception, ctx: dict) -> str:
    return json.dumps({
        "synopsis_panel_error": True,
        "error_type": type(exc).__name__,
        "error": str(exc),
        "context": ctx,
        "repair_request": (
            "synopsis-panel failed. Likely causes: (1) work-compass-aggregate.py or "
            "hitl-punch-list.py / punch-list.md not found or moved (re-run with explicit "
            "--compass-json / --hitl-md); (2) a changed JSON/column contract in an SSOT "
            "engine (re-align the parse keys). Diagnose at the named source, then re-run."
        ),
    }, ensure_ascii=False, indent=2)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="synopsis-panel — fuse pendencies N-Tree + HITL into one view")
    ap.add_argument("--compass-json", default=None, help="work-compass --json path, '-' for stdin, or omit to call the engine")
    ap.add_argument("--hitl-md", default=os.environ.get("HITL_LEDGER") or None,
                    help="punch-list.md path (default: HITL_LEDGER or ~/Projects/eko-engram/hitl/punch-list.md)")
    ap.add_argument("--hitl-json", default=None, help="pre-parsed HITL JSON array path or '-'")
    ap.add_argument("--format", choices=list(RENDERERS) + [AUQ_FORMAT], default="tree")
    ap.add_argument("--consumer", choices=["human-live", "human-deferred", "machine"], default="human-live",
                    help="ask-user-question only: §7.0 consumer class (the agent decides; human-live = tool available)")
    ap.add_argument("--now", type=int, default=None, help="ask-user-question only: epoch seconds for the digest code (default: clock)")
    ap.add_argument("--harness", default=None, help="ask-user-question only: harness name for the last preamble line")
    ap.add_argument("--repo", default=None, help="ask-user-question only: repo name for the last preamble line")
    ap.add_argument("--scope", choices=["current", "session", "repo", "vault", "all"], default=None,
                    help="pendency scope forwarded to work-compass (default: all). In "
                         "--hitl-only mode it ALSO selects the HITL ledger scope: unspecified "
                         "means THIS conversation's items; an explicit 'all' widens to the "
                         "whole ledger, legacy items included")
    ap.add_argument("--session-id", default=None,
                    help="identity of the invoking conversation (comma-separated for a set, "
                         "compared exactly); default: MAOS_SELF_SESSION_ID, "
                         "CLAUDE_CODE_SESSION_ID, CLAUDE_SESSION_ID, then native "
                         "PI_SESSION_FILE headers and explicit parentSession ancestors")
    ap.add_argument("--this-session-only", action="store_true",
                    help="alias of --scope session for the HITL ledger slice: only the "
                         "items the ledger attributes to THIS conversation, in every "
                         "mode (it never widens; it contradicts --scope all)")
    ap.add_argument("--include", choices=["pending", "all"], default="pending")
    ap.add_argument("--hitl-only", action="store_true", help="render only the HITL branch")
    ap.add_argument("--pending-only", action="store_true", help="keep flagged/HITL-bearing pendency nodes")
    ap.add_argument("--title", default="Synopsis — pend\u00eancias + HITL (N-Tree)")
    ap.add_argument("--self-heal", action="store_true", help="emit a repair-request envelope on error instead of a traceback")
    args = ap.parse_args(argv)

    # `--this-session-only` and `--scope all` ask for opposite slices: one narrows
    # to this conversation, the other widens to the whole ledger. Rendering either
    # one would silently ignore the other, so the contradiction is refused BEFORE
    # anything is read or drawn (usage error, exit 2 — never a silent widening).
    if args.this_session_only and args.scope == "all":
        ap.error("--this-session-only contradicts --scope all: one narrows the HITL "
                 "ledger to this conversation, the other widens it to the whole "
                 "ledger. Pass only one.")

    ctx = {"format": args.format, "scope": args.scope or "all", "include": args.include}
    try:
        compass = load_compass(args)
        hitl, hitl_prov = load_hitl(args)

        # ── the HITL scope, applied BEFORE counting, prioritising and rendering ──
        # The ledger is one global queue; a digest that shows all of it answers a
        # question nobody asked. The default in --hitl-only mode is THIS
        # conversation's items, and the filter runs before the counts, so every
        # number in the output describes the slice that was actually shown.
        # Live decision cards use digest scope even alongside a pendency tree.
        # Deferred/machine consumers keep their existing renderer's scope.
        scope_args = (argparse.Namespace(hitl_only=True, scope=args.scope,
                                        this_session_only=args.this_session_only)
                      if args.format == AUQ_FORMAT and args.consumer == "human-live"
                      else args)
        scope, scope_reason = resolve_hitl_scope(scope_args)
        identity = resolve_session_identity(args.session_id)
        scope_info = {
            "scope": scope,
            "reason": scope_reason,
            "session_ids": identity["ids"],
            "session_resolved": identity["resolved"],
            "session_source": identity["source"],
            "unresolved": None,
            "ledger_total": len(hitl) if hitl_prov["available"] else None,
        }
        if scope == "session":
            if not identity["resolved"]:
                # FAIL CLOSED: an unresolved identity is not an empty queue and not a
                # full one. Show nothing, and say the scope could not be resolved.
                scope_info["unresolved"] = identity["note"]
                hitl = []
            else:
                hitl = filter_by_session(hitl, identity)

        fused = fuse(compass, hitl, hitl_only=args.hitl_only,
                     pending_only=args.pending_only, hitl_prov=hitl_prov,
                     hitl_scope=scope_info)
        if args.format == AUQ_FORMAT:
            sid = identity["ids"][0] if len(identity["ids"]) == 1 else None
            sys.stdout.write(render_ask_user_question(
                fused, args.title, hitl, consumer=args.consumer, now=args.now,
                session_id=sid, harness=args.harness, repo=args.repo))
        else:
            sys.stdout.write(RENDERERS[args.format](fused, args.title))
        return 0
    except Exception as exc:  # noqa: BLE001 — hybrid self-heal boundary
        if args.self_heal:
            sys.stderr.write(self_heal_envelope(exc, ctx) + "\n")
        else:
            sys.stderr.write(f"synopsis-panel error: {type(exc).__name__}: {exc}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
