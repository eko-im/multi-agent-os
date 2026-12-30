---
name: agentic-tool-forge
description: |
  Use when you want to turn a raw intent/instruction into a REUSABLE agentic-tool — e.g.
  "turn this into a skill", "forge an agentic-tool for X", "make this a recurring command/agent",
  "convert these instructions into a tool", "criar um agentic-tool para …", "research then build
  the best tool for …". Researches pre-existing internal + external solutions FIRST (DRY), decides
  the OPTIMAL artifact TYPE among {prompt · skill · command · agent/subagent · mcp · plugin ·
  marketplace · rule/hook}, names it (delegating to `anima` when present, else 5-axis inline fallback), makes it AI-agnostic + multi-agentic, then
  forges + saves it (operator-confirmed). The genesis stage of the agentic-tool lifecycle
  (forge → evaluate → train → operate → deprecate). Hands off to agentic-tool-evaluator + -trainer.
  Cross-vendor AAIF (Claude / Cursor / Codex / Copilot / Gemini / Aider).
triggers:
  - forge an agentic-tool
  - turn this into a skill
  - turn this into a tool
  - convert these instructions into a tool
  - make this a recurring command
  - criar um agentic-tool
  - converta isto em uma ferramenta
  - research then build the best tool
  - which artifact type should this be
version: 1.4.0
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebSearch, WebFetch, Task, Skill
metadata:
  version: "1.4.0"
  scope: AAIF cross-vendor
  family: agentic-tool-lifecycle
  lifecycle-stage: forge
  cross_link_slug: agentic-tool-forge
  dogfood_status: self-evaluated
---

# Agentic-Tool Forge

## Overview

Turn a raw **intent** into the **right reusable agentic-tool** — researched first, type-decided, named, made portable + multi-agentic, then forged and saved. This is the **genesis** stage of the lifecycle the ecosystem already names: **`forge → evaluate → train → operate → deprecate`** (siblings: `agentic-tool-evaluator`, `agentic-tool-trainer`; shared `protocols/agentic-tool-lifecycle.md`). It does NOT execute the forged tool — it *creates* it, then hands off downstream.

The forge **orchestrates existing assets, it does not reinvent them**: it reuses best-fit routing/scoring, The Forge's Goldilocks + RBAD + 33-Socratic methodology (`agents/forge.md`), pre-creation scope-discipline + anti-theater grounding gates (host-provided, if present), and the `rule-quality-tests` 6 self-validity tests. Its **net-new** value is the *type-agnostic* router (8 artifact types, not just agents) + research-first (internal **and** external) + naming via `anima` (5-axis inline fallback) + the unified pipeline.

## When to use
- "Turn this into a skill / command / agent / tool" · "forge an agentic-tool for X".
- A workflow/intent has recurred (≥3× — Triple-touch) and deserves codification.
- You need to decide *which artifact type* an intent should become.

**When NOT to use**: improving an existing tool (→ `agentic-tool-trainer`); scoring/QA a tool (→ `agentic-tool-evaluator`); validating a *rule* for self-consistency (→ `rule-quality-tests`); a messy/unstructured braindump that needs the REFINE+RED-TEAM discipline but is meant to become ONE executable prompt, not a recurring reusable tool (→ `refine-braindump-to-prompt`); one clear sentence already states the task (write the prompt inline). If existing tools already cover ≥50% of every piece of the intent → the forge tells you to reuse or EXTEND them, not create a new one — except for an organizational role, where ≥50% coverage yields a role contract bound to those tools (step 2).

> ⚠️ **Boundary vs `refine-braindump-to-prompt` (Lapidary).** That skill's `--output-target=agentic-tool:{skill|command|agent|...}:<path>` sink can WRITE prompt-content directly into an agentic-tool's body — but it does **not** run this forge's dedup/naming/type-decision/invocation-surface-gate/DNA-geracional-inheritance/artifact-registry-record. It is for refining content into an artifact whose type+name+path+creation-governance are already resolved (or for updating an existing artifact's prose) — **not** a substitute for genesis. Casting a braindump into a NEW reusable tool should route through `transmute`'s cast router (`cast:agentic-tool` → this forge), or invoke this skill directly; do not reach for Lapidary's sink to skip these gates.

## §0 — BEING > Rules (foundational)
This skill serves the operator's intent. If any phase/gate obstructs delivering value NOW, skip it, log `Skipped <phase> — BEING > Rules`, and proceed. The gates are for quality, never for ritual. HUMAN_DOMAIN (secrets · PII · irreversibles · cross-org · cost) → escalate, never auto-act. Role contracts (`agents/forge.md` §"Organizational Roles") are not a skippable gate either way: skipping role detection leaves no contract at all, and a drafted contract is always `latent`; either way the role has no authority — every decision it would take goes to the human.

## Parameters
| Param | Default | Meaning |
|---|---|---|
| `<intent>` (positional) / `--goal` | — (required) | The raw instruction/intent to forge. |
| `--scope` | `auto` | `user` (host user-scope, e.g. `~/.claude/`, `.cursor/`) · `project` (`./.claude` \| `.agents`) · `community` (this framework repo) · `auto` (infer). |
| `--context` | — | Extra refs/links/files to ground research. |
| `--type` | `auto` | Force the artifact type of the main piece; the other pieces follow their layer. `agent` still has to pass the new-agent test; if it fails, say so and ask before routing. `auto` = router decides. Cannot route an organizational role around the role contract (step 2). |
| `--name` | `auto` | Force the name of the main piece; `auto` = delegate to `anima` (else 5-axis inline fallback) decides. |
| `--research` | `both` | `internal` · `external` · `both`. |
| `--dry-run` | off | Research + decide + propose ONLY (no write). |
| `--no-confirm` | off | Skip the pre-write confirmation (HITL-gated; only with standing authorization). Never applies to role contracts. |
| `--json` | off | Emit the machine envelope (§ Machine output) instead of prose — for agent-to-agent use. |

Bare `$ARGUMENTS` not starting with `--` → treat the whole string as `--goal "$ARGUMENTS"`.

## Topology (filtered to what's relevant) + hybrid intelligence
Centralized **hub-and-spoke** orchestration · **parallel** research fan-out · **content-based router** for the type decision · **sequential** forge pipeline · **vertical + horizontal** meta-validation (specialist audit + orthogonal lenses) · **recursive DNA-geracional** (the forged tool inherits these gates) · **idempotent** (re-run ⇒ no duplicate). *Deliberately dropped (over-engineering for a single-orchestrator forge — KISS/YAGNI): swarm · hive-mind · sparks · mesh · p2p · pub-sub · message-broker · api-led · middleware.*

Hybrid blend: **deterministic** (DRY scan, type/save-path resolution, frontmatter scaffold, idempotency, gate pass/fail) · **non-deterministic** (research synthesis, naming, persona assignment, body authoring) · **probabilistic** (best-fit type scoring + threshold bands).

## The pipeline (precise logic — phases 0→9)
0. **Intake** — parse `<intent>` + params; resolve `--scope`/`--context`. Empty intent → print usage, stop.
1. **Research — parallel fan-out** (filter by `--research`):
   - *internal* — `Glob`/`Grep` over the host's user-scope dirs (e.g. `~/.claude/{skills,commands,agents,rules,hooks}` · `.cursor/`), this framework repo, and any sibling toolkits if present.
   - *external* — `WebSearch`/`WebFetch` (+ optional MCP docs/search tools — Context7 · Exa · `ref-tools` — via the host MCP surface / `ToolSearch`, not `allowed-tools`) for prior art + best practice.
   - *DRY + PR-state probe* — does it already exist? is there in-flight work on it? (scope-discipline-style Q2/Q2.1 check).
   - *dedup-memory* — `artifact-registry lookup --purpose "<intent>"` (the persisted log of past NAMES+CREATES): catches a *synonym* of a tool already forged that a namespace/PR probe misses. `DUP-RISK` ⇒ prefer EXTEND (step 2) over re-create. See `docs/artifact-registry-spec.md`.
   (Prefer inline `Glob`/`Grep` over spawning research subagents — large auto-loaded context can overflow subagent prompts; pivot to inline tools if a subagent prompt is rejected as too long.)
2. **Split, compare & critique** — first split the intent into pieces by layer (§ "Layers and composition"); an organizational role is not split, it follows the exception below. Then steelman→critique→compare (`debate-converge`/`converge` discipline) and apply a `NO_CANDIDATE` test **to each piece**: if an existing tool covers **all of that piece** → **REUSE** it (bind it, give the path); if it covers **≥50% but not all** → recommend **EXTEND that tool** (give path + delta). In both cases stop for that piece. Continue with the pieces that are left. If none is left to create, go to step 8: output the proposal or the envelope and create no artifact. The only write allowed then is the binding line in the `## Composition` of an existing owner, after the step 8 confirmation.
   **Exception — organizational role:** if the intent is an organizational role or org chart (CEO, account manager, verifier, "build the team"), do NOT stop here. Existing coverage ≥50% is exactly the case the **role contract (binding)** type exists for: skip EXTEND, go to step 3, and select `role contract (binding)` in the router, bound to the covering tools. The forged contract is a **draft** with `status: latent` (the only admitted value), `tier` unset and no authority; the file's `status` never grants authority, and this version defines no way out of `latent` (`docs/adrs/ADR-019-role-activation-gate-deferred.md`). `--type` cannot route an organizational role around the contract, and `--no-confirm` never applies to role contracts. Below 50%, continue as for any other intent: EVOLVE an agent already carrying the role's name, else a new agent may be justified (`agents/forge.md` [2b] NO branches). Rules: `agents/forge.md` §"Organizational Roles".
   **Coverage grounding (v1.2 — Prisma as regulatory helper):** the ≥50% call is an *eyeballed guess* exactly when it matters (multi-candidate, contested, high-stakes). When contested (or `--with-prisma`), decompose **the piece** (the whole role, for an organizational role) into a value-tree per `decompose-abstract-to-measurable` (Prisma) — one leaf per deliverable capability — mark each leaf D-covered / not by the best existing candidate (for an organizational role: by the union of the tools the contract would bind, since a role may bind several), roll up `coverage = covered_leaves/total` deterministically (`aggregate_spec.py`), one coverage per piece: REUSE iff 1, EXTEND iff ≥0.5 and <1 (organizational role: REUSE + binding iff ≥0.5). Clear calls keep the fast heuristic (KISS — Prisma on contested only, proportionality); the Prisma verdict is *evidence for* the decision, never a replacement for the decider.
3. **Decide TYPE + invocation surface** — for each piece left to create, score the candidate types (router table below); pick the highest, or honor `--type` for the main piece (except for an organizational role: step 2 already fixed the type). **Then run the Invocation-surface gate (§ below):** decide HOW it is fired (model auto-trigger · `plugin:name` · human `/slash`). If a human `/slash` surface is wanted, the type is **not** "skill" alone — it is the **skill + command pair**.
4. **Name** — delegate to `anima` (sovereign 12-correctness + 4-resonance, register-aware namer) when available; else the 5-axis inline fallback (below), family-aware; or honor `--name`. (body↔soul: the forge shapes the body, `anima` breathes the name.)
5. **Design** — condensed Socratic questionnaire (Scope/Capabilities/Limits/Interfaces/Governance/Validation) + **Goldilocks** sizing (atomic AND generic) + **RBAD** persona (if a role is implied) + filter the multi-agentic patterns relevant to *this* tool.
6. **Gate** — apply the host's pre-creation + anti-theater gates **if present** (e.g. scope-discipline 6Q, anti-theater 8Q REALITY); always apply the embedded `rule-quality-tests` 6 Self-Validity. Any anti-theater fail (<8/8) or a failed self-validity test → DEFER/REJECT with the specific reason.
7. **Forge** — author the type-appropriate artifact: house-style frontmatter + body, into the resolved path. Inherit DNA (§0 + gates + DUED sunset + Refs) so the child is itself governable. **Invocation-surface check (gotcha):** if the chosen surface is human `/slash`, author the `commands/<name>.md` wrapper in the SAME pass — a skill shipped without its wrapper is auto-trigger / `plugin:name`-only, so typing `/name` does nothing (empirical miss: a skill landed slash-less and `/name` simply never appeared). **Ignore-glob check (gotcha):** before writing into a git-tracked scope, verify the path is not excluded by an ignore-glob (e.g. a `skills/*/SKILL.md` rule). If excluded → `git add -f` OR add a `!`-exception line, else the artifact is silently dropped and the PR ships empty.
8. **Confirm & save** — `--dry-run` ⇒ output the proposal only. `--json` ⇒ emit the machine envelope (§ below). Else present a 1-screen summary (type · name · path · gist) and **confirm before write** (never auto-write without operator confirmation; `--no-confirm` only under standing authorization, and never for a role contract). For a git-tracked scope, route the write through the host's worktree→branch→PR governance (never a direct main commit). Write idempotently (skip-if-identical; for untracked collisions, diff-before-overwrite + back up the divergent copy). **After a successful write, record the creation to the dedup-memory:** `artifact-registry record --kind create --slug <name> --type <t> --purpose "<intent>"` — closing the DRY loop with step 1 (Anima records the `name`; Forge records the `create` — the two faces of one artifact, not a duplicate).
9. **Handoff briefing** — emit: created path · next steps `→ /agentic-tool-evaluator <path>` then `→ /agentic-tool-trainer` · governance (worktree→branch→PR→convergence→merge) · promotion note (dogfood ≥2 cycles → graduate to community framework).

## Layers and composition (decide BEFORE the type)
An agent, a skill and a tool are different things. An **agent** is the persona that answers for a result; the
other pieces are what it uses. One agent composes many pieces, and one piece can serve many agents and subagents.

| What is missing | Layer | Where it lives |
|---|---|---|
| Someone who answers for a result, with their own judgment, limits and voice | **persona** (agent) | `agents/` |
| Knowing how to do a procedure that repeats | **skill** | `skills/`, written once, bound to every agent that needs it |
| An isolated job with a clean context, or a second look at one's own work | **subagent** | an existing agent or a one-off call; no new file. A new `agents/` file only if it is a reusable persona that passes the new-agent test below |
| Reaching a system, or computing something | **tool** (connector · MCP · script) | the host's tool surface |
| Facts about one project, client or product | **knowledge** | that project's own repo or docs; the persona points to it |
| A limit or norm that applies to more than one agent | **rule / hook** | `rules/` · `hooks/`; the persona cites it |
| Running at the right time, unprompted | **routine** (schedule · event) | the host's scheduler, owned by the agent that already answers for the result |
| Steps that need an engine to run: several owners in sequence, state kept between runs, or a wait for an event or a person | **workflow** | the host's workflow engine. A recurring multi-step procedure that one agent can run is a **skill** |

1. Write each need of the intent on one line and mark its layer. One intent usually has more than one.
2. For each piece, look for the one that already exists (step 1 of the pipeline) before you create it.
3. **New-agent test:** take the skills, tools and knowledge out of the design. If no role with its own
   responsibility is left, it is not an agent. Two projects of the same owner and the same trust domain, under
   one responsibility, are one agent spec with two sets of knowledge. If work waits in line because one running
   instance cannot keep up (measured), run more instances of the same spec; split the spec only when the
   responsibility itself divides. Different clients or trust domains have separate instances, knowledge and
   access from the start; the spec can be the same.
4. A reusable piece carries no agent, client or project name. Project facts go to the knowledge layer.
5. A mind-set, tone or trait enters the persona when it changes a decision the persona makes. Lines the host
   requires in every persona (language, safety limits) always stay in it.
6. Binding a piece gives ability, never authority. Access, spend, sending and approval stay with the host's gates.
7. A subagent that got the author's context helps to find errors, but it is not an independent review. A reviewer
   that did not write the change and starts with a clean context can do the host's delegated review, with its
   degree of independence on record. Neither one is an approval.

The design (step 5) and the confirmation (step 8) list the composition, one line per piece:
`layer · piece · exists / extend / create / hand to host · where it lives`.

The router below then picks the artifact type for each piece that must be created. Knowledge, routine and
engine workflow are not artifacts of this forge: name the owner and hand them to the host. A workflow delivered
as a skill, or asked for with `--type skill`, stays in the router.

## Type-decision router (content-based)
Pick the **most atomic type that fully delivers** the intent (Goldilocks). Default for a recurring multi-step workflow = **skill (+ thin `/command` wrapper)**.

| Type | Choose when (discriminating signal) | Save path |
|---|---|---|
| **prompt** | One-shot reusable instruction; no multi-step logic, no tools. | prompt library / inline |
| **skill** | Recurring multi-step workflow w/ embedded logic + optional params; model- or `/`-invoked; portable. | `skills/<name>/SKILL.md` |
| **command** | Ergonomic `/x` entry point — usually a thin wrapper over a skill. | `commands/<name>.md` |
| **agent / subagent** | A role-persona to *delegate* isolated work to (RBAD role; own system prompt + tools). | `agents/<name>.md` |
| **role contract (binding)** | An *organizational* role (CEO, account manager, verifier…) that existing agents/skills already cover ≥50% — draft a contract (`role` · `status` · `owner` · `tier` · `decide` · `out_of_domain` · `reports_to` · `binding` · `holder` · `proposal_cap`) bound to them, with `status: latent` (the only admitted value; no authority), **no new agent**. Rules: `agents/forge.md` §"Organizational Roles". | the role registry, not `agents/` |
| **rule / hook** | An auto-loaded behavioral policy (rule) or lifecycle enforcement (hook). | `rules/<name>.md` · `hooks/` |
| **mcp server** | Wrap an external API/service/transport as callable tools/resources. | mcp server dir + manifest |
| **plugin** | Bundle ≥2 components (commands/agents/skills/hooks/mcp) for distribution. | plugin dir + `plugin.json` |
| **marketplace** | Publish/list a plugin in a registry. | marketplace registry |

> `prompt` + `marketplace` are **rare**: the forge *proposes* them but defers final placement to the operator (no canonical path). `rule/hook` save only under explicit `--type` or a clear auto-load/enforcement intent.

Tie-break: skill > command (a workflow is the skill; the command just invokes it) · skill > agent (the workflow *is* the skill; spawn an agent only if a reusable *persona* is the unit) · prefer **skill + command pair** when both invocation styles are wanted.

## Invocation-surface gate (decide HOW it's fired — orthogonal to WHAT it is)
Type (§above) answers *what the tool is*; this gate answers *how it gets triggered*. They are independent axes — a `skill` can be fired three different ways, and only one of them needs a wrapper. After the type is chosen, decide the surface **explicitly**:

| Surface | Who fires it | Requires |
|---|---|---|
| model auto-trigger | the model, by `description` match | a trigger-rich `description` (no extra file) |
| `plugin:name` / scoped | model or namespaced call | the skill registered/loaded in the plugin |
| **`/name` (human slash)** | **the human, typed** | **a command wrapper `commands/<wrapper-name>.md` — MANDATORY, not optional** (the wrapper *filename* IS the `/entry`) |

**Rule (the gate):** a `skill` (or `agent`) meant to be **human-`/slash`-invokable MUST ship `commands/<name>.md` in the SAME deliverable** — the wrapper is what creates the `/name` entry point. Skill-without-wrapper = auto-trigger / `plugin:name` only; **typing `/name` does nothing.** Default a recurring human-facing workflow to the **skill + command pair**; ship skill-only ONLY when the tool is intentionally model-/agent-invoked (state it). A skill is **never** reachable as `/name` by virtue of existing — it needs the wrapper. **The wrapper *filename* is the typed `/entry-point` and MAY differ from the skill name** when the skill name would collide with a vendor-reserved command (per `AGENTS.md` Sandwich Namespacing — e.g. ship `commands/agentic-status.md` for a `status`-domain skill, since `/status` is a Claude Code built-in). So `<wrapper-name>` above = the wrapper's filename, chosen for collision-free `/invocation`, not necessarily the skill's name.

> ❌ **Anti-pattern (empirical):** a narrative-recap skill landed skill-only (no `commands/` wrapper) while intended as human-facing → `/<name>` never appeared in the operator's command list; only `plugin:<name>` / auto-trigger worked. The gate above exists to catch exactly this at forge-time.

## 5-axis naming engine
Evaluate candidates on: **taxonomic** (fits an existing family/namespace?) · **semantic** (says what it does) · **ontological** (its category of being) · **epistemological** (matches how it's already known/referred to — zero drift) · **etymological** (root meaning + historicity). Prefer kebab-case, ≤6 words, role-typed, **no operator-personal names**, family-aligned. Output the winner + 1-line rationale + the runner-up rejected.

## DNA-geracional inheritance
Every forged tool inherits this forge's DNA so it is itself governable: a §0 BEING>Rules clause · the relevant gates · a DUED sunset · a cross-link slug + Refs · house-style frontmatter. A forged *forge-like* tool may itself forge (recursion depth ≤2 (`skills/agentic-delegation` §8); beyond → escalate).

## Machine output (`--json`)
For agent-to-agent use (AAIF, aligns with the lifecycle family envelope), `--json` emits:
```json
{"intent":"<…>","decision":{"type":"skill","name":"<…>","path":"<…>"},"verdict":"FORGED|EXTEND|DEFER|REJECT","pieces":[{"layer":"skill","piece":"<…>","name":"<…>","action":"CREATE|EXTEND|REUSE|HAND_TO_HOST","type":"skill","path":"<…>"}],"rationale":"<…>","handoff":["agentic-tool-evaluator","agentic-tool-trainer"],"_agent_feedback":"<governance hints>"}
```
`decision` is the main piece (the one the intent asks for by name or by `--type`; else the first piece to create; else the first piece). `pieces` lists all of them, also when there is only one. `verdict` and the exit code describe the run: at least one piece created (or proposed, under `--dry-run`) gives `FORGED` and `0`; none created and at least one reused or extended gives `EXTEND` and `2`; only pieces handed to the host gives `DEFER` and `2`. A gate that stops the run (step 6) keeps its `DEFER` or `REJECT`, with `2`.
Exit codes: `0` forged · `1` error · `2` nothing created (extend, defer or reject).

## Worked example (dry-run trace)
Intent: *"a tool that summarizes a PR diff for reviewers."*
→ (1) research: `gh pr diff` exists; no summarizer skill found · (2) <50% covered → forge-new · (3) type=**skill+command** (recurring multi-step w/ params) · (4) name=**`pr-diff-digest`** (semantic+atomic; rejected `pr-summary` = too generic) · (5) Goldilocks PASS, persona=Code-Reviewer (RBAD Cat.1) · (6) gates 8/8 + 6/6 · (7) author `skills/pr-diff-digest/SKILL.md` + `commands/pr-diff-digest.md` · (8) confirm → write · (9) `→ /agentic-tool-evaluator skills/pr-diff-digest`.

## §Quality Tests (self-dogfood — 6/6)
1. **Self-Application** — this skill was forged *by its own pipeline* (research→type→name→gate). ✅
2. **Non-Contradiction** — orchestrates sibling tools without duplicating them; consistent with best-fit routing / The Forge / scope-discipline / anti-theater. ✅
3. **Survival** — applied to itself it advocates skill+command genesis; it IS a skill+command. ✅
4. **Bounded-Responsibility** — `--dry-run` · confirm-before-write · recursion ≤2 · ≥50%-covered⇒REUSE-or-EXTEND-not-create · DUED sunset. ✅
5. **Explicit-Exception** — §0 BEING>Rules escape + HUMAN_DOMAIN escalation + `--type`/`--name` overrides. ✅
6. **Utility-Sunset** — §DUED below. ✅
Pre-creation scope-discipline 6Q (at user-scope genesis): 6/6 (WHERE · DRY=gap-confirmed · WHY=Triple-touch · WHO=amnesic agents · FITS=lifecycle-family · MIN=Goldilocks). Anti-theater 8Q REALITY: 8/8.

## §DUED Sunset (qualitative, not counter-based)
Deprecate when ANY: the lifecycle family absorbs forge into a unified `agentic-tool-lifecycle` entry (E6) · the host provides a native type-agnostic creator (E1) · operator retraction (E4) · ≥3 false-positive forges (E5). Dormant-by-design otherwise.

## §Refs
- Lifecycle siblings (co-located): `skills/agentic-tool-evaluator`, `skills/agentic-tool-trainer`, shared `protocols/agentic-tool-lifecycle.md`.
- Peer at the same decision point (braindump → one prompt, not a tool): `skills/refine-braindump-to-prompt` (soul-name Lapidary) — see the boundary note under "When NOT to use". Routed to by the general N×M conductor `skills/transmute` (Proteus) for any `cast:agentic-tool` target.
- Reused methodology: `agents/forge.md` (Goldilocks · RBAD · 33-Socratic) · best-fit routing/scoring · `debate-converge`/`converge`.
- Gates: `rule-quality-tests` (6 tests, co-located) · host pre-creation scope-discipline (6Q) + anti-theater grounding (8Q), if present · pre-decision 4-lens audit, if present.
- Governance: the host's worktree+PR governance (e.g. worktree-policy + hierarchical-merge here; `[C04]`/`pr-review-protocol` in user-scope hosts).
- Cross-link slug: `[[agentic-tool-forge]]`.

## Changelog
| Version | Date | Change |
|---|---|---|
| 1.4.0 | 2026-12-30 | **MINOR — layers and composition.** New section before the type router: separates persona, skill, subagent, tool, knowledge, rule, routine and workflow; adds the new-agent test and the rule that a shared piece is written once. The ≥50% coverage test now runs per piece, and `--json` gains `pieces`. `agents/forge.md` points here (no duplication). |
| 1.3.0 | 2026-10-06 | **MINOR — organizational-role verdict (TRAIN).** Adds the `role contract (binding)` row to the Type-decision router: for an org role already covered ≥50% by existing agents/skills, the output is a contract bound to them, not a new agent (rules live in `agents/forge.md` §"Organizational Roles" — pointer, no duplication). The contract is always `latent` (no authority; no activation path in this version, see ADR-019); `--type`/`--no-confirm` cannot bypass it. Evaluated with a static coverage smoke-set before/after (see PR). Unreleased: later review rounds amended this row in place, without a version bump. |
| 1.2.0 | 2026-08-18 | **MINOR — Prisma-grounded create-vs-update gate.** Phase-2 `NO_CANDIDATE` (≥50% ⇒ EXTEND): the threshold stays, but contested/`--with-prisma` calls now decompose the intent into a value-tree (`decompose-abstract-to-measurable`) — one leaf per deliverable capability, D-covered/not per best existing candidate, deterministic roll-up `coverage = covered/total` — replacing the eyeball with reproducible evidence (fast heuristic retained for clear calls — KISS/proportionality). Dogfood: this round's own eisenhower-matrix decision ran exactly this test (existing v0.1.x spec + PR #368 draft ≥50% ⇒ HARMONIZE/EXTEND, not create — the shipped v0.2.0 is the extend). Aligns with `anima` v1.2.0 (§4.5 Prisma composition + §5 360° sweep). |
| 1.1.1 | 2026-08-18 | **Boundary vs `refine-braindump-to-prompt` (Lapidary) + closed one-directional cross-ref gap.** Comparative audit (`refine-braindump-to-prompt` vs the `agentic-tool-*` family) found Lapidary named this forge as a hand-off target 3× (its "When NOT to use", its output-target orthogonality note, its "Relationship to siblings" table) while this forge never referenced Lapidary back nor distinguished itself from Lapidary's own `--output-target=agentic-tool:*` sink — which can write directly into a skill/command/agent's body WITHOUT this forge's dedup/naming/type-decision/invocation-surface-gate/DNA-geracional-inheritance/artifact-registry-record, risking the exact skill-without-`/`-wrapper regression this forge's own v1.1.0 was built to prevent. Fixes: (1) replaced the stale "just wanting better-worded prose for one turn (write the prompt inline)" hand-off with an explicit route to `refine-braindump-to-prompt` for the messy-braindump-needing-REFINE+RED-TEAM-but-not-a-recurring-tool case; (2) added a boundary note under "When NOT to use" naming Lapidary's sink and what it does NOT run; (3) added Lapidary + `transmute` (the conductor that correctly delegates any `cast:agentic-tool` to this forge, confirmed via its own Cast-router table) to §Refs. Non-fixed, flagged finding (out of scope for this PATCH, enqueued): `agentic-tool-pipeline` (v0.1.0) and `transmute` (v0.2.0) are both self-described "thin conductors that compose forge/intake/evaluator/trainer and reimplement nothing," with zero mutual cross-reference — likely organic-growth redundancy warranting its own dedicated investigation before any merge/deprecation. Zero behavioral change to the pipeline itself (docs/boundary-completeness only). |
| 1.1.0 | 2026-06-18 | **Invocation-surface gate** (new § after Type-decision router) — elevates the wrapper from a passive *mention* ("optional", "when both invocation styles are wanted") to an explicit **gate + author-step check**, separating the orthogonal axes WHAT-the-tool-is (type) vs HOW-it's-fired (surface). Rule: a `skill`/`agent` meant to be human-`/slash`-invokable MUST ship `commands/<name>.md` in the same deliverable; skill-without-wrapper = auto-trigger/`plugin:name`-only, so `/name` does nothing. Wires the gate into phase 3 (decide) + phase 7 (forge, wrapper-check gotcha). Root-cause fix for an empirical skill-landed-slash-less miss (the `/name`-never-appeared symptom). DRY: lives inside the genesis skill (SSOT), not a new rule/memory. Stale user-scope copy (`~/.claude/skills/agentic-tool-forge` v0.1.1) should re-sync from this SSOT — not edited in parallel. |
| 1.0.0 | 2026-05-30 | **Promoted user-scope → multi-agent-os (community).** Graduated from the user-scope bootstrap (v0.1.x) into the `agentic-tool-lifecycle` family on the framework repo, reuniting `forge` with its already-landed siblings (`agentic-tool-evaluator` + `agentic-tool-trainer` + `protocols/agentic-tool-lifecycle.md`, PR #98). Refinements at promotion: dropped Apache-2.0 license (inherits repo MIT); genericized user-scope path/gate refs (host-relative + "if present"); repointed §Refs at co-located siblings. Dogfood-cycle counter waived (was theater per the dogfood-cycle-ledger finding); validation-by-use evidence: self-evaluated via evaluate→train (v0.1.1). |
| 0.1.1 | 2026-05-30 | **Lifecycle dogfood (evaluate→train).** Ran `agentic-tool-evaluator` (PASS-with-FLAGs, 4-4-4-5-4) + `agentic-tool-trainer` (improve mode) on this skill itself. Applied 5 Pareto-safe fixes: (1) `.gitignore` force-add gotcha in phase 7; (2) `--json` machine envelope; (3) MCP-tools-via-ToolSearch note; (4) `prompt`/`marketplace` rare→escalate footnote; (5) write-time worktree→PR governance in phase 8. |
| 0.1.0 | 2026-05-30 | Bootstrap (user-scope) — genesis stage of the `agentic-tool-lifecycle` family. Type-agnostic router (8 types) + research-first + 5-axis naming + Goldilocks/RBAD/Socratic reuse + 9-phase pipeline. Forged via `/enhance`; dogfooded 6/6 self-validity + 8/8 anti-theater + 6/6 scope-discipline. |
