# git-cycle-sentinel — mecânica (referência sob demanda)

> Carregada pela `SKILL.md` só quando for executar ou depurar §A6, §A7, repo-awareness, self-heal
> ou o fluxo completo. As regras normativas continuam na `SKILL.md`; em conflito, vale a `SKILL.md`.

## §A6 — mecânica do parse owner/repo (não-decorativa)
O modo-falha concreto que este guard **recusa**: tratar `git@github.com-meualias:owner/repo.git`
como se o owner fosse `github.com-meualias` (o alias de host colado no owner) ou assumir cegamente
`github.com`. A sentinela deriva owner/repo de `git remote get-url <remote>` com uma normalização
que remove protocolo **e host (inclusive host-alias)** antes do owner, e tira o `.git`:

```
# Mensagens de erro nunca mostram credencial embutida na URL (user:token@): redigir antes de citar.
redact_url() { printf '%s' "$1" | sed -E 's#^([a-z]+://)[^/@]+@#\1***@#'; }
# URL efetiva de PUSH (remote.<name>.pushurl pode apontar para outro host); mais de uma = STOP-ERROR
[ "$(git -C "$REPO" remote get-url --push --all "${REMOTE:-origin}" | wc -l)" -eq 1 ] || die "remote com mais de um destino de push"
url=$(git -C "$REPO" remote get-url --push "${REMOTE:-origin}")
# caminho local (absoluto, relativo ou file://) é recusado ANTES do parse (§A6: STOP-ERROR)
printf '%s' "$url" | grep -Eq '^(https?://|ssh://|[^/@:]+@[^/:]+:|[^/@:]+:[^/])' || die "remote local ou fora de URL/SSH: $(redact_url "$url")"
printf '%s' "$url" | grep -Eq '^(/|\./|\.\./|file://)' && die "remote local: $(redact_url "$url")"
# tira https://<host>/  |  ssh://<host>/  |  qualquer prefixo scp-style [user@]host: (inclusive
# host-alias puro sem user, ex. "github.com-meualias:")  |  e o sufixo .git
slug=$(printf '%s' "$url" | sed -E 's#^(https?://[^/]+/|ssh://[^/]+/|[^/@]+@[^:/]+:|[^/@:]+:)##; s#\.git/?$##')
# slug == "owner/repo"; RECUSA (STOP-ERROR) se não casar ^[^/]+/[^/]+$
printf '%s' "$slug" | grep -Eq '^[^/]+/[^/]+$' || die "owner/repo não derivável de $(redact_url "$url")"
```

As alternativas scp-style `[^/@]+@[^:/]+:` (forma **com user** `<user>@<host>:`, ex. um remote SSH
padrão ou com host-alias) e `[^/@:]+:` (forma **sem user** `<host-alias>:`, ex. um alias de
`~/.ssh/config`) cobrem toda forma de host/host-alias — o alias **nunca** entra no owner, nem na forma
`<user>@<alias>:` nem na forma `<alias>:owner/repo` pura (o furo que a 1ª versão do §A6 deixava
passar). O guard **bloqueia** o push quando o slug não casa `owner/repo` (em vez de seguir com um
alvo de `gh api` errado).

**Preservar o host para a verificação** — a sonda `gh api` tem de rodar contra o **mesmo host** que
receberá o push, não o `github.com` default; senão, num remote de GitHub Enterprise (ou host custom),
`gh api repos/<slug>` validaria um repo homônimo em `github.com` ou pararia num 404 do host errado.
O host **de um alias** se resolve com `ssh -G` (que consulta o `~/.ssh/config`), só quando o push vai por SSH:
HTTP(S) não usa essa configuração, e o host é o da própria URL. Porta HTTP(S) fora do padrão → STOP-ERROR: o
`gh api --hostname` recusa porta, e sem ela a sonda leria outro serviço. Passa-se via `--hostname`:

```
rawhost=$(printf '%s' "$url" | sed -E 's#^(https?|ssh)://##; s#^[^/@]*@##; s#[:/].*$##')
case "$url" in
  http://*|https://*) apihost=$rawhost
     port=$(printf '%s' "$url" | sed -nE 's#^https?://([^/@]*@)?[^/:@]*:([0-9]+)/.*#\2#p')
     case "${url%%:*}:$port" in http:|https:|http:80|https:443) ;; *) die "a sonda não alcança $rawhost na porta $port" ;; esac ;;
  *) # SSH: host real por trás de um alias (HostName do ssh_config); sem resposta, o host literal
     apihost=$(ssh -G "$rawhost" 2>/dev/null | awk '/^hostname /{print $2; exit}'); apihost=${apihost:-$rawhost}
     # o setup porta-443 mapeia github.com -> ssh.github.com, e a API não vive em ssh.<host>;
     # só esse mapeamento CONHECIDO volta ao host de API; host custom fica intacto
     [ "$apihost" != "ssh.github.com" ] || apihost=github.com ;;
esac
gh api --hostname "$apihost" "repos/$slug" >/dev/null 2>&1 || die "repo $slug não resolve em $apihost"
```

**Prender o `gh` a esse destino** — passada a sonda, todo comando `gh` do ciclo usa a mesma identidade:

```
export GH_HOST="$apihost" GH_REPO="$apihost/$slug"
```

Sem isso, `gh pr list`, `gh pr create` e `gh pr merge` inferem o repo dos remotos locais; com fetch e push em
repos distintos, consultam ou mesclam no repo errado. O `export` vale só no shell em que roda: harness que abre
um shell por comando repete a linha em cada chamada. Com `GH_REPO`, os comandos de PR levam o **número** do
PR (ou `--head <branch>`, no `create` e no `list`), porque a branch atual deixa de ser inferida. `<owner>/<repo>`
nos caminhos de `gh api` é sempre o `$slug`.

404/erro na sonda → STOP-ERROR, não push. (O `ssh -G` resolve só o HostName; só o endpoint de transporte conhecido
`ssh.github.com` é normalizado para o host de API `github.com`; outros hosts não são alterados.)

## §A7 — sonda de idempotência (não-decorativa)
O modo-falha concreto que este guard **recusa**: uma re-entrega assíncrona (mesma `idempotency_key`)
abrir um **segundo** PR/commit/comentário. Antes de **cada** mutação a sentinela sonda o estado e
pula o passo já feito:

- **formato** — trailer canônico `idmp: <theme>-<repo>-<AAAAMMDD>-<6 hex>` (com espaço, no bloco de
  trailers, ex. `git commit --trailer "idmp: docs-fix-myrepo-20261022-a1b2c3"`). Marcador no corpo de PR e
  comentário: `<!--idmp:docs-fix-myrepo-20261022-a1b2c3-->`. Na leitura aceitar também a forma antiga sem
  espaço e keys antigas fora do formato, só para reconhecer artefato já feito; nunca gerar key nova
  fora do formato.
- **commit** — `git log --format=%H -F --grep="<key>" <base-de-publicação>..HEAD` (ref da §A8) (a key vai no
  trailer do commit), **sem `-n1`**: examinar **todos** os commits que casam e confirmar cada um com
  `git interpret-trailers --parse`; só para quando um deles tiver o trailer exato (um casamento de
  substring mais recente não esconde o commit legítimo mais antigo); **escopado ao range não-mergeado da branch** (`<base-de-publicação>..HEAD`), **nunca**
  à história alcançável inteira — senão uma key reusada numa branch mergeada-e-deletada ainda seria
  alcançável de `HEAD` e daria falso-positivo, pulando um commit legítimo. O `-F` (fixed-string)
  casa a key **literalmente** (`.*` não casa qualquer marcador), mas casa substring (a key
  `docs-fix-myrepo-20261022-a1b2c3` acharia também `docs-fix-myrepo-20261022-a1b2c3-b`); por isso confirmar a linha de trailer exata `^idmp: ?<key>$`. Se já existe nesse range para esta
  `<key>`, **não** recommita.
- **PR** — `gh pr list --head <branch> --state all --json number,body,state,headRefOid` e **só reusa** o número
  se o corpo carregar o marcador `<!--idmp:<key>-->` **desta** key (ou o `headRefOid` casar o SHA atual);
  **nunca** reusa só por casar o nome de branch — a branch determinística `agent/<owner>-<theme>` é
  reciclada, e `--state all` traz PRs já MERGED/CLOSED de ciclos passados; reusar um deles abriria o
  comentário/merge no PR errado. Também buscar a key em PRs de **qualquer** branch e estado:
  `gh pr list --state all --search "idmp:docs-fix-myrepo-20261022-a1b2c3 in:body"`. Achou **MERGED** → no-op; achou
  **CLOSED** sem merge → não reabrir nem recriar em silêncio (`STOP-HITL` ou key nova por pedido
  explícito); achou **OPEN** → reusar. Sem match do marcador → abre PR novo.
- **comentário de review** — procura o marcador `<!--idmp:<key>-->` nos comentários antes de postar;
  presente → skip.
- **prova de "próprio"** (branch fora do padrão com PR, Fase 2; force-push e update-branch por rebase,
  Fase 3): o marcador `<!--idmp:<key>-->` da key **deste** ciclo no corpo do PR **e** o registro do
  run (cache ou `status/` da raiz compartilhada) com a mesma key, branch e PR. Autoria e login iguais
  não bastam quando o agente usa a conta do dono. Faltou um dos dois, ou há dúvida → branch nova a
  partir da base (PR novo que substitui o anterior) ou `STOP-HITL`.
- **limite (risco residual)**: marcador e registro podem ser escritos por qualquer agente com a
  mesma conta ou na mesma máquina (a raiz compartilhada é comum). Eles provam "feito por um ciclo da
  sentinela", não "por este agente": protegem contra o **acidente** (empurrar no PR do humano ou de
  outro ciclo), não contra um agente **malicioso** na mesma conta ou máquina. Contra este, valem a
  credencial própria do executor, `--force-with-lease`, o registro de force-push do provedor e o
  portão de merge.

**Key estável entre reruns (persistência é a regra, derivação é só o seed)** — nenhuma derivação de
estado git é estável entre reruns assíncronos: `headSha` muda ao commitar, e `baseSha` muda porque a
própria Fase 4 faz `fetch`+`rebase <base-de-publicação>` (A2), então essa ref avança entre a 1ª
entrega e o retry. Logo a regra primária é **persistir** a key: a 1ª invocação deriva um seed
(`<theme>-<repo>-<AAAAMMDD>-<6 hex>` da 1ª invocação; o antigo `hash(repo + theme + baseSha)` segue aceito
como key explícita), **grava** essa key no trailer do commit e no corpo
do PR (`<!--idmp:<key>-->`), e **todo rerun relê a key persistida** desses artefatos em vez de
re-derivar. Só quando ainda não há nenhum artefato (a verdadeira 1ª vez) o seed é usado.
`--idempotency-key` explícito sempre vence e é o caminho recomendado para entregas async. A sonda
roda **antes** da mutação; sem ela a mutação é
**recusada** (não é "best-effort"). Isto torna A7 verificável: um segundo run com a mesma key não
produz nenhum objeto novo (prova: contagem de PR/commit/comentário idêntica ao 1º run).

## §A8 — base de publicação e transporte do escopo
O transporte é feito por `scripts/scope-transport.sh`, com testes em `tests/run-tests.sh`. Ele roda na raiz;
`$url` é o destino de push já verificado pela §A6 e `$base` é a branch alvo do PR.

```
scope-transport.sh hooks --worktree "$wt"                  # primeiro comando do ciclo; 3 = programa do repo ativo
scope-transport.sh move --url "$url" --base "$base" --branch "$branch" --worktree "$wt" -- <escopo>
scope-transport.sh fetch --url "$url" --base "$base"       # antes de cada rebase ou retry
```

- **Saídas**: 0 ok · 1 `STOP-ERROR` · 2 `STOP-HITL` · 3 programa do repo ativo. Com saída 3, `move` e `fetch`
  recusam antes de gravar qualquer coisa; `--hooks-trusted` só depois da regra de confiança da Fase 2. Sem essa
  opção, os dois rodam com o `fsmonitor` desligado e com a pasta de hooks que passou na checagem fixada: os hooks do
  operador rodam e podem recusar, e nenhum outro roda. Worktree reusada com outra pasta de hooks → `STOP-HITL`.
- **Requisitos**: git 2.36 ou mais novo (abaixo disso, `STOP-ERROR`) e bash 3.2 ou mais novo.
- **Falha não deixa resto**: o escopo é lido antes de criar a worktree, e uma falha ou interrupção posterior
  remove a branch e a worktree que esta execução criou, então repetir o comando funciona. Com `--reuse`, a branch
  fica. A remoção nunca é forçada: worktree com algo inesperado fica, com a branch e um aviso.
  Por isso, interrompido depois que o escopo entrou no stage, o `move` deixa as duas e avisa `kept`: repetir o
  comando só funciona depois de conferir essa worktree e remover as duas.
- **Um `move` por vez em cada branch**: o segundo sai com `STOP-ERROR` sem mudar nada, e basta repeti-lo quando o
  primeiro terminar. A trava é um arquivo em `git-cycle/`, na pasta comum do git, apagado até em falha,
  disco cheio ou interrupção. Só um processo morto à força a deixa para trás: a mensagem dá o número do processo e o caminho, e
  quem confere que ele não existe mais apaga o arquivo.
- **Base de publicação**: `<base-de-publicação>` = a ref que `move` e `fetch` imprimem
  (`refs/git-cycle/pub/<hash da URL>/<base>`), nunca `origin/<base>`. Cada destino tem a sua, então ciclos
  simultâneos para destinos diferentes não trocam de base. É a ref usada na worktree, no `rebase`, em
  `git log <base-de-publicação>..HEAD` e nas sondas da §A7.
- **Raiz intocada**: o escopo é lido com um índice temporário, dentro da pasta do git; arquivos, índice e
  `FETCH_HEAD` da raiz não mudam. Só vale o que está no disco: o que existe apenas no stage da raiz não vai, e
  arquivo removido só do stage (`git rm --cached`, comum com segredo) sai com `left out`: nem a edição nem a
  remoção vão, e o conteúdo dele não é lido. Conflito de merge não resolvido no escopo → `STOP-HITL`; pasta que não
  pode ser lida → `STOP-ERROR`.
- **Escopo exato**: todos os pathspecs são lidos juntos, então exclusões (`':!src/x'`) valem. Ficam de fora, com
  uma linha `left out`: arquivo escondido do `status` (`skip-worktree`, `assume-unchanged`), outro repo ou
  worktree dentro da raiz, com tudo o que estiver na pasta dele, mesmo arquivo que a raiz rastreava ali, e arquivo
  ignorado posto no stage à mão ou já publicado. O que fica de fora não conta como perda da raiz. Repo interno
  ainda sem commit → `STOP-ERROR` do próprio git: excluir a pasta do escopo. De um submódulo vai só o commit
  novo; edição não commitada dentro dele sai com `left out`.
- **Merge por conteúdo**: a passagem é um merge de três vias do próprio git, não um patch em texto. Por isso
  `diff.noprefix`, `diff.external`, `color.ui` e semelhantes não desviam caminho nem conteúdo.
- **Mesmo arquivo em ciclos seguidos**: a raiz continua no commit antigo, com o arquivo já publicado ainda não
  commitado. O `move` guarda o que a raiz tinha em `refs/worktree/git-cycle/carried`, mas **levado não é
  publicado**: uma versão só vira ponto de partida se estiver no histórico da branch de destino daquele
  arquivo. Não há comando a rodar depois do merge. Se o `HEAD` da raiz muda, o registro deixa de valer.
- **Raiz que voltou atrás**: conteúdo, modo ou exclusão já publicados que sumiram da raiz (inclusive o
  arquivo apagado ou trocado por outro tipo, como um link) podem ser limpeza ou
  reversão desejada; o script para em `STOP-HITL` antes de criar a worktree, mesmo que outra parte do arquivo
  tenha edição nova. Reversão feita no destino é respeitada e não conta como perda da raiz. Limites, que seguem como edição e
  aparecem no diff do PR: edição nova no mesmo trecho publicado, volta de só uma parte
  de um trecho publicado de uma vez, arquivo novo já publicado que perde linhas ou é esvaziado (sem versão no
  `HEAD`, não há como distinguir), arquivo binário e arquivo que volta a uma
  versão intermediária já levada.
- **Publicado diferente do levado**: se o destino já tinha outra mudança no arquivo, ou o review o corrigiu na
  worktree, a versão publicada não é a da raiz. O ciclo seguinte parte então do `HEAD`: nada se perde, mas uma
  edição vizinha à publicada para em `STOP-HITL`. O git recusa o `--ff-only` enquanto o arquivo seguir não
  commitado na raiz, então quem resolve é o dono do arquivo.
- **Branch que já existe**: recusada, salvo com `--reuse`, que só se usa com a prova de "próprio" da §A7.
  Worktree reusada com qualquer outra mudança não commitada → `STOP-HITL`, mesmo sem nada novo a levar. O
  mesmo vale para o que o `status` dela esconde: arquivo marcado `assume-unchanged`, arquivo marcado
  `skip-worktree` que esteja no disco (ausente é o normal do checkout esparso) e, quando há algo a levar, arquivo
  ignorado no caminho do escopo. A configuração própria dela passa pela mesma checagem de `hooks` antes de
  qualquer gravação. Se o git não consegue ler o estado dela ou a lista de worktrees → `STOP-ERROR`, sem mexer nela:
  leitura que falhou nunca conta como worktree limpa ou inexistente. A limpeza só remove a worktree que esta
  execução criou, reconhecida por uma marca própria, nunca a de outro processo na mesma branch.
- **Limites do `hooks`**: cobre hooks instalados, `core.hooksPath`, `core.fsmonitor`, `filter.*`, `merge.*.driver`
  e `hook.*.command`, na raiz e em cada submódulo baixado. `includeIf` na configuração do repo também para, porque
  pode valer só na branch ou pasta nova. Submódulo com `core.worktree` desviado para outra pasta não é examinado
  nem apontado. Se um `includeIf` global der outra pasta de hooks à worktree nova, vale a da raiz. Configuração
  global ou de sistema é tratada como do operador, salvo se a
  primeira palavra do comando for um caminho relativo (`sh ./x` passa); hook em caminho absoluto fora do repo
  também, mesmo que chame arquivos do repo. Com `--worktree`, vê também o caminho de hooks que cai na worktree
  ainda não criada. Outros programas e desvios da configuração (ssh, credencial, assinatura, paginador,
  transporte do remoto, `url.*.insteadOf`) não são examinados; remoto com o nome igual à URL → `STOP-ERROR`.
- As refs `refs/git-cycle/*` e `refs/worktree/git-cycle/*` são locais e nunca são empurradas.

> **Assinatura opcional (A4, decisão D2 do dono, 2026-11-21, #602)**: commit assinado **não** é
> obrigatório. A sentinela **tenta** assinar onde `commit.gpgsign=true` (lido **ao vivo**); se o
> assinador falhar, commita **sem assinatura** (`--no-gpg-sign`) e segue, sem parar nem pedir
> desbloqueio. Só um ruleset remoto ou proteção clássica com `required_signatures` obriga. Nunca `--no-verify`.

## Achados de review abertos: por thread, não por head
O modo-falha que esta regra **recusa**: filtrar comentários de review pelo `commit_id` igual ao head
atual. A API do provedor **move** o `commit_id` de comentários antigos para o head novo quando a
linha ainda existe, e o filtro por head passa a mostrar como novos achados que já foram corrigidos.

- **Fonte primária (GraphQL)**: `reviewThreads` do PR, com `isResolved` e `isOutdated` de cada
  thread; achado aberto = thread com `isResolved=false`. Exemplo:
  `gh api graphql --paginate --hostname "$apihost" -f query='query($o:String!,$r:String!,$n:Int!,$endCursor:String){repository(owner:$o,name:$r){pullRequest(number:$n){reviewThreads(first:100,after:$endCursor){pageInfo{hasNextPage endCursor} nodes{isResolved isOutdated path comments(first:1){nodes{databaseId author{login}}}}}}}}' -F o=<owner> -F r=<repo> -F n=<n>`
  (o `--paginate` percorre todas as páginas; falha em qualquer uma delas → threads **desconhecidas**). **`--hostname "$apihost"` é o host de API que
  a A6 verificou para o destino** (a mesma variável da sonda `gh api --hostname`): sem ele, com
  `--repo` apontando para GitHub Enterprise, a consulta iria ao `github.com` e leria as threads de um
  repo homônimo (ou nenhuma). Host não verificado → threads **desconhecidas**, sem merge autônomo.
- **Sem GraphQL** (erro, 403, sem escopo ou provedor sem a consulta): o estado das threads é
  **desconhecido**, e o merge autônomo fica proibido (`STOP-HITL`), como todo portão desconhecido
  (piso, item 4). O REST (`pulls/<n>/comments`) com `position: null` ou `outdated: true` serve só
  de **dica** para o relatório (a linha mudou), nunca de prova de corrigido nem de liberação.
- **O que não muda**: o veredito (`APPROVED`) continua valendo só para o `headRefOid` atual; o
  merge exige **zero thread aberta** pela fonte primária; resolver thread sem a correção continua
  proibido (piso, item 2). Thread `isOutdated=true` e não resolvida ainda é aberta para o merge:
  quem a corrigiu pede ao autor do achado que a resolva, ou a resolve citando o commit da correção.

## Pedidos de mudança ativos: por revisor, não por head
O modo-falha que esta regra **recusa**: portão fraco, uma aprovação no head, zero thread aberta e um
`CHANGES_REQUESTED` esquecido num commit antigo. O `reviewDecision` não basta, porque vem vazio quando o repo não
exige review; nem o `latestReviews`, de onde o pedido some quando se pede nova revisão à
mesma pessoa.

- **Fonte**: `latestOpinionatedReviews`, a última opinião formal de cada revisor, com ou sem permissão de escrita:
  `gh api graphql --paginate --hostname "$apihost" -f query='query($o:String!,$r:String!,$n:Int!,$endCursor:String){repository(owner:$o,name:$r){pullRequest(number:$n){latestOpinionatedReviews(first:100,after:$endCursor,writersOnly:false){pageInfo{hasNextPage endCursor} nodes{state commit{oid} author{__typename login}}}}}}' -F o=<owner> -F r=<repo> -F n=<n>`
- **Ativo** = nó com `state: CHANGES_REQUESTED`, seja qual for o `commit`. `__typename: Bot` separa bot de pessoa; autor
  vazio ou em dúvida conta como pessoa. O que libera cada um está na Fase 4 da `SKILL.md`.
- Erro, 403 ou página que falha → **desconhecido**, sem merge autônomo (`STOP-HITL`).

## Autoria e aprovação com a conta do dono (efeito esperado)
Quando agentes commitam ou abrem o PR com a conta (ou o token) do dono humano, o provedor registra o
**dono como autor**, e a regra autor ≠ aprovador o impede de aprovar esse PR. Isso é coerente com o
provedor e é o comportamento esperado, não um defeito da sentinela. Saídas válidas: um aprovador
do registro de capacitados (identidade própria, fora das contas proibidas) ou `STOP-HITL`. Nunca
contornar com `--admin`, com troca de autoria (reescrever autor ou committer, `--author`, amend ou
rebase para "limpar" a autoria) nem com uma segunda conta do mesmo dono. Pelo item 8 do piso, o
agente que usa essa conta também nunca emite `APPROVED`, override ou convergência em nome do dono.

Como o provedor não distingue o humano do agente que usa a mesma credencial, `APPROVED`, override
ou convergência vindos da conta do dono só valem com a **confirmação do próprio humano por um
canal fora dessa credencial** (a instalação declara qual), citando o número do PR e o SHA do head
atual. Sem ela, ou com SHA diferente do head, a sentinela não conta o sinal e para em `STOP-HITL`.

A confirmação só vale como **palavra do próprio humano dono**, emitida por ele num canal em que
nenhum agente escreve em nome dele. Nunca contam: repasse, citação, resumo, memória ou mensagem de
outro agente dizendo "o dono concordou"; o texto de uma tarefa delegada por outro agente; mensagens
em canais onde agentes escrevem como o dono (conectores de chat, como Slack, ou de e-mail), mesmo
que a credencial seja outra. Na dúvida sobre a origem, não conta (`STOP-HITL`).

## Repo-awareness (o coração híbrido)
A sentinela lê o estado de cada repo e adapta ENFORCE vs APPLY ao que aquele repo **realmente tem**.
Perfis de exemplo (a medição original está na nota da norma harmonizada, fora do repo):

| Perfil de repo (exemplo genérico) | Portão | `gpgsign` | `hooksPath` | Modelo | Postura da sentinela |
|---|---|---|---|---|---|
| ruleset com pull_request + checks + signatures | **FORTE** | true | `.githooks` ativo | Gitflow | **OBEDECE**: PR + checks strict + assina + resolve threads + back-merge re-medido; nunca `--no-verify` |
| proteção clássica com PR/review obrigatório + checks strict + enforce_admins, sem ruleset | **FORTE** (garantia efetiva equivalente) | conforme lido | conforme lido | trunk | **OBEDECE**: PR + checks; nunca push direto; nunca `--admin` |
| proteção clássica com PR + checks, `enforce_admins=false`, ator admin | **fraco para o ator** | lido ao vivo¹ | conforme lido (ex. hooks de plugin) | trunk | **OBEDECE** aos checks e PR assim mesmo + SUPRE guardrails; nunca `--admin` |
| sem ruleset, sem proteção, hooks escritos mas não ligados | **mais fraco** | conforme lido | unset | trunk | SUPRE **tudo** em software (não assume que o hook protege) |
| espelho no GitHub com gate real em outra forja | fraco no GitHub | conforme lido | unset | trunk | SUPRE no GitHub; detecta a outra forja |

**Regra**: portão **forte → obedecer**; portão **fraco → suprir** (no-direct-main, scoped-add,
gitleaks, worktree). A lista acima é *ilustrativa* (perfis genéricos), **não** um cap nem a fonte de
decisão — a sentinela **relê o estado ao vivo** (`gh api .../rules/branches` + `.../rulesets/<id>` + `gh api .../branches/<b>/protection`
+ `.permissions` + `git config commit.gpgsign` + assinatura de teste + `core.hooksPath`) a cada run e decide pela leitura viva, nunca pela tabela
congelada (`pref.agentic_tools_hybrid_no_cap`).

> ¹ Num repo medido, o snapshot da norma registrava `gpgsign=false` e o dogfood cycle-1
> (2026-10-21) mediu **`true`**. A *regra* A4 (espelhar o estado vivo) decidiu certo; foi a célula
> congelada que envelheceu. Prova de que ler-ao-vivo > tabela. No dogfood D1 (2026-10-22), num ambiente de agente diferente, `commit.gpgsign`,
> `gpg.format` e `user.signingkey` estavam vazios e o commit de teste com `-S` falhou: a
> capacidade de assinar depende do **ambiente** que commita, por isso o A4 exige o teste real.

## Recursos compartilhados na máquina (detalhe)
Raiz única definida na `SKILL.md` ("Recursos compartilhados").

| Recurso | Onde | Escrita sem conflito |
|---|---|---|
| Cache da Fase 0, um por repo | `cache/<host>/<owner>/<repo>.json` | `flock` em `<arquivo>.lock`, grava em arquivo temporário no mesmo diretório e troca por `rename` (atômico) |
| Worktrees, uma por agente e tema | `worktrees/<agente>/<owner>-<repo>-<tema>/` e registro `worktrees/registro.jsonl` | cada agente só cria, usa e remove a própria worktree; o registro é só de append |
| Log único das linhas de status | `status/<AAAA-MM>.jsonl` | append de uma linha JSON por evento, numa única escrita `O_APPEND` com menos de 4 KiB, sob `flock` |

- **Economia de cota**: com o cache válido, a Fase 0 custa uma chamada de árvore (ou um `304` com
  `If-None-Match`, que não consome a cota primária) em vez de uma chamada por fonte.

## Arquitetura HÍBRIDA (determinístico + cognitivo + self-heal)
Per o mandato do operador (`pref.tool_hybrid_and_selfheal_mandate`):

- **Determinístico (script)** — preflight fail-closed · classificação forte/fraco por ruleset ·
  refspec literal · rebase+retry bounded · `idempotency_key` skip · gitleaks · `ff-only` sync ·
  os gates ENFORCE que já são scripts (`worktree-gate.sh`, hooks). Estes são **chamados**, não
  reescritos.
- **Cognitivo (julgamento APPLY)** — classificar achado de review (correction vs style) · conferir
  legitimidade do aprovador (autor≠approver, contas proibidas, outro domínio) · julgar artefato de merge estrutural · questionar-e-corrigir instrução
  obsoleta · triage Eisenhower das pontas soltas no boy-scout.
- **Self-heal** — quando um passo script falha (ex. rebase conflita, push rejeitado por base-movel,
  check vermelho), a sentinela **não aborta cega**: captura o erro e o despacha a um ai-harness
  para resolver. **ai-harness** = só harnesses e modelos cobertos por assinaturas **já pagas** pelo
  operador (ex.: o agente de código incluído no plano), **sem chave de API cobrada por uso**; crédito
  pré-pago só em último caso e com aviso prévio ao operador. Fluxo (rebase→resolver→re-push; check vermelho→ler log→corrigir→re-push),
  dentro do teto de tentativas (regra das 6 tentativas). Erro irreparável/HUMAN_DOMAIN → escala
  com a linha de status + o próximo passo resumível.

## Como funciona (fluxo)
```text
agente escreve arquivos → dispara git-cycle-sentinel "<theme>" --scope <globs>
      │  Fase 1 ESCOPO    → lista os arquivos do trabalho; índice da raiz intocado
      │  Fase 2 WORKTREE  → preflight fail-closed → worktree da base de publicação → transporte do escopo (§A8) → stage scoped (nunca -A) → gitleaks
      │  Fase 3 PR-CYCLE  → LÊ ruleset → classifica forte/fraco → commit (assina se puder) → PR (sempre)
      │  Fase 4 MERGE     → rebase+retry (base móvel) → push refspec-literal → Merge Queue / mergify / hierarchical
      │  Fase 5 BOY-SCOUT → remove worktree+branch → ff-only sync raiz → triage Eisenhower
      ▼
   devolve ao agente: UMA linha de status  (+ ping só em HITL/decisão)
   emite exatamente UM marcador STOP como última linha do turno
```

## Overview — por que existe (não reimplementa nada)

A pesquisa de base (nota do mantenedor, fora do repo) mediu na fonte: a **cobertura** das 5 fases do
ciclo-git **já existe e é madura** no host (skills `worktree-policy` · `anti-conflict` ·
`hierarchical-merge` · `sync-to-git` + skills `ship`/`pr` + hooks de governança do host + CLIs de
PRs empilhados). O que **não** existe é um disparo único que tire o ciclo do **contexto do agente** — hoje o
agente gasta tokens/contexto acionando cada passo. O veredito (sobrevivente à re-validação) foi:
**declarar-existente + WRAP fino híbrido**, nunca build do zero, nunca buy de produto único.

`git-cycle-sentinel` é esse wrap. Ele **orquestra o que já existe** atrás de um disparo
(preferencialmente assíncrono) e devolve ao agente **uma linha de status** no lugar de um ciclo
inteiro. Ele **reimplementa nada**: cada fase delega a um primitivo que já está no repo/host.

## Delegação (cita — NÃO reimplementa)
| Fase | Delega a (primitivo que já existe) |
|---|---|
| STAGE | `ship`/`pr` · gitleaks local · `corpus-git-persistence-discipline` (regra) |
| WORKTREE | `worktree-policy` v1.1.0 · `plugin-scripts/governance/worktree-gate.sh` · `anti-conflict` v3.2.0 · `using-git-worktrees` · `preflight` |
| PR-CYCLE | `gh api` (ruleset) · `pr-review-protocol` · `ai-code-review-bots-rotation` · `question-then-correct` |
| MERGE | **GitHub Merge Queue** · `mergify-merge-queue`/`mergify-merge-protections` · `hierarchical-merge` v1.0.0 · `resolving-merge-conflicts` · `definition-of-well-done` |
| BOY-SCOUT | `sync-to-git` v1.0.0 · `ship` · `careful` (guardrails destrutivos) · `postflight` P1 SWEEP |

> **Anti-NIH**: a sentinela **emite invocações** desses primitivos; nunca inlina a lógica deles.
> Um primitivo opcional ausente degrada para o guardrail em software com um diagnóstico de 1 linha
> — nunca uma falha dura. `--dry-run` prova: um grep do run confirma só delegação + leitura de
> estado, zero reimplementação.

## Exemplo de overlay de repo (fictício)
Overlay de repo que aperta; aceito:

~~~markdown
## git-cycle
```yaml
classe_dominio: cliente
aprovadores: {registro: .github/aprovadores.yml}
contas_proibidas: [example-bot-legado]
checks_obrigatorios: [lint, test]
conteudo_proibido: [pii, segredos, dados-de-outro-dominio]
estrategia_merge: {metodo: squash, update_branch: rebase, force_push: proibido}
```
~~~
