# quiesce — changelog

- v0.3.1 (2026-12-28) — **PATCH**: agentic convergence no longer requires every review bot GREEN.
  It requires green required checks, one independent review of the current head (bot or DIY),
  resolved findings and no active `CHANGES_REQUESTED`, as in `CONTRIBUTING.md` (Review gate).
- v0.3.0 (2026-08-16) — **rubric-driven MINOR** (pilot-eval FAILs C1-C3, PR #354): three rubric
  conjuncts added to the default quiescence predicate (loose-end sweep across ALL worktrees ·
  check-failure classification externo-quota|gate-real · stale-verdict re-measurement) +
  override-preservation clause. Judge re-eval (pi/Gemini, 3rd family): 3/3 PASS. The conjuncts were compressed to keep the file within its <12KB guideline (no exemption claimed).
- v0.2.0 (2026-07-01) — **fire-point effectivation for `bot-finding-arbiter`**: a PR red/blocked
  on a bot-reviewer finding now routes each finding to `skills/bot-finding-arbiter` (*Praetor*)
  as the default per-finding handler inside the PDCA loop (7-way disposition + teach-the-bot),
  instead of generic ad-hoc PDCA. Closes the "toda vez que" trigger gap (arbiter existed but
  nothing invoked it automatically — Skopos PHASE-2: sharpen a fire-point > passive skill).
- v0.1.0 (initial) — quiescence predicate; `/goal` + pluggable-driver composition
  (default `auto-pilot`); override flags incl. `--driver`; PDCA-converge open PRs +
  auto-file tracking tickets; STOP-marker grammar reuse; depth/PDCA bounds; DNA Geracional.

## License

MIT (matches multi-agent-os repo `LICENSE`).
