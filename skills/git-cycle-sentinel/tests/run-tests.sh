#!/usr/bin/env bash
# Acceptance scenarios for scripts/scope-transport.sh, in throwaway repositories (no network).
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ST="${SCOPE_TRANSPORT:-$HERE/../scripts/scope-transport.sh}"
# shellcheck source=/dev/null
source "$HERE/../../../tests/lib/fixture-guard.sh" || exit 1
fx_reject_git_env || exit 1
T="$(fx_mktemp_dir)" || exit 1; trap 'rm -rf "$T"' EXIT
export HOME="$T/home" GIT_CONFIG_NOSYSTEM=1 GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.invalid \
       GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.invalid
mkdir -p "$HOME"; unset XDG_CONFIG_HOME
pass=0 fail=0
check() { if [ "$2" = "$3" ]; then pass=$((pass+1)); echo "  ok   - $1"
          else fail=$((fail+1)); echo "  FAIL - $1: want [$2] got [$3]"; fi; }
snapshot() { (cd "$R" && sha256sum .git/index && find . -path ./.git -prune -o -type f -print0 | sort -z | xargs -0 sha256sum && git stash list); }
new() { # fresh publication repo ($P) and root checkout ($R)
  n=$((${n:-0}+1)); D="$T/c$n"; P="$D/pub"; R="$D/root"; fx_mkdir "$D" || exit 1
  git init -q -b main "$P" && fx_assert_root "$P" || exit 1
  (cd "$P" && mkdir src && printf '%s\n' a b c d e f g h > src/a.txt && cp src/a.txt a.txt && echo x > gone \
    && echo s > run.sh && echo k > other && git add . && git commit -qm base && git checkout -q --detach)
  git clone -q "$P" "$R" -b main && fx_assert_root "$R" || exit 1; rm -f "$R"/.git/hooks/*; }
move() { local b="$1"; shift; (cd "$R" && bash "$ST" move --url "$P" --base main --branch "$b" --worktree "$D/$b" "$@") >"$D/out" 2>&1; }
merge() { # publish branch $1 as a squash on main, as a provider would
  git -C "$D/$1" commit -qm "$1" && (cd "$R" && git push -q "$P" "$1:refs/heads/$1") \
  && git -C "$P" checkout -q main && git -C "$P" merge -q --squash "$1" >/dev/null 2>&1 \
  && git -C "$P" commit -qm "squash $1" && git -C "$P" checkout -q --detach; }
promote() { (cd "$R" && bash "$ST" promote --branch "$1") >/dev/null 2>&1; }
staged() { git -C "$D/$1" diff --cached --no-renames --name-status | tr '\t\n' ' ;'; }

echo "transport"
new; sed -i.bak 's/^c$/C/' "$R/src/a.txt"; rm "$R/src/a.txt.bak" "$R/gone"; chmod +x "$R/run.sh"
printf '\0\1' > "$R/src/new file.bin"; echo wip >> "$R/other"; b="$(snapshot)"
move one -- src gone run.sh; check "edit, new, delete, mode, binary" 0 $?
check "staged exactly the scope" "D gone;M run.sh;M src/a.txt;A src/new file.bin;" "$(staged one)"
check "root untouched" "$b" "$(snapshot)"
check "content equal" "$(cat "$R/src/a.txt")" "$(cat "$D/one/src/a.txt")"
check "no temporary patch message" "" "$(ls "$R/.git/worktrees/one/MERGE_MSG" 2>/dev/null)"

echo "user diff and apply settings do not redirect paths"
for c in diff.noprefix=true diff.mnemonicPrefix=true diff.external=/bin/false color.ui=always diff.relative=true apply.whitespace=fix; do
  new; git config --file "$HOME/.gitconfig" "${c%%=*}" "${c#*=}"
  echo 'new  ' > "$R/src/new.txt"; sed -i.bak 's/^c$/C/' "$R/src/a.txt"; rm "$R/src/a.txt.bak"
  move one -- src; check "$c" "0 M src/a.txt;A src/new.txt; new  " "$? $(staged one) $(cat "$D/one/src/new.txt")"
  rm -f "$HOME/.gitconfig"; done

echo "second cycle on the same file"
new; echo v1 > "$R/src/n.txt"; sed -i.bak 's/^c$/C1/' "$R/src/a.txt"; rm "$R/src/a.txt.bak" "$R/gone"
move one -- src gone; merge one; promote one
printf 'v1\nv2\n' > "$R/src/n.txt"; sed -i.bak 's/^d$/D2/' "$R/src/a.txt"; rm "$R/src/a.txt.bak"; b="$(snapshot)"
move two -- src gone; check "applies" 0 $?
check "only the new edits" "M src/a.txt;M src/n.txt;" "$(staged two)"
check "one line each" "2 1" "$(git -C "$D/two" diff --cached --numstat | awk '{a+=$1;d+=$2} END{print a, d}')"
check "root untouched" "$b" "$(snapshot)"
merge two; promote two; echo z > "$R/src/z.txt"
move three -- src; check "third cycle" "0 A src/z.txt;" "$? $(staged three)"
new; echo v1 > "$R/src/n.txt"; move one -- src; merge one; printf 'v1\nv2\n' > "$R/src/n.txt"
move two -- src; check "without promote it stops, never forces" "2 " "$? $(staged two)"

echo "retry on the cycle's own branch"
new; echo v1 > "$R/src/n.txt"; move one -- src; move one -- src; check "existing branch needs --reuse" 1 $?
move one --reuse -- src; check "same content is a no-op" "0 A src/n.txt;" "$? $(staged one)"
git -C "$D/one" commit -qm one; printf 'v1\nv2\n' > "$R/src/n.txt"
move one --reuse -- src; check "only the difference" "0 M src/n.txt;" "$? $(staged one)"
git -C "$D/one" commit -qm two; merge_base="$(git -C "$D/one" rev-parse HEAD)"; git -C "$R" push -q "$P" "$merge_base:refs/heads/main"; promote one
echo q > "$R/src/q.txt"; move two -- src; check "promote covers every transport" "0 A src/q.txt;" "$? $(staged two)"
new; echo mine > "$R/src/n.txt"; mkdir "$D/one"; echo keep > "$D/one/f"; move one -- src
check "occupied path stops, nothing carried" "1 f" "$? $(ls "$D/one")"

echo "stops"
new; sed -i.bak 's/^c$/C/' "$R/src/a.txt"; rm "$R/src/a.txt.bak"
(cd "$P" && git checkout -q main && sed -i.bak 's/^c$/OTHER/' src/a.txt && rm src/a.txt.bak && git commit -qam o && git checkout -q --detach)
b="$(snapshot)"; move one -- src; check "conflict" "2 " "$? $(git -C "$D/one" status --porcelain)"; check "root untouched" "$b" "$(snapshot)"
new; move one -- nope; check "missing path" 1 $?
new; echo ign > "$R/.git/info/exclude"; echo s > "$R/ign"; move one -- ign; check "ignored file" 1 $?
new; move one -- src; check "no change" "0 " "$? $(staged one)"
new; git -C "$R" sparse-checkout set --no-cone '/src/' 2>/dev/null; echo n > "$R/src/n.txt"; move one -- .
check "sparse root deletes nothing" "0 A src/n.txt;" "$? $(git -C "$D/one" diff --cached --no-renames --name-status | tr '\t\n' ' ;')"
new; git -C "$R" commit -q --allow-empty -m localonly; echo n > "$R/src/n.txt"; move one -- src; git -C "$D/one" commit -qm s
check "local-only commits stay out" 1 "$(git -C "$R" rev-list --count refs/git-cycle/pub/main..one)"

echo "hooks"
hooks() { (cd "$R" && bash "$ST" hooks) >"$D/out" 2>&1; }
new; hooks; check "none" 0 $?
new; git -C "$R" config core.hooksPath .githooks; hooks; check "relative path, folder only in the base" 3 $?
new; git -C "$R" config core.hooksPath "$R/h"; hooks; check "absolute path inside the repository" 3 $?
new; mkdir "$D/op"; git -C "$R" config core.hooksPath "$D/op"; hooks; check "operator path outside" 0 $?
new; git -C "$R" config core.fsmonitor ./m; hooks; check "fsmonitor program" 3 $?
new; git -C "$R" config core.fsmonitor true; hooks; check "built-in fsmonitor" 0 $?
new; for h in post-index-change reference-transaction post-checkout; do printf '#!/bin/sh\necho ran >> "%s/ran"\n' "$D" > "$R/.git/hooks/$h"; chmod +x "$R/.git/hooks/$h"; done
echo n > "$R/src/n.txt"; move one -- src; check "move refuses before any hook runs" "3 no" "$? $([ -e "$D/ran" ] && echo ran || echo no)"
move one --hooks-trusted -- src; check "trusted repository runs them" "0 ran" "$? $([ -e "$D/ran" ] && echo ran || echo no)"

echo "$pass passed, $fail failed"; [ "$fail" -eq 0 ]
