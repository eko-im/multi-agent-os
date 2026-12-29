#!/usr/bin/env bash
# run-tests.test.sh — behavior tests for bin/run-tests.sh.
# Builds throwaway test folders and manifests; never runs the real suite.
# Run: bash bin/tests/run-tests.test.sh
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
RUNNER="$HERE/../run-tests.sh"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

pass=0; fail=0
ok() { pass=$((pass+1)); printf '  ok   %s\n' "$1"; }
no() { fail=$((fail+1)); printf '  FAIL %s\n       %s\n' "$1" "$2"; }
eq()  { [ "$2" = "$3" ] && ok "$1" || no "$1" "expected [$2] got [$3]"; }
has() { case "$3" in *"$2"*) ok "$1" ;; *) no "$1" "missing [$2]" ;; esac; }
hasnt() { case "$3" in *"$2"*) no "$1" "unexpected [$2]" ;; *) ok "$1" ;; esac; }

# fixture: a new test folder with one passing blocking test.
fixture() {
  T="$(mktemp -d "$WORK/case.XXXXXX")"
  mkdir "$T/tests"
  add good.test.sh 'exit 0'
  echo 'run 0 good.test.sh' > "$T/manifest"
}
add()  { mkdir -p "$(dirname "$T/tests/$1")"; printf '%s\n' "$2" > "$T/tests/$1"; }
line() { printf '%s\n' "$1" >> "$T/manifest"; }
# The names that the runner lets the manifest mark as `observe`.
OBSERVED="$(bash -c "$(awk '/^OBSERVE_ALLOWED=\(/ {f=1} f {print} f && /\)/ {exit}' "$RUNNER")"'
  [ "${#OBSERVE_ALLOWED[@]}" -eq 0 ] || printf "%s\n" "${OBSERVE_ALLOWED[@]}"' | sort)"
# run: sets OUT and RC.
run() { OUT="$(TESTS_DIR="$T/tests" TESTS_MANIFEST="$T/manifest" bash "$RUNNER" "$@" 2>&1)"; RC=$?; }

echo "manifest check"
fixture; run --check
eq  "valid manifest passes" 0 "$RC"
has "check counts the tests" "Manifest OK: 1 tests." "$OUT"

fixture; add good.test.sh 'touch "$(dirname "$0")/../ran"'; run --check
[ ! -e "$T/ran" ] && ok "--check runs no test" || no "--check runs no test" "the test ran"

fixture; add new.test.sh 'exit 0'; run
eq  "unlisted test is refused" 1 "$RC"
has "unlisted test is named" "not in manifest: new.test.sh" "$OUT"
hasnt "nothing runs after a bad manifest" "::group::" "$OUT"

fixture; add sub/deep/data.json '{}'; run --check
has "unlisted file in a subfolder is refused" "not in manifest: sub/deep/data.json" "$OUT"

fixture; ln -s /nonexistent "$T/tests/link.test.sh"; run --check
has "unlisted symlink is refused" "not in manifest: link.test.sh" "$OUT"

fixture; add __pycache__/x.pyc ''; run --check
eq  "__pycache__ is ignored" 0 "$RC"

fixture; line 'run 0 gone.test.sh'; run --check
eq  "listed but missing is refused" 1 "$RC"
has "missing test is named" "listed but not found: gone.test.sh" "$OUT"

fixture; line 'run 0 good.test.sh'; run --check
has "double entry is refused" "listed twice: good.test.sh" "$OUT"

for bad in 'skip 0 good.test.sh' 'run x good.test.sh' 'run 0' 'run 0 good.test.sh extra'; do
  fixture; echo "$bad" > "$T/manifest"; run --check
  eq  "bad line is refused: $bad" 1 "$RC"
  has "bad line is reported: $bad" "bad manifest line" "$OUT"
done

fixture; printf 'run 0 last.test.sh' >> "$T/manifest"; add last.test.sh 'exit 0'; run --check
has "last line without a newline counts" "Manifest OK: 2 tests." "$OUT"

fixture; echo '# only a comment' > "$T/manifest"; rm "$T/tests/good.test.sh"; run
eq  "empty manifest is refused" 1 "$RC"
has "empty manifest is reported" "no tests in manifest" "$OUT"

fixture; rm "$T/manifest"; run
eq  "missing manifest exits 2" 2 "$RC"
fixture; run --chek
eq  "unknown option exits 2" 2 "$RC"

echo "observe and helper"
fixture; add new.test.sh 'exit 1'; line 'observe 1 new.test.sh'; run
eq  "new test cannot be observed" 1 "$RC"
has "observe refusal is explained" "new test must be 'run', not 'observe': new.test.sh" "$OUT"

for name in brand-new.test.sh locus.test.sh sub/brand-new.test.sh sub/deeper/test_brand_new.py \
  test-new.sh NEW_TEST.sh new_test.py new.test.py; do
  fixture; add "$name" 'exit 1'; line "helper 0 $name"; run
  eq  "test cannot be a helper: $name" 1 "$RC"
  has "helper refusal is explained: $name" "test file cannot be 'helper': $name" "$OUT"
done

fixture; add lib/common.sh 'exit 1'; line 'helper 0 lib/common.sh'; run
eq  "real helper is accepted" 0 "$RC"
hasnt "helper is not run" "lib/common.sh" "$OUT"

echo "results"
fixture; add bad.test.sh 'exit 3'; line 'run 0 bad.test.sh'; add z.test.sh 'exit 0'; line 'run 0 z.test.sh'; run
eq  "failed run test blocks" 1 "$RC"
has "failure shows the exit code" "::error::bad.test.sh failed (exit 3)" "$OUT"
has "later tests still run" "pass: z.test.sh" "$OUT"
has "summary counts" "Ran 3: 2 passed, 1 blocking failures, 0 observed failures." "$OUT"

# Any observed name works here, so promoting a test does not break this case.
name="$(grep -m1 '\.sh$' <<<"$OBSERVED")"
if [ -n "$name" ]; then
  fixture; add "$name" 'exit 1'; line "observe 2 $name"; run
  eq  "failed observed test does not block" 0 "$RC"
  has "observed failure is a warning" "::warning::$name failed (exit 1), not blocking yet" "$OUT"
fi

fixture; add slow.test.sh 'sleep 20'; line 'run 0 slow.test.sh'
export TEST_TIMEOUT=1; run; unset TEST_TIMEOUT
eq  "a hung test blocks" 1 "$RC"
has "timeout is reported" "::error::slow.test.sh failed (exit 124)" "$OUT"

fixture; add slow.py $'import sys, time\ntime.sleep(20)\nsys.exit(0)'; line 'run 0 slow.py'
export TEST_TIMEOUT=1; run; unset TEST_TIMEOUT
has "timeout also covers Python" "::error::slow.py failed (exit 124)" "$OUT"

fixture; add stdin.test.sh '[ -z "$(cat)" ]'; line 'run 0 stdin.test.sh'
add stdin.py $'import sys\nsys.exit(1 if sys.stdin.read() else 0)'; line 'run 0 stdin.py'
OUT="$(echo typed | TESTS_DIR="$T/tests" TESTS_MANIFEST="$T/manifest" bash "$RUNNER" 2>&1)"
has "tests get an empty stdin" "Ran 3: 3 passed" "$OUT"

fixture; add notes.txt 'x'; line 'run 0 notes.txt'; run
eq  "unknown file type blocks" 1 "$RC"

echo "python tests"
fixture; add test_main.py $'import sys\nif __name__ == "__main__":\n    sys.exit(1)'; line 'run 0 test_main.py'; run
eq  "failed Python test blocks" 1 "$RC"
has "Python test ran as a script" "::error::test_main.py failed (exit 1)" "$OUT"

fixture; add test_flat.py $'import sys\nsys.exit(0)'; line 'run 0 test_flat.py'; run
eq  "module-level sys.exit is accepted" 0 "$RC"

fixture; add test_idle.py $'def test_x():\n    assert False'; line 'run 0 test_idle.py'; run
eq  "Python test that never runs itself is refused" 1 "$RC"
has "idle Python test is explained" "does not run itself (no __main__ block): test_idle.py" "$OUT"

echo "this repository"
# The time limit ends the loop that a broken --check would start: it would run this file again.
OUT="$(cd "$HERE/../.." && env -u TESTS_DIR -u TESTS_MANIFEST timeout 10 bash bin/run-tests.sh --check 2>&1)"; RC=$?
eq  "bin/tests.manifest matches bin/tests" 0 "$RC"
[ "$RC" -eq 0 ] || printf '%s\n' "$OUT"
listed="$(awk '$1 == "observe" { print $3 }' "$HERE/../tests.manifest" | sort)"
eq  "OBSERVE_ALLOWED matches the observe lines" "$listed" "$OBSERVED"

printf '\n%d passed, %d failed\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
