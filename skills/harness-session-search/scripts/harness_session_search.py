#!/usr/bin/env python3
# MAOS — harness-session-search · which AI-harness sessions on this machine mention a term?
# Function: scan the session stores of every AI coding harness installed here and print ONE JSON line
#   per matching session: harness, id, title, cwd, branch, first/last timestamp, size, match count, a
#   short REDACTED match context, liveness (is a live process linked to it?), a lifecycle hint and the
#   harness's own resume command. Per-harness coverage goes to stderr as JSON lines (`"stat"`).
# Read-only: files are opened "rb"; SQLite is opened with mode=ro; `ps`/`lsof`/`zstd -dc` are the only
#   subprocesses. Nothing is written, moved, signalled or resumed.
# Bounded: per-harness wall-clock budget (--timeout), max bytes per file (--max-file-mb), max output
#   records (--max-results), per-term match-count cap, SQLite progress-handler abort.
# Secrets: match_context and title pass the redactor before output; match_context is redacted on the raw
#   JSON window (escaped quotes still mark value boundaries) and again after unescaping, then cut to 160
#   chars; a token cut by the read window is dropped, never shown partially. resume_cmd is emitted only
#   for a shell-safe session id.
# Self-heal: never dispatches a self-heal agent (justified deviation from docs/self-heal-relay.md): it
#   reads transcripts that can hold secrets; an adapter fault is reported in that harness's stat line.
# Portability: Python >= 3.9 stdlib. Optional `zstd` binary for Codex *.jsonl.zst. Store paths are the
#   ones verified on macOS (see SKILL.md coverage table); dot-dir stores are the same on Linux.
# Exit codes ([C06]): 0 at least one match · 1 no match · 2 usage / setup error.
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import json
import math
import os
import re
import select
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.parse
from collections import Counter
from dataclasses import dataclass, field
from stat import S_ISREG
from typing import Callable, Dict, Iterator, List, Optional, Tuple

VERSION = "0.1.0"
CONTEXT_MAX = 160             # max chars of match_context
TITLE_MAX = 120
WINDOW = 512                  # bytes read on each side of the first hit to build match_context
HEAD_BYTES = 64 * 1024        # header window searched for the first timestamp / cwd / branch
TAIL_BYTES = 8 * 1024 * 1024  # tail window walked backwards for the lifecycle hint
COUNT_CAP = 100_000           # per term, per session
MIN_TERM = 3

# ------------------------------------------------------------------------------------------ redaction
_KW = (r"password|passwd|pwd|secret|client[_-]?secret|api[_-]?key|apikey|access[_-]?key|secret[_-]?key|"
       r"private[_-]?key|access[_-]?token|refresh[_-]?token|session[_-]?token|auth[_-]?token|token|"
       r"credentials?")
# (label, pattern, leading groups kept before the marker). Specific formats run before generic ones.
# Parity reference: skills/session-catalog/scripts/session_catalog.py REDACTIONS. This is a separate copy
# on purpose: each skill installs standalone (`npx skills add`). Widen both together.
REDACTIONS: List[Tuple[str, re.Pattern, int]] = [
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)"), 0),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"), 0),
    ("api-key", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{16,}"), 0),
    ("aws-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), 0),
    ("slack-token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"), 0),
    ("google-key", re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}"), 0),
    ("1password-token", re.compile(r"\bops_[A-Za-z0-9]{20,}"), 0),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), 0),
    # a token prefix left by a split (two text blocks, a window edge) is still secret material
    ("token-fragment", re.compile(r"\b(?:gh[pousr]_|github_pat_|sk-ant-|sk-proj-|xox[abprs]-|AIza)[A-Za-z0-9_\-]*"), 0),
    ("auth-header", re.compile(r"(?i)\b(authorization|proxy-authorization|x-api-key|api-key|x-auth-token|"
                               r"cookie|set-cookie)([\"']?\s*[:=]\s*[\"']?)(?:[^\r\n\"'\\]|\\.)+"), 2),
    ("bearer", re.compile(r"(?i)\b(bearer|basic)(\s+)[A-Za-z0-9._~+/=\-]{12,}"), 2),
    ("url-credentials", re.compile(r"(?<=://)[^/\s:@]+:[^/\s@]+@"), 0),
    ("url-secret-param", re.compile(r"(?i)([?&](?:" + _KW + r"|sig|signature|code|key|auth|x-amz-signature|"
                                    r"x-amz-credential)=)[^&#\s]+"), 1),
    # value: a quoted string (escapes kept inside), a string quoted with escaped quotes as it sits inside a
    # raw JSON line (taken up to the next delimiter, so an embedded \" cannot end it early; a nested
    # escaped quote, \\\" in the raw line, is one escape pair and does not close it; the escape units
    # are mutually exclusive, so a value clipped before its closing quote cannot backtrack), or a bare word
    ("assignment", re.compile(r"(?i)(?<![A-Za-z0-9_-])([A-Za-z0-9_-]*?(?:" + _KW + r"))([\"']?\s*[:=]\s*)"
                              r"(\"(?:[^\"\\\r\n]|\\.)+\"|'(?:[^'\\\r\n]|\\.)+'|"
                              r"\\\"(?:\\\\(?:\\.|[^\\\r\n])|\\[^\"\\\r\n]|[^\\\r\n])*\\\"|\\'(?:(?!\\')[^\r\n])*\\'|"
                              r"\\[\"'][^\s,;{}\[\]]*|[^\s\"',;\\]+)"), 2),
    ("email", re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), 0),
    ("cpf", re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"), 0),
    ("opaque-blob", re.compile(r"[A-Za-z0-9+/_-]{24,}={0,2}"), 0),
]


def _blob_like(s: str) -> bool:
    """Base64-ish secret material: upper AND lower AND digits, dense. UUIDs, hex SHAs and paths do not qualify."""
    up, lo, dg = sum(c.isupper() for c in s), sum(c.islower() for c in s), sum(c.isdigit() for c in s)
    return bool(up and lo and dg) and (up + dg) / len(s) >= 0.3


def redact(text: str) -> str:
    for label, rx, keep in REDACTIONS:
        if label == "opaque-blob":
            text = rx.sub(lambda m: "[REDACTED:blob]" if _blob_like(m.group(0)) else m.group(0), text)
        elif label == "url-credentials":
            text = rx.sub("[REDACTED:credentials]@", text)
        else:
            text = rx.sub(lambda m, k=keep, lb=label: "".join(m.group(i) or "" for i in range(1, k + 1))
                          + "[REDACTED:" + lb + "]", text)
    return text


# ------------------------------------------------------------------------------------------ text helpers
_JSON_ESC = re.compile(r"\\(u[0-9a-fA-F]{4}|.)", re.S)
_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")
_DELIM = re.compile(r"[\s\"',;()\[\]{}<>|`]")
_WS = re.compile(r"\s+")


def _unescape(s: str) -> str:
    """Loose JSON-string unescape for a window cut out of a JSON line (may hold partial escapes)."""
    def rep(m: re.Match) -> str:
        c = m.group(1)
        if c[0] == "u":
            try:
                return chr(int(c[1:], 16))
            except ValueError:
                return " "
        return {"n": " ", "t": " ", "r": " ", "b": " ", "f": " "}.get(c, c)
    return pair_surrogates(_JSON_ESC.sub(rep, s))


def pair_surrogates(s: str) -> str:
    """Join escaped UTF-16 surrogate pairs into one character; a lone surrogate becomes U+FFFD (so the
    text can always be written as UTF-8)."""
    return s.encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def dumps(o) -> str:
    return pair_surrogates(json.dumps(o, ensure_ascii=False))


def plain(s: Optional[str], limit: int) -> Optional[str]:
    """Redacted, single-line, control-free, length-capped free text (titles)."""
    if not isinstance(s, str) or not s.strip():
        return None
    s = _WS.sub(" ", _CTRL.sub(" ", redact(s))).strip()
    return s if len(s) <= limit else s[:limit - 1] + "…"


def clip(text: str, term: str, ignore_case: bool) -> str:
    if len(text) <= CONTEXT_MAX:
        return text
    idx = text.lower().find(term.lower()) if ignore_case else text.find(term)
    if idx < 0:  # the term itself was redacted away: centre the window
        idx = len(text) // 2
    tl = min(len(term), CONTEXT_MAX - 2)
    start = max(0, idx - (CONTEXT_MAX - tl) // 2)
    end = min(len(text), start + CONTEXT_MAX)
    start = max(0, end - CONTEXT_MAX)
    out = text[start:end]
    if start > 0:
        out = "…" + out[1:]
    if end < len(text):
        out = out[:-1] + "…"
    return out


def context_at(buf: bytes, pos: int, tlen: int, term: str, ignore_case: bool) -> str:
    """Redacted <=160-char window around buf[pos:pos+tlen], clamped to its line."""
    size = len(buf)
    lo, hi = max(0, pos - WINDOW), min(size, pos + tlen + WINDOW)
    nl = buf.rfind(b"\n", lo, pos)
    cut_left = nl < 0 and lo > 0
    if nl >= 0:
        lo = nl + 1
    nr = buf.find(b"\n", pos + tlen, hi)
    cut_right = nr < 0 and hi < size
    if nr >= 0:
        hi = nr
    left = buf[lo:pos].decode("utf-8", "replace")
    mid = buf[pos:pos + tlen].decode("utf-8", "replace")
    right = buf[pos + tlen:hi].decode("utf-8", "replace")
    if cut_left:  # the window edge fell inside a token: drop it (it may be the tail of a secret)
        m = _DELIM.search(left)
        left = left[m.end():] if m else ""
    if cut_right:
        last = None
        for last in _DELIM.finditer(right):
            pass
        right = right[:last.start()] if last else ""
    # raw JSON first (an escaped quote cannot end a value early), then the decoded text
    text = _WS.sub(" ", redact(_CTRL.sub(" ", _unescape(redact(left + mid + right))))).strip()
    return clip(text, term, ignore_case)


def iso(v) -> Optional[str]:
    if v is None or v == "" or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        x = float(v)
        if x > 1e14:
            x /= 1e6
        elif x > 1e11:
            x /= 1e3
        try:
            return dt.datetime.fromtimestamp(x, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except (OverflowError, OSError, ValueError):
            return None
    s = re.sub(r"(\.\d{6})\d+", r"\1", str(v).strip()).replace("Z", "+00:00")
    try:
        d = dt.datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_since(s: str) -> float:
    m = re.fullmatch(r"(\d+)([smhdw])", s.strip())
    if m:
        return time.time() - int(m.group(1)) * {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[m.group(2)]
    stamp = iso(s)
    if stamp is None:
        raise ValueError(s)
    return dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()


# ------------------------------------------------------------------------------------------ buffers
_TS_RX = re.compile(rb'"timestamp"\s*:\s*"([^"\\]{8,40})"')
_CWD_RX = re.compile(rb'"cwd"\s*:\s*"((?:[^"\\]|\\.){1,4096})"')
_BRANCH_RX = re.compile(rb'"gitBranch"\s*:\s*"((?:[^"\\]|\\.){1,512})"')


def head_str(buf: bytes, rx: re.Pattern) -> Optional[str]:
    m = rx.search(buf[:HEAD_BYTES])
    if not m:
        return None
    raw = m.group(1).decode("utf-8", "replace")
    try:
        return json.loads('"' + raw + '"')
    except ValueError:
        return _unescape(raw)


def header_objs(buf: bytes, max_lines: int = 4, max_len: int = 256 * 1024) -> List[dict]:
    out: List[dict] = []
    pos, n = 0, len(buf)
    for _ in range(max_lines):
        if pos >= n:
            break
        e = buf.find(b"\n", pos, min(n, pos + max_len))
        if e < 0:
            if n - pos > max_len:
                break
            e = n
        try:
            o = json.loads(buf[pos:e])
        except ValueError:
            o = None
        if isinstance(o, dict):
            out.append(o)
        pos = e + 1
    return out


def tail_lines(buf: bytes, limit: int = TAIL_BYTES) -> Iterator[bytes]:
    """Complete lines of the last `limit` bytes, newest first."""
    end, floor = len(buf), max(0, len(buf) - limit)
    while end > floor:
        nl = buf.rfind(b"\n", floor, end)
        if nl == end - 1:
            end = nl
            continue
        if nl < 0 and floor > 0:
            return  # partial line at the window edge
        yield buf[nl + 1:end]
        if nl < 0:
            return
        end = nl


def line_at(buf: bytes, pos: int, limit: int = 1 << 20) -> Optional[bytes]:
    s = buf.rfind(b"\n", max(0, pos - limit), pos)
    if s < 0 and pos > limit:
        return None
    e = buf.find(b"\n", pos, pos + limit)
    if e < 0:
        if len(buf) - pos > limit:
            return None
        e = len(buf)
    return buf[s + 1:e]


def last_field(buf: bytes, marker: bytes, key: str) -> Optional[str]:
    pos = buf.rfind(marker)
    line = line_at(buf, pos) if pos >= 0 else None
    if not line:
        return None
    try:
        v = json.loads(line).get(key)
    except (ValueError, AttributeError):
        return None
    return v if isinstance(v, str) else None


def read_regular(path: str, limit: int, prefix: bool = False) -> Tuple[Optional[bytes], str]:
    """Bounded read of a regular file that never blocks: the open is O_NONBLOCK and the opened descriptor
    must be a regular file (a FIFO, socket or device is refused unread).
    -> (data, "") or (None, "absent" | "unreadable" | "large"); prefix=True returns the first `limit`
    bytes of a larger file instead of "large"."""
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(path, flags)
    except (FileNotFoundError, NotADirectoryError):
        return None, "absent"
    except OSError:
        return None, "unreadable"
    try:
        with os.fdopen(fd, "rb") as fh:
            if not S_ISREG(os.fstat(fh.fileno()).st_mode):
                return None, "unreadable"
            data = fh.read(limit if prefix else limit + 1)
    except OSError:
        return None, "unreadable"
    if len(data) > limit:
        return None, "large"
    return data, ""


def load_json(path: str, limit: int = 8 << 20, ctx: Optional["Ctx"] = None):
    """Parsed JSON or None. With ctx, a present but unreadable or non-regular file is a coverage gap."""
    data, why = read_regular(path, limit)
    if data is None:
        if why == "unreadable" and ctx is not None:
            ctx.stat.skipped_unreadable += 1
            ctx.stat.note("metadata file unreadable or not a regular file: skipped")
        return None
    try:
        return json.loads(data)
    except (ValueError, RecursionError):
        return None


def _gap(ctx: "Ctx", exc: OSError) -> None:
    ctx.stat.skipped_unreadable += 1
    ctx.stat.note("directory not listable (%s): coverage incomplete" % type(exc).__name__)


def scandir(path: str, ctx: Optional["Ctx"] = None) -> list:
    """Sorted entries of `path`; an absent directory is []. With ctx, a listing failure counts as a
    coverage gap (skipped_unreadable) and an expired budget stops discovery (timed_out)."""
    if ctx is not None and ctx.expired():
        return []
    try:
        with os.scandir(path) as it:
            return sorted(it, key=lambda e: e.name)
    except (FileNotFoundError, NotADirectoryError):
        return []
    except OSError as exc:
        if ctx is not None:
            _gap(ctx, exc)
        return []


def scandir_dirs(path: str, ctx: Optional["Ctx"] = None) -> list:
    out = []
    for e in scandir(path, ctx):
        try:
            if e.is_dir(follow_symlinks=False):
                out.append(e)
        except OSError:
            continue
    return out


def walk(root: str, ctx: "Ctx") -> Iterator[Tuple[str, List[str], List[str]]]:
    """os.walk with sorted subdirs, listing failures counted as coverage gaps, bounded by the deadline."""
    def onerror(exc: OSError) -> None:
        if not isinstance(exc, (FileNotFoundError, NotADirectoryError)):
            _gap(ctx, exc)
    for dirpath, dirnames, filenames in os.walk(root, onerror=onerror):
        if ctx.expired():
            return
        dirnames.sort()
        yield dirpath, dirnames, filenames


def walk_files(root: str, max_depth: int, pred: Callable[[str], bool], ctx: "Ctx") -> List[str]:
    out: List[str] = []
    for dirpath, dirnames, filenames in walk(root, ctx):
        if dirpath[len(root):].count(os.sep) >= max_depth:
            dirnames[:] = []
        out += [os.path.join(dirpath, f) for f in sorted(filenames) if pred(f)]
    return out


def abs_path(v) -> Optional[str]:
    return v if isinstance(v, str) and os.path.isabs(v) else None


# ------------------------------------------------------------------------------------------ run context
@dataclass
class Proc:
    pid: int
    tty: str
    args: str
    names: frozenset
    cwd: Optional[str] = None


@dataclass
class Stat:
    harness: str
    stores: List[str] = field(default_factory=list)
    readable: str = "yes"
    files_scanned: int = 0
    rows_scanned: int = 0
    skipped_large: int = 0
    skipped_unreadable: int = 0
    timed_out: bool = False
    matches: int = 0
    elapsed_s: float = 0.0
    notes: List[str] = field(default_factory=list)

    def note(self, s: str) -> None:
        if s not in self.notes:
            self.notes.append(s)


@dataclass
class Ctx:
    home: str
    terms: List[str]
    ignore_case: bool
    since: Optional[float]
    max_bytes: int
    deadline: float
    procs: Optional[List[Proc]]
    stat: Stat
    claude_dir: Optional[str] = None  # CLAUDE_CONFIG_DIR, honoured only without an explicit --home
    matchers: list = field(default_factory=list)
    forms: Dict[str, List[str]] = field(default_factory=dict)  # term -> its literal and JSON-escaped spellings

    def __post_init__(self) -> None:
        for t in self.terms:
            tb = t.encode("utf-8")
            # stores are JSON: a quote, backslash, control or non-ASCII character may be stored escaped.
            # re.I on bytes folds ASCII only, so with --ignore-case the lower/upper/casefold spellings of
            # the term are searched too (each literal and JSON-escaped), e.g. CAFÉ also finds café/caf\u00e9.
            variants = dict.fromkeys([t, t.lower(), t.upper(), t.casefold()] if self.ignore_case else [t])
            forms = [tb] + [f for f in dict.fromkeys(v.encode("utf-8") if a is None
                                                     else json.dumps(v, ensure_ascii=a)[1:-1].encode("utf-8")
                                                     for v in variants for a in (None, False, True)) if f != tb]
            rx = None
            if self.ignore_case or len(forms) > 1:
                rx = re.compile(b"|".join(re.escape(f) for f in forms), re.I if self.ignore_case else 0)
            self.matchers.append((t, tb, rx))
            self.forms[t] = [f.decode("utf-8") for f in forms]
        self.pids = {p.pid for p in self.procs} if self.procs is not None else set()
        self.by_pid = {p.pid: p for p in self.procs} if self.procs is not None else {}

    def p(self, *parts: str) -> str:
        return os.path.join(self.home, *parts)

    def claude(self, *parts: str) -> str:
        return os.path.join(self.claude_dir or os.path.join(self.home, ".claude"), *parts)

    def expired(self) -> bool:
        if time.monotonic() > self.deadline:
            self.stat.timed_out = True
            return True
        return False

    def old(self, when: Optional[float]) -> bool:
        return self.since is not None and when is not None and when < self.since

    def alive(self, pid) -> bool:
        """A registry/lease/lock PID counts only if that process is running AND is this harness's binary:
        a stale file whose PID was reused by an unrelated process must not read as live."""
        if not isinstance(pid, int) or pid not in self.pids:
            return False
        return proc_is_harness(self.by_pid[pid], self.stat.harness)


@dataclass
class Hit:
    counts: Dict[str, int]
    context: str


SCAN_CHUNK = 4 * 1024 * 1024  # a larger buffer is matched chunk by chunk so the deadline can interrupt it


def _count_term(buf: bytes, tb: bytes, rx, maxlen: int, ctx: Ctx) -> Tuple[int, int, int]:
    """-> (count, first position, first match length) for one term. Buffers over SCAN_CHUNK are matched in
    chunks (with a maxlen-1 overlap, counting a match only in the chunk where it starts) and the deadline is
    checked between chunks: on expiry the partial result is returned and stat.timed_out is set."""
    n, pos, ln = 0, -1, len(tb)
    size = len(buf)
    for start in range(0, max(size, 1), SCAN_CHUNK):
        if start and ctx.expired():
            break
        end = min(start + SCAN_CHUNK, size)
        seg = buf if size <= SCAN_CHUNK else buf[start:min(end + maxlen - 1, size)]
        if rx is None:
            p = seg.find(tb)
            while p >= 0 and n < COUNT_CAP and start + p < end:
                if pos < 0:
                    pos = start + p
                n += 1
                p = seg.find(tb, p + len(tb))
        else:
            for m in rx.finditer(seg):
                if start + m.start() >= end:
                    break
                if pos < 0:
                    pos, ln = start + m.start(), m.end() - m.start()
                n += 1
                if n >= COUNT_CAP:
                    break
        if n >= COUNT_CAP:
            break
    return n, pos, ln


def scan_buffer(buf: bytes, ctx: Ctx) -> Optional[Hit]:
    counts: Dict[str, int] = {}
    first, first_len, first_term = -1, 0, ""
    for term, tb, rx in ctx.matchers:
        maxlen = max(len(f.encode("utf-8")) for f in ctx.forms[term])
        n, pos, ln = _count_term(buf, tb, rx, maxlen, ctx)
        if n:
            counts[term] = n
            if first < 0 or pos < first:
                first, first_len, first_term = pos, ln, term
    if not counts:
        return None
    return Hit(counts, context_at(buf, first, first_len, first_term, ctx.ignore_case))


def merge(a: Optional[Hit], b: Optional[Hit]) -> Optional[Hit]:
    if a is None or b is None:
        return a or b
    return Hit(dict(Counter(a.counts) + Counter(b.counts)), a.context)


def zstd_bytes(path: str, ctx: Ctx) -> Tuple[Optional[bytes], str]:
    """Decompress within the harness budget: output is drained with select() against the deadline and
    capped at max_bytes; on either limit the decompressor is killed and reaped."""
    exe = shutil.which("zstd")
    if not exe:
        ctx.stat.note("zstd binary not found: *.zst sessions not scanned")
        return None, "unreadable"
    try:
        proc = subprocess.Popen([exe, "-dcq", "--", path], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None, "unreadable"
    chunks: List[bytes] = []
    size, why, fd = 0, "", proc.stdout.fileno()
    try:
        while True:
            left = ctx.deadline - time.monotonic()
            if left <= 0:
                why = "timeout"
                break
            if not select.select([fd], [], [], min(left, 0.5))[0]:
                continue
            chunk = os.read(fd, 1 << 20)
            if not chunk:
                break
            size += len(chunk)
            if size > ctx.max_bytes:
                why = "large"
                break
            chunks.append(chunk)
    finally:
        if why:
            proc.kill()
        proc.stdout.close()
        try:
            proc.wait(timeout=max(0.1, ctx.deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            why = why or "timeout"
    if why:
        if why == "timeout":
            ctx.stat.timed_out = True
        return None, why
    return (b"".join(chunks), "") if proc.returncode == 0 else (None, "unreadable")


def read_session(path: str, ctx: Ctx) -> Tuple[Optional[bytes], str]:
    if path.endswith(".zst"):
        return zstd_bytes(path, ctx)
    data, why = read_regular(path, ctx.max_bytes)
    return data, ("unreadable" if why == "absent" else why)  # vanished after stat: a race, not absence


def scan_path(path: str, ctx: Ctx, meta_fn=None, since: bool = True):
    """-> (status, hit, meta, stat_result). status: hit|scanned|old|empty|large|absent|unreadable|timeout."""
    try:
        st = os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return "absent", None, None, None
    except OSError:
        return "unreadable", None, None, None
    if not S_ISREG(st.st_mode):
        return "unreadable", None, None, st
    # since=False: a file of a multi-file session (Kiro, Grok, Copilot) is never cut by its own mtime; the
    # session as a whole is filtered by its last activity in run()
    if since and ctx.old(st.st_mtime):
        return "old", None, None, st
    if st.st_size == 0:
        return "empty", None, None, st
    if st.st_size > ctx.max_bytes:
        return "large", None, None, st
    if ctx.expired():
        return "timeout", None, None, st
    buf, why = read_session(path, ctx)
    if buf is None:
        return why, None, None, st
    hit = scan_buffer(buf, ctx)
    if hit is None:
        return ("timeout" if ctx.expired() else "scanned"), None, None, st
    return "hit", hit, (meta_fn(buf, path, st) if meta_fn else {}), st


def tally(stat: Stat, status: str) -> None:
    """An optional file that does not exist ("absent") is no coverage gap and counts nowhere."""
    if status in ("scanned", "hit"):
        stat.files_scanned += 1
    elif status == "large":
        stat.skipped_large += 1
    elif status == "unreadable":
        stat.skipped_unreadable += 1
    elif status == "timeout":
        stat.timed_out = True


def scan_many(ctx: Ctx, paths: List[str], meta_fn, workers: int = 1):
    if workers <= 1:
        for p in paths:
            status, hit, meta, st = scan_path(p, ctx, meta_fn)
            tally(ctx.stat, status)
            if status == "timeout":
                return
            if hit:
                yield p, hit, meta, st
        return
    ex = cf.ThreadPoolExecutor(workers)
    futs = [ex.submit(scan_path, q, ctx, meta_fn) for q in paths]
    try:
        for p, fut in zip(paths, futs):
            try:
                status, hit, meta, st = fut.result(timeout=max(0.0, ctx.deadline - time.monotonic()))
            except cf.TimeoutError:
                status, hit = "timeout", None
            tally(ctx.stat, status)
            if status == "timeout":  # same contract as the sequential path: stop at the deadline
                return
            if hit:
                yield p, hit, meta, st
    finally:
        # never-started tasks are dropped; an in-flight read is bounded by --max-bytes and is not waited for
        ex.shutdown(wait=False, cancel_futures=True)


def _wal_mode(path: str) -> bool:
    head, _why = read_regular(path, 20, prefix=True)  # non-blocking, regular files only (a FIFO is refused)
    if head is None:
        return False
    return len(head) == 20 and head[:16] == b"SQLite format 3\x00" and head[18] == 2


def sqlite_ro(path: str, ctx: Ctx) -> Optional[sqlite3.Connection]:
    """Read-only open that never creates files next to the store. mode=ro on a WAL database without its
    -wal/-shm sidecars would create them, so then the store is opened immutable: with no -wal file there is
    no uncheckpointed data to miss, and a lone -wal (no -shm) is reported as a coverage note."""
    try:
        regular = S_ISREG(os.stat(path).st_mode)
    except OSError:
        regular = False
    if not regular:  # a FIFO, socket or device must never reach open()/sqlite: coverage gap instead
        ctx.stat.skipped_unreadable += 1
        ctx.stat.note("sqlite store is not a regular file: " + path)
        return None
    uri = "file:" + urllib.parse.quote(os.path.abspath(path)) + "?mode=ro"
    suffixes: Tuple[str, ...] = ("", "&immutable=1")
    if _wal_mode(path) and not (os.path.exists(path + "-wal") and os.path.exists(path + "-shm")):
        suffixes = ("&immutable=1",)
        if os.path.exists(path + "-wal"):
            ctx.stat.note("sqlite -wal without -shm: opened immutable, uncheckpointed WAL data not read")
    for suffix in suffixes:
        try:
            # the busy wait is bounded by the harness deadline, not a fixed 5 s
            wait = max(0.0, min(5.0, ctx.deadline - time.monotonic()))
            con = sqlite3.connect(uri + suffix, uri=True, timeout=wait, check_same_thread=False)
            con.text_factory = lambda b: b.decode("utf-8", "replace")
            con.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()
        except sqlite3.Error:
            continue
        if suffix and len(suffixes) > 1:
            ctx.stat.note("opened with immutable=1: a concurrent writer is not coordinated")
        con.set_progress_handler(lambda: 1 if time.monotonic() > ctx.deadline else 0, 20000)
        return con
    ctx.stat.skipped_unreadable += 1
    ctx.stat.note("sqlite store unreadable: " + path)
    return None


def table_cols(con: sqlite3.Connection, table: str) -> set:
    try:
        return {r[1] for r in con.execute("PRAGMA table_info(%s)" % table)}
    except sqlite3.Error:
        return set()


def record(harness: str, sid: str, hit: Hit, *, st=None, path=None, variant=None, parent=None, title=None,
           cwd=None, branch=None, first_ts=None, last_ts=None, size=None, lifecycle="unknown",
           resume_cmd=None, resume_cwd=None, tags=None, live=None) -> dict:
    if last_ts is None and st is not None:
        last_ts = st.st_mtime
    if size is None and st is not None:
        size = st.st_size
    return {
        "harness": harness, "variant": variant, "session_id": sid, "parent_session": parent,
        "title": plain(title, TITLE_MAX), "cwd": cwd if isinstance(cwd, str) and cwd else None,
        "branch": branch if isinstance(branch, str) and branch else None,
        "first_ts": iso(first_ts), "last_ts": iso(last_ts), "size": size,
        "match_count": sum(hit.counts.values()), "term_counts": hit.counts, "match_context": hit.context,
        "liveness": "unknown", "live_pids": [], "liveness_via": None, "lifecycle": lifecycle,
        "resume_cmd": resume_cmd, "resume_cwd": resume_cwd, "path": path, "tags": tags or [], "_live": live,
    }


# ------------------------------------------------------------------------------------------ lifecycle
def omp_lifecycle(buf: bytes) -> str:
    """omp's own rule (pi-coding-agent session-listing.ts statusFromTailMessage): last `message` entry."""
    for line in tail_lines(buf):
        if b'"message"' not in line:
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        m = o.get("message") if isinstance(o, dict) and o.get("type") == "message" else None
        if not isinstance(m, dict):
            continue
        role = m.get("role")
        if role == "assistant":
            sr = m.get("stopReason")
            if sr in ("error", "aborted"):
                return sr
            if sr == "length":
                return "interrupted"
            c = m.get("content")
            if isinstance(c, list) and any(isinstance(b, dict) and b.get("type") == "toolCall" for b in c):
                return "interrupted"
            return "complete"
        if role == "toolResult":
            return "interrupted"
        if role == "user":
            return "pending"
        return "unknown"
    return "unknown"


def cc_lifecycle(buf: bytes, subagent: bool = False) -> str:
    """Claude Code: last non-meta, non-sidechain user/assistant entry. In a subagent's own file every entry
    is a sidechain entry and describes the subagent itself, so there they count."""
    for line in tail_lines(buf):
        if b'"type"' not in line:  # the parsed `type` below decides; formatting may add whitespace
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        t = o.get("type") if isinstance(o, dict) else None
        if t not in ("user", "assistant") or o.get("isMeta") or (o.get("isSidechain") and not subagent):
            continue
        m = o.get("message") if isinstance(o.get("message"), dict) else {}
        c = m.get("content")
        blocks = [b for b in c if isinstance(b, dict)] if isinstance(c, list) else []
        if t == "assistant":
            if o.get("isApiErrorMessage"):
                return "error"
            if any(b.get("type") == "tool_use" for b in blocks) or m.get("stop_reason") == "max_tokens":
                return "interrupted"
            return "complete"
        if o.get("toolUseResult") is not None or any(b.get("type") == "tool_result" for b in blocks):
            return "interrupted"
        return "pending"
    return "unknown"


_CODEX_BUSY = {"task_started", "agent_message", "item_completed", "agent_reasoning", "exec_command_begin",
               "exec_command_end", "patch_apply_begin", "patch_apply_end"}


def codex_lifecycle(buf: bytes) -> str:
    for line in tail_lines(buf):
        if b'"event_msg"' not in line:
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        p = o.get("payload") if isinstance(o, dict) and o.get("type") == "event_msg" else None
        k = p.get("type") if isinstance(p, dict) else None
        if k == "task_complete":
            return "complete"
        if k == "turn_aborted":
            return "aborted"
        if k == "user_message":
            return "pending"
        if k in _CODEX_BUSY:
            return "interrupted"
    return "unknown"


# ------------------------------------------------------------------------------------------ adapters
def _cc_files(projects: str, ctx: Ctx) -> List[Tuple[str, Optional[str]]]:
    files: List[Tuple[str, Optional[str]]] = []
    for proj in scandir_dirs(projects, ctx):
        for e in scandir(proj.path, ctx):
            if e.name.endswith(".jsonl") and e.is_file():
                files.append((e.path, None))
            elif e.is_dir(follow_symlinks=False):
                files += [(f.path, e.name) for f in scandir(os.path.join(e.path, "subagents"), ctx)
                          if f.name.endswith(".jsonl")]
    return files


def cc_context(buf: bytes) -> Tuple[Optional[str], Optional[str]]:
    """Latest (cwd, gitBranch) of a Claude transcript: the newest entry that records a cwd wins, and an
    invalid value there is unknown (None), never an older location. Head values only when the tail has none."""
    for line in tail_lines(buf):
        if b'"cwd"' not in line:
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if isinstance(o, dict) and "cwd" in o:
            br = o.get("gitBranch")
            return abs_path(o.get("cwd")), (br if isinstance(br, str) else None)
    return abs_path(head_str(buf, _CWD_RX)), head_str(buf, _BRANCH_RX)


def meta_claude(buf: bytes, path: str, st) -> dict:
    title = last_field(buf, b'"customTitle"', "customTitle") or last_field(buf, b'"aiTitle"', "aiTitle")
    cwd, branch = cc_context(buf)
    return {"title": title, "cwd": cwd, "branch": branch,
            "first_ts": head_str(buf, _TS_RX),
            "lifecycle": cc_lifecycle(buf, subagent=os.path.basename(os.path.dirname(path)) == "subagents")}


def _cc_records(ctx: Ctx, files, harness: str, variant: Optional[str], live: Dict[str, int]) -> List[dict]:
    out = []
    by_path = dict(files)
    for path, hit, meta, st in scan_many(ctx, [f for f, _ in files], meta_claude):
        parent = by_path[path]
        sid = os.path.basename(path)[:-len(".jsonl")]
        rec = record(harness, sid, hit, st=st, path=path, variant=("subagent" if parent else variant),
                     parent=parent, **meta)
        if parent is None and harness == "claude-code":
            rec["resume_cmd"], rec["resume_cwd"] = "claude -r " + sid, meta.get("cwd")
        if sid in live:
            rec["_live"] = (live[sid], "~/.claude/sessions/<pid>.json registry")
        out.append(rec)
    return out


def adapter_claude_code(ctx: Ctx) -> List[dict]:
    root = ctx.claude("projects")
    if not os.path.isdir(root):
        ctx.stat.readable = "absent"
        return []
    ctx.stat.stores.append(root)
    live: Dict[str, int] = {}
    for e in scandir(ctx.claude("sessions"), ctx):
        o = load_json(e.path, 1 << 20, ctx) if e.name.endswith(".json") else None
        if isinstance(o, dict) and isinstance(o.get("sessionId"), str) and ctx.alive(o.get("pid")):
            live[o["sessionId"]] = o["pid"]
    return _cc_records(ctx, _cc_files(root, ctx), "claude-code", None, live)


def meta_desktop(buf: bytes, path: str, st) -> dict:
    try:
        o = json.loads(buf)
    except ValueError:
        o = {}
    o = o if isinstance(o, dict) else {}
    tags = ["archived"] if o.get("isArchived") else []
    if isinstance(o.get("cliSessionId"), str):
        tags.append("cli-session:" + o["cliSessionId"])
    return {"session_id": o.get("sessionId"), "title": o.get("title"), "cwd": o.get("cwd"),
            "first_ts": o.get("createdAt"), "last_ts": o.get("lastActivityAt"), "tags": tags,
            "lifecycle": "pending" if o.get("interruptedAwaitingPerson") else "unknown"}


def adapter_claude_desktop(ctx: Ctx) -> List[dict]:
    base = ctx.p("Library", "Application Support", "Claude")
    meta_dir, cowork = os.path.join(base, "claude-code-sessions"), os.path.join(base, "local-agent-mode-sessions")
    if not (os.path.isdir(meta_dir) or os.path.isdir(cowork)):
        ctx.stat.readable = "absent"
        return []
    out: List[dict] = []
    if os.path.isdir(meta_dir):
        ctx.stat.stores.append(meta_dir)
        paths = [e.path for acct in scandir_dirs(meta_dir, ctx) for org in scandir_dirs(acct.path, ctx)
                 for e in scandir(org.path, ctx) if e.name.startswith("local_") and e.name.endswith(".json")]
        for path, hit, meta, st in scan_many(ctx, paths, meta_desktop):
            sid = meta.pop("session_id", None) or os.path.basename(path)[:-len(".json")]
            out.append(record("claude-desktop", sid, hit, st=st, path=path, variant="code-session", **meta))
    if os.path.isdir(cowork):
        ctx.stat.stores.append(cowork)
        files: List[Tuple[str, Optional[str]]] = []
        for acct in scandir_dirs(cowork, ctx):
            for org in scandir_dirs(acct.path, ctx):
                for sess in scandir_dirs(org.path, ctx):
                    if sess.name.startswith("local_"):
                        files += _cc_files(os.path.join(sess.path, ".claude", "projects"), ctx)
        out += _cc_records(ctx, files, "claude-desktop", "cowork", {})
    ctx.stat.note("Claude Desktop code sessions keep their transcript in ~/.claude/projects "
                  "(tag cli-session:<id>, searched by the claude-code adapter)")
    return out


def adapter_chatgpt(ctx: Ctx) -> List[dict]:
    base = ctx.p("Library", "Application Support", "com.openai.chat")
    convs = [d for d in scandir_dirs(base, ctx) if d.name.startswith("conversations-v")]
    if not convs:
        ctx.stat.readable = "absent"
        return []
    files = [e.path for d in convs for e in scandir(d.path, ctx) if e.name.endswith(".data")]
    ctx.stat.stores += [d.path for d in convs]
    sample = (read_regular(files[0], 65536, prefix=True)[0] or b"") if files else b""
    ent = 0.0
    if sample:
        cnt = Counter(sample)
        ent = -sum(v / len(sample) * math.log2(v / len(sample)) for v in cnt.values())
    ctx.stat.readable = "encrypted" if ent >= 7.5 else "unknown-format"
    ctx.stat.note("%d conversation files; payload entropy %.2f bits/byte: not searchable" % (len(files), ent))
    return []


_CODEX_NAME = re.compile(r"^rollout-.*?([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"
                         r"\.jsonl(?:\.zst)?$")


def meta_codex(buf: bytes, path: str, st) -> dict:
    meta: dict = {"lifecycle": codex_lifecycle(buf)}
    for o in header_objs(buf, 1, 1 << 20):
        p = o.get("payload") if o.get("type") == "session_meta" else None
        if isinstance(p, dict):
            git = p.get("git") if isinstance(p.get("git"), dict) else {}
            meta.update(cwd=abs_path(p.get("cwd")), first_ts=p.get("timestamp"), branch=git.get("branch"))
            src = p.get("source")
            if isinstance(src, dict) and "subagent" in src:  # a child thread: resume its parent, not it
                meta["variant"] = "subagent"
                par = next((v for k, v in _items(src["subagent"]) if k == "parent_thread_id"
                            and isinstance(v, str) and v), None)
                if par:
                    meta["parent"] = par
    # a session can change directory: the newest turn_context is the current cwd (invalid there = unknown)
    for line in tail_lines(buf):
        if b'"turn_context"' not in line:
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        p = o.get("payload") if isinstance(o, dict) and o.get("type") == "turn_context" else None
        if isinstance(p, dict):
            meta.update(cwd=abs_path(p.get("cwd")), cwd_final=True)
            break
    return meta


def _items(o, depth: int = 0) -> Iterator[Tuple[str, object]]:
    if depth > 16:
        return
    if isinstance(o, dict):
        for k, v in o.items():
            yield k, v
            yield from _items(v, depth + 1)
    elif isinstance(o, list):
        for v in o:
            yield from _items(v, depth + 1)


def adapter_codex(ctx: Ctx) -> List[dict]:
    root = ctx.p(".codex")
    dirs = [d for d in (os.path.join(root, "sessions"), os.path.join(root, "archived_sessions")) if os.path.isdir(d)]
    if not dirs:
        ctx.stat.readable = "absent"
        return []
    ctx.stat.stores += dirs
    threads: Dict[str, dict] = {}
    dbs = sorted((e.path for e in scandir(root, ctx) if re.fullmatch(r"state_\d+\.sqlite", e.name)),
                 key=lambda p: int(re.findall(r"\d+", os.path.basename(p))[-1]))
    con = sqlite_ro(dbs[-1], ctx) if dbs else None
    if con is not None:
        try:
            cols = table_cols(con, "threads")
            want = [c for c in ("id", "title", "cwd", "git_branch", "archived", "created_at", "updated_at") if c in cols]
            if "id" in want:
                threads = {r[0]: dict(zip(want, r)) for r in con.execute("SELECT %s FROM threads" % ",".join(want))}
                ctx.stat.stores.append(dbs[-1])
                ctx.stat.rows_scanned += len(threads)
        except sqlite3.Error:
            ctx.stat.note("codex threads index unreadable")
        finally:
            con.close()
    # the index's title, cwd and branch are searched too: a term found only there still finds the session
    idx_hits: Dict[str, Hit] = {}
    for tid, th in threads.items():
        text = "\n".join(th[k] for k in ("title", "cwd", "git_branch") if isinstance(th.get(k), str))
        h = scan_buffer(text.encode("utf-8", "replace"), ctx) if text else None
        if h:
            idx_hits[tid] = h
    paths = [p for d in dirs for p in walk_files(d, 3, lambda f: bool(_CODEX_NAME.match(f)), ctx)]
    out: List[dict] = []

    def emit(sid: str, hit: Hit, meta: dict, st, path: str) -> None:
        th = threads.get(sid, {})
        tags = ["archived"] if th.get("archived") or os.sep + "archived_sessions" + os.sep in path else []
        if not meta.pop("cwd_final", False):
            meta["cwd"] = meta.get("cwd") or abs_path(th.get("cwd"))
        meta["branch"] = meta.get("branch") or th.get("git_branch")
        if st is None:
            meta.setdefault("first_ts", th.get("created_at"))
            meta.setdefault("last_ts", th.get("updated_at"))
        child = meta.get("variant") == "subagent"
        untyped = bool(meta.pop("_untyped", False))  # found by the index only, transcript header not read
        if untyped:
            tags = tags + ["resume-suppressed:session-type-unknown"]
        no_resume = child or untyped
        out.append(record("codex", sid, hit, st=st, path=path, title=th.get("title"), tags=tags,
                          resume_cmd=None if no_resume else "codex resume " + sid,
                          resume_cwd=None if no_resume else meta.get("cwd"), **meta))

    seen = set()
    for path, hit, meta, st in scan_many(ctx, paths, meta_codex, workers=8):
        sid = _CODEX_NAME.match(os.path.basename(path)).group(1)
        seen.add(sid)
        emit(sid, merge(hit, idx_hits.get(sid)), meta, st, path)
    by_sid: Dict[str, str] = {}
    for p in paths:
        by_sid.setdefault(_CODEX_NAME.match(os.path.basename(p)).group(1), p)
    for sid, hit in idx_hits.items():
        if sid in seen or ctx.expired():
            continue
        path, meta, st = by_sid.get(sid), {"lifecycle": "unknown", "_untyped": True}, None
        if path:
            try:
                st = os.stat(path)
            except OSError:
                st = None
            buf = read_session(path, ctx)[0] if st is not None and st.st_size <= ctx.max_bytes else None
            if buf is not None:
                meta = meta_codex(buf, path, st)  # header read: the session type (subagent or not) is known
        elif dbs:
            path = dbs[-1] + "#threads/" + sid
        if ctx.old(st.st_mtime if st is not None else _epoch(iso(threads[sid].get("updated_at")))):
            continue
        emit(sid, hit, meta, st, path)
    return out


def _omp_sid(path: str) -> str:
    stem = os.path.basename(path)
    stem = stem[:-len(".jsonl")] if stem.endswith(".jsonl") else stem
    return stem.split("_", 1)[1] if "_" in stem and re.match(r"\d{4}-\d{2}-\d{2}T", stem) else stem


def meta_omp(buf: bytes, path: str, st) -> dict:
    title, sess = None, {}
    for o in header_objs(buf):
        if o.get("type") == "title" and isinstance(o.get("title"), str) and o["title"].strip():
            title = o["title"]
        elif o.get("type") == "session":
            sess = o
    parent = sess.get("parentSession")
    return {"session_id": sess.get("id"), "title": title or sess.get("title"), "cwd": sess.get("cwd"),
            "first_ts": sess.get("timestamp") or head_str(buf, _TS_RX), "lifecycle": omp_lifecycle(buf),
            "parent": _omp_sid(parent) if isinstance(parent, str) and parent else None,
            "is_session": bool(sess)}


def adapter_omp(ctx: Ctx) -> List[dict]:
    root = ctx.p(".omp", "agent", "sessions")
    if not os.path.isdir(root):
        ctx.stat.readable = "absent"
        return []
    ctx.stat.stores.append(root)
    arch = load_json(ctx.p(".omp", "agent", "omp-web-archived.json"), ctx=ctx)
    archived = set(arch.get("archived") or []) if isinstance(arch, dict) else set()
    # terminal breadcrumb: ~/.omp/agent/terminal-sessions/<tty> = "<cwd>\n<session file>"; linked to a live
    # omp process on that tty it proves which session that process runs.
    crumbs: Dict[str, Tuple[int, str]] = {}
    omp_tty = {p.tty: p.pid for p in ctx.procs or [] if "omp" in p.names and p.tty not in ("", "?", "??")}
    for e in scandir(ctx.p(".omp", "agent", "terminal-sessions"), ctx):
        if e.name in omp_tty:
            data = read_regular(e.path, 65536, prefix=True)[0]
            lines = data.decode("utf-8", "replace").splitlines() if data else []
            if len(lines) >= 2 and lines[1].strip():
                crumbs[os.path.realpath(lines[1].strip())] = (omp_tty[e.name], e.name)
    files: List[Tuple[str, bool]] = []
    for proj in scandir_dirs(root, ctx):
        for e in scandir(proj.path, ctx):
            if e.name.endswith(".jsonl") and e.is_file():
                files.append((e.path, False))
            elif e.is_dir(follow_symlinks=False):
                files += [(p, True) for p in walk_files(e.path, 3, lambda f: f.endswith(".jsonl"), ctx)]
    sub = dict(files)
    out = []
    for path, hit, meta, st in scan_many(ctx, [f for f, _ in files], meta_omp):
        if not meta.pop("is_session"):  # changes.jsonl, local/**/_mutation-log.jsonl: not transcripts
            ctx.stat.note("skipped *.jsonl without a session header (change/mutation logs)")
            continue
        sid = meta.pop("session_id", None) or _omp_sid(path)
        parent = meta.pop("parent", None)
        is_sub = sub[path]
        rec = record("omp", sid, hit, st=st, path=path, variant=("subagent" if is_sub else None),
                     parent=parent, tags=(["omp-web-archived"] if sid in archived else []), **meta)
        if not is_sub:
            rec["resume_cmd"], rec["resume_cwd"] = "omp -r " + sid, meta.get("cwd")
        link = crumbs.get(os.path.realpath(path))
        if link:
            rec["_live"] = (link[0], "~/.omp/agent/terminal-sessions/%s + ps tty" % link[1])
        out.append(rec)
    return out


def adapter_omp_web(ctx: Ctx) -> List[dict]:
    marks = [ctx.p(".omp", "agent", n) for n in ("omp-web-archived.json", "omp-web-trusted-projects.json")]
    if not any(os.path.isfile(m) for m in marks):
        ctx.stat.readable = "absent"
        return []
    ctx.stat.readable = "shared-store"
    ctx.stat.stores = [m for m in marks if os.path.isfile(m)]
    ctx.stat.note("omp-web keeps no transcripts of its own: it serves ~/.omp/agent/sessions (searched by the "
                  "omp adapter); sessions it archived carry the tag omp-web-archived on omp records")
    return []


def meta_prime(buf: bytes, path: str, st) -> dict:
    sess = next((o for o in header_objs(buf) if o.get("type") == "session"), {})
    git = sess.get("git") if isinstance(sess.get("git"), dict) else {}
    return {"session_id": sess.get("id"), "cwd": sess.get("cwd"), "first_ts": sess.get("timestamp"),
            "title": last_field(buf, b'"session_info"', "name"), "branch": git.get("branch"),
            "lifecycle": omp_lifecycle(buf)}


def adapter_prime_agent(ctx: Ctx) -> List[dict]:
    root = ctx.p(".prime", "agent", "sessions")
    if not os.path.isdir(root):
        ctx.stat.readable = "absent"
        return []
    ctx.stat.stores.append(root)
    out = []
    paths = [e.path for e in scandir(root, ctx) if e.name.endswith(".jsonl")]
    for path, hit, meta, st in scan_many(ctx, paths, meta_prime):
        sid = meta.pop("session_id", None) or os.path.basename(path)[:-len(".jsonl")]
        out.append(record("prime-agent", sid, hit, st=st, path=path, resume_cmd="prime-agent -r " + sid,
                          resume_cwd=meta.get("cwd"), **meta))
    return out


def _vscode_cwd(ws_json: str, ctx: Ctx) -> Optional[str]:
    o = load_json(ws_json, 1 << 16, ctx)
    uri = (o.get("folder") or o.get("workspace")) if isinstance(o, dict) else None
    if not isinstance(uri, str):
        return None
    u = urllib.parse.urlparse(uri)
    return urllib.parse.unquote(u.path) if u.scheme in ("file", "") else uri


def meta_vscode(buf: bytes, path: str, st) -> dict:
    v = None
    if path.endswith(".jsonl"):
        first = header_objs(buf, 1, 32 << 20)
        v = first[0].get("v") if first and first[0].get("kind") == 0 else (first[0] if first else None)
    else:
        try:
            v = json.loads(buf)
        except ValueError:
            v = None
    v = v if isinstance(v, dict) else {}
    return {"session_id": v.get("sessionId"), "title": v.get("customTitle"), "first_ts": v.get("creationDate"),
            "last_ts": v.get("lastMessageDate"), "lifecycle": "pending" if v.get("pendingRequests") else "unknown"}


def adapter_vscode(ctx: Ctx) -> List[dict]:
    files: List[Tuple[str, Optional[str], str]] = []
    for variant in ("Code", "Code - Insiders"):
        user = ctx.p("Library", "Application Support", variant, "User")
        if not os.path.isdir(user):
            continue
        ws = os.path.join(user, "workspaceStorage")
        ctx.stat.stores.append(ws)
        for h in scandir_dirs(ws, ctx):
            chat = os.path.join(h.path, "chatSessions")
            if os.path.isdir(chat):
                cwd = _vscode_cwd(os.path.join(h.path, "workspace.json"), ctx)
                files += [(e.path, cwd, variant) for e in scandir(chat, ctx) if e.name.endswith((".json", ".jsonl"))]
        empty = os.path.join(user, "globalStorage", "emptyWindowChatSessions")
        files += [(e.path, None, variant) for e in scandir(empty, ctx) if e.name.endswith((".json", ".jsonl"))]
    if not ctx.stat.stores:
        ctx.stat.readable = "absent"
        return []
    info = {f: (c, v) for f, c, v in files}
    out = []
    # the workspace folder is searched too: a term found only there (the chat never names the folder) still
    # finds the session
    cwd_hits = {f: scan_buffer(c.encode("utf-8", "replace"), ctx) for f, c, _ in files if c}
    seen = set()
    for path, hit, meta, st in scan_many(ctx, [f for f, _, _ in files], meta_vscode):
        seen.add(path)
        sid = meta.pop("session_id", None) or os.path.splitext(os.path.basename(path))[0]
        cwd, variant = info[path]
        out.append(record("vscode", sid, merge(hit, cwd_hits.get(path)), st=st, path=path, variant=variant,
                          cwd=cwd, **meta))
    for path, hit in cwd_hits.items():
        if hit is None or path in seen or ctx.expired():
            continue
        try:
            st = os.stat(path)
        except OSError:
            continue
        if not S_ISREG(st.st_mode) or ctx.old(st.st_mtime):
            continue
        buf = read_regular(path, ctx.max_bytes)[0] if st.st_size <= ctx.max_bytes else None
        meta = meta_vscode(buf, path, st) if buf else {}
        sid = meta.pop("session_id", None) or os.path.splitext(os.path.basename(path))[0]
        cwd, variant = info[path]
        out.append(record("vscode", sid, hit, st=st, path=path, variant=variant, cwd=cwd, **meta))
    return out


def adapter_opencode(ctx: Ctx) -> List[dict]:
    dbp = ctx.p(".local", "share", "opencode", "opencode.db")
    if not os.path.isfile(dbp):
        ctx.stat.readable = "absent"
        return []
    con = sqlite_ro(dbp, ctx)
    if con is None:
        ctx.stat.readable = "unreadable"
        return []
    ctx.stat.stores.append(dbp)
    out = []
    try:
        meta: Dict[str, dict] = {}
        for table in ("session", "session_v2"):
            cols = table_cols(con, table)
            if {"id", "directory", "title", "time_created", "time_updated"} <= cols:
                pc = "parent_id" if "parent_id" in cols else "NULL"
                for r in con.execute("SELECT id, directory, title, time_created, time_updated, %s FROM %s" % (pc, table)):
                    meta.setdefault(r[0], {"cwd": r[1], "title": r[2], "first": r[3], "last": r[4], "parent": r[5]})
        hits: Dict[str, Hit] = {}
        sources = [(t, "session_id", "data") for t in ("part", "message") if {"session_id", "data"} <= table_cols(con, t)]
        sources += [(t, "id", "coalesce(title,'') || char(10) || coalesce(directory,'')")
                    for t in ("session", "session_v2") if t in {"session", "session_v2"} and table_cols(con, t)]
        for table, idcol, expr in sources:
            ctx.stat.rows_scanned += con.execute("SELECT count(*) FROM %s" % table).fetchone()[0]
            for term, _tb, _rx in ctx.matchers:
                # SQLite lower() folds ASCII only, so with -i both sides go through lower() and the
                # forms keep their lower/upper/casefold spellings: non-ASCII case is matched by the
                # variant that has it, never by Python .lower() against an ASCII-only lower().
                pred = "instr(lower(%s), lower(?)) > 0" % expr if ctx.ignore_case else "instr(%s, ?) > 0" % expr
                forms = list(ctx.forms[term])
                q = "SELECT %s, %s FROM %s WHERE %s" % (idcol, expr, table, " OR ".join(pred for _ in forms))
                for sid, data in con.execute(q, forms):
                    h = scan_buffer((data or "").encode("utf-8", "replace"), ctx)
                    if h:
                        hits[sid] = merge(hits.get(sid), Hit({term: h.counts.get(term, 0)}, h.context))
        msg_ok = {"session_id", "data", "time_created"} <= table_cols(con, "message")
        for sid, hit in hits.items():
            m = meta.get(sid, {})
            if ctx.old((m.get("last") or 0) / 1000 if m.get("last") else None):
                continue
            life = "unknown"
            row = con.execute("SELECT data FROM message WHERE session_id=? ORDER BY time_created DESC LIMIT 1",
                              (sid,)).fetchone() if msg_ok else None
            try:
                d = json.loads(row[0]) if row else None
            except ValueError:
                d = None
            if isinstance(d, dict):
                done = isinstance(d.get("time"), dict) and d["time"].get("completed")
                life = ("pending" if d.get("role") == "user" else "error" if d.get("error")
                        else "complete" if done else "interrupted")
            out.append(record("opencode", sid, hit, path=dbp + "#session/" + sid, title=m.get("title"),
                              cwd=m.get("cwd"), first_ts=m.get("first"), last_ts=m.get("last"),
                              parent=m.get("parent"), variant="subagent" if m.get("parent") else None,
                              lifecycle=life, resume_cmd=None if m.get("parent") else "opencode -s " + sid,
                              resume_cwd=None if m.get("parent") else m.get("cwd")))
    except sqlite3.OperationalError as exc:
        if "interrupt" in str(exc):
            ctx.stat.timed_out = True
        else:
            ctx.stat.note("opencode query failed: " + type(exc).__name__)
    finally:
        con.close()
    ctx.stat.note("legacy ~/.local/share/opencode/storage JSON tree not scanned (pre-sqlite sessions)")
    return out


def adapter_kiro(ctx: Ctx) -> List[dict]:
    root = ctx.p(".kiro", "sessions")
    ide = ctx.p("Library", "Application Support", "Kiro", "User", "globalStorage", "kiro.kiroagent")
    if not (os.path.isdir(root) or os.path.isdir(ide)):
        ctx.stat.readable = "absent"
        return []
    out: List[dict] = []
    if os.path.isdir(root):
        ctx.stat.stores.append(root)
        leases = {}
        for e in scandir(ctx.p(".kiro", "session-leases"), ctx):
            if e.name.endswith(".lease"):
                o = load_json(e.path, 1 << 16, ctx)
                if isinstance(o, dict) and ctx.alive(o.get("pid")):
                    leases[e.name[:-len(".lease")]] = o["pid"]
        for h in scandir_dirs(root, ctx):
            for s in scandir_dirs(h.path, ctx):
                if not s.name.startswith("sess_"):
                    continue
                if ctx.expired():
                    return out
                hit, st = None, None
                for name in ("messages.jsonl", "session.json"):
                    status, h1, _m, st1 = scan_path(os.path.join(s.path, name), ctx, since=False)
                    tally(ctx.stat, status)
                    hit = merge(hit, h1)
                    st = st if st is not None and (st1 is None or st.st_mtime >= st1.st_mtime) else (st1 or st)
                if not hit:
                    continue
                o = load_json(os.path.join(s.path, "session.json"), 1 << 22, ctx)
                o = o if isinstance(o, dict) else {}
                ws = o.get("workspacePaths") if isinstance(o.get("workspacePaths"), list) else []
                status = o.get("status")
                life = {"idle": "complete", "failed": "error", "in_progress": "interrupted"}.get(status, "unknown")
                rec = record("kiro", s.name, hit, st=st, path=s.path, variant=o.get("agentMode"),
                             title=o.get("title"), cwd=ws[0] if ws and isinstance(ws[0], str) else None,
                             first_ts=o.get("createdAt"), last_ts=o.get("lastModifiedAt"), lifecycle=life)
                if session_stale(ctx, rec, st):
                    continue
                if s.name in leases:
                    rec["_live"] = (leases[s.name], "~/.kiro/session-leases/%s.lease" % s.name)
                out.append(rec)
    if os.path.isdir(ide):
        ctx.stat.stores.append(ide)
        chats = walk_files(ide, 3, lambda f: f.endswith(".chat"), ctx)

        def meta_chat(buf: bytes, path: str, st) -> dict:
            try:
                o = json.loads(buf)
            except ValueError:
                o = {}
            md = o.get("metadata") if isinstance(o, dict) and isinstance(o.get("metadata"), dict) else {}
            return {"first_ts": md.get("startTime"), "last_ts": md.get("endTime")}
        for path, hit, meta, st in scan_many(ctx, chats, meta_chat):
            out.append(record("kiro", os.path.basename(path)[:-len(".chat")], hit, st=st, path=path,
                              variant="ide-legacy-chat", **meta))
        ctx.stat.note("Kiro IDE workspace-sessions/*/sessions.json title index not scanned; its v2 "
                      "transcripts live in ~/.kiro/sessions")
    return out


def adapter_kiro_cli(ctx: Ctx) -> List[dict]:
    dbp = ctx.p("Library", "Application Support", "kiro-cli", "data.sqlite3")
    if not os.path.isfile(dbp):
        ctx.stat.readable = "absent"
        return []
    con = sqlite_ro(dbp, ctx)
    if con is None:
        ctx.stat.readable = "unreadable"
        return []
    ctx.stat.stores.append(dbp)
    out = []
    try:
        for table in ("conversations_v2", "conversations"):
            cols = table_cols(con, table)
            if not {"key", "value"} <= cols:
                continue
            ctx.stat.rows_scanned += con.execute("SELECT count(*) FROM %s" % table).fetchone()[0]
            extra = ", conversation_id, created_at, updated_at" if {"conversation_id", "created_at", "updated_at"} <= cols \
                else ", NULL, NULL, NULL"
            args = [f for t in ctx.terms for f in ctx.forms[t]]  # with -i: see the opencode note on lower()
            # the key is the conversation's working directory: search it as well as the value
            pat = "instr(lower(%s), lower(?)) > 0" if ctx.ignore_case else "instr(%s, ?) > 0"
            cols_sql = ("key", "value")
            where = " OR ".join(pat % c for _ in args for c in cols_sql)
            for key, value, conv, created, updated in con.execute(
                    "SELECT key, value%s FROM %s WHERE %s" % (extra, table, where),
                    [x for x in args for _ in cols_sql]):
                if ctx.old((updated or 0) / 1000 if updated else None):
                    continue
                hit = scan_buffer(((key or "") + "\n" + (value or "")).encode("utf-8", "replace"), ctx)
                if not hit:
                    continue
                if not conv:
                    try:
                        conv = json.loads(value).get("conversation_id")
                    except (ValueError, AttributeError):
                        conv = None
                sid = conv or key
                out.append(record("kiro-cli", sid, hit, path=dbp + "#" + table, cwd=key, first_ts=created,
                                  last_ts=updated, size=len(value or ""),
                                  resume_cmd=("kiro-cli chat --resume-id " + conv) if conv else None,
                                  resume_cwd=key))
    except sqlite3.OperationalError as exc:
        if "interrupt" in str(exc):
            ctx.stat.timed_out = True
        else:
            ctx.stat.note("kiro-cli query failed: " + type(exc).__name__)
    finally:
        con.close()
    return out


def _strings(o, depth: int = 0) -> Iterator[str]:
    """String leaves of parsed JSON, at most 64 levels deep (deeper nesting is ignored, never a crash)."""
    if depth > 64:
        return
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _strings(v, depth + 1)
    elif isinstance(o, list):
        for v in o:
            yield from _strings(v, depth + 1)


def adapter_grok(ctx: Ctx) -> List[dict]:
    root = ctx.p(".grok", "sessions")
    if not os.path.isdir(root):
        ctx.stat.readable = "absent"
        return []
    ctx.stat.stores.append(root)
    active = set(_strings(load_json(ctx.p(".grok", "active_sessions.json"), 1 << 20, ctx)))
    out = []
    for dirpath, dirnames, filenames in walk(root, ctx):
        if dirpath[len(root):].count(os.sep) >= 4:
            dirnames[:] = []
        if "summary.json" not in filenames:
            continue
        if ctx.expired():
            break
        hit, st = None, None
        for name in ("updates.jsonl", "chat_history.jsonl", "summary.json"):
            if name in filenames:
                status, h1, _m, st1 = scan_path(os.path.join(dirpath, name), ctx, since=False)
                tally(ctx.stat, status)
                hit = merge(hit, h1)
                if st1 is not None and (st is None or st1.st_mtime > st.st_mtime):
                    st = st1
        if not hit:
            continue
        s = load_json(os.path.join(dirpath, "summary.json"), 1 << 22, ctx)
        s = s if isinstance(s, dict) else {}
        info = s.get("info") if isinstance(s.get("info"), dict) else {}
        rel = dirpath[len(root):].strip(os.sep).split(os.sep)
        sid = info.get("id") or rel[-1]
        cwd = info.get("cwd") or urllib.parse.unquote(rel[0])
        parent = rel[-3] if len(rel) >= 3 and rel[-2] == "subagents" else None
        rec = record("grok", sid, hit, st=st, path=dirpath, variant="subagent" if parent else None, parent=parent,
                     title=s.get("session_summary"), cwd=cwd, first_ts=s.get("created_at"),
                     last_ts=s.get("updated_at"), resume_cmd=None if parent else "grok -r " + sid,
                     resume_cwd=None if parent else cwd)
        if session_stale(ctx, rec, st):
            continue
        # the registry proves membership, not which process holds the session: no PID is linked here, the
        # cwd fallback decides liveness and the tag records the registry entry
        if sid in active:
            rec["tags"].append("grok-active-registry")
        out.append(rec)
    return out


def adapter_copilot_cli(ctx: Ctx) -> List[dict]:
    root = ctx.p(".copilot", "session-state")
    if not os.path.isdir(root):
        ctx.stat.readable = "absent"
        return []
    ctx.stat.stores.append(root)
    out = []
    for s in scandir_dirs(root, ctx):
        if ctx.expired():
            break
        hit, st = None, None
        for name in ("events.jsonl", "workspace.yaml"):
            status, h1, _m, st1 = scan_path(os.path.join(s.path, name), ctx, since=False)
            tally(ctx.stat, status)
            hit = merge(hit, h1)
            if st1 is not None and (st is None or st1.st_mtime > st.st_mtime):
                st = st1
        if not hit:
            continue
        ws: Dict[str, str] = {}
        data = read_regular(os.path.join(s.path, "workspace.yaml"), 1 << 16, prefix=True)[0]
        for line in (data.decode("utf-8", "replace").splitlines() if data else []):
            k, sep, v = line.partition(":")
            if sep and not line.startswith((" ", "\t", "-")):
                ws[k.strip()] = v.strip().strip("'\"")
        sid = ws.get("id") or s.name
        rec = record("copilot-cli", sid, hit, st=st, path=s.path, title=ws.get("summary"), cwd=ws.get("cwd"),
                     first_ts=ws.get("created_at"), last_ts=ws.get("updated_at"),
                     resume_cmd="copilot --resume " + sid, resume_cwd=ws.get("cwd"))
        if session_stale(ctx, rec, st):
            continue
        for e in scandir(s.path, ctx):
            m = re.fullmatch(r"inuse\.(\d+)\.lock", e.name)
            if m and ctx.alive(int(m.group(1))):
                rec["_live"] = (int(m.group(1)), "%s/inuse.<pid>.lock" % s.name)
        out.append(rec)
    return out


ADAPTERS: Dict[str, Callable[[Ctx], List[dict]]] = {
    "claude-code": adapter_claude_code, "claude-desktop": adapter_claude_desktop, "chatgpt": adapter_chatgpt,
    "codex": adapter_codex, "omp": adapter_omp, "omp-web": adapter_omp_web, "prime-agent": adapter_prime_agent,
    "vscode": adapter_vscode, "opencode": adapter_opencode, "kiro": adapter_kiro, "kiro-cli": adapter_kiro_cli,
    "grok": adapter_grok, "copilot-cli": adapter_copilot_cli,
}

# ------------------------------------------------------------------------------------------ liveness
CLI_BINARIES = {"claude-code": {"claude"}, "codex": {"codex"}, "omp": {"omp"}, "prime-agent": {"prime-agent"},
                "opencode": {"opencode"}, "kiro": {"kiro-cli", "kiro-cli-chat", "KiroCrew", "Kiro"},
                "kiro-cli": {"kiro-cli", "kiro-cli-chat"}, "grok": {"grok"}, "copilot-cli": {"copilot"}}
APP_MARKERS = {"claude-desktop": ("/Claude.app/",), "chatgpt": ("/ChatGPT.app/",),
               "vscode": ("/Visual Studio Code.app/", "/Visual Studio Code - Insiders.app/")}
APP_LIKE = set(APP_MARKERS) | {"kiro"}  # process cwd says nothing about which session runs inside
_WRAPPERS = {"node", "bun", "deno"}


def exe_names(args: str) -> frozenset:
    toks = args.split()
    if not toks:
        return frozenset()
    first = os.path.basename(toks[0])
    names = {first}
    if first in _WRAPPERS or first.startswith("python"):
        for t in toks[1:4]:
            if not t.startswith("-"):
                names.add(re.sub(r"\.(?:c|m)?js$|\.py$", "", os.path.basename(t)))
                break
    return frozenset(names)


def process_table() -> Optional[List[Proc]]:
    try:
        out = subprocess.run(["ps", "-axo", "pid=,tty=,args="], capture_output=True,
                             timeout=10, check=False).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return None
    procs = []
    for line in out.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) == 3 and parts[0].isdigit():
            procs.append(Proc(int(parts[0]), parts[1], parts[2], exe_names(parts[2])))
    return procs


def proc_is_harness(p: "Proc", harness: str) -> bool:
    if harness in APP_MARKERS:
        return any(m in p.args for m in APP_MARKERS[harness])
    names = CLI_BINARIES.get(harness)
    return bool(names and p.names & names)


def harness_procs(harness: str, procs: Optional[List[Proc]]) -> Optional[List[Proc]]:
    if procs is None:
        return None
    if harness in APP_MARKERS:
        return [p for p in procs if any(m in p.args for m in APP_MARKERS[harness])]
    names = CLI_BINARIES.get(harness)
    return [p for p in procs if p.names & names] if names else None


def fill_cwds(procs: List[Proc]) -> None:
    if not procs:
        return
    try:
        out = subprocess.run(["lsof", "-a", "-d", "cwd", "-Fpn", "-p", ",".join(str(p.pid) for p in procs)],
                             capture_output=True, timeout=15, check=False).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return
    by, cur = {p.pid: p for p in procs}, None
    for line in out.splitlines():
        if line.startswith("p"):
            cur = by.get(int(line[1:])) if line[1:].isdigit() else None
        elif line.startswith("n") and cur is not None:
            cur.cwd = os.path.realpath(line[1:])


def resolve_liveness(rec: dict, hprocs: Optional[List[Proc]]) -> None:
    live = rec.pop("_live", None)
    if live:
        rec.update(liveness="live", live_pids=[live[0]], liveness_via=live[1])
        return
    if hprocs is None:
        rec.update(liveness="unknown", liveness_via="process table unavailable")
    elif not hprocs:
        rec.update(liveness="not-live", liveness_via="no %s process running" % rec["harness"])
    elif rec["harness"] in APP_LIKE:
        rec.update(liveness="unknown", liveness_via="app running; per-session link not determinable")
    elif not rec.get("cwd"):
        rec.update(liveness="unknown", liveness_via="session cwd unknown")
    else:
        want = os.path.realpath(rec["cwd"])
        pids = [p.pid for p in hprocs if p.cwd == want]
        if pids:
            rec.update(liveness="cwd-match", live_pids=pids,
                       liveness_via="%s process with the same cwd (ambiguous)" % rec["harness"])
        elif any(p.cwd is None for p in hprocs):
            rec.update(liveness="unknown", liveness_via="cwd of some %s process unreadable" % rec["harness"])
        else:
            rec.update(liveness="not-live", liveness_via="no %s process at this cwd" % rec["harness"])


# ------------------------------------------------------------------------------------------ main
def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        prog="harness-session-search",
        description="Find which AI-harness sessions on this machine mention a term (path, branch or text). "
                    "Read-only. One JSON line per matching session on stdout; per-harness coverage on stderr.")
    ap.add_argument("terms", nargs="+", metavar="TERM", help="literal text; several terms = OR")
    ap.add_argument("--harness", action="append", default=[],
                    help="comma list, repeatable (default: all): " + ",".join(ADAPTERS))
    ap.add_argument("--since", help="only sessions active since: 30m | 12h | 7d | 2w | ISO date/time")
    ap.add_argument("-i", "--ignore-case", action="store_true")
    ap.add_argument("--timeout", type=float, default=60.0, help="wall-clock budget per harness, seconds (60)")
    ap.add_argument("--max-file-mb", type=float, default=256.0, help="skip larger session files (256)")
    ap.add_argument("--max-results", type=int, default=200, help="cap on printed records (200)")
    ap.add_argument("--home", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--no-procs", action="store_true", help="skip ps/lsof: liveness becomes unknown")
    ap.add_argument("--no-stats", action="store_true", help="do not print per-harness stat lines on stderr")
    ap.add_argument("--version", action="version", version="%(prog)s " + VERSION)
    a = ap.parse_args(argv)

    if any(len(t) < MIN_TERM for t in a.terms):
        ap.error("each TERM needs at least %d characters" % MIN_TERM)
    selected = [h.strip() for spec in a.harness for h in spec.split(",") if h.strip()] or list(ADAPTERS)
    unknown = [h for h in selected if h not in ADAPTERS]
    if unknown:
        ap.error("unknown harness: %s (known: %s)" % (",".join(unknown), ",".join(ADAPTERS)))
    try:
        since = parse_since(a.since) if a.since else None
    except ValueError:
        ap.error("--since: use 30m | 12h | 7d | 2w | an ISO date/time")
    if a.timeout <= 0 or a.max_file_mb <= 0 or a.max_results <= 0:
        ap.error("--timeout, --max-file-mb and --max-results must be positive")

    procs = None if a.no_procs else process_table()
    by_harness = {h: harness_procs(h, procs) for h in selected}
    fill_cwds(list({p.pid: p for ps in by_harness.values() if ps for p in ps}.values()))

    def run(h: str) -> Tuple[List[dict], Stat]:
        stat = Stat(h)
        t0 = time.monotonic()
        cdir = os.environ.get("CLAUDE_CONFIG_DIR") if a.home is None else None
        ctx = Ctx(a.home or os.path.expanduser("~"), a.terms, a.ignore_case, since,
                  int(a.max_file_mb * 1024 * 1024), t0 + a.timeout, procs, stat,
                  claude_dir=os.path.expanduser(cdir) if cdir else None)
        try:
            recs = ADAPTERS[h](ctx)
        except Exception as exc:  # reported on the harness's stat line, never silent
            stat.readable = "error"
            stat.note("adapter error: %s: %s" % (type(exc).__name__, redact(str(exc))[:200]))
            recs = []
        recs = [r for r in recs if not ctx.old(_epoch(r.get("last_ts")))]
        stat.elapsed_s, stat.matches = round(time.monotonic() - t0, 2), len(recs)
        return recs, stat

    results: List[dict] = []
    stats: List[Stat] = []
    with cf.ThreadPoolExecutor(len(selected)) as ex:
        for recs, stat in ex.map(run, selected):
            results += recs
            stats.append(stat)
    results = dedupe(results)
    for s in stats:
        s.matches = sum(1 for r in results if r["harness"] == s.harness)
    for rec in results:
        guard_resume(rec)
        resolve_liveness(rec, by_harness.get(rec["harness"]))
    results.sort(key=lambda r: r.get("last_ts") or "", reverse=True)
    try:
        for rec in results[:a.max_results]:
            sys.stdout.write(dumps(rec) + "\n")
        sys.stdout.flush()
    except BrokenPipeError:
        return 0 if results else 1
    if not a.no_stats:
        for s in stats:
            line = {"stat": "harness", **s.__dict__}
            if s.harness == stats[-1].harness and len(results) > a.max_results:
                line["notes"] = s.notes + ["output truncated to --max-results=%d of %d" % (a.max_results, len(results))]
            sys.stderr.write(dumps(line) + "\n")
    if not results:
        # 0 results is UNKNOWN, never "free": a store can be unreadable, timed out or hold a spelling
        # this search does not cover. Always emitted last (even with --no-stats) so a caller cannot read
        # exit 1 as proof of absence before removing a worktree or branch.
        sys.stderr.write(dumps({"stat": "verdict", "result": "unknown",
                                "note": "no match found; absence is not proven (see per-harness stat lines)"}) + "\n")
    return 0 if results else 1


def dedupe(recs: List[dict]) -> List[dict]:
    """One record per (harness, parent_session, session_id). omp copies a subagent transcript into every
    session that resumes its parent, so one session can sit at several paths: the newest copy wins, a live
    link found on any copy is kept, and the tag copies:N says how many paths held it. The parent is part of
    the key: Claude names subagent files agent-N.jsonl per parent, so equal ids under different parents
    are different sessions."""
    groups: Dict[Tuple[str, Optional[str], str], List[dict]] = {}
    for r in recs:
        groups.setdefault((r["harness"], r.get("parent_session"), r["session_id"]), []).append(r)
    out = []
    for group in groups.values():
        keep = max(group, key=lambda r: r.get("last_ts") or "")
        if len(group) > 1:
            keep["tags"] = keep["tags"] + ["copies:%d" % len(group)]
            keep["_live"] = keep.get("_live") or next((r["_live"] for r in group if r.get("_live")), None)
        out.append(keep)
    return out


_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")


def guard_resume(rec: dict) -> None:
    """resume_cmd embeds a transcript-controlled id: emit it only for a bounded, shell-safe id that does not
    start with '-' and matches no known secret format; otherwise suppress it and say why. (The generic
    opaque-blob rule is not applied: harness ids are long mixed-case base62 by design.)"""
    cmd, sid = rec.get("resume_cmd"), rec.get("session_id")
    if not cmd:
        return
    ok = (isinstance(sid, str) and _SAFE_ID.fullmatch(sid) is not None and cmd.endswith(" " + sid)
          and not any(rx.search(sid) for label, rx, _k in REDACTIONS if label != "opaque-blob"))
    if not ok:
        rec["resume_cmd"] = None
        rec["tags"] = rec["tags"] + ["resume-suppressed:unsafe-id"]


def session_stale(ctx: Ctx, rec: dict, st) -> bool:
    """--since for a multi-file session: its last activity is the newest of its files' mtimes and the
    recorded last_ts (a transcript can be old while the metadata file was just updated, or the reverse).
    The record's last_ts becomes that newest stamp, so the final --since pass in main() keeps it too."""
    stamps = [t for t in (_epoch(rec.get("last_ts")), st.st_mtime if st is not None else None) if t is not None]
    if stamps:
        rec["last_ts"] = iso(max(stamps))
    return bool(stamps) and ctx.old(max(stamps))


def _epoch(stamp: Optional[str]) -> Optional[float]:
    if not stamp:
        return None
    try:
        return dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


if __name__ == "__main__":
    sys.exit(main())
