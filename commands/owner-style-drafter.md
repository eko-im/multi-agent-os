---
name: owner-style-drafter
description: Draft replies in the owner's own voice per relationship (global → category → contact) for e-mail, WhatsApp, Discord, Slack and Telegram; draft-first, with a deterministic disclosure policy gating any assisted or autonomous send. Modes setup · learn · draft · feedback · policy · status · kill.
---

# /owner-style-drafter Command

Thin entry point over the [`owner-style-drafter` skill](../skills/owner-style-drafter/SKILL.md).
Drafts by default. Nothing is sent unless the owner opted the category and channel in and
`scripts/disclosure_policy.py` allows the mode. Owner data lives only in
`${OWNER_STYLE_DRAFTER_HOME:-${XDG_CONFIG_HOME:-~/.config}/owner-style-drafter}` and
`${XDG_STATE_HOME:-~/.local/state}/owner-style-drafter`, never in this repository.

## Usage

```text
/owner-style-drafter [setup|learn|draft|feedback|policy|status|kill] [--contact ID] [--channel CH] [--mode draft|assisted_send|autonomous] [--topics a,b] [--erase ID|all]
```

## Parameters

| Param | Default | Effect |
|-------|---------|--------|
| mode word | `draft` | `setup` consent + config · `learn` build profiles from sent messages · `draft` write a reply · `feedback` record edits/rejections · `policy` explain the verdict · `status` show state · `kill` stop all sending |
| `--contact` | auto from the thread | local contact id from `contacts.yaml`; an unknown sender gets a new entry with category `unknown-first-contact` |
| `--channel` | auto from the thread | `gmail`, `whatsapp_personal`, `whatsapp_business`, `discord_user`, `discord_bot`, `slack_user`, `slack_internal_app`, `telegram_user_api`, `telegram_bot_api` |
| `--mode` | `draft` | requested send mode; the policy may downgrade it |
| `--topics` | detected | sensitive or commitment topics to pass to the policy |
| `--erase` | — | with `kill`: delete a contact's (or all) profiles, outbox, ledger lines, edits and the rules promoted from them; opt-outs and the last edit and contact ids (two numbers) stay |

## Examples

```text
/owner-style-drafter setup                         # explain, ask consent, create config from template
/owner-style-drafter learn --channel gmail         # profiles from sent mail only
/owner-style-drafter draft                         # draft a reply to the current thread
/owner-style-drafter policy --contact c-0002 --channel gmail --mode autonomous
/owner-style-drafter kill                          # every reply becomes a draft
```
