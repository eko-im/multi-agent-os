# Disclosure and send-mode policy

> **Not legal advice.** This is an engineering reading of public sources as of 2026-12-18.
> Review with counsel or a DPO before using autonomous sending with clients or in a regulated
> context. The executable form is `scripts/disclosure_policy.py`; if this page and the script
> disagree, the script wins and this page is the bug.

## What decides the obligation

The **send mode**, not the channel. In `draft` and `assisted_send` the owner reviews and
sends, so the owner is the author; bot and AI-transparency regimes do not attach, and
disclosure there is an ethical choice (optional). In `autonomous` the AI speaks directly to the
other person, and that is where transparency duties start (EU AI Act art. 50(1); California
AB 410 and Brazil PL 2338/2023 art. 5 I if enacted). [INFERENCE from the European Commission
art. 50 FAQ, criteria 3-4.] One rule holds in every mode: **answer truthfully when asked**.

- **Brazil today:** no law in force requires a generic "written by AI" notice. PL 2338/2023
  would, but is not law (urgency approved 2026-12-16, no merit vote). LGPD does not apply to
  purely personal, non-economic use (art. 4 I); professional use makes the owner a controller
  (purpose, necessity, transparency; care with third parties and sensitive data, art. 11).
  The CDC (arts. 6 III, 30, 31, 37) argues for caution with consumers.
- **EU:** AI Act art. 50 applies from 2026-08-02. Personal non-professional use excludes
  deployer duties, but a person who builds the tool for own use may be the provider
  (art. 3(11)). GDPR arts. 6, 9, 14 and 22 frame lawful basis, sensitive data, notice and
  automated decisions.
- **US:** California B.O.T. Act (Bus. & Prof. Code §17941) for sales or votes; AB 410 pending;
  Utah AI Policy Act (disclose when asked, proactively in regulated occupations); FTC
  impersonation rule (16 CFR 461).
- **Platforms** are the most concrete risk: WhatsApp consumer terms forbid auto-messaging;
  Discord forbids self-bots; Telegram API terms forbid using platform data to train or deploy
  AI; Slack API terms forbid LLM training in distributed apps; Gmail allows only that user's
  personal model (Limited Use).

## Hard-blocks (the skill never does these)

1. Deny or hide being an AI when asked.
2. Send autonomously from a personal WhatsApp account or automate a Discord user account.
3. Use Telegram API data for style, training or userbot replies.
4. Train or fine-tune a shared model on any platform's data (v1 does no fine-tuning at all).
5. Persist third-party text or anyone's sensitive data in a profile or long-term memory.
6. Send autonomously to: partner without disclosure; minors; health, legal or financial
   topics; a first contact; any group.
7. Make commitments: accept, refuse or close a deal, price, discount, deadline, payment,
   signature or acceptance of terms.
8. Speak as a third party (sign as someone else or as a company without authorization).
9. Mass messaging or political persuasion.
10. Ignore an opt-out.
11. Print or log secrets, tokens or third-party content (logs keep hashes and metadata).
12. Run autonomous sending without a kill switch and an auditable log.

## Matrix for `autonomous` (the only mode that changes the level)

Levels: `required_legal` (law in force) · `required_policy` (our policy, no law) ·
`recommended` · `optional` · `blocked`. Unknown or other jurisdiction: strictest of BR and EU.

| Category | BR | EU | US-CA | US-UT | Only channels where autonomous is possible |
|---|---|---|---|---|---|
| family, friends | required_policy | required_policy | optional | optional | gmail, email |
| partner-spouse | required_policy; **blocked if disclosure off** | same | same | same | gmail, email (recommended: stay draft) |
| groups | blocked | blocked | blocked | blocked | none |
| professional | required_policy | required_legal | required_policy | required_policy | gmail, email, slack_internal_app (the slack app itself caps at assisted_send) |
| clients-pj, suppliers, providers, business-partners | required_policy | required_legal | required_policy | required_policy | gmail, email, whatsapp_business |
| community | required_policy | required_legal | required_policy | required_policy | gmail, email |
| clients-pf | required_policy | required_legal | required_legal | required_legal | gmail, email, whatsapp_business |
| any category + health / legal / finance / minors / grief-crisis / politics | blocked | blocked | blocked | blocked | none |
| unknown-first-contact | blocked | blocked | blocked | blocked | none |

Any channel outside the last column caps that category at `assisted_send`
(`AUTONOMOUS_CHANNELS_BY_CATEGORY` in the script).

Flags: `br_pl2338_enacted: true` raises professional categories to `required_legal` in BR;
`ca_ab410_enacted: true` raises every non-blocked US-CA cell to `required_legal`.

Our policy makes every `required_*` level need `defaults.disclosure: true` in the owner
config; without it, autonomous is downgraded to `assisted_send`.

Fail-closed reads:
- Config booleans (`defaults.disclosure`, `defaults.kill_switch`, `flags.*`) must be real,
  unquoted YAML booleans, and the opt-in lists must be lists of known ids. Anything else (for
  example `disclosure: "false"`) is a `bad_input` error, never a truthy string.
- Any mode above `draft` needs `--contact-id` and an existing opt-out file (`setup` creates an
  empty one). If either is missing, the reply is capped at `draft` with block
  `optout_unverifiable`.
- An unreadable or non-UTF-8 config or opt-out file is a JSON `bad_input` error.
- Style sources marked `manual_export_only`, `official_data_package` or
  `org_approval_required` exit 2 (`style_source_needs_approval:<channel>`) unless the channel is
  listed in `style.approved_sources`. The owner records an approval there only after supplying
  the export or obtaining the workspace's approval.

## Disclosure texts (in the owner config)

- `first_message`: in the first autonomous message of a conversation and again after 24 h of
  inactivity.
- `footer`: a short mark on every autonomous message.
- `when_asked`: the truthful answer to "is this you / a bot?".
- `commitment_notice`: for clients when terms or amounts appear.
- `optout_ack`: confirmation after an opt-out.

## Opt-out

Built-in triggers: `HUMANO`, `HUMAN`, `PARAR IA`, `STOP IA`, `STOP AI`, `sem robô`,
`fala você`. Config `opt_out.triggers` can only **add** triggers; it never removes these.
Effect: `ai_disabled=true` for that contact, confirmation sent (as a draft unless autonomous
is allowed), owner notified. Lasts until the owner re-enables it; the record outlives log
retention.

Matching rule (`disclosure_policy.py --inbound-file`):
1. **Split** at the first reply or forward header (`redact._is_cut`: "On ... wrote:",
   "Em ... escreveu:" including 2-3 line wraps, forward markers, "-----Original Message-----",
   Outlook From/Sent blocks). **New text** = the lines above it, minus `>` lines.
   **History** = the header and everything after it.
2. The history is cut into **segments**, one per header (`redact.header_span`): each header
   starts a segment that runs until the next header.
   - **Header lines** (attribution, forward marker, Outlook From/Sent/To/Cc/Date/Subject
     block) always go to the ambiguous text. They are never dropped and never recorded, so
     "To: HUMANO" or a trigger swallowed by a wrapped attribution still gives `possible`.
   - A segment **with** `>` lines: its non-`>` lines are the contact's new text
     (bottom-posted or interleaved between quotes). Reading only the tail after the last
     `>` line would miss an interleaved "HUMANO" (fail-open). Exception: in a segment opened
     by an Outlook From/Sent block, the body **above the first `>` line** is the earlier
     sender's unprefixed text (a nested attribution the parser does not recognize, such as
     "Am ... schrieb ...:" or "Fulano <...> wrote:", may sit between it and the quotes), so
     it stays ambiguous. Only lines from the first `>` onward can be new text.
   - A segment **without** `>` lines (an unprefixed forward or Outlook block, even when
     Gmail `>` history follows further down) is **ambiguous**: it may be our own earlier
     message or someone else's text.
3. The ambiguous text is joined with whitespace collapsed, our own disclosure fragments are
   blanked (also whitespace-collapsed, so a copy wrapped at any width matches), and only a
   loose search runs. A hit gives `possible`, never a recorded opt-out.
4. On the new text (case and accents ignored, any spacing between words):
   - **Standalone** (records the opt-out, block `optout_trigger_in_thread`,
     `record_optout: true`): the trigger stands alone on a line, optionally wrapped in
     punctuation and courtesy words ("HUMANO", "HUMANO, por gentileza", "stop ia por favor",
     "STOP AI, thank you").
   - **Possible** (caps at draft, block `optout_possible`, `record_optout: false`): the
     trigger appears as a whole word inside prose ("quero falar com um humano"). Our own
     disclosure is **not** blanked in the new text, so a contact quoting it inline ("You
     wrote: '... reply HUMAN.' Yes please") is drafted for the owner. "Human Resources" is
     drafted too: fail-safe and accepted. Words that merely contain a trigger ("humanidade",
     "humanos") do not match.
- Above `draft`, a missing `--inbound-file` caps the reply at draft (`inbound_unverifiable`).
  An empty file means the new message has no trigger.

## Logging and retention

One line per action: `ts, channel, contact_hmac, category, jurisdiction, mode,
disclosure_sent, approver, sent_text_hash, rule_id`. No third-party bodies. Sent text 90 days
by default [INFERENCE, no specific legal term]; Gmail-derived data at most
`retention.gmail_days` days (default 30, precaution): `learn` and `status` delete expired
Gmail rows and rebuild the affected features, and `draft` skips them.
Third-party context is ephemeral. Erase per contact by `contact_hmac` (LGPD art. 18, GDPR
art. 17).

## Sources

- LGPD: <https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm>
- CDC: <https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm>
- Marco Civil: <https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2014/lei/l12965.htm>
- PL 2338/2023 (substitute text): <https://www.camara.leg.br/proposicoesWeb/prop_mostrarintegra?codteor=2881712>
- EU AI Act art. 50: <https://ai-act-law.eu/article/50/>; Commission FAQ:
  <https://digital-strategy.ec.europa.eu/en/faqs/transparency-obligations-under-article-50-ai-act>
- GDPR arts. 9, 22: <https://gdpr-info.eu/art-9-gdpr/>, <https://gdpr-info.eu/art-22-gdpr/>
- California §17941: <https://law.justia.com/codes/california/code-bpc/division-7/part-3/chapter-6/section-17941/>;
  AB 410: <https://leginfo.legislature.ca.gov/faces/billNavClient.xhtml?bill_id=202520260AB410>
- Utah 13-77-103: <https://le.utah.gov/xcode/Title13/Chapter77/C13-77-S103_2025050720250507.html>
- WhatsApp terms: <https://www.whatsapp.com/legal/terms-of-service>; WhatsApp Business
  Platform terms: <https://www.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform>
- Telegram API terms: <https://core.telegram.org/api/terms>
- Slack API terms: <https://slack.com/terms-of-service/api>
- Google API user data policy: <https://developers.google.com/workspace/workspace-api-user-data-developer-policy>

## Open gaps (NOT VERIFIED)

- WhatsApp consumer terms for an owner's manual export used as a style source.
- Discord's position on style learning from a user's own data package.
- The 2027 Gmail AI addendum and its retention term.
- Whether PL 2338/2023 passes, and in which wording.
