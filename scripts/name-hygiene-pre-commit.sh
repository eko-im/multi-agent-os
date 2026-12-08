#!/usr/bin/env bash
# scripts/name-hygiene-pre-commit.sh — OPTIONAL local pre-commit helper for check-name-hygiene.
#
# Nothing installs this: no CI job runs it and no hook is wired for anyone. A contributor who wants it
# opts in on their own clone, e.g.  ln -s ../../scripts/name-hygiene-pre-commit.sh .git/hooks/pre-commit
# (or calls it from an existing hook). It checks only the staged files, as staged (the index), so
# a partial `git add -p` or an unstaged edit cannot change the verdict.
#
# Default is advisory: it prints the findings (path, rule id, short hash; never the matched name) and
# exits 0. Set NAME_HYGIENE_BLOCK=1 to make findings fail the commit.
set -uo pipefail
ROOT="$(git rev-parse --show-toplevel)" || exit 0
CHECK="$ROOT/scripts/check-name-hygiene.py"
[ -f "$CHECK" ] || exit 0
command -v python3 >/dev/null 2>&1 || { echo "name-hygiene: python3 not found, skipped" >&2; exit 0; }

staged=()
while IFS= read -r -d '' f; do staged+=("$f"); done < <(git diff --cached --name-only --diff-filter=ACMR -z)
[ "${#staged[@]}" -gt 0 ] || exit 0

mode=(--report-only)
[ "${NAME_HYGIENE_BLOCK:-0}" = 1 ] && mode=()
python3 "$CHECK" --root "$ROOT" "${mode[@]}" --index --paths "${staged[@]}"
rc=$?
[ "$rc" -eq 2 ] && echo "name-hygiene: configuration error (see above); commit not blocked by it" >&2 && exit 0
exit "$rc"
