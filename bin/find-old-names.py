#!/usr/bin/env python3
"""Report retired bot names found in a text file or folder.

Exit codes: 0 = clean, 1 = old names found, 2 = check failed or incomplete.
"""
import argparse
import csv
import re
import sys
import unicodedata
from pathlib import Path

TEXT_SUFFIXES = {".md", ".txt", ".csv", ".json", ".yaml", ".yml"}


def normalize(text):
    return unicodedata.normalize("NFC", text)


def load_names(path):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = [(normalize(r["old_name"].strip()), r["new_name"].strip())
                for r in csv.DictReader(handle)]
    if not rows or not all(old and new for old, new in rows):
        raise ValueError("name list is empty or has blank cells")
    return [(old, new, re.compile(
        # Underscores around a name are markup; glued to a word they are not.
        r"(?<!\w)_*" + r"\s+".join(map(re.escape, old.split())) + r"_*(?!\w)",
        re.IGNORECASE)) for old, new in rows]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, help="file or folder to check")
    parser.add_argument("--names", type=Path, required=True,
                        help="CSV with columns old_name,new_name")
    parser.add_argument("--ignore", type=Path, action="append", default=[],
                        help="file or folder to skip (repeatable)")
    args = parser.parse_args()
    try:
        names = load_names(args.names)
        if args.target.is_dir():
            files = sorted(p for p in args.target.rglob("*")
                           if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES
                           and p.resolve() != args.names.resolve())
        else:
            files = [args.target]
        ignore = [p.resolve(strict=True) for p in args.ignore]
        skipped = [p for p in files
                   if any(p.resolve().is_relative_to(i) for i in ignore)]
        for path in skipped:
            print(f"IGNORED: {path}")
        files = [p for p in files if p not in skipped]
        if not files:
            raise ValueError("no text files to check")
        hits, found, unchecked = 0, set(), 0
        for path in files:
            try:
                text = path.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeError) as error:
                print(f"NOT CHECKED: {path}: {error}")
                unchecked += 1
                continue
            lines = normalize(text).split("\n")
            for number, line in enumerate(lines, 1):
                for old, new, pattern in names:
                    if pattern.search(line):
                        print(f"{path}:{number}: {old} -> {new}")
                        hits += 1
                        found.add(old)
    except (OSError, UnicodeError, ValueError, KeyError) as error:
        print(f"error: {error!r}", file=sys.stderr)
        return 2
    print(f"files={len(files) - unchecked} hits={hits} "
          f"distinct_old_names={len(found)} ignored={len(skipped)} "
          f"unchecked={unchecked}")
    if unchecked:
        print("INCOMPLETE: some files were not checked")
        return 2
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
