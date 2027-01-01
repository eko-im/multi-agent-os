# Topic: servers, phone and Server Links

> Facts checked on **0.99.0** (2027-01-01). `docs/…`, `README.md`, `PRIVACY.md` and `SECURITY.md` are files of `openbot-hub/openbot` at the installed tag; `guides/…` is `https://openbot.run/guides/….md`. Confirm before you answer.

**Look first:** `openbot version`, `openbot.show_setting` with "server links" or "publish server".
**Docs:** `docs/self-hosted-server.md`, `docs/docker.md`, `docs/hosted-servers.md`, `docs/web-client.md`, `guides/install-openbot-vps`, `guides/server-links`, `guides/openbot-hosted-servers`.

## Options
| Option | Who keeps it running |
|---|---|
| desktop app, published | the user; the computer must stay on and awake |
| self-hosted: Ubuntu 24.04 or 26.04 with systemd, or Docker | the user |
| hosted server | OpenBot; AI models are not included |

## Facts
- `sudo openbot update` installs the newest release now. The automatic update switch of a self-hosted server is **off by default** (`docs/self-hosted-server.md`).
- An older OpenBot cannot open data that a newer one changed. The installer refuses a downgrade (`docs/self-hosted-server.md`).
- Server updates follow a staged rollout; `sudo openbot update` or Server Settings → Updates takes a rolling-out release at once unless it is paused. The desktop app installs updates by itself while the computer is idle; turn that off in Settings → Updates (`CHANGELOG.md`, 0.97.0 and 0.98.0).
- A message to an offline joined server waits on the sender's desktop or web app and goes out when the server is back; after 24 hours it needs "Send now" (`CHANGELOG.md`, 0.97.0).
- Members of a self-hosted server with no hosted plan or custom limit: one for each license the owner bought, at least 3 (`docs/architecture/servers.md`, Licensed seats). On a self-hosted Team organization server, a guest licensed by another organization does not count against that limit; hosted plan limits count guests. Organization rules: `pricing-license.md`.
- **Experimental, 0.99.0:** an agent can run Claude or ChatGPT on another computer that the user owns: add it in Server Settings > Sharing, then select it under Effort in the chat's model picker. It uses that computer's shell and AI sign-in; both need 0.99.0. The chat database and memories stay home. Agent files, the shared folder and prompt attachments are copied, and the other computer also keeps messages and output for a while, plus Claude's own history of those chats (`PRIVACY.md`) (`CHANGELOG.md`, 0.99.0).
- OpenBot can install itself on a VPS over SSH: **New server on another computer** → **Install over SSH** (`CHANGELOG.md`, 0.99.0).
- A server has at most 100 agents by default; an owner or admin can choose up to 500 (`docs/self-hosted-server.md`, Memory).
- Phone: sign in with the account e-mail, or scan the code of `openbot mobile-connect`, valid for two minutes (`docs/self-hosted-server.md`, Phone app).
- **Server Links:** Server settings → MCP access → Server links. One account must own **both** servers; being an admin is not enough. No key or public address is needed (`guides/server-links`).
- Server of another person or company: a **New connection** key instead, limited to chosen agents (`guides/server-links`).

## Traps
- A link is broad and works both ways: chats, memories, routines, tables and administration of every agent that is not hidden. Link only servers that you trust equally.
- Files through a link are small: the whole request must fit in 512 KiB.
- Uninstall keeps the data **and** the keyring that opens it. Keep both or delete both.
- Read "Not confirmed" in `docs/self-hosted-server.md` before you promise a platform: Debian and the full install on Ubuntu 26.04 are listed there. Docker on a Debian 13 host also has unconfirmed reports of `Permission denied` (`docs/docker.md`).
