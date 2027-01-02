# Topic: Marketplace, apps and MCP

> Facts checked on **0.99.0** (2027-01-01). `docs/…`, `README.md`, `PRIVACY.md` and `SECURITY.md` are files of `openbot-hub/openbot` at the installed tag; `guides/…` is `https://openbot.run/guides/….md`. Confirm before you answer.

**Look first:** `openbot.list_mcp_servers`, `openbot.test_mcp_server`, `openbot.suggest_marketplace_app` (an unknown name returns the list of apps).
**Docs:** `guides/openbot-marketplace`, `docs/architecture/integrations.md`, `docs/architecture/skills-and-plugins.md`, `docs/openbot-mcp.md`, `docs/openbot-mcp-remote.md`.

## Two directions, often confused
| The user wants | Where |
|---|---|
| OpenBot agents **use** an outside service | Marketplace → **Apps**, or **Add custom** for an own MCP server |
| An outside app **uses** OpenBot agents | Server settings → **MCP access → New connection** (off by default) |

## Facts
- An MCP server that an owner or admin adds goes to every agent by default, also to future ones. One that a member adds goes only to the agents that the member manages at that time. Exception: one that an **agent** adds for a member goes to every agent (same file, "Not covered"), so check the list after it. An owner or admin limits it to chosen agents on the app's Marketplace page (`docs/architecture/integrations.md`, Who gets each MCP server).
- A server keeps up to 100 MCP servers; disabled ones count (`docs/architecture/integrations.md`).
- An app that signs in with a browser on a fixed address can have more than one account (same file).
- An MCP access key is shown **once**. To change its permissions, revoke it and create another (`docs/openbot-mcp.md`).
- The public HTTPS address passes through OpenBot's relay, which can read requests in transit and does not store them (`docs/openbot-mcp-remote.md`).

- A Notion Custom Agent can call OpenBot agents through an **MCP access** key (`docs/openbot-mcp-remote.md`, Use OpenBot from Notion Custom Agents).
- **Google Search Console** is an app under Marketplace → Apps; agents only read. A joined server needs 0.99.0 (`CHANGELOG.md`, 0.99.0).
- A task that an agent gives to another model can use the agent's connected apps, under its access and approval settings; if the agent asks before it uses an app, a model that cannot ask gets no apps (`CHANGELOG.md`, 0.99.0).

## Traps
- There is no access rule for each **tool** of an MCP server, only for the whole server (`docs/architecture/integrations.md`, "Not covered").
- A task that comes in through MCP never gets Computer Use. Its connected apps need the key option **Use agents' connected apps** (`docs/openbot-mcp-remote.md`; `CHANGELOG.md`, 0.98.0). `docs/openbot-mcp.md` still says that such a task gets no MCP servers or apps: say that the docs disagree. Custom MCP servers under that option: NOT VERIFIED.
- A plugin link opens the listing. It installs nothing by itself.
