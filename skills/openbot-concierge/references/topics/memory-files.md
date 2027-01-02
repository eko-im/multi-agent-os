# Topic: memory, files and tables

> Facts checked on **0.99.0** (2027-01-01). `docs/…`, `README.md`, `PRIVACY.md` and `SECURITY.md` are files of `openbot-hub/openbot` at the installed tag; `guides/…` is `https://openbot.run/guides/….md`. Confirm before you answer.

**Look first:** `openbot.search_memories`, `openbot.list_tables`, `openbot.list_library_folders`.
**Docs:** `docs/architecture/providers.md` (Background memory review, Memory archive), `README.md` (Local data, Chat attachments), `PRIVACY.md`.

## Where things are
| What | Where (default) |
|---|---|
| files of one agent | `~/OpenBot/Agents/<agent-id>` |
| files for all agents | `~/OpenBot/Shared` |
| chats, agents, queues | `openbot.db` in the application data folder |
| tables of the agents | `~/OpenBot/Shared/Data/agent-data.db` |

## Facts
- A memory is active or archived. Only active ones count toward the limit. At the limit, OpenBot archives the least recently used memory that the agent saved itself, if it is not essential and the user did not choose how it is included; a search can bring it back. When no memory can move, the save is refused (`docs/architecture/providers.md`, Memory archive).
- Clearing the memories also deletes the archive (same section).
- Attachments: 100 MB for each file, 250 MB for each message, 50 files for each message, 10 on an older server (`README.md`).
- Chats, files and workspaces stay on the computer that runs OpenBot; the phone also keeps an encrypted copy of recent chats. The provider still receives messages and the context that it needs (`guides/openbot-101`).
- Exception: when an agent runs on another of the owner's computers (experimental), its workspace, the shared folder and prompt attachments are copied there, and stay until the user deletes them. That computer also keeps messages and output for a while (deleted a few minutes after the process ends, or after 24 hours when the home computer did not read them), plus Claude's own history of those chats, which stays until the user deletes the agent or its history (`PRIVACY.md`). See `servers.md`.

## Traps
- **Local-first is not offline.**
- The workspace folders alone cannot restore agents, chats and routines: the database is needed (`docs/TROUBLESHOOTING.md`).
- OpenBot can restore a missing `openbot.db` at start from its `kept-data` folder; this does not help if the whole data folder is gone, or on a disk format without hard links, such as exFAT. It is not a backup (`docs/TROUBLESHOOTING.md`).
- Never tell a user to delete, move or replace `openbot.db` to fix something.
- The exact memory limit is a setting of the installation: read it live.
