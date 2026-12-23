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
            f"# Edits\n\n- 1 {self.a} shorter\n  detail one\n- 2 c-0010 no emoji\n"
            f"\n## {self.a}\n\n- under her heading\n",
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
        for gone in (self.a, "c-0001", "ana@example.com", "Ana Exemplo", "Ana's entry", "detail one", "under her heading"):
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
        self.assertEqual((rc, out["remaining"]), (2, ["profiles/global.md"]))
        p.write_text(p.read_text(encoding="utf-8").replace("c-0001: use", "use"), encoding="utf-8")
        rc, out, _ = self.run_cli("erase", "--contact-id", "c-0001", "--apply")  # can confirm
        self.assertEqual((rc, out["contact_entries_removed"]), (0, 1))

    # Independent review of aedd14d5: each case below used to exit 0 or lose other data.
    def erase_ana(self, **kw):
        return self.run_cli("erase", "--contact-id", "c-0001", "--apply", **kw)

    def test_comment_inside_entry_does_not_move_the_address(self):
        (self.cfg / "contacts.yaml").write_text(
            'contacts:\n  c-0010:\n    match: ["beto@example.com"]\n    notes:\n'
            '      c-0001: formal\n  c-0001:\n    label: "Ana"\n  # work address\n'
            '    match: ["ana@example.com"]\n', encoding="utf-8")
        rc, out, _ = self.erase_ana()
        # The nested key that equals the id belongs to Beto: kept, and reported.
        self.assertEqual((rc, out["remaining"]), (2, ["contacts.yaml"]))
        (self.cfg / "contacts.yaml").write_text(
            (self.cfg / "contacts.yaml").read_text(encoding="utf-8").replace(
                "      c-0001: formal", "      tone: formal"), encoding="utf-8")
        self.assertEqual(self.erase_ana()[0], 0)
        text = (self.cfg / "contacts.yaml").read_text(encoding="utf-8")
        self.assertNotIn("ana@example.com", text)
        self.assertNotIn("work address", text)
        self.assertIn("tone", text)
        rc, out, _ = self.run_cli("resolve", stdin="beto@example.com\n")
        self.assertEqual((rc, out["contacts"][0]["contact_id"]), (0, "c-0010"))

    def test_wrong_or_rotated_key_is_refused(self):
        self.seed()
        before = self.snapshot()
        rc, _, err = self.erase_ana(key="z" * 64)
        self.assertEqual((rc, json.loads(err)["error"]), (1, "bad_input"))
        self.assertEqual(self.snapshot(), before)

    def test_records_in_the_older_hash_format_are_refused(self):
        (self.state / "ledger.jsonl").write_text('{"contact_hmac": "0198f7c8"}\n', encoding="utf-8")
        self.assertEqual(self.erase_ana()[0], 1)
        (self.state / "ledger.jsonl").unlink()
        (self.state / "outbox/20261220-0198f7c8.md").write_text("draft\n", encoding="utf-8")
        self.assertEqual(self.erase_ana()[0], 1)

    def test_drafts_in_subfolders_other_suffixes_and_uppercase_are_erased(self):
        self.seed()
        (self.state / "outbox/sent").mkdir()
        for name in (f"sent/1-{self.a}.md", f"2-{self.a}.txt", f"3-{self.a.upper()}.md"):
            (self.state / "outbox" / name).write_text("x\n", encoding="utf-8")
        with open(self.state / "ledger.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"contact_hmac": self.a.upper()}) + "\n")
        rc, out, err = self.erase_ana()
        self.assertEqual((rc, out["remaining"], out["ledger_lines"]), (0, [], 3), err)
        self.assertNotIn(self.a, "".join(k + v.decode() for k, v in self.snapshot().items()).lower())

    def test_trace_in_an_unexpected_file_is_reported_without_naming_the_contact(self):
        for name, text in (("notes.txt", "ANA@example.com"), ("profiles/old.bak", "Ana Exemplo"),
                           ("profiles/contacts/old/c-0001.txt", "x")):
            with self.subTest(name=name):
                p = self.cfg / name
                p.parent.mkdir(exist_ok=True)
                p.write_text(text, encoding="utf-8")
                rc, out, err = self.erase_ana()
                self.assertEqual((rc, len(out["remaining"])), (2, 1))
                self.assertNotIn("c-0001", out["remaining"][0])
                self.assertNotIn("xample", json.dumps(out["remaining"]) + err)
                p.unlink()

    def test_draft_to_someone_else_that_names_the_contact_is_reported_not_deleted(self):
        p = self.state / f"outbox/1-{self.b}.md"
        p.write_text("Beto, fala com ana@example.com\n", encoding="utf-8")
        rc, out, _ = self.erase_ana()
        self.assertEqual((rc, out["files_deleted"], len(out["remaining"])), (2, 0, 1))
        self.assertTrue(p.exists())

    def test_symbolic_links_are_refused(self):
        outside = Path(self.tmp.name, "outside")
        outside.mkdir()
        (outside / "note.md").write_text("precious", encoding="utf-8")
        for link in (self.cfg / "profiles/linked", self.cfg / "contacts.yaml.tmp"):
            with self.subTest(link=link.name):
                link.symlink_to(outside if link.name == "linked" else outside / "note.md")
                before = self.snapshot()
                self.assertEqual(self.run_cli("erase", "--contact-id", "all", "--apply")[0], 1)
                self.assertEqual(self.snapshot(), before)
                link.unlink()

    def test_failure_part_way_has_its_own_code_and_can_be_repeated(self):
        self.seed()
        folder = self.state / "outbox"
        folder.chmod(0o500)
        self.addCleanup(folder.chmod, 0o700)
        if os.access(folder, os.W_OK):
            self.skipTest("running as root")
        rc, _, err = self.erase_ana()
        self.assertEqual((rc, json.loads(err)["error"]), (3, "partial"))
        folder.chmod(0o700)
        rc, out, _ = self.erase_ana()
        self.assertEqual((rc, out["remaining"]), (0, []))
        self.assertEqual([p for p in Path(self.tmp.name).rglob(".erase-*")], [])

    def test_nested_bullets_stay_in_their_exemplar(self):
        text = profile(block("slack", self.b), f"| length | 9 | {self.b} |\n",
                       f"1. segue lista:\n   - item um\n   - item dois (contact: {self.b})\n",
                       f"| slack | 2026-12-20 | 3 | {self.b} |\n")
        p = self.cfg / "profiles/global.md"
        p.write_text(text, encoding="utf-8")
        self.assertEqual(self.erase_ana()[0], 0)
        self.assertEqual(p.read_text(encoding="utf-8"), text)

    def test_edit_entry_without_a_contact_is_flagged(self):
        (self.state / "edits-ledger.md").write_text("- nunca usar apelido\n", encoding="utf-8")
        rc, out, _ = self.erase_ana()
        self.assertEqual((rc, out["unverifiable_edit_entries"]), (2, 1))

    def test_malformed_contacts_are_refused_without_leaking(self):
        for body in ('  c-0001:\n    match: ana@example.com\n', "  c-0001:\n    match: 55119\n",
                     '  c-a:\n    match: ["a@example.com"]\n  C-A:\n    match: ["b@example.com"]\n',
                     "  c-0001:\n    match:\n# x\n    bad ana@example.com\n"):
            with self.subTest(body=body):
                (self.cfg / "contacts.yaml").write_text("contacts:\n" + body, encoding="utf-8")
                for args in (("resolve",), ("erase", "--contact-id", "c-0001")):
                    rc, _, err = self.run_cli(*args, stdin="x\n")
                    self.assertEqual((rc, json.loads(err)["error"]), (1, "bad_input"))
                    self.assertNotIn("example.com", err)


if __name__ == "__main__":
    unittest.main()
