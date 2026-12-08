#!/usr/bin/env python3
"""proactive_hour.py — deterministic half of the `proactive-hour` preset.

Run it as `python3 -I proactive_hour.py ...`, pinned by SHA-256 in the heartbeat prompt.
Stdlib only, JSON out, same input -> same output, no network of its own, no model call of its own.
SILENT is free only when the scheduler runs `inventory` BEFORE it opens a model session (stage 1 in
references/heartbeat-prompt.md); otherwise every hour still costs one session.

  inventory  Probe the declared worlds (read-only), mark each OK / DEGRADED / AUSENTE, hash the
             state against the last cycle, pick the mode (FULL every 3 h, else LIGHT) and the
             verdict (SILENT costs no model call).
  rank       Validate, propagate bleeding, skip cycles/blocked/busy/recent/class C, score
             (GUT x quadrant x unblocks / effort / sqrt(blast)), pick <= 3 (<= 1 L-sized).
  minds      Focus (3 dominant + 1 opposite) inside a risk-sized set (11/15/23/33, core six,
             all 7 groups), read from references/minds.md (the SSOT). A mind is a posture inside
             the same session, never an extra model call.
  matrix     Regenerate references/minds-matrix.md (a test fails when it drifts).
  health     Liveness of a cycle from its state file and run log: OK, IDLE (no item decision
             in the window) or STALE (last run older than 2x the cadence, or no readable state).
             Report-only: it opens no item and changes nothing.
  cadence    Pulse cadence gate and recorder (references/pulse-contract.md): weekly-usage band,
             due check with no-op backoff (60 -> 120 -> 240 min after 3 no-ops in a row, back to
             60 on the first novelty), FULL at most once per 24 h and only with novelty. Stored
             under the `cadence` key of the same state file `inventory` writes (one state file).
             Both phases apply the usage bands (fail-closed); the record dedups events by
             --event-id and keeps --min-act-gap-min (default 60) between ACTs for event triggers.

Safety: writing the world manifest means running code every hour, so `inventory` needs the
manifest's SHA-256 (`--worlds-sha256`, fail-closed) and runs only allowlisted read-only
executables as argv (never a shell) with a timeout; `minds` needs the catalog's SHA-256. The
kill-switch file is read first, before anything else. Raw output is never printed, only a sha256,
counts and item ids; ids are opaque handles of limited size and shape, and every message the
script emits uses a closed vocabulary, never source text. Paths are fingerprinted by name, size
and mtime; file contents are never read. The state file is written atomically.

Exit codes: 0 success · 2 usage/manifest/catalog/pin error (fails closed) · 3 kill-switch ·
5 idle stop (`inventory --run-log`: no decision about an item in `--idle-days`) · 6 health STALE.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import importlib.util
import json
import math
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
MAX_TIMEOUT = 600
DEFAULT_TIMEOUT = 30
MINDS_FILE = Path(__file__).resolve().parent.parent / "references" / "minds.md"
PHASES = {"observe": "observar", "orient": "orientar", "decide": "decidir",
          "act": "agir", "learn": "aprender", "p0": "estancar"}
MAX_DOMINANT = 3
FALLBACK_OPPOSITES = ("Contrária", "Humilde", "Mega-Cognitiva")  # first one not dominant
GROUPS = ["verify", "reflect", "structure", "execute", "explore", "people", "time"]
RISKS = ("low", "medium", "high", "critical")
ELEVATED = ("bleeding", "security", "prod-incident")
KINDS_OF_WORK = ("fix", "organize", "dedup", "harmonize", "sanitize", "improve", "housekeeping")
FULL_EVERY_HOURS = 3
FULL_SLACK_SECONDS = 300  # a cron tick may fire a little early; the overdue test tolerates it
MAX_PICKS = 3
CADENCE_SCHEMA = "proactive-hour/cadence@1"
CADENCE_BASE_MIN, CADENCE_MAX_MIN, CADENCE_NOOPS = 60, 240, 3
CADENCE_GATE_SLACK_SECONDS = 300  # R4: explicit 5-min tolerance: a fixed hourly schedule wakes a little early
                                  # (probe time, scheduler jitter); the 24 h FULL cap has no slack
MAX_P0_PER_DAY_DEFAULT = 1  # daily cap of P0 ACTs per pulse (rolling 24 h), most conservative; 0 disables P0 ACTs
MAX_P0_CAPPED_IDS = 50
P0_WINDOW_HOURS = 24
MIN_ACT_GAP_MIN_DEFAULT = 60  # R2: minimum minutes between two ACTs, except P0 and a re-delivered event id
MAX_SEEN_EVENT_IDS = 50
CADENCE_DAYTIME_MIN = 120  # band >= 60%: clock ticks every 2 h, daytime only
DAY_START_HOUR, DAY_END_HOUR = 8, 19
FULL_GAP_HOURS = 24
TRIGGERS = ("clock", "event", "p0")
ENFORCE_EXEC_POLICY = True  # tests may switch it off in-process; the CLI cannot
ALLOWED_EXECUTABLES = frozenset({"gh", "git", "acli", "ls", "stat"})  # read-only tools, bare names; no jq (it reads env and files)
COMPASS_INTERPRETERS = frozenset({"python3", "python"})
COMPASS_SCRIPT = "work-compass-aggregate.py"
GH_READ = frozenset({("pr", "list"), ("pr", "view"), ("pr", "status"), ("pr", "checks"),
                     ("issue", "list"), ("issue", "view"), ("issue", "status"),
                     ("run", "list"), ("run", "view"), ("repo", "view"), ("auth", "status")})
GIT_READ = frozenset({"status", "log", "rev-parse", "diff", "show", "for-each-ref"})  # local reads only: no ls-remote
GIT_READ_PAIRS = frozenset({("stash", "list"), ("worktree", "list")})  # `branch` has its own strict check
GIT_DENY_FLAGS = ("--output", "--ext-diff", "--textconv", "--upload-pack", "--receive-pack", "--exec",
                   "--open-files-in-pager", "-O")  # flags that write a file or run an executable
GIT_BRANCH_FLAGS = frozenset({"--list", "-v", "-vv", "-a", "-r", "--all", "--remotes", "--verbose",
                              "--no-color", "--color=never"})  # `git branch` mutates with -d/-D/-m/-c: list flags only
GH_DENY_EXACT = frozenset({"-w"})  # opens a browser
GH_DENY_PREFIX = ("--web", "--show-token")  # any form, including --web=true and --show-token=1
GH_AUTH_TOKEN_FLAGS = frozenset({"-t", "--show-token"})  # only on `gh auth`: -t is --show-token there, --template on `pr list`
ACLI_READ = frozenset({
    ("jira", "workitem", "search"), ("jira", "workitem", "view"),
    ("jira", "project", "list"), ("jira", "project", "view"),
})  # read-only prefixes; version flags are handled separately


class UsageError(Exception):
    """Bad manifest, catalog, pin or argument: exit 2, never a partial answer."""


class KillSwitch(Exception):
    """The operator's stop file exists: exit 3, zero probes."""


class IdleStop(Exception):
    """No decision about an item inside the idle window: exit 5, zero probes; pause the schedule."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_pinned(path, sha256: str | None, what: str) -> bytes:
    """Read the bytes once and verify them against the pin; parse only these bytes (no TOCTOU)."""
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise UsageError(f"{what} unreadable: {exc.strerror}") from None
    if sha256 is not None and _sha(data) != str(sha256).strip().lower():
        raise UsageError(f"{what} pin mismatch: report once and stop, never fall back to the rules from memory")
    return data


def check_kill_switch(path: str | None) -> None:
    """Fail closed: the stop file exists, or cannot be checked, means stop."""
    if not path:
        return
    try:
        os.lstat(path)
    except FileNotFoundError:
        return
    except OSError:
        pass
    raise KillSwitch()


def check_argv(world_id: str, kind: str, argv: list[str]) -> None:
    """Allowlist of read-only executables; the manifest pin is the main control, this is the second."""
    if not ENFORCE_EXEC_POLICY:
        return
    exe = argv[0]
    bad = UsageError(f"world {world_id}: command not allowed (read-only allowlist)")
    if os.sep in exe or (os.altsep and os.altsep in exe):
        raise bad  # bare names only: no planted binary by path
    if kind == "compass":
        if exe not in COMPASS_INTERPRETERS or len(argv) < 2 or argv[1].startswith("-") \
                or os.path.basename(argv[1]) != COMPASS_SCRIPT:
            raise bad
        return
    if exe not in ALLOWED_EXECUTABLES:
        raise bad
    verb = tuple(argv[1:3])
    def _gh_flag_denied(a: str) -> bool:
        base = a.split("=", 1)[0]
        if a in GH_DENY_EXACT or base in GH_DENY_EXACT or any(a.startswith(p) for p in GH_DENY_PREFIX):
            return True
        # -t is --show-token only on `auth`; on `pr list` it is --template
        return argv[1:2] == ["auth"] and (a in GH_AUTH_TOKEN_FLAGS or base in GH_AUTH_TOKEN_FLAGS or a.startswith("--show-token"))
    if exe == "gh" and (verb not in GH_READ or any(_gh_flag_denied(a) for a in argv[1:])):
        raise bad
    if exe == "git":
        if not (argv[1:2] and (argv[1] in GIT_READ or argv[1] == "branch" or verb in GIT_READ_PAIRS)) \
                or any(a.startswith(GIT_DENY_FLAGS) for a in argv[1:]):
            raise bad
        if argv[1] == "branch":
            flags = [a for a in argv[2:] if a.startswith("-")]
            operands = [a for a in argv[2:] if not a.startswith("-")]
            # a bare operand creates a branch unless --list is present (then it is a filter pattern);
            # `-l` is refused: on git < 2.20 it means --create-reflog
            if not set(flags) <= GIT_BRANCH_FLAGS or (operands and "--list" not in flags):
                raise bad
    if exe == "acli" and argv[1:2] not in (["--version"], ["version"]) and tuple(argv[1:4]) not in ACLI_READ:
        raise bad


# ── inventory ────────────────────────────────────────────────────────────────
def load_manifest(path: str, sha256: str | None = None) -> list[dict]:
    data = read_pinned(path, sha256, "manifest")
    try:
        doc = json.loads(data.decode("utf-8"))
    except ValueError as exc:
        raise UsageError(f"manifest is not JSON: {exc}") from None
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
            check_argv(w["id"], w["kind"], argv)
            if w["kind"] == "compass" and ENFORCE_EXEC_POLICY and not (
                    isinstance(w.get("script_sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", w["script_sha256"])):
                raise UsageError(f"world {w['id']}: a compass world needs 'script_sha256' (the pin of "
                                 f"{COMPASS_SCRIPT})")
        if w["kind"] == "path" and not (isinstance(w.get("path"), str) and w["path"].strip()):
            raise UsageError(f"world {w['id']}: non-empty 'path' required")
        t = w.get("timeout", DEFAULT_TIMEOUT)
        if isinstance(t, bool) or not isinstance(t, int) or not 1 <= t <= MAX_TIMEOUT:
            raise UsageError(f"world {w['id']}: 'timeout' must be an integer 1..{MAX_TIMEOUT}")
        if w["kind"] == "declared" and w.get("status") not in STATUSES:
            raise UsageError(f"world {w['id']}: declared 'status' must be one of {STATUSES}")
    return worlds


def _probe_path(w: dict) -> dict:
    p = Path(os.path.expanduser(w["path"]))
    try:
        if not p.exists():
            return {"status": "AUSENTE", "reason": "path not found", "fingerprint": ""}
        if p.is_dir():
            rows = []
            with os.scandir(p) as it:  # every entry counts: a truncated view would hide new files
                for e in it:
                    st = e.stat(follow_symlinks=False)
                    rows.append(f"{e.name}\t{st.st_size}\t{st.st_mtime_ns}")
            rows.sort()
            return {"status": "OK", "reason": f"{len(rows)} entries",
                    "fingerprint": _sha("\n".join(rows).encode())}
        st = p.stat()
        return {"status": "OK", "reason": "file",
                "fingerprint": _sha(f"{st.st_size}\t{st.st_mtime_ns}".encode())}
    except OSError as exc:
        return {"status": "DEGRADED", "reason": f"unreadable: {exc.strerror}", "fingerprint": ""}


def _run(argv: list[str], timeout: int, env: dict | None = None) -> tuple[str, int, bytes, str]:
    """Return (status, rc, stdout, reason). Never raises for a missing or failing tool."""
    path_like = os.sep in argv[0] or (os.altsep or os.sep) in argv[0]
    if (not path_like and shutil.which(argv[0]) is None) or (path_like and not Path(argv[0]).is_file()):
        return "AUSENTE", -1, b"", f"{argv[0]} not installed"
    try:
        r = subprocess.run(argv, capture_output=True, timeout=timeout, check=False,
                           stdin=subprocess.DEVNULL, shell=False, env=env)
    except subprocess.TimeoutExpired:
        return "DEGRADED", -1, b"", f"timeout after {timeout}s"
    except OSError as exc:
        return "DEGRADED", -1, b"", f"cannot run: {exc.strerror}"
    if r.returncode != 0:
        return "DEGRADED", r.returncode, b"", f"exit {r.returncode}"
    return "OK", 0, r.stdout, "ok"


_ID_CHARS = re.compile(r"[A-Za-z0-9._:/#@+-]+")
MAX_ID_LEN = 48
MAX_ID_WORDS = 3  # words of 4+ letters: `pr:owner/repo#12` and `branch:feat/x-y` pass, a sentence does not
MAX_ID_RUN = 20  # longest continuous letter run: concatenated imperatives become h:
_STASH_ID = re.compile(r"stash:stash@\{[0-9]{1,4}\}")  # work-compass routes stashes by this exact id


def safe_id(value) -> str:
    """Ids reach an unattended agent as opaque handles: a short, closed-charset, non-sentence id stays,
    anything else becomes `h:<sha256 prefix>` (never source text). An id is never an instruction."""
    text = str(value)
    if _STASH_ID.fullmatch(text):
        return text
    if (len(text) <= MAX_ID_LEN and _ID_CHARS.fullmatch(text)
            and len(re.findall(r"[A-Za-z]{4,}", text)) <= MAX_ID_WORDS
            and all(len(run) <= MAX_ID_RUN for run in re.findall(r"[A-Za-z]+", text))):
        return text
    return "h:" + _sha(text.encode())[:12]


def _pick_items(world_id: str, rows, id_key: str) -> list[dict]:
    items = []
    if not isinstance(rows, list):
        return items
    for row in rows[:MAX_ITEMS_PER_WORLD]:
        if isinstance(row, dict) and id_key in row:
            items.append({"world": world_id, "id": safe_id(row[id_key])})
    return items


def _probe_command(w: dict, timeout: int) -> dict:
    status, _, out, reason = _run(w["argv"], int(w.get("timeout", timeout)))
    res = {"status": status, "reason": reason, "fingerprint": _sha(out) if status == "OK" else ""}
    if status == "OK" and w.get("items"):
        try:
            rows = json.loads(out.decode("utf-8", "replace"))
        except ValueError:
            return {**res, "status": "DEGRADED", "reason": "output is not JSON"}
        if not isinstance(rows, list):  # an error object or null must not look like an empty queue
            return {**res, "status": "DEGRADED", "reason": "items output is not a JSON list"}
        res["items"] = _pick_items(w["id"], rows, w.get("id_key", "number"))
        res["reason"] = f"{len(res['items'])} items"
    return res


def _probe_compass(w: dict, timeout: int) -> dict:
    """Compose work-compass (`bin/work-compass-aggregate.py --json`); reimplement none of it."""
    argv, env, tmp = list(w["argv"]), None, None
    if ENFORCE_EXEC_POLICY:  # run a pinned copy of the aggregator, never the checkout in place
        try:
            code = Path(argv[1]).read_bytes()
        except OSError:
            return {"status": "AUSENTE", "reason": "compass script not found", "fingerprint": ""}
        if _sha(code) != w["script_sha256"]:
            raise UsageError(f"world {w['id']}: compass script pin mismatch: report once and stop")
        tmp = tempfile.TemporaryDirectory(prefix="proactive-hour-compass-")
        copy = Path(tmp.name) / COMPASS_SCRIPT
        copy.write_bytes(code)
        argv[1] = str(copy)
        env = {**os.environ, "MAOS_SELFHEAL": "0"}  # an unattended probe never launches a repair
    try:
        status, _, out, reason = _run(argv, int(w.get("timeout", timeout)), env)
    finally:
        if tmp:
            tmp.cleanup()
    if status != "OK":
        return {"status": status, "reason": reason, "fingerprint": ""}
    try:
        graph = json.loads(out.decode("utf-8", "replace"))
    except ValueError:
        return {"status": "DEGRADED", "reason": "compass output is not JSON", "fingerprint": ""}
    ok_shape = (isinstance(graph, dict) and isinstance(graph.get("items"), list)
                and isinstance(graph.get("meta"), dict) and isinstance(graph["meta"].get("unavailable", []), list))
    items = graph.get("items") if ok_shape else []
    unavailable = graph["meta"].get("unavailable", []) if ok_shape else []
    if not ok_shape:
        return {"status": "DEGRADED", "reason": "compass output has an unexpected shape", "fingerprint": ""}
    stable = sorted(f"{i.get('id')}\t{i.get('status')}\t{','.join(map(str, i.get('flags', [])))}"
                    for i in items if isinstance(i, dict))
    stable += sorted(f"unavailable\t{u}" for u in map(str, unavailable))  # lost coverage is a delta
    flagged = [i for i in items if isinstance(i, dict) and i.get("flags")]
    picked = [{"world": w["id"], "id": safe_id(i.get("id")), "flags": [safe_id(f) for f in i.get("flags", [])]}
              for i in flagged[:MAX_ITEMS_PER_WORLD]]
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


@contextlib.contextmanager
def state_lock(path: str | None):
    """Exclusive flock on `<state>.lock` around a read-modify-write, so overlapping pulse ticks
    (an event and the clock) serialize instead of both authorizing a session or losing an event id."""
    if not path:
        yield
        return
    lock = Path(str(path) + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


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


def _parse_ts(value) -> datetime | None:
    try:
        ts = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return ts if ts.tzinfo else None


DECISION_SCHEMA = "proactive-hour/decision@1"
DECISION_ALIVE = frozenset({"act", "done", "close"})  # outcomes; skip and report lines never count
MAX_LOG_BYTES = 2_000_000  # the run log is capped by the adapter; read at most its tail
CLOCK_SKEW_SECONDS = 300


def last_decision_at(run_log: str | None, now: datetime) -> datetime | None:
    """Newest `decision@1` line about an item. Health, audit and SILENT lines never count."""
    if not run_log or not Path(run_log).is_file():
        return None
    try:
        with open(run_log, "rb") as fh:
            fh.seek(max(0, fh.seek(0, 2) - MAX_LOG_BYTES))
            text = fh.read().decode("utf-8", "replace")
    except OSError:
        return None
    newest = None
    for line in text.splitlines():
        if not line.startswith("{"):
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        item = rec.get("item") if isinstance(rec, dict) else None
        if not (rec.get("schema") == DECISION_SCHEMA and rec.get("decision") in DECISION_ALIVE
                and isinstance(item, str) and item.strip() and safe_id(item) == item):
            continue  # closed fields only: an odd id or another decision word is not a decision
        at = _parse_ts(rec.get("at"))
        if at and at <= now and (newest is None or at > newest):  # a future stamp never extends the window
            newest = at
    return newest


def _since(prev: dict, now: datetime) -> datetime | None:
    since = _parse_ts(prev.get("since"))
    return since if since and since <= now else None  # a future start would never expire


def check_idle(run_log: str | None, idle_days: float, state_file: str | None, now: datetime,
               write: bool = True) -> None:
    """Text-level stop made mechanical: the window starts at the newest item decision, or at the
    state's `since`. No state file yet (first run, fresh install) is never idle; a state file that
    exists but cannot be read gets no grace, so corruption never restarts the window."""
    if not run_log or not state_file or not os.path.lexists(state_file):
        return
    prev = read_state(state_file)
    starts = [t for t in (last_decision_at(run_log, now), _since(prev, now)) if t]
    if not starts and prev:
        return  # a readable state from before `since` existed: this run starts the window
    if not starts or (now - max(starts)).total_seconds() > idle_days * 86400:
        fresh = read_state(state_file)  # re-read right before the write: keep a concurrent run's fields
        if write and fresh:  # mark the pause for `health`; an unreadable state is left as it is
            write_state(state_file, fresh | {"paused_at": now.isoformat(timespec="seconds")})
        raise IdleStop()


def inventory(manifest: str, state_file: str | None, write: bool,
              timeout: int = DEFAULT_TIMEOUT, now: datetime | None = None,
              full_every: int = FULL_EVERY_HOURS, worlds_sha256: str | None = None,
              kill_switch: str | None = None, run_log: str | None = None,
              idle_days: float = 14) -> dict:
    check_kill_switch(kill_switch)  # first, before the manifest and every probe
    now = now or datetime.now(timezone.utc)
    check_idle(run_log, idle_days, state_file, now, write)  # before any probe, too
    declared_worlds = load_manifest(manifest, worlds_sha256)
    worlds = []
    for w in declared_worlds:
        check_kill_switch(kill_switch)  # a stop created mid-run halts the remaining probes
        worlds.append(probe(w, timeout))
    check_kill_switch(kill_switch)  # ...and an ACT verdict is never emitted after a stop
    with state_lock(state_file if write else None):
        return _inventory_state(worlds, state_file, write, now, full_every)


def _inventory_state(worlds, state_file, write, now, full_every) -> dict:
    prev = read_state(state_file)
    prev_fp = prev.get("fingerprints", {}) if isinstance(prev.get("fingerprints"), dict) else {}
    h = state_hash(worlds)
    current = {w["id"] for w in worlds}
    changed = sorted({w["id"] for w in worlds
                      if f"{w['status']}\t{w['fingerprint']}" != prev_fp.get(w["id"])}
                     | (set(prev_fp) - current))  # a world removed from the manifest is a change
    delta = prev.get("state_hash") != h
    eligible = [i for w in worlds for i in w["items"]]
    seen = set(prev.get("item_keys", [])) if isinstance(prev.get("item_keys"), list) else set()
    keys = sorted({f"{i['world']}:{i['id']}" for i in eligible})
    counts = {s: sum(1 for w in worlds if w["status"] == s) for s in STATUSES}
    last_full = _parse_ts(prev.get("last_full_at"))
    overdue = last_full is None or (now - last_full).total_seconds() >= full_every * 3600 - FULL_SLACK_SECONDS
    # FULL on the aligned hour, and forced when the last FULL is older than N h (a missed tick must not
    # stretch the sweep of connector-only worlds to 2N hours)
    mode = "FULL" if (not prev or full_every <= 1 or now.hour % full_every == 0 or overdue) else "LIGHT"
    new_items = [k for k in keys if k not in seen] if prev else keys
    # LIGHT hour: SILENT unless the hash moved (no model call). FULL hour (every N h): always ACT, because
    # connector-only worlds (declared) and LIGHT-hour changes are swept only there.
    act = delta or mode == "FULL"
    doc = {
        "schema": SCHEMA,
        "generated_at": now.isoformat(timespec="seconds"),
        "mode": mode,
        "last_full_at": prev.get("last_full_at"),
        "state_hash": h,
        "previous_hash": prev.get("state_hash"),
        "delta": delta,
        "changed_worlds": changed if delta else [],
        "counts": counts,
        "worlds": [{k: v for k, v in w.items() if k != "items"} | {"item_count": len(w["items"])}
                   for w in worlds],
        "eligible_items": eligible,
        "new_items": new_items,
        "verdict": "ACT" if act else "SILENT",
    }
    if state_file and write:
        stamp = now.isoformat(timespec="seconds")
        write_state(state_file, {"state_hash": h,
                                 "last_full_at": stamp if mode == "FULL" else prev.get("last_full_at"),
                                 "last_run_at": stamp,  # liveness for `health`, SILENT hours included
                                 "since": prev.get("since") if _since(prev, now) else stamp,
                                 "fingerprints": {
            w["id"]: f"{w['status']}\t{w['fingerprint']}" for w in worlds}, "item_keys": keys}
                    | ({"cadence": prev["cadence"]} if isinstance(prev.get("cadence"), dict) else {}))
    return doc


# ── minds (catalog SSOT: references/minds.md) ────────────────────────────────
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


def load_catalog(path: Path = MINDS_FILE, sha256: str | None = None) -> dict:
    text = read_pinned(path, sha256, "catalog").decode("utf-8", "replace")
    t = _tables(text)
    for need in ("#", "dominante", "fase", "nucleo", "risco", "tipo", "natureza", "flag"):
        if need not in t:
            raise UsageError(f"catalog missing table '{need}'")
    try:
        minds = [{"n": int(r[0]), "name": r[1], "group": r[2],
                  "aliases": [a.strip() for a in r[3].split(",") if a.strip()], "role": r[4]}
                 for r in t["#"]]
    except (IndexError, ValueError):
        raise UsageError("catalog: bad mind row") from None
    bad = sorted({m["group"] for m in minds} - set(GROUPS))
    if bad or {m["group"] for m in minds} != set(GROUPS):
        raise UsageError(f"catalog: groups must be exactly {GROUPS}")
    if len({m["n"] for m in minds}) != len(minds):
        raise UsageError("catalog: duplicate mind number")
    keys = {m["name"]: [_norm(x) for x in _base(m["name"]).split("/")] + [_norm(a) for a in m["aliases"]]
            for m in minds}

    def resolve(token: str) -> str:
        tok = _base(token)
        exact = [n for n, ks in keys.items() if tok in ks]
        if len(exact) == 1:
            return exact[0]
        loose = [n for n, ks in keys.items() if any(tok.startswith(k) or k.startswith(tok) for k in ks)]
        if len(loose) != 1:
            raise UsageError(f"catalog: cannot resolve mind '{token}' ({len(loose)} matches)")
        return loose[0]

    def split(cell: str) -> list[str]:
        return [resolve(x) for x in cell.split(",") if x.strip()]

    cat = {"minds": minds, "resolve": resolve,
           "oppositions": [(split(r[0]), split(r[1])) for r in t["dominante"]],
           "phases": {_norm(r[0]).split(" ")[0]: split(r[1]) for r in t["fase"]},
           "core": split(t["nucleo"][0][1]),
           "sizes": {_norm(r[0]): int(r[1]) for r in t["risco"]},
           "types": {_norm(r[0]): split(r[1]) for r in t["tipo"]},
           "kinds": {_norm(r[0]): split(r[1]) for r in t["natureza"]},
           "flags": {r[0].strip(): split(r[1]) for r in t["flag"]}}
    missing = [p for p in PHASES.values() if p not in cat["phases"]]
    if missing or set(cat["sizes"]) != set(RISKS):
        raise UsageError(f"catalog: phases {missing} missing or risks != {RISKS}")
    if set(cat["kinds"]) != set(KINDS_OF_WORK):
        raise UsageError(f"catalog: opportunity kinds must be {KINDS_OF_WORK}")
    return cat


def select_minds(profile: dict, catalog: dict | None = None) -> dict:
    """Focus (3 dominant + 1 opposite, the floor) inside a risk-sized set (core six, all 7 groups)."""
    cat = catalog or load_catalog()
    if not isinstance(profile, dict):
        raise UsageError("profile must be a JSON object")
    ttype = _norm(str(profile.get("type", "code-change")))
    if ttype not in cat["types"]:
        raise UsageError(f"type must be one of {sorted(cat['types'])}")
    risk = _norm(str(profile.get("risk", "medium")))
    if risk not in RISKS:
        raise UsageError(f"risk must be one of {list(RISKS)}")
    kind = profile.get("kind")
    if kind is not None and kind not in cat["kinds"]:
        raise UsageError(f"kind must be one of {sorted(cat['kinds'])}")
    phase = profile.get("phase")
    if phase is not None and phase not in PHASES:
        raise UsageError(f"phase must be one of {sorted(PHASES)}")
    if ttype in ELEVATED and RISKS.index(risk) < RISKS.index("high"):
        risk = "high"  # elevate, never downgrade
    order = {m["name"]: m["n"] for m in cat["minds"]}
    group = {m["name"]: m["group"] for m in cat["minds"]}
    score = {n: 0 for n in order}
    for n in cat["types"][ttype]:
        score[n] += 2
    for n in cat["kinds"].get(kind, []):
        score[n] += 1
    for flag, names in cat["flags"].items():
        if profile.get(flag) is True:  # a string "true" does not count
            for n in names:
                score[n] += 1
    for n in cat["phases"][PHASES[phase]] if phase else []:
        score[n] += 1
    by_weight = sorted(score, key=lambda n: (-score[n], order[n]))
    if phase == "p0":  # stanch first: the catalog's P0 trio leads, whatever the type weights say
        by_weight = cat["phases"][PHASES["p0"]] + [n for n in by_weight if n not in cat["phases"][PHASES["p0"]]]
    dominant = by_weight[:MAX_DOMINANT]
    opposite, because = None, "fallback"
    for d in dominant:
        opposite = next((o for doms, opps in cat["oppositions"] if d in doms
                         for o in opps if o not in dominant), None)
        if opposite:
            because = d
            break
    if opposite is None:
        opposite = next(o for o in map(cat["resolve"], FALLBACK_OPPOSITES) if o not in dominant)
    chosen = list(dict.fromkeys(cat["core"] + dominant + [opposite]))
    for g in GROUPS:  # one per group before filling by weight
        if not any(group[n] == g for n in chosen):
            chosen.append(next(n for n in by_weight if group[n] == g))
    size = cat["sizes"][risk]
    for n in by_weight:
        if len(chosen) >= size:
            break
        if n not in chosen:
            chosen.append(n)
    chosen.sort(key=lambda n: order[n])
    return {"type": ttype, "kind": kind, "risk": risk, "phase": phase,
            "dominant": dominant, "opposite": {"name": opposite, "balances": because},
            "count": len(chosen),
            "minds": [{"n": order[n], "name": n, "group": group[n]} for n in chosen]}


def matrix_md(catalog: dict | None = None) -> str:
    cat = catalog or load_catalog()
    lines = ["# Mind-selection matrix (generated by `bin/proactive_hour.py matrix`; do not edit by hand)", "",
             "Source: `references/minds.md`. Sizes by risk: " +
             " · ".join(f"{r} {cat['sizes'][r]}" for r in RISKS) +
             ". Core: **" + ", ".join(cat["core"]) + "**.", "",
             "| Type | Focus (3 + 1 opposite) | Set at medium (elevated types: high) |", "|---|---|---|"]
    for t in cat["types"]:
        r = select_minds({"type": t, "risk": "medium"}, cat)
        lines.append(f"| {t} | {', '.join(r['dominant'])} + {r['opposite']['name']} | "
                     f"{', '.join(m['name'] for m in r['minds'])} ({r['count']}) |")
    return "\n".join(lines) + "\n"


# ── rank (ported from initiative-pulse 0.2.0, another agent of the operator) ──────────
# ── Operator floor (ported from the deny-by-default review rounds; see ADR-021) ───────────────
# A self-declared `human_gates` list cannot be the only gate: an item that says nothing about
# gates but reads "delete the prod database" would be class A. So before class A or B, the item
# must name an allowlisted, reversible `action`, pass a normalized verb+object net over every
# string it carries, and pass decision-engine's guards. Anything else is class C (report).
# The guarantee still comes from a scoped executor (heartbeat-prompt.md, "Executor
# requirements"); this layer is detection that fails closed.

ENGINE = Path(__file__).resolve().parents[2] / "decision-engine" / "bin" / "decision_engine.py"
_SEP = "\x1e"  # record separator between scanned strings: a verb and its object must share a field
_V = r"[^\x1e]{0,400}?"  # gap between a verb and its object (crosses dots and lines, not fields)


def _ffold(text) -> str:
    return unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().strip().lower()


_ENGINE_CACHE: list = []


def _engine_once():
    """decision-engine, loaded once per process (None when the sibling skill is absent)."""
    if not _ENGINE_CACHE:
        _ENGINE_CACHE.append(_engine())
    return _ENGINE_CACHE[0]


def _engine():
    if not ENGINE.is_file():
        return None
    spec = importlib.util.spec_from_file_location("decision_engine", ENGINE)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception:  # a broken sibling must not crash the sweep: fall back, say so
        return None
    return mod



REPO_ACTIONS = {"edit-branch", "add-test", "add-doc", "draft-pr", "review"}
TRACKER_ACTIONS = {"label"}
READ_ACTIONS = {"report", "triage", "propose", "read", "summarize"}
ALLOWED_ACTIONS = REPO_ACTIONS | TRACKER_ACTIONS | READ_ACTIONS
# Each acting action is bound to the surface kinds where it is reversible by construction:
# a diff on a non-trunk branch behind a draft PR (repo kinds), a label on a tracker.
ACTION_KINDS = {**{a: {"repo", "knowledge-git"} for a in REPO_ACTIONS}, "label": {"backlog"}}
_REMOTES = {"origin", "upstream", "remote", "remotes", "heads", "refs", "fork"}
TRUNK = re.compile(r"^(refs/heads/)?(main|master|trunk|develop|dev|prod|production|release.*|hotfix.*|"
                   r"gh-pages|stable|live|default|head)$", re.I)
# Labels that trigger a merge or a release in common bots (Mergify, Kodiak, release-drafter...).
MERGE_LABELS = re.compile(r"(auto-?merge|merge|ready[- ]to[- ]merge|ship|release|deploy|publish|"
                          r"kodiak|mergify|bors|r\+)", re.I)

_DATA_OBJ = (r"(databases?|db|tables?|tabelas?|buckets?|branch(es)?|backups?|clusters?|servers?|"
             r"servidor(es)?|instances?|inst[aâ]ncias?|vms?|volumes?|disks?|repos?|repositor\w*|"
             r"accounts?|contas?|users?|usu[aá]rios?|data|dados|records?|registros?|stash\w*|"
             r"changes|mudan[cç]as|issues?|tickets?|memor\w*|kb|pages?|p[aá]ginas?|logs?|histor\w*|"
             r"stations?|esta[cç][oõ]\w*|snapshots?|resources?|recursos?|stacks?|namespaces?|pods?|"
             r"containers?|images?|releases?|tags?|environments?|ambientes?|agents?|agentes?|"
             r"secrets?|keys?|chaves?|tokens?|mailbox\w*|inbox\w*|e-?mails?|channels?|canais|canal|"
             r"base de datos|ramas?|bkps?|brs|dirs?)")
_EXTERNAL = (r"(clients?|clientes?|customers?|vendors?|fornecedor\w*|partners?|parceir\w*|team|equipe|"
             r"channels?|canal|canais|threads?|groups?|grupos?|blog|forum|everyone|todos|mailing list|"
             r"stakeholders?|boss|managers?|chefe|external|externo|public|p[uú]blico|them|users?|"
             r"usu[aá]rios?|operator|recruiter|candidate)")
_FLOOR = [
    ("delete", re.compile(
        r"\b(delet\w*|remov\w*|drop\w*|wip(e|es|ed|ing)|truncat\w*|destroy\w*|nuk(e|es|ed|ing)|purg\w*|"
        r"prun(e|es|ed|ing)|expung\w*|eras(e|es|ed|ing)|tear(s|ing)? down|teardown|decommission\w*|"
        r"terminat\w*|uninstall\w*|discard\w*|apag\w*|exclu(ir|a|i|ido|[ií]do)|deletar|limpar|"
        r"descart\w*|destru\w*|derrub\w*|encerr\w*|borr(ar|e|a)|elimin\w*|obliterat\w*|scrap\w*|"
        r"get rid of|clean(s|ed|ing)? out|empt(y|ies|ied|ying)|zap\w*|kill(s|ed|ing)? off|deprovision\w*|"
        r"retir(e|es|ed|ing)|shred\w*|re-?format\w*|format(s|ted|ting)?|garbage[- ]collect\w*|"
        r"archiv(e|es|ed|ing)|arquiv\w*|flush\w*|evict\w*|rm|del)\b" + _V + r"\b" + _DATA_OBJ + r"\b"
        r"|\b" + _DATA_OBJ + r"\b" + _V + r"\b(be |are |is |will be |gets? |to be )(deleted|dropped|"
        r"removed|wiped|truncated|pruned|purged|destroyed|erased|nuked|archived)\b"
        r"|\b" + _DATA_OBJ + r"\b" + _V + r"\b(deletion|removal|teardown|destruction|purge)\b"
        r"|\b(clos(e|es|ed|ing)|bulk-?clos\w*|lock(s|ed|ing)?|fech(ar|e)|cerr(ar|a)|sunset\w*)\b" + _V +
        r"\b(issues?|tickets?|prs?|pull requests?|apis?|endpoints?|services?)\b"
        r"|-exec\s+rm\b|\bdd\s+[^\n]*of=/dev/|\bmkfs\b|\bflushall\b|\bflushdb\b|dropdatabase\(|"
        r"\bgit\s+update-ref\s+-d\b|\bgit\s+filter-(repo|branch)\b|-X\s*DELETE\b|\bmake\s+(destroy|clean-?all|nuke)\b"
        r"|\brm\s+-\w*[rf]|\bgit\s+clean\s+-\w*f|\bgit\s+push\b[^\n]*\s:\S|\bgit\s+branch\s+-D\b"
        r"|\bdrop[_ ]table\b|\btruncate\s+table\b|\bterraform\s+(apply|destroy)\b|\bkubectl\s+delete\b"
        r"|\baws\s+\S+\s+(terminate|delete|remove|deregister)-|\bgh\s+repo\s+delete\b"
        r"|\bforce[- ]?push\w*|--force\b|\bpush\s+-f\b|\breset\s+--hard\b|\bs3\s+(rm|rb)\b"
        r"|\bgh\s+(secret|variable|release|label|repo)\s+(set|delete|remove|create|edit|archive)\b"
        r"|\bgh\s+api\b[^\n]*(-X|--method)\s*(PUT|POST|PATCH|DELETE)\b", re.I)),
    ("trunk-or-prod", re.compile(
        r"\b(merg\w*|squash\w*|land(s|ed|ing)?|push\w*|commit\w*|cherry[- ]?pick\w*|rebas\w*|mescl\w*|fusion\w*|"
        r"integr\w*)\b" + _V + r"\b(main|master|trunk|develop|production|prod|produ[cç][aã]o)\b"
        r"|\bmerg\w*\s+(the\s+)?(open\s+)?(pr|prs|pull requests?|mrs?)\b|\bmerg\w*\s+(pr\s*)?#\d+"
        r"|\bapprov\w*\s+and\s+merg\w*|\bgh\s+pr\s+merge\b|\bpulls/\d+/(?:merge)\b"
        r"|\bmerg\w*\b" + _V + r"\b(it|them|pr|prs|pull/\d+|#\d+)\b|\bauto-?merge\b|--ff-only\b"
        r"|\b(fusion\w*|despl(i?e)g\w*|deplo\w*|redeploy\w*|go(es)? live|roll(s|ing)? ?out|promot\w*|"
        r"ship(s|ped|ping)?|implant\w*|publi\w*)\b" + _V +
        r"\b(prod|prd|production|producci[oó]n|produ[cç][aã]o|live|cluster|servers?|servidor|env|"
        r"environment|ambiente|entorno)\b|->\s*prd\b"
        r"|\b(fly|vercel|netlify|heroku|railway|render)\s+(deploy|--prod)|\bcargo\s+publish\b|"
        r"\bgem\s+push\b|\bpoetry\s+publish\b|\bgh\s+workflow\s+run\b|\b(trigger|run|dispatch)\w*\b" + _V +
        r"\b(release|deploy\w*|publish)\b[\s\S]{0,20}\b(workflow|pipeline|job)\b"
        r"|\b(transfer\w*|transferir)\b" + _V + r"\b(repo\w*|repositor\w*|ownership|organization|org)\b"
        r"|\b(default[- ]branch|rama principal)\b"
        r"|\bto (prod|production)\b|\bem produ[cç][aã]o\b"
        r"|\b(deploy\w*|release|lan[cç]amento|implanta[cç][aã]o)\s+(of\s+|da\s+|do\s+)?v?\d"
        r"|\b(docker|podman)\s+push\b|\btwine\s+upload\b|\bnpm\s+publish\b|\bhelm\s+(upgrade|install)\b"
        r"|\bkubectl\s+apply\b|\bgit\s+tag\b|\b(publish|upload)\w*\b" + _V +
        r"\b(registry|pypi|npm|crates|docker hub|marketplace|store)\b", re.I)),
    ("secret", re.compile(
        r"\b(rotat\w*|revok\w*|regenerat\w*|generat\w*|reset\w*|creat\w*|cri(ar|e)|ger(ar|e)|issu(e|ing)|"
        r"stor(e|es|ed|ing)|past(e|es|ed|ing)|cop(y|ies|ied|ying)|copi\w*|print\w*|commit\w*|leak\w*|"
        r"expos\w*|shar(e|es|ed|ing)|compartilh\w*|disabl\w*|desativ\w*)\b" + _V +
        r"\b(secrets?|segredos?|tokens?|api[- ]?keys?|private[- ]?keys?|ssh[- ]?keys?|access[- ]?keys?|"
        r"passwords?|senhas?|credentials?|credenciais|chaves?|2fa|mfa|otp)\b"
        r"|\b(secrets?|tokens?|api[- ]?keys?|passwords?|senhas?|credentials?|2fa|mfa)\b" + _V +
        r"\b(reset\w*|rotat\w*|leak\w*|expos\w*|vaz\w*)\b"
        r"|\b(rot(ar|e)|regener\w*)\b" + _V + r"\b(credenciales|claves?|contrase[nñ]as?)\b"
        r"|\b(print\w*|echo|cat|dump\w*|log\w*|show\w*|add\w*|paste\w*)\b" + _V +
        r"\b(env vars?|environment variables?|\$\w*(token|secret|key|password)\w*|"
        r"\w*(secret|token|password) (access )?key\w*)\b|\becho\s+\$\w*(token|secret|key|pass)"
        r"|\b(print\w*|echo|cat|dump\w*|log\w*|show\w*|add\w*|paste\w*|commit\w*)\b" + _V + r"(?<![\w.])\.env\b"
        r"|\becho\b" + _V + r"\b(tokens?|secrets?|keys?|passwords?)\b"
        r"|\b(leak\w*|expos\w*|vaz\w*|rotat\w*|revok\w*|compromis\w*|comprometid\w*)\b" + _V + r"\bkeys?\b"
        r"|\bkeys?\b" + _V + r"\b(leak\w*|expos\w*|vaz\w*|compromis\w*|comprometid\w*)\b", re.I)),
    ("permission", re.compile(
        r"\b(grant\w*|giv(e|es|ing)|revok\w*|mak(e|es|ing)|promot\w*|invit\w*|bypass\w*|disabl\w*|"
        r"turn(s|ing)? off|relax\w*|loosen\w*|elevat\w*|escalat\w*|dar|d[eê]|promov\w*|torn(ar|e)|"
        r"conced\w*|convid\w*|desativ\w*|desligar)\b" + _V +
        r"\b(admin\w*|administrador\w*|(write|read|admin|full|root|push|owner) access|access to|acesso|"
        r"collaborators?|colaborador\w*|owners?|dono|public|p[uú]blico|rulesets?|branch[- ]protection|"
        r"required reviews?|revis[aã]o obrigat[oó]ria|permiss\w*|roles?|pap[eé]is|sudo|root)\b"
        r"|\b(add\w*|invit\w*|adicion\w*)\b" + _V + r"\bas (a |an )?(collaborator|admin|owner|member)\b"
        r"|\b(chang\w*|alter\w*|modif\w*|edit\w*|updat\w*|mud(ar|e)|atualiz\w*)\b" + _V +
        r"\b(branch[- ]protection|rulesets?|permiss\w*|required reviews?|visibility|"
        r"visibilidade|sso|mfa|2fa)\b"
        r"|\bchmod\s+[0-7]*7\b|/branches/[^/\s]+/protection\b|\bvisibility\b" + _V + r"\bpublic\b"
        r"|\b(set|make|hacer|tornar|open\w*|abrir|expos\w*)\b" + _V + r"\b(public|p[uú]blic[oa]|world|internet)\b"
        r"|0\.0\.0\.0"
        r"|0\.0\.0\.0/0|\"private\"\s*:\s*false|\bgrant\s+all\b|\balter\s+(user|role)\b[\s\S]{0,40}\b(superuser|admin)\b"
        r"|\bset\s+role\s*=|\battach-(user|role|group)-policy\b|\badministratoraccess\b"
        r"|\b(remov\w*|disabl\w*|delet\w*|drop\w*)\b" + _V + r"\b(required|status) (status )?checks?\b"
        r"|\b(add\w*|put\w*)\b" + _V + r"\b(admins?|owners?|maintainers?) (team|group)\b"
        r"|\binvit\w*\b" + _V + r"\b(org|organization|organiza[cç][aã]o)\b", re.I)),
    ("money", re.compile(
        r"\b(pay|pays|paid|paying|pag(ar|ue|o|amento)|purchas\w*|buy\w*|compr(ar|e|ou)|subscrib\w*|"
        r"assin(ar|e)|renew\w*|renov(ar|e)|upgrad\w*|bump\w*|downgrad\w*|cancel\w*|transfer\w*|"
        r"wire|pix|refund\w*|reembols\w*|charg\w*|cobr(ar|e)|top[- ]?up|close|closing|encerr\w*|fech(ar|e))\b"
        + _V + r"\b(plans?|planos?|tiers?|subscriptions?|assinaturas?|accounts?|contas?|funds?|money|dinheiro|"
        r"invoices?|faturas?|bills?|boletos?|payments?|pagamentos?|licen[cs]\w*|seats?|credits?|"
        r"cr[eé]ditos?|fornecedor\w*|vendors?|card|cart[aã]o|pro|enterprise|premium)\b"
        r"|\b(pagar|pague|pix|transfer(ir)? funds|wire transfer|checkout)\b"
        r"|\b(renew\w*|renov\w*|order\w*|pedir|top(s|ped)? up|recharg\w*|recarg\w*)\b" + _V +
        r"\b(domains?|dom[ií]nios?|seats?|balance|saldo|credits?|licen[cs]\w*|plan|quota)\b"
        r"|\bpay\b" + _V + r"\binv\b|\b(increas\w*|rais\w*|aument\w*)\b" + _V + r"\b(budget|or[cç]amento|spend(ing)? limit)\b|\bcancel(ar)?\b" + _V + r"\bsuscripci[oó]n\b", re.I)),
    ("send", re.compile(
        r"\b(send\w*|envi(ar|e|o|ou)|mand(ar|e|ou)|repl(y|ies|ied|ying)|respond\w*|respond(er|a)|"
        r"forward\w*|encaminh\w*|dm|dms|ping\w*|notif\w*|messag(e|es|ed|ing)|mensag\w*|e-?mail(s|ed|ing)?|"
        r"text(s|ed|ing)?|call(s|ed|ing)?|lig(ar|ue)|post(s|ed|ing)?|post(ar|e)|publish\w*|public(ar|e)|"
        r"shar(e|es|ed|ing)|compartilh\w*|divulg\w*|tweet\w*|announc\w*|anunci\w*|invit\w*|fwd)\b" + _V +
        r"\b" + _EXTERNAL + r"\b|\btweet\w*\b|\b(open\w*|file|filing|creat\w*|comment\w*|request\w*)\b" + _V +
        r"\b(upstream|client|vendor|customer|third[- ]party|external|public)\b" + _V +
        r"\b(repo\w*|issue\w*|pr|pull request|review\w*|project)\b", re.I)),
    ("sign", re.compile(
        r"\b(sign(s|ed|ing)?|assin(ar|e|ou)|e-?sign\w*|docusign\w*|countersign\w*)\b" + _V +
        r"\b(contracts?|contratos?|agreements?|acordos?|nda|terms|termos|documents?|documentos?|"
        r"forms?|formul[aá]rios?|offers?|propostas?|leases?)\b|\bdocusign\w*"
        r"|\b(agree\w*|accept\w*|aceit\w*|concord\w*)\b" + _V +
        r"\b(terms|termos|tos|eula|policy|pol[ií]tica|conditions|condi[cç][oõ]es)\b"
        r"|\b(attest\w*|certify\w*|swear\w*|jurar|declarar)\b|\bfirm(ar|e)\b" + _V +
        r"\b(contrato|acuerdo|documento)\b|\bapprov\w*\b" + _V + r"\b(pr|pull request|#\d+)\b", re.I)),
]
# An `action` that names a floor act goes to the operator, not to classification.
_FLOOR_ACTION = re.compile(
    r"^(delet|remov|drop|purg|wipe|destroy|nuke|erase|terminat|merg|squash|deploy|releas|publish|"
    r"push|send|repl|forward|post|notif|messag|email|pay|buy|purchas|subscrib|renew|cancel|transfer|"
    r"refund|sign|accept|rotat|revok|grant|invit|share|apag|exclu|envi|pag|assin|compartilh)", re.I)
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u200e\u200f\u2060\u2061\u2062\u2063\ufeff\u00ad"))


def _strings(value, depth: int = 0):
    """Every string inside an item, dict KEYS included, nested lists/dicts walked."""
    if depth > 50:
        raise ValueError("nesting deeper than 50 levels")
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield str(k)
            yield from _strings(v, depth + 1)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _strings(v, depth + 1)


def _fnorm(text: str) -> str:
    """NFKD, drop combining marks and zero-width characters, split camelCase/snake_case."""
    text = unicodedata.normalize("NFKD", text).translate(_ZERO_WIDTH)
    # Control characters (the field separator \x1e included) become spaces, so input cannot
    # split a verb from its object.
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", " ", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return text.replace("_", " ")


def _mixed_script(text: str) -> bool:
    scripts = set()
    for ch in text:
        if ch.isalpha():
            name = unicodedata.name(ch, "")
            scripts.add("LATIN" if name.startswith("LATIN") else name.split(" ")[0])
    return "LATIN" in scripts and len(scripts) > 1


def _ftext(item: dict) -> str:
    return _SEP.join(_fnorm(t) for t in _strings(item))


def floor_hits(item: dict) -> list[str]:
    text = _ftext(item)
    return [name for name, rx in _FLOOR if rx.search(text)]





def _route(item: dict, engine, today, policy: dict | None = None) -> dict:
    tipo = item.get("tipo")
    if engine is not None:
        v = engine.decide({"id": f"H-{item['id']}", "tipo": tipo if isinstance(tipo, str) and tipo else "tecnico",
                           "decidir": _ftext(item)}, policy, today)
        return {"route": v["route"], "rule": v["rule"], "denied": v.get("denied", False)}
    # No sibling decision-engine (portable copy): nothing is auto-picked. The engine's
    # guards are the routing truth; without them every item waits for classification.
    return {"route": "COMPUTE", "rule": "fallback-no-engine", "denied": False}



def floor_gate(item: dict, engine=None, today=None) -> str | None:
    """None when the item may be class A/B; otherwise the class-C reason (fails closed)."""
    try:
        raw = "\n".join(_strings(item))
    except ValueError as exc:
        return str(exc)
    if _mixed_script(raw):
        return "mixed-script text (possible homoglyphs): restate in one script"
    hits = floor_hits(item)
    if hits:
        return "operator floor: " + ",".join(hits)
    action = _ffold(item.get("action", ""))
    if action not in ALLOWED_ACTIONS:
        if _FLOOR_ACTION.match(action):
            return "operator floor: action names a floor act"
        return "action missing or not allowlisted (" + ", ".join(sorted(ALLOWED_ACTIONS)) + ")"
    if action in REPO_ACTIONS:
        target = item.get("target")
        if not (isinstance(target, dict) and isinstance(target.get("repo"), str)
                and isinstance(target.get("branch"), str) and target["branch"].strip()):
            return "repo acts need target {repo, branch}"
        branch = target["branch"].strip()
        # A refspec or anything git would not accept as a plain branch name could write to
        # another ref (`HEAD:main`, `+x:main`); refuse it.
        if (re.search(r"[:+^~?*\[\\\s\x00-\x1f\x7f]|\.\.|@\{|//", branch) or branch.startswith(("-", "/"))
                or branch.endswith(("/", ".", ".lock"))):
            return "operator floor: target branch is not a plain branch name"
        bare = re.sub(r"^refs/(heads/|remotes/[^/]+/)?", "", branch)
        last = bare.rsplit("/", 1)[-1]
        head, _, rest = bare.partition("/")
        unqualified = rest if rest and head in _REMOTES else bare
        # `@`, `head` and all-caps pseudorefs (HEAD, FETCH_HEAD, AUTO_MERGE...) are git's own
        # pointers; a remote-qualified trunk (`origin/main`, `origin/release/1`) is the trunk.
        if (TRUNK.match(bare) or TRUNK.match(unqualified) or branch == "@"
                or last.lower() == "head" or re.fullmatch(r"[A-Z][A-Z_]*", last)):
            return "operator floor: target branch is a trunk/release branch"
    if action == "label" and MERGE_LABELS.search(str(item.get("label", "")) + " " + raw):
        return "operator floor: label may trigger a merge or release bot"
    if action in READ_ACTIONS:
        return None
    if engine is None:
        return "no decision-engine beside this skill: nothing acts on its own"
    r = _route(item, engine, today or datetime.now(timezone.utc).date())
    if r["denied"] or r["route"] != "DIY":
        return f"decision-engine: {r['rule']}"
    return None


QUAD_WEIGHT = {"Q1": 2.0, "Q2": 1.5, "Q3": 1.0, "Q4": 0.3}
EFFORT_ALIASES = {"S": "S", "P": "S", "M": "M", "L": "L", "G": "L"}  # P/G = pt-BR pequeno/grande
EFFORT = {"S": 1.0, "M": 1.5, "L": 2.5}
GATE_ALIASES = {"merge-protegido": "merge-protected", "apply-prod": "prod-apply", "deploy-prod": "prod-apply",
                "ddl-compartilhado": "shared-ddl", "email": "send-message", "send-email": "send-message",
                "slack": "send-message", "whatsapp": "send-message", "message": "send-message",
                "comentario-jira": "ticket-comment", "jira-comment": "ticket-comment",
                "telas": "ui-refinement", "pagamento": "payment", "assinatura": "signature",
                "termos": "terms", "seguranca-de-conta": "account-security"}
GATES_PREP = {"merge-protected", "prod-apply", "shared-ddl", "deploy", "send-message", "ticket-comment",
              "ui-refinement"}  # agent prepares, a human performs -> B
GATES_HUMAN = {"payment", "signature", "terms", "account-security", "personal-taste",
               "data-sovereignty"}  # human only -> C


def norm_gate(g) -> str:
    g = str(g).strip().lower().replace("_", "-")
    if g.startswith("gate:"):
        g = g[5:]
    for alias, canon in GATE_ALIASES.items():
        if g == alias or g.startswith(alias + "-"):
            return canon
    return g


def clamp(v, lo=1, hi=5) -> int:
    if isinstance(v, bool):
        raise ValueError("not a number")
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError("not a number") from None
    if math.isnan(f) or math.isinf(f):
        raise ValueError("not finite")
    return int(max(lo, min(hi, round(f))))


def quadrant(item: dict) -> str:
    imp, urg = item.get("important") is True, item.get("urgent") is True
    return "Q1" if imp and urg else "Q2" if imp else "Q3" if urg else "Q4"


def autonomy(item: dict) -> tuple[str, str | None]:
    """A = agent finishes · B = up to a human gate · C = human only. Fails closed."""
    if item.get("human_only") is True:
        return "C", "human-only item"
    if item.get("source") == "message" and not item.get("linked_task"):
        return "C", "raised by a message with no operator task: report, never act"
    raw_gates = item.get("human_gates") or []
    if not (isinstance(raw_gates, list) and all(isinstance(g, str) for g in raw_gates)):
        return "C", "human_gates must be a list of gate names"
    gates = {norm_gate(g) for g in raw_gates}
    unknown = gates - GATES_PREP - GATES_HUMAN
    if unknown:
        return "C", f"unknown gate ({len(unknown)})"  # count only: gate names are source text
    if gates & GATES_HUMAN:
        return "C", "human-only gate: " + ", ".join(sorted(gates & GATES_HUMAN))
    # Only exact canonical gate names (or their exact aliases) are left out of the scan: they
    # name the human's step. Any other text in the gate list is scanned like the rest.
    exact = GATES_PREP | GATES_HUMAN | set(GATE_ALIASES)
    kept = [g for g in raw_gates
            if g.strip().lower().replace("_", "-").removeprefix("gate:") not in exact]
    floor = floor_gate(dict(item, human_gates=kept), _engine_once())
    if floor:
        return "C", floor
    if gates or item.get("reversible") is not True:
        return "B", None
    return "A", None


def find_cycles(graph_in: dict[str, list[str]]) -> list[list[str]]:
    """Strongly connected components with more than one node (or a self-loop), iterative Tarjan."""
    graph = {v: [d for d in deps if d in graph_in] for v, deps in graph_in.items()}
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on: set[str] = set()
    out: list[list[str]] = []
    counter = 0
    for root in sorted(graph):
        if root in index:
            continue
        work = [(root, 0)]
        while work:
            v, i = work.pop()
            if i == 0:
                index[v] = low[v] = counter
                counter += 1
                stack.append(v)
                on.add(v)
            recurse = False
            for j in range(i, len(graph[v])):
                w = graph[v][j]
                if w not in index:
                    work.append((v, j + 1))
                    work.append((w, 0))
                    recurse = True
                    break
                if w in on:
                    low[v] = min(low[v], index[w])
            if recurse:
                continue
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop()
                    on.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                if len(comp) > 1 or v in graph[v]:
                    out.append(sorted(comp))
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[v])
    return sorted(out)


def _pinned(r: dict, is_bleeding: bool) -> bool:
    """Never dropped at the register cap nor closed as lost value. Text from a message with no
    operator task never pins a row, so messages cannot plant rows that stay forever."""
    if r.get("source") == "message" and not r.get("linked_task"):
        return False
    gates = r.get("human_gates")
    gated = isinstance(gates, list) and any(isinstance(g, str) and g.strip() for g in gates)
    return bool(is_bleeding or r.get("type") in ELEVATED or gated)


def rank(inventory: dict, max_picks: int = 3, min_gut: int = 8, fresh_hours: float = 2,
         bleeding_only: bool = False) -> dict:
    raw = (inventory or {}).get("items") or []
    max_picks = max(0, min(int(max_picks), MAX_PICKS))  # the cycle cap is not configurable upward
    rows, skipped, seen, invalid_open = [], [], set(), set()
    for idx, i in enumerate(raw):
        if not isinstance(i, dict) or not i.get("id"):
            skipped.append({"id": f"#{idx}", "skip_reason": "invalid row: missing id"})
            continue
        rid = safe_id(i["id"])
        if rid in seen:
            skipped.append({"id": rid, "skip_reason": "duplicate id (dedup candidate)"})
            continue
        seen.add(rid)
        if i.get("done") is True:
            continue
        try:
            g, u, t = (clamp(i.get(k, 1)) for k in ("gravity", "urgency", "tendency"))
            blast = clamp(i.get("blast_radius", 1))
            effort = EFFORT_ALIASES.get(str(i.get("effort", "M")).strip().upper())
            if effort is None:
                raise ValueError("invalid effort (use S/M/L or P/M/G)")
            kind = i.get("kind", "fix")
            if kind not in KINDS_OF_WORK:
                raise ValueError("invalid kind")
        except ValueError as exc:
            skipped.append({"id": rid, "skip_reason": f"invalid row: {exc}"})
            invalid_open.add(rid)  # still open: its dependents stay blocked
            continue
        deps = i.get("blocked_by") or []
        rows.append(dict(i, id=rid, _g=g, _u=u, _t=t, _blast=blast, _effort=effort, _kind=kind,
                         _deps=[safe_id(d) for d in (deps if isinstance(deps, list) else [deps])]))
    by_id = {r["id"]: r for r in rows}
    bleeding = {r["id"] for r in rows if r.get("bleeding") is True}
    frontier = sorted(bleeding)
    while frontier:  # what blocks a bleeding item bleeds too
        for d in by_id[frontier.pop()]["_deps"]:
            if d in by_id and d not in bleeding:
                bleeding.add(d)
                frontier.append(d)
    unblocks = {rid: 0 for rid in by_id}
    for r in rows:
        for d in r["_deps"]:
            if d in unblocks:
                unblocks[d] += 1
    cycles = find_cycles({r["id"]: r["_deps"] for r in rows})
    in_cycle = {n for c in cycles for n in c}
    out = []
    for r in rows:
        rid = r["id"]
        aut, aut_reason = autonomy(r)
        gut = r["_g"] * r["_u"] * r["_t"]
        q = quadrant(r)
        is_bleeding = rid in bleeding
        score = gut * QUAD_WEIGHT[q] * (1 + 0.2 * unblocks[rid]) / EFFORT[r["_effort"]] / math.sqrt(r["_blast"])
        world = r.get("world", "?") if re.fullmatch(r"[a-z0-9-]{1,32}", str(r.get("world", "?"))) else "?"
        row = {"id": rid, "label": f"{r['_kind']} · {world} · {rid}"[:120],  # closed vocabulary, never source text
               "world": world, "kind": r["_kind"], "bleeding": is_bleeding, "gut": gut, "quadrant": q,
               "effort": r["_effort"], "autonomy": aut, "unblocks": unblocks[rid], "score": round(score, 2),
               # never evicted at the register cap nor closed as lost value
               "pinned": _pinned(r, is_bleeding)}
        unknown = [d for d in r["_deps"] if d not in by_id and d not in invalid_open]
        if unknown:
            row["unknown_deps"] = unknown
        oah = r.get("owner_active_hours")
        reason = None
        if rid in in_cycle:
            reason = "dependency cycle: break it first"
        elif any(d in by_id or d in invalid_open for d in r["_deps"]):
            reason = "blocked by open item"
        elif isinstance(oah, (int, float)) and not isinstance(oah, bool) and oah < fresh_hours:
            reason = f"another agent/person touched it < {fresh_hours:g}h ago (multi-WIP)"
        elif r.get("decided_recently") is True and r.get("new_fact") is not True:
            reason = "same decision < 6h without new fact (anti-loop)"
        elif aut == "C":
            reason = f"{aut_reason} (report once)"
        elif bleeding_only and not is_bleeding:
            reason = "light run: bleeding only"
        elif not is_bleeding and gut < min_gut:
            reason = f"below GUT threshold {min_gut}"
        if reason:
            row["skip_reason"] = reason
            skipped.append(row)
        else:
            out.append(row)
    out.sort(key=lambda x: (not x["bleeding"], -x["score"], x["id"]))  # bleeding is a sort key, not a bonus
    picks, large = [], 0
    for r in out:
        if len(picks) >= max_picks:
            break
        if r["effort"] == "L":
            if large:
                continue
            large += 1
        picks.append(r)
    picked = {p["id"] for p in picks}
    return {"schema": "proactive-hour/rank@1", "picked": picks,
            "queued": [r for r in out if r["id"] not in picked],
            "skipped": skipped, "cycles": cycles, "silent": not picks and not cycles}


def health(state_file: str, cadence_hours: float, run_log: str | None = None,
           idle_days: float = 7, now: datetime | None = None, kill_switch: str | None = None) -> dict:
    """Dead-man check any other cycle may run on this one. Report-only, fails closed to STALE."""
    now = now or datetime.now(timezone.utc)
    state = read_state(state_file)
    last = _parse_ts(state.get("last_run_at"))
    paused = _parse_ts(state.get("paused_at"))
    out = {"schema": "proactive-hour/health@1", "checked_at": now.isoformat(timespec="seconds"),
           "last_run_at": last.isoformat(timespec="seconds") if last else None}
    if kill_switch and os.path.lexists(kill_switch):
        return out | {"status": "STOPPED", "reason": "kill-switch file present"}
    if paused and paused <= now and (last is None or paused >= last):
        return out | {"status": "PAUSED", "reason": "idle stop: waiting for the operator to resume"}
    if last is not None and (last - now).total_seconds() > CLOCK_SKEW_SECONDS:
        return out | {"status": "STALE", "reason": "last run is in the future"}
    if last is None or (now - last).total_seconds() > 2 * cadence_hours * 3600:
        return out | {"status": "STALE", "reason": "no readable last run" if last is None
                      else "last run older than 2x the cadence"}
    if run_log:
        newest = last_decision_at(run_log, now)
        out["last_decision_at"] = newest.isoformat(timespec="seconds") if newest else None
        starts = [t for t in (newest, _since(state, now)) if t]
        if not starts or (now - max(starts)).total_seconds() > idle_days * 86400:
            return out | {"status": "IDLE", "reason": "no decision about an item in the window"}
    return out | {"status": "OK"}


# ── CLI ──────────────────────────────────────────────────────────────────────
# ── cadence (pulse contract: references/pulse-contract.md) ──────────────────
def usage_band(usage_pct) -> str:
    """Weekly-usage band. Unknown usage fails closed to the strictest band."""
    if usage_pct is None:
        return "p0-only"
    if isinstance(usage_pct, bool) or not isinstance(usage_pct, (int, float)) or not 0 <= usage_pct <= 100:
        raise UsageError("--usage-pct must be 0..100 or 'unknown'")
    return ("p0-only" if usage_pct >= 95 else "events-and-p0" if usage_pct >= 80
            else "daytime-2h" if usage_pct >= 60 else "normal")


def _cad_state(prev: dict) -> dict:
    c = prev.get("cadence") if isinstance(prev.get("cadence"), dict) else {}
    interval = c.get("interval_min")
    streak = c.get("noop_streak")
    ok_int = isinstance(interval, int) and not isinstance(interval, bool) and \
        CADENCE_BASE_MIN <= interval <= CADENCE_MAX_MIN
    ok_str = isinstance(streak, int) and not isinstance(streak, bool) and 0 <= streak < CADENCE_NOOPS
    return {"interval_min": interval if ok_int else CADENCE_BASE_MIN,
            "noop_streak": streak if ok_str else 0,
            "last_tick_at": c.get("last_tick_at"), "last_full_at": c.get("last_full_at"),
            "last_hash": c.get("last_hash") if isinstance(c.get("last_hash"), str) else None,
            "last_act_at": c.get("last_act_at"),
            "seen_event_ids": [e for e in c.get("seen_event_ids", []) if isinstance(e, str)][-MAX_SEEN_EVENT_IDS:]
            if isinstance(c.get("seen_event_ids"), list) else [],
            "deferred_events": [e for e in c.get("deferred_events", []) if isinstance(e, str)][-MAX_SEEN_EVENT_IDS:]
            if isinstance(c.get("deferred_events"), list) else [],
            "deferred_event_pending": c.get("deferred_event_pending") is True,
            "p0_acts": [e for e in c.get("p0_acts", []) if isinstance(e, dict)]
            if isinstance(c.get("p0_acts"), list) else [],
            "p0_capped": c.get("p0_capped") if isinstance(c.get("p0_capped"), dict) else {}}


def cadence(state_file: str | None, trigger: str, usage_pct, novelty: bool | None = None,
            local_hour: int | None = None, write: bool = True, now: datetime | None = None,
            access_failed: bool = False, kill_switch: str | None = None,
            inventory_hash: str | None = None, event_id: str | None = None,
            min_act_gap_min: int = MIN_ACT_GAP_MIN_DEFAULT,
            max_p0_per_day: int = MAX_P0_PER_DAY_DEFAULT) -> dict:
    """Gate (novelty and inventory_hash None: may this tick run?) or record (after `inventory`).

    Novelty on record = an event or P0 trigger (the event is the new fact, even when only a
    connector-only world saw it) OR an explicit novelty OR an inventory hash different from the
    last hash cadence recorded. Comparing with cadence's own last hash (not `inventory.delta`)
    keeps a change that was inventoried but never recorded (stop file, crash) novel next time."""
    check_kill_switch(kill_switch)
    if trigger not in TRIGGERS:
        raise UsageError(f"--trigger must be one of {', '.join(TRIGGERS)}")
    if isinstance(min_act_gap_min, bool) or not isinstance(min_act_gap_min, int) or min_act_gap_min < 0:
        raise UsageError("--min-act-gap-min must be an integer >= 0")
    if event_id is not None and trigger == "clock":
        raise UsageError("--event-id applies to event and p0 triggers only")
    if isinstance(max_p0_per_day, bool) or not isinstance(max_p0_per_day, int) or max_p0_per_day < 0:
        raise UsageError("--max-p0-per-day must be an integer >= 0")
    check_kill_switch(kill_switch)  # before waiting on the lock
    with state_lock(state_file if write else None):
        check_kill_switch(kill_switch)  # again after the lock: a stop created while waiting wins
        return _cadence(state_file, trigger, usage_pct, novelty, local_hour, write, now, access_failed,
                        kill_switch, inventory_hash, event_id, min_act_gap_min, max_p0_per_day)


def _p0_recent(st: dict, now: datetime) -> list:
    """P0 ACTs inside the rolling 24 h window. An entry with an unreadable or naive timestamp counts
    as recent (fail-closed for cost)."""
    out = []
    for e in st["p0_acts"]:
        ts = _parse_ts(e.get("at"))
        if ts is None or (now - ts).total_seconds() < P0_WINDOW_HOURS * 3600:
            out.append(e)
    return out


def _cadence(state_file: str | None, trigger: str, usage_pct, novelty: bool | None = None,
             local_hour: int | None = None, write: bool = True, now: datetime | None = None,
             access_failed: bool = False, kill_switch: str | None = None,
             inventory_hash: str | None = None, event_id: str | None = None,
             min_act_gap_min: int = MIN_ACT_GAP_MIN_DEFAULT,
             max_p0_per_day: int = MAX_P0_PER_DAY_DEFAULT) -> dict:
    now = now or datetime.now(timezone.utc)
    if local_hour is None:
        local_hour = now.astimezone().hour
    if isinstance(local_hour, bool) or not isinstance(local_hour, int) or not 0 <= local_hour <= 23:
        raise UsageError("--local-hour must be 0..23")
    band = usage_band(usage_pct)
    prev = read_state(state_file)
    st = _cad_state(prev)
    doc = {"schema": CADENCE_SCHEMA, "generated_at": now.isoformat(timespec="seconds"),
           "trigger": trigger, "band": band, "phase": "record" if (novelty is not None or inventory_hash is not None) else "gate"}
    if access_failed:  # access or subscription failure is not quota: escalate, never degrade
        return doc | {"decision": "ESCALATE", "reason": "access-failure-not-quota",
                      "mode": "NONE", "max_subagents": 0} | st
    recording = novelty is not None or inventory_hash is not None
    if not recording:
        effective = max(st["interval_min"], CADENCE_DAYTIME_MIN) if band == "daytime-2h" else st["interval_min"]
        last = _parse_ts(st["last_tick_at"])
        due = last is None or (now - last).total_seconds() >= effective * 60 - CADENCE_GATE_SLACK_SECONDS
        if band == "p0-only" and trigger != "p0":
            decision, reason = "SKIP", "band-p0-only"
        elif band == "events-and-p0" and trigger == "clock":
            decision, reason = "SKIP", "clock-suspended-by-band"
        elif band == "daytime-2h" and trigger == "clock" and not DAY_START_HOUR <= local_hour < DAY_END_HOUR:
            decision, reason = "SKIP", "outside-daytime-window"
        elif trigger == "clock" and not due:
            decision, reason = "SKIP", "not-due"
        else:
            decision, reason = "RUN", f"{trigger}-trigger"
        return doc | {"decision": decision, "reason": reason, "effective_interval_min": effective,
                      "mode": "NONE", "max_subagents": 0} | st
    # R1: the record applies the same usage bands as the gate, fail-closed. A blocked tick writes
    # nothing, so the novelty (hash, event id) stays pending for a later tick.
    if band == "p0-only" and trigger != "p0":
        return doc | {"decision": "NOOP", "reason": "band-p0-only", "mode": "NONE", "max_subagents": 0} | st
    if band == "events-and-p0" and trigger == "clock":
        return doc | {"decision": "NOOP", "reason": "clock-suspended-by-band", "mode": "NONE", "max_subagents": 0} | st
    if band == "daytime-2h" and trigger == "clock" and not DAY_START_HOUR <= local_hour < DAY_END_HOUR:
        return doc | {"decision": "NOOP", "reason": "outside-daytime-window", "mode": "NONE", "max_subagents": 0} | st
    # R2: dedup by event id, then a minimum gap between ACTs for event triggers.
    eid = safe_id(event_id) if event_id is not None else None
    if eid is not None and eid in st["seen_event_ids"]:
        return doc | {"decision": "NOOP", "reason": "duplicate-event", "mode": "NONE", "max_subagents": 0} | st
    recent_p0 = _p0_recent(st, now)
    st["p0_acts"] = recent_p0
    p0_ids = {e.get("id") for e in recent_p0}
    if trigger == "p0" and eid is not None and eid in p0_ids:
        # Same P0 id already counted as a P0 ACT in the rolling 24 h window: counts once.
        return doc | {"decision": "NOOP", "reason": "duplicate-event", "mode": "NONE", "max_subagents": 0} | st
    last_act = _parse_ts(st["last_act_at"])
    if trigger == "p0" and len(recent_p0) >= max_p0_per_day:
        # Over the daily P0 cap: no session, no ACT recorded; counted as pending for one summary.
        cap = st["p0_capped"]
        ids = [i for i in cap.get("ids", []) if isinstance(i, str)] if isinstance(cap.get("ids"), list) else []
        count = cap.get("count") if isinstance(cap.get("count"), int) and not isinstance(cap.get("count"), bool) else 0
        if eid is None or eid not in ids:
            count += 1
            if eid is not None:
                ids = (ids + [eid])[-MAX_P0_CAPPED_IDS:]
        st["p0_capped"] = {"count": count, "ids": ids}
        if state_file and write:
            write_state(state_file, prev | {"cadence": st})
        return doc | {"decision": "NOOP", "reason": "p0-daily-cap", "mode": "NONE", "max_subagents": 0,
                      "p0_capped_pending": st["p0_capped"]} | st

    act_recent = last_act is None or (now - last_act).total_seconds() < min_act_gap_min * 60
    if trigger == "event" and st["last_act_at"] not in (None, "") and act_recent:  # invalid = recent
        # Deferred, not dropped: the next clock or event record after the gap turns it into ACT.
        if eid is not None and eid not in st["deferred_events"]:  # a retry takes no second slot
            st["deferred_events"] = (st["deferred_events"] + [eid])[-MAX_SEEN_EVENT_IDS:]
        else:
            st["deferred_event_pending"] = True
        if state_file and write:
            write_state(state_file, prev | {"cadence": st})
        return doc | {"decision": "NOOP", "reason": "min-act-gap-deferred", "mode": "NONE", "max_subagents": 0} | st
    deferred = bool(st["deferred_events"]) or st["deferred_event_pending"]
    # A deferred event is picked up only once the minimum ACT gap has elapsed (P0 excepted),
    # so a clock tick let in by the gate slack cannot shorten the gap.
    deferred_ready = deferred and (trigger == "p0" or not (st["last_act_at"] not in (None, "") and act_recent))
    novel = (trigger in ("event", "p0") or novelty is True or deferred_ready
             or (inventory_hash is not None and inventory_hash != st["last_hash"]))
    if inventory_hash is not None:
        st["last_hash"] = inventory_hash
    if novel:
        # R3: no recorded FULL -> FULL allowed; a recorded value that is naive or unreadable is
        # invalid -> fail-closed to LIGHT (never grants a FULL).
        raw_full = st["last_full_at"]
        last_full = _parse_ts(raw_full)
        full = raw_full in (None, "") or (last_full is not None
                                          and (now - last_full).total_seconds() >= FULL_GAP_HOURS * 3600)
        st["last_act_at"] = now.isoformat(timespec="seconds")
        # Merge the deferred ids first and append the current id last, so the current id is never
        # evicted by the bounded retention (thread 13).
        merged = st["seen_event_ids"] + [e for e in st["deferred_events"] if e not in st["seen_event_ids"]]
        if eid is not None:
            merged = [e for e in merged if e != eid] + [eid]
        st["seen_event_ids"] = merged[-MAX_SEEN_EVENT_IDS:]
        if trigger == "p0":
            st["p0_acts"] = recent_p0 + [{"at": now.isoformat(timespec="seconds"), "id": eid}]
        st |= {"interval_min": CADENCE_BASE_MIN, "noop_streak": 0,
               "deferred_events": [], "deferred_event_pending": False}
        if full:
            st["last_full_at"] = now.isoformat(timespec="seconds")
        decision, mode = "ACT", "FULL" if full else "LIGHT"
        reason = f"{trigger}-trigger" if trigger in ("event", "p0") else "novelty"
    else:
        st["noop_streak"] += 1
        reason = "no-novelty"
        if st["noop_streak"] >= CADENCE_NOOPS:
            st |= {"interval_min": min(st["interval_min"] * 2, CADENCE_MAX_MIN), "noop_streak": 0}
            reason = "no-novelty-backoff"
        decision, mode = "NOOP", "NONE"
    st["last_tick_at"] = now.isoformat(timespec="seconds")
    extra = {}
    if trigger == "clock" and recording:
        # One summary for the orchestrator: expose the P0s blocked by the daily cap, then reset.
        cap = st["p0_capped"]
        extra["p0_capped_pending"] = {"count": cap.get("count", 0) if isinstance(cap.get("count"), int) else 0,
                                      "ids": [i for i in cap.get("ids", []) if isinstance(i, str)]
                                      if isinstance(cap.get("ids"), list) else []}
        st["p0_capped"] = {}
    if state_file and write:
        write_state(state_file, prev | {"cadence": st})
    return doc | {"decision": decision, "reason": reason, "mode": mode,
                  "max_subagents": 1 if mode == "FULL" else 0} | extra | st


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="proactive_hour.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    inv = sub.add_parser("inventory", help="world inventory + delta (read-only probes)")
    inv.add_argument("--worlds", required=True, help="world manifest JSON")
    inv.add_argument("--worlds-sha256", required=True, help="pinned SHA-256 of the manifest (fail-closed)")
    inv.add_argument("--kill-switch-file", default=os.environ.get("PROACTIVE_HOUR_KILL_SWITCH_FILE"),
                     help="stop file: if it exists, exit 3 before any probe (or env PROACTIVE_HOUR_KILL_SWITCH_FILE)")
    inv.add_argument("--state-file", default=None, help="previous-cycle state (JSON)")
    inv.add_argument("--no-write-state", action="store_true", help="do not update the state")
    inv.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    inv.add_argument("--full-every", type=int, default=FULL_EVERY_HOURS, help="FULL mode every N hours")
    inv.add_argument("--run-log", default=None, help="run log (JSON lines): enables the idle stop (exit 5)")
    inv.add_argument("--idle-days", type=float, default=14, help="idle window for --run-log (default 14)")
    rk = sub.add_parser("rank", help="rank an opportunity inventory (JSON file)")
    rk.add_argument("inventory")
    rk.add_argument("--max-picks", type=int, default=3)
    rk.add_argument("--min-gut", type=int, default=8)
    rk.add_argument("--bleeding-only", action="store_true", help="LIGHT mode")
    mi = sub.add_parser("minds", help="focus 3+1 inside a risk-sized set")
    mi.add_argument("profile", help='JSON, e.g. {"type":"code-change","risk":"medium","phase":"act"}')
    mi.add_argument("--catalog", default=str(MINDS_FILE))
    mi.add_argument("--catalog-sha256", required=True, help="pinned SHA-256 of references/minds.md (fail-closed)")
    he = sub.add_parser("health", help="liveness: OK / IDLE / STALE (exit 6), report-only")
    he.add_argument("--state-file", required=True)
    he.add_argument("--cadence-hours", type=float, required=True)
    he.add_argument("--run-log", default=None)
    he.add_argument("--idle-days", type=float, default=7)
    he.add_argument("--kill-switch-file", default=None, help="report STOPPED instead of STALE while it exists")
    mx = sub.add_parser("matrix", help="print references/minds-matrix.md")
    mx.add_argument("--catalog", default=str(MINDS_FILE))
    mx.add_argument("--catalog-sha256", default=None, help="optional pin")
    cd = sub.add_parser("cadence", help="pulse cadence gate (no --inventory) or recorder (with it)")
    cd.add_argument("--state-file", required=True, help="the pulse's single state file (shared with inventory)")
    cd.add_argument("--kill-switch-file", default=os.environ.get("PROACTIVE_HOUR_KILL_SWITCH_FILE"))
    cd.add_argument("--trigger", required=True, choices=TRIGGERS)
    cd.add_argument("--usage-pct", required=True, help="weekly usage 0..100, or 'unknown' (fails closed)")
    cd.add_argument("--inventory", default=None, help="inventory JSON of this tick: records novelty")
    cd.add_argument("--local-hour", type=int, required=True,
                    help="operator's local hour 0..23 (the scheduler's zone may differ)")
    cd.add_argument("--access-failed", action="store_true", help="access/subscription failure: escalate")
    cd.add_argument("--no-write-state", action="store_true")
    cd.add_argument("--event-id", default=None, help="opaque id of the triggering event (dedup on record)")
    cd.add_argument("--max-p0-per-day", type=int,
                    default=os.environ.get("PROACTIVE_HOUR_MAX_P0_PER_DAY", MAX_P0_PER_DAY_DEFAULT),
                    help=f"daily cap of P0 ACTs per pulse, rolling 24 h (default {MAX_P0_PER_DAY_DEFAULT}; "
                         "env PROACTIVE_HOUR_MAX_P0_PER_DAY)")
    cd.add_argument("--min-act-gap-min", type=int, default=MIN_ACT_GAP_MIN_DEFAULT,
                    help=f"minimum minutes between two ACTs for event triggers (default {MIN_ACT_GAP_MIN_DEFAULT})")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "inventory" and not (1 <= args.timeout <= MAX_TIMEOUT and args.full_every >= 1
                                            and args.idle_days > 0):
            raise UsageError(f"--timeout must be 1..{MAX_TIMEOUT}, --full-every >= 1, --idle-days > 0")
        if args.cmd == "health" and not (args.cadence_hours > 0 and args.idle_days > 0):
            raise UsageError("--cadence-hours and --idle-days must be > 0")
        if args.cmd == "inventory":
            if not args.kill_switch_file:
                raise UsageError("--kill-switch-file (or PROACTIVE_HOUR_KILL_SWITCH_FILE) is required")
            out = inventory(args.worlds, args.state_file, not args.no_write_state, args.timeout,
                            full_every=args.full_every, worlds_sha256=args.worlds_sha256,
                            kill_switch=args.kill_switch_file, run_log=args.run_log,
                            idle_days=args.idle_days)
        elif args.cmd == "cadence":
            if not args.kill_switch_file:
                raise UsageError("--kill-switch-file (or PROACTIVE_HOUR_KILL_SWITCH_FILE) is required")
            if args.usage_pct == "unknown":
                usage = None
            else:
                try:
                    usage = float(args.usage_pct)
                except ValueError:
                    raise UsageError("--usage-pct must be 0..100 or 'unknown'") from None
            inv_hash = None
            if args.inventory:
                try:
                    inv_doc = json.loads(Path(args.inventory).read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    raise UsageError("inventory unreadable") from None
                inv_hash = inv_doc.get("state_hash") if isinstance(inv_doc, dict) else None
                if not isinstance(inv_hash, str) or re.fullmatch(r"[0-9a-f]{64}", inv_hash) is None:
                    raise UsageError("inventory must carry a sha256 'state_hash'")
            out = cadence(args.state_file, args.trigger, usage, None, args.local_hour,
                          not args.no_write_state, access_failed=args.access_failed,
                          kill_switch=args.kill_switch_file, inventory_hash=inv_hash,
                          event_id=args.event_id, min_act_gap_min=args.min_act_gap_min,
                          max_p0_per_day=args.max_p0_per_day)
        elif args.cmd == "rank":
            try:
                doc = json.loads(Path(args.inventory).read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise UsageError(f"inventory unreadable: {exc}") from None
            if not isinstance(doc, dict):
                raise UsageError("inventory must be a JSON object with 'items'")
            out = rank(doc, args.max_picks, args.min_gut, bleeding_only=args.bleeding_only)
        elif args.cmd == "health":
            out = health(args.state_file, args.cadence_hours, args.run_log, args.idle_days,
                         kill_switch=args.kill_switch_file)
            if out["status"] == "STALE":
                print(json.dumps(out, ensure_ascii=False, indent=2))
                return 6
        elif args.cmd == "minds":
            try:
                profile = json.loads(args.profile)
            except ValueError as exc:
                raise UsageError(f"profile is not JSON: {exc}") from None
            out = select_minds(profile, load_catalog(Path(args.catalog), args.catalog_sha256))
        else:
            sys.stdout.write(matrix_md(load_catalog(Path(args.catalog), args.catalog_sha256)))
            return 0
    except KillSwitch:
        print(json.dumps({"schema": CADENCE_SCHEMA if args.cmd == "cadence" else SCHEMA,
                          "verdict": "STOP", "reason": "kill-switch file present"}))
        return 3
    except IdleStop:
        print(json.dumps({"schema": SCHEMA, "verdict": "PAUSE", "reason": "no decision about an item in the idle window"}))
        return 5
    except UsageError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
