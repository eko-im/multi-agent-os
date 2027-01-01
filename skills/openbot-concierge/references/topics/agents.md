# Topic: agents and profiles

> Facts checked on **0.99.0** (2027-01-01). `docs/…`, `README.md`, `PRIVACY.md` and `SECURITY.md` are files of `openbot-hub/openbot` at the installed tag; `guides/…` is `https://openbot.run/guides/….md`. Confirm before you answer.

**Look first:** `openbot.list_agents`, `openbot.read_agent`, `openbot.tool_describe` for `create_agent` and `update_profile`.
**Docs:** `guides/openbot-101`, `docs/architecture/agents.md`, `README.md` (Local data), `docs/glossary.md`.

## Facts
- An agent keeps its workspace, conversations and identity after a restart and after a change of provider or model. The provider's internal session does not move with it (`guides/openbot-101`).
- An agent can create a teammate when the user asks. The new agent gets the access and Computer Use limits of the agent that creates it (`docs/architecture/agents.md`).
- **Publish agent** makes a link-only copy: instructions, skills and routines. It has no workspace files and no memories, and it is not a Marketplace listing. An account can have up to 5 published agents (`docs/architecture/agents.md`, Agent templates).
- **Server settings → Transfer** moves agents and server settings to another server in one `.zip`. OpenBot leaves out the secrets that it manages, such as API key values, sign-ins and tokens, and shared tables. Imported agents start at Workspace only, with Computer Use off (`docs/architecture/agents.md`, Instance transfer).
- Agents from Grok Bot and Hermes can be imported. The Grok Bot import does not copy chat history (`README.md`, `guides/import-hermes-agents`).

- **Copy to another server** has a **Chat history** switch, off at the start; it shows only when both sides can move chats (`docs/architecture/servers.md`).
- An agent may continue by itself to finish a request; turn off **Continue unfinished work** in agent settings → Advanced. **Compact chats at**, also there, limits chat length (`CHANGELOG.md`, 0.97.0).
- The automatic **Threads at the same time** limit on a desktop computer now follows its memory (16 GB: 16); before, it had none. A limit that the user chose stays (`CHANGELOG.md`, 0.99.0).
- An agent can continue, from the main chat, a thread that the user opened. On a joined server, update the server (`CHANGELOG.md`, 0.99.0).

## Traps
- A transfer file is still private: it can hold instructions, memories, chats, workspace files and the shared folder, and OpenBot cannot know that someone pasted a secret there. Check the content and keep the file safe.
- Deleting an agent also removes its workspace and the attachments it owns (`README.md`). Move what matters first.
- A published agent shows its instructions, skills, routines and the creator's account name to anyone with the link. Check for secrets and private details first.
