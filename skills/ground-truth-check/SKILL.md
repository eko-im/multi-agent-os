---
name: ground-truth-check
description: |
  Reconcile what an agent BELIEVES about the work (a resume summary, handoff seed, plan,
  delegation brief or closing report) with what is OBSERVABLE now, before the next action
  depends on it. One ledger, one verdict per load-bearing claim - MATCH, DRIFT or
  UNVERIFIABLE (never upgraded to MATCH) - across five domains: drift after a gap or a
  compaction, resource posture per component with freshness, custody of the checkout root,
  claim hygiene at close-out, and executor capability before delegation. Read-only by
  default: it recommends permitted / read-only / blocked per dependent action and never
  remediates implicitly. Use when resuming after a pause or a /compact, before delegating,
  before heavy work (tests, builds, installs, fan-out), when a checkout root looks dirty or
  off-default, or before publishing a conclusion. Triggers: "ground-truth check",
  "check before acting", "is this summary still true", "verify the handoff",
  "reconcile claims", "conferir o estado real", "antes de delegar confira".
prompt_version: "0.1.0"
type: skill
spec: AAIF / agentskills.io
applicable_hosts: [Claude Code, Cursor, GitHub Copilot, Aider, any AAIF-compliant agent]
allowed-tools: [Bash, Read]
cycles_completed: 0
metadata:
  version: "0.1.0"
  scope: AAIF cross-vendor
  family: session-lifecycle
  cross_link_slug: ground-truth-check
  dogfood_status: forged-not-yet-dogfooded
triggers:
  - ground-truth check
  - check before acting
  - is this summary still true
  - verify the handoff
  - reconcile claims
  - conferir o estado real
---

# ground-truth-check

One epistemic boundary: **belief → observation → verdict → permitted action or claim**.
The five problems below are domains of rows in the same ledger, not five machines.

| Domain | Failure it catches |
|---|---|
| `P1-drift` | after a gap or a compaction, paths, branches, worktrees or "already implemented" moved |
| `P2-resource` | one free-disk reading looks fine while another component or the forecast is `crit`, or the contract is stale |
| `P3-custody` | the checkout root is dirty, off-default or divergent, with work of unknown ownership |
| `P4-claims` | a closing report denies, invents or upgrades an effect (comment posted, worktree active, task done) |
| `P5-capability` | a task is delegated to an executor that cannot do it (a read-only scout cannot attest git state or a SHA) |

## When to use / not use

- **Use**: resuming after a pause, a `/compact` or a handoff; before delegating; before
  heavy work; when the checkout root is dirty, off-default or divergent; before you
  publish a conclusion, a ticket comment or a `[X] done`.
- **Not use**: reconstructing the intent of a dormant thread → `session-reentry`;
  closing a session → `postflight`; a trivial read-only question nothing depends on →
  answer directly. Do not enumerate other sessions or widen the workspace out of curiosity.

## Ledger schema

One row per load-bearing claim (a claim that would change the next step):

```text
claim_id | domínio | origem | sujeito | afirmado | observado | evidência | UTC | classe | veredicto | próximo passo
```

| Field | Content |
|---|---|
| `claim_id` | stable id inside this pass (`C1`, `C2`, ...) |
| `domínio` | `P1-drift` · `P2-resource` · `P3-custody` · `P4-claims` · `P5-capability` |
| `origem` | where the claim came from (summary, seed, plan, report, memory) |
| `sujeito` | what it is about (`<repo>` branch, a path, a PR, a component) |
| `afirmado` | the claim, verbatim or minimally paraphrased |
| `observado` | what the probe returned now |
| `evidência` | the exact command, ref, receipt or ID used |
| `UTC` | when the observation was made (or the ref it was made at) |
| `classe` | `observada` · `inferida` · `lembrada` · `relatada` |
| `veredicto` | `MATCH` · `DRIFT` · `UNVERIFIABLE` |
| `próximo passo` | `permitido` · `somente leitura` · `bloqueado` + the cause |

Rules: only an `observada` row can be `MATCH`. A failed probe, a missing tool or an
absent receipt is `UNVERIFIABLE`, and `UNVERIFIABLE` never becomes `MATCH`. A name does
not prove existence; an uncertain owner stays uncertain. The verdict is a binding
recommendation for the agent's own flow, not host enforcement.

## Flow (each step ends with an observable result)

1. **Delimit.** Take the claim source (summary, handoff, plan, report), the repos
   already identified and the intended action. List only the claims that would change
   the next step.
   *Done when*: targets and claims are explicit ledger rows with `afirmado` filled.
2. **Probe capability and resources.** Inventory read / shell / git / write / ticket per
   channel, by introspection and one harmless read. Write capability stays
   `declarada, não exercida` without an authorized test. Classify the intended action
   (read/plan · light sequential mutation · heavy) and run the resource gate:

   ```bash
   # SKILL_DIR = the folder that holds this SKILL.md. An installed skill is not under the
   # consumer repo's root: as a plugin it is "$CLAUDE_PLUGIN_ROOT/skills/ground-truth-check";
   # otherwise use the skill path the host reports when it loads the skill.
   python3 "$SKILL_DIR/bin/resource-gate.py" --contract <contract>
   ```

   `full` (exit 0) allows all; `light` (exit 0) forbids heavy work; `read-only` (exit 3)
   allows recon and planning only; `unavailable` (exit 4) is never an all-clear.
   *Done when*: a capability matrix (available / absent / not exercised) and a posture
   are in the ledger.
3. **Check live state.** Use the safe probes in
   [`references/probe-catalog.md`](references/probe-catalog.md): keep branch ref,
   worktree registration and real directory apart; for "already implemented", read the
   content at the ref, never infer from a name; for an external effect, find the
   receipt or ID.
   *Done when*: every row has `observado`, `evidência` and a verdict, and the working
   base is corrected.
4. **Decide and act inside scope.** A load-bearing `DRIFT` or `UNVERIFIABLE` blocks the
   **dependent action**, not useful reads elsewhere. A dirty, off-default or divergent
   root opens [`references/checkout-custody.md`](references/checkout-custody.md) and is
   never corrected automatically. Delegation briefs carry only the corrected base and the
   declared channel fallback chain (see `agentic-delegation`).
   *Done when*: each dependent action is `permitido`, `somente leitura` or `bloqueado`
   with its cause.
5. **Attest the exit.** Before publishing a conclusion, re-prove volatile rows, check
   external effects by receipt or ID (and by the SSOT when authorized and reachable).
   A tool failure stays blocked. Correct every occurrence of a wrong claim, and separate
   verified facts from gaps.
   *Done when*: the summary is faithful to the ledger and states the MATCH / DRIFT /
   UNVERIFIABLE counts.

## Worked example (synthetic)

```text
C1 | P1-drift      | handoff seed | <repo> branch feat/x | "worktree at <scratch>/x is active" | branch exists, no worktree registered, dir absent | git worktree list --porcelain; test -d | 2026-01-01T12:00Z | observada | DRIFT        | bloqueado: re-plan from the branch ref
C2 | P2-resource   | plan         | heavy test suite     | "disk is fine, run it"              | burn_down crit                                    | resource-gate.py --contract <contract>     | 2026-01-01T12:00Z | observada | DRIFT        | somente leitura
C3 | P4-claims     | report       | PR comment           | "review comment posted"            | no comment ID returned                            | (no receipt)                               | 2026-01-01T12:00Z | relatada  | UNVERIFIABLE | bloqueado: do not claim it
C4 | P5-capability | brief        | scout executor       | "scout will confirm the SHA"        | scout has no shell                                | tool list                                  | 2026-01-01T12:00Z | observada | DRIFT        | parent runs git; scout reads content
```

## Guardrails

- **HUMAN_DOMAIN**: secrets/PII, irreversible acts, permissions, identity, cross-org
  effects and unapproved cost stay with a human. Observing or suggesting grants no
  authority. Never fix authentication or accept provider safety gates on anyone's behalf.
- **Boundary**: schemas, placeholders and synthetic examples only. Take `<repo>`,
  `<contract>` and `<backup-dir>` as arguments; never embed personal names, private
  vaults, credentials or install-specific paths in an artifact or a ledger you publish.
- **Resource gate**: only `bin/resource-gate.py` decides posture, from the per-component
  contract. A free-disk reading alone never releases the gate. Missing, malformed, stale
  or future-dated contract ⇒ `unavailable`. Never kill, renice or change limits, and
  never run a health responder as a fallback.
- **Custody**: follow `references/checkout-custody.md`: preserve before remediating,
  unknown owner ⇒ do not touch, divergence ⇒ report ancestry, no automatic pull, merge,
  reset, clean or stash-all.
- **Scope**: no new agent, daemon, hook, scheduler or telemetry. The pass reads and
  recommends; any write it recommends needs its own current authorization.

## Roles (existing, not new entities)

- **Reconciler**: the orchestrating agent, read-only during the pass.
- **Verifier**: the responsible parent; it re-runs the proofs of its subagents. An
  independent lens may help when authorized.
- **Operator / owner**: authorizes sensitive preservation and any remediation.

A role title does not prove a tool: probe the executor's tools (step 2) before relying
on it.

## Definition of Ready

- Claim source and intended action are named.
- Repos are identified; scope and authority are explicit.
- Read access exists, or its absence is declared as a gap.

## Definition of Done

- Every load-bearing claim has a current proof or is `UNVERIFIABLE`.
- Dependent actions are blocked where the ledger requires it.
- The corrected base and the external effects are explicit.
- No remediation happened implicitly.

The DoD does not require a clean machine, nor removing other people's worktrees.

## Measurement and sunset

Proposed, with no efficacy baseline yet: replaying the five P1–P5 cases plus healthy
controls must yield zero false `MATCH`; share of eligible resumes and delegations with a
ledger before the action; operational claims corrected after delivery (target zero in the
first five observed uses); false blocks and pass cost, recorded separately. Do not count
checklists as benefit.

Sunset when the host or `preflight` absorbs the check with equivalent proofs, when the
operator retracts it, or after repeated blocks with no demonstrated gain. Review after
five real uses. Zero findings does not prove preventive uselessness: weigh the
counterfactual and the cost before retiring it.

## Related

- [`session-reentry`](../session-reentry/SKILL.md): reconstructs intent; volatile claims
  then come here.
- [`agentic-delegation`](../agentic-delegation/SKILL.md): briefs carry the probed
  capability matrix and the verified base.
- [`postflight`](../postflight/SKILL.md): close-out; step 5 attests claims first.
- [`protocols/exit-hygiene.md`](../../protocols/exit-hygiene.md): Read Before Discard
  points to the custody reference.
- Command: [`/ground-truth-check`](../../commands/ground-truth-check.md).

## Versioning

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-10 | Initial forge: ledger, 5-step flow, resource gate script + tests, custody and probe references. Not yet dogfooded. |

## License

MIT, as the repository.
