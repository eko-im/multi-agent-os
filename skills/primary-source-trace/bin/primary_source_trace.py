#!/usr/bin/env python3
"""primary-source-trace: the mechanical part of "secondary source -> primary source".

Subcommands:
  setup <venv-dir>   Create a venv and install the hash-pinned deps (bin/requirements.txt).
  fetch <url> --out DIR [--lang pt,en] [--follow N] [--primary-lang en]
                     For a YouTube URL: write title/channel/date/duration/description/chapters
                     (yt-dlp, oEmbed fallback for title/channel), every link in the description
                     with its context line, ranked primary-source candidates, and the transcript
                     (youtube-transcript-api). When YouTube blocks the transcript, use an official
                     transcript page linked in the description (its text/markdown alternate when
                     the page offers one). For any other URL: save the page text and its links.
                     --follow N runs the same fetch on the top N candidates into DIR/primary-<k>/.

Outputs (DIR): source.json (manifest), description.txt, transcript.txt ([mm:ss] lines),
transcript.json (segments) or transcript.official.md, page.md for a non-YouTube URL.
stdout: one JSON summary. Nothing here decides what is primary: candidates are ranked by
fixed rules for the agent to confirm by reading them.

Exit codes ([C06]): 0 ok (a fallback was used: stderr says so, manifest transcript.status says
"blocked-fallback-used") · 2 usage or missing dependency (JSON error on stderr, with the fix)
· 3 YouTube blocked the transcript and no official transcript page was found
· 4 no transcript exists (disabled / none in any language) and no official page was found.
Self-heal: never dispatches a self-heal agent (deviation from docs/self-heal-relay.md): every
input is untrusted web content, and relaying it to an agent is a prompt-injection path.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

VERSION = "0.1.0"
UA = f"primary-source-trace/{VERSION} (MAOS skill)"
MAX_BYTES = 5 * 1024 * 1024
TIMEOUT = 20
EXIT_USAGE, EXIT_BLOCKED, EXIT_NO_TRANSCRIPT = 2, 3, 4
REQUIREMENTS = Path(__file__).resolve().parent / "requirements.txt"

URL_RE = re.compile(r"https?://[^\s<>\"')\]]+")
YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
PRIMARY_WORDS = ("palestra", "original", "talk", "fonte", "source", "paper", "artigo", "estudo",
                 "study", "post", "referência", "referencia", "reference", "speaker", "transcript",
                 "transcrição", "transcricao", "keynote", "slides", "docs", "repo")
PROMO_WORDS = ("cupom", "coupon", "desconto", "discount", "formação", "curso", "course", "ebook",
               "livro", "hospedagem", "hosting", "pagamento", "payment", "siga", "follow me",
               "instagram", "tiktok", "patreon", "membro", "sponsor", "patrocin", "tickets", "afiliad")
PROMO_HOSTS = ("instagram.com", "tiktok.com", "facebook.com", "hostinger.com", "patreon.com",
               "linktr.ee", "discord.gg", "wa.me", "t.me")
TRANSCRIPT_WORDS = ("transcript", "transcrição", "transcricao")


def die(code: int, message: str, instructions: str = "") -> None:
    err = {"error": {"code": code, "message": message, "data": {"instructions": instructions}}}
    print(json.dumps(err, ensure_ascii=False), file=sys.stderr)
    print(f"primary-source-trace: {message}" + (f"\n  fix: {instructions}" if instructions else ""),
          file=sys.stderr)
    sys.exit(code)


def video_id(url: str) -> str | None:
    """11-char YouTube id from watch, youtu.be, shorts, embed, live URLs or a bare id."""
    if YT_ID_RE.match(url):
        return url
    p = urllib.parse.urlparse(url)
    host = (p.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    if host == "youtu.be":
        cand = p.path.strip("/").split("/")[0]
    elif host in ("youtube.com", "music.youtube.com", "youtube-nocookie.com"):
        q = urllib.parse.parse_qs(p.query).get("v", [""])[0]
        parts = p.path.strip("/").split("/")
        cand = q or (parts[1] if len(parts) > 1 and parts[0] in ("shorts", "embed", "live", "v") else "")
    else:
        return None
    return cand if YT_ID_RE.match(cand) else None


def http_get(url: str, accept: str = "*/*") -> tuple[str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        body = r.read(MAX_BYTES + 1)[:MAX_BYTES]
        ctype = r.headers.get("Content-Type", "")
        charset = r.headers.get_content_charset() or "utf-8"
    return body.decode(charset, errors="replace"), ctype


class _Page(HTMLParser):
    """Collect visible text, links and a text/markdown alternate from an HTML page."""
    SKIP = {"script", "style", "noscript", "svg", "head"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self.links: list[str] = []
        self.markdown_alt: str | None = None
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and (a.get("rel") or "").lower() == "alternate" \
                and (a.get("type") or "").lower() == "text/markdown" and a.get("href"):
            self.markdown_alt = a["href"]
        if tag == "a" and a.get("href", "").startswith("http"):
            self.links.append(a["href"])
        if tag in self.SKIP:
            self._skip += 1
        if tag in ("p", "br", "div", "li", "h1", "h2", "h3", "h4", "tr"):
            self.text.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.text.append(data)


def fetch_page(url: str) -> dict:
    """Page text, preferring its text/markdown alternate. Raises on network errors."""
    body, ctype = http_get(url, "text/markdown, text/html;q=0.9, */*;q=0.5")
    if "markdown" in ctype or url.endswith(".md"):
        return {"url": url, "method": "markdown", "text": body, "links": URL_RE.findall(body)}
    page = _Page()
    page.feed(body)
    if page.markdown_alt:
        alt = urllib.parse.urljoin(url, page.markdown_alt)
        try:
            md, _ = http_get(alt, "text/markdown")
            return {"url": alt, "method": "markdown-alternate", "text": md, "links": URL_RE.findall(md)}
        except OSError:
            pass
    text = re.sub(r"\n\s*\n+", "\n\n", "".join(page.text)).strip()
    return {"url": url, "method": "html-text", "text": html.unescape(text), "links": page.links}


def classify(url: str, context: str, self_id: str | None) -> str:
    host = (urllib.parse.urlparse(url).hostname or "").lower().removeprefix("www.")
    ctx = context.lower()
    if any(host == h or host.endswith("." + h) for h in PROMO_HOSTS) or any(w in ctx for w in PROMO_WORDS):
        return "promo"
    vid = video_id(url)
    if vid:
        return "self" if vid == self_id else "video"
    if any(w in ctx for w in TRANSCRIPT_WORDS) or "transcript" in url.lower():
        return "transcript-page"
    if host == "github.com":
        return "repo"
    if host in ("x.com", "twitter.com", "linkedin.com", "bsky.app", "threads.net", "medium.com", "substack.com") \
            or host.endswith(".substack.com"):
        return "post"
    if host.endswith("arxiv.org") or host.endswith("doi.org"):
        return "paper"
    return "link"


def extract_links(text: str, self_id: str | None = None) -> list[dict]:
    """Every URL with its context (its own line, else the closest non-empty line above)."""
    out, seen = [], set()
    lines = text.splitlines()
    for i, line in enumerate(lines):
        for m in URL_RE.finditer(line):
            url = m.group(0).rstrip(".,;:")
            if url in seen:
                continue
            seen.add(url)
            ctx = line.replace(m.group(0), "").strip(" :-–—→>|")
            j = i - 1
            while not ctx and j >= 0:
                ctx = lines[j].strip()
                j -= 1
            kind = classify(url, ctx, self_id)
            out.append({"url": url, "context": ctx[:200], "kind": kind, "line": i + 1})
    return out


def rank_candidates(links: list[dict]) -> list[dict]:
    """Fixed-rule ranking of primary-source candidates; promo and self links are excluded."""
    weight = {"video": 2, "transcript-page": 2, "paper": 2, "repo": 1, "post": 1, "link": 0}
    ranked = []
    for link in links:
        if link["kind"] not in weight:
            continue
        ctx = link["context"].lower()
        score = weight[link["kind"]] + 3 * any(w in ctx for w in PRIMARY_WORDS)
        ranked.append({**link, "score": score})
    ranked.sort(key=lambda c: (-c["score"], c["line"]))
    return ranked


def ts(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def youtube_metadata(url: str) -> dict:
    """yt-dlp metadata; oEmbed for title/channel when yt-dlp fails."""
    meta: dict = {"metadata_method": None}
    try:
        import yt_dlp  # noqa: PLC0415
        with yt_dlp.YoutubeDL({"quiet": True, "skip_download": True, "no_warnings": True,
                               "noplaylist": True}) as ydl:
            info = ydl.extract_info(url, download=False, process=False)
        for k in ("title", "channel", "channel_url", "upload_date", "duration", "description"):
            meta[k] = info.get(k)
        meta["chapters"] = [{"start": c.get("start_time"), "title": c.get("title")}
                            for c in info.get("chapters") or []]
        meta["metadata_method"] = "yt-dlp"
        return meta
    except Exception as exc:  # yt-dlp raises its own DownloadError family
        meta["metadata_error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
    try:
        body, _ = http_get("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(url, safe=""))
        o = json.loads(body)
        meta.update(title=o.get("title"), channel=o.get("author_name"), channel_url=o.get("author_url"),
                    description=None, chapters=[], metadata_method="oembed")
    except (OSError, ValueError) as exc:
        meta["oembed_error"] = f"{type(exc).__name__}: {exc}"
    return meta


def youtube_transcript(vid: str, langs: list[str]) -> dict:
    """Manual captions in `langs` first, then generated, then any language."""
    import youtube_transcript_api as yta  # noqa: PLC0415
    try:
        tlist = yta.YouTubeTranscriptApi().list(vid)
        tr = None
        for finder in (tlist.find_manually_created_transcript, tlist.find_generated_transcript):
            try:
                tr = finder(langs)
                break
            except yta.NoTranscriptFound:
                continue
        if tr is None:
            tr = next(iter(tlist), None)
        if tr is None:
            return {"status": "none", "error": "no transcript in any language"}
        fetched = tr.fetch()
        segs = [{"start": s.start, "duration": s.duration, "text": s.text} for s in fetched.snippets]
        return {"status": "ok", "method": "youtube-transcript-api", "language": tr.language_code,
                "generated": tr.is_generated, "segments": segs}
    except (yta.RequestBlocked, yta.IpBlocked, yta.PoTokenRequired) as exc:
        return {"status": "blocked", "error": type(exc).__name__}
    except (yta.TranscriptsDisabled, yta.NoTranscriptFound) as exc:
        return {"status": "none", "error": type(exc).__name__}
    except yta.CouldNotRetrieveTranscript as exc:
        return {"status": "error", "error": f"{type(exc).__name__}: {str(exc).splitlines()[0][:200]}"}


def require_deps() -> None:
    missing = []
    for mod in ("yt_dlp", "youtube_transcript_api"):
        try:
            __import__(mod)
        except ImportError:
            missing.append(mod)
    if missing:
        die(EXIT_USAGE, f"missing Python packages: {', '.join(missing)} (interpreter {sys.executable})",
            f"python3 {Path(__file__).resolve()} setup <venv-dir>, then run this script with "
            "<venv-dir>/bin/python")


def write(path: Path, text: str) -> str:
    path.write_text(text, encoding="utf-8")
    return path.name


def fetch(url: str, out: Path, langs: list[str], follow: int, depth: int = 0,
          primary_langs: list[str] | None = None) -> tuple[dict, int]:
    out.mkdir(parents=True, exist_ok=True)
    vid = video_id(url)
    manifest: dict = {"tool": "primary-source-trace", "version": VERSION, "url": url, "video_id": vid}
    files: list[str] = []
    rc = 0
    if vid:
        manifest.update(youtube_metadata(url))
        desc = manifest.get("description") or ""
        if desc:
            files.append(write(out / "description.txt", desc))
        links = extract_links(desc, vid)
        tr = youtube_transcript(vid, langs)
        segs = tr.pop("segments", None)
        if segs:
            files.append(write(out / "transcript.txt",
                               "\n".join(f"[{ts(s['start'])}] {s['text']}" for s in segs) + "\n"))
            files.append(write(out / "transcript.json", json.dumps(segs, ensure_ascii=False, indent=1)))
            tr["segments"] = len(segs)
        else:
            pages = [c for c in links if c["kind"] == "transcript-page"]
            for page in pages:
                try:
                    got = fetch_page(page["url"])
                except OSError as exc:
                    tr.setdefault("fallback_errors", []).append(f"{page['url']}: {exc}")
                    continue
                files.append(write(out / "transcript.official.md", got["text"]))
                tr.update(fallback={"url": got["url"], "method": got["method"], "chars": len(got["text"])},
                          status=f"{tr['status']}-fallback-used")
                print(f"primary-source-trace: YouTube transcript {tr.get('error')} for {vid}; "
                      f"used the official transcript page {got['url']}", file=sys.stderr)
                break
            if not tr["status"].endswith("fallback-used"):
                rc = EXIT_BLOCKED if tr["status"] == "blocked" else EXIT_NO_TRANSCRIPT
                print(f"primary-source-trace: no transcript for {vid}: YouTube returned {tr.get('error')}"
                      + (" (YouTube is blocking this IP; retry later or from another network, or pass an "
                         "official transcript page URL to fetch)" if rc == EXIT_BLOCKED else "")
                      + "; no official transcript page is linked in the description", file=sys.stderr)
        manifest["transcript"] = tr
    else:
        try:
            got = fetch_page(url)
        except OSError as exc:
            if depth:
                return {"url": url, "error": f"{type(exc).__name__}: {exc}"}, EXIT_USAGE
            die(EXIT_USAGE, f"cannot fetch {url}: {exc}", "check the URL and the network")
        files.append(write(out / "page.md", got["text"]))
        manifest["page"] = {"url": got["url"], "method": got["method"], "chars": len(got["text"])}
        links = extract_links(got["text"] + "\n" + "\n".join(got["links"]))
    manifest["links"] = links
    manifest["candidates"] = rank_candidates(links)
    if follow and depth == 0:
        manifest["followed"] = []
        for k, cand in enumerate(manifest["candidates"][:follow], 1):
            sub, sub_rc = fetch(cand["url"], out / f"primary-{k}", primary_langs or langs, 0, depth + 1)
            manifest["followed"].append({"dir": f"primary-{k}", "url": cand["url"], "exit": sub_rc,
                                         "title": sub.get("title"),
                                         "transcript": (sub.get("transcript") or {}).get("status")})
    manifest["files"] = files
    (out / "source.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return manifest, rc


def setup(venv: Path) -> int:
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    py = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run([str(py), "-m", "pip", "install", "-q", "--require-hashes", "-r", str(REQUIREMENTS)],
                   check=True)
    print(json.dumps({"python": str(py)}))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="primary_source_trace.py", description=__doc__.split("\n")[0])
    ap.add_argument("--version", action="version", version=VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup", help="create a venv with the hash-pinned deps")
    s.add_argument("venv", type=Path)
    f = sub.add_parser("fetch", help="metadata, links, candidates and transcript for one URL")
    f.add_argument("url")
    f.add_argument("--out", type=Path, required=True)
    f.add_argument("--lang", default="pt,en", help="preferred transcript languages, comma-separated")
    f.add_argument("--follow", type=int, default=0, help="also fetch the top N candidates")
    f.add_argument("--primary-lang", default="en",
                   help="transcript languages for followed candidates (the original's language: "
                        "YouTube offers machine-translated tracks, which are not the author's words)")
    a = ap.parse_args(argv)
    if a.cmd == "setup":
        return setup(a.venv)
    if not URL_RE.match(a.url) and not YT_ID_RE.match(a.url):
        die(EXIT_USAGE, f"not a URL or YouTube id: {a.url!r}", "pass an http(s) URL")
    if video_id(a.url):
        require_deps()
    if a.follow < 0:
        die(EXIT_USAGE, "--follow must be >= 0")
    manifest, rc = fetch(a.url, a.out, [x for x in a.lang.split(",") if x], a.follow,
                         primary_langs=[x for x in a.primary_lang.split(",") if x])
    summary = {k: manifest.get(k) for k in ("url", "video_id", "title", "channel", "upload_date")}
    summary.update(transcript=(manifest.get("transcript") or {}).get("status"), out=str(a.out),
                   files=manifest["files"], candidates=[c["url"] for c in manifest["candidates"][:5]],
                   followed=manifest.get("followed"), exit=rc)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return rc


if __name__ == "__main__":
    sys.exit(main())
