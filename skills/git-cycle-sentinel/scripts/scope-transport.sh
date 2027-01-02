#!/usr/bin/env bash
# scope-transport.sh - move uncommitted scope files from the root checkout to the cycle worktree.
# The files and the index of the root checkout are never changed. Mechanics: references/mecanica.md §A8.
#
#   hooks [--worktree W]                     may git run a program the repository controls?
#   fetch --url U --base B                   refresh the publication base; prints its ref
#   move  --url U --base B --branch N --worktree W [--reuse] -- <pathspec>...
#
# fetch and move refuse to run while `hooks` reports something, unless --hooks-trusted is given.
# Without that option they also run with fsmonitor off and with the hooks folder that passed the check,
# the operator's own, pinned: none of the operator's hooks is skipped.
# Run from the root checkout; pathspecs are relative to its top directory. Needs git 2.36.
# Exit: 0 ok | 1 STOP-ERROR | 2 STOP-HITL (needs a person) | 3 repository program active
#
# Local refs (never pushed):
#   refs/git-cycle/pub/<id>/<base>     publication base; <id> is the hash of --url
#   refs/worktree/git-cycle/carried    what this checkout held each time `move` ran
#   refs/worktree/git-cycle/staged     in the cycle worktree: what `move` left staged there
# "carried" never means "published". A carried version only becomes the starting point of a later
# move when it is found in the history of the branch that move targets, and only while the root HEAD
# is the one it was recorded on.
set -euo pipefail
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_COMMON_DIR GIT_PREFIX CDPATH
unset GIT_CONFIG GIT_NAMESPACE GIT_ATTR_SOURCE GIT_SHALLOW_FILE
unset GIT_LITERAL_PATHSPECS GIT_GLOB_PATHSPECS GIT_NOGLOB_PATHSPECS GIT_ICASE_PATHSPECS

CARRIED=refs/worktree/git-cycle/carried
STAGED=refs/worktree/git-cycle/staged
tmp=""
adding=""    # branch whose worktree this run is creating
made=""      # path of that worktree, once it exists
created=""   # branch this run is creating
lock="" token=""
cleanup() { # a failed or interrupted move leaves no temporary file and nothing half-made behind
  local at="" unknown=""
  trap '' HUP INT TERM; trap - EXIT
  # Only the worktree this run made, known by the token it was created with: another process may have
  # checked out the same branch meanwhile.
  if [ -n "$made" ]; then at="$made"; elif [ -n "$adding" ]; then worktree_with "locked $token" || unknown=1; fi
  [ -z "$at" ] || again worktree unlock "$at" || true
  # Never forced: a worktree holding anything unexpected stays, with its branch.
  if [ -n "$unknown" ] || { [ -n "$at" ] && ! again worktree remove "$at"; }; then
    echo "kept, could not be removed cleanly: branch $adding, worktree ${at:-$wt}" >&2
  elif [ -n "$created" ] && { ! worktree_with "branch refs/heads/$created" || [ -n "$at" ]; }; then
    echo "kept, in use by another worktree: branch $created${at:+, worktree $at}" >&2
  elif [ -n "$created" ]; then
    git update-ref -d "refs/heads/$created" "$target" >/dev/null 2>&1 \
      || ! git show-ref -q --verify "refs/heads/$created" || echo "kept, could not be removed: branch $created" >&2
  fi
  [ -z "$tmp" ] || rm -rf "$tmp"
  # Last, and only the lock this run wrote.
  if [ -n "$lock" ] && [ "$(cat "$lock" 2>/dev/null)" = "$token" ]; then rm -f "$lock"; fi
}
trap cleanup EXIT
# Cleaned up inside the signal's own trap: bash may drop an EXIT trap that starts because of Ctrl-C.
trap 'cleanup; exit 129' HUP; trap 'cleanup; exit 130' INT; trap 'cleanup; exit 143' TERM
die()  { echo "STOP-ERROR: $*" >&2; exit 1; }
hitl() { echo "STOP-HITL: $*" >&2; exit 2; }

# Snapshots are internal objects, never published, so they carry a neutral identity.
internal() {
  GIT_AUTHOR_NAME=git-cycle GIT_AUTHOR_EMAIL=git-cycle@invalid \
  GIT_COMMITTER_NAME=git-cycle GIT_COMMITTER_EMAIL=git-cycle@invalid git "$@"
}

physical() { # sets "real" to absolute path $1 without links or "..", even when it does not exist yet
  local rest="$1/" part link links=0
  real=""
  while [ -n "$rest" ]; do
    part="${rest%%/*}"; rest="${rest#*/}"
    case "$part" in ""|.) continue ;; ..) real="${real%/*}"; continue ;; esac
    if [ -L "$real/$part" ] && [ "$links" -lt 40 ]; then
      links=$((links+1)); link="$(readlink "$real/$part"; echo /)"   # the "/" keeps a final line break
      link="${link%??}"; case "$link" in /*) real="" ;; esac
      rest="$link/$rest"
    else real="$real/$part"; fi
  done
}

within() { # is $1 folder $2, or below it? Also compares the folders themselves, for disks that ignore case
  local p="$1"
  case "$p/" in "$2"/*) return 0 ;; esac
  while [ -n "$p" ]; do
    [ ! "$p" -ef "$2" ] || return 0
    p="${p%/*}"
  done
  return 1
}

# While another process creates a worktree, git may find its record half-written and fail. That passes in
# an instant, so these try again; an answer that never comes is an error, never "there is no such worktree".
worktrees() { # lists them with -z, closed by "end" when the list is complete
  local _
  for _ in 1 2 3 4 5 6 7 8; do
    if git worktree list --porcelain -z 2>/dev/null; then printf 'end\0'; return 0; fi
    sleep 0.1
  done
  return 1
}
again() { # git "$@", up to three times
  local _
  for _ in 1 2 3; do
    if git "$@" >/dev/null 2>&1; then return 0; fi
    sleep 0.1
  done
  return 1
}
add_worktree() { # of branch $1, locked with this run's token, which git writes before anything else
  local _
  for _ in 1 2 3 4 5 6 7 8; do
    if git worktree add -q --lock --reason "$token" "$wt" "$1" > "$tmp/err" 2>&1; then cat "$tmp/err" >&2; return 0; fi
    grep -q '/commondir' "$tmp/err" || break
    sleep 0.1
  done
  cat "$tmp/err" >&2; return 1
}

inside_repo() { # true when absolute path $1 lies in a worktree of this repository, or in the one to create
  local p w real end=""
  physical "$1"; p="$real"
  physical "$PWD"; if within "$p" "$real"; then return 0; fi   # the list below misses it in a submodule
  if [ -n "$wt" ]; then physical "$wt"; if within "$p" "$real"; then return 0; fi; fi
  while IFS= read -r -d '' w; do
    case "$w" in end) end=1; continue ;; "worktree "*) ;; *) continue ;; esac
    physical "${w#worktree }"
    if within "$p" "$real"; then return 0; fi
  done < <(worktrees)
  [ -n "$end" ] || die "cannot list the worktrees"
  return 1
}

worktree_with() { # sets "at" to the path of the worktree whose record has line $1; fails when it cannot tell
  local line w="" end=""
  at=""
  while IFS= read -r -d '' line; do
    case "$line" in end) end=1 ;; "worktree "*) w="${line#worktree }" ;; "$1") at="$w" ;; esac
  done < <(worktrees)
  [ -n "$end" ]
}

submodule() { # is $1 a checked-out submodule: a repository of its own, with no link on the way to it?
  local up here real
  [ -e "$1/.git" ] || return 1
  physical "$PWD"; here="$real"; physical "$here/$1"
  [ "$real" = "$here/$1" ] && up="$(git -C "./$1" rev-parse --show-cdup 2>/dev/null)" && [ -z "$up" ]
}

configured_hooks() { # sets "hooks_path" to the configured hooks folder, empty when there is none
  hooks_path=""   # read with -z: $(...) would drop a line break at the end of the name
  IFS= read -r -d '' hooks_path < <(git config --type=path -z --get core.hooksPath) || true
}

# Reads configuration only: no command here writes a ref or an index, so none of them runs a hook.
hooks_report() {
  local hp dir f scope item key value first found=0
  configured_hooks; hp="$hooks_path"
  if [ -n "$hp" ]; then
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
  # Filters, merge drivers, configured hooks and fsmonitor are programs too. Global ones belong to the
  # operator, unless the program is a relative path, which resolves inside the checkout.
  while IFS= read -r -d '' scope && IFS= read -r -d '' item; do
    case "$item" in *$'\n'?*) key="${item%%$'\n'*}"; value="${item#*$'\n'}" ;; *) continue ;; esac
    case "$key" in
      includeif.*) case "$scope" in local|worktree) echo "$key depends on the branch or folder, so it cannot be checked"; found=1 ;; esac; continue ;;
      core.fsmonitor) case "$(printf '%s' "$value" | tr '[:upper:]' '[:lower:]')" in true|false|yes|no|on|off|0|1) continue ;; esac ;;
    esac
    read -r first _ <<< "$value" || true; first="${first#[\"\']}"
    case "$scope" in local|worktree) ;; *) case "$first" in /*|"~"*) continue ;; */*) ;; *) continue ;; esac ;; esac
    echo "$key runs a program: $value"; found=1
  done < <(git config --show-scope -z --get-regexp '^(core\.fsmonitor|filter\..*\.(clean|smudge|process)|merge\..*\.driver|hook\..*\.command|includeif\..*\.path)$' || true)
  # Reading the scope makes git run "status" inside each submodule, with the submodule's own configuration.
  while IFS= read -r -d '' item; do
    f="${item#*$'\t'}"
    case "$item" in "160000 "*) ;; *) continue ;; esac
    if submodule "$f" && ! (cd "./$f" && hooks_report); then echo "in submodule: $f"; found=1; fi
  done < <(git -c core.fsmonitor=false ls-files -s -z)
  [ "$found" -eq 0 ]
}

fetch_base() {
  local key err old
  for key in url uploadpack vcs; do   # git would take the URL for the name of that remote
    if git config --get-all "remote.$url.$key" >/dev/null; then die "the configuration has a remote named like --url"; fi
  done
  # Only the base: no submodule (it has hooks of its own), no housekeeping, and the root's FETCH_HEAD stays.
  for _ in 1 2 3 4 5 6 7 8; do
    err="$(LC_ALL=C git -c gc.auto=0 -c maintenance.auto=false fetch -q --no-tags --no-recurse-submodules \
      --no-write-fetch-head "$url" "+refs/heads/$base:$pub" 2>&1)" && return 0
    case "$err" in
      *"conflicting branches"*|*"cannot create"*)   # "release" kept from before, now "release/1": both are only copies
        while IFS= read -r old; do
          [ "$old" != "$pub" ] || continue
          case "$old/" in "$pub"/*) git update-ref -d "$old" 2>/dev/null || true ;; esac
          case "$pub/" in "$old"/*) git update-ref -d "$old" 2>/dev/null || true ;; esac
        done < <(git for-each-ref --format='%(refname)' "${pub%"/$base"}") ;;
      *"cannot lock ref"*|*"incorrect old value"*|*/commondir*) ;;   # another move is at work in this repository
      *) break ;;
    esac
    sleep 0.2
  done
  die "cannot read base '$base' from the publication remote"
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
case "$branch" in -*|@|HEAD) die "invalid --branch" ;; esac   # git would read these as something else
case "$wt" in ""|/*) ;; *) wt="$PWD/$wt" ;; esac

[ "$(git rev-parse --is-inside-work-tree 2>/dev/null)" = true ] || die "not inside a git checkout"
up="$(git rev-parse --show-cdup)"; cd -P "./$up"   # -P: the current folder may be a link into the checkout
worktrees >/dev/null || die "cannot list the worktrees: git 2.36 or newer is needed"
# One folder per destination: a move to another --url never rewrites the base this one starts from.
pub="refs/git-cycle/pub/$(printf '%s' "$url" | git hash-object --stdin)/$base"

case "$cmd" in
  hooks) hooks_report || exit 3; exit 0 ;;
  fetch|move)
    [ -n "$url" ] && [ -n "$base" ] || die "$cmd needs --url and --base"
    if [ "$trusted" -eq 0 ]; then
      blocked() { echo "repository program active: apply the trust rule first" >&2; exit 3; }
      hooks_report >&2 || blocked
      if [ "$cmd" = move ] && [ "$reuse" -eq 1 ] && [ -n "$branch" ]; then   # it may have its own configuration
        worktree_with "branch refs/heads/$branch" || die "cannot list the worktrees"
        if [ -d "$at" ]; then
          (cd "$at" && hooks_report) >&2 || blocked
          (root="$hooks_path"; cd "$at" && configured_hooks && [ "$hooks_path" = "$root" ]) \
            || hitl "the cycle worktree uses another hooks folder than the root: $at"
        fi
      fi
      # Second barrier, in case the report missed something: no fsmonitor, and no hook but the operator's.
      n="${GIT_CONFIG_COUNT:-0}"
      export "GIT_CONFIG_KEY_$n=core.hooksPath" "GIT_CONFIG_VALUE_$n=${hooks_path:-/dev/null}"
      export "GIT_CONFIG_KEY_$((n+1))=core.fsmonitor" "GIT_CONFIG_VALUE_$((n+1))=false" GIT_CONFIG_COUNT=$((n+2))
    fi ;;
  *) die "usage: scope-transport.sh hooks|fetch|move" ;;
esac

if [ "$cmd" = fetch ]; then fetch_base; echo "$pub"; exit 0; fi

# --- move ---
[ -n "$branch" ] || die "move needs --branch"
[ -n "$wt" ] || die "move needs --worktree"
[ $# -gt 0 ] || die "move needs at least one pathspec after --"
head="$(git rev-parse -q --verify 'HEAD^{commit}')" || die "the root checkout has no commit"
none="000000 $(printf '%s' "$head" | tr '0-9a-f' '0')"
# Inside the git folder, never in TMPDIR: that one may lie in the scope and be carried along.
own="$(git rev-parse --path-format=absolute --git-common-dir)/git-cycle"; mkdir -p "$own"
tmp="$own/tmp.$$.$RANDOM$RANDOM"   # named before it exists, so that an interruption always finds it
(umask 077; mkdir "$tmp") || { tmp=""; die "cannot create a temporary folder in $own"; }
with() { local i="$1"; shift; GIT_INDEX_FILE="$tmp/$i" git "$@"; }
# The tables below hold one path per line, as git itself writes it: a name with a line break, a control
# character, a quote or a backslash comes quoted, so no two names look alike and git reads it back.
quoted() { git -c core.quotePath=false "$@"; }
raw() { quoted diff-tree -r --raw --no-abbrev --no-renames --ignore-submodules=none --no-commit-id "$@"; } # ":meta<TAB>path"

# One move at a time per branch: between the clean-worktree check and the reset after a failed merge,
# another move would lose what it had staged. Created only if absent (set -C), so two runs cannot both get it.
token="$$ ${tmp##*/}"
lock="$own/$(printf '%s' "$branch" | git hash-object --stdin).lock"
if ! (trap '' HUP INT TERM; set -C; exec 3> "$lock" || exit 1   # from here on the file is this run's
      echo "$token" >&3; [ "$(cat "$lock")" = "$token" ] || { rm -f "$lock"; exit 1; }) 2>/dev/null; then
  [ -e "$lock" ] || die "cannot lock branch $branch, nothing was changed: $lock"
  holder="$(cat "$lock" 2>/dev/null || true)"
  die "another move is using branch $branch (process ${holder%% *}), nothing was changed: run again when it ends; if that process is gone, delete $lock"
fi

fetch_base
reused=0 at="" stale="" target="$(git rev-parse "$pub")"
if git show-ref -q --verify "refs/heads/$branch"; then
  [ "$reuse" -eq 1 ] || die "branch $branch already exists; --reuse only if it belongs to this cycle"
  reused=1 target="$(git rev-parse "refs/heads/$branch")"
  worktree_with "branch refs/heads/$branch" || die "cannot list the worktrees"
  if [ -n "$at" ]; then
    physical "$at"; p="$real"; physical "$wt"
    [ "$at" -ef "$wt" ] || [ "$p" = "$real" ] || die "branch $branch is checked out in another worktree"
    if [ ! -d "$at" ]; then stale="$at" at=""; fi   # its folder was deleted by hand: only the registration is left
  fi
fi

# 1. What the root holds for the scope. Read before anything is created, in a temporary index.
[ -z "$(git ls-files -u -- "$@")" ] || hitl "the scope has an unresolved merge conflict in the root"
case "$(LC_ALL=C git ls-files -o --exclude-standard -- "$@" 2>&1 >/dev/null)" in
  *"could not open directory"*) die "a folder in the scope cannot be read" ;;
esac
with now read-tree "$head"
# Removed from the index but still on disk ("git rm --cached"): the root stopped versioning it, often because
# it holds a secret. It stays at HEAD and out of the move, marked so that "add" never even reads its content.
staged_as() { # is file $1 in the index under another case? Only on a disk that ignores case
  local other
  for other in ${added[@]+"${added[@]}"}; do
    if [ "${#other}" -eq "${#1}" ] && [ "$other" -ef "$1" ]; then return 0; fi
  done
  return 1
}
behind_link() { # what lies behind a link is not in this checkout
  local d="$1"
  while [[ "$d" == */* ]]; do d="${d%/*}"; [ ! -L "$d" ] || return 0; done
  return 1
}
added=()
if [ "$(git config --type=bool core.ignorecase || true)" = true ]; then
  git diff-index --cached -r -z --name-only --no-renames --diff-filter=A "$head" -- > "$tmp/added"
  while IFS= read -r -d '' path; do added+=("$path"); done < "$tmp/added"
fi
git diff-index --cached -r -z --raw --no-abbrev --no-renames --ignore-submodules=none --ita-visible-in-index --diff-filter=D "$head" -- "$@" > "$tmp/dropped"
while IFS= read -r -d '' meta && IFS= read -r -d '' path; do
  read -r oldmode _ oldid _ <<< "${meta#:}"
  if [ "$oldmode" = 160000 ]; then [ -e "$path/.git" ] || continue
  else [ -f "$path" ] || [ -L "$path" ] || continue; fi
  if behind_link "$path" || staged_as "$path"; then continue; fi
  echo "left out (removed only from the index in the root): $path" >&2
  printf '%s\0' "$path" >&3
  printf '%s %s\t%s\0' "$oldmode" "$oldid" "$path"
done < "$tmp/dropped" 3> "$tmp/unversioned" > "$tmp/unversioned-entries"
with now update-index --assume-unchanged -z --stdin < "$tmp/unversioned"
with now add -A -- "$@" 2>"$tmp/err" || { cat "$tmp/err" >&2; die "cannot read the scope"; }
git ls-files -v -s -z | while IFS= read -r -d '' line; do   # skip-worktree (S) and assume-unchanged (lowercase)
  case "$line" in S*|[[:lower:]]*) printf '%s\0' "${line#* }" ;; esac
done > "$tmp/hidden"
cat "$tmp/unversioned-entries" >> "$tmp/hidden"
with hid update-index -z --index-info < "$tmp/hidden"   # an index, so that any file name is looked up exactly
# "out": what stays in the root. Never carried, and never read below as something the root dropped.
# One quoted name per line, without the quotes; a final "/" stands for everything under that folder.
with hid -c core.quotePath=false ls-files | LC_ALL=C sed 's/^"\(.*\)"$/\1/' > "$tmp/out"
nested() { # is path $1, quoted as $2, inside another repository or worktree that sits in this checkout?
  local d="" q="" rest="$1" name="$2"
  while [[ "$rest" == */* ]]; do   # from the top folder down
    d="$d${rest%%/*}" q="$q${name%%/*}" rest="${rest#*/}" name="${name#*/}"
    [ ! -L "$d" ] || return 1      # what lies behind a link is not in this checkout
    if [ -f "$d/.git" ] || [ -e "$d/.git/HEAD" ]; then printf '%s/\n' "$q" >> "$tmp/out"; return 0; fi
    d="$d/" q="$q/"
  done
  return 1
}
with now diff-index --cached -r -z --raw --no-abbrev --no-renames --ignore-submodules=none "$head" -- > "$tmp/changed"
with now -c core.quotePath=false diff-index --cached -r --raw --no-abbrev --no-renames --ignore-submodules=none "$head" -- > "$tmp/changed-quoted"
while IFS= read -r -d '' meta && IFS= read -r -d '' path && IFS= read -r name <&4; do # same order in both lists
  read -r oldmode newmode oldid _ <<< "${meta#:}"
  name="${name#*$'\t'}"; case "$name" in \"*) name="${name#?}"; name="${name%?}" ;; esac
  if [ "$newmode" = 160000 ] && [ "$oldmode" != 160000 ]; then
    printf '%s\n%s/\n' "$name" "$name" >> "$tmp/out"
    echo "left out (another repository or worktree): $path" >&2
  elif nested "$path" "$name"; then
    echo "left out (inside another repository or worktree): $path" >&2
  elif [ -s "$tmp/hidden" ] && with hid rev-parse -q --verify ":0:$path" >/dev/null; then
    # Absent from disk is the normal state of a sparse checkout: nothing worth a notice.
    if [ -e "$path" ] || [ -L "$path" ]; then echo "left out (hidden from git status in the root): $path" >&2; fi
  else continue; fi
  printf '%s %s\t%s\0' "$oldmode" "$oldid" "$path"
done < "$tmp/changed" 4< "$tmp/changed-quoted" > "$tmp/restore"
with now update-index -z --index-info < "$tmp/restore"
with now ls-files -s -z -- "$@" | while IFS= read -r -d '' line; do
  path="${line#*$'\t'}"; case "$line" in "160000 "*) ;; *) continue ;; esac
  if submodule "$path" && [ -n "$(git -C "./$path" status --porcelain 2>/dev/null)" ]; then
    echo "left out (uncommitted changes inside a submodule): $path" >&2
  fi
done
now="$(with now write-tree)"
with now -c core.quotePath=false ls-files -- "$@" > "$tmp/inscope"
quoted ls-files -c -i --exclude-standard -- "$@" > "$tmp/ignored"
LC_ALL=C awk 'N {in_now[$0]; next} !($0 in in_now) {print "left out (ignored by git, staged by hand in the root): " $0}' \
  N=1 "$tmp/inscope" N=0 "$tmp/ignored" >&2
# 2. Where each file starts from: the root HEAD, or the version this checkout already published to
#    the target. Proof of publication is the target's own history, never the record alone.
r="$(git rev-parse -q --verify "$CARRIED" || true)"
if [ -n "$r" ] && [ "$(git rev-parse "$r^1")" != "$head" ]; then r=""; fi
: > "$tmp/carried"
while [ -n "$r" ]; do # newest first
  raw "$head" "$r" >> "$tmp/carried"
  with rec read-tree "$r"; with rec -c core.quotePath=false ls-files -- "$@" >> "$tmp/inscope"
  r="$(git rev-parse -q --verify "$r^2" || true)"
done
: > "$tmp/published"
if [ -s "$tmp/carried" ]; then
  git rev-list "$head..$target" | raw --stdin -m --root > "$tmp/history"
  raw "$head" "$target" > "$tmp/target"; raw "$head" "$now" > "$tmp/now-table"
  # One line per path whose carried version is in the target's history:
  # HEAD entry, published entry, target entry, root entry, in scope?, path.
  LC_ALL=C awk '
    function left_out(p,  n,i,d,part) {
      if (p ~ /^"/) p=substr(p,2,length(p)-2)
      if (p in out) return 1
      n=split(p,part,"/")
      for (i=1; i<n; i++) { d=d part[i] "/"; if (d in out) return 1 }
      return 0
    }
    F=="out" {out[$0]; next}
    F=="scope" {scope[$0]; next}
    {t=index($0,"\t"); path=substr($0,t+1); split(substr($0,2,t-2),m," "); old=m[1] " " m[3]; new=m[2] " " m[4]}
    F=="history" {seen[new "\t" path]; next}
    F=="target" {target[path]=new; next}
    F=="now" {now[path]=new; next}
    !(path in done) && ((new "\t" path) in seen) {
      done[path]
      if (left_out(path)) next
      print old "\t" new "\t" ((path in target)?target[path]:old) "\t" ((path in now)?now[path]:old) "\t" ((path in scope)?1:0) "\t" path
    }' F=out "$tmp/out" F=scope "$tmp/inscope" F=history "$tmp/history" F=target "$tmp/target" F=now "$tmp/now-table" F=carried "$tmp/carried" > "$tmp/published"
fi
# Does root entry $4 drop something published ($2, over HEAD $1) that the target still has ($3)?
# 0 yes | 1 no | 2 cannot tell
undoes() {
  local e n=0
  if [ "$2" = "$none" ]; then [ "$3" = "$none" ]; return; fi         # published as deleted, back with edits
  # Gone from the root, or replaced by another kind of file (the first two digits of the mode).
  if [ "${4:0:2}" != "${2:0:2}" ]; then [ "${3:0:2}" = "${2:0:2}" ]; return; fi
  for e in "$@"; do [ "$e" != "$none" ] || return 2; done
  if [ "${4%% *}" = "${1%% *}" ] && [ "${2%% *}" != "${1%% *}" ] && [ "${3%% *}" = "${2%% *}" ]; then return 0; fi  # mode
  for e in "$@"; do
    case "$e" in 100*) ;; *) return 2 ;; esac
    n=$((n+1)); git cat-file blob "${e#* }" > "$tmp/v$n" || die "cannot read a version of a published file"
  done
  # "kept" = the published version plus what the root changed over HEAD, that is, the root without its drops.
  # If carrying "kept" gives the target the same result as carrying the root, no drop reaches it.
  git merge-file -p --theirs "$tmp/v2" "$tmp/v1" "$tmp/v4" > "$tmp/kept" 2>/dev/null || return 2
  git merge-file -p "$tmp/v3" "$tmp/v2" "$tmp/v4" > "$tmp/with-root" 2>/dev/null || return 2
  git merge-file -p "$tmp/v3" "$tmp/v2" "$tmp/kept" > "$tmp/with-kept" 2>/dev/null || return 2
  ! cmp -s "$tmp/with-root" "$tmp/with-kept"
}
while IFS=$'\t' read -r h p t w inscope path; do
  if [ "$w" = "$h" ]; then
    [ "$inscope" = 1 ] && [ "$w" != "$t" ] || continue
    rc=0; undoes "$h" "$p" "$t" "$w" || rc=$?
    [ "$rc" -ne 1 ] || continue          # the target dropped it too
    if [ "$w" = "$none" ] && [ -n "$(printf '%s\n' "$path" | with now check-ignore --stdin 2>/dev/null)" ]; then
      echo "left out (now ignored by git): $path" >&2; continue
    fi
    hitl "the root is back to its old commit in $path, already published: cleanup or reversal?"
  fi
  if [ "$w" != "$p" ] && undoes "$h" "$p" "$t" "$w"; then
    hitl "the root no longer has content already published in $path: cleanup or reversal?"
  fi
  printf '%s\t%s\n' "$p" "$path" >&3
done < "$tmp/published" 3> "$tmp/start-entries"
with start read-tree "$head"
with start update-index --replace --index-info < "$tmp/start-entries"
start="$(with start write-tree)"

# 3. The cycle worktree.
if [ "$reused" -eq 0 ]; then
  # Branch first, on its own, so that cleanup only ever removes a branch this run created.
  created="$branch"
  git update-ref "refs/heads/$branch" "$target" "${none#* }" >&2 || { created=""; die "cannot create branch $branch"; }
fi
if [ -n "$stale" ]; then again worktree remove "$stale" || die "cannot drop the registration of $stale"; fi
if [ -z "$at" ]; then
  adding="$branch"
  add_worktree "$branch" || die "cannot create the worktree"
  worktree_with "locked $token" && [ -n "$at" ] || die "cannot list the worktrees"
  made="$at"; again worktree unlock "$made" || die "cannot unlock the new worktree"
fi

record() { # add this move on top of the newest record, even if another move in this root wrote one meanwhile
  local prev new _
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    prev="$(git rev-parse -q --verify "$CARRIED" || true)"
    if [ -n "$prev" ] && [ "$(git rev-parse "$prev^1")" = "$head" ]; then
      new="$(internal commit-tree "$now" -p "$head" -p "$prev" -m carried)"
    else new="$(internal commit-tree "$now" -p "$head" -m carried)"; fi
    git update-ref "$CARRIED" "$new" "${prev:-${none#* }}" 2>/dev/null && return 0
    sleep 0.1
  done
  return 1
}

# A reading that fails is not a clean worktree: the reset below would erase what it could not show.
state="$(git -C "$wt" status --porcelain --untracked-files=normal --ignore-submodules=none)" \
  && git -C "$wt" ls-files -v -z > "$tmp/flags" || die "cannot read the state of the cycle worktree: $wt"
# What "status" does not show would pass unnoticed, or be overwritten by the merge or by the reset when it
# fails. A skip-worktree file absent from disk is the normal state of a sparse checkout.
while IFS= read -r -d '' line; do
  path="${line#* }"
  case "$line" in
    [[:lower:]]*) hitl "the cycle worktree has a file marked assume-unchanged: $path, in $wt" ;;
    S*) if [ -e "$wt/$path" ] || [ -L "$wt/$path" ]; then hitl "the cycle worktree has a file marked skip-worktree: $path, in $wt"; fi ;;
  esac
done < "$tmp/flags"

# 4. Three-way merge by content: no patch text, so user diff/apply settings cannot redirect a path.
if [ -n "$state" ]; then
  # Same root content, still staged exactly as an earlier move left it: nothing to repeat.
  s="$(git -C "$wt" rev-parse -q --verify "$STAGED" || true)"
  [ -n "$s" ] && [ "$(git log -1 --format=%s "$s")" = "$now" ] && git -C "$wt" diff --no-ext-diff --no-textconv --ignore-submodules=none --quiet \
    && [ -z "$(git -C "$wt" ls-files --others --exclude-standard)" ] \
    && [ "$(git -C "$wt" write-tree)" = "$(git rev-parse "$s^{tree}")" ] \
    || hitl "the cycle worktree has other uncommitted changes: $wt"
  echo "already staged" >&2
elif [ "$now" = "$start" ]; then
  echo "no uncommitted change left to carry" >&2
else
  raw "$start" "$now" > "$tmp/carry"
  quoted -C "$wt" ls-files -o -i --exclude-standard > "$tmp/local"
  clash="$(LC_ALL=C awk '
    function core(p) { return p ~ /^"/ ? substr(p,2,length(p)-2) : p }
    F=="local" {p=core($0); file[p]; while (sub(/\/[^\/]*$/,"",p)) folder[p]; next}
    {p=core(substr($0,index($0,"\t")+1)); if (p in folder) {print p; exit}
     do if (p in file) {print p; exit} while (sub(/\/[^\/]*$/,"",p))}' F=local "$tmp/local" F=carry "$tmp/carry")"
  [ -z "$clash" ] || hitl "the cycle worktree has an ignored file in the way: $clash"
  base_commit="$(internal commit-tree "$start" -p "$head" -m start)"
  pick="$(internal commit-tree "$now" -p "$base_commit" -m scope)"
  if ! internal -C "$wt" -c rerere.enabled=false cherry-pick --no-commit -X no-renames "$pick" >&2; then
    # Undoes the failed merge as "cherry-pick --abort" does: an edit made meanwhile in another file stays.
    git -C "$wt" reset -q --merge HEAD >&2 || hitl "the scope does not apply on the target, and the failed merge is still in $wt"
    hitl "the scope does not apply on the target"
  fi
  rm -f "$(git -C "$wt" rev-parse --path-format=absolute --git-path MERGE_MSG)"
  s="$(internal commit-tree "$(git -C "$wt" write-tree)" -m "$now")"
  git -C "$wt" update-ref "$STAGED" "$s"
  # Without the record the next cycle on the same file may stop, but never drops or reverts anything.
  record || echo "warning: this move was not recorded" >&2
fi
adding="" made="" created=""
echo "$pub"
