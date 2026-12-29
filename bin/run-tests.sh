#!/usr/bin/env bash
# run-tests.sh — single entry point for bin/tests. Run from the repository root.
#
#   bash bin/run-tests.sh           check the manifest, then run every listed test
#   bash bin/run-tests.sh --check   check the manifest only
#
# Manifest line: <run|observe|helper> <batch> <path relative to bin/tests>
#   run      a failure fails the job
#   observe  a failure is a warning; only for the tests in OBSERVE_ALLOWED
#   helper   a support file, not a test (batch 0)
# The batch number groups the observed tests that become `run` together.
#
# Exit: 0 no blocking failure · 1 bad manifest or a blocking failure · 2 missing input or bad usage
set -uo pipefail

DIR=${TESTS_DIR:-bin/tests}
MANIFEST=${TESTS_MANIFEST:-bin/tests.manifest}

# Tests that existed before this runner and were not in CI. Only remove names, never add one.
# run-tests.test.sh checks that this list and the `observe` lines of the manifest are the same.
OBSERVE_ALLOWED=(
  artifact-registry.test.sh atomize-and-route.test.sh check-layer-purity.test.sh
  cmux-concierge.test.sh harness-mcp-sync.test.sh locus.test.sh scorecard-next-model.test.sh
  scorecard-select-model.test.sh spawn-continuation-name.test.sh sync-agentic-tools.test.sh
  test_conflict_checker.py test_work_compass.py test_work_state.py verdict-at-head.test.sh
)

case "${1:-}" in
  ''|--check) ;;
  *) echo "usage: bash bin/run-tests.sh [--check]" >&2; exit 2 ;;
esac
[ -d "$DIR" ] && [ -f "$MANIFEST" ] || { echo "ERROR: missing $DIR or $MANIFEST" >&2; exit 2; }

errors=0
fail() { echo "ERROR: $*"; errors=$((errors+1)); }

declare -A state_of
order=()
while read -r state batch name extra <&3 || [ -n "${state:-}" ]; do
  case "${state:-}" in ''|'#'*) continue ;; esac
  [[ "$state" =~ ^(run|observe|helper)$ && "$batch" =~ ^[0-9]+$ && -n "$name" && -z "$extra" ]] \
    || { fail "bad manifest line: $state $batch $name $extra"; continue; }
  [ -z "${state_of[$name]:-}" ] || { fail "listed twice: $name"; continue; }
  [ -f "$DIR/$name" ] || fail "listed but not found: $name"
  if [ "$state" = observe ] && [[ " ${OBSERVE_ALLOWED[*]} " != *" $name "* ]]; then
    fail "new test must be 'run', not 'observe': $name"
  fi
  # A file with "test" in its name always runs: marking it 'helper' would drop it silently.
  if [ "$state" = helper ]; then
    case "${name##*/}" in
      *[Tt][Ee][Ss][Tt]*) fail "test file cannot be 'helper': $name" ;;
    esac
  fi
  # Python tests run as scripts. One that only defines tests would exit 0 without running them.
  # This looks for a __main__ block or a top-level exit; it cannot tell what the block does.
  if [ "$state" != helper ] && [[ "$name" = *.py ]] && [ -f "$DIR/$name" ] \
     && ! grep -Eq "^(if __name__ == ['\"]__main__['\"]|sys\.exit\(|raise SystemExit)" "$DIR/$name"; then
    fail "Python test does not run itself (no __main__ block): $name"
  fi
  state_of[$name]=$state
  [ "$state" = helper ] || order+=("$name")
done 3< "$MANIFEST"

# Every file in the test folder must be listed, whatever its name.
while IFS= read -r -d '' file; do
  name=${file#"$DIR"/}
  [ -n "${state_of[$name]:-}" ] || fail "not in manifest: $name"
done < <(find "$DIR" -name __pycache__ -prune -o ! -type d -print0)

[ "${#order[@]}" -gt 0 ] || fail "no tests in manifest"
[ "$errors" -eq 0 ] || { echo "Manifest check failed ($errors)."; exit 1; }
[ "${1:-}" = "--check" ] && { echo "Manifest OK: ${#order[@]} tests."; exit 0; }

blocking=0 observed=0 passed=0
for name in "${order[@]}"; do
  echo "::group::$name (${state_of[$name]})"
  case "$name" in
    *.sh) timeout -k 10 "${TEST_TIMEOUT:-300}" bash "$DIR/$name" </dev/null ;;
    # Not pytest: some of these files count failures themselves and report them only through
    # their own exit code, so pytest shows green on a failed check.
    *.py) PYTHONDONTWRITEBYTECODE=1 timeout -k 10 "${TEST_TIMEOUT:-300}" python3 "$DIR/$name" </dev/null ;;
    *) echo "no runner for this file type"; false ;;
  esac
  rc=$?
  echo "::endgroup::"
  if [ "$rc" -eq 0 ]; then passed=$((passed+1)); echo "pass: $name"
  elif [ "${state_of[$name]}" = run ]; then blocking=$((blocking+1)); echo "::error::$name failed (exit $rc)"
  else observed=$((observed+1)); echo "::warning::$name failed (exit $rc), not blocking yet"
  fi
done

echo "Ran ${#order[@]}: $passed passed, $blocking blocking failures, $observed observed failures."
[ "$blocking" -eq 0 ]
