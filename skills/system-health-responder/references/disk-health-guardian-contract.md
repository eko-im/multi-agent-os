# disk-health-guardian v2: contract, safety invariants, install

`collectors/disk-health-guardian.sh` (`2.0.0`) is the machine-local disk monitor for the macOS Data
volume, versioned here as the SSOT. It replaces the v1 script at the same path and keeps the same
launchd invocation (`/bin/bash <path>`). It is **monitor-only**: it measures, forecasts, ranks and
notifies. It never deletes outside its state dir, never signals another process (only its own probe's process group), uses no network and no sudo.

## Invocation

| Flag | Effect |
|---|---|
| (none) | one tick: sample, forecast, census every `CENSUS_EVERY` ticks, contract, log, notify/seed when due |
| `--dry-run` | same tick without notification, seed write/move or `SUGGESTIONS.md` |
| `--census` | force the census on this tick |
| `--print` | print the contract to stdout after the tick |
| `--escalate-now` | force the notification and a (deduped) seed on this tick, which this tick does not clear even when healthy; ignored under `--dry-run` |
| `--self-test` | tools present, config valid, fail-closed cores, state dir safe; JSON on stdout, exit 0 pass / 1 fail |
| `--version` | print the version |
| `--core <name> ARGS` | run one decision core (tests): `df-parse forecast alert notify classify bounded measure` (`measure` checks the state dir first, as a tick does) |

Unknown options exit 2 with a JSON-RPC error on stderr. The run lock is `.guardian.flock`,
held by `lockf(1)`: the script re-executes itself under `/usr/bin/lockf -s -k -t 0`, and the worker refuses
to run when its parent is not `lockf`. A run that finds the lock held logs `SKIP` and exits 0. The kernel
releases it when `lockf` exits, so no stale lock exists to steal, and no probe holds the lock descriptor.
`DHG_STATE_DIR` must be absolute, without `.` or `..` components or control characters such as a newline (exit 2 otherwise); repeated and
trailing slashes are collapsed. A run refuses (exit 1, JSON-RPC error) when the state dir is a symlink, is not owned by the user, is group-
or other-writable (by mode bits, or by an ACL entry that lets another user or group write, add or delete entries; an entry for the owner is allowed), or one of its fixed state names is not a single-link regular file or (except
`guardian.log`) is larger than 16 MiB. A seed-named entry that is not a single-link regular file is
never written, appended to or moved; it is skipped, not refused. Whole-file writes go through a fresh
`mktemp` file and an atomic `mv -fh`; appends (log, seeds) reach only single-link regular files. Small
counters and `alert-state` are read with `head -c`; the log size comes from `stat` and its trim
reads at most `LOG_MAX_BYTES` from the end with `tail -c` (dropping the first, possibly cut, line). Threat boundary: only the same user can create entries in the state dir.
Every probe that reads the system or walks the filesystem (`df`, `diskutil`, `plutil`, `sysctl`, `tmutil`,
`ps`, `lsof`, `lsappinfo`, `mdfind`, `osascript`, `find`, `shasum`) runs in its own process group under a
supervisor, which signals only that group (never a bare pid) while its leader is unreaped. The group ends
when the probe exits, at the deadline, on TERM/INT/HUP, or when the supervisor sees the guardian gone (its
parent changed or the guardian pid no longer exists, checked every 0.2 s); a backup alarm ends it 2 s after
the deadline even when the guardian and the supervisor were killed. Short local helpers whose input is
bounded (`stat` or `getconf` on one path, `jq` on the guardian's own contract, `awk`/`sed`/`sort`/`tr` on
in-memory text, `mktemp`/`mv`/`rm` on state files) run without a supervisor: if the guardian is killed
while one runs, that helper finishes its bounded input on its own. The one-time v1 `free-samples`
migration reads that file only when it is a single-link regular file of at most 1 MiB. Files a tick
generates are capped too: the `lsof` snapshot is cut at 16 MiB as it is written, and `jq` reads
`census.tsv` and `offenders.tsv` only up to 16 MiB each (above that the contract shows them empty and
the log records `CENSUS-OVERSIZE`). A new `disk-health.json` over 16 MiB (JSON escaping can grow it)
is not installed: the previous contract stays and the log records `CONTRACT-OVERSIZE`, so later `jq`
reads of the contract stay bounded. A census tick takes at most 2000 expanded paths and at most 500 matches per offender pattern (the
contract sets `census.truncated_at_max_entries` when either cap is hit), so its row and order temp
files, the `awk` merge and the offender `find` argument list stay bounded. A census that fails (a temp file, the offenders table, the order file or the merge cannot be written in full, or a
new table would pass 16 MiB) logs `CENSUS-FAILED` and keeps the previous `census.tsv` and `offenders.tsv`; the tick still records its sample, contract and alert. Census globs
(`$HOME/.cache/*` and the configured patterns) expand inside the guardian's own shell: they read
directories, one level per wildcard component, and start no process, so they are outside this
process-lifetime guarantee. A descendant that leaves a probe's process group on purpose (`setsid`,
`setpgid`) is outside it too; none of the probes does that. On a full disk (writes fail with ENOSPC or EFBIG) the tick still exits 0 and notifies; it
writes no seed rather than an empty one (`AGENT-SEED-FAILED`), and `alert-state` may not be saved, so the next
tick can notify again. A killed guardian that its parent never
reaps stays a zombie and still looks alive to the supervisor; its probes then end at the deadline,
or at the backup alarm 2 s later. launchd reaps the guardian, so in production this does not occur.
The deadline lives in the reaper that `bounded` starts beside each probe: if something outside the
guardian sends SIGKILL to that reaper (or to the guardian and its reaper together), the probe is no
longer bounded and runs until it ends on its own. The probes only read, so the cost is CPU and I/O.

## State (`DHG_STATE_DIR`, default `~/.local/state/disk-health-guardian`)

| File | Content |
|---|---|
| `guardian.log` | human log with **exactly one `free=<N>G` line per measured tick** (`HEARTBEAT` or `MONITOR`), parsed by `compute_burndown()` in `collectors/system-health-guardian.sh`; trimmed to 2000 lines past `LOG_MAX_BYTES` |
| `disk-health.json` | the contract below, written tmp+mv |
| `samples.v2` | `epoch avail_kb swap_used_mb`, last 144 samples; seeded once from v1 `free-samples` |
| `census.tsv`, `offenders.tsv` | census rows (round-robin; unmeasured rows keep their last values) |
| `alert-state` | `level last_notify_epoch last_notify_gb last_notify_level` |
| `NEEDS-AGENT-<YYYYMMDDTHHMMSS>.md`, `consumed/` | diagnostic seeds (non-dry-run only); only regular files with that exact name pattern are treated as seeds |
| `.guardian.flock` | run lock held by `lockf(1)` around the worker; released by the kernel when `lockf` exits |

v1 files (`census.txt`, `hotdirs`, `last-escalate`, `free-samples`) are no longer written and stay in
place; v2 reads only `free-samples`, once, to seed `samples.v2` (see below).

## Contract `disk-health.json` (`schema: "disk-health-guardian.v2"`)

Top level: `schema`, `guardian_version`, `script_sha256`, `generated`, `epoch`, `dry_run`, `config`,
`config_errors[]`, `disk`, `memory`, `forecast`, `burn_rate`, `alert`, `census`, `offenders[]`,
`recommendations[]`, `seeds_unconsumed`, `invariants`. Paths under `$HOME` are printed as `~/...`.

- `disk`: `df_ok`; `avail_kb`, `avail_gb`, `cap_pct`, `total_kb`, `used_kb` (null when `df_ok` is false);
  `apfs_container_free_bytes`, `apfs_container_size_bytes` (`diskutil info -plist`);
  `important_usage_available_bytes` (Foundation); `purgeable_est_bytes` (important minus available,
  since `diskutil` exposes no purgeable key on current macOS); `local_snapshots` (`tmutil`).
- `memory`: `swap_total_mb`, `swap_used_mb` (`sysctl vm.swapusage`), `pressure`
  (`kern.memorystatus_vm_pressure_level`: normal | warn | critical | unknown).
- `forecast`: `method` (`ols-post-reclaim`), `window`, `samples`, `state`
  (`draining` | `stable` | `inconclusive`), `reason` when inconclusive (`no-samples`,
  `insufficient-samples`, `post-reclaim-tail-short`, `degenerate-time`, `low-fit`, `forecast-failed`),
  `confidence` (R² × min(1, samples / (2 × `FORECAST_MIN_SAMPLES`)); for `stable` only the sample factor, since a flat series has R² = 0), `slope_gb_per_h`, `r2`, `rmse_gb`,
  `swap_slope_mb_per_h`, `eta_h` {`early`, `low`, `crit`, `zero`} or null, `swap_share_pct`.
  The tail starts after the last reclaim up-jump (> `RECLAIM_JUMP_GB`) or sampling gap (> 1 h),
  the same reclaim filter as `compute_burndown()`.
- `burn_rate`: v1's one-interval rule (`active`, `drop_gb`, `interval_s`, `ttz_min`); it needs at least 120 s between the two samples, as does a census entry's `growth_*`.
- `alert`: `level` (`healthy` | `early` | `low` | `crit` | `unknown`), `previous_level`,
  `predicted_breach`, `notification` (decision of the notify core).
- `census`: `ran`, `measured_this_tick`, `entries_total`, `duration_s`, `anomaly_mb_per_h`, and
  `entries[]` with `path`, `class`, `hint`, `allocated_kb` (st_blocks per name: APFS clones and hard links count once per name, so it is an upper bound; it counts in each
  path), `files`, `newest_file_mtime_epoch`, `dir_mtime_epoch`, `measured_at_epoch`, `partial`
  (timed out, or `find` stopped or reported an error such as an unreadable dir: size is a lower bound; errors that only name files which vanished during the walk do not count), `holders_count`, `holders[]` (`pid:ucomm`, ucomm = the kernel's executable
  name, never a title the process rewrote), `lsof_open`, `app_state`, `growth_kb`, `growth_mb_per_h`, `anomaly`.
- `offenders[]`: `name`, `matches`, `allocated_kb`, `live_producers`, `note`, `partial` (the size is a lower bound: the walk timed out, `find` reported any error, including files that vanished, or no census budget was left), `dir` (the fixed directory above the pattern's wildcards, as `~/...`).
- `recommendations[]` (at most 10, ranked by reclaimable bytes × class weight × anomaly; a producer pattern counts as anomalous while a producer is live): `rank`,
  `path`, `class`, `reclaimable_kb_upper_bound`, `partial`, `anomaly`, `action`, `who_decides`, `why`. A producer pattern (`pattern:*`) whose fixed directory is at, under or above a protected path is not recommended. When the protected list exceeds 4096 paths, `census.protected_list_truncated` is true and no recommendation is made (`PROTECTED-OVERSIZE` in the log).

## Safety classes (precedence top-down; anything unproven falls to `operator-decision`)

| Class | When | Who decides |
|---|---|---|
| `protected` | sensitive app names (1password, openclaw, omniroute, keychain, gnupg, op-service) anywhere in the entry's own path under `$HOME` (so `1Password/Cache` counts; names inside an entry are not searched), or spec `protected` (`~/.omp/wt`). Directories with those names directly under `~`, `~/.config`, `~/.cache`, `~/Library`, `~/Library/Application Support`, `~/Library/Group Containers`, `~/Library/Containers` and `~/Library/Caches` count as protected paths too. Applied by path under the current config when the contract is built, case-insensitively, so a new `protected` line applies at once: an entry at or under a protected path is `protected` (`path protected|$HOME`, or a path above `$HOME`, protects everything under it), an entry that contains one becomes `operator-decision` (`contains_protected: true`); paths are normalized (repeated `/`, `/./` and a trailing `/` dropped; `.` and `..` from a `.*` glob skipped), and a path listed twice is one entry with its most restrictive class (byte compare: Unicode normalization forms are not unified); config `path` lines expand before the defaults. The census holds at most 2000 entries: a glob that fills it leaves later lines out of the census (`truncated_at_max_entries`), but they still count as protected | nobody automatically; listed for visibility, never recommended |
| `operator-decision` | an unknown spec class or a failed bundle-ID lookup (both outrank a live holder); holders or running apps not proven absent (`ps`, `lsof` or `lsappinfo` failed, timed out, or `lsof` reached the 16 MiB cap; `lsof` runs with `LC_ALL=en_US.UTF-8` so non-ASCII paths are not escaped) and no holder proven, spec `operator-decision` (`~/.codex/.tmp`, `$TMPDIR`, OrbStack image), model data and agent state by any path component (`lm-studio whisper qmd huggingface codex-runtimes claude*`, `.claude`, `.codex`) | operator |
| `gated-live-holder` | a live holder: `ps` args naming the path or something under it, where the path ends at any character that cannot continue a file name (`/`, space, quote, `:`, `,`, `;`, `=`; so `docker -v ~/.cache/pip:/x` counts and `~/.cache/uv-extra` does not count for `~/.cache/uv`), uv/uvx and npx/npm by pattern, an open file under it (`lsof`), or a running app with that bundle ID (`lsappinfo`) | operator, after the holders exit |
| `regenerable` | spec `regenerable` or `auto` with no holder and a known app state | operator; an agent may propose and run it after explicit confirmation |

App liveness uses the bundle ID only (`lsappinfo` for running apps, `mdfind kMDItemCFBundleIdentifier`
for installed ones), never a process-name grep. For `~/.cache/uv` the recommendation is to wait until no
uv/uvx process is alive and run `uv cache prune` under a timeout, never `--force`. Known producer
patterns (`offenders[]`): the Codex marketplace `.staging/marketplace-*` clone loop and
`marketplace-backup-*` dirs; `~/.codex` itself stays `operator-decision`.

## Alerting

- Levels: `crit` < `CRIT_FREE_GB` ≤ `low` < `LOW_FREE_GB` ≤ `early` < `EARLY_FREE_GB` ≤ `healthy`.
  Escalation is immediate; leaving a level needs `avail ≥ threshold + HYSTERESIS_GB`. A failed or
  unparsable `df` yields `unknown`, never `healthy`, and records no sample; `alert-state` keeps the last known level, so the hysteresis still applies on the next tick.
- A predicted breach (`draining`, `eta_h.low ≤ PRED_ALERT_H`, confidence ≥ `PRED_MIN_CONF_PCT`) or the v1
  burn rule (time-to-zero < `BURN_TTZ_MIN`) lifts `healthy` to `early`.
- Notifications fire for `low`, `crit`, `unknown` and predicted breaches, once per episode; re-notify on
  escalation, after `NOTIFY_REPEAT_S`, when `crit` worsens by ≥ 2 GiB, or every 30 min near zero.
- Seeds: written on `crit`, or on `low` with a predicted breach, when a notification fires, and otherwise only when no seed was created (by the time in its name) in the last `SEED_TTL_H`, open or in `consumed/`; a seed younger than `SEED_TTL_H` is
  updated instead of duplicated; older seeds move to `consumed/` marked `EXPIRED`; two healthy runs move
  the rest to `consumed/` marked `CAPACITY-CONDITION-CLEARED`.

## Configuration

Defaults < `guardian.conf` (`DHG_CONFIG`, default `~/.config/disk-health-guardian/guardian.conf`, parsed
as `KEY=N`, never sourced) < `DHG_<KEY>` env. Extra lines: `path CLASS|GLOB|HINT`,
`offender NAME|GLOB|ARGS_ERE|NOTE`, `exclude GLOB`; a `path`, `offender` or `exclude` glob must be absolute (a relative one, such as `~/...`, is listed as `relative-glob:*` and ignored; a trailing slash is dropped). CRLF line ends are accepted; an unreadable config is listed as `config-unreadable` and the defaults apply. Every key must be a plain integer; `LOG_MAX_BYTES` must be at least 65536; the order
`CRIT < LOW < EARLY` and `PATH_TIMEOUT ≤ CENSUS_BUDGET ≤ 60` are enforced. Invalid values are listed in
`config_errors` and fall back to defaults.

## Safety invariants and deletion surface

| | v1 (`61b2e6d2…`, machine-local) | v2 |
|---|---|---|
| Deletes outside the state dir | none | none |
| Inside the state dir | removes its census tmp/lock, trims its log, moves seeds to `consumed/` (non-dry-run) | removes its own tmp files, trims its log and samples, moves seeds to `consumed/` on clear or TTL expiry (non-dry-run) |
| Background process | detached `du -d1 $HOME` census (up to 30 min) | none; census is in-line, nice'd/background QoS, ≤ `CENSUS_BUDGET_S` (every probe, `ps`, `lsappinfo`, `lsof` and `mdfind` included, gets at most the budget left, at least 1 s; one probe already running may finish its own deadline) |
| Signals, network, sudo | none | none, except that its supervisor signals its own probe's process group (exit, deadline, TERM/INT/HUP, guardian gone) |
| argv in output | none | none: holders are `pid:ucomm` (`ps -o ucomm`; `comm` can show a rewritten title); argv is read in memory only to match paths |

v2 adds no deletion path, so the deletion surface is narrowed (no detached scan), not widened.

## Install (operator) and rollback

```bash
G=~/.local/bin/disk-health-guardian.sh; B="$G.bak-v1-$(date +%Y%m%dT%H%M%S)"
shasum -a 256 "$G"                       # expect 61b2e6d2… (v1); stop if it differs
cp -p "$G" "$B"
# copy to a temp name in the same dir, then rename: launchd may be running $G, and bash reads a script as it goes
cp skills/system-health-responder/collectors/disk-health-guardian.sh "$G.new" && chmod 755 "$G.new" && mv -f "$G.new" "$G"
/bin/bash "$G" --self-test               # must print "self_test":"pass"
/bin/bash "$G" --dry-run --census --print | jq '.alert, .forecast.state, .census.measured_this_tick'
# wait for the next launchd tick (:00/:10/…), then:
tail -n 3 ~/.local/state/disk-health-guardian/guardian.log
# rollback:
cp -p "$B" "$G.new" && mv -f "$G.new" "$G"; shasum -a 256 "$G"      # back to 61b2e6d2…
```

The plist does not change. The first run seeds `samples.v2` from v1 `free-samples`; the forecast stays
`inconclusive` until `FORECAST_MIN_SAMPLES` post-reclaim samples exist.
