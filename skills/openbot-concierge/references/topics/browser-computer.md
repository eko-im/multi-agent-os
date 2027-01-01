# Topic: browser, Computer Use and Glide

> Facts checked on **0.99.0** (2027-01-01). `docs/…`, `README.md`, `PRIVACY.md` and `SECURITY.md` are files of `openbot-hub/openbot` at the installed tag; `guides/…` is `https://openbot.run/guides/….md`. Confirm before you answer.

**Look first:** `openbot.read_agent` (`computerUse`, `browserProfile`), `openbot.show_setting` with "computer use", `openbot_browser.list_tabs`.
**Docs:** `PRIVACY.md` (Chrome extension), `docs/architecture/browser.md`, `docs/architecture/computer-use.md`, `docs/architecture/integrations.md` (Agents on the member's computer), `docs/TROUBLESHOOTING.md`.

## Which one
| Need | Use |
|---|---|
| a website | the OpenBot browser; its sign-ins stay |
| a site where the user is signed in to Chrome | the Chrome extension with **Share browser tabs** |
| another app on the computer | Computer Use (its own switch for each agent) |
| talk to the screen and control apps without a chat agent | **Glide** (`Control+Space` on Mac, `Ctrl+Space` on Windows and Linux; **Settings → Glide**) |
| the user's computer, when the agent runs on a server | Server settings → General → **Share this computer with agents**, off by default |
| a site that refuses the server's address | **Browse through my computer** (agent settings → Browser, or Server settings → Browser profiles) |

## Facts
- The user can take over the browser for a step that needs a person, such as a passkey or an unsolved CAPTCHA (`docs/architecture/browser.md`).
- An agent can turn Computer Use off, but only the user turns it on (`docs/architecture/agents.md`).
- Computer Use needs Screen Recording and Accessibility on macOS. Windows and Linux ask for no permission (`docs/TROUBLESHOOTING.md`).
- On Linux, X11 is the fully supported session for Computer Use (`docs/TROUBLESHOOTING.md`). Remote desktop works on x64 and arm64 in an X11 session, not under Wayland (`README.md`).

- Glide is not governed by an agent's Computer Use switch. The first time, listening and screen control wait for **Start Glide**; later openings follow **Share the screen** (on by default) with no new prompt, changed in Settings → Glide. It asks first before it sends, pays or deletes for good. On a joined server, update the server and the app (`PRIVACY.md`, Glide; `README.md`; `docs/architecture/computer-use.md`).
- Glide cannot control OpenBot, password managers, terminals or system settings; the user does that step (`CHANGELOG.md`, 0.99.0).
- A shared computer serves only the member's own messages, unless the member chooses agents under **Use without my message** (off by default): then also in routines, channels, for other agents and other members. Work that starts from an email, webhook, script, MCP client or outside chat still cannot use it, nor can a routine or workflow that such work created or changed. With nobody at the computer, it also needs **Full access**. App and server need 0.99.0 (`CHANGELOG.md`, 0.99.0; `docs/architecture/integrations.md`).
- **Browse through my computer** applies to **all** agents of that server, while that computer's OpenBot is open; otherwise the server's connection is used. A browser profile with its own proxy keeps it (`docs/architecture/browser.md`, Computer for all profiles).
- Computer Use can also use the user's open Chrome profiles (**Use signed-in browser profiles** in Settings → Computer Use, on by default), once the user turns on remote debugging in the browser and accepts the connection. The extension limits below do not cover this path (`PRIVACY.md`).

## Traps
- With **Share the screen** on, Glide can see the whole display, and the pictures go to the server and the model provider (`PRIVACY.md`, Glide).
- A server has a data-center address, and some sites refuse a sign-in from it. That is the site's decision; browsing through the user's computer can help, with no promise.
- Computer Use and remote desktop were **not tested** by the project inside the Docker container (`docs/docker.md`, Limits).
- The Chrome extension serves only a message that the user sends. A routine, another agent, a chat app such as WhatsApp or an in-app channel does not reach the user's Chrome, and tabs that are already open are usable only from the side panel (`PRIVACY.md`).
- Agents that share a browser profile share its sign-ins.
