#!/usr/bin/env python3
"""Measure containment coverage, not task status.

Run: python3 skills/pulse/scripts/course_tree.py --anchor ID < tree.json
"""
import argparse
import json
import sys
from collections import defaultdict, deque


def _valid_id(value):
    return isinstance(value, str) and value != "" and value.isprintable() and value == value.strip()


def _hierarchy(doc):
    if not isinstance(doc, dict) or not isinstance(doc.get("nodes"), list):
        raise ValueError("Expected an object with a nodes array.")
    parents = {}
    complete = set()
    for node in doc["nodes"]:
        if not isinstance(node, dict) or not _valid_id(node.get("id")):
            raise ValueError("Each node needs a nonempty printable string ID without outer whitespace.")
        key = node["id"]
        if key in parents:
            raise ValueError("Duplicate node ID.")
        refs = node.get("parents")
        if not isinstance(refs, list) or not all(map(_valid_id, refs)):
            raise ValueError("Each node needs an explicit parents array of IDs.")
        if len(set(refs)) != len(refs):
            raise ValueError("Duplicate parent reference.")
        parents[key] = refs
        if not isinstance(node.get("children_complete", False), bool):
            raise ValueError("children_complete must be boolean when supplied.")
        if node.get("children_complete"):
            complete.add(key)
    return parents, complete


def _topology(parents):
    """Validate the whole map, including cycles outside the selected roots."""
    children = defaultdict(list)
    remaining = {}
    ready = deque()
    for key in sorted(parents):  # Stable root and sibling order, independent of input order.
        remaining[key] = len(parents[key])
        if not parents[key]:
            ready.append(key)
        for parent in parents[key]:
            if parent not in parents:
                raise ValueError("Unknown parent ID.")
            children[parent].append(key)

    order = []
    while ready:
        key = ready.popleft()
        order.append(key)
        for child in children.get(key, ()):
            remaining[child] -= 1
            if not remaining[child]:
                ready.append(child)
    if len(order) != len(parents):
        raise ValueError("Cycle in the parents hierarchy.")
    return order, children


def walk_course_tree(doc, anchor):
    parents, complete = _hierarchy(doc)
    if not _valid_id(anchor) or anchor not in parents:
        raise ValueError("Expected an existing anchor ID.")
    topology, children = _topology(parents)
    ancestors = {anchor}
    for key in reversed(topology):
        if key in ancestors:
            ancestors.update(parents[key])
    roots = [key for key in topology if not parents[key] and key in ancestors]

    # Only descend from these roots. A sibling's other parents do not widen scope.
    included = set(roots)
    order = []
    for key in topology:
        if key in included:
            order.append(key)
            included.update(children.get(key, ()))
    frontier = [key for key in order if key not in complete]
    leaves = [key for key in order if key in complete and key not in children]
    return {"anchor": anchor, "roots": roots, "order": order, "leaves": leaves,
            "frontier": frontier, "coverage": "PARTIAL" if frontier else "COMPLETE"}


def _unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON key.")
    return obj


def _reject_constant(value):
    raise ValueError("Non-finite number is not JSON.")


def _error(message, code=-32602):
    error = {"code": code, "message": message, "data": {
        "instructions": "Correct the map and run: python3 skills/pulse/scripts/course_tree.py --anchor ID < tree.json"
    }}
    print(json.dumps({"jsonrpc": "2.0", "id": None, "error": error}), file=sys.stderr)
    return 2


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(_error("Expected exactly one --anchor ID."))  # Never echo raw arguments.


def main():
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--anchor", action="append", required=True, metavar="ID")
    args = parser.parse_args()
    if len(args.anchor) != 1:
        parser.error("duplicate anchor")
    try:
        doc = json.load(sys.stdin.buffer, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        return _error("Expected valid JSON with unique object keys.", -32700)
    try:
        result = walk_course_tree(doc, args.anchor[0])
    except ValueError as exc:
        return _error(str(exc))
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
