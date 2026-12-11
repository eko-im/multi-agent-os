# Checkout custody: preserve before remediating

Opened by step 4 of the skill when a checkout the next action touches is dirty, off its
default branch or divergent. Rule: **detect, preserve, remediate only with authorization**.

## 1. Detect (read-only)

```bash
git -C <repo> -c core.fsmonitor=false --no-optional-locks status --porcelain=v1 \
  --untracked-files=all --ignored
git -C <repo> --no-optional-locks rev-parse --abbrev-ref HEAD
git -C <repo> --no-optional-locks rev-list --left-right --count HEAD...@{upstream}
git -C <repo> --no-optional-locks worktree list --porcelain
```

- Plain `status --porcelain` does **not** show ignored files, and `git worktree remove`
  deletes them with the directory. Always add `--ignored` before judging a checkout clean.
- Record each path's plane: staged (`X` column), unstaged (`Y` column), untracked (`??`),
  ignored (`!!`).

## 2. Ownership

- An owner is known only by explicit attribution or a verifiable record (a ticket, a
  commit author on the same branch, a lock file naming the session).
- **Unknown owner ⇒ do not touch.** Report the paths and stop. A guess is not ownership.

## 3. Preserve (only with authorization, before any remediation)

All copies go **outside the repo**, to a durable `<backup-dir>` (never a session or temp
directory that is cleaned on exit). Diffs and copies may contain secrets: never print or
publish them.

```bash
B=<backup-dir>/<repo-name>-$(date -u +%Y%m%dT%H%M%SZ); mkdir -p "$B"
git -C <repo> diff --cached --binary > "$B/staged.patch"
git -C <repo> diff --binary          > "$B/unstaged.patch"
# untracked (??) AND ignored (!!): copy ONLY the paths attributed to this owner,
# one by one, never a blind glob; create the parent directory first
mkdir -p "$B/untracked/$(dirname -- <attributed-path>)"
cp -p -- <repo>/<attributed-path> "$B/untracked/<attributed-path>"
( cd "$B" && find . -type f ! -name SHA256SUMS -print0 | xargs -0 shasum -a 256 > SHA256SUMS )
```

Ignored files (`!!`) are work too: `git worktree remove` and `git clean -x` delete them.
An attributed ignored path is copied and checked with `cmp` like an untracked one. An
unattributed ignored path needs **the owner's decision before any removal** of it or of
its checkout; do not copy, delete or call it regenerable on your own.

Verify before trusting the backup:

```bash
( cd "$B" && shasum -a 256 -c SHA256SUMS )                     # checksums
cmp <repo>/<attributed-path> "$B/untracked/<attributed-path>"   # byte for byte, per path
# reverse-apply-check only a non-empty patch: git apply rejects an empty one (rc 128)
test -s "$B/staged.patch"   && git -C <repo> apply --check --reverse --cached "$B/staged.patch"
test -s "$B/unstaged.patch" && git -C <repo> apply --check --reverse "$B/unstaged.patch"
```

- Reverse-apply-check runs against the plane the patch came from. An empty patch is a
  valid snapshot of an unchanged plane; the check is skipped because `git apply` rejects
  empty input (rc 128). Confirm with `git diff --cached --quiet` / `git diff --quiet`.
- A failed check on a non-empty patch means the snapshot is not faithful: stop.
- Submodules, binary files and unusual names (spaces, newlines, leading dashes) need a
  specific check, not a glob.

## 4. Ref survival before any switch

Before `switch`, `checkout` or any move of HEAD, prove the current tip lives in a
durable ref **other than the branch you are leaving** (that branch moves or disappears
with the remediation, so it does not count):

```bash
tip=$(git -C <repo> rev-parse HEAD)
cur=$(git -C <repo> symbolic-ref -q HEAD)   # empty when HEAD is detached
git -C <repo> for-each-ref --contains "$tip" --format='%(refname)' \
  | awk -v cur="$cur" '$0 != cur'
```

`for-each-ref` never lists `HEAD`; with a detached HEAD `cur` is empty and any ref counts.

No other ref contains the tip ⇒ do not switch. Recommend creating a named ref with the
owner's authorization instead.

## 5. Divergence

Ahead and behind at once is **reported, not fixed**:

```bash
git -C <repo> merge-base HEAD @{upstream}
git -C <repo> log --oneline --left-right HEAD...@{upstream}
```

Report the ancestry and, where useful, whether the content already exists upstream.
No pull, merge, rebase or reset. Partial containment is reported as partial.

## 6. What this reference never does

- No `stash` of everything, `clean`, `reset --hard`, `checkout -- .` or forced removal.
- No restore of paths that were not authorized.
- No guess of an owner, a destination or a default branch.

Restoring later: apply only the authorized patches and copies, then compare
`status --porcelain --untracked-files=all --ignored` with the snapshot.
