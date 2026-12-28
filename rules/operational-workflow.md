---
description: Workflow operacional — PR governance + git worktrees + email cleanup
---

# Operational Workflow — PR Governance + Git Worktrees + Email Cleanup

<!-- Auto-loaded rule | Version: 1.0.0 | 2026-03-07 -->
<!-- Scope: User-scope (all projects) -->
<!-- Complements: pr-governance-unified.md (C07+C12), git-worktree-protocol.md (C04) -->

## Quick Reference: Complete PR Lifecycle

```
WORKTREE → CODE → LOCAL REVIEW → FIX LOOP → PUSH → PR → [BOT REVIEW] → MERGE → SYNC BASE → AUDIT → ARCHIVE EMAILS → CLEANUP
```

## 1. Worktree Creation (MANDATORY)

```bash
# A base NUNCA é `main` por reflexo: resolva e PERSISTA para os steps seguintes.
BASE_REF="${BASE_REF_OVERRIDE:-$(gh repo view --json defaultBranchRef -q .defaultBranchRef.name)}"
git ls-remote --exit-code --heads origin "$BASE_REF" >/dev/null || {
  echo "fail-closed: base '$BASE_REF' nao existe em origin" >&2; exit 1; }
git fetch -q origin "$BASE_REF" || {
  echo "fail-closed: fetch de '$BASE_REF' falhou; origin/$BASE_REF pode estar obsoleto" >&2
  exit 1; }

# Encadeie com `||`: se o worktree add falhar, o cd tambem falha e o
# `git rev-parse --git-dir` do PERSIST resolve para o REPO PRINCIPAL, gravando
# a base la. Medido: `.git/BASE_REF` criado na raiz com valor errado.
git worktree add .worktrees/{feature} -b {type}/{feature} "origin/$BASE_REF" \
  || { echo "fail-closed: worktree add falhou" >&2; exit 1; }
cd .worktrees/{feature} \
  || { echo "fail-closed: cd para o worktree falhou" >&2; exit 1; }

# Persista: variaveis de shell NAO sobrevivem entre steps. Sem isto o Step 3 falha.
printf '%s\n' "$BASE_REF" > "$(git rev-parse --git-dir)/BASE_REF"
```

Types: `feat/`, `fix/`, `chore/`, `docs/`, `refactor/`

Exceptions: See pr-governance-unified.md Step 1.
NEVER interpret a task instruction ("fix X", "resolve Y") as authorization to skip worktree.

## 2. Code + Commit

```bash
git add <files>
git commit -m "{type}({scope}): {description}"
```

## 3. Local Review (MANDATORY before push)

```bash
# Base NUNCA fixa: mesma precedencia do pr-governance-unified Step 3.
# Sob `set -e` a atribuicao herda o status do comando: guarde CADA etapa com `|| ...`.
BASE_REF=$(cat "$(git rev-parse --git-dir)/BASE_REF" 2>/dev/null) || BASE_REF=""
[ -n "$BASE_REF" ] || BASE_REF="${BASE_REF_OVERRIDE:-}"
[ -n "$BASE_REF" ] || BASE_REF=$(gh pr view --json baseRefName -q .baseRefName 2>/dev/null) || BASE_REF=""
[ -n "$BASE_REF" ] || { echo "fail-closed: base indeterminada" >&2; exit 1; }

# TETO DE 5 MIN, SOMADO, para todos os bots. Eles sao consultivos: nunca aguardados.
# Sem `timeout`/`gtimeout` (padrao no macOS) a CLI nao roda: sem teto, nao se espera.
NO_REVIEW='rate.?limit|usage limit|limit reached|quota|too many requests|(^|[^0-9])429([^0-9]|$)|not logged in|not authenticated|review skipped|no files to review'
bot_review() {
  local left t
  left=$(( REVIEW_DEADLINE - $(date +%s) ))
  [ "$left" -gt 0 ] || return 124
  t=$(command -v timeout || command -v gtimeout) || return 127
  "$t" -k 5 "$left" "$@" >"$BOT_OUT" 2>&1 || { cat "$BOT_OUT" >&2; return 1; }
  cat "$BOT_OUT"
  # Sair com 0 nao prova revisao: saida vazia ou aviso de limite = NAO revisou.
  [ -s "$BOT_OUT" ] || return 1
  # Na duvida (achado real que cita cota), conta como NAO revisou: falha segura.
  # Achado impresso, porem, SEMPRE se trata: nao contar como revisao nao o descarta.
  if grep -qiE "$NO_REVIEW" "$BOT_OUT"; then
    echo "a saida acima parece aviso, nao revisao. Se houver achado nela, trate-o" >&2
    return 1
  fi
}

# DIY ja executada para ESTE head: teste ANTES de tudo, sem chamar nem esperar bot.
# `DIY_REVIEWED_SHA` guarda o SHA completo que o revisor leu. SHA de outro commit ou de
# outra branch nao vale: os bots sao chamados de novo.
HEAD_SHA=$(git rev-parse HEAD) || exit 1
if [ "${DIY_REVIEWED_SHA:-}" = "$HEAD_SHA" ]; then
  echo "revisao DIY ja executada em $HEAD_SHA: nenhum bot sera chamado (registro: passo 5)" >&2
else
  [ -z "${DIY_REVIEWED_SHA:-}" ] ||
    echo "DIY_REVIEWED_SHA nao e o head atual ($HEAD_SHA): revisao antiga ignorada" >&2
  REVIEW_DEADLINE=$(( $(date +%s) + 290 ))
  BOT_OUT=$(mktemp) || exit 1

  # 1a opcao: CodeRabbit CLI (`--plain` foi REMOVIDO na 0.7.8; texto plano e o default)
  if bot_review cr review --base "$BASE_REF" --config CLAUDE.md; then
    PRIMARY_OK=1
  else
    PRIMARY_OK=0
  fi

  # FALLBACK: so quando o primario falha (`qodo --ci -y` NAO EXISTE MAIS; use `review`).
  # Rodar incondicionalmente derruba um review bom com `repo_not_connected`.
  REVIEW_OK=$PRIMARY_OK
  if [ "$PRIMARY_OK" -eq 0 ]; then
    # --base tambem aqui: sem ele o Qodo usa a default do repo.
    if bot_review qodo review --base "$BASE_REF"; then REVIEW_OK=1; else REVIEW_OK=0; fi
  fi
  rm -f "$BOT_OUT"

  # NENHUM bot revisou (ausente, limitado ou alem do teto): nao espere e nao siga
  # sem revisao. EXECUTE a DIY antes do push e REGISTRE no PR logo depois de abri-lo
  # (revisor, SHA, qual bot faltou e por que, grau de independencia, achados).
  # Registrar o erro e seguir seria o fail-open que a politica DIY-review existe
  # para impedir. Regra completa: pr-governance-unified Step 7.
  [ "$REVIEW_OK" -eq 1 ] || {
    echo "fail-closed: nenhum bot revisou no teto. Execute a revisao DIY deste head" >&2
    echo "  e rode de novo com DIY_REVIEWED_SHA=<SHA completo que o revisor leu>" >&2
    exit 1; }
fi
```

### CodeRabbit CLI aliases
- `cr` or `coderabbit` — same binary
- `cr review --base "$BASE_REF"` — compara contra a base RESOLVIDA (nunca `main` fixo)
- Rate limit: ~1 review/25min on free plan, 150 files/PR max

### Qodo CLI notes
- `qodo review [pathspec...]` — subcomando atual (⚠️ `qodo --ci -y "prompt"` foi REMOVIDO:
  retorna `error: unknown option '--ci'`). Exige o repo conectado ao workspace Qodo.
- AVOID `qodo self-review` without agent.toml (opens browser)
- AVOID `-q` flag (suppresses output)

## 4. Fix Loop

```bash
# Fix P0/P1/P2 issues from review
git add <fixed-files>
git commit -m "fix: address review findings"
# Re-run review (step 3) until clean
```

## 5. Push + PR

```bash
git push -u origin {branch-name}
# RECARREGUE a base: este passo pode rodar em shell NOVO, onde $BASE_REF do
# passo 3 nao existe -- esta propria regra afirma que variavel nao sobrevive
# entre passos. Sem isso o `gh pr create` recebe `--base ""` e aborta.
BASE_REF=$(cat "$(git rev-parse --git-dir)/BASE_REF" 2>/dev/null) || BASE_REF=""
[ -n "$BASE_REF" ] || { echo "fail-closed: base nao persistida -- rode o passo 3" >&2; exit 1; }
# --base OBRIGATORIO: sem ele o gh assume a branch DEFAULT do repo, e um PR
# empilhado seria aberto contra a base errada.
gh pr create --base "$BASE_REF" \
  --title "{type}({scope}): {description}" --body "$(cat <<'EOF'
## Summary
- ...

## Review
- Independent review: {bot or DIY reviewer} @ {head SHA} ({why no bot}, {independence grade})
EOF
)"
# Revisao do passo 3 foi DIY? Registre-a AGORA em comentario do PR.
# Head ja revisado (bot ou DIY): nao espere bot de novo depois do push.
```

## 6. Merge + Pull

⛔ **PRE-CONDICAO: auditar a revisao pelos DOIS endpoints, nao so as threads.**
Um achado *outside diff range* NAO cria thread inline, e um achado inline sem
repeticao no corpo nao aparece em `/reviews`. Medido: um veredito anunciava 2
acionaveis com ZERO threads (4 achados reais nos corpos), e depois 12 threads
inline de outro revisor enquanto a auditoria de corpos reportava tudo disposto.

⛔ **Nao ha copia executavel aqui.** Esta regra e um RESUMO. Replicar o gate
significaria manter dois conjuntos de comandos em sincronia -- e foi exatamente
o que falhou: a copia daqui lia so `/reviews` e ficou defasada no instante em
que o canonico passou a exigir tambem `/pulls/{N}/comments`. Mesmo principio ja
aplicado ao merge logo abaixo.

```text
Auditoria pre-merge (corpos 7b + inline 7c, paginados) -> pr-governance-unified, Step 7
Decisao por achado, com os dois endpoints como entrada -> pr-governance-unified, Step 8
```

Achado de qualquer um dos dois endpoints sem disposicao => NAO mergeie. A secao
7 audita de novo, mas DEPOIS do merge -- confiar so nela deixa o defeito entrar.

⛔ **O merge em si NAO se executa aqui.** Esta regra e um RESUMO; a resolucao do
metodo e a invocacao vivem no `pr-governance-unified` Step 9, que ja termina em
`gh pr merge`. Repetir o comando aqui criaria um SEGUNDO merge e tornaria o fluxo
impossivel: para chegar nele seria preciso interromper o Step 9 no meio.

```text
Resolucao do metodo + merge  -> pr-governance-unified, Step 9 (fonte unica)
Sincronizacao da base do PR  -> pr-governance-unified, Step 10
                                (dentro do worktree que acompanha a base;
                                 NUNCA `git checkout` no repo principal --
                                 o Step 1 proibe)
Delecao da branch local      -> pr-governance-unified, Step 12
                                (`update-ref -d <ref> "$MERGED_OID"`, atomica)
```

## 7. Audit Reviews (gh api)

```bash
gh api repos/{owner}/{repo}/pulls/{N}/comments --jq '.[].body'
gh api repos/{owner}/{repo}/pulls/{N}/reviews --jq '.[] | "\(.state): \(.body)"'
```

## 8. Archive Emails (gog CLI)

```bash
# Search both accounts
gog gmail search '{repo} PR #{N}' -a your-personal-email@example.com -j \
  | python3 -c "import json,sys; [print(t['id']) for t in json.loads(sys.stdin.read()).get('threads',[])]" \
  | xargs -I{} gog gmail thread modify {} --remove INBOX -a your-personal-email@example.com -y

# Check acme-corp account
gog gmail search '{repo}' -a user@acme-corp.example.com -p
```

## 9. Cleanup Worktree

⛔ **A remocao ingenua (`worktree remove` + `branch -d`) foi REMOVIDA daqui.**
`git branch -d` RECUSA apos squash/rebase ("not fully merged") -- e este workflow
agora permite os tres metodos. E `worktree remove` sem guardas destroi WIP nao
commitado de outra sessao. So execute sob TODAS as guardas do procedimento canonico (Step 12).

```bash
# REFERENCIA: pr-governance-unified.md Step 12 (procedimento completo e guardado).
# Resumo das guardas, nesta ordem, ANTES de qualquer remocao:
#   1. PR state == MERGED  (ancestralidade nao serve para squash/rebase)
#   2. worktree resolvido pelo REGISTRO a partir de headRefName (nunca template)
#   3. `status --porcelain -uall --ignored` vazio (o `--porcelain` puro OMITE
#      arquivos ignorados, e o remove apagaria um `.env` de outra sessao)
#   4. ponta atual == headRefOid do PR (detecta commit feito APOS o merge)
# So entao: cd <raiz>; git worktree remove <path>
# 5. A delecao da branch e ATOMICA (expected-OID), nunca `branch -D` solto:
#    entre as guardas e a remocao outra sessao pode avancar a ref, e o `-D`
#    incondicional descartaria esse commit.
#      git update-ref -d "refs/heads/$BRANCH" "$MERGED_OID"  # recusa se avancou
# Remota: `ls-remote` distingue 0=existe · 2=ja removida · 128=erro (fail-closed)
```

## Tool Availability Matrix

| Tool | Binary | Purpose | Rate Limits |
|------|--------|---------|-------------|
| CodeRabbit CLI | `cr` / `coderabbit` | Local code review (advisory) | ~1/25min free |
| Qodo CLI | `qodo` | Local code review (advisory, fallback) | Free plan limits |
| GitHub CLI | `gh` | PR ops, review audit | None |
| gog CLI | `gog` | Email search + archive | None |
| Gmail MCP | MCP server | Email read (fallback) | @gmail.com only |

## Anti-Patterns

```
X  git checkout/switch in main repo (use worktree)
X  Push without local CLI review
X  Merge without any review
X  qodo self-review without agent.toml
X  qodo -q (suppresses output)
X  gog gmail threads (use singular: thread)
X  Archiving emails BEFORE auditing reviews
X  Using Gmail MCP for @acme-corp.example.com (not connected)
```

---

*v1.1.0 | 2026-03-11 | Add worktree exception cross-reference + task-vs-bypass clarification*
*v1.0.0 | 2026-03-07 | Consolidated from pr-governance-unified.md + git-worktree-protocol.md + operational learnings*
