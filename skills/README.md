# Agent Skills

## Overview

This folder contains reusable Agent Skills for the Multi-Agent OS framework. Skills follow the [Agent Skills open standard](https://agentskills.io) (SKILL.md format) and are compatible with 30+ AI tools including Claude Code, Cursor, Codex, Gemini CLI, Kiro, VS Code, GitHub Copilot, Goose, and others.

> **Inventory provenance**: the 2026-08-25 refresh generated 87 rows from skill frontmatter `description`; `openrig-concierge` was added by hand 2026-09-23, `harness-concierge` by hand 2026-09-24, and `roadmap-tree-projector` on 2026-09-24. **Current snapshot 2026-10-08**: the table lists 93 git-tracked top-level skills (`person-agent-creator` added by hand 2026-10-08), including `live-session-continuity-recovery` and `session-to-vault`; `spec-backlog-ticket-reconciler` added by hand 2026-10-13 brings it to 94, and `ratchet-loop` by hand 2026-10-25 to 95; `claude-concierge` (successor, old name kept as an alias) on 2026-10-26 brings it to 96, and `fleet-campaign` by hand 2026-10-21 to 97, `virtuous-spiral` by hand 2026-10-25 to 98, and `verified-agentic-session-model` (by hand 2026-10-19, PR #421) to 99, and `instrument-self-heal-relay` by hand 2026-10-30 to 100, and `session-catalog` (added by hand 2026-09-24 on its branch, landed 2026-10-30) to 101, and `session-wrapup` (by hand 2026-11-05, PR #570) to 102, and `libras-writing-bridge` (Ponte de Escrita Surda (Libras), added by hand 2026-11-13) to 103, and `proactive-hour` (by hand 2026-12-05) to 104, and `project-push-pulse` and `prosperity-pulse` (by hand 2026-12-07) to 106, and `prosperity-hour` (by hand 2026-12-07, the engine of `prosperity-pulse`) to 107, and `owner-style-drafter` (by hand 2026-12-18), and `openbot-concierge` (by hand 2026-12-28), and `primary-source-trace` (by hand 2026-12-16, landed later). **Recount 2027-01-02**: `git ls-files 'skills/*/SKILL.md'` lists 129 top-level skills; this table has 119 rows (10 skills are missing from it: to be added in a separate docs PR). Earlier running counts in this note were stale. The dependency graph covers the session/agentic-tool/governance core families (edges extracted from `maos:` refs, `[[wikilinks]]`, `skills/` path refs in SKILL.md bodies); it is not an exhaustive dependency inventory.

## Available Skills (129)

| Skill | Directory | Description |
|-------|-----------|-------------|
| `9router-concierge` | `9router-concierge/SKILL.md` | Concierge / health-check / inventory / router for the operator's **9Router** gateway (local OpenAI-compatible AI gateway). |
| `agent-select` | `agent-select/SKILL.md` | Analyze tasks and recommend optimal sub-agent(s) for execution |
| `agentic-delegation` | `agentic-delegation/SKILL.md` | Use when about to spawn a subagent/skill/task (Task tool, Agent tool, /command). |
| `agentic-mind-seed` | `agentic-mind-seed/SKILL.md` | Paste-ready operating instruction (English and pt-BR) that gives an agent autonomy with responsibility: when to act without asking, re-anchoring, OODA x PDCA with bounded look-ahead, honest reporting, and passing the seed and its limits on when delegating. |
| `agentic-session-harness` | `agentic-session-harness/SKILL.md` | Generic, vendor-neutral session-observability engine (ASH — Agentic Session Harness). |
| `agentic-tool-evaluator` | `agentic-tool-evaluator/SKILL.md` | Use when you need to evaluate, test, score, benchmark, or QA an agentic-tool (a skill/SKILL.md, agent, subagent, slash-command, prompt, or MCP-tool) — |
| `agentic-tool-forge` | `agentic-tool-forge/SKILL.md` | Use when you want to turn a raw intent/instruction into a REUSABLE agentic-tool — e.g. |
| `agentic-tool-intake` | `agentic-tool-intake/SKILL.md` | Use when you have a CANDIDATE tool that already exists (an external repo/MCP/plugin/skill someone found, e.g. |
| `agentic-tool-pipeline` | `agentic-tool-pipeline/SKILL.md` | Conductor of the agentic-tool lifecycle — given ANY --source-object (intent · url · plugin · marketplace · path to an existing tool), ROUTE it to the  |
| `agentic-tool-trainer` | `agentic-tool-trainer/SKILL.md` | Use when you want to improve, tune, coach, or evolve an existing agentic-tool (skill/agent/subagent/command/prompt/MCP-tool) based on its eval results |
| `anima` | `anima/SKILL.md` | Generate ONE precise name/identifier for anything (files, modules, DBs, agentic-tools, brands, media, prompts). |
| `anti-conflict` | `anti-conflict/SKILL.md` | Prevent file conflicts between multiple AI agents working in parallel |
| `atomize-and-route` | `atomize-and-route/SKILL.md` | Given ANY content (braindump · prompt · doc · transcript · insight · gap · pendency · idea · template) decompose it into TYPED knowledge atoms (norm · |
| `instrument-self-heal-relay` | `instrument-self-heal-relay/SKILL.md` | Instrument, port or audit ANY script/program (bash · python · node · other) into the self-heal-relay model: unexpected fault → redacted log + UNTRUSTED prompt → AI-harness pool → agent proposes, human reviews; intentional exits never relay. |
| `audit` | `audit/SKILL.md` | On-demand audit and analysis of agent orchestration flows via Sentinel Protocol |
| `auto-pilot` | `auto-pilot/SKILL.md` | Autonomous unattended orchestration entry point. |
| `bitbucket-pipeline-watch` | `bitbucket-pipeline-watch/SKILL.md` | Use when an agent needs to WAIT for a Bitbucket Cloud pipeline/build to finish and act on the outcome — instead of fixed-interval polling. |
| `bot-finding-arbiter` | `bot-finding-arbiter/SKILL.md` | Soul-name **Praetor**. |
| `braindump-to-tool` | `braindump-to-tool/SKILL.md` | Compose-only preset for a braindump that is the OBJECT of a tool-forging run: world gate, nested-directive report, prior-art probe. |
| `chief-of-staff` | `chief-of-staff/SKILL.md` | Operator-facing work-focus conductor — the human twin of the agent-facing reactivate/Entelecheia. |
| `claude-concierge` | `claude-concierge/SKILL.md` | Front desk for the Claude product surfaces (claude.ai web, desktop, Claude Code, Projects, bots/agents, Duet): picks the surface, loads its reference, researches current docs, routes to the specialist tool. Guarded Claude Code install. Successor of `claude-code-concierge` |
| `claude-code-concierge` | `claude-code-concierge/SKILL.md` | Deprecated alias of `claude-concierge` |
| `content-recast` | `content-recast/SKILL.md` | Use when you need to RE-TARGET a piece of your own technical content for a DIFFERENT audience, abstraction level, intent, or language — then optionall |
| `context-prep` | `context-prep/SKILL.md` | Prepare optimal context package before delegating tasks to sub-agents |
| `converge` | `converge/SKILL.md` | Converge ≥2 AI-agent proposals into one validated synthesis via a 5-act protocol (steelman → critique → compare → synthesize → reject-log). |
| `convergence-engine` | `convergence-engine/SKILL.md` | Iterative multi-agent quality-convergence engine: a deterministic harness that bounds and verifies probabilistic cognition to lift a result toward (bu |
| `corpus-firing-audit` | `corpus-firing-audit/SKILL.md` | Use to audit whether a governance corpus is ALIVE or THEATER — does each rule/memory/instruction actually FIRE at a live decision point, or is it pres |
| `council-gate` | `council-gate/SKILL.md` | Pre-HITL democratic council-authorization gate (soul-name Boule). |
| `decision-capture` | `decision-capture/SKILL.md` | Capture a non-trivial agent decision (with sources + rationale + spec-alignment) into the ASH decision-audit trail via `agentic-decide`, so it can lat |
| `decompose-abstract-to-measurable` | `decompose-abstract-to-measurable/SKILL.md` | Use when a task, DoR, DoD, metric, KPI, or acceptance criterion is ABSTRACT ("is this good / healthy / professional / beautiful / stylish / risky / in |
| `delegate-governance` | `delegate-governance/SKILL.md` | Emit the correct governance prompt (init / dna / finalize) before, during, and after delegating to a sub-agent. |
| `deliberate-coding` | `deliberate-coding/SKILL.md` | MAOS-native deliberation-before-coding guardrail principles (L0 substrate, content-not-runtime). |
| `derive-system-from-goal` | `derive-system-from-goal/SKILL.md` | Given a goal, derive the MINIMAL RECURRING SYSTEM (the vehicle) that conducts to it — BEFORE pursuing it. |
| `directive-braindump-triage` | `directive-braindump-triage/SKILL.md` | Use to triage an operator directive-braindump (a scratch of mixed directives, e.g. |
| `dogfood-ledger` | `dogfood-ledger/SKILL.md` | Count real dogfood cycles per agentic-tool (the ≥2-cycle promotion gate authority). |
| `eisenhower-matrix` | `eisenhower-matrix/SKILL.md` | List unresolved pendencies for --scope=[current\|session\|repo\|vault\|all] ordered by Eisenhower matrix (Q1 urgent+important → Q4). |
| `enhance-pipeline` | `enhance-pipeline/SKILL.md` | Drive ONE feature/enhancement through the full divergent→convergent→deliver lifecycle: EXPAND (analyze · internal+external research · find gaps/fails/ |
| `find-docs` | `find-docs/SKILL.md` | Retrieves and queries up-to-date documentation and code examples from Context7 for any programming library or framework. |
| `fleet-campaign` | `fleet-campaign/SKILL.md` | Converge a FLEET of provider-managed resources (N repos across M owners/orgs, N accounts, N clusters) to ONE declared configuration state, in measured rounds. Soul-name Classis. |
| `founder-playbook` | `founder-playbook/SKILL.md` | Diagnose where an AI-native startup is in its lifecycle (Idea → MVP → Launch → Scale) and route to the right stage discipline. |
| `founder-stage-idea` | `founder-stage-idea/SKILL.md` | Idea-stage discipline for an AI-native startup: validate that a real, specific, frequent problem exists — and that your solution addresses it — BEFORE |
| `founder-stage-launch` | `founder-stage-launch/SKILL.md` | Launch-stage discipline for an AI-native startup: turn early traction into a repeatable, channel-driven growth engine and build the company around the |
| `founder-stage-mvp` | `founder-stage-mvp/SKILL.md` | MVP-stage discipline for an AI-native startup: turn a validated problem into the smallest focused product that real users actually use, while moving f |
| `founder-stage-scale` | `founder-stage-scale/SKILL.md` | Scale-stage discipline for an AI-native startup: build systematic, mature-org growth and a defensible moat while keeping the lean AI-centered structur |
| `gap-loop` | `gap-loop/SKILL.md` | Harness-agnostic, self-driven, self-scored condition-loop that drives a GAP-REGISTER (G1..Gn) to convergence — loops until [every gap dispositioned (f |
| `goal-recovery` | `goal-recovery/SKILL.md` | Recover a work session's real INTENT from its own live/context state — motivations, DoR, context, scope, and the objective tree {originating, primary, |
| `ground-truth-check` | `ground-truth-check/SKILL.md` | Reconcile claims (summary, handoff, plan, report) with observable state before the dependent action: MATCH / DRIFT / UNVERIFIABLE ledger, per-component resource gate, checkout custody, executor capability. Read-only. |
| `harness-concierge` | `harness-concierge/SKILL.md` | Researched expert on ~40 AI-coding harnesses (MCP config paths/formats/CLIs); drives `bin/harness-mcp-sync` to plan/apply/verify one MCP SSOT across all of them. Soul-name Dragoman |
| `harness-session-search` | `harness-session-search/SKILL.md` | Find which AI-harness sessions on this machine mention a term (path, worktree, branch, text): one redacted JSON line per session with liveness, lifecycle hint and resume command. Read-only. |
| `hierarchical-merge` | `hierarchical-merge/SKILL.md` | Enforce hierarchical merge protocol - branches merge to parent, not directly to main |
| `ichnos` | `ichnos/SKILL.md` | Use to apply Google-Analytics-style usage analytics to our OWN agentic-tools corpus — attribution (how was a skill actually reached: a direct /command |
| `lens-dispatch` | `lens-dispatch/SKILL.md` | Deterministic dispatcher of cognitive lens-stacks per work-graph node. |
| `libras-writing-bridge` | `libras-writing-bridge/SKILL.md` | Use when interpreting written Portuguese from a Deaf Libras user, or when drafting a simple adult Portuguese message for a Deaf reader. Draft only; not a sign-language interpreter. |
| `live-session-continuity-recovery` | `live-session-continuity-recovery/SKILL.md` | Read-only recovery of this exact active conversation: source coverage, ordered corrections, evidence, and one proposed next action. |
| `maos-concierge` | `maos-concierge/SKILL.md` | Concierge / onboarding / guide / router / capability-detector / governance-anchor for the ENTIRE Multi-Agent OS (MAOS) framework — its agents, skills, |
| `memory-gateway` | `memory-gateway/SKILL.md` | Use when creating, updating, superseding, archiving, reading, searching, or walking the persistent memory corpus. |
| `morning-briefing` | `morning-briefing/SKILL.md` | Deterministic SitRep briefing of operator work state (repos/PRs/tasks/memory) for fast context restore. |
| `mvv-synthesis` | `mvv-synthesis/SKILL.md` | Synthesize Mission, Vision, Values from ontological analysis output |
| `notebooklm` | `notebooklm/SKILL.md` | Route NotebookLM work between the notebooklm-py CLI, the notebooklm-mcp-cli MCP server, and the `@notebooklm-mcp` Claude Code toggle. |
| `omniroute-concierge` | `omniroute-concierge/SKILL.md` | Concierge / health-check / inventory / router for the operator's **OmniRoute** gateway (v3.8+ local AI proxy). |
| `on-call-shift` | `on-call-shift/SKILL.md` | Hold an on-call shift as one accountable holder with a persisted lease and cursor; run a work loop (dispatch in the intake turn, never idle without a host wakeup armed, close at the principal's deadline or spend cap); start the given list or adopt one eligible item from authorized trackers; hand off only on the successor's ACK; report DEGRADED when the runtime cannot wake the exact supervisor. |
| `ontological-analysis` | `ontological-analysis/SKILL.md` | Analyze repository through 8 philosophical dimensions for MVV extraction |
| `ooda-loop` | `ooda-loop/SKILL.md` | Run a profile-aware, bounded delivery loop when work arrives through chat, ticket, backlog, specification, PR, hook, webhook, bootstrap or prototype. |
| `opendesign-concierge` | `opendesign-concierge/SKILL.md` | Concierge / onboarding / guide / capability-detector for the Open Design platform (`nexu-io/open-design` — the open-source, agent-native, local-first  |
| `openbot-concierge` | `openbot-concierge/SKILL.md` | Front desk for OpenBot (openbot.run): how-to, limits, errors and release news, confirmed at the installed version and official sources, with NOT VERIFIED when there is no proof. Guides only. |
| `openrig-concierge` | `openrig-concierge/SKILL.md` | Concierge and guarded operator for OpenRig (the `rig` CLI that runs Claude Code and Codex seats as one rig): explains, operates and diagnoses rigs; routes to first-party `rig context get` refs; owns tiers and trust gates. Crews on target repositories are a hard STOP until #453. |
| `opera-debrief` | `opera-debrief/SKILL.md` | Use when you want to deliver a session/work recap as a FAITHFUL, dosed NARRATIVE — a "summary as an opera": a short story-arc (acts) with measured hum |
| `operator-quote-capture` | `operator-quote-capture/SKILL.md` | Use when operator says "salva isto", "tome nota", "remember this", "from now on", "capture this rule/tip", OR when detecting substantive operator quot |
| `owner-style-drafter` | `owner-style-drafter/SKILL.md` | Learn the owner's writing style per relationship (global → category → contact) and draft replies in that voice for e-mail, WhatsApp, Discord, Slack and Telegram; draft-first, with a deterministic disclosure policy gating assisted or autonomous sends. |
| `person-agent-creator` | `person-agent-creator/SKILL.md` | Create or elevate a PERSON-AGENT: a thinking-archetype agent modeled on the publicly documented reasoning of a subject (living or deceased person, fictional or archetypal figure, collective, or non-human), declared by `subject_class` — never an impersonation. |
| `pii-masking` | `pii-masking/SKILL.md` | Synchronous CI-time PII detection — CPF Modulo-11 (algorithmic checksum, not just regex), RFC 5322 email subset (catastrophic-backtracking-safe), E.16 |
| `postflight` | `postflight/SKILL.md` | Use at the END of a session/action — especially before the operator compacts or clears the conversation — to close the workspace out cleanly and hand  |
| `praxis-audit` | `praxis-audit/SKILL.md` | Self-referential session-method audit — turn the firing/theater lens onto THIS session's OWN enacted methods/tools (not the standing governance corpus |
| `preflight` | `preflight/SKILL.md` | Use at the start of a session or before starting an action/task in any git repo to get the workspace into a correct, healthy, isolated, ticket-anchore |
| `primary-source-trace` | `primary-source-trace/SKILL.md` | Trace a secondary source (video, post) to its primary source, list the practices with citations and decide adopt / adapt / discard. Script: metadata, ranked primary-source candidates and transcript from one URL, with an official-transcript-page fallback; exit 3 when YouTube blocks the transcript; fetches only public http(s) addresses. |
| `proactive-hour` | `proactive-hour/SKILL.md` | A Hora da Pró-atividade: compose-only hourly (24x7) proactive heartbeat. Stops bleeding, inventories worlds OK/DEGRADED/AUSENTE with a state hash (silent and model-free when nothing changed), ranks deterministically (bleeding first, fail-closed A/B/C) and sizes minds by risk. Composes on-call-shift, work-compass, pulse, work-drain, ooda-loop and virtuous-spiral. |
| `project-push-pulse` | `project-push-pulse/SKILL.md` | A Hora da Entrega: one parameterized, event-first pulse (GitHub push/PR/issue/CI; 60-min clock only as a safety net with no-op backoff) that drives one project to 100% completeness and delivered user value. One owner per instance; reuses proactive-hour's script; composes pulse. |
| `prosperity-pulse` | `prosperity-pulse/SKILL.md` | A Hora da Prosperidade: signal-first pulse that prepares an AI-driven app or service up to a ready package (thesis, prototype, landing, proposed price) and stops at the last reversible step. Reuses proactive-hour's script; composes pulse. |
| `prosperity-hour` | `prosperity-hour/SKILL.md` | Motor da Prosperidade: the venture engine of `prosperity-pulse` (A Hora da Prosperidade). Ledger with founder-playbook stages, deterministic ranking with kill rules and one build slot, A/B/C/X action gate (money, accounts, terms, public launch and prod are one-tap operator cards; trading and spam never) and a minds floor from the operator's traits (≤ 33). Composes proactive-hour, founder-playbook, anima and agentic-tool-forge. |
| `proofread` | `proofread/SKILL.md` | Use when FINALIZING any text artifact — a doc / ADR / README / ticket body / PR description / commit message / release note — to check GRAMMAR (pt-BR  |
| `pulse` | `pulse/SKILL.md` | Reorient and prioritize known work: dependencies, Eisenhower quadrants, proposed routes; preview by default, persistence opt-in. |
| `quiesce` | `quiesce/SKILL.md` | Drive the current work session to QUIESCENCE — a steady state with no pending work: no open ticket/gap/fix/failure/PR, every PR green, every PR commen |
| `ratchet-loop` | `ratchet-loop/SKILL.md` | Round-scored productivity loop (HOTL within an inviolable HITL floor): six phases over an intent tree in BOTH directions — RECOVER (backward) → MEASURE (4 counters, at source) → DECIDE (forward) → EXECUTE → VERIFY → INTROSPECT (Repair on a refuted premise, Evolution on a measured gain). A round that moves none of the four counters is reported BUSY, not virtuous. |
| `reactivate` | `reactivate/SKILL.md` | Cold-start reactivation conductor for new-fresh-born amnesic agents. |
| `red-team` | `red-team/SKILL.md` | Decide WHEN an adversarial red-team is MANDATORY for an action, and HOW deep — then route to the right existing primitive (build nothing new). |
| `refine-braindump-to-prompt` | `refine-braindump-to-prompt/SKILL.md` | Lapidate ONE raw operator braindump into ONE polished, ready-to-execute PROMPT. |
| `request-carried-authorization` | `request-carried-authorization/SKILL.md` | Pre-HITL step 0 (soul-name Mandatum): did the operator's own request already carry the authorization? |
| `ref-claim-verify` | `ref-claim-verify/SKILL.md` | Use to check the cross-reference CLAIMS a doc, PR body or diff makes about other artifacts against the real source — before trusting them. Verdicts are VERIFIED / MISMATCH / UNRESOLVED; UNRESOLVED is never a pass. |
| `repo-custody-transfer` | `repo-custody-transfer/SKILL.md` | Transfer CUSTODY of a repository between git hosts (Bitbucket Cloud → GitHub first-class; soul-name Translatio) as a reversible, resumable, idempotent |
| `research-dossier` | `research-dossier/SKILL.md` | Turn finished research into a decision-ready visual dossier — html, md, json, and hand-offs to pdf/pptx/xlsx — routed through an intermediate represen |
| `response-compression` | `response-compression/SKILL.md` | Controls output verbosity. |
| `reveng` | `reveng/SKILL.md` | Use to REVERSE-ENGINEER source code into an OpenSpec SPEC model (the as-built behavioral contract) — e.g. |
| `roadmap-tree-projector` | `roadmap-tree-projector/SKILL.md` | Use when you need to SEE the whole roadmap as a dependency graph — projects the N-Tree from a durable versioned SSOT (dependency EDGES + analysis LENSES) with status MEASURED at the source; hybrid + world-aware. |
| `rule-quality-tests` | `rule-quality-tests/SKILL.md` | Use when creating new rules, modifying existing rules at MAJOR/MINOR version bump, OR when operator says "audit this rule" / "check rule quality" / "v |
| `saas-brand-naming-strategist` | `saas-brand-naming-strategist/SKILL.md` | Mara Marca — estrategista de nome comercial SaaS multi-tenant: positioning, candidate generation composed with Anima, evidence-graded pre-screen (INPI/Nice, phonetic/SEO collision, domains, app stores, oral-spelling/comprehension tests, tenant/white-label fit); recommends ONE sellable name, never registers/buys. |
| `session-catalog` | `session-catalog/SKILL.md` | Read-only catalog of PAST AI-harness sessions (Claude Code, Codex, Gemini, omp, Antigravity, prime-agent, ChatGPT/claude.ai exports) into one private index, with topic-scoped, redacted extraction for continuity ledgers. |
| `session-fission` | `session-fission/SKILL.md` | On-demand splitter for a tangled Claude session. |
| `session-reentry` | `session-reentry/SKILL.md` | Re-onboard an identified dormant/foreign thread from persisted artifacts, progressively and read-only (Anamnesis). |
| `session-wrapup` | `session-wrapup/SKILL.md` | Conductor verb that drives a delegating session to 100% and only then closes it. |
| `session-to-vault` | `session-to-vault/SKILL.md` | Preserve an agent session's history as a durable, dated, tagged note in a markdown vault, optionally casting it into a human-readable medium; does not reseed the session or decide what to do next. |
| `signoff` | `signoff/SKILL.md` | The operator's END-OF-SESSION SIGN-OFF (encerramento) verb — invoked when you are DONE and want the session closed out AND its pending work left disco |
| `skill-writer` | `skill-writer/SKILL.md` | Creates and maintains Agent Skills following the open standard (compatible with 30+ AI tools). |
| `slm-routing` | `slm-routing/SKILL.md` | Declarative decision rubric for routing AI work between a small local language model (SLM) and a remote frontier LLM. |
| `spec-backlog-ticket-reconciler` | `spec-backlog-ticket-reconciler/SKILL.md` | **Experimental, unqualified (see EVAL-REPORT).** Reconcile actionable repository specifications with local backlog and GitHub, Jira, or Linear issues. |
| `sprint-carryover` | `sprint-carryover/SKILL.md` | Relocate stranded open backlog from past/closed sprints INTO the active sprint (dry-run default; MOVE is operator-gated; discovery composes work-compass). |
| `status-map` | `status-map/SKILL.md` | Generate human-readable ASCII status visualizations for agent sessions |
| `sync-to-git` | `sync-to-git/SKILL.md` | Git synchronization automation for AI agents with GitHub/Bitbucket support |
| `system-health-responder` | `system-health-responder/SKILL.md` | End-of-action reflex that reads the system-health contract, engage-locks, Eisenhower-ranks the warnings, does MODERATE non-destructive auto-heal (auto |
| `transcript-corrector` | `transcript-corrector/SKILL.md` | Use when you have a transcribed text (meeting transcript, voice-note transcript, call transcript, dictation) that may contain ASR (automatic-speech-re |
| `transmute` | `transmute/SKILL.md` | Transmute ONE source of ANY kind (text · prompt · draft · braindump · doc · code · agentic-tool · email · report) through a menu of transformations (c |
| `ttl-policy` | `ttl-policy/SKILL.md` | Manage Time-To-Live policies for framework content freshness |
| `verified-agentic-session-model` | `verified-agentic-session-model/SKILL.md` | Build, render, inspect, advance, and verify a v2 agentic-session model as either a stock Archify bundle or passive AI-first portable sidecard. |
| `virtuous-spiral` | `virtuous-spiral/SKILL.md` | Run a spiral, event-driven virtuous delivery cycle with the human out of the operational path: decide and deliver by default, record afterwards, ask only about intent, taste, domain norms or the inviolable floor (forward-1 delivers a node downward, backward traces each deliverable up to a motivation and prunes theater, forward-2 repeats only the missing ones). Gate for irreversible acts only, hashed inviolable floor, metacognition and free, traceable self-evolution. Fires when a set of deliveries ends in a PR, a BRIEF or a session. Not for one ticket or one PR (ooda-loop), scored rounds (ratchet-loop) or a gap register (gap-loop). |
| `voice-director` | `voice-director/SKILL.md` | Use when the operator EXPLICITLY asks to SPEAK/narrate something aloud — "fala isso", "narra o resumo", "speak this", "voz de aplauso", "--media audio |
| `wacli-concierge` | `wacli-concierge/SKILL.md` | Operational knowledge and safety router for **wacli**, the linked-device WhatsApp CLI with a local SQLite/FTS5 mirror. Capability-detects first; remote/destructive mutations need exact human approval. |
| `walkthrough-concierge` | `walkthrough-concierge/SKILL.md` | Concierge / onboarding / guide / router / governance-anchor for the ASH-lite Agentic Session Harness — session journals, the walkthrough (decisions +  |
| `work-compass` | `work-compass/SKILL.md` | Aggregate the operator's scattered work — Jira/GitHub issues, Claude + cross-vendor (Codex) sessions, git worktrees/branches/stashes/uncommitted-WIP,  |
| `work-drain` | `work-drain/SKILL.md` | Given one or more <object-targets> (a sprint, a backlog query, open PRs, tracker issues, a filter), DISCOVER every matching item across trackers, DERI |
| `worktree-policy` | `worktree-policy/SKILL.md` | Enforce mandatory git worktree usage for multi-agent file modifications |

## Skill families (by name-cluster)

For active-conversation recovery, dormant/foreign re-entry, or prioritization, use the [session orientation selector](maos-concierge/SKILL.md#session-orientation-selector); the selected skill owns its detailed contract.

- **Agentic-tool lifecycle**: `agentic-tool-forge` (genesis) · `agentic-tool-intake` (adopt-or-not) · `agentic-tool-evaluator` (score/QA) · `agentic-tool-trainer` (improve/distill) · `agentic-tool-pipeline` (conductor)
- **Session lifecycle**: `preflight` → `morning-briefing` → `postflight` (+ `quiesce` · `signoff` · `session-wrapup` · `sync-to-git` · `session-fission` · `session-reentry` · `ground-truth-check` · `live-session-continuity-recovery` · `session-to-vault` · `reactivate` · `context-prep` · `verified-agentic-session-model`)
- **Concierge routing**: `maos-concierge` · `claude-concierge` · `harness-concierge` · `9router-concierge` · `omniroute-concierge` · `opendesign-concierge` · `openbot-concierge` · `openrig-concierge` · `walkthrough-concierge`
- **Governance & convergence**: `council-gate` · `request-carried-authorization` · `convergence-engine` · `converge` · `red-team` · `delegate-governance` · `worktree-policy` · `anti-conflict` · `hierarchical-merge` · `ttl-policy` · `pii-masking`
- **Loops & recovery**: `ooda-loop` · `on-call-shift` · `proactive-hour` · `project-push-pulse` · `prosperity-pulse` · `prosperity-hour` · `gap-loop` · `ratchet-loop` · `virtuous-spiral` · `goal-recovery` · `live-session-continuity-recovery` · `auto-pilot`
- **Fleet & bulk convergence**: `fleet-campaign` (Classis — N resources → one declared config state, measured rounds) · `work-drain` (tracker register → DONE) · `repo-custody-transfer` (ONE repo, host→host)
- **Founder journey**: `founder-playbook` · `founder-stage-idea` · `founder-stage-mvp` · `founder-stage-launch` · `founder-stage-scale`
- **Content & language**: `content-recast` · `proofread` · `transcript-corrector` · `primary-source-trace` · `libras-writing-bridge` (Ponte de Escrita Surda (Libras) — draft-only written bridge, not a sign interpreter)
- **Specification & backlog**: `spec-backlog-ticket-reconciler` · `sprint-carryover` · `work-drain`
- **Roadmap & prioritization**: `roadmap-tree-projector` · `eisenhower-matrix` · `work-compass`

## Inter-dependency graph (core families)

```mermaid
graph LR
  subgraph lifecycle["🔄 session lifecycle"]
    preflight --> morning_briefing
    morning_briefing --> postflight
    postflight --> quiesce
    postflight --> signoff
    postflight --> sync_to_git
    quiesce --> ooda_loop
    quiesce --> status_map
    quiesce --> worktree_policy
    gap_loop --> ooda_loop
    gap_loop --> goal_recovery
    goal_recovery --> pulse
    goal_recovery --> work_compass
    reactivate --> goal_recovery
    reactivate --> convergence_engine
  end
  subgraph forgefam["🛠 agentic-tool lifecycle"]
    agentic_tool_pipeline --> agentic_tool_intake
    agentic_tool_pipeline --> agentic_tool_forge
    agentic_tool_pipeline --> agentic_tool_evaluator
    agentic_tool_pipeline --> agentic_tool_trainer
    agentic_tool_forge --> anima
    agentic_tool_forge --> transmute
    agentic_tool_intake --> postflight
    transmute --> agentic_tool_evaluator
  end
  subgraph conciergefam["🛎 concierge routing"]
    maos_concierge --> agent_select
    maos_concierge --> auto_pilot
    maos_concierge --> morning_briefing
    claude_concierge --> maos_concierge
    claude_concierge --> agentic_tool_forge
    9router_concierge --> maos_concierge
    omniroute_concierge --> maos_concierge
  end
  subgraph gov["🛡 governance/convergence"]
    council_gate --> convergence_engine
    council_gate --> decision_capture
    agentic_delegation --> auto_pilot
    agentic_delegation --> converge
    auto_pilot --> agent_select
    auto_pilot --> delegate_governance
    work_drain --> council_gate
    work_drain --> red_team
    work_drain --> quiesce
  end
```

## Skill Categories (curated highlights)

### Delegation Skills
- `agent-select` — Agent selection algorithm
- `agentic-delegation` — Pre-spawn briefing + accountability preservation

### Observability Skills (Sentinel Protocol)
- `audit` — On-demand session/agent/task auditing
- `status-map` — ASCII status visualizations
- `system-health-responder` — Health-check responses
