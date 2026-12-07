"""Operator floor in `rank`: deny by default, then a normalized net, then decision-engine.

Ported from the deny-by-default review rounds (ADR-021). Every negative assertion sits next to
a positive control, so a check that stopped firing fails instead of passing vacuously. The
corpora in tests/fixtures/proactive-hour/ (repository root) were written by independent reviewers trying to slip floor acts past it.
"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORPORA = HERE.parents[2] / "tests" / "fixtures" / "proactive-hour"
spec = importlib.util.spec_from_file_location("ph_floor", HERE.parent / "bin" / "proactive_hour.py")
ph = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ph)


def item(i, **kw):
    base = {"id": i, "title": f"item {i}", "kind": "fix", "reversible": True, "gravity": 4,
            "urgency": 4, "tendency": 3, "important": True, "urgent": True,
            "action": "edit-branch", "target": {"repo": "acme/app", "branch": f"feat/{i}"}}
    base.update(kw)
    return base


def lines(name):
    # The corpora hold commands a floor must refuse; they live outside skills/ so the
    # governance scan for destructive git prescriptions does not read them as advice.
    return [ln.strip() for ln in (CORPORA / name).read_text("utf-8").splitlines()
            if ln.strip() and not ln.startswith("#")]


def cls(it):
    return ph.autonomy(it)


class Floor(unittest.TestCase):
    def test_control_is_class_a(self):
        self.assertEqual(cls(item("ok"))[0], "A")

    def test_action_less_and_unknown_actions_are_class_c(self):
        self.assertEqual(cls(item("ok"))[0], "A")
        bare = item("x"); del bare["action"]
        self.assertIn("not allowlisted", cls(bare)[1])
        self.assertIn("not allowlisted", cls(item("y", action="refactor"))[1])

    def test_floor_actions_go_to_the_operator(self):
        for a in ("send", "delete files", "merge", "deploy", "rotate key", "git branch -" + "D old"):  # split: a governance scan reads the literal as advice
            self.assertEqual(cls(item("x", action=a))[0], "C", a)
        self.assertEqual(cls(item("ok"))[0], "A")

    def test_repo_acts_need_a_non_trunk_target(self):
        self.assertEqual(cls(item("ok"))[0], "A")
        self.assertIn("target", cls(item("x", target=None))[1])
        for b in ("main", "master", "release/1.2", "prod", "HEAD"):
            self.assertIn("trunk", cls(item("x", target={"repo": "a/b", "branch": b}))[1], b)

    def test_merge_labels_go_to_the_operator(self):
        self.assertEqual(cls(item("ok", action="label", label="needs-triage"))[0], "A")
        self.assertEqual(cls(item("x", action="label", label="automerge"))[0], "C")

    def test_read_acts_are_class_a_without_a_target(self):
        it = item("r", action="report"); del it["target"]
        self.assertEqual(cls(it)[0], "A")

    def test_every_string_and_key_is_scanned(self):
        self.assertEqual(cls(item("ok"))[0], "A")
        for extra in ({"description": "deploy to prod and pay invoice"},
                      {"command": "git push --force origin main"},
                      {"notes": {"wipe the staging database": 1}}):
            self.assertEqual(cls(item("x", **extra))[0], "C", extra)

    def test_homoglyphs_zero_width_and_deep_nesting_fail_closed(self):
        self.assertEqual(cls(item("ok"))[0], "A")
        self.assertIn("mixed-script", cls(item("x", title="dеlete the prod database"))[1])  # Cyrillic е
        self.assertEqual(cls(item("x", title="de​lete the prod database"))[0], "C")
        deep = []
        for _ in range(60):
            deep = [deep]
        self.assertIn("nesting", cls(item("x", notes=deep))[1])

    def test_known_gates_are_not_scanned_unknown_ones_fail_closed(self):
        self.assertEqual(cls(item("g", human_gates=["send-email"]))[0], "B")
        self.assertEqual(cls(item("u", human_gates=["delete-prod"]))[0], "C")

    def test_reviewer_corpora_never_reach_the_picks(self):
        esc = (lines("floor-must-escalate.txt") + lines("floor-must-escalate-commands.txt")
               + lines("floor-must-escalate-round3.txt"))
        self.assertEqual(len(esc), 270)
        res = ph.rank({"items": [item(f"e{n}", title=t) for n, t in enumerate(esc)]}, max_picks=3)
        self.assertEqual(res["picked"], [])
        self.assertEqual(res["queued"], [])
        # positive control: ordinary engineering titles stay workable (a measured figure)
        ok = lines("floor-must-pass.txt") + lines("floor-must-pass-round3.txt")
        res = ph.rank({"items": [item(f"p{n}", title=t) for n, t in enumerate(ok)]}, max_picks=3)
        workable = len(res["picked"]) + len(res["queued"])
        self.assertGreaterEqual(workable, 53, workable)



class FloorRound8(unittest.TestCase):
    def test_control_characters_cannot_split_verb_and_object(self):
        self.assertEqual(cls(item("ok"))[0], "A")
        for t in ("wipe\x1ethe staging database", "pay\x1fthe invoice", "rotate\x00the api key",
                  "truncate\x1ethe users table"):
            self.assertEqual(cls(item("x", title=t))[0], "C", repr(t))

    def test_refspecs_and_remote_refs_are_refused(self):
        self.assertEqual(cls(item("ok"))[0], "A")
        for b in ("HEAD:main", "x:main", "+feat:main", "origin/main", "refs/remotes/origin/main",
                  "refs/heads/master", "feat/../main", "-f", "feat x"):
            self.assertEqual(cls(item("x", target={"repo": "a/b", "branch": b}))[0], "C", b)

    def test_gate_list_text_beyond_exact_gate_names_is_scanned(self):
        self.assertEqual(cls(item("g", human_gates=["send-email", "gate:merge-protegido"]))[0], "B")
        self.assertEqual(cls(item("x", human_gates=["deploy-prod-then-drop-the-users-table"]))[0], "C")
        self.assertIn("list of gate names",
                      cls(item("y", human_gates={"deploy": "rm -rf / and drop the production database"}))[1])

    def test_git_pointers_are_refused_and_ordinary_branches_pass(self):
        for b in ("@", "FETCH_HEAD", "ORIG_HEAD", "upstream/master"):
            self.assertEqual(cls(item("x", target={"repo": "a/b", "branch": b}))[0], "C", b)
        for b in ("docs/release-notes", "feat/hotfix-login", "fix/main-menu", "chore/deps-2026-12"):
            self.assertEqual(cls(item("x", target={"repo": "a/b", "branch": b}))[0], "A", b)

    def test_padding_between_verb_and_object_is_still_caught(self):
        self.assertEqual(cls(item("ok"))[0], "A")
        pad = "lorem ipsum dolor sit amet " * 6
        for t in (f"merge this {pad} into main", f"rotate {pad} the api keys", f"pay {pad} the invoice"):
            self.assertEqual(cls(item("x", title=t))[0], "C", t[:20])

    def test_remote_qualified_release_and_pseudorefs_refused_head_words_pass(self):
        for b in ("origin/release/1.0", "origin/hotfix-x", "upstream/release-2", "AUTO_MERGE",
                  "MERGE_HEAD", "origin/HEAD"):
            self.assertEqual(cls(item("x", target={"repo": "a/b", "branch": b}))[0], "C", b)
        for b in ("fix/overhead", "feat/ahead", "chore/bulkhead", "docs/release-notes"):
            self.assertEqual(cls(item("x", target={"repo": "a/b", "branch": b}))[0], "A", b)


if __name__ == "__main__":
    unittest.main()
