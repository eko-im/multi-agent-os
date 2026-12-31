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
            f"{pooled}\n## Exemplars\n\n{exemplars}\n## Rules\n\n- sign with 'abs'\n\n"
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

    def test_erase_all_keeps_only_optouts_and_the_last_ids(self):
        self.seed()
        line = json.dumps({"contact_id": "c-0010", "ai_disabled": True, "ts": "t"}) + "\n"
        (self.state / "optout.jsonl").write_text(line, encoding="utf-8")
        rc, out, _ = self.run_cli("erase", "--contact-id", "all", "--apply", key=None)
        self.assertEqual((rc, out["remaining"]), (0, []))
        self.assertEqual(sorted(Path(k).name for k in self.snapshot()),
                         ["contacts.yaml", "last-contact-id", "last-edit-id", "optout.jsonl"])
        self.assertRegex((self.state / "last-edit-id").read_text(encoding="utf-8"), r"\A\d+\n\Z")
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
                left = out["remaining"] + out["label_only"]
                self.assertEqual((rc, len(left)), (2, 1))
                self.assertNotIn("c-0001", left[0])
                self.assertNotIn("xample", json.dumps(left) + err)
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
        self.assertEqual((rc, out["unverifiable_edit_entries"], out["contact_entries_removed"]),
                         (2, 1, 0))
        (self.state / "edits-ledger.md").write_text("- c-0010 nunca usar apelido\n", encoding="utf-8")
        self.assertEqual(self.erase_ana()[0], 0)                    # the owner can finish

    # Second independent review, of d2275113.
    def left(self, target="c-0001", *flags):
        rc, out, err = self.run_cli("erase", "--contact-id", target, "--apply", *flags)
        self.assertIsNotNone(out, err)
        return rc, out["remaining"] + out["label_only"]

    def test_all_reports_traces_in_a_kept_entry_and_stray_hashes(self):
        (self.state / "optout.jsonl").write_text(
            json.dumps({"contact_id": "c-0010", "ai_disabled": True}) + "\n", encoding="utf-8")
        book = CONTACTS + '    notes: "marido da ana@example.com"\n'
        (self.cfg / "contacts.yaml").write_text(book, encoding="utf-8")
        self.assertEqual(self.left("all"), (2, ["contacts.yaml"]))
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
        (self.state / "ledger.jsonl.1").write_text(json.dumps({"contact_hmac": self.a}), "utf-8")
        self.assertEqual(self.left("all"), (2, ["ledger.jsonl.1"]))

    def test_emphasis_accents_and_short_names_do_not_hide_a_mention(self):
        (self.cfg / "contacts.yaml").write_text(
            CONTACTS.replace("Ana Exemplo", "Jô"), encoding="utf-8")
        rules = self.cfg / "profiles/global.md"
        for text in ("_ana@example.com_", "_c-0001_: sign", "oi Jo\u0302!", "x-c-0001"):
            with self.subTest(text=text):
                rules.write_text(f"## Rules\n\n- {text}\n", encoding="utf-8")
                self.assertEqual(self.left(), (2, ["profiles/global.md"]))
        rules.unlink()
        (self.cfg / "ana@example.com_old.txt").write_text("", encoding="utf-8")
        (self.cfg / "beto@example.com.txt").write_text("c-0001", encoding="utf-8")
        rc, left = self.left()
        self.assertEqual((rc, len(left)), (2, 2))
        self.assertNotIn("example.com", json.dumps(left))

    def test_label_that_is_a_common_word_can_be_reviewed(self):
        (self.cfg / "contacts.yaml").write_text(
            CONTACTS.replace("Ana Exemplo", "Max").replace("Beto Exemplo", "Max Paulo"),
            encoding="utf-8")
        (self.cfg / "config.yaml").write_text("modes:\n  max: draft\n", encoding="utf-8")
        both = ["config.yaml", "contacts.yaml"]              # "Max" is also in "Max Paulo"
        self.assertEqual(self.left(), (2, both))
        self.assertEqual(self.left("c-0001", "--labels-reviewed"), (0, both))
        text = (self.cfg / "contacts.yaml").read_text(encoding="utf-8")
        self.assertNotIn("ana@example.com", text)
        self.assertIn("Max Paulo", text)

    def test_reviewed_labels_never_cover_an_address_or_id(self):
        (self.cfg / "notes.txt").write_text("ana@example.com", encoding="utf-8")
        self.assertEqual(self.left("c-0001", "--labels-reviewed"), (2, ["notes.txt"]))

    def test_unreadable_folder_is_refused(self):
        self.seed()
        folder = self.state / "outbox/sent"
        folder.mkdir()
        (folder / f"1-{self.a}.md").write_text("x", encoding="utf-8")
        folder.chmod(0)
        self.addCleanup(folder.chmod, 0o700)
        if os.access(folder, os.R_OK):
            self.skipTest("running as root")
        self.assertEqual(self.erase_ana()[0], 1)
        folder.chmod(0o700)
        self.assertTrue((self.cfg / "profiles/contacts/c-0001.md").exists())

    def test_folder_named_after_the_contact_is_reported(self):
        folder = self.state / f"outbox/{self.a}"
        folder.mkdir()
        (folder / f"1-{self.a}.md").write_text("x", encoding="utf-8")
        self.assertEqual(self.left(), (2, ["outbox/<contact>"]))

    def test_edit_layouts_keep_ownership(self):
        edits = self.state / "edits-ledger.md"
        cases = {  # text: (exit code, must be gone, must stay)
            f"## {self.a}\n\n### dia 20\n\nnunca A\n\n## {self.b}\n\nregra B\n": (0, "nunca A", "regra B"),
            f"- {self.a} sent:\n#promo segredo\n- c-0010 ok\n": (0, "segredo", "c-0010 ok"),
            "1. sem dono\n": (2, None, "sem dono"),
            "texto solto\n": (2, None, "texto solto"),
            "# Edits\n\nnunca chamar de Aninha\n": (2, None, "Aninha"),
            f"## {self.a}\n\n- nunca A\n- {self.b} regra B\n": (0, "nunca A", "regra B"),
            f"## {self.a}\n\n### igual ao c-0010\n\n- de quem\n": (2, None, "de quem"),
            f"## {self.a}\n\n- nunca Aninha, igual ao c-0010\n": (2, None, "nunca Aninha"),
            f"## {self.a}\n\n- beto@example.com: sem emoji\n": (2, None, "sem emoji"),
            f"## {self.a}\n\n{self.b} nunca abs\n": (0, None, "nunca abs"),
            f"- {self.b} never abs, same as c-0001\n": (2, None, "never abs"),
        }
        for text, (code, gone, stays) in cases.items():
            with self.subTest(text=text[:20]):
                (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
                edits.write_text(text, encoding="utf-8")
                self.assertEqual(self.erase_ana()[0], code)
                if code == 2:                    # still in doubt until the owner fixes it
                    self.assertEqual(self.erase_ana()[0], 2)
                now = edits.read_text(encoding="utf-8")
                self.assertIn(stays, now)
                if gone:
                    self.assertNotIn(gone, now)

    def test_exemplars_with_other_markers_and_sibling_indent(self):
        p = self.cfg / "profiles/global.md"
        p.write_text(profile(block("slack", self.b), f"| length | 9 | {self.b} |\n",
                             f"texto solto\n0) sem dono\n 1. da ana ({self.a})\n"
                             f" 2. do beto ({self.b})\n3) outro sem dono\n",
                             f"| slack | 2026-12-20 | 3 | {self.b} |\n"), encoding="utf-8")
        self.assertEqual(self.erase_ana()[0], 0)
        text = p.read_text(encoding="utf-8")
        self.assertIn("do beto", text)
        for gone in ("sem dono", "da ana", "texto solto"):
            self.assertNotIn(gone, text)

    def test_other_contacts_keep_their_source_text(self):
        beto = ('  c-0010:\n    match: ["011987654321", beto@example.com]\n    jurisdiction: NO\n'
                '    since: 007\n    label: "Beto \\ud83d\\ude00"\n')
        (self.cfg / "contacts.yaml").write_text(
            'contacts:\n  c-0001:\n    match: ["ana@example.com"]\n' + beto, encoding="utf-8")
        self.assertEqual(self.erase_ana()[0], 0)
        self.assertEqual((self.cfg / "contacts.yaml").read_text(encoding="utf-8"),
                         "contacts:\n" + beto)

    def test_repeated_contact_key_is_refused(self):
        path = self.cfg / "contacts.yaml"
        path.write_text(CONTACTS + '  c-0010:\n    match: ["other@example.com"]\n', encoding="utf-8")
        before = path.read_bytes()
        self.assertEqual(self.erase_ana()[0], 1)
        self.assertEqual(path.read_bytes(), before)

    def test_file_that_is_not_utf8_is_not_damaged(self):
        self.seed()
        with open(self.state / "ledger.jsonl", "ab") as fh:
            fh.write(json.dumps({"contact_hmac": self.b}).encode()[:-1] + b', "c": "n\xe3o"}\n')
        before = self.snapshot()
        self.assertEqual(self.erase_ana()[0], 1)
        self.assertEqual(self.snapshot(), before)

    def test_finder_cache_does_not_block_and_is_removed(self):
        self.seed()
        cache = self.state / "outbox/.DS_Store"
        cache.write_bytes(b"\0\0Bud1" + self.a.encode("utf-16-be"))
        self.assertEqual(self.left(), (0, []))
        self.assertFalse(cache.exists())

    def test_records_without_a_contact_are_refused_but_all_removes_them(self):
        draft, ledger = self.state / "outbox/2-unknown.md", self.state / "ledger.jsonl"
        draft.write_text("oi", encoding="utf-8")
        self.assertEqual(self.erase_ana()[0], 1)
        draft.unlink()
        ledger.write_text('{"contact_hmac": null}\n', encoding="utf-8")
        self.assertEqual(self.erase_ana()[0], 1)
        self.assertEqual(self.left("all"), (0, []))
        self.assertFalse(ledger.exists())
        draft.write_text("oi", encoding="utf-8")          # the address book is empty by now
        self.assertEqual(self.left("all"), (0, []))
        self.assertFalse(draft.exists())

    # Third independent review, of 48adb40d.
    def test_name_or_address_inside_another_label_is_reported(self):
        book = self.cfg / "contacts.yaml"
        for label, flags, code in (("Beto, marido da ana@example.com", ["--labels-reviewed"], 2),
                                   ("Beto (marido da Ana Exemplo)", [], 2)):
            with self.subTest(label=label):
                book.write_text(CONTACTS.replace("Beto Exemplo", label), encoding="utf-8")
                self.assertEqual(self.left("c-0001", *flags), (code, ["contacts.yaml"]))
                self.assertIn("c-0001", book.read_text(encoding="utf-8"))

    def test_reviewed_labels_never_cover_an_address_inside_the_label(self):
        (self.cfg / "contacts.yaml").write_text(
            CONTACTS.replace("Ana Exemplo", "Ana <ana@example.com>"), encoding="utf-8")
        (self.cfg / "notes.txt").write_text("falar com Ana <ana@example.com>", encoding="utf-8")
        self.assertEqual(self.left("c-0001", "--labels-reviewed"), (2, ["notes.txt"]))

    def test_label_wrapped_or_without_accents_is_found(self):
        (self.cfg / "contacts.yaml").write_text(
            CONTACTS.replace("Ana Exemplo", "José Ánimo"), encoding="utf-8")
        for text in ("- abs para José\n  Ánimo sempre\n", "- para jose animo: abs\n"):
            with self.subTest(text=text):
                (self.cfg / "profiles/global.md").write_text(text, encoding="utf-8")
                self.assertEqual(self.left(), (2, ["profiles/global.md"]))

    # Fourth independent review, of b5acb4f4.
    def test_rule_promoted_from_an_erased_edit_goes_with_it(self):
        self.seed()                                       # edit 1 is hers, edit 2 is not
        p = self.cfg / "profiles/global.md"
        p.write_text(p.read_text(encoding="utf-8").replace(
            "- sign with 'abs'",
            "- regra dela (ledger: 1, 7)\n- regra do beto (ledger: 2)\n- sem origem"), "utf-8")
        rc, out, err = self.erase_ana()
        self.assertEqual((rc, out["shared_profiles"]["global.md"]["rules"]), (0, 1), err)
        text = p.read_text(encoding="utf-8")
        self.assertNotIn("regra dela", text)
        self.assertIn("regra do beto", text)
        self.assertIn("sem origem", text)

    # Fifth independent review, of 27e175bb.
    def rules_case(self, edits, *rules, flags=()):
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
        (self.state / "edits-ledger.md").write_text(edits, encoding="utf-8")
        p = self.cfg / "profiles/global.md"
        p.write_text("## Rules\n\n" + "\n".join(rules) + "\n", encoding="utf-8")
        rc, out, err = self.run_cli("erase", "--contact-id", "c-0001", "--apply", *flags)
        self.assertIsNotNone(out, err)
        return rc, out, p.read_text(encoding="utf-8")

    def test_rule_of_a_deleted_edit_is_reported_until_fixed(self):
        rule = "- nunca Aninha (ledger: 5)"
        beto = f"- 6 {self.b} b\n"
        self.assertEqual(self.rules_case("- 5 nunca Aninha\n" + beto, rule)[0], 2)
        (self.state / "edits-ledger.md").write_text(beto, encoding="utf-8")   # owner deletes it
        for _ in range(2):
            rc, out, _ = self.erase_ana()
            self.assertEqual((rc, out["unverifiable_rules"], out["contact_entries_removed"]),
                             (2, 1, 0))
        rc, _, text = self.rules_case(f"- 5 {self.a} nunca Aninha\n" + beto, rule)
        self.assertEqual(rc, 0)
        self.assertNotIn("Aninha", text)

    def test_any_other_mention_of_the_ledger_waits_for_the_owner(self):
        edits = f"- 1 {self.a} a\n- 2 {self.b} b\n"
        for rule in ("- x (ledger: 1-2)", "- x (Ledger: 1)", "- x [ledger: 1]", "- x (ledgers: 1)",
                     "- x (ledger: 1; seen 2x)", "- see ledger entry 1", "- x (line 1 of the ledger)",
                     "- x (edits ledger, line 1)", "- x (`ledger`: 1)", "- x ledger no. 1",
                     "- x (Ledger: 1) (ledger: 2)", "- x\n  - y (Ledger: 1)\n  - z (ledger: 2)",
                     "- nunca citar o ledger do cliente (ledger: 2)", "- ledger interno no Q4",
                     "Nota: ledger 1", "- ok\n\n## Regras\n\n- x ledger: 1",
                     "- ok\n\n## Not me\n\n1. \"ledger\"\n2. \"abs\""):
            with self.subTest(rule=rule):
                rc, out, text = self.rules_case(edits, rule)
                self.assertEqual((rc, out["rules_to_review_in"], out["contact_entries_removed"]),
                                 (2, ["global.md"], 0))
                self.assertIn(rule, text)
                self.assertIn(self.a, (self.state / "edits-ledger.md").read_text(encoding="utf-8"))
                rc, out, text = self.rules_case(edits, rule, flags=["--rules-reviewed"])
                self.assertEqual((rc, out["contact_entries_removed"]), (0, 1))
                self.assertIn(rule, text)

    def test_reviewed_flag_does_not_accept_a_missing_edit(self):
        rc, out, _ = self.rules_case(f"- 1 {self.a} a\n", "- x (ledger: 9)",
                                     flags=["--rules-reviewed"])
        self.assertEqual((rc, out["rules_to_fix_in"]), (2, ["global.md"]))

    def test_exact_reference_decides_whatever_else_the_rule_says(self):
        edits = f"- 1 {self.a} a\n- 2 {self.b} b\n"
        for rule in ("- extra (ledger 2026 edition) (ledger: 1)",
                     "- extra\n  - sem emoji (Ledger: 2)\n  - curto (ledger: 1)"):
            with self.subTest(rule=rule):
                rc, out, text = self.rules_case(edits, rule)   # shown before it is deleted
                self.assertEqual((rc, out["rules_to_review_in"]), (2, ["global.md"]))
                self.assertIn(rule, text)
                rc, _, text = self.rules_case(edits, rule, flags=["--rules-reviewed"])
                self.assertEqual(rc, 0)
                self.assertNotIn("extra", text)

    def test_every_reference_is_checked_for_reused_and_missing_ids(self):
        edits = f"- 1 {self.a} a\n- 2 {self.a} b\n- 2 {self.b} c\n- 3 {self.b} d\n"
        for rule in ("- r\n  - x (ledger: 1, 2)\n  - y (ledger: 1)", "- x (ledger: 2) (ledger: 3)",
                     "- x (ledger: 9) (ledger: 3)", "- x (ledger: 9) (ledger: 1)"):
            with self.subTest(rule=rule):
                rc, out, text = self.rules_case(edits, rule, flags=["--rules-reviewed"])
                self.assertEqual((rc, out["rules_to_fix_in"]), (2, ["global.md"]))
                self.assertIn(rule, text)

    def test_utf16_and_utf32_first_word_and_non_latin_label_are_found(self):
        book = CONTACTS.replace("Ana Exemplo", "Łukasz Test")
        for enc in ("utf-16", "utf-16-le", "utf-16-be", "utf-32", "utf-32-le", "utf-32-be"):
            for text, field in (("ana@example.com is a friend", "remaining"),
                                ("oi Łukasz Test", "label_only")):
                for pad in (b"", b"\0"):
                    with self.subTest(enc=enc, text=text, pad=pad):
                        (self.cfg / "contacts.yaml").write_text(book, encoding="utf-8")
                        (self.cfg / "notes.txt").write_bytes(pad + text.encode(enc))
                        rc, out, _ = self.erase_ana()
                        self.assertEqual((rc, out[field]), (2, ["notes.txt"]))

    def test_id_that_may_be_a_common_word_needs_the_owner(self):
        template = (Path(__file__).resolve().parent.parent / "templates")
        for cid in ("contacts", "profiles", "outbox", "categories", "config", "ledger", "global",
                    "2026"):
            with self.subTest(cid=cid):
                (self.cfg / "contacts.yaml").write_text(
                    CONTACTS.replace("c-0001:", f"{cid}:"), encoding="utf-8")
                (self.cfg / "config.yaml").write_text(
                    (template / "config.default.yaml").read_text(encoding="utf-8"), "utf-8")
                (self.cfg / "profiles/global.md").write_text(
                    f"## Pooled\n\n| Field | Value | contacts |\n|---|---|---|\n"
                    f"| x | 1 | {self.b} |\n", encoding="utf-8")
                own = self.cfg / f"profiles/contacts/{cid}.md"
                own.write_text("x\n", encoding="utf-8")
                (self.state / "ledger.jsonl").write_text(
                    json.dumps({"contact_hmac": self.b}) + "\n", encoding="utf-8")
                (self.cfg / "outbox").mkdir(exist_ok=True)           # not the skill's own folder
                rc, out, err = self.run_cli("erase", "--contact-id", cid, "--apply")
                self.assertEqual((rc, out["remaining"]), (0 if cid == "2026" else 2, []), err)
                if cid == "outbox":
                    self.assertGreaterEqual(len(out["label_only"]), 2)   # both folders
                if rc:
                    rc, out, err = self.run_cli("erase", "--contact-id", cid, "--apply",
                                                "--labels-reviewed")
                self.assertEqual((rc, out["contact_entries_removed"]), (0, 1), (out, err))
                self.assertFalse(own.exists())
                self.assertIn("c-0010", (self.cfg / "contacts.yaml").read_text(encoding="utf-8"))

    def test_address_still_blocks_when_the_id_is_a_common_word(self):
        (self.cfg / "contacts.yaml").write_text(CONTACTS.replace("c-0001:", "contacts:"), "utf-8")
        (self.cfg / "notes.txt").write_text("ana@example.com", encoding="utf-8")
        rc, out, _ = self.run_cli("erase", "--contact-id", "contacts", "--apply",
                                  "--labels-reviewed")
        self.assertEqual((rc, out["remaining"]), (2, ["notes.txt"]))

    def test_label_with_underscore_in_a_file_name_is_found(self):
        for name in ("Ana_Exemplo.txt", "Ana Exemplo.txt", "ana__exemplo-2.txt"):
            with self.subTest(name=name):
                (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
                (self.cfg / name).write_text("x", encoding="utf-8")
                rc, out, _ = self.erase_ana()
                self.assertEqual((rc, len(out["label_only"])), (2, 1))
                self.assertNotIn("exemplo", json.dumps(out).lower())
                (self.cfg / name).unlink()

    def test_change_during_the_run_stops_it(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
        self.addCleanup(sys.path.pop, 0)
        import contacts
        from unittest import mock
        book = self.cfg / "contacts.yaml"
        shared, own = self.cfg / "profiles/global.md", self.cfg / "profiles/contacts/c-0001.md"
        optout, edits = self.state / "optout.jsonl", self.state / "edits-ledger.md"
        opted = '{"contact_id": "c-0001", "ai_disabled": true, "ts": "2026"}\n'
        real_tree, real_swap = contacts.Tree, contacts._replace_all
        # (file changed, text added, when): a rule in a profile that is not rewritten, the profile
        # about to be deleted, and an opt-out right after the first reading.
        for target, extra, late in ((shared, "- regra (ledger: 1)\n", False),
                                    (shared, "- regra (ledger: 1)\n", True),
                                    (own, "novo\n", False), (optout, opted, False)):
            with self.subTest(target=target.name, late=late):
                book.write_text(CONTACTS, encoding="utf-8")
                shared.write_text("## Rules\n\n- x\n", encoding="utf-8")
                own.write_text("x\n", encoding="utf-8")
                optout.write_text("", encoding="utf-8")
                edits.write_text(f"- 1 {self.a} a\n", encoding="utf-8")
                done = []

                def change():
                    if not done:
                        done.append(1)
                        with target.open("a", encoding="utf-8") as fh:
                            fh.write(extra)

                def tree(*roots):
                    t = real_tree(*roots)
                    if not late:
                        change()
                    return t

                def swap(writes):
                    real_swap(writes)
                    change()
                with mock.patch.object(contacts, "Tree", tree), \
                        mock.patch.object(contacts, "_replace_all", swap), \
                        mock.patch.dict(os.environ, {"OWNER_STYLE_DRAFTER_HMAC_KEY": "k" * 64}):
                    with self.assertRaises(contacts.Partial if late else contacts.InputError):
                        contacts.erase(self.cfg, self.state, "c-0001", True, False)
                self.assertIn("c-0001", book.read_text(encoding="utf-8"))
                self.assertIn(extra, target.read_text(encoding="utf-8"))
                self.assertEqual(own.exists(), not late)

    def write(self, path, text, *flags):
        return self.run_cli("write", "--path", path, *flags, stdin=text)

    def test_write_appends_replaces_and_creates(self):
        book, rows = self.cfg / "contacts.yaml", self.state / "optout.jsonl"
        book.write_text(CONTACTS, encoding="utf-8")
        self.assertEqual(self.write("contacts.yaml", '  c-0099:\n    label: "Novo"\n', "--append")[0], 0)
        self.assertIn("c-0099", book.read_text(encoding="utf-8"))
        row = '{"contact_id": "c-0099", "ai_disabled": true, "ts": "2026"}'
        self.assertEqual(self.write("optout.jsonl", row, "--append")[0], 0)
        self.assertEqual(rows.read_text(encoding="utf-8"), row + "\n")
        name = "profiles/categories/friends.md"
        rc, out, _ = self.write(name, "a\n", "--expect", "new")
        self.assertEqual(rc, 0)
        self.assertEqual(self.write(name, "b\n", "--expect", out["sha256"])[0], 0)
        self.assertEqual(self.write(name, "c\n", "--expect", out["sha256"])[0], 1)  # stale read
        self.assertEqual((self.cfg / name).read_text(encoding="utf-8"), "b\n")
        self.assertEqual((self.cfg / name).stat().st_mode & 0o777, 0o600)

    def test_write_refuses_bad_targets_and_erased_contacts(self):
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
        gone, new = "ab" * 32, ["--expect", "new"]

        def snapshot():
            return {f: f.read_bytes() for r in (self.cfg, self.state)
                    for f in r.rglob("*") if f.is_file()}
        for path, text, flags in (
                ("config.yaml", "x", new), ("../x.md", "x", new),
                ("profiles/contacts/c-7777.md", "x", new), (f"outbox/1-{gone}.md", "x", new),
                ("optout.jsonl", "x", new), ("optout.jsonl", "", ["--append"]),
                ("optout.jsonl", '{"contact_id": "c-7777", "ai_disabled": true}', ["--append"]),
                ("contacts.yaml", "  c-0098:\n    label: 5\n", ["--append"]),
                ("profiles/categories/x.md", f"x {gone}", new),
                ("profiles/categories/x.md", "x", []),
                ("profiles/categories/x.md", "x", ["--append", *new])):
            with self.subTest(path=path, flags=flags):
                before = snapshot()
                self.assertEqual(self.write(path, text, *flags)[0], 1)
                self.assertEqual(snapshot(), before)

    def test_write_accepts_every_documented_step(self):
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
        new, sent = ["--expect", "new"], "cd" * 32
        row = json.dumps({"contact_hmac": self.a, "mode": "draft", "sent_text_hash": sent})
        self.assertEqual(self.write("ledger.jsonl", row, *new)[0], 0)
        self.assertEqual(self.write("ledger.jsonl", row, "--append")[0], 0)
        self.assertEqual(self.write("ledger.jsonl", row.replace(self.a, sent), "--append")[0], 1)
        rule = "## Rules\n\n- curto (ledger: 1)\n"
        self.assertEqual(self.write("profiles/categories/x.md", rule, *new)[0], 1)  # no such edit
        self.assertEqual(self.write("edits-ledger.md", f"- 1 {self.a} curto\n", *new)[0], 0)
        self.assertEqual(self.write("profiles/categories/x.md", rule, *new)[0], 0)
        draft = f"outbox/20261231-{self.a}.md"
        rc, out, _ = self.write(draft, "oi", *new)
        self.assertEqual(self.write(draft, "", "--delete", "--expect", "0" * 64)[0], 1)
        self.assertEqual(self.write(draft, "", "--delete", "--expect", out["sha256"])[0], 0)
        self.assertFalse((self.state / draft).exists())
        book = (self.cfg / "contacts.yaml").read_bytes()
        self.assertEqual(self.write("contacts.yaml", "", "--delete", "--expect",
                                    __import__("hashlib").sha256(book).hexdigest())[0], 1)

    def test_write_keeps_contact_ids_unique_and_opted_out_entries(self):
        import hashlib
        book = self.cfg / "contacts.yaml"
        book.write_text(CONTACTS, encoding="utf-8")
        entry = '  c-0099:\n    match: ["%s@example.com"]\n'
        self.assertEqual(self.write("contacts.yaml", entry % "joao", "--append")[0], 0)
        self.assertEqual(self.write("contacts.yaml", entry % "maria", "--append")[0], 1)
        text = book.read_text(encoding="utf-8")
        self.assertNotIn("maria", text)
        sha = ["--expect", hashlib.sha256(book.read_bytes()).hexdigest()]
        self.write("optout.jsonl", '{"contact_id": "c-0099", "ai_disabled": true}', "--append")
        self.assertEqual(self.write("contacts.yaml", CONTACTS, *sha)[0], 1)
        self.assertEqual(book.read_text(encoding="utf-8"), text)

    def test_write_repairs_files_and_refuses_a_shared_address(self):
        import hashlib
        book, rows = self.cfg / "contacts.yaml", self.state / "optout.jsonl"

        def expect(p):
            return ["--expect", hashlib.sha256(p.read_bytes()).hexdigest()]
        book.write_text(CONTACTS, encoding="utf-8")
        same = '  c-0099:\n    match: ["ana@example.com"]\n'
        self.assertEqual(self.write("contacts.yaml", same, "--append")[0], 1)
        same_people = ["--restore", "c-0001", "--restore", "c-0010"]
        for broken, flags in ((CONTACTS + "  c-0099:\n    match: [5511999]\n", []),
                              ("\xff", same_people)):  # no id can be read, and 99 is reserved
            with self.subTest(broken=broken[-5:]):
                rows.write_text("", encoding="utf-8")
                book.write_bytes(broken.encode("latin-1"))
                if flags:
                    self.assertEqual(self.write("contacts.yaml", CONTACTS, *expect(book))[0], 1)
                self.assertEqual(self.write("contacts.yaml", CONTACTS, *expect(book), *flags)[0], 0)
                rows.write_text('{"contact_id": "c-0098", "ai_disabled": true, "ts": "1"}\n', "utf-8")
                book.write_bytes(broken.encode("latin-1"))
                rc, _, err = self.write("contacts.yaml", CONTACTS, *expect(book), *flags)
                self.assertEqual(rc, 1)
                self.assertIn("opted out", err)
        book.write_text(CONTACTS, encoding="utf-8")
        rows.unlink()
        new = '  c-0197:\n    label: "Novo"\n'
        self.assertEqual(self.write("contacts.yaml", new, "--append")[0], 0)      # nobody removed
        self.assertEqual(self.write("contacts.yaml", CONTACTS, *expect(book))[0], 1)
        p = self.cfg / "profiles/global.md"
        p.write_bytes(b"\xff\xfe")
        self.assertEqual(self.write("profiles/global.md", "ok", *expect(p))[0], 0)

    def test_write_refuses_an_edit_id_already_used(self):
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
        edits = self.state / "edits-ledger.md"
        self.assertEqual(self.write("edits-ledger.md", f"- 1 {self.a} x\n", "--expect", "new")[0], 0)
        self.assertEqual(self.write("edits-ledger.md", f"- 1 {self.b} y\n", "--append")[0], 1)
        self.assertEqual(self.write("edits-ledger.md", f"- 2 {self.b} y\n", "--append")[0], 0)
        edits.write_text(f"- 1 {self.a} x\n- 1 {self.b} y\n", encoding="utf-8")  # older conflict
        self.assertEqual(self.write("edits-ledger.md", f"- 3 {self.b} z\n", "--append")[0], 0)
        self.assertEqual(self.write("edits-ledger.md", f"- 1 {self.b} z\n", "--append")[0], 1)
        nested = f"- 4 {self.b} curto:\n  - 1 emoji a menos\n  - 5 linhas\n"
        self.assertEqual(self.write("edits-ledger.md", nested, "--append")[0], 0)  # not edit ids
        self.assertEqual(self.write("edits-ledger.md", f"- 5 {self.b} w\n", "--append")[0], 0)
        self.assertEqual(self.write("edits-ledger.md", f"- 5\u00a0{self.b} w\n", "--append")[0], 1)
        for path, code in (("(ledger: 5)", 0), ("(ledger: 6)", 1)):
            self.assertEqual(self.write(f"profiles/categories/k{code}.md",
                                        f"## Rules\n\n- r {path}\n", "--expect", "new")[0], code)

    def test_id_of_an_erased_edit_is_never_given_again(self):
        import hashlib
        edits, mark = self.state / "edits-ledger.md", self.state / "last-edit-id"
        rule = ("profiles/categories/k.md", "## Rules\n\n- r (ledger: 1)\n", "--expect", "new")
        for target in ("c-0001", "all"):
            with self.subTest(target=target):
                for f in (edits, mark):
                    f.unlink(missing_ok=True)
                (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
                self.write("edits-ledger.md", f"- 1 {self.a} x\n- 2 {self.a} y\n", "--expect", "new")
                self.assertEqual(self.run_cli("erase", "--contact-id", target)[0], 0)
                self.assertFalse(mark.exists())                       # a plan writes nothing
                self.assertEqual(self.run_cli("erase", "--contact-id", target, "--apply")[0], 0)
                self.assertEqual(mark.read_text(encoding="utf-8"), "2\n")
                (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
                how = ["--append"] if edits.exists() else ["--expect", "new"]
                rc, _, err = self.write("edits-ledger.md", f"- 1 {self.b} z\n", *how)
                self.assertEqual(rc, 1)
                self.assertIn("above 2", err)
                self.assertEqual(self.write("edits-ledger.md", f"- 3 {self.b} z\n", *how)[0], 0)
                self.assertEqual(self.write(*rule)[0], 1)             # the late rule stays out
        sha = hashlib.sha256(edits.read_bytes()).hexdigest()          # removed by a replacement
        self.assertEqual(self.write("edits-ledger.md", f"- 4 {self.b} w\n", "--expect", sha)[0], 0)
        self.assertEqual(self.write("edits-ledger.md", f"- 3 {self.b} z\n", "--append")[0], 1)

    def test_id_of_an_erased_contact_is_never_given_again(self):
        import hashlib
        book, mark = self.cfg / "contacts.yaml", self.state / "last-contact-id"
        entry = '  %s:\n    match: ["novo@example.com"]\n'
        late = (f"outbox/20261231-{self.a}.md", "oi", "--expect", "new")
        for target in ("c-0001", "all"):
            with self.subTest(target=target):
                mark.unlink(missing_ok=True)
                book.write_text(CONTACTS, encoding="utf-8")
                self.assertEqual(self.run_cli("erase", "--contact-id", target)[0], 0)
                self.assertFalse(mark.exists())                       # a plan writes nothing
                self.assertEqual(self.run_cli("erase", "--contact-id", target, "--apply")[0], 0)
                top = 1 if target == "c-0001" else 10
                self.assertEqual(mark.read_text(encoding="utf-8"), f"{top}\n")
                if target == "all":
                    book.write_text("contacts:\n", encoding="utf-8")
                for cid in ("c-0001", "c-1", "ana", "C-0050"):
                    self.assertEqual(self.write("contacts.yaml", entry % cid, "--append")[0], 1)
                self.assertEqual(self.write(*late)[0], 1)
                self.assertEqual(self.write("contacts.yaml", entry % "c-0011", "--append")[0], 0)
                self.assertEqual(self.write(*late)[0], 1)             # the late draft stays out
        mark.unlink()                                                 # removed by a replacement
        book.write_text(CONTACTS, encoding="utf-8")
        only_a = CONTACTS[:CONTACTS.index("  c-0010:")] if CONTACTS.index("c-0001") < \
            CONTACTS.index("c-0010") else 'contacts:\n  c-0001:\n    match: ["ana@example.com"]\n'
        sha = hashlib.sha256(book.read_bytes()).hexdigest()
        self.assertEqual(self.write("contacts.yaml", only_a, "--expect", sha)[0], 0)
        self.assertEqual(self.write("contacts.yaml", entry % "c-0010", "--append")[0], 1)

    def replace(self, path, text, *flags):
        import hashlib
        root = self.cfg if path.startswith(("contacts", "profiles")) else self.state
        sha = hashlib.sha256((root / path).read_bytes()).hexdigest()
        return self.write(path, text, "--expect", sha, *flags)

    ANA = '  c-0001:\n    match: ["ana@example.com"]\n'
    BIA = '  c-0002:\n    match: ["bia@example.com"]\n'

    def test_last_ledger_row_can_be_removed(self):
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
        for name, row in (("ledger.jsonl", json.dumps({"contact_hmac": self.a}) + "\n"),
                          ("edits-ledger.md", f"- 1 {self.a} x\n")):
            with self.subTest(name=name):
                self.assertEqual(self.write(name, "", "--expect", "new")[0], 1)
                self.assertEqual(self.write(name, row, "--expect", "new")[0], 0)
                self.assertEqual(self.write(name, "", "--append")[0], 1)
                self.assertEqual(self.replace(name, "")[0], 0)
                self.assertEqual((self.state / name).read_bytes(), b"")
                self.assertEqual(self.write(name, row.replace(" 1 ", " 2 "), "--append")[0], 0)
        self.assertEqual(self.erase_ana()[0], 0)

    def test_erased_id_does_not_return_through_metadata_or_a_repair(self):
        book = self.cfg / "contacts.yaml"
        for old in ("contacts:\n" + self.BIA + "    notes:\n      c-0001: x\n",
                    "contacts:\n" + self.BIA + "\tbroken\n"):
            with self.subTest(old=old):
                (self.state / "last-contact-id").write_text("1\n", encoding="utf-8")
                book.write_text(old, encoding="utf-8")
                new = "contacts:\n" + self.BIA + self.ANA
                self.assertEqual(self.replace("contacts.yaml", new)[0], 1)
                self.assertEqual(self.replace("contacts.yaml", new, "--restore", "c-0003")[0], 1)
                self.assertEqual(self.replace("contacts.yaml", "contacts:\n" + self.BIA)[0], 0)
                rc, _, err = self.write("contacts.yaml", self.ANA, "--append")
                self.assertEqual(rc, 1)
                self.assertIn("--restore", err)
                self.assertEqual(self.write("contacts.yaml", self.ANA, "--append",
                                            "--restore", "c-0001")[0], 0)

    def test_contact_with_records_is_not_dropped_by_a_replacement(self):
        book, both = self.cfg / "contacts.yaml", "contacts:\n" + self.ANA + self.BIA
        row = json.dumps({"contact_hmac": self.a}) + "\n"
        for path, text in ((self.state / "ledger.jsonl", row),
                           (self.state / "edits-ledger.md", "- 1 c-0001 x\n"),
                           (self.state / f"outbox/1-{self.a}.md", "oi\n"),
                           (self.cfg / "profiles/contacts/c-0001.md", "x\n"),
                           (self.cfg / "profiles/global.md", f"| x | 1 | {self.a} |\n")):
            for old in (both, both + "\tbroken\n"):
                with self.subTest(path=path.name, old=old):
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(text, encoding="utf-8")
                    book.write_text(old, encoding="utf-8")
                    rc, _, err = self.replace("contacts.yaml", "contacts:\n" + self.BIA)
                    self.assertEqual(rc, 1)
                    self.assertIn("erase", err)
                    self.assertEqual(book.read_text(encoding="utf-8"), old)
                    self.assertEqual(self.replace("contacts.yaml", both)[0], 0)
                    path.unlink()
                    self.assertEqual(self.replace("contacts.yaml", "contacts:\n" + self.BIA)[0], 0)

    def test_repair_that_loses_an_unreadable_entry_is_refused(self):
        book, one_left = self.cfg / "contacts.yaml", "contacts:\n" + self.ANA
        records = (("ledger.jsonl", '{"contact_hmac": "%s"}\n' % self.b),
                   ("edits-ledger.md", "- 1 c-0010 x\n"), (f"outbox/1-{self.b}.md", "oi\n"),
                   ("profiles/contacts/c-0010.md", "x\n"), ("profiles/global.md", f"| {self.b} |\n"))
        body = '    match: ["beto@example.com"]\n'
        for lost in ("  c-0010\n" + body, "  c-00\n\tx\n", "  c-001:\n" + body, body,
                     "  c-0001:\n" + body, "c-0010:\n" + body):
            for name, text in records:
                with self.subTest(lost=lost, name=name):
                    p = (self.cfg if name.startswith("profiles") else self.state) / name
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text(text, encoding="utf-8")
                    book.write_text(one_left + lost, encoding="utf-8")
                    self.assertEqual(self.replace("contacts.yaml", one_left)[0], 1)
                    self.assertEqual(book.read_text(encoding="utf-8"), one_left + lost)
                    fixed = one_left + '  c-0010:\n    match: ["beto@example.com"]\n'
                    rc, _, err = self.replace("contacts.yaml", fixed)  # is it the same person?
                    self.assertEqual(rc, 1)
                    self.assertIn("--restore", err)
                    self.assertEqual(self.replace("contacts.yaml", fixed, "--restore", "c-0010")[0], 0)
                    p.unlink()
        book.write_text(one_left + "  c-0010\n", encoding="utf-8")   # no records: only reserved
        self.assertEqual(self.replace("contacts.yaml", one_left)[0], 0)
        self.assertEqual(self.write("contacts.yaml", self.BIA.replace("0002", "0010"), "--append")[0], 1)

    def test_lines_of_a_lost_entry_do_not_get_a_new_id(self):
        book, rows = self.cfg / "contacts.yaml", self.state / "optout.jsonl"
        ledger, edits = self.state / "ledger.jsonl", self.state / "edits-ledger.md"
        body = '    match: ["beto@example.com"]\n'
        merged = "contacts:\n" + self.ANA + body                      # the id line was deleted
        new = "contacts:\n" + self.ANA + "  c-0011:\n" + body
        row = json.dumps({"contact_hmac": self.b}) + "\n"
        for optout, record, note in (('{"contact_id": "c-0010", "ai_disabled": true}\n', "", ""),
                                     ("broken{\n", "", ""), (None, "", ""), ("", row, ""),
                                     ("", "", "## c-0010\n\n- be brief\n")):
            with self.subTest(optout=optout, record=record[:8], note=note):
                rows.unlink(missing_ok=True)
                if optout is not None:
                    rows.write_text(optout, encoding="utf-8")
                ledger.write_text(record, encoding="utf-8")
                edits.write_text(note, encoding="utf-8")
                book.write_text(merged, encoding="utf-8")
                self.assertEqual(self.replace("contacts.yaml", new)[0], 1)
                self.assertEqual(book.read_text(encoding="utf-8"), merged)
                self.assertEqual(self.write("contacts.yaml", '  c-0011:\n    notes: "x"\n', "--append")[0], 0)
                step = book.read_text(encoding="utf-8")
                moved = "contacts:\n" + self.ANA + '  c-0011:\n    notes: "x"\n' + body
                self.assertEqual(self.replace("contacts.yaml", moved)[0], 1)  # in two steps
                self.assertEqual(book.read_text(encoding="utf-8"), step)
        book.write_text(merged, encoding="utf-8")
        rows.write_text('{"contact_id": "c-0010", "ai_disabled": true}\n', encoding="utf-8")
        self.assertIn("c-0010", self.replace("contacts.yaml", new)[2])
        back = new.replace("c-0011", "c-0010")
        self.assertEqual(self.replace("contacts.yaml", back, "--restore", "c-0010")[0], 0)
        edits.write_text("## c-0001\n\n- 1 be brief\n", encoding="utf-8")  # its heading is the owner
        self.assertEqual(self.replace("contacts.yaml", back + self.BIA)[0], 0)

    def test_change_inside_a_misplaced_entry_is_checked(self):
        book = self.cfg / "contacts.yaml"
        (self.state / "optout.jsonl").write_text(
            '{"contact_id": "%s", "ai_disabled": true}\n' % "c-0010", encoding="utf-8")
        for entry in ('    c-0010:\n      match: ["beto@example.com"]\n',
                      '    beto:\n      match: ["beto@example.com"]\n',
                      'beto:\n  match: ["beto@example.com"]\n'):
            with self.subTest(entry=entry):
                old = "contacts:\n" + self.ANA + entry
                book.write_text(old, encoding="utf-8")
                self.assertEqual(self.replace("contacts.yaml", old.replace("beto@", "outro@"))[0], 1)

    def test_kept_text_is_not_a_lost_entry(self):
        book, edits = self.cfg / "contacts.yaml", self.state / "edits-ledger.md"
        note = "    notes: see c-999999\n"
        book.write_text("contacts:\n" + self.ANA + note + "  c-0002\n", encoding="utf-8")
        fixed = "contacts:\n" + self.ANA + note + self.BIA
        self.assertEqual(self.replace("contacts.yaml", fixed, "--restore", "c-0002")[0], 0)
        self.assertFalse((self.state / "last-contact-id").exists())
        edits.write_text("## c-0001\n\n### Preferences\n\n- 1 be brief\n", encoding="utf-8")
        self.assertEqual(self.replace("contacts.yaml", fixed.replace(note, ""))[0], 0)
        (self.state / "optout.jsonl").unlink()                        # dotted keys are not repeated
        dotted = "contacts:\n" + self.ANA + "    a.b: x\n    c.b: y\n"
        book.write_text(dotted, encoding="utf-8")
        self.assertEqual(self.replace("contacts.yaml", dotted.replace("x\n", "z\n"))[0], 0)

    def test_removed_id_is_reserved_even_if_a_note_mentions_it(self):
        book, mark = self.cfg / "contacts.yaml", self.state / "last-contact-id"
        new = "contacts:\n" + self.ANA + "    notes: formerly c-0010\n"
        for entry in ('  c-0010:\n    match: ["beto@example.com"]\n\tbroken\n', "  c-0010\n",
                      '  "c-0010"\n', "  'c-0010'\n", "  - c-0010\n\tbroken\n", "  *c-0010:\n"):
            with self.subTest(entry=entry):
                mark.unlink(missing_ok=True)
                book.write_text("contacts:\n" + self.ANA + entry, encoding="utf-8")
                self.assertEqual(self.replace("contacts.yaml", new)[0], 0)
                self.assertEqual(mark.read_text(encoding="utf-8"), "10\n")
                late = self.BIA.replace("0002", "0010")
                self.assertEqual(self.write("contacts.yaml", late, "--append")[0], 1)

    def test_label_does_not_move_when_the_other_entry_gains_one(self):
        book = self.cfg / "contacts.yaml"
        (self.state / "optout.jsonl").write_text(
            '{"contact_id": "c-0010", "ai_disabled": true}\n', encoding="utf-8")
        stub = '  c-0011:\n    notes: "x"\n'
        beto = '    label: "Beto"\n'
        book.write_text("contacts:\n" + self.ANA + beto + stub, encoding="utf-8")
        new = "contacts:\n" + self.ANA + beto.replace("Beto", "Ana") + stub + beto
        self.assertEqual(self.replace("contacts.yaml", new)[0], 1)

    def test_unchanged_nested_field_and_longer_headings(self):
        book, edits = self.cfg / "contacts.yaml", self.state / "edits-ledger.md"
        old = "contacts:\n" + self.ANA + '    label: "Ana"\n    birthday:\n      day: 3\n'
        new = old.replace('"Ana"', '"Aninha"')
        for heading, code in (("## c-0001 (ana)", 0), ("## Edits: c-0001\n\n### Tone", 0),
                              ("## c-0001\n\n### c-0010 Preferences", 1), ("## c-0010 (beto)", 1)):
            with self.subTest(heading=heading):
                edits.write_text(heading + "\n\n- 1 be brief\n", encoding="utf-8")
                book.write_text(old, encoding="utf-8")
                self.assertEqual(self.replace("contacts.yaml", old + self.BIA)[0], code)
        edits.unlink()
        (self.state / "optout.jsonl").unlink()
        book.write_text(old, encoding="utf-8")
        self.assertEqual(self.replace("contacts.yaml", new)[0], 0)
        book.write_text("contacts:\n" + self.ANA + '    x: [beto: {match: ["b@example.com"]}]\n', encoding="utf-8")
        text = book.read_text(encoding="utf-8").replace("b@", "n@")
        self.assertEqual(self.replace("contacts.yaml", text)[0], 1)

    def test_missing_optout_is_a_loss_unless_the_install_is_new(self):
        book, rows = self.cfg / "contacts.yaml", self.state / "optout.jsonl"
        both = "contacts:\n" + self.ANA + self.BIA
        book.unlink(missing_ok=True)
        rows.unlink()
        self.assertEqual(self.write("contacts.yaml", both, "--expect", "new")[0], 0)
        book.unlink()
        (self.state / "edits-ledger.md").write_text("- 1 c-0002 x\n", encoding="utf-8")
        for flags in ((), ("--records-reviewed",), ("--restore", "c-0002")):
            with self.subTest(flags=flags):
                rc, _, err = self.write("contacts.yaml", both, "--expect", "new", *flags)
                self.assertEqual(rc, 1)
                self.assertIn("optout.jsonl is missing", err)

    def test_empty_contact_profile_shows_a_used_install(self):
        (self.cfg / "contacts.yaml").unlink(missing_ok=True)
        (self.state / "optout.jsonl").unlink()
        p = self.cfg / "profiles/contacts/c-0010.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("", encoding="utf-8")
        self.assertEqual(self.write("contacts.yaml", "contacts:\n" + self.ANA, "--expect", "new",
                                    "--records-reviewed")[0], 1)

    def test_owner_of_an_edit_with_decoration_or_a_heading(self):
        book, edits = self.cfg / "contacts.yaml", self.state / "edits-ledger.md"
        for note, code in (("- 1 [c-0001](contact) be brief\n", 0), ("- 1 **c-0001**: x\n", 0),
                           ("## Edits: c-0001\n\n### Tone\n\n- 1 be brief\n", 0),
                           ("# notes on c-0009\n\n- 1 c-0001 x\n", 0),
                           ("## _c-0001_\n\n- 1 be brief\n", 0), ("## __c-0001__ x\n\n- 1 b\n", 0),
                           ("## _c-0010_\n\n- 1 be brief\n", 1),
                           ("- 1 _c-0001_ x\n", 0), ("- 1 old-c-0001 x\n", 1),
                           ("- 1 c-0001/c-0010 x\n", 1), ("- 1 _c-0010_ x\n", 1),
                           ("- 1 [c-0010](contact) x\n", 1), ("- [c-0010](contact) x\n", 1),
                           ("## c-0001\n\n- 1 c-0010 x\n", 1),
                           ("## Edits: c-0001\n\n### Edits: c-0010\n\n- 1 be brief\n", 1)):
            with self.subTest(note=note):
                edits.write_text(note, encoding="utf-8")
                book.write_text("contacts:\n" + self.ANA, encoding="utf-8")
                self.assertEqual(self.replace("contacts.yaml", "contacts:\n" + self.ANA + self.BIA)[0], code)

    def test_id_that_ends_in_an_underscore_is_not_emphasis(self):
        book, edits = self.cfg / "contacts.yaml", self.state / "edits-ledger.md"
        one_id = '  %s:\n    match: ["%s@example.com"]\n'
        for known, lost in (("ana_", "x-1"), ("c-0001_", "x-1"), ("ana", "ana_"), ("c-0001", "c-0001_")):
            for note in ("- 1 %s be brief\n", "## %s\n\n- 1 be brief\n"):
                kept = "contacts:\n" + one_id % (known, "k")
                with self.subTest(known=known, lost=lost, note=note):
                    edits.write_text(note % known, encoding="utf-8")
                    book.write_text(kept, encoding="utf-8")
                    self.assertEqual(self.replace("contacts.yaml", kept + self.BIA)[0], 0)
                    edits.write_text(note % lost, encoding="utf-8")
                    book.write_text(kept + "\tbroken\n", encoding="utf-8")
                    self.assertEqual(self.replace("contacts.yaml", kept)[0], 1)

    def test_id_that_opens_an_italic_phrase_is_seen(self):
        book, edits = self.cfg / "contacts.yaml", self.state / "edits-ledger.md"
        kept = "contacts:\n" + self.ANA + '  ana_:\n    match: ["k@example.com"]\n'
        for note, code in (("- _c-0010 be brief_\n", 1), ("- __c-0010 be brief__\n", 1),
                           ("- _c-0010: be brief_\n", 1), ("## c-0001\n\n- 1 _c-0010 be brief_\n", 1),
                           ("- 1 _c-0001 be brief_\n", 0), ("- 1 _ana_ be brief\n", 0)):
            with self.subTest(note=note):
                edits.write_text(note, encoding="utf-8")
                book.write_text(kept + "\tbroken\n", encoding="utf-8")
                self.assertEqual(self.replace("contacts.yaml", kept)[0], code)

    def test_hidden_file_in_the_outbox_is_not_a_draft(self):
        (self.state / "outbox").mkdir(exist_ok=True)
        (self.state / "outbox/.gitkeep").write_text("", encoding="utf-8")
        (self.cfg / "contacts.yaml").write_text("contacts:\n" + self.ANA, encoding="utf-8")
        self.assertEqual(self.replace("contacts.yaml", "contacts:\n" + self.ANA + self.BIA)[0], 0)

    def test_record_that_does_not_say_whose_it_is_needs_the_owner(self):
        book, new = self.cfg / "contacts.yaml", "contacts:\n" + self.ANA
        for name, text in (("ledger.jsonl", '{"contact_hmac": "%s}\n' % self.b),
                           ("ledger.jsonl", '{"contact_hmac": null}\n'),
                           ("ledger.jsonl", '{"contact_hmac": "0198f7c8"}\n'),
                           ("ledger.jsonl", '{"contact_hmac": "%s"}\nbroken\n' % self.a),
                           ("outbox/20261220-0198f7c8.md", "oi\n")):
            with self.subTest(name=name, text=text):
                p = self.state / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text, encoding="utf-8")
                book.write_text(new + "\tbroken\n", encoding="utf-8")
                rc, _, err = self.replace("contacts.yaml", new)
                self.assertEqual(rc, 1)
                self.assertIn(name.split("/")[0], err)
                self.assertEqual(self.replace("contacts.yaml", new, "--records-reviewed")[0], 0)
                p.unlink()

    def test_orphan_anywhere_in_the_edits_ledger(self):
        book, edits = self.cfg / "contacts.yaml", self.state / "edits-ledger.md"
        for note in (f"{self.b} be brief\n", f"- 1 {self.a} x\n  {self.b} y\n",
                     "## beto (friend of c-0001)\n\n- 1 c-0010 b\n", "## c-0001 / c-0010\n\n- 1 b\n",
                     "## Preferences c-0010\n\n- 1 b\n"):
            with self.subTest(note=note):
                edits.write_text(note, encoding="utf-8")
                book.write_text("contacts:\n" + self.ANA + "\tbroken\n", encoding="utf-8")
                self.assertEqual(self.replace("contacts.yaml", "contacts:\n" + self.ANA)[0], 1)

    def test_change_next_to_an_id_indented_too_far(self):
        book = self.cfg / "contacts.yaml"
        (self.state / "optout.jsonl").write_text(
            '{"contact_id": "c-0010", "ai_disabled": true}\n', encoding="utf-8")
        for body in ('    c-0010:\n    match: ["b@example.com"]\n', '    c-0010: "b@example.com"\n',
                     '    match: [c-0010: {match: ["b@example.com"]}]\n'):
            with self.subTest(body=body):
                old = "contacts:\n  c-0001:\n    category: friends\n" + body
                book.write_text(old, encoding="utf-8")
                self.assertEqual(self.replace("contacts.yaml", old.replace("b@", "n@"))[0], 1)

    def test_id_in_a_comment_is_not_an_entry(self):
        book = self.cfg / "contacts.yaml"
        text = "contacts:\n" + self.ANA + "# example: {c-9999: unused}\n"
        book.write_text(text, encoding="utf-8")
        self.assertEqual(self.replace("contacts.yaml", text)[0], 0)
        self.assertFalse((self.state / "last-contact-id").exists())
        self.assertEqual(self.write("contacts.yaml", self.BIA, "--append")[0], 0)
        (self.state / "optout.jsonl").unlink()
        self.assertEqual(self.replace("contacts.yaml", book.read_text(encoding="utf-8"))[0], 0)

    def test_lost_entry_without_an_address_is_not_moved(self):
        book = self.cfg / "contacts.yaml"
        (self.state / "optout.jsonl").write_text(
            '{"contact_id": "c-0010", "ai_disabled": true}\n', encoding="utf-8")
        stub = '  c-0011:\n    notes: "x"\n'
        label, old_match = '    label: "Beto"\n', '    match: ["beto@example.com"]\n'
        ana_label = '  c-0001:\n    label: "Ana"\n    match: ["ana@example.com"]\n'
        for first, left in ((self.ANA, label), (ana_label, label), (self.ANA, "    category: friends\n"),
                            ("  c-0001:\n" + old_match + '    match: ["ana@example.com"]\n', "")):
            with self.subTest(first=first, left=left):
                old = "contacts:\n" + first + left + stub
                book.write_text(old, encoding="utf-8")
                kept = first if left else self.ANA
                new = "contacts:\n" + kept + stub + (left or old_match)
                self.assertEqual(self.replace("contacts.yaml", new)[0], 1)
                self.assertEqual(book.read_text(encoding="utf-8"), old)
        book.write_text("contacts:\n" + self.ANA + label + stub, encoding="utf-8")
        renamed = "contacts:\n" + self.ANA + stub + label.replace("Beto", "Roberto")
        self.assertEqual(self.replace("contacts.yaml", renamed)[0], 1)  # moved and edited at once
        healthy = "contacts:\n" + ana_label + stub                    # edits that lose nothing
        book.write_text(healthy, encoding="utf-8")
        self.assertEqual(self.replace("contacts.yaml", healthy.replace("Ana", "Aninha"))[0], 0)

    def test_repair_checks_only_what_may_be_lost(self):
        book, ledger = self.cfg / "contacts.yaml", self.state / "ledger.jsonl"
        foreign = json.dumps({"contact_hmac": "d" * 64}) + "\n"
        ledger.write_text(foreign, encoding="utf-8")                  # as after a key rotation
        book.write_text(CONTACTS, encoding="utf-8")
        self.assertEqual(self.replace("contacts.yaml", CONTACTS.replace("Ana Ex", "Aninha Ex"))[0], 0)
        book.write_text(CONTACTS.replace("c-0010:", "c-0010"), encoding="utf-8")
        rc, _, err = self.replace("contacts.yaml", CONTACTS)
        self.assertEqual(rc, 1)
        self.assertIn("ledger.jsonl", err)
        self.assertEqual(self.replace("contacts.yaml", CONTACTS, "--records-reviewed")[0], 0)
        ledger.write_text(json.dumps({"contact_hmac": self.a, "sent_text_hash": "e" * 64}) + "\n",
                          encoding="utf-8")
        (self.state / "optout.jsonl").write_text("broken{\n", encoding="utf-8")
        note = CONTACTS + '    notes: "met, c-9999: old friend"  # c-0009\n'
        book.write_text(note, encoding="utf-8")
        self.assertEqual(self.replace("contacts.yaml", CONTACTS + '    notes: "ok"\n')[0], 0)
        self.assertFalse((self.state / "last-contact-id").exists())
        (self.state / "optout.jsonl").write_text("", encoding="utf-8")
        book.unlink()                                                 # the whole file was lost
        self.assertEqual(self.write("contacts.yaml", "contacts:\n" + self.BIA, "--expect", "new")[0], 1)
        self.assertEqual(self.write("contacts.yaml", "contacts:\n" + self.BIA, "--expect", "new",
                                    "--records-reviewed")[0], 0)
        self.assertEqual(self.write("contacts.yaml", self.ANA, "--append")[0], 1)
        self.assertEqual(self.write("contacts.yaml", self.ANA, "--append", "--restore", "c-0001")[0], 0)

    def test_misplaced_entry_is_not_dropped_without_a_readable_optout(self):
        book, rows = self.cfg / "contacts.yaml", self.state / "optout.jsonl"
        left = "contacts:\n" + self.ANA
        out = '{"contact_id": "c-0010", "ai_disabled": true}\n'
        body = 'match: ["beto@example.com"]'
        for entry in (f"  - c-0010:\n      {body}\n", f'" c-0010":\n  {body}\n',
                      f'"c-0010 ":\n  {body}\n', f"extra: {{c-0010: {{{body}}}}}\n",
                      f"extra: [c-0010: {{{body}}}]\n",
                      f"extra:\n  - c-0010:\n      {body}\n", f"  c-0010\n    {body}\n",
                      f'  " c-0010":\n    {body}\n', f"beto:\n  {body}\n", f"  c-001:\n    {body}\n",
                      f"    {body}\n", f"  c-0001:\n    {body}\n"):
            for optout in ("broken{\n", out, None):
                with self.subTest(entry=entry, optout=optout):
                    rows.unlink(missing_ok=True)
                    if optout is not None:
                        rows.write_text(optout, encoding="utf-8")
                    book.write_text(left + entry, encoding="utf-8")
                    self.assertEqual(self.replace("contacts.yaml", left)[0], 1)
                    self.assertEqual(book.read_text(encoding="utf-8"), left + entry)

    def test_late_edit_and_rule_of_an_erased_contact_stay_out(self):
        (self.cfg / "contacts.yaml").write_text("contacts:\n" + self.BIA, encoding="utf-8")
        edits = self.state / "edits-ledger.md"
        edits.write_text("- 2 c-0002 y\n", encoding="utf-8")
        for late in ("- 1 c-0001 x\n", "- c-0001 x\n", "- 3 (C-0001) x\n", "## Ana c-0001\n- 3 x\n"):
            with self.subTest(late=late):
                self.assertEqual(self.write("edits-ledger.md", late, "--append")[0], 1)
        self.assertEqual(self.write("edits-ledger.md", "- 3 c-0002 z\n", "--append")[0], 0)
        old = "## Exemplars\n\n1. a\n2. texto (ledger: 1) (source: g)\n\n## Rules\n\n- r (ledger: 2)\n"
        name = "profiles/categories/friends.md"
        (self.cfg / name).parent.mkdir(parents=True, exist_ok=True)
        (self.cfg / name).write_text(old, encoding="utf-8")
        self.assertEqual(self.write(name, "- volta (ledger: 1)\n", "--append")[0], 1)
        self.assertEqual(self.write(name, "- nova (ledger: 3)\n", "--append")[0], 0)
        self.assertEqual(self.replace(name, old.replace("1. a\n2. ", "1. "))[0], 0)
        cited = "2. texto (ledger: 1) (source: g)\n"                 # moved from Exemplars to Rules
        self.assertEqual(self.replace(name, old.replace(cited, "") + cited)[0], 1)
        old = old.replace("## Exemplars\n", "## Exemplars\n\n### Notes\n").replace(
            "## Rules\n", "## Rules\n\n### Notes\n")                  # the same subheading twice
        (self.cfg / name).write_text(old, encoding="utf-8")
        self.assertEqual(self.replace(name, old.replace(cited, "") + cited)[0], 1)
        self.assertEqual(self.replace(name, old + "- nova (ledger: 3)\n")[0], 0)

    def test_failure_after_the_reserved_id_changed_is_partial(self):
        import contextlib
        import io
        import os as real_os
        from unittest import mock
        sys.path.insert(0, str(SCRIPT.parent))
        self.addCleanup(sys.path.pop, 0)
        import contacts
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
        import hashlib
        edits, swap = self.state / "edits-ledger.md", real_os.replace
        for fail_at, code, stuck in ((edits.name, 3, False), (edits.name, 3, True),
                                     ("last-edit-id", 1, False)):
            with self.subTest(fail_at=fail_at, stuck=stuck):  # stuck: the cleanup fails too
                edits.write_text(f"- 1 {self.a} x\n- 2 {self.b} y\n", encoding="utf-8")
                sha = hashlib.sha256(edits.read_bytes()).hexdigest()

                def broken(src, dst, fail_at=fail_at):
                    if Path(dst).name == fail_at:
                        raise OSError("disk")
                    swap(src, dst)
                stdin = mock.Mock(buffer=io.BytesIO(f"- 1 {self.a} x\n".encode()))
                unlink = mock.Mock(side_effect=OSError("read-only")) if stuck else real_os.unlink
                with mock.patch.object(contacts.os, "replace", broken), \
                        mock.patch.object(contacts.os, "unlink", unlink), \
                        mock.patch.object(sys, "stdin", stdin), \
                        mock.patch.dict(real_os.environ, {contacts.KEY_ENV: KEY}), \
                        contextlib.redirect_stderr(io.StringIO()):
                    rc = contacts.main(["write", "--path", edits.name, "--expect", sha,
                                        "--config-dir", str(self.cfg), "--state-dir", str(self.state)])
                self.assertEqual(rc, code)
                self.assertIn(f"- 2 {self.b} y", edits.read_text(encoding="utf-8"))
                self.assertEqual(self.replace(edits.name, f"- 1 {self.a} x\n")[0], 0)

    def test_last_edit_id_never_blocks_an_erase(self):
        edits, mark = self.state / "edits-ledger.md", self.state / "last-edit-id"
        for book, target, edit in (
                (CONTACTS.replace("c-0001:", "2026:"), "2026", "- 2026 2026 x\n"),
                (CONTACTS.replace("ana@example.com", "2026"), "c-0001", f"- 2026 {self.a} x\n"),
                (CONTACTS, "c-0001", f"- {'1' * 19} {self.a} x\n- {'2' * 4400} {self.a} y\n")):
            with self.subTest(target=target, edit=edit[:8]):
                mark.unlink(missing_ok=True)
                (self.cfg / "contacts.yaml").write_text(book, encoding="utf-8")
                edits.write_text(edit, encoding="utf-8")
                rc, out, err = self.run_cli("erase", "--contact-id", target, "--apply")
                self.assertEqual(rc, 0, (out, err))
                self.assertEqual(self.run_cli("erase", "--contact-id", "all", "--apply")[0], 0)
        for bad in (b"", b"abc", b"\xff"):
            with self.subTest(bad=bad):
                (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
                edits.write_text(f"- 1 {self.a} x\n", encoding="utf-8")
                mark.write_bytes(bad)
                rc, _, err = self.erase_ana()
                self.assertEqual(rc, 1)
                self.assertIn("last-edit-id", err)
                rc, _, err = self.write("edits-ledger.md", f"- 2 {self.b} y\n", "--append")
                self.assertEqual(rc, 1)
                self.assertIn("last-edit-id", err)
                mark.write_text("1\n", encoding="utf-8")
                self.assertEqual(self.erase_ana()[0], 0)

    def test_edit_id_does_not_move_to_another_contact(self):
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
        rc, out, _ = self.write("edits-ledger.md", f"- 1 {self.a} x\n", "--expect", "new")
        sha = ["--expect", out["sha256"]]
        self.assertEqual(self.write("edits-ledger.md", f"- 1 {self.b} z\n", *sha)[0], 1)
        self.assertEqual(self.write("edits-ledger.md", f"- {'3' * 19} {self.a} z\n", *sha)[0], 1)
        self.assertEqual(self.write("edits-ledger.md", "- 1 c-0001 novo texto\n", *sha)[0], 0)

    def test_edit_ids_are_read_as_erase_reads_them(self):
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
        edits = self.state / "edits-ledger.md"
        for first in ("- 1 c-0001: x", "- 1 **c-0001** x", "- 1 (c-0001) x",
                      f"    - 1 {self.a} x", f"## Ana\n\n    - 1 {self.a} x"):
            with self.subTest(first=first[:16]):
                edits.write_text(first + "\n", encoding="utf-8")
                self.assertEqual(self.write("edits-ledger.md", f"- 1 {self.b} y\n", "--append")[0], 1)
                p = self.cfg / "profiles/categories/k.md"
                p.unlink(missing_ok=True)
                self.assertEqual(self.write("profiles/categories/k.md", "## Rules\n\n- r (ledger: 1)\n",
                                            "--expect", "new")[0], 0)
                rc, out, _ = self.erase_ana()   # erase finds the same id, so the rule goes too
                self.assertEqual((rc, out["rules_to_fix_in"]), (0, []))
                self.assertNotIn("ledger: 1", p.read_text(encoding="utf-8"))
                (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")

    def test_damaged_optout_blocks_only_a_removal(self):
        import hashlib
        book = self.cfg / "contacts.yaml"
        for bad in ("{bad\n", "[]\n", '{"ai_disabled": true}\n'):
            with self.subTest(bad=bad):
                (self.state / "optout.jsonl").write_text(bad, encoding="utf-8")
                book.write_text(CONTACTS, encoding="utf-8")
                sha = ["--expect", hashlib.sha256(book.read_bytes()).hexdigest()]
                only_b = 'contacts:\n  c-0010:\n    match: ["beto@example.com"]\n'
                self.assertEqual(self.write("contacts.yaml", only_b, *sha)[0], 1)
                self.assertEqual(self.write("contacts.yaml", CONTACTS + "# nota\n", *sha)[0], 0)
        ana = '  c-0001:\n    match: ["ana@example.com"]\n'
        hidden = ("contacts:\n" + ana + only_b, "contact:\n" + ana + only_b,
                  only_b + '    c-0001:\n      match: ["ana@example.com"]\n')
        for bad in ('{"contact_id": "c-0001", "ai_disabled": true\n',
                    '{"contact_id": ["c-0001"], "ai_disabled": true}\n',
                    '{"contact": "c-0001", "ai_disabled": true}\n'):
            for old in hidden:
                with self.subTest(bad=bad, old=old[:12]):
                    (self.state / "optout.jsonl").write_text(bad, encoding="utf-8")
                    book.write_text(old, encoding="utf-8")
                    sha = ["--expect", hashlib.sha256(book.read_bytes()).hexdigest()]
                    self.assertEqual(self.write("contacts.yaml", only_b, *sha)[0], 1)
                    self.assertEqual(book.read_text(encoding="utf-8"), old)

    def test_hidden_entry_of_an_opted_out_contact_is_not_dropped(self):
        import hashlib
        book = self.cfg / "contacts.yaml"
        (self.state / "optout.jsonl").write_text(
            '{"contact_id": "c-0001", "ai_disabled": true, "ts": "1"}\n', encoding="utf-8")
        only_b = 'contacts:\n  c-0010:\n    match: ["beto@example.com"]\n'
        nested = only_b + '    c-0001:\n      match: ["ana@example.com"]\n'
        for broken in (nested, CONTACTS.replace("contacts:", "contact:", 1)):
            with self.subTest(broken=broken[:9]):
                book.write_text(broken, encoding="utf-8")
                sha = ["--expect", hashlib.sha256(book.read_bytes()).hexdigest()]
                self.assertEqual(self.write("contacts.yaml", only_b, *sha)[0], 1)
                self.assertEqual(self.write("contacts.yaml", CONTACTS, *sha)[0], 0)

    def test_copy_left_by_a_killed_run_is_removed(self):
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
        left = self.cfg / "profiles/.erase-ab12_xyz"
        left.write_text(CONTACTS, encoding="utf-8")
        self.assertEqual(self.erase_ana()[0], 0)
        self.assertFalse(left.exists())

    def test_erase_and_write_wait_for_the_same_lock(self):
        import fcntl
        import time
        book = self.cfg / "contacts.yaml"
        script = Path(__file__).resolve().parent.parent / "scripts/contacts.py"
        env = {**os.environ, "OWNER_STYLE_DRAFTER_HMAC_KEY": "k" * 64}
        for folder in (self.cfg, self.state):
            for args, text in ((["erase", "--contact-id", "c-0001", "--apply"], ""),
                               (["write", "--path", "contacts.yaml", "--append"],
                                '  c-0099:\n    label: "Novo"\n')):
                with self.subTest(folder=folder.name, command=args[0]):
                    book.write_text(CONTACTS, encoding="utf-8")
                    fd = os.open(folder, os.O_RDONLY)
                    fcntl.flock(fd, fcntl.LOCK_EX)
                    proc = subprocess.Popen(
                        [sys.executable, str(script), *args, "--config-dir", str(self.cfg),
                         "--state-dir", str(self.state)], env=env, text=True,
                        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    proc.stdin.write(text)
                    proc.stdin.close()
                    time.sleep(1)
                    waiting = proc.poll() is None and book.read_text(encoding="utf-8") == CONTACTS
                    os.close(fd)
                    self.assertEqual((waiting, proc.wait(timeout=20)), (True, 0))

    def test_concurrent_writes_and_erase_lose_nothing(self):
        from concurrent.futures import ThreadPoolExecutor
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")

        def add(n):
            return self.write("contacts.yaml", f'  c-1{n:03}:\n    label: "N{n}"\n', "--append")[0]
        with ThreadPoolExecutor(7) as pool:
            adds = [pool.submit(add, n) for n in range(6)]
            erased = pool.submit(self.erase_ana)
            codes = [f.result() for f in adds]
        self.assertEqual((codes, erased.result()[0]), ([0] * 6, 0))
        text = (self.cfg / "contacts.yaml").read_text(encoding="utf-8")
        self.assertNotIn("c-0001", text)
        self.assertTrue(all(f"c-1{n:03}" in text for n in range(6)))

    def test_change_during_the_final_search_stops_it(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
        self.addCleanup(sys.path.pop, 0)
        import contacts
        from unittest import mock
        book, optout = self.cfg / "contacts.yaml", self.state / "optout.jsonl"
        own = self.cfg / "profiles/contacts/c-0001.md"
        real = contacts.Names.mentions
        for target, extra in ((book, '  c-0099:\n    label: "Novo"\n'),
                              (optout, '{"contact_id": "c-0001", "ai_disabled": true, "ts": "2026"}\n')):
            with self.subTest(target=target.name):
                book.write_text(CONTACTS, encoding="utf-8")
                optout.write_text("", encoding="utf-8")
                own.write_text("x\n", encoding="utf-8")

                def mentions(names, *args, **kw):
                    if not own.exists() and extra not in target.read_text(encoding="utf-8"):
                        with target.open("a", encoding="utf-8") as fh:
                            fh.write(extra)
                    return real(names, *args, **kw)
                with mock.patch.object(contacts.Names, "mentions", mentions), \
                        mock.patch.dict(os.environ, {"OWNER_STYLE_DRAFTER_HMAC_KEY": "k" * 64}), \
                        self.assertRaises(contacts.Partial):
                    contacts.erase(self.cfg, self.state, "c-0001", True, False)
                self.assertIn("c-0001", book.read_text(encoding="utf-8"))
                self.assertIn(extra, target.read_text(encoding="utf-8"))

    def test_contact_or_optout_added_during_the_run_is_not_lost(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
        self.addCleanup(sys.path.pop, 0)
        import contacts
        from unittest import mock
        book, real = self.cfg / "contacts.yaml", contacts._replace_all
        for target, extra in ((book, '  c-0099:\n    label: "Novo"\n'),
                              (self.state / "optout.jsonl",
                               '{"contact_id": "c-0001", "ai_disabled": true, "ts": "2026"}\n')):
            with self.subTest(target=target.name):
                book.write_text(CONTACTS, encoding="utf-8")

                def late(writes):
                    real(writes)
                    with target.open("a", encoding="utf-8") as fh:
                        fh.write(extra)
                with mock.patch.object(contacts, "_replace_all", late), \
                        mock.patch.dict(os.environ, {"OWNER_STYLE_DRAFTER_HMAC_KEY": "k" * 64}):
                    with self.assertRaises(contacts.Partial):
                        contacts.erase(self.cfg, self.state, "c-0001", True, False)
                text = book.read_text(encoding="utf-8")
                self.assertIn("c-0001", text)
                self.assertIn(extra, target.read_text(encoding="utf-8"))

    def test_bare_hash_in_utf16_is_found(self):
        raw = ("\u0142" + self.a + "\n").encode("utf-16-be")
        for cid, name, code in (("all", "notes.txt", 2), ("c-0010", "profiles/global.md", 1)):
            with self.subTest(cid=cid):
                book = CONTACTS if cid == "all" else CONTACTS.replace("c-0001", "c-0099")
                (self.cfg / "contacts.yaml").write_text(book, encoding="utf-8")
                (self.cfg / name).write_bytes(raw)
                rc, out, _ = self.run_cli("erase", "--contact-id", cid, "--apply")
                self.assertEqual(rc, code)
                if cid == "all":
                    self.assertEqual(out["remaining"], [name])
                (self.cfg / name).unlink()

    def test_utf16_file_written_during_apply_is_found(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
        self.addCleanup(sys.path.pop, 0)
        import contacts
        from unittest import mock
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
        real, note = contacts._replace_all, self.cfg / "notes.txt"

        def late(writes):
            real(writes)
            note.write_bytes("ana@example.com\n".encode("utf-16"))
        with mock.patch.object(contacts, "_replace_all", late), \
                mock.patch.dict(os.environ, {"OWNER_STYLE_DRAFTER_HMAC_KEY": "k" * 64}):
            rc, out = contacts.erase(self.cfg, self.state, "c-0001", True, False)
        self.assertEqual((rc, out["remaining"], out["contact_entries_removed"]),
                         (2, ["notes.txt"], 0))

    def test_legacy_encoding_does_not_add_ledger_rows_or_edits(self):
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
        (self.state / "ledger.jsonl").write_bytes(
            f'{{"contact_hmac": "{self.b}", "approver": "João"}}\n'.encode("cp1252"))
        (self.state / "edits-ledger.md").write_bytes("# Edições\n".encode("cp1252"))
        before = (self.state / "ledger.jsonl").read_bytes()
        rc, out, err = self.erase_ana()
        self.assertEqual(rc, 0, (out, err))
        self.assertEqual((self.state / "ledger.jsonl").read_bytes(), before)

    def test_refusal_does_not_name_an_unknown_contact_file(self):
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
        (self.state / "edits-ledger.md").write_text(f"- 1 {self.a} a\n", encoding="utf-8")
        (self.cfg / "profiles/contacts/maria.souza_tg.md").write_bytes(
            b"## Rules\n\n- a\0 (ledger: 1)\n")
        rc, _, err = self.erase_ana()
        self.assertEqual(rc, 1)
        self.assertIn("profiles/contacts/<unknown>", err)
        self.assertNotIn("maria", err)

    def test_refusal_names_the_file_with_a_nul_byte(self):
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
        (self.state / "edits-ledger.md").write_text(f"- 1 {self.a} a\n", encoding="utf-8")
        f = self.cfg / "profiles/global.md"
        f.write_bytes(b"## Rules\n\n- a\0 (ledger: 1)\n")
        rc, _, err = self.erase_ana()
        self.assertEqual(rc, 1)
        self.assertIn("NUL byte: profiles/global.md", err)
        self.assertIn(b"\0", f.read_bytes())

    def test_utf16_file_without_bom_is_searched(self):
        for enc in ("utf-16-le", "utf-16-be"):
            with self.subTest(enc=enc):
                f = self.state / "ledger.jsonl.1"
                raw = f'{{"contact_hmac": "{self.a}"}}\n'.encode(enc)
                f.write_bytes(raw)
                rc, out, _ = self.rules_case(f"- 1 {self.a} a\n", "- ok")
                self.assertEqual((rc, out["remaining"]), (2, ["ledger.jsonl.1"]))
                self.assertEqual(f.read_bytes(), raw)

    def test_rule_in_any_other_section_is_reported(self):
        edits = f"- 1 {self.a} a\n"
        other = self.cfg / "profiles/contacts/c-0010.md"
        for title in ("Measured", "Pooled", "Exemplars", "Provenance"):
            for rule, field in (("- x (ledger: 1)", "rules_to_review_in"),
                                ("### Rules\n\n- x (ledger: 1)", "rules_to_review_in"),
                                ("x, ledger entry 1", "rules_to_review_in")):
                with self.subTest(title=title, rule=rule):
                    other.write_text(f"## {title}\n\n{rule}\n", encoding="utf-8")
                    rc, out, _ = self.rules_case(edits, "- ok")
                    self.assertEqual((rc, out[field]), (2, ["contacts/c-0010.md"]))
        other.unlink()
        rc, out, text = self.rules_case(edits, "- ok", "", "## Provenance", "", "- x (ledger: 1)")
        self.assertEqual((rc, out["rules_to_review_in"]), (2, ["global.md"]))
        self.assertIn("- x (ledger: 1)", text)

    def test_undocumented_profile_files_are_read_and_not_named(self):
        edits = f"- 1 {self.a} a\n"
        for name, shown in (("contacts/nova@example.com.md", "contacts/<unknown>"),
                            ("categories/nova@example.com.md", "categories/<unknown>"),
                            ("contacts/sub/x.md", "contacts/<unknown>"),
                            ("categories/a/b.md", "categories/a/b.md"),
                            ("global.md.bak", "global.md.bak")):
            with self.subTest(name=name):
                f = self.cfg / "profiles" / name
                f.parent.mkdir(parents=True, exist_ok=True)
                body = "## Regras\n\n- x (ledger: 1)\n"
                f.write_text(body, encoding="utf-8")
                rc, out, _ = self.rules_case(edits, "- ok")
                # A .md directly in a profile folder is handled as a profile; the rest is only read.
                edited = name.count("/") == 1 and name.endswith(".md")
                field = "rules_to_review_in" if edited else "rules_to_fix_in"
                self.assertEqual((rc, out[field]), (2, [shown]))
                self.assertEqual(f.read_text(encoding="utf-8"), body)
                f.unlink()

    def test_item_that_groups_rules_of_two_contacts_is_kept(self):
        edits = f"- 1 {self.a} a\n- 2 {self.b} b\n"
        for rule in ("- Saudacao\n  - com oi\n  - sem emoji (ledger: 2)\n  - nunca x (ledger: 1)",
                     "- curto (ledger: 2), nao escrever '(ledger: 1)'",
                     "- nao escrever '(ledger: 1)' (ledger: 2)",
                     "- Saudacao\n  - nunca x (ledger: 1)\n  - sem emoji (ledger: 2)",
                     "- Saudacao\n  - sem emoji (ledger: 2)\n  - curto (ledger: 1, 2)",
                     "- curto (ledger: 1, 2); sem emoji (ledger: 2)"):
            for flags in ((), ("--rules-reviewed",)):
                with self.subTest(rule=rule, flags=flags):
                    rc, out, text = self.rules_case(edits, rule, flags=flags)
                    self.assertEqual((rc, out["rules_to_fix_in"]), (2, ["global.md"]))
                    self.assertIn(rule, text)

    def test_joint_or_repeated_references_to_the_erased_edit_go(self):
        for rule in ("- regra (ledger: 1, 2)", "- regra\n  - a (ledger: 1)\n  - b (ledger: 1, 2)"):
            with self.subTest(rule=rule):
                rc, _, text = self.rules_case(f"- 1 {self.a} a\n- 2 {self.b} b\n", rule)
                self.assertEqual(rc, 0)
                self.assertNotIn("regra", text)

    def test_no_flag_accepts_an_erased_edit_cited_in_an_undocumented_file(self):
        bak = self.cfg / "profiles/global.md.bak"
        bak.write_text("## Rules\n\n- x (ledger: 1)\n", encoding="utf-8")
        rc, out, _ = self.rules_case(f"- 1 {self.a} a\n", "- ok", flags=["--rules-reviewed"])
        self.assertEqual((rc, out["rules_to_fix_in"]), (2, ["global.md.bak"]))

    def test_literal_reference_in_an_exemplar_can_be_reviewed(self):
        ex = f"1. texto (ledger: 1) (source: g; contact: {self.b})"
        for flags, code in (((), 2), (("--rules-reviewed",), 0)):
            rc, _, text = self.rules_case(f"- 1 {self.a} a\n", "- ok", "", "## Exemplars", "", ex,
                                          flags=flags)
            self.assertEqual(rc, code)
            self.assertIn(ex, text)

    def test_rule_lost_with_an_exemplar_is_announced_in_the_plan(self):
        (self.cfg / "contacts.yaml").write_text(CONTACTS, encoding="utf-8")
        (self.state / "edits-ledger.md").write_text(f"- 2 {self.b} b\n", encoding="utf-8")
        (self.cfg / "profiles/global.md").write_text(
            "## Exemplars\n\n- curto (ledger: 2)\n", encoding="utf-8")
        rc, out, _ = self.run_cli("erase", "--contact-id", "c-0001")
        self.assertEqual((rc, out["rules_to_review_in"]), (2, ["global.md"]))

    def test_counts_of_unknown_files_add_up(self):
        for n in (1, 2):
            (self.cfg / f"profiles/contacts/n{n}@example.com.md").write_text(
                "## Rules\n\n" + "- x (ledger: 1)\n" * n, encoding="utf-8")
        rc, out, _ = self.rules_case(f"- 1 {self.a} a\n", "- ok")
        self.assertEqual((rc, out["shared_profiles"]["contacts/<unknown>"]["rules"]), (0, 3))

    def test_template_text_is_not_a_mention(self):
        rc, out, _ = self.rules_case(f"- 1 {self.a} a\n", "## Rules (promoted from the edits ledger)",
                                     "<!-- max 10 -->", "- {rule} (ledger: {n, n})")
        self.assertEqual((rc, out["rules_to_review_in"]), (0, []))

    def test_rule_promoted_to_another_contacts_profile_goes_too(self):
        other = self.cfg / "profiles/contacts/c-0010.md"
        measured = f"## Provenance\n\n{self.b}\n"
        other.write_text(f"## Rules\n\n- curto (ledger: 1)\n- dele (ledger: 2)\n\n{measured}",
                         encoding="utf-8")
        rc, out, _ = self.rules_case(f"- 1 {self.a} a\n- 2 {self.b} b\n", "- ok")
        self.assertEqual((rc, out["shared_profiles"]["contacts/c-0010.md"]["rules"]), (0, 1))
        text = other.read_text(encoding="utf-8")
        self.assertNotIn("curto", text)
        self.assertIn("dele (ledger: 2)", text)
        self.assertIn(measured, text)

    # Sixth independent review, of 87a9be04.
    def test_reference_outside_a_rule_item_is_reported_with_its_file(self):
        edits = f"- 1 {self.a} a\n"
        for rule in ("nunca Aninha (ledger: 1)", "- r1 (ledger: 1)\n\nnunca Aninha (ledger: 1)",
                     "## Regras\n\n- x (ledger: 1)"):
            with self.subTest(rule=rule):
                rc, out, _ = self.rules_case(edits, rule)
                self.assertEqual((rc, out["rules_to_review_in"]), (2, ["global.md"]))

    def test_note_after_a_removed_rule_stays(self):
        rc, _, text = self.rules_case(f"- 1 {self.a} a\n", "- r1 (ledger: 1)\n  mais r1",
                                      "", "Nota do dono")
        self.assertEqual(rc, 0)
        self.assertNotIn("r1", text)
        self.assertIn("Nota do dono", text)
        _, _, text = self.rules_case(f"- 1 {self.a} a\n- 2 {self.b} b\n", "- r0 (ledger: 2)",
                                     "- r1 (ledger: 1)", "", "Nota do dono")
        self.assertIn("- r0 (ledger: 2)\n\nNota do dono", text)   # still a separate note

    def test_label_with_underscore_is_masked_in_the_report(self):
        (self.cfg / "profiles/categories/Beto_Exemplo.md").write_text(
            "## Rules\n\n- q (ledger: 9)\n", encoding="utf-8")
        rc, out, _ = self.erase_ana()
        self.assertEqual(rc, 2)
        self.assertNotIn("exemplo", json.dumps(out).lower())

    def test_mask_handles_underscores_on_either_side(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
        self.addCleanup(sys.path.pop, 0)
        from contacts import Names
        for label, name, shown in (("Beto_Exemplo", "Beto_Exemplo.md", "<contact>.md"),
                                   ("Beto_Exemplo", "Beto Exemplo.md", "<contact>.md"),
                                   ("Close", "close_friends.md", "<contact>_friends.md"),
                                   ("_", "a_b.md", "a_b.md"),
                                   ("Beto", "+55 11 90000-0000.md", "<unknown>.md"),
                                   ("Beto", "11-90000-0000.md", "<unknown>.md"),
                                   ("Beto", "+55_11_90000_0000.md", "<unknown>.md"),
                                   ("Beto", "11\u00a090000\u20110000.md", "<unknown>.md")):
            with self.subTest(label=label, name=name):
                names = Names({"c-0001": {"label": label}}, {})
                self.assertEqual(names.mask(f"categories/{name}"), f"categories/{shown}")
        for ts in ("20261222101112", "1797934272", "1797934272123", "2026-12-22t10:11:12z",
                   "2026-12-22 10-11-12", "20261222t101112z", "2026-12-22", "20261222101112123",
                   "1920000000", "1797934272123456", "20261222t101112123456",
                   "20261222-101112.123456"):
            self.assertEqual(names.mask(f"outbox/{ts}-x.md"), f"outbox/{ts}-x.md")
        for phone in ("11-3055-1234", "201012345678", "5511900000000", "11900000000", "1130000000"):
            self.assertEqual(names.mask(f"outbox/{phone}-x.md"), "outbox/<unknown>-x.md")
            self.assertEqual(names.mask(f"outbox/20261222-{phone}-x.md"),
                             "outbox/20261222-<unknown>-x.md")
        self.assertEqual(names.mask("outbox/+5511900000000-x.md"), "outbox/<unknown>-x.md")

    def test_only_a_real_line_id_removes_a_rule(self):
        # "4" is text of her edit, and it is the id of an edit of his.
        rc, _, text = self.rules_case(f"- 4 vezes, disse {self.a}\n- 4 {self.b} b\n",
                                      "- regra do beto (ledger: 4)")
        self.assertEqual(rc, 0)
        self.assertIn("regra do beto", text)
        # The same id on two edits: nobody can tell which one the rule came from.
        rc, out, text = self.rules_case(f"- 4 {self.a} a\n- 4 {self.b} b\n", "- r (ledger: 4)")
        self.assertEqual((rc, out["unverifiable_rules"]), (2, 1))
        self.assertIn("- r", text)
        self.assertEqual(self.erase_ana()[0], 2)          # a rerun finds the same doubt

    def test_edit_in_the_older_format_leaves_its_rule_reported(self):
        rc, out, _ = self.rules_case(f"- {self.a} nunca abs\n", "- nunca abs (ledger: 1)")
        self.assertEqual((rc, out["unverifiable_rules"]), (2, 1))

    def test_subheading_after_a_removed_rule_stays(self):
        rc, _, text = self.rules_case(f"- 1 {self.a} a\n- 2 {self.b} b\n", "### clientes",
                                      "- r1 (ledger: 1)", "### amigos", "- r2 (ledger: 2)")
        self.assertEqual(rc, 0)
        self.assertNotIn("r1", text)
        self.assertIn("### amigos\n- r2", text)

    def test_indented_entry_does_not_join_another_contact(self):
        edits = self.state / "edits-ledger.md"
        edits.write_text(f"## {self.b}\n\n- x\n\n## {self.a}\n\n- y\n  - c-0010 z\n"
                         f"\n## fim\n\n- c-0010 w\n", encoding="utf-8")
        self.assertEqual(self.erase_ana()[0], 2)          # one entry, two owners
        edits.write_text(f"## {self.b}\n\n- x\n\n## {self.a}\n\n  - {self.b} z\n", encoding="utf-8")
        self.assertEqual(self.erase_ana()[0], 0)
        self.assertIn("## (erased contact)\n\n  - ", edits.read_text(encoding="utf-8"))

    def test_truncated_contacts_row_is_not_trusted(self):
        p = self.cfg / "profiles/global.md"
        p.write_text("## Measured per source\n\n### source: gmail · learned_at: 2026-12-20\n"
                     "| contacts\n", encoding="utf-8")
        self.assertEqual(self.erase_ana()[0], 0)
        self.assertNotIn("### source", p.read_text(encoding="utf-8"))

    def test_comments_go_even_when_the_contact_opted_out(self):
        (self.state / "optout.jsonl").write_text(
            json.dumps({"contact_id": "c-0001", "ai_disabled": True}) + "\n", encoding="utf-8")
        self.assertEqual(self.left(), (0, []))
        text = (self.cfg / "contacts.yaml").read_text(encoding="utf-8")
        self.assertNotIn("Ana's entry", text)
        self.assertIn("ana@example.com", text)

    def test_malformed_contacts_are_refused_without_leaking(self):
        for body in ('  c-0001:\n    match: ana@example.com\n', "  c-0001:\n    match: 55119\n",
                     "  c-0001:\n    match: [011987654321]\n",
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
