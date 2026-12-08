#!/usr/bin/env bash
# /**
#  * session-fission · snapshot.sh
#  * @context MAOS plugin script — the rollback anchor for the session-fission skill.
#  * @reason Copy the source transcript to a backup dir + write a manifest + run gitleaks,
#  *         BEFORE any archive/reseed op. The source is read-only; this only copies OUT.
#  * @impact Writes a snapshot + manifest under the backup dir. Never touches the source.
#  * @version 0.1.2
#  */

set -euo pipefail

# JSON-escape a string for safe interpolation into the stdout envelopes
# (paths can legally contain quotes, backslashes, spaces, or newlines).
json_escape() {
  local s="$1"
  s=${s//\\/\\\\}; s=${s//\"/\\\"}
  s=${s//$'\n'/\\n}; s=${s//$'\r'/\\r}; s=${s//$'\t'/\\t}
  printf '%s' "$s"
}

# YAML single-quoted scalar escape for the manifest: wrap in single quotes and
# double any internal single quote, so paths with quotes/colons/backslashes/spaces
# stay valid YAML (parallel guarantee to json_escape for the stdout envelopes).
yaml_sq() { local s="$1"; s=${s//\'/\'\'}; printf "'%s'" "$s"; }

TRANSCRIPT="${1:-}"
if [ -z "$TRANSCRIPT" ]; then
  printf '{"status":"error","error":"usage: snapshot.sh <transcript.jsonl> [backup_dir]"}\n'
  exit 1
fi
if [ ! -f "$TRANSCRIPT" ]; then
  printf '{"status":"error","error":"transcript not found: %s"}\n' "$(json_escape "$TRANSCRIPT")"
  exit 1
fi

BACKUP_DIR="${2:-${SESSION_FISSION_SNAPSHOT_DIR:-$HOME/.claude/session-fission/snapshots}}"
mkdir -p "$BACKUP_DIR"

TS="$(date -u +%Y%m%dT%H%M%SZ)"
SANITIZED_UTC="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
BASE="$(basename "$TRANSCRIPT" .jsonl)"

# Portable SHA-256 (macOS shasum / Linux sha256sum / python3 hashlib fallback).
# The python3 fallback keeps SHA-based idempotency working on minimal systems that
# ship neither shasum nor sha256sum — without it, idempotency silently breaks and
# snapshots grow unbounded.
if command -v shasum >/dev/null 2>&1; then
  SHA="$(shasum -a 256 "$TRANSCRIPT" | cut -d' ' -f1)"
elif command -v sha256sum >/dev/null 2>&1; then
  SHA="$(sha256sum "$TRANSCRIPT" | cut -d' ' -f1)"
elif command -v python3 >/dev/null 2>&1; then
  SHA="$(python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$TRANSCRIPT")"
else
  SHA="unavailable"
fi

# Idempotent: if a manifest already records this SHA, reuse it (skip duplicate copy).
# Guard: only use SHA in the grep pattern when it is a clean 64-char hex digest
# (defense against any non-digest value reaching the pattern).
EXISTING=""
shopt -s nullglob
_manifests=( "$BACKUP_DIR"/*.manifest.yaml )
shopt -u nullglob
# Reuse only a manifest whose scan COMPLETED (gitleaks clean or findings) and whose
# snapshot file ITSELF still exists. A scan-error/skipped manifest must never be
# reused: a retry after fixing the scanner has to re-scan, not report "cached" over
# an incomplete scan; a stale manifest whose .jsonl was deleted must not report a
# phantom reuse either. Every matching manifest is checked, not just the first.
if [ "${#_manifests[@]}" -gt 0 ] && printf '%s' "$SHA" | grep -qE '^[0-9a-f]{64}$'; then
  for _m in "${_manifests[@]}"; do
    grep -qF "source_sha256: \"$SHA\"" "$_m" 2>/dev/null || continue
    _gl="$(sed -n 's/^gitleaks: "\(.*\)"$/\1/p' "$_m" | head -1 || true)"
    case "$_gl" in clean|findings) ;; *) continue ;; esac
    [ -f "${_m%.manifest.yaml}" ] || continue
    EXISTING="$_m"; break
  done
fi
if [ -n "$EXISTING" ]; then
  SNAP="${EXISTING%.manifest.yaml}"
  # Mirror the cache-miss envelope's key set (gitleaks + sanitized_utc) so callers
  # parse a stable schema regardless of cache hit/miss; values come from the manifest.
  EX_UTC="$(sed -n 's/^sanitized_utc: "\(.*\)"$/\1/p' "$EXISTING" | head -1)"
  # The recorded scan state is returned as is (clean | findings): a reuse must never turn a
  # non-clean snapshot into a bare "cached". `cached` is a separate flag.
  printf '{"status":"ok","idempotent":true,"cached":true,"snapshot_path":"%s","manifest_path":"%s","source_sha256":"%s","gitleaks":"%s","sanitized_utc":"%s","note":"identical SHA already snapshotted — reused"}\n' \
    "$(json_escape "$SNAP")" "$(json_escape "$EXISTING")" "$SHA" "$_gl" "$(json_escape "$EX_UTC")"
  exit 0
fi

SNAP="$BACKUP_DIR/${BASE}-${TS}.jsonl"
MANIFEST="$SNAP.manifest.yaml"

# Read-only copy of the source OUT to the backup dir (-p preserves mtime/perms).
cp -p "$TRANSCRIPT" "$SNAP"

# gitleaks scrub (best-effort; reported, not enforced here).
# gitleaks exits 1 BOTH on a real finding AND on a fatal scanner error (bad
# --source, unreadable --config), so the exit code alone cannot tell them apart
# (#399). Disambiguate with --report-path: a real finding writes a non-empty
# report; a fatal error never reaches the report step. `detect --source` kept for
# broad version compat (newer `dir` subcommand breaks older installs).
# The `|| GL_RC=$?` keeps a non-zero exit from tripping `set -e` before the
# manifest is written.
GL="skipped"
if command -v gitleaks >/dev/null 2>&1; then
  # Private dir: the report path does not exist until gitleaks writes it, so
  # "present + non-empty" can only mean gitleaks wrote a finding report.
  GL_DIR="$(mktemp -d "${TMPDIR:-/tmp}/snapshot-gitleaks.XXXXXX")" || GL_DIR=""
  if [ -z "$GL_DIR" ]; then
    GL="scan-error"
  else
    GL_REPORT="$GL_DIR/report.json"
    GL_LOG="$GL_DIR/stderr.log"
    GL_RC=0
    trap 'rm -rf "$GL_DIR"' EXIT   # the report may name findings; never leave it behind
    # --redact: only the report's presence is used, so secret values are never written.
    NO_COLOR=1 gitleaks detect --no-git --redact --source "$SNAP" \
      --report-format json --report-path "$GL_REPORT" >/dev/null 2>"$GL_LOG" || GL_RC=$?
    # gitleaks logs a mid-scan error and keeps going, so a partial scan can still
    # exit 0 (no findings) or 1 with a non-empty report. An ERR/FTL log line means
    # the scan was incomplete: report scan-error, never clean/findings. The log
    # stays in the private dir and is never printed.
    # NO_COLOR=1 above; ANSI codes are also stripped, since coloured zerolog output
    # writes the level as ESC[31mERR ESC[0m with no surrounding whitespace.
    # No pipe into `grep -q`: an early match would close the pipe, the writer would
    # take SIGPIPE (141) and, under pipefail, an ERR scan would read as "clean". The
    # ANSI-stripped log is written to the private dir first; if that step fails, the
    # log cannot be checked and the scan is reported as scan-error (fail closed).
    GL_LOG_PLAIN="$GL_DIR/stderr.plain.log"
    # A literal ESC byte, not "\x1b": BSD sed (macOS) does not expand \x1b, which
    # would leave the colour codes in and hide a coloured ERR.
    ESC="$(printf '\033')"
    if ! sed "s/${ESC}\[[0-9;]*m//g" "$GL_LOG" > "$GL_LOG_PLAIN" 2>/dev/null; then
      GL="scan-error"
    elif grep -Eq '(^|[[:space:]])(ERR|FTL)([[:space:]]|$)|"level":"(error|fatal)"' "$GL_LOG_PLAIN"; then
      GL="scan-error"
    elif [ "$GL_RC" -eq 0 ]; then
      GL="clean"
    elif [ "$GL_RC" -eq 1 ] && [ -s "$GL_REPORT" ] && [ "$(tr -d '[:space:]' < "$GL_REPORT")" != "[]" ]; then
      GL="findings"
    else
      GL="scan-error"
    fi
    rm -rf "$GL_DIR"; trap - EXIT
  fi
fi

SOURCE_Y="$(yaml_sq "$TRANSCRIPT")"
SNAP_Y="$(yaml_sq "$SNAP")"
cat > "$MANIFEST" <<YAML
# session-fission snapshot manifest
schema: "session-fission/manifest/0.1.0"
source_path: $SOURCE_Y
source_sha256: "$SHA"
snapshot_path: $SNAP_Y
snapshot_utc: "$SANITIZED_UTC"
sanitized_utc: "$SANITIZED_UTC"
gitleaks: "$GL"
lifecycle_state: "snapshotted"
rollback: "source never mutated; resume original via /resume; this copy is the backup anchor"
YAML

printf '{"status":"ok","idempotent":false,"snapshot_path":"%s","manifest_path":"%s","source_sha256":"%s","gitleaks":"%s","sanitized_utc":"%s"}\n' \
  "$(json_escape "$SNAP")" "$(json_escape "$MANIFEST")" "$SHA" "$GL" "$SANITIZED_UTC"
