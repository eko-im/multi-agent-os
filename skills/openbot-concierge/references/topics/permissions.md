# Topic: permissions and approvals

> Facts checked on **0.98.1** (2026-12-31). `docs/…`, `README.md`, `PRIVACY.md` and `SECURITY.md` are files of `openbot-hub/openbot` at the installed tag; `guides/…` is `https://openbot.run/guides/….md`. Confirm before you answer.

**Look first:** `openbot.read_agent` (`access`, `permissionLevels`), `openbot.show_setting` with "access".
**Docs:** `guides/openbot-101` (Choose your agent's permissions), `SECURITY.md`, `docs/architecture/agents.md`.

## Facts
- Three levels, in agent settings → **Permissions**: **Workspace only**, **Ask first**, **Full access**. The choices depend on the provider and the operating system. The default is Full access (`README.md`, `SECURITY.md`), but an agent that another agent creates gets the limits of its creator.
- Workspace only limits **file changes** to the workspace, the shared folder, temporary folders and folders that the user allowed. It does not block all reads, and it does not block the network (`guides/openbot-101`).
- Computer Use has its own switch. Computer Use and the OpenBot browser are not limited to the workspace (`guides/openbot-101`).
- An agent can only restrict access. Only the user widens it, or moves an agent between Ask first and Full access (`docs/architecture/agents.md`).
- **People:** Server settings → Permissions gives each role No access, Can view, Can chat or Can manage for each agent. Only the owner or an admin sets it. Owners and admins always have Can manage, and a new agent is open to every member until an admin closes it (`docs/architecture/servers.md`, `agent-access-v1`). That file still calls the page "Roles"; it was renamed to Permissions in 0.66.0 (`CHANGELOG.md`).

- The sidebar's **Needs you** lists the questions and approvals that wait on the server (`CHANGELOG.md`, 0.97.0).
- One exception to CRM approvals: an agent given **Edit customers** (CRM → Suggestions) adds and changes customers without asking; plans, payments and hidden fields still wait (`CHANGELOG.md`, 0.98.0).

## Traps
- Before 0.97.0 a duplicate of an **Ask first** agent got **Full access**. Check old copies (`CHANGELOG.md`, 0.97.0).
- OpenBot is not a sandbox. `SECURITY.md` says that full local access is documented behavior. For real isolation, use a separate OS account or a separate computer (`docs/openbot-mcp.md`).
- "Workspace only" is often read as "cannot read my files". That is wrong.
- Workspace only limits file changes, not what a connected app does in its own service. The level also changes who is asked: the docs describe an approval card for tools of MCP servers at Workspace only and Ask first, and none at Full access (`docs/architecture/computer-use.md`; written for Codex, so confirm it for another provider).
