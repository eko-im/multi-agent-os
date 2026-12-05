"""proactive-hour scenarios (stdlib unittest; no network, no model, no timer).

Every command a test runs is `sys.executable` itself, inside a TemporaryDirectory.
Run: python3 -m unittest discover -s skills/proactive-hour/tests -v
"""
import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bin"))
import proactive_hour as ph  # noqa: E402

PY = sys.executable


def _manifest(d, worlds):
    p = Path(d) / "worlds.json"
    p.write_text(json.dumps({"worlds": worlds}), encoding="utf-8")
    return str(p)


class Minds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = ph.load_catalog()

    def test_01_catalog_has_38_minds_numbered_in_order(self):
        self.assertEqual([m["n"] for m in self.cat["minds"]], list(range(1, 39)))

    def test_02_every_table_reference_resolves_to_a_catalog_mind(self):
        names = {m["name"] for m in self.cat["minds"]}
        for doms, opps in self.cat["oppositions"]:
            self.assertTrue(set(doms + opps) <= names)
        for mix in self.cat["phases"].values():
            self.assertTrue(set(mix) <= names)
        self.assertTrue(set(self.cat["tasks"].values()) <= names)

    def test_03_every_task_and_phase_gives_at_most_3_dominant_plus_1_distinct_opposite(self):
        for task in self.cat["tasks"]:
            for phase in ph.PHASES:
                r = ph.select_minds(task, phase, self.cat)
                dom = [m["name"] for m in r["dominant"]]
                self.assertTrue(1 <= len(dom) <= 3, (task, phase))
                self.assertEqual(len(dom), len(set(dom)))
                self.assertNotIn(r["opposite"]["name"], dom)

    def test_04_task_key_mind_leads_outside_p0(self):
        r = ph.select_minds("message", "act", self.cat)
        self.assertEqual(r["dominant"][0]["name"], "Comunicadora")

    def test_05_p0_starts_by_stanching(self):
        r = ph.select_minds("code", "p0", self.cat)
        self.assertEqual([m["name"] for m in r["dominant"]][0], "Calma (zen sob pressão)")

    def test_06_opposite_comes_from_the_opposition_table(self):
        r = ph.select_minds("review", "observe", self.cat)  # Crítica -> Cooperativa
        self.assertEqual(r["opposite"]["name"], "Cooperativa")
        self.assertEqual(r["opposite"]["balances"], "Crítica")

    def test_07_unknown_task_or_phase_fails_closed(self):
        with self.assertRaises(ph.UsageError):
            ph.select_minds("anything", "act", self.cat)
        with self.assertRaises(ph.UsageError):
            ph.select_minds("code", "sleep", self.cat)

    def test_08_selection_is_deterministic(self):
        a = ph.select_minds("security", "decide", self.cat)
        b = ph.select_minds("security", "decide", ph.load_catalog())
        self.assertEqual(a, b)

    def test_09_catalog_carries_no_ticket_ids_or_addresses(self):
        text = ph.MINDS_FILE.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"\bt\d{3}u\b", text))
        self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text))

    def test_10_broken_catalog_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "minds.md"
            p.write_text("| # | Mente |\n|---|---|\n| 1 | X |\n", encoding="utf-8")
            with self.assertRaises(ph.UsageError):
                ph.load_catalog(p)


class Inventory(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.d = self._d.name
        self.logs = Path(self.d) / "logs"
        self.logs.mkdir()
        (self.logs / "a.log").write_text("x", encoding="utf-8")
        self.state = str(Path(self.d) / "state.json")

    def tearDown(self):
        self._d.cleanup()

    def _quiet(self):
        return [{"id": "logs", "kind": "path", "path": str(self.logs)},
                {"id": "chat", "kind": "declared", "status": "AUSENTE", "reason": "no connector"}]

    def test_11_manifest_errors_fail_closed(self):
        bad = [[], [{"id": "x", "kind": "magic"}], [{"id": "x", "kind": "command", "argv": "ls"}],
               [{"id": "x", "kind": "declared", "status": "MAYBE"}],
               [{"id": "x", "kind": "declared", "status": "OK"}] * 2]
        for worlds in bad:
            with self.assertRaises(ph.UsageError, msg=worlds):
                ph.load_manifest(_manifest(self.d, worlds))

    def test_12_each_world_gets_one_of_three_statuses(self):
        worlds = self._quiet() + [
            {"id": "gone", "kind": "path", "path": str(Path(self.d) / "nope")},
            {"id": "nobin", "kind": "command", "argv": ["definitely-not-installed-xyz"]},
            {"id": "fails", "kind": "command", "argv": [PY, "-c", "import sys; sys.exit(3)"]},
        ]
        out = ph.inventory(_manifest(self.d, worlds), None, False)
        got = {w["id"]: w["status"] for w in out["worlds"]}
        self.assertEqual(got, {"logs": "OK", "chat": "AUSENTE", "gone": "AUSENTE",
                               "nobin": "AUSENTE", "fails": "DEGRADED"})
        self.assertEqual(out["counts"], {"OK": 1, "DEGRADED": 1, "AUSENTE": 3})

    def test_13_no_delta_and_no_items_is_silent(self):
        m = _manifest(self.d, self._quiet())
        first = ph.inventory(m, self.state, True)
        self.assertTrue(first["delta"])
        self.assertEqual(first["verdict"], "ACT")
        second = ph.inventory(m, self.state, True)
        self.assertFalse(second["delta"])
        self.assertEqual(second["verdict"], "SILENT")
        self.assertEqual(second["previous_hash"], first["state_hash"])

    def test_14_a_changed_world_is_named_in_the_delta(self):
        m = _manifest(self.d, self._quiet())
        ph.inventory(m, self.state, True)
        (self.logs / "b.log").write_text("y", encoding="utf-8")
        out = ph.inventory(m, self.state, True)
        self.assertTrue(out["delta"])
        self.assertEqual(out["changed_worlds"], ["logs"])

    def test_15_no_write_state_leaves_no_file(self):
        ph.inventory(_manifest(self.d, self._quiet()), self.state, False)
        self.assertFalse(os.path.exists(self.state))

    def test_16_command_items_are_listed_but_raw_output_never_is(self):
        rows = [{"number": 7, "title": "fix x", "body": "CANARY-RAW-OUTPUT"}]
        code = f"import json; print(json.dumps({rows!r}))"
        w = [{"id": "prs", "kind": "command", "argv": [PY, "-c", code], "items": True}]
        out = ph.inventory(_manifest(self.d, w), None, False)
        self.assertEqual(out["eligible_items"], [{"world": "prs", "id": "7", "title": "fix x"}])
        self.assertNotIn("CANARY-RAW-OUTPUT", json.dumps(out))
        self.assertEqual(out["verdict"], "ACT")

    def test_17_non_json_items_output_is_degraded(self):
        w = [{"id": "prs", "kind": "command", "argv": [PY, "-c", "print('hi')"], "items": True}]
        out = ph.inventory(_manifest(self.d, w), None, False)
        self.assertEqual(out["worlds"][0]["status"], "DEGRADED")

    def test_18_compass_is_composed_and_flags_become_items(self):
        graph = {"items": [{"id": "branch:a", "title": "a", "status": "stale", "flags": ["stale"]},
                           {"id": "pr:r#1", "title": "b", "status": "ok", "flags": []}],
                 "meta": {"unavailable": ["jira: acli not installed"]}}
        code = f"import json; print(json.dumps({graph!r}))"
        w = [{"id": "compass", "kind": "compass", "argv": [PY, "-c", code]}]
        out = ph.inventory(_manifest(self.d, w), None, False)
        self.assertEqual(out["worlds"][0]["status"], "DEGRADED")
        self.assertEqual([i["id"] for i in out["eligible_items"]], ["branch:a"])

    def test_23_new_items_lists_only_items_unseen_last_cycle(self):
        state = Path(self.d) / "items.json"
        state.write_text(json.dumps([{"number": 1, "title": "a"}]), encoding="utf-8")
        code = f"import json; print(open({str(state)!r}).read())"
        m = _manifest(self.d, [{"id": "prs", "kind": "command", "argv": [PY, "-c", code], "items": True}])
        self.assertEqual(ph.inventory(m, self.state, True)["new_items"], ["prs:1"])
        state.write_text(json.dumps([{"number": 1, "title": "a"}, {"number": 2, "title": "b"}]),
                         encoding="utf-8")
        out = ph.inventory(m, self.state, True)
        self.assertEqual(out["new_items"], ["prs:2"])
        self.assertEqual(len(out["eligible_items"]), 2)

    def test_19_timeout_is_degraded(self):
        w = [{"id": "slow", "kind": "command", "timeout": 1,
              "argv": [PY, "-c", "import time; time.sleep(5)"]}]
        out = ph.inventory(_manifest(self.d, w), None, False)
        self.assertEqual(out["worlds"][0]["status"], "DEGRADED")

    def test_20_path_probe_never_reads_content(self):
        (self.logs / "a.log").write_text("z", encoding="utf-8")  # same size
        st = (self.logs / "a.log").stat()
        before = ph.probe({"id": "l", "kind": "path", "path": str(self.logs)})["fingerprint"]
        (self.logs / "a.log").write_text("q", encoding="utf-8")
        os.utime(self.logs / "a.log", ns=(st.st_atime_ns, st.st_mtime_ns))
        after = ph.probe({"id": "l", "kind": "path", "path": str(self.logs)})["fingerprint"]
        self.assertEqual(before, after)

    def test_21_cli_exit_codes(self):
        buf, err = io.StringIO(), io.StringIO()
        with redirect_stdout(buf), redirect_stderr(err):
            self.assertEqual(ph.main(["minds", "--task", "code", "--phase", "act"]), 0)
            self.assertEqual(ph.main(["inventory", "--worlds", str(Path(self.d) / "x.json")]), 2)
        self.assertIn("dominant", json.loads(buf.getvalue()))
        self.assertIn("error", err.getvalue())

    def test_22_example_manifest_in_references_is_valid(self):
        ex = Path(ph.__file__).resolve().parent.parent / "references" / "worlds.example.json"
        self.assertTrue(ph.load_manifest(str(ex)))


if __name__ == "__main__":
    unittest.main()
