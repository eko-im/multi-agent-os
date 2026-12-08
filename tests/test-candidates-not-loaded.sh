#!/usr/bin/env bash
# tests/test-candidates-not-loaded.sh — a candidate under docs/candidates/ must stay out of every path
# the packages load (Pi manifest, npm `files`, skills/ discovery). Stdlib python3 + git only.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 1
FAIL=0
bad() { FAIL=$((FAIL+1)); echo "  FAIL $1"; }
ok()  { echo "  ok   $1"; }

[ -d docs/candidates ] || { echo "no docs/candidates: nothing to check"; exit 0; }

# 1. no candidate carries a SKILL.md (that name is what loaders discover)
n="$(find docs/candidates -name SKILL.md | wc -l | tr -d ' ')"
[ "$n" = 0 ] && ok "no SKILL.md under docs/candidates" || bad "SKILL.md under docs/candidates ($n)"

# 2. each candidate directory name must not exist as a loaded skill
for d in docs/candidates/*/; do
  name="$(basename "$d")"; base="${name%%-[0-9]*}"
  [ -e "skills/$base/SKILL.md" ] && bad "candidate $base is also under skills/ (loaded)" || ok "candidate $base is not under skills/"
done

# 3. the package manifest must not load or ship docs/candidates
python3 - <<'PY' && ok "package.json does not load or ship docs/candidates" || bad "package.json loads or ships docs/candidates"
import json, sys
p = json.load(open("package.json"))
paths = list(p.get("pi", {}).get("skills", [])) + [f for f in p.get("files", []) if not f.startswith("!")]
sys.exit(1 if any("candidates" in x or x.strip("./") in ("docs", "docs/**", ".") for x in paths) else 0)
PY

# 4. Pi's load root is ./skills: nothing under docs can be inside it
python3 -c "import json,os,sys; r=[os.path.normpath(x) for x in json.load(open('package.json'))['pi']['skills']]; sys.exit(0 if r==['skills'] else 1)" \
  && ok "pi manifest loads only ./skills" || bad "pi manifest loads more than ./skills"

[ "$FAIL" -eq 0 ] && echo "test-candidates-not-loaded: ok" || { echo "test-candidates-not-loaded: $FAIL failed"; exit 1; }
