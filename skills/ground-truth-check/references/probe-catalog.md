# Probe catalog: safe probes per claim type

Used by step 3 of the skill. Each probe is read-only. Run git with optional locks off
(`--no-optional-locks`, `-c core.fsmonitor=false`) so a probe never rewrites the index
of a checkout someone else is using. A probe that fails or cannot run gives
`UNVERIFIABLE`, never `MATCH`.

## Paths, branches and worktrees

A branch, a worktree registration and a directory are three different facts. Prove
each one separately.

| Claim | Probe | MATCH only when |
|---|---|---|
| "branch `<b>` exists" | `git -C <repo> rev-parse --verify --quiet refs/heads/<b>` (or `refs/remotes/origin/<b>`) | the ref resolves |
| "worktree for `<b>` is active" | `git -C <repo> worktree list --porcelain` | a `worktree` entry has `branch refs/heads/<b>` **and** the path exists |
| "directory `<path>` is the worktree" | `test -d <path> && git -C <path> rev-parse --show-toplevel` | the toplevel equals `<path>` |
| "worktree is clean" | `git -C <path> status --porcelain --untracked-files=all --ignored` | output empty (ignored files count) |
| "base is `origin/main` @ `<sha>`" | `git -C <repo> merge-base HEAD origin/main` and `rev-parse origin/main` | both equal `<sha>`; state that `origin/main` is the last fetched value |

A registered worktree whose path is gone is `DRIFT` (`prunable` in the porcelain output).
A branch with no worktree is not an "active worktree".

## "Already implemented"

| Claim | Probe | MATCH only when |
|---|---|---|
| "feature X is on `<ref>`" | `git -C <repo> show <ref>:<path>` or `git grep -n <symbol> <ref> -- <path>` | the content at the ref does what the claim says |
| "PR merged" | the host's PR view (state + merge commit) and `git branch -r --contains <merge-sha>` | state is merged and the commit is on the target |
| "tests pass" | only after the resource gate returns `full` or `light`: re-run the scoped test now, cite rc and count. With `read-only` or `unavailable`, do not run it | rc 0 on the current tree; not run ⇒ `UNVERIFIABLE` |

Never infer from a file name, a branch name or a commit subject. A squash merge leaves no
branch ancestry: compare content, not `rev-list`.

## External effects

| Claim | Probe | MATCH only when |
|---|---|---|
| "comment / message sent" | the receipt: returned ID or URL, then a read of that ID | the object exists with the expected content |
| "ticket created / transitioned" | read the ticket by key | key, state and fields match |
| "nothing was posted" | search the target by author and time window (from the action's start to now); the session marker only reinforces the search | search ran over that author and window and returned nothing (a failed search is `UNVERIFIABLE`) |

No receipt ⇒ `UNVERIFIABLE`. An external write that returned an error or timed out does
**not** prove it did not run: it stays `UNVERIFIABLE` until the receipt or a read of the
target (or its SSOT) reconciles it, and it is never retried blindly.
`[X] done` without a receipt or an observed state is withdrawn.

## Executor capability (before delegating)

| Claim | Probe | Result |
|---|---|---|
| "executor can run git / read SHAs" | the executor's declared tool list | no shell ⇒ it cannot attest git state, SHAs or rc |
| "executor can write" | declared tools; an authorized harmless write test, if any | without the test: `declarada, não exercida` |
| "channel is available" | one harmless read call on that channel | a failed call ⇒ use the declared fallback chain |

A read-only scout supplies the **content** it read; the parent runs git, computes SHAs
and re-runs the proofs. A role title does not prove a tool.

## Resources

| Claim | Probe | Result |
|---|---|---|
| "machine has room for heavy work" | `bin/resource-gate.py --contract <contract>` | posture `full` only; `light` forbids heavy work |
| "disk is free, so go" | none: a free-disk reading alone never releases the gate | `UNVERIFIABLE` until the gate answers |

## Recording

Each probe goes in the ledger `evidência` column verbatim (command or receipt ID) with
the UTC time, so the next agent can re-run it instead of trusting the row.
