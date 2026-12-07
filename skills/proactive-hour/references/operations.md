# Operations: trust boundary, two-stage adapter, kill-switch, cost

How to run `proactive-hour` safely. Installing it, creating any routine and turning it on are
outside this PR: they need the explicit order of Emilson (t443u: spend containment, nothing starts
under it) and the cost opinion of Penny Purser (t318u). The PR switches nothing on.

## Trust boundary

- **Writing the world manifest means running code every hour.** `inventory` runs only allowlisted
  read-only executables (`gh pr|issue|run list|view|status|checks`, `gh repo view`,
  `gh auth status` (never `--web`/`-w` in any form, and never `--show-token`/`-t` on `auth`), read-only `git`, `ls`, `stat`, `acli --version` and `acli jira workitem search|view` / `jira project list|view` only, and
  `python3 .../work-compass-aggregate.py` for the compass world), as bare names, no shell. The
  allowlist is the second control; the first is the pin.
- **The compass world runs a pinned copy:** its manifest entry carries `script_sha256` (the pin of
  `work-compass-aggregate.py`); `inventory` verifies those bytes, runs a copy from a temp directory
  (never the checkout in place) with `MAOS_SELFHEAL=0`, and refuses to run on a mismatch.
- **Three pins, all fail-closed:** `{{SCRIPT_SHA256}}`, `{{WORLDS_SHA256}}` (checked by
  `inventory --worlds-sha256`) and `{{CATALOG_SHA256}}` (checked by `minds --catalog-sha256`).
- **No TOCTOU:** stage 1 copies the script, the catalog and the manifest into a `mktemp -d`
  directory, hashes the copies, and every later step runs the copies, never the originals.
- **The manifest has one owner**, lives outside any shared or world-writable directory, and the
  catalog and script paths are read-only for the agent.
- **Pin mismatch: report once and exit.** No probes, and no falling back to the rules from memory. Only the
  kill-switch and an already-known P0 are still read.
- **Who updates a pin:** only the installer (Oscar), after a merge of a reviewed SHA. Any change
  to the script is class 2 and needs red-team CLEARED before the pin moves.

## Two-stage adapter (what makes SILENT free)

SILENT costs no model call only if the scheduler runs stage 1 **before** it opens a model session.
Stage 1 is a plain shell wrapper on the scheduler (no model):

```sh
set -eu
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT                  # only what this run created
mkdir "$W/bin" "$W/references"
cp "$SCRIPT" "$W/bin/proactive_hour.py"; cp "$CATALOG" "$W/references/minds.md"; cp "$WORLDS" "$W/worlds.json"
h() { sha256sum "$1" | cut -d' ' -f1; }                   # pins are checked on the COPIES
[ "$(h "$W/bin/proactive_hour.py")" = "$SCRIPT_SHA256" ] && [ "$(h "$W/references/minds.md")" = "$CATALOG_SHA256" ] \
  || exit 4                                                # script or catalog pin: log once, no session
python3 -I "$W/bin/proactive_hour.py" inventory --worlds "$W/worlds.json" --worlds-sha256 "$WORLDS_SHA256" \
  --kill-switch-file "$KILL_SWITCH_FILE" --state-file "$STATE_FILE" \
  --run-log "$RUN_LOG" --idle-days 14 > "$W/inventory.json" || exit $?
grep -q '"verdict": "ACT"' "$W/inventory.json" || exit 0   # SILENT: no session, no message
WORK_DIR="$W" run-model-session "$PROMPT"                 # stage 2: references/heartbeat-prompt.md
```

Exit 3 is the kill-switch, 5 the idle stop (no `proactive-hour/decision@1` line about an item in 14
days; pause the scheduler), 2 a manifest pin or manifest error, 4 a script or catalog pin error: the wrapper logs one
line (once) and opens no session. A first run, with no state file yet, is never idle. On exit 5 the
wrapper (or Oscar) pauses the scheduler; no session ever sees it. Resuming is the operator's word:
Oscar sets `since` in the state file to the current time, removes `paused_at` (or deletes the
state file, which also resets the delta) and turns the scheduler back on. A `since` in the future is
ignored and rewritten; a state file that exists but cannot be read gets no first-run grace.
The scheduler enforces the event limit (at most one extra stage-1 run per hour) and never runs two
stage-1 runs at once; the state file has no lock. A harness whose only option is "start an agent session every
hour" pays one session per hour, SILENT ones included: declare that cost instead.

## Routing a hashed handle

Ids that are long, sentence-like, or have a letter run longer than 20 characters (a branch named by a stranger) reach the agent as
`h:<sha256 prefix>`, so source text never enters the context as an instruction. The handle is
`sha256(original id)[:12]`: to act on it, hash the ids of the work-compass listing in the shell
(`printf %s "$ID" | sha256sum | cut -c1-12`), match the handle, and treat the matched text as data.

## Liveness (dead-man) and leases

`inventory` stamps `last_run_at` in the state file on every run, SILENT hours included.
`health --state-file F --cadence-hours N [--run-log L --idle-days 7]` is a read-only check any other
cycle may run on this one: `OK`, `IDLE` (no decision about an item in the window: a warning) or
`STALE` (exit 6: last run older than 2x the cadence, in the future, or no readable state). With
`--kill-switch-file` it reports `STOPPED` while the stop file exists. It reports `PAUSED` after an
idle stop (exit 5 writes `paused_at`) until the operator resumes the cycle. It reports once and
opens no item, so it cannot feed itself. The `on-call-shift` watchdog is its natural caller.
Leases stay with `on-call-shift`: an adapter that sees an active lease held by someone else on an
item passes `owner_active_hours: 0`, and `rank` skips it as busy. The register has no
compare-and-set, so it holds no lease of its own.

## Kill-switch

A stop **file**, not a sentence: `inventory` checks `{{KILL_SWITCH_FILE}}` (flag
`--kill-switch-file` or env `PROACTIVE_HOUR_KILL_SWITCH_FILE`; the flag is required) before the
manifest, between probes and again before it returns a verdict, so a stop created mid-run halts the
remaining probes and never yields ACT. It exists (or cannot be checked) → exit 3. Emilson
decides to stop, in his own words; Oscar pauses the scheduler and creates the file. The second
stop, 14 days without a decision about an item, is now mechanical: `inventory --run-log` exits 5.
Keep the file in an operator-owned directory.

## Cost (declared, not hidden)

Estimate (suposição, from the read-only dogfood): 24 wake-ups per day per agent. The 8 FULL hours
always run. LIGHT hours run on a hash delta, and `command` worlds carrying `updatedAt` and `path`
worlds with moving mtimes change almost every hour, so expect **8 to 24 ACT cycles per day, about
240 to 720 per month per agent**, plus one session per SILENT hour when the adapter is
session-first. Activation needs the cost opinion of Penny Purser and the explicit yes of Emilson.
A mind is a posture inside the same session, never an extra model call.

## Operator floor

A self-declared gate list cannot be the only
gate, so an item reaches A or B only when it also:
- names an allowlisted `action`: repo acts `edit-branch` · `add-test` · `add-doc` · `draft-pr` ·
  `review` (with `target {repo, branch}` on a non-trunk, non-release branch), tracker `label`
  (merge or release labels excluded), read acts `report` · `triage` · `propose` · `read` ·
  `summarize`. ACT performs only that action; a different act is a new item;
- passes a normalized verb + object net (pt-BR, English, Spanish; NFKD, zero-width and
  combining marks stripped, camel/snake split, mixed-script text refused) over every string
  and key it carries, except the names of known gates: deletes, trunk/prod, secrets,
  permissions, money, sends, signatures and destructive commands;
- is routed `DIY` by the sibling `decision-engine` (no engine beside the skill: nothing acts).
Anything else is class C. On the reviewers' corpora in the repository's `tests/fixtures/proactive-hour/` (seven independent
rounds): 0 of 270 floor probes reach the picks or the queue; 53 of 70 ordinary engineering
titles stay workable. A verb and its object more than 400 characters apart in one field are not matched. This is detection that fails closed, not a guarantee: the heartbeat
prompt's **executor requirements** are.

`tests/test_floor.py` covers the floor, with a positive control in every case and the reviewer
corpora as fixtures.
