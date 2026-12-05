# ADR-021: `proactive-hour` (Kairos) — the hourly proactive wake-up is a preset, not a fourth loop

- **Status**: Proposed (class 2: autonomy and governance; merges only after red-team CLEARED)
- **Date**: 2026-12-05
- **Scope**: adds [`skills/proactive-hour/`](../../skills/proactive-hour/SKILL.md). Changes no other skill, workflow or gate.

## Decision

The hourly "wake up, look, act, carry on" cycle is one compose-only preset. Its SSOT is the skill
folder: `SKILL.md` (composition map and cycle), `bin/proactive_hour.py` (world inventory + delta,
mind selector), `references/minds.md` (mind catalog) and `references/routine-prompt.md` (routine).
Cadence: **24x7, every hour**, weekends and holidays included; outside the human's hours only
autonomous, reversible work continues, with no priority wake-ups and no HITL except P0. A quiet
hour ends in silence.

## Alternatives rejected

- **A fourth loop** next to `on-call-shift`, `ooda-loop` and `virtuous-spiral`: duplication; a live
  shift already showed that missing eligible work, not a missing loop, causes empty hours.
- **Activating up to 33 minds literally**: noise; the catalog's own rule is 3 dominant + 1 opposite.
- **A model call every hour to discover "nothing changed"**: repeated no-op is toil and burns quota;
  a deterministic hash decides it for free.
- **A new work-compass adapter in this PR**: `bin/work-compass-aggregate.py --json` (repo root)
  already exposes the item graph, so Kairos consumes it as one world instead of extending it.

## Prior art (SOTA, external)

- Adopted: cron-style proactive checks that reply "nothing to do" and stay silent (OpenClaw's
  heartbeat-to-automation move); deterministic script actions before any model call (Kiro hooks).
- Adopted: one task per iteration with progress persisted outside the context (Huntley's Ralph loop).
- Adopted: proactivity measured by accepted deliveries, not volume (Lu et al. 2024, *Proactive Agent*).
- Rejected: open-ended create-prioritize-execute task loops without DoD or budget (BabyAGI/AutoGPT
  drift); repeating unchanged work as a heartbeat (toil, per Google SRE).

## Notes

A parallel proposal named `initiative-pulse` was reported; no branch, PR or file with that name was
found in this repository or its open PRs on 2026-12-05, so nothing was merged from it.
