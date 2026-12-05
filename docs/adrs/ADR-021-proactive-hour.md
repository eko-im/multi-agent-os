# ADR-021: `proactive-hour` (Horae): the hourly proactive heartbeat is one preset, not a fourth loop

- **Status**: Proposed. This is a class 2 change (autonomy and governance), so it merges only after a red-team CLEARED.
- **Date**: 2026-12-05
- **Scope**: adds [`skills/proactive-hour/`](../../skills/proactive-hour/SKILL.md), which is the SSOT. No other skill, workflow or gate changes.

## Decision

- **One entity.** The hourly "wake, look, act, carry on" cycle is one compose-only skill:
  - `SKILL.md`;
  - one stdlib script with the subcommands `inventory`, `rank`, `minds` and `matrix`;
  - one mind catalog;
  - one vendor-neutral heartbeat prompt.
- **One thin adapter per harness.** An adapter is a scheduler entry plus the prompt's filled `{{slots}}`. No harness keeps a copy of the logic.
- **Cadence: 24x7, every hour.** A quiet hour is decided by a state hash and ends in silence without a model call. FULL mode runs every 3 h. Outside the human's hours, autonomous and reversible work goes on, but there are no priority wake-ups and no HITL, except for P0.
- **Name.** Soul-name **Horae**, chosen by `anima`.
  - The Horae are the Greek Hours, keepers of the order of time and of each thing arriving in its turn. The plural mirrors the five "hours" (proactivity, act, wake, productivity, continuity) as phases of one cycle, and the name follows the house pattern of one classical concept.
  - Collision check: ATTENTION. Two niche products named Horae exist outside the AI-agent domain.
  - Rejected: **Kairos**, as a precaution. There are reports of a proactive daemon mode called KAIROS in Claude Code; they are unconfirmed, but it sits in the same domain.
  - Rejected: **"A Hora da Pró-atividade"**. It is a descriptive phrase, repeats the slug and is not in the repo's language.

## Alternatives rejected

- **A fourth loop** next to `on-call-shift`, `ooda-loop` and `virtuous-spiral`: duplication. A live shift has already shown that empty hours come from missing eligible work, not from a missing loop.
- **Parallel implementations.** `initiative-pulse` is folded in here and is not merged as a second skill. Its `/initiative-pulse` command, its forge prompt and its active-hours default of 08–23 are dropped, since the cadence is 24x7.
- **Several mind catalogs.** One catalog with aliases replaces the 38-mind operational list, the 36-mind matrix and the 39-mind v1 catalog (whose 15 named minds are kept). 33 minds is a ceiling, not a target.
- **A model call every hour to learn that nothing changed.** Repeating a no-op is toil.

## Credit

The `rank` rules, the fail-closed A/B/C autonomy, the closed-vocabulary labels, the risk-sized mind sets with the `matrix` drift test, the `python3 -I` plus SHA-256 pin, the FULL/LIGHT split, the nudge, kill-switch and escalation rules, and the 15 base scenarios come from **`initiative-pulse` 0.2.0 (Claude Duet, Vek side)**. They were re-read and ported, not executed blind. The world states (OK/DEGRADED/AUSENTE) and the hash delta come from the first draft of this skill.

## Prior art (SOTA, external)

- **Adopted:**
  - Proactive checks that reply "nothing to do" and stay silent (OpenClaw's move from HEARTBEAT.md to automation jobs).
  - Deterministic script actions before any model call (Kiro hooks).
  - One bounded task per iteration with progress kept outside the context (Huntley's Ralph loop).
  - A tick that either acts or sleeps, with no status-only idle output: the reported Claude Code "KAIROS" mode. **Not verified**: it is reported from unreleased source.
- **Adopted as the metric:** proactivity is measured by accepted deliveries, not by volume (Lu et al. 2024, *Proactive Agent*).
- **Rejected:** open-ended create-prioritize-execute loops with no DoD or budget (BabyAGI/AutoGPT drift), and repeating unchanged work as a heartbeat, which is toil in Google SRE terms.

## Notes

`work-compass` already ships `bin/work-compass-aggregate.py` at the repository root, with a registry-driven adapter interface. Horae consumes its `--json` output as one world and changes nothing there.
