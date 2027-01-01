# Topic: Vault and secrets

> Facts checked on **0.99.0** (2027-01-01). `docs/…`, `README.md`, `PRIVACY.md` and `SECURITY.md` are files of `openbot-hub/openbot` at the installed tag; `guides/…` is `https://openbot.run/guides/….md`. Confirm before you answer.

**Look first:** `openbot.show_setting` with "vault"; `openbot.tool_describe` for `request_api_key` and `save_api_key`. Never call a tool that lists or returns secrets in order to answer a question.
**Docs:** `PRIVACY.md` (the Vault), `docs/architecture/skills-and-plugins.md` (API keys), `docs/architecture/browser.md` (Secure browser authentication, Card payments).

## Facts
- Server settings → **Vault** holds logins, cards, contact info and API keys, encrypted by the operating system's secret storage. On Linux with no keyring, OpenBot uses its own key file. Only the owner or an admin opens it (`PRIVACY.md`).
- An agent gets login sites and usernames, card names with the last four digits and expiry, and contact info. It never gets a password, a card number, a security code or a two-step key; OpenBot types those into the page (`PRIVACY.md`).
- API keys are different: an agent gets the **path of a file** with the key, so that its commands can use it (`PRIVACY.md`). Since 0.99.0, choosing an agent for a key writes its file at once; on a server, update the server (`CHANGELOG.md`, 0.99.0).
- 1Password, Bitwarden and Proton Pass can share logins (`docs/architecture/integrations.md`).
- A card can have a limit for each payment and for each day. Without limits, each payment asks, and the first use of a card on a site always waits for the owner (`docs/architecture/browser.md`, Card payments; `PRIVACY.md`).

- Redaction has gaps: OpenBot masks a login password in chats, logs and exports only once it has filled it (or typed and saved it), and only until it stops. Values shorter than 4 characters stay visible; those of 4 to 7 digits are masked only beside words like "PIN" or "password" (`PRIVACY.md`).

## Traps
- **"Only this agent" is not a wall.** All agents run as the same system user, so every agent on the server can read the key files of the others. The choice controls who is *given* the key (`PRIVACY.md`). For separation, use another server or OS account.
- The card amount is what the agent says. OpenBot does not compare it with the page: the only hard limit is at the bank.
- With no approval, an agent can change contact info, the username of a login, and the name, expiry and billing address of a card, and can delete items other than API keys. The chat shows each change (`PRIVACY.md`).
- A Marketplace app does not read the Vault. Its key goes in the app's own page.
- Never ask for a secret in chat. Point to the Vault or to the secure card.
