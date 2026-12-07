"""Contract tests for the pulse family (references/pulse-contract.md): fields, floor, genericity."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CONTRACT = ROOT / "skills/proactive-hour/references/pulse-contract.md"
PULSES = {
    "project-push-pulse": ROOT / "skills/project-push-pulse/SKILL.md",
    "prosperity-pulse": ROOT / "skills/prosperity-pulse/SKILL.md",
    "self-evolution-pulse": ROOT / "skills/virtuous-spiral/references/self-evolution-pulse.md",
}
DISPLAY = {"project-push-pulse": "A Hora da Entrega", "prosperity-pulse": "A Hora da Prosperidade",
           "self-evolution-pulse": "A Hora da Autoevolução"}
FIELDS = ("owner", "reviewers", "trigger", "safety_net_clock", "state_file", "cost_budget")
CONTRACT_WORDS = (r"\bdor\b|\*\*DoR\*\*", r"\bdod\b|\*\*DoD\*\*", r"deliverable", r"motivation", r"intention")
# Public repository: no client, company, account, private repo, own-agent names or message ids.
FORBIDDEN = re.compile(r"\b(iketrans|vek|vek-list|vector|finn|cleo|vera|forge|demerzel|emilson|"
                       r"penny|oscar|alfred|anima|t\d{2,4}u)\b|@[a-z0-9-]+\.[a-z]{2,}|\b\d{11}\b|"
                       r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b", re.IGNORECASE)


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

    def test_p06_prosperity_stops_at_the_last_reversible_step(self):
        text = PULSES["prosperity-pulse"].read_text(encoding="utf-8")
        self.assertIn("Stop at the last reversible step", text)
        self.assertIn("**ready package**", text)
        for verb in ("charge", "contract", "announce", "publish"):
            self.assertIn(verb, text)
        self.assertRegex(text, r"\"Product live\", \"first revenue\" or \"paid validation\" are \*\*not\*\*")

    def test_p07_public_texts_carry_no_private_names(self):
        for path in [*PULSES.values(), CONTRACT, Path(__file__)]:
            text = path.read_text(encoding="utf-8")
            if path == Path(__file__):
                text = text.split("FORBIDDEN = ", 1)[0]
            hits = FORBIDDEN.findall(text)
            self.assertEqual(hits, [], f"{path.name}: {hits}")


if __name__ == "__main__":
    unittest.main()
