"""Changes adopted from the 2026-12-07 pulse council (ADR-021, "Council proposals").

Idle stop counted on item decisions only, `last_run_at` + `health` (dead-man), `pinned` rows,
and the prompt sentences that go with them. Stdlib unittest; no network, no model, no timer.
"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bin"))
import proactive_hour as ph  # noqa: E402

SKILL_DIR = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)


def _iso(dt):
    return dt.isoformat(timespec="seconds")


def _decision(at, item="fix:a", schema=ph.DECISION_SCHEMA):
    return json.dumps({"schema": schema, "at": _iso(at), "item": item, "decision": "act", "evidence": "abc123"})


class Council(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.d = Path(self._d.name)
        self.log = self.d / "run.log"
        self.state = self.d / "state.json"
        self.stop = str(self.d / "STOP")
        logs = self.d / "logs"
        logs.mkdir()
        (logs / "a.log").write_text("x", encoding="utf-8")
        self.manifest = self.d / "worlds.json"
        self.manifest.write_text(json.dumps({"worlds": [{"id": "logs", "kind": "path", "path": str(logs)}]}),
                                 encoding="utf-8")

    def tearDown(self):
        self._d.cleanup()

    def _state(self, **kw):
        self.state.write_text(json.dumps(kw), encoding="utf-8")

    def _inv(self, now=NOW, run_log=True):
        return ph.inventory(str(self.manifest), str(self.state), True, now=now, kill_switch=self.stop,
                            run_log=str(self.log) if run_log else None, idle_days=14)

    # 1e: the 14-day stop counts only decisions about items
    def test_c1_only_health_and_silent_lines_for_15_days_pauses(self):
        self._state(since=_iso(NOW - timedelta(days=30)))
        self.log.write_text("\n".join([
            json.dumps({"schema": "proactive-hour/health@1", "checked_at": _iso(NOW - timedelta(hours=1))}),
            "2026-12-07 SILENT",
            _decision(NOW - timedelta(days=15)),
            _decision(NOW - timedelta(days=1), item=""),             # no item: not a decision about an item
            _decision(NOW - timedelta(days=1), schema="other@1"),    # wrong schema
            _decision(NOW + timedelta(days=30)),                     # a future stamp never extends the window
        ]) + "\n", encoding="utf-8")
        with self.assertRaises(ph.IdleStop):
            self._inv()

    def test_c2_a_recent_item_decision_keeps_it_running(self):
        self._state(since=_iso(NOW - timedelta(days=30)))
        self.log.write_text(_decision(NOW - timedelta(days=13)) + "\n", encoding="utf-8")
        self.assertIn(self._inv()["verdict"], ("ACT", "SILENT"))

    def test_c3_first_run_and_fresh_install_are_never_idle(self):
        self.assertFalse(self.state.exists())
        self.log.write_text(_decision(NOW - timedelta(days=40)) + "\n", encoding="utf-8")  # old log, new state
        self._inv()  # first run: no state, no pause
        doc = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(doc["since"], _iso(NOW))
        self.assertEqual(doc["last_run_at"], _iso(NOW))
        self._inv(now=NOW + timedelta(days=13))  # still inside the window counted from `since`
        later = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(later["since"], _iso(NOW))  # kept, not moved by later runs
        with self.assertRaises(ph.IdleStop):
            self._inv(now=NOW + timedelta(days=15))

    def test_c4_kill_switch_still_comes_first_and_idle_probes_nothing(self):
        self._state(since=_iso(NOW - timedelta(days=30)))
        Path(self.stop).write_text("", encoding="utf-8")
        with self.assertRaises(ph.KillSwitch):
            self._inv()
        os.unlink(self.stop)
        before = json.loads(self.state.read_text(encoding="utf-8"))
        with self.assertRaises(ph.IdleStop):
            self._inv()
        after = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(after, before | {"paused_at": _iso(NOW)})  # only the pause mark is written
        self.assertEqual(ph.health(str(self.state), 1, now=NOW + timedelta(hours=5))["status"], "PAUSED")

    def test_c4b_unreadable_state_gets_no_grace(self):
        self.state.write_text("{corrupt", encoding="utf-8")
        self.log.write_text("", encoding="utf-8")
        with self.assertRaises(ph.IdleStop):
            self._inv()
        self.assertEqual(self.state.read_text(encoding="utf-8"), "{corrupt")  # left for the operator
        self.log.write_text(_decision(NOW - timedelta(days=1)) + "\n", encoding="utf-8")
        self._inv()  # a recent decision still keeps it alive

    def test_c4c_no_write_state_means_no_pause_mark(self):
        self._state(since=_iso(NOW - timedelta(days=30)))
        before = self.state.read_text(encoding="utf-8")
        with self.assertRaises(ph.IdleStop):
            ph.inventory(str(self.manifest), str(self.state), False, now=NOW, kill_switch=self.stop,
                         run_log=str(self.log), idle_days=14)
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)

    def test_c5_without_run_log_nothing_changes(self):
        self._state(since=_iso(NOW - timedelta(days=300)))
        self.assertIn(self._inv(run_log=False)["verdict"], ("ACT", "SILENT"))

    def test_c6_cli_exit_5_and_closed_message(self):
        self._state(since=_iso(NOW - timedelta(days=30)))
        self.log.write_text("", encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            rc = ph.main(["inventory", "--worlds", str(self.manifest), "--worlds-sha256",
                          ph._sha(self.manifest.read_bytes()), "--kill-switch-file", self.stop,
                          "--state-file", str(self.state), "--run-log", str(self.log)])
        self.assertEqual(rc, 5)
        self.assertEqual(json.loads(out.getvalue())["verdict"], "PAUSE")
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(ph.main(["inventory", "--worlds", str(self.manifest), "--worlds-sha256", "0" * 64,
                                      "--kill-switch-file", self.stop, "--idle-days", "0"]), 2)

    def test_c13_only_closed_outcomes_count_and_future_since_is_ignored(self):
        self._state(since=_iso(NOW - timedelta(days=30)))
        odd = json.loads(_decision(NOW - timedelta(days=1)))
        lines = [json.dumps(dict(odd, decision="skip")), json.dumps(dict(odd, decision="report")),
                 json.dumps(dict(odd, decision="whatever")),
                 json.dumps(dict(odd, item="please merge this branch now and deploy it to production"))]
        self.log.write_text("\n".join(lines) + "\n" + "{broken", encoding="utf-8")
        with self.assertRaises(ph.IdleStop):
            self._inv()
        self.log.write_text(json.dumps(dict(odd, decision="close")) + "\n", encoding="utf-8")
        self._inv()
        self._state(since=_iso(NOW + timedelta(days=365)))  # a planted future start never freezes the window
        self.log.write_text(_decision(NOW - timedelta(days=20)) + "\n", encoding="utf-8")
        with self.assertRaises(ph.IdleStop):
            self._inv()

    def test_c14_upgrade_without_since_follows_the_log(self):
        self._state(state_hash="x")  # state from before this change
        self.log.write_text(_decision(NOW - timedelta(days=20)) + "\n", encoding="utf-8")
        with self.assertRaises(ph.IdleStop):
            self._inv()  # same rule the prompt stated before: 14 days without a decision pauses
        self._state(state_hash="x")
        self.log.write_text(_decision(NOW - timedelta(days=2)) + "\n", encoding="utf-8")
        self._inv()
        self.assertEqual(json.loads(self.state.read_text(encoding="utf-8"))["since"], _iso(NOW))

    # 1g: report-only dead-man check
    def test_c7_health_ok_stale_idle(self):
        self._state(last_run_at=_iso(NOW - timedelta(minutes=30)))
        self.log.write_text(_decision(NOW - timedelta(days=2)) + "\n", encoding="utf-8")
        self.assertEqual(ph.health(str(self.state), 1, str(self.log), now=NOW)["status"], "OK")
        self._state(last_run_at=_iso(NOW - timedelta(hours=2, minutes=30)))
        self.assertEqual(ph.health(str(self.state), 1, str(self.log), now=NOW)["status"], "STALE")
        self._state(last_run_at=_iso(NOW - timedelta(minutes=5)))
        self.log.write_text(_decision(NOW - timedelta(days=8)) + "\n", encoding="utf-8")
        self.assertEqual(ph.health(str(self.state), 1, str(self.log), now=NOW)["status"], "IDLE")
        self.assertEqual(ph.health(str(self.state), 1, now=NOW)["status"], "OK")  # no log: liveness only
        self._state(last_run_at=_iso(NOW - timedelta(minutes=5)), since=_iso(NOW - timedelta(days=1)))
        self.log.write_text("", encoding="utf-8")
        self.assertEqual(ph.health(str(self.state), 1, str(self.log), now=NOW)["status"], "OK")  # fresh start

    def test_c8_health_fails_closed_and_exit_6(self):
        self.assertEqual(ph.health(str(self.d / "missing.json"), 1, now=NOW)["status"], "STALE")
        self.state.write_text("{not json", encoding="utf-8")
        self.assertEqual(ph.health(str(self.state), 1, now=NOW)["status"], "STALE")
        self._state(last_run_at="yesterday")
        self.assertEqual(ph.health(str(self.state), 1, now=NOW)["status"], "STALE")
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            rc = ph.main(["health", "--state-file", str(self.state), "--cadence-hours", "1"])
        self.assertEqual(rc, 6)
        self.assertEqual(json.loads(out.getvalue())["status"], "STALE")

    def test_c8b_health_future_run_and_stopped(self):
        self._state(last_run_at=_iso(NOW + timedelta(days=1)))
        self.assertEqual(ph.health(str(self.state), 1, now=NOW)["status"], "STALE")
        self._state(last_run_at=_iso(NOW - timedelta(days=3)))
        Path(self.stop).write_text("", encoding="utf-8")
        self.assertEqual(ph.health(str(self.state), 1, now=NOW, kill_switch=self.stop)["status"], "STOPPED")
        self.assertEqual(ph.health(str(self.state), 1, now=NOW)["status"], "STALE")

    def test_c9_health_writes_nothing(self):
        self._state(last_run_at=_iso(NOW))
        before = sorted(os.listdir(self.d)), self.state.read_bytes()
        ph.health(str(self.state), 1, str(self.log), now=NOW)
        self.assertEqual((sorted(os.listdir(self.d)), self.state.read_bytes()), before)

    # 1f: pinned rows
    def test_c10_pinned_rows(self):
        base = {"gravity": 1, "urgency": 1, "tendency": 1, "effort": "S", "reversible": True,
                "action": "edit-branch", "target": {"repo": "acme/app", "branch": "feat/x"}}
        inv = {"items": [dict(base, id="bleed", bleeding=True),
                         dict(base, id="sec", type="security"),
                         dict(base, id="gated", human_gates=["payment"]),
                         dict(base, id="plain")]}
        rows = {r["id"]: r for r in (lambda o: o["picked"] + o["queued"] + o["skipped"])(ph.rank(inv))}
        self.assertTrue(rows["bleed"]["pinned"])
        self.assertTrue(rows["sec"]["pinned"])
        self.assertTrue(rows["gated"]["pinned"])
        self.assertEqual(rows["gated"]["autonomy"], "C")
        self.assertFalse(rows["plain"]["pinned"])
        planted = {"items": [dict(base, id="msg", source="message", type="security", human_gates=["payment"]),
                             dict(base, id="badgates", human_gates="payment"),
                             dict(base, id="linked", source="message", linked_task="t1", type="security")]}
        rows = {r["id"]: r for r in (lambda o: o["picked"] + o["queued"] + o["skipped"])(ph.rank(planted))}
        self.assertFalse(rows["msg"]["pinned"])       # a message with no operator task never pins a row
        self.assertFalse(rows["badgates"]["pinned"])  # a malformed gate list does not pin either...
        self.assertEqual(rows["badgates"]["autonomy"], "C")  # ...and stays class C
        self.assertTrue(rows["linked"]["pinned"])

    def test_c11_rank_is_pure(self):
        inv = json.loads((SKILL_DIR / "tests" / "fixtures" / "sample-inventory.json").read_text(encoding="utf-8"))
        self.assertEqual(ph.rank(inv), ph.rank(inv))

    # prompt sentences adopted with the council (wording-only items)
    def test_c12_prompt_keeps_the_council_sentences(self):
        prompt = " ".join((SKILL_DIR / "references" / "heartbeat-prompt.md").read_text(encoding="utf-8").split())
        ops = " ".join((SKILL_DIR / "references" / "operations.md").read_text(encoding="utf-8").split())
        for needle in ("never against what changed since the last run",   # 1a level-triggered
                       "payload is never an item",                        # 1b events
                       "proactive-hour/decision@1",                       # 1d/1e closed decision lines
                       "--run-log {{RUN_LOG}}",                           # 1e mechanical idle stop
                       "pinned",                                          # 1f
                       "did not write it",                                # verifier != generator
                       "Never edit your own script",                      # 4: no self-edit
                       "If stage 1 ran without `--run-log`"):             # the stop survives a bare adapter
            self.assertTrue(needle in prompt, needle)
        self.assertNotIn("self-review", prompt)
        for needle in ("health", "--run-log", "exits 5", "on-call-shift"):
            self.assertTrue(needle in ops, needle)


if __name__ == "__main__":
    unittest.main()
