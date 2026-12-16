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

Network guard: every page fetch is http/https only, with no proxy, and connects only to
addresses that are globally routable (checked on the resolved address at connect time, so
redirects and DNS answers are covered too). A link to file://, a private network or a
cloud metadata address is refused and recorded, never fetched.

Exit codes ([C06]): 0 ok (a fallback was used: stderr says so, manifest transcript.status says
"<cause>-fallback-used") · 2 usage error, missing dependency, failed setup, or the top-level
URL could not be fetched (JSON error on stderr, with the fix) · 3 YouTube blocked or failed the
transcript request (retry) and no official transcript page was fetched · 4 the video has no
transcript (disabled / none in any language) and no official page was fetched.
Self-heal: never dispatches a self-heal agent (deviation from docs/self-heal-relay.md): every
input is untrusted web content, and relaying it to an agent is a prompt-injection path.
Python >= 3.11 (yt-dlp's floor).
"""
from __future__ import annotations

import argparse
import codecs
import html
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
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
MIN_PYTHON = (3, 11)
EXIT_USAGE, EXIT_BLOCKED, EXIT_NO_TRANSCRIPT = 2, 3, 4
REQUIREMENTS = Path(__file__).resolve().parent / "requirements.txt"

URL_RE = re.compile(r"https?://[^\s<>\"')\]]+")
YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def _words(*words: str) -> re.Pattern:
    """Whole-word, case-insensitive match of any of `words` (so 'curso' never matches 'discurso')."""
    return re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, words)) + r")(?!\w)", re.I)


PRIMARY_WORDS = _words("palestra", "original", "talk", "fonte", "source", "paper", "artigo", "estudo",
                       "study", "post", "referência", "referencia", "reference", "speaker", "transcript",
                       "transcrição", "transcricao", "keynote", "slides", "docs", "repo")
PROMO_WORDS = _words("cupom", "cupons", "coupon", "desconto", "discount", "formação", "curso", "cursos",
                     "course", "ebook", "hospedagem", "hosting", "pagamento", "pagamentos", "payment",
                     "payments", "siga", "follow me", "instagram", "tiktok", "patreon", "membro", "membros",
                     "sponsor", "patrocinador", "patrocínio", "patrocinado", "tickets", "afiliado",
                     "afiliados", "indico", "indicamos")
TRANSCRIPT_WORDS = _words("transcript", "transcripts", "transcrição", "transcrições", "transcricao")
PROMO_HOSTS = ("instagram.com", "tiktok.com", "facebook.com", "hostinger.com", "patreon.com",
               "linktr.ee", "discord.gg", "wa.me", "t.me")


class UnsafeURL(ValueError):
    """A URL outside http/https or pointing at a non-public address."""


# Everything a fetch of untrusted content may raise; each is recorded, none crashes the run.
FETCH_ERRORS = (OSError, ValueError, http.client.HTTPException, LookupError)


def safe(text: object) -> str:
    """Strip control characters (terminal escapes) from untrusted text bound for stderr."""
    return CONTROL_RE.sub("?", str(text))


def die(code: int, message: str, instructions: str = "") -> None:
    err = {"error": {"code": code, "message": message, "data": {"instructions": instructions}}}
    print(json.dumps(err, ensure_ascii=False), file=sys.stderr)
    print(f"primary-source-trace: {safe(message)}" + (f"\n  fix: {safe(instructions)}" if instructions else ""),
          file=sys.stderr)
    sys.exit(code)


# ---- network guard -------------------------------------------------------------------------

_resolve = socket.getaddrinfo  # tests replace this; production resolves through the OS


def global_addrs(host: str, port: int) -> list[tuple]:
    """Resolved addresses of host, all of them globally routable, else UnsafeURL."""
    try:
        literal = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        literal = None
    if literal is not None and not literal.is_global:
        raise UnsafeURL(f"{host} is a non-public address")
    infos = _resolve(host, port, type=socket.SOCK_STREAM)
    if not infos:
        raise UnsafeURL(f"{host} does not resolve")
    for info in infos:
        addr = ipaddress.ip_address(info[4][0].split("%")[0])
        if not addr.is_global:
            raise UnsafeURL(f"{host} resolves to a non-public address ({addr})")
    return infos


def check_url(url: str) -> None:
    p = urllib.parse.urlsplit(url)
    if p.scheme not in ("http", "https"):
        raise UnsafeURL(f"scheme {p.scheme or '(none)'!r} refused: only http and https are fetched")
    if not p.hostname:
        raise UnsafeURL("URL has no host")
    global_addrs(p.hostname, p.port or (443 if p.scheme == "https" else 80))


def _connect_global(host: str, port: int, timeout) -> socket.socket:
    """Connect to the first reachable address of host, refusing non-public ones (no DNS race)."""
    last: OSError | None = None
    for family, kind, proto, _, sockaddr in global_addrs(host, port):
        sock = socket.socket(family, kind, proto)
        try:
            if timeout is not socket._GLOBAL_DEFAULT_TIMEOUT:
                sock.settimeout(timeout)
            sock.connect(sockaddr)
            return sock
        except OSError as exc:
            sock.close()
            last = exc
    raise last or OSError(f"cannot connect to {host}")


class _GuardedHTTPConnection(http.client.HTTPConnection):
    def connect(self):
        self.sock = _connect_global(self.host, self.port, self.timeout)


class _GuardedHTTPSConnection(http.client.HTTPSConnection):
    def connect(self):
        sock = _connect_global(self.host, self.port, self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _GuardedHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_GuardedHTTPConnection, req)


class _GuardedHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_GuardedHTTPSConnection, req, context=self._context)


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    max_redirections = 5

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _build_opener() -> urllib.request.OpenerDirector:
    """Only guarded http/https: no file:, ftp:, data: handlers and no proxy."""
    opener = urllib.request.OpenerDirector()
    for handler in (urllib.request.UnknownHandler(), urllib.request.HTTPDefaultErrorHandler(),
                    SafeRedirect(), urllib.request.HTTPErrorProcessor(), _GuardedHTTPHandler(),
                    _GuardedHTTPSHandler(context=ssl.create_default_context())):
        opener.add_handler(handler)
    return opener


_OPEN = _build_opener().open  # tests replace this


def http_get(url: str, accept: str = "*/*") -> tuple[str, str, bool]:
    """(text, content-type, truncated). Raises one of FETCH_ERRORS."""
    check_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    with _OPEN(req, timeout=TIMEOUT) as r:
        raw = r.read(MAX_BYTES + 1)
        ctype = r.headers.get("Content-Type", "")
        charset = r.headers.get_content_charset() or "utf-8"
    try:
        codecs.lookup(charset)
    except LookupError:
        charset = "utf-8"
    return raw[:MAX_BYTES].decode(charset, errors="replace"), ctype, len(raw) > MAX_BYTES


# ---- parsing -------------------------------------------------------------------------------

def video_id(url: str) -> str | None:
    """11-char YouTube id from watch, youtu.be, shorts, embed, live URLs or a bare id."""
    if YT_ID_RE.match(url):
        return url
    try:
        p = urllib.parse.urlparse(url)
        host = (p.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    except ValueError:
        return None
    if host == "youtu.be":
        cand = p.path.strip("/").split("/")[0]
    elif host in ("youtube.com", "music.youtube.com", "youtube-nocookie.com"):
        q = urllib.parse.parse_qs(p.query).get("v", [""])[0]
        parts = p.path.strip("/").split("/")
        cand = q or (parts[1] if len(parts) > 1 and parts[0] in ("shorts", "embed", "live", "v") else "")
    else:
        return None
    return cand if YT_ID_RE.match(cand) else None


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
        a = {k: v or "" for k, v in attrs}
        if tag == "link" and a.get("rel", "").lower() == "alternate" \
                and a.get("type", "").lower() == "text/markdown" and a.get("href"):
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
    """Page text, preferring its text/markdown alternate. Raises one of FETCH_ERRORS."""
    body, ctype, truncated = http_get(url, "text/markdown, text/html;q=0.9, */*;q=0.5")
    if "markdown" in ctype or url.endswith(".md"):
        return {"url": url, "method": "markdown", "text": body, "links": URL_RE.findall(body),
                "truncated": truncated}
    page = _Page()
    page.feed(body)
    alt_error = None
    if page.markdown_alt:
        alt = urllib.parse.urljoin(url, page.markdown_alt)
        try:
            md, _, md_truncated = http_get(alt, "text/markdown")
            return {"url": alt, "method": "markdown-alternate", "text": md, "links": URL_RE.findall(md),
                    "truncated": md_truncated}
        except FETCH_ERRORS as exc:
            alt_error = f"{alt}: {type(exc).__name__}: {exc}"
    text = re.sub(r"\n\s*\n+", "\n\n", "".join(page.text)).strip()
    got = {"url": url, "method": "html-text", "text": html.unescape(text), "links": page.links,
           "truncated": truncated}
    if alt_error:
        got["alternate_error"] = alt_error
    return got


def classify(url: str, context: str, self_id: str | None) -> str:
    try:
        host = (urllib.parse.urlparse(url).hostname or "").lower().removeprefix("www.")
    except ValueError:
        return "invalid"
    if any(host == h or host.endswith("." + h) for h in PROMO_HOSTS) or PROMO_WORDS.search(context):
        return "promo"
    vid = video_id(url)
    if vid:
        return "self" if vid == self_id else "video"
    if TRANSCRIPT_WORDS.search(context) or "transcript" in url.lower():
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
            out.append({"url": url, "context": ctx[:200], "kind": classify(url, ctx, self_id), "line": i + 1})
    return out


def rank_candidates(links: list[dict]) -> list[dict]:
    """Fixed-rule ranking of primary-source candidates; promo, self and invalid links are excluded."""
    weight = {"video": 2, "transcript-page": 2, "paper": 2, "repo": 1, "post": 1, "link": 0}
    ranked = []
    for link in links:
        if link["kind"] not in weight:
            continue
        score = weight[link["kind"]] + 3 * bool(PRIMARY_WORDS.search(link["context"]))
        ranked.append({**link, "score": score})
    ranked.sort(key=lambda c: (-c["score"], c["line"]))
    return ranked


def ts(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


# ---- YouTube -------------------------------------------------------------------------------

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
        body, _, _ = http_get("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(url, safe=""))
        o = json.loads(body)
        meta.update(title=o.get("title"), channel=o.get("author_name"), channel_url=o.get("author_url"),
                    description=None, chapters=[], metadata_method="oembed")
    except FETCH_ERRORS as exc:
        meta["oembed_error"] = f"{type(exc).__name__}: {exc}"
    return meta


def youtube_transcript(vid: str, langs: list[str]) -> dict:
    """Manual captions in `langs` first, then generated, then any language."""
    import youtube_transcript_api as yta  # noqa: PLC0415  (require_deps ran first)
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
    except (yta.CouldNotRetrieveTranscript, OSError, ValueError) as exc:  # requests errors are OSError
        first = (str(exc).splitlines() or [""])[0][:200]
        return {"status": "error", "error": f"{type(exc).__name__}: {first}"}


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


# ---- fetch ---------------------------------------------------------------------------------

def write(path: Path, text: str) -> str:
    path.write_text(text, encoding="utf-8")
    return path.name


def transcript_from_pages(links: list[dict], tr: dict, out: Path, vid: str, files: list[str]) -> None:
    """Blocked/failed transcript: use the first official transcript page that can be fetched safely."""
    for page in (c for c in links if c["kind"] == "transcript-page"):
        try:
            got = fetch_page(page["url"])
        except FETCH_ERRORS as exc:
            tr.setdefault("fallback_errors", []).append(f"{page['url']}: {type(exc).__name__}: {exc}")
            continue
        files.append(write(out / "transcript.official.md", got["text"]))
        tr["fallback"] = {k: got[k] for k in ("url", "method", "truncated")} | {"chars": len(got["text"])}
        tr["status"] = f"{tr['status']}-fallback-used"
        print(f"primary-source-trace: YouTube transcript {safe(tr.get('error'))} for {vid}; "
              f"used the official transcript page {safe(got['url'])}"
              + (" (TRUNCATED at the size cap: the saved text is incomplete)" if got["truncated"] else ""),
              file=sys.stderr)
        return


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
            transcript_from_pages(links, tr, out, vid, files)
            if not tr["status"].endswith("fallback-used"):
                rc = EXIT_NO_TRANSCRIPT if tr["status"] == "none" else EXIT_BLOCKED
                hint = {"blocked": " (YouTube is blocking this IP; retry later or from another network, "
                                   "or run fetch on an official transcript page URL)",
                        "error": " (transient failure; retry)"}.get(tr["status"], "")
                print(f"primary-source-trace: no transcript for {vid}: YouTube returned "
                      f"{safe(tr.get('error'))}{hint}; no official transcript page could be fetched",
                      file=sys.stderr)
        manifest["transcript"] = tr
    else:
        try:
            got = fetch_page(url)
        except FETCH_ERRORS as exc:
            if depth:
                return {"url": url, "error": f"{type(exc).__name__}: {exc}"}, EXIT_USAGE
            die(EXIT_USAGE, f"cannot fetch {url}: {type(exc).__name__}: {exc}",
                "check the URL and the network; only public http(s) addresses are fetched")
        files.append(write(out / "page.md", got["text"]))
        manifest["page"] = {k: got[k] for k in ("url", "method", "truncated")} | {"chars": len(got["text"])}
        if got.get("alternate_error"):
            manifest["page"]["alternate_error"] = got["alternate_error"]
        if got["truncated"]:
            print(f"primary-source-trace: {safe(got['url'])} TRUNCATED at the size cap: page.md is incomplete",
                  file=sys.stderr)
        links = extract_links(got["text"] + "\n" + "\n".join(got["links"]))
    manifest["links"] = links
    manifest["candidates"] = rank_candidates(links)
    if follow and depth == 0:
        manifest["followed"] = []
        for k, cand in enumerate(manifest["candidates"][:follow], 1):
            sub, sub_rc = fetch(cand["url"], out / f"primary-{k}", primary_langs or langs, 0, depth + 1)
            manifest["followed"].append({"dir": f"primary-{k}", "url": cand["url"], "exit": sub_rc,
                                         "title": sub.get("title"), "error": sub.get("error"),
                                         "transcript": (sub.get("transcript") or {}).get("status")})
    manifest["files"] = files
    (out / "source.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return manifest, rc


def setup(venv: Path) -> int:
    py = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    try:
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
        subprocess.run([str(py), "-m", "pip", "install", "-q", "--require-hashes", "-r", str(REQUIREMENTS)],
                       check=True)
    except (subprocess.CalledProcessError, OSError) as exc:
        die(EXIT_USAGE, f"setup failed: {exc}",
            f"check that {sys.executable} has the venv module and that PyPI is reachable, then rerun setup")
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
    if sys.version_info < MIN_PYTHON:
        die(EXIT_USAGE, f"Python {'.'.join(map(str, MIN_PYTHON))}+ required, this is {sys.version.split()[0]}",
            "run with a newer python3")
    if a.cmd == "setup":
        return setup(a.venv)
    if not URL_RE.match(a.url) and not YT_ID_RE.match(a.url):
        die(EXIT_USAGE, f"not a URL or YouTube id: {a.url!r}", "pass an http(s) URL")
    if a.follow < 0:
        die(EXIT_USAGE, "--follow must be >= 0")
    if video_id(a.url) or a.follow:
        require_deps()  # a followed candidate may be a video even when the top-level URL is a page
    manifest, rc = fetch(a.url, a.out, [x for x in a.lang.split(",") if x], a.follow,
                         primary_langs=[x for x in a.primary_lang.split(",") if x])
    summary = {k: manifest.get(k) for k in ("url", "video_id", "title", "channel", "upload_date")}
    summary.update(transcript=(manifest.get("transcript") or {}).get("status"), out=str(a.out),
                   files=manifest["files"], candidates=[c["url"] for c in manifest["candidates"][:5]],
                   followed=manifest.get("followed"), exit=rc)
    print(json.dumps(summary, ensure_ascii=True, indent=1))  # \u-escapes: no C1 control reaches the terminal
    return rc


if __name__ == "__main__":
    sys.exit(main())
