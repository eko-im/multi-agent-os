# Topic: routines, webhooks, workflows and local scripts

> Facts checked on **0.96.9** (2026-12-28). `docs/…`, `README.md`, `PRIVACY.md` and `SECURITY.md` are files of `openbot-hub/openbot` at the installed tag; `guides/…` is `https://openbot.run/guides/….md`. Confirm before you answer.

**Look first:** `openbot.list_routines`, `openbot.list_workflows`, `openbot.tool_describe` for `create_routine` and `create_webhook_routine`.
**Docs:** `docs/architecture/agents.md` (Routine…, Workflows), `docs/webhooks.md`, `docs/automation.md`.

## Pick one
| Need | Use |
|---|---|
| one agent or channel, on a schedule | routine |
| one agent or channel, when a service sends an event | webhook routine |
| several steps, agents, conditions or approvals | workflow |
| a script on the same computer wakes an agent | Local scripts (agent settings → Permissions, off by default) |

## Facts
- **To create one:** ask the agent in its chat, with the time and the time zone (`create_routine` has hourly, daily, weekdays, weekly, monthly, interval, advanced, custom and once), or open the agent settings → **Routines**.
- The computer that runs OpenBot must be available when a routine runs (`guides/openbot-101`). A run that came due while OpenBot was closed is **skipped** by default; a one-time routine runs when OpenBot opens (`openbot.create_routine`, `missedPolicy`).
- A **scheduled** run can start with a **check script** that ends it with no model turn when nothing is new. Manual, test and webhook runs skip the script. Only the agent sets it; an owner or admin can remove it (`docs/architecture/agents.md`, Routine check scripts).
- After three provider failures in a row, the chat gets a warning. The routine stays on (`docs/architecture/agents.md`, Failed routine runs).
- A one-time routine does not keep an end time (`docs/architecture/agents.md`, Routine end times).
- Webhooks: at most 64 webhook routines for each host; the signing secret is shown one time; only the owner or an admin manages them (`docs/webhooks.md`).

## Webhook answers
| Code | Meaning |
|---|---|
| 202 | saved, or ignored by a filter or a paused routine. **Not** "the run is complete" |
| 200 | the routine already has this delivery ID. For Standard Webhooks and URL-token senders, also a newly saved event |
| 401 | signature, header or clock (5 minutes) |
| 413 | body over 512 KiB (64 KiB on an older server), or instruction plus event over 100,000 characters |
| 503 | the host is offline or busy, or the relay does not know the route, or the secret cannot be read. Send again later with the same delivery ID; the relay keeps nothing. It also starts a hosted server that sleeps |
| 504 | the host did not answer in time and may have started the run. Send again with the same delivery ID |

The full table is in `docs/webhooks.md`, Responses.

## Traps
- Any process of the same OS user can read the Local scripts token, and a script can answer approvals (`docs/automation.md`, Security).
- A webhook URL "with secret" is a password.
