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
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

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
        self.assertEqual(links[0]["context"], "see  and https://a.example/x/full for the paper")
        self.assertEqual(links[1]["context"], "see https://a.example/x and  for the paper")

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
                         ("mapped.example", "::ffff:10.0.0.1"), ("mcast.example", "ff02::1")):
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

    def test_transcript_page_confirmed_by_its_only_video(self):
        url = "https://talks.example.org/my-talk"
        pst.youtube_metadata = lambda u: {"description": f"transcript: {url}\n"}
        embed = '<iframe src="https://www.youtube.com/embed/{}"></iframe>'
        self.pages[url] = (embed.format("w8o44Oz8CwQ") + "<p>words</p>", "text/html")
        self.assertEqual(self.video("RequestBlocked")[1], 0)
        self.pages[url] = (embed.format("w8o44Oz8CwQ") + embed.format("O_zcc6Xl12g") + "<p>w</p>", "text/html")
        self.assertEqual(self.video("RequestBlocked")[1], pst.EXIT_BLOCKED)

    def test_rerun_leaves_no_stale_transcript(self):
        pst.youtube_metadata = lambda url: {"description": f"transcript: {OWN_TRANSCRIPT}\n"}
        self.pages[OWN_TRANSCRIPT] = ("old", "text/markdown")
        self.assertEqual(self.video("RequestBlocked")[1], 0)
        (self.out / "notes.md").write_text("mine")
        del self.pages[OWN_TRANSCRIPT]
        self.assertEqual(self.video("RequestBlocked")[1], pst.EXIT_BLOCKED)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["description.txt", "notes.md", "source.json"])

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
        self.pages[url] = ("t", "text/markdown")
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
