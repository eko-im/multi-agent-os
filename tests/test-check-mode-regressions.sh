#!/usr/bin/env bash
# Tests for scripts/check-mode-regressions.sh in an isolated temporary git repository.
set -euo pipefail

# Do not let an invoking hook redirect git commands to another repository.
while IFS= read -r v; do unset "$v"; done < <(git rev-parse --local-env-vars)
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(git -C "$HERE" rev-parse --show-toplevel)
CHECK="$ROOT/scripts/check-mode-regressions.sh"

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
cd "$TMP"
git init -q -b main repo
cd repo
git config user.name test
git config user.email test@example.invalid
git config core.hooksPath /dev/null
git config core.fileMode true

pass=0
fail=0
commit() { git commit -q --allow-empty -m "$1"; }
put() { # path mode content
  printf '%s\n' "$3" > "$1"
  git add -- "$1"
  if [ "$2" = 100755 ]; then git update-index --chmod=+x -- "$1"; else git update-index --chmod=-x -- "$1"; fi
}
declare_path() {
  mkdir -p .github
  printf '# reason: intentional test change\n%s\n' "$1" > .github/mode-regressions-allowed.txt
  git add .github/mode-regressions-allowed.txt
}
expect() { # label expected-rc base head [required output fragment] [absent output fragment]
  local label=$1 want=$2 b=$3 h=$4 present=${5:-} absent=${6:-} rc=0 out
  out=$("$CHECK" "$b" "$h" 2>&1) || rc=$?
  if [ "$rc" -ne "$want" ] \
     || { [ -n "$present" ] && [[ "$out" != *"$present"* ]]; } \
     || { [ -n "$absent" ] && [[ "$out" == *"$absent"* ]]; }; then
    printf 'FAIL - %s (exit %s, expected %s)\n%s\n' "$label" "$rc" "$want" "$out"
    fail=$((fail+1))
  else
    printf 'ok - %s\n' "$label"
    pass=$((pass+1))
  fi
}
reset_to() { git reset -q --hard "$1"; git clean -q -fd; }

put run.sh 100755 '#!/bin/sh
echo initial'
put plain.sh 100644 'plain'
put "with space.sh" 100755 'space'
commit base
base=$(git rev-parse HEAD)

expect "no change passes" 0 "$base" "$base" "mode-guard: OK"

put run.sh 100644 '#!/bin/sh
echo initial'
commit loss
expect "100755 to 100644 fails" 1 "$base" HEAD "undeclared 100755 -> 100644: run.sh"

reset_to "$base"
put plain.sh 100755 plain
commit gain
expect "100644 to 100755 passes" 0 "$base" HEAD

reset_to "$base"
put run.sh 100644 '#!/bin/sh
echo initial'
declare_path run.sh
commit declared
declared=$(git rev-parse HEAD)
expect "regression listed in allowlist passes" 0 "$base" HEAD "declared 100755 -> 100644: run.sh" "undeclared 100755 -> 100644:"

put run.sh 100755 'restored'
commit restore
put run.sh 100644 'restored'
commit lose-again
expect "stale allowlist entry fails after restoration" 1 HEAD^ HEAD "undeclared 100755 -> 100644: run.sh"

reset_to "$base"
put run.sh 100644 changed
declare_path "with space.sh"
commit wrong-declaration
expect "allowlist entry for another path does not pass" 1 "$base" HEAD "undeclared 100755 -> 100644: run.sh"

reset_to "$base"
git rm -q run.sh
commit deleted
expect "deleted file passes" 0 "$base" HEAD

reset_to "$base"
git rm -q run.sh
commit intermediate-delete
put run.sh 100644 'rewritten content'
commit rewritten
expect "content change and mode loss in the same comparison fails" 1 "$base" HEAD "undeclared 100755 -> 100644: run.sh"

reset_to "$base"
put run.sh 100644 'rewritten in one commit'
put "with space.sh" 100644 'space changed'
commit content-and-mode
expect "content change and mode loss in one commit fail" 1 "$base" HEAD "undeclared 100755 -> 100644: with space.sh"

reset_to "$base"
put run.sh 100644 changed
mkdir -p .github
printf 'run.sh\n' > .github/mode-regressions-allowed.txt
git add .github/mode-regressions-allowed.txt
commit no-reason
expect "allowlist entry without a reason fails" 2 "$base" HEAD "path must be immediately preceded"

expect "invalid revision fails closed" 2 "$base" does-not-exist "invalid head"

printf -- '-- %s passed, %s failed --\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
