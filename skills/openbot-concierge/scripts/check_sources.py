#!/usr/bin/env python3
"""Compare the official OpenBot sources with references/state.json.

Read-only unless --write is given. Standard library only. It downloads text and hashes it;
it never runs or interprets what it downloads.

Exit: 0 nothing changed · 10 something changed · 1 a source could not be read, state.json is
invalid, or the review id does not match · 2 wrong arguments.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import hashlib
import http.client
import json
import pathlib
import re
import sys
import urllib.request

STATE = pathlib.Path(__file__).resolve().parent.parent / "references" / "state.json"
LATEST = "https://api.github.com/repos/openbot-hub/openbot/releases/latest"
ALLOWED = (
    "https://raw.githubusercontent.com/openbot-hub/openbot/",
    "https://api.github.com/repos/openbot-hub/openbot/",
    "https://openbot.run/",
)
TAG = re.compile(r"v\d+\.\d+\.\d+")
MAX_BYTES = 20_000_000
TIMEOUT = 30


class OfficialRedirects(urllib.request.HTTPRedirectHandler):
    """Refuse a redirect that leaves the official sources, before it is requested."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith(ALLOWED):
            raise ValueError(f"redirect outside the official sources: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = urllib.request.build_opener(OfficialRedirects)


def fetch(url: str) -> bytes:
    if not url.startswith(ALLOWED):
        raise ValueError(f"not an official OpenBot source: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "openbot-concierge-check"})
    try:
        with OPENER.open(request, timeout=TIMEOUT) as response:
            expected = response.length  # None when the server does not announce a size
            data = response.read(MAX_BYTES + 1)
    except http.client.HTTPException as error:
        raise ValueError(f"broken HTTP answer ({type(error).__name__}): {error}") from error
    if len(data) > MAX_BYTES:
        raise ValueError("larger than the size limit")
    if expected is not None and len(data) < expected:
        raise ValueError(f"incomplete download: {len(data)} of {expected} bytes")
    if not data:
        raise ValueError("empty answer")
    return data


def latest_tag() -> str:
    tag = json.loads(fetch(LATEST)).get("tag_name", "")
    if not TAG.fullmatch(tag):
        raise ValueError(f"unexpected release tag: {tag!r}")
    return tag


def digest(source: dict, tag: str) -> tuple[str, str]:
    """Return (sha256, error). Exactly one of them is empty."""
    try:
        return hashlib.sha256(fetch(source["url"].replace("{tag}", tag))).hexdigest(), ""
    except (OSError, ValueError) as error:
        return "", str(error)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tag", help="check this tag, such as v0.96.9, instead of the latest release")
    parser.add_argument("--write", action="store_true", help="store the version of --tag, the date and the hashes")
    parser.add_argument("--expect", help="the review id that the check printed; --write refuses other content")
    args = parser.parse_args()
    if args.write and not (args.tag and args.expect):
        parser.error("--write needs --tag and --expect: store only the content that you reviewed")
    if args.tag and not TAG.fullmatch(args.tag):
        parser.error("--tag must look like v0.96.9")

    try:
        state = json.loads(STATE.read_text(encoding="utf-8"))
        tag = args.tag or latest_tag()
    except (OSError, ValueError) as error:
        print(f"ERROR {error}", file=sys.stderr)
        return 1

    sources = state["sources"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda source: digest(source, tag), sources))

    failed = [(s["id"], error) for s, (_, error) in zip(sources, results) if error]
    for name, error in failed:
        print(f"ERROR {name}: {error}", file=sys.stderr)
    if failed:
        return 1

    version = tag[1:]
    lines = [f"{s['id']} {sha}" for s, (sha, _) in zip(sources, results)]
    review_id = hashlib.sha256("\n".join([tag, *lines]).encode()).hexdigest()[:16]
    if args.write and args.expect != review_id:
        print(f"ERROR the sources changed after the review: expected {args.expect}, found {review_id}. "
              "Nothing written. Review again.", file=sys.stderr)
        return 1

    new_release = version != state["verified_version"]
    changed = [s for s, (sha, _) in zip(sources, results) if sha != s["sha256"]]
    if not new_release and not changed:
        print(f"unchanged: {state['verified_version']}, {len(sources)} sources")
        return 0

    if new_release:
        print(f"release: {state['verified_version']} -> {version}")
    for source in changed:
        print(f"changed: {source['id']} -> topics: {', '.join(source['topics'])}")

    print(f"review id: {review_id} (tag {tag})")

    if args.write:
        state["verified_version"] = version
        state["verified_at"] = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
        for source, (sha, _) in zip(sources, results):
            source["sha256"] = sha
        STATE.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("state.json written")
    return 10


if __name__ == "__main__":
    sys.exit(main())
