#!/usr/bin/env bash
# pair-sync: keep the non-secret Kiro Crew setup of two mirrored hosts (emilson-01 / -02) equal, BOTH ways.
#
# usage: pair-sync.sh [--dry-run]   run on the driver host (-01, systemd timer)
#        pair-sync.sh --raise-alert run as root by pair-sync-alert.service (OnFailure=)
#        pair-sync.sh --peer        internal: runs on the peer, started by the driver over SSM
#
# Rule (no clobber):
#   - one run = both legs, under one lock (flock on the driver, and on the peer). Never two runs at once.
#   - each side snapshots its own trees BEFORE anything is applied, then each side applies the other's
#     snapshot with rsync --update: for every file the side with the NEWEST mtime wins. Equal mtime = no copy.
#   - every overwritten file is first saved to ~/.kiro/pair-sync/backup/<ts>/ on the side that lost it (last 10 kept).
#   - nothing is ever deleted on live trees. Home paths are rewritten (/home/ec2-user <-> /home/ubuntu), mtime kept.
# Synced live : ~/.kiro/agents (not kirocrew*.json), ~/.kiro/skills, ~/.kiro/steering, ~/.kiro/crew/skills (user only),
#               ~/.agents/skills, ~/.kiro/settings/{mcp.json,cli.json}
# Reference   : crew/config.json, crew/crons.json, crew/crons/, tool versions -> ~/.kiro/pair-mirror/from-<peer>/
#               (live copy would run crons twice; promotion runbook: PAIR-RUNBOOK.md)
# Never       : kiro-cli auth, config.local.json, tokens, sessions, memory.
# Transport   : SSM send-command driver -> peer (ssh is blocked), plus a short-lived tailnet-only HTTP server on the
#               driver (random port, 128-bit token path, GET bundle A + this script, PUT bundle B, killed on exit).
# AWS creds   : the instance role (unit sets AWS_CONFIG_FILE=/dev/null). Its inline policy pair-sync-01-to-02 allows only
#               ssm:SendCommand on the peer + AWS-RunShellScript and ssm:GetCommandInvocation, only from the driver.
# Failure     : exit != 0 -> OnFailure= -> res-guard --raise pair-sync crit (6 h debounce) -> hub relay e-mail.
#               A kiro-cli logout on either host is a failure too (shared IdC login, see PAIR-RUNBOOK.md).
set -euo pipefail
HOME=${HOME:-/root}
REG=${REG:-us-east-1}; PEER_IID=${PEER_IID:-i-0528ff620cac25e9c}; PEER_USER=${PEER_USER:-ubuntu}
STATE=$HOME/.kiro/pair-sync

# ---------- --raise-alert (root, from pair-sync-alert.service) ----------
if [ "${1:-}" = --raise-alert ]; then
  U=${DRIVER_USER:-ec2-user}
  r=$(head -c 160 "/home/$U/.kiro/pair-sync/last-fail" 2>/dev/null | tr -cd '[:alnum:] ._:=/-' || true)
  for _ in 1 2 3 4 5; do   # res-guard exits 3 while its own run holds the lock
    /usr/local/bin/res-guard --raise pair-sync crit "pair-sync falhou em $(hostname -s): ${r:-ver journalctl -u pair-sync}" && exit 0
    sleep 20; done
  exit 1
fi

DRY=0; [ "${1:-}" = --dry-run ] && DRY=1
RS=(rsync -a --exclude .git --exclude '*.lock' --exclude '__pycache__' --exclude '*.bak*')
log(){ echo "[$(date -u +%FT%TZ)] $*"; }

# bundle <from_home> <to_home> <out.tgz>: snapshot of this host's live + ref trees, home path rewritten
bundle() {
  local H=$1 TO=$2 OUT=$3 S; S=$(mktemp -d); mkdir -p "$S/live" "$S/ref"
  put(){ [ -e "$H/$1" ] || return 0
    if [ -d "$H/$1" ]; then mkdir -p "$S/live/$1"; "${RS[@]}" "${@:2}" "$H/$1/" "$S/live/$1/"
    else mkdir -p "$S/live/$(dirname "$1")"; "${RS[@]}" "$H/$1" "$S/live/$(dirname "$1")/"; fi; }
  put .kiro/agents --exclude 'kirocrew*.json'     # gateway regenerates kirocrew*.json each turn
  put .kiro/skills
  put .kiro/steering
  # crew/skills: skip product state (top-level dot entries) and builtin/managed skills (reseeded per host)
  { find "$H/.kiro/crew/skills" \( -name .builtin-skill-provenance -o -name .kirocrew-managed \) -printf '/%h\n' 2>/dev/null || true; } \
    | sed "s#^/$H/.kiro/crew/skills##" | sort -u > "$S/ref/builtin.ex"
  put .kiro/crew/skills --exclude '/.*' --exclude-from "$S/ref/builtin.ex"
  put .agents/skills
  put .kiro/settings/mcp.json
  put .kiro/settings/cli.json
  for f in .kiro/crew/config.json .kiro/crew/crons.json .kiro/crew/crons; do
    [ -e "$H/$f" ] && "${RS[@]}" "$H/$f" "$S/ref/"; done
  for t in node npm python3 uv gh aws kiro-cli kirocrew git jq rg rsync; do
    printf '%s=%s\n' "$t" "$( ($t --version 2>/dev/null || echo none) | head -1)"; done > "$S/ref/tools.txt"
  # keep the source mtime, or --update would resend these files every run
  local n=0
  while IFS= read -r -d '' f; do sed -i "s#$H/#$TO/#g" "$f"; o="$H/${f#"$S"/live/}"; [ -e "$o" ] && touch -r "$o" "$f"; n=$((n+1))
  done < <(grep -rlI --null "$H/" "$S/live" 2>/dev/null || true)
  log "bundle from $H: $n file(s) with home path rewritten"
  tar -C "$S" -czf "$OUT" .; rm -rf "$S"
}

# apply <bundle.tgz> <from-label>: newest wins, backup of what is overwritten, never delete
apply() {
  local B=$1 FROM=$2 T TS BK N=""; T=$(mktemp -d); [ $DRY = 1 ] && N=-n
  tar -C "$T" -xzf "$B"
  TS=$(date -u +%Y%m%dT%H%M%SZ); BK=$STATE/backup/$TS; mkdir -p "$BK"
  echo "== kept here, newer than $FROM's copy:"
  rsync -a -n --existing --ignore-times --itemize-changes "$T/live/" "$HOME/" | awk '{print $2}' | while read -r f; do
    [ -f "$HOME/$f" ] && [ "$HOME/$f" -nt "$T/live/$f" ] && echo "  $f"; done | head -20 || true
  rsync -a $N --update --backup --backup-dir="$BK" --itemize-changes "$T/live/" "$HOME/" | grep -v '^\.' > "$T/chg" || true
  echo "== changes from $FROM: $(wc -l < "$T/chg")"; head -30 "$T/chg" | sed 's/^/  /' 
  mkdir -p "$HOME/.kiro/pair-mirror/from-$FROM"
  rsync -a $N --delete "$T/ref/" "$HOME/.kiro/pair-mirror/from-$FROM/"
  ls -1dt "$STATE/backup/"* 2>/dev/null | tail -n +11 | xargs -r rm -rf
  rmdir "$BK" 2>/dev/null || echo "backup of overwritten files: $BK"
  rm -rf "$T"
}

whoami_ok() { kiro-cli whoami 2>&1 | head -1 | grep -q '^Logged in'; }

mkdir -p "$STATE/log"
# ---------- --peer: snapshot B, upload it, then apply A (order matters: B is taken before A lands) ----------
if [ "${1:-}" = --peer ]; then
  exec 9>"$STATE/lock"; flock -w 60 9 || { echo "peer lock busy"; exit 4; }
  DRY=${PS_DRY:-0}; W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
  curl -sf -m 300 "$PS_URL/a.tgz" -o "$W/a.tgz"; echo "$PS_SHA_A  $W/a.tgz" | sha256sum -c --quiet
  bundle "$HOME" "$PS_DRIVER_HOME" "$W/b.tgz"
  curl -sf -m 300 -T "$W/b.tgz" "$PS_URL/b.tgz"
  echo "SHA_B=$(sha256sum "$W/b.tgz" | cut -d' ' -f1)"; h=$(hostname -s); echo "PEER_LABEL=${h##*-}"
  apply "$W/a.tgz" "$PS_DRIVER_LABEL"
  if whoami_ok; then echo "PEER_KIRO=ok"; else echo "PEER_KIRO=logged-out"; fi
  exit 0
fi

# ---------- driver ----------
LOG=$STATE/log/$(date -u +%Y%m%dT%H%M%SZ).log
exec > >(tee -a "$LOG") 2>&1
exec 9>"$STATE/lock"; flock -n 9 || { echo "another run holds the lock"; exit 0; }
fail(){ log "FAIL: $*"; printf '%s\n' "$*" > "$STATE/last-fail"; exit 1; }
SRV=$(mktemp -d); PID=
trap '[ -n "$PID" ] && kill "$PID" 2>/dev/null; rm -rf "$SRV"' EXIT
TOK=$(openssl rand -hex 16); mkdir -p "$SRV/pub/$TOK"; echo ok > "$SRV/pub/index.html"; echo ok > "$SRV/pub/$TOK/index.html"
bundle "$HOME" "/home/$PEER_USER" "$SRV/pub/$TOK/a.tgz"
cp "$0" "$SRV/pub/$TOK/s.sh"
SHA_A=$(sha256sum "$SRV/pub/$TOK/a.tgz" | cut -d' ' -f1); SHA_S=$(sha256sum "$0" | cut -d' ' -f1)
log "bundle A $(du -h "$SRV/pub/$TOK/a.tgz" | cut -f1) sha=$SHA_A"

cat > "$SRV/srv.py" <<'PY'
import http.server, os, sys
root, tok, ip, port = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]); CAP = 300 * 1024 * 1024
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(s, *a, **k): super().__init__(*a, directory=root, **k)
    def log_message(s, *a): pass
    def do_PUT(s):  # only one upload path, size-capped
        n = int(s.headers.get("Content-Length", "0") or 0)
        if s.path != f"/{tok}/b.tgz" or not 0 < n <= CAP: s.send_error(403); return
        with open(os.path.join(root, tok, "b.tgz"), "wb") as f:
            while n > 0:
                c = s.rfile.read(min(65536, n))
                if not c: break
                f.write(c); n -= len(c)
        s.send_response(201); s.end_headers()
http.server.ThreadingHTTPServer((ip, port), H).serve_forever()
PY
IP=$(tailscale ip -4 | head -1); PORT=$((47000 + RANDOM % 1000)); URL="http://$IP:$PORT/$TOK"
python3 "$SRV/srv.py" "$SRV/pub" "$TOK" "$IP" "$PORT" >/dev/null 2>&1 & PID=$!
sleep 1

ENVV="PS_URL=$URL PS_SHA_A=$SHA_A PS_DRY=$DRY PS_DRIVER_HOME=$HOME PS_DRIVER_LABEL=$(h=$(hostname -s); echo "${h##*-}")"
CMD="set -e; T=\$(mktemp); trap 'rm -f \$T' EXIT; curl -sf -m 60 $URL/s.sh -o \$T; echo '$SHA_S  '\$T | sha256sum -c --quiet; chmod 755 \$T; sudo -u $PEER_USER -H env PATH=/home/$PEER_USER/.local/bin:/usr/local/bin:/usr/bin:/bin:/snap/bin $ENVV bash \$T --peer"
PARAMS=$(python3 -c 'import json,sys;print(json.dumps({"commands":[sys.argv[1]],"executionTimeout":["900"]}))' "$CMD")
A=(--region "$REG"); [ -n "${PROF:-}" ] && A+=(--profile "$PROF")
CID=$(aws ssm send-command "${A[@]}" --instance-ids "$PEER_IID" --document-name AWS-RunShellScript \
  --comment pair-sync --timeout-seconds 60 --parameters "$PARAMS" --query Command.CommandId --output text) || fail "ssm send-command refused"
log "ssm command $CID (dry=$DRY)"
ST=Pending
for _ in $(seq 1 450); do
  ST=$(aws ssm get-command-invocation "${A[@]}" --command-id "$CID" --instance-id "$PEER_IID" --query Status --output text 2>/dev/null || echo Pending)
  case $ST in Pending|InProgress|Delayed) sleep 2;; *) break;; esac
done
OUT=$(aws ssm get-command-invocation "${A[@]}" --command-id "$CID" --instance-id "$PEER_IID" \
  --query '[StandardOutputContent,StandardErrorContent]' --output text 2>/dev/null || true)
printf '%s\n' "$OUT"
log "peer status=$ST"
[ "$ST" = Success ] || fail "peer leg status $ST"
SHA_B=$(printf '%s\n' "$OUT" | sed -n 's/^SHA_B=//p' | head -1)
[ -s "$SRV/pub/$TOK/b.tgz" ] && echo "$SHA_B  $SRV/pub/$TOK/b.tgz" | sha256sum -c --quiet || fail "bundle B missing or sha mismatch"
PEER_LABEL=$(printf '%s\n' "$OUT" | sed -n 's/^PEER_LABEL=//p' | head -1)
apply "$SRV/pub/$TOK/b.tgz" "${PEER_LABEL:-peer}"
ls -1t "$STATE/log/"*.log | tail -n +50 | xargs -r rm -f
whoami_ok || fail "kiro-cli logout em $(hostname -s)"
printf '%s\n' "$OUT" | grep -q '^PEER_KIRO=ok' || fail "kiro-cli logout no par $PEER_IID"
WAS_FAIL=0; [ -e "$STATE/last-fail" ] && WAS_FAIL=1
rm -f "$STATE/last-fail"
log "ok both legs"
# agentic bus: post only the recovery (failures reach it via res-guard --raise, debounced). No-op without `bus`.
if [ $DRY = 0 ] && [ $WAS_FAIL = 1 ] && [ "${BUS_OFF:-0}" != 1 ] && command -v bus >/dev/null 2>&1; then
  BUS_AGENT="svc-pair-sync-$(hostname -s | tr 'A-Z' 'a-z')" timeout 60 bus done pair-sync "ok both legs apos falha" >/dev/null 2>&1 || true
fi
