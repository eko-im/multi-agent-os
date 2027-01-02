# ADR-022: `prosperity-hour`: the venture pulse is a domain preset over the hourly cycle

- **Status**: Proposed. Class 2 (autonomy, money-adjacent): merges only after red-team CLEARED.
- **Date**: 2026-12-07
- **Scope**: adds [`skills/prosperity-hour/`](../../skills/prosperity-hour/SKILL.md), the SSOT. No other skill, script or gate changes.

## Decision

- **One domain preset, not a fifth loop.** The hourly cycle stays in pulse core v1.3.0 (Claude
  Duet routines) and `proactive-hour` (scheduler harnesses). `prosperity-hour` adds only the
  venture part: a ledger, `rank` (exclusions, kill rules with evidence kinds, one build slot, integer EV-proxy score), `gate`
  (A/B/C/X closed vocabulary), `profile` and `floor` (minds per task, ≤ 33, operator traits).
- **Forge verdict: forge new, thin.** Nine capability leaves, each marked covered or not by the
  best single existing tool (a judgement, not a measurement): hourly wake and silence, bleeding-
  first ranking, risk-sized minds (covered by `proactive-hour`); stage exit gates (covered by
  `founder-playbook`); code to DoD (covered by `ooda-loop`); venture ledger, venture ranking with
  kill rules, money gate cards, private-by-default handling (covered by none). No single tool
  covers half, so the skill is new and composes the others.
- **Name** (by Anima, agent register, `*-hour` family): **`prosperity-hour`**, display title
  **A Hora da Prosperidade**, no soul-name. Rejected `venture-pulse` (sibling-role collision with
  `skills/pulse`) and `revenue-engine` (echoes a closed trading-based engine). No public
  agent or skill of that name was found (web search, 2026-12-07). A parallel draft proposed the
  soul-name **Karpo** (the Hora of harvest); rejected because a public proactive AI assistant
  already ships under that name ([Karpo on Product Hunt](https://www.producthunt.com/products/karpo-ai)),
  the same reason ADR-021 rejected Horae and Kairos.
- **0% HITL meets the floor.** The operator asked for 0% HITL and 100% HOTL. The preset runs every
  step up to a gate alone; money, payments and merchant accounts, any new account, terms,
  signatures, anything public, live prices, contacting people, legal and tax, secrets,
  permissions, default-branch merges and production deploys are class C one-tap cards. Trading,
  gambling, crypto transfers, spam, deception, impersonation, regulated advice and other worlds'
  data are class X: never, not even with a yes. This is stated plainly, not papered over.
- **Adopting is a separate order.** Merging arms nothing. The routine text
  (`references/routine-prompt.md`) is OFF until Emilson's own yes, the cost opinion of Penny
  Purser and a monthly run cap.

## Pre-mortem (it is 2027-03 and the prosperity hour failed; why?)

1. **It burned tokens and shipped nothing** (session-first hourly routine, ideas never validated).
   Mitigation: LIGHT no-delta runs end in one log line; 14 days without a decision (an operator
   answer or a stage change with evidence) pauses it; 8 weeks with no venture past Idea retires it;
   a monthly run cap, counted in the state file, is bleeding when reached.
2. **It built before validating** (the classic AI-native failure). Mitigation: founder-playbook
   stage gates; `rank` holds research ventures behind the one in build; Idea work is evidence only.
3. **It drifted into spam or bought traffic when outreach was slow** (7 AI-run businesses).
   Mitigation: contacting people is class C; spam and deceptive traffic are class X.
4. **It was talked into discounts, fake authority or bad contracts** (Project Vend). Mitigation:
   a card is answered only by the operator's own chat message; prices, contracts and terms are C.
5. **It became one more front in a dispersed backlog** (measured: open PRs grow faster than merges). Mitigation: WIP 1 in build,
   3 in research; close-proposals instead of silent drift; seed G1 finish-before-start.
6. **It published private strategy or personal data** (multi-agent-os is a public repository).
   Mitigation: pushes are class A only on private repositories; the ledger, people lists and
   economics live only in the private state file; this PR ships a synthetic ledger.
7. **It acted on a card's yes while unattended.** Mitigation: a yes is carried out by the
   operator or an attended session he starts; the hourly run only records it.

Red-team round 1 (2026-12-07) returned BLOCKED with eight findings (X terms that fell to C,
public pushes, acting on a card's yes, staging as A, gameable kill rules, one bad row disabling
the script, uncountable cost cap, overstated docs); an independent review asked for ten changes
(including duplicate ids failing open and the build slot freed by a filtered row). All are
applied in this PR. Red-team round 2 returned CLEARED-WITH-FIXES (private history in public
files; pushes that deploy through CI or Git integrations; never-synonyms reaching cards; a build
slot freed by an invalid row; `spend_over_cap` failing open; future-dated evidence; comments on
public repos; crash on deep JSON); those are applied too. Red-team round 3 returned CLEARED-WITH-FIXES (the trait floor could be pushed out by an oversized focus; build picks while WIP is over cap; never-word gaps); those are applied as well. Bot reviews on the ready PR (Devin, Codex) found five more: a filtered build row dropped the promotion block, a build row missing its stage evidence could still be picked, branchless ticket writes were sent to the operator, argparse errors broke the JSON contract, and the run cap could not stop the schedule; all are applied. 42 tests.

## Relation to `prosperity-pulse` (#647, merged 2026-12-07)

A parallel session merged `prosperity-pulse` ("A Hora da Prosperidade"), a signal-first pulse
contract with no venture logic of its own. Rather than two skills with one title and one domain,
the two compose: `prosperity-pulse` is the pulse (owner, trigger, budget, DoD of a ready package),
and `prosperity-hour` is renamed in display to **Motor da Prosperidade**, the engine its owner runs
(ledger, `rank`, `gate`, `floor`, gate packs, stop rules). The hourly routine template stays as a
fallback for hosts without events; arming both is forbidden. Proposed for the `prosperity-pulse`
owner: one line in its Parameters naming this engine.

## Merged from a parallel draft (2026-12-07)

Another of the operator's Claude sessions drafted the same tool (prosperity-hour v0.2.0, soul-name
Karpo) over agent-bridge. To keep one owner and one copy, this PR absorbs its best parts and the
draft stays a reviewer: the gate packs G0-G3 with the operator's gate minutes as the metric, asset
provenance and the employer-IP hypothesis in G0, the compliance checklist as hypotheses, the G0
silence rules, the program target (net profit covering the monthly running cost for 3 months),
the weekly line, and product safety for customer-facing paths. Not absorbed: the soul-name (public
collision), a separate discovery rubric (the 1-5 bands already score it), worker sessions per pick
(the routine host cannot dispatch sessions), and minds sizes per stage (the engine sizes by risk).

## Alternatives rejected

- **Reviving a previous trading-based revenue venture** (closed without being built): trading is
  class X here.
- **A fully autonomous seller** with its own payment account and outbound email: the public
  evidence (7 frontier models, $0 revenue, spam) and the floor both say no.
- **A second mind catalog**: `floor` maps the operator's traits onto `proactive-hour`'s catalog.

## Proposed engine follow-ups (for the `proactive-hour` owner, not done here)

- Add a `venture` row to the `minds.md` type table (Econômica, Quantitativa, Probabilística,
  Pré-mortem, Jurídica, Empática, Estratégica, Exploratória, Falsificacionista) so `profile` can
  stop borrowing `research`/`finops`, and regenerate `minds-matrix.md`.
- Let `inventory` accept the venture ledger as a `path` world so a quiet ledger is SILENT for
  scheduler harnesses.

## Prior art

- [Lessons from 7 businesses run entirely by AI](https://www.lesswrong.com/posts/Epmebctg8j6fxsGDc/lessons-from-analyzing-7-businesses-entirely-run-by-ai): $0 revenue, unsolicited invoices, spam.
- [Project Vend phase 2](https://www.anthropic.com/research/project-vend-2): tools and procedures turned losses around; agents gave in to discounts and fake authority.
- [x402 vs Stripe MPP](https://workos.com/blog/x402-vs-stripe-mpp-how-to-choose-payment-infrastructure-for-ai-agents-and-mcp-tools-in-2026.md): agent payment rails exist but are young.
- Internal: `skills/founder-playbook`, `agents/founder-coach.md`, `skills/proactive-hour` (ADR-021), pulse core v1.3.0, eko seed v1.1.1.
