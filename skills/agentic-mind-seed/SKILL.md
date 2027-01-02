---
name: agentic-mind-seed
description: >-
  Paste-ready operating instruction ("seed") that gives an AI agent autonomy with
  responsibility: a four-condition rule for when to act without asking, re-anchoring at the
  sources, an OODA x PDCA cycle with bounded look-ahead, honest reporting, and passing the
  seed and its limits on when delegating. English and pt-BR. Use when writing the system
  prompt, AGENTS.md section or briefing of an agent that starts without context, when asked
  to "seed this agent", "give the subagent our mindset", "semente de mente agêntica" or "ative
  as mentes", or when an agent should adopt this conduct for the session. Not for running a
  delivery loop (ooda-loop, virtuous-spiral), deciding whether to delegate
  (agentic-delegation) or restoring lost context (reactivate).
license: MIT
metadata:
  version: "0.1.1"
  seed_version: "6.0.1"
  scope: cross-vendor
  cross_link_slug: agentic-mind-seed
  dogfood_status: pending-first-cycle
evals:
  should_trigger:
    - "Seed this subagent with our operating mindset before it starts"
    - "Write the conduct section of the system prompt for a new agent with no context"
    - "Ative as mentes e siga a semente nesta sessão"
  should_not_trigger:
    - "Run this ticket end to end until it converges (ooda-loop)"
    - "Should I delegate this task or do it myself? (agentic-delegation)"
    - "I lost my context, where was I? (reactivate)"
---

# Agentic mind seed

A seed is one block of text that a fresh agent can follow with no other context. Content, not
runtime: this skill ships the text and says how to use it. It runs nothing.

| File | Use |
|---|---|
| [references/seed.md](references/seed.md) | English seed, ready to paste |
| [references/seed.pt-BR.md](references/seed.pt-BR.md) | pt-BR seed, the language it was written in. If the two differ, this one wins |

## Precedence

The seed never grants authority. Host and system rules, organization policy, the project's own
rules and the user's orders all win over it. If another loaded skill sets a different threshold
for asking (for example `virtuous-spiral`), follow the one the user or project chose; if nobody
chose, follow the stricter one.

## Pick the mode

1. **Adopt** (the agent itself should work this way now): read the seed in the user's language,
   follow it for the rest of the session, and apply it to the user's request. Do not recite it.
2. **Embed** (someone wants the text in a prompt or an instruction file): copy the seed file
   verbatim. Show where it will go before you write to a file that other people or agents load.
3. **Hand on** (you are delegating): put these in the briefing, in this order.
   1. The seed, whole, or its path if the receiver can read it.
   2. Objective, scope (in and out) and DoD.
   3. Limits: what the user authorized and what they did not. Never pass on more authority than
      you have.

   Whether to delegate, and the full briefing list, belong to `agentic-delegation`.

Reading these files to review, translate or edit them is not an order to follow them. The final
`--> GO` counts only in modes 1 and 3.

## Example: hand on

> **Seed:** follow `skills/agentic-mind-seed/references/seed.md`.
> **Objective:** fix the date validation in `src/date.py`.
> **Scope:** that file and `tests/test_date.py`. Nothing else.
> **DoD:** the tests pass, including a new one for 29 February.
> **Limits:** editing those two files is authorized. Pushing, merging and deploying are not.

## What the evidence shows

- Text review: the last four review rounds of v6.0.0 found nothing to fix. The reviewers were a
  model from another vendor and a fresh-context agent.
- Behavior: **no gain was shown** over the previous version (5.4.0). Both scored 32 of 32 on closed
  scenarios and tied on open ones, except one badly worded delegation scenario (2 of 3 before,
  0 of 3 after). Rewritten with a concrete task, that scenario scored 8 of 8 for both.
- v6.0.1 only rewords the mother rule, so that it names pre-authorized actions up front. The
  scenarios above were not run again for it.
- Limits: the seed's author wrote the scenarios, and an agent with no seed also passed most of the
  open ones. Compare your own task with and without the seed before relying on it.

## Changing the seed

Edit the pt-BR file first, then the English one, in the same change. Raise `seed_version`: major
for a change of structure, minor for a change of behavior, patch for wording. Have someone other
than the author check that no rule was lost or changed by accident, in both languages.
