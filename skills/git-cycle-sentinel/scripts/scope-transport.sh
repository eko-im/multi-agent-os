#!/usr/bin/env bash
# scope-transport.sh - move uncommitted scope files from the root checkout to the cycle worktree.
# The files and the index of the root checkout are never changed. Mechanics: references/mecanica.md §A8.
#
#   hooks                                    may git run a program the repository controls?
#   fetch --url U --base B                   refresh the publication base; prints its ref
#   move  --url U --base B --branch N --worktree W [--reuse] -- <pathspec>...
#
# fetch and move refuse to run while `hooks` reports something, unless --hooks-trusted is given.
# Run from the root checkout; pathspecs are relative to its top directory.
# Exit: 0 ok | 1 STOP-ERROR | 2 STOP-HITL (needs a person) | 3 repository program active
#
# Local refs (never pushed):
#   refs/git-cycle/pub/<base>          publication base
#   refs/worktree/git-cycle/carried    what this checkout held each time `move` ran
#   refs/worktree/git-cycle/staged     in the cycle worktree: what `move` left staged there
# "carried" never means "published". A carried version only becomes the starting point of a later
# move when it is found in the history of the branch that move targets, and only while the root HEAD
# is the one it was recorded on.
set -euo pipefail
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_COMMON_DIR GIT_PREFIX CDPATH
unset GIT_LITERAL_PATHSPECS GIT_GLOB_PATHSPECS GIT_NOGLOB_PATHSPECS GIT_ICASE_PATHSPECS

CARRIED=refs/worktree/git-cycle/carried
STAGED=refs/worktree/git-cycle/staged
tmp=""
created=""
cleanup() { # a failed move leaves no temporary file and no half-made branch behind
  local rc=$? at
  if [ "$rc" -ne 0 ] && [ -n "$created" ]; then
    at="$(worktree_of "$created")"
    # Never forced: a worktree holding anything unexpected stays, with its branch.
    if [ -z "$at" ] || git worktree remove "$at" >/dev/null 2>&1; then
      git update-ref -d "refs/heads/$created" "$target" >/dev/null 2>&1 || true
    else echo "kept, could not be removed cleanly: branch $created, worktree $at" >&2; fi
  fi
  [ -z "$tmp" ] || rm -rf "$tmp"
}
trap cleanup EXIT
die()  { echo "STOP-ERROR: $*" >&2; exit 1; }
hitl() { echo "STOP-HITL: $*" >&2; exit 2; }

# Snapshots are internal objects, never published, so they carry a neutral identity.
internal() {
  GIT_AUTHOR_NAME=git-cycle GIT_AUTHOR_EMAIL=git-cycle@invalid \
  GIT_COMMITTER_NAME=git-cycle GIT_COMMITTER_EMAIL=git-cycle@invalid git "$@"
}

inside_repo() { # $1 = absolute path; true when it lies in any worktree of this repository
  local p="$1" w wp
  [ -d "$p" ] && p="$(cd "$p" && pwd -P)"
  while IFS= read -r w; do
    w="${w#worktree }"; wp="$w"
    [ -d "$w" ] && wp="$(cd "$w" && pwd -P)"
    case "$p/" in "$w"/*|"$wp"/*) return 0 ;; esac
  done < <(git worktree list --porcelain | grep '^worktree ')
  return 1
}

worktree_of() { # path of the worktree that has branch $1 checked out
  git worktree list --porcelain | awk -v b="branch refs/heads/$1" '/^worktree /{w=substr($0,10)} $0==b{print w}'
}

# Reads configuration only: no command here writes a ref or an index, so none of them runs a hook.
hooks_report() {
  local hp fsm dir f scope item key value found=0
  fsm="$(git config --get core.fsmonitor || true)"
  case "$(printf '%s' "$fsm" | tr '[:upper:]' '[:lower:]')" in
    ""|true|false|yes|no|on|off|0|1) ;;
    *) echo "core.fsmonitor runs a program: $fsm"; found=1 ;;
  esac
  if hp="$(git config --type=path --get core.hooksPath)" && [ -n "$hp" ]; then
    case "$hp" in
      /*) if inside_repo "$hp"; then echo "core.hooksPath inside the repository: $hp"; found=1; fi ;;
      # Resolved in each worktree: the folder may be missing here and come with the base.
      *)  echo "core.hooksPath relative, resolved inside each worktree: $hp"; found=1 ;;
    esac
  else
    dir="$(git rev-parse --git-path hooks)"
    for f in "$dir"/*; do
      case "$f" in *.sample) continue ;; esac
      if [ -f "$f" ] && [ -x "$f" ]; then echo "installed hook: $f"; found=1; fi
    done
  fi
  # Filters, merge drivers and configured hooks are programs too. Global ones belong to the operator,
  # unless the program is a relative path, which resolves inside the checkout.
  while IFS= read -r -d '' scope && IFS= read -r -d '' item; do
    key="${item%%$'\n'*}"; value="${item#*$'\n'}"
    case "$scope" in local|worktree) ;; *) case "${value%% *}" in /*|"~"*) continue ;; */*) ;; *) continue ;; esac ;; esac
    [ -z "$value" ] || { echo "$key runs a program: $value"; found=1; }
  done < <(git config --show-scope -z --get-regexp '^(filter\..*\.(clean|smudge|process)|merge\..*\.driver|hook\..*\.command)$' || true)
  [ "$found" -eq 0 ]
}

fetch_base() {
  git fetch -q --no-tags "$url" "+refs/heads/$base:$pub" 2>/dev/null \
    || die "cannot read base '$base' from the publication remote"
}

cmd="${1:-}"; [ $# -gt 0 ] && shift
url="" base="" branch="" wt="" reuse=0 trusted=0
while [ $# -gt 0 ]; do
  case "$1" in
    --url|--base|--branch|--worktree)
      [ $# -ge 2 ] && [ -n "$2" ] || die "$1 needs a value"
      case "$1" in --url) url="$2" ;; --base) base="$2" ;; --branch) branch="$2" ;; *) wt="$2" ;; esac
      shift 2 ;;
    --reuse) reuse=1; shift ;;
    --hooks-trusted) trusted=1; shift ;;
    --) shift; break ;;
    *) die "unknown argument: $1" ;;
  esac
done
case "$url" in -*) die "invalid --url" ;; esac
[ -z "$base" ]   || git check-ref-format "refs/heads/$base"   || die "invalid --base"
[ -z "$branch" ] || git check-ref-format "refs/heads/$branch" || die "invalid --branch"
case "$wt" in ""|/*) ;; *) wt="$PWD/$wt" ;; esac

top="$(git rev-parse --show-toplevel 2>/dev/null)" || die "not inside a git checkout"
cd "$top"
pub="refs/git-cycle/pub/$base"

case "$cmd" in
  hooks) hooks_report || exit 3; exit 0 ;;
  fetch|move)
    [ -n "$url" ] && [ -n "$base" ] || die "$cmd needs --url and --base"
    if [ "$trusted" -eq 0 ]; then
      hooks_report >&2 || { echo "repository program active: apply the trust rule first" >&2; exit 3; }
    fi ;;
  *) die "usage: scope-transport.sh hooks|fetch|move" ;;
esac

if [ "$cmd" = fetch ]; then fetch_base; echo "$pub"; exit 0; fi

# --- move ---
[ -n "$branch" ] || die "move needs --branch"
[ -n "$wt" ] || die "move needs --worktree"
[ $# -gt 0 ] || die "move needs at least one pathspec after --"
head="$(git rev-parse -q --verify 'HEAD^{commit}')" || die "the root checkout has no commit"
none="0 $(printf '%s' "$head" | tr '0-9a-f' '0')"
tmp="$(mktemp -d)"
with() { local i="$1"; shift; GIT_INDEX_FILE="$tmp/$i" git "$@"; }
entry() { # "<mode> <object>" of path $2 in tree $1, or $none when absent
  local mode type id _
  read -r mode type id _ < <(git --literal-pathspecs ls-tree -z "$1" -- "$2" | tr '\0' '\n') || true
  case "${type:-tree}" in tree) echo "$none" ;; *) echo "$mode $id" ;; esac
}
put() { printf '%s\t%s\0' "$3" "$2" | with "$1" update-index -z --index-info; } # index, path, entry

fetch_base
reused=0 target="$(git rev-parse "$pub")"
if git show-ref -q --verify "refs/heads/$branch"; then
  [ "$reuse" -eq 1 ] || die "branch $branch already exists; --reuse only if it belongs to this cycle"
  reused=1 target="$(git rev-parse "refs/heads/$branch")"
  at="$(worktree_of "$branch")"
  if [ -n "$at" ]; then
    [ -d "$at" ] && [ -d "$wt" ] && [ "$(cd "$at" && pwd -P)" = "$(cd "$wt" && pwd -P)" ] \
      || die "branch $branch is checked out in another worktree"
  fi
fi

# 1. What the root holds for the scope. Read before anything is created, in a temporary index.
with now read-tree "$head"
with now add -A -- "$@" 2>"$tmp/err" || { cat "$tmp/err" >&2; die "cannot read the scope"; }
git ls-files -v -z | while IFS= read -r -d '' line; do   # skip-worktree (S) and assume-unchanged (lowercase)
  case "$line" in S*|[a-z]*) printf '%s\n' "${line#* }" ;; esac
done > "$tmp/hidden"
with now diff-index --cached -r -z --raw --no-abbrev --no-renames "$head" -- > "$tmp/changed"
while IFS= read -r -d '' meta && IFS= read -r -d '' path; do
  read -r oldmode newmode oldid _ <<< "${meta#:}"
  if [ "$newmode" = 160000 ] && [ "$oldmode" = 000000 ]; then
    echo "left out (another repository or worktree): $path" >&2
  elif [ -s "$tmp/hidden" ] && grep -Fxq -- "$path" "$tmp/hidden"; then
    # Absent from disk is the normal state of a sparse checkout: nothing worth a notice.
    if [ -e "$path" ] || [ -L "$path" ]; then echo "left out (hidden from git status in the root): $path" >&2; fi
  else continue; fi
  printf '%s %s\t%s\0' "$oldmode" "$oldid" "$path"
done < "$tmp/changed" > "$tmp/restore"
with now update-index -z --index-info < "$tmp/restore"
now="$(with now write-tree)"
git ls-files -c -i --exclude-standard -z -- "$@" > "$tmp/ignored"
while IFS= read -r -d '' path; do
  [ "$(entry "$now" "$path")" != "$none" ] || echo "left out (ignored by git, staged by hand in the root): $path" >&2
done < "$tmp/ignored"

# 2. Where each file starts from: the root HEAD, or the version this checkout already published to
#    the target. Proof of publication is the target's own history, never the record alone.
records="" r="$(git rev-parse -q --verify "$CARRIED" || true)" last=""
if [ -n "$r" ] && [ "$(git rev-parse "$r^1")" = "$head" ]; then last="$r"; else r=""; fi
while [ -n "$r" ]; do
  records="$records $r"
  r="$(git rev-parse -q --verify "$r^2" || true)"
done
published() { # newest carried version of path $1 found in the target's history; empty when none
  local c e h; h="$(entry "$head" "$1")"
  for c in $(git rev-list --full-history "$head..$target" -- ":(top,literal)$1"); do entry "$c" "$1"; done > "$tmp/history"
  for c in $records; do
    e="$(entry "$c" "$1")"
    if [ "$e" != "$h" ] && grep -Fxq -- "$e" "$tmp/history"; then echo "$e"; return; fi
  done
}
content() { git cat-file blob "${1#* }" > "$2"; }
undoes() { # true when root content $4 may be dropping published lines instead of editing them
  local e n; for e in "$1" "$2" "$3" "$4"; do case "$e" in 100*) ;; *) return 1 ;; esac; done
  n=0; for e in "$1" "$2" "$3" "$4"; do n=$((n+1)); content "$e" "$tmp/v$n"; done
  git merge-file -p "$tmp/v3" "$tmp/v1" "$tmp/v4" > "$tmp/from-head" 2>/dev/null || return 1
  git merge-file -p "$tmp/v3" "$tmp/v2" "$tmp/v4" > "$tmp/from-pub" 2>/dev/null || return 1
  ! cmp -s "$tmp/from-head" "$tmp/from-pub"
}
with start read-tree "$head"
if [ -n "$records" ]; then
  git diff-tree -r -z --no-renames --name-only "$head" "$now" > "$tmp/changed"
  while IFS= read -r -d '' path; do
    p="$(published "$path")"; [ -n "$p" ] || continue
    w="$(entry "$now" "$path")"
    if [ "$w" != "$p" ] && undoes "$(entry "$head" "$path")" "$p" "$(entry "$target" "$path")" "$w"; then
      hitl "the root no longer has lines already published in $path: cleanup or reversal?"
    fi
    put start "$path" "$p"
  done < "$tmp/changed"
  : > "$tmp/seen"
  for r in $records; do
    with rec read-tree "$r"
    { with rec ls-files -z -- "$@"; with now ls-files -z -- "$@"; } | tr '\0' '\n' > "$tmp/inscope"
    git diff-tree -r -z --no-renames --name-only "$head" "$r" > "$tmp/changed"
    while IFS= read -r -d '' path; do
      [ "$(entry "$now" "$path")" = "$(entry "$head" "$path")" ] || continue
      grep -Fxq -- "$path" "$tmp/inscope" || continue
      if grep -Fxq -- "$path" "$tmp/seen"; then continue; fi
      printf '%s\n' "$path" >> "$tmp/seen"
      [ -z "$(published "$path")" ] \
        || hitl "the root is back to its old commit in $path, already published: cleanup or reversal?"
    done < "$tmp/changed"
  done
fi
start="$(with start write-tree)"

# 3. The cycle worktree.
if [ "$reused" -eq 0 ]; then
  # Two steps, so that cleanup only ever removes a branch this run created.
  git branch --no-track "$branch" "$target" >&2 || die "cannot create branch $branch"
  created="$branch"
  git worktree add -q "$wt" "$branch" >&2 || die "cannot create the worktree"
elif [ -z "$at" ]; then
  git worktree add -q "$wt" "$branch" >&2 || die "cannot create the worktree"
fi

# 4. Three-way merge by content: no patch text, so user diff/apply settings cannot redirect a path.
if [ "$now" = "$start" ]; then
  echo "no uncommitted change left to carry" >&2
elif [ -n "$(git -C "$wt" status --porcelain)" ]; then
  # Same root content, still staged exactly as an earlier move left it: nothing to repeat.
  s="$(git -C "$wt" rev-parse -q --verify "$STAGED" || true)"
  [ -n "$s" ] && [ "$(git log -1 --format=%s "$s")" = "$now" ] && git -C "$wt" diff --no-ext-diff --no-textconv --quiet \
    && [ -z "$(git -C "$wt" ls-files --others --exclude-standard)" ] \
    && [ "$(git -C "$wt" write-tree)" = "$(git rev-parse "$s^{tree}")" ] \
    || hitl "the cycle worktree has other uncommitted changes: $wt"
  echo "already staged" >&2
else
  base_commit="$(internal commit-tree "$start" -p "$head" -m start)"
  pick="$(internal commit-tree "$now" -p "$base_commit" -m scope)"
  if ! internal -C "$wt" -c rerere.enabled=false cherry-pick --no-commit -X no-renames "$pick" >&2; then
    git -C "$wt" reset -q --hard HEAD   # the worktree was clean: this only undoes the failed merge
    hitl "the scope does not apply on the target"
  fi
  rm -f "$(git -C "$wt" rev-parse --path-format=absolute --git-path MERGE_MSG)"
  s="$(internal commit-tree "$(git -C "$wt" write-tree)" -m "$now")"
  git -C "$wt" update-ref "$STAGED" "$s"
  if [ -n "$last" ]; then r="$(internal commit-tree "$now" -p "$head" -p "$last" -m carried)"
  else r="$(internal commit-tree "$now" -p "$head" -m carried)"; fi
  # Without the record the next cycle on the same file may stop, but never drops or reverts anything.
  git update-ref "$CARRIED" "$r" || echo "warning: this move was not recorded" >&2
fi
created=""
echo "$pub"
