"""Behavioral tests for owner-style-drafter scripts, run through the CLI like an agent would.

stdlib unittest only, so `python3 -m unittest discover skills/owner-style-drafter/tests` works
without installing anything (pytest also collects these).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POLICY = ROOT / "scripts" / "disclosure_policy.py"
REDACT = ROOT / "scripts" / "redact.py"
DEFAULT_CONFIG = ROOT / "templates" / "config.default.yaml"

PERMISSIVE = """\
version: 1
defaults:
  mode: draft
  disclosure: {disclosure}
  kill_switch: false
modes:
  max: autonomous
  autonomous_categories: [family, friends, partner-spouse, groups, clients-pf, clients-pj, professional, unknown-first-contact]
  autonomous_channels: [gmail, whatsapp_personal, whatsapp_business, telegram_bot_api]
flags:
  br_pl2338_enacted: false
  ca_ab410_enacted: false
"""


def policy(*args: str, config: str | None = None, optout: str | None = None):
    cmd = [sys.executable, str(POLICY), *args]
    if config:
        cmd += ["--config", config]
    if optout:
        cmd += ["--optout", optout]
    env = {k: v for k, v in os.environ.items() if k != "OWNER_STYLE_DRAFTER_KILL"}
    p = subprocess.run(cmd, capture_output=True, text=True, check=False, env=env)
    out = json.loads(p.stdout) if p.stdout.strip() else None
    return p.returncode, out, p.stderr


def redact(text: str) -> str:
    p = subprocess.run([sys.executable, str(REDACT)], input=text, capture_output=True,
                       text=True, check=True)
    return p.stdout


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def cfg(self, disclosure: bool = True) -> str:
        path = os.path.join(self.tmp.name, f"config-{disclosure}.yaml")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(PERMISSIVE.format(disclosure=str(disclosure).lower()))
        return path

    def test_partner_autonomous_with_disclosure_off_is_blocked(self):
        rc, out, _ = policy("--category", "partner-spouse", "--channel", "gmail",
                            "--jurisdiction", "BR", "--mode", "autonomous",
                            config=self.cfg(disclosure=False))
        self.assertEqual(rc, 2)
        self.assertNotEqual(out["allowed_mode"], "autonomous")
        self.assertEqual(out["disclosure_level"], "blocked")

    def test_partner_autonomous_with_disclosure_on_is_allowed_with_disclosure(self):
        rc, out, _ = policy("--category", "partner-spouse", "--channel", "gmail",
                            "--jurisdiction", "BR", "--mode", "autonomous",
                            config=self.cfg(disclosure=True))
        self.assertEqual(rc, 0)
        self.assertEqual(out["allowed_mode"], "autonomous")
        self.assertIn("first_message", out["text_keys"])

    def test_group_is_always_draft(self):
        rc, out, _ = policy("--category", "groups", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "autonomous", config=self.cfg())
        self.assertEqual(rc, 2)
        self.assertEqual(out["allowed_mode"], "draft")
        self.assertIn("category_draft_only:groups", out["blocks"])

    def test_minor_topic_never_autonomous(self):
        rc, out, _ = policy("--category", "family", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "autonomous", "--topics", "minors",
                            config=self.cfg())
        self.assertEqual(rc, 2)
        self.assertNotEqual(out["allowed_mode"], "autonomous")
        self.assertEqual(out["disclosure_level"], "blocked")
        self.assertIn("sensitive_topic:minors", out["blocks"])

    def test_health_topic_never_autonomous(self):
        rc, out, _ = policy("--category", "clients-pj", "--channel", "gmail", "--jurisdiction",
                            "EU", "--mode", "autonomous", "--topics", "health",
                            config=self.cfg())
        self.assertEqual(rc, 2)
        self.assertIn("sensitive_topic:health", out["blocks"])
        self.assertNotEqual(out["allowed_mode"], "autonomous")

    def test_unknown_jurisdiction_uses_strictest_of_br_and_eu(self):
        # professional: BR=required_policy, EU=required_legal -> strictest is required_legal
        rc, out, _ = policy("--category", "professional", "--channel", "gmail",
                            "--jurisdiction", "unknown", "--mode", "autonomous",
                            config=self.cfg())
        self.assertEqual(rc, 0)
        self.assertEqual(out["disclosure_level"], "required_legal")
        _, br, _ = policy("--category", "professional", "--channel", "gmail",
                          "--jurisdiction", "BR", "--mode", "autonomous", config=self.cfg())
        self.assertEqual(br["disclosure_level"], "required_policy")

    def test_telegram_user_api_style_source_blocked(self):
        rc, out, _ = policy("--category", "friends", "--channel", "telegram_user_api",
                            "--purpose", "style_source")
        self.assertEqual(rc, 2)
        self.assertEqual(out["allowed_mode"], "blocked")
        self.assertIn("style_source_blocked:telegram_user_api", out["blocks"])

    def test_gmail_style_source_allowed(self):
        rc, out, _ = policy("--category", "friends", "--channel", "gmail",
                            "--purpose", "style_source")
        self.assertEqual(rc, 0)
        self.assertEqual(out["style_source"], "owner_outgoing_only")

    def test_whatsapp_personal_autonomous_blocked(self):
        rc, out, _ = policy("--category", "friends", "--channel", "whatsapp_personal",
                            "--jurisdiction", "BR", "--mode", "autonomous", config=self.cfg())
        self.assertEqual(rc, 2)
        self.assertEqual(out["allowed_mode"], "draft")
        self.assertIn("channel_ceiling:whatsapp_personal", out["blocks"])

    def test_opted_out_contact_gets_no_auto(self):
        optout = os.path.join(self.tmp.name, "optout.jsonl")
        with open(optout, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"contact_id": "c-123", "ai_disabled": True}) + "\n")
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "assisted_send", "--contact-id", "c-123",
                            config=self.cfg(), optout=optout)
        self.assertEqual(rc, 2)
        self.assertEqual(out["allowed_mode"], "draft")
        self.assertIn("opt_out", out["blocks"])
        # a different contact is unaffected
        rc2, out2, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                              "BR", "--mode", "assisted_send", "--contact-id", "c-999",
                              config=self.cfg(), optout=optout)
        self.assertEqual((rc2, out2["allowed_mode"]), (0, "assisted_send"))

    def test_owner_reenable_after_optout(self):
        optout = os.path.join(self.tmp.name, "optout.jsonl")
        with open(optout, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"contact_id": "c-1", "ai_disabled": True}) + "\n")
            fh.write(json.dumps({"contact_id": "c-1", "ai_disabled": False}) + "\n")
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "assisted_send", "--contact-id", "c-1",
                            config=self.cfg(), optout=optout)
        self.assertEqual((rc, out["allowed_mode"]), (0, "assisted_send"))

    def test_clients_pf_br_autonomous_gmail_requires_policy_disclosure(self):
        rc, out, _ = policy("--category", "clients-pf", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "autonomous", config=self.cfg())
        self.assertEqual(rc, 0)
        self.assertEqual(out["allowed_mode"], "autonomous")
        self.assertEqual(out["disclosure_level"], "required_policy")
        self.assertIn("commitment_notice", out["text_keys"])

    def test_clients_pf_autonomous_needs_disclosure_on(self):
        rc, out, _ = policy("--category", "clients-pf", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "autonomous", config=self.cfg(disclosure=False))
        self.assertEqual(rc, 2)
        self.assertIn("disclosure_off", out["blocks"])

    def test_commitment_topic_needs_owner(self):
        rc, out, _ = policy("--category", "clients-pj", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "autonomous", "--topics", "price",
                            config=self.cfg())
        self.assertEqual(rc, 2)
        self.assertIn("commitment_requires_hitl:price", out["blocks"])

    def test_missing_config_is_draft_only(self):
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "assisted_send",
                            config=os.path.join(self.tmp.name, "absent.yaml"))
        self.assertEqual(rc, 2)
        self.assertEqual(out["allowed_mode"], "draft")

    def test_shipped_default_config_parses_and_is_draft_only(self):
        rc, out, err = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                              "BR", "--mode", "autonomous", config=str(DEFAULT_CONFIG))
        self.assertEqual(rc, 2, err)
        self.assertEqual(out["allowed_mode"], "draft")

    def test_draft_is_always_ok_for_normal_contact(self):
        rc, out, _ = policy("--category", "friends", "--channel", "whatsapp_personal",
                            "--mode", "draft")
        self.assertEqual((rc, out["allowed_mode"]), (0, "draft"))
        self.assertTrue(out["truthful_when_asked"])

    def test_malformed_input_exit_1_with_json_error(self):
        for args in (["--category", "boss", "--channel", "gmail"],
                     ["--category", "friends", "--channel", "fax"],
                     ["--category", "friends", "--channel", "gmail", "--mode", "yolo"],
                     ["--category", "friends", "--channel", "gmail", "--topics", "weather"],
                     ["--channel", "gmail"]):
            with self.subTest(args=args):
                rc, out, err = policy(*args)
                self.assertEqual(rc, 1)
                self.assertIsNone(out)
                self.assertIn("error", json.loads(err.strip().splitlines()[-1]))

    def test_malformed_config_exit_1(self):
        bad = os.path.join(self.tmp.name, "bad.yaml")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("modes:\n  max: {nested: flow}\n")
        rc, _, err = policy("--category", "friends", "--channel", "gmail", config=bad)
        self.assertEqual(rc, 1)
        self.assertEqual(json.loads(err)["error"], "bad_input")


class RedactTests(unittest.TestCase):
    def test_strips_gt_quotes(self):
        out = redact("Fechado, até amanhã!\n> você vem mesmo?\n> beijo\n")
        self.assertIn("Fechado", out)
        self.assertNotIn("você vem", out)

    def test_strips_pt_and_en_reply_headers(self):
        pt = redact("Pode ser às 10h.\n\nEm 3 de mar. de 2026, Fulano <x@y.com> escreveu:\nTexto dele")
        self.assertEqual(pt.strip(), "Pode ser às 10h.")
        en = redact("Works for me.\nOn Tue, Mar 3, 2026 at 9:00 AM Someone wrote:\nTheir text")
        self.assertEqual(en.strip(), "Works for me.")

    def test_strips_forwarded_blocks(self):
        for header in ("---------- Forwarded message ---------", "Mensagem encaminhada"):
            with self.subTest(header=header):
                out = redact(f"Olha isso\n{header}\nDe: alguém\ncorpo de terceiro")
                self.assertEqual(out.strip(), "Olha isso")

    def test_redacts_each_pii_kind(self):
        text = ("mail: someone.name+tag@example.com.br\n"
                "site: https://example.com/reset?token=abc123\n"
                "cpf: 123.456.789-09\n"
                "cnpj: 12.345.678/0001-95\n"
                "tel: +44 20 7946 0958\n")
        out = redact(text)
        for token in ("{email}", "{url}", "{cpf}", "{cnpj}", "{phone}"):
            self.assertIn(token, out)
        for leaked in ("example.com", "abc123", "789-09", "0001-95", "7946"):
            self.assertNotIn(leaked, out)

    def test_plain_text_untouched(self):
        text = "Bom dia! Te ligo às 15h, ok? 😊"
        self.assertEqual(redact(text).strip(), text)


if __name__ == "__main__":
    unittest.main()
