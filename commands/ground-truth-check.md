---
name: ground-truth-check
description: Reconcile claims (summary, handoff, plan, report) with observable state before the dependent action — MATCH / DRIFT / UNVERIFIABLE ledger, resource posture, custody and capability checks. Read-only; never remediates implicitly.
---

# /ground-truth-check Command

Thin wrapper over the [`ground-truth-check`](../skills/ground-truth-check/SKILL.md) skill.
Runs its 5-step flow and prints the claim ledger plus a verdict per dependent action.

## Usage

```text
/ground-truth-check [--claims <source>] [--action <intended-action>] [--repos <repo>[,<repo>...]] [--contract <contract>]
```

| Argument | Meaning | Default |
|---|---|---|
| `--claims` | where the claims come from: a file path, `handoff`, `summary`, `plan`, `report` | the latest summary or handoff in context |
| `--action` | the action that depends on the claims (e.g. `delegate`, `run-tests`, `publish`, `switch-branch`) | ask, if absent and not obvious |
| `--repos` | repositories already identified for this work | the current repo only |
| `--contract` | health-contract JSON for the resource gate | none: posture is `unavailable` |

Missing scope is never filled by enumerating other sessions or repos.

The resource gate runs from the installed skill, not from the consumer repo's cwd:
`python3 "$SKILL_DIR/bin/resource-gate.py" --contract <contract>`, where `SKILL_DIR` is
the folder that holds the skill's `SKILL.md` (as a plugin:
`$CLAUDE_PLUGIN_ROOT/skills/ground-truth-check`; otherwise the skill path the host reports).

## Examples

```text
/ground-truth-check --claims handoff --action delegate --repos <repo>
/ground-truth-check --claims report --action publish
/ground-truth-check --action run-tests --contract <contract>
```

## Output

```text
GROUND-TRUTH-CHECK | <UTC> | posture: light
claim_id | domínio | origem | sujeito | afirmado | observado | evidência | UTC | classe | veredicto | próximo passo
...
MATCH 3 · DRIFT 1 · UNVERIFIABLE 1
action <intended-action>: bloqueado (C2 DRIFT)
```

## What it does NOT do

- No pull, merge, reset, clean, stash, switch or worktree removal.
- No ticket, comment or message is sent.
- No process is killed or reniced; no install or heavy run starts.

Any remediation the ledger suggests needs its own current authorization.
