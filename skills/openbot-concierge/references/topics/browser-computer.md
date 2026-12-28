# Topic: browser and Computer Use

> Facts checked on **0.96.9** (2026-12-28). `docs/…`, `README.md`, `PRIVACY.md` and `SECURITY.md` are files of `openbot-hub/openbot` at the installed tag; `guides/…` is `https://openbot.run/guides/….md`. Confirm before you answer.

**Look first:** `openbot.read_agent` (`computerUse`, `browserProfile`), `openbot.show_setting` with "computer use", `openbot_browser.list_tabs`.
**Docs:** `PRIVACY.md` (Chrome extension), `docs/architecture/browser.md`, `docs/architecture/computer-use.md`, `docs/architecture/integrations.md` (Agents on the member's computer), `docs/TROUBLESHOOTING.md`.

## Which one
| Need | Use |
|---|---|
| a website | the OpenBot browser; its sign-ins stay |
| a site where the user is signed in to Chrome | the Chrome extension with **Share browser tabs** |
| another app on the computer | Computer Use (its own switch for each agent) |
| the user's computer, when the agent runs on a server | Server settings → General → **Share this computer with agents**, off by default |

## Facts
- The user can take over the browser for a step that needs a person, such as a passkey or an unsolved CAPTCHA (`docs/architecture/browser.md`).
- An agent can turn Computer Use off, but only the user turns it on (`docs/architecture/agents.md`).
- Computer Use needs Screen Recording and Accessibility on macOS. Windows and Linux ask for no permission (`docs/TROUBLESHOOTING.md`).
- On Linux, X11 is the fully supported session for Computer Use (`docs/TROUBLESHOOTING.md`). Remote desktop does not work under Wayland, and the arm64 AppImage does not include it (`README.md`).

## Traps
- A server has a data-center address, and some sites refuse a sign-in from it. That is the site's decision.
- Computer Use and remote desktop were **not tested** by the project inside the Docker container (`docs/docker.md`, Limits).
- The Chrome extension serves only a message that the user sends. A routine, another agent, a chat app such as WhatsApp or an in-app channel does not reach the user's Chrome, and tabs that are already open are usable only from the side panel (`PRIVACY.md`).
- Agents that share a browser profile share its sign-ins.
