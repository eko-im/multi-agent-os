"""primary-source-trace scenarios (stdlib unittest; no network: YouTube and HTTP are stubbed).

Run: python3 -I -m unittest discover -s skills/primary-source-trace/tests -v
"""
import io
import json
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


def fake_yta(result):
    """A stand-in youtube_transcript_api module whose list() returns or raises `result`."""
    mod = types.ModuleType("youtube_transcript_api")
    for name in ("CouldNotRetrieveTranscript",):
        setattr(mod, name, type(name, (Exception,), {}))
    base = mod.CouldNotRetrieveTranscript
    for name in ("RequestBlocked", "IpBlocked", "PoTokenRequired", "TranscriptsDisabled", "NoTranscriptFound"):
        setattr(mod, name, type(name, (base,), {}))

    class Api:
        def list(self, vid):
            if isinstance(result, str):
                raise getattr(mod, result)(vid)
            return result

    mod.YouTubeTranscriptApi = Api
    return mod


class Units(unittest.TestCase):
    def test_video_id_forms(self):
        for url in ("https://youtube.com/watch?v=w8o44Oz8CwQ", "https://youtu.be/w8o44Oz8CwQ?t=3",
                    "https://www.youtube.com/shorts/w8o44Oz8CwQ", "w8o44Oz8CwQ",
                    "https://m.youtube.com/watch?feature=x&v=w8o44Oz8CwQ"):
            self.assertEqual(pst.video_id(url), "w8o44Oz8CwQ", url)
        self.assertIsNone(pst.video_id("https://example.com/watch?v=w8o44Oz8CwQ"))
        self.assertIsNone(pst.video_id("https://youtube.com/watch?v=short"))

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

    def test_self_link_is_not_a_candidate(self):
        links = pst.extract_links("talk: https://youtu.be/w8o44Oz8CwQ", "w8o44Oz8CwQ")
        self.assertEqual(links[0]["kind"], "self")
        self.assertEqual(pst.rank_candidates(links), [])

    def test_timestamps(self):
        self.assertEqual(pst.ts(65.9), "01:05")
        self.assertEqual(pst.ts(3725), "1:02:05")


class Fetch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "out"
        self._saved = (pst.youtube_metadata, pst.fetch_page, sys.modules.get("youtube_transcript_api"))
        pst.youtube_metadata = lambda url: {"title": "T", "channel": "C", "description": DESC,
                                            "metadata_method": "stub"}

    def tearDown(self):
        pst.youtube_metadata, pst.fetch_page, mod = self._saved
        if mod is None:
            sys.modules.pop("youtube_transcript_api", None)
        else:
            sys.modules["youtube_transcript_api"] = mod
        self.tmp.cleanup()

    def run_fetch(self, yta_result, page=None):
        sys.modules["youtube_transcript_api"] = fake_yta(yta_result)
        if page is None:
            def no_page(url):
                raise OSError("unreachable")
            pst.fetch_page = no_page
        else:
            pst.fetch_page = lambda url: page
        err = io.StringIO()
        with redirect_stderr(err):
            manifest, rc = pst.fetch("https://youtu.be/w8o44Oz8CwQ", self.out, ["pt", "en"], 0)
        return manifest, rc, err.getvalue()

    def test_blocked_without_official_page_exits_3(self):
        manifest, rc, err = self.run_fetch("RequestBlocked")
        self.assertEqual(rc, pst.EXIT_BLOCKED)
        self.assertEqual(manifest["transcript"]["status"], "blocked")
        self.assertIn("blocking this IP", err)
        self.assertFalse((self.out / "transcript.txt").exists())
        self.assertTrue((self.out / "source.json").exists())

    def test_blocked_uses_official_transcript_page(self):
        page = {"url": "https://talks.example.org/t/O_zcc6Xl12g.md", "method": "markdown-alternate",
                "text": "# Talk\n\nfull transcript", "links": []}
        manifest, rc, err = self.run_fetch("IpBlocked", page)
        self.assertEqual(rc, 0)
        self.assertEqual(manifest["transcript"]["status"], "blocked-fallback-used")
        self.assertEqual((self.out / "transcript.official.md").read_text(), page["text"])
        self.assertIn("official transcript page", err)

    def test_disabled_without_page_exits_4(self):
        _, rc, _ = self.run_fetch("TranscriptsDisabled")
        self.assertEqual(rc, pst.EXIT_NO_TRANSCRIPT)

    def test_transcript_written_with_timestamps(self):
        snip = types.SimpleNamespace
        fetched = snip(snippets=[snip(start=0.1, duration=2.0, text="olá"), snip(start=62, duration=1, text="fim")])
        tr = snip(language_code="pt", is_generated=False, fetch=lambda: fetched)

        class TList(list):
            def find_manually_created_transcript(self, langs):
                return tr

            def find_generated_transcript(self, langs):
                raise AssertionError("manual captions must win")

        manifest, rc, _ = self.run_fetch(TList([tr]))
        self.assertEqual(rc, 0)
        self.assertEqual((self.out / "transcript.txt").read_text(), "[00:00] olá\n[01:02] fim\n")
        self.assertEqual(manifest["transcript"]["segments"], 2)
        saved = json.loads((self.out / "source.json").read_text())
        self.assertEqual(saved["candidates"][0]["url"], "https://www.youtube.com/watch?v=O_zcc6Xl12g")


class Cli(unittest.TestCase):
    def test_bad_url_is_usage_error(self):
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as cm:
            pst.main(["fetch", "not a url", "--out", tempfile.gettempdir()])
        self.assertEqual(cm.exception.code, pst.EXIT_USAGE)
        self.assertEqual(json.loads(err.getvalue().splitlines()[0])["error"]["code"], pst.EXIT_USAGE)


if __name__ == "__main__":
    unittest.main()
