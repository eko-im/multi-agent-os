#!/usr/bin/env python3
"""Tests for scripts/harness_session_search.py: synthetic omp, Claude Code and Codex stores, redaction,
liveness, exit codes and the per-harness timeout.

Every fixture is generated at runtime under a temporary HOME and only mimics each store's on-disk
format. Secret-shaped canaries are assembled from fragments, so this file holds no literal a secret
scanner would match. No real session store is read: every CLI run passes --home and --no-procs.
Run: python3 -m unittest discover -s skills/harness-session-search/tests -v
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.normpath(os.path.join(HERE, "..", "scripts", "harness_session_search.py"))
_spec = importlib.util.spec_from_file_location("harness_session_search", SCRIPT)
hss = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = hss  # dataclasses resolve string annotations through sys.modules
_spec.loader.exec_module(hss)

TERM = "wt-fixture-term"
FAKE_GH = "gh" + "p_" + "Fx9" * 12  # github-token shape, assembled at runtime

OMP_SID = "0aaa0001-0000-7000-8000-000000000001"
OMP_SUB = "0aaa0001-0000-7000-8000-0000000000a1"
OMP_PENDING = "0aaa0001-0000-7000-8000-000000000003"
CC_SID = "0bbb0002-0000-4000-8000-000000000001"
CC_TOOL = "0bbb0002-0000-4000-8000-000000000002"
CX_SID = "0ccc0003-0000-7000-8000-000000000001"
CX_ARCH = "0ccc0003-0000-7000-8000-000000000002"


def jl(*objs: dict) -> str:
    """Compact JSON lines, the way the harnesses write them."""
    return "".join(json.dumps(o, separators=(",", ":")) + "\n" for o in objs)


def put(path: str, text: str) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def omp_msg(role: str, content, **extra) -> dict:
    return {"type": "message", "id": role[:2], "parentId": None, "timestamp": "2026-11-01T10:00:01.000Z",
            "message": dict({"role": role, "content": content}, **extra)}


def build_omp(home: str) -> None:
    root = os.path.join(home, ".omp", "agent", "sessions")
    parent = put(os.path.join(root, "-work-demo", "2026-11-01T10-00-00-000Z_%s.jsonl" % OMP_SID), jl(
        {"type": "title", "v": 1, "title": "Fixture omp session", "updatedAt": "2026-11-01T10:00:00.000Z"},
        {"type": "session", "version": 3, "id": OMP_SID, "timestamp": "2026-11-01T10:00:00.000Z",
         "cwd": "/work/demo"},
        omp_msg("user", [{"type": "text", "text": "remove .%s after review; the key is %s" % (TERM, FAKE_GH)}]),
        omp_msg("assistant", [{"type": "text", "text": "Reviewed."}], stopReason="stop"),
    ))
    sub = jl(
        {"type": "title", "v": 1, "title": "", "updatedAt": "2026-11-01T10:05:00.000Z"},
        {"type": "session", "version": 3, "id": OMP_SUB, "timestamp": "2026-11-01T10:05:00.000Z",
         "cwd": "/work/demo", "parentSession": parent},
        omp_msg("user", [{"type": "text", "text": "inspect %s" % TERM}]),
        omp_msg("assistant", [{"type": "toolCall", "id": "c1", "name": "bash", "arguments": {}}], stopReason="toolUse"),
    )
    sess_dir = os.path.join(root, "-work-demo", "2026-11-01T10-00-00-000Z_%s" % OMP_SID)
    put(os.path.join(sess_dir, "Scout.jsonl"), sub)
    # omp copies a subagent transcript into the session that resumes its parent: same id, second path
    put(os.path.join(root, "-work-demo", "2026-11-02T10-00-00-000Z_0aaa0001-0000-7000-8000-000000000002",
                     "Scout.jsonl"), sub)
    # a change log beside the transcripts: mentions the term, has no session header, is not a session
    put(os.path.join(sess_dir, "changes.jsonl"), jl({"type": "change", "path": "/work/demo/.%s/x" % TERM}))
    put(os.path.join(root, "-work-other", "2026-11-03T10-00-00-000Z_%s.jsonl" % OMP_PENDING), jl(
        {"type": "title", "v": 1, "title": "Fixture pending", "updatedAt": "2026-11-03T10:00:00.000Z"},
        {"type": "session", "version": 3, "id": OMP_PENDING, "timestamp": "2026-11-03T10:00:00.000Z",
         "cwd": "/work/other"},
        omp_msg("assistant", [{"type": "text", "text": "Earlier answer."}], stopReason="stop"),
        omp_msg("user", [{"type": "text", "text": "now delete branch chore/%s" % TERM}]),
    ))


def cc_entry(kind: str, sid: str, content, **extra) -> dict:
    return dict({"type": kind, "sessionId": sid, "cwd": "/work/cc", "gitBranch": "chore/" + TERM,
                 "timestamp": "2026-11-02T09:00:00.000Z", "isSidechain": False,
                 "message": {"role": kind, "content": content}}, **extra)


def build_claude_code(home: str) -> None:
    proj = os.path.join(home, ".claude", "projects", "-work-cc")
    put(os.path.join(proj, CC_SID + ".jsonl"), jl(
        cc_entry("user", CC_SID, "check branch chore/%s" % TERM),
        cc_entry("assistant", CC_SID, [{"type": "text", "text": "Branch checked."}]),
        {"type": "ai-title", "aiTitle": "Fixture CC title", "sessionId": CC_SID},
    ))
    put(os.path.join(proj, CC_TOOL + ".jsonl"), jl(
        cc_entry("user", CC_TOOL, "list %s" % TERM),
        cc_entry("assistant", CC_TOOL, [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}]),
    ))
    put(os.path.join(proj, CC_SID, "subagents", "agent-1.jsonl"), jl(
        cc_entry("user", CC_SID, "sub task on %s" % TERM, isSidechain=True),
    ))


def build_codex(home: str) -> None:
    base = os.path.join(home, ".codex")

    def rollout(sid: str, last_event: str) -> str:
        return jl(
            {"timestamp": "2026-11-03T08:00:00.000Z", "type": "session_meta",
             "payload": {"id": sid, "timestamp": "2026-11-03T08:00:00.000Z", "cwd": "/work/codex",
                         "git": {"branch": "main"}}},
            {"timestamp": "2026-11-03T08:00:01.000Z", "type": "response_item",
             "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "inspect " + TERM}]}},
            {"timestamp": "2026-11-03T08:00:09.000Z", "type": "event_msg", "payload": {"type": last_event}},
        )
    put(os.path.join(base, "sessions", "2026", "11", "03", "rollout-2026-11-03T08-00-00-%s.jsonl" % CX_SID),
        rollout(CX_SID, "task_complete"))
    put(os.path.join(base, "archived_sessions", "rollout-2026-10-01T08-00-00-%s.jsonl" % CX_ARCH),
        rollout(CX_ARCH, "turn_aborted"))
    con = sqlite3.connect(os.path.join(base, "state_5.sqlite"))
    con.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, title TEXT, cwd TEXT, git_branch TEXT, "
                "archived INTEGER, created_at INTEGER, updated_at INTEGER)")
    con.execute("INSERT INTO threads VALUES (?, ?, ?, ?, 0, 1793606400, 1793606409)",
                (CX_SID, "Fixture codex thread", "/work/codex", "main"))
    con.commit()
    con.close()


class Fixture(unittest.TestCase):
    home = ""

    @classmethod
    def setUpClass(cls) -> None:
        cls.home = tempfile.mkdtemp(prefix="hss-test-")
        build_omp(cls.home)
        build_claude_code(cls.home)
        build_codex(cls.home)

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.home, ignore_errors=True)

    def cli(self, *args: str):
        p = subprocess.run([sys.executable, SCRIPT, *args, "--home", self.home, "--no-procs"],
                           capture_output=True, text=True, timeout=120)
        recs = [json.loads(line) for line in p.stdout.splitlines() if line.strip()]
        stats = [json.loads(line) for line in p.stderr.splitlines() if line.startswith("{")]
        return p.returncode, recs, stats, p

    def by_id(self, recs):
        return {r["session_id"]: r for r in recs}


class TestOmp(Fixture):
    def test_records_lifecycle_and_resume(self):
        rc, recs, _stats, _p = self.cli(TERM, "--harness", "omp")
        self.assertEqual(rc, 0)
        got = self.by_id(recs)
        self.assertEqual(set(got), {OMP_SID, OMP_SUB, OMP_PENDING})
        top = got[OMP_SID]
        self.assertEqual((top["title"], top["cwd"], top["lifecycle"]), ("Fixture omp session", "/work/demo", "complete"))
        self.assertEqual((top["resume_cmd"], top["resume_cwd"]), ("omp -r " + OMP_SID, "/work/demo"))
        self.assertEqual(top["first_ts"], "2026-11-01T10:00:00Z")
        self.assertEqual(top["liveness"], "unknown")  # --no-procs
        self.assertEqual(got[OMP_PENDING]["lifecycle"], "pending")

    def test_subagent_deduped_and_not_resumable(self):
        _rc, recs, _stats, _p = self.cli(TERM, "--harness", "omp")
        sub = self.by_id(recs)[OMP_SUB]
        self.assertEqual((sub["variant"], sub["parent_session"]), ("subagent", OMP_SID))
        self.assertEqual(sub["lifecycle"], "interrupted")  # trailing tool call, no result
        self.assertIsNone(sub["resume_cmd"])
        self.assertIn("copies:2", sub["tags"])
        self.assertEqual(sum(1 for r in recs if r["session_id"] == OMP_SUB), 1)

    def test_change_log_is_not_a_session(self):
        _rc, recs, stats, _p = self.cli(TERM, "--harness", "omp")
        self.assertFalse([r for r in recs if r["path"].endswith("changes.jsonl")])
        self.assertTrue(any("without a session header" in n for s in stats for n in s["notes"]))

    def test_breadcrumb_proves_liveness(self):
        top_path = next(r["path"] for r in self.cli(TERM, "--harness", "omp")[1] if r["session_id"] == OMP_SID)
        crumbs = os.path.join(self.home, ".omp", "agent", "terminal-sessions")
        put(os.path.join(crumbs, "ttys042"), "/work/demo\n%s\n" % top_path)
        try:
            procs = [hss.Proc(4242, "ttys042", "omp --yolo", frozenset({"omp"}))]
            ctx = hss.Ctx(self.home, [TERM], False, None, 1 << 30, time.monotonic() + 30, procs, hss.Stat("omp"))
            rec = next(r for r in hss.adapter_omp(ctx) if r["session_id"] == OMP_SID)
            hss.resolve_liveness(rec, procs)
            self.assertEqual((rec["liveness"], rec["live_pids"]), ("live", [4242]))
        finally:
            shutil.rmtree(crumbs, ignore_errors=True)


class TestClaudeCode(Fixture):
    def test_records(self):
        rc, recs, _stats, _p = self.cli("chore/" + TERM, "--harness", "claude-code")
        self.assertEqual(rc, 0)
        got = self.by_id(recs)
        self.assertEqual(set(got), {CC_SID, CC_TOOL, "agent-1"})
        top = got[CC_SID]
        self.assertEqual((top["title"], top["cwd"], top["branch"]), ("Fixture CC title", "/work/cc", "chore/" + TERM))
        self.assertEqual((top["lifecycle"], top["resume_cmd"]), ("complete", "claude -r " + CC_SID))
        self.assertEqual(got[CC_TOOL]["lifecycle"], "interrupted")
        sub = got["agent-1"]
        self.assertEqual((sub["variant"], sub["parent_session"], sub["resume_cmd"]), ("subagent", CC_SID, None))


class TestCodex(Fixture):
    def test_records_title_from_index_and_archive_tag(self):
        rc, recs, _stats, _p = self.cli(TERM, "--harness", "codex")
        self.assertEqual(rc, 0)
        got = self.by_id(recs)
        self.assertEqual(set(got), {CX_SID, CX_ARCH})
        live = got[CX_SID]
        self.assertEqual((live["title"], live["cwd"], live["branch"]), ("Fixture codex thread", "/work/codex", "main"))
        self.assertEqual((live["lifecycle"], live["resume_cmd"]), ("complete", "codex resume " + CX_SID))
        self.assertEqual(got[CX_ARCH]["lifecycle"], "aborted")
        self.assertIn("archived", got[CX_ARCH]["tags"])

    def test_term_only_in_index_title_finds_the_session(self):
        rc, recs, _stats, _p = self.cli("Fixture codex thread", "--harness", "codex")
        self.assertEqual(rc, 0)
        got = self.by_id(recs)
        self.assertEqual(set(got), {CX_SID})
        self.assertEqual((got[CX_SID]["cwd"], got[CX_SID]["resume_cmd"]), ("/work/codex", "codex resume " + CX_SID))

    def test_latest_turn_context_is_the_cwd(self):
        buf = (jl({"type": "session_meta", "payload": {"id": CX_SID, "cwd": "/work/a"}},
                  {"type": "turn_context", "payload": {"cwd": "/work/b"}})).encode()
        self.assertEqual(hss.meta_codex(buf, "x.jsonl", None)["cwd"], "/work/b")
        bad = (jl({"type": "session_meta", "payload": {"id": CX_SID, "cwd": "/work/a"}},
                  {"type": "turn_context", "payload": {"cwd": 42}})).encode()
        self.assertIsNone(hss.meta_codex(bad, "x.jsonl", None)["cwd"])


class TestCliContract(Fixture):
    def test_output_is_redacted_and_bounded(self):
        _rc, recs, _stats, p = self.cli(TERM)
        self.assertNotIn(FAKE_GH, p.stdout)
        self.assertNotIn(FAKE_GH, p.stderr)
        ctx = self.by_id(recs)[OMP_SID]["match_context"]
        self.assertIn("[REDACTED:github-token]", ctx)
        self.assertIn(TERM, ctx)
        self.assertTrue(all(len(r["match_context"]) <= hss.CONTEXT_MAX for r in recs))

    def test_one_stat_line_per_harness(self):
        _rc, _recs, stats, _p = self.cli(TERM)
        self.assertEqual(sorted(s["harness"] for s in stats), sorted(hss.ADAPTERS))
        omp = next(s for s in stats if s["harness"] == "omp")
        self.assertEqual(omp["matches"], 3)
        self.assertFalse(omp["timed_out"])

    def test_exit_codes(self):
        self.assertEqual(self.cli("zz-term-that-is-nowhere")[0], 1)
        self.assertEqual(self.cli("ab")[0], 2)
        self.assertEqual(self.cli(TERM, "--harness", "no-such-harness")[0], 2)

    def test_timeout_is_reported_per_harness(self):
        rc, recs, stats, _p = self.cli(TERM, "--harness", "omp", "--timeout", "0.000001")
        self.assertEqual((rc, recs), (1, []))
        self.assertTrue(next(s for s in stats if s["harness"] == "omp")["timed_out"])


def ctx_for(home: str, timeout: float = 30.0, harness: str = "test") -> "hss.Ctx":
    return hss.Ctx(home, [TERM], False, None, 1 << 30, time.monotonic() + timeout, None, hss.Stat(harness))


class TestBounds(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="hss-bounds-")

    def tearDown(self) -> None:
        for dirpath, dirnames, _f in os.walk(self.tmp):
            for d in dirnames:
                os.chmod(os.path.join(dirpath, d), 0o700)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_threaded_scan_stops_at_the_deadline(self):
        paths = [put(os.path.join(self.tmp, "f%02d.jsonl" % i), TERM + "\n") for i in range(40)]
        ctx = ctx_for(self.tmp)
        ctx.deadline = time.monotonic() - 1
        self.assertEqual(list(hss.scan_many(ctx, paths, None, workers=8)), [])
        self.assertTrue(ctx.stat.timed_out)

    def test_deep_json_does_not_crash(self):
        deep: object = "leaf"
        for _ in range(5000):
            deep = [deep]
        self.assertEqual(list(hss._strings(deep)), [])
        self.assertEqual(list(hss._strings({"a": ["x", {"b": "y"}]})), ["x", "y"])

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can list any directory")
    def test_unlistable_directory_is_a_coverage_gap(self):
        locked = os.path.join(self.tmp, "locked")
        os.makedirs(os.path.join(locked, "inner"))
        os.chmod(locked, 0)
        ctx = ctx_for(self.tmp)
        self.assertEqual(hss.scandir(locked, ctx), [])
        self.assertEqual(hss.walk_files(locked, 3, lambda f: True, ctx), [])
        self.assertEqual(ctx.stat.skipped_unreadable, 2)

    def test_absent_optional_file_is_not_unreadable(self):
        ctx = ctx_for(self.tmp)
        status = hss.scan_path(os.path.join(self.tmp, "messages.jsonl"), ctx)[0]
        hss.tally(ctx.stat, status)
        self.assertEqual((status, ctx.stat.skipped_unreadable, ctx.stat.files_scanned), ("absent", 0, 0))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "needs FIFOs")
    def test_fifo_metadata_never_blocks(self):
        fifo = os.path.join(self.tmp, "omp-web-archived.json")
        os.mkfifo(fifo)
        ctx = ctx_for(self.tmp)
        t0 = time.monotonic()
        self.assertIsNone(hss.load_json(fifo, ctx=ctx))
        self.assertEqual(hss.scan_path(fifo, ctx)[0], "unreadable")
        self.assertLess(time.monotonic() - t0, 2)
        self.assertEqual(ctx.stat.skipped_unreadable, 1)

    def test_stalled_decompressor_respects_the_deadline(self):
        fake = put(os.path.join(self.tmp, "bin", "zstd"), "#!/bin/sh\nsleep 30\n")
        os.chmod(fake, 0o755)
        ctx = ctx_for(self.tmp, timeout=0.5)
        real = hss.shutil.which
        hss.shutil.which = lambda name: fake if name == "zstd" else real(name)
        try:
            t0 = time.monotonic()
            self.assertEqual(hss.zstd_bytes(os.path.join(self.tmp, "x.jsonl.zst"), ctx), (None, "timeout"))
            self.assertLess(time.monotonic() - t0, 5)
        finally:
            hss.shutil.which = real
        self.assertTrue(ctx.stat.timed_out)


class TestReviewRound2(unittest.TestCase):
    """Regressions for the second bot-review round on PR #632."""

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="hss-r2-")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_escaped_surrogate_pair_is_one_character_and_writable(self):
        text = hss._unescape("needle \\ud83d\\ude00 and lone \\ud83d")
        self.assertIn("\U0001F600", text)
        hss.dumps({"c": text}).encode("utf-8")  # must not raise UnicodeEncodeError
        hss.dumps({"c": "lone \ud83d"}).encode("utf-8")

    def test_term_stored_json_escaped_is_found(self):
        for term in ('"q-term"', "caf\u00e9-x"):
            for ascii_only in (False, True):
                ctx = hss.Ctx(self.tmp, [term], False, None, 1 << 30, time.monotonic() + 30, None, hss.Stat("t"))
                buf = json.dumps({"text": "find %s now" % term}, ensure_ascii=ascii_only).encode("utf-8")
                hit = hss.scan_buffer(buf, ctx)
                self.assertIsNotNone(hit, (term, ascii_only))
                self.assertEqual(hit.counts, {term: 1})

    def test_sqlite_ro_creates_no_wal_sidecars(self):
        db = os.path.join(self.tmp, "w.db")
        con = sqlite3.connect(db)
        con.execute("PRAGMA journal_mode=wal")
        con.execute("CREATE TABLE t (x)")
        con.execute("INSERT INTO t VALUES (1)")
        con.commit()
        con.close()
        self.assertEqual(sorted(os.listdir(self.tmp)), ["w.db"])
        ctx = ctx_for(self.tmp)
        ro = hss.sqlite_ro(db, ctx)
        self.assertEqual(ro.execute("SELECT x FROM t").fetchall(), [(1,)])
        ro.close()
        self.assertEqual(sorted(os.listdir(self.tmp)), ["w.db"])

    def test_threaded_scan_does_not_wait_for_a_slow_worker(self):
        paths = [put(os.path.join(self.tmp, "s%d.jsonl" % i), TERM + "\n") for i in range(2)]
        ctx = ctx_for(self.tmp, timeout=0.2)
        t0 = time.monotonic()
        list(hss.scan_many(ctx, paths, lambda b, p, st: time.sleep(1.5) or {}, workers=2))
        self.assertLess(time.monotonic() - t0, 1.2)
        self.assertTrue(ctx.stat.timed_out)

    def test_codex_child_rollout_is_a_subagent(self):
        child, parent = "0ccc0003-0000-7000-8000-0000000000c1", CX_SID
        put(os.path.join(self.tmp, ".codex", "sessions", "2026", "11", "03",
                         "rollout-2026-11-03T08-00-00-%s.jsonl" % child), jl(
            {"type": "session_meta", "payload": {"id": child, "cwd": "/work/codex", "source": {
                "subagent": {"thread_spawn": {"parent_thread_id": parent, "depth": 1}}}}},
            {"type": "response_item", "payload": {"type": "message", "role": "user",
                                                  "content": [{"type": "input_text", "text": TERM}]}},
        ))
        recs = hss.adapter_codex(ctx_for(self.tmp, harness="codex"))
        self.assertEqual(len(recs), 1)
        r = recs[0]
        self.assertEqual((r["variant"], r["parent_session"], r["resume_cmd"], r["resume_cwd"]),
                         ("subagent", parent, None, None))

    def test_opencode_child_session_is_a_subagent(self):
        dbp = os.path.join(self.tmp, ".local", "share", "opencode", "opencode.db")
        os.makedirs(os.path.dirname(dbp))
        con = sqlite3.connect(dbp)
        con.execute("CREATE TABLE session (id TEXT, directory TEXT, title TEXT, time_created INTEGER, "
                    "time_updated INTEGER, parent_id TEXT)")
        con.execute("CREATE TABLE part (session_id TEXT, data TEXT)")
        con.executemany("INSERT INTO session VALUES (?, '/work/oc', ?, 1, 2, ?)",
                        [("ses_parent", "parent", None), ("ses_child", "child", "ses_parent")])
        con.executemany("INSERT INTO part VALUES (?, ?)", [("ses_parent", TERM), ("ses_child", TERM)])
        con.commit()
        con.close()
        recs = {r["session_id"]: r for r in hss.adapter_opencode(ctx_for(self.tmp, harness="opencode"))}
        self.assertEqual(recs["ses_parent"]["resume_cmd"], "opencode -s ses_parent")
        con = sqlite3.connect(dbp)
        con.execute("INSERT INTO session VALUES ('ses_q', '/work/oc', 'q', 1, 2, NULL)")
        con.execute("INSERT INTO part VALUES ('ses_q', ?)", (json.dumps({"text": 'say "q-term"'}),))
        con.commit()
        con.close()
        ctx = hss.Ctx(self.tmp, ['"q-term"'], False, None, 1 << 30, time.monotonic() + 30, None, hss.Stat("o"))
        self.assertEqual([r["session_id"] for r in hss.adapter_opencode(ctx)], ["ses_q"])
        c = recs["ses_child"]
        self.assertEqual((c["variant"], c["parent_session"], c["resume_cmd"], c["resume_cwd"]),
                         ("subagent", "ses_parent", None, None))

    def test_grok_registry_does_not_pick_a_pid(self):
        for sid in ("g-one", "g-two"):
            put(os.path.join(self.tmp, ".grok", "sessions", "%2Fwork%2Fg", sid, "summary.json"),
                json.dumps({"info": {"id": sid, "cwd": "/work/g"}, "session_summary": TERM}))
        put(os.path.join(self.tmp, ".grok", "active_sessions.json"), json.dumps(["g-one", "g-two"]))
        procs = [hss.Proc(101, "ttys001", "grok", frozenset({"grok"}), "/elsewhere")]
        ctx = hss.Ctx(self.tmp, [TERM], False, None, 1 << 30, time.monotonic() + 30, procs, hss.Stat("grok"))
        recs = hss.adapter_grok(ctx)
        self.assertEqual(len(recs), 2)
        for r in recs:
            self.assertIsNone(r["_live"])
            self.assertIn("grok-active-registry", r["tags"])

    def test_claude_config_dir_is_honoured_without_home(self):
        cfg = os.path.join(self.tmp, "cfg")
        put(os.path.join(cfg, "projects", "-work-cc", CC_SID + ".jsonl"),
            jl(cc_entry("user", CC_SID, "check %s" % TERM)))
        env = dict(os.environ, HOME=self.tmp, CLAUDE_CONFIG_DIR=cfg)
        p = subprocess.run([sys.executable, SCRIPT, TERM, "--harness", "claude-code", "--no-procs"],
                           capture_output=True, text=True, timeout=60, env=env)
        ids = [json.loads(line)["session_id"] for line in p.stdout.splitlines() if line.strip()]
        self.assertEqual(ids, [CC_SID], p.stderr)


class TestRecords(unittest.TestCase):
    def rec(self, sid: str, parent=None, cmd="omp -r ") -> dict:
        return {"harness": "claude-code", "session_id": sid, "parent_session": parent, "last_ts": "2026-11-01T00:00:00Z",
                "tags": [], "_live": None, "resume_cmd": cmd + sid if cmd else None}

    def test_subagents_of_different_parents_stay_separate(self):
        out = hss.dedupe([self.rec("agent-1", "p1"), self.rec("agent-1", "p2"), self.rec("agent-1", "p1")])
        self.assertEqual(sorted((r["parent_session"], r["tags"]) for r in out), [("p1", ["copies:2"]), ("p2", [])])

    def test_dedupe_keeps_live_link_from_an_older_copy(self):
        new, old = self.rec("s1"), self.rec("s1")
        new["last_ts"], old["last_ts"], old["_live"] = "2026-11-02T00:00:00Z", "2026-11-01T00:00:00Z", {"pid": 7}
        out = hss.dedupe([old, new])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["last_ts"], "2026-11-02T00:00:00Z")  # newest copy wins
        self.assertEqual(out[0]["_live"], {"pid": 7})                 # live link from any copy is kept
        self.assertEqual(out[0]["tags"], ["copies:2"])

    def test_unsafe_session_id_suppresses_resume(self):
        for sid in ("demo; echo injected", "-rf", "$(id)", "a" * 200, "gh" + "p_" + "Ab1" * 8):
            with self.subTest(sid=sid):
                r = self.rec(sid)
                hss.guard_resume(r)
                self.assertIsNone(r["resume_cmd"])
                self.assertIn("resume-suppressed:unsafe-id", r["tags"])
        ok = self.rec(OMP_SID)
        hss.guard_resume(ok)
        self.assertEqual(ok["resume_cmd"], "omp -r " + OMP_SID)

    def test_claude_lifecycle_and_cwd_tolerate_formatting_and_moves(self):
        buf = ('{"type": "user", "cwd": "/work/a", "gitBranch": "one", "message": {"content": "hi"}}\n'
               '{"type": "assistant", "cwd": "/work/b", "gitBranch": "two", "message": {"content": []}}\n').encode()
        self.assertEqual(hss.cc_lifecycle(buf), "complete")
        self.assertEqual(hss.cc_context(buf), ("/work/b", "two"))
        bad = buf + b'{"type": "user", "cwd": "", "message": {"content": "x"}}\n'
        self.assertEqual(hss.cc_context(bad)[0], None)


class TestRedaction(unittest.TestCase):
    def test_known_secret_shapes(self):
        cases = {
            "github-token": "token " + FAKE_GH,
            "aws-key": "id " + "AK" + "IA" + "QWERTYUIOPASDFGH",
            "api-key": "key " + "sk" + "-ant-" + "Zq7" * 8,
            "jwt": "eyJ" + "hbGciOiJI" + "." + "eyJzdWIiOiIx" + "." + "c2lnbmF0dXJl",
            "private-key": "-----" + "BEGIN RSA PRIV" + "ATE KEY-----\nMIIBOg\n-----" + "END RSA PRIV" + "ATE KEY-----",
            "auth-header": "Author" + "ization: Bearer " + "Tk7" * 6,
            "assignment": "DB_PASS" + "WORD=" + "hunter" + "2hunter2",
            "email": "someone" + "@" + "example.org",
        }
        for label, text in cases.items():
            with self.subTest(label=label):
                out = hss.redact(text)
                self.assertIn("[REDACTED:%s]" % label, out)

    def test_url_credentials(self):
        out = hss.redact("https://" + "user:" + "pw" + "Secret1" + "@" + "host.example/x")
        self.assertEqual(out, "https://" + "[REDACTED:credentials]" + "@host.example/x")

    def test_identifiers_survive(self):
        for text in (OMP_SID, "a9218249cdb544f251f1b1db8e89e3a2894e3992", "/work/demo/.wt-fixture-term/sub-dir"):
            with self.subTest(text=text):
                self.assertEqual(hss.redact(text), text)

    def test_window_drops_a_token_cut_at_its_edge(self):
        buf = ("Q" * 700 + " neutral words " + TERM + " tail").encode()
        pos = buf.find(TERM.encode())
        ctx = hss.context_at(buf, pos, len(TERM), TERM, False)
        self.assertEqual(ctx, "neutral words %s tail" % TERM)

    def test_context_is_capped(self):
        buf = ("word " * 200 + TERM + " word" * 200).encode()
        ctx = hss.context_at(buf, buf.find(TERM.encode()), len(TERM), TERM, False)
        self.assertLessEqual(len(ctx), hss.CONTEXT_MAX)
        self.assertIn(TERM, ctx)

    def test_title_is_redacted_and_single_line(self):
        self.assertEqual(hss.plain("deploy\nwith " + FAKE_GH, hss.TITLE_MAX), "deploy with [REDACTED:github-token]")

    def test_token_split_across_text_blocks_leaks_no_prefix(self):
        half = FAKE_GH[:10]
        line = jl({"type": "message", "content": [{"type": "text", "text": "see %s and the key %s" % (TERM, half)},
                                                   {"type": "text", "text": FAKE_GH[10:]}]})
        buf = line.encode()
        ctx = hss.context_at(buf, buf.find(TERM.encode()), len(TERM), TERM, False)
        self.assertNotIn(half, ctx)
        self.assertNotIn("gh" + "p_", ctx)

    def test_json_cookie_and_escaped_password_are_masked(self):
        cookie = "sess" + "ion=Zz9" + "abc; uid=7"
        pw = "hun" + "ter\"2tail" + "Secret"
        line = json.dumps({"headers": {"Cookie": cookie}, "password": pw, "note": TERM}) + "\n"
        buf = line.encode()
        ctx = hss.context_at(buf, buf.find(TERM.encode()), len(TERM), TERM, False)
        self.assertNotIn("Zz9abc", ctx)
        self.assertNotIn("2tail", ctx)
        self.assertNotIn("Secret", ctx)
        self.assertIn(TERM, ctx)


class TestLiveness(unittest.TestCase):
    def rec(self) -> dict:
        return {"harness": "codex", "cwd": "/work/codex", "_live": None}

    def test_cwd_match_is_ambiguous_not_live(self):
        r = self.rec()
        hss.resolve_liveness(r, [hss.Proc(7, "ttys001", "codex", frozenset({"codex"}), cwd="/work/codex")])
        self.assertEqual((r["liveness"], r["live_pids"]), ("cwd-match", [7]))

    def test_no_process_means_not_live(self):
        r = self.rec()
        hss.resolve_liveness(r, [])
        self.assertEqual(r["liveness"], "not-live")

    def test_unknown_without_process_table(self):
        r = self.rec()
        hss.resolve_liveness(r, None)
        self.assertEqual(r["liveness"], "unknown")




class TestFalseNegatives(unittest.TestCase):
    """Parecer C on #632: Unicode/JSON spellings, kiro keys, and 0 results reported as unknown."""
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def ctx(self, terms, ignore_case=False, harness="t"):
        return hss.Ctx(self.tmp, terms, ignore_case, None, 1 << 30, time.monotonic() + 30, None, hss.Stat(harness))

    def test_ignore_case_folds_non_ascii_literal_and_escaped(self):
        c = self.ctx(["CAFÉ"], ignore_case=True)
        for buf in ("say café now".encode("utf-8"), b'{"t":"say caf\\u00e9 now"}', "Café".encode("utf-8")):
            with self.subTest(buf=buf):
                self.assertIsNotNone(hss.scan_buffer(buf, c))

    def test_kiro_cli_key_is_searched(self):
        import sqlite3
        d = os.path.join(self.tmp, "Library", "Application Support", "kiro-cli")
        os.makedirs(d)
        con = sqlite3.connect(os.path.join(d, "data.sqlite3"))
        con.execute("CREATE TABLE conversations_v2 (key TEXT, value TEXT)")
        con.execute("INSERT INTO conversations_v2 VALUES (?, ?)", ("/work/wt-needle", '{"m":"unrelated"}'))
        con.commit(); con.close()
        recs = hss.adapter_kiro_cli(self.ctx(["wt-needle"], harness="kiro-cli"))
        self.assertEqual([r["cwd"] for r in recs], ["/work/wt-needle"])

    def test_zero_results_is_reported_unknown_even_with_no_stats(self):
        env = dict(os.environ, HOME=self.tmp)
        env.pop("CLAUDE_CONFIG_DIR", None)
        p = subprocess.run([sys.executable, SCRIPT, "nothing-matches-this", "--harness", "claude-code",
                            "--no-procs", "--no-stats"], capture_output=True, text=True, timeout=60, env=env)
        self.assertEqual(p.returncode, 1)
        verdicts = [json.loads(l) for l in p.stderr.splitlines() if l.startswith('{"stat": "verdict"') or '"verdict"' in l]
        self.assertEqual([v["result"] for v in verdicts], ["unknown"], p.stderr)

    def test_kiro_cli_ignore_case_non_ascii_upper_in_store(self):
        import sqlite3
        d = os.path.join(self.tmp, "Library", "Application Support", "kiro-cli")
        os.makedirs(d, exist_ok=True)
        con = sqlite3.connect(os.path.join(d, "data.sqlite3"))
        con.execute("CREATE TABLE conversations_v2 (key TEXT, value TEXT)")
        con.execute("INSERT INTO conversations_v2 VALUES (?, ?)", ("/w/a", '{"m":"visit CAFÉ now"}'))
        con.execute("INSERT INTO conversations_v2 VALUES (?, ?)", ("/w/b", '{"m":"visit Café now"}'))
        con.commit(); con.close()
        recs = hss.adapter_kiro_cli(self.ctx(["café"], ignore_case=True, harness="kiro-cli"))
        self.assertEqual(sorted(r["cwd"] for r in recs), ["/w/a", "/w/b"])


class TestReviewRound3(unittest.TestCase):
    """Regressions for the third bot-review round on PR #632."""

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="hss-r3-")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def ctx(self, harness="t", procs=None, since=None, timeout=30.0, terms=None):
        return hss.Ctx(self.tmp, terms or [TERM], False, since, 1 << 30, time.monotonic() + timeout, procs,
                       hss.Stat(harness))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "needs FIFOs")
    def test_fifo_named_like_a_sqlite_store_never_blocks(self):
        fifo = os.path.join(self.tmp, "state_5.sqlite")
        os.mkfifo(fifo)
        ctx = self.ctx("codex")
        t0 = time.monotonic()
        self.assertIsNone(hss.sqlite_ro(fifo, ctx))
        self.assertFalse(hss._wal_mode(fifo))
        self.assertLess(time.monotonic() - t0, 2)
        self.assertEqual(ctx.stat.skipped_unreadable, 1)  # a coverage gap, not a hang

    def test_reused_pid_of_an_unrelated_process_is_not_live(self):
        procs = [hss.Proc(31337, "ttys001", "/usr/bin/vim notes.txt", frozenset({"vim"})),
                 hss.Proc(4242, "ttys002", "claude --resume", frozenset({"claude"}))]
        proj = os.path.join(self.tmp, ".claude")
        sid = "0bbb0002-0000-4000-8000-0000000000aa"
        put(os.path.join(proj, "projects", "-w", sid + ".jsonl"),
            jl(cc_entry("user", sid, "ask %s" % TERM), cc_entry("assistant", sid, [{"type": "text", "text": "ok"}])))
        put(os.path.join(proj, "sessions", "31337.json"), json.dumps({"pid": 31337, "sessionId": sid}))
        ctx = self.ctx("claude-code", procs)
        rec = hss.adapter_claude_code(ctx)[0]
        self.assertNotIn("_live", {k for k, v in rec.items() if v})  # PID 31337 is vim, not claude
        self.assertTrue(ctx.alive(4242))
        self.assertFalse(ctx.alive(31337))
        put(os.path.join(proj, "sessions", "4242.json"), json.dumps({"pid": 4242, "sessionId": sid}))
        rec = hss.adapter_claude_code(self.ctx("claude-code", procs))[0]
        self.assertEqual(rec["_live"][0], 4242)

    def test_large_buffer_is_scanned_in_chunks_and_honours_the_deadline(self):
        old = hss.SCAN_CHUNK
        hss.SCAN_CHUNK = 1024
        try:
            body = (b"x" * 1000 + b"\n") * 40
            edge = TERM.encode()
            # one match straddling a chunk boundary counts once, plus one in the last chunk
            buf = body[:1020] + edge + body[1020 + len(edge):] + edge
            hit = hss.scan_buffer(buf, self.ctx())
            self.assertEqual(hit.counts[TERM], 2)
            ctx = self.ctx(timeout=0)
            ctx.deadline = time.monotonic() - 1  # already expired
            self.assertIsNone(hss.scan_buffer(b"x" * 5000 + edge, ctx))
            self.assertTrue(ctx.stat.timed_out)  # a partial scan is flagged, not reported as clean
        finally:
            hss.SCAN_CHUNK = old

    def test_timed_out_scan_is_not_counted_as_scanned(self):
        old = hss.SCAN_CHUNK
        hss.SCAN_CHUNK = 1024
        try:
            path = put(os.path.join(self.tmp, "big.jsonl"), "y" * 5000 + TERM + "\n")
            ctx = self.ctx()
            ctx.deadline = time.monotonic() - 1
            self.assertEqual(hss.scan_path(path, ctx)[0], "timeout")
        finally:
            hss.SCAN_CHUNK = old

    def test_since_keeps_a_multi_file_session_with_a_recent_metadata_file(self):
        base = os.path.join(self.tmp, ".kiro", "sessions", "h1", "sess_a")
        msgs = put(os.path.join(base, "messages.jsonl"), jl({"m": "talk about %s" % TERM}))
        put(os.path.join(base, "session.json"), json.dumps(
            {"status": "idle", "workspacePaths": ["/w"], "lastModifiedAt": "2099-01-01T00:00:00Z"}))
        os.utime(msgs, (1, 1))  # the transcript is ancient, the session was touched recently
        recs = hss.adapter_kiro(self.ctx("kiro", since=time.time() - 86400))
        self.assertEqual([r["session_id"] for r in recs], ["sess_a"])
        # and a session whose files AND metadata are all old is still cut by --since
        for f in os.listdir(base):
            os.utime(os.path.join(base, f), (1, 1))
        put(os.path.join(base, "session.json"), json.dumps({"status": "idle", "lastModifiedAt": "2001-01-01T00:00:00Z"}))
        os.utime(os.path.join(base, "session.json"), (1, 1))
        self.assertEqual(hss.adapter_kiro(self.ctx("kiro", since=time.time() - 86400)), [])

    def test_vscode_workspace_folder_is_searched(self):
        ws = os.path.join(self.tmp, "Library", "Application Support", "Code", "User", "workspaceStorage", "abc")
        put(os.path.join(ws, "workspace.json"), json.dumps({"folder": "file:///work/.%s/proj" % TERM}))
        put(os.path.join(ws, "chatSessions", "s1.json"), json.dumps(
            {"sessionId": "s1", "requests": [{"message": "no mention of the folder here"}]}))
        recs = hss.adapter_vscode(self.ctx("vscode"))
        self.assertEqual([(r["session_id"], r["cwd"]) for r in recs], [("s1", "/work/.%s/proj" % TERM)])

    def test_claude_subagent_lifecycle_counts_its_own_sidechain(self):
        sub = jl(cc_entry("user", "s", "do it", isSidechain=True),
                 cc_entry("assistant", "s", [{"type": "text", "text": "done"}], isSidechain=True))
        self.assertEqual(hss.cc_lifecycle(sub.encode(), subagent=True), "complete")
        self.assertEqual(hss.cc_lifecycle(sub.encode()), "unknown")  # in a main transcript they stay ignored
        path = put(os.path.join(self.tmp, "p", "S", "subagents", "agent-1.jsonl"), sub)
        self.assertEqual(hss.meta_claude(sub.encode(), path, None)["lifecycle"], "complete")

    def test_codex_index_only_hit_has_no_resume_command(self):
        sid = "0ccc0003-0000-7000-8000-0000000000d1"
        base = os.path.join(self.tmp, ".codex")
        os.makedirs(os.path.join(base, "sessions"))
        con = sqlite3.connect(os.path.join(base, "state_5.sqlite"))
        con.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, title TEXT, cwd TEXT, git_branch TEXT, "
                    "archived INTEGER, created_at INTEGER, updated_at INTEGER)")
        con.execute("INSERT INTO threads VALUES (?, ?, ?, ?, 0, 1793606400, ?)",
                    (sid, "title %s" % TERM, "/work/codex", "main", int(time.time())))
        con.commit()
        con.close()
        r = hss.adapter_codex(self.ctx("codex"))[0]  # no rollout file: child or not cannot be told
        self.assertEqual((r["session_id"], r["resume_cmd"], r["resume_cwd"]), (sid, None, None))
        self.assertIn("resume-suppressed:session-type-unknown", r["tags"])

    def test_redactor_covers_a_spaced_password_in_escaped_quotes(self):
        word = "pass" + "word"
        secret = "my sec" + "ret phrase"
        line = json.dumps({"text": "%s: \"%s\" and more" % (word, secret)})
        out = hss.redact(line)
        self.assertNotIn("secret", out)
        self.assertNotIn("phrase", out)
        self.assertIn("[REDACTED:assignment]", out)
        self.assertIn("and more", out)

    def test_undecodable_process_listing_does_not_crash(self):
        class R:
            stdout = b"  77 ttys001 codex --name caf\xe9 \xff\n"
        orig = hss.subprocess.run
        hss.subprocess.run = lambda *a, **k: R()
        try:
            procs = hss.process_table()
        finally:
            hss.subprocess.run = orig
        self.assertEqual([(p.pid, "codex" in p.names) for p in procs], [(77, True)])


class TestReviewRound4(unittest.TestCase):
    """Regressions for the fourth bot-review round on PR #632."""

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="hss-r4-")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_nested_escaped_quote_does_not_end_a_redacted_value(self):
        word = "pass" + "word"
        text = '%s %s: "my \\"sec\\" tail' % (TERM, word) + 'phrase" and more'
        line = json.dumps({"text": text})  # the raw JSON line holds \\\" for the nested quote
        self.assertNotIn("tailphrase", hss.redact(line))
        buf = line.encode()
        ctx = hss.context_at(buf, buf.find(TERM.encode()), len(TERM), TERM, False)
        self.assertNotIn("tailphrase", ctx)
        self.assertIn("and more", ctx)

    def test_clipped_escaped_value_redacts_without_backtracking(self):
        word = "pass" + "word"
        # a raw JSON line whose escaped-quoted value lost its closing quote (a clipped match window)
        line = '{"text": "%s: \\"' % word + "ab\\\\n" * 24 + "Tail" + "Secret"
        t0 = time.monotonic()
        out = hss.redact(line)
        self.assertLess(time.monotonic() - t0, 1.0)  # the overlapping escape branches took ~6 s here
        self.assertNotIn("TailSecret", out)

    def test_since_keeps_a_session_whose_transcript_is_newer_than_its_metadata(self):
        base = os.path.join(self.tmp, ".kiro", "sessions", "h1", "sess_b")
        put(os.path.join(base, "messages.jsonl"), jl({"m": "talk about %s" % TERM}))
        meta = put(os.path.join(base, "session.json"), json.dumps(
            {"status": "idle", "workspacePaths": ["/w"], "lastModifiedAt": "2001-01-01T00:00:00Z"}))
        os.utime(meta, (1, 1))  # stale metadata, transcript just written
        p = subprocess.run([sys.executable, SCRIPT, TERM, "--harness", "kiro", "--since", "1d",
                            "--home", self.tmp, "--no-procs"], capture_output=True, text=True, timeout=120)
        recs = [json.loads(x) for x in p.stdout.splitlines() if x.strip()]
        self.assertEqual([r["session_id"] for r in recs], ["sess_b"], p.stderr)


if __name__ == "__main__":
    unittest.main()
