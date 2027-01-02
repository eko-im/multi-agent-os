#!/usr/bin/env python3
"""primary-source-trace: the mechanical part of "secondary source -> primary source".

Subcommands:
  setup <venv-dir>   Create a venv and install the hash-pinned deps (bin/requirements.txt).
  fetch <url> --out DIR [--lang pt,en] [--follow N] [--primary-lang en]
                     For a YouTube URL: write title/channel/date/duration/description/chapters
                     (yt-dlp, oEmbed fallback for title/channel), every link in the description
                     with its context line, ranked primary-source candidates, and the transcript
                     (youtube-transcript-api). When YouTube blocks the transcript, use an official
                     transcript page of that same video linked in the description (its text/markdown alternate when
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
"<cause>-fallback-used") · 2 usage error, missing dependency (also for a followed video: the
page is still saved), failed setup, or the top-level URL could not be fetched or is not text
(JSON error on stderr, with the fix) · 3 YouTube blocked or failed the
transcript request (retry) and no official transcript page of that video was used · 4 the video has no
transcript (disabled / none in any language) and no official page of it was used.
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
from typing import NoReturn

VERSION = "0.1.0"
UA = f"primary-source-trace/{VERSION} (MAOS skill)"
MAX_BYTES = 5 * 1024 * 1024
TIMEOUT = 20
MIN_PYTHON = (3, 11)
EXIT_USAGE, EXIT_BLOCKED, EXIT_NO_TRANSCRIPT = 2, 3, 4
REQUIREMENTS = Path(__file__).resolve().parent / "requirements.txt"

URL_RE = re.compile(r"https?://[^\s<>\"')\]]+")
YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
YT_LINK_RE = re.compile(r"(?:youtu\.be/|youtube(?:-nocookie)?\.com/(?:watch\?(?:[^\s\"'<>]*&)?v=|embed/|shorts/|live/|v/))"
                        r"([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])")
MD_LINK_RE = re.compile(r"\]\(([^)\s]+)")
NAT64 = ipaddress.ip_network("64:ff9b::/96")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def _words(*words: str) -> re.Pattern:
    """Whole-word, case-insensitive match of any of `words` (so 'curso' never matches 'discurso')."""
    return re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, words)) + r")(?!\w)", re.I)


PRIMARY_WORDS = _words("palestra", "original", "talk", "fonte", "source", "paper", "artigo", "estudo",
                       "study", "post", "referência", "referencia", "reference", "speaker", "transcript",
                       "transcrição", "transcricao", "keynote", "slides", "docs", "repo")
PROMO_WORDS = _words("cupom", "cupons", "coupon", "coupons", "desconto", "descontos", "discount",
                     "discounts", "formação", "formações", "curso", "cursos", "course", "courses",
                     "ebook", "ebooks", "hospedagem", "hosting", "pagamento", "pagamentos", "payment",
                     "payments", "siga", "follow me", "instagram", "tiktok", "patreon", "membro", "membros",
                     "sponsor", "sponsors", "sponsored", "patrocinador", "patrocinadores", "patrocínio",
                     "patrocinado", "patrocinados", "tickets", "afiliado", "afiliados", "affiliate")
TRANSCRIPT_WORDS = _words("transcript", "transcripts", "transcription", "transcriptions", "transcrição",
                          "transcrições", "transcricao", "transcricoes")
PROMO_HOSTS = ("instagram.com", "tiktok.com", "facebook.com", "hostinger.com", "patreon.com",
               "linktr.ee", "discord.gg", "wa.me", "t.me")


class UnsafeURL(ValueError):
    """A URL outside http/https or pointing at a non-public address."""


class UnsupportedContent(ValueError):
    """A response that is not text (a PDF, an image): saving it as a page would fake a success."""


# Everything a fetch of untrusted content may raise; each is recorded, none crashes the run.
FETCH_ERRORS = (OSError, ValueError, http.client.HTTPException, LookupError)


def safe(text: object) -> str:
    """Strip control characters (terminal escapes) from untrusted text bound for stderr."""
    return CONTROL_RE.sub("?", str(text))


def die(code: int, message: str, instructions: str = "") -> NoReturn:
    err = {"error": {"code": code, "message": message, "data": {"instructions": instructions}}}
    print(json.dumps(err, ensure_ascii=False), file=sys.stderr)
    print(f"primary-source-trace: {safe(message)}" + (f"\n  fix: {safe(instructions)}" if instructions else ""),
          file=sys.stderr)
    sys.exit(code)


# ---- network guard -------------------------------------------------------------------------

_resolve = socket.getaddrinfo  # tests replace this; production resolves through the OS


def is_public(addr: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Globally routable unicast. `is_global` alone also accepts IPv6 site-local, multicast and
    the NAT64 prefix, which can embed a private IPv4 address."""
    if addr.version == 6 and addr in NAT64:
        addr = ipaddress.IPv4Address(int(addr) & 0xFFFFFFFF)
    return addr.is_global and not (addr.is_multicast or getattr(addr, "is_site_local", False))


def global_addrs(host: str, port: int) -> list[tuple]:
    """Resolved addresses of host, all of them globally routable, else UnsafeURL."""
    try:
        literal = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        literal = None
    if literal is not None and not is_public(literal):
        raise UnsafeURL(f"{host} is a non-public address")
    infos = _resolve(host, port, type=socket.SOCK_STREAM)
    if not infos:
        raise UnsafeURL(f"{host} does not resolve")
    for info in infos:
        addr = ipaddress.ip_address(info[4][0].split("%")[0])
        if not is_public(addr):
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


def http_get(url: str, accept: str = "*/*") -> tuple[str, str, bool, str]:
    """(text, content-type, truncated, final URL after redirects). Raises one of FETCH_ERRORS."""
    check_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    with _OPEN(req, timeout=TIMEOUT) as r:
        raw = r.read(MAX_BYTES + 1)
        ctype = r.headers.get("Content-Type", "")
        charset = r.headers.get_content_charset() or "utf-8"
        final = r.geturl() or url
    mime = ctype.split(";")[0].strip().lower()
    if raw.startswith(b"%PDF-") or (mime and not mime.startswith("text/")
                                    and not re.search(r"[/+](?:xml|json|markdown|x-markdown)$|xhtml", mime)):
        raise UnsupportedContent(f"{mime or 'application/pdf'} is not text: download and read it with a "
                                 "tool for that format")
    try:
        codecs.lookup(charset)
    except LookupError:
        charset = "utf-8"
    return raw[:MAX_BYTES].decode(charset, errors="replace"), ctype, len(raw) > MAX_BYTES, final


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
    """Collect visible text, links with their label and nearby text, and a text/markdown alternate."""
    SKIP = {"script", "style", "noscript", "svg", "head"}
    BLOCK = {"p", "br", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "td", "section",
             "article", "nav", "header", "footer", "aside", "main", "blockquote"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self.anchors: list[list] = []  # [href, start, end] as indexes into self.text
        self.base = ""
        self.markdown_alt: str | None = None
        self._skip = 0
        self._open = False

    def _close_anchor(self) -> None:
        if self._open:
            self.anchors[-1][2] = len(self.text)
            self._open = False

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "link" and "alternate" in a.get("rel", "").lower().split() \
                and a.get("type", "").lower() == "text/markdown" and a.get("href"):
            self.markdown_alt = a["href"]
        if tag == "base" and a.get("href") and not self.base:
            self.base = a["href"]
        if tag == "a":
            self._close_anchor()
            if a.get("href") and not self._skip:
                self.anchors.append([a["href"].strip(), len(self.text), len(self.text)])
                self._open = True
        if tag in self.SKIP:
            self._skip += 1
        if tag in self.BLOCK:
            self.text.append("\n")

    def handle_endtag(self, tag):
        if tag == "a":
            self._close_anchor()
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag in self.BLOCK:
            self.text.append("\n")

    def handle_data(self, data):
        if not self._skip:
            # source line breaks are spaces in HTML; only block tags start a new line
            self.text.append(re.sub(r"\s+", " ", data))

    def links(self, page_url: str) -> list[dict]:
        """Absolute http(s) links, each with the text before it in its block, its label and, for the
        last link of the block, the text after it. Links to the page itself are dropped."""
        self._close_anchor()
        out = []
        base = urllib.parse.urljoin(page_url, self.base)
        here = urllib.parse.urldefrag(page_url)[0]
        for i, (href, start, end) in enumerate(self.anchors):
            try:
                url = urllib.parse.urljoin(base, href)
                if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
                    continue
            except ValueError:
                continue
            if urllib.parse.urldefrag(url)[0] == here:
                continue
            prev_end = self.anchors[i - 1][2] if i else 0
            next_start = self.anchors[i + 1][1] if i + 1 < len(self.anchors) else len(self.text)
            before = "".join(self.text[prev_end:start]).rpartition("\n")[2]
            after, newline, _ = "".join(self.text[end:next_start]).partition("\n")
            if not newline and next_start != len(self.text):
                after = ""  # the text between two links introduces the second one
            context = before + "".join(self.text[start:end]) + after
            out.append({"url": url, "context": " ".join(URL_RE.sub(" ", context).split())})
        return out


def _markdown(url: str, method: str, text: str, truncated: bool) -> dict:
    """A markdown page; relative link targets are made absolute for link extraction only."""
    def absolute(m: re.Match) -> str:
        try:
            return "](" + urllib.parse.urljoin(url, m.group(1))
        except ValueError:
            return m.group(0)
    return {"url": url, "method": method, "text": text, "truncated": truncated, "links": [],
            "link_text": MD_LINK_RE.sub(absolute, text), "video_ids": set(YT_LINK_RE.findall(text))}


def fetch_page(url: str) -> dict:
    """Page text, preferring its text/markdown alternate. Raises one of FETCH_ERRORS."""
    body, ctype, truncated, final = http_get(url, "text/markdown, text/html;q=0.9, */*;q=0.5")
    if "markdown" in ctype or url.endswith(".md"):
        return _markdown(final, "markdown", body, truncated)
    page = _Page()
    page.feed(body)
    page.close()
    alt_error = None
    video_ids = set(YT_LINK_RE.findall(html.unescape(body)))
    if page.markdown_alt:
        alt = page.markdown_alt
        try:
            alt = urllib.parse.urljoin(urllib.parse.urljoin(final, page.base), alt)
            md, _, md_truncated, alt_final = http_get(alt, "text/markdown")
            got = _markdown(alt_final, "markdown-alternate", md, md_truncated)
            got["video_ids"] |= video_ids
            return got
        except FETCH_ERRORS as exc:
            alt_error = f"{alt}: {type(exc).__name__}: {exc}"
    text = re.sub(r" ?\n\s*\n+ ?", "\n\n", "".join(page.text)).strip()
    got = {"url": final, "method": "html-text", "text": text, "link_text": text, "links": page.links(final),
           "truncated": truncated, "video_ids": video_ids}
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
            ctx = (line[:m.start()] + line[m.end():]).strip(" :-–—→>|")
            j = i - 1
            while not ctx and j >= 0:
                ctx = lines[j].strip()
                j -= 1
            out.append({"url": url, "context": ctx[:200], "kind": classify(url, ctx, self_id), "line": i + 1})
    return out


def page_links(got: dict) -> list[dict]:
    """Links of a fetched page: anchors with their own context first, then URLs in plain text."""
    out, seen = [], set()
    for link in got["links"]:
        if link["url"] not in seen:
            seen.add(link["url"])
            ctx = link["context"][:200]
            out.append({"url": link["url"], "context": ctx, "kind": classify(link["url"], ctx, None),
                        "line": len(out) + 1})
    for link in extract_links(got["link_text"]):
        if link["url"] not in seen:
            out.append({**link, "line": len(out) + 1})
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
        body, *_ = http_get("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(url, safe=""))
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


def missing_deps() -> tuple[str, str] | None:
    """(message, fix) when the YouTube packages are not importable, else None."""
    missing = []
    for mod in ("yt_dlp", "youtube_transcript_api"):
        try:
            __import__(mod)
        except ImportError:
            missing.append(mod)
    if not missing:
        return None
    return (f"missing Python packages: {', '.join(missing)} (interpreter {sys.executable})",
            f"python3 {Path(__file__).resolve()} setup <venv-dir>, then run this script with "
            "<venv-dir>/bin/python")


# ---- fetch ---------------------------------------------------------------------------------

OUTPUTS = ("source.json", "description.txt", "transcript.txt", "transcript.json",
           "transcript.official.md", "page.md")


def write(path: Path, text: str) -> str:
    path.write_text(text, encoding="utf-8")
    return path.name


def clear_previous(out: Path) -> None:
    """Remove the files an earlier run of this tool wrote here, so no old transcript survives.
    Only known names, and only when the directory holds this tool's manifest."""
    try:
        old = json.loads((out / "source.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if isinstance(old, dict) and old.get("tool") == "primary-source-trace":
        for name in OUTPUTS:
            (out / name).unlink(missing_ok=True)


def transcript_from_pages(links: list[dict], tr: dict, out: Path, vid: str, files: list[str]) -> None:
    """Blocked/failed transcript: use the first official transcript page of this same video.

    A description often links the transcript of the ORIGINAL talk. Saving that as this video's
    transcript would put the author's words in the presenter's mouth, so a page counts only when
    its URL carries this video's id or this is the only YouTube video it refers to."""
    for page in (c for c in links if c["kind"] == "transcript-page"):
        try:
            got = fetch_page(page["url"])
        except FETCH_ERRORS as exc:
            tr.setdefault("fallback_errors", []).append(f"{page['url']}: {type(exc).__name__}: {exc}")
            continue
        in_url = re.search(rf"(?<![\w-]){re.escape(vid)}(?![\w-])", page["url"] + " " + got["url"])
        if not in_url and got["video_ids"] != {vid}:
            tr.setdefault("fallback_errors", []).append(
                f"{page['url']}: not confirmed as the transcript of {vid}; kept as a candidate")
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
    clear_previous(out)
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
                      f"{safe(tr.get('error'))}{hint}; no official transcript page of this video could be used"
                      + (" (see transcript.fallback_errors)" if tr.get("fallback_errors") else ""),
                      file=sys.stderr)
        manifest["transcript"] = tr
    else:
        try:
            got = fetch_page(url)
        except FETCH_ERRORS as exc:
            if depth:
                return {"url": url, "error": f"{type(exc).__name__}: {exc}"}, EXIT_USAGE
            die(EXIT_USAGE, f"cannot fetch {url}: {type(exc).__name__}: {exc}",
                "check the URL and the network; only text pages on public http(s) addresses are fetched")
        files.append(write(out / "page.md", got["text"]))
        manifest["page"] = {k: got[k] for k in ("url", "method", "truncated")} | {"chars": len(got["text"])}
        if got.get("alternate_error"):
            manifest["page"]["alternate_error"] = got["alternate_error"]
        if got["truncated"]:
            print(f"primary-source-trace: {safe(got['url'])} TRUNCATED at the size cap: page.md is incomplete",
                  file=sys.stderr)
        links = page_links(got)
    manifest["links"] = links
    manifest["candidates"] = rank_candidates(links)
    if follow and depth == 0:
        manifest["followed"] = []
        for k, cand in enumerate(manifest["candidates"][:follow], 1):
            lacking = missing_deps() if video_id(cand["url"]) else None
            if lacking:  # the page itself needs no package: keep it, and say what the video needs
                print(f"primary-source-trace: {safe(cand['url'])} not followed: {safe(lacking[0])}"
                      f"\n  fix: {safe(lacking[1])}", file=sys.stderr)
                manifest["followed"].append({"dir": None, "url": cand["url"], "exit": EXIT_USAGE,
                                             "title": None, "error": lacking[0], "transcript": None})
                rc = EXIT_USAGE
                continue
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
    lacking = missing_deps() if video_id(a.url) else None
    if lacking:
        die(EXIT_USAGE, *lacking)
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
