# Topic: providers, models, accounts and quota

> Facts checked on **0.99.0** (2027-01-01). `docs/…`, `README.md`, `PRIVACY.md` and `SECURITY.md` are files of `openbot-hub/openbot` at the installed tag; `guides/…` is `https://openbot.run/guides/….md`. Confirm before you answer.

**Look first:** `openbot.list_models` (models, efforts, accounts), `openbot.read_usage`, `openbot.show_setting` with "backup models".
**Docs:** `docs/architecture/providers.md`, `docs/provider-terms.md`, `README.md` (Agent setup), `https://openbot.run/llms.txt` (Providers).

## Facts
- OpenBot sells no model. Each agent uses a plan or a key that the user already has, or an own OpenAI-compatible endpoint (`llms.txt`).
- **Backup models:** an ordered list of at most 8. When it is automatic, the agent moves on a usage limit, or on an early provider error, and returns when the hold ends (`docs/architecture/providers.md`, Backup models and failover).
- "Switch at" (1 to 50 percent left) moves the agent before the limit. It works only with the automatic list, and it is checked between turns, so one long turn can still reach the limit (same section).
- **Copy to agents on {model}** copies the backup list to agents with the same provider and model; an agent can also set it for several agents (`docs/architecture/providers.md`, Backup models and failover).
- The user can ask an agent in chat to change its model or provider; it applies from the next turn (`CHANGELOG.md`, 0.97.0).
- A provider can keep up to 100 accounts. A pool uses **Fill first** by default, or **Spread** (`docs/architecture/providers.md`, account pool).
- Gemini: a Google sign-in is for interactive sessions; automated tasks need a Gemini API key (`llms.txt`).
- Claude Opus missing on a Max or Ultra plan is fixed in 0.99.0. An agent that had already moved to another model must select Opus again. On a joined server, update the server (`CHANGELOG.md`, 0.99.0).

## Traps
- On Windows and Linux, a Workspace only agent skips a backup on a provider that the host cannot confine (`docs/architecture/providers.md`).
- Whether a subscription may be used this way is decided by the **provider**, not by OpenBot. `docs/provider-terms.md` says that Anthropic has not confirmed subscription sign-in through OpenBot, and rates team use of one person's plan as high risk. Quote that status; do not give legal advice.
- Do not list model names from memory or from this file.
