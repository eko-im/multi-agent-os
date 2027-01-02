#!/usr/bin/env python3
"""primary-source-trace: the mechanical part of "secondary source -> primary source".

Subcommands:
  setup <venv-dir>   Create a venv and install the hash-pinned deps (bin/requirements.txt).
  fetch <url> --out DIR [--lang pt,en] [--follow N] [--primary-lang en]
                     For a YouTube URL: write title/channel/date/duration/description/chapters
                     (yt-dlp, oEmbed fallback for title/channel), every link in the description
                     with its context line, ranked primary-source candidates, and the transcript
                     (youtube-transcript-api). When YouTube blocks the transcript, use an official
                     transcript page linked in the description whose URL carries this
                     video's id (its text/markdown alternate when the page offers one).
                     For any other URL: save the page text and its links.
                     --follow N runs the same fetch on the top N candidates into DIR/primary-<k>/.

Outputs (DIR): source.json (manifest), description.txt, transcript.txt ([mm:ss] lines),
transcript.json (segments) or transcript.official.md, page.md for a non-YouTube URL.
A rerun for the same URL or video keeps the saved text when the new request gets none
(transcript.kept); any other rerun replaces the files this tool wrote there, and only those. New files
are staged first, so a failed write leaves the earlier run as it was. A file this tool did not write
is never replaced: when one has an output's name, the run stops with exit 2.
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
import http.client
import ipaddress
import itertools
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import NoReturn
from xml.etree.ElementTree import ParseError

VERSION = "0.1.0"
UA = f"primary-source-trace/{VERSION} (MAOS skill)"
MAX_BYTES = 5 * 1024 * 1024
TIMEOUT = 20
MIN_PYTHON = (3, 11)
EXIT_USAGE, EXIT_BLOCKED, EXIT_NO_TRANSCRIPT = 2, 3, 4
REQUIREMENTS = Path(__file__).resolve().parent / "requirements.txt"

# A parenthesis belongs to a URL only as a balanced pair: wiki/Foo_(bar), but not the one closing "](url)".
URL_RE = re.compile(r"https?://(?:[^\s<>\"'()\]]|\([^\s<>\"'()\]]*\))+")
YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
MD_LINK_RE = re.compile(r"\]\(((?:[^()\s]|\([^()\s]*\))+)")
NAT64 = ipaddress.ip_network("64:ff9b::/96")
IPV4_COMPATIBLE = ipaddress.ip_network("::/96")  # deprecated form that embeds an IPv4 address
LABEL_EDGE = " \t:-–—→>|*•"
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
    """A response with no readable text (a PDF, an image, an empty page): saving it would fake a success."""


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
    if addr.version == 6 and addr in IPV4_COMPATIBLE:
        return False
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


def ascii_url(url: str) -> str:
    """Percent-encode path and query and IDNA-encode the host; existing %XX escapes stay as they are."""
    p = urllib.parse.urlsplit(url)
    netloc = p.netloc
    if not netloc.isascii():
        user, at, hostport = netloc.rpartition("@")
        host, colon, port = hostport.partition(":")
        netloc = urllib.parse.quote(user, safe=":%") + at + host.encode("idna").decode("ascii") + colon + port
    keep = "%/:=&?~+!$,;'@()*[]"
    return urllib.parse.urlunsplit((p.scheme, netloc, urllib.parse.quote(p.path, safe=keep),
                                    urllib.parse.quote(p.query, safe=keep), urllib.parse.quote(p.fragment, safe=keep)))


def _is_utf8_text(raw: bytes) -> bool:
    try:
        codecs.getincrementaldecoder("utf-8")().decode(raw, final=len(raw) <= MAX_BYTES)  # only the cap may cut a character
    except UnicodeDecodeError:
        return False
    return b"\0" not in raw


def http_get(url: str, accept: str = "*/*") -> tuple[str, str, bool, str]:
    """(text, content-type, truncated, final URL after redirects). Raises one of FETCH_ERRORS."""
    url = ascii_url(url)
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
    if not mime and not _is_utf8_text(raw):
        raise UnsupportedContent("the response has no Content-Type and is not UTF-8 text")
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


GAP_SEP = r"[|•·;]"


def split_gap(text: str) -> tuple[str, str]:
    """The text between two links of a line, as (what belongs to the first, what belongs to the
    second). Without a separator it introduces the second one."""
    parts = re.split(GAP_SEP, text)
    return (parts[0], parts[-1]) if len(parts) > 1 else ("", text)


class _Page(HTMLParser):
    """Collect visible text, links with their label and nearby text, and a text/markdown alternate."""
    # not "head": its end tag is optional, and everything after an unclosed one would be lost
    SKIP = {"script", "style", "noscript", "svg", "title", "template"}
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
            _, newline, before = "".join(self.text[prev_end:start]).rpartition("\n")
            if i and not newline:
                before = split_gap(before)[1]
            after, newline, _ = "".join(self.text[end:next_start]).partition("\n")
            if i + 1 < len(self.anchors) and not newline:
                after = split_gap(after)[0]
            context = before + "".join(self.text[start:end]) + after
            out.append({"url": url, "context": " ".join(URL_RE.sub(" ", context).split())})
        return out


def _as_published(url: str, method: str, text: str, truncated: bool) -> dict:
    """A markdown or plain-text page, saved as it came; relative markdown link targets are made
    absolute for link extraction only."""
    def absolute(m: re.Match) -> str:
        try:
            return "](" + urllib.parse.urljoin(url, m.group(1))
        except ValueError:
            return m.group(0)
    if not text.strip():
        raise UnsupportedContent("the page has no text")
    return {"url": url, "method": method, "text": text, "truncated": truncated, "links": [],
            "link_text": MD_LINK_RE.sub(absolute, text)}


def fetch_page(url: str) -> dict:
    """Page text, preferring its text/markdown alternate. Raises one of FETCH_ERRORS."""
    body, ctype, truncated, final = http_get(url, "text/markdown, text/html;q=0.9, */*;q=0.5")
    mime = ctype.split(";")[0].strip().lower()
    # the type decides, not the URL: a code host serves an HTML view under a URL ending in .md
    if not (re.search(r"html|[/+]xml$", mime) or (not mime and body.lstrip("\ufeff \t\r\n").startswith("<"))):
        is_md = "markdown" in mime or urllib.parse.urlsplit(final).path.endswith(".md")
        return _as_published(final, "markdown" if is_md else "text", body, truncated)
    page = _Page()
    page.feed(body)
    page.close()
    alt_error = None
    if page.markdown_alt:
        alt = page.markdown_alt
        try:
            alt = urllib.parse.urljoin(urllib.parse.urljoin(final, page.base), alt)
            md, md_ctype, md_truncated, alt_final = http_get(alt, "text/markdown")
            if "html" in md_ctype.lower():
                raise UnsupportedContent("the markdown alternate is served as HTML")
            return _as_published(alt_final, "markdown-alternate", md, md_truncated) | {"page_url": final}
        except FETCH_ERRORS as exc:
            alt_error = f"{alt}: {type(exc).__name__}: {exc}"
    text = re.sub(r" ?\n\s*\n+ ?", "\n\n", "".join(page.text)).strip()
    if not text:
        raise UnsupportedContent("the page has no text (it may need a browser to render)")
    got = {"url": final, "method": "html-text", "text": text, "link_text": text, "links": page.links(final),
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
    """Every URL with its context: its own label on its line, never the label of another URL, else the
    heading above. A line that labels its own URL is no heading for the URLs under it."""
    out, seen = [], set()
    heading = ""
    for i, line in enumerate(text.splitlines()):
        plain = URL_RE.sub(lambda m: " " * len(m.group(0)), line)
        label = plain.strip(LABEL_EDGE)
        has_url = plain != line
        if label:
            heading = "" if has_url else label
        found = list(URL_RE.finditer(line)) if has_url else []
        # cut at each URL: the text before the first, between two, and after the last
        cuts = [0] + [x for m in found for x in m.span()] + [len(line)]
        gaps = [line[a:b] for a, b in zip(cuts[::2], cuts[1::2])]
        label_first = bool(gaps[0].strip(LABEL_EDGE))
        for n, m in enumerate(found):
            url = m.group(0).rstrip(".,;:")
            if url in seen:
                continue
            seen.add(url)
            before, after = gaps[n], gaps[n + 1]
            if n:
                before = split_gap(before)[1] if label_first or split_gap(before)[0] else ""
            if n + 1 < len(found):
                after = split_gap(after)[0] or ("" if label_first else after)
            elif label_first and len(parts := re.split(GAP_SEP, m.group(0)[len(url):] + after)) > 1:
                after = parts[0]  # "Original: URL; sponsored by X": the label came first
            near = before[-200:] + " " + after[:200]
            ctx = " ".join(near.split()).strip(LABEL_EDGE) or heading[:200]
            out.append({"url": url, "context": ctx[:400], "kind": classify(url, ctx, self_id), "line": i + 1})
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
        if not info.get("title"):
            raise ValueError("yt-dlp returned no title")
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
        if not segs:
            return {"status": "error", "error": "the caption track came back empty"}
        return {"status": "ok", "method": "youtube-transcript-api", "language": tr.language_code,
                "generated": tr.is_generated, "segments": segs}
    except (yta.RequestBlocked, yta.IpBlocked, yta.PoTokenRequired) as exc:
        return {"status": "blocked", "error": type(exc).__name__}
    except (yta.TranscriptsDisabled, yta.NoTranscriptFound) as exc:
        return {"status": "none", "error": type(exc).__name__}
    except (yta.CouldNotRetrieveTranscript, OSError, ValueError, ParseError) as exc:  # requests errors are OSError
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


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


class NotOurFile(OSError):
    """A file this tool did not write has the name of an output."""


def owned(out: Path, old: dict) -> set[str]:
    """The output names the earlier run `old` wrote in out, as its manifest lists them."""
    files = old.get("files")
    names = {n for n in OUTPUTS if isinstance(files, list) and n in files} | ({"source.json"} if old else set())
    return {n for n in names if not (out / n).is_dir()}


def not_ours(out: Path, old: dict, names) -> list[str]:
    """Those of `names` that exist in out and that this tool did not write."""
    return sorted(n for n in set(names) - owned(out, old) if os.path.lexists(out / n))


def commit(out: Path, texts: dict[str, str], remove: set[str]) -> None:
    """Replace the files `remove` of out by `texts`, all or nothing: on any error the old ones are back."""
    tmp = Path(tempfile.mkdtemp(prefix=".primary-source-trace-", dir=out))
    new, aside = tmp / "new", tmp / "old"
    try:
        new.mkdir()
        aside.mkdir()
        for name, text in texts.items():
            write(new / name, text)
    except BaseException:  # nothing in out was touched yet
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    try:
        for name in remove:
            if os.path.lexists(out / name):
                os.replace(out / name, aside / name)
        for name in texts:
            os.replace(new / name, out / name)
    except BaseException:
        for name in texts:
            if not os.path.lexists(new / name):  # it was already moved into place
                (out / name).unlink(missing_ok=True)
        for path in list(aside.iterdir()):
            os.replace(path, out / path.name)  # if this fails too, tmp stays and holds the old files
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    shutil.rmtree(tmp, ignore_errors=True)


def previous_run(out: Path) -> dict:
    """The manifest an earlier run of this tool left in out, else {}."""
    try:
        old = json.loads((out / "source.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return old if isinstance(old, dict) and old.get("tool") == "primary-source-trace" else {}


def old_followed(old: dict) -> list[dict]:
    entries = old.get("followed")
    return [e for e in entries if isinstance(e, dict) and re.fullmatch(r"primary-\d+", str(e.get("dir")))] \
        if isinstance(entries, list) else []


def source_key(url: str) -> str:
    """What makes two URLs the same source: the video id, else the URL itself."""
    return video_id(url) or url


def clear_previous(out: Path, old: dict) -> None:
    """Remove the files the earlier run `old` wrote here, never the user's own."""
    for name in owned(out, old):
        (out / name).unlink(missing_ok=True)
    clear_followed(out, old)


def clear_followed(out: Path, old: dict) -> None:
    for entry in old_followed(old):
        sub = out / entry["dir"]
        clear_previous(sub, previous_run(sub))
        try:
            sub.rmdir()  # only when empty
        except OSError:
            pass


def saved_transcript(out: Path, old: dict) -> tuple[dict, tuple[str, ...]] | None:
    """(its manifest entry, its files) when the earlier run left a transcript here, else None."""
    entry = old.get("transcript")
    if isinstance(entry, dict) and isinstance(entry.get("kept"), dict):
        entry = entry["kept"]
    if not isinstance(entry, dict):
        return None
    status = str(entry.get("status"))
    names = ("transcript.txt", "transcript.json") if status == "ok" else ("transcript.official.md",)
    if (status == "ok" or status.endswith("fallback-used")) and all((out / n).is_file() for n in names):
        return entry, names
    return None


def names_video(url: str, vid: str) -> bool | None:
    """True when url carries vid as a path segment or `v` parameter, False when it carries another
    video's id there, None when it carries none."""
    p = urllib.parse.urlsplit(url)
    parts = [urllib.parse.unquote(x) for x in p.path.split("/")]
    ids = {x for part in parts for x in (part, part.rsplit(".", 1)[0]) if YT_ID_RE.match(x)}
    # an 11-letter word ("transcripts") is a folder name, not an id
    ids = {x for x in ids if x == vid or not re.fullmatch(r"[A-Z]?[a-z_-]+", x)}
    ids |= {v for v in urllib.parse.parse_qs(p.query).get("v", []) if YT_ID_RE.match(v)}
    return ids == {vid} if ids else None


def transcript_from_pages(links: list[dict], tr: dict, vid: str) -> dict | None:
    """Blocked/failed transcript: the first official transcript page of this same video, else None.

    A description often links the transcript of the ORIGINAL talk. Saving that as this video's
    transcript would put the author's words in the presenter's mouth, so only the page's URL
    counts as proof: what a page embeds or mentions does not say whose words it holds."""
    errors = []
    for page in (c for c in links if c["kind"] == "transcript-page"):
        try:
            got = fetch_page(page["url"])
            final = got.get("page_url", got["url"])  # the page itself, when its alternate was read
            named = [names_video(u, vid) for u in (final, page["url"], got["url"])]
        except FETCH_ERRORS as exc:
            errors.append(f"{page['url']}: {type(exc).__name__}: {exc}")
            continue
        # after redirects the page must still be this video's: a dead link often lands on a home page
        if named[0] and False not in named:
            break
        errors.append(f"{page['url']}: not confirmed as the transcript of {vid}; kept as a candidate")
    else:
        got = None
    if errors:
        tr["fallback_errors"] = errors
    if got:
        tr["fallback"] = {k: got[k] for k in ("url", "method", "truncated")} | {"chars": len(got["text"])}
        tr["status"] = f"{tr['status']}-fallback-used"
        print(f"primary-source-trace: YouTube transcript {safe(tr.get('error'))} for {vid}; "
              f"used the official transcript page {safe(got['url'])}"
              + (" (TRUNCATED at the size cap: the saved text is incomplete)" if got["truncated"] else ""),
              file=sys.stderr)
    return got


def fetch_video(vid: str, out: Path, langs: list[str], old: dict, same: bool,
                manifest: dict) -> tuple[list[dict], dict[str, str], tuple[str, ...], int]:
    """Fill manifest for one video. (links, texts to write by name, saved files to keep, exit code)."""
    manifest.update(youtube_metadata(f"https://www.youtube.com/watch?v={vid}"))  # no playlist, no bare id
    if same and manifest.get("metadata_method") != "yt-dlp":  # partial metadata: fill it from the earlier run
        kept_keys = [k for k in ("title", "channel", "channel_url", "upload_date", "duration", "description",
                                 "chapters") if not manifest.get(k) and old.get(k)]
        if kept_keys:
            manifest.update({k: old[k] for k in kept_keys}, metadata_kept=kept_keys)
    desc = manifest.get("description") or ""
    texts = {"description.txt": desc} if desc else {}
    links = extract_links(desc, vid)
    tr = youtube_transcript(vid, langs)
    segs = tr.pop("segments", None)
    saved = saved_transcript(out, old) if same and not segs else None
    rc, keep = 0, ()
    if segs:
        texts["transcript.txt"] = "\n".join(f"[{ts(s['start'])}] {s['text']}" for s in segs) + "\n"
        texts["transcript.json"] = json.dumps(segs, ensure_ascii=False, indent=1)
        tr["segments"] = len(segs)
    else:
        # a saved YouTube transcript beats a page; a saved page is refreshed when it still answers
        got = None if saved and saved[0]["status"] == "ok" else transcript_from_pages(links, tr, vid)
        if got:
            texts["transcript.official.md"] = got["text"]
        else:
            rc = EXIT_NO_TRANSCRIPT if tr["status"] == "none" else EXIT_BLOCKED
            hint = {"blocked": " (YouTube is blocking this IP; retry later or from another network, "
                               "or run fetch on an official transcript page URL)",
                    "error": " (transient failure; retry)"}.get(tr["status"], "")
            if saved:
                tr["kept"], keep = saved
                outcome = f"kept the transcript an earlier run saved ({', '.join(keep)})"
            elif not desc and manifest.get("metadata_error"):
                outcome = "the description could not be read either, so a transcript page linked there is unknown"
            else:
                outcome = "no official transcript page of this video could be used" + (
                    " (see transcript.fallback_errors)" if tr.get("fallback_errors") else "")
            print(f"primary-source-trace: no transcript for {vid}: YouTube returned {safe(tr.get('error'))}{hint}; "
                  f"{outcome}", file=sys.stderr)
    manifest["transcript"] = tr
    return links, texts, keep, rc


def fetch(url: str, out: Path, langs: list[str], follow: int, depth: int = 0,
          primary_langs: list[str] | None = None) -> tuple[dict, int]:
    """Fetch one URL into out. A file error (OSError) is the caller's to report."""
    out.mkdir(parents=True, exist_ok=True)
    vid = video_id(url)
    old = previous_run(out)
    same = bool(old) and source_key(str(old.get("url"))) == source_key(url)
    manifest: dict = {"tool": "primary-source-trace", "version": VERSION, "url": url, "video_id": vid}
    rc, keep = 0, ()
    if vid:
        links, texts, keep, rc = fetch_video(vid, out, langs, old, same, manifest)
    else:
        try:
            got = fetch_page(url)
        except FETCH_ERRORS as exc:
            if depth:
                if not same:
                    clear_previous(out, old)
                return {"url": url, "error": f"{type(exc).__name__}: {exc}", "kept": same}, EXIT_USAGE
            die(EXIT_USAGE, f"cannot fetch {url}: {type(exc).__name__}: {exc}",
                "check the URL and the network; only text pages on public http(s) addresses are fetched")
        texts = {"page.md": got["text"]}
        manifest["page"] = {k: got[k] for k in ("url", "method", "truncated")} | {"chars": len(got["text"])}
        if got.get("alternate_error"):
            manifest["page"]["alternate_error"] = got["alternate_error"]
        if got["truncated"]:
            print(f"primary-source-trace: {safe(got['url'])} TRUNCATED at the size cap: page.md is incomplete",
                  file=sys.stderr)
        links = page_links(got)
    manifest["links"] = links
    manifest["candidates"] = rank_candidates(links)
    earlier = old_followed(old) if same else []
    followed = manifest["followed"] = []
    manifest["files"] = [*texts, *keep]
    blocking = not_ours(out, old, [*texts, "source.json"])
    if blocking:
        exc = NotOurFile(f"{', '.join(blocking)} in {out} was not written by this tool and is not replaced")
        if depth:
            return {"url": url, "error": f"NotOurFile: {exc}", "kept": same}, EXIT_USAGE
        raise exc
    # with the earlier followed entries, so that an interrupted follow still leaves a manifest
    commit(out, texts | {"source.json": manifest_text(manifest | {"followed": earlier})}, owned(out, old) - set(keep))
    if not same:
        clear_followed(out, old)
    folders = {source_key(e["url"]): e["dir"] for e in earlier if isinstance(e.get("url"), str)}
    taken = {e["dir"] for e in earlier}
    picks: dict[str, dict] = {}  # one per source: a video linked in two URL forms is one
    for cand in manifest["candidates"]:
        picks.setdefault(source_key(cand["url"]), cand)
    for cand in itertools.islice(picks.values(), follow if depth == 0 else 0):
        lacking = missing_deps() if video_id(cand["url"]) else None
        if lacking:  # the page itself needs no package: keep it, and say what the video needs
            print(f"primary-source-trace: {safe(cand['url'])} not followed: {safe(lacking[0])}"
                  f"\n  fix: {safe(lacking[1])}", file=sys.stderr)
            followed.append({"dir": None, "url": cand["url"], "exit": EXIT_USAGE,
                             "title": None, "error": lacking[0], "transcript": None})
            rc = EXIT_USAGE
            continue
        # a source keeps its folder when its rank changes, so its saved text stays with it
        folder = folders.get(source_key(cand["url"])) or next(
            d for d in (f"primary-{k}" for k in itertools.count(1))
            if d not in taken and not not_ours(out / d, previous_run(out / d), OUTPUTS))
        taken.add(folder)
        folders[source_key(cand["url"])] = folder
        sub, sub_rc = fetch(cand["url"], out / folder, primary_langs or langs, 0, depth + 1)
        entry = {"dir": folder, "url": cand["url"], "exit": sub_rc,
                 "title": sub.get("title"), "error": sub.get("error"),
                 "transcript": (sub.get("transcript") or {}).get("status")}
        if sub.get("kept") or (sub.get("transcript") or {}).get("kept"):
            entry["kept"] = True
        followed.append(entry)
    used = {e["dir"] for e in followed}
    followed += [e | {"kept": True} for e in earlier if e["dir"] not in used and previous_run(out / e["dir"])]
    commit(out, {"source.json": manifest_text(manifest)}, {"source.json"})
    return manifest, rc


def manifest_text(manifest: dict) -> str:
    return json.dumps(manifest, ensure_ascii=False, indent=1)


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
    try:
        manifest, rc = fetch(a.url, a.out, [x for x in a.lang.split(",") if x], a.follow,
                             primary_langs=[x for x in a.primary_lang.split(",") if x])
    except NotOurFile as exc:
        die(EXIT_USAGE, str(exc), "pass --out a new directory, or move that file")
    except OSError as exc:  # network errors are handled inside fetch: this is the output directory
        die(EXIT_USAGE, f"cannot write to {a.out}: {type(exc).__name__}: {exc}",
            "pass --out a directory you can write to")
    summary = {k: manifest.get(k) for k in ("url", "video_id", "title", "channel", "upload_date")}
    summary.update(transcript=(manifest.get("transcript") or {}).get("status"), out=str(a.out),
                   files=manifest["files"], candidates=[c["url"] for c in manifest["candidates"][:5]],
                   followed=manifest.get("followed"), exit=rc)
    print(json.dumps(summary, ensure_ascii=True, indent=1))  # \u-escapes: no C1 control reaches the terminal
    return rc


if __name__ == "__main__":
    sys.exit(main())
