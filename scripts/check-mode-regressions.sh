#!/usr/bin/env bash
# check-mode-regressions.sh — fail when a file loses its executable bit without a declaration.
# Usage: scripts/check-mode-regressions.sh <base> <head>
# Exit: 0 = no undeclared regression; 1 = undeclared regression; 2 = usage or read error.
#
# Compares the two committed trees directly. Detects 100755 -> 100644 at the same path,
# including files whose content changed in the same commit. Deleted files are ignored;
# a renamed file is seen as a deletion plus an addition.
#
# Intentional changes are declared in the head commit's .github/mode-regressions-allowed.txt.
# Only declarations that are new or changed compared with the base apply, so an old
# declaration cannot silently allow a later regression of the same file.
set -euo pipefail

ALLOW=.github/mode-regressions-allowed.txt
fail() { printf 'mode-guard: error: %s\n' "$*" >&2; exit 2; }

[ "$#" -eq 2 ] || fail "usage: $0 <base> <head>"

ROOT=$(git rev-parse --show-toplevel) || fail "not inside a git repository"
cd "$ROOT"

base=$(git rev-parse --verify --end-of-options "${1}^{commit}" 2>/dev/null) || fail "invalid base: $1"
head=$(git rev-parse --verify --end-of-options "${2}^{commit}" 2>/dev/null) || fail "invalid head: $2"

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

declare -A HEAD_ALLOW=() BASE_ALLOW=()

# Load declarations from a committed tree, never from the working tree.
load_allow() {
  local rev=$1 target=$2 entry mode line reason="" n=0
  entry=$(git ls-tree "$rev" -- "$ALLOW") || fail "cannot inspect $ALLOW at $rev"
  : > "$TMP/allow"
  if [ -n "$entry" ]; then
    mode=${entry%% *}
    case "$mode" in
      100644|100755) ;;
      *) fail "$ALLOW at $rev is not a regular file" ;;
    esac
    git cat-file blob "$rev:$ALLOW" > "$TMP/allow" || fail "cannot read $ALLOW at $rev"
  fi
  while IFS= read -r line || [ -n "$line" ]; do
    n=$((n+1))
    line=${line%$'\r'}
    case "$line" in
      '') reason="" ;;
      '# reason:'*)
        reason=${line#'# reason:'}
        [[ "$reason" =~ [^[:space:]] ]] || fail "$ALLOW:$n: empty reason"
        ;;
      '#'*) reason="" ;;
      *)
        [ -n "$reason" ] || fail "$ALLOW:$n: path must be immediately preceded by '# reason: <text>'"
        if [ "$target" = head ]; then
          HEAD_ALLOW["x$line"]=$reason
        else
          BASE_ALLOW["x$line"]=$reason
        fi
        reason=""
        ;;
    esac
  done < "$TMP/allow"
}

load_allow "$head" head

git diff --raw --no-renames --no-ext-diff --no-textconv --no-abbrev -z "$base" "$head" -- > "$TMP/diff" \
  || fail "cannot compare $base and $head"

regressions=0
while IFS= read -r -d '' meta; do
  IFS= read -r -d '' path || fail "truncated git diff"
  read -r old new _rest <<< "$meta"
  old=${old#:}
  [ "$old" = 100755 ] && [ "$new" = 100644 ] || continue

  printf '%s\0' "$path" >> "$TMP/lost"
done < "$TMP/diff"

if [ -f "$TMP/lost" ]; then
  if [ "${#HEAD_ALLOW[@]}" -gt 0 ]; then
    load_allow "$base" base
  fi
  while IFS= read -r -d '' path; do
    shown=${path//$'\r'/\\r}
    shown=${shown//$'\n'/\\n}
    shown=${shown//$'\t'/\\t}
    if [ -n "${HEAD_ALLOW[x$path]+set}" ] && { [ -z "${BASE_ALLOW[x$path]+set}" ] || [ "${HEAD_ALLOW[x$path]}" != "${BASE_ALLOW[x$path]}" ]; }; then
      printf 'mode-guard: declared 100755 -> 100644: %s\n' "$shown"
    else
      printf 'mode-guard: undeclared 100755 -> 100644: %s\n' "$shown"
      regressions=$((regressions+1))
    fi
  done < "$TMP/lost"
fi

if [ "$regressions" -gt 0 ]; then
  printf 'mode-guard: %s undeclared regression(s). Restore 100755 or declare the change in %s.\n' "$regressions" "$ALLOW" >&2
  exit 1
fi
printf 'mode-guard: OK (no undeclared executable-bit regressions)\n'
