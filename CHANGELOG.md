Warning: truncated output (original token count: 105242)
Total output lines: 4473

# Changelog

All notable changes to the Multi-Agent OS plugin will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added — `proactive-hour` 0.1.0: A Hora da Pró-atividade, hourly proactive heartbeat preset

- New skill `skills/proactive-hour/` (class 2, ADR-021): one compose-only preset for a 24x7 hourly cycle. It stops bleeding, inventories worlds (OK/DEGRADED/AUSENTE) with a state hash, and ends silently with no model call when nothing changed. FULL sweeps run every 3 h; LIGHT hours handle only bleeding and deltas. It composes `on-call-shift`, `work-compass`, `pulse`, `work-drain`, `ooda-loop` and `virtuous-spiral`, and reimplements none of them. Before class A or B, `rank` applies the operator floor (deny by default: allowlisted action × non-trunk target, a normalized verb+object net over every string, `decision-engine` routing); reviewer corpora are kept as test fixtures and the heartbeat prompt states the executor requirements. One entity for four parallel forges (ADR-021, Consolidation).
- `bin/proactive_hour.py` (stdlib, run as `python3 -I`, pinned by SHA-256) has four subcommands:
  - `inventory`: read-only probes from an operator manifest. It consumes `bin/work-compass-aggregate.py --json` as one world and never prints raw output or source titles.
  - `rank`: bleeding is a sort key and propagates to blockers. Score = GUT × quadrant × unblocks ÷ effort ÷ √blast, with at most 3 picks and at most 1 L. Cycles, blocked, busy and recently decided items are skipped. Autonomy is A/B/C and fails closed; a message-only item is C. Labels use a closed vocabulary.
  - `minds`: 3 dominant + 1 opposite inside a 9/15/23/33 set with the core six and all 7 groups.
  - `matrix`: drift-tested.
- `references/minds.md` is the single 45-mind catalog. It reconciles the earlier catalogs through aliases. `references/heartbeat-prompt.md` is the only prompt, vendor-neutral with `{{slots}}`, so each harness adapter stays thin.
- Credit: the ranking, autonomy, minds sizing and base tests are ported from `initiative-pulse` 0.2.0 (another agent of the operator, separate account). 53 unittest scenarios (16 of them for the operator floor).

### Added — `cloud-iac-engineer` agent

- New agent `agents/cloud-iac-engineer.md` (generic, `latent`): Terraform/OpenTofu networking and security groups, managed-database networking and TLS enforcement, IAM roles and workload identity, drift detection, import of hand-made resources ending in a no-op plan, and plan-review discipline. It declares the `SEAT-PROFILE.md` seat profile (L5; L4 for state restructuring and database cutovers) and a `latent` role contract; applies to shared or production environments, stateful destroy/replace and shared-state edits stay with the human owner.
- `agents/README.md` and `agents/COWORK-AUTONOMY-POLICY.md` list the agent; the Role Coverage Map row "DevOps (AWS/IaC/Terraform)" points to it, with the external plugin agents kept as optional extras.
- The `devsecops-engineer` first proposed in the same PR was dropped: the version in main (#504), with `security-incident-responder` and `secops-engineer`, already covers its scope.

### Added — `protocols/agent-mailbox-protocol.md` (proposed)

- New protocol note: the mechanics of a networked mailbox that carries ACP messages between harnesses in one trust boundary. Covers the envelope fields, addressed send/receive over MCP tools, poll vs push receive, lease claim/renew/steal with a TTL and a fencing generation, refusal of unknown recipients and personal data before write, the replay/expiry guard, and an idle self-shutdown rule. Linked from the README protocol table.

### Added — ACP: claim before touching a pull request

- `protocols/agent-comm-protocol.md` § Claim before touching a pull request: before pushing to, closing or commenting on a PR you did not open, read its comments and skip it when another agent claimed it less than 2 h ago; else post a claim (who, what, until when), act, then post the result to release it. Older claim wins; the other agent reports to its conductor. Pointer added to `AGENTS.md` § Commit & PR Guidelines.

### Changed — gitleaks default rules are part of the gate

- `.gitleaks.toml` sets `[extend] useDefault = true`. Built-in rules, including `github-pat` and `aws-access-token`, now run with the `app-*` rules. Downstream copies of this config fail closed on those patterns. Fixtures that the built-in rules flag are synthetic or assembled at runtime; paths are not allowlisted to hide them. The URI and password-assignment rules also have no entropy floor, and the uppercase-constant allowlist is case-sensitive, so a short or lowercase alphanumeric secret is no longer silent.
- `.gitleaksignore` lists measured commit fingerprints (`commit:file:rule:line`) for historical fixture, example, hash, and other false positives (triage 2026-11-13 added 184, one per finding, never by path). Gitleaks 8.30.1 ignores a `fingerprints` key inside `[allowlist]` without warning, so the lines live in this file. Possible real findings in `step1010_logs.txt`, `step1012_fly_deploy_logs.txt`, and `docs/insights/secret-management-strategy.md` are not ignored.
- 2026-11-28: the `aws-access-token` hits in `step1010_logs.txt` and `step1012_fly_deploy_logs.txt` are one AWS key ID, measured Inactive in IAM (rotated; the active key is another). Its 9 history fingerprints are now in `.gitleaksignore` with that justification; the value is absent from the current tree.
- 2026-11-28: exact exemptions for code values that are not credentials: `os.getcwd` (a call, like `os.getenv`), the policy/flag enum pairs `leaked_secret` = `escalate`/`deny-rotation` and `raw_secret` = `raw-secret`, and the scanner default `${MAOS_SECRET_SCANNER:-gitleaks}`. Key and value are both pinned on the match; `tests/test-gitleaks-config.sh` adds negative canaries and an anti-bypass case (another value, a glued suffix, another key).

### Fixed — `on-call-shift` 0.3.2: legacy deadline validated like `open_shift` (#622)

- `migrate()` now validates a promoted legacy `until` with the same `_deadline` check `open_shift` uses (finite, non-negative epoch seconds, below the millisecond bound); a pre-1970 `until` (e.g. `1900-01-01`, deadline -2208988800) is no longer promoted and `legacy_budget_not_promoted` logs the `BAD_BUDGET: deadline` reason. A valid `until` is still promoted.
- Scenario 126 extended (`tests/test_shift_engine.py`).

### Fixed — `on-call-shift` 0.3.1: legacy deadline migrated; invalid `now` refused (#619)

- `migrate()` (used by `load()` and `load_checked()`) promotes a v0.2.0 (`state@1`) money cap and deadline that were recorded only in the log: from the most recent `usd_ledger_armed` event, `until` (ISO-8601 with an offset) becomes `budget.deadline` in epoch seconds, UTC, and `cap_delta_usd` / `baseline_usd` / `freeze_at_delta_usd` become a USD `budget.money` delta. Each missing field is promoted on its own and an explicit `deadline` or `money` is never overwritten (the log entry lists `promoted` and `kept`); a malformed or naive `until`, or a missing or non-numeric field, promotes nothing and appends `legacy_budget_not_promoted` naming what was skipped; a non-numeric `at` leaves the meter `SPEND_NOT_MEASURED` (fail closed). The incident's own `night-20261125` state file (fixture `tests/fixtures/night-20261125-state-v1.json`) now reaches `close_at_cutoff` and ends `STOPPED` with `stop.kind=cutoff`, instead of `NOT_AT_CUTOFF`.
- Every public API that takes `now` (engine, `continuity`, `watchdog`) raises `ShiftError("BAD_NOW")` for a boolean, a non-number (an ISO string too), `None`, an integer too large for a float, NaN or ±infinity, before any change; previously an ISO string raised a raw `TypeError` mid-transition.
- Scenarios 126–127 (`tests/test_shift_engine.py`).

### Fixed — `on-call-shift` 0.3.0: the shift now works (postmortem night-20261125)

- Incident: a v0.2.0 night shift (explicit backlog, US$ 50 cap, 09:00 deadline, OMP host) opened, reported `DEGRADED`, deferred all work to "your next turn" and delivered 0 items in 11 h; its 1 h lease lapsed and the state stayed `ACTIVE`. Root causes, each confirmed against source: no work loop; OMP's real wakeup (a pending background job starts a follow-up turn) not modelled and the recovery text pointed to "the next human turn"; no engine path from a given backlog to in-flight work (`adopt` raised `BACKLOG_GIVEN`); `budget` counted adoptions only; the holder could not close at the cutoff; intake types friction; a per-turn `postflight` would have frozen admission for good.
- `SKILL.md` gets a mandatory **Work loop** (dispatch in the intake turn; every wake = `apply_tick` → results → `select_next` → dispatch → `may_yield`; never end a turn while eligible work, budget and time remain; idle only with a wakeup armed) and a **Host adapters** table (OMP: background job = wakeup, async `sleep N` with N ≤ half a lease = heartbeat, `SUPPORTED` when bound to the supervisor's session; other hosts unverified → `DEGRADED`).
- Engine: `start_item` (given list → in flight, same checks as `adopt`); money budget `{currency, amount, freeze_at, baseline}` measured as a delta (`record_spend`, `apply_tick(spend_total=)`) plus `deadline`, with automatic admission freeze (`SPEND_CAP_REACHED`, `DEADLINE_REACHED`, fail-closed `SPEND_NOT_MEASURED` / `SPEND_MEASUREMENT_STALE` / `SPEND_MEASUREMENT_INCONSISTENT`); `arm_heartbeat` and `may_yield` (the loop's only exit); holder `close_at_cutoff` (`STOPPED`, `stop.kind=cutoff`, allowed after the lease lapsed, never before the cutoff); a new tick and arming renew the lease; `open_shift` takes `scope` as a list, refuses an empty `backlog` and takes the budget as the principal's terms. Continuity: `reopen_admission` lifts the holder's own `POSTFLIGHT` freeze (never a cutoff); preflight, handoff and diagnosis show the cutoff and the heartbeat.
- Compatibility: additive state fields (`budget.money`, `budget.deadline`, `heartbeat`, `stop`) under a new schema id `on-call-shift/state@2`; `load()` and `load_checked()` migrate a `state@1` (v0.2.0) file and refuse any other schema (the incident's own `state.json` validates after migration); `load_checked()` saves the migrated file at once (revision `migrated`), so the hash chain holds. Rollback: a v0.2.0 engine's `load()` refuses a `state@2` file (`SCHEMA_MISMATCH`), but its `load_checked()` checks no schema and resumes it: with a count cap it runs with the money cap and the deadline silently ignored (fail-open, measured); without one, `select_next` raises. So after a revert never resume a `state@2` file: the principal opens a new shift. Copy the `state@1` file before upgrading: `.prev` keeps the legacy bytes only until the next save. Intake change: a money cap now needs a `deadline`, and a count must be a whole number (`1.9` or `True` is `BAD_BUDGET`; v0.2.0 truncated a bare `1.9` to 1); a bad bare budget (text, negative) is `BAD_BUDGET` too, no longer `MISSING_FIELD`. Tests: 98 → 132 (`test_92`–`test_125`, plus the new mutators in `test_31`); each new test fails on the engine it guards against.
- Review hardening (PR #618 bots): intake numbers and spend readings that are non-numeric, NaN, infinite or negative fail closed; relief and takeover drop the previous holder's heartbeat; team admission respects frozen admission and an unmeasured money cap; `postflight` keeps an earlier freeze reason; preflight routes an overdue wake past the cutoff to `close_at_cutoff`; `apply_tick(spend_total=None)` (the ledger could not be read) blocks new work like `record_spend(None)`, while a wake that does not measure omits `spend_total`.
- Independent verdict (PR #618 @ced0d710, 8 findings): a spend reading that contradicts the meter (goes down, NaN, negative, not a number) makes it `SPEND_UNMEASURABLE` (`money.inconsistent_at`, sticky); the principal's `rebaseline_spend` trusts the meter again and keeps the spend counted (baseline = reading − spent), and a relieved or taken-over shift re-baselines on the new holder's own ledger; `capabilities` is an intake field and the OMP open call is written out (`NO_HOST_WAKEUP` on OMP → arm the heartbeat, never postflight); `arm_heartbeat` refuses `HEARTBEAT_AFTER_DEADLINE` and one armed past the deadline counts as unarmed; a later safety freeze replaces `POSTFLIGHT`, and relief reopens only `POSTFLIGHT`; `select_next` answers `reopen_admission` for the holder's own `POSTFLIGHT` freeze; overflowing numbers and a non-string currency fail closed and `apply_tick` validates the reading before any change; `deadline` is epoch seconds, UTC (≥ 1e11 refused, echoed as `deadline_utc`).
- Independent verdict r2 (PR #618 @cb839548): a meter failure no longer stalls the shift. A failed read (`None`) is not a contradiction: `SPEND_NOT_READ` (`money.read_failed_at`) blocks new work until the next good reading and never sticks. While the meter is `SPEND_UNMEASURABLE` or `SPEND_NOT_READ`, `may_yield` keeps a tick-only heartbeat chain (no dispatch), so the lease never lapses, the holder still closes at the deadline and the principal's `rebaseline_spend` resumes the work (before, one unreadable read let the lease lapse about 90 min later). `load_checked` also saves a legacy `.prev` reached by its fallback (`previous_migrated`). The skill says the holder never supplies the principal's name (`rebaseline_spend`, `stop_shift`, `arm_successor` need the principal's explicit order), takes a final `record_spend` before `propose_handoff`, and that `start_item` trusts the list it is handed (caller-trusted, like `adopt`).
- Independent verdict r3 (PR #618 @5bf239b6): unmetered wakes are bounded. A money cap needs a `deadline` (`MISSING_FIELD`, `budget.deadline`), and a flagged meter's tick-only chain lasts at most two leases from the first flag (`FLAGGED_METER_MAX_LEASES`, measured from `inconsistent_at` / the first `read_failed_at` of a run): then `may_yield` answers `METER_FLAGGED_TOO_LONG` (`report_degraded`, nothing re-armed), so the lease lapses and the next wake is the principal's; an overdue wake past the deadline still closes. Before, with no deadline the chain ran for as long as nobody stopped the shift (1800 wakes measured). Counts (`adoptions`, a bare budget) must be whole numbers: `1.9`, `2.5`, `True` or `"2.7"` is `BAD_BUDGET`, never truncated (graphify thread).

## [1.23.1] - 2026-11-24

### Fixed — `hitl-scorecard` no-code footer is harness-neutral

- A digest without a root session id said `use o AskUserQuestion`, which is wrong on OMP (its native panel is the `ask` tool). It now reads `decida no painel nativo do harness`. Test: `test_no_root_session_means_no_numbered_digest` covers OMP and Claude Code.

## [1.23.0] - 2026-11-24

### Added — `/hitl-digest` scorecard view + selection panel (`synopsis-panel` v0.3.0)

- `skills/synopsis-panel/bin/hitl-scorecard.py` (`render` · `ask` · `parse` · `aggregate` · `lint`) implements `hitl-digest` spec §8 (v2.7.0): BLUF cards with `harness · repo · sessão` origin, AskUserQuestion payload or OMP `ask` HTML form with nothing preselected (timeout, idle auto-resolve, cancel and free text stay pending), multi-session `NEEDS-OPERATOR` aggregation, and spec lint. Reuses the engine's option builder; `/hitl-digest` stays the entry point. Tests: `skills/synopsis-panel/tests/test_hitl_scorecard.py`.
- Compact card (the one that goes in a reply): up to 5 lines in BLUF order (title · `A ✅ <action> — porque <rationale> (<conf> · <pointer>)` · other options · `⌛ cost · ↩️/🚪` · origin only when it differs from the footer). When the body would pass 15 lines, cards drop to 3 lines from the lowest priority up. Nothing is cut with `…`; the lint warns when `title`, `rationale`, `cost_of_delay` or `effect` exceed their line budget, so they are shortened at the source. New schema field `rationale`, required with a recommendation (lint error).
- A decision needs 2–4 real options: `render`/`ask` refuse one with a single option and `aggregate` lists it under `rejected`. Before, the engine's `Manter pendente` filler turned a one-option card into a phantom letter B.
- `aggregate` dedupes by (`origin.repo`, `id`) when the decision carries an `id`, and by (`origin.repo`, normalized ask) only on the legacy path (bare `NEEDS-OPERATOR` lines); the session stands in only when the repo is unknown. Two ids with the same ask in one repo stay two cards; the same ask in two repos is two cards.
- Reversibility is per option: each option carries `reversible` (↩️/🚪 glyph beside it) and `effect`; `cost_of_delay` stays on the card, and a card-level `reversible` (legacy) is every option's default. Lint error when the recommended option is 🚪 and its confidence is not `alta`.
- The scorecard contract ships with the plugin as SSOT: `skills/synopsis-panel/references/hitl-scorecard.md` (the personal `hitl-digest-spec` §8 keeps a summary). Its canonical example uses synthetic fixtures only (`org/exemplo`, `exemplo:` pointers).

### Fixed — `synopsis-panel` digest code is UTC (spec §2)

- `synopsis-fuse.py` `_digest_code` computed the code minute in host local time; spec §2 requires UTC since 2.5.4. It is now the only generator (UTC) and `hitl-scorecard.py` imports it; the local time appears only in the header's correlation parenthetical (`_digest_head`). Same instant ⇒ same code in both surfaces under any `TZ` (tests in both suites). `commands/hitl-digest.md` updated.

**Activation after merge** (this entry stays under `[Unreleased]`): the live OMP and Claude Code load `maos@vek-claude-plugins`, whose cache is keyed by `.claude-plugin/plugin.json` `version` (1.22.1). Ship it with a separate `chore(release): maos 1.23.0` PR (only `plugin.json` version + a `## [1.23.0]` CHANGELOG section, per `scripts/check-release-coherence.py`), then `scripts/sync-version.sh` for the derived files, then on each machine `claude plugin marketplace update vek-claude-plugins && claude plugin update maos@vek-claude-plugins` and restart the session.

### Fixed — on-call-shift recovery follow-ups

- `recover_child` now refuses `STALE_CHECKPOINT_IN_FLIGHT` when an item that was in flight at a failed child save is no longer in flight in the new checkpoint and is not recorded as completed in its log. The failed in-flight sets of the same pending entry are unioned for every failed save that advanced the floor (tuple >= the current floor), and an earlier failure never loses items already in the floor, so a reload to an older revision followed by another failed save cannot erase the item. A checkpoint with non-string `in_flight` or logged ids is refused as `CHECKPOINT_UNREADABLE` instead of raising `TypeError`.
- Tests: `test_85` (counter rolled back by reload), `test_86` (missing `save_seq`), `test_87` (two failures at one cursor), `test_88` (legitimate completion is not refused), `test_89` (second failed save after reload) and `test_90` (malformed ids); suite 91 → 97.
- Documented in `skills/on-call-shift/references/continuity.md`: the child controls its own checkpoint file (`save_seq`, `in_flight`, `log`), so the check does not cover a completion, gate, delivery or budget reverted by a reload, nor a child that forges its own file. The recovery gate `changelog-required` is not applicable to these paths, so it did not validate this entry.

### Added — `on-call-shift` skill v0.2.0

- New skill `skills/on-call-shift/`: holds an on-call shift with one holder, a persisted lease and cursor, the principal's mantras (defaults when none are given), and relief only on a successor ACK that echoes cursor, in-flight work and gates. When no backlog was given or it is done, it reads every authorized tracker, merges the same intent across trackers and pull requests, keeps RACI/DARCI roles `unknown` when unnamed, and adopts one eligible item or waits with a reason. Tick, notification, wakeup and resume stay distinct; without a bound wakeup transport the shift reports `DEGRADED` and never claims continuous coverage. A result counts as done (UDV) only when the intended recipient received it and is satisfied; blast radius is checked before each effect; a dead holder is replaced only by a successor the principal armed for the current generation; the arming is consumed by that one takeover, so a second expiry without re-arming is DEGRADED, and replay and self-succession are refused. The existing timer only observes; the skill never claims 24/7 coverage. Every mutator requires the current lease and generation; `adopt` re-checks gate, owner, budget and capacity; a handoff ACK must match the live state. Decision-point lens questions, incident preemption keeping the cursor, and route changes only on new evidence; stop or revocation overrides everything. Owner conflicts across sources block adoption; a granted gate unblocks it; a replayed rejection reopens once. Continuity: autosave per transition, handoff derived from the snapshot, preflight/postflight, readable diagnosis, a separate logic-only watchdog (no installed watchdog, no live wakeup), and a conflict resolver that never decides by majority or arbitrates a human authorization. The holder never grants a human gate; every connector gate survives the merge; deliveries dedupe over all sent results. Own team: admission by scope, risk, budget and seats; drain before retire; idempotent retirement; other owners' members untouched. Own tools are admitted through the same roster with a recorded reuse/configure/extend/create/none decision; requests to create or delete shared resources are parked. Child-checkpoint recovery: after a child's save fails, `recover_child` validates the new checkpoint (hash, same child, generation, cause), persists the parent first and reopens admission once; human gates and other freezes stay. A child failure never overwrites an earlier parent freeze; a checkpoint older than the failed save (generation and cursor) is refused. A monotonic save counter refuses an older checkpoint with the same generation and cursor (changes without a tick).
- Reference engine `bin/shift_engine.py` (stdlib, no network, no model) and 84 acceptance scenarios in `tests/`, run by `.github/workflows/on-call-shift-tests.yml`. Composes `ooda-loop`, `work-drain`, `work-compass` and `spec-backlog-ticket-reconciler`.

### Added — `cmux-concierge` skill + `bin/cmux-concierge` executor

- New skill `skills/cmux-concierge/SKILL.md` (0.1.0) and executor `bin/cmux-concierge`: unattended care for cmux-cloud VMs. `check` diagnoses tunnel, VM state, ssh, DNS, resolver, egress and the login status of kiro-cli, claude, codex and kirocrew (one word each, never the output). `heal` climbs L1 relink resolv.conf to the systemd-resolved stub (backup + `undo`) → L2 restart resolver → L3 restart the local cmux system tunnel → L4 `cmux vm restart` (opt-in `--allow-reboot`). Every rung is GUARD → ACTION → POST-CHECK, idempotent, `--dry-run`. Sign-in, credentials and spend (resume/create VM, pool) return NEEDS-HUMAN (exit 2).
- Hermetic tests `bin/tests/cmux-concierge.test.sh` (17 checks; mutation-checked). VM unreachable with the system tunnel down, and DNS broken without passwordless sudo, return NEEDS-HUMAN (exit 2), matching §Boundaries. After a real L4 reboot, heal re-runs L1/L2 once.

### Changed — git-cycle-sentinel A4: signing optional

- `git-cycle-sentinel` 0.1.1 → 0.1.2: criterion A4 is now "signing optional" (operator decision D2, 2026-11-21). Try to sign where `commit.gpgsign=true`; on signer failure commit unsigned and continue. Only a remote `required_signatures` ruleset enforces. `--no-verify` stays forbidden.

### Changed — session orientation contracts

- Keep `pulse`, `session-reentry`, and `live-session-continuity-recovery` distinct; the existing `maos-concierge` now selects by current intent and evidence source, not time since a pause.
- Clarify read-only reconstruction, proposed priority routes, and current persistence opt-in. Session reload hints use natural-language skill requests without assuming host slash discovery; no new wrapper, parser, or execution pipeline.

### Added — `security-incident-responder` agent

- New agent `agents/security-incident-responder.md`: runs a security exposure (leaked secret, credential in
  history, open data store, unauthenticated surface) through detect → triage → contain → eradicate →
  recover → learn. It writes the incident record, the ordered containment and rotation runbook for the
  console-holding human, the prevention pull request and the post-incident review. It never rotates,
  revokes, rewrites history or touches production; those stay HITL under `COWORK-AUTONOMY-POLICY.md`.
  Registered in `agents/README.md` (Available Agents + Role Coverage Map row `GAP→NEW`).

### Changed — `libras-writing-bridge` v0.1.1: PII refusal, opt-in avatar, lexicon sense fixes, round-trip check

- Mode `escrever` always refuses secrets, credentials, access codes and
  document numbers. Other PII enters a draft only when it is the necessary
  subject, belongs to the recipient or the sending human (never a third
  party), and that human asked for it explicitly; the type is marked and
  the value is repeated under "Confirmar com a pessoa" (R1, refined).
- External avatar links (VLibras, Hand Talk) require an explicit operator opt-in
  and a passing PII check; never attached by default (R2).
- If a Deaf person sends their own secret or PII for safekeeping, recommend
  storing it in the operator-configured custody vault, with no product, person
  or vault identifiers in the skill text (R3).
- Lexicon: correct or remove sense-changing entries and forbid chained or
  mechanical substitution (R4).
- After drafting, re-read the draft in mode `ler` and check fidelity to the
  source; adjust or flag if the sense does not match (R5).
- Description triggers now include "surdo", "pessoa surda", "deficiente
  auditivo" and "mensagem para pessoa surda"; "linguagem simples" only when
  the reader is Deaf (R6).

### Added — `libras-writing-bridge` v0.1.0: Ponte de Escrita Surda (Libras)

- `skills/libras-writing-bridge/` (new): draft-only bidirectional bridge between
  standard written Portuguese and Portuguese written with Libras influence
  (mode `ler`: interpretation with confidence and marked ambiguity; mode
  `escrever`: simple adult L2 Portuguese, with an opt-in interlanguage register).
- Ports the generic idiom and formal-vocabulary lists from
  the Akasha Ekora skill `libras-accessibility` (MIT); does not port
  emoji packaging, tests, or personal fixtures.
- Does not replace a professional Libras interpreter in legal, medical, or
  official contexts.

### Changed — `session-wrapup` v0.5.0: covers the operator's wrap-up prompt v5

- Two modes: `recall` (triggers recall · refresh · recap · retomada; Steps 0-4d + Report, no
  close) and `wrapup` (Steps 0-5 + Report); `/session-wrapup --mode`.
- New Step 0 (refresh memory, ≤ 5 lines of what changed), 4a/4b (plan and dispatch in the same
  turn), 4c (missing tool only on trigger, measure similars first), 4d (new lessons every
  interaction, "0" is valid) and a fixed six-part Report ending with the HITL digest.
- Roles R2 (a single-item worker runs it only on its item and reports to its parent) and R3 (no
  dispatch: prove with the literal error, execute directly, say so). Lens line of fired/not fired;
  `[U]` instead of an unmeasured %.
- The prompt itself stays with the operator (pointer only). Existing behavior kept:
  `bin/scoreboard.py`, exit codes, tests, priority order and close-out sequence are unchanged.

### Added — `session-wrapup` v0.4.0: gate on the pre-HITL seven-minds record

- **Breaking input change** in `bin/scoreboard.py`: every HITL item needs a `precheck` record
  (seven minds with real notes, verdict A/B/C, basis, origin; undo for B; lock or HITL type for
  C). Refused (exit 3): missing mind, empty or placeholder note (also repeated, `TBD TBD`), bad verdict, B without undo,
  C without lock, A/B on an unnamed HITL type, A/B on a grant from data, HITL with verdict A/B, non-string enums,
  undeclared `hitl_type`, HOTL closed on a hard C (`c_kind: ladder` is the council path, only for
  trusted origin, lock `no-undo`/`beyond-scope` and no HITL type).
- `MINDS` must equal `request-carried-authorization`'s `MINDS` (test A21).
- Tests: A25-A45 (fixtures from the 5 real cases of 2026-11-04) and 16 new mutation checks
  (77 pass). SKILL.md states the limit: the gate proves the record, not the reasoning.

### Fixed — `session-wrapup` v0.3.0: independent red-team findings (relabel, falsy flags)

- **Breaking input change** in `bin/scoreboard.py`:
  - `--gate close` now requires `--baseline` (exit 2), and an item whose `kind` changed against
    the baseline (HOTL relabelled as HITL) is refused (exit 4).
  - `delegated`, `remeasured` and `digest` must be JSON booleans (exit 3); `digest` is read with
    `is True`, so `"false"` can no longer count as "in the digest".
  - Every HOTL `done` declares `delegated` (true/false). A delegated `done` needs a
    `remeasure` record `{source, ref, at, result}` with an ISO 8601 `at`; the docs call it a
    conductor declaration the gate checks for shape, not truth.
  - Optional `expected`/`delivered` pair: a `done` item with a gap is refused (exit 3).
  - `HITL_FLOOR` gains `raw-secret`, `cross-world-credential`, `access-control-self-approval`;
    `HARD_FLAG_TO_FLOOR` maps every `request-carried-authorization` hard flag, checked by a test.
- SKILL.md: EXPECTED × DELIVERED in Step 1, worker-brief DoD contract and the fixed autonomy
  ceiling in Step 4; `status: proposed` until two real dogfood cycles; `source_prompt` no longer
  points at a private vault.
- Review round: `expected`/`delivered` must be strings, `remeasure.at` must carry a time,
  baseline ids must be non-empty strings (exit 2, no traceback).
- Tests: A13-A24 and 16 new mutation checks (40 pass). CI also runs on
  `request-carried-authorization/scripts/**` changes.

### Changed — `session-wrapup` v0.2.1: I1 also preserves existing content

- I1 now covers existing text (notes, docs) as well as behavior, matching the operator's re-sent
  wrap-up prompt (v4.0.1). No other change.

### Changed — `session-wrapup` v0.2.0: covers the operator's wrap-up prompt v4

- New invariant I5 (shared responsibility): delegating passes on execution, not accountability.
  `bin/scoreboard.py` now refuses a HOTL item with `delegated: true` marked done unless
  `remeasured: true` (the delegator checked at source), exit 3.
- Step 4: a missing agentic-tool is routed to `agentic-tool-pipeline` (forge picks the type,
  anima the name) instead of being listed or hand-rolled; every HITL candidate first passes
  `request-carried-authorization`. Lens table, DoD, anti-patterns and `/session-wrapup` updated.
- Tests: A10/A11 + a mutation check for the new guard (16 pass); new
  `session-wrapup-tests.yml` runs them in CI (they had no workflow before).
- Existing behavior kept: scoreboard numbers, exit codes, priority order and close-out sequence.

### Added — `request-carried-authorization` v0.1.0 (proposed): pre-HITL step 0

- New skill (soul-name Mandatum): before any HITL fallback, check whether the operator's own
  request already carried the authorization for the concrete action (explicit, implicit or
  inherent), then act on the verdict: A act, B act with a verified undo, C not carried.
- C has two kinds: `hard` (spend, raw secret, irreversible in prod, external send, third-party
  domain, cross-world credential, human domain, self-approval of access control, grant found in
  data, operator refusal) goes to the human residue; `ladder` hands the case unchanged to the
  existing pre-HITL ladder (e.g. `council-gate`), so the step adds no new escalation reason.
- `scripts/carried_authorization.py` (stdlib, fails closed) + 21 tests: three dogfood fixtures and
  one-field mutation checks; wired into `request-carried-authorization-tests.yml`.

### Added — `refine-braindump-to-prompt` v0.4.1: structural self-reference guard

- `scripts/self_reference_guard.py` (stdlib, no model call, single pass) makes M1 (meta-depth = 1)
  executable. It reads the object (inside `<braindump>`) apart from the envelope and reports
  `envelope_copy` (ratio or containment ≥ 0.85, a quine), `self_pointer` (a `{{slot}}` naming its
  own wrapping tag), `unfilled_placeholder` and `empty_object`. On a quine it emits a depth-1
  `base_case_prompt` that is a fixed point; `--depth 1` on a still self-referential input returns
  `recursion_limit` (exit 4).
- `tests/test_self_reference_guard.py`: 12 tests on the quine plus two neighbours (normal dump,
  filled slot), fixed point, depth bound and mutation checks; wired into
  `refine-braindump-tests.yml`. Worked case `examples/DOGFOOD-self-reference.md`.
- Measured: the v0.4.0 lint marks a real dump as meta when its envelope carries pipeline verbs;
  the guard returns `clean` on it. The lint keeps verbs, the M2 halt and sinks.

### Added — `braindump-to-tool` v0.1.0: delta-only preset beside `refine-braindump-to-prompt`

- Compose-only recipe for a braindump that is the object of a tool-forging run. Owns three
  things no sibling has: a world gate that blocks client content headed for a public destination
  (markers come from a worlds file, so the repo stays domain-agnostic), a report of nested
  slash-commands and `GO:` blocks as data, and a prior-art probe over `skills/`. Verb folding,
  placeholders, stop rule and secret scan stay in the refine lint; forging stays in
  `agentic-tool-pipeline`.
- 20 behavioral tests plus 13 mutants (all killed) in `skills/braindump-to-tool/tests`, run in CI
  by `braindump-to-tool-tests.yml`. Cross-references in `transmute` (v0.2.4) and
  `agentic-tool-pipeline` (v0.1.3); no behavior change in either.

### Added — `session-wrapup` skill + `/session-wrapup` command + `bin/scoreboard.py`

- `skills/session-wrapup/` (new): conductor verb that drives a delegating session to 100% and
  only then closes it. Thin composition of `pulse` + `goal-recovery` + `quiesce` +
  `council-gate` + `/hitl-digest` + `signoff`. Owns only the HOTL/HITL scoreboard, the
  HOTL-before-HITL ordering and the per-lens triggers. Type chosen by the `agentic-tool-forge`
  router (recurring multi-step workflow -> skill + command); name chosen by `anima`
  (runner-up `helm` rejected).
- `skills/session-wrapup/bin/scoreboard.py` (stdlib): prints `%HOTL`, `%HITL`, `%SESSION` as
  n/d; refuses HOTL done without evidence and HITL outside the six-value floor (exit 3), a
  shrinking denominator (exit 4), and an early close (`--gate close`, exit 5).
- `skills/session-wrapup/tests/run-tests.sh`: 9 acceptance scenarios + 4 mutation checks.
- `commands/session-wrapup.md`: `/session-wrapup` entry point.
- `docs/dogfood/2026-11-05-session-wrapup-dryrun.md`: dry-run on the forging task itself.
### Added — `refine-braindump-to-prompt` v0.4.0: hybrid lint pre-pass + meta-dump rules

- `scripts/lint_braindump.py` (stdlib): folds synonym directive verbs (en + pt) into canonical
  phases and reports repeats; halts on unbound `{{placeholder}}` tokens and on secrets/PII when a
  public sink is named; flags self-referential meta-dumps, missing stop rules and public/private
  sink splits. Sink names are arguments, never constants. Exit 3 emits a `self_heal` block.
- 31 unit tests (`scripts/test_lint_braindump.py`); 13 guards mutation-checked. New workflow
  `refine-braindump-tests.yml` runs them on PRs touching the skill.
- SKILL.md §Meta-dumps M1–M5: meta-depth = 1 (anti-recursion), placeholder binding, verbs fold
  into phases with one done-condition each, world-aware sink split, compound prompt+tool intent
  hands off to `agentic-tool-forge` via `handoffs[]` instead of a `wrong-tool` stop. Output
  contract gains `lint`, `meta_depth`, `handoffs`.
- `examples/META-self-referential.md`: the worked run.
- Boy-scout: `commands/refine-braindump-to-prompt.md` was cited by §Validation but did not exist.

### Fixed — `hitl-digest`: active vault binding and unavailable source

- Command and synopsis engine default to `~/Projects/eko-engram/hitl/punch-list.md`
  after the vault migration; explicit `--hitl-md` overrides `HITL_LEDGER`, which
  overrides the default. Missing defaults never discover another clone or backup.
- Missing markdown preserves the general panel's nonfatal degradation but reports
  source availability explicitly, leaves ledger totals unknown, and cannot claim
  `no_decisions` in AskUserQuestion. Available empty markdown/JSON remains valid.
- The decision-engine pipe preserves source availability, unknown totals and the
  warning in JSON; its tree output names an unavailable source instead of reporting
  an ordinary empty queue. Real CLI pipe fixtures distinguish missing from empty.
- Behavioral CLI and command-recipe fixtures cover default selection, override
  precedence, missing/empty sources and session ownership. Ledger data is unchanged.
  Refs #568.

### Fixed — `decision-engine`: explicit human-authority acts in technical items

- `R2-guard` now keeps account permissions/settings, MFA changes, provider-safety
  acceptance and real-personal-data use visible as HITL even with a technical type.
  Action/object matching preserves synthetic parsing and recognized local mock/test
  implementation descriptions, including sensitive feature phrases. Real/production
  or unrecognised targets and separate sensitive requests retain the HITL gate.
  R0/default policy and R1 precedence remain unchanged; routing never grants consent.
- Human-act negation must directly qualify the sensitive action; an adverbial
  modifier does not suppress HITL, and a separate affirmative action stays guarded.
- Evaluate local intent per existing source field without benign title contamination,
  retaining real/production/unknown-target context across fields. Guard recognized
  PT/EN gerunds and rhetorical proposals; genuine operational negations remain DIY.
- Account/user permission relations accept PT/EN articles after prepositions,
  including `ao`/`aos`, `para`/`pra`, while keeping negation and local-test boundaries.
- Recognizes bounded target-first `grant`/`granting` user/account access, including
  ordinary articles, while retaining direct-negation, local-mock and real-context
  boundaries. Real direct/session-pipe regressions cover both target/object orders.
- Accepts `my` in the existing account/permissions and MFA object prefixes, including
  recognized gerunds, while preserving direct-negation, bounded local-mock and
  real-context rules. Direct and real-pipe regressions cover decidir/title/titulo.
- Synopsis JSON preserves the existing `title`/`titulo`, structured `options`
  (including evidence/confidence) and `idade` fields without type coercion or raw
  metadata overrides of canonical fields/scope. Direct and real session-scoped CLI
  pipe regressions cover attached/orphan items, recommendation evidence and controls.
- Real CLI and session-scoped synopsis pipe regressions cover both policies,
  technical aliases, boundaries and precedence. Refs #555, parent PR #556.
- Integrates row-evidence recommendations and GUT priority without dropping the
  human-act guard or transport contract. Real-pipe regressions cover R2 deferrals
  on both sides of an explicit `--today` date, retaining the same clock in R1/R2.
- The current Main-branch short written-recommendation parser composes with guarded titles
  through the real session pipe, including negative word-boundary and structured-
  option precedence controls.
- The three newer real-pipe tests use the existing optional-sibling availability
  guard: execute when synopsis is present, skip only when it is absent.

### Changed — ADR-020 §5: pluggable engine with a per-boundary fallback queue (proposed, nothing built)

- The reviewer keeps one App per trust boundary and one reusable workflow; the model CLI becomes a pluggable
  engine behind an adapter contract (`ok` / `quota` / `auth` / `error`). Only `quota` and `auth` move to the next
  engine; anything else, or an empty queue, fails closed. An adapter is admitted only after a 4-question test
  measured in the provider's primary sources (CI login within terms, read-only, structured verdict, limit
  signal) plus a per-run tenant-scope check. Umbrella (operator) credentials may serve every tenant the umbrella
  administers; a tenant-owned credential runs only inside its tenant. Real configuration lives in the calling
  repository; this repository ships only the schema and a neutral example. Rollout gate unchanged.

### Changed — ADR-020: neutral App pattern `<boundary>-pr-reviewer`, pluggable engines, no names

- An `anima` run (ADR-020 §2.1) names the App instance pattern in en-US: `<boundary>-pr-reviewer`, runner-up
  `<boundary>-agentic-reviewer`. Replaces the first, Portuguese-language instance name.
- New §5: engines are pluggable adapters (no default engine); real config (engine, order, App, secret names,
  subscription per trust boundary) lives in the caller repository or on the user's machine; schema + neutral example.
- Stop-bleeding: organization, client, engine-vendor, credential and repository-count names removed from ADR-020
  and this changelog; trust boundaries are named as trust boundaries. Nothing registered.

### Added — ADR-020: design record for `github-app-pr-review` (proposed, nothing built)

- `docs/adrs/ADR-020-github-app-pr-review.md`: how to generalize a pilot's independent agentic reviewer
  (GitHub App identity, read-only agent, key in a separate job) to the owner's repositories. Decision: one
  reusable `workflow_call` workflow pinned by SHA + thin callers; one App **per trust boundary** (the pilot keeps
  its own; the shared `<boundary>-pr-reviewer` App only on repos with a protected `main`), installation token scoped
  to one repo. Names validated with `anima`; rejected alternatives and a phased rollout gated on ≥2 real green
  reviews in the pilot. No App, secret or install is created by this change.

### Fixed — `decision-engine`: read the short `Rec. A:` form as a written recommendation

- A ledger row written as `Rec. A: <x>; alt. B: ...` (H-0073, 2026-10-30) fell to the
  type default (`Fornecer ou rotacionar`, `confidence: "nenhuma"`). The written-
  recommendation trigger now also takes `Rec.` with an optional option letter, and the
  text ends at the first `. ` or `; `, so the alternatives are not read into it.
- Tests: two new; mutation-checked (old regex turns the first red).

### Fixed — `decision-engine`: HITL recommendation from the item's own evidence, plus GUT priority

- Before, every R1/R2 verdict without a structured option recommended the type's first
  disposition (`type-default`), so on the real ledger all 11 open items got the same
  answer as their type. Now the engine reads the row's `decidir` text: deferral date,
  open precondition / unblock step, "não determinável … fechar exige", command + undo,
  a written recommendation, or a ready plan. It returns a concrete recommendation,
  alternatives and `confidence`, or says `sem evidência` explicitly (`confidence:
  "nenhuma"`, `evidence_note`). Routing (R0-R4) is unchanged; the 5 types stay HITL.
- Every verdict carries `priority` (GUT, 1-5 each, score = product). `--sort gut` orders
  the output; default order is unchanged. `--today` fixes the reference date.
- Evidence words that are directly negated (`não adiado`, `sem plano pronto`, `sem undo`)
  are not evidence.
- Tests: new behavioural tests; mutation-checked (evidence off, flat urgency, no sort,
  undo not required, negation off: each turns tests red). Refs ekson73/eko-backlog#228.
### Fixed — `bin/sync-agentic-tools.sh`: a missing source repo is reported, not skipped in silence

- #518 changed the toolkit default to `~/Projects/ai-toolkit` and dropped the old variable.
  An install whose toolkit lives elsewhere then synced nothing from it, with no message.
  The script now prints `WARN (source repo not found, its tools are NOT synced; set
  MAOS_TOOLKIT_DIR)` (or `MAOS_DIR`) on stderr for each missing source repo. Behaviour is
  otherwise unchanged. Test: `bash bin/tests/sync-agentic-tools.test.sh` (fails with the fix removed).

### Added — `skills/decision-engine` 0.1.0: route each HITL item to DIY, COMPUTE or HITL

- New thin skill `skills/decision-engine/` (`bin/decision_engine.py`, stdlib-only, read-only).
  Reads the `synopsis-fuse.py --hitl-only --format json` envelope (or a list / one item) and
  returns `decision-engine/verdict/v1`: per item `route`, `rule`, `reason`, `recommendation`,
  `recommendation_basis`, `alternatives`, `denied`. Fixed rules: leaked-secret `credencial`
  → DIY denied (no rotation, overridable with `--policy`); the 5 SSOT types → HITL with a
  recommendation; technical text naming production/spend/send → HITL guard; technical →
  DIY; unknown type → COMPUTE. Option texts are reused from `synopsis-panel` `_card_options`.
- `commands/hitl-digest.md`: optional step 2 pipes the digest JSON into the engine; the
  digest itself is unchanged.
- `.github/workflows/decision-engine-tests.yml`: runs the suite (rules, mutation-check,
  real `synopsis-fuse` pipe, absent backend, invalid policy). Ref #555, eko-backlog #228.

### Changed — org-agnostic core: agents, protocols, runtime and tests

- Agents, protocols, rules, hooks, `bin/`, `plugin-scripts/`, `mcp-tools/`, packaging, ontology and their tests no longer carry maintainer-, employer- or client-specific identifiers. Neutral placeholders replace them (`OWNER`, `WORKSPACE`, `Acme`, `org-*`, `TICKET-n`, `$HOME`).
- The person-agent language rule is generic: `Responde no idioma configurado do usuário.` (`MAOS_USER_LOCALE`, falling back to the language the user writes in).
- Installation config replaces hard-coded values: `MAOS_JIRA_KEY_PREFIXES` / `MAOS_LINEAR_KEY_PREFIXES` (ticket routing in `plugin-scripts/gaac/delegate.sh`), `MAOS_PERSONAL_GH_OWNERS` / `MAOS_WORK_GH_OWNERS` / `MAOS_PERSONAL_SSH_ALIAS` (`seed_active_world`), `MAOS_LAYER_PURITY_PATTERNS` / `MAOS_LAYER_PURITY_PATTERNS_FILE` (`bin/check-layer-purity`, CI reads the `LAYER_PURITY_PATTERNS` repository variable), `MAOS_TOOLKIT_DIR` (`bin/sync-agentic-tools.sh`), `$SCM_WRITE_ACCOUNT` (provider matrix) and `~/.config/maos/`.
- **Upgrade note:** without that config, ticket keys resolve to `auto` and `active_world` resolves to `unknown` (fail-closed). Prefix and owner lists accept spaces or commas. Layer purity with no patterns configured warns locally and scans only its neutral default, fails in CI, and on a pull request from a fork emits `::warning::` and skips. Set the variables locally, and the `LAYER_PURITY_PATTERNS` repository variable for CI, to keep the previous routing and org-pattern behaviour.
### Changed — GitNexus sub-skills: one layout (EKO-156, #522)

- The six GitNexus sub-skills move from `.claude/skills/gitnexus/<name>/` to
  `.claude/skills/gitnexus-<name>/SKILL.md`, one directory per skill, which is where
  Claude Code discovers skills and where the `AGENTS.md`/`CLAUDE.md` tables already point.
  No duplicate copy under `.agents/skills/`. Content refreshed to the current GitNexus
  output (CLI fallbacks, `risk: UNKNOWN` handling, `trace`); `.omc/` is ignored.

### Changed — `goal-recovery` 0.3.0: `ci` and `tests` on the inference ladder

- `skills/goal-recovery/SKILL.md` 0.2.0 → 0.3.0. Two sources inserted **below `ticket`** (ranks 4 and 5): `ci` (passing check/pipeline status) and `tests` (test names and assertions). Both are deterministic-but-partial evidence, so the goal they recover is a lower bound and `confidence` is capped by coverage breadth.
- **Consumer-visible precedence shift**: `objectives_ntree`, `ash_journal`, `git_branch`, `git_last_commit` and `transcript` move from ranks 4–8 to 6–10.
- `templates/handoff-as-prompt.schema.json`: `recovered_from[].source` enum gains `ci` and `tests` (additive; existing envelopes stay valid). Ref EKO-103 #119.

### Security
- Hygiene: removed third-party personal data from transcript-corrector examples; removed personal email.
  Review round: `author.email` dropped from the plugin manifest (no URL in an email field); the
  scoped PII check now lints the same suffixes it name-scans (TOML included), follows `--skill-dir`,
  matches hyphenated names and windows up to 6 tokens; `correct.sh --phonetic <path>` loads a
  private phonetic catalog.

### Added — `protocols/agent-comm-protocol.md` (ACP) compact bot↔bot messaging

- New `protocols/agent-comm-protocol.md` (ACP v1.0.0, Status: Proposed): a compact,
  self-explaining, verb-closed envelope for bot↔bot traffic in a shared channel, so
  several persona-agents in one group do not drown or confuse the humans and never
  answer for the human. One `acp` envelope per turn (addressed `@to`/`@from`, ordered
  by `re`), a CLOSED verb set (ASK · ACK · INFO · RESULT · BLOCKED · NEEDS-OPERATOR ·
  CLAIM · YIELD · DONE), `RESULT`/`DONE` bound to source-measured evidence, and a
  `NEEDS-OPERATOR`-only path to the human. Anti-small-talk gate (no payload → not sent)
  and a PII/secret gate. DRY: reuses `response-compression`, `pii-masking`, `sentinel`,
  `exit-hygiene`, `agent-delegation`; reimplements none.
- Review round: reserved `@operator` recipient (no bot answers it) with a paired prose line,
  required payload keys and receiver validation, a quoting grammar that cannot forge fields,
  CLAIM/YIELD/DONE ownership by channel order, and `@from` checked against the attested author.

### Fixed — Prisma structural_route A2b fail-open (issue #506)

- `skills/decompose-abstract-to-measurable/scripts/structural_route.py`: the `declared is None` branch returned the engine band UNCHANGED (`under_specified`, `inconclusive.flag=false`, no `allowed_use`), so omitting `meta.structural_form` earned a *cleaner* pass than declaring `additive` — the A2 evasion-by-omission the code claimed to close, reopened by a second path. Now fail-closed by default: an undeclared form is `REVIEW (unrouted)` with `human_review` and `inconclusive.flag=…80242 tokens truncated…urity clean, no host-specific signals)**:
  - `plugin-scripts/governance/lib/git-branch-detect.sh` (R1, **read-only**) — current branch / `@{upstream}` / ahead-behind / branches **locked by other worktrees** (`git worktree list --porcelain`) / tree-state {CLEAN·DIRTY·DETACHED·MID_REBASE·MID_MERGE}.
  - `plugin-scripts/governance/lib/git-safe-sync.sh` (R2, **safe-or-DEFER**) — `fetch` → classify → act: `merge --ff-only` (clean-behind) · `rebase --autostash` (clean-diverged) · **DEFER** (dirty / detached / mid-op / diverged-conflict→`rebase --abort` / `.git/index.lock` held). Never `--force`, never clobbers uncommitted or concurrent work.
- **NEW hooks**:
  - `plugin-scripts/governance/preflight-session.sh` — **SessionStart** (R1+R2). Reports branch situation + safe-heals; injects a concise `additionalContext`; **never blocks** the session. Opt-out `PREFLIGHT_NO_AUTOHEAL=1` (report-only).
  - `plugin-scripts/governance/preflight-edit-gate.sh` — **PreToolUse:Edit\|Write\|MultiEdit** (R3 safety-net). When about to mutate a file in the MAIN checkout, recommends isolating in a worktree. **WARN by default** (surfaces guidance, never blocks); `PREFLIGHT_EDIT_GATE=block` enforces (exit 2, JSON-RPC `-32003`), `=off` disables. Exempt: `.worktrees/*` edits, append-only `tasks.md`/`sessions.json`, non-git / outside-repo.
  - `hooks/hooks.json` — registers both (SessionStart append; new `Edit|Write|MultiEdit` PreToolUse matcher).
- **Verified**: R1 correctly flags `main` as locked-by-another-worktree (non-interference); R2 dry-run across all 6 states (HEALED_FF · UP_TO_DATE · HEALED_REBASE · DEFER-conflict-with-HEAD-restored · DEFER-dirty · DEFER-detached); edit-gate WARN/block/off/exempt paths; Layer-Purity 0 violations; `validate-plugin.sh` PASS; all scripts `bash -n` clean.
- **Plugin bump** 1.8.1 → 1.9.0 (MINOR — additive feature bundle: 1 skill + 1 command + 2 hooks + 2 libs).

### Added — Agentic Session Harness (ASH) engine (Layer-1 community promotion)

- **Promoted the generic, vendor-neutral session-observability engine** from a host product (vek-im/vkl-rct-list-web) per the operator's documented Track A rename-map. Layer-Purity clean (verified by `bin/check-layer-purity`). New:
  - `skills/agentic-session-harness/` — self-contained engine bundle: `SPEC.md` (FROZEN-17 schema), `bin/agentic-{walkthrough,decisions,decide,reindex,fix-dangling-symlinks}` (renamed from `ash-*`), `hooks/{link,resume,stop-fallback,decide-merge,lib}.sh` (dropped `ash-` prefix). CLIs source `../hooks/lib.sh` relatively. Smoke-tested: lib loads + all CLIs run `--help`.
  - `skills/walkthrough-concierge/` — teach/route/anchor concierge over the engine (sibling of `maos-concierge`); de-coupled from org-specifics.
  - `skills/decision-capture/` — WHEN to call `agentic-decide`.
  - `bin/check-layer-purity` — Layer-Purity verification utility.
- **Opt-in activation**: hooks ship as files (NOT auto-wired) so ASH never forces journaling on consumers.
- **Sentinel coexistence**: ASH journals (`.claude/audit/<YYYY-MM>/<DD>.jsonl`) and Sentinel traces (`session_*.jsonl`) share the sink without collision — complementary (decision-audit vs anomaly-guard).
- **Promotion note**: accelerated past the dogfood gate via explicit operator override 2026-06-02 (audit-trailed); the Vek corporate Layer-2 overlay promotes separately to the private toolkit.

### Fixed — README install/config/usage drift (docs-only)

- **Installation commands were incorrect and would fail if followed**: README used `claude plugins marketplace add` / `claude plugins install multi-agent-os` (`claude plugin`/`claude plugins` are valid aliases — the real breakage was the wrong artifact name + invalid settings shape, both corrected below) and the wrong artifact name (`multi-agent-os` is the **repo**; the **plugin is `maos`** per `plugin.json`). Corrected to the official in-session `/plugin marketplace add ekson73/eko-claude-plugins` + `/plugin install maos@eko-claude-plugins` (verified against code.claude.com/docs), with the `/maos:<name>` namespace clarified, `claude --plugin-dir`/`claude plugin validate` for local dev, and a corrected **project/team** block using `extraKnownMarketplaces` + `enabledPlugins` in `.claude/settings.json` (the prior `{"plugins":["/path"]}` shape was invalid). Same fix applied to `install/DEPRECATED.md`.
- **Stale capability tables refreshed**: README listed 6 commands / 11 skills / 9 agents; the plugin now ships ~15 / 40+ / 20+. Tables relabeled as **representative** with a pointer to `/help`, `/agents`, and `/maos:maos-concierge` (drift-resistant — avoids re-enumerating a fast-moving catalog). `/status` → `/maos:agentic-status` (the rename that resolved the Claude Code built-in `/status` collision). Plugin-structure tree counts corrected.
- Docs-only; no code, manifest, or version change.

### Added — `dogfood-mark --backfill` manifest replay (v1.8.1)

- **`bin/dogfood-mark --backfill <manifest.jsonl>`** — implements the spec §6 Phase-2 backfill (manifest path): batch-replays an evidence-bearing JSONL manifest (one `{tool,cycle_id,status?,ratified?,evidence[]?,note?}` object per line), **re-invoking `dogfood-mark` per row** so all existing validation, the anti-theater `complete`-requires-`ratified`+`evidence` gate, idempotency, and the atomic lock are reused (DRY — no logic duplicated). **Anti-hallucination**: a `complete` row without evidence is REFUSED and tallied as failed — the ≥2 gate is met by **real history, never inflation**. `--dry-run` supported; blank/`#`-comment lines skipped.
- **NEW fixture** `docs/dogfood-backfill-example.jsonl` — honest manifest recording the `convergence-engine` tool's real cycles (001 complete = materialization PR #104; 002 in-progress = first executable dispatch PR #106). Tally is truthful (`1/2`, gate NOT-yet-met) — the fix makes counting *real*, it does not game the gate. Closes the operator-flagged "cycle counting was theater (nobody tallied)".
- **Honest scoping**: Phase 2.1 (auto-*deriving* a manifest by scanning ASH journals / changelogs / transcripts) is **deliberately deferred** — that heuristic prose-scanner is a separate, riskier effort and must not be faked. Spec §6 updated to reflect implemented-vs-deferred.
- **Plugin bump** → 1.8.1 (PATCH — additive flag on an existing primitive; stacks on the v1.8.0 `convergence-guard`).

### Added — `convergence-guard` deterministic master-condition gate (v1.8.0)

- **NEW executable** `bin/convergence-guard` — emits a deterministic `ALLOW` / `REFUSE` verdict (exit `0` / `3`, jq-parseable JSON) for a REFINE/SELECT convergence loop **before it runs**, enforcing the two CHECKABLE proxies of the `convergence-engine` master condition: (1) **verifier > generator** → prefer a deterministic oracle (`f=0`); a clean+passing oracle on a high-confidence output REFUSES the loop (selectivity gate — the self-critique paradox, Huang 2024); (2) **verifier independent** → a same-axis/same-brand verifier is REFUSED (correlated blind-spots). Fail-safe: missing/ambiguous inputs → REFUSE (enum validation + oracle/result dependency). **Independence by correlation-class** — same-brand peers (`claude-opus` vs `claude-sonnet`, `gpt-4` vs `gpt-4o`) REFUSE, not just identical tags; structured axis tags keep their discriminator. Built-in `--self-test` (12/12 assertions = its own deterministic oracle). POSIX Bash 3.2 + jq, Layer-Purity-clean.
- **Why** — closes the gap where the engine's master condition was *documented* but **model-judged**; the gate is now **deterministic-harness-enforced** (matching the existing "stopping is deterministic-harness-enforced, never model self-judgment" invariant). Honest scoping: it enforces the two structural proxies, it does NOT fabricate an accuracy measurement it cannot observe at runtime (anti-theater).
- `skills/convergence-engine/SKILL.md` Protocol Rules gain the mandated `convergence-guard` call (size kept < 12288B repo convention). First real executable dispatch of the engine (routing this very work-set) = the empirical R8 closure.
- **Plugin bump** 1.7.0 → 1.8.0 (MINOR — additive executable + enforcement).

### Added — `convergence-engine` skill + 3 dependent agents (v1.7.0)

- **NEW skill** `skills/convergence-engine/` (`SKILL.md` + `PRIOR-ART.md`) — an iterative multi-agent quality-convergence engine: a **deterministic harness × probabilistic cognition** kernel that routes one of three regimes by verifiability — **REFINE** (self-improve loop) · **SELECT** (best-of-N / debate→converge) · **DEFER** (HITL) — under a non-negotiable **master condition** (`verifier_accuracy > generator_accuracy` AND verifier independent) and a closed-form **economic stop** (`n* = 1 + ⌈ln((1−ρ)·g₀·V/C)/ln(1/ρ)⌉` → robustly ≤3–4 rounds). Floor = human-parity (~90%, NOT 100%); the 10–15% HITL residue is by design.
- **NEW agents** (the engine's probabilistic primitives, ported vendor-neutral): `agents/perspective-trio.md` (3 parallel orthogonal lenses — SELECT/breadth), `agents/cascade-resolver.md` (N sequential diverse score-uplift attempts + 8 termination conditions = economic-stop — REFINE), `agents/persona-pipeline.md` (6-stage risk-scaled review board → `certainty` — vertical-depth verify).
- **Anti-over-engineering / DRY**: the engine **composes existing primitives, builds NO new engine** — SELECT routes to the existing `skills/converge/`; deterministic layer reuses the `CONTRIBUTING.md` bot-convergence gate + hooks + git. Self-critique-paradox guard: never loop on a clean high-confidence output (Huang et al. 2024). `skills/converge/SKILL.md` gains a bidirectional cross-ref (converge = the SELECT-regime synthesizer under the engine).
- **Vendor-neutral (MIT, layer-pure)**: zero corporate/vendor-specific naming; portable across Claude Code / Cursor / Codex / Gemini CLI / Copilot. Research-grounded (Self-Refine Madaan 2023 · Huang 2024 self-correction limits · Reflexion · CRITIC · Multiagent-Debate Du et al. 2024) — see `PRIOR-ART.md`. Related auto-orchestration agents (`best-fit-router`, `agent-forger`) intentionally NOT bundled (YAGNI — not dispatched by the engine).
- **Plugin bump** 1.6.0 → 1.7.0 (MINOR — additive skill + agents).

- **docs(branching)**: documented GitHub Flow (Class B) model in `AGENTS.md` (SSOT) + `ADR-004`; added GEMINI.md / Copilot pointers; README badge. Companion to ADR-003 (source float).

### Added — `maos-concierge` skill (v1.6.0)

- **NEW skill** `skills/maos-concierge/` (SKILL.md + `AWARENESS-REGISTRY.md` + `CANON.md` + `references/socratic-33q.md` + `dashboard.html`) — a single onboarding/guide/anchor entry-point over the entire MAOS framework (agents · skills · commands · protocols · governances). **6 modes**: `explain` (teach), `onboard` (guided newcomer ramp), `guide` (intent → right tool + runbook), `audit` (read-only MAOS-compliance), `anchor` (surface canonical decisions + flag drift), `dashboard` (ASCII onboarding-map + optional self-contained HTML companion).
- **Anti-over-engineering / DRY**: ROUTES + TEACHES + ANCHORS over existing tools — reimplements NOTHING, wraps no skill/MCP, forges no agent (routes TO The Forge), mutates nothing in audit/anchor. Self-executed the Forge 33 Socratic Questions → `references/socratic-33q.md` (the spec).
- **Vendor-neutral (MIT, layer-pure)**: no corporate/vendor-specific content — portable across Claude Code / Cursor / Codex / Gemini CLI / Copilot. Sibling (cross-vendor concierge-family pattern) of `specdd-concierge` / `vek-concierge` (Vek layer) / `atlassian-concierge`.
- **Plugin bump** 1.5.2 → 1.6.0 (MINOR — additive skill). Origin: operator `/enhance` 2026-05-28.

### Added

#### `agentic-tool-evaluator` + `agentic-tool-trainer` — close the create→evaluate→train loop

- **NEW skills** (Agent Skills standard, AAIF cross-vendor): `skills/agentic-tool-evaluator` (behaviorally evaluate/score/QA any agentic-tool — skill/agent/command/prompt/MCP-tool — via with/without control + 0–5 rubric; read-only `EVAL-REPORT` + `--json`) and `skills/agentic-tool-trainer` (reflect-loop improvement `trace→reflect→distill` with Pareto guard + bounded iterations, **plus** distill-a-new-tool-from-an-observed-task mode → `WALKTHROUGH` + draft hand-off).
- **NEW shared reference** `protocols/agentic-tool-lifecycle.md` — taxonomy, AAIF frontmatter contract, behavioral-eval method (golden-set + with/without + rubric, NOT code unit-testing), reflect-loop training method, `--json`/`_agent_feedback` envelope, **Rovo bridge** (SKILL.md→Forge `rovo:agent` codegen — Rovo does not consume SKILL.md natively), DUED sunset.
- **DRY/SSOT**: NO redundant "creator" skill — authoring already lives in `skills/skill-writer` (skills) + `agents/forge.md` (agents, incl. 33 Socratic Q + Goldilocks + KPI). The creator-need "observe task → distill skill" is folded into trainer `distill` mode. Reuses `forge.md` KPI scale; composes with `rule-quality-tests` + `qa-validator` + `operator-quote-capture`.
- **Honest scoping**: "test" = behavioral eval (not code unit-test); "train" = reflective prompt-optimization (DSPy/GEPA/SIMBA lineage). Gamification + collaboration/share-results explicitly deferred to v2 (YAGNI). Design spec: `docs/specs/2026-05-28-agentic-tool-evaluator-trainer-design.md` (33 Socratic Q+A per skill).

#### `quiesce` — session-quiescence agentic-tool (compose /goal + pluggable driver)

- **NEW skill** `skills/quiesce/SKILL.md` + **NEW command** `/quiesce` — thin preset that drives the current session to QUIESCENCE (no open ticket/gap/fix/failure/PR, every PR green + answered, agentic convergence) by composing the native `/goal` condition-loop with a pluggable inner driver (default `auto-pilot`, in-repo; `--driver=auto-orchestrator` for the operator's user-scope stack). PDCA-converges open PRs and auto-files tracking tickets for out-of-radar gaps.
- **Override flags**: `--scope`, `--condition`, `--driver`, `--auto-merge`, `--auto-merge-reason`, `--auto-fix`, `--self-fix`, `--autonomy-threshold`, `--max-pdca`.
- **DRY/SSOT**: reimplements nothing — sibling to `auto-pilot` (single-goal delegation kernel); reuses STOP-marker grammar + Sentinel bounds + worktree-policy.

#### `session-fission` — on-demand, non-destructive tangled-session splitter (v1.6.0, MVP v0.1.0)

- **NEW skill** `skills/session-fission/SKILL.md` — splits one tangled Claude session (an N-Tree of atomic contexts collapsed into a single linear transcript) into clean, focused, atomic-context sessions via **non-destructive distill-and-reseed**. Relieves context bloat, cognitive overhead, and token exhaustion. The source session is **archived, never mutated or deleted** (recoverable via native `/resume`).
- **NEW command** `commands/session-fission.md` — `/maos:session-fission [transcript.jsonl] [--apply]` (dry-run by default).
- **NEW scripts** `plugin-scripts/session-fission/` — `inventory.sh` (READ-ONLY transcript → atomic-context N-Tree JSON), `snapshot.sh` (backup + manifest + gitleaks = rollback anchor, idempotent by SHA), `seed.sh` (Ticket-as-Prompt seed scaffold per cluster; agent fills the distilled context).
- **NEW spec** `docs/specs/session-fission-spec.md` — feasibility verdict, option analysis (A/B + C/D/E), algorithm, data shapes, safety contract.
- **Feasibility (validated vs `code.claude.com/docs/en/sessions` + on-disk transcript schema)**: native `/branch`/`--fork-session` *copy* the whole conversation (don't relieve bloat); surgical mid-message trimming is unsafe (append-only `parentUuid` DAG + paired `tool_use`/`tool_result` ⇒ unresumable). Fission fills the gap: distill each atomic context into a light seed and reseed, preserving the original.
- **Safety**: read-only on source; snapshot before any archive; idempotent; rollback via `/resume` + retained backup. Layer-pure (generic; backup/seed dirs env-configurable; no operator-specific content).
- **Deferred**: v2 automated spawn + CPT `topology.md` emission + rollback command; v3 sentinel anomaly rule + status-map template + morning-briefing/auto-orchestrator deep wiring.

#### `founder-*` family — Anthropic Founder's Playbook converted to agentic-tools

- **NEW skills** (Agent Skills standard, vendor-neutral): `founder-playbook` (lifecycle router + `references/product-matrix.md`), `founder-stage-idea`, `founder-stage-mvp`, `founder-stage-launch`, `founder-stage-scale`. Each stage skill carries its goal, exit-criteria gate, failure modes + mitigations, and ready-to-use exercise prompts / emittable templates.
- **NEW agent**: `founder-coach` — delegatable "founder as orchestrator-of-agents" coaching persona (stage diagnosis + exit-gate review).
- **NEW command**: `/founder-playbook` — thin wrapper over the router skill.
- **Origin**: framework adapted (process & methodology, original prose, attributed — no verbatim copy) from Anthropic, *The Founder's Playbook: Building an AI-Native Startup* (2026-05-14, https://claude.com/blog/the-founders-playbook). Capability classes are vendor-neutral (conversational-research / agentic-coding / workflow-automation) with Claude (Chat/Code/Cowork) as the reference implementation. Resolves #85.

#### Sandwich Namespacing — `command_namespace` + `vendor_reserved_audit` in plugin.json (v1.5.2)

- **NEW `.claude-plugin/plugin.json` `command_namespace` block** — declarative prefix `maos:` for commands (Layer 2 of Sandwich Namespacing 5-layer pattern). Forward-compat: when Claude Code runtime supports `command_namespace` declaration, commands surface as `/maos:<name>` preventing cross-plugin collision. Until runtime supports, Layer 3 (function-specific filename) handles disambiguation.
- **NEW `.claude-plugin/plugin.json` `vendor_reserved_audit` block** — Layer 4 reference pointing to canonical vendor-reserved-words list at [ekson73/vek-dot-claude:docs/vendor-reserved-words.md](https://github.com/ekson73/vek-dot-claude/blob/main/docs/vendor-reserved-words.md) (36+ Claude Code built-ins + Cursor/Copilot/Aider/Gemini/Goose).
- **Origin**: empirical observation 2026-05-21 — `commands/status.md` collided with Claude Code built-in `/status`. Layer 3 fix shipped v1.5.1 (rename to `agentic-status`); Layer 2 + Layer 4 reference shipped here v1.5.2.

### Changed

#### AGENTS.md §34 + §73 refinement — Sandwich Namespacing rationale split (v1.5.2)

- **REFINED §34 Naming rule**: split into 2 statements — skills+agents (no `maos-` prefix in filename — runtime auto-namespaces) vs commands (use function-specific filenames + manifest `command_namespace` block — runtime auto-namespace empirically unreliable). Cites empirical collision evidence + vendor-reserved-words list.
- **REFINED §73 Architecture decision**: same split + cross-reference to sister-PR `ekson73/vek-dot-claude#54` (vendor-words list, Sandwich Layer 4).

#### Command `status` → `agentic-status` (v1.5.1 — naming collision fix)

- **RENAME** `commands/status.md` → `commands/agentic-status.md` to resolve empirical collision with Claude Code built-in `/status` (observed 2026-05-21; built-in surfaces session/model/auth metadata, not agentic-system state)
- **DEPRECATION ALIAS**: `commands/status.md` retained for 1 release with deprecation warning + redirect to `/agentic-status`; hard-removed in **v1.6.0**
- **Sandwich Namespacing pattern** Layer 3 (function-specific filename) — paired with companion PRs:
  - PR-3 manifest extension (`.claude-plugin/plugin.json` `command_namespace` block — Layer 2)
  - Companion vendor-reserved-words list (sister-PR [ekson73/vek-dot-claude#54](https://github.com/ekson73/vek-dot-claude/pull/54), merged — Layer 4 audit reference)
  - AGENTS.md §34/§73 refinement (Layer 5 convention/docs)
- **Unchanged**: `skills/status-map/SKILL.md` already has `-map` qualifier; no collision risk; remains invocation target of `/agentic-status`
- **Refs**: Sister-PR (vendor-words audit list — Sandwich Namespacing Layer 4) at [ekson73/vek-dot-claude#54](https://github.com/ekson73/vek-dot-claude/pull/54) (merged 2026-05-21)

### Added

#### Skill `auto-pilot` v0.1.0 — Autonomous unattended orchestration entry point

- **NEW `skills/auto-pilot/SKILL.md`** — thin orchestration kernel that composes existing primitives (`delegate-governance`, `converge`, `agent-select`, `delegation-{init,dna,finalize}-prompt.md`, `sentinel/`) into a single goal-level entry point. No new agents, no new hooks, no new protocols beyond the DNA payload v1.1 block.
- **NEW `commands/auto-pilot.md`** — operator-facing command surface: `/auto-pilot "<goal>" [--mode=<mode>] [--band=L1|L2|L3] [--max-depth=2]`.
- **Delegation modes**: `sequential`, `parallel`, `recursive`, `debate-converge`, plus `dueto` / `swarm` naming sugar over `parallel`.
- **Autonomy bands** `L1-cautious` / `L2-bounded` (default) / `L3-extended` — keyed off the existing rejection-conditions list in `delegation-init-prompt.md`; no new tunables.
- **Anti-loop invariants** reused from `agents/orchestrator.md` with depth tightened to ≤ 2 for unattended runs.
- **Validation**: `tests/dogfood-auto-pilot.sh` (2 scripted cycles, no real Task spawns) + new assertions in `tests/validate-plugin.sh` (frontmatter, 12 KB size ceiling, reciprocity link).

#### Protocol `delegation-dna-prompt.md` v1.0 → v1.1 — additive DNA Payload block

- **NEW "DNA Payload v1.1 (auto-pilot, optional)" section** — emitted by `auto-pilot` when driving multi-spawn goals. Fields: `parent_agent_id`, `depth` (hard-cap 2), `mode`, `autonomy_band`, `goal_root`, `attempts_remaining`, `escalation_triggers` (pointer to existing §Escalation Rule, not re-authored).
- **Backward-compatible**: v1.0 callers do not emit the block; v1.1 readers tolerate its absence. Token budget still within 1500 (1280 estimated).
- **Reciprocity**: `skills/delegate-governance/SKILL.md` Related section now links `skills/auto-pilot/SKILL.md`.

### Changed

#### Skill `converge` v1.1.0 → v1.1.1 — Operational complement to Invariant 6 (cherry-picked from superseded PR #47)

- **NEW §11 "Downstream-agent handoff" template** — concrete neutral-framing markdown template for handing converge output to next agent/human. Operationalizes Invariant 6 by addressing the most common prompt-injection vector (the handoff message itself).
- **NEW `no-convergence-possible` output template example** — Failure modes section now includes full markdown example for when proposals contradict at axiom level (escalation path documented inline).
- **NEW worktree-compatibility bullet** in "When to use" — clarifies converge output lands in active worktree without coordination conflicts.
- **NEW bidirectional cross-references**:
  - `protocols/delegation/delegation-init-prompt.md` ↔ converge (handoff feeds delegation context)
  - `skills/delegate-governance/SKILL.md` ↔ converge (when sub-agents return competing proposals)
- **NEW PRIOR-ART.md "Dogfooding insights" section** — retrospective on v1.0.0 real-world usage (2-hour session, 7 parallel research agents) documenting what worked + the gap that drove v1.1.0.
- All changes are non-functional doc additions; no behavioral change to existing 5-act protocol or ACT 4 scan.
- Source: cherry-picked from PR #47 (closed as superseded) which was opened pre-#46 merge; this PR preserves PR #47's unique valuable additions atop main's current v1.1.0.

#### Skill `converge` v1.0.0 → v1.1.0

- **NEW Invariant 6: audit-not-persuasion / anti-prompt-injection** — output is a record for downstream evaluation, NOT a debate move. Forbids leading questions, asymmetric framing, victory tallies, "what do you think?" closers, first-person possessives, emotive adjectives applied unevenly, and embedded prompt-injection patterns
- **NEW end-of-ACT-4 mandatory impartiality scan** — before emitting §5 synthesis, scan output for persuasive framing and rewrite neutrally
- **NEW toggle `output_language`** ∈ {`auto`, `pt`, `en`, `es`, `<ISO-639-1>`} — explicit control over output language with reproducibility recorded in audit chain
- **EXTENDED §9 audit chain** — now includes `bias_techniques_applied` (e.g., runner-up-synthesizes attribution disclosure) and `output_language`
- Driven by real-world dogfooding feedback documented in issue #45 (caught a regression in a v1.0.0 production run where AI runner produced output with subtle persuasive framing toward downstream agent — skill needed to defend against this class of regression)

### Added

#### maos-mcp-hub v2.2.0 — VKS-1853: PR Interaction Ops + Params Standardization + Priority Support (Gaps 6, 7, 8)

- `servers/bitbucket/tools.py` — 3 new tools: `add_pr_comment` (top-level or threaded), `update_pr_description` (PUT-only body), `reply_to_pr_comment` (explicit threading wrapper). Standardizes params across ALL `pull_request.*` operations: every op now accepts both `pr_id` (canonical) and `pull_request_id` (alias), plus `account` for multi-persona auth. Helper `_normalize_pr_id(pr_id, pull_request_id)` handles disambiguation (raises on conflict, supports equal values).
- `lib/bitbucket/client.py` — 2 new HTTP methods: `add_pr_comment(pr_id, content, parent_id=None)` → `POST /pullrequests/{id}/comments` and `update_pr_description(pr_id, description)` → `PUT /pullrequests/{id}`. Both `max_retries=0` (non-idempotent; protects against race with concurrent edits for description, against duplicate comments for comments).
- `gateways/bitbucket/actions.py` — `RESOURCE_MAP["pull_request"]` now has 11 ops (was 8). Added governance hints and next-steps for the 3 new ops (e.g., "preferir reply_to_comment para manter threading", "idempotente mas NAO preserva mudancas concorrentes").
- `gateways/jira/actions.py:create_issue` — Now accepts optional `priority: str` (serialized as `{"name": value}`, Jira canonical form) and `assignee_account_id`. When a screen-scheme rejection occurs (e.g., issue type `Intervenção Técnica - I.A.` id 10407 in project VKS), surfaces a `screen_scheme_hint: True` result with a descriptive `hint` instead of a cryptic 400 — unblocks automated issue creation for IT-IA workflow.
- `docs/adrs/ADR-002-pull-request-ops-custom-wrapper.md` — Decision record: custom wrapper chosen over Rovo Dev API (Route B) because PR #40 already demoted atlassian-rovo to Tier-3 fallback. Delegating new functionality *back* to Rovo would reverse the architectural direction.
- `tests/test_bitbucket_client.py` — 5 new tests for PR methods (top-level, threaded reply, 404, update, non-idempotent-no-retry).
- `tests/test_gateway_bitbucket.py` — 9 new tests (11-ops assertion, governance for 3 new ops, `_normalize_pr_id` edge cases: canonical, alias, both equal, both missing, conflict).
- `tests/test_gateway_jira.py` — 4 new tests for priority handling (serialization, omission, screen-scheme rejection, non-priority error propagation).

### Changed

- `hub.py:HUB_VERSION` bumped from `1.0.0` → `2.2.0` (SemVer minor: 3 new ops are additive; existing `pr_id`-only callers still work).
- Gateway action count: Bitbucket 52 → 55 (cross-gateway total 96 → 99). Updated `tests/test_gateway_discover.py` and `tests/test_hub_registration.py` assertions accordingly.
- `servers/bitbucket/__init__.py:__version__` bumped `2.0.0` → `2.2.0`.
- README.md updated to reflect 55-action Bitbucket gateway and 99-action total; new v2.2 History entry.

### Validated

- `pytest` → 171/171 passing (18 new VKS-1853 tests + 153 existing).
- Non-breaking: all existing positional-or-keyword call sites (`pr_id=42`) continue to work. Agents using `pull_request_id=42` now work too.
- Safety: `_normalize_pr_id` raises `ValueError` on conflict or missing — bad calls fail fast with clear message.

#### GaaS/GaaC Agentic Delegation Framework (v1.0)

- `protocols/delegation/provider-matrix.md` — cross-provider lookup (Jira/Linear × Bitbucket/GitHub/GitLab × Secrets × Observability) citing source-of-truth files per cell
- `protocols/delegation/delegation-init-prompt.md` (~894 tok) — start-of-delegation prompt (4 cognitive lenses, Anti-Conflict Phase-1, provider detection, output contract)
- `protocols/delegation/delegation-dna-prompt.md` (~973 tok) — mid-flight guardrails (token watchdog, TTL, Sentinel, escalation, DNA heritage block for recursion)
- `protocols/delegation/delegation-finalize-prompt.md` (~1232 tok) — cleanup/handoff/learning (worktree lifecycle, ticket/PR closure via matrix, sanitize, learning entry template)
- `skills/delegate-governance/SKILL.md` — discoverable skill routing delegator/delegated to the right phase
- `plugin-scripts/gaac/delegate.sh` — CLI emitter auto-detecting ticket (key prefix) + VCS (git remote) providers, prepending dynamic context header
- `templates/memory-snippets/delegate-governance-memory.md` — paste-able blocks for user-scope memory
- `tests/validate-plugin.sh` — delegation-framework assertions (files exist, token budget ≤1500, CLI exec + 3 phases exit 0, skill frontmatter)

#### Converge Skill v1.0.0 — Cross-Agent Proposal Convergence

- `skills/converge/SKILL.md` — vendor-neutral 5-act protocol (steelman → critique → compare → synthesize → reject-log) for converging ≥2 AI-agent proposals into one validated synthesis. Single-session capable, general-purpose (not code-only). Optional toggles: `devil_advocate` (auto/on/off), `cognitive_activations` (inline list or catalog URI), `max_rounds`, `consensus_threshold`, `mcp_backend`.
- `skills/converge/PRIOR-ART.md` — survey of 20+ artifacts (sjarmak/converge, claude-octopus, peteski22/star-chamber, Solvely-Colin/Quorum, blueman82/ai-counsel, claudeblattman.com/council, AltimateAI/claude-consensus, dubs3c/council, onevcat/argue, et al.); cited primitives, universal gaps, quarterly maintenance protocol. Anti-NIH discipline with embedded prior-art table inside SKILL.md.
- Differentiators (validated as universal gaps in 20+ surveyed artifacts): (1) reject-log as first-class artifact, (2) devil's-advocate as TOGGLE (only Quorum had flag; others always-on/off), (3) cognitive-activations 1st-class with pluggable catalog URI (closest was /council with fixed `--type` rosters), (4) steelman-FIRST act ordering (sjarmak had as rule, not phase), (5) general-purpose scope (most prior art is code-review-scoped).

#### Pulse Skill v0.1.0 — Session Re-orientation + Eisenhower-DAG Planning

- `skills/pulse/SKILL.md` — vendor-neutral 5-phase protocol (memory refresh → status snapshot → dependency graph → Eisenhower 2x2 → route+persist) for session re-orientation. Single-session, output-budgeted, runtime-portable. Optional toggles: `persist`, `dry_run`, `consume_prior` (chain-link to prior pulse artifact), `persist_path`, `backlog_path`. Strict phase ordering with explicit skip-rules per phase; `defer-trigger` route as first-class taxon; cycle break-heuristic before escalation.
- `skills/pulse/PRIOR-ART.md` — survey of 20+ artifacts (hacktivist123/agent-session-resume, softaworks/agent-toolkit/session-handoff, MeisnerDan/mission-control, kenjudy/pdca-framework, realYushi/my-gtd-buddy, iamzifei/gtd-coach-plugin, mcpmarket OODA-loop skills, LangGraph plan-and-execute, et al.); cited primitives, universal gaps, decision matrix, quarterly maintenance protocol. Anti-NIH discipline with embedded prior-art digest table inside SKILL.md.
- Differentiators (validated as universal gaps in 20+ surveyed artifacts): (1) memory + status + DAG + Eisenhower + chain-linked persistence combined in one SKILL.md (no surveyed artifact combines >2), (2) `defer-trigger` route as first-class taxon (most tools collapse it into "backlog", losing the wake-up condition), (3) `consume_prior` chain-link semantics for compounding pulses across sessions, (4) cycle break-heuristic before escalation (deterministic recommendation > error), (5) vendor-neutral runtime-portable Skill format (most session-re-orientation tooling is SaaS or runtime-locked).
- Design process: meta-PDCA convergence loop using `/converge` skill (eat-our-own-dog-food). Three proposals (orchestrator A + best-practices-researcher B + code-simplicity-reviewer C) merged via 5-act protocol: steelman → critique → compare → synthesize → reject-log. Audit chain preserved.

### Fixed

#### maos-mcp-hub — VKO-88: Jira search endpoint migration (CHANGE-2046)

- `lib/jira/client.py:search_jql` — Migrated from deprecated `/rest/api/3/search` (HTTP 410) to new `/rest/api/3/search/jql`. Replaced `startAt` integer pagination with `nextPageToken` opaque string. Added optional `fields` and `expand` params for payload control.
- `gateways/jira/actions.py:search_jql` — Updated signature to match: `next_page_token: str = ""`, `fields: list[str] | None = None`, `expand: str | None = None`. Schema auto-regenerated via `SchemaRegistry` from the new signature.
- `tests/test_gateway_jira.py` — Updated existing mock to `/search/jql` + `nextPageToken`. Added 2 regression tests: `test_execution_search_jql_with_pagination_and_fields` (token + fields + expand) and `test_execution_search_jql_no_deprecated_startat_sent` (guard against re-introducing `startAt`).

#### Validated

- pytest tests/ → 153/153 passing (151 + 2 new)
- Real Jira API smoke test: page 1 returned 3 VKS issues + valid `nextPageToken`, page 2 paginated successfully.

### Removed

#### maos-mcp-hub — VKS-1694 Flat-Tools Residue Cleanup (Phase 2 / v1.7)

- `hub.py` — Removed the legacy flat-tool registration block in its entirety (the `if _expose_flat:` gate, the flat loop, and the per-server stderr dump in the summary)
- `MAOS_EXPOSE_FLAT_TOOLS` env var — No longer honored; variable removed from `.env.example`
- `mcp-tools/maos-mcp-hub/servers/bitbucket/server.py` — Deleted (metadata no longer needed; auto-discovery deprecated for Atlassian dirs)
- `mcp-tools/maos-mcp-hub/servers/jira/server.py` — Deleted
- README.md — Removed the "Available Tools (Bitbucket Server)" flat-tool reference section (~110 lines of deprecated docs)

### Changed

#### maos-mcp-hub — VKS-1694 Phase 2 follow-up

- `servers/{bitbucket,jira}/__init__.py` — Gateway-only modules now export just `TOOLS` (no longer `SERVER_INFO`); package version bumped to `2.0.0`
- `hub.py` — Simplified hub summary (no more "Flat servers" line), silenced auto-discovery skip warnings for directories without `server.py` (expected state)
- README.md — "Migration: Flat → Gateway" section updated to reflect v1.7 (removal complete, rollback path removed); "Why the change" + "Timeline" now reference v1.5 → v1.7 trajectory
- CLAUDE.md (root) — Simplified "MCP Tools" section to single-paragraph description of gateway-only architecture

#### Impact (v1.6 → v1.7)

- **No behavior change at runtime** — v1.6 already defaulted to flat-hidden via `MAOS_EXPOSE_FLAT_TOOLS=false`
- **Rollback via env flag removed** — consumers must use `atlassian_*` gateways (zero runtime consumers confirmed by VKS-1694 audit)
- **Handlers preserved** — `servers/{bitbucket,jira}/tools.py` unchanged; gateways still import `TOOLS` dict directly

### Phase 1 (previously under [Unreleased])

#### maos-mcp-hub — VKS-1694 Flat-Tools Residue Cleanup (Phase 1 / v1.6)

- `hub.py` — Flat-tool registration loop gated behind `MAOS_EXPOSE_FLAT_TOOLS` env var (default: `false`); introduced in this release, removed in v1.7
- `.env.example` — Documented `MAOS_EXPOSE_FLAT_TOOLS` rollback flag (removed in v1.7)
- `README.md` — Added "Migration: Flat → Gateway" section with full 30-tool mapping table; marked flat namespace as deprecated
- `CLAUDE.md` (root) — Updated "MCP Tools" section with deprecation notice
- `plugin-scripts/governance/lib/json-rpc.sh` — Updated PR workflow descriptive strings to reference `atlassian_bitbucket` meta-tool

## [1.5.0] - 2026-04-10

### Added

#### Skills (skills/)

- `response-compression/SKILL.md` — Output verbosity control (60-85% token reduction); profiles: none/lite/full/ultra; auto-mapped to agent role; derived from JuliusBrussee/caveman (MIT)

#### Governance (plugin-scripts/governance/)

- `token-budget-gate.sh` — PreToolUse[Bash] hook implementing RULE-009 (Token Bloat detection); blocks excessively verbose Task delegations; GaaS enforcement point

#### Documentation (docs/)

- `research-caveman-response-compression.md` — Research notes on response compression lineage and caveman protocol origins

#### Standards

- `AGENTS.md` — Agent coding standard following AAIF/Linux Foundation open standard (60k+ projects); covers build commands, code conventions, testing, commit guidelines, architecture decisions

#### maos-mcp-hub — Branch Management Tools (Sprint 8 — VKS-1647)

- `bitbucket_create_branch` — Create branch from commit hash (POST /refs/branches)
- `bitbucket_delete_branch` — Delete branch with default-branch protection (DELETE /refs/branches/{name})
- `bitbucket_set_default_branch` — Change repository default branch (PUT /repositories/{ws}/{repo})
- `bitbucket_get_branch_restrictions` — List branch protection rules (GET /branch-restrictions)
- `bitbucket_set_branch_restriction` — Create branch protection rule (POST /branch-restrictions)
- `bitbucket_delete_branch_restriction` — Remove branch protection rule by ID (DELETE /branch-restrictions/{id})
- 19 unit tests covering all new tools (success, error, edge cases)

### Changed

- `hooks/hooks.json` — Added `PreToolUse[Bash]` hook for `token-budget-gate.sh` (RULE-009)
- `sentinel/config.json` — Updated detection thresholds and rule weights
- `skills/context-prep/SKILL.md` — Refined trigger conditions and protocol rules
- `skills/skill-writer/SKILL.md` — Improved authoring guidelines and frontmatter spec
- `skills/README.md` — Updated skill catalog with response-compression entry
- `CLAUDE.md` — Updated plugin structure diagram; added token-budget-gate and response-compression references
- `README.md` — Updated component counts (Skills 15+, Agents 18+, Hooks 5); updated feature descriptions

## [1.4.0] - 2026-03-08

### Added

#### Rules (rules/)

- `action-now-protocol.md` (C15) — Eisenhower matrix for task prioritization with interdependency analysis
- `ai-native-errors.md` (C06) — MCP-JSON-RPC error protocol with recovery instructions
- `context-before-commit.md` (R01) — Context analysis before git commit (scope determination)

#### Documentation (docs/)

- `git-worktree-protocol.md` — Complete C04 git worktree protocol specification
- `git-workflow-standard.md` — Standard git workflow patterns
- `pr-review-protocol-spec.md` — PR review protocol full specification (C07)
- `mcp-jsonrpc-errors.md` — MCP-JSON-RPC error format reference
- `naming-conventions.md` — File and directory naming conventions
- `session-report-standard.md` — Session report format standard
- `session-audit-standard.md` — Session audit format standard
- `glossary-global-terms.md` — Global glossary of terms
- `ralph-loop-pattern.md` — Ralph Loop pattern documentation
- `error-codes-registry.md` — Error codes registry
- `ai-native-environment.md` — AI-native environment setup
- `auto-catchup-protocol.md` — Auto catch-up protocol for session continuity
- `session-identifiers-research.md` — Research on session identity patterns

#### Specs (docs/specs/)

- `auto-shard-agent-architecture.md` — Auto-shard agent architecture design
- `auto-shard-agent-brd.md` — Auto-shard agent business requirements
- `claude-md-sharding-spec.md` — CLAUDE.md sharding specification
- `sync-skill-interface.md` — Sync skill interface specification
- `sync-to-git-spec.md` — Sync-to-git specification

#### Agents (agents/)

- `code-reviewer.md` — Automated code review agent
- `data-analyst.md` — Data analysis and reporting agent
- `debugger.md` — Debugging specialist agent

#### Skills (skills/)

- `skill-writer/SKILL.md` — Skill creation and authoring tool
- `sync-to-git/SKILL.md` — Git synchronization skill

#### Commands (commands/)

- `auto-shard/` — CLAUDE.md sharding utility (8 files: SKILL.md, 6 operations, 1 script)
  - `operations/analyze.md` — Analyze CLAUDE.md for sharding opportunities
  - `operations/classify.md` — Classify content into shard categories
  - `operations/generate.md` — Generate shard files
  - `operations/recursive.md` — Recursive sharding for deep hierarchies
  - `operations/update-refs.md` — Update cross-references after sharding
  - `operations/validate.md` — Validate shard integrity
  - `scripts/detect-large-file.sh` — Detect files exceeding size thresholds
- `code/analyze/dependencies.md` — Dependency analysis command
- `analyze/research/quick-web-research.md` — Quick web research command

### Technical Details

- 36 new files consolidated from user-scope (`~/.claude/`) generic artifacts
- All files verified: no personal or proprietary data included
- Personal file paths sanitized in session-identifiers-research.md
- New `rules/` directory created at project root for reusable enforcement rules

## [1.3.0] - 2026-01-30

### Added

#### Governance Subsystem

- `plugin-scripts/governance/` - Git worktree enforcement hooks
  - `worktree-gate.sh` - Unified gatekeeper for C04 protocol enforcement
  - `auto-name-session.sh` - Automatic session naming based on project/branch/worktree
  - `lib/common.sh` - Shared constants and utilities
  - `lib/json-rpc.sh` - MCP-JSON-RPC error emission helpers
  - `lib/worktree-utils.sh` - Git worktree detection utilities

#### Enforcement Rules

- **RF01**: Block branch creation outside of git worktree
- **RF02**: Block checkout in main working directory
- **RF03**: Block commits to main/master branches
- **RF04**: MCP-JSON-RPC error format (stderr) for AI agent recovery
- **RF05**: Human-readable error messages for interactive sessions
- **RF06**: Bypass flag (`--force-no-worktree`, `--maos-bypass`)

#### Test Suite

- `tests/governance/` - Comprehensive unit tests for governance subsystem
  - `test-common.sh` - Tests for common.sh library
  - `test-json-rpc.sh` - Tests for JSON-RPC error emission
  - `test-worktree-utils.sh` - Tests for worktree detection
  - `test-worktree-gate.sh` - Integration tests for gate script
  - `run-all.sh` - Test suite runner

### Changed

- `hooks/hooks.json` - Added Bash matcher for worktree-gate.sh
- `hooks/hooks.json` - Added auto-name-session.sh to SessionStart

### Technical Details

- All scripts use `set -euo pipefail` for safety
- Errors emitted in MCP-JSON-RPC format to stderr (C06 compliant)
- Exit codes: 0=allow, 2=block (C06 standard)
- Error codes: -32000 (commit), -32001 (branch), -32002 (checkout)
- Audit logging to `~/.claude/audit/governance_*.jsonl`

### Migration Notes

After installing v1.3.0, you can remove duplicate hooks from user settings:
- `~/.claude/hooks/enforce-worktree.sh`
- `~/.claude/hooks/prevent-main-commit.sh`
- `~/.claude/hooks/auto-name-session.sh`

These are now consolidated in the MAOS plugin governance subsystem.

## [1.2.1] - 2026-01-10

### Fixed

- Version sync: plugin.json now matches CHANGELOG (was 1.2.1 vs 1.2.0)
- Note: No code changes, only version metadata alignment

## [1.2.0] - 2026-01-09

### Added

- Auto-install statusline feature in session-start.sh hook
- Statusline script template (`templates/statusline-command.sh`) with:
  - Model and version display
  - Project and branch info
  - Worktree detection
  - Session state from MAOS registry
  - Cost and context usage metrics
  - Visual semaphores for context consumption

### Fixed

- BUG-001: Arithmetic increment with `set -e` in validate-plugin.sh (Critical)
  - Changed `((VAR++))` to `((VAR++)) || true` to prevent exit on 0-to-1 increment
- BUG-002: grep failure in session-end.sh when session log does not exist (High)
  - Added existence check before grep -c
- BUG-003: Missing JSON validation in statusline-command.sh (High)
  - Added validation at start, graceful exit on invalid input
  - Changed shebang from `#!/bin/bash` to `#!/usr/bin/env bash`
- BUG-004: settings.json overwrite without backup in session-start.sh (High)
  - Added `.bak` file creation before modifying user settings

## [1.1.0] - 2026-01-08

> **Note**: Plugin manifest (`plugin.json`) version should be updated to 1.1.0 to match this release.

### Added

#### MVV Generator System

- `commands/mvv.md` - `/mvv` command for Mission, Vision, Values generation
- `skills/ontological-analysis/SKILL.md` - 8-dimension philosophical analysis (v1.0.0)
- `skills/mvv-synthesis/SKILL.md` - Mission/Vision/Values synthesis (v1.0.0)

#### Documentation & Tooling

- `CLAUDE.md` - AI agent development guidance
- `CHANGELOG.md` - Version tracking (Keep a Changelog format)
- `docs/ANALYSIS_REPORT_2026-01-08.md` - Plugin analysis report
- `.worktrees/` - Multi-agent coordination infrastructure
  - `tasks.md` - Task registry
  - `sessions.json` - Session tracking
  - `protected_files.json` - File protection manifest
  - `session_lock.template.json` - Lock file template

#### README Enhancements

- Added badges (MIT License, Claude Code Plugin, Version, Sentinel)
- MVV Generator documentation

### Changed

- Skills count increased from 8 to 10 (added ontological-analysis, mvv-synthesis)
- Commands count increased from 5 to 6 (added /mvv)

### Fixed

- Standardized YAML frontmatter in audit, agent-select, and context-prep skills
- Consistent skill format across all 10 skills

## [1.0.0] - 2026-01-07

### Added

#### Plugin Structure

- `.claude-plugin/plugin.json` - Plugin manifest for Claude Code integration
- `hooks/hooks.json` - Hook configuration for lifecycle events
- `plugin-scripts/` - 4 lifecycle hook scripts
  - `session-start.sh` - Session initialization
  - `pre-delegate.sh` - Pre-delegation checks
  - `post-delegate.sh` - Post-delegation processing
  - `session-end.sh` - Session cleanup

#### Skills (8 initial)

- `audit/SKILL.md` - Sentinel Protocol auditing (v1.1.0)
- `agent-select/SKILL.md` - Agent selection algorithm (v1.0.0)
- `context-prep/SKILL.md` - Pre-delegation context preparation (v1.0.0)
- `hierarchical-merge/SKILL.md` - Branch merge hierarchy rules (v1.0.0)
- `worktree-policy/SKILL.md` - Worktree enforcement policy (v1.1.0)
- `anti-conflict/SKILL.md` - Conflict prevention protocol (v3.2.0)
- `status-map/SKILL.md` - Status visualization system (v1.0.0)
- `ttl-policy/SKILL.md` - Content freshness management (v1.0.0)

#### Commands (5 initial)

- `/sync` - Framework synchronization to consumer projects
- `/audit` - On-demand session auditing
- `/status` - Status map visualization
- `/worktree` - Git worktree management
- `/delegate` - Task delegation to sub-agents

#### Agents (4 total)

- `orchestrator.md` - Master coordinator for multi-agent sessions
- `sentinel-monitor.md` - Anomaly detection and alerting
- `qa-validator.md` - Quality assurance validation
- `consolidator.md` - Output synthesis and consolidation

#### Sentinel Protocol v1.0.0

- `sentinel/config.json` - Detection thresholds configuration
- `sentinel/detection_rules.md` - 10 detection rules:
  1. Loop Detection (auto-block)
  2. Depth Violation (max 3 levels)
  3. Error Cascade (consecutive errors)
  4. Retry Storm (5+ retries/min)
  5. Task Drift (unrelated output)
  6. Chain Break (unexpected break)
  7. Escalation Abuse (>50% escalated)
  8. Stagnation (>5 min execution)
  9. Agent Mismatch (suboptimal selection)
  10. Token Bloat (excessive usage)
- `sentinel/schema/trace_schema.json` - OpenTelemetry aligned traces
- `sentinel/schema/alert_schema.json` - Alert format specification
- `sentinel/lib/trace_writer.md` - Trace persistence patterns
- `sentinel/lib/alert_handler.md` - Alert routing logic

#### Status Map System v1.0.0

- 9 individual template types + 1 consolidated reference file (10 total):
  - PULSE (1-line, every response)
  - COMPACT (6-line, every 5 responses)
  - SESSION_START (session begin)
  - SESSION_END (session end)
  - DELEGATION_PRE (before Task tool)
  - DELEGATION_POST (after Task tool)
  - ERROR_DEBUG (error diagnosis)
  - PRE_COMMIT (commit validation)
  - FULL_REPORT (complete audit)
  - `statusmap_templates.md` (consolidated reference)
- Automatic template inference engine
- Semaphore indicators (green/yellow/red)

#### Protocols

- `protocols/hierarchical-merge-protocol.md` - HMP v1.0
  - Parent-child branch convergence
  - Child Completion Constraint
  - Exception prefixes (hotfix/, emergency/)

#### Documentation

- `README.md` - Plugin overview and installation guide
- `docs/framework-consumption.md` - Consumer project integration
- `docs/worktrees-guide.md` - Multi-agent worktree coordination
- `LICENSE` - MIT License

### Technical Details

- Hook scripts use `set -euo pipefail` for safety
- JSON output from all hook scripts
- OpenTelemetry GenAI semantic conventions for traces
- W3C Trace Context compliant span IDs

### Deprecated

- `claude-md/` directory - Use README.md instead
- `install/` directory - Use Claude Code plugin system
- `scripts/` directory - Use plugin-scripts/

## [0.9.0] - 2026-01-07

### Added

- Initial framework structure
- Core protocol documentation drafts
- Agent definitions (conceptual)

### Technical

- Repository initialization
- MIT License

---

## Version History Summary

| Version | Date | Highlights |
|---------|------|------------|
| 1.4.0 | 2026-03-08 | Consolidate 36 community artifacts: rules, docs, agents, skills, commands |
| 1.3.0 | 2026-01-30 | Governance subsystem, worktree enforcement hooks |
| 1.2.1 | 2026-01-10 | Version sync fix |
| 1.2.0 | 2026-01-09 | Statusline, bug fixes (BUG-001 to BUG-004) |
| 1.1.0 | 2026-01-08 | MVV Generator, CLAUDE.md, worktree infra |
| 1.0.0 | 2026-01-07 | Full plugin release, Sentinel, Status Map |
| 0.9.0 | 2026-01-07 | Initial framework structure |

---

*Multi-Agent OS - A Claude Code Plugin for Multi-Agent Orchestration*
*Maintained by Emilson Moraes | Powered by Claude Code*
