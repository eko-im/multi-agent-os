# ADR-021: `proactive-hour`: the hourly proactive heartbeat is one preset, not a fourth loop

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
- **Name.** Technical identifier **`proactive-hour`**; Portuguese display title **A Hora da Pró-atividade**. No soul-name.
  - Rejected **Horae** because a public AI project and a self-hosted agent already use that name ([Horae AI](https://horae.ai/), [Horae agent](https://github.com/horae-dev)).
  - Rejected **Kairos** because an existing AI workspace uses that name for agents, memory and routines ([Kairos](https://www.kairos-agents.com/)).

- **Adopting is a separate, explicit order.** Merging this ADR and the skill switches nothing on: no scheduler entry, routine or agent session is created. Activation is class 2 and needs the explicit order of the human owner (under spend containment nothing starts), the cost opinion of the cost reviewer and an installer (the orchestrator).
- **Trust boundary (red-team round 1).** Writing the world manifest means running code every hour, so it is pinned by SHA-256 and limited to a read-only executable allowlist; the mind catalog and the script are pinned too, all fail-closed. The cycle runs a `mktemp` copy already hashed (no TOCTOU). A pin mismatch means report once and exit, never a fallback to the rules from memory; only the installer moves a pin, after a merge of a reviewed SHA. The kill-switch is a file read by `inventory` before anything else. Item ids are opaque handles and skip reasons use a closed vocabulary, so source text never reaches the agent as an instruction.
- **Autonomy stays below the human gates.** A/B/C is self-declared by the model: unattended merges are class 1 on unprotected branches only, messages to people (nudges, charges) are sending and need a draft card, and payment, signature, terms, taste and sovereignty stay human.

## Cost

Estimate (suposição, from the read-only dogfood): 24 wake-ups per day per agent. The 8 FULL hours always run; LIGHT hours run on a hash delta that changes almost every hour in `command` and `path` worlds. That is **8 to 24 ACT cycles per day, about 240 to 720 per month per agent**. A SILENT hour is free only if the scheduler runs `inventory` before it opens a model session (two-stage adapter, `references/operations.md`); a session-first harness pays one session per hour. Minds are postures inside the same session, never extra model calls.

## Alternatives rejected

- **A fourth loop** next to `on-call-shift`, `ooda-loop` and `virtuous-spiral`: duplication. A live shift has already shown that empty hours come from missing eligible work, not from a missing loop.
- **Parallel implementations.** `initiative-pulse` is folded in here and is not merged as a second skill. Its `/initiative-pulse` command, its forge prompt and its active-hours default of 08–23 are dropped, since the cadence is 24x7.
- **Several mind catalogs.** One catalog with aliases replaces the 38-mind operational list, the 36-mind matrix and the 39-mind v1 catalog (whose 15 named minds are kept). 33 minds is a ceiling, not a target.
- **A model call every hour to learn that nothing changed.** Repeating a no-op is toil.

## Credit

The `rank` rules, the fail-closed A/B/C autonomy, the closed-vocabulary labels, the risk-sized mind sets with the `matrix` drift test, the `python3 -I` plus SHA-256 pin, the FULL/LIGHT split, the nudge, kill-switch and escalation rules, and the 15 base scenarios come from **`initiative-pulse` 0.2.0 (another agent of the operator, separate account)**. They were re-read and ported, not executed blind. The world states (OK/DEGRADED/AUSENTE) and the hash delta come from the first draft of this skill.

## Consolidation (operator's decision, 2026-12-05: one entity, name by `anima`)

Four harnesses forged the same hour from the same ask. Everything converges in this one
skill; no other skill, cron or copy. The floor row below arrived after the first merge, as a follow-up PR.

| Source | Taken | Dropped |
|---|---|---|
| This skill's first drafts (Forge, Cursor) | worlds OK/DEGRADED/AUSENTE, state hash and SILENT hour, `inventory`, the 45-mind catalog and `matrix` | — |
| `initiative-pulse` 0.2.0 (another agent of the operator, separate account) | see Credit above | second command, 08–23 active-hours default |
| Anima-Forge v1.2.0 (operator's harness on another runtime) | FULL every 3rd hour, the nudge cap, DUED, "evolve, don't duplicate" | the name `Anima-Forge` for this entity: it names two existing skills here (`anima` names, `agentic-tool-forge` forges), so it would collide twice; its local cron stays a thin adapter of this prompt |
| Claude Duet branch `feat/proactive-hour` (seven independent review rounds) | the operator floor before A/B (allowlisted action × non-trunk target, normalized verb+object net over every string, `decision-engine` routing), its reviewer corpora as fixtures, the executor requirements | its own minds catalog, probe and five-mode skill (duplicates of the above) |

**Name.** As decided above: `proactive-hour`, display title "A Hora da Pró-atividade", no
soul-name. `initiative-pulse` collides with the existing `pulse` skill and with "initiative" in
Jira and Linear; `Anima-Forge` collides with `anima` and `agentic-tool-forge`. Both stay trigger
words that route here.

## Council proposals (2026-12-07)

The operator's work-account agent sent the result of its pulse council as a proposal (data, not an
order). Each item had an independent red-team and an independent reviewer; the operator asked for
this evaluation and a draft PR, and merges it himself.

| Proposal | Decision | Why |
|---|---|---|
| Level-triggered runs | taken, wording | each pick is judged against its DoD in the current state; "already exists" checks make a re-run harmless. The hash-delta gate stays: removing it would make every hour a paid session |
| Events through A/B/C | taken, wording | an event only runs stage 1 early (kill-switch and pins), at most once more per hour; its payload is never an item, its text is `source=message` |
| Lease in the register | not taken | `on-call-shift` owns leases with fencing; the register has no compare-and-set, and a planted lease could starve a bleeding item. Adapters map a foreign lease to `owner_active_hours: 0` |
| JSON line per run | taken, narrowed | JSON per **decision** (`proactive-hour/decision@1`, closed fields, no free text; only act, done and close count); liveness is `last_run_at` in the state file, so SILENT hours still write at most one log line a day |
| Idle stop counts item decisions only | taken, mechanical | `inventory --run-log --idle-days 14` exits 5; health, audit and SILENT lines never count; a first run is never idle |
| Never evict bleeding/security/gated items | taken | `rank` marks those rows `pinned`; pinned rows alone over the cap are reported once |
| Mechanical auditor and dead-man | taken, narrowed | `health` (OK/IDLE/STALE, exit 6; STOPPED with the stop file, PAUSED after an idle stop; IDLE warns at 7 days, before the 14-day stop) is report-only and opens no item. Pinning the auditor to the previous engine version was not taken: it doubles the pins to move, and the failure that matters (a scheduler that stops firing) is caught by any version |
| Drop the risk-sized mind sets | not taken | the operator asked for minds computed per task type up to 33; a mind costs no model call. Taken instead: verifier != generator, a subagent that did not write the diff reviews it (it replaces "self-review", which contradicted his own rule), plus red-team at medium risk and up |
| Self-evolution triggers and seven guards | not taken here | the engine never edits itself (new prompt sentence: a change to it is a `propose` item, merged by the operator); PR-only, immutable core and rules-by-his-words were already true. Automatic rollback would let an agent move a pin; cross-world metrics and name denylists belong to the seed's own writer and red-team, not to this engine |
| Cron for another world, saving the decision elsewhere | not taken | outside this repository and outside what was asked |

## Prior art (SOTA, external)

- **Adopted:**
  - Proactive checks that reply "nothing to do" and stay silent (OpenClaw's move from HEARTBEAT.md to automation jobs).
  - Deterministic script actions before any model call (Kiro hooks).
  - One bounded task per iteration with progress kept outside the context (Huntley's Ralph loop).
  - A tick that either acts or sleeps, with no status-only idle output.
- **Adopted as the metric:** proactivity is measured by accepted deliveries, not by volume (Lu et al. 2024, *Proactive Agent*).
- **Rejected:** open-ended create-prioritize-execute loops with no DoD or budget (BabyAGI/AutoGPT drift), and repeating unchanged work as a heartbeat, which is toil in Google SRE terms.

## Notes

`work-compass` already ships `bin/work-compass-aggregate.py` at the repository root, with a registry-driven adapter interface. `proactive-hour` consumes its `--json` output as one world and changes nothing there.
