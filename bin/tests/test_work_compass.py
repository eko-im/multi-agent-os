#!/usr/bin/env python3
"""
test_work_compass.py — stdlib-only tests for the work-compass aggregator.

Covers (per DoD): aggregator normalization · detector heuristics · renderer
determinism · router command-generation · read-only / no-clobber safety.

Run: python3 bin/tests/test_work_compass.py
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import re
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

# import the sibling module under test
_HERE = Path(__file__).resolve().parent
_MOD = _HERE.parent / "work-compass-aggregate.py"
_spec = importlib.util.spec_from_file_location("wc", _MOD)
wc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wc)

PASS = 0
FAIL = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {detail}")


def _old(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def _new() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── 1. aggregator normalization ───────────────────────────────────────────────
def test_item_normalization():
    it = wc.item("session:abc", "session", "do the thing", last_ts=_new(),
                 refs={"branch": "feat/x"})
    check("item: id namespaced", it["id"] == "session:abc")
    check("item: domain set", it["domain"] == "session")
    check("item: flags empty list by default", it["flags"] == [])
    check("item: refs preserved", it["refs"]["branch"] == "feat/x")
    check("item: default status unknown", it["status"] == "unknown")


def test_build_graph_deterministic():
    items = [
        wc.item("branch:z", "branch", "z", refs={"name": "z"}),
        wc.item("branch:a", "branch", "a", refs={"name": "a"}),
        wc.item("session:m", "session", "m"),
    ]
    g1 = wc.build_graph([dict(i) for i in items], "current", None, [])
    g2 = wc.build_graph([dict(i) for i in items], "current", None, [])
    check("graph: deterministic items order",
          [i["id"] for i in g1["items"]] == [i["id"] for i in g2["items"]],
          str([i["id"] for i in g1["items"]]))
    check("graph: branches sorted a<z",
          [i["id"] for i in g1["by_domain"]["branch"]] == ["branch:a", "branch:z"])
    check("graph: domains_present counted", g1["meta"]["domains_present"] == 2)


# ── 2. detector heuristics ────────────────────────────────────────────────────
def test_detector():
    items = [
        wc.item("branch:feat/x", "branch", "feat/x", refs={"name": "feat/x"}),     # no PR
        wc.item("branch:main", "branch", "main", refs={"name": "main"}),           # excluded
        wc.item("pr:o/r#5", "process", "fix stuff", refs={"branch": "feat/y", "number": 5}),  # no ticket
        wc.item("jira:VKS-1", "ticket", "a ticket", refs={"key": "VKS-1"}),        # no session
        wc.item("worktree:/p", "worktree", "p", refs={"branch": ""}),              # no branch
        wc.item("session:s1", "session", "old work", last_ts=_old(30),
                refs={"branch": "gone-branch"}),                                    # orphan + stale
    ]
    wc.detect(items, stale_days=7)
    by = {i["id"]: i for i in items}
    check("H1 branch-no-PR", "branch-no-PR" in by["branch:feat/x"]["flags"])
    check("H1 main excluded", "branch-no-PR" not in by["branch:main"]["flags"])
    check("H2 PR-no-ticket", "PR-no-ticket" in by["pr:o/r#5"]["flags"])
    check("H3 ticket-no-session", "ticket-no-session" in by["jira:VKS-1"]["flags"])
    check("H5 worktree-no-branch", "worktree-no-branch" in by["worktree:/p"]["flags"])
    check("H6 session-orphan", "session-orphan" in by["session:s1"]["flags"])
    check("H4 >Nd-no-update", any(">7d" in f for f in by["session:s1"]["flags"]))
    check("H4 sets stale-ish status", by["session:s1"]["status"] in ("stale", "orphan"))
    lin_items, _ = wc.collect_linear(fetch=lambda q, k: {"data": {"viewer": {"assignedIssues": {"nodes": [
        {"identifier": "ABC-123", "title": "open", "url": "https://x/ABC-123", "updatedAt": _new(),
         "state": {"name": "Todo", "type": "unstarted"}}]}}}}, api_key="k")
    green_old = wc.item("ci:o/r:CI", "process", "CI — success", status="ok", last_ts=_old(60))
    red_old = wc.item("ci:o/r:Lint", "process", "Lint — failure", status="fail", last_ts=_old(60))
    wc.detect(lin_items + [green_old, red_old], stale_days=7)
    check("H3 linear: refs.key carries the issue identifier",
          lin_items[0]["refs"].get("key") == "ABC-123", repr(lin_items[0]["refs"]))
    check("H3 linear: an open Linear issue without a session gets ticket-no-session (like jira)",
          "ticket-no-session" in lin_items[0]["flags"], repr(lin_items[0]["flags"]))
    check("H4 ci: an old GREEN latest run stays ok and is not pending",
          green_old["status"] == "ok" and not green_old["flags"] and wc._is_pending(green_old) is False,
          repr((green_old["status"], green_old["flags"])))
    check("H4 ci: an old RED run is still flagged by age and stays pending",
          any(">7d" in f for f in red_old["flags"]) and wc._is_pending(red_old) is True)
    off = [wc.item("linear:ABC-7", "ticket", "l", refs={"key": "ABC-7"}),
           wc.item("jira:VKS-7", "ticket", "j", refs={"key": "VKS-7"})]
    wc.detect(off, stale_days=7, session_inventory=False)
    check("H3: sessions disabled/failed → no ticket-no-session (absence is not evidence)",
          not any("ticket-no-session" in i["flags"] for i in off), repr([i["flags"] for i in off]))
    ran = []
    orig_agg, orig_detect = wc.aggregate, wc.detect
    try:
        wc.aggregate = lambda a: ([wc.item("linear:ABC-8", "ticket", "l", refs={"key": "ABC-8"})], [])
        wc.detect = lambda items, sd, session_inventory=True: ran.append(session_inventory)
        with contextlib.redirect_stdout(io.StringIO()):
            wc.main(["--json", "--no-sessions"])
        wc.aggregate = lambda a: ([], ["sessions: inventory failed (x)"])
        with contextlib.redirect_stdout(io.StringIO()):
            wc.main(["--json"])
    finally:
        wc.aggregate, wc.detect = orig_agg, orig_detect
    check("H3: main passes session_inventory=False for --no-sessions and a failed inventory",
          ran == [False, False], repr(ran))


def test_detector_no_false_positive_on_fresh_linked():
    items = [
        wc.item("branch:feat/live", "branch", "feat/live", refs={"name": "feat/live"}),
        wc.item("pr:o/r#9", "process", "VKS-2 fix", last_ts=_new(),
                refs={"branch": "feat/live", "number": 9}),  # title has ticket → no PR-no-ticket
        wc.item("session:s2", "session", "active", last_ts=_new(),
                refs={"branch": "feat/live", "tickets": ["VKS-2"]}),
    ]
    wc.detect(items, stale_days=7)
    by = {i["id"]: i for i in items}
    check("no false branch-no-PR (PR on branch)", "branch-no-PR" not in by["branch:feat/live"]["flags"])
    check("no false PR-no-ticket (title has VKS)", "PR-no-ticket" not in by["pr:o/r#9"]["flags"])
    check("no false session-orphan (branch exists)", "session-orphan" not in by["session:s2"]["flags"])


# ── 3. renderer determinism ───────────────────────────────────────────────────
def test_renderer_determinism():
    items = [
        wc.item("branch:b", "branch", "b", refs={"name": "b"}),
        wc.item("session:a", "session", "a"),
    ]
    g = wc.build_graph([dict(i) for i in items], "current", None, [])
    r1 = wc.render_ascii(g)
    r2 = wc.render_ascii(g)
    check("render ascii deterministic", r1 == r2)
    check("render ascii has header", "work-compass" in r1)
    m1 = wc.render_mermaid(g)
    check("render mermaid deterministic", m1 == wc.render_mermaid(g))
    check("render mermaid is flowchart", m1.startswith("flowchart TD"))
    # ascii-only fallback has no emoji
    r3 = wc.render_ascii(g, ascii_only=True)
    check("ascii-only has no emoji glyph", "🟢" not in r3 and "[" in r3)


# ── 4. router command-generation (read-only) ──────────────────────────────────
def test_router():
    n_branch = wc.item("branch:feat/x", "branch", "feat/x", refs={"name": "feat/x"})
    n_branch["flags"] = ["branch-no-PR"]
    r = wc.route(n_branch, action=None)
    check("router: suggests preflight for branch-no-PR", r["tool"] == "preflight")
    check("router: command non-empty", bool(r["suggested_command"]))
    check("router: execute=False (read-only contract)", r["execute"] is False)

    n_sess = wc.item("session:s1", "session", "x")
    n_sess["flags"] = ["session-orphan"]
    r2 = wc.route(n_sess, action="delete")
    check("router: destructive action flagged as warning",
          "DESTRUCTIVE" in r2["warning"])
    check("router: never sets execute true even for delete", r2.get("execute") is False)

    n_plain = wc.item("graph-node:misc", "graph-node", "misc")
    r3 = wc.route(n_plain, action=None)
    check("router: no-match returns suggestion None", r3.get("suggestion", "x") is None
          or r3.get("suggested_command") is None)


# ── 5. read-only / no-clobber safety ──────────────────────────────────────────
def test_read_only_safety():
    src = _MOD.read_text(encoding="utf-8")
    # the module must never invoke a known mutating verb autonomously
    banned = ["gh pr merge", "gh pr close", "git push", "git commit", "rm -rf",
              'subprocess.run(["gh", "pr", "merge"', "shutil.rmtree"]
    found = [b for b in banned if b in src]
    check("no mutating commands in source", not found, f"found: {found}")
    # router contract: execute is always False
    check("ROUTES contract: every route templates a command",
          all(isinstance(v[1], str) and v[1] for v in wc.ROUTES.values()))


# ── compass scope ─────────────────────────────────────────────────────────────
def test_scope_validation(capsys=None):
    items = [wc.item("branch:a", "branch", "a", refs={"name": "a"})]
    out = wc.apply_scope([dict(i) for i in items], "bogus", "branch:a")
    check("scope: invalid verb falls back (returns items)", len(out) == 1)
    sideways = wc.apply_scope(
        [wc.item("branch:a", "branch", "a", refs={"name": "a"}),
         wc.item("session:s", "session", "s")],
        "sideways", "branch:a")
    check("scope: sideways keeps same-domain only",
          all(i["domain"] == "branch" for i in sideways))
    lin = [wc.item("linear:ABC-123", "ticket", "a", refs={"key": "ABC-123", "url": "https://x/ABC-123"}),
           wc.item("linear:ABC-1234", "ticket", "b", refs={"key": "ABC-1234", "url": "https://x/ABC-1234"}),
           wc.item("session:s9", "session", "s", refs={"tickets": ["ABC-1234"], "branch": ""})]
    down = [i["id"] for i in wc.apply_scope(lin, "down", "linear:ABC-1234")]
    check("scope down: an unrelated Linear issue (key is a substring) is not a child",
          "linear:ABC-123" not in down, repr(down))
    check("scope down: an exact reference still links (session citing ABC-1234)",
          "session:s9" in down, repr(down))
    check("scope down: empty branch values do not link everything",
          "linear:ABC-123" not in [i["id"] for i in wc.apply_scope(lin, "down", "session:s9")])
    br = [wc.item("branch:feat/ABC-12-x", "branch", "feat/ABC-12-x", refs={"name": "feat/ABC-12-x"}),
          wc.item("session:A", "session", "a", refs={"branch": "feat/ABC-12-x", "tickets": []}),
          wc.item("session:B", "session", "b", refs={"branch": "other", "tickets": ["ABC-12"]}),
          wc.item("branch:ABC-12", "branch", "ABC-12", refs={"name": "ABC-12"}),
          wc.item("linear:ABC-12", "ticket", "t", refs={"key": "ABC-12"})]
    sessions = lambda anchor: sorted(i["id"] for i in wc.apply_scope(br, "down", anchor)
                                     if i["domain"] == "session")
    check("scope down (branch anchor): only the session ON the anchor branch is a child",
          sessions("branch:feat/ABC-12-x") == ["session:A"], repr(sessions("branch:feat/ABC-12-x")))
    check("scope down (branch named like a ticket): a session citing ABC-12 on another branch stays out",
          sessions("branch:ABC-12") == [], repr(sessions("branch:ABC-12")))
    check("scope down (ticket anchor): the session citing the ticket still links",
          "session:B" in sessions("linear:ABC-12"), repr(sessions("linear:ABC-12")))


# ── 6. extended blind-spot scanners (v1.1.0) ──────────────────────────────────
def test_collect_plans():
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        (base / "old-plan.md").write_text("# Old Plan\n\n- [ ] step one\n- [x] done\n",
                                          encoding="utf-8")
        (base / "new-plan.md").write_text("# Fresh Plan\n\n- [ ] a\n", encoding="utf-8")
        old = time.time() - 30 * 86400
        os.utime(base / "old-plan.md", (old, old))
        items, diag = wc.collect_plans(plans_dir=td)
        by = {i["id"]: i for i in items}
        check("plans: both collected", len(items) == 2)
        check("plans: domain graph-node", all(i["domain"] == "graph-node" for i in items))
        check("plans: title parsed", by["plan:old-plan.md"]["title"] == "Old Plan")
        check("plans: open next-steps counted",
              by["plan:old-plan.md"]["refs"]["open_next_steps"] == 1)
        wc.detect(items, stale_days=7)
        by = {i["id"]: i for i in items}
        check("plans: stale + open steps → plan-orphan",
              "plan-orphan" in by["plan:old-plan.md"]["flags"])
        check("plans: fresh → no flag", not by["plan:new-plan.md"]["flags"])
    # absent dir degrades, never raises
    _, d = wc.collect_plans(plans_dir="/nonexistent-plans-xyz")
    check("plans: absent dir → diag not raise", isinstance(d, str))


def test_collect_bg_jobs():
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        j1 = base / "job-running"; j1.mkdir()
        (j1 / "state.json").write_text('{"status": "running"}', encoding="utf-8")
        (j1 / "timeline.jsonl").write_text('{"t": 1}\n', encoding="utf-8")
        old = time.time() - 30 * 86400
        os.utime(j1 / "timeline.jsonl", (old, old))
        j2 = base / "job-done"; j2.mkdir()
        (j2 / "state.json").write_text('{"status": "completed"}', encoding="utf-8")
        items, diag = wc.collect_bg_jobs(jobs_dir=td)
        by = {i["id"]: i for i in items}
        check("jobs: both collected", len(items) == 2)
        check("jobs: domain process", all(i["domain"] == "process" for i in items))
        check("jobs: status parsed", by["job:job-running"]["refs"]["job_status"] == "running")
        wc.detect(items, stale_days=7)
        by = {i["id"]: i for i in items}
        check("jobs: running + stale → job-orphan",
              "job-orphan" in by["job:job-running"]["flags"])
        check("jobs: fresh completed → no stale flag",
              not any(f.startswith("job-") for f in by["job:job-done"]["flags"]))
        # newer runners write the lifecycle under "state"; an old finished-ok job
        # is a resolved signal (no >Nd-no-update), an old blocked one is still flagged
        j3 = base / "job-state-done"; j3.mkdir()
        (j3 / "state.json").write_text('{"state": "done"}', encoding="utf-8")
        j4 = base / "job-state-blocked"; j4.mkdir()
        (j4 / "state.json").write_text('{"state": "blocked"}', encoding="utf-8")
        for j in (j3, j4):
            os.utime(j, (old, old))
        items, _ = wc.collect_bg_jobs(jobs_dir=td)
        wc.detect(items, stale_days=7)
        by = {i["id"]: i for i in items}
        check("jobs: 'state' key read when 'status' is absent",
              by["job:job-state-done"]["refs"]["job_status"] == "done"
              and by["job:job-state-blocked"]["refs"]["job_status"] == "blocked")
        check("jobs: old finished-ok job → no >Nd-no-update, not pending",
              not by["job:job-state-done"]["flags"]
              and wc._is_pending(by["job:job-state-done"]) is False,
              repr(by["job:job-state-done"]["flags"]))
        check("jobs: old blocked job still flagged by age",
              any(">7d" in f for f in by["job:job-state-blocked"]["flags"]))


def test_collect_stashes():
    orig_run, orig_have = wc.run, wc.have
    wc.have = lambda c: True
    wc.run = lambda argv, timeout=30: (
        0,
        "stash@{0}|%s|WIP on feat/x\nstash@{1}|%s|WIP on main\n" % (_old(30), _new()),
        "",
    )
    try:
        items, diag = wc.collect_stashes("/x")
        check("stashes: two collected", len(items) == 2)
        check("stashes: domain graph-node", all(i["domain"] == "graph-node" for i in items))
        wc.detect(items, stale_days=7)
        by = {i["id"]: i for i in items}
        check("stashes: old → stash-forgotten", "stash-forgotten" in by["stash:stash@{0}"]["flags"])
        check("stashes: fresh → not forgotten",
              "stash-forgotten" not in by["stash:stash@{1}"]["flags"])
    finally:
        wc.run, wc.have = orig_run, orig_have


def test_tree_state_and_wip():
    orig_run = wc.run

    def fake_dirty(argv, timeout=30):
        if "symbolic-ref" in argv:
            return (0, "", "")                                  # attached HEAD
        if "status" in argv:
            return (0, " M tracked.py\n?? untracked.txt\n", "")  # tracked change → DIRTY
        return (1, "", "")

    def fake_clean(argv, timeout=30):
        if "symbolic-ref" in argv:
            return (0, "", "")
        if "status" in argv:
            return (0, "?? only-untracked.txt\n", "")            # untracked-only → CLEAN
        return (1, "", "")

    try:
        wc.run = fake_dirty
        check("tree_state: tracked change → DIRTY", wc._tree_state("/x") == "DIRTY")
        wc.run = fake_clean
        check("tree_state: untracked-only → CLEAN", wc._tree_state("/x") == "CLEAN")
    finally:
        wc.run = orig_run
    # H7 in detect()
    wt = wc.item("worktree:/w", "worktree", "w",
                 refs={"branch": "feat/x", "path": "/w", "wip_state": "DIRTY"})
    wt_clean = wc.item("worktree:/c", "worktree", "c",
                       refs={"branch": "feat/y", "path": "/c", "wip_state": "CLEAN"})
    wc.detect([wt, wt_clean], stale_days=7)
    check("H7 worktree-dirty-wip flagged", "worktree-dirty-wip" in wt["flags"])
    check("H7 no false positive on CLEAN", "worktree-dirty-wip" not in wt_clean["flags"])


def test_collect_codex():
    with tempfile.TemporaryDirectory() as td:
        idx = Path(td) / "session_index.jsonl"
        idx.write_text(
            '{"id": "abc", "thread_name": "refactor auth", "updated_at": "%s"}\n'
            '{"id": "def", "thread_name": "old thing", "updated_at": "%s"}\n'
            '\n'
            'not-json-line\n' % (_new(), _old(30)),
            encoding="utf-8")
        items, diag = wc.collect_codex_sessions(index_path=str(idx))
        by = {i["id"]: i for i in items}
        check("codex: valid rows only (2)", len(items) == 2)
        check("codex: domain session", all(i["domain"] == "session" for i in items))
        check("codex: id namespaced", "codex-session:abc" in by)
        check("codex: vendor tagged", by["codex-session:abc"]["refs"]["vendor"] == "codex")
        wc.detect(items, stale_days=7)
        by = {i["id"]: i for i in items}
        check("codex: old session → H4 stale", any(">7d" in f for f in by["codex-session:def"]["flags"]))
        check("codex: fresh → no false orphan",
              "session-orphan" not in by["codex-session:abc"]["flags"])
    _, d = wc.collect_codex_sessions(index_path="/nonexistent-codex-xyz.jsonl")
    check("codex: absent index → diag not raise", isinstance(d, str))


def test_codex_dedup_and_automation():
    """The index repeats ids (newest updated_at wins) and a thread another agent
    dispatched is inventoried as automated without the >Nd-no-update flag."""
    import sqlite3
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        ids = {k: f"0000000{n}-0000-0000-0000-00000000000{n}" for n, k in enumerate(
            ["dup", "auto_db", "user_db", "auto_rollout", "nometa"], start=1)}
        idx = root / "session_index.jsonl"
        idx.write_text("".join(
            '{"id": "%s", "thread_name": "%s", "updated_at": "%s"}\n' % row for row in [
                (ids["dup"], "first name", _old(40)),
                (ids["dup"], "renamed", _old(20)),
                (ids["auto_db"], "dispatched task", _old(30)),
                (ids["user_db"], "operator thread", _old(30)),
                (ids["auto_rollout"], "crew worker", _old(30)),
                (ids["nometa"], "no metadata", _old(30)),
            ]), encoding="utf-8")
        con = sqlite3.connect(root / "state_5.sqlite")
        con.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, originator TEXT, thread_source TEXT)")
        con.executemany("INSERT INTO threads VALUES (?, ?, ?)", [
            (ids["auto_db"], "Claude Code", None),
            (ids["user_db"], "codex-tui", "user"),
            (ids["dup"], "Codex Desktop", "subagent"),
        ])
        con.commit(); con.close()
        day = root / "sessions" / "2026" / "01" / "01"; day.mkdir(parents=True)
        (day / f"rollout-2026-01-01T00-00-00-{ids['auto_rollout']}.jsonl").write_text(
            '{"type": "session_meta", "payload": {"originator": "kirocrew", "thread_source": null}}\n',
            encoding="utf-8")
        items, _ = wc.collect_codex_sessions(index_path=str(idx))
        by = {i["id"].split(":", 1)[1]: i for i in items}
        check("codex: duplicated id collapses to one item", len(items) == 5, repr(len(items)))
        check("codex: duplicate keeps the newest updated_at row",
              by[ids["dup"]]["title"] == "renamed")
        check("codex: state DB marks a non-Codex originator as automated",
              by[ids["auto_db"]]["refs"].get("automated") is True)
        check("codex: thread_source=user is operator work (automated False)",
              by[ids["user_db"]]["refs"].get("automated") is False)
        check("codex: rollout session_meta fills ids missing from the state DB",
              by[ids["auto_rollout"]]["refs"].get("automated") is True
              and by[ids["auto_rollout"]]["refs"].get("originator") == "kirocrew")
        check("codex: no metadata → automated unknown (key absent)",
              "automated" not in by[ids["nometa"]]["refs"])
        wc.detect(items, stale_days=7)
        stale = {k for k, i in by.items() if any(">7d" in f for f in i["flags"])}
        check("codex: old automated threads get no >Nd-no-update and are not pending",
              ids["auto_db"] not in stale and ids["auto_rollout"] not in stale and ids["dup"] not in stale
              and not wc._is_pending(by[ids["auto_db"]]), repr(stale))
        check("codex: old operator / unknown threads are still flagged",
              {ids["user_db"], ids["nometa"]} <= stale, repr(stale))


def test_codex_collector_hardening():
    """Rollout subagent marker, read-only WAL store, corrupt .zst, mixed-offset timestamps
    and a rollout link into the sovereign tree."""
    import sqlite3
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        sid = {k: f"1000000{n}-0000-0000-0000-00000000000{n}" for n, k in enumerate(
            ["child", "corrupt", "tz", "linked"], start=1)}
        idx = root / "session_index.jsonl"
        idx.write_text("".join('{"id": "%s", "thread_name": "%s", "updated_at": "%s"}\n' % r for r in [
            (sid["child"], "child", _old(30)),
            (sid["corrupt"], "corrupt", _old(30)),
            (sid["tz"], "later instant", "2026-10-01T10:00:00-05:00"),  # 15:00Z
            (sid["tz"], "earlier instant", "2026-10-01T12:00:00Z"),     # sorts higher as text
            (sid["linked"], "linked", _old(30)),
        ]), encoding="utf-8")
        db = root / "state_5.sqlite"
        con = sqlite3.connect(db)
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, originator TEXT, thread_source TEXT)")
        con.commit()
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        con.close()
        for side in ("-wal", "-shm"):  # some builds persist sidecars on close: start without them
            p = Path(f"{db}{side}")
            if p.exists():
                p.unlink()
        day = root / "sessions" / "2026" / "01" / "01"; day.mkdir(parents=True)
        (day / f"rollout-x-{sid['child']}.jsonl").write_text(
            '{"type": "session_meta", "payload": {"originator": "codex-tui", '
            '"source": {"subagent": {"parent_thread_id": "p"}}}}\n', encoding="utf-8")
        (day / f"rollout-x-{sid['corrupt']}.jsonl.zst").write_bytes(b"\x28\xb5\x2f\xfdnot-a-frame")
        sovereign = root / "sovereign"; sovereign.mkdir()
        target = sovereign / "rollout.jsonl"
        target.write_text('{"payload": {"originator": "kirocrew"}}\n', encoding="utf-8")
        os.symlink(target, day / f"rollout-x-{sid['linked']}.jsonl")
        saved = wc.OPENCLAW_ROOT
        wc.OPENCLAW_ROOT = os.path.realpath(str(sovereign))
        try:
            items, diag = wc.collect_codex_sessions(index_path=str(idx))
        finally:
            wc.OPENCLAW_ROOT = saved
        by = {i["id"].split(":", 1)[1]: i for i in items}
        check("codex: rollout payload.source.subagent marks a child thread automated",
              by[sid["child"]]["refs"].get("automated") is True
              and by[sid["child"]]["refs"].get("thread_source") == "subagent",
              repr(by[sid["child"]]["refs"]))
        check("codex: WAL state DB read leaves no -wal/-shm sidecars",
              not (root / "state_5.sqlite-wal").exists() and not (root / "state_5.sqlite-shm").exists())
        check("codex: corrupt .zst rollout degrades to unknown, collector still returns",
              diag is None and "automated" not in by[sid["corrupt"]]["refs"])
        check("codex: dedup compares instants, not timestamp text",
              by[sid["tz"]]["title"] == "later instant", by[sid["tz"]]["title"])
        check("codex: rollout link into the sovereign tree is not read",
              "automated" not in by[sid["linked"]]["refs"], repr(by[sid["linked"]]["refs"]))


# ── 7. guardrails: openclaw exclusion + registry + new-domain determinism ──────
def test_openclaw_exclusion():
    inside = str(wc.HOME / "openclaw" / "agents" / "main" / "SOUL.md")
    plans = str(wc.HOME / ".claude" / "plans" / "x.md")
    check("openclaw: path inside sovereign tree excluded", wc._is_openclaw(inside) is True)
    check("openclaw: root itself excluded", wc._is_openclaw(str(wc.HOME / "openclaw")) is True)
    check("openclaw: normal plans path not excluded", wc._is_openclaw(plans) is False)


def test_registry_flags():
    for n in ("stashes", "plans", "jobs", "codex"):
        check(f"registry: {n} in COLLECTORS", n in wc.COLLECTORS)
    ns = SimpleNamespace(inventory=None, repo_dir="/nonexistent-xyz", repo=None,
                         **{f"no_{n}": True for n in wc.COLLECTORS})
    items, unavailable = wc.aggregate(ns)
    check("registry: all-disabled → zero items", items == [])
    check("registry: all-disabled → zero diags", unavailable == [])


def test_new_domains_populated():
    items = [
        wc.item("plan:a.md", "graph-node", "a", last_ts=_new(), refs={"open_next_steps": 0}),
        wc.item("stash:stash@{0}", "graph-node", "wip", last_ts=_new(), refs={}),
        wc.item("job:x", "process", "job x", last_ts=_new(), refs={"job_status": "running"}),
        wc.item("codex-session:z", "session", "z", last_ts=_new(), refs={"vendor": "codex"}),
    ]
    g1 = wc.build_graph([dict(i) for i in items], "current", None, [])
    g2 = wc.build_graph([dict(i) for i in items], "current", None, [])
    check("new domains: deterministic",
          [i["id"] for i in g1["items"]] == [i["id"] for i in g2["items"]])
    check("new domains: graph-node populated", len(g1["by_domain"]["graph-node"]) == 2)
    check("new domains: process populated", len(g1["by_domain"]["process"]) == 1)


# ── 17. Eisenhower pendency view (v1.3 — composes skills/eisenhower-matrix) ─────
def test_eisenhower_classifier():
    dirty = wc.item("worktree:/w/x", "worktree", "x",
                    refs={"path": "/w/x", "wip_state": "DIRTY"}, flags=["worktree-dirty-wip"])
    check("eisenhower: dirty-wip worktree → Q1 Do",
          wc.classify_eisenhower(dirty)["quadrant"] == "Q1")
    active_pr = wc.item("pr:repo#9", "process", "p", last_ts=_new(), source="gh")
    check("eisenhower: PR ≤ 2d → Q1 (active convergence)",
          wc.classify_eisenhower(active_pr)["quadrant"] == "Q1")
    old_pr = wc.item("pr:repo#8", "process", "p", last_ts=_old(10), source="gh")
    check("eisenhower: old PR → Q2 Schedule",
          wc.classify_eisenhower(old_pr)["quadrant"] == "Q2")
    stale_branch = wc.item("branch:feat/x", "branch", "x", last_ts=_old(10),
                           flags=["branch-no-PR"])
    check("eisenhower: stale branch-no-PR → Q2",
          wc.classify_eisenhower(stale_branch)["quadrant"] == "Q2")
    quiet = wc.item("session:abc", "session", "s", last_ts=_old(30))
    check("eisenhower: unflagged session → Q4 Eliminate/Archive",
          wc.classify_eisenhower(quiet)["quadrant"] == "Q4")
    check("eisenhower: disposition labels",
          wc.classify_eisenhower(active_pr)["disposition"] == "Do"
          and wc.classify_eisenhower(quiet)["disposition"] == "Eliminate/Archive")


# ── automated-review-queue session-orphan carve-out (root-cause: 2026-08-18 dogfood — ─────
# 1679/2143 real ~/.claude session transcripts open on a "queue-operation" bookkeeping
# record from an automated review-queue worker, not an operator turn; their session-orphan
# flag (H6, branch gone) was blanket-counted as importance=2, flooding Q2 Schedule (259/411
# rows empirically) with jobs nobody will ever resume. ──────────────────────────────────
def test_session_orphan_automated_queue_job_not_important():
    automated = wc.item(
        "session:auto1", "session", "Review this change for security vulnerabilities",
        last_ts=_old(20), flags=["session-orphan", ">7d-no-update"],
        refs={"branch": "gone-branch", "first_record_type": "queue-operation"},
    )
    check("importance: automated queue-job session-orphan → 0 (not counted)",
          wc.importance_rank(automated) == 0)
    check("eisenhower: automated queue-job session-orphan → Q4 Eliminate/Archive",
          wc.classify_eisenhower(automated)["quadrant"] == "Q4")
    check("flags: session-orphan flag itself is preserved (display/routing untouched)",
          "session-orphan" in automated["flags"])


def test_session_orphan_interactive_still_important():
    """Control: a REAL interactive session's vanished branch is still a loss signal."""
    interactive = wc.item(
        "session:real1", "session", "actual unfinished feature work",
        last_ts=_old(20), flags=["session-orphan", ">7d-no-update"],
        refs={"branch": "gone-branch", "first_record_type": "user"},
    )
    check("importance: interactive session-orphan → 2 (unchanged)",
          wc.importance_rank(interactive) == 2)
    check("eisenhower: interactive session-orphan → Q2 Schedule",
          wc.classify_eisenhower(interactive)["quadrant"] == "Q2")

    # backward-compat: a row from a not-yet-upgraded inventory-sessions.py (no
    # first_record_type key at all) must behave exactly like before this fix.
    legacy = wc.item(
        "session:legacy1", "session", "old row shape",
        last_ts=_old(20), flags=["session-orphan"], refs={"branch": "gone-branch"},
    )
    check("importance: pre-upgrade row shape (no first_record_type) → still 2",
          wc.importance_rank(legacy) == 2)


def test_eisenhower_determinism():
    items = [
        wc.item("pr:repo#9", "process", "p", last_ts=_new()),
        wc.item("branch:b", "branch", "b", last_ts=_old(9), flags=["branch-no-PR"]),
        wc.item("session:s", "session", "s", last_ts=_old(30)),
    ]
    v1 = wc.build_pendency_view([dict(i) for i in items], "all", "all", [], ref=None)
    v2 = wc.build_pendency_view([dict(i) for i in items], "all", "all", [], ref=None)
    check("pendency: deterministic (same input → same buckets)",
          [r["id"] for q in v1["quadrants"].values() for r in q]
          == [r["id"] for q in v2["quadrants"].values() for r in q])


def test_pendency_scope_filter():
    items = [
        wc.item("session:s1", "session", "s"),
        wc.item("codex-session:c1", "session", "c"),
        wc.item("job:j1", "process", "j"),
        wc.item("branch:b1", "branch", "b"),
        wc.item("worktree:/w", "worktree", "w"),
        wc.item("pr:repo#1", "process", "p"),
        wc.item("jira:VKS-1", "ticket", "t"),
    ]
    ids = lambda scope: sorted(i["id"] for i in items if wc.in_pendency_scope(i, scope))
    check("pendency-scope: session → host session state",
          ids("session") == ["codex-session:c1", "job:j1", "session:s1"])
    check("pendency-scope: repo → repo state",
          ids("repo") == ["branch:b1", "pr:repo#1", "worktree:/w"])
    check("pendency-scope: current = session+repo",
          ids("current") == ["branch:b1", "codex-session:c1", "job:j1",
                              "pr:repo#1", "session:s1", "worktree:/w"])
    check("pendency-scope: all → everything incl. jira",
          ids("all") == sorted(i["id"] for i in items))
    view = wc.build_pendency_view(items, "vault", "pending", [])
    check("pendency-scope: vault → empty + unavailable diag (no fabrication)",
          view["meta"]["count"] == 0
          and any("vault" in d for d in view["meta"]["unavailable"]))
    extra = [wc.item("ci:repo:build", "process", "c"), wc.item("harness:amp", "session", "h"),
             wc.item("linear:ABC-1", "ticket", "l"), wc.item("jira:VKS-2", "ticket", "j")]
    xs = lambda scope: sorted(i["id"] for i in extra if wc.in_pendency_scope(i, scope))
    check("pendency-scope: ci: runs are repo state, harness: inventory is session state",
          xs("repo") == ["ci:repo:build"] and xs("session") == ["harness:amp"]
          and xs("current") == ["ci:repo:build", "harness:amp"], repr((xs("repo"), xs("session"))))
    check("pendency-scope: linear: stays external like jira: (only all)",
          xs("all") == sorted(i["id"] for i in extra)
          and not any(x.startswith(("linear:", "jira:")) for s in ("current", "session", "repo") for x in xs(s)))


def test_pendency_include_pending():
    done = wc.item("plan:p.md", "graph-node", "p", status="superseded")
    open_ = wc.item("plan:q.md", "graph-node", "q", status="unknown")
    check("include: pending drops superseded", wc._is_pending(done) is False
          and wc._is_pending(open_) is True)
    view = wc.build_pendency_view([done, open_], "all", "pending", [])
    got = [r["id"] for q in view["quadrants"].values() for r in q]
    check("include: view honors pending filter", got == ["plan:q.md"])
    green = wc.item("ci:o/r:CI", "process", "CI — success", status="ok")
    red = wc.item("ci:o/r:Lint", "process", "Lint — failure", status="fail")
    check("include: a green latest CI run is not pending, a red one is",
          wc._is_pending(green) is False and wc._is_pending(red) is True)


def test_pendency_next_action():
    items = [wc.item("session:s", "session", "s", last_ts=_old(30))]
    view = wc.build_pendency_view(items, "all", "pending", [])
    check("pendency: next_action = first non-empty quadrant head",
          view["next_action"] == "Q4 session:s")


def test_sort_flags_and_backcompat():
    # flag-name collision resolved: --scope (CPT verbs) and --pendency-scope coexist
    import argparse
    src = open(wc.__file__, encoding="utf-8").read()
    check("cli: both --scope and --pendency-scope declared",
          '--scope", default="current"' in src or '"--scope"' in src
          and '"--pendency-scope"' in src)
    check("cli: --sort choices include eisenhower", '"eisenhower"' in src)
    # backward compat: default build_graph output shape unchanged (id-sorted)
    items = [wc.item("b:2", "branch", "2"), wc.item("b:1", "branch", "1")]
    g = wc.build_graph(items, "current", None, [])
    check("backcompat: default order still id-asc",
          [i["id"] for i in g["items"]] == ["b:1", "b:2"])
    g2 = wc.build_graph(items, "current", None, [],
                        sort_key=lambda it: -wc.importance_rank(it))
    check("sort: build_graph honors sort_key", "items" in g2 and len(g2["items"]) == 2)


# ── 18. Q4 reap routing + Q3 honesty (v1.3.1 — closes the Eliminate loop) ──────
def test_stale_session_routes_to_reap():
    stale = wc.item("session:old", "session", "old", last_ts=_old(40), status="stale",
                    flags=[">7d-no-update"])
    r = wc.route(stale, None)
    check("reap: stale quiet session → reap-sessions (NOT resume)",
          r["tool"] == "reap-sessions"
          and r["suggested_command"].startswith("bin/reap-sessions.sh --repo-dir ."))
    check("reap: dry-run default + explicit operator gate (--apply only after review)",
          "--apply only after review" in r["suggested_command"] and r["execute"] is False)
    active = wc.item("session:live", "session", "live", last_ts=_new(), status="ok")
    r2 = wc.route(active, None)
    check("reap: active session still routes to resume",
          r2["tool"] == "auto-orchestrator")
    # producer-marked orphan (inventory id marker) with no timestamp/flags → archive, not resume
    orphan = wc.item("session:x.orphaned-1700000000000-abc", "session", "x",
                     status="unknown")
    r3 = wc.route(orphan, None)
    check("reap: producer-orphaned session (no ts/flags) → reap, not resume",
          r3["tool"] == "reap-sessions")


def test_q3_forward_compat():
    # RED-TEAM finding (v0.3.0): every production urgency signal lands on an important
    # domain → Q3 is structurally signal-starved today (needs an external-quota/CI-check
    # collector — deferred). The branch is wired: this synthetic item (urgent flag on a
    # non-delivery domain — no current collector emits it) proves forward-compat.
    synth = wc.item("plan:quota.md", "graph-node", "quota", flags=["job-orphan"])
    c = wc.classify_eisenhower(synth)
    check("q3: branch wired — synthetic urgency-without-importance → Q3 Delegate",
          c["quadrant"] == "Q3" and c["disposition"] == "Delegate")


# ── 19. --format=html (Phase 2 item 5 — static, self-contained, escaped, sanitized) ─
def _html_graph(items, unavailable=None):
    g = wc.build_graph(items, "current", None, unavailable or [])
    g["meta"]["generated_utc"] = "2026-01-01T00:00:00+00:00"  # pin for determinism
    return g


def test_html_escapes_markup():
    evil = wc.item("s:1", "session", "<script>alert(1)</script>", status="active")
    out = wc.render_html(_html_graph([evil], ['x"><img src=x onerror=1>']))
    check("html: <script> in a title never reaches the output raw",
          "<script>alert" not in out and "&lt;script&gt;" in out)
    check("html: unavailable diagnostics are escaped too",
          "<img src=x" not in out and "&lt;img" in out)
    check("html: document starts with a doctype", out.lstrip().lower().startswith("<!doctype html>"))


def test_html_sanitizes_paths_and_secrets():
    home = str(wc.HOME)
    leaky = wc.item(
        "s:2", "session", f"work in /Users/alice/private/proj and {home}/notes",
        status="active", source="token ghp_" + "A" * 30 + " Bearer abc.def.ghi",
    )
    out = wc.render_html(_html_graph([leaky]))
    check("html: absolute user paths are collapsed", "alice" not in out and home not in out)
    check("html: path replaced by ~ marker", "~/" in out)
    check("html: secret-shaped tokens are masked",
          "ghp_" + "A" * 30 not in out and "abc.def.ghi" not in out and "[redacted]" in out)
    orig_home = wc.HOME
    try:
        wc.HOME = Path("/Users/al")  # synthetic HOME that is a string prefix of another user's path
        got = wc._sanitize("see /Users/alice/x and /Users/al/y")
    finally:
        wc.HOME = orig_home
    check("html: HOME=/Users/al does not eat the prefix of /Users/alice", "ice" not in got, got)
    check("html: ...and HOME itself still collapses to ~", got == "see ~/x and ~/y", got)
    lin = "lin_api_" + "Q7" * 12
    oauth = "lin_oauth_" + "R8" * 12
    out = wc.render_html(_html_graph([wc.item("linear:ABC-9", "ticket", f"paste {lin} here",
                                              status="ok", source=f"note {oauth}")]))
    check("html: Linear API / OAuth tokens in an issue title are masked",
          lin not in out and oauth not in out and "[redacted]" in out)


def test_html_is_self_contained():
    out = wc.render_html(_html_graph([wc.item("b:1", "branch", "one", status="active")]))
    low = out.lower()
    check("html: no script tag", "<script" not in low)
    check("html: no external link/stylesheet/import",
          "<link" not in low and "@import" not in low and "url(" not in low)
    check("html: no network URL in src/href",
          not re.search(r'(src|href)\s*=\s*["\']?\s*(https?:)?//', low))
    check("html: CSS is inline", "<style" in low)


def test_html_deterministic_and_complete():
    items = [wc.item("b:2", "branch", "two"), wc.item("b:1", "branch", "one", flags=["stale"])]
    a = wc.render_html(_html_graph(items))
    b = wc.render_html(_html_graph(list(reversed(items))))
    check("html: byte-identical for the same graph (deterministic)", a == b)
    check("html: every item id is present", "b:1" in a and "b:2" in a)
    check("html: domain sections are navigable (anchor + id)",
          'href="#d-branch"' in a and 'id="d-branch"' in a)
    check("html: candidates flagged visibly", "stale" in a)


def test_html_cli_flag_and_backcompat():
    import json as _json
    import subprocess
    base = [sys.executable, str(_MOD)] + [f"--no-{n}" for n in wc.COLLECTORS]
    r = subprocess.run(base + ["--format", "html"], capture_output=True, text=True, timeout=60)
    check("html cli: --format html exits 0", r.returncode == 0, r.stderr[:200])
    check("html cli: stdout is an html document",
          r.stdout.lstrip().lower().startswith("<!doctype html>"))
    j = subprocess.run(base + ["--json"], capture_output=True, text=True, timeout=60)
    ok = j.returncode == 0
    try:
        ok = ok and set(_json.loads(j.stdout)) >= {"meta", "by_domain", "items"}
    except ValueError:
        ok = False
    check("html cli: --json path unchanged (backcompat)", ok)
    m = subprocess.run(base + ["--format", "mermaid"], capture_output=True, text=True, timeout=60)
    check("html cli: mermaid path unchanged", m.returncode == 0 and m.stdout.startswith("flowchart TD"))


# ── 20. Phase 2 item 3 — collectors: CI · Linear (configurable) · harness inventory ──
def test_collect_ci():
    import json as _json
    orig_run, orig_have = wc.run, wc.have
    runs = [
        {"databaseId": 3, "name": "CI", "status": "completed", "conclusion": "failure",
         "headBranch": "main", "updatedAt": _new(), "url": "u3", "event": "push"},
        {"databaseId": 2, "name": "CI", "status": "completed", "conclusion": "success",
         "headBranch": "main", "updatedAt": _old(1), "url": "u2", "event": "push"},
        {"databaseId": 5, "name": "Lint", "status": "in_progress", "conclusion": None,
         "headBranch": "x", "updatedAt": _new(), "url": "u5", "event": "pull_request"},
    ]
    try:
        wc.have = lambda c: True
        wc.run = lambda argv, timeout=30, cwd=None: (0, _json.dumps(runs), "")
        items, diag = wc.collect_ci("o/r")
        by = {i["id"]: i for i in items}
        check("ci: one item per workflow (latest run wins)", len(items) == 2 and diag is None)
        check("ci: failure → fail, in_progress → warn",
              by["ci:o/r:CI"]["status"] == "fail" and by["ci:o/r:Lint"]["status"] == "warn")
        check("ci: domain process, source recorded",
              all(i["domain"] == "process" and i["source"] for i in items))
        wc.have = lambda c: False
        items2, diag2 = wc.collect_ci("o/r")
        check("ci: gh missing → unavailable, no items, no exception", items2 == [] and "gh" in diag2)
        wc.have = lambda c: True
        wc.run = lambda argv, timeout=30, cwd=None: (1, "", "HTTP 401")
        items3, diag3 = wc.collect_ci("o/r")
        check("ci: gh error → unavailable diag", items3 == [] and diag3 and "ci:" in diag3)
        def ci_fake(captured, payload):
            def fake(argv, timeout=30, cwd=None):
                captured.append((argv, cwd))
                return (0, _json.dumps(payload) if argv[1] == "run" else "o/r\n", "")
            return fake
        unordered = [  # older run (created first) finished LAST: updatedAt would pick it wrongly
            {"databaseId": 10, "name": "Build", "workflowDatabaseId": 111, "status": "completed",
             "conclusion": "success", "createdAt": "2026-12-01T00:00:00Z",
             "updatedAt": "2026-12-01T09:00:00Z", "url": "a"},
            {"databaseId": 11, "name": "Build", "workflowDatabaseId": 111, "status": "completed",
             "conclusion": "failure", "createdAt": "2026-12-01T01:00:00Z",
             "updatedAt": "2026-12-01T02:00:00Z", "url": "b"},
            {"databaseId": 12, "name": "Build", "workflowDatabaseId": 222, "status": "completed",
             "conclusion": "success", "createdAt": "2026-12-01T03:00:00Z",
             "updatedAt": "2026-12-01T03:30:00Z", "url": "c"},
        ]
        calls: list = []
        wc.run = ci_fake(calls, unordered)
        items4, _ = wc.collect_ci("o/r")
        runs4 = {i["refs"]["workflow"]: i for i in items4}
        check("ci: newest run by createdAt wins (not the one updated last)",
              runs4.get(111, {}).get("status") == "fail" and runs4[111]["refs"]["run"] == 11,
              repr([(i["id"], i["status"]) for i in items4]))
        check("ci: two workflows with the same name stay two rows, distinct ids",
              len(items4) == 2 and len({i["id"] for i in items4}) == 2 and 222 in runs4)
        calls.clear()
        wc.run = ci_fake(calls, runs)
        wc.collect_ci(None, "/tmp/chosen-checkout")
        check("ci: without --repo, gh runs inside --repo-dir",
              calls and all(cwd == "/tmp/chosen-checkout" for _, cwd in calls), repr(calls))
        calls.clear()
        wc.collect_ci("o/r", "/tmp/chosen-checkout")
        check("ci: with --repo, gh does not depend on the cwd",
              calls and all(cwd is None for _, cwd in calls), repr(calls))
        for bad in ({"x": 1}, ["junk", 3]):
            wc.run = ci_fake([], bad)
            try:
                got, d5 = wc.collect_ci("o/r")
            except Exception as exc:  # noqa: BLE001
                got, d5 = None, repr(exc)
            check(f"ci: malformed payload {type(bad).__name__} degrades, never raises",
                  got is not None and (got == [] or all(i["id"].startswith("ci:") for i in got)), d5 or "")
    finally:
        wc.run, wc.have = orig_run, orig_have


def test_collect_linear():
    key = "lin_api_" + "Z" * 30
    prev = os.environ.pop("LINEAR_API_KEY", None)
    try:
        items, diag = wc.collect_linear()
        check("linear: no credential → unavailable (degrades, never raises)",
              items == [] and diag and "LINEAR_API_KEY" in diag)
        payload = {"data": {"viewer": {"assignedIssues": {"nodes": [
            {"identifier": "ABC-1", "title": "Fix thing", "url": "https://x/ABC-1",
             "updatedAt": _new(), "state": {"name": "In Progress", "type": "started"}},
            {"identifier": "ABC-2", "title": "Old", "url": "https://x/ABC-2",
             "updatedAt": _old(30), "state": {"name": "Todo", "type": "unstarted"}}]}}}}
        seen = {}
        def fake(query, k):
            seen["k"] = k
            return payload
        items, diag = wc.collect_linear(fetch=fake, api_key=key)
        check("linear: assigned open issues become ticket items",
              diag is None and {i["id"] for i in items} == {"linear:ABC-1", "linear:ABC-2"}
              and all(i["domain"] == "ticket" for i in items))
        check("linear: key is passed to the fetcher only", seen["k"] == key)
        def boom(query, k):
            raise OSError(f"401 for {k}")
        items, diag = wc.collect_linear(fetch=boom, api_key=key)
        check("linear: fetch failure → unavailable", items == [] and diag and diag.startswith("linear:"))
        check("linear: credential never appears in a diagnostic", key not in (diag or ""))
        bad = {"data": {"viewer": {"assignedIssues": {"nodes": {"identifier": "X"}}}}}
        items, diag = wc.collect_linear(fetch=lambda q, k: bad, api_key=key)
        check("linear: nodes that is not a list → (items, 'linear: ...'), no raise",
              items == [] and diag and diag.startswith("linear:"), diag or "")
        mixed = {"data": {"viewer": {"assignedIssues": {"nodes": [
            "junk", None, 7, {"identifier": "ABC-3", "title": "ok", "state": "weird"}]}}}}
        try:
            items, diag = wc.collect_linear(fetch=lambda q, k: mixed, api_key=key)
        except Exception as exc:  # noqa: BLE001
            items, diag = None, repr(exc)
        check("linear: non-dict nodes are skipped, well-formed ones kept",
              items is not None and [i["id"] for i in items] == ["linear:ABC-3"] and diag is None, diag or "")
        gql = {"errors": [{"message": f"Authentication required, token {key} is not valid"}]}
        items, diag = wc.collect_linear(fetch=lambda q, k: gql, api_key=key)
        check("linear: GraphQL errors without data → readable diagnostic, not KeyError",
              items == [] and diag and diag.startswith("linear:") and "KeyError" not in diag
              and "Authentication required" in diag, diag or "")
        check("linear: the error message is sanitized (credential masked)", key not in (diag or ""), diag or "")
    finally:
        if prev is not None:
            os.environ["LINEAR_API_KEY"] = prev


def test_collect_harnesses():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "amp" / "threads").mkdir(parents=True)
        (root / "amp" / "threads" / "t1.json").write_text("SECRET-CONTENT-MUST-NOT-BE-READ")
        (root / "amp" / "secrets.json").write_text("TOPSECRET")
        (root / "empty").mkdir()
        spec = f"amp={root / 'amp'}{os.pathsep}ghost={root / 'ghost'}{os.pathsep}empty={root / 'empty'}"
        items, diag = wc.collect_harnesses(spec)
        by = {i["id"]: i for i in items}
        check("harness: configured existing dir becomes one inventory item", "harness:amp" in by)
        check("harness: domain session, inventory-only marker",
              by["harness:amp"]["domain"] == "session" and by["harness:amp"]["refs"].get("inventory_only"))
        check("harness: secret-like files are not counted", "1 entries" in by["harness:amp"]["title"]
              or by["harness:amp"]["refs"].get("entries") == 1)
        check("harness: contents are never read into the item",
              "SECRET-CONTENT" not in repr(by) and "TOPSECRET" not in repr(by))
        check("harness: missing path reported as unavailable, not guessed",
              "ghost" in (diag or "") and "harness:ghost" not in by)
        items, diag = wc.collect_harnesses("")
        check("harness: nothing configured → unavailable, no default guessing",
              items == [] and diag and "WORK_COMPASS_HARNESS_DIRS" in diag)
        oc = Path(wc.OPENCLAW_ROOT)
        items, diag = wc.collect_harnesses(f"claw={oc}")
        check("harness: openclaw tree is detect-only (skipped)", all(i["id"] != "harness:claw" for i in items))
        cwd = os.getcwd()
        try:
            os.chdir(root / "amp")  # a cwd inventory would show up as an item here
            spec = f"nosep{os.pathsep}blank={os.pathsep}spaces=   {os.pathsep}amp={root / 'amp'}"
            items, diag = wc.collect_harnesses(spec)
        finally:
            os.chdir(cwd)
        ids = sorted(i["id"] for i in items)
        check("harness: entry without '=' or with an empty path never inventories the cwd",
              ids == ["harness:amp"], repr(ids))
        check("harness: invalid entries are reported in the diagnostic",
              diag and "invalid entry" in diag and all(n in diag for n in ("nosep", "blank", "spaces")),
              diag or "")


def test_html_row_ids_are_opaque():
    home = str(wc.HOME)
    leaky = [wc.item("/Users/alice/proj", "session", "t", status="active"),
             wc.item(f"{home}/notes", "session", "t2", status="active"),
             wc.item("session:ghp_" + "Z" * 30, "session", "t3", status="active")]
    out = wc.render_html(_html_graph(leaky))
    ids = re.findall(r'\bid="([^"]*)"', out)
    blob = " ".join(ids)
    check("html: no attribute carries a user path or token fragment",
          "alice" not in blob and "Users" not in blob and home not in blob and "Z" * 30 not in blob,
          blob)
    check("html: every id attribute is opaque (i-<n>-<domain> or d-<domain>)",
          all(re.fullmatch(r"(i-\d+-[a-z]+|d-[a-z]+)", i) for i in ids), blob)
    check("html: row ids are unique", len(ids) == len(set(ids)))
    check("html: visible id cell is still sanitized", "alice" not in out and home not in out)


def test_collect_harnesses_degrades_per_directory_and_entry():
    class _Ent:
        def __init__(self, name, fail):
            self.name, self._fail = name, fail

        def stat(self, follow_symlinks=True):
            if self._fail:
                raise FileNotFoundError(self.name)
            return os.stat_result((0, 0, 0, 1, 0, 0, 0, 0, 1_700_000_000, 0))

    class _Scan:
        def __init__(self, ents):
            self._e = ents

        def __enter__(self):
            return iter(self._e)

        def __exit__(self, *a):
            return False

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "ok").mkdir()
        (root / "ok" / "a.json").write_text("x")
        (root / "dangling").mkdir()
        os.symlink(str(root / "nowhere"), str(root / "dangling" / "broken-link"))
        (root / "denied").mkdir()
        (root / "denied" / "f").write_text("x")
        os.chmod(root / "denied", 0)
        spec = os.pathsep.join(f"{n}={root / n}" for n in ("denied", "dangling", "ok"))
        try:
            items, diag = wc.collect_harnesses(spec)
        except Exception as exc:  # noqa: BLE001 — the point of the test
            check("harness: an unreadable dir / dangling symlink must not raise", False, repr(exc))
            return
        finally:
            os.chmod(root / "denied", 0o755)
        by = {i["id"]: i for i in items}
        check("harness: dangling symlink does not drop the directory",
              "harness:dangling" in by and by["harness:dangling"]["refs"]["entries"] == 1)
        check("harness: other harnesses survive an unreadable one", "harness:ok" in by)
        if os.geteuid() != 0:  # root ignores mode 000
            check("harness: denied directory is reported, not fatal",
                  "harness:denied" not in by and "denied" in (diag or ""), diag or "")
        real_scandir = wc.os.scandir
        wc.os.scandir = lambda p: _Scan([_Ent("gone.json", True), _Ent("here.json", False)])
        try:
            items, diag = wc.collect_harnesses(f"race={root / 'ok'}")
        finally:
            wc.os.scandir = real_scandir
        check("harness: entry removed between scandir and stat is skipped, dir still reported",
              len(items) == 1 and items[0]["refs"]["entries"] == 2 and items[0]["last_ts"])
        wc.os.scandir = lambda p: (_ for _ in ()).throw(PermissionError(13, "denied"))
        try:
            items, diag = wc.collect_harnesses(f"race={root / 'ok'}")
        finally:
            wc.os.scandir = real_scandir
        check("harness: scandir failure degrades to a diagnostic (no exception)",
              items == [] and "race" in (diag or ""))


def test_new_collectors_registered():
    for n in ("ci", "linear", "harnesses"):
        check(f"registry: {n} in COLLECTORS", n in wc.COLLECTORS)
    src = open(wc.__file__, encoding="utf-8").read()
    check("registry: --no-<name> is generated from COLLECTORS (not hand-listed)",
          'for _name in COLLECTORS' in src)


def main() -> int:
    print("test_work_compass — work-compass v1.3.1")
    print("=" * 60)
    for fn in [
        test_item_normalization, test_build_graph_deterministic,
        test_detector, test_detector_no_false_positive_on_fresh_linked,
        test_renderer_determinism, test_router, test_read_only_safety,
        test_scope_validation,
        test_collect_plans, test_collect_bg_jobs, test_collect_stashes,
        test_tree_state_and_wip, test_collect_codex, test_codex_dedup_and_automation,
        test_codex_collector_hardening,
        test_openclaw_exclusion, test_registry_flags, test_new_domains_populated,
        test_eisenhower_classifier,
        test_session_orphan_automated_queue_job_not_important,
        test_session_orphan_interactive_still_important,
        test_eisenhower_determinism,
        test_pendency_scope_filter, test_pendency_include_pending,
        test_pendency_next_action, test_sort_flags_and_backcompat,
        test_stale_session_routes_to_reap, test_q3_forward_compat,
        test_html_escapes_markup, test_html_sanitizes_paths_and_secrets,
        test_html_is_self_contained, test_html_deterministic_and_complete,
        test_html_cli_flag_and_backcompat,
        test_collect_ci, test_collect_linear, test_collect_harnesses,
        test_html_row_ids_are_opaque, test_collect_harnesses_degrades_per_directory_and_entry,
        test_new_collectors_registered,
    ]:
        print(f"\n[{fn.__name__}]")
        fn()
    print("\n" + "=" * 60)
    print(f"RESULT: {PASS} passed, {FAIL} failed")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
