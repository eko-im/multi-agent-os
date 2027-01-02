"""primary-source-trace scenarios (stdlib unittest; no network).

The opener (`_OPEN`) and the resolver (`_resolve`) are stubbed, so `http_get`, `check_url`,
`_Page`, `fetch_page` and `fetch` run their real code against canned responses.
Run: python3 -I -m unittest discover -s skills/primary-source-trace/tests -v
"""
import email.message
import io
import json
import socket
import subprocess
import sys
import tempfile
import time
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from xml.etree.ElementTree import ParseError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bin"))
import primary_source_trace as pst  # noqa: E402

DESC = """Neste vídeo eu provo 4 regras.

🔥 Conheça o Nexus, minha formação de IA: https://example.com/lp/nexus
🟪 Hospedagem que eu indico: https://www.hostinger.com/x (use o cupom X)
🔴 Instagram: https://www.instagram.com/someone/

A palestra da engenheira: https://www.youtube.com/watch?v=O_zcc6Xl12g
Read the full transcript and browse the chapters → https://talks.example.org/t/O_zcc6Xl12g
"""
OWN_TRANSCRIPT = "https://talks.example.org/t/w8o44Oz8CwQ"
PUBLIC_IP = "93.184.215.14"
METADATA_IP = "169.254.169.254"


class Resp:
    def __init__(self, body: bytes, ctype: str, url: str = ""):
        self.body = body
        self.url = url
        self.headers = email.message.Message()
        self.headers["Content-Type"] = ctype

    def read(self, n=-1):
        return self.body if n < 0 else self.body[:n]

    def geturl(self):
        return self.url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def fake_yta(result):
    """A stand-in youtube_transcript_api module whose list() returns or raises `result`."""
    mod = types.ModuleType("youtube_transcript_api")
    mod.CouldNotRetrieveTranscript = type("CouldNotRetrieveTranscript", (Exception,), {})
    for name in ("RequestBlocked", "IpBlocked", "PoTokenRequired", "TranscriptsDisabled",
                 "NoTranscriptFound", "YouTubeRequestFailed"):
        setattr(mod, name, type(name, (mod.CouldNotRetrieveTranscript,), {}))

    class Api:
        def list(self, vid):
            if isinstance(result, BaseException):
                raise result
            if isinstance(result, str):
                raise getattr(mod, result)(vid)
            return result

    mod.YouTubeTranscriptApi = Api
    return mod


def captions(*texts, error=None):
    """A transcript list with one manual track holding `texts`, or whose fetch() raises `error`."""
    snip = types.SimpleNamespace

    def fetch():
        if error:
            raise error
        return snip(snippets=[snip(start=0, duration=1, text=t) for t in texts])
    track = snip(language_code="pt", is_generated=False, fetch=fetch)

    class TList(list):
        def find_manually_created_transcript(self, langs):
            return track

        find_generated_transcript = find_manually_created_transcript
    return TList([track])


class Net(unittest.TestCase):
    """Stubbed network: `self.pages` maps URL -> (body, content-type); `self.ips` maps host -> IP."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "out"
        self.pages: dict = {}
        self.ips: dict = {}
        self.opened: list = []
        self._saved = (pst._OPEN, pst._resolve, pst.youtube_metadata,
                       sys.modules.get("youtube_transcript_api"), sys.modules.get("yt_dlp"))

        def resolve(host, port, type=None):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (self.ips.get(host, PUBLIC_IP), port))]

        def opener(req, timeout=None):
            url = req.full_url
            self.opened.append(url)
            if url not in self.pages:
                raise OSError(f"404 {url}")
            body, ctype, *final = self.pages[url]  # an optional third item is the URL after redirects
            return Resp(body.encode() if isinstance(body, str) else body, ctype, final[0] if final else url)

        pst._resolve, pst._OPEN = resolve, opener
        pst.youtube_metadata = lambda url: {"title": "T", "channel": "C", "description": DESC,
                                            "metadata_method": "stub"}
        sys.modules["yt_dlp"] = types.ModuleType("yt_dlp")

    def tearDown(self):
        pst._OPEN, pst._resolve, pst.youtube_metadata, yta, ytdlp = self._saved
        for name, mod in (("youtube_transcript_api", yta), ("yt_dlp", ytdlp)):
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
        self.tmp.cleanup()

    def video(self, yta_result, follow=0):
        sys.modules["youtube_transcript_api"] = fake_yta(yta_result)
        err = io.StringIO()
        with redirect_stderr(err):
            manifest, rc = pst.fetch("https://youtu.be/w8o44Oz8CwQ", self.out, ["pt", "en"], follow)
        return manifest, rc, err.getvalue()

    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                rc = pst.main(argv)
            except SystemExit as exc:
                rc = exc.code
        return rc, out.getvalue(), err.getvalue()


class Units(unittest.TestCase):
    def test_video_id_forms(self):
        for url in ("https://youtube.com/watch?v=w8o44Oz8CwQ", "https://youtu.be/w8o44Oz8CwQ?t=3",
                    "https://www.youtube.com/shorts/w8o44Oz8CwQ", "w8o44Oz8CwQ",
                    "https://m.youtube.com/watch?feature=x&v=w8o44Oz8CwQ"):
            self.assertEqual(pst.video_id(url), "w8o44Oz8CwQ", url)
        self.assertIsNone(pst.video_id("https://example.com/watch?v=w8o44Oz8CwQ"))
        self.assertIsNone(pst.video_id("https://youtube.com/watch?v=short"))
        self.assertIsNone(pst.video_id("http://[bad"))

    def test_links_classified_and_promo_excluded(self):
        links = pst.extract_links(DESC, "w8o44Oz8CwQ")
        kinds = {link["url"]: link["kind"] for link in links}
        self.assertEqual(kinds["https://example.com/lp/nexus"], "promo")
        self.assertEqual(kinds["https://www.hostinger.com/x"], "promo")
        self.assertEqual(kinds["https://www.instagram.com/someone/"], "promo")
        self.assertEqual(kinds["https://www.youtube.com/watch?v=O_zcc6Xl12g"], "video")
        self.assertEqual(kinds["https://talks.example.org/t/O_zcc6Xl12g"], "transcript-page")
        ranked = [c["url"] for c in pst.rank_candidates(links)]
        self.assertEqual(ranked[0], "https://www.youtube.com/watch?v=O_zcc6Xl12g")
        self.assertNotIn("https://example.com/lp/nexus", ranked)

    def test_whole_words_only(self):
        links = pst.extract_links("O discurso original: https://example.org/speech\n"
                                  "Livro citado: https://example.org/book\n"
                                  "Postado pelo reporter: https://example.org/news", None)
        kinds = {link["url"]: link["kind"] for link in links}
        self.assertEqual(kinds["https://example.org/speech"], "link")  # 'curso' is not in 'discurso'
        self.assertEqual(kinds["https://example.org/book"], "link")    # a cited book is not promo
        scores = {c["url"]: c["score"] for c in pst.rank_candidates(links)}
        self.assertEqual(scores["https://example.org/speech"], 3)     # 'original' counts
        self.assertEqual(scores["https://example.org/news"], 0)       # 'post'/'repo' not in 'postado'/'reporter'

    def test_self_and_invalid_links_are_not_candidates(self):
        links = pst.extract_links("talk: https://youtu.be/w8o44Oz8CwQ\nsource: http://[bad", "w8o44Oz8CwQ")
        self.assertEqual([link["kind"] for link in links], ["self", "invalid"])
        self.assertEqual(pst.rank_candidates(links), [])

    def test_promo_and_transcript_word_forms(self):
        for label, kind in (("Sponsored by", "promo"), ("Coupons", "promo"), ("Cursos", "promo"),
                            ("Mais informações", "link"), ("Indico a palestra original", "link"),
                            ("Full transcription", "transcript-page"), ("Transcricoes", "transcript-page")):
            self.assertEqual(pst.extract_links(f"{label}: https://example.org/x")[0]["kind"], kind, label)

    def test_context_drops_only_the_matched_occurrence(self):
        links = pst.extract_links("see https://a.example/x and https://a.example/x/full for the paper")
        self.assertEqual([link["context"] for link in links], ["see", "and for the paper"])

    def test_each_url_of_a_line_has_its_own_label(self):
        talk, other = "https://a.example/t", "https://b.example/z"
        for line, contexts in ((f"Talk: {talk} | Instagram: {other}", ["Talk", "Instagram"]),
                               (f"Talk: {talk} Instagram: {other}", ["Talk", "Instagram"]),
                               (f"{talk} (Talk) | {other} (Instagram)", ["(Talk)", "(Instagram)"]),
                               (f"{talk} Talk {other} Instagram", ["Talk", "Instagram"])):
            links = pst.extract_links(line)
            self.assertEqual([link["context"] for link in links], contexts, line)
            self.assertEqual([link["kind"] for link in links], ["link", "promo"], line)
        for line in (f"Original: {talk}; sponsored by Acme", f"Original: {talk} | cupom X"):
            self.assertEqual([link["kind"] for link in pst.extract_links(line)], ["link"], line)
        self.assertEqual(pst.extract_links(f"Curso: {talk} (cupom X)")[0]["kind"], "promo")
        links = pst.extract_links(f"Hosting: {other} (cupom X) | Talk: {talk}")
        self.assertEqual([link["kind"] for link in links], ["promo", "link"])

    def test_bare_url_context_is_the_heading_never_another_url(self):
        text = ("https://www.instagram.com/me\nhttps://talks.example.org/keynote\n\n"
                "Instagram: https://www.instagram.com/you\nhttps://a.example/1\n\n"
                "Fonte original\nhttps://b.example/1\nhttps://b.example/2")
        got = {link["url"]: (link["kind"], link["context"]) for link in pst.extract_links(text)}
        self.assertEqual(got["https://talks.example.org/keynote"], ("link", ""))
        self.assertEqual(got["https://a.example/1"], ("link", ""))
        self.assertEqual(got["https://b.example/2"], ("link", "Fonte original"))

    def test_balanced_parentheses_stay_in_the_url(self):
        text = "(see https://en.example/wiki/Foo_(bar)) [a](https://x.example/p)[b](https://y.example/q_(r)), end"
        self.assertEqual([link["url"] for link in pst.extract_links(text)],
                         ["https://en.example/wiki/Foo_(bar)", "https://x.example/p", "https://y.example/q_(r)"])

    def test_names_video(self):
        vid = "w8o44Oz8CwQ"
        for url, want in ((f"/t/{vid}", True), (f"/transcripts/{vid}.md", True), (f"/t?v={vid}", True),
                          ("/t/my-talk", None), (f"/t/O_zcc6Xl12g?ref={vid}", False), (f"/t?ref={vid}", None),
                          (f"/t/O_zcc6Xl12g?v={vid}", False), ("/transcripts/x", None)):
            self.assertIs(pst.names_video("https://t.example" + url, vid), want, url)

    def test_hostile_text_is_scanned_in_linear_time(self):
        for text in ("youtube.com/watch?" * 40000, "https://a.example/(" * 40000, "https://a.example/x " * 40000,
                     "".join(f"https://a.example/{i}\n" for i in range(40000))):
            start = time.monotonic()
            pst.extract_links(text)
            self.assertLess(time.monotonic() - start, 10, text[:30])  # quadratic takes minutes here

    def test_timestamps(self):
        self.assertEqual(pst.ts(65.9), "01:05")
        self.assertEqual(pst.ts(3725), "1:02:05")

    def test_safe_strips_terminal_escapes(self):
        self.assertEqual(pst.safe("a\x1b]0;x\x07b\nc"), "a?]0;x?b?c")


class Guard(Net):
    def test_file_scheme_refused_before_open(self):
        with self.assertRaises(pst.UnsafeURL):
            pst.http_get("file:///etc/passwd")
        self.assertEqual(self.opened, [])

    def test_private_and_metadata_hosts_refused(self):
        for host, ip in (("meta.example", METADATA_IP), ("lan.example", "10.0.0.5"),
                         ("loop.example", "127.0.0.1"), ("v6.example", "::1"),
                         ("sitelocal.example", "fec0::1"), ("nat64.example", "64:ff9b::a00:1"),
                         ("mapped.example", "::ffff:10.0.0.1"), ("compat.example", "::127.0.0.1"), ("mcast.example", "ff02::1")):
            self.ips[host] = ip
            with self.assertRaises(pst.UnsafeURL, msg=host):
                pst.check_url(f"http://{host}/x")
        for literal in (METADATA_IP, "[fec0::1]", "[64:ff9b::a9fe:a9fe]"):
            with self.assertRaises(pst.UnsafeURL, msg=literal):
                pst.check_url(f"http://{literal}/latest/meta-data/")
        pst.check_url("http://[2606:4700:4700::1111]/")  # public IPv6 still passes
        self.assertEqual(self.opened, [])

    def test_redirect_to_private_address_refused(self):
        handler = pst.SafeRedirect()
        req = pst.urllib.request.Request("https://public.example/a")
        with self.assertRaises(pst.UnsafeURL):
            handler.redirect_request(req, None, 302, "Found", {}, f"http://{METADATA_IP}/")
        with self.assertRaises(pst.UnsafeURL):
            handler.redirect_request(req, None, 302, "Found", {}, "ftp://public.example/x")

    def test_opener_has_no_file_or_ftp_handler(self):
        schemes = {name.split("_")[0] for h in pst._build_opener().handlers for name in dir(h)
                   if name.endswith("_open") and not name.startswith("_")}
        self.assertNotIn("file", schemes)
        self.assertNotIn("ftp", schemes)
        self.assertNotIn("data", schemes)

    def test_connect_refuses_private_resolution(self):
        self.ips["rebind.example"] = "192.168.1.1"
        with self.assertRaises(pst.UnsafeURL):
            pst._connect_global("rebind.example", 80, 5)

    def test_real_opener_refuses_loopback_before_any_socket(self):
        """End to end through the real opener (not the _OPEN stub): the guard fires at connect."""
        self.ips["x.example"] = "127.0.0.1"
        made = []
        real_socket = pst.socket.socket

        def no_socket(*a, **k):
            made.append(a)
            raise AssertionError("a socket was opened")
        pst.socket.socket = no_socket
        try:
            with self.assertRaises(pst.UnsafeURL):
                pst._build_opener().open("http://x.example/", timeout=5)
        finally:
            pst.socket.socket = real_socket
        self.assertEqual(made, [])


class Pages(Net):
    def test_html_page_with_markdown_alternate(self):
        self.pages["https://talks.example.org/t/1"] = (
            '<html><head><link rel="alternate" type="text/markdown" href="/t/1.md"></head>'
            "<body><p>html text</p></body></html>", "text/html; charset=utf-8")
        self.pages["https://talks.example.org/t/1.md"] = ("# Talk\n\nfull transcript", "text/markdown")
        got = pst.fetch_page("https://talks.example.org/t/1")
        self.assertEqual(got["method"], "markdown-alternate")
        self.assertEqual(got["url"], "https://talks.example.org/t/1.md")
        self.assertEqual(got["text"], "# Talk\n\nfull transcript")
        self.assertEqual(self.opened, ["https://talks.example.org/t/1", "https://talks.example.org/t/1.md"])

    def test_file_alternate_rejected_and_page_text_kept(self):
        self.pages["https://evil.example/t"] = (
            '<link rel="alternate" type="text/markdown" href="file:///etc/passwd">'
            "<p>visible</p>", "text/html")
        got = pst.fetch_page("https://evil.example/t")
        self.assertEqual(got["method"], "html-text")
        self.assertEqual(got["text"], "visible")
        self.assertIn("UnsafeURL", got["alternate_error"])
        self.assertEqual(self.opened, ["https://evil.example/t"])

    def test_bogus_charset_falls_back_to_utf8(self):
        self.pages["https://x.example/p"] = ("ação".encode(), "text/markdown; charset=x-foo")
        self.assertEqual(pst.http_get("https://x.example/p")[0], "ação")

    def test_alternate_found_in_a_multi_token_rel(self):
        self.pages["https://x.example/t"] = (
            '<link rel="nofollow Alternate" type="text/markdown" href="t.md"><p>h</p>', "text/html")
        self.pages["https://x.example/t.md"] = ("# md", "text/markdown")
        self.assertEqual(pst.fetch_page("https://x.example/t")["method"], "markdown-alternate")

    def candidates(self, html_body, url="https://blog.example/a/post", final=None):
        self.pages[url] = (html_body, "text/html") + ((final,) if final else ())
        return pst.rank_candidates(pst.page_links(pst.fetch_page(url)))

    def test_relative_links_become_candidates(self):
        got = self.candidates('<p>Read the <a href="/papers/original">research paper</a></p>'
                              '<p><a href="//cdn.example/x">x</a> <a href="#top">top</a> '
                              '<a href="mailto:a@b.example">mail</a> <a href="http://[bad">bad</a></p>')
        self.assertEqual([c["url"] for c in got], ["https://blog.example/papers/original", "https://cdn.example/x"])

    def test_relative_links_resolve_after_redirect_and_base(self):
        got = self.candidates('<a href="p">paper</a>', final="https://new.example/b/post")
        self.assertEqual(got[0]["url"], "https://new.example/b/p")
        got = self.candidates('<head><base href="/root/"></head><a href="p">paper</a>')
        self.assertEqual(got[0]["url"], "https://blog.example/root/p")

    def test_relative_markdown_links_become_candidates(self):
        self.pages["https://blog.example/a.md"] = ("The [original paper](/p/1) and more", "text/markdown")
        got = pst.fetch_page("https://blog.example/a.md")
        self.assertEqual(pst.page_links(got)[0]["url"], "https://blog.example/p/1")
        self.assertIn("(/p/1)", got["text"])  # the saved text stays as published

    def test_html_links_ranked_by_their_own_context(self):
        got = self.candidates(
            '<nav><a href="/about">About</a> | <a href="/courses">Courses</a></nav>'
            '<p>This post retells a study.\n It is the <a href="https://uni.example/p">original\n paper</a>.</p>'
            '<p>Sponsored by <a href="https://ads.example/">Acme</a>, source: <a href="https://src.example/">here</a></p>'
            '<footer>Buy my course</footer>')
        self.assertEqual([(c["url"], c["score"]) for c in got],
                         [("https://uni.example/p", 3), ("https://src.example/", 3), ("https://blog.example/about", 0)])

    def test_pdf_is_refused_not_saved_as_text(self):
        for body, ctype in ((b"%PDF-1.7 x", "application/pdf"), (b"%PDF-1.7 x", "text/html"),
                            (b"\x89PNG", "image/png")):
            self.pages["https://x.example/p"] = (body, ctype)
            with self.assertRaises(pst.UnsupportedContent, msg=ctype):
                pst.fetch_page("https://x.example/p")
        self.pages["https://x.example/p"] = ("<p>ok</p>", "application/xhtml+xml")
        self.assertEqual(pst.fetch_page("https://x.example/p")["text"], "ok")

    def test_html_under_a_md_url_is_parsed_as_html(self):
        url = "https://code.example/blob/main/README.md"
        self.pages[url] = ("<!DOCTYPE html><p>hello</p>", "text/html; charset=utf-8")
        got = pst.fetch_page(url)
        self.assertEqual((got["method"], got["text"]), ("html-text", "hello"))
        self.pages[url] = ("# md", "text/plain")
        self.assertEqual(pst.fetch_page(url)["method"], "markdown")

    def test_plain_text_is_saved_as_published(self):
        body = "RFC 1\n\n  Original paper: <https://u.example/p>\n  a < b\n"
        for ctype in ("text/plain; charset=utf-8", ""):
            self.pages["https://x.example/rfc.txt"] = (body, ctype)
            got = pst.fetch_page("https://x.example/rfc.txt")
            self.assertEqual((got["method"], got["text"]), ("text", body))
            self.assertEqual(pst.rank_candidates(pst.page_links(got))[0]["url"], "https://u.example/p")

    def test_html_coupon_note_stays_with_its_own_link(self):
        got = self.candidates('<p><a href="https://h.example/">Host</a> (cupom X) | <a href="/t">Talk</a></p>')
        self.assertEqual([c["url"] for c in got], ["https://blog.example/t"])

    def test_html_alternate_is_not_saved_as_markdown(self):
        self.pages["https://x.example/t"] = (
            '<link rel="alternate" type="text/markdown" href="t.md"><p>h</p>', "text/html")
        self.pages["https://x.example/t.md"] = ("<html>login</html>", "text/html")
        got = pst.fetch_page("https://x.example/t")
        self.assertEqual((got["method"], got["text"]), ("html-text", "h"))
        self.assertIn("served as HTML", got["alternate_error"])

    def test_non_ascii_urls_are_encoded(self):
        self.pages["https://pt.example/wiki/Educa%C3%A7%C3%A3o?q=%C3%A9&r=%20"] = ("<p>ok</p>", "text/html")
        self.assertEqual(pst.fetch_page("https://pt.example/wiki/Educação?q=é&r=%20")["text"], "ok")
        self.pages["https://xn--caf-dma.example:8443/"] = ("<p>ok</p>", "text/html")
        self.assertEqual(pst.fetch_page("https://café.example:8443/")["text"], "ok")
        self.ips["127.0.0.1"] = "127.0.0.1"
        with self.assertRaises(pst.UnsafeURL):  # full-width digits become an IP address once encoded
            pst.http_get("http://１２７.0.0.1/")

    def test_page_without_head_end_tag_keeps_its_text(self):
        got = self.candidates('<html><head><title>T</title><body><p>The <a href="/p">original</a></p>')
        self.assertEqual(got[0]["url"], "https://blog.example/p")
        self.assertEqual(pst.fetch_page("https://blog.example/a/post")["text"], "The original")

    def test_page_without_text_is_an_error(self):
        for body, ctype in (("<html><body><script>x</script></body></html>", "text/html"), (" \n", "text/markdown")):
            self.pages["https://x.example/p"] = (body, ctype)
            with self.assertRaises(pst.UnsupportedContent, msg=ctype):
                pst.fetch_page("https://x.example/p")

    def test_missing_content_type_accepts_only_text(self):
        for body in (b"\x89PNG\r\n", b"PK\x03\x04\x00\x00", b"caf\xc3"):  # the last one ends inside a character
            self.pages["https://x.example/p"] = (body, "")
            with self.assertRaises(pst.UnsupportedContent):
                pst.http_get("https://x.example/p")
        self.pages["https://x.example/p"] = ("<p>ação</p>", "")
        self.assertEqual(pst.fetch_page("https://x.example/p")["text"], "ação")
        self.pages["https://x.example/p"] = ("a" + "ã" * (pst.MAX_BYTES // 2 + 1), "")  # cut by the cap: still text
        self.assertTrue(pst.http_get("https://x.example/p")[2])

    def test_hostile_page_is_read_in_linear_time(self):
        self.pages["https://x.example/p"] = ("youtube.com/watch?" * 10000, "text/html")
        start = time.monotonic()
        pst.page_links(pst.fetch_page("https://x.example/p"))
        self.assertLess(time.monotonic() - start, 2)  # the quadratic pattern took 4 s or more

    def test_truncated_flag(self):
        self.pages["https://x.example/big.md"] = ("a" * (pst.MAX_BYTES + 10), "text/markdown")
        got = pst.fetch_page("https://x.example/big.md")
        self.assertTrue(got["truncated"])
        self.assertEqual(len(got["text"]), pst.MAX_BYTES)


class Videos(Net):
    def test_blocked_without_official_page_exits_3(self):
        manifest, rc, err = self.video("RequestBlocked")
        self.assertEqual(rc, pst.EXIT_BLOCKED)
        self.assertEqual(manifest["transcript"]["status"], "blocked")
        self.assertIn("blocking this IP", err)
        self.assertEqual(self.opened, ["https://talks.example.org/t/O_zcc6Xl12g"])  # 404 in the stub
        self.assertFalse((self.out / "transcript.txt").exists())
        self.assertTrue((self.out / "source.json").exists())

    def test_transcript_of_another_video_is_never_used(self):
        """The description links the ORIGINAL talk's transcript: it is a candidate, not this video's text."""
        self.pages["https://talks.example.org/t/O_zcc6Xl12g"] = ("# Talk\n\nfull transcript", "text/markdown")
        manifest, rc, err = self.video("IpBlocked")
        self.assertEqual(rc, pst.EXIT_BLOCKED)
        self.assertEqual(manifest["transcript"]["status"], "blocked")
        self.assertIn("not confirmed", manifest["transcript"]["fallback_errors"][0])
        self.assertIn("fallback_errors", err)
        self.assertFalse((self.out / "transcript.official.md").exists())
        self.assertIn("https://talks.example.org/t/O_zcc6Xl12g", [c["url"] for c in manifest["candidates"]])

    def test_blocked_uses_the_official_transcript_page_of_this_video(self):
        pst.youtube_metadata = lambda url: {"description": f"{DESC}Full transcription: {OWN_TRANSCRIPT}\n"}
        self.pages[OWN_TRANSCRIPT] = ("# Talk\n\nfull transcript", "text/markdown")
        manifest, rc, err = self.video("IpBlocked")
        self.assertEqual(rc, 0)
        self.assertEqual(manifest["transcript"]["status"], "blocked-fallback-used")
        self.assertEqual(manifest["transcript"]["fallback"]["truncated"], False)
        self.assertEqual((self.out / "transcript.official.md").read_text(), "# Talk\n\nfull transcript")
        self.assertIn("official transcript page", err)

    def test_page_that_only_mentions_this_video_is_not_its_transcript(self):
        """A presenter's page can embed their own video and hold the words of the original talk."""
        for url, body in (("https://talks.example.org/my-talk",
                           '<iframe src="https://www.youtube.com/embed/w8o44Oz8CwQ"></iframe><p>words</p>'),
                          ("https://talks.example.org/t/O_zcc6Xl12g?ref=w8o44Oz8CwQ", "<p>words</p>")):
            pst.youtube_metadata = lambda u, link=url: {"description": f"transcript: {link}\n"}
            self.pages[url] = (body, "text/html")
            manifest, rc, _ = self.video("RequestBlocked")
            self.assertEqual((rc, manifest["candidates"][0]["url"]), (pst.EXIT_BLOCKED, url))

    def saved(self):
        return sorted(str(p.relative_to(self.out)) for p in self.out.rglob("*") if p.is_file())

    def test_blocked_rerun_keeps_the_good_transcript(self):
        self.video(captions("olá"))
        before = (self.out / "transcript.txt").read_text()
        for _ in range(2):  # the second rerun reads a manifest that already holds a kept transcript
            manifest, rc, err = self.video("RequestBlocked")
            self.assertEqual(rc, pst.EXIT_BLOCKED)
            self.assertEqual((self.out / "transcript.txt").read_text(), before)
            self.assertEqual(manifest["transcript"]["kept"]["status"], "ok")
            self.assertIn("transcript.json", manifest["files"])
            self.assertIn("kept the transcript", err)
        manifest, rc, _ = self.video(captions("novo"))
        self.assertEqual((rc, (self.out / "transcript.txt").read_text()), (0, "[00:00] novo\n"))
        self.assertNotIn("kept", manifest["transcript"])

    def test_blocked_rerun_keeps_description_and_followed_sources(self):
        sys.modules["youtube_transcript_api"] = fake_yta(captions("x"))
        first, _, _ = self.video(captions("x"), follow=1)
        self.assertEqual(first["followed"][0]["dir"], "primary-1")
        pst.youtube_metadata = lambda url: {"title": "T", "description": None, "metadata_method": "oembed"}
        manifest, _, _ = self.video("RequestBlocked", follow=1)
        self.assertEqual(manifest["description"], DESC)
        self.assertIn("description", manifest["metadata_kept"])
        self.assertTrue(manifest["followed"][0]["kept"])
        manifest, _, _ = self.video("RequestBlocked")  # now without --follow
        self.assertTrue(manifest["followed"][0]["kept"])
        self.assertIn("primary-1/transcript.txt", self.saved())

    def test_rerun_keeps_the_saved_page_and_refreshes_it(self):
        pst.youtube_metadata = lambda url: {"description": f"transcript: {OWN_TRANSCRIPT}\n"}
        self.pages[OWN_TRANSCRIPT] = ("old", "text/markdown")
        self.assertEqual(self.video("RequestBlocked")[1], 0)
        self.pages[OWN_TRANSCRIPT] = ("new", "text/markdown")
        self.assertEqual(self.video("RequestBlocked")[1], 0)
        del self.pages[OWN_TRANSCRIPT]
        self.assertEqual(self.video("RequestBlocked")[1], pst.EXIT_BLOCKED)
        self.assertEqual((self.out / "transcript.official.md").read_text(), "new")

    def test_dead_transcript_link_that_redirects_home_is_not_used(self):
        pst.youtube_metadata = lambda url: {"description": f"transcript: {OWN_TRANSCRIPT}\n"}
        self.pages[OWN_TRANSCRIPT] = ("<p>Welcome, buy tickets</p>", "text/html", "https://talks.example.org/")
        manifest, rc, _ = self.video("RequestBlocked")
        self.assertEqual((rc, manifest["files"]), (pst.EXIT_BLOCKED, ["description.txt"]))
        # the alternate that this video's own page declares may have any address
        self.pages[OWN_TRANSCRIPT] = ('<link rel="alternate" type="text/markdown" href="/raw/7.md">', "text/html")
        self.pages["https://talks.example.org/raw/7.md"] = ("words", "text/markdown")
        self.assertEqual(self.video("RequestBlocked")[1], 0)

    def test_followed_transcript_survives_a_new_rank(self):
        post = "https://blog.example/post"
        talk = "Talk: https://youtu.be/O_zcc6Xl12g\n"
        self.pages[post] = (talk, "text/markdown")
        sys.modules["youtube_transcript_api"] = fake_yta(captions("x"))
        pst.fetch(post, self.out, ["en"], 1)
        self.pages[post] = ("Original talk: https://youtu.be/AAAAAAAAAA1\n" + talk, "text/markdown")
        sys.modules["youtube_transcript_api"] = fake_yta("RequestBlocked")
        for follow in (2, 1):
            with redirect_stderr(io.StringIO()):
                manifest, _ = pst.fetch(post, self.out, ["en"], follow)
            entries = {e["url"][-11:]: (e["dir"], e.get("kept", False)) for e in manifest["followed"]}
            self.assertEqual(entries, {"AAAAAAAAAA1": ("primary-2", False), "O_zcc6Xl12g": ("primary-1", True)})
            self.assertEqual((self.out / "primary-1" / "transcript.txt").read_text(), "[00:00] x\n")

    def test_another_source_leaves_nothing_of_the_previous_one(self):
        self.video(captions("x"), follow=1)
        (self.out / "notes.md").write_text("mine")
        (self.out / "primary-1" / "notes.md").write_text("mine")
        self.pages["https://blog.example/post"] = ("no links", "text/markdown")
        pst.fetch("https://blog.example/post", self.out, ["en"], 0)
        self.assertEqual(self.saved(), ["notes.md", "page.md", "primary-1/notes.md", "source.json"])

    def test_malformed_or_empty_captions_exit_3_with_a_manifest(self):
        for result in (captions(error=ParseError("no element found")), captions()):
            manifest, rc, _ = self.video(result)
            self.assertEqual((rc, manifest["transcript"]["status"]), (pst.EXIT_BLOCKED, "error"))
            self.assertTrue((self.out / "source.json").exists())

    def test_unreadable_description_is_said(self):
        pst.youtube_metadata = lambda url: {"description": None, "metadata_error": "bot check"}
        self.assertIn("description could not be read", self.video("RequestBlocked")[2])

    def test_metadata_is_asked_for_the_video_not_its_playlist(self):
        asked = []
        pst.youtube_metadata = lambda url: asked.append(url) or {"description": ""}
        sys.modules["youtube_transcript_api"] = fake_yta("RequestBlocked")
        with redirect_stderr(io.StringIO()):
            pst.fetch("https://www.youtube.com/watch?v=w8o44Oz8CwQ&list=PL1", self.out, ["en"], 0)
        self.assertEqual(asked, ["https://www.youtube.com/watch?v=w8o44Oz8CwQ"])

    def test_empty_yt_dlp_result_falls_back_to_oembed(self):
        class Ydl:
            def __init__(self, opts): pass
            def __enter__(self): return self
            def __exit__(self, *exc): return False
            def extract_info(self, url, download, process): return {"_type": "url", "title": None}
        sys.modules["yt_dlp"].YoutubeDL = Ydl
        url = "https://www.youtube.com/watch?v=w8o44Oz8CwQ"
        self.pages["https://www.youtube.com/oembed?format=json&url=" + pst.urllib.parse.quote(url, safe="")] = (
            '{"title": "From oEmbed"}', "application/json")
        meta = self._saved[2](url)
        self.assertEqual((meta["metadata_method"], meta["title"]), ("oembed", "From oEmbed"))
        self.assertIn("no title", meta["metadata_error"])

    def test_directory_without_our_manifest_is_not_cleaned(self):
        self.out.mkdir()
        (self.out / "page.md").write_text("mine")
        self.video("RequestBlocked")
        self.assertEqual((self.out / "page.md").read_text(), "mine")

    def test_metadata_ip_transcript_link_is_refused(self):
        desc = f"transcript: http://{METADATA_IP}/latest/meta-data/iam/x\n"
        pst.youtube_metadata = lambda url: {"description": desc}
        manifest, rc, _ = self.video("RequestBlocked")
        self.assertEqual(rc, pst.EXIT_BLOCKED)
        self.assertEqual(self.opened, [])
        self.assertIn("UnsafeURL", manifest["transcript"]["fallback_errors"][0])
        self.assertNotIn("transcript.official.md", manifest["files"])

    def test_control_chars_in_urls_are_stripped_on_stderr(self):
        url = OWN_TRANSCRIPT + "/\x1b[2Jx"
        pst.youtube_metadata = lambda u: {"description": f"transcript: {url}\n"}
        self.pages[pst.ascii_url(url)] = ("t", "text/markdown", url)  # the server echoes the raw URL
        _, rc, err = self.video("RequestBlocked")
        self.assertEqual(rc, 0)
        self.assertNotIn("\x1b", err)

    def test_disabled_without_page_exits_4(self):
        _, rc, _ = self.video("TranscriptsDisabled")
        self.assertEqual(rc, pst.EXIT_NO_TRANSCRIPT)

    def test_transient_failures_exit_3_not_4(self):
        for result in ("YouTubeRequestFailed", ConnectionError("reset")):
            manifest, rc, err = self.video(result)
            self.assertEqual(manifest["transcript"]["status"], "error")
            self.assertEqual(rc, pst.EXIT_BLOCKED)
            self.assertIn("retry", err)

    def test_transcript_written_with_timestamps(self):
        snip = types.SimpleNamespace
        fetched = snip(snippets=[snip(start=0.1, duration=2.0, text="olá"), snip(start=62, duration=1, text="fim")])
        tr = snip(language_code="pt", is_generated=False, fetch=lambda: fetched)

        class TList(list):
            def find_manually_created_transcript(self, langs):
                return tr

            def find_generated_transcript(self, langs):
                raise AssertionError("manual captions must win")

        manifest, rc, _ = self.video(TList([tr]))
        self.assertEqual(rc, 0)
        self.assertEqual((self.out / "transcript.txt").read_text(), "[00:00] olá\n[01:02] fim\n")
        self.assertEqual(manifest["transcript"]["segments"], 2)
        self.assertFalse(manifest["transcript"]["generated"])
        saved = json.loads((self.out / "source.json").read_text())
        self.assertEqual(saved["candidates"][0]["url"], "https://www.youtube.com/watch?v=O_zcc6Xl12g")


class Cli(Net):
    def test_bad_url_is_usage_error(self):
        rc, _, err = self.run_main(["fetch", "not a url", "--out", str(self.out)])
        self.assertEqual(rc, pst.EXIT_USAGE)
        self.assertEqual(json.loads(err.splitlines()[0])["error"]["code"], pst.EXIT_USAGE)

    def test_main_blocked_video_returns_3(self):
        sys.modules["youtube_transcript_api"] = fake_yta("RequestBlocked")
        rc, out, _ = self.run_main(["fetch", "https://youtu.be/w8o44Oz8CwQ", "--out", str(self.out)])
        self.assertEqual(rc, pst.EXIT_BLOCKED)
        self.assertEqual(json.loads(out)["transcript"], "blocked")

    def test_missing_dependency_exits_2(self):
        sys.modules["youtube_transcript_api"] = None  # import raises ImportError
        rc, _, err = self.run_main(["fetch", "https://youtu.be/w8o44Oz8CwQ", "--out", str(self.out)])
        self.assertEqual(rc, pst.EXIT_USAGE)
        self.assertIn("setup", json.loads(err.splitlines()[0])["error"]["data"]["instructions"])
        self.assertEqual(self.opened, [])

    def test_following_pages_needs_no_youtube_package(self):
        sys.modules["youtube_transcript_api"] = None
        self.pages["https://blog.example/post"] = ("The original: https://uni.example/p\n", "text/markdown")
        self.pages["https://uni.example/p"] = ("# Paper", "text/markdown")
        rc, out, _ = self.run_main(["fetch", "https://blog.example/post", "--out", str(self.out), "--follow", "1"])
        self.assertEqual((rc, json.loads(out)["followed"][0]["exit"]), (0, 0))

    def test_followed_video_without_package_exits_2_and_keeps_the_page(self):
        sys.modules["youtube_transcript_api"] = None
        self.pages["https://blog.example/post"] = ("The original: https://youtu.be/O_zcc6Xl12g\n", "text/markdown")
        rc, out, err = self.run_main(["fetch", "https://blog.example/post", "--out", str(self.out), "--follow", "1"])
        self.assertEqual(rc, pst.EXIT_USAGE)
        self.assertIn("missing Python packages", json.loads(out)["followed"][0]["error"])
        self.assertIn("setup", err)
        self.assertTrue((self.out / "page.md").exists())

    def test_followed_pdf_is_reported_as_an_error(self):
        self.pages["https://blog.example/post"] = ("Original paper: https://uni.example/p.pdf\n", "text/markdown")
        self.pages["https://uni.example/p.pdf"] = (b"%PDF-1.7", "application/pdf")
        rc, out, _ = self.run_main(["fetch", "https://blog.example/post", "--out", str(self.out), "--follow", "1"])
        followed = json.loads(out)["followed"][0]
        self.assertEqual((rc, followed["exit"]), (0, pst.EXIT_USAGE))
        self.assertIn("UnsupportedContent", followed["error"])

    def test_follow_from_a_page_into_a_video(self):
        sys.modules["youtube_transcript_api"] = fake_yta("TranscriptsDisabled")
        self.pages["https://blog.example/post"] = (
            "# Post\n\nA palestra original: https://www.youtube.com/watch?v=O_zcc6Xl12g\n", "text/markdown")
        rc, out, _ = self.run_main(["fetch", "https://blog.example/post", "--out", str(self.out), "--follow", "1"])
        self.assertEqual(rc, 0)
        followed = json.loads(out)["followed"]
        self.assertEqual(followed[0]["url"], "https://www.youtube.com/watch?v=O_zcc6Xl12g")
        self.assertEqual(followed[0]["exit"], pst.EXIT_NO_TRANSCRIPT)
        self.assertTrue((self.out / "primary-1" / "source.json").exists())
        self.assertEqual((self.out / "page.md").read_text().splitlines()[0], "# Post")

    def test_top_level_unsafe_url_exits_2(self):
        self.ips["lan.example"] = "10.1.2.3"
        rc, _, err = self.run_main(["fetch", "http://lan.example/x", "--out", str(self.out)])
        self.assertEqual(rc, pst.EXIT_USAGE)
        self.assertIn("non-public", err)

    def test_out_that_is_a_file_exits_2(self):
        self.out.write_text("mine")
        self.pages["https://blog.example/post"] = ("text", "text/markdown")
        rc, _, err = self.run_main(["fetch", "https://blog.example/post", "--out", str(self.out)])
        self.assertEqual((rc, self.out.read_text()), (pst.EXIT_USAGE, "mine"))
        self.assertIn("cannot write", err)

    def test_failed_page_rerun_keeps_the_saved_page(self):
        argv = ["fetch", "https://blog.example/post", "--out", str(self.out)]
        self.pages["https://blog.example/post"] = ("text", "text/markdown")
        self.assertEqual(self.run_main(argv)[0], 0)
        self.pages.clear()
        self.assertEqual(self.run_main(argv)[0], pst.EXIT_USAGE)
        self.assertEqual((self.out / "page.md").read_text(), "text")
        self.assertTrue((self.out / "source.json").exists())

    def test_user_file_added_after_a_run_stays(self):
        post = "https://blog.example/post"
        self.pages[post] = ("text", "text/markdown")
        pst.fetch(post, self.out, ["en"], 0)
        (self.out / "description.txt").write_text("mine")
        self.pages[post] = ("new", "text/markdown")
        pst.fetch(post, self.out, ["en"], 0)
        self.assertEqual([(self.out / n).read_text() for n in ("page.md", "description.txt")], ["new", "mine"])
        # a video writes description.txt: refused, and the earlier run stays
        sys.modules["youtube_transcript_api"] = fake_yta(captions("x"))
        rc, _, err = self.run_main(["fetch", "https://youtu.be/w8o44Oz8CwQ", "--out", str(self.out)])
        self.assertEqual(rc, pst.EXIT_USAGE)
        self.assertIn("description.txt", json.loads(err.splitlines()[0])["error"]["message"])
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["description.txt", "page.md", "source.json"])
        self.assertEqual([(self.out / n).read_text() for n in ("page.md", "description.txt")], ["new", "mine"])

    def test_user_file_in_a_new_directory_is_not_replaced(self):
        post = "https://blog.example/post"
        self.pages[post] = ("The original: https://uni.example/p\n", "text/markdown")
        self.pages["https://uni.example/p"] = ("# Paper", "text/markdown")
        for name in ("page.md", "source.json"):
            with self.subTest(name):
                out = self.out / name.split(".")[0]
                out.mkdir(parents=True)
                (out / name).write_text("mine")
                rc, _, _ = self.run_main(["fetch", post, "--out", str(out)])
                self.assertEqual((rc, [p.name for p in out.iterdir()]), (pst.EXIT_USAGE, [name]))
                self.assertEqual((out / name).read_text(), "mine")
        mine = self.out / "x" / "primary-1" / "page.md"  # a followed source takes the next free folder
        mine.parent.mkdir(parents=True)
        mine.write_text("mine")
        manifest, _ = pst.fetch(post, self.out / "x", ["en"], 1)
        self.assertEqual((manifest["followed"][0]["dir"], mine.read_text()), ("primary-2", "mine"))

    def test_user_file_in_a_followed_folder_is_reported(self):
        post, paper = "https://blog.example/post", "https://uni.example/p"
        self.pages[post] = (f"The original: {paper}\n", "text/markdown")
        self.pages[paper] = ("# Paper", "text/markdown")
        pst.fetch(post, self.out, ["en"], 1)
        manifest_file = self.out / "primary-1" / "source.json"
        manifest_file.write_text("mine")
        manifest, _ = pst.fetch(post, self.out, ["en"], 1)
        self.assertIn("NotOurFile", manifest["followed"][0]["error"])
        self.assertEqual(manifest_file.read_text(), "mine")

    def test_failed_write_keeps_the_earlier_run(self):
        post, video = "https://blog.example/post", "https://youtu.be/w8o44Oz8CwQ"
        sys.modules["youtube_transcript_api"] = fake_yta(captions("x"))
        real = {"write": pst.write, "replace": pst.os.replace}
        for url in (post, video):
            self.pages[post] = ("old", "text/markdown")
            out = self.out / url[-4:]
            pst.fetch(url, out, ["en"], 0)
            before = {p.name: p.read_bytes() for p in out.iterdir()}
            self.pages[post] = ("new", "text/markdown")
            for step in ("write", "replace"):
                for fail_at in range(1, 2 * len(before) + 1 if step == "replace" else len(before) + 1):
                    calls = []

                    def flaky(a, b):
                        calls.append(a)
                        if len(calls) == fail_at:
                            raise OSError(28, "No space left on device")
                        return real[step](a, b)
                    target = pst if step == "write" else pst.os
                    setattr(target, step, flaky)
                    try:
                        with self.subTest(url=url, step=step, fail_at=fail_at), self.assertRaises(OSError):
                            pst.fetch(url, out, ["en"], 0)
                    finally:
                        setattr(target, step, real[step])
                    self.assertEqual({p.name: p.read_bytes() for p in out.iterdir()}, before)

    def test_one_video_in_two_url_forms_is_followed_once(self):
        sys.modules["youtube_transcript_api"] = fake_yta(captions("x"))
        post = "https://blog.example/post"
        self.pages[post] = ("Talk: https://youtu.be/O_zcc6Xl12g\nTalk: https://www.youtube.com/watch?v=O_zcc6Xl12g\n"
                            "Paper: https://uni.example/p\n", "text/markdown")
        self.pages["https://uni.example/p"] = ("# Paper", "text/markdown")
        manifest, _ = pst.fetch(post, self.out, ["en"], 2)
        self.assertEqual([e["url"] for e in manifest["followed"]],
                         ["https://youtu.be/O_zcc6Xl12g", "https://uni.example/p"])

    def test_setup_failure_exits_2(self):
        saved = pst.subprocess.run

        def fail(*a, **k):
            raise subprocess.CalledProcessError(1, a[0])
        pst.subprocess.run = fail
        try:
            rc, _, err = self.run_main(["setup", str(self.out / "venv")])
        finally:
            pst.subprocess.run = saved
        self.assertEqual(rc, pst.EXIT_USAGE)
        self.assertIn("setup failed", err)


if __name__ == "__main__":
    unittest.main()
