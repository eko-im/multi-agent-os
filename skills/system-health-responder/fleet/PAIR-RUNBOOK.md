# Emilson pair runbook: if -01 is down, work on -02 (and back)

Hosts: `vek-ai-aws-emilson-01` (i-083f95c7526eb6a3f, ec2-user, Amazon Linux) and
`vek-ai-aws-emilson-02` (i-0528ff620cac25e9c, ubuntu, Ubuntu). Same size, same setup.
pair-sync (`pair-sync.sh`) copies skills, agents, steering and MCP settings both ways every 30 min.
It does NOT move chats, memory, workspace or crons. Open chats stay on the host that made them.

## 1. Is -01 really down? (from the hub, vek-mac-003)

```sh
curl -s -m 10 https://vek-ai-aws-emilson-01.tail4cb1f.ts.net/api/health   # {"ok": true} = up
curl -s -m 10 https://vek-ai-aws-emilson-02.tail4cb1f.ts.net/api/health
```

## 2. Work on -02

1. Open `https://vek-ai-aws-emilson-02.tail4cb1f.ts.net/` in the browser (or Remote Crew `vek-ai-aws-emilson-02` in the hub dashboard).
2. Check login on -02: `kiro-cli whoami` must say `Logged in`. If not, see section 4.
3. Crons: -02 has none live on purpose. If a cron must run while -01 is down, add it on -02 from the reference copy
   `~/.kiro/pair-mirror/from-01/crons.json` (`kirocrew cron add ...`), and write its id down.
4. If -01 is only sick (still up), stop its crons first so nothing runs twice: `kirocrew cron list`, then pause them in its dashboard.

Nothing else to flip: sync is two-way, newest file wins, so new skills made on -02 reach -01 when it comes back.

## 3. Back to -01

1. `/api/health` on -01 is ok, and `kiro-cli whoami` on -01 says `Logged in`.
2. Remove the crons you added on -02 (`kirocrew cron remove <id>`), turn -01's crons back on.
3. Wait for one pair-sync run (or run `sudo systemctl start pair-sync` on -01) and read
   `journalctl -u pair-sync -n 30`: it must end `ok both legs`.

## 4. Shared kiro-cli login (risk)

-02's kiro-cli login is a copy of -01's IAM Identity Center login. If IdC rotates the refresh token,
one host can be logged out. pair-sync then fails and you get one alert e-mail (`ext:pair-sync`).
Nobody is logged out on purpose. Recovery, one line, on the logged-out host (Emilson opens the link):

```sh
kiro-cli login --use-device-flow
```

## 5. Alerts

A failed run e-mails `[res-guard] ... pair-sync falhou em <host>: <reason>` (6 h debounce), via res-guard on -01
and the relay on the hub. Log: `journalctl -u pair-sync`, `~/.kiro/pair-sync/log/` on -01.
Overwritten files are in `~/.kiro/pair-sync/backup/<ts>/` on the side that lost them (last 10 runs).
