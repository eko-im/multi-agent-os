#!/usr/bin/env python3
"""Report retired names found in a text file or folder.

The name list is a local CSV with the columns old_name,new_name. Keep it out of
the repository when the names are private.

In a folder only .md .txt .csv .json .yaml .yml files are read. A name broken
across two lines is not found.

Exit codes: 0 = clean, 1 = old names found, 2 = check failed or incomplete.
"""
import argparse
import csv
import os
import re
import sys
import unicodedata
from pathlib import Path

TEXT_SUFFIXES = {".md", ".txt", ".csv", ".json", ".yaml", ".yml"}


def normalize(text):
    return unicodedata.normalize("NFC", text)


def load_names(path):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        # A short row leaves None in the missing column.
        rows = [(normalize((r["old_name"] or "").strip()), (r["new_name"] or "").strip())
                for r in csv.DictReader(handle)]
    if not rows or not all(old and new for old, new in rows):
        raise ValueError("name list is empty or has blank cells")
    return [(old, new, re.compile(
        # Underscores around a name are markup; glued to a word they are not.
        r"(?<!\w)_*" + r"\s+".join(map(re.escape, old.split())) + r"_*(?!\w)",
        re.IGNORECASE)) for old, new in rows]


def list_files(folder, skip, errors):
    """Text files under folder; folders that cannot be read go to errors."""
    return sorted(path for base, _, names in os.walk(folder, onerror=errors.append)
                  for path in (Path(base, name) for name in names)
                  if path.suffix.lower() in TEXT_SUFFIXES
                  # A path that cannot be examined is kept, so that reading it fails aloud.
                  and (path.is_file() or not path.exists()) and path.resolve() != skip)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, help="file or folder to check")
    parser.add_argument("--names", type=Path, required=True,
                        help="CSV with columns old_name,new_name")
    parser.add_argument("--ignore", type=Path, action="append", default=[],
                        help="file or folder to skip (repeatable)")
    args = parser.parse_args()
    try:
        names, folder_errors = load_names(args.names), []
        if args.target.is_dir():
            files = list_files(args.target, args.names.resolve(), folder_errors)
        else:
            files = [args.target]
        ignore = [p.resolve(strict=True) for p in args.ignore]
        skipped = [p for p in files
                   if any(p.resolve().is_relative_to(i) for i in ignore)]
        for path in skipped:
            print(f"IGNORED: {path}")
        files = [p for p in files if p not in skipped]
        hits, found, unchecked = 0, set(), 0
        for error in folder_errors:
            if any(Path(error.filename).resolve().is_relative_to(i) for i in ignore):
                continue
            print(f"NOT CHECKED: {error.filename}: {error.strerror}")
            unchecked += 1
        if not files and not unchecked:
            raise ValueError("no text files to check")
        checked = 0
        for path in files:
            try:
                text = path.read_text(encoding="utf-8-sig")
                if "\0" in text:  # UTF-16 without a mark decodes as UTF-8
                    raise ValueError("NUL byte, probably not UTF-8")
            except (OSError, ValueError) as error:
                print(f"NOT CHECKED: {path}: {error}")
                unchecked += 1
                continue
            checked += 1
            lines = normalize(text).split("\n")
            for number, line in enumerate(lines, 1):
                for old, new, pattern in names:
                    if pattern.search(line):
                        print(f"{path}:{number}: {old} -> {new}")
                        hits += 1
                        found.add(old)
    except (OSError, ValueError, KeyError, csv.Error) as error:
        print(f"error: {error!r}", file=sys.stderr)
        return 2
    print(f"files={checked} hits={hits} "
          f"distinct_old_names={len(found)} ignored={len(skipped)} "
          f"unchecked={unchecked}")
    if unchecked:
        print("INCOMPLETE: some files or folders were not checked")
        return 2
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
