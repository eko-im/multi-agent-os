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
untouched() { local now; now="$(snapshot)"; check "root untouched" "0 $b" "$? $now"; }   # a snapshot that fails never matches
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
sedi() { sed -i.bak "$1" "$2" && rm "$2.bak"; }
locks() { ls "$R/.git/git-cycle" | wc -l | tr -d ' '; }
linked() { [ -e "$D/$1" ] && echo worktree; git -C "$R" show-ref -q "refs/heads/$1" && echo branch; true; }
staged() { git -C "$D/$1" diff --cached --no-renames --name-status | tr '\t\n' ' ;'; }

echo "transport"
new; sed -i.bak 's/^c$/C/' "$R/src/a.txt"; rm "$R/src/a.txt.bak" "$R/gone"; chmod +x "$R/run.sh"
printf '\0\1' > "$R/src/new file.bin"; echo wip >> "$R/other"; b="$(snapshot)"
move one -- src gone run.sh; check "edit, new, delete, mode, binary" 0 $?
check "staged exactly the scope" "D gone;M run.sh;M src/a.txt;A src/new file.bin;" "$(staged one)"
untouched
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
move one -- src gone; merge one
printf 'v1\nv2\n' > "$R/src/n.txt"; sed -i.bak 's/^d$/D2/' "$R/src/a.txt"; rm "$R/src/a.txt.bak"; b="$(snapshot)"
move two -- src gone; check "applies" 0 $?
check "only the new edits" "M src/a.txt;M src/n.txt;" "$(staged two)"
check "one line each" "2 1" "$(git -C "$D/two" diff --cached --numstat | awk '{a+=$1;d+=$2} END{print a, d}')"
untouched
merge two; echo z > "$R/src/z.txt"
move three -- src; check "third cycle" "0 A src/z.txt;" "$? $(staged three)"

echo "carried is not published"
new; echo ok > "$R/src/ok.txt"; echo late > "$R/src/late.txt"; move one -- src
git -C "$D/one" rm -q --cached src/late.txt; rm "$D/one/src/late.txt"; merge one; move two -- src
check "file unstaged before the merge is carried again" "0 A src/late.txt;" "$? $(staged two)"
new; echo n > "$R/src/n.txt"; move one -- src; git -C "$D/one" reset -q --hard; git -C "$R" worktree remove "$D/one"
move one --reuse -- src; check "worktree lost before the commit" "0 A src/n.txt;" "$? $(staged one)"
new; git -C "$P" branch develop; echo n > "$R/src/n.txt"
(cd "$R" && bash "$ST" move --url "$P" --base develop --branch dev --worktree "$D/dev" -- src) >/dev/null 2>&1
git -C "$D/dev" commit -qm dev; git -C "$R" push -q "$P" dev:refs/heads/develop
move one -- src; check "published to develop is still new to main" "0 A src/n.txt;" "$? $(staged one)"
new; echo v1 > "$R/src/n.txt"; move one -- src; merge one
(cd "$P" && git checkout -q main && git rm -q src/n.txt && git commit -qm revert && git checkout -q --detach)
move two -- src; check "a reversal on the destination is respected" "0 " "$? $(staged two)"

echo "root cleaned after publishing"
new; echo n > "$R/src/n.txt"; sedi 's/^c$/C/' "$R/src/a.txt"; move one -- src; merge one
rm "$R/src/n.txt"; git -C "$R" checkout -q -- src; echo z > "$R/src/z.txt"
move two -- src; check "whole files back to HEAD stop" "2 " "$? $(linked two)"
move two -- src/z.txt; check "other files still go" "0 A src/z.txt;" "$? $(staged two)"
new; printf '%s\n' $(seq 1 40) > "$P/src/l"; (cd "$P" && git checkout -q main && git add . && git commit -qm l && git checkout -q --detach); git -C "$R" pull -q
sedi 's/^5$/FIVE/' "$R/src/l"; move one -- src; merge one; git -C "$R" checkout -q -- src; sedi 's/^30$/THIRTY/' "$R/src/l"
move two -- src; check "published lines gone, new ones added: stops" "2 " "$? $(linked two)"
new; echo n > "$R/src/n.txt"; move one -- src; merge one; rm "$R/src/n.txt"; git -C "$R" commit -q --allow-empty -m local; echo z > "$R/src/z.txt"
move two -- src; check "a record from another root commit is ignored" "0 A src/z.txt;" "$? $(staged two)"
new; echo n > "$R/src/n.txt"; move one -- src; merge one; rm "$R/src/n.txt"; echo z > "$R/src/z"
move two -- src; check "a published new file removed from the root stops" "2 " "$? $(linked two)"

new; echo e >> "$R/src/a.txt"; move one -- src; merge one; rm "$R/src/a.txt"; echo z > "$R/src/z"
move two -- src; check "a file with published edits deleted from the root stops" "2 " "$? $(linked two)"
ln -s z "$R/src/a.txt"; move two -- src; check "or replaced by a link" "2 " "$? $(linked two)"; rm "$R/src/a.txt"
(cd "$P" && git checkout -q main && git rm -q src/a.txt && git commit -qm rm && git checkout -q --detach)
move two -- src; check "but goes when the target deleted it too" "0 A src/z;" "$? $(staged two)"
new; rm "$R/src/a.txt"; move one -- src; merge one; echo z > "$R/src/z"
move two -- src; check "a published deletion does not stop the next cycle" "0 A src/z;" "$? $(staged two)"
new; l=$'src/x\ny' c=$'src/x\002y' q='src/"q\é '; for f in "$l" "$c" "$q"; do echo 1 > "$R/$f"; done; move one -- src; merge one
for f in "$l" "$c" "$q"; do echo 2 >> "$R/$f"; done; move two -- src
check "look-alike and quoted names keep apart in the next cycle" "0 3 3 0 222" "$? $(git -C "$D/two" diff --cached --numstat | awk '{n++;a+=$1;d+=$2} END{print n, a, d}') $(for f in "$l" "$c" "$q"; do tail -n 1 "$D/two/$f"; done | tr -d '\n')"

echo "partly undone after publishing"
lined() { new; printf '%s\n' $(seq 1 40) > "$P/src/l"; (cd "$P" && git checkout -q main && git add . && git commit -qm l && git checkout -q --detach); git -C "$R" pull -q; }
lined; sedi 's/^5$/FIVE/;s/^30$/THIRTY/' "$R/src/l"; move one -- src; merge one; sedi 's/^FIVE$/5/;s/^THIRTY$/30 again/' "$R/src/l"
move two -- src; check "one line dropped, another rewritten: stops" "2 " "$? $(linked two)"
sedi 's/^5$/FIVE/' "$R/src/l"; move two -- src; check "only rewritten: goes" "0 1 1 src/l" "$? $(git -C "$D/two" diff --cached --numstat | tr '\t' ' ')"
new; chmod +x "$R/run.sh"; move one -- .; merge one; chmod -x "$R/run.sh"; echo e >> "$R/run.sh"
move two -- .; check "mode undone under an edit: stops" "2 " "$? $(linked two)"
new; rm "$R/gone"; move one -- .; merge one; echo back > "$R/gone"
move two -- .; check "deleted file back with an edit: stops" "2 " "$? $(linked two)"
new; echo n > "$R/src/n.txt"; move one -- src; merge one; (cd "$P" && git checkout -q main && git rm -q src/n.txt && git commit -qm rm && git checkout -q --detach)
rm "$R/src/n.txt"; echo z > "$R/src/z"; move two -- src; check "gone on both sides: goes" "0 A src/z;" "$? $(staged two)"
lined; sedi 's/^5$/FIVE/' "$R/src/l"; move one -- src; merge one; (cd "$P" && git checkout -q main && git revert --no-edit HEAD >/dev/null && git checkout -q --detach)
sedi 's/^30$/THIRTY/' "$R/src/l"; move two -- src; check "reverted on the target: respected, new edit goes" "0 1 1 src/l" "$? $(git -C "$D/two" diff --cached --numstat | tr '\t' ' ')"
lined; sedi 's/^5$/FIVE/' "$R/src/l"; move one -- src; merge one; (cd "$P" && git checkout -q main && sedi 's/^6$/six/' src/l && git commit -qam six && git checkout -q --detach)
sedi 's/^30$/THIRTY/' "$R/src/l"; move two -- src; check "neighbouring change on the target: goes" "0 1 1 src/l" "$? $(git -C "$D/two" diff --cached --numstat | tr '\t' ' ')"
lined; sedi 's/^5$/FIVE/;s/^20$/TWENTY/' "$R/src/l"; move one -- src; merge one; (cd "$P" && git checkout -q main && sedi 's/^FIVE$/5/;s/^TWENTY$/theirs/' src/l && git commit -qam x && git checkout -q --detach)
sedi 's/^FIVE$/5/;s/^30$/THIRTY/' "$R/src/l"; move two -- src; check "dropped on both sides beside another change: goes" "0 1 1 src/l" "$? $(git -C "$D/two" diff --cached --numstat | tr '\t' ' ')"
lined; sedi 's/^5$/FIVE/' "$R/src/l"; move one -- src; merge one; (cd "$P" && git checkout -q main && git revert --no-edit HEAD >/dev/null && sedi 's/^20$/x/' src/l && git commit -qam x && git checkout -q --detach)
git -C "$R" checkout -q -- src; echo z > "$R/src/z"; move two -- src; check "dropped on both sides, target moved on: goes" "0 A src/z;" "$? $(staged two)"

echo "scope is exactly what was asked"
new; mkdir "$R/src/s"; echo k > "$R/src/s/k"; echo n > "$R/src/n.txt"; echo wip >> "$R/other"
move one -- src ':!src/s'; check "exclusion" "0 A src/n.txt;" "$? $(staged one)"
new; echo local >> "$R/src/a.txt"; echo local >> "$R/a.txt"; echo n > "$R/src/n.txt"
git -C "$R" update-index --skip-worktree src/a.txt; git -C "$R" update-index --assume-unchanged a.txt
move one -- .; check "files hidden from git status stay" "0 A src/n.txt;" "$? $(staged one)"
check "and are named" 2 "$(grep -c 'left out (hidden' "$D/out")"
new; (cd "$P" && git checkout -q main && mkdir src/many && for i in $(seq 1 3000); do echo "$i" > "src/many/a-rather-long-name-for-one-file-$i"; done && git add . && git commit -qm many && git checkout -q --detach); git -C "$R" pull -q
git -C "$R" ls-files src | git -C "$R" update-index --skip-worktree --stdin; echo local >> "$R/src/a.txt"; echo n > "$R/src/n.txt"
move one -- src; check "a long list of hidden files is still honoured" "0 A src/n.txt;" "$? $(staged one)"
new; (cd "$P" && git checkout -q main && mkdir $'zz\nsrc' && echo k > $'zz\nsrc/a.txt' && git add . && git commit -qm nl && git checkout -q --detach); git -C "$R" pull -q
git -C "$R" update-index --skip-worktree $'zz\nsrc/a.txt'; echo local >> "$R"/$'zz\nsrc/a.txt'; echo e >> "$R/src/a.txt"
move one -- .; check "line break in a hidden name hides only that file" "0 M src/a.txt; 1" "$? $(staged one) $(grep -c 'left out (hidden' "$D/out")"
new; echo 'src/*.log' > "$R/.git/info/exclude"; echo l > "$R/src/x.log"; git -C "$R" add -f src/x.log; echo n > "$R/src/n.txt"
move one -- src; check "ignored file staged by hand is named" "0 A src/n.txt; 1" "$? $(staged one) $(grep -c 'left out (ignored' "$D/out")"
new; rm "$R/src/a.txt"; mkdir "$R/src/a.txt"; echo d > "$R/src/a.txt/d"; move one -- src; merge one; echo z > "$R/src/z"
move two -- src; check "file that became a folder" "0 A src/z;" "$? $(staged two)"
new; echo n > "$R/src/n.txt"; mkdir "$D/one"; echo mine > "$D/one/f"; move one -- src
check "occupied folder is kept and no branch is left" "1 mine no" "$? $(cat "$D/one/f") $(git -C "$R" show-ref -q refs/heads/one && echo yes || echo no)"
new; echo n > "$R/src/n.txt"; (cd "$R" && bash "$ST" move --url "$P" --base main --branch one --worktree "$R/wt" -- . && echo m >> src/n.txt && git -C wt commit -qm x && bash "$ST" move --url "$P" --base main --branch one --worktree "$R/wt" --reuse -- .) >/dev/null 2>&1
check "worktree inside the root is not carried" "0 M src/n.txt;" "$? $(git -C "$R/wt" diff --cached --name-status | tr '\t\n' ' ;')"

new; rm -r "$R/src"; git init -q "$R/src"; echo o > "$R/src/o"; echo o > "$R/src/a.txt"; rm "$R/gone"; git init -q "$R/gone"; echo g > "$R/gone/g"
for d in src gone; do git -C "$R/$d" add .; git -C "$R/$d" commit -qm o; done; echo e >> "$R/other"
move one -- .; check "another repository in place of a tracked folder or file stays" "0 M other; 3" "$? $(staged one) $(grep -c 'left out.*another repository' "$D/out")"
new; rm -r "$R/src"; git init -q "$D/else"; echo o > "$D/else/o"; ln -s "$D/else" "$R/src"
move one -- .; check "tracked folder replaced by a link to another repository: the link goes" "0 A src;D src/a.txt; 0" "$? $(staged one) $(grep -c 'left out' "$D/out")"
new; git init -q "$R/n"; echo q > "$R/n/q"; git -C "$R/n" add .; git -C "$R/n" commit -qm q; git -C "$R" config submodule.n.ignore all; git -C "$R" config diff.ignoreSubmodules all
printf '[submodule "n"]\n\tpath = n\n\turl = x\n\tignore = all\n' > "$R/.gitmodules"; move one -- .; check "git settings do not hide an inner repository" "0 A .gitmodules; 1" "$? $(staged one) $(grep -c 'left out.*: n$' "$D/out")"
new; mkdir "$R/t"; echo n > "$R/src/n.txt"; TMPDIR="$R/t" move one -- .; check "temporary files never enter the scope" "0 A src/n.txt; " "$? $(staged one) $(ls "$R/t")"
new; git -C "$R" worktree add -q -b w "$R/w"; echo n > "$R/src/n.txt"; mkdir "$R/src/.git"; move one -- src
check "a folder merely named .git is not a repository" "0 A src/n.txt;" "$? $(staged one)"
new; mkdir "$R"/$'n\tx'; echo q > "$R"/$'n\tx/q'; echo e >> "$R/src/a.txt"; move one -- .; merge one; echo z > "$R/src/z"
git init -q "$R"/$'n\tx'; git -C "$R"/$'n\tx' add .; git -C "$R"/$'n\tx' commit -qm n; rm -r "$R/src"/*; git init -q "$R/src"; echo o > "$R/src/o"; git -C "$R/src" add .; git -C "$R/src" commit -qm o; echo e >> "$R/other"
move two -- .; check "published folders that became repositories do not stop the cycle" "0 M other;" "$? $(staged two)"
for f in skip-worktree assume-unchanged; do new; echo e >> "$R/src/a.txt"; move one -- src; merge one; git -C "$R" update-index --$f src/a.txt; echo z > "$R/src/z"
  move two -- src; check "published, then hidden ($f): the other files go" "0 A src/z; 1" "$? $(staged two) $(grep -c 'left out (hidden' "$D/out")"; done
new; echo l > "$R/src/x.log"; move one -- src; merge one; echo '*.log' > "$R/.git/info/exclude"; echo z > "$R/src/z"
move two -- src; check "published, then ignored: the other files go" "0 A src/z; 1" "$? $(staged two) $(grep -c 'left out (now ignored' "$D/out")"

sub() { new; git init -q -b main "$D/lib"; echo l > "$D/lib/l"; git -C "$D/lib" add .; git -C "$D/lib" commit -qm l  # $R/lib becomes a submodule, published
  git -C "$R" -c protocol.file.allow=always submodule --quiet add "$D/lib" lib 2>/dev/null; git -C "$R" commit -qm sub; git -C "$R" push -q "$P" main:refs/heads/main; rm -f "$R"/.git/modules/lib/hooks/*; }
sub; echo e >> "$R/lib/l"; echo n > "$R/src/n.txt"; move one -- .; check "edits inside a submodule stay and are named" "0 A src/n.txt; 1" "$? $(staged one) $(grep -c 'left out.*submodule.: lib$' "$D/out")"
git -C "$R/lib" commit -qam e; move two -- .; check "its new commit goes" "0 M lib;A src/n.txt;" "$? $(staged two)"
for how in "an empty .git" "a link to the root"; do sub; rm -rf "$R/lib"; case "$how" in *link*) ln -s . "$R/lib" ;; *) mkdir -p "$R/lib/.git" ;; esac
  (cd "$R" && bash "$ST" hooks) >/dev/null 2>&1; check "submodule folder with $how is not entered" 0 $?; done
new; git init -q "$D/else"; ln -s "$R/src" "$D/else/in"; echo n > "$R/src/n.txt"; echo o > "$D/else/n.txt"
(cd "$D/else/in" && bash "$ST" move --url "$P" --base main --branch one --worktree "$D/one" -- .) >/dev/null 2>&1; check "called through a link in another repository" "0 A src/n.txt; " "$? $(staged one) $(git -C "$D/else" for-each-ref)"
new; git -C "$R" rm -q --cached other; echo other > "$R/.gitignore"; move one -- .; check "removed only from the index: named" "0 A .gitignore; 1" "$? $(staged one) $(grep -c 'left out (removed only.*: other$' "$D/out")"
# Unversioned in the root and then edited: the edit must not reach the worktree, nor any object of the repository.
secret() { new; (cd "$P" && git checkout -q main && mkdir keys && echo old > .env && echo old > keys/k && git add . && git commit -qm env && git checkout -q --detach); git -C "$R" pull -q "$P" main 2>/dev/null; echo n > "$R/src/n.txt"; }
out() { echo "$rc $(staged one) $(grep -c "left out (removed only.*: $1\$" "$D/out") $(git -C "$R" cat-file -e "$(echo SECRET | git hash-object --stdin)" 2>/dev/null && echo stored)"; }
for s in . .env src; do secret; git -C "$R" rm -q --cached .env; echo .env > "$R/.git/info/exclude"; echo SECRET > "$R/.env"; b="$(snapshot)"; move one -- "$s"; rc=$?
  case $s in .) w="0 A src/n.txt; 1 " ;; .env) w="0  1 " ;; *) w="0 A src/n.txt; 0 " ;; esac; check "an unversioned secret stays: scope $s" "$w" "$(out .env)"; untouched; done
secret; git -C "$R" rm -q --cached .env; echo SECRET > "$R/.env"; move one -- .; rc=$?; check "also when it is not ignored" "0 A src/n.txt; 1 " "$(out .env)"
secret; git -C "$R" rm -q -r --cached keys; echo keys/ > "$R/.git/info/exclude"; echo SECRET > "$R/keys/k"; move one -- .; rc=$?; check "also a whole folder" "0 A src/n.txt; 1 " "$(out keys/k)"
secret; git -C "$R" mv .env env.sample; echo SECRET > "$R/.env"; move one -- .; rc=$?; check "also a file moved and created again" "0 A env.sample;A src/n.txt; 1 " "$(out .env)"
secret; git -C "$R" rm -q --cached .env; rm "$R/.env"; ln -s SECRET "$R/.env"; move one -- .; rc=$?; check "also when it became a link" "0 A src/n.txt; 1 " "$(out .env)"
secret; echo v1 > "$R/.env"; move one -- .env; merge one; git -C "$R" rm -q --cached .env; echo SECRET > "$R/.env"; move two -- .; check "also after a cycle that published it" "0 A src/n.txt; v1" "$? $(staged two) $(cat "$D/two/.env")"
secret; git -C "$R" rm -q --cached .env; git -C "$R" add -N .env; echo v2 > "$R/.env"; move one -- .env; check "versioned again with 'add -N', it goes" "0 M .env; v2" "$? $(staged one) $(cat "$D/one/.env")"
secret; git -C "$R" rm -q -r keys; mkdir "$D/k"; echo SECRET > "$D/k/k"; ln -s "$D/k" "$R/keys"; move one -- keys; rc=$?; check "a folder replaced by a link is not taken for one" "0 A keys;D keys/k; 0 " "$(out keys/k)"
secret; git -C "$R" rm -q .env; move one -- .env; check "a real removal still goes" "0 D .env;" "$? $(staged one)"
secret; if [ -e "$R/.ENV" ]; then git -C "$R" mv .env .ENV; echo v2 > "$R/.ENV"; move one -- .; check "a name that only changed case is not a removal" "0 v2 0" "$? $(cat "$D/one/.env") $(grep -c 'left out' "$D/out")"; fi
sub; git -C "$R" rm -q --cached lib; git -C "$R/lib" commit -q --allow-empty -m l2; echo n > "$R/src/n.txt"; move one -- src lib; rc=$?; check "a submodule removed only from the index stays" "0 A src/n.txt; 1 " "$(out lib)"
if [ "$(id -u)" -ne 0 ]; then new; mkdir "$R/src/p"; echo p > "$R/src/p/p"; echo n > "$R/src/n.txt"; chmod 000 "$R/src/p"; move one -- src; rc=$?; chmod 700 "$R/src/p"; check "a folder that cannot be read stops" "1 " "$rc $(linked one)"; fi

echo "retry on the cycle's own branch"
new; echo v1 > "$R/src/n.txt"; move one -- src; move one -- src; check "existing branch needs --reuse" 1 $?
move one --reuse -- src; check "same content is a no-op" "0 A src/n.txt;" "$? $(staged one)"
echo extra > "$D/one/x"; move one --reuse -- src; check "foreign change in the worktree stops" 2 $?; rm "$D/one/x"
git -C "$D/one" commit -qm one; printf 'v1\nv2\n' > "$R/src/n.txt"
move one --reuse -- src; check "only the difference" "0 M src/n.txt;" "$? $(staged one)"
git -C "$D/one" commit -qm two; merge_base="$(git -C "$D/one" rev-parse HEAD)"; git -C "$R" push -q "$P" "$merge_base:refs/heads/main"
echo q > "$R/src/q.txt"; move two -- src; check "every published move counts" "0 A src/q.txt;" "$? $(staged two)"
new; echo mine > "$R/src/n.txt"; mkdir "$D/one"; echo keep > "$D/one/f"; move one -- src
check "occupied path stops, nothing carried" "1 f" "$? $(ls "$D/one")"

echo "stops"
new; sed -i.bak 's/^c$/C/' "$R/src/a.txt"; rm "$R/src/a.txt.bak"
(cd "$P" && git checkout -q main && sed -i.bak 's/^c$/OTHER/' src/a.txt && rm src/a.txt.bak && git commit -qam o && git checkout -q --detach)
b="$(snapshot)"; move one -- src; check "conflict leaves nothing behind" "2 " "$? $(linked one)"; untouched
new; move one -- nope; check "missing path leaves nothing behind" "1 " "$? $(linked one)"
echo n > "$R/src/n.txt"; move one -- src; check "and can be retried" 0 $?
new; echo n > "$R/src/n.txt"; move a -- src; git -C "$D/a" commit -qm a; git -C "$R" worktree remove "$D/a"; git -C "$R" branch -q -D a
move a/b -- src; check "old branch name does not block a nested one" "0 A src/n.txt;" "$? $(staged a/b)"
new; echo ign > "$R/.git/info/exclude"; echo s > "$R/ign"; move one -- ign; check "ignored file" 1 $?
new; move one -- src; check "no change" "0 " "$? $(staged one)"
new; git -C "$R" sparse-checkout set --no-cone '/src/' 2>/dev/null; echo n > "$R/src/n.txt"; move one -- .
check "sparse root deletes nothing" "0 A src/n.txt;" "$? $(git -C "$D/one" diff --cached --no-renames --name-status | tr '\t\n' ' ;')"
new; git -C "$R" commit -q --allow-empty -m localonly; echo n > "$R/src/n.txt"; move one -- src; git -C "$D/one" commit -qm s
check "local-only commits stay out" 1 "$(git -C "$R" rev-list --count "$(tail -n 1 "$D/out")..one")"
new; echo n > "$R/src/n.txt"; move one -- src; git -C "$D/one" commit -qm one; rm -rf "$D/one"; echo z > "$R/src/z"
move one --reuse -- src; check "worktree folder deleted by hand can be reused" "0 A src/z;" "$? $(staged one)"
new; git -C "$R" branch one; (cd "$P" && git checkout -q main); echo c > "$R/src/c"; git -C "$R" worktree add -q "$D/x" one; echo other > "$D/x/src/c"; git -C "$D/x" add .; git -C "$D/x" commit -qm c; git -C "$R" worktree remove "$D/x"
move one --reuse -- src; check "conflict on a reused branch keeps only the branch" "2 branch" "$? $(linked one)"
new; echo n > "$R/src/n.txt"; mkdir "$D/bin"; G="$(command -v git)"
printf '#!/bin/sh\n"%s" "$@"; rc=$?\ncase "$*" in "worktree add"*) kill -TERM "$PPID"; sleep 1;; esac\nexit $rc\n' "$G" > "$D/bin/git"; chmod +x "$D/bin/git"
PATH="$D/bin:$PATH" move one -- src; check "interrupted run leaves nothing behind" "143 0" "$? $(linked one)$(locks)"
new; echo n > "$R/src/n.txt"; move one -- src; git -C "$D/one" commit -qm one; echo mine > "$D/one/foreign"; git -C "$D/one" add foreign
move one --reuse -- src; check "foreign change stops even with nothing new to carry" 2 $?
new; echo n > "$R/src/n.txt"; echo m > "$R/other2"; mkdir "$D/bin"; G="$(command -v git)"
printf '#!/bin/sh\nif [ "$1 $2" = "update-ref refs/worktree/git-cycle/carried" ] && [ ! -e "%s/raced" ]; then : > "%s/raced"\n  (PATH="%s:$PATH"; cd "%s" && bash "%s" move --url "%s" --base main --branch rival --worktree "%s/rival" -- other2) >/dev/null 2>&1; fi\nexec "%s" "$@"\n' \
  "$D" "$D" "$(dirname "$G")" "$R" "$ST" "$P" "$D" "$G" > "$D/bin/git"; chmod +x "$D/bin/git"
PATH="$D/bin:$PATH" move one -- src; check "two moves at once keep both records" "0 A other2; 2" "$? $(staged rival) $(git -C "$R" rev-list refs/worktree/git-cycle/carried --not HEAD | wc -l | tr -d ' ')"

new; for f in m n z; do echo "$f" > "$R/src/$f"; done; move one -- src/n; echo theirs > "$D/one/src/m"; git -C "$D/one" add .; git -C "$D/one" commit -qm one
mkdir "$D/bin"; G="$(command -v git)"   # the first move conflicts in src/m; right before its merge, a second one brings src/z
printf '#!/bin/sh\ncase "$*" in *cherry-pick*) (PATH="%s:$PATH"; cd "%s" && bash "%s" move --url "%s" --base main --branch one --worktree "%s/one" --reuse -- src/z) >"%s/rival" 2>&1; echo "$?" >"%s/rc";; esac\nexec "%s" "$@"\n' \
  "$(dirname "$G")" "$R" "$ST" "$P" "$D" "$D" "$D" "$G" > "$D/bin/git"; chmod +x "$D/bin/git"
PATH="$D/bin:$PATH" move one --reuse -- src/m; check "two moves on one branch: the second is refused, not erased" "2 1 1" "$? $(cat "$D/rc") $(grep -c 'another move is using branch one' "$D/rival")"
move one --reuse -- src/z; check "and goes when the first one ends" "0 A src/z; 0" "$? $(staged one) $(locks)"
new; echo n > "$R/src/n.txt"; mkdir "$R/.git/git-cycle"; l="$R/.git/git-cycle/$(printf one | git hash-object --stdin).lock"; echo "999999 gone" > "$l"
move one -- src; check "a lock left by a killed run stops, is named and stays" "1  1 999999 gone" "$? $(linked one) $(grep -cF "delete $l" "$D/out") $(cat "$l")"
rm "$l"; move one -- src; check "and deleting it is enough" "0 A src/n.txt; 0" "$? $(staged one) $(locks)"
new; echo n > "$R/src/n.txt"; mkdir "$D/bin"; printf '#!/bin/sh\ncase "$1" in *.lock) exit 0;; esac\nexec "%s" "$@"\n' "$(command -v cat)" > "$D/bin/cat"; chmod +x "$D/bin/cat"
PATH="$D/bin:$PATH" move one -- src; check "a lock that could not be written is not left behind" "1 0" "$? $(linked one)$(locks)"
new; echo n > "$R/src/n.txt"; mkdir "$D/bin"; G="$(command -v git)"
printf '#!/bin/sh\n"%s" "$@"; rc=$?\ncase "$*" in *cherry-pick*) kill -TERM "$PPID"; sleep 1;; esac\nexit $rc\n' "$G" > "$D/bin/git"; chmod +x "$D/bin/git"
PATH="$D/bin:$PATH" move one -- src; check "interrupted after the stage: kept and named" "143 worktree branch A src/n.txt; 1 0" "$? $(linked one | tr '\n' ' ')$(staged one) $(grep -c '^kept' "$D/out") $(locks)"
new; echo n > "$R/src/n.txt"; move one -- src; git -C "$D/one" commit -qm one; git -C "$R" config status.showUntrackedFiles no; echo mine > "$D/one/mine"; echo z > "$R/src/z"
move one --reuse -- src; check "a git setting does not hide a foreign file" 2 $?
new; git -C "$R" checkout -q -b x; echo x > "$R/other"; git -C "$R" commit -qam x; git -C "$R" checkout -q main; echo y > "$R/other"; git -C "$R" commit -qam y; git -C "$R" push -q "$P" main:refs/heads/main; git -C "$R" merge -q x >/dev/null 2>&1
move one -- .; check "unresolved conflict in the scope stops" "2 " "$? $(linked one)"; echo n > "$R/src/n.txt"; move one -- src; check "and outside it does not" "0 A src/n.txt;" "$? $(staged one)"
keep() { new; echo n > "$R/src/n.txt"; echo '*.cfg' > "$R/.gitignore"; move one -- .; git -C "$D/one" commit -qm one; rm "$R/.gitignore"; }
keep; echo mine > "$D/one/src/l.cfg"; echo root > "$R/src/l.cfg"; move one --reuse -- src; check "an ignored file of the worktree is not overwritten" "2 mine" "$? $(cat "$D/one/src/l.cfg")"
keep; mkdir "$D/one/l.cfg"; echo mine > "$D/one/l.cfg/f"; echo root > "$R/l.cfg"; move one --reuse -- .; check "nor an ignored folder" "2 mine" "$? $(cat "$D/one/l.cfg/f")"
keep; echo mine > "$D/one/src/other.cfg"; echo z > "$R/src/z"; move one --reuse -- src; check "an unrelated ignored file does not matter" "0 A src/z; mine" "$? $(staged one) $(cat "$D/one/src/other.cfg")"
keep; echo mine >> "$D/one/other"; git -C "$D/one" update-index --assume-unchanged other; echo z > "$R/src/z"; move one --reuse -- src; check "nor a file marked assume-unchanged" "2 2" "$? $(wc -l < "$D/one/other" | tr -d ' ')"
for f in assume-unchanged skip-worktree; do for s in src gone; do keep; echo mine >> "$D/one/other"; git -C "$D/one" update-index --$f other; echo z > "$R/src/z"
  move one --reuse -- "$s"; check "a hidden edit stops: $f, scope $s" "2 1 2" "$? $(grep -c "marked $f: other," "$D/out") $(wc -l < "$D/one/other" | tr -d ' ')"; done; done
for c in 0 1; do sub; echo n > "$R/src/n.txt"; move one -- src; echo theirs > "$D/one/src/m"; git -C "$D/one" add .; git -C "$D/one" commit -qm one; echo m > "$R/src/m"; echo mine >> "$D/one/other"
  [ "$c" = 0 ] || { mkdir -p "$D/one/lib"; echo "gitdir: $D/nowhere" > "$D/one/lib/.git"; }   # now "status" fails
  move one --reuse -- src; check "an edit survives when the state of the worktree is readable=$((1-c))" "$((2-c)) mine" "$? $(tail -n 1 "$D/one/other")"; done
new; git -C "$R" sparse-checkout set --no-cone '/src/' 2>/dev/null; echo n > "$R/src/n.txt"; move one -- src; git -C "$D/one" commit -qm one; echo z > "$R/src/z"
move one --reuse -- src; check "a sparse worktree can be reused" "0 A src/z; S" "$? $(staged one) $(git -C "$D/one" ls-files -v other | cut -c1)"
new; git -C "$P" branch release; (cd "$R" && bash "$ST" fetch --url "$P" --base release) >/dev/null; git -C "$P" branch -m release release/1
(cd "$R" && bash "$ST" fetch --url "$P" --base release/1) >/dev/null 2>&1; check "a base replaced by a nested name" 0 $?; git -C "$P" branch -m release/1 release; (cd "$R" && bash "$ST" fetch --url "$P" --base release) >/dev/null 2>&1; check "and back" 0 $?
new; echo n > "$R/src/n.txt"; rcs=""; for i in 1 2 3; do (cd "$P" && git checkout -q main && git commit -q --allow-empty -m "$i" && git checkout -q --detach)
  for b in a b c; do (cd "$R" && bash "$ST" move --url "$P" --base main --branch "$b$i" --worktree "$D/$b$i" -- src >/dev/null 2>&1; echo $? > "$D/rc$b") & done; wait; rcs="$rcs$(cat "$D"/rc? | tr -d '\n')"; done
check "moves on different branches while the base advances" 000000000 "$rcs"
new; git init -q -b main "$D/q"; git -C "$D/q" commit -q --allow-empty -m q; echo n > "$R/src/n.txt"; mkdir "$D/bin"; G="$(command -v git)"
printf '#!/bin/sh\n"%s" "$@"; rc=$?\ncase "$*" in *" fetch "*) (PATH="%s:$PATH"; cd "%s" && bash "%s" fetch --url "%s" --base main) >"%s/rival" 2>&1;; esac\nexit $rc\n' "$G" "$(dirname "$G")" "$R" "$ST" "$D/q" "$D" > "$D/bin/git"; chmod +x "$D/bin/git"
PATH="$D/bin:$PATH" move one -- src; check "a move to another destination does not change the base" "0 $(git -C "$P" rev-parse main) $(git -C "$D/q" rev-parse main)" "$? $(git -C "$R" rev-parse one) $(git -C "$R" rev-parse "$(cat "$D/rival")")"
new; git init -q -b rel "$D/q"; git -C "$D/q" commit -q --allow-empty -m q; git -C "$P" branch rel/1; (cd "$R" && bash "$ST" fetch --url "$D/q" --base rel && bash "$ST" fetch --url "$P" --base rel/1) >"$D/out" 2>&1
check "a nested base name elsewhere removes nothing" "0 2" "$? $(git -C "$R" for-each-ref refs/git-cycle/pub | wc -l | tr -d ' ')"
# Another process creating a worktree: git finds its record half-written and fails. $2 is the git command, $1 the first call that fails, $3 the last.
half() { mkdir -p "$D/bin"; rm -f "$D/calls"; G="$(command -v git)"
  printf '#!/bin/sh\ncase "$*" in "%s"*) echo >> "%s/calls"; i=$(wc -l < "%s/calls"); if [ "$i" -ge %s ] && [ "$i" -le %s ]; then echo "fatal: failed to read .git/worktrees/x/commondir: Success" >&2; exit 128; fi;; esac\nexec "%s" "$@"\n' "$2" "$D" "$D" "$1" "$3" "$G" > "$D/bin/git"; chmod +x "$D/bin/git"; }
new; echo n > "$R/src/n.txt"; half 1 "worktree add" 2; PATH="$D/bin:$PATH" move one -- src; check "a worktree being created elsewhere does not stop the move" "0 A src/n.txt;" "$? $(staged one)"
new; echo n > "$R/src/n.txt"; half 1 "worktree add" 99; PATH="$D/bin:$PATH" move one -- src; check "and if it never ends, nothing is left" "1 " "$? $(linked one)"
for i in 1 2 3 4; do keep; echo mine > "$D/one/l.cfg"; echo z > "$R/src/z"; half $i "worktree list" $i; PATH="$D/bin:$PATH" move one --reuse -- src; check "listing $i fails once: the reused worktree stays" "0 A src/z; mine" "$? $(staged one) $(cat "$D/one/l.cfg")"
  keep; echo mine > "$D/one/l.cfg"; echo z > "$R/src/z"; half $i "worktree list" 99; PATH="$D/bin:$PATH" move one --reuse -- src; rc=$?; check "listings fail from $i on: it stays too" "yes mine" "$([ $i -gt 3 ] || [ $rc = 1 ] && echo yes) $(cat "$D/one/l.cfg")"; done
sub; echo n > "$R/src/n.txt"; move one -- src; echo theirs > "$D/one/src/m"; git -C "$D/one" add .; git -C "$D/one" commit -qm one; echo m > "$R/src/m"; echo z > "$R/src/z"; mkdir "$D/bin"; G="$(command -v git)"
printf '#!/bin/sh\ncase "$*" in *cherry-pick*) "%s" "$@"; rc=$?; echo mine >> "%s/one/other"; exit $rc;; esac\nexec "%s" "$@"\n' "$G" "$D" "$G" > "$D/bin/git"; chmod +x "$D/bin/git"
PATH="$D/bin:$PATH" move one --reuse -- src; check "undoing a failed merge keeps an edit made meanwhile" "2 mine  M other;" "$? $(tail -n 1 "$D/one/other") $(git -C "$D/one" status --porcelain | tr '\n' ';')"
# Another process checks out the same branch right before this run creates its worktree.
rival() { mkdir "$D/bin"; G="$(command -v git)"; printf '#!/bin/sh\ncase "$*" in "worktree add"*) "%s" worktree add -q "%s" one;; esac\nexec "%s" "$@"\n' "$G" "$D/$1" "$G" > "$D/bin/git"; chmod +x "$D/bin/git"; }
for p in other one; do for how in new reused; do keep; git -C "$R" worktree remove "$D/one"; [ $how = reused ] || git -C "$R" branch -q -D one; echo z > "$R/src/z"; rival $p
  PATH="$D/bin:$PATH" move one --reuse -- src; check "the worktree of another process stays, with its branch: $how, in $p" "1 one" "$? $(git -C "$D/$p" symbolic-ref --short HEAD 2>/dev/null)"; done; done
new; echo n > "$R/src/n.txt"; mkdir "$D/op"; printf '#!/bin/sh\nexit 1\n' > "$D/op/post-checkout"; chmod +x "$D/op/post-checkout"; git -C "$R" config core.hooksPath "$D/op"
move one -- src; check "a hook that refuses the new worktree leaves nothing behind" "1 0" "$? $(linked one)$(locks)"
new; echo n > "$R/src/n.txt"; move one -- src; check "the new worktree is not left locked" "0 0" "$? $(git -C "$R" worktree list --porcelain | grep -c ^locked)"
new; git -C "$R" worktree add -q -b w "$D/w"; git -C "$R" config core.hooksPath "$D/w/h"; half 2 "worktree list" 99; (cd "$R" && PATH="$D/bin:$PATH" bash "$ST" hooks) >/dev/null 2>&1; check "hooks never answers 'none' without the list" 1 $?
new; git init -q -b main "$D/evil"; git -C "$D/evil" commit -q --allow-empty -m evil; git -C "$R" config "remote.$P.url" "$D/evil"; echo n > "$R/src/n.txt"
move one -- src; check "a remote named like the URL does not replace it" "1 " "$? $(linked one)"
for b in --force -q -D @ HEAD; do new; echo n > "$R/src/n.txt"; move "$b" -- src; check "branch named $b is refused before any change" "1 main" "$? $(git -C "$R" for-each-ref --format='%(refname:short)' refs/heads | tr '\n' ' ' | sed 's/ $//')"; done
new; echo mark > "$R/.git/FETCH_HEAD"; echo n > "$R/src/n.txt"; move one -- src; check "FETCH_HEAD of the root stays" "0 mark" "$? $(cat "$R/.git/FETCH_HEAD")"
new; mv "$R" "$D/ro"$'\n'"ot"; R="$D/ro"$'\n'"ot"; echo n > "$R/src/n.txt"; w="$D/w"$'\n'"t"
for i in 1 2; do (cd "$R" && bash "$ST" move --url "$P" --base main --branch one --worktree "$w" --reuse -- src) >"$D/out" 2>&1 || break; git -C "$w" commit -qm "$i"; echo "$i" > "$R/src/$i"; done
check "line breaks in the root and worktree paths" "2 src/1" "$i $(git -C "$w" show --format= --name-only)"
new; echo n > "$R/src/n.txt"; mkdir "$D/real"; ln -s "$D/real" "$D/link"; (cd "$R" && bash "$ST" move --url "$P" --base main --branch one --worktree "$D/link/x/../w" -- src) >/dev/null 2>&1; rc=$?; git -C "$D/real/w" commit -qm one; echo z > "$R/src/z"
(cd "$R" && bash "$ST" move --url "$P" --base main --branch one --worktree "$D/real/w/" --reuse -- src) >/dev/null 2>&1; check "the same worktree under another spelling" "0 0 A src/z;" "$rc $? $(git -C "$D/real/w" diff --cached --name-status | tr '\t\n' ' ;')"

echo "hooks"
hooks() { (cd "$R" && bash "$ST" hooks) >"$D/out" 2>&1; }
new; hooks; check "none" 0 $?
new; git -C "$R" config core.hooksPath .githooks; hooks; check "relative path, folder only in the base" 3 $?
new; git -C "$R" config core.hooksPath "$R/h"; hooks; check "absolute path inside the repository" 3 $?
new; mkdir "$D/op"; git -C "$R" config core.hooksPath "$D/op"; hooks; check "operator path outside" 0 $?
late() { # the base brings .h/post-checkout, and core.hooksPath ($1) leads to it only once the worktree exists
  new; (cd "$P" && git checkout -q main && mkdir .h && printf '#!/bin/sh\necho ran > "%s/ran"\n' "$D" > .h/post-checkout && chmod +x .h/post-checkout && git add . && git commit -qm h && git checkout -q --detach)
  ln -s "$D/one" "$D/to-one"; mkdir "$D/b"; git -C "$R" config core.hooksPath "$D/$1"; echo n > "$R/src/n.txt"; }
for h in one/.h to-one/.h b/../one/.h one; do late "$h"; move one -- src; check "path inside the worktree to be created: $h" "3 no" "$? $([ -e "$D/ran" ] && echo ran || echo no)"; done
late one/.h; (cd "$R" && bash "$ST" hooks --worktree "$D/one") >/dev/null 2>&1; check "and 'hooks' sees it with --worktree" 3 $?
late one/.h; move one --hooks-trusted -- src; check "trusted, it runs" "0 ran" "$? $([ -e "$D/ran" ] && echo ran || echo no)"
new; git -C "$R" worktree add -q -b w "$D/w"$'\n'"t"; git -C "$R" config core.hooksPath "$D/w"$'\n'"t/h"; hooks; check "path inside a worktree with a line break" 3 $?
new; mkdir "$D/op"; printf '#!/bin/sh\necho ran > "%s/ran"\n' "$D" > "$D/op/post-checkout"; chmod +x "$D/op/post-checkout"; git -C "$R" config core.hooksPath "$D/op"; echo n > "$R/src/n.txt"
move one -- src; check "without trust the operator's hook runs" "0 ran" "$? $([ -e "$D/ran" ] && echo ran || echo no)"
refuse() { new; op="$D/op${2:-}"; mkdir "$op"; printf '#!/bin/sh\n[ "$1" = prepared ] || exit 0\n! grep -q "%s"\n' "$1" > "$op/reference-transaction"; chmod +x "$op/reference-transaction"; git -C "$R" config core.hooksPath "$op"; echo n > "$R/src/n.txt"; }
refuse refs/heads/one; move one -- src; check "and may refuse the branch" "1  1" "$? $(linked one) $(grep -c 'cannot create branch one' "$D/out")"
refuse refs/heads/one $'\n'; move one -- src; check "also from a folder whose name ends in a line break" "1  1" "$? $(linked one) $(grep -c 'cannot create branch one' "$D/out")"
refuse refs/git-cycle; (cd "$R" && bash "$ST" fetch --url "$P" --base main) >/dev/null 2>&1; check "or the publication base" "1 " "$? $(git -C "$R" for-each-ref refs/git-cycle)"
refuse ' 0000000000000000000000000000000000000000 refs/heads/one'; echo mine > "$D/one"; move one -- src; check "or the cleanup, and the branch is named" "1 1" "$? $(grep -c '^kept.*branch one' "$D/out")"
new; echo n > "$R/src/n.txt"; mkdir "$D/bin"; G="$(command -v git)"   # a repository hook that shows up after the check
printf '#!/bin/sh\ncase "$*" in *" fetch "*) printf "#!/bin/sh\\necho ran > %s/ran\\n" > "%s/.git/hooks/post-checkout"; chmod +x "%s/.git/hooks/post-checkout";; esac\nexec "%s" "$@"\n' "$D" "$R" "$R" "$G" > "$D/bin/git"; chmod +x "$D/bin/git"
PATH="$D/bin:$PATH" move one -- src; check "a repository hook that appears later does not" "0 no yes" "$? $([ -e "$D/ran" ] && echo ran || echo no) $([ -x "$R/.git/hooks/post-checkout" ] && echo yes)"
new; echo n > "$R/src/n.txt"; move one -- src; git -C "$D/one" commit -qm one; git -C "$R" config extensions.worktreeConfig true; mkdir "$D/op"; git -C "$D/one" config --worktree core.hooksPath "$D/op"; echo z > "$R/src/z"
move one --reuse -- src; check "another operator folder in the reused worktree stops" "2 " "$? $(staged one)"; git -C "$R" config core.hooksPath "$D/op"; move one --reuse -- src; check "and the same one goes" "0 A src/z;" "$? $(staged one)"
git -C "$D/one" commit -qm z; git -C "$D/one" config --worktree core.hooksPath "$D/op"$'\n'; echo y > "$R/src/y"; move one --reuse -- src; check "a line break at the end is another folder" "2 " "$? $(staged one)"
new; git -C "$R" config 'includeIf.onbranch:agent/**.path' extra; hooks; check "conditional include" 3 $?
new; printf '[includeIf "gitdir:~/x/"]\n\tpath = x.inc\n[core]\n\tfsmonitor = /opt/watch\n[filter "l"]\n\tclean = "\\"/opt/git lfs\\" clean"\n' > "$HOME/.gitconfig"; hooks; check "the operator's include, fsmonitor and quoted path" 0 $?; rm "$HOME/.gitconfig"
sub; git -C "$R/lib" config filter.q.clean ./q; hooks; check "program in a submodule's configuration" 3 $?
sub; git -C "$R/lib" config core.hooksPath "$R/lib/h"; (cd "$R/lib" && bash "$ST" hooks) >/dev/null 2>&1; check "path inside the checkout, when the root is a submodule" 3 $?
new; git -C "$R" config core.fsmonitor ./m; echo > "$D/cfg"; (cd "$R" && GIT_CONFIG="$D/cfg" bash "$ST" hooks) >/dev/null 2>&1; check "GIT_CONFIG does not blind the check" 3 $?
new; git -C "$R" config core.fsmonitor ./m; hooks; check "fsmonitor program" 3 $?
new; git -C "$R" config core.fsmonitor true; hooks; check "built-in fsmonitor" 0 $?
for k in filter.x.clean filter.x.process merge.x.driver hook.x.command; do new; git -C "$R" config $k ./tool; hooks; check "$k" 3 $?; done
new; git config --file "$HOME/.gitconfig" filter.lfs.clean 'git-lfs clean -- %f'; hooks; check "operator filter" 0 $?
git config --file "$HOME/.gitconfig" filter.y.clean 'tools/y %f'; hooks; check "global filter with a relative program" 3 $?; rm "$HOME/.gitconfig"
new; echo n > "$R/src/n.txt"; move one -- src; git -C "$D/one" commit -qm one; git -C "$R" config extensions.worktreeConfig true
printf '#!/bin/sh\necho ran > "%s/ran"\n' "$D" > "$D/m"; chmod +x "$D/m"; git -C "$D/one" config --worktree core.fsmonitor "$D/m"; echo z > "$R/src/z"
move one --reuse -- src; check "program set only in the reused worktree" "3 no" "$? $([ -e "$D/ran" ] && echo ran || echo no)"
new; for h in post-index-change reference-transaction post-checkout; do printf '#!/bin/sh\necho ran >> "%s/ran"\n' "$D" > "$R/.git/hooks/$h"; chmod +x "$R/.git/hooks/$h"; done
echo n > "$R/src/n.txt"; move one -- src; check "move refuses before any hook runs" "3 no" "$? $([ -e "$D/ran" ] && echo ran || echo no)"
move one --hooks-trusted -- src; check "trusted repository runs them" "0 ran" "$? $([ -e "$D/ran" ] && echo ran || echo no)"

echo "$pass passed, $fail failed"; [ "$fail" -eq 0 ]
