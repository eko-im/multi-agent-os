# Data layout: agent SSOT vs owner data

The skill is public and generic. Everything about the owner lives on the owner's machine.

## Agent SSOT (in this repository)

```text
skills/owner-style-drafter/
  SKILL.md                     rules and modes
  references/                  schema, taxonomy, policy, channels, layout, credits
  templates/                   config.default.yaml, profile.template.md, contacts.example.yaml
  scripts/                     disclosure_policy.py, redact.py, authorship.py, contacts.py
  tests/                       behavioral tests
commands/owner-style-drafter.md
```

Zero owner data: no real names, numbers, e-mail addresses, ids or message text. Templates use
placeholders such as `{owner_name}`.

## Owner config (never committed)

`$CFG = ${OWNER_STYLE_DRAFTER_HOME:-${XDG_CONFIG_HOME:-~/.config}/owner-style-drafter}`

```text
$CFG/config.yaml               copied from templates/config.default.yaml, then filled
$CFG/contacts.yaml             local contact ids, categories, jurisdictions, overlays
$CFG/profiles/global.md
$CFG/profiles/categories/<category>.md
$CFG/profiles/contacts/<contact-id>.md
```

## Owner state (never committed)

`$STATE = ${XDG_STATE_HOME:-~/.local/state}/owner-style-drafter`

```text
$STATE/ledger.jsonl            one metadata line per state change; no bodies
$STATE/outbox/                 drafts waiting for the owner (draft → approved → sent | rejected)
$STATE/edits-ledger.md         corrections and silent edits, with rule promotions
$STATE/last-edit-id            highest edit id in use when an edit was removed (one number,
                               kept by every erase)
$STATE/last-contact-id         highest number of a removed contact id (same rules)
$STATE/optout.jsonl            {"contact_id", "ai_disabled", "ts"}; last line per contact wins;
                               created empty by setup (missing file = opt-out unverifiable)
```

## Permissions and hygiene

- Create both roots with `umask 077`: directories `700`, files `600`.
- After `setup`, write these files only with `scripts/contacts.py write` (one lock, shared with
  `erase`); `config.yaml` is the exception.
- If `$CFG` or `$STATE` resolves inside a git work tree, stop and ask the owner to move it.
- `contact_hmac` = HMAC-SHA256 over `owner-style-drafter/contact/v1:<contact-id>`, all 64 hex
  characters, from `scripts/contacts.py hmac`. It uses the opaque id, never an address, so all
  addresses of one person share it. After a key rotation, or with records from before 0.3.0,
  per-contact erase is refused: run `kill --erase all` and relearn.
- Known limit: an older WhatsApp group id (`<phone>-<number>@g.us`) contains its creator's
  phone. Erasing that person does not report a group entry; remove it by hand if needed.
- The HMAC key for `contact_hmac` comes from the environment (`OWNER_STYLE_DRAFTER_HMAC_KEY`),
  loaded from the owner's secret store at run time. It is never written to disk or logged.
- Ledger line: `ts, channel, contact_hmac, category, jurisdiction, mode, disclosure_sent,
  approver, sent_text_hash, rule_id`. Sent-text retention 90 days by default.
- Outbox drafts contain text the owner will send; delete them once sent or rejected
  (`contacts.py write --delete`).
- `kill --erase` (`scripts/contacts.py erase`) removes a contact's profile, outbox items,
  ledger lines, edit entries, the rules promoted from those edits and the
  `contacts.yaml` entry (kept if they opted out). In the category
  and global profiles it deletes that contact's exemplars and every per-channel Measured block
  that lists the contact (or lists no contacts) together with its Provenance row, and marks
  the pooled fields built from them `stale: relearn`; opt-out records, `last-edit-id` and `last-contact-id` stay.
