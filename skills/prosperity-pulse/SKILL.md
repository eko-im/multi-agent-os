---
name: prosperity-pulse
description: >
  Opportunity pulse that ideates, builds and keeps improving an AI-driven app or service made by
  agents for humans and agents, to fund the ecosystem and its research. Woken by an opportunity,
  metric or feedback signal; a 60-minute clock is only a safety net with no-op backoff. It prepares
  everything up to the last reversible step (value thesis, prototype, landing page, proposed price)
  and stops before charging, contracting, announcing or publishing on the human's behalf. Reuses
  proactive-hour's script; composes pulse. Use for "prosperity pulse", "hora da prosperidade",
  "/prosperity-pulse".
version: "0.1.0"
license: MIT
metadata:
  version: "0.1.0"
  family: orchestration-convergence
  display_name: "A Hora da Prosperidade"
  dogfood_status: pending-first-cycle
---

# A Hora da Prosperidade (`prosperity-pulse`)

Shared rules: [`../proactive-hour/references/pulse-contract.md`](../proactive-hour/references/pulse-contract.md).
The `-pulse` suffix is not derived from the `pulse` skill; this pulse composes pulse (compõe pulse).
**Merging it switches nothing on.**

## Parameters

| Key | Value |
|---|---|
| `owner` | 1 agent; never the cost reviewer (conflict of interest) |
| `reviewers` | cost reviewer (CUSTOS), red-team, orchestrator (ORQ) |
| `trigger` | **signals**: a new opportunity in the backlog, a metric crossing a threshold, user or market feedback |
| `safety_net_clock` | 60 min, only for missed signals (backoff 60 → 120 → 240) |
| `state_file` | one; world manifest: opportunity backlog, metrics paths, feedback inbox (declared if no probe) |
| `cost_budget` | ≤ 2 % of the weekly usage; **new money spend is always the human owner's** |

## Contract

- **Motivation**: revenue that sustains the ecosystem and funds research.
- **Intention**: turn the best-ranked opportunity into a package ready for the human's decision.
- **DoR**: an opportunity with a problem, a target user and a falsifiable value hypothesis.
- **DoD**: a **ready package** — value thesis, prototype, landing page (unpublished), proposed price
  and the evidence behind each — handed through the cost reviewer and the orchestrator to the human
  owner for the irreversible step. "Product live", "first revenue" or "paid validation" are **not**
  this pulse's DoD: they need that irreversible step, which only the human takes.
- **Deliverable**: the package (links and proofs) plus one ranked line in the opportunity backlog.
- **Stop at the last reversible step**: never charge, contract, buy, subscribe, announce, publish or
  speak to third parties on the human's behalf; never create accounts or credentials in their name.
- **Priority**: protect what already earns or is promised (bleeding) → root cause → loose ends →
  new opportunities; retire with a record what lost value.

## Tests

`python3 -I -m unittest discover -s skills/proactive-hour/tests -v` (`test_pulse_contract.py`).

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-07 | First pulse: signal-first trigger, package-ready DoD, stop at the last reversible step. |
