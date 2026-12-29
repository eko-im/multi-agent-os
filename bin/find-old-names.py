#!/usr/bin/env python3
"""Report retired names found in a text file or folder.

The name list is a local CSV with the columns old_name,new_name. Keep it out of
the repository when the names are private.

In a folder only .md .txt .csv .json .yaml .yml files are read. Linked folders
and broken links are listed as not checked. An old name counts wherever it
stands, also inside its own new name. Not found: a name broken across two lines,
written with escapes (JSON "\\u00e9"), or glued to other letters, as in text
without spaces between words.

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
        rows = []
        for row in csv.DictReader(handle, strict=True):
            if None in row or None in row.values():
                raise ValueError(f"name list has a row with the wrong number of columns: {row}")
            rows.append((normalize(row["old_name"].strip()), row["new_name"].strip()))
    if not rows or not all(old and new for old, new in rows):
        raise ValueError("name list is empty or has blank cells")
    return [(old, new, re.compile(
        # Underscores around a name are markup; glued to a word they are not.
        # In JSON and YAML strings a name may follow an escape such as \n.
        r"(?:(?<!\w)|(?<=\\[nrt]))_*" + r"\s+".join(map(re.escape, old.split())) + r"_*(?!\w)",
        re.IGNORECASE)) for old, new in rows]


def is_ignored(path, ignore):
    # realpath, unlike Path.resolve, does not raise on a link loop.
    return any(Path(os.path.realpath(path)).is_relative_to(i) for i in ignore)


def list_files(folder, name_list):
    """Return the text files under folder and the (path, reason) pairs that cannot be read."""
    files, blocked = [], []

    def failed(error):
        blocked.append((Path(error.filename), error.strerror))

    for base, folders, names in os.walk(folder, onerror=failed):
        blocked += [(Path(base, name), "linked folder")
                    for name in folders if os.path.islink(os.path.join(base, name))]
        for path in (Path(base, name) for name in names):
            if os.path.islink(path) and not os.path.exists(path):
                blocked.append((path, "broken link"))  # could be a folder
            elif (path.suffix.lower() not in TEXT_SUFFIXES
                    or os.path.realpath(path) == os.path.realpath(name_list)):
                continue
            elif os.path.exists(path) and not os.path.isfile(path):
                blocked.append((path, "not a regular file"))
            else:  # also a path that cannot be examined: reading it fails aloud
                files.append(path)
    return sorted(files), sorted(blocked)


def fail(error):
    """Report the error and return 2, also when the output itself is broken."""
    try:
        print(f"error: {error!r}", file=sys.stderr, flush=True)
    except OSError:
        pass
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream:
                stream.close()  # or Python retries a failed write at exit and returns 120
        except OSError:
            pass
    return 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, help="file or folder to check")
    parser.add_argument("--names", type=Path, required=True,
                        help="CSV with columns old_name,new_name")
    parser.add_argument("--ignore", type=Path, action="append", default=[],
                        help="file or folder to skip (repeatable)")
    args = parser.parse_args()
    try:
        if sys.stdout is None:
            raise OSError("standard output is closed")
        names, blocked = load_names(args.names), []
        if args.target.is_dir():
            files, blocked = list_files(args.target, args.names)
        else:
            files = [args.target]
        for path in args.ignore:
            if not os.path.lexists(path):
                raise FileNotFoundError(f"--ignore path does not exist: {path}")
        ignore = [os.path.realpath(p) for p in args.ignore]
        skipped = [p for p in files if is_ignored(p, ignore)]
        for path in skipped:
            print(f"IGNORED: {path}")
        files = [p for p in files if p not in skipped]
        blocked = [(p, reason) for p, reason in blocked if not is_ignored(p, ignore)]
        for path, reason in blocked:
            print(f"NOT CHECKED: {path}: {reason}")
        if not files and not blocked:
            raise ValueError("no text files to check")
        hits, found, unchecked = 0, set(), len(blocked)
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
        print(f"files={checked} hits={hits} "
              f"distinct_old_names={len(found)} ignored={len(skipped)} "
              f"unchecked={unchecked}")
        if unchecked:
            print("INCOMPLETE: some files or folders were not checked")
        sys.stdout.flush()  # a full disk or closed pipe must fail here, not at exit
    except (OSError, ValueError, KeyError, csv.Error) as error:
        return fail(error)
    if unchecked:
        return 2
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
