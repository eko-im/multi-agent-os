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
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POLICY = ROOT / "scripts" / "disclosure_policy.py"
REDACT = ROOT / "scripts" / "redact.py"
AUTHORSHIP = ROOT / "scripts" / "authorship.py"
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


_SHARED = tempfile.mkdtemp(prefix="osd-test-")
EMPTY_OPTOUT = os.path.join(_SHARED, "optout.jsonl")
open(EMPTY_OPTOUT, "w", encoding="utf-8").close()  # what `setup` creates
EMPTY_INBOUND = os.path.join(_SHARED, "inbound-empty.txt")
open(EMPTY_INBOUND, "w", encoding="utf-8").close()  # an empty new message: no trigger


def policy(*args: str, config: str | None = None, optout: str | None = None,
           checked: bool = True):
    """Run the CLI. `checked` supplies a contact id, setup's empty opt-out file and an empty
    inbound message, the normal case; pass checked=False to probe the unverifiable paths."""
    cmd = [sys.executable, str(POLICY), *args]
    if config:
        cmd += ["--config", config]
    if optout:
        cmd += ["--optout", optout]
    elif checked:
        cmd += ["--optout", EMPTY_OPTOUT]
    if checked and "--contact-id" not in args:
        cmd += ["--contact-id", "c-test"]
    if checked and "--inbound-file" not in args:
        cmd += ["--inbound-file", EMPTY_INBOUND]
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

    def consent_cfg(self, extra: str = "") -> str:
        path = os.path.join(self.tmp.name, "consent.yaml")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(PERMISSIVE.format(disclosure="false")
                     + "consent:\n  style_learning: true\n" + extra)
        return path

    def test_gmail_style_source_allowed(self):
        rc, out, _ = policy("--category", "friends", "--channel", "gmail",
                            "--purpose", "style_source", config=self.consent_cfg())
        self.assertEqual(rc, 0)
        self.assertEqual(out["style_source"], "owner_outgoing_only")

    # ---- bot finding 4: consent gate for style learning ------------------------------------
    def test_style_source_without_consent_is_blocked(self):
        for cfg in (None, self.cfg()):
            with self.subTest(cfg=cfg):
                rc, out, _ = policy("--category", "friends", "--channel", "gmail",
                                    "--purpose", "style_source", config=cfg)
                self.assertEqual((rc, out["allowed_mode"]), (2, "blocked"))
                self.assertIn("consent_missing", out["blocks"])

    def test_quoted_consent_is_bad_input(self):
        path = os.path.join(self.tmp.name, "qc.yaml")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write('consent:\n  style_learning: "true"\n')
        rc, _, err = policy("--category", "friends", "--channel", "gmail",
                            "--purpose", "style_source", config=path)
        self.assertEqual(rc, 1)
        self.assertEqual(json.loads(err)["error"], "bad_input")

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

    # ---- review finding 1: typed booleans and lists ----------------------------------------
    def write(self, name: str, text: str) -> str:
        path = os.path.join(self.tmp.name, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def test_quoted_false_disclosure_is_rejected_not_true(self):
        for quoted in ('"false"', "'no'", '"off"'):
            with self.subTest(quoted=quoted):
                cfg = self.write("q.yaml", PERMISSIVE.replace("disclosure: {disclosure}",
                                                               f"disclosure: {quoted}"))
                rc, out, err = policy("--category", "partner-spouse", "--channel", "gmail",
                                      "--jurisdiction", "BR", "--mode", "autonomous",
                                      config=cfg)
                self.assertEqual(rc, 1)
                self.assertIsNone(out)
                self.assertEqual(json.loads(err)["error"], "bad_input")

    def test_string_opt_in_list_is_rejected(self):
        cfg = self.write("s.yaml", PERMISSIVE.format(disclosure="true").replace(
            "autonomous_categories: [family, friends, partner-spouse, groups, clients-pf, "
            "clients-pj, professional, unknown-first-contact]",
            'autonomous_categories: "partner-spouse-and-friends"'))
        rc, _, err = policy("--category", "friends", "--channel", "gmail", "--mode",
                            "autonomous", config=cfg)
        self.assertEqual(rc, 1)
        self.assertIn("list", json.loads(err)["message"])

    def test_quoted_flag_is_rejected(self):
        cfg = self.write("f.yaml", PERMISSIVE.format(disclosure="true").replace(
            "br_pl2338_enacted: false", 'br_pl2338_enacted: "yes"'))
        rc, _, _ = policy("--category", "friends", "--channel", "gmail", config=cfg)
        self.assertEqual(rc, 1)

    # ---- review finding 2: per-category autonomous channels (legal §7.2) -------------------
    def test_partner_on_telegram_bot_capped_at_assisted(self):
        rc, out, _ = policy("--category", "partner-spouse", "--channel", "telegram_bot_api",
                            "--jurisdiction", "BR", "--mode", "autonomous",
                            config=self.cfg(disclosure=True))
        self.assertEqual(rc, 2)
        self.assertEqual(out["allowed_mode"], "assisted_send")
        self.assertIn("category_channel:partner-spouse:telegram_bot_api", out["blocks"])

    def test_family_on_whatsapp_business_capped_at_assisted(self):
        rc, out, _ = policy("--category", "family", "--channel", "whatsapp_business",
                            "--jurisdiction", "BR", "--mode", "autonomous", config=self.cfg())
        self.assertEqual((rc, out["allowed_mode"]), (2, "assisted_send"))

    def test_client_on_whatsapp_business_may_go_autonomous(self):
        rc, out, _ = policy("--category", "clients-pj", "--channel", "whatsapp_business",
                            "--jurisdiction", "BR", "--mode", "autonomous", config=self.cfg())
        self.assertEqual((rc, out["allowed_mode"]), (0, "autonomous"))

    # ---- review finding 3: style sources that need approval --------------------------------
    def test_slack_style_source_needs_recorded_approval(self):
        rc, out, _ = policy("--category", "professional", "--channel", "slack_user",
                            "--purpose", "style_source")
        self.assertEqual(rc, 2)
        self.assertIn("style_source_needs_approval:slack_user", out["blocks"])
        cfg = self.consent_cfg("style:\n  approved_sources: [slack_user]\n")
        rc2, out2, _ = policy("--category", "professional", "--channel", "slack_user",
                              "--purpose", "style_source", config=cfg)
        self.assertEqual((rc2, out2["allowed_mode"]), (0, "learn"))

    def test_manual_export_sources_need_approval(self):
        for ch in ("whatsapp_personal", "discord_user"):
            with self.subTest(channel=ch):
                rc, out, _ = policy("--category", "friends", "--channel", ch,
                                    "--purpose", "style_source")
                self.assertEqual(rc, 2)
                self.assertIn(f"style_source_needs_approval:{ch}", out["blocks"])

    # ---- review finding 4: opt-out fails closed --------------------------------------------
    def test_optout_without_contact_id_fails_closed(self):
        optout = self.write("o.jsonl", json.dumps({"contact_id": "c-1",
                                                   "ai_disabled": True}) + "\n")
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "autonomous", config=self.cfg(), optout=optout,
                            checked=False)
        self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
        self.assertIn("optout_unverifiable", out["blocks"])

    def test_missing_optout_file_fails_closed(self):
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "autonomous", "--contact-id", "c-1",
                            config=self.cfg(),
                            optout=os.path.join(self.tmp.name, "typo.jsonl"), checked=False)
        self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
        self.assertIn("optout_unverifiable", out["blocks"])

    def test_draft_needs_no_optout(self):
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--mode", "draft",
                            checked=False)
        self.assertEqual((rc, out["allowed_mode"]), (0, "draft"))

    # ---- review finding 5: OS and decoding errors are JSON bad_input -----------------------
    def test_unreadable_config_or_optout_is_json_error(self):
        not_utf8 = os.path.join(self.tmp.name, "latin1.yaml")
        with open(not_utf8, "wb") as fh:
            fh.write(b"version: 1\nowner:\n  name: \xe9\xff\n")
        cases = [{"config": self.tmp.name}, {"config": not_utf8},
                 {"config": self.cfg(), "optout": self.tmp.name}]
        for kw in cases:
            with self.subTest(kw=kw):
                rc, out, err = policy("--category", "friends", "--channel", "gmail",
                                      "--mode", "assisted_send", **kw)
                self.assertEqual(rc, 1)
                self.assertIsNone(out)
                self.assertEqual(json.loads(err)["error"], "bad_input")
                self.assertNotIn("Traceback", err)

    # ---- bot finding 1: opt-out trigger in the inbound thread wins -------------------------
    def inbound(self, text: str) -> str:
        path = os.path.join(self.tmp.name, "inbound.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def test_inbound_optout_trigger_caps_to_draft_and_asks_to_record(self):
        for text in ("ok\nHUMANO", "please, stop   ai now",
                     "Sem robo, por favor", "fala você!"):
            with self.subTest(text=text):
                rc, out, _ = policy("--category", "friends", "--channel", "gmail",
                                    "--jurisdiction", "BR", "--mode", "autonomous",
                                    "--inbound-file", self.inbound(text), config=self.cfg())
                self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
                self.assertIn("optout_trigger_in_thread", out["blocks"])
                self.assertTrue(out["record_optout"])
                self.assertIn("optout_ack", out["text_keys"])

    def test_inbound_without_trigger_is_not_an_optout(self):
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "assisted_send",
                            "--inbound-file", self.inbound("humanidade e humanos, bom dia"),
                            config=self.cfg())
        self.assertEqual((rc, out["allowed_mode"]), (0, "assisted_send"))
        self.assertFalse(out["record_optout"])

    def test_config_triggers_add_to_defaults(self):
        cfg = self.write("t.yaml", PERMISSIVE.format(disclosure="true")
                         + "opt_out:\n  triggers: [PESSOA REAL]\n")
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--mode",
                            "assisted_send", "--inbound-file",
                            self.inbound("pessoa real, por favor"), config=cfg)
        self.assertEqual(rc, 2)
        self.assertIn("optout_trigger_in_thread", out["blocks"])

    # ---- delta finding 2: config can never remove the built-in triggers --------------------
    def test_config_triggers_never_replace_defaults(self):
        cfg = self.write("x.yaml", PERMISSIVE.format(disclosure="true")
                         + "opt_out:\n  triggers: [XYZZY]\n")
        for text in ("HUMANO", "STOP IA", "stop ia por favor"):
            with self.subTest(text=text):
                rc, out, _ = policy("--category", "friends", "--channel", "gmail",
                                    "--jurisdiction", "BR", "--mode", "autonomous",
                                    "--inbound-file", self.inbound(text), config=cfg)
                self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
                self.assertTrue(out["record_optout"])

    # ---- delta finding 4: STOP IA is a default trigger -------------------------------------
    def test_stop_ia_is_default_trigger(self):
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "autonomous", "--inbound-file",
                            self.inbound("STOP IA"), config=self.cfg())
        self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
        self.assertTrue(out["record_optout"])
        self.assertIn('"STOP IA"', DEFAULT_CONFIG.read_text(encoding="utf-8"))

    # ---- delta finding 1: only the new text, and only a standalone trigger -----------------
    def test_quoted_disclosure_does_not_trigger_optout(self):
        text = ("Combinado, obrigado.\n\n"
                "On Tue, Mar 3, 2026 at 9:00 AM Someone wrote:\n"
                "> 🤖 Resposta enviada pelo assistente de IA. Para falar direto, responda HUMANO.\n"
                "> 🤖 This reply was sent by an AI assistant. To reach them, reply HUMAN.\n")
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "autonomous", "--inbound-file", self.inbound(text),
                            config=self.cfg())
        self.assertEqual((rc, out["allowed_mode"]), (0, "autonomous"))
        self.assertFalse(out["record_optout"])

    # ---- delta b35a3c98 finding 2: a trigger word inside prose caps at draft ---------------
    def test_trigger_inside_prose_is_possible_optout(self):
        # Fail-safe by design: prose mentioning a trigger word (even "Human Resources") is
        # drafted for the owner, but no opt-out is recorded.
        for text in ("quero falar com um humano", "Please forward to Human Resources",
                     "vou falar com o humano amanhã"):
            with self.subTest(text=text):
                rc, out, _ = policy("--category", "friends", "--channel", "gmail",
                                    "--jurisdiction", "BR", "--mode", "autonomous",
                                    "--inbound-file", self.inbound(text), config=self.cfg())
                self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
                self.assertIn("optout_possible", out["blocks"])
                self.assertFalse(out["record_optout"])
                self.assertNotIn("optout_ack", out["text_keys"])

    # ---- delta 86bcd438 P3: our own unquoted disclosure is not a prose mention -------------
    def test_outlook_top_posted_own_disclosure_stays_autonomous(self):
        cfg = self.write("own.yaml", PERMISSIVE.format(disclosure="true") + (
            "disclosure_text:\n  first_message:\n"
            "    pt-BR: \"🤖 Resposta enviada pelo assistente de IA de {owner_name}, em nome "
            "dele(a). Ele(a) revisa depois. Para falar direto, responda HUMANO.\"\n"
            "  footer:\n    pt-BR: \"— via assistente IA de {owner_name}\"\n"))
        text = ("Fechado!\n\n-----Original Message-----\nFrom: Bot\n\n"
                "🤖 Resposta enviada pelo assistente de IA de Fulano, em nome dele(a). "
                "Ele(a) revisa depois. Para falar direto, responda HUMANO.\n")
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "autonomous", "--inbound-file", self.inbound(text),
                            config=cfg)
        self.assertEqual((rc, out["allowed_mode"]), (0, "autonomous"))
        self.assertNotIn("optout_possible", out["blocks"])
        # The contact's own words on the same line as our disclosure are still scanned.
        same_line = text.rstrip("\n") + " quero falar com um humano\n"
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "autonomous",
                            "--inbound-file", self.inbound(same_line), config=cfg)
        self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
        self.assertIn("optout_possible", out["blocks"])
        # HUMANO after an unprefixed Outlook block is ambiguous history (it may be someone
        # else's text): draft + optout_possible, never a recorded opt-out.
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "autonomous",
                            "--inbound-file", self.inbound(text + "\nHUMANO\n"), config=cfg)
        self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
        self.assertIn("optout_possible", out["blocks"])
        self.assertFalse(out["record_optout"])

    # ---- round 3 A: split at the first reply header; ambiguous history is loose-only -------
    OWN_CFG = (
        "disclosure_text:\n  first_message:\n"
        "    en: \"🤖 This reply was sent by {owner_name}'s AI assistant on their behalf; they "
        "review it later. To reach them directly, reply HUMAN.\"\n"
        "    pt-BR: \"🤖 Resposta enviada pelo assistente de IA de {owner_name}, em nome "
        "dele(a). Ele(a) revisa depois. Para falar direto, responda HUMANO.\"\n")

    def own_cfg(self) -> str:
        return self.write("own3.yaml", PERMISSIVE.format(disclosure="true") + self.OWN_CFG)

    def run_auto(self, text: str, cfg: str | None = None):
        return policy("--category", "friends", "--channel", "gmail", "--jurisdiction", "BR",
                      "--mode", "autonomous", "--inbound-file", self.inbound(text),
                      config=cfg or self.own_cfg())

    def test_outlook_top_posted_reply_with_wrapped_own_disclosure_stays_autonomous(self):
        disclosure = ("🤖 This reply was sent by Fulano's AI assistant on their behalf; they "
                      "review it later. To reach them directly, reply HUMAN.")
        import textwrap
        for body in (disclosure, "\n".join(textwrap.wrap(disclosure, 72))):
            with self.subTest(wrapped="\n" in body):
                text = ("Sounds good, Tuesday works.\n\nFrom: Assistant <bot@example.com>\n"
                        "Sent: Tuesday, December 15, 2026 9:00 AM\nTo: Me\n"
                        "Subject: Re: plan\n\n" + body + "\n")
                rc, out, _ = self.run_auto(text)
                self.assertEqual((rc, out["allowed_mode"]), (0, "autonomous"), out)
                self.assertFalse(out["record_optout"])

    def test_inline_quoted_disclosure_plus_affirmation_is_draft(self):
        text = "You wrote: 'To reach them directly, reply HUMAN.' Yes please\n"
        rc, out, _ = self.run_auto(text)
        self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
        self.assertIn("optout_possible", out["blocks"])
        self.assertFalse(out["record_optout"])

    def test_unprefixed_forward_with_someone_elses_standalone_trigger_is_draft(self):
        text = ("FYI, see below.\n\n---------- Forwarded message ---------\nFrom: Other\n\n"
                "HUMANO\n")
        rc, out, _ = self.run_auto(text)
        self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
        self.assertIn("optout_possible", out["blocks"])
        self.assertFalse(out["record_optout"])

    # ---- bot 4981680509: a forwarded `>` thread is not the forwarder's own text ------------
    def test_forwarded_quoted_thread_humano_is_possible_only(self):
        text = ("Segue para contexto.\n\n---------- Forwarded message ---------\n"
                "De: Ana <ana@example.com>\nDate: Tue, 15 Dec 2026 09:00\nSubject: x\n\n"
                "On Mon, Dec 14, 2026 at 8:00 AM B <b@example.com> wrote:\n> pergunta\n"
                "HUMANO\n")
        rc, out, _ = self.run_auto(text)
        self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
        self.assertIn("optout_possible", out["blocks"])
        self.assertFalse(out["record_optout"])

    def test_forwarded_quoted_own_disclosure_stays_autonomous(self):
        # Delta 3d120d60 P2: `>` markers inside a forward must not hide our own wrapped text.
        own = ("🤖 This reply was sent by Fulano's AI assistant on their behalf; they review it "
               "later. To reach them directly, reply HUMAN.")
        cfg = self.write("fwd-own.yaml", PERMISSIVE.format(disclosure="true") + (
            "disclosure_text:\n  first_message:\n"
            "    en: \"🤖 This reply was sent by {owner_name}'s AI assistant on their behalf; "
            "they review it later. To reach them directly, reply HUMAN.\"\n"))
        import textwrap
        for width in (40, 60, 72):
            # Mail clients wrap at word boundaries, never inside a word.
            wrapped = "\n".join("> " + ln for ln in textwrap.wrap(own, width))
            text = ("Segue.\n\n---------- Forwarded message ---------\nFrom: Other\n\n"
                    + wrapped + "\n")
            with self.subTest(width=width):
                rc, out, _ = policy("--category", "friends", "--channel", "gmail",
                                    "--jurisdiction", "BR", "--mode", "autonomous",
                                    "--inbound-file", self.inbound(text), config=cfg)
                self.assertEqual((rc, out["allowed_mode"]), (0, "autonomous"), out)

    def test_multiword_trigger_wrapped_across_lines_is_possible(self):
        # Bot 4982299374: plain-text clients wrap "Please STOP AI" / "sem robô".
        for text in ("Please STOP\nAI\n", "pode ser sem\nrobô a partir de agora\n"):
            with self.subTest(text=text):
                rc, out, _ = self.run_auto(text)
                self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
                self.assertIn("optout_possible", out["blocks"])

    def test_multiword_trigger_split_across_paragraphs_is_not_joined(self):
        # Delta b30e176e P3: only lines of one paragraph are joined.
        for text in ("Preciso parar\n\nIA na empresa é tema da reunião\n",
                     "bus stop\n\nAI generated schedule attached\n"):
            with self.subTest(text=text):
                rc, out, _ = self.run_auto(text)
                self.assertNotIn("optout_possible", out["blocks"])

    def test_time_range_line_does_not_hide_a_real_optout(self):
        # Delta b30e176e P2: "09:00-10:00" is a time range, not a header timestamp.
        text = "De: segunda\nData: 20/12/2026 09:00-10:00\nHUMANO\n"
        rc, out, _ = self.run_auto(text)
        self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
        self.assertTrue(out["record_optout"])

    def test_compact_numeric_date_header_history_is_possible_only(self):
        # Bot 4982164421 / 4982545054: compact From/Date headers with numeric timestamps.
        for date in ("2026-12-20 09:00:00 +0000", "2026-12-20T09:00+01:00",
                     "2026-12-20 09:00+01:00", "2026-12-20 09:00 +01:00"):
            text = f"Ok.\n\nFrom: Ana\nDate: {date}\n\nHUMANO\n"
            with self.subTest(date=date):
                rc, out, _ = self.run_auto(text)
                self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
                self.assertIn("optout_possible", out["blocks"])
                self.assertFalse(out["record_optout"])

    def test_optout_below_ambiguous_minus_time_is_recorded(self):
        # Bots 4982687733 / 4982932127: "09:00 -10:00", overnight "22:00 -06:00" and the
        # look-alike offset "09:00 -03:00" are ambiguous; the opt-out below is recorded.
        for when in ("09:00 -10:00", "22:00 -06:00", "09:00 -03:00"):
            with self.subTest(when=when):
                rc, out, _ = self.run_auto(f"De: segunda\nData: 20/12/2026 {when}\nHUMANO\n")
                self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
                self.assertTrue(out["record_optout"])

    def test_forwarder_own_trigger_above_forward_still_records(self):
        text = ("HUMANO\n\n---------- Forwarded message ---------\nFrom: Other\n\n> x\n")
        rc, out, _ = self.run_auto(text)
        self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
        self.assertTrue(out["record_optout"])

    def test_unprefixed_original_message_then_humano_is_possible_only(self):
        text = ("Ok.\n\n-----Original Message-----\nFrom: Someone\nSent: Tue\n\n"
                "previous text\n\nHUMANO\n")
        rc, out, _ = self.run_auto(text)
        self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
        self.assertIn("optout_possible", out["blocks"])
        self.assertFalse(out["record_optout"])

    # ---- delta f758d8b7 P1: interleaved replies inside quoted history are new text ---------
    def test_interleaved_and_forged_header_triggers_count(self):
        disclosure = ("> 🤖 This reply was sent by Fulano's AI assistant on their behalf; "
                      "they review it later. To reach them directly, reply HUMAN.")
        cases = {
            "interleaved": ("On Tue, Mar 3, 2026 at 9:00 AM Someone wrote:\n> oi\nHUMANO\n"
                            + disclosure + "\nbeleza\n"),
            "forged_header": "On X wrote:\nHUMANO\n> blah\n",
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                rc, out, _ = self.run_auto(text)
                self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
                self.assertIn("optout_trigger_in_thread", out["blocks"])
                self.assertTrue(out["record_optout"])

    # ---- delta 01511aed P2: header lines are loose-scanned, never dropped or recorded -------
    def test_header_lines_inside_quoted_history_are_possible_only(self):
        cases = {
            "subject": ("Combinado.\n\nFrom: Someone <s@example.com>\nSent: Tue\nTo: Me\n"
                        "Subject: HUMANO\n> previous\n"),
            "to_field": "On X wrote:\n> q\nFrom: a <a@b.com>\nSent: x\nTo: HUMANO\n",
            "wrapped_attribution": "On X wrote:\n> q\nOn Tue\nHUMANO\nwrote:\n> r\n",
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                rc, out, _ = self.run_auto(text)
                self.assertEqual((rc, out["allowed_mode"]), (2, "draft"), out)
                self.assertIn("optout_possible", out["blocks"])
                self.assertFalse(out["record_optout"])

    # ---- delta 01511aed P1: segments; an Outlook block above Gmail '>' history is ambiguous -
    def outlook_over_gmail(self, body: str) -> str:
        return ("Combinado.\n\nFrom: Assistente <bot@example.com>\n"
                "Sent: Tuesday, December 15, 2026 9:00 AM\nTo: Me\nSubject: Re: plano\n\n"
                + body + "\n\nEm seg., 14 de dez. de 2026 às 10:00, Fulano escreveu:\n"
                "> podemos?\n")

    def test_outlook_top_post_with_wrapped_own_pt_disclosure_above_gmail_history(self):
        import textwrap
        disclosure = ("🤖 Resposta enviada pelo assistente de IA de Fulano, em nome dele(a). "
                      "Ele(a) revisa depois. Para falar direto, responda HUMANO.")
        for width in (60, 41, 62):
            with self.subTest(width=width):
                body = "Claro, terça.\n" + "\n".join(textwrap.wrap(disclosure, width))
                rc, out, _ = self.run_auto(self.outlook_over_gmail(body))
                self.assertEqual((rc, out["allowed_mode"]), (0, "autonomous"), out)
                self.assertEqual(out["blocks"], [])
                self.assertFalse(out["record_optout"])

    # ---- delta 71a27ea4 P2: Outlook body above the first '>' stays ambiguous ---------------
    def outlook_then_tail(self, tail: str, after: str = "") -> str:
        import textwrap
        disclosure = ("🤖 Resposta enviada pelo assistente de IA de Fulano, em nome dele(a). "
                      "Ele(a) revisa depois. Para falar direto, responda HUMANO.")
        return ("Ok\n\nFrom: Assistente <bot@example.com>\n"
                "Sent: Tuesday, December 15, 2026 9:00 AM\nTo: Me\nSubject: Re: plano\n\n"
                "Claro\n" + "\n".join(textwrap.wrap(disclosure, 60)) + "\n\n" + tail
                + "> q\n" + after)

    TAILS = {
        "german": "Am Mo., 14. Dez. 2026 um 08:00 Uhr schrieb Me <me@x.com>:\n",
        "name_wrote": "Fulano <f@x.com> wrote:\n",
        "none": "",
    }

    def test_outlook_body_above_first_quote_is_ambiguous(self):
        for name, tail in self.TAILS.items():
            with self.subTest(tail=name):
                rc, out, _ = self.run_auto(self.outlook_then_tail(tail))
                self.assertEqual((rc, out["allowed_mode"]), (0, "autonomous"), out)
                self.assertEqual(out["blocks"], [])
                self.assertFalse(out["record_optout"])

    def test_humano_bottom_posted_after_quotes_in_outlook_segment_still_records(self):
        for name, tail in self.TAILS.items():
            with self.subTest(tail=name):
                rc, out, _ = self.run_auto(self.outlook_then_tail(tail, after="\nHUMANO\n"))
                self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
                self.assertIn("optout_trigger_in_thread", out["blocks"])
                self.assertTrue(out["record_optout"])

    def test_someone_elses_humano_in_outlook_block_above_gmail_history(self):
        rc, out, _ = self.run_auto(self.outlook_over_gmail("Segue abaixo.\nHUMANO"))
        self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
        self.assertIn("optout_possible", out["blocks"])
        self.assertFalse(out["record_optout"])

    # ---- delta f758d8b7 P3: YAML quoting inside inline lists -------------------------------
    def parse(self, value: str):
        sys.path.insert(0, str(ROOT / "scripts"))
        import disclosure_policy
        return disclosure_policy.parse_yaml_subset(f"k: {value}\n")["k"]

    def test_inline_list_quote_opens_only_at_item_start(self):
        self.assertEqual(self.parse("[HUMANO, don't reply]"), ["HUMANO", "don't reply"])

    def test_single_quote_doubling_is_an_escape(self):
        self.assertEqual(self.parse("['it''s, ok']"), ["it's, ok"])
        self.assertEqual(self.parse("'it''s'"), "it's")

    def test_double_quote_backslash_escape(self):
        self.assertEqual(self.parse('["a\\"b, c"]'), ['a"b, c'])
        self.assertEqual(self.parse('"a\\"b"'), 'a"b')

    # ---- delta 01511aed P3: YAML double-quote escapes ---------------------------------------
    def test_unicode_escape_trigger_matches_accented_inbound(self):
        cfg = self.write("esc.yaml", PERMISSIVE.format(disclosure="true")
                         + 'opt_out:\n  triggers: ["sem rob\\u00f4 mesmo"]\n')
        rc, out, err = self.run_auto("sem robô mesmo", cfg=cfg)
        self.assertEqual(rc, 2, err)
        self.assertTrue(out["record_optout"])
        self.assertIn("'sem robô mesmo'", " ".join(out["reasons"]))

    def test_supported_escapes_decode(self):
        self.assertEqual(self.parse('"a\\\\b\\/c\\x41\\u00e9\\U0001F600\\r\\0"'),
                         "a\\b/cAé😀\r\0")

    def test_unknown_escape_or_text_after_quote_is_bad_input(self):
        for bad in ('["C:\\path"]', '["a"b, c]', '["\\u00g1"]', '"\\q"'):
            with self.subTest(bad=bad):
                cfg = self.write("bad-esc.yaml", f"opt_out:\n  triggers: {bad}\n")
                rc, _, err = policy("--category", "friends", "--channel", "gmail",
                                    config=cfg)
                self.assertEqual(rc, 1)
                self.assertEqual(json.loads(err)["error"], "bad_input")

    def test_bad_quoting_is_bad_input_via_cli(self):
        for bad in ('"a"b"', "'it's'"):
            with self.subTest(bad=bad):
                cfg = self.write("bq.yaml", f"owner:\n  name: {bad}\n")
                rc, _, err = policy("--category", "friends", "--channel", "gmail",
                                    config=cfg)
                self.assertEqual(rc, 1)
                self.assertEqual(json.loads(err)["error"], "bad_input")

    # ---- round 3 B: more courtesy words ----------------------------------------------------
    def test_courtesy_por_gentileza_and_valeu(self):
        for text in ("HUMANO, por gentileza", "HUMANO valeu", "STOP AI, thank you"):
            with self.subTest(text=text):
                rc, out, _ = self.run_auto(text, cfg=self.cfg())
                self.assertEqual(rc, 2)
                self.assertTrue(out["record_optout"])

    # ---- round 3 C: inline lists split only on commas outside quotes -----------------------
    def test_quoted_comma_inside_inline_list_item(self):
        cfg = self.write("qc3.yaml", PERMISSIVE.format(disclosure="true")
                         + 'opt_out:\n  triggers: ["STOP, AI", "chega",]\n')
        rc, out, err = self.run_auto("STOP, AI", cfg=cfg)
        self.assertEqual(rc, 2, err)
        self.assertTrue(out["record_optout"])
        self.assertIn("'STOP, AI'", " ".join(out["reasons"]))

    def test_unterminated_quote_in_inline_list_is_bad_input(self):
        cfg = self.write("uq.yaml", 'opt_out:\n  triggers: ["STOP, AI]\n')
        rc, _, err = policy("--category", "friends", "--channel", "gmail", config=cfg)
        self.assertEqual(rc, 1)
        self.assertEqual(json.loads(err)["error"], "bad_input")

    # ---- round 3 D: when_asked is conditional, never a default text key --------------------
    def test_when_asked_is_conditional_only(self):
        for mode, cfg in (("draft", None), ("assisted_send", self.cfg()),
                          ("autonomous", self.cfg())):
            with self.subTest(mode=mode):
                _, out, _ = policy("--category", "friends", "--channel", "gmail",
                                   "--jurisdiction", "BR", "--mode", mode, config=cfg)
                self.assertNotIn("when_asked", out["text_keys"])
                self.assertEqual(out["conditional_text_keys"], ["when_asked"])

    def test_word_containing_trigger_is_not_a_match(self):
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "autonomous",
                            "--inbound-file", self.inbound("humanidade e humanos, bom dia"),
                            config=self.cfg())
        self.assertEqual((rc, out["allowed_mode"]), (0, "autonomous"))
        self.assertNotIn("optout_possible", out["blocks"])

    # ---- delta b35a3c98 finding 1: bottom-posted trigger below a reply header counts -------
    def test_bottom_posted_trigger_below_reply_header_counts(self):
        disclosure_en = "> 🤖 This reply was sent by an AI assistant. To reach them, reply HUMAN.\n"
        disclosure_pt = "> 🤖 Resposta enviada pelo assistente de IA. Para falar direto, responda HUMANO.\n"
        cases = {
            "en": ("On Tue, Mar 3, 2026 at 9:00 AM Someone wrote:\n" + disclosure_en
                   + "\nHUMANO\n"),
            "pt": ("Em qui., 3 de mar. de 2026 às 10:00, Fulano escreveu:\n" + disclosure_pt
                   + "\nSTOP IA\n"),
            "outlook": ("-----Original Message-----\nFrom: Someone\nSent: Tue\n"
                        + disclosure_en + "\nHUMANO\n"),
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                rc, out, _ = policy("--category", "friends", "--channel", "gmail",
                                    "--jurisdiction", "BR", "--mode", "autonomous",
                                    "--inbound-file", self.inbound(text), config=self.cfg())
                self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
                self.assertIn("optout_trigger_in_thread", out["blocks"])
                self.assertTrue(out["record_optout"])

    def test_quoted_only_disclosure_without_new_trigger_is_no_optout(self):
        text = ("Perfeito, obrigado!\n\nOn Tue, Mar 3, 2026 at 9:00 AM Someone wrote:\n"
                "> 🤖 This reply was sent by an AI assistant. To reach them, reply HUMAN.\n"
                "> Resposta enviada pelo assistente de IA. Para falar direto, responda HUMANO.\n")
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "autonomous", "--inbound-file", self.inbound(text),
                            config=self.cfg())
        self.assertEqual((rc, out["allowed_mode"]), (0, "autonomous"))
        self.assertFalse(out["record_optout"])
        self.assertNotIn("optout_possible", out["blocks"])

    def test_standalone_trigger_with_courtesy_counts(self):
        for text in ("HUMANO, por favor", "stop ia por favor", "Oi\n\nHUMAN please\n"):
            with self.subTest(text=text):
                rc, out, _ = policy("--category", "friends", "--channel", "gmail",
                                    "--jurisdiction", "BR", "--mode", "autonomous",
                                    "--inbound-file", self.inbound(text), config=self.cfg())
                self.assertEqual(rc, 2)
                self.assertTrue(out["record_optout"])

    # ---- delta finding 3: missing --inbound-file fails closed above draft ------------------
    def test_missing_inbound_file_caps_to_draft(self):
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "autonomous", "--contact-id", "c-1",
                            config=self.cfg(), optout=EMPTY_OPTOUT, checked=False)
        self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
        self.assertIn("inbound_unverifiable", out["blocks"])

    def test_empty_inbound_file_means_no_trigger(self):
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "autonomous", "--inbound-file", self.inbound(""),
                            config=self.cfg())
        self.assertEqual((rc, out["allowed_mode"]), (0, "autonomous"))
        self.assertNotIn("inbound_unverifiable", out["blocks"])

    def test_optout_record_without_key_keeps_ai_disabled(self):
        # Fail-closed by design: a record for the contact that omits ai_disabled counts
        # as opted out.
        optout = self.write("nokey.jsonl", json.dumps({"contact_id": "c-7"}) + "\n")
        rc, out, _ = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                            "BR", "--mode", "assisted_send", "--contact-id", "c-7",
                            config=self.cfg(), optout=optout)
        self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
        self.assertIn("opt_out", out["blocks"])

    # ---- bot finding 5: commitment notice in every mode ------------------------------------
    def test_commitment_notice_in_draft_for_b2b_categories(self):
        for cat in ("clients-pf", "clients-pj", "suppliers", "providers", "business-partners"):
            with self.subTest(category=cat):
                rc, out, _ = policy("--category", cat, "--channel", "gmail", "--mode",
                                    "draft", "--topics", "price")
                self.assertEqual(rc, 0)
                self.assertIn("commitment_notice", out["text_keys"])

    def test_no_commitment_notice_without_topic_or_for_friends(self):
        _, out, _ = policy("--category", "suppliers", "--channel", "gmail", "--mode", "draft")
        self.assertNotIn("commitment_notice", out["text_keys"])
        _, out2, _ = policy("--category", "friends", "--channel", "gmail", "--mode", "draft",
                            "--topics", "payment")
        self.assertNotIn("commitment_notice", out2["text_keys"])

    # ---- bot finding 8: trailing comma in inline lists -------------------------------------
    def test_inline_list_trailing_comma_parses(self):
        cfg = self.write("tc.yaml", PERMISSIVE.format(disclosure="true").replace(
            "autonomous_channels: [gmail, whatsapp_personal, whatsapp_business, "
            "telegram_bot_api]", "autonomous_channels: [gmail,]"))
        rc, out, err = policy("--category", "friends", "--channel", "gmail", "--jurisdiction",
                              "BR", "--mode", "autonomous", config=cfg)
        self.assertEqual((rc, out["allowed_mode"]), (0, "autonomous"), err)

    def test_inline_list_empty_or_null_item_rejected(self):
        for bad in ("[gmail,,email]", "[,gmail]", "[gmail, null]", "[gmail, ~]"):
            with self.subTest(bad=bad):
                cfg = self.write("bad-list.yaml", f"modes:\n  autonomous_channels: {bad}\n")
                rc, _, err = policy("--category", "friends", "--channel", "gmail",
                                    config=cfg)
                self.assertEqual(rc, 1)
                self.assertEqual(json.loads(err)["error"], "bad_input")

    # ---- bot finding 10: channel_ceiling recorded whenever it caps -------------------------
    def test_channel_ceiling_block_recorded_for_assisted_send(self):
        rc, out, _ = policy("--category", "friends", "--channel", "whatsapp_personal",
                            "--jurisdiction", "BR", "--mode", "assisted_send",
                            config=self.cfg())
        self.assertEqual((rc, out["allowed_mode"]), (2, "draft"))
        self.assertIn("channel_ceiling:whatsapp_personal", out["blocks"])
        _, draft, _ = policy("--category", "friends", "--channel", "whatsapp_personal",
                             "--mode", "draft", config=self.cfg())
        self.assertNotIn("channel_ceiling:whatsapp_personal", draft["blocks"])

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

    # ---- review finding 6: wrapped Gmail and Outlook headers -------------------------------
    def test_strips_wrapped_gmail_attribution(self):
        text = ("Combinado, até lá.\n\n"
                "Em qui., 3 de mar. de 2026 às 10:00, Fulano <\n"
                "fulano@example.com> escreveu:\n\nsegredo de terceiro\n")
        out = redact(text)
        self.assertEqual(out.strip(), "Combinado, até lá.")
        self.assertNotIn("segredo", out)

    def test_strips_outlook_headers(self):
        for header in ("De: Fulano\nEnviado: terça-feira, 3 de março de 2026 10:00\n"
                       "Para: Ciclano\nAssunto: x\n",
                       "From: Someone\nSent: Tuesday, March 3, 2026 10:00 AM\nTo: Me\n"):
            with self.subTest(header=header):
                out = redact(f"Vou ver e te falo.\n\n{header}\nsegredo de terceiro\n")
                self.assertEqual(out.strip(), "Vou ver e te falo.")

    def test_lone_from_line_is_kept(self):
        text = "From: me, with love\nsee you soon"
        self.assertEqual(redact(text).strip(), text)

    # ---- delta review: three-line attribution, owner prose shaped like headers ------------
    def test_strips_three_line_gmail_attribution(self):
        text = ("Combinado, até lá.\n\n"
                "Em qui., 3 de mar. de 2026\n"
                "às 10:00, Fulano <\n"
                "fulano@example.com> escreveu:\n\nsegredo de terceiro\n")
        out = redact(text)
        self.assertEqual(out.strip(), "Combinado, até lá.")
        self.assertNotIn("segredo", out)

    def test_owner_prose_with_from_to_is_kept(self):
        text = "From: the beginning I said it\nTo: be honest this is mine\nsee you"
        self.assertEqual(redact(text).strip(), text)

    # ---- review finding 7: bounded e-mail regex, spaced CPF, split phone -------------------
    def test_100kb_input_redacts_under_one_second(self):
        blob = ("a" * 100_000) + "\n" + ("x1." * 33_000)
        start = time.monotonic()
        redact(blob)
        self.assertLess(time.monotonic() - start, 1.0)

    def test_redacts_spaced_cpf(self):
        out = redact("cpf 123 456 789 09 ok")
        self.assertEqual(out.strip(), "cpf {cpf} ok")

    # ---- bot finding 7: North American phone formats ---------------------------------------
    def test_redacts_north_american_phones(self):
        for phone in ("(415) 555-2671", "+1 202-555-0123", "202.555.0123", "+1 (415) 555-2671"):
            with self.subTest(phone=phone):
                self.assertEqual(redact(f"call {phone} today").strip(),
                                 "call {phone} today")

    def test_plain_numbers_are_not_phones(self):
        text = "pedido 2026 com 12 itens, total 345"
        self.assertEqual(redact(text).strip(), text)

    # ---- bot finding 9: Subject/Assunto corroborate an Outlook header ----------------------
    # ---- delta finding 6: Data:/Date: stay weak --------------------------------------------
    def test_schedule_prose_with_data_date_is_kept(self):
        for text in ("De: 9h às 18h\nData: 20/12\nqualquer coisa me chama",
                     "From: my side, fine.\nDate: TBD\nsee you"):
            with self.subTest(text=text):
                self.assertEqual(redact(text).strip(), text)

    # ---- round 3 F: a Date:/Data: with a mail timestamp corroborates alone -----------------
    def test_compact_header_with_timestamp_date_is_cut(self):
        for header in ("From: Jane Doe\nDate: Tue, 15 Dec 2026 09:00:00 +0000\n",
                       "De: Fulano\nData: terça-feira, 15 de dezembro de 2026 09:00\n"):
            with self.subTest(header=header):
                out = redact(f"Fechado.\n\n{header}\nsegredo de terceiro\n")
                self.assertEqual(out.strip(), "Fechado.")

    def test_whitespace_padded_date_header_is_still_cut(self):
        out = redact("Fechado.\n\nFrom: Ana\n*Date:* " + " " * 180
                     + "Tue, 15 Dec 2026 09:00:00 +0000\n\nsegredo de terceiro\n")
        self.assertEqual(out.strip(), "Fechado.")

    def test_end_of_line_spaced_colon_range_stays_weak(self):
        # Bot 4982687733: "09:00 -10:00" is a scheduling range; a real opt-out below it must
        # still be recorded, so the line never corroborates a header on its own.
        text = "Ok.\nFrom: a sala\nData: 20/12/2026 09:00 -10:00\nsegue o resto\n"
        self.assertEqual(redact(text).strip(), text.strip())

    def test_padded_date_line_is_fast(self):
        text = "Ok.\nFrom: Ana\nDate: " + " " * 500_000 + "\nx\n"
        start = time.monotonic()
        redact(text)
        self.assertLess(time.monotonic() - start, 1.0)

    def test_compact_numeric_timestamp_header_is_cut(self):
        for header in ("From: Ana\nDate: 2026-12-20 09:00:00 +0000\n",
                       "De: Ana\nData: 20/12/2026 09:00 -0300\n",
                       "From: Ana\nDate: 2026-12-20T09:00:00Z\n",
                       # bot 4982545054: ISO minute precision with a colon offset
                       "From: Ana\nDate: 2026-12-20T09:00+01:00\n",
                       "From: Ana\nDate: 2026-12-20 09:00+01:00\n",
                       # bot 4982883874: a spaced "+" offset is never a range
                       "From: Ana\nDate: 2026-12-20 09:00 +01:00\n",
                       # a spaced minus form with a real client field around it still cuts
                       "From: Ana\nSent: 2026-12-20 09:00 -03:00\nTo: Bob\n"):
            with self.subTest(header=header):
                out = redact(f"Fechado.\n\n{header}\nsegredo de terceiro\n")
                self.assertEqual(out.strip(), "Fechado.")

    def test_date_without_timestamp_stays_weak(self):
        for text in ("From: my side, fine.\nDate: TBD 2026\nsee you",
                     "De: 9h às 18h\nData: 20/12 às 10:00\nqualquer coisa me chama",
                     # bot 4981574271: owner scheduling prose with an ISO date and a time
                     "Te pego amanhã.\nFrom: Central Station\nDate: 2026-12-20 at 09:00\n"
                     "Levo o café.",
                     # delta 3d120d60 P3: words that merely start with a month/day name
                     "From: a estação\nData: 20/12/2026 às 10:00 mais ou menos, posso marcar?\n"
                     "abraço",
                     "From: the lobby\nDate: 2026-12-20 09:00 maybe, after setup with friends\n"
                     "ok",
                     # delta b30e176e P2: time ranges are owner prose
                     "Ok, horários:\nDe: 9h às 18h\nData: 20/12/2026 09:00-10:00\n"
                     "qualquer coisa me chama",
                     "From: the desk\nDate: 2026-12-20 14:00 -15:30 slot\nsee you"):
            with self.subTest(text=text):
                self.assertEqual(redact(text).strip(), text)

    def test_date_plus_second_field_still_cuts(self):
        out = redact("Ok.\n\nFrom: Someone\nDate: Tue\nTo: Me\n\nsegredo de terceiro\n")
        self.assertEqual(out.strip(), "Ok.")

    # ---- delta finding 7: owner line starting with "Em"/"On" is kept -----------------------
    def test_owner_line_before_attribution_is_kept(self):
        for text, expected in (
                ("Em breve te mando o link.\nEm qui., 3 de mar. de 2026 às 10:00, Fulano "
                 "escreveu:\n> segredo\n", "Em breve te mando o link."),
                ("On it, sending now.\nOn Tue, Mar 3, 2026 at 9:00 AM Someone wrote:\n"
                 "> secret\n", "On it, sending now.")):
            with self.subTest(text=text):
                self.assertEqual(redact(text).strip(), expected)

    def test_outlook_header_with_subject_field_is_cut(self):
        for header in ("From: Someone\nSubject: Re: plan\n",
                       "De: Fulano\nAssunto: Re: plano\n",
                       "From: Someone\nTo: Me\nSubject: Re: plan\n"):
            with self.subTest(header=header):
                out = redact(f"Fechado.\n\n{header}\nsegredo de terceiro\n")
                self.assertEqual(out.strip(), "Fechado.")

    def test_redacts_split_mobile_phone(self):
        for phone in ("(11) 9 1234-5678", "+44 20 9 1234-5678"):
            with self.subTest(phone=phone):
                self.assertEqual(redact(f"tel: {phone}").strip(), "tel: {phone}")

    def test_plain_text_untouched(self):
        text = "Bom dia! Te ligo às 15h, ok? 😊"
        self.assertEqual(redact(text).strip(), text)


def authorship(text: str, config: str | None = None):
    cmd = [sys.executable, str(AUTHORSHIP)] + (["--config", config] if config else [])
    p = subprocess.run(cmd, input=text, capture_output=True, text=True, check=False)
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip() else None), p.stderr


class AuthorshipTests(unittest.TestCase):
    def test_owner_text_is_kept(self):
        for text in ("Oi, tudo bem? Amanhã às 10h fica bom pra mim. Abs",
                     "Fechado, obrigado pelo retorno!",
                     "✅ obrigado pelo retorno!",                  # bot 4988214794
                     "Adorei o presente 🤖 rs",                    # bot 4988212421
                     "Olha a doc: https://docs.claude.com/en/home",  # bot 4988229810
                     # bot 4988250527: balanced parens inside a URL stay masked
                     "Veja https://en.wikipedia.org/wiki/Foo_(bar)/claude e [aqui](https://x.io/a_(b)/codex).",
                     # independent review of fe685352: scheme-less links, a person named
                     # Claude, and owner prose about AI assistants are the owner's text
                     "Olha a doc: docs.claude.com/en/home",
                     "Oi Claude, tudo bem? Abs",
                     "Preciso de um assistente de IA pra empresa, me indica?",
                     # bots 4988302177 / 4988302250: a stock phrase or the company name
                     "Te confirmo amanhã, antes de qualquer compromisso.",
                     "Li o relatório da Anthropic sobre agentes, muito bom.",
                     # bot 4988314908: asking about someone's assistant is owner prose
                     "Does Maria's AI assistant handle invoices? Curious.",
                     "O assistente de IA de Maria funciona bem?",
                     "I booked it via my colleague's AI assistant.",  # bot 4988346027
                     "Ana's AI assistant, not Ana herself, sent me the invoice.",  # 4988359029
                     "I booked via Ana da Silva's AI assistant yesterday.",  # bot 4988373383
                     # delta review of d546a6f6: mid-sentence 'via assistente', stock
                     # halves of the opt-out ack, questions, plain tool mentions
                     "Mandei via assistente pra você.",
                     "Paguei via assistente virtual do banco.",
                     "Ele responde pessoalmente.",
                     "Pode deixar, o Pedro responde pessoalmente.",
                     "Sure, my manager will reply personally.",
                     "Got it, will reply personally.",
                     "Assistente de IA de Maria funciona?",
                     "Ana's AI assistant: is it any good?",
                     "Ana's AI assistant - what do you think",
                     "— Ana's AI assistant mandou isso?",
                     "Usei o Codex ontem, ficou ótimo.",
                     "O Kiro é bom?",
                     "I booked it — via Ana's AI assistant — yesterday.",  # bot 4988442244
                     "Abraço,\n— Claude",                                  # bot 4988442277
                     "Valeu!\nClaude",
                     "Testei duas ferramentas — Codex é a melhor.",      # bot 4988494097
                     "Comparei as duas.\n\nGemini:\nmais rápido, menos preciso.",  # 4988532085
                     # delta review of d2b3ead0: near variants of the ack/notice, nameless
                     # dash footers, credit questions and tool lists
                     "Ok, vou ver e depois o chefe responde pessoalmente.",
                     "Got it, I'll check and my boss will reply personally.",
                     "Ok, entendi. Amanhã a Maria responde pessoalmente.",
                     "Any terms mentioned will be confirmed by legal before any commitment.",
                     "Reservei o hotel — via assistente.",
                     "I contacted them — via the assistant.",
                     "Was this written by ChatGPT?",
                     "Generated by Copilot? No.",
                     "The draft was written by Codex and reviewed by me.",
                     "Ferramentas que usamos:\n- Codex\n- Copilot",
                     "Opções:\nCodex\nGemini",
                     "Was this generated by AI?",                          # bot 4988593968
                     "veja https://en.wikipedia.org/wiki/A—Codex",         # delta review 4
                     "Recommended option — Codex https://openai.com/codex",  # bot 4988733167
                     "The image was generated by Claude, but I wrote this reply myself.",
                     "Segue a capa.\nGenerated using AI: cover illustration",  # bot 4988605742
                     "Valeu!\n\n> 🤖 Resposta enviada pelo assistente de IA de Ana\n"):  # quoted
            with self.subTest(text=text):
                rc, out, _ = authorship(text)
                self.assertEqual((rc, out["agent_authored"]), (0, False))

    def test_agent_mail_is_dropped(self):
        for text in ("[crit] host-01 disco em 97%\nver painel",
                     "Resumo da semana.\n\nagent-signature/v1 · harness omp",
                     "🔴 PRECISA DE VOCÊ — aprovar o PR",
                     "Relatório pronto.\n— via assistente IA de Ana",
                     "Segue o diff:\n```\n+linha\n```",
                     # bot 4988214845: the built-in English disclosure, without the emoji
                     "I'm Ana's AI assistant, not Ana. I've flagged this for them.",
                     # bot 4988238335: a sign-off glued to a Markdown link is still seen
                     "Report: [details](https://example.com/report)—Claude Code",
                     # default opt-out ack and commitment notice (agent-sent texts)
                     "Ok, Ana responde pessoalmente.",
                     "Fechado.\n— via Ana's AI assistant",               # bot 4988302133
                     "Fechado.\n— via Ana Maria Silva's AI assistant",   # bot 4988333457
                     "I'm Ana Maria's AI assistant, not Ana Maria.",
                     "Fechado.\nAna Maria's AI assistant",
                     "Ana's AI assistant here, Ana will reply soon.",  # bot 4988346101
                     "Ana's AI assistant, at your service.",            # bot 4988373494
                     "The booking is confirmed. — via Ana's AI assistant",  # bot 4988387925
                     "Fechado.\n— via Anne-Marie's AI assistant",       # delta review
                     "Fechado.\n— via O'Brien's AI assistant",
                     "Fechado.\n— via joão's AI assistant",
                     "Fechado.\n— via assistente IA de Ana",
                     "Valeu.\n— Codex",
                     "Ok, fechado.\nAssistente de IA de Ana",              # bot 4988442323
                     "Fechado.\n— Claude Code",
                     "Fechado.\n— via Ana's AI\nassistant\nAna",       # bot 4988465032
                     "Resumo abaixo.\n\nDrafted by Claude (Cowork)",    # bot 4988465114
                     "Valeu.\n— Gemini",
                     "Feito. — Codex",
                     "Feito.\n— Codex!",                                  # bot 4988511717
                     "Resumo pronto.\n— Gemini 2.5 Pro",
                     "Resumo da semana.\n\nGenerated by AI.",
                     "Resumo.\nDrafted by Claude(Cowork)",                 # bot 4988671590
                     "Feito. — Codex" + " " * 399,                         # delta review 4
                     "Got it, Marie-Thérèse d'Aubigny will reply personally.",
                     # bot 4988605795: a long same-line disclaimer after the credit
                     "Relatório.\nGenerated by AI, please verify every figure before sharing it with clients.",
                     "Got it, Ana will reply personally.",
                     "Fechado.\n— via Ana da Silva's AI assistant",      # bot 4988358987
                     "I'm Jan van Dijk's AI assistant, not Jan.",
                     "Sou o assistente de IA de Ana, não a pessoa.",
                     "As condições informadas serão confirmadas por Ana antes de qualquer compromisso."):
            with self.subTest(text=text):
                rc, out, _ = authorship(text)
                self.assertEqual((rc, out["agent_authored"]), (2, True))
                self.assertEqual(set(out), {"agent_authored", "markers"})  # verdict only

    def test_config_markers_add_to_builtins(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = os.path.join(d, "config.yaml")
            with open(cfg, "w", encoding="utf-8") as fh:
                fh.write("style:\n  agent_markers: [Demerzel]\n")
            rc, out, _ = authorship("Bom dia, aqui é a Demerzel com o resumo.", cfg)
            self.assertEqual((rc, out["markers"]), (2, ["config_0"]))
            rc, _, _ = authorship("[warn] fila cheia", cfg)  # built-ins still apply
            self.assertEqual(rc, 2)

    def test_configured_url_marker_matches_before_redaction(self):
        # Bot 4988214884: redact.py would turn the URL into {url}; authorship runs first.
        with tempfile.TemporaryDirectory() as d:
            cfg = os.path.join(d, "config.yaml")
            with open(cfg, "w", encoding="utf-8") as fh:
                fh.write('style:\n  agent_markers: ["https://example.com/weekly-agent"]\n')
            rc, _, _ = authorship("Relatório da semana: https://example.com/weekly-agent", cfg)
            self.assertEqual(rc, 2)

    def test_owner_reworded_disclosure_is_dropped(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = os.path.join(d, "config.yaml")
            with open(cfg, "w", encoding="utf-8") as fh:
                fh.write('disclosure_text:\n  footer:\n'
                         '    pt-BR: "— mensagem automática enviada por {owner_name}"\n')
            rc, out, _ = authorship("Segue o resumo.\n— mensagem automática enviada por Ana", cfg)
            self.assertEqual((rc, out["markers"]), (2, ["own_disclosure_text"]))

    def test_short_owner_text_matches_inside_a_paragraph(self):
        # Bot 4988465217: only the footer must close its line; a short commitment notice
        # followed by more text on the same line still drops.
        with tempfile.TemporaryDirectory() as d:
            cfg = os.path.join(d, "config.yaml")
            with open(cfg, "w", encoding="utf-8") as fh:
                fh.write('disclosure_text:\n  commitment_notice:\n'
                         '    pt-BR: "{owner_name} confirma valores depois."\n')
            rc, out, _ = authorship("Preço R$ 10. Ana confirma valores depois. Abs", cfg)
            self.assertEqual((rc, out["markers"]), (2, ["own_disclosure_text"]))

    def test_long_blank_runs_stay_linear(self):
        # Delta review of d2b3ead0: ^\s* markers took ~60 s on 100k newlines.
        for text in ("\n" * 50000 + "!x", " \n" * 50000 + "!x"):
            start = time.monotonic()
            rc, _, _ = authorship(text)
            self.assertEqual(rc, 0)
            self.assertLess(time.monotonic() - start, 5.0)

    def test_owner_name_from_config_fills_the_slot(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = os.path.join(d, "config.yaml")
            with open(cfg, "w", encoding="utf-8") as fh:
                fh.write('owner:\n  name: "joão"\n')
            rc, out, _ = authorship("Ok, joão responde pessoalmente.", cfg)
            self.assertEqual((rc, out["markers"]), (2, ["own_disclosure_text"]))

    def test_bad_arguments_exit_1_not_drop(self):
        p = subprocess.run([sys.executable, str(AUTHORSHIP), "--bogus"], input="Oi",
                           capture_output=True, text=True, check=False)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(p.stdout, "")
        self.assertEqual(json.loads(p.stderr)["error"], "bad_arguments")

    def test_bad_config_is_input_error(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = os.path.join(d, "config.yaml")
            with open(cfg, "w", encoding="utf-8") as fh:
                fh.write("style:\n  agent_markers: Demerzel\n")
            rc, _, err = authorship("oi", cfg)
            self.assertEqual(rc, 1)
            self.assertEqual(json.loads(err)["error"], "bad_input")


if __name__ == "__main__":
    unittest.main()
