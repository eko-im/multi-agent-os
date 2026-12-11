"""Contract tests for the pulse family (references/pulse-contract.md): fields, floor, genericity."""
import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CONTRACT = ROOT / "skills/proactive-hour/references/pulse-contract.md"
PULSES = {
    "project-push-pulse": ROOT / "skills/project-push-pulse/SKILL.md",
    "prosperity-pulse": ROOT / "skills/prosperity-pulse/SKILL.md",
    "self-evolution-pulse": ROOT / "skills/virtuous-spiral/references/self-evolution-pulse.md",
    "cure-research-pulse": ROOT / "skills/virtuous-spiral/references/cure-research-pulse.md",
}
DISPLAY = {"project-push-pulse": "A Hora da Entrega", "prosperity-pulse": "A Hora da Prosperidade",
           "self-evolution-pulse": "A Hora da Autoevolução",
           "cure-research-pulse": "A Hora da Cura"}
FIELDS = ("owner", "reviewers", "trigger", "safety_net_clock", "state_file", "cost_budget")
CONTRACT_WORDS = (r"\bdor\b|\*\*DoR\*\*", r"\bdod\b|\*\*DoD\*\*", r"deliverable", r"motivation", r"intention")
# Public repository: no client, company, account, private repo or own-agent names, message ids,
# e-mails or tax ids. The list of private terms is never stored in this repository, in clear or as
# an unsalted hash: it lives only in an operator file outside the repository, pointed to by
# PULSE_PRIVATE_TERMS_FILE (one term per line). Without that file the term scan is skipped and says
# so; the generic patterns (message ids, e-mails, tax ids) always run.
GENERIC = re.compile(r"\bt\d{2,4}u\b|@[a-z0-9-]+\.[a-z]{2,}|\b\d{11}\b|\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b",
                     re.IGNORECASE)
# Synthetic terms used only by the tests of the scan itself (not real names).
SYNTHETIC_TERMS = ("zzsynthetic-alpha", "qqsyntheticbeta")


def _private_terms() -> list | None:
    path = os.environ.get("PULSE_PRIVATE_TERMS_FILE")
    if not path or not Path(path).is_file():
        return None
    return [t.strip().lower() for t in Path(path).read_text(encoding="utf-8").splitlines()
            if t.strip() and not t.strip().startswith("#")]


def private_hits(text: str, terms: list | None = None) -> list:
    terms = _private_terms() if terms is None else terms
    low = text.lower()
    found = sorted({t for t in (terms or []) if re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", low)})
    return found + GENERIC.findall(text)

class PulseContract(unittest.TestCase):
    def test_p01_every_pulse_declares_the_closed_fields(self):
        for name, path in PULSES.items():
            text = path.read_text(encoding="utf-8")
            for field in FIELDS:
                self.assertIn(f"`{field}`", text, f"{name}: {field}")
            for word in CONTRACT_WORDS:
                self.assertRegex(text, re.compile(word, re.IGNORECASE), f"{name}: {word}")

    def test_p02_display_titles_and_no_soul_names(self):
        for name, path in PULSES.items():
            text = path.read_text(encoding="utf-8")
            self.assertIn(DISPLAY[name], text)
            self.assertNotIn("soul", text.lower())

    def test_p03_event_first_and_clock_only_as_safety_net(self):
        for name, path in PULSES.items():
            text = path.read_text(encoding="utf-8").lower()
            self.assertRegex(text, r"`trigger` \| \*\*(events?|signals|event \"delivery completed\")")
            self.assertIn("60 min, only for missed", text, name)
            self.assertIn("60 → 120 → 240", text, name)

    def test_p04_suffix_is_not_derived_from_pulse(self):
        for name, path in [*PULSES.items(), ("contract", CONTRACT)]:
            text = path.read_text(encoding="utf-8")
            self.assertIn("compõe pulse", text, name)
            self.assertRegex(text, r"not\*?\*?\s+derived from the `pulse`", name)

    def test_p05_contract_carries_bands_backoff_full_and_floor(self):
        text = CONTRACT.read_text(encoding="utf-8")
        for needle in ("≥ 60 %", "≥ 80 %", "≥ 95 %", "ceiling 4 h", "at most once per 24 h",
                       "at most 1 subagent", "**not quota**", "≤ 2 %", "≤ 10 %", "## Floor",
                       "a declaration is not an authorization"):
            self.assertIn(needle, text)
        template = text.split("## Prompt template", 1)[1]
        for needle in ("{{instance_id}}", "target repository's identification key", "`Pulse-Instance:`",
                       "opaque", "`sha256[:12]` of harness + host + `{{pulse}}`", "one id per installation"):
            self.assertIn(needle, template, needle)
        self.assertIn("slug of the installation (the `slug` of its overlay), not the name of the skill", template)
        # The exact string, so two implementations give one id for one installation.
        self.assertIn('`sha256(f"{harness}+{host}+{slug}".encode()).hexdigest()[:12]`', template)
        self.assertIn("short hostname (up to the first `.`) in lower case", template)
        example = re.search(r"Example: `([^`]+)` -> `([0-9a-f]{12})`", template)
        self.assertIsNotNone(example)
        self.assertEqual(__import__("hashlib").sha256(example[1].encode()).hexdigest()[:12], example[2])
        prompt = template.split("```text", 1)[1].split("```", 1)[0]
        for line in ('Never claim an action you did not take; without a tracker, write "not sent: no tracker".',
                     "End without [OPTIONS:] and without a question: nobody reads this session live.",
                     "Never approve or merge a pull request this pulse opened, with any account."):
            self.assertIn(line, prompt, line)
        formula = template.split("`sha256[:12]` of", 1)[1].split(",", 1)[0]
        for unstable in ("session", "script"):  # each ACT opens a new session; each upgrade moves the script SHA
            self.assertNotIn(unstable, formula, unstable)

    def test_p06_prosperity_stops_at_the_last_reversible_step(self):
        text = PULSES["prosperity-pulse"].read_text(encoding="utf-8")
        self.assertIn("Stop at the last reversible step", text)
        self.assertIn("**ready package**", text)
        for verb in ("charge", "contract", "announce", "publish"):
            self.assertIn(verb, text)
        self.assertRegex(text, r"\"Product live\", \"first revenue\" or \"paid validation\" are \*\*not\*\*")

    def test_p07_public_texts_carry_no_private_names(self):
        terms = _private_terms()
        for path in [*PULSES.values(), CONTRACT, Path(__file__)]:
            hits = private_hits(path.read_text(encoding="utf-8"), terms or [])
            self.assertEqual(hits, [], f"{path.name}: {len(hits)} hit(s)")
        if terms is None:
            self.skipTest("PULSE_PRIVATE_TERMS_FILE not set: private-term scan skipped (generic patterns ran)")

    def test_p08_the_scan_catches_synthetic_terms(self):
        terms = list(SYNTHETIC_TERMS)
        self.assertEqual(private_hits("owner: qqsyntheticbeta", terms), ["qqsyntheticbeta"])
        self.assertEqual(private_hits("see zzsynthetic-alpha here", terms), ["zzsynthetic-alpha"])
        self.assertTrue(private_hits("see t" + "123u", []))
        self.assertEqual(private_hits("a generic owner and reviewers", terms), [])

    def test_p09_cure_research_pulse_keeps_its_research_floor(self):
        text = PULSES["cure-research-pulse"].read_text(encoding="utf-8")
        for needle in ("Research and synthesis only; never medical advice", "no PII",
                       "evidence grade explicit", "Outputs are drafts", "No spend and no external send",
                       "Harm containment", '"in silico hypothesis, not validated"', "`--max-p0-per-day`",
                       "mode of `virtuous-spiral`", "Never the state file or its directory",
                       "`cure-research-draft.md`", "No pathogen enhancement", "transmissibility",
                       "no synthesis or production protocol", "First week",
                       "No design or optimization of harm", "gain of function", "synthesis route",
                       "already approved drug", "dual-use finding", "do not store the detail"):
            self.assertIn(needle, text, needle)

if __name__ == "__main__":
    unittest.main()
