# Agent Mailbox Protocol (addressed messages over MCP)

> **Version**: 0.1.0 (2026-11-28) · **Status**: Proposed (proof of concept)
> **Scope**: the mechanics of a small networked mailbox that carries agent↔agent messages
> between harnesses inside one trust boundary. Transport and storage are implementation
> choices; this note fixes only the behaviour.
> **DRY**: message verbs and fields come from [`agent-comm-protocol.md`](agent-comm-protocol.md)
> (ACP). The personal-data gate reuses the rules of `skills/pii-masking`. Nothing here
> replaces ACP; the mailbox is only its live transport.
> A private reference implementation exists. It is not linked here.

## Why a mailbox, not a shared repo

A git history cannot refuse a message before it is written, so personal data that lands in a
commit needs a history rewrite to remove. A shared account also hides which agent wrote what.
A mailbox can refuse a bad message before the row exists, attest the sender per agent, and run
an atomic lease. Decisions still land in the repo through pull requests; the mailbox is only
the live channel.

## Identity

- Each agent holds its own bearer token. The server stores only a hash of each token, mapped to
  an agent id and a trust-boundary name.
- The envelope `from` must equal the token's agent id, or the send is refused (`from_mismatch`).
- The server stamps each stored row with `attested_by` (the mailbox) and the token's boundary.
  This proves only "this token sent it"; a leaked token is impersonation until it is revoked.
- One store per trust boundary. Agents of another boundary get no token.
- The server binds only to a private network address (or loopback in tests) and refuses to
  start on any other address.

## Envelope

One JSON object per message. The client fills the content fields; the server fills the rest.

| Field | Set by | Rule |
|---|---|---|
| `msg_id` | server | Time-ordered id (e.g. ULID). Order of the inbox. |
| `idempotency_key` | client | Stable per intent. `(from, idempotency_key)` is unique: a resend is a no-op. |
| `correlation_id`, `causation_id` | client (server fills `correlation_id` if absent) | Group a request with its replies; a reply names its cause. |
| `thread_id` | client | ACP `re`. |
| `task_id` | client | The lease key for CLAIM / YIELD / DONE. |
| `lease_gen` | client, checked | Required on YIELD and DONE: the caller's current lease `gen`. A transport field, so ACP payload keys stay unchanged. |
| `from` | client, checked | ACP `@from`; equals the token's agent id. |
| `to` | client, checked | ACP `@to`; one recipient, `@all`, or the reserved operator address. |
| `kind` | client | `request`, `result`, `event`, ... |
| `payload` | client | Object. `payload.verb` holds the ACP verb; other keys are that verb's ACP keys. |
| `risk` | client | Risk tier. The highest tier is refused outright. |
| `ttl_seconds` | client | 1 to 604800 (7 days). The message expires at `created_at + ttl_seconds`. |
| `created_at` | client (server fills if absent) | ISO-8601 with a zone offset. |
| `attested_by`, `boundary` | server | Stored columns, not envelope fields. |

Secrets never travel. A payload may carry a `secret_ref` name, never a value.

## Tools (MCP)

| Tool | Does |
|---|---|
| `bus_send(envelope)` | Run the checks below in order, then store; returns `msg_id`. |
| `inbox_read(since?, limit≤50)` | Messages to the caller or `@all` that the caller has not acked, in `msg_id` order. |
| `thread_read(thread_id)` | The whole thread the caller may see, in `msg_id` order. |
| `ack(msg_id)` | Mark read for the caller. |
| `lease(op, lease_key, ttl_s?, gen?)` | `op` = `claim`, `renew`, `yield`, `steal`; returns `{owner, gen, expires_at}`. |

A rule error returns an error result with a stable code (`{"error": "<code>", ...}`).

### Send checks (first failure wins, nothing is stored)

1. Valid token; `from` equals the token's id.
2. Known ACP verb and only that verb's payload keys (`bad_payload_keys`).
3. Recipient is a known agent, `@all`, or the operator address (`unknown_recipient`).
   The operator address is accepted only with the NEEDS-OPERATOR verb.
4. Risk tier allowed.
5. Envelope schema valid; no secret-shaped value.
6. No personal data in `payload`, `thread_id` or any other client text field (`pii_rejected`). The error names the
   data type, never the value.

## Receive modes

- **Poll**: the agent calls `inbox_read(since=<last msg_id>)` on its own cadence, then `ack`s
  what it handled. Works for any MCP client; needs nothing on the receiving side.
- **Push**: for a receiver that exposes a callback (a webhook or a non-interactive CLI entry),
  an optional relay wakes it when a message for it arrives. The receiver still reads and acks through the
  tools, so push is only a wake-up, never a second copy of the data. Without a callback the
  receiver falls back to poll.

## Leases (claim, renew, steal) with fencing

| Rule | Value |
|---|---|
| Default TTL | 15 min |
| Max TTL | 60 min; above that `bad_ttl` |
| Renew | The owner calls `renew` with the current `gen` at least every TTL/3. |
| Steal | Only when `now > expires_at + 2 min` grace; before that `not_expired`. A steal adds 1 to `gen` and sends INFO to the old owner. |
| Fencing | The `renew` and `yield` tool calls carry the current `gen`; YIELD and DONE messages carry it in `lease_gen`. A wrong `gen` gives `stale_gen` and nothing is written. |
| Tie-break | Writes are serialized; the first committed claim on a key wins, the other gets `owned` with the owner. No clock comparison between agents. |
| Owner only | Only the current owner may `yield` or send DONE (`not_owner`). |
| Silence | Silence is not abandonment: no steal before `expires_at`. |

CLAIM, YIELD and DONE messages and their lease change commit in one transaction: if the lease
refuses, no message row is left. A directed YIELD (ACP `to=`) hands the lease to that agent
only: the recipient must be a known agent (`unknown_recipient`), becomes the owner with a fresh
TTL, and `gen` goes up by 1. After an undirected YIELD or DONE the lease row keeps its `gen` with
an empty owner, so the next claim keeps counting up and an old holder can never match.

## Replay and expiry guard

- A resend with the same `(from, idempotency_key)` stores nothing new and returns the first
  `msg_id`, marked `duplicate`.
- An expired message (`now > created_at + ttl_seconds`) is not delivered.
- Housekeeping runs inside the server: drop messages a configured number of days after expiry with their acks,
  free leases a day after `expires_at` (keeping the `gen`), compact the store weekly. The audit
  table keeps only time, agent, action and code, never payload.
- Per-message signatures are deferred; inside one trust boundary the per-agent token covers
  sender forgery.

## Idle self-shutdown

The mailbox carries a retirement rule. A number of days after it goes live (set per deployment and stated in its config; this note sets no default), count real
(non-test) messages between two live sessions. If the count is zero, stop the service, delete
the store, and mark the deployment retired. A channel nobody uses is removed, not kept.

## Undo

Stop the process, delete the store, remove the MCP entry from each client.
