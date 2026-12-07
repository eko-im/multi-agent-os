# Self-evolution pulse (`self-evolution-pulse`, mode of `virtuous-spiral`)

Display title: **A Hora da Autoevolução**. A **mode** of this skill, not a new skill: it runs §9
(self-evolution) of [`../SKILL.md`](../SKILL.md) on the agent that executes it, collaboratively and
recursively, under the shared pulse rules in
[`../../proactive-hour/references/pulse-contract.md`](../../proactive-hour/references/pulse-contract.md).
The `-pulse` suffix is not derived from the `pulse` skill; this mode composes pulse (compõe pulse).
It never touches the Inviolable floor (F-a); its hash check stays as written in §9.

| Key | Value |
|---|---|
| `owner` | 1 agent: the one that owns skill creation and evolution |
| `reviewers` | AUD (refutation) and the guardian of the agentic seed; never the owner |
| `trigger` | **event "delivery completed"** (a merged PR, a closed node, a finished round) |
| `safety_net_clock` | 60 min, only for missed events (backoff 60 → 120 → 240) |
| `state_file` | one; world manifest: recent merges, retro notes, ledger lines (paths, never contents) |
| `cost_budget` | ≤ 2 % of the weekly usage; numeric `cost_delta` per evolution (F-g) |
| `motivation` | an agentic seed that improves itself makes every other front cheaper and better |
| `intention` | turn each completed delivery's lesson into one traceable, reversible evolution |
| `dor` | a completed delivery with a retro or ledger line, and a named artifact to evolve |
| `dod` | evolution merged by PR with the `Evolution:` block and trailers (F-b), refuted by AUD (F-d), floor hash unchanged, cost measured by another agent |
| `deliverable` | the evolution PR plus one `SPIRAL` ledger line (§8) |

Order: stop regressions the last evolution caused (bleeding) → root cause → loose ends → backlog
of evolutions. A no-op round runs only the script and ends silently.
