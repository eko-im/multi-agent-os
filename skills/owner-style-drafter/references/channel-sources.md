# Channels: read, style source and send ceiling

This skill does not call any API. Transport is the messenger skill for the channel. The table
mirrors `CHANNELS` in `scripts/disclosure_policy.py`; the script is the source of truth.

| Channel id | Transport skill | Highest send mode | Style source |
|---|---|---|---|
| `gmail`, `email` | `email-messenger`, `use-spark`, `mail-triage-loop` | autonomous (opt-in) | owner's sent mail only; Gmail-derived data kept ≤`retention.gmail_days` (default 30) days: `draft` skips older exemplars/features by `learned_at` and prompts a relearn |
| `whatsapp_personal` | `whatsapp-messenger` (linked-device read) | **draft** | manual export by the owner only (platform terms not verified for this use) |
| `whatsapp_business` | `whatsapp-messenger` (official Cloud API) | autonomous (opt-in, AI ancillary) | owner's sent messages |
| `discord_user` | `discord-messenger` | **draft** (self-bots are banned) | official data package exported by the owner |
| `discord_bot` | `discord-messenger` | autonomous (opt-in) | none (a bot's messages are not the owner's voice) |
| `slack_user` | `slack-messenger` | **draft** | only with the workspace's approval |
| `slack_internal_app` | `slack-messenger` | assisted_send | only with the workspace's approval; bulk export forbidden |
| `telegram_user_api` | `telegram-messenger` | **draft** | **blocked** |
| `telegram_bot_api` | `telegram-messenger` | autonomous (opt-in) | none |

## Rules

- Read the latest thread before drafting, through the same transport that would send it.
- Fetch only the owner's **sent** messages for learning. Quotes, forwards and other people's
  signatures are stripped by `scripts/redact.py`.
- `manual export only`, `official data package` and workspace-approval sources stay blocked
  until the channel is listed in `style.approved_sources`.
- Autonomous also depends on the category: see the last column of the matrix in
  `disclosure-policy.md` (for example, partner-spouse only on mail).
- If the transport skill is not installed, the output is a draft the owner copies by hand.
- Sending in `assisted_send` or `autonomous` happens only after `disclosure_policy.py` exits 0
  for that mode, and only through the transport skill's own confirmed send path.
