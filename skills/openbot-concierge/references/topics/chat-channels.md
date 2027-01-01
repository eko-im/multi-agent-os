# Topic: chat channels

> Facts checked on **0.99.0** (2027-01-01). `docs/…`, `README.md`, `PRIVACY.md` and `SECURITY.md` are files of `openbot-hub/openbot` at the installed tag; `guides/…` is `https://openbot.run/guides/….md`. Confirm before you answer.

**Look first:** `openbot.messaging_list_places` (what is connected), `openbot.list_channels` (in-app channels), `openbot.suggest_marketplace_app` with the platform.
**Docs:** `docs/messaging.md`, `guides/whatsapp-ai-agent`, `docs/architecture/channels-and-messaging.md`.

## Supported today
Slack, Discord, Telegram and WhatsApp (`docs/messaging.md`). Anything else is not a messaging connection: check the Marketplace for an app before you say no.

| | Starts a conversation | Watch out |
|---|---|---|
| Slack | mention, or direct message | joins every public channel; a private one needs `/invite` |
| Discord | mention in a server channel | a direct message gets only a fixed answer; needs **Manage Server** to connect |
| Telegram | mention, reply, or direct chat | the group must be linked from OpenBot; updates that arrive while the computer is off are lost |
| WhatsApp, agent key | the owner writes to the agent | **no groups**; official platform |
| WhatsApp, linked number | contacts and groups that you allow | **unofficial client: WhatsApp can restrict or block the number**; the phone app links with a pairing code only |

## Facts
- The computer that keeps the chats must be on; another computer that only runs an agent is not enough. A hosted server that sleeps starts for a Slack, Discord or Telegram message, but **not** for WhatsApp (`docs/messaging.md`, Limits).
- One workspace, Discord server or Telegram chat answers to one OpenBot server.
- Only the person who made the request can approve it in the chat platform; the OpenBot host always can.
- Any agent can post to a connected place, also from a routine, with `messaging_post`. There is no list of allowed channels and no approval (`docs/messaging.md`, Posts that an agent sends).
- A routine's answer also goes to a chat when the user selects it in **Send answers to**; an agent cannot set it (same section).
- An approval too long for one message offers only **Deny** in the chat app; allow it in OpenBot (`docs/messaging.md`).
- A WhatsApp voice message reaches the agent as the audio file plus its text, transcribed by a speech model installed on the host; when there is no text, the agent gets the file and the reason (`docs/messaging.md`, Voice messages as text).
- WhatsApp removes a linked number after about 30 days with OpenBot not running (a running one shows it online once a day), or about 14 days with the phone unused (`docs/messaging.md`).

## Traps
- Anyone who can post in the workspace, guests included, can give the agents work, with the permissions that the agents have. On Discord, **Who can use OpenBot** can limit this to roles.
- A question that the agent asks is answered in OpenBot. Slack shows nothing for it.
