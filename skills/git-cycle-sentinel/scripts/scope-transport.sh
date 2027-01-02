#!/usr/bin/env bash
# scope-transport.sh - move uncommitted scope files from the root checkout to the cycle worktree.
# The files and the index of the root checkout are never changed. Mechanics: references/mecanica.md §A8.
#
#   hooks                                    is a hook active that the repository may control?
#   fetch   --url U --base B                 refresh the publication base; prints its ref
#   move    --url U --base B --branch N --worktree W [--reuse] -- <pathspec>...
#   promote --branch N                       after the PR of branch N is confirmed MERGED
#
# fetch and move refuse to run while `hooks` reports one, unless --hooks-trusted is given.
# Run from the root checkout; pathspecs are relative to its top directory.
# Exit: 0 ok | 1 STOP-ERROR | 2 STOP-HITL (scope does not apply) | 3 repository hook active
#
# Local refs (never pushed):
#   refs/git-cycle/pub/<base>      publication base
#   refs/git-cycle/snap/<branch>   scope content already carried to that branch
#   refs/git-cycle/published       scope content already merged but still uncommitted in the root
# snap and published have the root HEAD as first parent and are ignored once that HEAD moves.
set -euo pipefail
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_COMMON_DIR GIT_PREFIX CDPATH

PUBLISHED=refs/git-cycle/published
tmp=""
trap '[ -z "$tmp" ] || rm -rf "$tmp"' EXIT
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

# Reads configuration only: no command here writes a ref or an index, so none of them runs a hook.
hooks_report() {
  local hp fsm dir f found=0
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
  [ "$found" -eq 0 ]
}

valid() { # a recorded snapshot only counts while the root HEAD is the one it was taken on
  local parent
  parent="$(git rev-parse -q --verify "$1^1" 2>/dev/null)" && [ "$parent" = "$head" ]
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
      hooks_report >&2 || { echo "repository hook active: apply the trust rule first" >&2; exit 3; }
    fi ;;
  promote) ;;
  *) die "usage: scope-transport.sh hooks|fetch|move|promote" ;;
esac

if [ "$cmd" = fetch ]; then fetch_base; echo "$pub"; exit 0; fi

[ -n "$branch" ] || die "$cmd needs --branch"
head="$(git rev-parse -q --verify 'HEAD^{commit}')" || die "the root checkout has no commit"
snap="refs/git-cycle/snap/$branch"
tmp="$(mktemp -d)"
idx="$tmp/index"

if [ "$cmd" = promote ]; then
  git rev-parse -q --verify "$snap" >/dev/null || { echo "nothing recorded for $branch"; exit 0; }
  if valid "$snap"; then
    from="$(git rev-parse -q --verify "$snap^2" || echo "$head")"
    old="$(git rev-parse -q --verify "$PUBLISHED" || true)"
    start="$head"; if valid "$PUBLISHED"; then start="$old"; fi
    GIT_INDEX_FILE="$idx" git read-tree "$start"
    git diff-tree -r -z --raw --no-renames "$from" "$snap" > "$tmp/raw"
    while IFS= read -r -d '' meta && IFS= read -r -d '' path; do
      read -r _ mode _ sha _ <<< "$meta"
      printf '%s %s\t%s\0' "$mode" "$sha" "$path"
    done < "$tmp/raw" > "$tmp/info"
    GIT_INDEX_FILE="$idx" git update-index -z --index-info < "$tmp/info"
    tree="$(GIT_INDEX_FILE="$idx" git write-tree)"
    new="$(internal commit-tree "$tree" -p "$head" -m published)"
    git update-ref "$PUBLISHED" "$new" "${old:-0000000000000000000000000000000000000000}" \
      || die "another cycle recorded at the same time; run promote again"
  fi
  git update-ref -d "$snap"
  echo "recorded as published: $branch"
  exit 0
fi

# --- move ---
[ -n "$wt" ] || die "move needs --worktree"
[ $# -gt 0 ] || die "move needs at least one pathspec after --"
fetch_base

reused=0
if git show-ref -q --verify "refs/heads/$branch"; then
  [ "$reuse" -eq 1 ] || die "branch $branch already exists; --reuse only if it belongs to this cycle"
  reused=1
  at="$(git worktree list --porcelain | awk -v b="branch refs/heads/$branch" '/^worktree /{w=substr($0,10)} $0==b{print w}')"
  if [ -n "$at" ]; then
    [ -d "$at" ] && [ -d "$wt" ] && [ "$(cd "$at" && pwd -P)" = "$(cd "$wt" && pwd -P)" ] \
      || die "branch $branch is checked out in another worktree"
  else
    git worktree add -q "$wt" "$branch" >&2 || die "cannot create the worktree"
  fi
else
  git worktree add -q -b "$branch" "$wt" "$pub" >&2 || die "cannot create the worktree"
fi

# What the destination already has: this branch's own snapshot, else what was published, else HEAD.
from="$head"
if [ "$reused" -eq 1 ] && valid "$snap"; then from="$(git rev-parse "$snap")"
elif valid "$PUBLISHED"; then from="$(git rev-parse "$PUBLISHED")"; fi

GIT_INDEX_FILE="$idx" git read-tree "$from"
GIT_INDEX_FILE="$tmp/head" git read-tree "$head"
for spec in "$@"; do
  GIT_INDEX_FILE="$idx" git add -A -- "$spec" 2>"$tmp/err" && continue
  # A deletion that was already carried matches nothing now, but still matches HEAD.
  if grep -q 'did not match any files' "$tmp/err" \
     && GIT_INDEX_FILE="$tmp/head" git ls-files --error-unmatch -- "$spec" >/dev/null 2>&1; then continue; fi
  cat "$tmp/err" >&2; die "cannot read scope: $spec"
done
tree="$(GIT_INDEX_FILE="$idx" git write-tree)"

if [ "$tree" = "$(git rev-parse "$from^{tree}")" ]; then
  echo "no uncommitted change left to carry"
else
  [ -z "$(git -C "$wt" status --porcelain)" ] || hitl "the cycle worktree has uncommitted changes: $wt"
  pick="$(internal commit-tree "$tree" -p "$from" -m scope)"
  # Three-way merge by content: no patch text, so user diff/apply settings cannot redirect a path.
  if ! internal -C "$wt" -c rerere.enabled=false cherry-pick --no-commit -X no-renames "$pick" >&2; then
    git -C "$wt" reset -q --hard HEAD   # the worktree was clean: this only undoes the failed merge
    hitl "scope does not apply on the publication base"
  fi
  rm -f "$(git -C "$wt" rev-parse --path-format=absolute --git-path MERGE_MSG)"
fi

origin="$from"
if [ "$reused" -eq 1 ] && valid "$snap"; then origin="$(git rev-parse -q --verify "$snap^2" || echo "$head")"; fi
if [ "$origin" = "$head" ]; then new="$(internal commit-tree "$tree" -p "$head" -m snap)"
else new="$(internal commit-tree "$tree" -p "$head" -p "$origin" -m snap)"; fi
git update-ref "$snap" "$new"
echo "$pub"
