"""Behavioral tests for contact identity and per-contact erase (fake data only)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "contacts.py"
KEY = "k" * 64

CONTACTS = """contacts:
  # Ana's entry
  c-0001:
    label: "Ana Exemplo"
    category: friends
    match: ["ana@example.com", "ana.work@example.com"]
  c-0010:
    label: "Beto Exemplo"
    category: friends
    match: ["beto@example.com"]
"""


def profile(blocks: str, pooled: str, exemplars: str, provenance: str) -> str:
    return (f"# Profile: global / all\n\n- level: global\n\n## Measured per source\n\n{blocks}\n"
            "## Pooled\n\n| Field | Value | contacts |\n|---|---|---|\n"
            f"{pooled}\n## Exemplars\n\n{exemplars}\n## Rules\n\n- sign with 'abs' (ledger: 4)\n\n"
            "## Provenance\n\n| source | learned_at | messages | contacts |\n|---|---|---|---|\n"
            f"{provenance}")


def block(src: str, contacts: str | None) -> str:
    row = f"| contacts (HMAC) | {contacts} |\n" if contacts is not None else ""
    return (f"### source: {src} · learned_at: 2026-12-20\n\n| Field | Value |\n|---|---|\n"
            f"| length_words | 9 / 20 |\n{row}\n")


class ContactsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg, self.state = Path(self.tmp.name, "cfg"), Path(self.tmp.name, "state")
        for d in ("profiles/categories", "profiles/contacts"):
            (self.cfg / d).mkdir(parents=True)
        (self.state / "outbox").mkdir(parents=True)
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
        (self.state / "optout.jsonl").write_text("", encoding="utf-8")
        self.a, self.b = self.hmac("c-0001"), self.hmac("c-0010")

    def run_cli(self, *args, stdin="", key=KEY):
        env = {k: v for k, v in os.environ.items() if not k.startswith("OWNER_STYLE_DRAFTER")}
        if key:
            env["OWNER_STYLE_DRAFTER_HMAC_KEY"] = key
        p = subprocess.run([sys.executable, str(SCRIPT), *args, "--config-dir", str(self.cfg),
                            "--state-dir", str(self.state)], input=stdin, env=env,
                           capture_output=True, text=True, check=False)
        return p.returncode, json.loads(p.stdout) if p.stdout else None, p.stderr

    def hmac(self, cid):
        rc, out, err = self.run_cli("hmac", "--contact-id", cid)
        self.assertEqual(rc, 0, err)
        return out["contact_hmac"]

    def snapshot(self):
        return {str(p): p.read_bytes() for p in Path(self.tmp.name).rglob("*") if p.is_file()}

    def seed(self):
        g = profile(block("gmail", f"{self.a}, {self.b}") + block("slack", self.b)
                    + block("discord", None),
                    f"| length | 9 / 20 | {self.a}, {self.b} |\n",
                    f"1. oi, fechado (source: gmail; contact: {self.a})\n   segunda linha da ana\n"
                    f"2. bora (source: slack; contact: {self.b})\n3. sem dono (source: gmail)\n",
                    f"| gmail | 2026-12-20 | 5 | {self.a}, {self.b} |\n"
                    f"| slack | 2026-12-20 | 3 | {self.b} |\n| discord | 2026-12-20 | 2 |  |\n")
        (self.cfg / "profiles/global.md").write_text(g, encoding="utf-8")
        for cid in ("c-0001", "c-0010"):
            (self.cfg / f"profiles/contacts/{cid}.md").write_text("x\n", encoding="utf-8")
        for h in (self.a, self.b):
            (self.state / f"outbox/20261220-{h}.md").write_text("draft\n", encoding="utf-8")
        (self.state / "ledger.jsonl").write_text(
            "".join(json.dumps({"ts": "t", "contact_hmac": h}) + "\n"
                    for h in (self.a, self.b, self.a)), encoding="utf-8")
        (self.state / "edits-ledger.md").write_text(
            f"# Edits\n\n- 1 {self.a} shorter\n  detail about ana\n- 2 c-0010 no emoji\n",
            encoding="utf-8")

    def test_one_person_with_two_addresses_has_one_identity(self):
        rc, one, _ = self.run_cli("resolve", stdin="ANA@example.com\n")
        rc2, two, _ = self.run_cli("resolve", stdin="ana.work@example.com\n")
        self.assertEqual((rc, rc2), (0, 0))
        self.assertEqual(one, two)
        self.assertNotEqual(self.a, self.b)

    def test_message_without_fully_known_recipients_is_not_attributable(self):
        for stdin in ("", "\n", "stranger@example.com\n", "ana@example.com\nstranger@example.com\n"):
            with self.subTest(stdin=stdin):
                rc, out, err = self.run_cli("resolve", stdin=stdin)
                self.assertEqual((rc, out["attributable"], out["contacts"]), (2, False, []))
                self.assertNotIn("example.com", json.dumps(out) + err)

    def test_missing_or_short_key_is_an_error(self):
        for key in (None, "short"):
            rc, _, err = self.run_cli("hmac", "--contact-id", "c-0001", key=key)
            self.assertEqual(rc, 1)
            self.assertEqual(json.loads(err)["error"], "bad_input")

    def test_plan_changes_nothing(self):
        self.seed()
        before = self.snapshot()
        rc, out, _ = self.run_cli("erase", "--contact-id", "c-0001")
        self.assertEqual((rc, out["applied"]), (0, False))
        self.assertEqual(self.snapshot(), before)

    def test_erase_removes_one_contact_everywhere_and_keeps_the_other(self):
        self.seed()
        rc, out, err = self.run_cli("erase", "--contact-id", "c-0001", "--apply")
        self.assertEqual((rc, out["remaining"]), (0, []), err)
        g = (self.cfg / "profiles/global.md").read_text(encoding="utf-8")
        self.assertNotIn(self.a, g)
        self.assertNotIn("segunda linha da ana", g)
        self.assertNotIn("sem dono", g)                       # unverifiable exemplar
        self.assertNotIn("### source: gmail", g)
        self.assertNotIn("### source: discord", g)            # no contact list
        self.assertIn("### source: slack", g)
        self.assertIn("bora", g)
        self.assertIn("sign with 'abs'", g)
        self.assertIn(f"| length | stale: relearn | {self.b} |", g)
        self.assertNotIn("| gmail | 2026-12-20", g)
        self.assertIn("| slack | 2026-12-20", g)
        everything = "".join(k + v.decode() for k, v in self.snapshot().items())
        for gone in (self.a, "c-0001", "ana@example.com", "Ana Exemplo", "detail about ana"):
            self.assertNotIn(gone, everything)
        for kept in ("c-0010.md", "beto@example.com", f"20261220-{self.b}.md", "no emoji"):
            self.assertIn(kept, everything)
        self.assertEqual((self.cfg / "contacts.yaml").stat().st_mode & 0o777, 0o600)

    def test_contact_that_opted_out_stays_recognizable(self):
        self.seed()
        line = json.dumps({"contact_id": "c-0001", "ai_disabled": True, "ts": "t"}) + "\n"
        (self.state / "optout.jsonl").write_text(line, encoding="utf-8")
        rc, out, _ = self.run_cli("erase", "--contact-id", "c-0001", "--apply")
        self.assertEqual((rc, out["contact_entries_kept_for_optout"]), (0, ["c-0001"]))
        self.assertEqual((self.state / "optout.jsonl").read_text(encoding="utf-8"), line)
        rc, out, _ = self.run_cli("resolve", stdin="ana@example.com\n")
        self.assertEqual((rc, out["contacts"][0]["contact_id"]), (0, "c-0001"))
        self.assertFalse((self.cfg / "profiles/contacts/c-0001.md").exists())

    def test_contact_list_in_another_format_is_not_trusted(self):
        text = profile(block("gmail", "0198f7c869f8358b"), "| length | 9 | 0198f7c869f8358b |\n",
                       "none\n", "| gmail | 2026-12-20 | 5 | 0198f7c869f8358b |\n")
        (self.cfg / "profiles/global.md").write_text(text, encoding="utf-8")
        rc, _, _ = self.run_cli("erase", "--contact-id", "c-0001", "--apply")
        g = (self.cfg / "profiles/global.md").read_text(encoding="utf-8")
        self.assertEqual(rc, 0)
        self.assertNotIn("0198f7c869f8358b", g)
        self.assertIn("| length | stale: relearn |", g)

    def test_erase_all_keeps_only_optouts(self):
        self.seed()
        line = json.dumps({"contact_id": "c-0010", "ai_disabled": True, "ts": "t"}) + "\n"
        (self.state / "optout.jsonl").write_text(line, encoding="utf-8")
        rc, out, _ = self.run_cli("erase", "--contact-id", "all", "--apply", key=None)
        self.assertEqual((rc, out["remaining"]), (0, []))
        self.assertEqual(sorted(Path(k).name for k in self.snapshot()),
                         ["contacts.yaml", "optout.jsonl"])
        text = (self.cfg / "contacts.yaml").read_text(encoding="utf-8")
        self.assertIn("beto@example.com", text)
        self.assertNotIn("ana@example.com", text)

    def test_bad_state_aborts_before_any_change(self):
        cases = {"ledger.jsonl": "not json\n", "optout.jsonl": "not json\n"}
        for name, bad in cases.items():
            with self.subTest(name=name):
                self.seed()
                (self.state / "optout.jsonl").write_text("", encoding="utf-8")
                (self.state / name).write_text(bad, encoding="utf-8")
                before = self.snapshot()
                rc, _, _ = self.run_cli("erase", "--contact-id", "c-0001", "--apply")
                self.assertEqual(rc, 1)
                self.assertEqual(self.snapshot(), before)

    def test_unknown_or_unsafe_id_changes_nothing(self):
        self.seed()
        before = self.snapshot()
        for cid in ("c-9999", "../global", ""):
            with self.subTest(cid=cid):
                rc, _, _ = self.run_cli("erase", "--contact-id", cid, "--apply")
                self.assertEqual(rc, 1)
        self.assertEqual(self.snapshot(), before)

    def test_leftover_mention_is_reported(self):
        self.seed()
        p = self.cfg / "profiles/global.md"
        p.write_text(p.read_text(encoding="utf-8").replace("sign with 'abs'", "c-0001: use 'abs'"),
                     encoding="utf-8")
        rc, out, _ = self.run_cli("erase", "--contact-id", "c-0001", "--apply")
        self.assertEqual((rc, out["remaining"]), (2, ["global.md"]))


if __name__ == "__main__":
    unittest.main()
