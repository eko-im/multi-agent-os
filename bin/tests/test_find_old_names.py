#!/usr/bin/env python3
"""Tests for bin/find-old-names.py. Every name here is made up.

Run: python3 bin/tests/test_find_old_names.py
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "find-old-names.py"
NAMES = "old_name,new_name\nRusty Robot,Shiny Robot\nPaper Pilot,Cloud Pilot\nCafé Clerk,Desk Clerk\n"


class FindOldNames(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.docs = self.root / "docs"
        self.docs.mkdir()
        self.names = self.root / "names.csv"
        self.names.write_text(NAMES, encoding="utf-8")

    def write(self, name, content):
        path = self.docs / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path

    def run_script(self, target=None, *extra):
        done = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), str(target or self.docs),
             "--names", str(self.names), *map(str, extra)],
            capture_output=True, text=True, check=False, timeout=60)
        self.assertNotIn("Traceback", done.stderr)
        return done.returncode, done.stdout + done.stderr

    def test_clean_text(self):
        self.write("a.md", "Shiny Robot and a paper plane with a pilot.\n")
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        self.assertIn("files=1 hits=0", out)

    def test_reports_file_line_and_new_name(self):
        path = self.write("a.md", "first line\nAsk rusty   ROBOT today.\n")
        code, out = self.run_script()
        self.assertEqual(code, 1, out)
        self.assertIn(f"{path}:2: Rusty Robot -> Shiny Robot", out)

    def test_single_file_target(self):
        code, out = self.run_script(self.write("a.md", "Paper Pilot\n"))
        self.assertEqual(code, 1, out)

    def test_decomposed_accents_match(self):
        self.write("a.md", "Cafe\u0301 Clerk\n")
        self.assertEqual(self.run_script()[0], 1)

    def test_underscore_markup_matches(self):
        self.write("a.md", "_Rusty Robot_\n__Paper Pilot__\n(_Rusty Robot_).\n")
        code, out = self.run_script()
        self.assertEqual(code, 1, out)
        self.assertIn("hits=3", out)

    def test_name_glued_to_a_word_is_not_a_hit(self):
        self.write("a.md", "xRusty Robot\nRusty Robots\nfoo_Rusty Robot\nRusty Robot_bar\nRusty Robot2\n")
        self.assertEqual(self.run_script()[0], 0)

    def test_undecodable_file_does_not_stop_or_pass(self):
        self.write("a.md", b"Rusty Robot sess\xe3o\n")
        self.write("b.md", "Paper Pilot\n")
        code, out = self.run_script()
        self.assertEqual(code, 2, out)
        self.assertIn("NOT CHECKED", out)
        self.assertIn("Paper Pilot -> Cloud Pilot", out)
        self.assertIn("INCOMPLETE", out)

    def test_utf16_without_mark_does_not_pass_as_clean(self):
        self.write("a.md", "Rusty Robot\n".encode("utf-16-le"))
        code, out = self.run_script()
        self.assertEqual(code, 2, out)
        self.assertIn("NOT CHECKED", out)

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "needs a non-root POSIX user")
    def test_unreadable_folder_does_not_pass_as_clean(self):
        self.write("a.md", "clean\n")
        closed = self.write("closed/b.md", "Rusty Robot\n").parent
        self.addCleanup(closed.chmod, 0o700)
        for mode in (0o000, 0o400):  # cannot list; can list but not open
            with self.subTest(mode=oct(mode)):
                closed.chmod(mode)
                code, out = self.run_script()
                self.assertEqual(code, 2, out)
                self.assertIn("files=1 hits=0 distinct_old_names=0 ignored=0 unchecked=1", out)
        closed.chmod(0)
        self.assertEqual(self.run_script(None, "--ignore", closed)[0], 0)

    def test_linked_folder_is_listed_as_not_checked(self):
        self.write("a.md", "clean\n")
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "b.md").write_text("Rusty Robot\n", encoding="utf-8")
        (self.docs / "link").symlink_to(outside, target_is_directory=True)
        code, out = self.run_script()
        self.assertEqual(code, 2, out)
        self.assertIn("link: linked folder", out)
        self.assertEqual(self.run_script(None, "--ignore", self.docs / "link")[0], 0)

    def test_link_loop_and_broken_link_are_listed_as_not_checked(self):
        self.write("a.md", "Rusty Robot\n")
        (self.docs / "loop.md").symlink_to("loop.md")
        (self.docs / "gone.md").symlink_to("nowhere.md")
        code, out = self.run_script()
        self.assertEqual(code, 2, out)
        self.assertIn("files=1 hits=1 distinct_old_names=1 ignored=0 unchecked=2", out)
        code, out = self.run_script(None, "--ignore", self.docs / "loop.md", "--ignore", self.docs / "gone.md")
        self.assertEqual(code, 1, out)

    def test_broken_link_without_a_text_suffix_does_not_pass_as_clean(self):
        self.write("a.md", "clean\n")
        (self.docs / "shared").symlink_to(self.root / "unmounted")
        code, out = self.run_script()
        self.assertEqual(code, 2, out)
        self.assertIn("shared: broken link", out)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "needs mkfifo")
    def test_special_file_is_listed_as_not_checked(self):
        self.write("a.md", "clean\n")
        os.mkfifo(self.docs / "pipe.md")
        code, out = self.run_script()
        self.assertEqual(code, 2, out)
        self.assertIn("pipe.md: not a regular file", out)

    def test_punctuation_and_accents_in_the_list_are_literal(self):
        self.names.write_text("old_name,new_name\nMr. Bolt (old),Bolt\nCafe\u0301 Clerk,Clerk\n", encoding="utf-8")
        self.write("a.md", "Mr. Bolt (old)\nCaf\u00e9 Clerk\nMrs Bolt old\n")
        code, out = self.run_script()
        self.assertEqual(code, 1, out)
        self.assertIn("a.md:1: Mr. Bolt (old) -> Bolt", out)
        self.assertIn("a.md:2: ", out)
        self.assertNotIn("a.md:3: ", out)

    def test_name_after_a_string_escape(self):
        self.write("a.json", '{"t": "Hello\\nRusty Robot\\tPaper Pilot"}\n')
        code, out = self.run_script()
        self.assertEqual(code, 1, out)
        self.assertIn("hits=2", out)

    @unittest.skipUnless(os.path.exists("/dev/full"), "needs /dev/full")
    def test_failed_output_is_not_a_result(self):
        self.write("a.md", "clean\n")
        command = f'"{sys.executable}" "{SCRIPT}" "{self.docs}" --names "{self.names}"'
        for unbuffered in ("", "1"):
            for redirect in (">/dev/full", ">/dev/full 2>&1", ">&-", ">&- 2>&-"):
                with self.subTest(unbuffered=unbuffered, redirect=redirect):
                    done = subprocess.run(["sh", "-c", f"{command} {redirect}"], check=False,
                                          stderr=subprocess.DEVNULL,
                                          env={**os.environ, "PYTHONUNBUFFERED": unbuffered})
                    self.assertEqual(done.returncode, 2)

    def test_every_text_suffix_in_any_case_and_byte_order_mark(self):
        self.names.write_text(NAMES, encoding="utf-8-sig")
        for suffix in ("md", "txt", "csv", "json", "yaml", "yml", "MD"):
            self.write(f"{suffix}/file.{suffix}", b"\xef\xbb\xbfRusty Robot\n")
        self.write("file.py", "Rusty Robot\n")
        code, out = self.run_script()
        self.assertEqual(code, 1, out)
        self.assertIn("files=7 hits=7", out)

    def test_name_list_inside_the_folder_is_not_reported(self):
        self.names = self.write("names.csv", NAMES)
        self.write("a.md", "clean\n")
        self.assertEqual(self.run_script()[0], 0)

    def test_ignore_file_and_folder(self):
        self.write("current.md", "Rusty Robot\n")
        self.write("old/log.md", "Paper Pilot\n")
        self.write("record.md", "Paper Pilot\n")
        code, out = self.run_script(None, "--ignore", self.docs / "old",
                                    "--ignore", self.docs / "record.md")
        self.assertEqual(code, 1, out)
        self.assertIn("hits=1 distinct_old_names=1 ignored=2", out)

    def test_bad_ignore_path_is_an_error(self):
        self.write("a.md", "clean\n")
        self.assertEqual(self.run_script(None, "--ignore", self.docs / "nope")[0], 2)

    def test_nothing_left_to_check_is_an_error(self):
        self.write("a.md", "clean\n")
        self.assertEqual(self.run_script(None, "--ignore", self.docs)[0], 2)

    def test_bad_name_lists_are_errors(self):
        self.write("a.md", "clean\n")
        for content in ("", "old_name,new_name\n", "old_name,new_name\nRusty Robot,\n",
                        "old_name,new_name\nRusty Robot\n", "old,new\na,b\n",
                        "old_name,new_name\nRobot, Rusty,Shiny Robot\n",
                        'old_name,new_name\nRusty Robot,"Shiny Robot\nPaper Pilot,Cloud Pilot\n'):
            with self.subTest(content=content):
                self.names.write_text(content, encoding="utf-8")
                self.assertEqual(self.run_script()[0], 2)


if __name__ == "__main__":
    unittest.main()
