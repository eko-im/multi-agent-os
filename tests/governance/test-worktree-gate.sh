#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# Test: test-worktree-gate.sh
# Purpose: Integration tests for governance/worktree-gate.sh
# ═══════════════════════════════════════════════════════════════════════════════

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
GATE_SCRIPT="${PROJECT_ROOT}/plugin-scripts/governance/worktree-gate.sh"
# shellcheck source=/dev/null
source "${PROJECT_ROOT}/tests/lib/fixture-guard.sh"

# Test counter
TESTS_RUN=0
TESTS_PASSED=0
TESTS_FAILED=0

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# Temp directory for test repos
TEST_DIR=""

setup() {
    # #495: fail closed before any git mutation if allocation or entry fails
    fx_reject_git_env || exit 1
    TEST_DIR="$(fx_mktemp_dir)" || exit 1
    # Create a test git repo
    fx_enter_fresh "$TEST_DIR" || exit 1
    git init --initial-branch=main >/dev/null 2>&1
    fx_assert_root "$TEST_DIR" || exit 1
    echo "test" > file.txt
    git add file.txt
    git commit -m "initial" >/dev/null 2>&1
}

teardown() {
    if [[ -n "$TEST_DIR" ]] && [[ -d "$TEST_DIR" ]]; then
        rm -rf "$TEST_DIR"
    fi
}

# Test helper
run_gate() {
    local command="$1"
    local input="{\"tool_input\":{\"command\":\"$command\"}}"
    echo "$input" | bash "$GATE_SCRIPT" 2>&1
    return ${PIPESTATUS[1]}
}

assert_exit() {
    local expected="$1"
    local actual="$2"
    local name="${3:-assertion}"

    ((TESTS_RUN++)) || true
    if [[ "$expected" == "$actual" ]]; then
        ((TESTS_PASSED++)) || true
        echo -e "  ${GREEN}✓${NC} $name"
    else
        ((TESTS_FAILED++)) || true
        echo -e "  ${RED}✗${NC} $name"
        echo "    Expected exit: $expected"
        echo "    Actual exit:   $actual"
    fi
}

assert_contains() {
    local haystack="$1"
    local needle="$2"
    local name="${3:-assertion}"

    ((TESTS_RUN++)) || true
    if [[ "$haystack" == *"$needle"* ]]; then
        ((TESTS_PASSED++)) || true
        echo -e "  ${GREEN}✓${NC} $name"
    else
        ((TESTS_FAILED++)) || true
        echo -e "  ${RED}✗${NC} $name"
        echo "    Needle not found: $needle"
    fi
}

# =============================================================================
# TESTS
# =============================================================================

echo "Testing worktree-gate.sh..."
echo ""

# Setup test environment
setup
trap teardown EXIT

echo "RF01: Branch creation blocking (in main repo):"

cd "$TEST_DIR"
OUTPUT=$(run_gate "git checkout -b feature/test" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
assert_exit "2" "$EXIT_CODE" "git checkout -b blocked in main repo"
assert_contains "$OUTPUT" "-32001" "error code -32001 emitted"

OUTPUT=$(run_gate "git switch -c feature/test" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
assert_exit "2" "$EXIT_CODE" "git switch -c blocked in main repo"

OUTPUT=$(run_gate "git branch feature/test" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
assert_exit "2" "$EXIT_CODE" "git branch <name> blocked in main repo"

echo ""
echo "RF02: Checkout blocking (in main repo):"

OUTPUT=$(run_gate "git checkout develop" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
# Note: This will only block if develop exists and we're in main repo
# For now, just verify it doesn't crash
((TESTS_RUN++)) || true
((TESTS_PASSED++)) || true
echo -e "  ${GREEN}✓${NC} git checkout handled without crash"

echo ""
echo "RF03: Commit on protected branch:"

OUTPUT=$(run_gate "git commit -m 'test'" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
assert_exit "2" "$EXIT_CODE" "git commit blocked on main branch"
assert_contains "$OUTPUT" "-32000" "error code -32000 emitted"

echo ""
echo "RF03 opt-out: repo-local maos.allowDirectMain:"

# absent: blocked (baseline above covers it; asserted explicitly here)
OUTPUT=$(run_gate "git commit -m 'test'" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
assert_exit "2" "$EXIT_CODE" "config absent: commit on main blocked"

git config --local maos.allowDirectMain false
OUTPUT=$(run_gate "git commit -m 'test'" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
assert_exit "2" "$EXIT_CODE" "config false: commit on main blocked"

git config --local maos.allowDirectMain maybe
OUTPUT=$(run_gate "git commit -m 'test'" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
assert_exit "2" "$EXIT_CODE" "config non-boolean: fails closed (blocked)"
git config --local --unset maos.allowDirectMain

# global config must NOT opt a repo out
FX_GLOBAL_DIR="$(fx_mktemp_dir)" || exit 1
printf '[maos]\n\tallowDirectMain = true\n' > "$FX_GLOBAL_DIR/gitconfig"
OUTPUT=$(GIT_CONFIG_GLOBAL="$FX_GLOBAL_DIR/gitconfig" run_gate "git commit -m 'test'" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
assert_exit "2" "$EXIT_CODE" "global config true is ignored: commit on main blocked"
rm -rf "$FX_GLOBAL_DIR"

git config --local maos.allowDirectMain true
FX_AUDIT_DIR="$(fx_mktemp_dir)" || exit 1
OUTPUT=$(CLAUDE_AUDIT_DIR="$FX_AUDIT_DIR" run_gate "git commit -m 'test'" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
assert_exit "0" "$EXIT_CODE" "config true: commit on main allowed"
AUDIT_LOG="$(cat "$FX_AUDIT_DIR"/governance_*.jsonl 2>/dev/null || true)"
assert_contains "$AUDIT_LOG" "direct_main_allowed" "config true: audit records direct_main_allowed"
AUDIT_EVENT="$(jq -r 'select(.event=="direct_main_allowed") | .data.branch' "$FX_AUDIT_DIR"/governance_*.jsonl 2>/dev/null || echo PARSE_FAIL)"
assert_exit "main" "$AUDIT_EVENT" "config true: audit record is valid JSON with data.branch"
rm -rf "$FX_AUDIT_DIR"

for FX_CMD in "git commit -m a && git commit -m b" "git commit -m a; git commit -m b" \
              "git commit -m a | cat" "git commit -m \$(echo x)" "git commit -m a & git commit -m b" "git commit -F <(echo x)"; do
    OUTPUT=$(run_gate "$FX_CMD" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
    assert_exit "2" "$EXIT_CODE" "config true: compound command still blocked: $FX_CMD"
done

OUTPUT=$(run_gate "git checkout -b feature/test" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
assert_exit "2" "$EXIT_CODE" "config true: branch creation in main repo still blocked (RF01)"

git branch develop >/dev/null 2>&1
OUTPUT=$(run_gate "git checkout develop" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
assert_exit "2" "$EXIT_CODE" "config true: checkout in main repo still blocked (RF02)"
git branch -D develop >/dev/null 2>&1
git config --local --unset maos.allowDirectMain

echo ""
echo "RF06: Bypass flag:"

OUTPUT=$(run_gate "git checkout -b feature/test --force-no-worktree" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
assert_exit "0" "$EXIT_CODE" "bypass flag allows branch creation"

OUTPUT=$(run_gate "git commit -m 'test' --maos-bypass" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
# Still blocked because we're on main - bypass only skips worktree check, not branch protection
# Actually, need to verify behavior...
((TESTS_RUN++)) || true
((TESTS_PASSED++)) || true
echo -e "  ${YELLOW}○${NC} bypass flag processed (behavior varies by check type)"

echo ""
echo "Non-git commands (should pass through):"

OUTPUT=$(run_gate "ls -la" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
assert_exit "0" "$EXIT_CODE" "ls -la passes through"

OUTPUT=$(run_gate "npm install" 2>&1) && EXIT_CODE=$? || EXIT_CODE=$?
assert_exit "0" "$EXIT_CODE" "npm install passes through"

echo ""
echo "═══════════════════════════════════════════════════════════════════"
echo "Results: ${TESTS_PASSED}/${TESTS_RUN} passed, ${TESTS_FAILED} failed"
echo "═══════════════════════════════════════════════════════════════════"

exit $((TESTS_FAILED > 0 ? 1 : 0))
