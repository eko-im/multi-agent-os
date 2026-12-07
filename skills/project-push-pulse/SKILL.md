---
name: project-push-pulse
description: >
  Event-driven delivery pulse that drives one project to 100% completeness and 100% delivered user
  value (the user received everything, satisfied). One parameterized skill, instantiated once per
  project with exactly one owner; GitHub push, pull request, issue and CI events wake it, a 60-minute
  clock is only a safety net with no-op backoff. Reuses proactive-hour's script (inventory, cadence,
  rank, minds); composes pulse. Use for "project push pulse", "drive this project to done",
  "hora da entrega", "/project-push-pulse".
version: "0.1.0"
license: MIT
metadata:
  version: "0.1.0"
  family: orchestration-convergence
  display_name: "A Hora da Entrega"
  dogfood_status: pending-first-cycle
---

# A Hora da Entrega (`project-push-pulse`)

One skill, many instances: each instance is one project and one owner, declared outside this
repository. The shared rules (fields, stage 1, backoff, bands, floor, prompt template) live in
[`../proactive-hour/references/pulse-contract.md`](../proactive-hour/references/pulse-contract.md);
this file declares only what is specific. The `-pulse` suffix is not derived from the `pulse`
skill; this pulse composes pulse (compõe pulse) for triage. **Merging it switches nothing on**:
activation is the orchestrator's, after red-team CLEARED and the cost opinion.

## Parameters (per instance)

| Key | Value |
|---|---|
| `owner` | 1 agent; it owns no other priority front |
| `reviewers` | red-team, QA, cost reviewer (role aliases) |
| `target` | `OWNER/REPO` plus the project's backlog and DoD source |
| `trigger` | **events**: push, pull request (opened, synchronize, review), issue (opened, labeled), CI run completed (failure on the default branch is bleeding) |
| `safety_net_clock` | 60 min, only for missed events (backoff 60 → 120 → 240) |
| `state_file` | one per instance; world manifest: the repo's PRs, issues, CI and work-compass |
| `cost_budget` | ≤ 2 % of the weekly usage |

## Contract

- **Motivation**: a project only pays off when the user has all of it, working, satisfied.
- **Intention**: close the gap to 100 % completeness and 100 % user value, one verified delivery at a time.
- **DoR**: the instance has an owner, a target, a pinned world manifest and a written DoD source
  (acceptance criteria per item); missing any → report once, do not run.
- **First step of a new instance**: verify and confirm the project's backlog source (where the
  items and their acceptance criteria live, read-only) before the first pulse; an unconfirmed source
  means the instance does not run.
- **DoD**: every backlog item of the current scope is merged and verified against its acceptance
  criterion, CI green on the default branch, no open loose ends (orphan branches, stale PRs,
  unanswered review threads), and the user-value check recorded (what the user received, evidence).
- **Deliverable**: merged PRs with proofs (SHA, run, link) and one delta line per decision on the
  project's dependency map.
- **Priority**: red CI or a broken user path first (bleeding) → root cause → loose ends → backlog.
- Code changes close through `git-cycle-sentinel` and red-team; the pulse never merges past the
  repository policy and never uses admin bypass.

## Tests

`python3 -I -m unittest discover -s skills/proactive-hour/tests -v` covers `cadence` and this
skill's contract (`test_pulse_contract.py`).

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-07 | First parameterized pulse: event-first trigger, safety-net clock, shared contract. |
