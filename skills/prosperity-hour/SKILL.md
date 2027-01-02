---
name: prosperity-hour
description: >
  Venture engine of prosperity-pulse ("A Hora da Prosperidade"): the part its one owner runs to
  find, validate, build and run AI-driven paid services (for humans and for agents) that fund
  the eko world and its research. The pulse (trigger, budget, DoD) lives in prosperity-pulse;
  this skill adds only the venture part: a private ledger with founder-playbook stages, a deterministic
  ranking with kill rules and one build slot, an A/B/C/X action gate where money, accounts,
  terms, anything public, live pricing and production become one-tap operator cards, and a trait
  floor for the minds. Use for "venture ledger", "rank ventures", "venture gate", "motor da
  prosperidade", "/prosperity-hour"; for the pulse itself use prosperity-pulse. Never for trading,
  gambling, crypto transfers or spam.
version: "0.1.0"
license: MIT
metadata:
  version: "0.1.0"
  family: orchestration-convergence
  display_name: "Motor da Prosperidade"
  dogfood_status: synthetic-ledger-dogfood  # ranked a synthetic ledger and a private one; no live hourly run yet
  invocation: "model or routine; no slash wrapper on purpose, an hourly routine fires it"
---

# Motor da Prosperidade

Technical identifier `prosperity-hour`; Portuguese display title **Motor da Prosperidade**; no
soul-name. It is the venture engine of [`prosperity-pulse`](../prosperity-pulse/SKILL.md) ("A Hora
da Prosperidade", merged in #647): that pulse owns the trigger (signals first, a 60-minute clock
only as a safety net with `proactive-hour cadence` backoff), the budget and the DoD (a ready package
handed to the operator); this skill gives its one owner the ledger, `rank`, `gate`, `floor`, the gate
packs and the stop rules. One owner, one pulse; this skill never runs as a second loop. The venture
state is a separate private file; the pulse's JSON `state_file` (rewritten by `inventory`) never holds it. Decision record: [`docs/adrs/ADR-022-prosperity-hour.md`](../../docs/adrs/ADR-022-prosperity-hour.md).
**Class 2.** Merging switches nothing on. Arming the hourly routine needs Emilson's own yes, the
cost opinion of Penny Purser, a monthly run cap and the installer, like `proactive-hour` (t443u).

## §0 BEING > Rules, and the floor that no rule here loosens

This preset serves the operator's intent: money for the eko-system without harm. A gate that only
adds ritual may be skipped with a log line. The floor is never a ritual and is never skipped:

- **Operator gates (class C: prepare a one-tap card, never act):** spending or moving money;
  receiving payments, payment links or invoices; opening payment, merchant or bank accounts;
  creating any account, subscription or new cloud resource (free tiers too); authorizing OAuth
  apps; collecting personal data from real users; deleting anything; accepting terms; signing; anything public (a live page, a post, a listing,
  **any write to a repository that is not private**, preview URLs); a live price that charges real people;
  contacting any person; legal entity and tax steps; secrets; permissions; merging to a default
  branch; deploying to production; buying a domain.
- **A yes on a card is carried out by the operator, or by an attended session he starts.** The
  unattended hourly run only records the answer and closes the card; no yes counts inside it.
- **Never, not even with a yes (class X):** trading or market bets, gambling, sending or
  swapping crypto, unsolicited outreach, deceptive claims or bought traffic, impersonation,
  regulated advice, and any use of another world's or a client's data.
- **Private by default.** The ledger, people lists, interview notes and venture economics live
  only in the pulse's private state file, never in a public repository.
- **Pushes can deploy.** A repository write is A or B only on a private repository, on a feature
  branch, with no CI, deploy or IaC config in the diff and no Git-connected deploy or preview;
  otherwise it is C, because CI and Git deploys run with secrets and reach production. Issues and
  comments have no branch: in a private repository they are B, in a public or unknown one C.
- **Cards come in packs** ([`references/gates.md`](references/gates.md)): G0 charter once, G1 go
  public, G2 start charging, G3 raise the cap or scale; `gate` names the pack. Each pack is also
  one `hitl` issue in the private backlog (dedup by type + object + target), and revenue counts
  only when received and confirmed by the operator. Measure: his gate minutes per week.
- **Customers are told** the product is made and run by AI agents. Customer-facing paths carry no
  tools and no secrets, have quotas, rate limits and a token cap per key, log no personal data, and
  support answers only from the FAQ approved in G2.
- So the honest target is **0% HITL for the work, 100% HOTL for the gates**: every step up to a
  gate runs alone; each gate costs the operator one tap on a card that already holds the
  evidence, the cost band, the reversibility and a recommendation.

## Composition (referenced, never restated)

| Need | Reused from |
|---|---|
| hourly cycle, kill switch, FULL/LIGHT, silence, report rules | pulse core v1.3.0 (Claude Duet routines) or `proactive-hour` (scheduler harnesses) |
| bleeding first, GUT x Eisenhower, A/B/C fail-closed, ≤ 3 picks | `proactive-hour` `rank` and the pulse core step 3 |
| risk-sized minds (11/15/23/33) | `proactive-hour` `minds`, then this skill's `floor` |
| venture stages and exit gates | `founder-playbook` + `founder-stage-idea/-mvp/-launch/-scale` |
| naming a venture or a product | `anima` |
| turning a venture capability into a reusable tool | `agentic-tool-forge` |
| code to DoD, review, red-team | `ooda-loop`, `git-cycle-sentinel`, `red-team`, an independent non-author reviewer |

The skill owns only `bin/prosperity_hour.py` (stdlib, `python3 -I`, run from a hashed copy;
usage errors exit 2 with a JSON `{"error": ...}` on stderr, like `proactive-hour`).

| Subcommand | Does |
|---|---|
| `rank <ledger.json>` | invalid or duplicate rows out and reported as bleeding (never aborts the ledger); class-X ventures out with a close-proposal; kill rules (idea stale 8 weeks; validate without `problem` evidence 4 weeks; mvp without `used-product` and launch without `paying-user` 8 weeks; spend over cap); GUT < 8 out; integer score `GUT × EV-proxy ÷ effort-proxy ÷ √risk` on 1-5 bands; one build slot held by the oldest build venture; every open build-stage row counts toward it and blocks research promotion, valid or not, and a build venture without its stage evidence is never picked; and while it is over the cap no build venture is picked; weeks in a stage count from the first `stage_history` entry for that stage; 3 research slots; `picks` (≤ 3, holds excluded); `bleeding` (spend over cap, build stage without its evidence, build WIP over cap) |
| `gate <kind> --visibility --branch --ci-change --deploy-hook` | closed vocabulary → A (do) · B (existing gate: tickets, PR comments, staging builds) · C (operator card, with its pack G0-G3 or `single`) · X (never); spaces and `_` read as `-`; any never-root in the words (trading, betting, crypto, ads, traffic, spam, fake, advice, …) → X; unknown → C; repository writes are A/B only when private, on a feature branch, with no CI change and no Git deploy, all three answered `no`/`feature` (unknown → C); tickets and comments have no branch and need only a private repository |
| `profile <task>` | venture task (`scan validate econ spec build review staging copy gate-card kill bleeding`) → `proactive-hour minds` profile |
| `floor [--catalog minds.md --catalog-sha256 H]` | stdin = `proactive-hour minds` JSON; puts the operator's 16 traits first, always, and 6 venture minds at high or critical risk or on money and gate tasks, then at most a 3+1 focus, then engine minds; cap 33 |

`gate` classifies the label the model gives itself. It narrows what the run may do and enforces
nothing by itself, exactly like the A/B/C of `proactive-hour`.

Evidence items are `{kind: problem|used-product|paying-user, source, date}` with a source of at
least 8 characters and a date not after today; anything else does not count. `spend_over_cap`
counts as under the cap only when absent or `false`. Bands are guesses (Probabilística); `band_sources` records why a band moved, and
`rank` checks evidence kinds, not band sources.

## The hourly cycle (what this preset adds to each step of the pulse core)

1. **Sense.** Read the private ledger, the venture repos' PRs and checks, and Emilson's own
   answers to open cards. Web research only on FULL runs, read-only.
2. **Orient.** Bleeding = `rank`'s `bleeding` list, a live service down, a security finding, or a
   card answered without its hand-off prepared.
3. **Decide.** `rank`, then `gate` for each intended act. Stage discipline comes from
   `founder-playbook`: Idea (problem evidence first, no building), MVP (a used product, no false
   PMF), Launch (repeatable channel), Scale. Advancing early is itself a failure mode.
4. **Act (class A only).** Market and competitor research with sources; problem-interview
   scripts (the asking is the operator's); specs; cost and revenue models in bands; code on a
   branch of a private repository with tests and a secret scan; draft PRs there; landing copy as
   a private draft; gate cards. A staging build is B; a new project, service, database or domain
   is C.
5. **Gate card (class C).** One card per gate, ≤ 6 lines: what · why now (evidence) · cost band
   and who pays · reversible? · recommendation · the one question. Asked at most twice, 24 h
   apart, then parked until the operator raises it.
6. **Check, learn, hand off, report**: as the pulse core. A venture past a kill window gets a
   `close-proposal` line, never a silent drop (seed G9).

## Minds per task (dynamic, ≤ 33)

`profile <task>` → `proactive-hour minds <profile>` → `floor`. Measured for `build`: low 11 → 20,
medium 15 → 24, high 23 → 32, critical 33 → 33. The floor maps the operator's traits to catalog
minds (several traits share one mind; nothing is invented): autônomo → Dona do resultado ·
proativo, com iniciativa → Proativa · crítico → Crítica · suspicious → Suspicious · sistêmico →
Sistêmica · resolutivo → Analítica · resiliente → Resiliente · determinado → Determinada ·
pragmático → Pragmática · responsável → Ética · seguro → Blindada · confiável → Tomé ·
introspectivo → Introspectiva · meta-cognitivo → Mega-Cognitiva · meta-noia → Humilde. Venture
floor: Econômica, Quantitativa, Probabilística, Pré-mortem, Jurídica, Empática. Truncation at 33
drops engine-only minds from the end of the engine's list. A mind is a posture inside the same
session, never a model call, never a permission.

## Lessons encoded from prior art (per the sources cited in the ADR)

- Per a 2026 write-up of seven frontier models given money, email and Stripe: no customer
  revenue, and unsolicited invoices and spam once outbound email failed → contacting people is
  class C, spam is class X.
- Per Anthropic's Project Vend phase 2: tools and procedures turned losses around ("bureaucracy
  matters"); agents gave in to discounts and fake authority; a same-model "CEO" added little →
  prices are procedure, authority comes only from the operator's own chat, roles split by duty.
- A previous trading-based revenue venture was closed without being built → trading is class X.
- Measured backlog dispersion (open PRs growing faster than merges) → one venture in build.

## Sunset (DUED)

Retire when: the operator retracts it; 14 days without a decision (an operator answer to a card
or a stage change with evidence); 8 weeks with no venture past Idea; or the monthly run cap the
operator sets on arming is reached twice.

## Tests

`python3 -I -m unittest discover -s skills/prosperity-hour/tests -v` (stdlib, no network).

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-07 | Gate packs G0-G3 absorbed from a parallel draft (one owner, one copy). First preset: ledger rank with kill rules, evidence kinds and one build slot; A/B/C/X gate with private-repo pushes; minds profile and risk-aware trait floor; routine prompt for pulse core v1.3.0 (off). Red-team round 1 and an independent review applied. |
