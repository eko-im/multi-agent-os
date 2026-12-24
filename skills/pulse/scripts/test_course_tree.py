#!/usr/bin/env python3
"""Run: python3 skills/pulse/scripts/test_course_tree.py"""
import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import course_tree as ct  # noqa: E402


def _node(key, *parents, complete=True):
    return {"id": key, "parents": list(parents), "children_complete": complete}


class TestCourseTree(unittest.TestCase):
    def test_all_anchor_roots_siblings_and_shared_leaf_once(self):
        nodes = [_node("B"), _node("A"), _node("left", "A"), _node("right", "B"),
                 _node("anchor", "right", "left"), _node("sibling", "A"),
                 _node("leaf", "sibling", "anchor")]
        expected = {"anchor": "anchor", "roots": ["A", "B"],
                    "order": ["A", "B", "left", "sibling", "right", "anchor", "leaf"],
                    "leaves": ["leaf"], "frontier": [], "coverage": "COMPLETE"}
        self.assertEqual(ct.walk_course_tree({"nodes": nodes}, "anchor"), expected)
        self.assertEqual(ct.walk_course_tree({"nodes": nodes[::-1]}, "anchor"), expected)

    def test_external_co_parent_and_dependencies_do_not_extend_scope(self):
        doc = {"nodes": [_node("A"), _node("X", complete=False), _node("anchor", "A"),
                         _node("shared", "X", "A"), _node("other", "X"), _node("child", "shared")],
               "edges": [{"from": "anchor", "to": "other", "type": "depends-on"}]}
        result = ct.walk_course_tree(doc, "anchor")
        self.assertEqual(result["roots"], ["A"])
        self.assertEqual(result["order"], ["A", "anchor", "shared", "child"])
        self.assertEqual(result["leaves"], ["anchor", "child"])
        self.assertEqual(result["coverage"], "COMPLETE")

    def test_unknown_children_are_frontier_even_with_known_children_or_done_status(self):
        doc = {"nodes": [_node("root", complete=False), _node("known", "root"),
                         {"id": "cut", "parents": ["root"], "status": "done"}]}
        result = ct.walk_course_tree(doc, "known")
        self.assertEqual(result["frontier"], ["root", "cut"])
        self.assertEqual(result["leaves"], ["known"])
        self.assertEqual(result["coverage"], "PARTIAL")

    def test_deep_chain_is_iterative_in_both_directions(self):
        ids = [str(i) for i in range(2001)]
        nodes = [_node(ids[0])] + [_node(child, parent) for parent, child in zip(ids, ids[1:])]
        result = ct.walk_course_tree({"nodes": nodes}, ids[-1])
        self.assertEqual(result["roots"], [ids[0]])
        self.assertEqual(result["order"], ids)
        self.assertEqual(result["leaves"], [ids[-1]])

    def test_invalid_nodes_and_conflicts(self):
        for bad in (None, {}, {"id": "B"}, {"id": "B", "parents": "A"}, {"parents": []},
                    _node("A", complete=False), _node("B", "missing"), _node("B", "A", "A"),
                    _node("B", complete=1), _node("B", complete=None), _node("B", complete="false")):
            with self.subTest(node=bad), self.assertRaises(ValueError):
                ct.walk_course_tree({"nodes": [_node("A"), bad]}, "A")

    def test_invalid_ids_parent_refs_and_anchors(self):
        for bad in (None, False, 1, [], {}, "", " ", " A", "A\nB"):
            with self.subTest(value=bad):
                for node in (_node(bad), _node("B", bad)):
                    with self.assertRaises(ValueError):
                        ct.walk_course_tree({"nodes": [_node("A"), node]}, "A")
                with self.assertRaises(ValueError):
                    ct.walk_course_tree({"nodes": [_node("A")]}, bad)

    def test_rejects_cycles_even_on_an_unrelated_branch(self):
        for nodes in ([_node("A", "A")], [_node("A", "B"), _node("B", "A")],
                      [_node("A"), _node("B", "C"), _node("C", "B")]):
            with self.subTest(nodes=nodes), self.assertRaisesRegex(ValueError, "Cycle"):
                ct.walk_course_tree({"nodes": nodes}, "A")

    def test_invalid_document(self):
        for doc in (None, [], {}, {"nodes": {}}, {"nodes": []}):
            with self.subTest(doc=doc), self.assertRaises(ValueError):
                ct.walk_course_tree(doc, "A")


class TestCLI(unittest.TestCase):
    def run_cli(self, text, *args):
        return subprocess.run([sys.executable, ct.__file__, *args], input=text,
                              capture_output=True, text=True)

    def test_single_root_preserves_opaque_id(self):
        key = "É-01/Task:7"
        result = self.run_cli(json.dumps({"nodes": [dict(_node(key), status="open")]}), "--anchor", key)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"anchor": key, "roots": [key], "order": [key],
                         "leaves": [key], "frontier": [], "coverage": "COMPLETE"})

    def test_rejects_invalid_input_without_echo_or_partial_result(self):
        valid = json.dumps({"nodes": [_node("A")]})
        for text, args in (("{private", ["--anchor", "A"]),
                           ('{"nodes":[{"id":"A","parents":[]}],"value":NaN}', ["--anchor", "A"]),
                           ('{"nodes":[],"nodes":[{"id":"A","parents":[]}]}', ["--anchor", "A"]),
                           (valid, ["--anchor", "private"]), (valid, []),
                           (valid, ["--anchor", "private", "--anchor", "A"]),
                           (valid, ["--anchor", "A", "--private"])):
            with self.subTest(text=text, args=args):
                result = self.run_cli(text, *args)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("private", result.stderr)
                self.assertIn(json.loads(result.stderr)["error"]["code"], (-32700, -32602))


if __name__ == "__main__":
    unittest.main(verbosity=2)
