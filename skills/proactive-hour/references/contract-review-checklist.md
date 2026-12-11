# Contract review checklist (`proactive-hour` and the pulse family)

Rules a pull request answers in its own description when it changes the contract of `proactive-hour`
or of a pulse ([`pulse-contract.md`](pulse-contract.md), [`operations.md`](operations.md), the
prompt templates). Each rule states when it applies; outside its scope, one line says so.

## E2: invariant walk

- **When:** only when the PR creates or changes an id, a formula, a dedup key or a persisted hash.
  Docs, typos and tests are out of scope.
- **What:** the PR brings a table with one row per life-cycle event: new ACT (new session), upgrade
  (the script SHA changes), second installation on the same host, another host or harness, and
  restart or reinstall. For each event it says **stable** or **changes**, and whether that is expected.

| Event | Stable or changes | Expected? |
|---|---|---|
| New ACT (new session) | | |
| Upgrade (script SHA changes) | | |
| Second installation on the same host | | |
| Another host or harness | | |
| Restart or reinstall | | |

- **Exact definition:** one line with the inputs, the separator, the normalization and an example
  (with its hash when the value is a hash).
- **Pin:** if the change touches the script, the pin follows the pin rule in `operations.md`.

## E2b: before-and-after count

- **When:** a new detector or heuristic, and any change to the criterion or to the set of items of an
  existing detector. A refactor with no effect on detection is out of scope.
- **What:** the PR shows the count before and after, **in aggregate numbers only** (counts per
  category). No titles, ids, paths, excerpts or names of people.
- **Sample:** the sample stays local: no client data, no third-party prototype, and it is not sent to
  an external provider. If the real sample cannot be used safely, the PR says so and uses a
  representative synthetic sample, with the limitation written down.
- **Trivial PR:** declares "no effect on detection".
