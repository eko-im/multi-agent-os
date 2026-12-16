# res-guard: per-machine resource guardian (fleet)

One bash script per machine. Every 15 min it measures CPU load, memory,
swap, disk and inodes, runs a **closed allowlist** of non-destructive
housekeeping, logs before/after, and writes debounced alerts. A relay on the
admin hub collects new alerts and e-mails one digest to the operator.

It complements the Mac-only pieces of this skill: `collectors/system-health-guardian.sh`
(read-only contract) and `~/.local/bin/disk-guard` (Mac housekeeping, reused as-is
on macOS). On Linux there was nothing before this.

## Files

| file | where it goes | job |
|---|---|---|
| `res-guard` | Linux `/usr/local/bin/`, macOS `~/.local/bin/` | measure, clean (allowlist), alert |
| `res-guard.service` + `.timer` | `/etc/systemd/system/` | every 15 min, nice 19, idle IO, CPUQuota 20%, MemoryMax 256M |
| `com.eko.res-guard.plist` | `~/Library/LaunchAgents/` | every 15 min on macOS |
| `res-guard-relay` + `com.eko.res-guard-relay.plist` | hub only | every 30 min: collect alerts (local, ssh, SSM) and e-mail a digest |
| `deploy-ssm.sh` | operator machine | install / upgrade / uninstall on EC2 through SSM |
| `test-res-guard.sh` | anywhere | dry-run smoke, alert path, debounce, `--alerts-since` |
| `test-res-guard-relay.sh` | anywhere | offline relay tests: no injection, no path escape, no cursor takeover (fakes aws/ssh/gam) |
| `pair-sync.sh` + `.service` + `.timer` + `pair-sync-alert.service` | emilson-01 `/usr/local/lib/pair-sync/`, `/etc/systemd/system/` | every 30 min: two-way, newest-wins, backed-up sync of the emilson pair; failure -> `res-guard --raise`. The unit pins `SELinuxContext=unconfined_service_t`: without it rsync runs as `rsync_t` and floods the journal with AVC denials |
| `PAIR-RUNBOOK.md` | read it | work on -02 when -01 is down, and back; shared kiro-cli login recovery |

## Allowlist (Linux) - nothing else is ever touched

| id | action | when |
|---|---|---|
| L1 | `journalctl --vacuum-size=300M` | journal > 500 MB |
| L2 | `apt-get clean` / `dnf clean packages` | disk >= 85% or < 15 GiB free |
| L3 | `docker builder prune -f --filter until=72h`, `docker image prune -f` (dangling only) | same |
| L4 | top-level `/tmp`, `/var/tmp` entries whose whole tree is > 7 days old, no `.git`/socket/lock/pid, not open (`lsof`, fails closed), protected name prefixes skipped | same |
| L5 | per `/home` user: `uv cache prune` (skipped while its lock is held), `npm cache verify`, `pip cache purge` | same |

macOS: cleanup is delegated to `~/.local/bin/disk-guard --apply` (own allowlist, own trigger).

## Denylist (no code path exists)

kill / renice of any process (agents, kirocrew, kiro-cli included), `rm` outside L4,
docker volume / container / `system prune -a`, reboot / shutdown, package install or
removal, any config or security change.

## Thresholds (override with `KEY=number` lines in `<state>/env`)

| key | default | effect |
|---|---|---|
| `DISK_CLEAN_PCT` / `DISK_CLEAN_FREE_GB` | 85 / 15 | start L2-L5 |
| `DISK_WARN_PCT` / `DISK_CRIT_PCT` | 90 / 95 | alert, only when free < `DISK_FREE_OK_GB` (30) |
| `DISK_FREE_CRIT_GB` | 5 | crit regardless of % |
| `INODE_WARN_PCT` | 90 | alert |
| `MEM_AVAIL_WARN_PCT` | 10 | alert |
| `SWAP_WARN_PCT` | 80 | alert (Linux: % of swap; macOS: swap used as % of RAM) |
| `LOAD_PER_CPU_WARN` / `LOAD_STREAK` | 2.0 / 2 | alert after 2 consecutive high samples |
| OOM kill in last 20 min | - | crit (Linux) |
| `DEBOUNCE_MIN` | 360 | same alert key at most once per 6 h |

## State and logs

Linux `/var/lib/res-guard`, macOS `~/.local/state/res-guard`: `log.jsonl`
(measure / plan / done / error / skip / alert, sizes before and after) and
`alerts.jsonl`. Each capped at 5 MB with one rotated generation. Process names
only (`comm`), never argv, so no secret can reach a log.

## Alert channel

The relay e-mails the operator with `gam sendemail` from the hub. Guardians
hold no credential at all; the recipient is read at run time from the hub's
local, unversioned identities file. `--dry-run` prints the digest and does not
advance cursors; synthetic `test` alerts are never e-mailed.

### Trust model of the relay

Everything a fleet host prints is untrusted: its alert lines and its own host
name. The relay parses alert lines as JSON, accepts only `YYYY-MM-DDTHH:MM:SSZ`
timestamps and host names matching `^[a-z0-9][a-z0-9._-]{0,62}$` (lower-cased,
no `..`), and never splices either into a shell command or a path: the cursor
table goes to the fleet base64-encoded and each host re-checks the cursor shape.
An EC2 host may only report under its `Name` tag (set by AWS admins, not by the
instance); an untagged instance is bound to its first name in `owners`
(trust on first use) and may not take a name that is tagged, reserved (the hub,
`SSH_HOSTS`), owned by another instance, or that already has an owner-less
cursor. A rejected line appears once in the digest (`[relay] rejeitado: ...`,
deduplicated over the last 500) and its cursor does not move. After replacing an
untagged instance that keeps its old name, remove its line from `owners`.
Each ssh call is bounded to 60 s.

## Agentic bus events (optional)

When the host has the `bus` CLI (eko-engram `pages/agentic-bus.md`), real runs
also post to the bus; with no `bus`, or with `BUS_OFF=1`, nothing changes.

- `res-guard`: a `crit` alert -> `bus blocked <key-prefix>`, a `warn` alert ->
  `bus say <key-prefix>`, as agent `svc-res-guard-<host>`. Same debounce as the
  e-mail. Only `--apply` and `--raise` post; dry-runs and tests never do.
  Run as root, it posts as the first of `$BUS_USER`, `ec2-user`, `ubuntu` that
  has `~/.local/bin/bus`, with that user's own git access (res-guard itself
  still holds no credential).
- `pair-sync.sh`: failures already reach the bus through `res-guard --raise
  pair-sync crit`; the driver posts `bus done pair-sync` once, on the first
  good run after a failure, as `svc-pair-sync-<host>`.

## Install / undo

```sh
./deploy-ssm.sh <instance-id>...            # install or upgrade (idempotent), runs 1 cycle
./deploy-ssm.sh --uninstall <instance-id>... # undo; state dir is kept
# macOS
cp res-guard ~/.local/bin/ && cp com.eko.res-guard.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.eko.res-guard.plist
# macOS undo
launchctl bootout gui/$(id -u)/com.eko.res-guard; rm ~/Library/LaunchAgents/com.eko.res-guard.plist ~/.local/bin/res-guard
```
