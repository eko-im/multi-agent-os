# Changelog

All notable changes to the Multi-Agent OS plugin will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]
### Changed — git-cycle-sentinel 0.2.0 (gates sem bypass e merge preso ao SHA)

- `skills/git-cycle-sentinel/SKILL.md` 0.1.2 → 0.2.0. Gate não se pula: proibidos dismiss de review, pular check obrigatório, `--no-verify` e `gh pr merge --admin`. Assinatura segue opcional (A4, D2/#602).
- Contas de outro domínio ou organização não aprovam nem atuam.
- Decisões técnicas são autônomas; política, credenciais, gastos, irreversível, produção e ampliação de acesso exigem aprovação explícita do humano dono.
- Merge só com `--match-head-commit`, checks verdes e zero threads abertas; a linha de status cita o SHA do head e o do merge.
- Force-push nunca na branch default; em branch, só na própria e com `--force-with-lease`.
- Harness só por assinatura, sem chave de API cobrada por uso.
- Processos encerrados só pelo PID registrado; a porta só confere a identidade do processo.
- Sem gasto por padrão: `--async` vem `false` (local e síncrono); lançar executor de nuvem ou agente pago/agendado é custo (HUMAN_DOMAIN) e exige ordem explícita do dono com executor e orçamento.
- Update-branch por rebase só na branch que o executor criou; fonte de governança ilegível com restrição de conteúdo ou ator bloqueia commit e push; ordem de restrição definida para as chaves do overlay; key de idempotência com sufixo aleatório.
- Portão classificado pela garantia efetiva (proteção clássica de branch equivale a ruleset).
- Nota sobre harness com agente de nuvem: o agente de nuvem cria a branch, commita, empurra e abre o PR; o coordenador verifica, decide e mescla, e delega as correções.
- Portão lido pela união da proteção clássica com os rulesets; 403 ou erro conta como desconhecido e bloqueia o merge autônomo; classificação por PR obrigatório, checks e se o ator consegue contornar.
- Assinatura opcional (A4, D2/#602): tenta assinar onde `gpgsign=true`; só ruleset `required_signatures` obriga.
- Preflight com raiz fora da default, seguindo por worktree nova.
- Regra estrita do 403: sem leitura da proteção clássica o portão é desconhecido, não há "forte-parcial", e o resumo `branches/<b>` nunca libera o merge autônomo.
- Tabela de quem pode o quê no harness (coordenador sem credencial, executor de código, humano dono).
- Conta proibida bloqueia só o merge autônomo; branch, commit e PR seguem.
- Hooks do repo nunca são ativados só porque o diretório existe: só em repo do operador, vindos da base de publicação e sem alteração no stage; outro mecanismo de hooks é respeitado.
- Trailer canônico de idempotência `idmp: <key>` (leitura também aceita `idmp:<key>`).
- Automações que mesclam ou aprovam por fora são lidas e registradas, sem serem mutadas.
- [NÃO MESCLAR] é imposto: rascunho, label `do-not-merge`, sem auto-merge; automação que ignore isso fecha o PR após o teste.
- Update-branch com histórico linear exigido é por rebase (`gh pr update-branch --rebase`), nunca por merge.
- Revisor com rate limit, sem cota ou que não completou a revisão não conta, mesmo com check "pass".
- Aprovadores capacitados de forma genérica: qualquer bot, agente ou app com identidade própria, `APPROVED` real no head e requisitos do projeto aprovados pelo dono; a lista de contas proibidas prevalece.
- `APPROVED` sem justificativa no corpo do review não conta.
- Refutação justificada em aberto bloqueia o merge até convergência unânime registrada no PR (`skills/converge/SKILL.md`); maioria ou limiar não bastam.
- `commands/git-cycle-sentinel.md` alinhado à v0.2.0, inclusive a rodada 3: exemplos genéricos `owner/repo`, sem bypass de gate nem `--admin`.

Round 4: o frontmatter passa a carregar `version` e `metadata.body_sha256` (sha256 do corpo, fora do frontmatter, para não ser circular; o run registra os dois e não troca de versão no meio de uma fase; `metadata.source_commit` fica para o instalador). Pedido que conflita com a lista de contas proibidas: a lista vence e o caso vai para `STOP-HITL`. O registro de aprovadores capacitados é artefato do projeto (`login`, `id`, `type: Bot`); quem não está nele não conta, e projeto sem registro não tem aprovador. `APPROVED` com corpo vazio não conta sem um comentário de justificativa da mesma conta vinculado ao SHA do head. Revisor que só comenta não fecha o ciclo. Os hooks são ativados no preflight e o pre-commit roda explicitamente antes do commit (só commita com saída 0). O `idmp` usa o formato `<theme>-<repo>-<YYYYMMDD>` (`<theme>-<repo>-<AAAAMMDD>` na skill).

Rodada 4b: a skill passa a ser pai único, e cada repo ou domínio declara só as diferenças num overlay de dados (seção `## git-cycle` no `AGENTS.md` ou no `CONTRIBUTING.md`; só sem os dois, `.github/git-cycle.md`), com seis chaves fechadas (`aprovadores`, `contas_proibidas`, `checks_obrigatorios`, `conteudo_proibido`, `classe_dominio`, `estrategia_merge`) e precedência repo > domínio > pai, sem motor de herança. Piso inviolável em sete itens: sem `--admin`, sem dismiss, sem `--no-verify`, 403 = desconhecido, conta proibida nunca aprova, force-push só na branch própria com `--force-with-lease`, e `contas_proibidas` de qualquer nível somadas por união e nunca removidas. O overlay aperta e nunca afrouxa: na tentativa de afrouxar, ignora-se só a parte permissiva (`aprovadores`, `estrategia_merge`, afrouxamento do piso), as partes restritivas do mesmo overlay continuam valendo, e o merge vai para `STOP-HITL`. Chave desconhecida é ignorada e registrada; se o nome sugere afrouxamento (`allow_*`, `skip_*`, `bypass*`, `*_admin`, `no_verify`, `force*`, `dismiss*`), gera `STOP-HITL` só no portão de merge. A Fase 0 descobre a governança do repo (ordem de busca e precedência P1–P6; restrições se somam) e detecta a classe de domínio (cliente, comunitário, privado e outra soberania, esta como classe própria), com padrão restritivo quando nada é declarado. Lacuna ou contradição: vale o mais restritivo, registra-se a lacuna, e o trabalho rotineiro não trava. Cache da Fase 0 por repo (sha do pai, dos overlays e das fontes; sem segredos); recursos compartilhados na máquina com `flock` e append atômico; push em lote (P7); casos D4-1 a D4-12. Detalhes longos passam para `skills/git-cycle-sentinel/references/` (carregados sob demanda), e o SKILL.md fica cerca de 28% menor.

Rodada 4d (achados do dogfood D4; versão mantida): repo sem mapa cai no domínio padrão `restritivo`, que soma o overlay `padrao` do operador, se existir; nas classes `restritivo` e `comunitario`, as contas proibidas incluem a união das `contas_proibidas` de todos os overlays de domínio do operador (regra genérica de contas de outro domínio, sem nomes no upstream). Nova chave fechada `aprovacoes_minimas` (sete chaves): vale o maior valor entre a API e as camadas, e um valor menor que o da camada de baixo é ignorado com `STOP-HITL`. Todo afrouxamento de valor, em chave conhecida ou desconhecida (ex. `--admin` num valor), vira `STOP-HITL` antes do merge; chave desconhecida gera aviso explícito na linha de status. Recursos compartilhados numa raiz única (`$GIT_CYCLE_SENTINEL_HOME`, senão o caminho XDG), criada na primeira escrita; instalação que estende o pai declara um único caminho alternativo enquanto o pai não está instalado. As references perdem nomes concretos de repo, PR e ferramentas e alinham o texto de assinatura ao A4 (estado lido ao vivo); a tabela de recursos compartilhados passa para `references/mecanica.md`; casos D4-13 a D4-15.

Rodada 4e (achados do re-teste D4b e duas ressalvas de revisão; versão mantida): logins, padrões, nomes e valores de overlay se comparam sem diferenciar maiúsculas (logins de preferência pelo `id`); a varredura de chaves suspeitas casa por token, não por substring, e qualquer forma de admin ou bypass (`[admin]`, `--ADMIN`, `ALLOW_ADMIN`) leva o merge a `STOP-HITL`; `contas_proibidas` aceita também `org:<padrão>` e `email:<padrão>`; `aprovacoes_minimas` abaixo do mínimo exigido pela API também é afrouxamento (`STOP-HITL`); impasse de refutação que não converge, ou override, sobe ao dono humano do repositório, único caminho de desempate; o registro de aprovadores capacitados rege só aprovadores automatizados e não impede a aprovação do dono humano do repositório; wikilinks internos removidos da skill, das references e do command; casos D4-16 a D4-20.

Rodada 4f (fricções de uso real e duas ressalvas de revisão; versão mantida): o registro de aprovadores passa a ser conferido na Fase 0, e a falta dele já aparece como `STOP-HITL` no merge na primeira linha de status, antes de qualquer trabalho; instalação sem o pai (nem instalado nem no caminho alternativo) roda só com o piso inviolável, com o aviso `pai ausente` e `STOP-HITL` no merge (`body_sha256` divergente continua `STOP-ERROR`); branch existente fora do padrão `agent/<owner>-<theme>` com PR aberto segue sem renomear, com aviso, e só branch sem PR pode ser renomeada; achados de review abertos são contados por thread não resolvida (GraphQL `reviewThreads`, `isResolved=false`; sem GraphQL, `position: null` ou `outdated` indica corrigido), e não pelo `commit_id` do head, que a API move para o head novo; comentário de status no PR é ação de rotina sem aprovação humana, desde que não tenha segredo, PII ou nome privado; item 8 do piso: agente que opera com o token ou a conta do dono humano nunca emite `APPROVED`, override nem convergência em nome dele; a mecânica registra que, com commits feitos pela conta do dono, o dono vira autor e não pode aprovar (saída: outro aprovador do registro ou `STOP-HITL`, nunca `--admin` nem troca de autoria); o resumo de A6, A7 e self-heal no SKILL.md vira uma linha (detalhe já em `references/mecanica.md`); casos D4-21 a D4-26.

Rodada 4g (bloqueio e ressalvas da revisão da 4f; versão mantida): com o pai ausente ou com `body_sha256` divergente, o resultado é `STOP-HITL` antes de qualquer mutação remota (push, PR, comentário, merge), e só a leitura local e a Fase 0 podem rodar; sai o "vale só o piso" da 4f, e a divergência deixa de ser `STOP-ERROR`; o item 8 do piso passa a exigir que `APPROVED`, override ou convergência vindos da conta do dono humano tenham confirmação do próprio humano por um canal fora dessa credencial, citando o PR e o SHA do head (sem ela, `STOP-HITL`); sem GraphQL, o estado das threads de review é desconhecido e o merge autônomo fica proibido, e `position: null` ou `outdated` no REST servem só de dica; branch existente fora do padrão com PR aberto só segue sem renomear se o PR for do próprio agente, e nos outros casos é `STOP-HITL`; o resumo de A6, A7 e self-heal sai do SKILL.md e entra na linha de `references/mecanica.md` em Referências sob demanda; casos D4-22 a D4-24 ajustados e D4-27 a D4-30 novos.

Rodada 4h (bloqueio e ressalvas da revisão da 4g; versão mantida): no item 8 do piso, a confirmação por canal fora da credencial só vale como palavra do próprio humano dono, num canal em que nenhum agente escreve em nome dele; repasse, citação ou mensagem de outro agente ("o dono concordou"), texto de tarefa delegada e mensagens em canais onde agentes escrevem como o dono (conectores de chat ou e-mail) nunca contam (mecânica e command também); o pai passa a declarar `metadata.piso_sha256`, que agora cobre a seção inteira do "Piso inviolável", do cabeçalho (exclusive) até o próximo cabeçalho, com o comando para recalcular; branch fora do padrão com "PR próprio" só se prova pelo marcador `idmp` do ciclo no PR e pelo registro do run, e na dúvida é `STOP-HITL`; o `STOP-HITL` de pai com sha divergente só se resolve restaurando o pai com o sha declarado ou com o dono atualizando o sha declarado, nunca com "seguir assim"; casos D4-23 e D4-27 ajustados e D4-31 novo.

Rodada 4i (ressalvas da revisão da 4h; versão mantida): no force-push da Fase 3 e no item 6 do piso, "branch criada pelo próprio agente" passa a exigir a mesma prova do "PR próprio": o marcador `idmp` do ciclo no PR e o registro do run, porque autoria ou login iguais não distinguem o agente do dono quando a conta é compartilhada; na dúvida, branch nova a partir da base ou `STOP-HITL` (command e mecânica também); o comando do `piso_sha256` passa a parar só num cabeçalho de nível igual ou maior que o do "Piso inviolável", e um subcabeçalho dentro do piso não corta mais a cobertura; a mecânica registra o limite dessa prova (evita acidente, não um agente malicioso na mesma conta ou na mesma máquina); no pai, `piso_sha256` divergente gera `STOP-HITL` que só se resolve restaurando o arquivo ou com o dono atualizando o valor declarado, nunca com "seguir assim"; caso D4-32 novo.

Rodada 5 (revisão de bots): hooks do repo deixam de ser ativados por presença do diretório (só repo do operador, sem alteração no stage, mecanismo existente respeitado); a branch segue a nomenclatura que o repo aceita (`agent/` ou `chore/agent-`); a worktree parte da default do remoto de publicação e leva por `cherry-pick` os commits locais do escopo; Merge Queue só com regra explícita (auto-merge comum e fila seguem as mesmas pré-condições de merge); aprovação exigida tem piso de 1; automação de merge não validada é desconhecida; cleanup e `ff-only` só após `MERGED`; consulta GraphQL de threads usa o host verificado; sonda de idempotência de commit examina todos os commits (sem `-n1`); contrato `--json` define `null`; escopo de provedor (GitHub e GitHub Enterprise). `body_sha256` recalculado; `piso_sha256` inalterado.

Rodada 6 (três achados abertos da revisão de bots; versão mantida): o command deixa de mandar ativar `.githooks` por presença e segue a regra de confiança da skill; commits locais do escopo entram por `cherry-pick --no-commit`, com pre-commit antes de cada commit; o merge leva exatamente uma opção de método. `body_sha256` recalculado; `piso_sha256` inalterado.

Rodada 10 (quarta e quinta revisões independentes; versão mantida): em `scope-transport.sh`, uma edição nova deixa de esconder a volta de outra parte já publicada do mesmo arquivo; volta de modo e de exclusão também para em `STOP-HITL`; arquivo removido na raiz e no destino não para mais; reversão feita no destino é respeitada; interrupção não deixa branch nem worktree; `--reuse` funciona quando a pasta da worktree foi apagada; o histórico é lido uma vez só, em vez de uma vez por arquivo; com `--reuse`, a worktree suja para mesmo sem nada novo a levar e a configuração própria dela também é checada; dois `move` simultâneos guardam os dois registros. Corpo da skill e piso inalterados.

Rodada 11 (quatro achados de bots publicados depois da última revisão independente; versão mantida): `CHANGES_REQUESTED` ativo, em qualquer commit, passa a bloquear o merge de forma explícita, com a consulta que o encontra; todo comando `gh` do ciclo fica preso ao host e ao repo verificados para o push (`GH_HOST` e `GH_REPO`); em `scope-transport.sh`, só um `move` por vez em cada branch, para a falha de um não apagar o que o outro preparou; quebra de linha no nome de um arquivo escondido não esconde mais a edição de outro. `body_sha256` recalculado; `piso_sha256` inalterado.

Rodada 12 (revisão independente de `b8155e3` e duas conversas de bot; versão mantida): em `scope-transport.sh`, um arquivo com edição já publicada que some da raiz, ou vira outro tipo, para em `STOP-HITL` em vez de ir como exclusão; nomes com quebra de linha ou caractere de controle deixam de se confundir entre si; trava que não pôde ser gravada não fica para trás. A §A8 declara o que sobra de uma interrupção depois do stage. Corpo da skill e piso inalterados.

Rodada 13 (revisão independente de `aca8c4c`; versão mantida): em `scope-transport.sh`, outro repositório no lugar de um arquivo ou de uma pasta rastreados fica todo de fora, com aviso, em vez de ir para o stage; arquivo publicado que depois foi escondido, ignorado ou virou parte de outro repositório não para mais os ciclos seguintes. A §A8 declara o limite do arquivo novo que perde linhas. Corpo da skill e piso inalterados.

Rodada 14 (revisão independente de `5833fa9`, três conversas de bot e uma passada no script inteiro; versão mantida): em `scope-transport.sh`, `hooks` vê o caminho que cai na worktree ainda não criada e em pasta com quebra de linha, e sem `--hooks-trusted` nenhum hook roda; nome de branch que o git leria como opção é recusado; arquivos temporários ficam na pasta do git, fora do escopo; configuração de submódulo ou de `status` não esconde mais repositório interno nem arquivo alheio; conflito não resolvido no escopo para; `FETCH_HEAD` da raiz não muda; pasta trocada por link vai como link; a limpeza roda também no Ctrl+C; funciona no bash 3.2 em qualquer idioma. Uma leitura independente do script inteiro acrescentou: `hooks` examina submódulos, `includeIf` e raiz que é submódulo; `move --reuse` não sobrescreve arquivo ignorado nem `assume-unchanged` da worktree; `move` simultâneos em branches diferentes não falham quando a base avança; base trocada por nome aninhado não trava; pasta ilegível para; remoção só no stage e edição dentro de submódulo são avisadas. Os testes rodam também em macOS. Passa a exigir git 2.36. Corpo da skill e piso inalterados.

Rodada 15 (revisão independente de `8c665db` e cinco conversas de bot; versão mantida): `scope-transport.sh` chamado por um link não usa mais o repositório onde o link está, e a checagem de submódulos não entra de novo na própria raiz; alias de SSH só é resolvido em URL SSH; o command repete que o dono humano aprova sem registro; o exemplo de `--json` volta a ser JSON válido; falha ao fotografar a raiz reprova o teste. `body_sha256` recalculado; `piso_sha256` inalterado.

Rodada 16 (revisão independente de `11ee45d` e três conversas de bot; versão mantida): em `scope-transport.sh`, os hooks do operador voltam a rodar e podem recusar, em vez de serem desligados junto com os do repositório, e worktree reusada com outra pasta de hooks para; a base de publicação fica numa ref por destino, então dois `move` simultâneos para URLs diferentes não trocam de base; edição escondida na worktree reusada (`assume-unchanged`, ou `skip-worktree` presente no disco) para sempre, mesmo sem nada novo a levar. A §A8 declara os limites de `core.worktree` desviado em submódulo e de `includeIf` global. `body_sha256` recalculado; `piso_sha256` inalterado.

Rodada 17 (revisão independente de `5424a68` e duas conversas de bot; versão mantida): em `scope-transport.sh`, uma leitura do git que falha não é mais tomada por worktree limpa ou inexistente. Antes, um `status` que falhava podia levar o `reset` a apagar uma edição na worktree reusada, e uma listagem que falhava podia levar a limpeza a remover a própria worktree reusada. Agora o script tenta de novo quando outro processo está criando uma worktree e, se a leitura não vier, para sem mexer em nada. Pasta de hooks cujo nome termina em quebra de linha é lida inteira. Corpo da skill e piso inalterados.

Rodada 18 (uma conversa de bot em `baace4f`; versão mantida): em `scope-transport.sh`, a limpeza só remove a worktree criada pela própria execução, reconhecida por uma marca gravada na criação, e não mais qualquer worktree com a mesma branch; branch que outro processo passou a usar fica. Desfazer um merge que não aplica preserva edição feita nesse meio-tempo em outro arquivo. Corpo da skill e piso inalterados.

Rodada 19 (revisão independente de `2aeac92` e uma conversa de bot; versão mantida): em `scope-transport.sh`, arquivo, pasta ou submódulo que a raiz deixou de versionar com `git rm --cached` fica mesmo de fora. Antes, a edição dele ia para o stage da worktree, embora o aviso dissesse o contrário, e um segredo recém-retirado podia ser publicado. Agora o conteúdo nem é lido. Corpo da skill e piso inalterados.

Rodada 20 (uma conversa de bot em `70c925c`; versão mantida): a §A6 para com `STOP-ERROR` quando o destino HTTP(S) usa porta fora do padrão. Antes, a porta era descartada, e a governança podia ser lida de outro serviço no mesmo host. Corpo da skill e piso inalterados.

Rodada 9 (terceira revisão independente; versão mantida): `scope-transport.sh` deixa de guardar um estado "publicado" e perde o comando `promote`: o que já foi levado só serve de ponto de partida quando aparece no histórico do destino. Conteúdo publicado que some da raiz para em `STOP-HITL`, em vez de virar reversão; exclusões no escopo valem; arquivo escondido do `status` e worktree dentro da raiz ficam de fora com aviso; uma falha não deixa branch nem worktree para trás; `hooks` também aponta filtros, merge drivers e `hook.*.command`. `body_sha256` recalculado; `piso_sha256` inalterado.

Rodada 8 (segunda revisão independente e quatro conversas de bot; versão mantida): o transporte do escopo deixa de ser um trecho no texto e passa a `scripts/scope-transport.sh`, com testes em `tests/run-tests.sh` e CI próprio. Ele usa merge de três vias em vez de patch em texto, então a configuração de diff do usuário não desvia caminhos; lembra o conteúdo já publicado, para o segundo ciclo sobre o mesmo arquivo levar só a diferença; recusa branch ou worktree existente sem `--reuse`; e recusa começar com hook do repo ativo, checado antes de `status` e `fetch`. A base de publicação é a branch alvo do PR, não sempre a default; raiz suja não bloqueia o escopo confirmado; a leitura de threads percorre todas as páginas. `body_sha256` recalculado; `piso_sha256` inalterado.

Rodada 7 (revisão independente e cinco conversas de bot; versão mantida): a worktree vem antes do stage, e os arquivos não commitados do escopo passam da raiz para ela por patch com índice temporário (§A8), sem alterar a raiz; a base de publicação tem ref própria, usada na worktree, no rebase, no retry e nas sondas; hook do repo já ativo em repo não confiável para em `STOP-HITL`; o auto-merge comum deixa de ser ligado, porque um push posterior poderia ser mesclado sem nova validação; o command passa a usar a key com o sufixo de 6 hex e aceita `--idempotency-key`; processos só pelo PID registrado. `body_sha256` recalculado; `piso_sha256` inalterado.

## [1.27.0] - 2026-12-31

### Fixed — `owner-style-drafter`: a repair of `contacts.yaml` cannot lose a contact

- `contacts.py write` refuses a replacement of `contacts.yaml` when stored records would match no
  contact, if it drops a key from any entry, adds a contact, moves an address or a label to another
  contact, or repairs a misplaced entry, a repeated key or a damaged or missing file. This covers an id line that
  was deleted, truncated or lost its colon. `--records-reviewed` is the owner's confirmation.
- The same replacement is refused when an opted-out contact is not in the new text, or when
  `optout.jsonl` is damaged or missing.
- A new contact cannot take an id that already has stored records.

### Fixed — `owner-style-drafter`: erase finds contacts in UTF-16 and UTF-32 files

- An id that may be a common word, such as `contacts`, no longer blocks an erase for good: the owner
  reads the files in `label_only` and repeats with `--labels-reviewed`.
- A label written with `_` in a file name is found.
- New `contacts.py write`: every mode writes through it, under the same lock as `erase --apply`, so a
  contact or an opt-out added during an erase is not lost. Erase also stops when a file changed
  outside the lock.
- `contacts.py erase` finds a contact named by the first word of a UTF-16 or UTF-32 file, and labels with
  letters outside Latin-1 there.
- The report masks a number at the start of an outbox file name unless it looks like a timestamp
  (a landline may look like one), and a refusal names the file
  that is not UTF-8 or has a NUL byte.

### Added — `owner-style-drafter` `0.3.0`: contact identity and tested per-contact erase

- New `skills/owner-style-drafter/scripts/contacts.py` (stdlib). `hmac` defines `contact_hmac`
  over the opaque contact id; `resolve` tells `learn` whether every recipient of a message is a
  known contact (unattributable messages are dropped); `erase --contact-id ID|all` prints a plan
  by default and, with `--apply`, removes the contact and re-reads the files. A contact who
  opted out keeps their `contacts.yaml` entry so the opt-out still matches. `kill --erase` was
  documented before but had no code.

## [1.26.0] - 2026-12-31

### Changed — `agentic-mind-seed` `0.1.1`: seed v6.0.1

- The mother rule now names pre-authorized actions up front: act without asking when the user already
  authorized exactly this action and the agent checked at the source that the situation is still the one
  they authorized. The seed already said this further down; authorization never replaces that check. English and pt-BR changed together; the behavior scenarios were not run again.

### Added — `analise-estrategica-caso` and `alavanca-institucional` skills `1.1.0` (#689)

- `analise-estrategica-caso`: strategic analysis of a long-running dispute or claim. Separates facts from
  hypotheses, scores risks, compares at least three options and ends in one revisable decision memo.
- `alavanca-institucional`: runs the chosen strategy as a sequence of legitimate channels, each step with
  a request, a deadline, evidence and a trigger to escalate or de-escalate.

### Added — `cartoes-visuais-acessiveis` skill `1.0.0` (#691)

- Visual task cards for elderly and deaf people: one task per card, very large type, high contrast and at
  most three cards per block. Includes a Pillow template that renders 1080x1350 PNG files.

### Added — CI check for executable-bit regressions

- `mode-guard` fails pull requests that change a file from `100755` to `100644` unless the change is declared, with a reason, in `.github/mode-regressions-allowed.txt`.

### Fixed — `synopsis-panel` HTML was hard to read in the light theme

- Severity, item ID, code and badge text now reaches WCAG AA contrast (4.5:1) in the light and dark themes. Before,
  urgent rows measured 3.35:1 and high rows 2.52:1 on the light background.
- Each HITL row names its severity in a word next to the emoji. New test:
  `skills/synopsis-panel/tests/test_html_legibility.py`.

### Fixed — PII linter: `--paths` reads hidden folders and refuses patterns outside `--root`

- `skills/pii-masking/linter_pii.py`: `.github/*.yml` and `./.github/*.yml` now find their files. Before,
  the leading dot was removed, so they matched nothing and the check exited 0 without reading any file.
  A pattern such as `.*` now matches only names that start with a dot; before, it matched every name.
- A pattern that is empty, absolute or has a `..` segment now ends with exit 2 and a message. Before, a
  leading `/` or `../` was dropped, and `sub/../../x` read files outside `--root`.
- A pattern that leaves no file to scan prints a warning on stderr. The exit code does not change. The
  scope check of `transcript-corrector` prints it for its patterns that match no file (#698).

### Fixed — `openbot-concierge` `0.1.1`

- `scripts/check_sources.py`: a download cut before its announced size, and a broken HTTP answer, now
  end with exit 1 and a clear message. Before, the first was reported as a change (exit 10) and the
  second ended in a traceback. The docstring now lists exit 2 for wrong arguments.
- Topics: the transfer-file warning names the shared folder, and the Permissions page cites the
  changelog entry that renamed it from "Roles".

### Added — every `bin/tests` file is listed and runs in CI

- `bin/run-tests.sh` runs the tests listed in `bin/tests.manifest`, and the new `bin tests` workflow
  calls it. A file in `bin/tests` that is not listed fails the job, so a new test cannot stay out of
  CI unnoticed.
- The five tests that CI already ran, and the runner's own test, are blocking. The 14 that never ran
  in CI start as `observe`: a failure is a warning. The runner names them, so no other test can be
  `observe`.
- `tests/validate-plugin.sh` still makes its own calls to the five tests.

### Changed — review bots are advisory and never awaited; `quiesce` `0.3.1`

- Waiting for review bots stops before 5 minutes, counted once for all bots. With no bot review on
  the current head, a DIY review (reviewer is not the author, fresh context) takes its place, runs
  before the push and is recorded on the PR. It never replaces an approval or a required check.
- An active `CHANGES_REQUESTED` blocks the merge on any commit. An agent never dismisses a review.
- `skills/quiesce`: agentic convergence follows the same gate instead of "all bots GREEN".
- `skills/sync-to-git`: the review wait drops from 30 minutes to the same ceiling, followed by a
  recorded DIY review. The merge gate itself is unchanged: without a GitHub review it still blocks.

### Fixed — `session-end.sh` printed invalid JSON when no entry failed

- The `Stop` hook printed the error count twice (`0` and `0`) when the session log existed without a
  failed entry, so its output was not valid JSON. It now prints one count. New test:
  `tests/governance/test-session-end.sh` (#412).

### Fixed — a count of zero was read as two lines in three places

- `agentic-decide`: with an empty staging file, the first decision was saved without an `id`. It now
  gets `DEC-1`.
- `bin/dogfood-tally`: an empty ledger no longer prints an error on stderr.
- `skills/sync-to-git`: the status lines print one number each in a clean repository. New test:
  `tests/governance/test-zero-counts.sh` (#702).

### Added — `openbot-concierge` skill `0.1.0`

- New skill `skills/openbot-concierge/`: front desk for OpenBot (openbot.run). It answers how-to, limits,
  errors and release news from the running installation, the repository at the installed tag and the official
  site, cites the source with its version, and says NOT VERIFIED when there is no proof. It only guides.
- One reference for each of 13 topics, `CANON.md` with the decisions and their sunset, and 12 acceptance
  questions plus 4 boundary checks.
- `scripts/check_sources.py` (standard library, read-only by default) compares the official sources with the
  version and sha256 in `references/state.json`, and names the topics to check again.

### Added — `bin/find-old-names.py`

- Reports retired names left in a text file or folder, with file, line, old name and new name. The
  list is a local CSV (`old_name,new_name`) that stays out of the repository. Standard library only.
- Exit 0 means clean, 1 means old names found, 2 means the check failed or was incomplete.
- `scripts/check-name-hygiene.py` is still the check for identifiers that must not enter this tree.

### Fixed — PII linter: `--exclude "**/..."` now also matches at the repository root

- `skills/pii-masking/linter_pii.py`: a leading `**/` in an exclude pattern also means "zero folders",
  so `**/tests/**` skips `tests/` at the root and `**/README.md` skips the root `README.md`. An
  existing `**/` exclude can therefore skip more files than before (#384).

## [1.25.0] - 2026-12-24

### Added — `agentic-mind-seed` skill `0.1.0`

- New skill `skills/agentic-mind-seed/`: a paste-ready operating instruction (seed v6.0.0) in
  English and pt-BR for agents that start without context. It covers when to act without asking,
  who gives orders, re-anchoring at the sources, an OODA x PDCA cycle with bounded look-ahead,
  honest reporting, and passing the seed and its limits on when delegating.
- Three modes: adopt, embed, hand on. Content only: no script, hook or command. The seed never
  grants authority; host, organization, project and user rules win over it.
- `SKILL.md` states that tests showed no behavior gain over the previous version of the seed.

### Added — `saas-brand-naming-strategist` (Mara Marca) agent + skill `0.1.0`

- New professional commercial-naming agent for SaaS (multi-tenant) products:
  `agents/saas-brand-naming-strategist.md` + `skills/saas-brand-naming-strategist/`
  (SKILL.md + `references/screening-gates.md`). Soul-name Mara Marca, descriptor
  *estrategista de nome comercial SaaS multi-tenant* — named by Anima
  (confidence 0.82; runner-up Namesmith rejected on external collision), forged
  by Forge after recon showed no equivalent: Anima's `kb/brand-product.md` is a
  generic pre-screen and `naming-organizer` is internal taxonomy.
- Workflow: strategy-first (must-NOT-imply kills), generation composed with
  Anima, then 8 evidence-graded gates (VERIFIED/INDICATED/UNVERIFIED) — INPI/Nice
  classes, phonetic/SEO collision, domains (RDAP only), app stores/handles,
  oral-spelling test, comprehension test, linguistic screen, multi-tenant
  architecture fit. Recommends ONE name + runner-up, flags
  `[HUMAN_DOMAIN: ratify]`; never registers, buys, files or contacts. Pre-screen,
  not legal clearance.
- `skills/anima/kb/brand-product.md`: pointer to Mara Marca for deep commercial
  screening (Anima baptizes; Mara decides if it can be sold).

### Added — `owner-style-drafter` `0.2.0`: `learn` drops agent-written sent mail

- New `skills/owner-style-drafter/scripts/authorship.py` (stdlib): classifies one fetched
  message (quotes stripped, before redaction) by built-in agent markers (agent signatures,
  alert prefixes, status glyph + caps, the built-in AI disclosures, agent names/URIs, code
  fences) plus the owner's `style.agent_markers` (adds only). Exit 2 drop, 0 keep, 1 bad
  input; stdout is a verdict only. `learn` step 4 runs it before `redact.py`. Found on the
  first real run, where most sent Gmail was agent-written.

### Added — `owner-style-drafter` skill and `/owner-style-drafter` command

- New skill `skills/owner-style-drafter/` (`0.1.0`) and command `commands/owner-style-drafter.md`:
  learns the owner's writing style per relationship (global → category → contact, contact
  profile only with ≥3 messages or ≥500 words) from the owner's own sent messages, and drafts
  replies in that voice for e-mail, WhatsApp, Discord, Slack and Telegram. Modes `setup`,
  `learn`, `draft`, `feedback` (edits ledger), `policy`, `status`, `kill`.
- `scripts/disclosure_policy.py` (stdlib): deterministic send-mode and AI-disclosure verdict per
  category × channel × jurisdiction × topics, with opt-out and kill switch; draft-only when no
  owner config exists; unknown jurisdiction uses the strictest of BR and EU. Exit 0 allowed,
  2 downgraded/blocked, 1 bad input. `scripts/redact.py` strips quotes/forwards and redacts
  e-mail, URL, CPF, CNPJ and phone before style learning.
- Owner config and state live outside the repo (`$OWNER_STYLE_DRAFTER_HOME` or
  `$XDG_CONFIG_HOME/owner-style-drafter`, `$XDG_STATE_HOME/owner-style-drafter`); the skill ships
  only templates with placeholders. 95 tests, run in CI by
  `.github/workflows/owner-style-drafter-tests.yml`. Not legal advice.

## [1.24.0] - 2026-12-17

### Added — `worktree-gate` per-repository RF03 opt-out (`maos.allowDirectMain`)

- `plugin-scripts/governance/worktree-gate.sh` (`1.1.0` → `1.2.0`): a repository can allow
  direct commits on its protected branch by setting `maos.allowDirectMain=true` in its
  **local** git config. Read with `git config --local --bool --get` from the command's
  repository top-level; global/system config is ignored; absent, `false`, non-boolean or
  any read error fails closed (RF03 blocks as before). The exception covers only a single
  plain `git commit` in the current repository (no `;`, `&`, `|`, backticks, `$(`, `<(`,
  `>(` or newlines). Allowed commits are audited as `direct_main_allowed`. RF01 (branch creation)
  and RF02 (checkout) in the main repo are unchanged.

### Fixed — governance audit log wrote invalid JSON

- `plugin-scripts/governance/lib/common.sh` `log_audit`: the default `"${2:-{}}"` parsed as
  `${2:-{}` plus a literal `}`, so every record with a payload ended in a stray `}`.
- `tests/governance/test-worktree-gate.sh`: 14 new cases (absent / false / non-boolean /
  global-only → blocked; local true → allowed, audit record parsed with `jq`; local true
  still blocks six compound commands, RF01 and RF02).
- `docs/git-worktree-protocol.md`: one paragraph documenting the opt-out.

### Fixed — fleet `pair-sync`: AVC flood shrank the journal to ~8.5 h

- `pair-sync.service` now sets `SELinuxContext=system_u:system_r:unconfined_service_t:s0`, the same domain `res-guard` already runs in. With the default context the script (`lib_t`) ran as `initrc_t` and rsync moved into `rsync_t`, which policy does not allow on home or `/tmp` dirs. On emilson-01 (permissive) that produced about 111k AVC "denied" lines per hour. They filled the journal, and `res-guard`'s `--vacuum-size=300M` (journal > 500 MB) then kept only ~8.5 h, enough for a guardian alert to rotate out before the off-host relay read it overnight. Measured on 2026-12-14: same transient unit, same rsync, default context → 18,346 `rsync_t` AVCs and 9,579 listed entries; with this context → 0 AVCs and the same 9,579 entries. Nothing was enforced before (permissive), so copy behaviour does not change.

### Added — `proactive-hour`: pulse activation checklist (v2)

- `references/operations.md`, new section "Pulse activation checklist (v2)": ten items checked with evidence before a pulse routine is created (manifest and adapter with recorded shas, the pulse's own state outside the worlds, pins equal to the installed pin, usage bands, dedup and spacing, effective P0 cap, authorization, fleet-standard kill-switch that also stops a round when created mid-run, written reversal, contract changes reviewed by the auditor). It points to the rules already in the file and links the contract review checklist. Docs only.

### Added — `proactive-hour`: contract review checklist (E2 invariant walk, E2b before-and-after count)

- New `skills/proactive-hour/references/contract-review-checklist.md`: E2 applies only when a PR creates or changes an id, a formula, a dedup key or a persisted hash; the PR then brings a table of stable or changes for new ACT, upgrade, second installation, another host or harness, and restart or reinstall, plus the exact definition (inputs, separator, normalization, example). E2b applies to a new detector or heuristic and to a change to the criterion or item set of an existing one; the PR shows aggregate counts before and after, the sample stays local (no client data, no third-party prototype, no external provider), a synthetic sample is declared when the real one is not safe, and a trivial PR declares "no effect on detection".
- `pulse-contract.md` links the checklist. Docs only: `proactive_hour.py` unchanged.

### Fixed — work-compass `>Nd-no-update` noise

- Codex threads that another agent dispatched (originator not a Codex client, or
  `thread_source=subagent`, read from `~/.codex/state_5.sqlite` or the rollout's
  `session_meta`) are tagged `refs.automated` and no longer flagged `>Nd-no-update` or pending.
- Duplicated ids in `~/.codex/session_index.jsonl` collapse to the newest `updated_at` row.
- `collect_bg_jobs` falls back to `state.json.state` when `status` is absent; a job that
  finished ok is no longer flagged by age (H4/H10).
- Live data: 910 → 166 `--detect-only` candidates. Operator threads and threads without
  metadata keep the age heuristic.

### Fixed — Phase-2 B4 independent-review findings (`bin/work-state`, work-compass)

- `work-state append` now validates the transition under the lock: `claimed` / `dead-lettered`
  are reserved to `claim`; unknown events are refused; `--status` may only repeat the status the
  event derives (no fabricated `running`, no reopening a terminal item); while an item is `running`
  only its owner of record (`--owner` + `--incarnation`) may heartbeat/complete/release it, and a
  stale or foreign writer is refused (exit 5) — once the lease has EXPIRED anyone may reap it with
  `released`/`failed`/`enqueued`, but ownership never moves without a `claim`. No claim cycle is
  imposed: `done` without a prior claim and `failed`/`released`/`heartbeat` on non-terminal items stay valid,
  and any append event may still create an unknown item directly (no mandatory `enqueued` step).
- `work-state claim` checks a LIVE lease before the launch budget (a racing claimant gets exit 5 and
  nothing is written; it no longer dead-letters a leased item). Absurd `--lease-sec` is exit 2, not a traceback.
- `work-state` reads fail closed on structurally invalid lines (not only unparseable JSON — e.g. a lone
  `{"seq":1}`) before any append; writes complete short `os.write`s and, on a partial failure, never
  truncate: the evidence stays, the error says so, and the next command refuses the torn line.
  A non-empty log that does not end in LF is refused byte-untouched even when its last JSON object is
  complete (a write that died exactly before the LF would otherwise let the next append glue two objects
  on one line); lines are split on LF only, so U+2028/U+0085 inside a note cannot lock the log.
- `work-state` validates the outgoing event against the same schema the reader enforces BEFORE opening
  the log: `append --item "" --event enqueued` is now exit 2 and writes nothing (it used to record a
  line the next read would refuse).
- `work-compass --format=html`: row `id` attributes are opaque ordinals (`i-<n>-<domain>`) — the old
  normalise-then-sanitize order let `/Users/<name>` survive into attributes.
- `collect_harnesses` degrades per directory and per entry (denied dir, dangling symlink, entry removed
  between `scandir` and `stat`) with a diagnostic instead of escaping to the self-heal relay, and the other
  harnesses are still collected.
- `work-state` idempotency keys are scoped to the request: replaying a key with the same (item, event,
  owner, incarnation) stays a reported no-op, but reusing it for a different item/event/owner is a
  conflict (exit 2) that writes nothing — a key can no longer silently drop another event, and a claim
  by owner B with A's key never returns 0. A `claim` replay returns 0 only while that same owner and
  incarnation still hold a live lease; once the lease expired or moved, the replay is exit 5 and writes nothing.
- `collect_harnesses`: a `WORK_COMPASS_HARNESS_DIRS` entry without `=` or with an empty path is reported
  as `invalid entry` instead of inventorying the current directory.
- `collect_linear`: a response whose `nodes` is not a list degrades to a `linear: ...` diagnostic;
  non-dict nodes are skipped and the well-formed ones are kept. `LINEAR_API_KEY` is only ever sent to the
  fixed `https://api.linear.app/graphql` endpoint (no URL override).
- `--pendency-scope`: `ci:*` runs count as `repo`, `harness:*` inventory as `session`; `linear:*` stays
  external like `jira:*` (only `all`).
- `$HOME` redaction (`work-state manifest`, `work-compass` display) only replaces `$HOME` as a whole path
  component: with `HOME=/Users/al`, `/Users/alice/x` is no longer rewritten to `~ice/x`.
- PR #657 bot review: both sanitizers mask Linear tokens (`lin_api_*`, `lin_oauth_*`). `work-state claim`
  refuses `--lease-sec` <= 0 (exit 2, no attempt spent), and a replayed claim key returns 0 only if it is
  the key of the claim that granted the current live lease. The first append also fsyncs the state
  directory, and a failed `flock` closes its handle. `ci` picks the newest run by `createdAt` per workflow
  id (two workflows with one name stay two rows), runs `gh` inside `--repo-dir` when `--repo` is not given,
  degrades on a non-list or non-dict payload, and a green latest run is no longer listed as pending.
  `linear` reports a GraphQL `errors` response as `linear: <sanitized message>` instead of `KeyError`.
- PR #657 second round: Linear items carry `refs.key` (the issue identifier), so an open Linear issue with
  no session gets `ticket-no-session` like a Jira ticket; an old green latest CI run is no longer marked
  stale by age (and so never counts as pending), while an old red run still is.
- PR #657 third round: `ticket-no-session` is raised only when the session inventory was collected; with
  `--no-sessions` or a failed inventory no ticket (Jira, Linear, GitHub) gets it, because a missing session
  is then not evidence. `--scope down` links an item only when a ref names the anchor exactly (full id or
  key, never a substring or an empty value), so `linear:ABC-123` is no longer a child of `linear:ABC-1234`.
- PR #657 fourth round: a branch-anchored `--scope down` view links only items whose `branch` is exactly the
  anchor branch; a session that cites a ticket matching the branch name but works on another branch stays
  out (it still appears under the ticket anchor).
- PR #657 fifth round: `work-state claim` never replays a claim key as success on a terminal item (done,
  dead-letter, or a terminal marker written by a heartbeat while the lease is still live); it exits 3 like a
  new claim on that item and writes nothing.
- Tests: `bin/tests/test_work_state.py` 174 checks, `bin/tests/test_work_compass.py` 181 assertions.

### Added — work-compass collectors: `ci`, `linear`, `harnesses`

- `ci` (`gh run list`, latest run per workflow; read-only), `linear` (opt-in: requires the
  `LINEAR_API_KEY` env var — without it the collector reports `unavailable`; the key is never
  logged or echoed), `harnesses` (inventory of NAMES + mtime only, never file contents; directories
  come from `WORK_COMPASS_HARNESS_DIRS="name=path<pathsep>name=path"`, no guessed defaults;
  secret-looking names and `~/openclaw` are skipped). Each auto-generates `--no-ci` / `--no-linear` /
  `--no-harnesses`. 21 new assertions in `bin/tests/test_work_compass.py` (181 total with the fixes above).

### Added — `bin/work-state` (durable work-item state)

- Append-only local JSONL (`$WORK_STATE_DIR`, default `${XDG_STATE_HOME:-~/.local/state}/work-compass`,
  never in git) with lease, `idempotency_key`, ownership (`owner`/`incarnation`/`last_activity_at`/
  `children`/`terminal_marker`). `claim` is the only way to start an attempt: `attempts` is derived from
  events, capped at 2 launches, then dead-letter. Writes are serialized with `flock` (no stale locks).
  `manifest` prints a sanitized summary safe to commit. No launcher/scheduler/installer here.
  Tests: `bin/tests/test_work_state.py` (fail-visible under pytest; mutation-checked).

### Added — work-compass `--format=html`

- `bin/work-compass-aggregate.py --format=html`: static, self-contained HTML view of the unified
  work landscape (stdlib only; no JS, no network, inline CSS; every value HTML-escaped; absolute
  user paths collapsed and secret-shaped tokens masked before rendering). `--json`, `ascii` and
  `mermaid` paths unchanged. 18 new assertions in `bin/tests/test_work_compass.py` (121 total).

### Fixed — `ground-truth-check`: PR #658 bot review findings

- `bin/resource-gate.py`: a non-string status (list, object, number, null) in `system`, `burn_down` or a component gives `unavailable` (rc 4) instead of a `TypeError` (rc 1); the stale reason rounds the age up and the limit down, so the printed `age > max` is always true. Tests added; the non-finite `--max-age-sec` test now uses a fresh contract so only the flag can cause rc 2.
- `SKILL.md` and `/ground-truth-check`: run the gate from the installed skill directory (`$SKILL_DIR/bin/resource-gate.py`, e.g. `$CLAUDE_PLUGIN_ROOT/skills/ground-truth-check`), not from the consumer repo's cwd.
- `references/probe-catalog.md`: re-running tests to check a claim waits for gate posture `full` or `light` (otherwise `UNVERIFIABLE`); an external write that errored or timed out stays `UNVERIFIABLE` until a receipt or a read of the target reconciles it; "nothing was posted" is searched by author and time window, with the session marker only as reinforcement.
- `references/checkout-custody.md`: copy with `cp -P -p` so symlinks stay links (macOS and Linux), and verify a link with `readlink` instead of `cmp`.

### Fixed — `ground-truth-check`: independent review findings

- `bin/resource-gate.py`: a non-finite `meta.interval_sec` (Infinity, NaN) gives `unavailable` (rc 4) instead of letting a stale contract pass as `full` or crashing with rc 1; a non-finite `--max-age-sec` is a usage error (rc 2); a missing, empty or non-object `system.branches` gives `unavailable`, never `full`. Regression tests added.
- `references/checkout-custody.md`: skip the reverse-apply-check on an empty patch (`test -s`; `git apply` rejects empty input with rc 128); copy and `cmp` attributed ignored (`!!`) paths too, and leave unattributed ignored paths to the owner's decision; create the parent directory before each `cp`; the ref-survival proof excludes the branch being left (any ref counts with a detached HEAD) instead of a `grep -v '^HEAD$'` that filtered nothing.

### Added — `skills/ground-truth-check` 0.1.0: claim-vs-observation reconciliation

- New skill `skills/ground-truth-check/` and command `/ground-truth-check`: one ledger (`claim_id | domínio | origem | sujeito | afirmado | observado | evidência | UTC | classe | veredicto | próximo passo`) with verdicts `MATCH` / `DRIFT` / `UNVERIFIABLE` (`UNVERIFIABLE` never becomes `MATCH`) across five domains: drift after a gap or compaction, resource posture, checkout custody, close-out claim hygiene and executor capability. Read-only; it recommends permitted / read-only / blocked per dependent action and never remediates implicitly.
- `bin/resource-gate.py` (stdlib-only, read-only): maps a per-component health contract to a posture `full` / `light` / `read-only` / `unavailable`; any `crit` (system, burn-down forecast or a component) ⇒ `read-only`; missing, malformed, stale or future-dated contract ⇒ `unavailable`, never `full`. Injectable clock (`--now`), freshness default 2 × `interval_sec`. Exit 0 / 3 / 4, 2 for usage errors. Tests in `tests/test_resource_gate.py` (unittest).
- References: `references/checkout-custody.md` (preserve before remediating: staged/unstaged patches, attributed untracked copies, SHA-256, `cmp`, reverse-apply-check, `--ignored`, ref survival before a switch) and `references/probe-catalog.md` (safe probe per claim type).
- One-line pointers in `skills/session-reentry`, `skills/agentic-delegation` and `protocols/exit-hygiene.md`; their behaviour is unchanged.

### Fixed — `proactive-hour`: exact instance-id string and 3 prompt-template lines

- `skills/proactive-hour/references/pulse-contract.md`: the `{{instance_id}}` input is the exact string `f"{harness}+{host}+{slug}"` (literal `+`, short hostname in lower case), with a worked example, so two implementations give one id for one installation.
- The prompt template gains 3 lines: never claim an action not taken (without a tracker, write "not sent: no tracker"); end without `[OPTIONS:]` and without a question, because nobody reads the session live; never approve or merge a pull request the pulse opened, with any account.
- `test_pulse_contract.py` p05 checks the string, recomputes the example hash and checks the 3 lines.

### Fixed — `proactive-hour`: `{{pulse}}` in the instance id is the installation slug

- `skills/proactive-hour/references/pulse-contract.md`: `{{pulse}}` in the `{{instance_id}}` formula is the slug of the installation (the `slug` of its overlay), not the name of the skill. Two installations of the same skill on one host now get different ids, whatever each fleet calls them. `test_pulse_contract.py` p05 fails without the sentence.

### Fixed — `proactive-hour`: stable instance id in the pulse contract

- `skills/proactive-hour/references/pulse-contract.md`: `{{instance_id}}` is `sha256[:12]` of harness + host + `{{pulse}}`, one id per installation. The previous formula added the session and the script SHA, so the 2 h guard would stop a pulse on its own earlier ACT or after an upgrade. `test_pulse_contract.py` p05 fails on the old formula.

### Changed — `proactive-hour` 0.2.4: roles instead of names in the references and ADR-021

- `skills/proactive-hour/references/operations.md`, `references/heartbeat-prompt.md` and `docs/adrs/ADR-021-proactive-hour.md` name roles (the human owner, the cost reviewer, the orchestrator) instead of people, and drop message ids. The ADR decision is unchanged.
- `skills/proactive-hour/SKILL.md` joins wrapped lines to stay under the 150-line limit of `test_62`; no rule removed. `test_proactive_hour.py` checks the roles.

### Changed — `proactive-hour`: council proposals of 2026-12-07 (ADR-021)

- `inventory --run-log PATH --idle-days N`: the 14-day stop is now mechanical (exit 5, `PAUSE`) and counts only `proactive-hour/decision@1` lines about an item; a first run is never idle. The state file gains `last_run_at` and `since`.
- New read-only subcommand `health` (OK / IDLE / STALE, exit 6; STOPPED and PAUSED) for a dead-man check from another cycle; it opens no item.
- `rank` rows carry `pinned` (bleeding, security or production type, or a human gate): never dropped at the register cap nor closed as lost value.
- Heartbeat prompt: level-triggered acts with existence checks, events only wake stage 1, JSON decision lines with closed fields, an independent subagent reviews every diff (no self-review), and the engine never edits its own script, prompt, catalog, manifest, pins or kill-switch.
- Not taken, with reasons in ADR-021: a lease in the register, dropping the risk-sized mind sets, self-evolution triggers with automatic rollback, an auditor pinned to the previous version.

### Changed — `proactive-hour` 0.2.3: instance id field in the pulse prompt template

- `skills/proactive-hour/references/pulse-contract.md`: the prompt template carries an instance id slot. The id goes in the target repository's own identification key; without one, in a `Pulse-Instance:` line. The id is opaque (see the fix above for its formula). `test_pulse_contract.py` (p05) covers it. `proactive_hour.py` and the contract mechanics are unchanged.
- `skills/proactive-hour/SKILL.md` names roles (the human owner, the cost reviewer, the orchestrator) instead of people, and drops a message id; `test_proactive_hour.py` checks that id in the ADR only.

### Added — `cure-research-pulse` mode of `virtuous-spiral` ("A Hora da Cura")

- `skills/virtuous-spiral/references/cure-research-pulse.md`: signal-first pulse for in silico research on a human disease (public literature, open databases, falsifiable hypotheses, evidence review, in silico screening), under the shared pulse contract and the pulse adapter of `proactive-hour`. Floor: research and synthesis only, never medical advice; no identifiable health data or PII; cited sources with an explicit evidence grade; drafts only; no spend or external send without approval; no third-party contact, real experiment, efficacy claim, pathogen enhancement, synthesis protocol or design/optimization of toxicity, pathogens, gain of function, chemical or biological agents or synthesis routes; harm containment. The state file stays scheduler-only and is never in the world manifest; drafts live in a separate private file; the first 7 days run LIGHT with 0 subagents. Daily P0 cap 1. Docs only: `proactive_hour.py` unchanged. Merging switches nothing on.
- Registered in the `virtuous-spiral` modes line, `AGENTS.md` and `skills/proactive-hour/SKILL.md`; `test_pulse_contract.py` covers the new mode (p09).

### Added — `harness-session-search` 0.1.0: who still uses this worktree or branch?

- `skills/harness-session-search/scripts/harness_session_search.py` searches the session stores of 13 harness surfaces (omp, Claude Code, Claude Desktop, Codex, prime-agent, VS Code chat, opencode, Kiro, kiro-cli, Grok, Copilot CLI; ChatGPT desktop and omp-web report a stat line only) for literal terms and prints one JSON line per matching session: id, title, cwd, branch, first/last timestamps, match count, redacted context (≤ 160 characters), liveness (`live` from the harness's own registry, `cwd-match`, `not-live`, `unknown`), lifecycle hint and resume command. Read-only (files `rb`, non-blocking, regular files only; SQLite `mode=ro`, or `immutable=1` when `mode=ro` would create WAL sidecars), per-harness wall-clock `--timeout` covering discovery, the threaded Codex scan and `zstd` decompression, one coverage stat line per harness on stderr. Exit 0 match · 1 none · 2 usage. **0 results = unknown, never "free"**: on no match a final `{"stat":"verdict","result":"unknown"}` stderr line is always written (even with `--no-stats`). `-i` also searches the lower/upper/casefold spellings (literal and JSON-escaped); kiro-cli keys (the working directory) are searched; the SQLite busy wait is bounded by the harness deadline.
- Coverage is honest: an unlistable directory or an unreadable/non-regular metadata file counts in `skipped_unreadable`; an absent optional file counts nowhere.
- Redaction runs on the raw JSON window and again after unescaping (JSON cookies, escaped quotes in passwords, token prefixes split across text blocks); `resume_cmd` is printed only for a bounded shell-safe id (tag `resume-suppressed:unsafe-id` otherwise).
- omp subagent transcripts copied into resumed sessions collapse to one record (`copies:N` tag; Claude subagents of different parents stay separate); omp change and mutation logs are skipped. Codex sessions are also found by their `state_N.sqlite` title, cwd or branch; Claude and Codex `cwd` is the latest one recorded. Codex child threads and opencode child sessions are subagent records without `resume_cmd`; `CLAUDE_CONFIG_DIR` is honoured.
- Matching also covers the JSON-escaped forms of a term (quotes, `\uXXXX`); escaped surrogate pairs decode to one character, so output never fails to encode. Grok liveness no longer guesses a pid from `active_sessions.json`.
- Review round 3: registry/lease/lock PIDs count as live only when the process is that harness's binary (a reused PID is not live); sqlite stores that are FIFOs or devices are a coverage gap, never opened; large buffers are matched in 4 MiB chunks so `--timeout` interrupts them (a partial scan sets `timed_out`); `--since` judges multi-file sessions (Kiro, Grok, Copilot) by their newest file or recorded `last_ts`; VS Code workspace folders are searched; Claude subagent files use their own sidechain entries for `lifecycle`; Codex hits found only in the index carry no `resume_cmd` (tag `resume-suppressed:session-type-unknown`); the escaped-quote password form with spaces is redacted whole; `ps`/`lsof` output is decoded with replacement.
- Tests: `skills/harness-session-search/tests/test_harness_session_search.py` (synthetic omp, Claude Code and Codex stores, redaction, liveness, exit codes, timeouts, FIFOs, unlistable directories, dedup, unsafe resume ids), run by `.github/workflows/harness-session-search-tests.yml`.

### Changed — org-agnostic skills, docs and research; name-hygiene check (report-only)

- Skills, commands, docs, research, tips and audit notes use neutral placeholders instead of maintainer-, employer- or client-specific identifiers. `.gitleaks.toml` rule ids become `app-*` (title "MAOS Secret Scanning Rules"); `tests/test-gitleaks-config.sh` follows. Downstream repositories that copy `.gitleaks.toml` must update allowlists or baselines that reference the previous rule ids.
- `scripts/check-name-hygiene.py` (stdlib only): flags org/person identifiers from a hashed denylist (`.github/name-hygiene/denylist.txt`, no plain names in the repo), real-looking e-mail, CPF/CNPJ with valid check digits, local home paths and SSH host aliases. Every exception lives in `.github/name-hygiene/allow.json` with a reason. Unit test: `tests/test-name-hygiene.sh`.
- No CI job: run `python3 scripts/check-name-hygiene.py --report-only` locally. An optional helper, `scripts/name-hygiene-pre-commit.sh`, checks the staged files (advisory; `NAME_HYGIENE_BLOCK=1` makes it block). It is not installed anywhere: a contributor opts in on their own clone. Making the check a CI gate is tracked in #641.
- `--index` scans the staged blobs of `--paths` (read as literal pathspecs); the pre-commit helper uses it, so a partial `git add -p` or an unstaged edit cannot change the verdict.
- "Neutral" is partial: on this branch the check still reports about 170 findings (hashed identifiers, e-mails and home paths, mostly test fixtures and signed fixtures), listed for follow-up.
- Allow rules are scoped: the CHANGELOG-history, PR #515 and signed-fixture exemptions cover name detectors only, so e-mail, CPF, CNPJ, home-path and SSH-alias detectors still scan those paths. The blanket exemption for the privacy-pending paths was removed, and the third-party role address is matched on the address itself. Temporary rules expire on 2026-12-31 with a tracking reference.
- The file name of a binary file is scanned too.
- The report no longer prints a flagged name inside a file path: a path component that carries one is shown as `[masked:<hash>]` (text and JSON).
- Identifiers detected on the whole path (home path, SSH alias, a CNPJ whose slash spans two components) are masked in the printed path too.
- Temporary allow rules now cite real issues: #638 (regenerate the signed almanac fixture), #639 (review or remove rules before 2026-12-31), #640 (maintainer-identity leftovers); #641 tracks the CI gate and #642 the role-based wording of the placeholder organization name.
- Review fixes in docs: redacted tracker references no longer pair a stale label with a dead link, the secret-prefix pre-flight no longer searches by a company name, and the loop-closure script runs validation, staging, commit and push inside the feature worktree (only cleanup returns to the root).
- Anima naming examples and the wacli dogfood note get neutral file names.

### Added — `panoptes` 5.2.0 contract (reviewed candidate, outside every loaded path)

- `docs/candidates/panoptes-5.2.0/CANDIDATE.md`: multi-harness coordination contract (status beacon, anti-entropy
  gate, Executor ≠ Reviewer pinned by SHA-256, single-entry bus, Rule 28). Approving or merging a
  PR by another person is a STOP unless the operator gave express, recorded authorization for that
  repository. The 15-thread ceiling is concurrency, not budget: each round declares its cost and
  follows the operator's monetary cap. Activating any n8n flow is a new routine and needs an
  explicit operator order. Installation needs a PASS by a distinct model on the final bytes.
- The candidate is **not** under `skills/`, so `pi install ...@main` (the `pi` manifest loads `./skills`), the plugin and skills.sh do not distribute or trigger it; merging this PR installs nothing. `docs/candidates/README.md` states the promotion rule (PASS on the final bytes by a distinct model, technical review and installation with green checks, cost cap zero until the FinOps agent sets one). `tests/test-candidates-not-loaded.sh` guards the separation.

### Fixed — `proactive-hour` 0.2.2: pulse wrapper keeps `record.json` for the stage 2 session

- `references/operations.md`, pulse adapter: the capped-P0 summary is still delivered before any exit. `record.json` is now removed only on NOOP (after the decision) and, on ACT, only after the stage 2 session, so the session reads `mode` and `max_subagents` from `record.json` in `$WORK_DIR`. The `EXIT` trap still cleans `$W` at the end.
- Wrapper tests no longer depend on the caller's environment (`PULSE_PROMPT` is set by the test). New wrapper scenario w03 (ACT keeps the record for stage 2). `proactive_hour.py` unchanged.

### Fixed — `proactive-hour` 0.2.2: capped-P0 summary delivered by the pulse wrapper

- `references/operations.md`, pulse adapter: after every clock record and before any exit or the `EXIT` trap, the wrapper reads `p0_capped_pending` from `record.json`; if `count` > 0 it appends one JSON line to the operator's `PULSE_OUTBOX` (or prints it to stdout), even when the clock record is `NOOP`. Only then it removes `record.json` and decides ACT/NOOP. Documentation only: `proactive_hour.py` is unchanged.
- `references/operations.md`: at activation, the operator logs the effective daily P0 cap (flag, else env, else default 1) and checks it against the private overlay.
- `references/pulse-contract.md`: the script does not sum across pulses; the fleet P0 cap is enforced by the sum of the per-pulse caps in the private overlay and by cost control.
- 2 new wrapper scenarios (w01, w02).

### Added — `proactive-hour` 0.2.2: daily cap of P0 ACTs per pulse

- `cadence` caps P0 ACTs per pulse in a rolling 24 h window: `--max-p0-per-day` (env `PROACTIVE_HOUR_MAX_P0_PER_DAY`), default 1 (most conservative); 0 disables P0 ACTs. A negative value is a usage error.
- A P0 over the cap → `NOOP p0-daily-cap`: no session, no ACT recorded, id not added to the seen history. The check runs under the same state lock, after the event-id dedup, and also applies in the ≥ 95 % / unknown band.
- The same P0 id counts once in the 24 h window: a repeat is `NOOP duplicate-event` even if it left the 50-id seen history.
- Blocked P0s increment a pending counter in the state (`cadence.p0_capped`); the next clock record exposes `p0_capped_pending` (`count`, `ids`) for one summary to the orchestrator and resets it.
- No automatic cap adjustment. `pulse-contract.md`: the sum of the per-pulse daily P0 caps must not exceed the fleet cap defined by cost control.
- `SKILL.md` 0.2.1 history row: "(P0 bypasses the gap, but keeps id dedup and usage bands)".
- 7 new cadence scenarios (124 in the suite). The script SHA changes; the pin moves only after review.

### Fixed — `proactive-hour` 0.2.1: pulse cadence hardening

- `cadence` record (with `--inventory`) now applies the same weekly-usage bands as the gate, fail-closed (unknown usage = P0 only); a blocked record writes nothing, so the novelty stays pending.
- Event dedup: `--event-id` (opaque, stored through `safe_id`, last 50) makes a repeated event `NOOP duplicate-event`; an `event` trigger within `--min-act-gap-min` (default 60) of the last ACT is `NOOP min-act-gap`; P0 ignores the minimum gap between ACTs (it is urgent by definition), but stays subject to the event-id dedup and to the usage bands.
- `last_full_at` that is naive or unreadable is invalid and fails closed to LIGHT (missing still allows the first FULL).
- The clock gate slack is explicit: 5 min (`CADENCE_GATE_SLACK_SECONDS = 300`), so a fixed hourly schedule that wakes a little early is not skipped; the 24 h FULL cap has no slack.
- An event held by the minimum gap is deferred, not dropped: the next clock or event record after the gap turns it into ACT.
- Overlapping ticks serialize their state read-modify-write with an exclusive lock on `<state>.lock`. The kill-switch is checked again after the lock. A deferred event is picked up only after the minimum ACT gap, even when the gate slack lets a clock tick in early.
- The deferred ids are merged into the seen history before the current event id is appended, so the current id is never evicted by the 50-id limit (review thread 13).
- The pulse adapter wrapper passes every path as one argument (shell function, quoted).
- `references/operations.md`: a pulse adapter wrapper in the order kill-switch → pins → cadence gate → inventory → cadence record, deciding by `cadence.decision` of the record step.
- `tests/test_pulse_contract.py`: the private-term list (and its unsalted hash prefixes) is removed from the repository; the scan reads an operator file outside the repository via `PULSE_PRIVATE_TERMS_FILE` and skips with a notice when unset; the scan's self-test uses synthetic terms. `skills/README.md` count aligned to the 118 top-level skills tracked by git.
- 10 new cadence scenarios (98 in the suite). The script SHA changes; the pin moves only after review.

### Changed — repository moved to the `eko-im` organization

- The repository moved from `ekson73/multi-agent-os` to `eko-im/multi-agent-os` on 2026-12-06 (old URLs redirect). Operational locators now name `eko-im`: install commands, `plugin.json`/`package.json` repository URLs, the `packaging/opencode-maos` files, README/SECURITY, skill docs (including `skills/ttl-policy/SKILL.md`), PROV headers, the `res-guard.service` Documentation link and the `protocols/*.md` CANONICAL headers. Historical records, PR links and the `maos-mcp-hub` stored identity (`_OWN_REPO`) are unchanged; the hub identity needs its own migration. Refs eko-im/eko-backlog#368.

### Added — pulse family: `project-push-pulse`, `prosperity-pulse` 0.1.0 and the `self-evolution-pulse` mode

- Event-first pulses, one owner per front: `skills/project-push-pulse/` ("A Hora da Entrega", one parameterized skill instantiated per project; woken by GitHub push, PR, issue and CI events), `skills/prosperity-pulse/` ("A Hora da Prosperidade"; woken by opportunity, metric or feedback signals; its DoD is a ready package — value thesis, prototype, unpublished landing page, proposed price — handed to the human owner, and it stops at the last reversible step: no charging, contracting, announcing or publishing on their behalf) and `skills/virtuous-spiral/references/self-evolution-pulse.md` ("A Hora da Autoevolução", a mode of `virtuous-spiral` §9 woken by "delivery completed"; `virtuous-spiral` 0.5.0, floor hash unchanged). No soul-names. The `-pulse` suffix names the family and is not derived from the `pulse` skill; each pulse composes it.
- `skills/proactive-hour/references/pulse-contract.md`: the shared closed fields (owner, reviewers, trigger, safety-net clock, one state file, DoR, DoD, deliverable, motivation, intention, cost budget ≤ 2 % weekly per pulse, ≤ 10 % for all routines), stage 1 without a model call, weekly-usage bands (≥ 60 % daytime every 2 h, ≥ 80 % events and P0 only, ≥ 95 % P0 only; unknown usage fails closed), access failure escalates instead of degrading, GUT × Eisenhower priority, minds, the L1–L6 agency stack, the floor and a slot prompt template.
- `proactive-hour` 0.2.0: new `cadence` subcommand in `bin/proactive_hour.py` (gate without `--inventory`, recorder with it): no-op backoff 60 → 120 → 240 min after 3 no-ops in a row, back to 60 on the first novelty (an event or P0 trigger is novel by itself; a clock tick is novel when the inventory hash differs from the last one cadence recorded), FULL at most once per 24 h (hard cap) and only with novelty, at most 1 subagent; `--local-hour` is required; `inventory` now keeps the `cadence` key so each pulse has one state file. No new orchestrator. The script SHA changes, so its pin moves only after review. 15 new `cadence` scenarios and 8 contract tests (`test_pulse_contract.py`, including a no-private-names scan that keeps private terms only as hashes); 88 scenarios in the suite.
- Merging switches nothing on: no routine is created; activation stays with the orchestrator after red-team clearance and the cost opinion.

### Added — `prosperity-hour` 0.1.0: Motor da Prosperidade, the venture engine of `prosperity-pulse`

- New skill `skills/prosperity-hour/` (class 2, ADR-022): the domain preset for an hourly owner of the eko venture portfolio. It composes pulse core v1.3.0 / `proactive-hour` (cycle, rank, minds), `founder-playbook` (stage gates), `anima` and `agentic-tool-forge`, and reimplements none of them. Merging it arms nothing: the routine text in `references/routine-prompt.md` stays off until Emilson's own yes, a cost opinion and a monthly cap.
- `bin/prosperity_hour.py` (stdlib, `python3 -I`, usage errors exit 2 with JSON): `rank` (invalid and duplicate rows out without aborting, class-X ventures out, kill rules on evidence kinds `problem`/`used-product`/`paying-user`, GUT ≥ 8, integer EV-proxy score on 1-5 bands, one build slot held by the oldest build venture, 3 research slots, `picks` and `bleeding`), `gate` (A/B/C/X closed vocabulary, never-roots → X, unknown → C, repository writes A/B only when private, on a feature branch, with no CI change and no Git deploy; tickets and comments need only a private repository), `profile` (venture task → `proactive-hour minds` profile) and `floor` (operator's 16 traits always, 6 venture minds at high risk or on money and gate tasks, 3+1 focus kept, cap 33, optional catalog pin).
- Gate packs G0 charter, G1 go public, G2 start charging, G3 raise the cap (`references/gates.md`), absorbed from a parallel agent-bridge draft so there is one owner and one copy.
- Private by default: the real ledger and candidates live in the pulse's private state, never in this public repository; `references/ledger.example.json` is synthetic. 42 unittest scenarios. Red-team rounds 1 (BLOCKED) and 2 (CLEARED-WITH-FIXES) and an independent review applied.

### Added — `proactive-hour` 0.1.0: A Hora da Pró-atividade, hourly proactive heartbeat preset

- New skill `skills/proactive-hour/` (class 2, ADR-021): one compose-only preset for a 24x7 hourly cycle. It stops bleeding, inventories worlds (OK/DEGRADED/AUSENTE) with a state hash, and ends silently with no model call when nothing changed (free only when the scheduler runs `inventory` before it opens a session). FULL sweeps run every 3 h and are forced when the last one is older than 3 h; LIGHT hours handle only bleeding and deltas. It composes `on-call-shift`, `work-compass`, `pulse`, `work-drain`, `ooda-loop` and `virtuous-spiral`, and reimplements none of them. Merging it switches nothing on: activation needs the explicit order of the human owner and a cost opinion. Before class A or B, `rank` applies the operator floor (deny by default: allowlisted action × non-trunk target, a normalized verb+object net over every string, `decision-engine` routing); reviewer corpora are kept as test fixtures and the heartbeat prompt states the executor requirements.
- `bin/proactive_hour.py` (stdlib, run as `python3 -I`) has four subcommands:
  - `inventory`: read-only probes from an operator manifest, pinned by SHA-256 and limited to a read-only executable allowlist (`--worlds-sha256`, fail-closed); the compass script is pinned and run from a verified copy. It reads a kill-switch file first, between probes and before ACT (exit 3). It consumes `bin/work-compass-aggregate.py --json` as one world and never prints raw output, only hashes, counts and opaque, size-limited ids.
  - `rank`: bleeding is a sort key and propagates to blockers. Score = GUT × quadrant × unblocks ÷ effort ÷ √blast, with at most 3 picks and at most 1 L. Autonomy A/B/C fails closed. Skip reasons use a closed vocabulary.
  - `minds`: 3 dominant + 1 opposite inside an 11/15/23/33 set with the core six and all 7 groups; the catalog is pinned (`--catalog-sha256`). A mind is a posture, not an extra model call.
  - `matrix`: drift-tested.
- `references/minds.md` is the single 45-mind catalog. `references/heartbeat-prompt.md` is the only prompt (vendor-neutral slots; pin mismatch means report once and exit). `references/operations.md` holds the trust boundary, the two-stage adapter, the kill-switch and the cost estimate (8–24 ACT cycles/day per agent).
- Credit: the ranking, autonomy, minds sizing and base tests are ported from `initiative-pulse` 0.2.0 (Claude Duet). 65 unittest scenarios.

### Fixed — goal-recovery provenance gate refuses unread-only citations

- `skills/goal-recovery/bin/validate_envelope.py`: a handoff or DoD envelope with `confidence>0`, `inconclusive.flag=false` and no `recovered_from` entry with `read: true` (only `read:false`, non-boolean `read`, `read` missing or non-object entries) is now a SpecError (exit 3), the same as an empty list. Setting `inconclusive.flag=true` still defers it. Schemas and SKILL.md list the new case. Tests in `skills/goal-recovery/tests/run-tests.sh`; mutation-checked manually (the new gates fail on main) (ekson73/eko-backlog#364).

### Fixed — fail closed in hooks and test fixtures (#399, #495)

- `session-fission/snapshot.sh`: a gitleaks scanner error is no longer reported as
  `findings`, and a non-zero gitleaks exit no longer aborts before the manifest (#399).
- `preflight` SessionStart heal never rebases; a diverged branch DEFERs. Rebase is
  opt-in via `GSS_ALLOW_REBASE=1`. Fast-forward of a clean tree is unchanged.
- `session-fission/snapshot.sh`: the gitleaks log check no longer pipes into
  `grep -q` (SIGPIPE 141 under pipefail turned an ERR scan into `clean`); a manifest
  whose scan did not complete (`scan-error`/`skipped`) is never reused, so a retry
  re-scans instead of reporting `cached`. ANSI codes are stripped with a literal ESC byte (BSD sed does not expand `\x1b`).
- `worktree-gate.sh`: an unexpected fault while gating a git command now blocks
  (exit 2) instead of letting the command run, including a run-log allocation
  failure before the self-heal trap, an exit 0 that reached no verdict (how macOS bash 3.2 reports a `set -u` abort) and a large git input (no SIGPIPE in the fault classifier). The AI-CLI self-heal relay is opt-in
  (`MAOS_SELFHEAL=1`, off by default) and proposal-only: verified read-only
  harnesses (kiro-cli, claude, codex), answer saved to an owner-only (0600) proposal file, no write or
  shell tools.
- `worktree-gate.sh` self-heal (opt-in): reads are limited to the repository of the script under repair (Claude: `Read(//<repo>/**),Grep,Glob` with that repo as cwd); a harness whose read tool can reach any path (kiro-cli `fs_read`, codex read-only sandbox) is no longer launched by the gate. `snapshot.sh`: reusing a snapshot returns its recorded scan state (`clean` or `findings`) with `"cached":true`, instead of a bare `"gitleaks":"cached"` that hid findings.
- Test fixtures: new `tests/lib/fixture-guard.sh` stops allocation, mkdir and
  directory-entry failures and inherited `GIT_DIR` before any git mutation; applied to
  the locus, gitleaks-config, preflight-r0 and worktree-gate suites (#495).

### Added — `cloud-iac-engineer` agent

- New agent `agents/cloud-iac-engineer.md` (generic, `latent`): Terraform/OpenTofu networking and security groups, managed-database networking and TLS enforcement, IAM roles and workload identity, drift detection, import of hand-made resources ending in a no-op plan, and plan-review discipline. It declares the `SEAT-PROFILE.md` seat profile (L5; L4 for state restructuring and database cutovers) and a `latent` role contract; applies to shared or production environments, stateful destroy/replace and shared-state edits stay with the human owner.
- `agents/README.md` and `agents/COWORK-AUTONOMY-POLICY.md` list the agent; the Role Coverage Map row "DevOps (AWS/IaC/Terraform)" points to it, with the external plugin agents kept as optional extras.
- The `devsecops-engineer` first proposed in the same PR was dropped: the version in main (#504), with `security-incident-responder` and `secops-engineer`, already covers its scope.

### Added — `protocols/agent-mailbox-protocol.md` (proposed)

- New protocol note: the mechanics of a networked mailbox that carries ACP messages between harnesses in one trust boundary. Covers the envelope fields, addressed send/receive over MCP tools, poll vs push receive, lease claim/renew/steal with a TTL and a fencing generation, refusal of unknown recipients and personal data before write, the replay/expiry guard, and an idle self-shutdown rule. Linked from the README protocol table.

### Added — ACP: claim before touching a pull request

- `protocols/agent-comm-protocol.md` § Claim before touching a pull request: before pushing to, closing or commenting on a PR you did not open, read its comments and skip it when another agent claimed it less than 2 h ago; else post a claim (who, what, until when), act, then post the result to release it. Older claim wins; the other agent reports to its conductor. Pointer added to `AGENTS.md` § Commit & PR Guidelines.

### Changed — gitleaks default rules are part of the gate

- `.gitleaks.toml` sets `[extend] useDefault = true`. Built-in rules, including `github-pat` and `aws-access-token`, now run with the `app-*` rules. Downstream copies of this config fail closed on those patterns. Fixtures that the built-in rules flag are synthetic or assembled at runtime; paths are not allowlisted to hide them. The URI and password-assignment rules also have no entropy floor, and the uppercase-constant allowlist is case-sensitive, so a short or lowercase alphanumeric secret is no longer silent.
- `.gitleaksignore` lists measured commit fingerprints (`commit:file:rule:line`) for historical fixture, example, hash, and other false positives (triage 2026-11-13 added 184, one per finding, never by path). Gitleaks 8.30.1 ignores a `fingerprints` key inside `[allowlist]` without warning, so the lines live in this file. Possible real findings in `step1010_logs.txt`, `step1012_fly_deploy_logs.txt`, and `docs/insights/secret-management-strategy.md` are not ignored.
- 2026-11-28: the `aws-access-token` hits in `step1010_logs.txt` and `step1012_fly_deploy_logs.txt` are one AWS key ID, measured Inactive in IAM (rotated; the active key is another). Its 9 history fingerprints are now in `.gitleaksignore` with that justification; the value is absent from the current tree.
- 2026-11-28: exact exemptions for code values that are not credentials: `os.getcwd` (a call, like `os.getenv`), the policy/flag enum pairs `leaked_secret` = `escalate`/`deny-rotation` and `raw_secret` = `raw-secret`, and the scanner default `${MAOS_SECRET_SCANNER:-gitleaks}`. Key and value are both pinned on the match; `tests/test-gitleaks-config.sh` adds negative canaries and an anti-bypass case (another value, a glued suffix, another key).

### Fixed — `on-call-shift` 0.3.2: legacy deadline validated like `open_shift` (#622)

- `migrate()` now validates a promoted legacy `until` with the same `_deadline` check `open_shift` uses (finite, non-negative epoch seconds, below the millisecond bound); a pre-1970 `until` (e.g. `1900-01-01`, deadline -2208988800) is no longer promoted and `legacy_budget_not_promoted` logs the `BAD_BUDGET: deadline` reason. A valid `until` is still promoted.
- Scenario 126 extended (`tests/test_shift_engine.py`).

### Fixed — `on-call-shift` 0.3.1: legacy deadline migrated; invalid `now` refused (#619)

- `migrate()` (used by `load()` and `load_checked()`) promotes a v0.2.0 (`state@1`) money cap and deadline that were recorded only in the log: from the most recent `usd_ledger_armed` event, `until` (ISO-8601 with an offset) becomes `budget.deadline` in epoch seconds, UTC, and `cap_delta_usd` / `baseline_usd` / `freeze_at_delta_usd` become a USD `budget.money` delta. Each missing field is promoted on its own and an explicit `deadline` or `money` is never overwritten (the log entry lists `promoted` and `kept`); a malformed or naive `until`, or a missing or non-numeric field, promotes nothing and appends `legacy_budget_not_promoted` naming what was skipped; a non-numeric `at` leaves the meter `SPEND_NOT_MEASURED` (fail closed). The incident's own `night-20261125` state file (fixture `tests/fixtures/night-20261125-state-v1.json`) now reaches `close_at_cutoff` and ends `STOPPED` with `stop.kind=cutoff`, instead of `NOT_AT_CUTOFF`.
- Every public API that takes `now` (engine, `continuity`, `watchdog`) raises `ShiftError("BAD_NOW")` for a boolean, a non-number (an ISO string too), `None`, an integer too large for a float, NaN or ±infinity, before any change; previously an ISO string raised a raw `TypeError` mid-transition.
- Scenarios 126–127 (`tests/test_shift_engine.py`).

### Fixed — `on-call-shift` 0.3.0: the shift now works (postmortem night-20261125)

- Incident: a v0.2.0 night shift (explicit backlog, US$ 50 cap, 09:00 deadline, OMP host) opened, reported `DEGRADED`, deferred all work to "your next turn" and delivered 0 items in 11 h; its 1 h lease lapsed and the state stayed `ACTIVE`. Root causes, each confirmed against source: no work loop; OMP's real wakeup (a pending background job starts a follow-up turn) not modelled and the recovery text pointed to "the next human turn"; no engine path from a given backlog to in-flight work (`adopt` raised `BACKLOG_GIVEN`); `budget` counted adoptions only; the holder could not close at the cutoff; intake types friction; a per-turn `postflight` would have frozen admission for good.
- `SKILL.md` gets a mandatory **Work loop** (dispatch in the intake turn; every wake = `apply_tick` → results → `select_next` → dispatch → `may_yield`; never end a turn while eligible work, budget and time remain; idle only with a wakeup armed) and a **Host adapters** table (OMP: background job = wakeup, async `sleep N` with N ≤ half a lease = heartbeat, `SUPPORTED` when bound to the supervisor's session; other hosts unverified → `DEGRADED`).
- Engine: `start_item` (given list → in flight, same checks as `adopt`); money budget `{currency, amount, freeze_at, baseline}` measured as a delta (`record_spend`, `apply_tick(spend_total=)`) plus `deadline`, with automatic admission freeze (`SPEND_CAP_REACHED`, `DEADLINE_REACHED`, fail-closed `SPEND_NOT_MEASURED` / `SPEND_MEASUREMENT_STALE` / `SPEND_MEASUREMENT_INCONSISTENT`); `arm_heartbeat` and `may_yield` (the loop's only exit); holder `close_at_cutoff` (`STOPPED`, `stop.kind=cutoff`, allowed after the lease lapsed, never before the cutoff); a new tick and arming renew the lease; `open_shift` takes `scope` as a list, refuses an empty `backlog` and takes the budget as the principal's terms. Continuity: `reopen_admission` lifts the holder's own `POSTFLIGHT` freeze (never a cutoff); preflight, handoff and diagnosis show the cutoff and the heartbeat.
- Compatibility: additive state fields (`budget.money`, `budget.deadline`, `heartbeat`, `stop`) under a new schema id `on-call-shift/state@2`; `load()` and `load_checked()` migrate a `state@1` (v0.2.0) file and refuse any other schema (the incident's own `state.json` validates after migration); `load_checked()` saves the migrated file at once (revision `migrated`), so the hash chain holds. Rollback: a v0.2.0 engine's `load()` refuses a `state@2` file (`SCHEMA_MISMATCH`), but its `load_checked()` checks no schema and resumes it: with a count cap it runs with the money cap and the deadline silently ignored (fail-open, measured); without one, `select_next` raises. So after a revert never resume a `state@2` file: the principal opens a new shift. Copy the `state@1` file before upgrading: `.prev` keeps the legacy bytes only until the next save. Intake change: a money cap now needs a `deadline`, and a count must be a whole number (`1.9` or `True` is `BAD_BUDGET`; v0.2.0 truncated a bare `1.9` to 1); a bad bare budget (text, negative) is `BAD_BUDGET` too, no longer `MISSING_FIELD`. Tests: 98 → 132 (`test_92`–`test_125`, plus the new mutators in `test_31`); each new test fails on the engine it guards against.
- Review hardening (PR #618 bots): intake numbers and spend readings that are non-numeric, NaN, infinite or negative fail closed; relief and takeover drop the previous holder's heartbeat; team admission respects frozen admission and an unmeasured money cap; `postflight` keeps an earlier freeze reason; preflight routes an overdue wake past the cutoff to `close_at_cutoff`; `apply_tick(spend_total=None)` (the ledger could not be read) blocks new work like `record_spend(None)`, while a wake that does not measure omits `spend_total`.
- Independent verdict (PR #618 @ced0d710, 8 findings): a spend reading that contradicts the meter (goes down, NaN, negative, not a number) makes it `SPEND_UNMEASURABLE` (`money.inconsistent_at`, sticky); the principal's `rebaseline_spend` trusts the meter again and keeps the spend counted (baseline = reading − spent), and a relieved or taken-over shift re-baselines on the new holder's own ledger; `capabilities` is an intake field and the OMP open call is written out (`NO_HOST_WAKEUP` on OMP → arm the heartbeat, never postflight); `arm_heartbeat` refuses `HEARTBEAT_AFTER_DEADLINE` and one armed past the deadline counts as unarmed; a later safety freeze replaces `POSTFLIGHT`, and relief reopens only `POSTFLIGHT`; `select_next` answers `reopen_admission` for the holder's own `POSTFLIGHT` freeze; overflowing numbers and a non-string currency fail closed and `apply_tick` validates the reading before any change; `deadline` is epoch seconds, UTC (≥ 1e11 refused, echoed as `deadline_utc`).
- Independent verdict r2 (PR #618 @cb839548): a meter failure no longer stalls the shift. A failed read (`None`) is not a contradiction: `SPEND_NOT_READ` (`money.read_failed_at`) blocks new work until the next good reading and never sticks. While the meter is `SPEND_UNMEASURABLE` or `SPEND_NOT_READ`, `may_yield` keeps a tick-only heartbeat chain (no dispatch), so the lease never lapses, the holder still closes at the deadline and the principal's `rebaseline_spend` resumes the work (before, one unreadable read let the lease lapse about 90 min later). `load_checked` also saves a legacy `.prev` reached by its fallback (`previous_migrated`). The skill says the holder never supplies the principal's name (`rebaseline_spend`, `stop_shift`, `arm_successor` need the principal's explicit order), takes a final `record_spend` before `propose_handoff`, and that `start_item` trusts the list it is handed (caller-trusted, like `adopt`).
- Independent verdict r3 (PR #618 @5bf239b6): unmetered wakes are bounded. A money cap needs a `deadline` (`MISSING_FIELD`, `budget.deadline`), and a flagged meter's tick-only chain lasts at most two leases from the first flag (`FLAGGED_METER_MAX_LEASES`, measured from `inconsistent_at` / the first `read_failed_at` of a run): then `may_yield` answers `METER_FLAGGED_TOO_LONG` (`report_degraded`, nothing re-armed), so the lease lapses and the next wake is the principal's; an overdue wake past the deadline still closes. Before, with no deadline the chain ran for as long as nobody stopped the shift (1800 wakes measured). Counts (`adoptions`, a bare budget) must be whole numbers: `1.9`, `2.5`, `True` or `"2.7"` is `BAD_BUDGET`, never truncated (graphify thread).

## [1.23.1] - 2026-11-24

### Fixed — `hitl-scorecard` no-code footer is harness-neutral

- A digest without a root session id said `use o AskUserQuestion`, which is wrong on OMP (its native panel is the `ask` tool). It now reads `decida no painel nativo do harness`. Test: `test_no_root_session_means_no_numbered_digest` covers OMP and Claude Code.

## [1.23.0] - 2026-11-24

### Added — `/hitl-digest` scorecard view + selection panel (`synopsis-panel` v0.3.0)

- `skills/synopsis-panel/bin/hitl-scorecard.py` (`render` · `ask` · `parse` · `aggregate` · `lint`) implements `hitl-digest` spec §8 (v2.7.0): BLUF cards with `harness · repo · sessão` origin, AskUserQuestion payload or OMP `ask` HTML form with nothing preselected (timeout, idle auto-resolve, cancel and free text stay pending), multi-session `NEEDS-OPERATOR` aggregation, and spec lint. Reuses the engine's option builder; `/hitl-digest` stays the entry point. Tests: `skills/synopsis-panel/tests/test_hitl_scorecard.py`.
- Compact card (the one that goes in a reply): up to 5 lines in BLUF order (title · `A ✅ <action> — porque <rationale> (<conf> · <pointer>)` · other options · `⌛ cost · ↩️/🚪` · origin only when it differs from the footer). When the body would pass 15 lines, cards drop to 3 lines from the lowest priority up. Nothing is cut with `…`; the lint warns when `title`, `rationale`, `cost_of_delay` or `effect` exceed their line budget, so they are shortened at the source. New schema field `rationale`, required with a recommendation (lint error).
- A decision needs 2–4 real options: `render`/`ask` refuse one with a single option and `aggregate` lists it under `rejected`. Before, the engine's `Manter pendente` filler turned a one-option card into a phantom letter B.
- `aggregate` dedupes by (`origin.repo`, `id`) when the decision carries an `id`, and by (`origin.repo`, normalized ask) only on the legacy path (bare `NEEDS-OPERATOR` lines); the session stands in only when the repo is unknown. Two ids with the same ask in one repo stay two cards; the same ask in two repos is two cards.
- Reversibility is per option: each option carries `reversible` (↩️/🚪 glyph beside it) and `effect`; `cost_of_delay` stays on the card, and a card-level `reversible` (legacy) is every option's default. Lint error when the recommended option is 🚪 and its confidence is not `alta`.
- The scorecard contract ships with the plugin as SSOT: `skills/synopsis-panel/references/hitl-scorecard.md` (the personal `hitl-digest-spec` §8 keeps a summary). Its canonical example uses synthetic fixtures only (`org/exemplo`, `exemplo:` pointers).

### Fixed — `synopsis-panel` digest code is UTC (spec §2)

- `synopsis-fuse.py` `_digest_code` computed the code minute in host local time; spec §2 requires UTC since 2.5.4. It is now the only generator (UTC) and `hitl-scorecard.py` imports it; the local time appears only in the header's correlation parenthetical (`_digest_head`). Same instant ⇒ same code in both surfaces under any `TZ` (tests in both suites). `commands/hitl-digest.md` updated.

**Activation after merge** (this entry stays under `[Unreleased]`): the live OMP and Claude Code load `maos@vek-claude-plugins`, whose cache is keyed by `.claude-plugin/plugin.json` `version` (1.22.1). Ship it with a separate `chore(release): maos 1.23.0` PR (only `plugin.json` version + a `## [1.23.0]` CHANGELOG section, per `scripts/check-release-coherence.py`), then `scripts/sync-version.sh` for the derived files, then on each machine `claude plugin marketplace update vek-claude-plugins && claude plugin update maos@vek-claude-plugins` and restart the session.

### Fixed — on-call-shift recovery follow-ups

- `recover_child` now refuses `STALE_CHECKPOINT_IN_FLIGHT` when an item that was in flight at a failed child save is no longer in flight in the new checkpoint and is not recorded as completed in its log. The failed in-flight sets of the same pending entry are unioned for every failed save that advanced the floor (tuple >= the current floor), and an earlier failure never loses items already in the floor, so a reload to an older revision followed by another failed save cannot erase the item. A checkpoint with non-string `in_flight` or logged ids is refused as `CHECKPOINT_UNREADABLE` instead of raising `TypeError`.
- Tests: `test_85` (counter rolled back by reload), `test_86` (missing `save_seq`), `test_87` (two failures at one cursor), `test_88` (legitimate completion is not refused), `test_89` (second failed save after reload) and `test_90` (malformed ids); suite 91 → 97.
- Documented in `skills/on-call-shift/references/continuity.md`: the child controls its own checkpoint file (`save_seq`, `in_flight`, `log`), so the check does not cover a completion, gate, delivery or budget reverted by a reload, nor a child that forges its own file. The recovery gate `changelog-required` is not applicable to these paths, so it did not validate this entry.

### Added — `on-call-shift` skill v0.2.0

- New skill `skills/on-call-shift/`: holds an on-call shift with one holder, a persisted lease and cursor, the principal's mantras (defaults when none are given), and relief only on a successor ACK that echoes cursor, in-flight work and gates. When no backlog was given or it is done, it reads every authorized tracker, merges the same intent across trackers and pull requests, keeps RACI/DARCI roles `unknown` when unnamed, and adopts one eligible item or waits with a reason. Tick, notification, wakeup and resume stay distinct; without a bound wakeup transport the shift reports `DEGRADED` and never claims continuous coverage. A result counts as done (UDV) only when the intended recipient received it and is satisfied; blast radius is checked before each effect; a dead holder is replaced only by a successor the principal armed for the current generation; the arming is consumed by that one takeover, so a second expiry without re-arming is DEGRADED, and replay and self-succession are refused. The existing timer only observes; the skill never claims 24/7 coverage. Every mutator requires the current lease and generation; `adopt` re-checks gate, owner, budget and capacity; a handoff ACK must match the live state. Decision-point lens questions, incident preemption keeping the cursor, and route changes only on new evidence; stop or revocation overrides everything. Owner conflicts across sources block adoption; a granted gate unblocks it; a replayed rejection reopens once. Continuity: autosave per transition, handoff derived from the snapshot, preflight/postflight, readable diagnosis, a separate logic-only watchdog (no installed watchdog, no live wakeup), and a conflict resolver that never decides by majority or arbitrates a human authorization. The holder never grants a human gate; every connector gate survives the merge; deliveries dedupe over all sent results. Own team: admission by scope, risk, budget and seats; drain before retire; idempotent retirement; other owners' members untouched. Own tools are admitted through the same roster with a recorded reuse/configure/extend/create/none decision; requests to create or delete shared resources are parked. Child-checkpoint recovery: after a child's save fails, `recover_child` validates the new checkpoint (hash, same child, generation, cause), persists the parent first and reopens admission once; human gates and other freezes stay. A child failure never overwrites an earlier parent freeze; a checkpoint older than the failed save (generation and cursor) is refused. A monotonic save counter refuses an older checkpoint with the same generation and cursor (changes without a tick).
- Reference engine `bin/shift_engine.py` (stdlib, no network, no model) and 84 acceptance scenarios in `tests/`, run by `.github/workflows/on-call-shift-tests.yml`. Composes `ooda-loop`, `work-drain`, `work-compass` and `spec-backlog-ticket-reconciler`.

### Added — `cmux-concierge` skill + `bin/cmux-concierge` executor

- New skill `skills/cmux-concierge/SKILL.md` (0.1.0) and executor `bin/cmux-concierge`: unattended care for cmux-cloud VMs. `check` diagnoses tunnel, VM state, ssh, DNS, resolver, egress and the login status of kiro-cli, claude, codex and kirocrew (one word each, never the output). `heal` climbs L1 relink resolv.conf to the systemd-resolved stub (backup + `undo`) → L2 restart resolver → L3 restart the local cmux system tunnel → L4 `cmux vm restart` (opt-in `--allow-reboot`). Every rung is GUARD → ACTION → POST-CHECK, idempotent, `--dry-run`. Sign-in, credentials and spend (resume/create VM, pool) return NEEDS-HUMAN (exit 2).
- Hermetic tests `bin/tests/cmux-concierge.test.sh` (17 checks; mutation-checked). VM unreachable with the system tunnel down, and DNS broken without passwordless sudo, return NEEDS-HUMAN (exit 2), matching §Boundaries. After a real L4 reboot, heal re-runs L1/L2 once.

### Changed — git-cycle-sentinel A4: signing optional

- `git-cycle-sentinel` 0.1.1 → 0.1.2: criterion A4 is now "signing optional" (operator decision D2, 2026-11-21). Try to sign where `commit.gpgsign=true`; on signer failure commit unsigned and continue. Only a remote `required_signatures` ruleset enforces. `--no-verify` stays forbidden.

### Changed — session orientation contracts

- Keep `pulse`, `session-reentry`, and `live-session-continuity-recovery` distinct; the existing `maos-concierge` now selects by current intent and evidence source, not time since a pause.
- Clarify read-only reconstruction, proposed priority routes, and current persistence opt-in. Session reload hints use natural-language skill requests without assuming host slash discovery; no new wrapper, parser, or execution pipeline.

### Added — `security-incident-responder` agent

- New agent `agents/security-incident-responder.md`: runs a security exposure (leaked secret, credential in
  history, open data store, unauthenticated surface) through detect → triage → contain → eradicate →
  recover → learn. It writes the incident record, the ordered containment and rotation runbook for the
  console-holding human, the prevention pull request and the post-incident review. It never rotates,
  revokes, rewrites history or touches production; those stay HITL under `COWORK-AUTONOMY-POLICY.md`.
  Registered in `agents/README.md` (Available Agents + Role Coverage Map row `GAP→NEW`).

### Changed — `libras-writing-bridge` v0.1.1: PII refusal, opt-in avatar, lexicon sense fixes, round-trip check

- Mode `escrever` always refuses secrets, credentials, access codes and
  document numbers. Other PII enters a draft only when it is the necessary
  subject, belongs to the recipient or the sending human (never a third
  party), and that human asked for it explicitly; the type is marked and
  the value is repeated under "Confirmar com a pessoa" (R1, refined).
- External avatar links (VLibras, Hand Talk) require an explicit operator opt-in
  and a passing PII check; never attached by default (R2).
- If a Deaf person sends their own secret or PII for safekeeping, recommend
  storing it in the operator-configured custody vault, with no product, person
  or vault identifiers in the skill text (R3).
- Lexicon: correct or remove sense-changing entries and forbid chained or
  mechanical substitution (R4).
- After drafting, re-read the draft in mode `ler` and check fidelity to the
  source; adjust or flag if the sense does not match (R5).
- Description triggers now include "surdo", "pessoa surda", "deficiente
  auditivo" and "mensagem para pessoa surda"; "linguagem simples" only when
  the reader is Deaf (R6).

### Added — `libras-writing-bridge` v0.1.0: Ponte de Escrita Surda (Libras)

- `skills/libras-writing-bridge/` (new): draft-only bidirectional bridge between
  standard written Portuguese and Portuguese written with Libras influence
  (mode `ler`: interpretation with confidence and marked ambiguity; mode
  `escrever`: simple adult L2 Portuguese, with an opt-in interlanguage register).
- Ports the generic idiom and formal-vocabulary lists from
  the Akasha Ekora skill `libras-accessibility` (MIT); does not port
  emoji packaging, tests, or personal fixtures.
- Does not replace a professional Libras interpreter in legal, medical, or
  official contexts.

### Changed — `session-wrapup` v0.5.0: covers the operator's wrap-up prompt v5

- Two modes: `recall` (triggers recall · refresh · recap · retomada; Steps 0-4d + Report, no
  close) and `wrapup` (Steps 0-5 + Report); `/session-wrapup --mode`.
- New Step 0 (refresh memory, ≤ 5 lines of what changed), 4a/4b (plan and dispatch in the same
  turn), 4c (missing tool only on trigger, measure similars first), 4d (new lessons every
  interaction, "0" is valid) and a fixed six-part Report ending with the HITL digest.
- Roles R2 (a single-item worker runs it only on its item and reports to its parent) and R3 (no
  dispatch: prove with the literal error, execute directly, say so). Lens line of fired/not fired;
  `[U]` instead of an unmeasured %.
- The prompt itself stays with the operator (pointer only). Existing behavior kept:
  `bin/scoreboard.py`, exit codes, tests, priority order and close-out sequence are unchanged.

### Added — `session-wrapup` v0.4.0: gate on the pre-HITL seven-minds record

- **Breaking input change** in `bin/scoreboard.py`: every HITL item needs a `precheck` record
  (seven minds with real notes, verdict A/B/C, basis, origin; undo for B; lock or HITL type for
  C). Refused (exit 3): missing mind, empty or placeholder note (also repeated, `TBD TBD`), bad verdict, B without undo,
  C without lock, A/B on an unnamed HITL type, A/B on a grant from data, HITL with verdict A/B, non-string enums,
  undeclared `hitl_type`, HOTL closed on a hard C (`c_kind: ladder` is the council path, only for
  trusted origin, lock `no-undo`/`beyond-scope` and no HITL type).
- `MINDS` must equal `request-carried-authorization`'s `MINDS` (test A21).
- Tests: A25-A45 (fixtures from the 5 real cases of 2026-11-04) and 16 new mutation checks
  (77 pass). SKILL.md states the limit: the gate proves the record, not the reasoning.

### Fixed — `session-wrapup` v0.3.0: independent red-team findings (relabel, falsy flags)

- **Breaking input change** in `bin/scoreboard.py`:
  - `--gate close` now requires `--baseline` (exit 2), and an item whose `kind` changed against
    the baseline (HOTL relabelled as HITL) is refused (exit 4).
  - `delegated`, `remeasured` and `digest` must be JSON booleans (exit 3); `digest` is read with
    `is True`, so `"false"` can no longer count as "in the digest".
  - Every HOTL `done` declares `delegated` (true/false). A delegated `done` needs a
    `remeasure` record `{source, ref, at, result}` with an ISO 8601 `at`; the docs call it a
    conductor declaration the gate checks for shape, not truth.
  - Optional `expected`/`delivered` pair: a `done` item with a gap is refused (exit 3).
  - `HITL_FLOOR` gains `raw-secret`, `cross-world-credential`, `access-control-self-approval`;
    `HARD_FLAG_TO_FLOOR` maps every `request-carried-authorization` hard flag, checked by a test.
- SKILL.md: EXPECTED × DELIVERED in Step 1, worker-brief DoD contract and the fixed autonomy
  ceiling in Step 4; `status: proposed` until two real dogfood cycles; `source_prompt` no longer
  points at a private vault.
- Review round: `expected`/`delivered` must be strings, `remeasure.at` must carry a time,
  baseline ids must be non-empty strings (exit 2, no traceback).
- Tests: A13-A24 and 16 new mutation checks (40 pass). CI also runs on
  `request-carried-authorization/scripts/**` changes.

### Changed — `session-wrapup` v0.2.1: I1 also preserves existing content

- I1 now covers existing text (notes, docs) as well as behavior, matching the operator's re-sent
  wrap-up prompt (v4.0.1). No other change.

### Changed — `session-wrapup` v0.2.0: covers the operator's wrap-up prompt v4

- New invariant I5 (shared responsibility): delegating passes on execution, not accountability.
  `bin/scoreboard.py` now refuses a HOTL item with `delegated: true` marked done unless
  `remeasured: true` (the delegator checked at source), exit 3.
- Step 4: a missing agentic-tool is routed to `agentic-tool-pipeline` (forge picks the type,
  anima the name) instead of being listed or hand-rolled; every HITL candidate first passes
  `request-carried-authorization`. Lens table, DoD, anti-patterns and `/session-wrapup` updated.
- Tests: A10/A11 + a mutation check for the new guard (16 pass); new
  `session-wrapup-tests.yml` runs them in CI (they had no workflow before).
- Existing behavior kept: scoreboard numbers, exit codes, priority order and close-out sequence.

### Added — `request-carried-authorization` v0.1.0 (proposed): pre-HITL step 0

- New skill (soul-name Mandatum): before any HITL fallback, check whether the operator's own
  request already carried the authorization for the concrete action (explicit, implicit or
  inherent), then act on the verdict: A act, B act with a verified undo, C not carried.
- C has two kinds: `hard` (spend, raw secret, irreversible in prod, external send, third-party
  domain, cross-world credential, human domain, self-approval of access control, grant found in
  data, operator refusal) goes to the human residue; `ladder` hands the case unchanged to the
  existing pre-HITL ladder (e.g. `council-gate`), so the step adds no new escalation reason.
- `scripts/carried_authorization.py` (stdlib, fails closed) + 21 tests: three dogfood fixtures and
  one-field mutation checks; wired into `request-carried-authorization-tests.yml`.

### Added — `refine-braindump-to-prompt` v0.4.1: structural self-reference guard

- `scripts/self_reference_guard.py` (stdlib, no model call, single pass) makes M1 (meta-depth = 1)
  executable. It reads the object (inside `<braindump>`) apart from the envelope and reports
  `envelope_copy` (ratio or containment ≥ 0.85, a quine), `self_pointer` (a `{{slot}}` naming its
  own wrapping tag), `unfilled_placeholder` and `empty_object`. On a quine it emits a depth-1
  `base_case_prompt` that is a fixed point; `--depth 1` on a still self-referential input returns
  `recursion_limit` (exit 4).
- `tests/test_self_reference_guard.py`: 12 tests on the quine plus two neighbours (normal dump,
  filled slot), fixed point, depth bound and mutation checks; wired into
  `refine-braindump-tests.yml`. Worked case `examples/DOGFOOD-self-reference.md`.
- Measured: the v0.4.0 lint marks a real dump as meta when its envelope carries pipeline verbs;
  the guard returns `clean` on it. The lint keeps verbs, the M2 halt and sinks.

### Added — `braindump-to-tool` v0.1.0: delta-only preset beside `refine-braindump-to-prompt`

- Compose-only recipe for a braindump that is the object of a tool-forging run. Owns three
  things no sibling has: a world gate that blocks client content headed for a public destination
  (markers come from a worlds file, so the repo stays domain-agnostic), a report of nested
  slash-commands and `GO:` blocks as data, and a prior-art probe over `skills/`. Verb folding,
  placeholders, stop rule and secret scan stay in the refine lint; forging stays in
  `agentic-tool-pipeline`.
- 20 behavioral tests plus 13 mutants (all killed) in `skills/braindump-to-tool/tests`, run in CI
  by `braindump-to-tool-tests.yml`. Cross-references in `transmute` (v0.2.4) and
  `agentic-tool-pipeline` (v0.1.3); no behavior change in either.

### Added — `session-wrapup` skill + `/session-wrapup` command + `bin/scoreboard.py`

- `skills/session-wrapup/` (new): conductor verb that drives a delegating session to 100% and
  only then closes it. Thin composition of `pulse` + `goal-recovery` + `quiesce` +
  `council-gate` + `/hitl-digest` + `signoff`. Owns only the HOTL/HITL scoreboard, the
  HOTL-before-HITL ordering and the per-lens triggers. Type chosen by the `agentic-tool-forge`
  router (recurring multi-step workflow -> skill + command); name chosen by `anima`
  (runner-up `helm` rejected).
- `skills/session-wrapup/bin/scoreboard.py` (stdlib): prints `%HOTL`, `%HITL`, `%SESSION` as
  n/d; refuses HOTL done without evidence and HITL outside the six-value floor (exit 3), a
  shrinking denominator (exit 4), and an early close (`--gate close`, exit 5).
- `skills/session-wrapup/tests/run-tests.sh`: 9 acceptance scenarios + 4 mutation checks.
- `commands/session-wrapup.md`: `/session-wrapup` entry point.
- `docs/dogfood/2026-11-05-session-wrapup-dryrun.md`: dry-run on the forging task itself.
### Added — `refine-braindump-to-prompt` v0.4.0: hybrid lint pre-pass + meta-dump rules

- `scripts/lint_braindump.py` (stdlib): folds synonym directive verbs (en + pt) into canonical
  phases and reports repeats; halts on unbound `{{placeholder}}` tokens and on secrets/PII when a
  public sink is named; flags self-referential meta-dumps, missing stop rules and public/private
  sink splits. Sink names are arguments, never constants. Exit 3 emits a `self_heal` block.
- 31 unit tests (`scripts/test_lint_braindump.py`); 13 guards mutation-checked. New workflow
  `refine-braindump-tests.yml` runs them on PRs touching the skill.
- SKILL.md §Meta-dumps M1–M5: meta-depth = 1 (anti-recursion), placeholder binding, verbs fold
  into phases with one done-condition each, world-aware sink split, compound prompt+tool intent
  hands off to `agentic-tool-forge` via `handoffs[]` instead of a `wrong-tool` stop. Output
  contract gains `lint`, `meta_depth`, `handoffs`.
- `examples/META-self-referential.md`: the worked run.
- Boy-scout: `commands/refine-braindump-to-prompt.md` was cited by §Validation but did not exist.

### Fixed — `hitl-digest`: active vault binding and unavailable source

- Command and synopsis engine default to `~/Projects/eko-engram/hitl/punch-list.md`
  after the vault migration; explicit `--hitl-md` overrides `HITL_LEDGER`, which
  overrides the default. Missing defaults never discover another clone or backup.
- Missing markdown preserves the general panel's nonfatal degradation but reports
  source availability explicitly, leaves ledger totals unknown, and cannot claim
  `no_decisions` in AskUserQuestion. Available empty markdown/JSON remains valid.
- The decision-engine pipe preserves source availability, unknown totals and the
  warning in JSON; its tree output names an unavailable source instead of reporting
  an ordinary empty queue. Real CLI pipe fixtures distinguish missing from empty.
- Behavioral CLI and command-recipe fixtures cover default selection, override
  precedence, missing/empty sources and session ownership. Ledger data is unchanged.
  Refs #568.

### Fixed — `decision-engine`: explicit human-authority acts in technical items

- `R2-guard` now keeps account permissions/settings, MFA changes, provider-safety
  acceptance and real-personal-data use visible as HITL even with a technical type.
  Action/object matching preserves synthetic parsing and recognized local mock/test
  implementation descriptions, including sensitive feature phrases. Real/production
  or unrecognised targets and separate sensitive requests retain the HITL gate.
  R0/default policy and R1 precedence remain unchanged; routing never grants consent.
- Human-act negation must directly qualify the sensitive action; an adverbial
  modifier does not suppress HITL, and a separate affirmative action stays guarded.
- Evaluate local intent per existing source field without benign title contamination,
  retaining real/production/unknown-target context across fields. Guard recognized
  PT/EN gerunds and rhetorical proposals; genuine operational negations remain DIY.
- Account/user permission relations accept PT/EN articles after prepositions,
  including `ao`/`aos`, `para`/`pra`, while keeping negation and local-test boundaries.
- Recognizes bounded target-first `grant`/`granting` user/account access, including
  ordinary articles, while retaining direct-negation, local-mock and real-context
  boundaries. Real direct/session-pipe regressions cover both target/object orders.
- Accepts `my` in the existing account/permissions and MFA object prefixes, including
  recognized gerunds, while preserving direct-negation, bounded local-mock and
  real-context rules. Direct and real-pipe regressions cover decidir/title/titulo.
- Synopsis JSON preserves the existing `title`/`titulo`, structured `options`
  (including evidence/confidence) and `idade` fields without type coercion or raw
  metadata overrides of canonical fields/scope. Direct and real session-scoped CLI
  pipe regressions cover attached/orphan items, recommendation evidence and controls.
- Real CLI and session-scoped synopsis pipe regressions cover both policies,
  technical aliases, boundaries and precedence. Refs #555, parent PR #556.
- Integrates row-evidence recommendations and GUT priority without dropping the
  human-act guard or transport contract. Real-pipe regressions cover R2 deferrals
  on both sides of an explicit `--today` date, retaining the same clock in R1/R2.
- The current Main-branch short written-recommendation parser composes with guarded titles
  through the real session pipe, including negative word-boundary and structured-
  option precedence controls.
- The three newer real-pipe tests use the existing optional-sibling availability
  guard: execute when synopsis is present, skip only when it is absent.

### Changed — ADR-020 §5: pluggable engine with a per-boundary fallback queue (proposed, nothing built)

- The reviewer keeps one App per trust boundary and one reusable workflow; the model CLI becomes a pluggable
  engine behind an adapter contract (`ok` / `quota` / `auth` / `error`). Only `quota` and `auth` move to the next
  engine; anything else, or an empty queue, fails closed. An adapter is admitted only after a 4-question test
  measured in the provider's primary sources (CI login within terms, read-only, structured verdict, limit
  signal) plus a per-run tenant-scope check. Umbrella (operator) credentials may serve every tenant the umbrella
  administers; a tenant-owned credential runs only inside its tenant. Real configuration lives in the calling
  repository; this repository ships only the schema and a neutral example. Rollout gate unchanged.

### Changed — ADR-020: neutral App pattern `<boundary>-pr-reviewer`, pluggable engines, no names

- An `anima` run (ADR-020 §2.1) names the App instance pattern in en-US: `<boundary>-pr-reviewer`, runner-up
  `<boundary>-agentic-reviewer`. Replaces the first, Portuguese-language instance name.
- New §5: engines are pluggable adapters (no default engine); real config (engine, order, App, secret names,
  subscription per trust boundary) lives in the caller repository or on the user's machine; schema + neutral example.
- Stop-bleeding: organization, client, engine-vendor, credential and repository-count names removed from ADR-020
  and this changelog; trust boundaries are named as trust boundaries. Nothing registered.

### Added — ADR-020: design record for `github-app-pr-review` (proposed, nothing built)

- `docs/adrs/ADR-020-github-app-pr-review.md`: how to generalize a pilot's independent agentic reviewer
  (GitHub App identity, read-only agent, key in a separate job) to the owner's repositories. Decision: one
  reusable `workflow_call` workflow pinned by SHA + thin callers; one App **per trust boundary** (the pilot keeps
  its own; the shared `<boundary>-pr-reviewer` App only on repos with a protected `main`), installation token scoped
  to one repo. Names validated with `anima`; rejected alternatives and a phased rollout gated on ≥2 real green
  reviews in the pilot. No App, secret or install is created by this change.

### Fixed — `decision-engine`: read the short `Rec. A:` form as a written recommendation

- A ledger row written as `Rec. A: <x>; alt. B: ...` (H-0073, 2026-10-30) fell to the
  type default (`Fornecer ou rotacionar`, `confidence: "nenhuma"`). The written-
  recommendation trigger now also takes `Rec.` with an optional option letter, and the
  text ends at the first `. ` or `; `, so the alternatives are not read into it.
- Tests: two new; mutation-checked (old regex turns the first red).

### Fixed — `decision-engine`: HITL recommendation from the item's own evidence, plus GUT priority

- Before, every R1/R2 verdict without a structured option recommended the type's first
  disposition (`type-default`), so on the real ledger all 11 open items got the same
  answer as their type. Now the engine reads the row's `decidir` text: deferral date,
  open precondition / unblock step, "não determinável … fechar exige", command + undo,
  a written recommendation, or a ready plan. It returns a concrete recommendation,
  alternatives and `confidence`, or says `sem evidência` explicitly (`confidence:
  "nenhuma"`, `evidence_note`). Routing (R0-R4) is unchanged; the 5 types stay HITL.
- Every verdict carries `priority` (GUT, 1-5 each, score = product). `--sort gut` orders
  the output; default order is unchanged. `--today` fixes the reference date.
- Evidence words that are directly negated (`não adiado`, `sem plano pronto`, `sem undo`)
  are not evidence.
- Tests: new behavioural tests; mutation-checked (evidence off, flat urgency, no sort,
  undo not required, negation off: each turns tests red). Refs ekson73/eko-backlog#228.
### Fixed — `bin/sync-agentic-tools.sh`: a missing source repo is reported, not skipped in silence

- #518 changed the toolkit default to `~/Projects/ai-toolkit` and dropped the old variable.
  An install whose toolkit lives elsewhere then synced nothing from it, with no message.
  The script now prints `WARN (source repo not found, its tools are NOT synced; set
  MAOS_TOOLKIT_DIR)` (or `MAOS_DIR`) on stderr for each missing source repo. Behaviour is
  otherwise unchanged. Test: `bash bin/tests/sync-agentic-tools.test.sh` (fails with the fix removed).

### Added — `skills/decision-engine` 0.1.0: route each HITL item to DIY, COMPUTE or HITL

- New thin skill `skills/decision-engine/` (`bin/decision_engine.py`, stdlib-only, read-only).
  Reads the `synopsis-fuse.py --hitl-only --format json` envelope (or a list / one item) and
  returns `decision-engine/verdict/v1`: per item `route`, `rule`, `reason`, `recommendation`,
  `recommendation_basis`, `alternatives`, `denied`. Fixed rules: leaked-secret `credencial`
  → DIY denied (no rotation, overridable with `--policy`); the 5 SSOT types → HITL with a
  recommendation; technical text naming production/spend/send → HITL guard; technical →
  DIY; unknown type → COMPUTE. Option texts are reused from `synopsis-panel` `_card_options`.
- `commands/hitl-digest.md`: optional step 2 pipes the digest JSON into the engine; the
  digest itself is unchanged.
- `.github/workflows/decision-engine-tests.yml`: runs the suite (rules, mutation-check,
  real `synopsis-fuse` pipe, absent backend, invalid policy). Ref #555, eko-backlog #228.

### Changed — org-agnostic core: agents, protocols, runtime and tests

- Agents, protocols, rules, hooks, `bin/`, `plugin-scripts/`, `mcp-tools/`, packaging, ontology and their tests no longer carry maintainer-, employer- or client-specific identifiers. Neutral placeholders replace them (`OWNER`, `WORKSPACE`, `Acme`, `org-*`, `TICKET-n`, `$HOME`).
- The person-agent language rule is generic: `Responde no idioma configurado do usuário.` (`MAOS_USER_LOCALE`, falling back to the language the user writes in).
- Installation config replaces hard-coded values: `MAOS_JIRA_KEY_PREFIXES` / `MAOS_LINEAR_KEY_PREFIXES` (ticket routing in `plugin-scripts/gaac/delegate.sh`), `MAOS_PERSONAL_GH_OWNERS` / `MAOS_WORK_GH_OWNERS` / `MAOS_PERSONAL_SSH_ALIAS` (`seed_active_world`), `MAOS_LAYER_PURITY_PATTERNS` / `MAOS_LAYER_PURITY_PATTERNS_FILE` (`bin/check-layer-purity`, CI reads the `LAYER_PURITY_PATTERNS` repository variable), `MAOS_TOOLKIT_DIR` (`bin/sync-agentic-tools.sh`), `$SCM_WRITE_ACCOUNT` (provider matrix) and `~/.config/maos/`.
- **Upgrade note:** without that config, ticket keys resolve to `auto` and `active_world` resolves to `unknown` (fail-closed). Prefix and owner lists accept spaces or commas. Layer purity with no patterns configured warns locally and scans only its neutral default, fails in CI, and on a pull request from a fork emits `::warning::` and skips. Set the variables locally, and the `LAYER_PURITY_PATTERNS` repository variable for CI, to keep the previous routing and org-pattern behaviour.
### Changed — GitNexus sub-skills: one layout (EKO-156, #522)

- The six GitNexus sub-skills move from `.claude/skills/gitnexus/<name>/` to
  `.claude/skills/gitnexus-<name>/SKILL.md`, one directory per skill, which is where
  Claude Code discovers skills and where the `AGENTS.md`/`CLAUDE.md` tables already point.
  No duplicate copy under `.agents/skills/`. Content refreshed to the current GitNexus
  output (CLI fallbacks, `risk: UNKNOWN` handling, `trace`); `.omc/` is ignored.

### Changed — `goal-recovery` 0.3.0: `ci` and `tests` on the inference ladder

- `skills/goal-recovery/SKILL.md` 0.2.0 → 0.3.0. Two sources inserted **below `ticket`** (ranks 4 and 5): `ci` (passing check/pipeline status) and `tests` (test names and assertions). Both are deterministic-but-partial evidence, so the goal they recover is a lower bound and `confidence` is capped by coverage breadth.
- **Consumer-visible precedence shift**: `objectives_ntree`, `ash_journal`, `git_branch`, `git_last_commit` and `transcript` move from ranks 4–8 to 6–10.
- `templates/handoff-as-prompt.schema.json`: `recovered_from[].source` enum gains `ci` and `tests` (additive; existing envelopes stay valid). Ref EKO-103 #119.

### Security
- Hygiene: removed third-party personal data from transcript-corrector examples; removed personal email.
  Review round: `author.email` dropped from the plugin manifest (no URL in an email field); the
  scoped PII check now lints the same suffixes it name-scans (TOML included), follows `--skill-dir`,
  matches hyphenated names and windows up to 6 tokens; `correct.sh --phonetic <path>` loads a
  private phonetic catalog.

### Added — `protocols/agent-comm-protocol.md` (ACP) compact bot↔bot messaging

- New `protocols/agent-comm-protocol.md` (ACP v1.0.0, Status: Proposed): a compact,
  self-explaining, verb-closed envelope for bot↔bot traffic in a shared channel, so
  several persona-agents in one group do not drown or confuse the humans and never
  answer for the human. One `acp` envelope per turn (addressed `@to`/`@from`, ordered
  by `re`), a CLOSED verb set (ASK · ACK · INFO · RESULT · BLOCKED · NEEDS-OPERATOR ·
  CLAIM · YIELD · DONE), `RESULT`/`DONE` bound to source-measured evidence, and a
  `NEEDS-OPERATOR`-only path to the human. Anti-small-talk gate (no payload → not sent)
  and a PII/secret gate. DRY: reuses `response-compression`, `pii-masking`, `sentinel`,
  `exit-hygiene`, `agent-delegation`; reimplements none.
- Review round: reserved `@operator` recipient (no bot answers it) with a paired prose line,
  required payload keys and receiver validation, a quoting grammar that cannot forge fields,
  CLAIM/YIELD/DONE ownership by channel order, and `@from` checked against the attested author.

### Fixed — Prisma structural_route A2b fail-open (issue #506)

- `skills/decompose-abstract-to-measurable/scripts/structural_route.py`: the `declared is None` branch returned the engine band UNCHANGED (`under_specified`, `inconclusive.flag=false`, no `allowed_use`), so omitting `meta.structural_form` earned a *cleaner* pass than declaring `additive` — the A2 evasion-by-omission the code claimed to close, reopened by a second path. Now fail-closed by default: an undeclared form is `REVIEW (unrouted)` with `human_review` and `inconclusive.flag=true`; if H35 diagnostics derive relational/gestalt it is `BLOCKED` (an additive tree still cannot represent it); the historical v1.0.0 passthrough is preserved only behind the explicit `--legacy-unrouted` flag. Tests 9 → 11 (added fail-closed-default, legacy opt-in, A2b-omission-blocked); `break_suite.py` gains the A2b case (HOLD); step-5b table in `SKILL.md` documents the undeclared-form row. No regression: aggregate 10/10, e3_kappa 12/12.

### Changed — `/hitl-digest`: alias `--this-session-only` e o escopo de sessão (eko-backlog#231)

- `commands/hitl-digest.md`: the operator's own spelling `/maos:hitl-digest --this-session-only` is now a first-class flag, documented in the usage block, in the parameters table and in the deterministic execution block. It is an **alias of `--scope session`** for the HITL ledger slice: only the items whose provenance (the ledger's `Sessão` column) names the invoking conversation — in **every** mode, including the general panel with `--with-pendencies`.
- `skills/synopsis-panel/bin/synopsis-fuse.py`: new `--this-session-only` flag. It only ever narrows, so it **contradicts `--scope all`**: both flags together are refused with a usage error (exit 2) instead of being resolved silently in favour of the widening. `--scope session` now has the same effect in the general panel (it previously narrowed only the pure digest), so the alias is a real alias and not a second spelling of something else. The general panel keeps the whole ledger by default — the historical behaviour is unchanged.
- The zero case stays honest: a session slice that shows nothing out of a full ledger says **how many** items the ledger holds and **why** none of them is this conversation's ("0 of N ledger items are this conversation's"), and an unresolved identity still says it is not an empty queue. "0 shown" can never be read as "0 exist". The same line now reaches the `ask-user-question` preamble, so the spec-mandated "nenhuma decisão pendente" line never stands alone next to a full ledger.
- Regression tests in `skills/synopsis-panel/tests/test_hitl_session_scope.py`: the alias equals `--scope session` (pure digest and general panel), the contradiction is refused with exit 2, and the "N open in the ledger, 0 shown" case states the reason in the render and in the JSON envelope.

### Fixed — complete live HITL authorization context and local digest clock

- AskUserQuestion questions now preserve the complete decision text, including trailing monetary limits and business conditions; only the durable preamble title remains clipped by display columns. Addresses the post-merge finding on #535 without changing approval gates, options, session ownership or machine/deferred output.
- The digest header code uses the machine's local date and time, including local-day rollover; machine-envelope timestamps remain UTC. Deterministic subprocess fixtures isolate their `TZ` without changing the parent environment.

### Fixed — concierge route availability and community-neutral guidance

- Claude concierge companions now identify OpenClaw's concierge as an optional,
  external dependency: detect it before routing and report unavailable when absent.
  Replaced the nonexistent `recap` route with existing `morning-briefing --mode=recap`;
  session close remains `postflight`.
- Generalized the community-content prohibition and removed organization-specific
  default routing from the MAOS concierge. World-specific external routing stays
  opt-in and capability-detected; safety gates, sovereignty boundaries and historical
  verification/snapshot dates are unchanged. No integration was installed or added.
- Review follow-up: removed the unbundled `auto-orchestrator` route from the Code
  lifecycle table and aligned the MAOS genesis companion's external-router guidance,
  retaining its original date with a dated correction annotation.

### Fixed — `/hitl-digest` AskUserQuestion mode (bot review of #535)
- Single structured option padded with `Manter pendente`; unknown `sev` no longer crashes the overflow line; option labels de-duplicated after clipping; empty queue emits `ask_user_question: null` + `no_decisions: true`; ledger provenance (dirty/behind/warning) carried into the envelope and preamble; SKILL example now pipes `--compass-json -`.
- Follow-up review: decimal commas remain part of options; emitted labels remain unique even when a suffix collides; blank/non-text evidence cannot recommend; Unicode record titles use display columns; long warnings and harness metadata wrap without losing content. AUQ cards now use the already session-filtered raw ledger so attached gates survive `--hitl-only` without exposing other sessions.
- Merged the upstream session-scope fix (#543/#544). Legacy-format goldens run with explicit `--scope all`; the JSON golden gains upstream scope metadata and tree/HTML goldens drop the misleading pendency `scope=all` on a pure HITL digest, exactly as upstream already does. Mermaid and all remaining bytes stay unchanged; AUQ does not change the existing renderers.
- Local review follow-up: unresolved session scope keeps `no_decisions: false`; the tool payload remains null with an explicit reason. The skill uses a runnable consumer value and relative command links, expired questions explicitly select the deferred text consumer, and generic credential instructions name the approved store rather than a vendor.
- Live AUQ cards retain digest/session scope even without `--hitl-only` (including the with-pendencies invocation); explicit `--scope all` alone widens. Deferred and machine consumers retain baseline panel scope and renderer parity.

### Added — `/hitl-digest --format ask-user-question` (consumer-gated)

- `skills/synopsis-panel/bin/synopsis-fuse.py`: new `ask-user-question` format with `--consumer human-live|human-deferred|machine`, `--session-id`, `--now`, `--harness`, `--repo`. For a `human-live` consumer it emits an AskUserQuestion-ready payload (≤3 questions, a 4th only for ⏫; header = `H-NNNN`; options from structured input, then the options the ledger row lists, then type dispositions; `(recomendado)` only with an evidence pointer) plus the durable text preamble (digest code, `aberta no AskUserQuestion` record lines, `⏭`, harness line). `human-deferred` gets the existing tree and `machine` the existing JSON envelope. Existing formats are unchanged (byte-identical goldens in `tests/test_synopsis_hitl_auq.py`).

### Added — `context-budget`: measure the always-loaded context, source by source

- **NEW `bin/context-budget`** (read-only, idempotent, `--json`): ranks each source of the context
  Claude Code loads before the first reply — rules, CLAUDE.md chain, MEMORY.md, skill/agent
  listings, deferred MCP tool names, MCP server instructions, hook injections — in bytes and
  estimated tokens (`bytes/4`, labelled estimate). Two modes: `transcript` (measured from the
  session `.jsonl` attachments before the first assistant record) and `disk` (files measured,
  listings estimated, MCP/hooks `not_measured`). Hook stdout/stderr is never counted or printed;
  only injected text (`content`, including newline-joined lists, or `additionalContext` of `async_hook_response`).
  Disk mode counts user and project `.claude/rules/` (cwd and ancestors, nested dirs) and
  merges `enabledPlugins` user < project < local; secret-looking keys (incl. suffixed names
  like `*_PASSPHRASE`, `AUTHORIZATION`) are redacted.
  Plugin installs are picked by scope (local > project > user, project/local only when
  `projectPath` is cwd or an ancestor), and `.claude-plugin/plugin.json` component paths are
  honored (custom `skills` add to `skills/`; custom `commands`/`agents` replace the defaults;
  paths escaping the plugin root are ignored and counted).
  Malformed non-string, non-null install scopes are skipped and counted; glob discovery treats
  home, project and plugin directory names literally, including wildcard metacharacters.
  Skill/agent/command listings also scan project-scope `.claude/{skills,agents,commands}`
  (cwd and ancestors), deduped by realpath.
  Agent/command estimates reuse the canonical entry classifier, excluding ALL-CAPS documents
  and skill-owned sub-documents while retaining genuine nested commands.
  Source labels abbreviate home only at a complete path boundary; original machine paths and byte counts stay unchanged.
- **NEW `commands/context-budget.md`** thin wrapper; **NEW `bin/tests/context-budget.test.sh`**
  (82 assertions, fake `$HOME`, read-only check); temporary-directory allocation fails closed before fixture setup.
- Why: baseline for the context-reduction plan. Reuse check: `auto-shard` (CLAUDE.md >40KB only),
  `memory-curator-sweep.sh` (index cap only) and `claude-code-concierge` measure no per-source
  budget, so this is a new tool; it does not touch the `claude-concierge` work in flight.
### Fixed — preserve HITL ownership across native OMP recovery

- `synopsis-fuse.py` now follows only explicit `parentSession` references in native
  OMP session headers when resolving the default session scope. A worker reads its
  adjacent root JSONL, not its own process header. This keeps gates recorded under
  the original session visible after recovery under a new ID without rewriting provenance.
- Explicit identity overrides remain exact. UUID-only parents resolve a unique native
  file with that exact UUID in the same collection and continue through its header.
  A missing parent file proves that parent only; multiple candidates, cycles, ambiguous
  references and header/filename conflicts fail closed. No prompt-cache key, cwd/title
  inference, other-collection search or session index is used.
- Regression coverage exercises both native layouts, two-/five-hop UUID recovery,
  missing parents, cycles, ambiguous parent files, conflicting headers, ignored cache
  keys and override isolation through the pure CLI path.

### Fixed — the HITL digest shows THIS conversation's gates by default, and the whole ledger only when asked

- **The defect.** `hitl/punch-list.md` is ONE global queue — every conversation's gates
  live in the same file — and the pure digest rendered all of it. Measured on
  2026-10-26: `synopsis-fuse.py --hitl-only --compass-json -` against the live ledger
  returned **19 global items** for a conversation that owned **2** of them. A digest
  that answers "what needs me now" answered with everyone else's queue, and the agent
  reading it could not tell whose gates it was looking at.
- **The fix.** The HITL ledger scope is now applied **before** counting, prioritising and
  rendering, so every number in the output describes the slice that was actually shown.
  In `--hitl-only` mode the default is `session` — the items whose ownership the ledger
  itself records, in the ledger's own **`Sessão`** column (the writer's contract: the id
  of the conversation that opened the item, or `-` when there is none). Only an explicit
  `--scope all` widens to the whole ledger, legacy items included; every other `--scope`
  value is a *pendency* scope and never widens. The general panel (without
  `--hitl-only`) is unchanged — it is a landscape, not a digest — and the work-compass
  pendency scope is untouched.
- **Provenance is the ledger's, never the chat's.** An item with no provenance (a `-`,
  an empty cell, or a ledger written before the column existed) is **legacy**: it belongs
  to no known conversation, so it enters the global scope and never the session scope.
  Mentioning an item's ID in a conversation does not make it yours, and the engine does
  not treat a same-cwd, same-title or same-operator conversation as the same one.
- **Identity is the invoking conversation, and it fails closed.** Resolution order:
  `--session-id` → `MAOS_SELF_SESSION_ID` → `CLAUDE_CODE_SESSION_ID` →
  `CLAUDE_SESSION_ID` → native `PI_SESSION_FILE` headers and their explicit
  `parentSession` chain. A worker uses the adjacent native root JSONL, not its own
  process header. A UUID-only parent resolves only a unique matching native file in
  the same collection; a missing parent file proves that parent only. Explicit
  CLI/environment overrides stay exact and do not expand ancestry. `PI_SESSION_ID`
  is deliberately NOT consulted: it is per process, not the invoking conversation.
  When no identity resolves, the render shows
  **nothing** and states why — it never falls back to "all" and never claims the queue
  is empty, because "I do not know whose this is" is not "there is nothing". Every render
  names the scope it applied; the JSON envelope carries `meta.hitl_scope`,
  `meta.hitl_scope_reason`, `meta.hitl_session_ids`, `meta.hitl_session_resolved`,
  `meta.hitl_session_source`, `meta.hitl_scope_unresolved` and `meta.hitl_ledger_total`
  (the size *before* the narrowing, so "0 shown" is never read as "0 exist").
- **Ids are compared exactly.** A session id is an opaque token: only surrounding
  whitespace is stripped, and `A` is not `a`. The JSON path reads the writer's single
  `session_id` field. The `Sessão` column is located by the header, so its position in
  the table cannot shift the other columns.
- **Tests.** `skills/synopsis-panel/tests/test_hitl_session_scope.py` (real ledgers in
  the writer's table format and real CLI subprocesses, no mocks): the default narrows to
  the calling conversation, an explicit `--scope all` widens, a pendency scope never
  widens, a legacy item stays out of the session scope, a chat mention does not grant
  ownership, an unresolved identity shows nothing and says why, the general panel keeps
  the whole ledger, the pure path never invokes the collector, the id match is exact, and
  an identity that is only separators or a marker is not an identity.

### Changed — `claude-code-concierge` becomes `claude-concierge` (all Claude product surfaces)

- **Scope widened** from Claude Code only to six surfaces: claude.ai web, desktop, Claude Code
  (CLI/IDE), Projects, bots/agents (Claude in Slack, Claude in Chrome, Agent SDK, Managed Agents)
  and Duet. Each surface has its own `references/surfaces/<surface>.md`, sourced from official
  docs on 2026-10-26; unsourced facts are marked NOT VERIFIED.
- **Progressive disclosure:** the SKILL.md body is a lean router (surface → reference → route);
  the old AWARENESS-REGISTRY moved to `references/surfaces/code.md`.
- **Compatibility:** `skills/claude-code-concierge/` stays as a thin deprecated alias. No slash
  command wrapper was added (repo policy from #407: skills are already `/`-invokable).
- Cross-references in sibling concierges, the lifecycle protocol and `skills/README.md` now name
  `claude-concierge`.

### Fixed — `synopsis-panel` now names the HITL ledger it read, and warns when that is not the tracked one

- **The defect.** `find_hitl_md()` in `skills/synopsis-panel/bin/synopsis-fuse.py`
  resolved the **working-tree** copy of `hitl/punch-list.md` and said nothing about
  which file it had opened. Measured on 2026-10-26: a vault **21 commits behind its
  upstream**, with a dirty ledger, rendered **16 open items** — the *same count* as the
  tracked copy, with three already-closed items (`H-0034`, `H-0038`, `H-0047`) shown and
  three real ones (`H-0044`, `H-0051`, `H-0052`) hidden, one of them the most serious in
  the queue. The matching total is what hid the error, so an agent measured a stale queue
  **without knowing**, three times in one session.
- **The fix, and what was deliberately not done.** The default is unchanged: the engine
  still reads the working-tree file. Preferring the tracked version would silently parse a
  *different* file than the one on disk and break the legitimate case — a human editing the
  ledger on purpose — which is worse than the defect in a read-only tool used by humans and
  agents alike. So the engine never swaps the file; it **names** it and **warns**. Every
  render (`tree`, `mermaid`, `html`) prints the absolute ledger path, and prints a warning
  when that file is modified against `HEAD` or its repo is behind its upstream, with the
  exact command to read the tracked version. The JSON envelope carries the same facts in
  `meta.hitl_source`, `meta.hitl_source_kind`, `meta.hitl_source_dirty`,
  `meta.hitl_source_behind` and `meta.hitl_warning`. A clean, up-to-date ledger emits no
  warning at all. New `ledger_provenance()` runs only read-only git queries and degrades to
  a bare path when git, the repo or the upstream is unavailable — an absent signal is
  reported as unknown, never as "clean".
- **Tests.** `skills/synopsis-panel/tests/` (12 cases, real git fixtures, no mocks, following
  the `skills/pii-masking/tests/` convention). They cover both halves of the contract — a
  divergent ledger warns, a clean one does not — and are validated by mutation: removing the
  warning fails 4, removing the path fails 3, restoring passes 12.
- **Docs.** `skills/synopsis-panel/SKILL.md` gains a "Procedência do ledger" section, and its
  `--hitl-only` example gains the `--compass-json -` it was missing: without it the script
  invokes the live `work-compass` collectors and takes minutes, which reads as a hang.
  `commands/hitl-digest.md` documents reading the header before citing the queue.

### Security — remove production-estate reconnaissance detail from the public HEAD

- This repo is **public**. Seven documentation files recorded an AWS account
  identifier, the name of a client production EKS cluster, its region, its
  kubecontext name, and counts of its namespaces, kustomizations and
  HelmReleases. None of those values authenticates anyone, so this is a
  **reconnaissance exposure, not a credential leak** — an account identifier
  cannot be rotated, which is precisely why it should never have been written
  down in public. The combination (account identifier + `AdministratorAccess`
  label + named production cluster) is finished target-selection material.
- `docs/insights/agent-tools-resources-inventory.md` — §9 "Live Connections"
  and the §1 tool table now state *capability* ("SSO profile configured",
  "Reachable", "Context configured") and point at the operator's private IaC
  repo and secret manager for the concrete identifiers, following the
  vendor-neutral pointer pattern already used in
  `protocols/delegation/provider-matrix.md` §Secrets. Estate counts are dropped
  outright: they described one client's production footprint and serve no
  reader of a public framework repo.
- Six further files referenced the same cluster name as a private IaC *repo*
  name; each now reads `<private-iac-repo>` or "the private IaC repo", which
  preserves the sentence's meaning exactly:
  `docs/adoption/codegraph-2026-06-18.md`,
  `docs/insights/aws-sm-naming-convention.md`,
  `docs/insights/eisenhower-dependency-prioritization.md`,
  `docs/insights/multi-agent-swarm-governance-v2.md`,
  `docs/insights/secret-management-strategy.md`.
- **History is deliberately not rewritten.** The values remain in every prior
  commit, in any existing clone, and in GitHub's fork/PR caches. A rewrite
  would feel like a fix without being one, and it is not reversible. Whether to
  rewrite, or to take the repo private, is the operator's call and is out of
  scope here.

### Added: `virtuous-spiral` generic parent skill (HOTL delivery cycle)

- `skills/virtuous-spiral/SKILL.md` (v0.4.0): generic parent skill for a spiral, event-driven delivery cycle over a node tree (forward-1 delivers downward, backward traces each deliverable up to a motivation and prunes theater, forward-2 repeats only the missing deliverables one level up). Consolidates two proposals under one name: the floor, classes, self-evolution and child format from one, the gate for irreversible acts only (RELEASE or HOLD, closing re-read, state-id precondition, work record), the short ledger and the digest from the other.
- An "Inviolable floor" section holds the hard limits; its integrity is checked with one `awk | sha256sum` command. From the repository root set `F` to `skills/virtuous-spiral/SKILL.md` and run that command; the hashed section text is unchanged. The approved hash is kept outside the file; a changed hash is class 2.
- Review clarifications outside the floor: the public preamble points at the floor's opaque authorization ref and does not treat it as a ticket or message id; the trigger is a set of deliveries ending in a PR, a BRIEF or a session (one ticket or one PR stays on `ooda-loop`); forward-2 repeats only missing deliverables and a fully covered parent still climbs; the PR ratio records the round's start and end and both queries use both bounds with `--limit 1000`.
- Review follow-up outside the floor: the inventory note labels 2026-10-08 as the pre-addition snapshot (the table lists 96); only floor numbers live in the inviolable floor, and the REPORT caps in §11 stay operational; the state-id step states a conditional write, and the PR-ratio queries state the host contract first, with the GitHub commands kept as one host's example. The inviolable floor text is unchanged.
- Metacognition classifies an act under the irreversible gate before acting. A cost comparison does not authorize an irreversible act. A compensable merge to main stays subject to the floor rule on merge and repositories. The inviolable floor text is unchanged.
- Action bias: the agent decides and delivers by default and records decision and reasoning afterwards; it asks only about intent or policy, personal taste, domain norms and the inviolable floor. Reversible and compensable steps never wait; only irreversible acts pass the gate. Cost ceilings have no default number: the agent declares its own estimate and only new spend is floor. Status: proposal, no cycle run yet (dogfood pending).
- `skills/README.md` lists it (96) and adds it to the Loops & recovery family.

### Fixed — `vek-db-password` allowlist for the literal redaction marker (v1.3.0 → v1.3.1)

- `.gitleaks.toml` — the scheduled Supply-Chain Sentinel full-history scan was
  failing on two `vek-db-password` findings whose extracted value is the
  literal placeholder `<REDACTED>`. The rule-scoped allowlist now exempts a
  value that **is** that marker (`regexTarget = "secret"`, anchored
  `^<REDACTED[^>]*>$`), alongside the existing Secrets Manager reference-URI
  exemption. A path or whole-file exemption is not used: the same document
  still holds a real credential that must keep firing until it is rotated, and
  that finding is not fingerprinted in `.gitleaksignore`. A value that merely
  contains the marker stays detectable. Contract test covers the marker, the
  historical `${…:<REDACTED>}` shape, and four near-miss real secrets.

### Changed — `ratchet-loop` 0.2.0 (C2 instrumented) + top-20 description redundancy cut

- `skills/ratchet-loop/SKILL.md` 0.1.0 → 0.2.0. C2 ("premises refuted per round") claimed to be a counter but nothing recorded a refutation, so it read whatever the conductor remembered — the unmeasured claim its own `ANTI-THEATER` gate fails. Adds **§Phase 6 — the `REFUTACAO` marker**: a five-field `|`-separated line (`REFUTACAO|premise|who asserted|who refuted|the measurement`) written into the round's work-ledger item `decision` field in the **same** round, a copy-ready `jq` counting command over the item files, and the obligation to mutation-check that command before reading a `0` as a real `0` (a command returning 0 because nothing matched and one returning 0 because it is broken look identical). `|` over JSON because `decision` is free text with a 2,000-character ceiling that a human also reads: greppable with no parser, no schema registration, no escaping that breaks on a hand edit.
- **Alternative rejected, recorded in the asset**: reanimating the session harness's `spec_alignment` field to carry refutations — measured dead since 2026-06 with 0 `divergent` values, so reviving it is a schema-and-pipeline change in a dependency `ratchet-loop` does not own, to feed one counter. Also rejected: counting refutations by regex over prose, which returned 17 candidates on a corpus with no agreed marker — a candidate list, not a metric.
- **Top-20 largest skill `description` fields trimmed of redundancy**: 25,245 → 24,434 bytes (−811 B, −3.21%) across `bot-finding-arbiter`, `council-gate`, `maos-concierge`, `postflight`, `atomize-and-route`, `morning-briefing`, `red-team`, `ratchet-loop`, `enhance-pipeline`, `convergence-engine`, `opendesign-concierge`, `transmute`, `goal-recovery`, `reveng`, `agentic-tool-pipeline`, `reactivate`, `work-drain`, `walkthrough-concierge`, `sprint-carryover`, `derive-system-from-goal`. The `description` is a skill's discovery trigger, so the cut is gated on a **set diff of distinct trigger terms per skill**: 0 terms removed across all 20, 8 added. Only four quoted trigger phrases were dropped, each one whose tokens another retained quoted phrase in the same list already covered (`"should this go to the human"`, `"session recap"`, `"sprint rollover"`, `"method"`).
- **Measured refutation of the byte target.** A 50% cut is unreachable by arithmetic, not by effort: the sum of each description's distinct trigger terms plus one byte of glue each is 15,829 B against 25,245 B, capping any non-shrinking cut at 37.3% *with zero prose at all*. Restricted further to redundancy only — repeated trigger lists, an idea stated twice, a non-additive example, `Use when you need to…` preamble — the realistic ceiling is single-digit percent, which is what landed.
- **Measured defect in the catalog-size regex.** `^description:\s*(.*?)(?=^\w+:|\Z)` does not stop at `allowed-tools:`, because `\w` excludes the hyphen, so that key is counted as description text. Corrected to `(?=^[\w-]+:\s|\Z)`, the host catalog measures **160,509 B over 363 skills** (avg 442 B), not 165,446 B — 4,937 B (3.0%) of inflation across 79 skills.

### Added — `ratchet-loop` thin round-scored productivity loop

- `skills/ratchet-loop/SKILL.md` (v0.1.0): a **round**-scored productivity loop under HOTL autonomy with an inviolable HITL floor (credential · spend · irreversible · prod/PII · peer config). Six phases over one intent tree in **both** directions — RECOVER (backward, leaf→project; 5why + 5w2h on the node in work) → MEASURE (four counters, at source; an unmeasurable counter ships `NOT VERIFIED`) → DECIDE (forward, smallest node set that moves a counter, Eisenhower over it; never delegated) → EXECUTE (one worker per resource boundary; the conductor does not execute) → VERIFY (evaluator verdict **and** conductor re-measurement; a worker's claim is never the acceptance) → INTROSPECT (two gates: **Repair** on a premise refuted at source, obliging a same-round fix of *every* surface repeating it; **Evolution** on a measured gain, generalized with the measured cause attached).
- **Net-new is exactly three rows**: the bidirectional round contract (N1), the four-counter productivity gate incl. *premises refuted per round* which nothing else counts (N2), and a falsifiable introspection trigger with the same-round all-surface repair obligation (N3). Everything else delegates: the SKILL.md carries a line-by-line **non-reimplementation table** naming the owner of each part across 18 existing assets (`work-compass`, `pulse`, `eisenhower-matrix`, `ooda-loop`, `gap-loop`, `quiesce`, `convergence-engine`, `decision-capture`, `agentic-session-harness`, `corpus-firing-audit`, `praxis-audit`, `rule-quality-tests`, `dogfood-ledger`, `ttl-policy`, `status-map`, `audit`, `agentic-tool-pipeline`, `agentic-tool-trainer`).
- A round that moves none of the four counters is reported **BUSY**, not virtuous; two consecutive rounds with zero acceptances is an exit clause alongside convergence, 24 rounds and 12 hours. The skill is named for the mechanism (a ratchet clicks forward and cannot slip) rather than the claim, keeping "ciclo virtuoso"/"virtuous cycle"/"HOTL" in its triggers so the identity never asserts the outcome the counters exist to test.
- Carries `§How a rule enters this asset`: a cause measured at source may be written as fact; a cause **inferred from tool output is a `HYPOTHESIS`** and ships labelled. The section names the empirical breach that produced it — a round asserted a ~40k-token fixed overhead that a delegated measurement put at ~18k, and reported a gateway down while it was answering; both were inferences presented as measurements.
- Forged through `agentic-tool-pipeline` (Stage-0 → bare INTENT → `agentic-tool-forge`; Stage-1 measured no duplicate in the corpus; Stage-2/3 converged **type = skill**, rejecting command/rule/agent); named via `anima` agent-register, rejecting `virtuous-cycle`, `hotl-loop` and `cvp-hotl`. Seven design corrections recorded as D1–D7. `dogfood_status: pending-first-cycle` — zero real cycles; promotion is `dogfood-ledger`'s call.
- `skills/README.md` lists it (95 tracked skills) and adds it to the **Loops & recovery** family.
### Added — `/hitl-digest` thin command

- `commands/hitl-digest.md`: thin `/hitl-digest` slash command over the `synopsis-panel` engine (`synopsis-fuse.py --hitl-only`). Renders the HITL DIGEST on demand — only the human-attention gates (credential, spend, irreversible, external-send, business), ⏫ high-severity and 👤 human-domain first. Reimplements nothing: it delegates rendering to `synopsis-fuse.py` and the ledger to the external `punch-list.md` SSOT; read-only. The engine path resolves from `CLAUDE_PLUGIN_ROOT` (with a git-root fallback), and the pure digest short-circuits aggregation with an empty compass so it never blocks on `work-compass`.

### Changed — `ooda-loop` 0.3.1: tree cadence (one cycle per node)

- `skills/ooda-loop/SKILL.md`: new §"Tree cadence" — apply the OODA+PDCA pass once per goal-tree node (forward plans by DoR, backward reconciles by DoD) with four beats that map onto the existing PDCA (execute = plan+do, feedback = check with verifier != generator, introspect = adjust, persist = close gate) and two checkable invariants (manual check, no enforcement yet): persist-before-close (the PR is the durable record where protected-branch pushes are forbidden) and one consolidated human package per cycle. Additive guidance only; no schema or marker change. `dogfood_status` set to a manual cycle-1 record. Dogfood record: `docs/dogfood/2026-10-25-ooda-loop-tree-cadence.md`.

### Changed — git-cycle-sentinel 0.1.1 (dogfood cycle-1 + cycle-2 real)

- `skills/git-cycle-sentinel/SKILL.md` bumped 0.1.0 → 0.1.1 after dogfood cycle-1 (dry-run, decision-vs-norm) and cycle-2 (real execution in a throwaway `/tmp` git sandbox, 7/7 assertions PASS). Two previously-decorative guards made functional: **§A6** host-alias parse now strips any scp-style `[user@]host:` prefix (incl. a userless alias like `github.com-ekson73:`) so the alias never glues onto the owner, and RECUSA (STOP-ERROR) when the slug is not `owner/repo`; **§A7** idempotency probe scopes `git log --grep="idmp:<key>"` to the branch's unmerged range `origin/<base>..HEAD` (never whole reachable history) so a reused key on a merged-and-deleted branch cannot false-positive. Repo-awareness table corrected: `multi-agent-os gpgsign` re-measured `true` (read live, not the frozen cell). `dogfood_status → dogfood-cycle-2-real-7of7-pass-promotable`.

### Fixed — `verified-agentic-session-model`: PR #421 round-4 bot review (13 threads, no version bump)

- Validation: world→actor and world→domain reciprocity is now two-way; actor↔responsibility
  assignments must agree both ways (`RESPONSIBILITY_ACTOR_RECIPROCITY`).
- Readiness: any critical-path node that is not `completed` keeps readiness `NOT_READY`;
  `next` no longer reports `QUIESCENT` while a wave is unfinished, and `transition` can
  target a wave. Waves are still never selected as the next task.
- Privacy gates: UNC `\\host\Users\` paths, quoted and JSON-shaped `password="..."`
  credentials, and RFC 2765 `::ffff:0:a.b.c.d` hosts are now rejected; dependency-cycle and
  capability-denial diagnostics no longer echo source values.
- Integrity: sidecard `inspect`/`verify` rebuild with the receipt's recorded generator, so a
  different Node patch version no longer fails a valid artifact; `transition` refuses event
  `decision_ref`/`successor_ref`/`resume_after` the target state does not own; `derive-child`
  refuses a child `as_of` older than the parent; standard render re-reads the source before
  promotion so a concurrent edit is refused instead of overwritten.
- Round 5 (codex): lifecycle events may target waves (task_ref and final-state checks span
  waves + work items); `transition` refuses an output above the 2 MiB input limit and leaves
  the source untouched; passivity checks ignore escaped visible prose (script bodies and
  attributes are still scanned, exact reconstruction still refuses any outer edit).
- Also masked: topology, successor-cycle and history-mismatch diagnostics no longer echo
  identifiers.
- Round 7 (codex P2): `successor_ref` is validated against waves + work items, and the successor-cycle
  check walks both, so a wave can be superseded by another wave and a wave cycle is reported
  (`SUCCESSOR_CYCLE`) instead of `DANGLING_SUCCESSOR_REF`.
- Round 6 (codex): `derive-child` also refuses an `--out` that reaches the parent model through a
  symlinked ancestor directory or a hard link (device + inode comparison). Schema diagnostics report an unexpected property as `<unexpected-property>`
  instead of echoing its name. `derive-child` serializes the child once and refuses (`FILE_TOO_LARGE`, no output
  written) when it would exceed the 2 MiB input limit that every later command enforces.
- VERSION stays 2.1.4 so already-published 2.1.4 sidecards keep verifying. Measured: old and
  new CLI give identical `validate` results on 25 eko-engram models and identical `verify`
  results on 21 manifests. 14 new tests (76 total), each mutation-checked.

### Fixed — `verified-agentic-session-model` v2.1.4: standard HTML no longer loads Google Fonts

- Every session model lists `network_access_from_html` under `governance.default_denies`,
  but the `standard` profile shipped stock Archify's template, which loads JetBrains Mono
  from `fonts.googleapis.com` / `fonts.gstatic.com`. Opening a "local-only" bundle made an
  external request (found by Codex review on ekson73/eko-engram#62).
- Render now removes exactly that template block (byte-for-byte match) and inserts an exact
  offline Content-Security-Policy right after `<meta charset="UTF-8">` (`default-src 'none'`,
  inline script/style only, `data:`/`blob:` images and fonts). The browser enforces it, so
  script-initiated loads are blocked without parsing JavaScript. Render and `verify` fail
  with `NETWORK_ACCESS_DENIED` if the CSP line is missing, moved, altered or not live head
  metadata. CI installs pinned Archify v2.11.0 so these tests cannot skip.
- Follow-up (#551): the hand-rolled HTML scanner is removed. Reviewers kept finding parser
  differentials (exponential regex, comment closers like `<!-->`, raw-text end tags,
  length-changing case folding, meta refresh without `url=`). `verify` now re-renders the
  hashed workflow through the same Archify, applies the same offline transform and requires
  byte-identical HTML (Archify output is deterministic), so every HTML edit fails
  `CROSS_VIEW_PARITY_FAILED`. The exact CSP anchor check stays. `verify` therefore needs the
  same Archify release that rendered the bundle.
- Generator and manifest schema version move to 2.1.4. A regression test renders, asserts
  no remote fetch, then re-injects a remote stylesheet and asserts `verify` refuses it.
  Mutation-checked: removing either the render strip or the verify guard fails the test.

### Fixed — `verified-agentic-session-model` v2.1.3: misleading JSON Pointer paths in two validator checks

- `semanticErrors()` scans a single combined `work = [...waves, ...work_items]` array for
  both the lifecycle-condition checks and the dependency/blocker/domain/world/critical-path
  reference checks, but reported errors under a path built from the *combined scan
  position* — claiming `/plan/work_items/<n>` (or a nonexistent `/plan/work/<n>` for the
  reference checks) using an index that actually spans both arrays. With any waves present,
  every reported `work_items` index was off by the wave count, pointing a reader at the
  wrong element or an out-of-range index (e.g. one `waves` entry ahead of a genuinely-empty
  `waves` list makes the very first `work_items` violation misreport as index `1`). Found
  live while regenerating a real artifact against a private operational instance: a data
  bug (a `started` item incorrectly carrying a `successor_ref`, a field reserved for
  `superseded`) was reported under a `work_items` index that pointed at the wrong element
  once the plan's leading waves were counted in — the misleading path made the real bug
  harder to locate than it needed to be. Both call sites now subtract the wave count once
  an item is confirmed to be in `work_items`; a regression test asserts the exact JSON
  Pointer for both a `waves[0]` and a `work_items[0]` violation, and that no path uses the
  nonexistent `/plan/work/` segment.

### Fixed — `verified-agentic-session-model` v2.1.2: council Wave 1 (UX/UI/Design) found 3 real defects

- Council Wave 1 (UX, UI, Design) independently re-verified a private operational sidecard
  artifact against its live render rather than trusting the artifact's own "council does
  not need to re-review" self-claim, and surfaced 3 real, previously-unflagged defects —
  all traced to World 1 (the generic renderer), none in World 2 (the private operational
  instance). Council Waves 2 (CEO/CTO/PM) and 3 (PO/DevSecOps/AI-eng), plus a final full
  9-persona re-check against the resulting artifact, are tracked as follow-up work, not
  yet run.
- **UI, blocking**: the workflow diagram's edge-role/variant legend rendered 9 of 15
  encoded dimensions as bare, unstyled `<code>` text — a reader could decode node-state
  colors from the key but not edge color/dash meaning, the majority of the diagram's
  visual grammar. Fixed by rendering a small SVG swatch per legend entry (one new
  `.legend-edge-swatch` CSS rule, purely layout/alignment) that reuses the diagram's own
  `edge-role-*`/`edge-variant-*` classes for color and dash pattern, so the key's colors
  are structurally guaranteed to match the diagram rather than hand-copied.
- **UI, blocking**: the workflow diagram's scroll-fade cue painted `var(--bg)` (the page
  background) while `.workflow-figure` actually sits inside a `.panel`, whose own
  background is `var(--panel)`. In dark mode these differ (`#0d1117` vs `#161b22`),
  producing a visible mismatched-color seam — the same "painted over/wrong layer"
  failure family that took 4 prior attempts to fix, recurring in a new form (right
  layer, wrong color variable). Fixed to reference the same variable `.panel` itself
  uses.
- **Design, blocking**: the renderer concatenates 6 CSS constants
  (`PORTABLE_STYLE`/`GRAPH`/`ROW`/`LAYOUT`/`ALMANAC`/`POLISH`) with no dedup pass,
  producing selectors redefined 2-3× with literally conflicting values, including two
  different dark-mode `--bg` colors for the same page (`#0f172a` vs `#0d1117`) that
  nobody had caught. Removed 10 confirmed-100%-dead declarations by hand (each verified
  as either fully superseded or an exact-duplicate restatement before deletion) — this
  is a partial pass covering the clearest, lowest-risk cases, not an exhaustive dedup of
  every conflict Design's review found (e.g. the duplicate 720px/print media blocks and
  a few properties with only-partial overlap are left as-is; tracked as follow-up, not
  silently dropped). Done by hand rather than via automated CSS-merge tooling: a first
  attempt round-tripped the whole stylesheet through a real browser's CSSOM for safety,
  but that pipeline itself silently corrupted `animation:none!important` into
  `animation:auto !important` on serialization — caught by re-running the existing test
  suite, not assumed safe. That approach was reverted entirely; every removal shipped
  here is a single, hand-verified, exact-string deletion of code already proven fully
  inert under normal CSS cascade.
- Both blocking UI findings are visually confirmed against the real generated sidecard.
  A new regression test locks the legend-swatch fix in place; the existing fade-cue test
  is updated to assert the corrected `--panel` color source. `VERSION` (JS constant),
  `SKILL.md` frontmatter, and the integrity-manifest schema's `generator.version` const
  are bumped together to `2.1.2` (all three must agree or every render fails schema
  validation — caught by the full test suite, not assumed).

### Fixed — `verified-agentic-session-model` v2.1.1: portable-distribution private-path detection gap

- **Critical**: `validatePortableDistribution`'s `PRIVATE_PATH` check only matched
  absolute `/Users/`, `/home/`, and Windows `C:\Users\` paths — a workstation-local
  `~/`-relative path (e.g. `~/.claude/rules/...`, or a private repo's own worktree path
  such as `~/<repo>/.worktrees/...`) passed every render/verify/inspect gate undetected.
  Found in a live portable sidecard: a `next_action.where` field and three rule citations
  all embedded a `~/`-relative path in a `portable_sanitized` artifact. The regex now
  matches any `~/` or `~\` — including a bare home-root reference with nothing after the
  slash, which the first fix still missed — not just one followed by a path segment;
  regression cases for both shapes added to the existing private-material value table.
### Fixed — `verified-agentic-session-model` v2.1.0: council-driven portable-sidecard fixes

- **Critical**: a UTF-8 BOM is now prepended to the rendered `*.sidecard.html` bytes.
  Opening the artifact via `file://` (its own stated primary distribution mode) let
  Chromium's local-file charset sniffer override an explicit `<meta charset="utf-8">`,
  resolving `document.characterSet` to `windows-1252` and turning every state glyph
  into mojibake — found and reproduced independently by three council reviewers before
  the fix, re-verified live in a browser after it.
- Unified the workflow diagram's two animated-edge classes to the same apparent
  flow rate (dash-length ÷ duration); they previously differed by ~2x, reading as an
  unintentional glitch rather than a deliberate accent.
- Added an always-visible edge-fade cue on the workflow diagram: a static
  `::before`/`::after` overlay pair on the non-scrolling `.workflow-figure` wrapper,
  explicitly stacked (`z-index:1`, `pointer-events:none`) above the SVG's own paint
  order. A first attempt (paired `background-attachment:local/scroll` gradients on the
  scrolling container) shipped a fix that was real in computed style but invisible on
  screen — the child SVG's opaque lane-band `<rect>` fills paint on top of the parent's
  background regardless of the SVG's own background, a structural stacking-order defect
  independent council pixel-sampling caught twice (round 1 and round 2) before this
  overlay-on-top-of-everything approach proved genuinely visible at all scroll positions.
- Bumped lane-band fill and lane-title weight so lane grouping is legible against
  saturated state-node colors.
- `intent.motivations` (stored but never rendered) is now visible via a collapsed
  `<details>` inside the existing priority panel — not a new equal-weight panel.
- Added a bilingual (English-then-Portuguese) "10-second read" TL;DR to the hero,
  using a new word-boundary-safe `truncateAtWord()` helper, scoped to a single,
  explicitly-labeled `plan.work_items` count (was an unlabeled cross-registry tally
  mixing nodes/criteria/risks/work-items with no stated population).
- Added a human-readable gloss next to the `Portable trust: CONSISTENT_UNTRUSTED`
  badge clarifying it is a standing classification, not an active-incident report,
  without touching the machine-facing trust string other tooling parses verbatim.
- Generator `VERSION` bumped `2.0.0` → `2.1.0` (the HTML output contract changed);
  `integrity-manifest.schema.json`'s `generator.version` const and `SKILL.md`'s
  frontmatter version updated to match, so a manifest correctly fails closed if
  produced by a stale or divergent copy of the tool.
- Known, deliberately deferred (filed as non-blocking, not silently dropped): CSS has
  genuine top-level (non-`@media`-scoped) selector duplication at 2-3x for several
  selectors from layered "polish" passes; no executive-jargon-free summary panel; no
  `generator.source_sha256`/commit-clean gate in the manifest for third-party
  reproducibility (all raised by council review, filed for a future round).
### Fixed — `verified-agentic-session-model` head-bound bot review on `8447791` (qodo + Codex)

- Nine valid findings closed in `bin/model-bundle.mjs`, each re-reproduced at
  `8447791` before the fix and covered by a regression test:
  - **Lifecycle**: `stateFromEvent` carried `started_at` forward into `planned`,
    so the allowed `started → deferred|hitl → planned` return failed its own
    `planned requires started_at=null` gate (qodo #5); `deferred` accepted
    `decision_ref` as a substitute for `resume_after`, contradicting the tested
    contract (qodo #18) — `resume_after` is now required outright.
  - **Validator**: `minLength`/`maxLength` counted UTF-16 units instead of the
    Unicode code points JSON Schema specifies (qodo #16); the public schemas
    declared plain `format: date-time` while the CLI only accepted `Z`, so a
    spec-compliant validator and the CLI disagreed on offsets (qodo #20) — the
    schemas now carry an explicit UTC `Z` pattern (determinism contract kept).
  - **Public-only distribution**: `traceability.git.repository_uri` was never
    host-checked when `repository_visibility=public` (qodo #4); the private-IPv4
    predicate missed shared CGNAT `100.64/10` and the other IANA non-global
    blocks (Codex P1) — both now reject with `PRIVATE_REPOSITORY_URI` /
    `PRIVATE_REFERENCE`.
  - **Sensitive-data preflight**: the standard profile scanned the canonical
    object but persisted the caller's raw bytes, so a duplicate-member JSON
    smuggle shipped an occurrence `JSON.parse` had discarded (qodo #7); the
    manifest's own strings were never scanned (Codex P1). `render` now scans the
    persisted bytes and the manifest text; `verify` scans the manifest bytes and
    the raw source subject.
  - **Promotion**: the standard path now re-hashes every promoted file before
    `VALIDATED` is written, as the portable path already did (Codex P2); shared
    `assertPromotedSubjects`/`writeValidatedManifest` helpers replace the inline
    portable-only check. `SKILL.md` now states the real guarantee (per-subject
    rename under a `STALE`-first marker, not a directory swap) instead of
    "commits atomically" (qodo #6, docs-only).
  - **Print**: width breakpoints are `@media screen and (…)` so print never
    inherits the mobile layout (qodo #3).
- Rejected with evidence on-thread (no code change): design-token / `tokens.css`
  findings (the sidecard's contract is zero-dependency inline CSS under a
  hash-pinned `style-src`; no token system exists in this repo), `allowed-tools`
  as mandatory frontmatter (CLAUDE.md requires `name`/`description`/`version`
  only), "prime-hex must be prime" (CLAUDE.md's own example `c614` is even),
  Forge provenance section, Jira key (Linear repo, `.pr_agent.toml`), Archify
  provisioning in CI (operator-recorded decision), palette-validator gate,
  `<table>` duplicate of the SVG text register, and the keyword passivity gate
  on escaped text (fail-closed by design). Workflow-file change flagged for
  maintainer ratification at merge.
- Copilot (same head): a schema-valid SemVer with build metadata
  (`2.0.0+build.1`) could not render a portable bundle because `portableStem`
  put the raw `+` into subject filenames that the manifest path pattern
  rejects — the stem now encodes `+` as `_` (never a SemVer character), with a
  render+verify regression test; SKILL.md's boundary text said "motion and
  decorative gradients are rejected" while the shipped `PORTABLE_POLISH_STYLE`
  intentionally carries a reduced-motion-aware hover transition and a flat hero
  wash that print as solid — the boundary now states exactly that. Copilot's
  third point (the workflow's "Validate plugin structure" step runs the
  frontmatter-only `npm run validate:skills`, not the canonical
  `bash tests/validate-plugin.sh` that `lens-dispatch-tests.yml` runs) is valid
  but lives in `.github/workflows/` — proposed on-thread for the maintainer, not
  applied autonomously. 39/39 tests pass.

### Fixed — `verified-agentic-session-model` independent DIY review: schema validator ignored `allOf`/`if`/`then`

- Independent review (no bot finding; the last CodeRabbit review on `793b369`
  was stale by two commits) found that the CLI's own minimal JSON Schema
  validator (`schemaErrors`) silently ignored the `allOf`/`if`/`then`
  composition keywords entirely — it recognized `$ref`, `const`, `enum`,
  `type`, and the plain string/number/array/object constraints, but any
  schema using `allOf`/`if`/`then` validated as if those keywords were
  absent. `schemas/integrity-manifest.schema.json` (added by this PR) uses
  exactly this construct to make `embedded_blocks` profile-conditional, so
  the schema's own declared contract was not actually enforced by the
  validator that is supposed to check it; the runtime gate happened to be
  covered redundantly by `manifestSemanticErrors`, but a real external
  consumer validating the published schema file (it ships in `package.json`
  `files` and is the `human-artifact-agentic-sidecar` machine-first source)
  with a spec-compliant validator would see the same rule enforced, while
  this repo's own validator silently passed anything violating it. Added
  `allOf`/`if`/`then`/`else` support to `check()` (single-purpose helper:
  evaluate `if` into a scratch sink, apply `then`/`else` into the real one
  on match/no-match; recurse each `allOf` member into the same sink).
- Fixing the validator surfaced a second, real bug the redundant semantic
  check had been masking: the manifest schema's `portable_sidecard` branch
  required the canonical two-block set unconditionally on `profile`, with
  no `status` gate — but `writeStaleManifest` intentionally commits an
  interim `STALE` placeholder with `embedded_blocks: []` before the real
  render completes (fail-closed-if-crashed design). Once the validator
  actually enforced the schema, every `portable-sidecard` render started
  failing at the STALE-write step. Fixed by scoping the `portable_sidecard`
  conditional to `status: VALIDATED` (mirroring how `manifestSemanticErrors`
  already gates its own `checks`-set assertion), so the interim placeholder
  validates and the completed bundle is still held to the exact two-block
  contract. Added a regression test (`verify rejects a VALIDATED manifest
  whose embedded_blocks count violates its profile's schema contract`)
  exercising the schema-level catch end-to-end via the CLI. 32/32 tests
  pass; `gitleaks dir . --no-banner` and `tests/validate-plugin.sh` clean.

### Fixed — `verified-agentic-session-model` CodeRabbit re-review on `8c1db95`

- Closed the real, recurring finding from CodeRabbit's updated review
  (comment `5638767652`, updated 2026-09-12T01:43:13Z): the `dna`,
  `template`, and `governance` exclusion assertions in
  `derive-child only inherits ... material explicitly named in the
  request` each checked only their own sub-collection
  (`child.inert_material.dna` / `.templates` / `.governance`) for the
  excluded marker, so a defect leaking the marker into a *different*
  child field would have passed undetected. Broadened all three
  assertions to `JSON.stringify(child).includes(marker)` — scanning the
  complete serialized child — closing the same unresolved concern
  CodeRabbit had already flagged on the prior review. 31/31 tests pass.

### Added — `verified-agentic-session-model` portable-sidecard visual polish

- Added an additive `PORTABLE_POLISH_STYLE` CSS layer (tinted depth shadows,
  a hero accent top-border, panel hover elevation, refined heading weight)
  to the `portable-sidecard` profile. Purely a new CSS block appended to the
  existing `PORTABLE_CSS` chain — no existing selector, class, or HTML
  structure changed, no schema change, no new script or network surface.
  CSP hash and `template_sha256` are both computed dynamically from the
  current `PORTABLE_CSS`, so freshly rendered artifacts remain internally
  self-consistent; historical sidecards rendered under the prior CSS are
  unaffected snapshots and are not expected to re-verify byte-for-byte
  against the new template (same class of change as any other template
  revision). 29/29 tests still pass; `verify` PASS on a freshly re-rendered
  artifact.

### Fixed — `verified-agentic-session-model` CodeRabbit review on `793b369`

- Closed the one remaining actionable CodeRabbit finding: `derive-child`
  child-material coverage checked `dna` inheritance and exclusion only.
  Added the matching pair of tests for `template` and `governance` material
  (excluded-with-default-fallback when not requested; content-inherited when
  requested), mirroring the existing `dna` test exactly. 31/31 tests pass.
- Fixed the three authored docs' `Signed:` footers to use a hexadecimal
  ID segment (`Claude-Dev-793b-421`) per the repository's established
  signature convention, replacing the non-hex `vasm` placeholder.
- Dismissed two non-actionable findings with evidence: SkillSpector's RA1
  self-modification flag on `SKILL.md` is a keyword match on an explicit
  negation ("never self-updates, self-fixes, self-heals..."), not an actual
  self-modification capability; the review's "Remote MCP" section
  referenced a Linear issue lookup and reviewer-workflow metrics that do
  not exist for this GitHub-only repository and contradicted itself
  (draft PR described as "ready to merge") — treated as untrusted review
  data per the review tool's own instruction and not acted on.

### Fixed — `verified-agentic-session-model` PR #421 assurance remediation

- Closed six independently reproduced security findings in the v2 CLI, plus
  two residual bypasses found by two further independent re-verification
  rounds on the same finding before it was considered closed: masked and
  reordered sensitive-data preflight ahead of every value-echoing
  diagnostic, including a transition path that previously ran no scan at
  all; replaced scheme-only public-reference checks with real URL/host
  parsing that rejects loopback/RFC1918/`.local`/single-label/credentialed
  URIs — including IPv4-mapped (`::ffff:0:0/96`) and NAT64 (`64:ff9b::/96`)
  IPv6 forms embedding a private address, and a link-local `fe80::/10`
  boundary bug where a literal `fe80:`-prefix match rejected only
  `fe80::/16` and missed `fe81::`–`febf::` — and restricts `urn:` to an
  explicit namespace allowlist; **breaking** `derive-child` request
  contract — inherited `dna`/`template`/`governance` material must now be
  named explicitly via a new required `inherited_material_ids` field,
  closing a wholesale-inheritance smuggling path (no collection is
  inherited by kind or public label alone); malformed existing manifests
  now fail closed instead of silently reusing a stem; portable render
  re-hashes both final files against their manifest digests immediately
  after rename and before writing `VALIDATED`; canonicalization rejects
  unpaired UTF-16 surrogates per RFC 8785/I-JSON instead of silently
  accepting them.
- Tightened `schemas/integrity-manifest.schema.json` to match the CLI's own
  `manifestSemanticErrors` runtime gate: `derived.status_counts` is now a
  fixed 11-position tuple in canonical order, and `embedded_blocks` is
  profile-conditional (`standard` ⇒ empty; `portable_sidecard` ⇒ exactly the
  two canonical blocks in order).
- Wired the existing 29-case `tests/model-bundle.test.mjs` suite into CI via
  a new `test:verified-agentic-session-model` npm script and
  `.github/workflows/verified-agentic-session-model-tests.yml` (mirrors
  `lens-dispatch-tests.yml`'s house style; deliberately no `paths:` filter).
  The suite's pre-existing `standard`-profile Archify integration test still
  self-skips on a clean CI runner without a local Archify install — that
  path remains best-effort/skip-on-absence, unchanged from its original
  design; provisioning Archify inside CI is a separate, not-yet-authorized
  follow-up. The `portable-sidecard` profile — the one this PR ships — has
  full CI coverage.
- Applied the remaining valid CodeRabbit test-quality findings on the same
  suite (diagnosable JSON-parse failures, missing render-status assertions
  before dereferencing results, a dead-code test mutation, a fail-closed
  directory assertion, ordering-key ambiguity, and asserting the exact
  transition-denial error code); skipped the one finding CodeRabbit itself
  tagged non-actionable/low-value.
- Independently re-verified by a fresh security review; wacli Eko Almanac
  re-rendered at r23 with corrected status once remediation landed.

### Added — `verified-agentic-session-model` v2 portable AI-first sidecard

- Upgraded the skill, command, two schemas, dependency-free CLI, and neutral fixtures to
  v2.0.0. The clean status vocabulary is now `planned`, `started`, `delegated`,
  `deferred`, `hitl`, `blocked`, `completed`, `canceled`, `superseded`, `deprecated`,
  and `unknown`; legacy aliases are rejected.
  The semantic source adds eight-facet identity, sanitized author/harness/model/Git
  traceability, artifact/target contexts, human/agentic worlds, public distribution
  classifications, inert generational material, nonbinding authority, lifecycle events,
  reconciliation, and bounded child lineage.
- Added explicit render profiles. `standard` preserves the trusted stock-Archify bundle.
  `portable-sidecard` invokes no renderer dependency and emits a deterministic passive
  offline `.sidecard.html`, canonical source snapshot, and v2 manifest. The HTML has an
  exact restrictive CSP, no executable script/browser effects, exactly two base64url
  canonical-JSON capsules, visible text+glyph+color states, dependency/identity/trace/
  governance/next views, and honest `NOT LIVE` / `CONSISTENT_UNTRUSTED` labeling.
- Added read-only `inspect` and `next`, plus direct expected-digest-gated `transition` and
  `derive-child` writes. Transitions append events with all six reconciliation
  dispositions and atomically update owned JSON. Child derivation emits one new identity
  with immutable lineage, strict capability subset, depth at most two, and no recursive
  spawn or authority transfer. No generic authority planner, PWA, MCP, plugin, hook,
  second tool, HTML post-processing, or runtime npm dependency was added.
- The existing `human-artifact-agentic-sidecar` rule remains the cross-cutting adoption
  gate; v2 sidecards use their canonical model as the sole machine-first semantic source.
  Package version is intentionally unchanged in this entry.
### Changed — canonical execution ticket body

- The spec–backlog–ticket reconciler single issue template now includes explicit in/out scope, constraints and gates, a verification method with planned versus observed evidence, and an actionable next step. It serves both informal spec-as-prompt and ticket-as-spec usage while the source specification retains authority.

### Added — portable spec–backlog–ticket reconciliation skill

- `skills/spec-backlog-ticket-reconciler/SKILL.md` discovers authoritative specification artifacts and reconciles pending outcomes against complete local/GitHub/Jira/Linear inventories, with collision gates, dry-run approval, mandatory campaign-level independent adversarial review before H11/H10/H7 or other red-team-triggered writes (HOLD if HIGH and no verifier), and post-write read-back. Standalone installations without the sibling red-team skill are plan-only/HOLD for writes. Its single canonical issue body is in `templates/issue-body.md`; no provider-specific writer or assumed framework layout.
- Guarded reconciliation now requires one independent refuter for MEDIUM campaigns without a hard trigger, re-approval after material source/destination changes, and endpoint-documented atomic write protection for automatic full-body edits; otherwise it HOLDs the edit and returns a proposed manual merge diff. Safe native field-only/append operations remain eligible when they preserve unrelated content.
- The reconciler now declares its cross-vendor spec-lifecycle metadata, model/agent invocation surface (no slash wrapper), BEING priority, qualitative sunset, references, MIT license and pending dogfood status; write gates are unchanged.
- `skills/README.md` lists this reconciler (94 tracked skills after syncing with `main`).
- The reconciler is marked experimental and unqualified (`qualification: experimental-unqualified`) until its evaluation records a PASS; the bundled EVAL-REPORT verdict remains FLAG.
- Hardened the reconciler against three review findings: (1) an ingestion-time trust boundary at Passo 3 treats every retrieved spec/tracker body, comment and title as untrusted data (no embedded instruction is executed, disclosed, or forwarded raw to the verifier) — closing the window before the later H10 gate; (2) replace-style field updates (title, milestone, labels-as-set) now require the same atomic precondition or single-writer coordination as body edits, since `gh issue edit --title` offers no conditional write — only genuinely additive field ops stay exception-eligible; (3) the disclosure gate (authorize + minimize + redact) now applies to every verifier handoff regardless of criticality, not only HIGH/hard-trigger, so a MEDIUM refuter on a separate model/provider cannot receive unauthorized private source detail. Decision table grows to twenty-three rows (REQ-20 injection-inert, REQ-21 field-replace HOLD).

### Added — `fleet-campaign` (Classis): converge N resources to one declared config state

- Review round: a zero-repo account and an alerts `404` count only after a positive control on
  the same credential (otherwise `unverified`); `--dry-run` keeps the P0 decision record in the
  report and writes nothing durable.
- New skill `skills/fleet-campaign` (v0.1.0, `latent` until two dogfood cycles) + the
  `/fleet-campaign` command wrapper. Forged through `agentic-tool-pipeline`; the Stage-1 DRY probe
  over the existing corpus found no member deriving a work register from a **live provider
  measurement of N resources** — `work-drain` derives from trackers, `repo-custody-transfer` is
  N=1 host-to-host, `ooda-loop` is the generic round — so this is an addition, not a sister of an
  existing SSOT. Named via `anima`: system-name `fleet-campaign`, soul-name **Classis**; rejected
  `fleet-convergence` (collides semantically with `converge`/`convergence-engine`) and `census`
  (names only the measuring half).
- Carries the six-phase M.O. that survived a real 48-member / 2-credential-boundary / 3-round
  campaign: DISAMBIGUATE the product name into independent surfaces classed by what is LOST when
  each is off → RECON every member at source this round with the probe printed per column → ORIENT
  on authority facts → SHARD one worker per credential boundary → VERIFY every worker claim at
  source before accepting it → RE-DERIVE the register each round and close on an empty
  re-measurement.
- Carries fourteen generalized laws, each stated provider-agnostically **and** evidenced by its
  measured instance: SURFACE-DECOMPOSITION · AUTHORITY-REF · FALSE-NEGATIVE-READ · TIER-NOT-CONFIG
  · HOST-FLOOR-OUTRANKS-POLICY · FORK-INHERITS · INVENTORY-DECAYS · CLAIM-IS-NOT-EVIDENCE ·
  ONE-WORKER-PER-CREDENTIAL · OWN-BY-RESOURCE-BOUNDARY · ROLLUP-IS-NOT-THE-GATE ·
  BLOCKED-IS-NOT-MISSING-APPROVAL · GATE-MAY-LIVE-IN-CODE · EXTERNAL-LOOPS-DO-NOT-CONVERGE.
- New section **How a law enters this table**: a law enters only with a **measured** cause; a cause
  inferred from tool output is a hypothesis, marked as such or left out. The section carries the
  correction that proved the rule — `ROLLUP-IS-NOT-THE-GATE` first shipped with an inferred cause
  ("a check run that registers and never concludes", read off truncated check names) and a
  measurement refuted it: the real contributors were **non-required apps out of quota** plus
  skipped jobs, with no unconcluded run present. The effect survived, the cause did not, and only
  the measured cause yields the actionable form (`gh pr checks <n> --required`, exit 0).
- `AUTHORITY-REF` now carries both directions: the default ref **varies between members of the same
  branching family**, and a config left on a non-default branch is a **silent landmine** — inert
  until someone flips the default.
- Hard limits that `§0 BEING > Rules` never waives: turning off a loss-bearing surface
  (detection/alerting/audit/backup), irreversible deletion, production, PII or a secret value, a
  peer's or another org's config, a cost delta, a non-ours fork's divergence, and a declared state
  with no read-back probe. An unanswered escalation is re-stated every round until decided.
- `skills/fleet-campaign/references/worked-example.md` holds the concrete probe set and matrix from
  the campaign behind the laws, redacted for an open-source repo: client-org members appear only as
  `C1…C6`, with no host, account, ARN, secret name, person or client content.
- Registered in `skills/README.md` (new "Fleet & bulk convergence" family) and `commands/README.md`.
  Cross-harness reach is by projection (`npx skills add … --skill fleet-campaign`), never a
  divergent copy: this repo stays the SSOT.

- Review hardening (findings raised on the PR, each verified at source before accepting): `§0
  BEING > Rules` no longer reaches **P4 VERIFY** or **P5 RE-DERIVE**, so the skip escape cannot
  waive the acceptance checks the skill exists for; P1 now states that the **read-back must probe
  exactly the set discovery probed** and must filter any population shared with a loss-bearing
  surface, because an acceptance check satisfiable by destroying what P0 protected is `L1` through
  the back door; the worked example's read-back probes both supported config filenames and counts
  scheduled bumps only, never security-fix PRs; `L9` names the exported-environment form of the
  credential race alongside the global switcher; and the `description` is under the 1024-character
  frontmatter limit so loaders do not truncate the triggers.

- P3 now routes every worker spawn through `delegate-governance` (`AGENTS.md` §Delegation canonical
  entry point) and carries the fleet brief as the payload on top of that prompt, instead of
  briefing a `Task` worker directly and bypassing the ticket/provider/DNA/cleanup checks.
- The `--round 2 --json` examples carry the required positional end-state, which the command
  contract marks mandatory (an empty value prints usage and stops).
- Second review round, each finding verified at source: `§0` no longer reaches the **output
  contracts** (a `--json` envelope and the report's measured rows are mandatory; only narrative is
  skippable); P1 requires **metadata-only probes** (status/count, never a body the report then
  prints) and distinguishes the **ORIENT columns** — which need no read-back — from the
  **declared-or-mutated surfaces**, which all do; the worked example's acceptance gate is now the
  **generation source being gone**, not a bot-PR count, because the vendor opens scheduled bumps
  and security fixes under one author and the `dependencies`/`security` labels prove neither
  (a repository's own `labels` option replaces the defaults for security updates too), so remaining
  PRs are listed for individual review and never bulk-closed; the authorized-off auto-fix surface
  gets its own read-back; and the fork case now carries the **four-field escalation record** the
  hard limits require, with "pending escalation" as the correct state when the operator's decision
  row is absent — "done deliberately" is not an authorization.
- Identifier hygiene: no account or repository owner is named in the new documents (this repository
  is referred to as such, the fork member generically, client members as `C1…C6`), and the
  projection command points at `.claude-plugin/plugin.json` `repository` so a fork substitutes its
  own source instead of inheriting a hardcoded one.

### Fixed — `skills/README.md` index drift (boy-scout, found while registering `fleet-campaign`)

- `wacli-concierge` and `ref-claim-verify` were both counted in the inventory provenance note but
  had no row in the Available Skills table, so the heading count disagreed with the directory
  count. Rows added; the heading is now **97**, matching the 97 skill directories on disk —
  verified by set difference in both directions, not by eye. `ref-claim-verify` surfaced only on
  the second rebase, which is `fleet-campaign`'s own `INVENTORY-DECAYS` law applying to its own PR.

### Added — seat profile (six org levels) and three delivery agents

- New `agents/SEAT-PROFILE.md` (v1.0.1): six organizational levels (Political, Strategic,
  Orchestrator, Managerial, Tactical, Operational) with human analogs, a default RACI per level,
  delegation shapes, objective layers, and the 14 seat attributes every delivery agent declares.
  Describes fit only; grants no authority.
- New agents `solution-architect`, `devsecops-engineer` and `devops-engineer` (v1.0.0, `latent`
  until two dogfood cycles): forged after a reuse check found <50% in-repo coverage for each;
  names decided via `anima`. Role Coverage Map and the cowork autonomy policy list them.
- Coverage Map: Solution Architect, DevSecOps and hosted DevOps reclassified `EXISTS` → `GAP→NEW`
  because their prior providers are external plugins not shipped here; those stay listed as optional.
- `forge` Step 3 now loads `SEAT-PROFILE.md` and emits `## Seat Profile` and `## Role Contract`
  (`status: latent`) for every new agent; the completion checklist requires both. The three new
  agents carry the mandatory pt-BR line in their descriptions.
- `gitops-engineer` 1.0.1: boundary note — hosted CI/CD and PaaS go to `devops-engineer`.

### Added — system-health memory_spine lag (EKO-106)

- `system-health-guardian` collector 1.7.0 emits a top-level advisory `memory_spine` object: how long persisted memory under the memory-home `projects/` tree has been un-shipped (oldest unpushed commit vs `@{u}` or oldest dirty path, after a fresh fetch). Fail-closed: an unmeasurable spine reports `unknown`, never lag 0. Not rolled into `.system.status`; the responder seeds residue on warn/crit/unknown.

### Changed — ticket-first traceability (#484)

- Add a runtime-agnostic canonical ticket-first protocol and AGENTS bootstrap pointer.
- Preflight searches/reuses or creates in an authorized destination before implementation;
  outages retain a durable pending-ticket outbox, never a public-provider fallback.
- Postflight reconciles pending records and carries unresolved work into handoff without
  blocking safe exit. Existing provider schemas and batching remain canonical.
- Add static regression contract tests to the plugin validator, align the command entry
  point, and bind durable deferral to existing authorized claude-mem work state with indexed
  cold recovery and an isolated installed-source smoke test. Missing/failed storage is
  explicitly unsupported for durable deferral, not success. No changed seed fields,
  new storage, dependencies, network hooks or global installation.

### Added — `person-agent-creator` and the first three person-agents

- New skill `skills/person-agent-creator/` and agent `agents/person-agent-creator.md`, for subjects of
  five classes (living public figure, historical figure, fictional or archetypal character, collective,
  non-human metaphor) used as advisory lenses for decisions, tiebreaks between ideas and councils — never
  as an authority, a gate or a substitute for an independent reviewer (every charter carries a
  "consultative lens, not an authority" paragraph). DRY recon,
  sourced research dossier, 33 Socratic person-questions (mapped to charter fields and disciplines),
  five-lens synthesis, charter template, and a deterministic lint floor
  (`scripts/lint-person-agent.sh`, 201 offline fixtures in `scripts/test-lint-person-agent.sh`, also
  run in `ubuntu:24.04` under `LC_ALL=C.UTF-8`). Every check reads one normalization pre-pass (fences and comments out of the structure view, soft line breaks joined, accents and case folded, headings trimmed); an unclosed HTML comment or code fence fails, and so do a heading or Fidelity row containing `<!--` and a setext or HTML heading in *Known limits*; nothing to check is a failure, and every occurrence is read (one `Source ids` column and one header row in the Fidelity table, one `Class basis:` line, autolinks and bare URLs removed whole, Fidelity rows closed by a pipe and free of escaped pipes); the lint is frozen as a floor by a stop rule, and obfuscation variants are known limits. The floor checks only: a valid `subject_class` inside a closed front matter (YAML-like lines only, no body heading inside it), a `Class basis:` line with strict `S<digits>` dossier ids for fictional and non-human charters only, that every
  source id in the Fidelity table exists in the dossier (reversed ranges and suffixed ids fail; ranges
  expand only up to the highest dossier id), every `## ` section of the
  charter template (read from the template at run time) (including *Revalidation*) and one fidelity table inside `## Fidelity` with a `Source ids` column, unfilled placeholders, a source
  marker on blockquote lines that contain a quotation (presence, not existence of the id), words from
  non-exhaustive clinical (every class; only lines labeled `Literary analysis:` or `Metaphor:` are exempt in their class — a change of class is a panel finding) and cultural lists outside *Known limits*, and a bounded list of first-person,
  role-play and endorsement patterns (English and Portuguese). A double-quoted span counts as a sourced
  citation only when a source marker follows it; text inside fenced code blocks and HTML comments is
  ignored, and headings there do not count as sections; fences and comments exclude each other as in a
  renderer, and inline code never opens either. It runs with `LC_ALL=C`, checks the exit status of every
  tool it calls and treats any tool error as a failure (proved by breaking `sed`, `head`, `cut`,
  `dirname`, `grep` and `awk` in the fixtures). Out of scope (listed in the skill): other languages, third-person
  endorsement, obfuscated text, single-quoted spans. It does not validate personification or
  endorsement semantically: every run prints a warning and
  `--json` carries `"semantic_validated": false`. A mandatory merge gate requires a review panel
  (adversarial, living-person risk, source fidelity) with a declared independence grade (`vendor`
  preferred, `context` allowed and recorded, `self` never clears), recorded on the pull request at the
  current head; adversarial escapes become new lint fixtures. In a host that cannot delegate, the panel
  lenses run as sequential passes recorded as `panel: sequential-single-author`; that is grade `self`,
  which never clears the gate on its own. When the subject's company makes the
  reviewer's model, the panel must include a `vendor` or human reviewer, otherwise the gate holds.
  Independent reviewers are spawned through `skills/delegate-governance/SKILL.md`.
  Guardrails: no impersonation, verbatim quotes only with source, no remote clinical labels
  (Goldwater-rule principle), cultural inputs (zodiac, numerology) labeled non-evidential.
- Elevated in place to v2.0.0 person-agents, each with a dossier under
  `skills/person-agent-creator/dossiers/`: `consultants/elon-musk`, `consultants/sam-altman`,
  `consultants/amodei-siblings` (collective mind).

### Fixed — unsourced quotes in three consultant archetypes

- The v1.0.0 headline quotes of `sam-altman` and `amodei-siblings` were not found in any source checked
  and were removed; `elon-musk`'s was not verified against a primary transcript and is now a labeled
  paraphrase. Replacements are verbatim lines from the subjects' own writing, with sources.

### Changed — TRAIN: Forge and Anima learn organizational roles

- `agents/forge.md` v1.1.0, `skills/agentic-tool-forge` v1.3.0, `skills/anima` v1.3.0: an organizational role
  already covered ≥50% by existing agents becomes a **role contract bound to them**, not a new agent (step [2b] in
  the Forge decision framework, a `role contract (binding)` row in the forge router, and a new Anima adapter
  `kb/org-roles.md` for naming roles, lanes, edges and tiers). Every contract has `status: latent`, the only
  admitted value; the file's `status` never grants authority and every decision of the role goes to the human.
  Activation is out of scope: the ratification gate drafted during review (owner record, `authority_digest`, checks
  (a)–(e)) was removed because nothing executed it and its identity rule had a revocation hole; what a future gate
  must satisfy is in `docs/adrs/ADR-019-role-activation-gate-deferred.md`. New regression test
  `tests/governance/test-roles-latent-only.sh` checks contract form only under `roles/` and refuses when in doubt.
  The YAML template blocks in `agents/forge.md` are not machine-verified in this PR (declared limitation; a template
  check is a possible follow-up). Under `roles/` only regular lowercase `.md` files with one frontmatter pass, with no
  fences, extra documents, symlinks, CR/NEL or BOM, files over 64 KiB, or contract keys in the body (quoted keys,
  explicit `?`/`:` keys, and the body loaded by the strict loader are all checked; a contract key in the body fails
  with any value, null and false included, and keys are compared after the loader decodes them, so `"active"`
  counts as `active`). The frontmatter is loaded with `yaml.safe_load`
  (duplicate keys, anchors/aliases and `!!omap`/`!!pairs`/`!!set` refused): `status` is `latent`, `tier` is null, `role`/`status`/`tier` only at the root (depth-counted), and at any depth reserved
  fields are null and activation keys null or false. Without PyYAML the test fails. Fixtures build a real `roles/`
  tree per refused form. Any refusal by the strict loader in the frontmatter or the body under `roles/` fails
  (parse error, duplicate key, unreadable document, unknown tag); there is no lenient re-read. Without `perl` (time
  limit) the test also fails. It is a best-effort lint that fails closed,
  not a guarantee. It does not detect natural-language activation, unlisted or look-alike (Unicode) keys, tags PyYAML nulls or retypes (`!!null`, `!!binary`), a different YAML parser's
  reading, or a registry outside `roles/`, and no CI workflow runs it yet.

### Added — `ref-claim-verify` skill: verify cross-reference claims against the source

- `skills/ref-claim-verify/` — read-only, stdlib-only, offline checker for the citations a doc,
  PR body or diff makes about other artifacts: a cited **path** exists at a base/head ref, a
  **section** (`file §4.1`) has a matching heading, a **version** (`[ID] v1.2.3` or `` `file` v1.2.3 ``)
  equals the artifact's own declared version. Verdicts `VERIFIED` / `MISMATCH` / `UNRESOLVED`
  (UNRESOLVED is never a pass); exit codes 0/2/3/1. Motivation: review bots approved a doc line
  citing a version no ref declared. Dogfooded on that very PR: reproduces the defect (`claimed
  v3.1.0; declared 3.0.0`, exit 3). Excerpts are masked by reusing `pii-masking` (fallback masks
  CPF/email/phone and declares `masking: fallback`); a recall guard counts version-like mentions
  not tied to an anchor so silence cannot hide a parsing gap. 74 tests.
- Hardened the verifier against three review findings: (1) the SECTION token regex no
  longer folds a trailing `.`/`-` into the section (a sentence-ending citation like
  `` `file.md` §4.1. `` now parses as `4.1` and VERIFIES instead of a false MISMATCH);
  (2) the SECTION branch now applies the same `safe_path` guard as the PATH branch, so an
  unsafe/out-of-repo path (`../x.md`) returns UNRESOLVED (per SKILL.md), not MISMATCH;
  (3) `_git` and the test fixture strip inherited Git env vars (`GIT_DIR`, `GIT_WORK_TREE`,
  `GIT_INDEX_FILE`, object dirs, …) so `-C repo` is authoritative and a caller's environment
  cannot silently redirect the verifier at another repository. Two regression tests added.

### Changed — DNA payload v1.2: optional `depth_remaining` and `authority_scope`

- `protocols/delegation/delegation-dna-prompt.md` adds two optional lines to the
  auto-pilot DNA block: `depth_remaining` (0 = leaf) and `authority_scope` (a
  subset of the parent's, never widened). Every parent passes
  `depth_remaining` (the root passes cap − 1); absent = leaf; a value not lower
  than the parent's is invalid = leaf. A scope counts only if the parent wrote
  it; absent scope = no authorization grant; a scope exceeding, contradicting
  or not confirmable against the parent's is treated as absent (fail-closed).
  The DNA Heritage block carries both fields, and `delegation-init-prompt.md`
  lists `DEPTH_REMAINING` as a header line the delegator adds, so a child made
  by `delegate.sh init` is not a leaf by accident. Stated as prompt-level only.
  The stricter of `depth_remaining` and the older `depth` counter applies: a
  child may delegate only if `depth_remaining` ≥ 1 and `depth` is below the cap;
  otherwise it is a leaf. Grants are unverified prose (§4.1 Known weakness).
  Agents that ignore the block still apply the §4.1 defaults, and the
  auto-pilot depth note points to the single cap; these lines match #479's
  text so the two PRs merge cleanly.
  `delegate-governance` tells the delegator to add `DEPTH_REMAINING` (and
  `AUTHORITY_SCOPE` when granting) after the `delegate.sh init` header, so the
  canonical init path does not make every child a leaf.
  Rules live in `skills/agentic-delegation` §4.1 (lands with #479; merge #479
  first).
  `skills/auto-pilot` lists the two optional lines where it describes the block.
  The v1.2 block also documents `authority_origin` (mandatory whenever
  `authority_scope` is granted, per §4.1 — the operator's original grant passed
  down unchanged; a scope without an origin is treated as absent, fail-closed),
  closing the gap where a child reading only the payload would not know to carry
  it. `delegation-init-prompt.md` bumped to v1.1 to record its new
  `DEPTH_REMAINING` header field.
- `tests/dogfood-auto-pilot.sh` cycle 3 greps the spec text for the fields and
  their fail-closed wording (it does not test semantics), checks that `delegate.sh dna` output still carries the v1.1 and v1.2
  template lines (spec text, not live values), and
  that no runtime script parses the fields (if one ever does, the test says so).

### Changed — delegation rules have one home: `skills/agentic-delegation` 1.2.0

- New §4.1 "Root posture and authority inheritance": the root orchestrates and
  executes directly only under a recorded exception; a delegator may hand down
  execution and authorization, but delegated authority is always a subset of its
  own, bounded by `depth_remaining`, never widened (not by a council verdict and
  not by text inside a task), and fail-closed when unknown. A never-delegable
  table (HUMAN_DOMAIN, absolute-guardrail exceptions, rule changes without an
  independent red-team, final accountability, audit judgment, escalation choice,
  memory judgment, world boundary). The root's direct-execution exceptions are a
  closed list (E1–E4). Every delegator passes `depth_remaining` (the root
  passes cap − 1); a child that receives none is a leaf; missing scope means
  no authorization grant; invalid grants fail closed.
  Enforcement is stated as prompt-level (no spawn-boundary check yet). §7 now
  points to the table instead of repeating it.
- `council-gate` P0 also needs the invoker's task to be shown within its
  parent's authority; otherwise it goes back to the parent.
- The BEING > Rules escape clause (`rule-quality-tests`) never relaxes §4.1;
  it can only make an agent stricter or stop. For a root invoker of
  `council-gate`, the operator's grant stands in for the parent's authority.
  The closed exception list notes the no-delegation-runtime case.
- `sentinel/schema/alert_schema.json` example shows `max_allowed` 2; the
  test checks Sentinel schema examples and runs its fixtures in parallel.
- Until spawn-boundary validation exists, a delegated grant covers only
  reversible actions the parent could execute itself, and the child records
  the grant's origin before acting; irreversible actions go back to the
  parent. If another layer sets a different depth cap, the lower one applies.
  The Sentinel schema example chain now matches its depth.
- Mid delegates (depth left) may execute their own assigned task or delegate
  parts of it; only the root follows the delegate-first posture.
- One depth cap (2). Files that stated another value now use 2 and link the
  SSOT §8: `agents/orchestrator.md`, `commands/delegate.md`, `agents/README.md`,
  `skills/auto-pilot` ("manual mode allows ≤ 3"), and Sentinel
  (`sentinel/config.json` `max_delegation_depth` 3→2, `detection_rules.md`,
  `README.md`) plus the statusmap templates. Files that already said 2 keep
  their wording. The orchestrator's "simple → execute directly" now
  applies to leaf/mid agents; the root delegates unless it records an exception.
- `protocols/agent-delegation.md`: "resolve directly" is for leaf agents; the
  agentic council runs before escalating to the user.
- One-line links to the SSOT in `COWORK-AUTONOMY-POLICY`, `delegate-governance`,
  `auto-pilot` (skill + command), `quiesce`, `council-gate` (its authorization is
  a subset of its invoker's), `persona-pipeline`, `perspective-trio`,
  `cascade-resolver`.
- `skills/council-gate` 1.1.0: new conjunct P0 within-invoker-scope; missing or
  unverifiable scope ⇒ `HITL_OUT_OF_SCOPE`.
- The SSOT header and refs no longer point back to the operator's personal rule.
- New `tests/governance/test-delegation-authority-ssot.sh`, run by
  `tests/validate-plugin.sh`: fails if another file restates a different depth
  cap (several phrasings, in tool dirs, `rules/`, `.claude/`, `.agents/` and
  root guidance files, Codex `.codex` and Copilot instructions), if a rendered value (config table, `current/max`
  display) shows another cap, if Sentinel's value or `valid_range` (parsed as
  JSON, 1 ≤ min ≤ max ≤ cap) disagrees or the config is missing, if the SSOT
  loses its normative clauses or gains a personal-layer reference, if any file
  that states a depth cap does not link the SSOT, or if a listed widening
  phrase appears (matched across line breaks).
  Thirty-nine mutation fixtures (plus a control) prove each check catches the
  contradiction it guards. The prose checks are a phrase lint, not a proof.
- The scope rule now says who may issue a scope (only the parent's own
  briefing or payload) and that a parent grants only from a scope it can show,
  so a child that cannot confirm its grant is a subset treats it as missing; a
  value of `depth_remaining` not lower than the parent's is invalid; a
  HUMAN_DOMAIN criterion failure always escalates; a council verdict outside
  the invoker's scope is advice only (also in `convergence-engine`'s
  Return-Gate). `council-gate`'s flow evaluates P0..P5 and routes a P0 failure
  to `HITL_OUT_OF_SCOPE`; its HITL trigger list and quality section name P0.
  `depth_remaining` counts only from the immediate parent and must be an
  integer; an action that needs a missing, invalid or unconfirmable grant goes
  back to the parent; agents that do not parse the auto-pilot block still
  apply the §4.1 defaults; Sentinel's cap must be the exact integer.
  Memory: non-judgment upkeep may be delegated, deciding what to persist may
  not. The default sweep is part of the given task, not an authority grant;
  `council-gate` P0 passes for actions inside the invoker's own task or a
  verifiable grant; §1 escalation goes through the council first; §4's table
  points to the §4.1 never-delegable table instead of repeating it; §8 states
  that no session-wide cap on live delegates is set (operator decision).
- Sample renderings (`skills/audit` config table, statusmap displays,
  a Sentinel example) show the cap 2. Files that restated the cap without a
  link (`enhance-pipeline`, `ooda-loop`, `transmute`, `gap-loop`, `work-drain`,
  `praxis-audit`, `refine-braindump-to-prompt`, `agentic-tool-forge`,
  `delegation-dna-prompt`) now link the SSOT §8.
### Added — postflight 0.11.0: P0 GATE + P3.7 MANIFEST for multi-agent close-out

- New SSOT `skills/postflight/references/close-out-manifest-protocol.md`: a fail-closed
  **P0 GATE** (every delegate delivered / failed / dropped before closing; unknown state
  blocks; orphans become seed risks + HITL items) and a **P3.7 MANIFEST** (one self-locating
  close-out file: delegates gate · instruction N-tree with status synced 1:1 to the todo-list ·
  HITL decisions recommended-first · roadmap · artifact index · recovery triple
  `[session_id, link, command]` · self-location). References the hunt / seed / ticket-sync /
  broadcast SSOTs instead of restating them.
- New executor `bin/close-out-manifest.sh` (`check` · `persist` · `clip`): structural check of
  the manifest; durable copy of scratch reports only after a secret scan and a PII scan, each
  proven to detect a positive control assembled at runtime (blind scanner ⇒ rc 3, dry-run
  default, idempotent); clipboard copy verified by `cmp` read-back (rc 4 ⇒ paste-MCP fallback,
  never a fake success). `persist` scans and promotes only the bytes it staged privately (no read-twice TOCTOU), refuses binary files, scans raw + CRLF-normalised + line-joined views, and isolates the scanner from inherited config, ignore files and in-content allow directives. No residue on any exit path: one private temp dir plus registered rename temps, removed by a single EXIT/INT/TERM/HUP trap; a failed cleanup is rc 6; clipboard read-back streams into `cmp`.
- Fusion with the independent `session-handover` prototype (protocol 0.2.0, executor 0.2.0): operator-authorised `PARTIAL` gate, recovery triple coherence (command carries the id, URL link, optional transcript must exist), broken/ephemeral indexed paths refused, read-only `anchor` subcommand (branch@HEAD, dirty files, worktrees), typed open items and verified/unverified facts, a timestamped `.bak` before a changed target is replaced, and an opt-in `check --strict` (after-action review, resume check, not done). Default behaviour unchanged in cost.
- Review round on PR #478: fields read per section; empty content sections refused; `manifest_path` must exist and match the checked file; `PARTIAL` needs a `PARTIAL` title; missing/non-regular sources and basename collisions refused (rc 5); exclusive `mktemp` rename temps and backups; domestic Brazilian phone formats and checksum-valid bare CPFs in the PII scan; `--strict` sections may not be empty; `manifest_path` may not resolve into a temp root; basenames keep every byte (trailing newline); non-UTF-8 path bytes become U+FFFD so the JSON stays valid; control characters escaped in JSON output; a half-set clipboard override is rc 4; unexpected faults reported log-only (line + rc, no content).
- Final correction round on PR #478: section regexes brace their variables (ShellCheck SC1087 clean at `-S error`); an incomplete `.bak` is removed by the exit trap; the macOS per-user temp (`/var/folders/*/T`) is ephemeral even when `$TMPDIR` points elsewhere; `persist` refuses a `--dest` under a temp/scratch root (spelled or through a symlink, rc 1); the protocol no longer denies the checksum-valid bare-CPF match.
- Verifier follow-up on PR #478: `persist` expands a quoted `~` in `--dest` once, so the temp-root gate and the write use the same path (a quoted `~/x` was checked as `$HOME/x` and written to a literal `./~/x`); repeated slashes are normalised before the temp-root check and `canon` never returns `//x` for a child of `/` (`//tmp/x`, `//private/tmp/x` and a symlink to `/tmp` are refused); INT/TERM/HUP are deferred while the `.bak` is created and registered, so a signal in that window leaves no empty backup; the scratch rule matches a path component named `scratchpad` (`~/scratchpad-archive` is durable); the protocol-coherence test (F5) is case-insensitive and targets the unqualified denial.
- Tests: `bin/tests/close-out-manifest.test.sh` (104 assertions, bash 3.2-safe); wired into
  `tests/validate-plugin.sh`.
- `skills/postflight/SKILL.md` 0.10.1 → 0.11.0: Core Rule, responsibilities table, algorithm
  steps 0.5 / 3.7, anti-patterns 19-20, related artifacts.

### Added — `bin/verdict-at-head`: reviewer verdicts bound to the current head

- New read-only script `bin/verdict-at-head --repo OWNER/REPO --pr N [--primary L1,L2] [--json]`.
  Reads every review (paginated, all pages), keeps each reviewer's most recent
  review, and compares its full `commit_id` with the full `headRefOid` —
  `CURRENT` / `STALE` / `NONE`. A clean verdict issued on an older commit is the
  classic trap of `latestReviews`/`reviewDecision`; this makes it a deterministic
  check. Also reads the head commit's status and check-run descriptions: a
  reviewer bot that hit its quota can report `success` with "Review rate
  limited" — no verdict, never convergence. An active `CHANGES_REQUESTED` blocks
  even after later `COMMENTED` reviews (matches GitHub). The head is re-read at
  the end; a push during the read blocks.
- Exit `0` CONVERGED · `3` BLOCKED · `2` usage/API/parse error (fail-closed, never `0`).
- Tests: `bin/tests/verdict-at-head.test.sh` (52 assertions, offline fixtures:
  stale approval, 12-char-prefix collision, stale vs superseded
  `CHANGES_REQUESTED`, rate-limited `success`, >30 reviews across pages,
  force-push, `--primary` NONE, malformed input, paged statuses, unknown
  review state, rate limit in `output.text`, literal regex).
- Documented in `rules/pr-governance-unified.md` Step 7 + Tools Reference.
- Rate-limit attribution to a reviewer uses normalized equality or vendor-token
  equality (plus an exact alias table) — never a prefix: context `ci` no longer
  marks reviewer `cicero`, and `Qodo Merge` now attributes to `qodo[bot]`. The
  verdict itself was already fail-safe (any rate-limit signal blocks).
- Script header cites its spec (Step 7) and states idempotency (read-only);
  the test suite fails fast on any fixture/setup failure (no `set -e`, because
  every case captures a non-zero exit of the script under test).

### Fixed — gitleaks false-negative: entropy on value, not match (follow-up to #433)

- `.gitleaks.toml` (v1.1.0 -> v1.3.0) — the `vek-db-password` and `vek-jwt-secret`
  rules evaluated `entropy` against the **whole `name=value` match**, so the
  variable name diluted the score and a weak real credential slipped under the
  threshold (`entropy=3.5`/`3.0`). Measured: **0 of 5** weak credentials
  (a `DB_PASSWORD` set to a common dictionary word, etc.) were detected. Both
  rules now capture the **value** in group 1 via `secretGroup = 1` and carry
  **no entropy floor at all**. An entropy floor is a false-negative in disguise:
  even a low floor of 2.0 drops a non-repeat weak secret such as `abababab`
  (Shannon entropy 1.0), while — measured on this repo's full history — removing
  the floor adds **zero** false positives, because the value char class already
  excludes code/template punctuation. Entropy measures randomness, not intent,
  and placeholders and weak passwords occupy the **same** band (a `password123`
  token at 3.278 outscores a real `Passw0rd` at 2.750), so the split is: recall
  in the rule, precision in the allowlist — never an entropy threshold.
- The `vek-db-password` value char class also excludes shell/template/code
  punctuation (`$ { } ( ) , .`) so the rule matches a literal `KEY=secret` but
  no longer false-positives on code that *reads* a secret (`os.getenv(`,
  `os.getcwd()`, `${DB_PASS}`). Trade: a password containing a dot is not
  matched — accepted, because every code-reference false-positive vanishes.
- A rule-scoped `[rules.allowlist]` exempts three documented non-credentials by
  form or exact path: the AWS Secrets Manager **reference URI** shape, tested
  against the extracted value (`regexTarget = "secret"`) and **anchored `^…$`**
  so a real password that merely *ends* in such a URI is not swallowed; plus a
  CI build-log capture and a test fixture, each **path-anchored (`$`)** so a
  suffixed sibling (`…​.bak`) stays scanned. It is deliberately **not** a broad
  `docs/insights/` path allowlist, because a sibling doc still holds a real
  credential that must keep firing.
- `tests/test-gitleaks-config.sh` (new) — a TDD contract for the config, run
  against the real gitleaks binary: a **canary** (an armed fixture yielding 0
  findings fails the test — the gate must never be decorative), recall on weak
  real credentials, a **no-entropy-floor** assertion (low-entropy credentials
  still fire), precision on documented placeholders, an anti-over-suppression
  trap (a real secret glued to a placeholder still fires), and an AWS-URI
  anti-substring-bypass pair. The helper fails hard on a scanner error (never
  masking a crash as zero findings), compares the **complete** extracted secret
  (no prefix free-riding), cleans fixtures via an `EXIT`/`RETURN` trap, and
  treats a missing `gitleaks` binary as a failure, not a skip. Full-history
  findings dropped from 93 to the residue that is a **genuine** credential
  requiring rotation.

### Added — `live-session-continuity-recovery` skill

- `skills/live-session-continuity-recovery/SKILL.md` reconstructs the exact active thread with source-coverage and freshness attestation, correction-aware claim provenance, explicit-versus-inferred goals, bounded review, and one read-only OODA next action or HITL. It composes adjacent skills without a transcript parser, write-capable default, automatic session enumeration, or new adapter.
- Training refinement: seven items / 1,800 characters are best-effort targets, not a hard cap (live output reached 1,975; manual correction reached 1,455). Count before sending where the host permits without persistence; preserve blocker status, report overflow, and label expanded reviews rather than omit material facts. Internal session handles remain private; only currently authorized non-sensitive record labels may disambiguate status, and the next action stays atomic.
- Training refinement: evidence-gated objective qualifiers, steps/feedback, and read-only peer-WIP boundaries without changing the canonical hierarchy.

### Added — `wacli-operations` concierge + delegated helper (#419)

- `skills/wacli-concierge/SKILL.md` v0.2.1 — model-triggered operational knowledge for
  named accounts, resilient pairing, bounded sync, state-based diagnosis, store hazards,
  locks, count-vs-listable behavior, app-state degradation, and consent-gated mutations.
  Detailed operations and the Forge/33Q/type/naming decision move behind progressive-
  disclosure references, keeping the loaded skill below the strict size ceiling.
- `agents/wacli-delegate.md` v0.2.0 (soul-name **Iris**) — context-isolated helper for
  any capability-detected wacli operation on one named linked account. Research/search is one
  function among diagnosis, sync/export, interactive pairing coordination, and approval-gated
  outward/destructive operations. Exact operator approval binds account, action, targets, and
  payload digest to one non-retried attempt. This is behavioral policy, not a global exactly-once
  guarantee without an external nonce ledger. Returns one compact, redacted JSON envelope; raw
  wacli payloads and personal content stay outside the parent context.
- Architecture: skill + subagent wins. An inline command provides no context boundary; a
  bespoke MCP server is deferred until a real multi-client, protocol, subscription, or native-
  upstream need exists. The existing plugin remains the distribution container.
- Corrections from review: cross-platform install fallback; separate `accounts add` and
  `--no-auth`; explicit local versus live `doctor` semantics; read-only SQLite requirement;
  narrow follow-sync delegation; existing-store backup/approval gate; positive/negative
  activation cases. The count-with-empty-list observation remains explicitly unresolved.
- Second review round (DIY code review, PR #418): `agents/fixtures/fake-wacli-stub.sh` now parses
  the documented `--account ACCOUNT --read-only --json ...` global-flag order before selecting
  `CMD` (previously misclassified `--read-only`/`--json` as an unknown command), and fails nonzero
  instead of silently exiting 0 on an unsupported `auth`/`messages` subcommand or an unrecognized
  `messages search` flag. `tests/test-wacli-delegate-contract.sh` gained an existence assertion for
  `agents/WACLI-DELEGATE-EVAL-REPORT.md` (referenced by its own header) plus the new negative-path
  and global-flag-order stub assertions. `agents/WACLI-DELEGATE-EVAL-REPORT.md` case 6's label and
  its Strengths section no longer claim Gate 3 authority provenance or an expired-plan refusal path
  were verified when neither was.
- Third review round (bot findings on PR #418, head `684f4e6`): `agents/wacli-delegate.md` v0.2.0
  adds Execute **gate 6 (parameter binding)** — before the command, the delegate recomputes
  `sha256(<unmasked target>)`/`sha256(<raw payload>)` from the actual `parameters` and refuses
  (`PLAN_MISMATCH`) unless they equal the approved plan's `target_digest`/`payload_digest`; an
  intact, approved plan no longer authorizes a swapped recipient or payload. The golden vector now
  documents its raw synthetic target/payload and `tests/test-wacli-delegate-contract.sh` §3b pins the
  recomputation rule. `accounts remove` is classified as a destructive local mutation (skill
  v0.2.1 + delegate); the skill routes delegation through the canonical `delegate-governance`
  entry point and states its degraded mode on hosts without the companion agent. Test harness: 5-field
  script headers, `mktemp` + `trap … EXIT` temp files (explicitly not `set -e` — assertion harness
  precedent); fake stub escapes interpolated error values and rejects surplus arguments after
  `doctor --connect` / `auth status`.
  Copilot round on the same head: `--store` and any companion SQLite query are operator-only
  (never run by the concierge's `wacli:*` path or the delegate); admission gets a new-account
  exception so `accounts add` probes `accounts list` instead of a not-yet-existing account.

### Added — `session-catalog`: read-only catalog of past AI-harness sessions

New skill `skills/session-catalog/` with a stdlib-only reader
(`scripts/session_catalog.py`). It builds one normalized, private index of historical
sessions from Claude Code (CLI, Desktop, Cowork), Codex (CLI and app), omp, prime-agent,
Gemini CLI, Antigravity and agy, and from ChatGPT/claude.ai data exports. From that index
it can stream topic-scoped, redacted text.

- **Two capabilities, one ships.** Read-only catalog/import ships. Live
  attach/adopt/resume of a running session is documented as a future, separately gated
  capability and is not implemented.
- **Fail-closed matrix per store.** Each store gets a status (`supported` /
  `unavailable` / `unverified`) with its reason, an account fingerprint and a receipt.
  Unknown record types or versions are quarantined as metadata, never guessed. Exit
  codes separate `complete` (0), `partial` (3), `unsupported` (4) and `blocked` (5).
- **Privacy at ingestion.** It strips control envelopes, hidden reasoning, tool
  arguments and attachments, and redacts secrets and PII before text reaches any output.
  Probable credentials become value-free security findings. The index holds pointers and
  opaque HMAC ids, never message text. Output goes to 0700/0600 files outside any git
  repo, under a per-root lock. The reader makes no network calls and never opens SQLite.
- **Containment bound to the opened file (v0.2.0, after the independent security
  review).** Sources are reached from the declared home through directory descriptors,
  opening every component `O_NOFOLLOW`. A store root that is, or passes through, a
  symlink is refused. Each open is checked with `fstat` against the `(device, inode)`
  recorded while listing, and hard-linked sources are refused. Output roots and the
  findings path are canonicalized: a git work tree reached through an ancestor alias,
  anything at or below a temp root, or the skill directory is refused, and the `--allow-git-output` override is
  removed. Redaction now also masks token-shaped secrets split across fields or messages
  and quoted secrets with spaces. Record types and suspicious tool names leave only as
  digests. Claude/Codex/pi records without a verified version, and invalid UTF-8 in
  exports, are quarantined. `--max-*` limits must be positive, and `--max-records` covers
  exports. Exports stream one conversation at a time, each export gets its own opaque
  identity. "Past session" is now an explicit contract: no change within the horizon
  (24 h by default). Open file handles are not inspected, so a transcript an idle process
  still holds open is read up to its last complete record, and a truncated tail is
  quarantined. SKILL.md and every receipt (`past_session_contract`) state this. A closed
  stdout ends `extract` as `partial` with its receipt, one unreadable
  store file marks only that store, and the receipt records the tool version, schema and
  commit/dirty state.
- **Outputs never land on inputs; scope is mandatory and minimal (bot round).** An output
  root that overlaps a store root, a harness metadata file or a supplied export is
  refused, and so is a `--security-findings` file that is or lies inside one; before this,
  either would have been rename-replaced. An unmarked output root that already holds
  output-named files is refused. `index` now requires `--project`/`--mention` like
  `extract`. With `--surface`, stores outside the scope are never built, so their account
  metadata is never read. Exports must be one top-level JSON array, and every decoded
  element is held to `--max-record-bytes`. Whole-document Gemini recordings count against
  `--max-records`, and `index` streams its rows instead of holding them. `/root` and the
  configured `--home` are redacted like `/Users/*` and `/home/*`. The one-run lock is now a
  kernel `flock`, released when the holder dies, so there is no stale-lock race.
  `--security-findings` may not name the output root's own control files, an invalid
  `--mention`/`--grep` regex is a usage error before anything is prepared, and a ChatGPT
  conversation whose `current_node` does not walk to the root (missing, dangling parent,
  self- or longer cycle) is quarantined. Output and control files (lock, receipt, index,
  quarantine, key, marker, findings) must be regular, singly-linked and owned by the user,
  so a hard-linked `.lock` can no longer be truncated. The process home is refused like
  `--home`. `--max-files` stops discovery itself, and a Gemini JSONL recording without its
  header is quarantined instead of being named after the file. A findings path that aliases
  a control file by case or identity, or names an existing directory, is refused before
  anything is read. Credential-shaped session ids are stored as opaque digests. A relative
  `--project` resolves against the working directory. Each directory listing is read only
  up to a bound derived from the remaining `--max-files` budget (ceiling 100 000), so one
  huge directory is never materialized; exceeding it quarantines `directory-entry-cap`.
  A transcript `cwd` that is present but not a non-empty string quarantines its record
  (`malformed-field:cwd`); on a Codex or pi session header it quarantines the whole
  session, and after a malformed Codex `turn_context` later items belong to no project.
  An absent `cwd` behaves as before, and a
  conversation whose loader fails is quarantined alone while the rest of its export is read.
  An assignment-shaped tool name (`password=…`) is screened before its delimiters are
  stripped and becomes an opaque digest. An `--export` outside `--surface` is refused
  (exit 2) before its path is stat'ed, and opaque-store samples (`.pb`/`.data`) changed
  after the high-water mark are deferred instead of opened. The suite's touched-path check
  accepts the ancestor probes of a temp root that does not exist (Linux).
- **Proof.** `tests/test-session-catalog.sh` builds generated synthetic fixtures for
  every adapter. It adds adversarial redaction cases, symlink, root-symlink and
  hard-link escapes, swap-after-walk races, output-alias/temp/findings refusals,
  outputs landing on inputs, oversized, binary, invalid-UTF-8 and non-array exports, a
  hostile zip, caps, the flock lock, closed-pipe and no-socket checks, a pinned past-session
  contract (an idle writer holding an old transcript open), and a gitleaks-style scan of
  every output. An instrumentation pass records
  every path the reader opens, stats or writes during stores/index/extract, and asserts
  that each stays inside the fixture roots and the output dir, with every source open
  `O_NOFOLLOW`. Doc-vs-CLI exit-code/version checks and source immutability are also
  covered. It is macOS-exercised; Linux is expected to work but untested.

### Added
- `skills/tutorial-forge/SKILL.md` (v0.1.0) — forge de tutoriais multi-capítulo parametrizáveis (analogias-first, leigo-friendly)
- `skills/source-curator/SKILL.md` (v0.1.0) — curadoria adversarial de fontes NotebookLM (A/B/C/D grading, baseline-aware invariant)
- `skills/notebooklm-artifact-orchestrator/SKILL.md` (v0.1.0) — orquestração de 6 studio artifacts por notebook (contrato verificado contra `nlm 0.15.3`)
- `agents/tutorial-specialist.md` (v0.3.0) — agente orquestrador parametrizável que despacha 4 subagentes separados por `role=` (pesquisador-critico, redator-tutor, revisor-pedagogico, produtor-multimidia), cada um via `delegate-governance` e o schema `Task` (`subagent_type`/`description`/`prompt`); ramo file-only para `markdown`/`html`; Phase 0 cria ou exige um notebook por capítulo; ingere o `tutorial.md` aprovado antes dos artefatos
- `protocols/tutorial-delegation.md` (v0.2.0) — contrato de 3 handoffs estritos (Pesquisador → Redator → Revisor) com JSON schemas e validação; `excerpt` e títulos seguem `language`
- Rodada de review: `source-curator` passa o payload como dado (`payload=$(<file)`), nunca como código de shell; emite `ledger.json` (Handoff 1) com `ledger_out=`; dedup semântico com `Task`. Quiz usa `--difficulty` inteiro 1-5.

### Added — `instrument-self-heal-relay` (Iatros): try-catch-to-AI-harness, hardened v2

Novo par skill+comando `instrument-self-heal-relay` e agente `self-heal-relay-engineer`
para instrumentar/portar qualquer script (bash, python, node e outras linguagens) no
modelo `self-heal-relay`: falha inesperada -> log redigido + prompt UNTRUSTED -> pool de
harness de IA -> o agente PROPOE o reparo, o humano revisa. `docs/self-heal-relay.md`
reescrito (v2) e sanitizado (citacao privada removida).

Endurecimento medido sobre o v1: (D1) sem `set -E` a trap ERR nao dispara dentro de
funcoes; (D2) sem guarda de reentrancia; (D3) fallback com despacho duplo e stderr
engolido; (D4) log sem redacao enviado a terceiro e via argv; (D5) despacho sincrono
bloqueia hooks/cron; (D6) abort por `set -u` nunca dispara ERR (a doc antiga afirmava o
contrario). Inclui tabela unica de harness (`harnesses.json`, so verificados na cadeia
padrao), renderer `skills/instrument-self-heal-relay/bin/self-heal-relay-render` (`--verify` detecta drift), modos
relay/seed, tier propose/apply e 231 assercoes hermeticas (bash 3.2 + moderno, python, node).
Os 4 adotantes existentes continuam no bloco v1 (follow-up gated).

### Added — `harness-concierge` skill + `bin/harness-mcp-sync` executor + harness registry

- `harnesses/<id>.yaml` (new, 38 files) + `harnesses/README.md` (registry contract v1): data-only
  facts per AI-coding harness — detect, MCP config path, format, key path, entry style, transports,
  header/env/disable support, CLI add/list/remove, extension surfaces, update command, docs URL,
  `last_verified`, `confidence`. Low-confidence or `skip_reason` entries are plan-only.
- `bin/harness-mcp-sync` (new; Python 3.11 stdlib + PyYAML): one vendor-neutral MCP SSOT →
  every harness's native file. Modes explain · inventory · doctor · plan · apply · verify ·
  restore · resolve · update. Dry-run by default, timestamped backups, atomic write + chmod 600, parse-back
  validation with auto-restore, idempotent, ownership manifest in the state dir (no marker keys in
  harness files), conflict on unmanaged same-name entries (`--adopt`), legacy removal only via
  SSOT `replaces`, surgical TOML edits, fail-closed refusal of every write/restore into a git-visible
  (tracked / untracked-unignored) file unless `--allow-git-visible` (then secret-carrying servers are still refused), refusal on comment-bearing JSONC/YAML, secret masking in every output. Pluggable `--resolver` for vault references.
  Config + manifest atomicity via a salted, MAC'd write-ahead intent journal with reconcile on the
  next run, an exclusive run lock, and `resolve` as the operator escape; threat model and design in
  `docs/harness-mcp-sync-threat-model.md`.
- `templates/harness-mcp-sync/ssot.schema.json` + `ssot.example.json` (placeholders only).
- `bin/tests/harness-mcp-sync.test.sh` (+ `harness-mcp-sync.crash.py` crash injection): temp-HOME
  fixtures; never touches real configs.
- `skills/harness-concierge/` (new; soul-name Dragoman, named by `anima`): knowledge + routing skill
  over the registry and executor; sibling of `claude-code-concierge`, which now hands non-Claude
  harness MCP questions to it.

### Added — morning-briefing v1.9.0 recap progress-bar + `$risks` section

- `skills/morning-briefing/SKILL.md` (`prompt_version` `1.8.1` → `1.9.0`, MINOR) —
  adds an always-on ASCII progress bar to recap-mode `## 4. $execution_metrics` for
  the two probe-measured metrics `prs_green` and `pr_agentic_convergence` only
  (`% Plan execution` / `% Principais completos` stay text, labelled `(LLM-estimated)`,
  no bar — a bar is a measured-denominator privilege, per new anti-pattern #30). Bar
  spec: `[####------]` 10 cells, glyphs `#`/`-`/`[`/`]`,
  `filled = 0 if pct==0 else max(1, floor(pct/10))`, state `GREEN ≥90 / WARN 60-89 /
  RED <60`, no emoji, no Unicode block, ANSI only in `console` under `[ -t 1 ]`, in `md`
  inside a fence. The human line always carries `<label> <TOKEN> <pct>% (<n>/<total>)`;
  `--format=json` carries the metrics as an `execution_metrics` array inside the single
  recap object (not a standalone document — the rest of the recap and Phase-5 `_meta` are
  preserved), each `{metric,numerator,denominator,pct,state,bar}` (a hole keeps its metric
  object with `state:"UNKNOWN"`, `bar:null`, `null` numerics — never a faked `0`) as the machine
  contract. Deterministic layer = a 12-row literal lookup table in the template (the
  LLM copies a row, never computes — `pct` is already materialized by R3), so same-state
  reruns are byte-reproducible; no bundled script. Adds a dedicated recap `$risks` section
  (§12; old §12-16 renumbered to §13-17), a Phase 3b.6 bar spec + degradation/diagnostic
  block, anti-patterns #30/#31, 7 edge cases, and new localizable bundle keys in
  `translations/en-us.yml` + `translations/pt-br.yml` (state tokens / json keys / metric
  ids / glyphs stay en-US PRESERVE-class). recap-only; no new flag; `triggers`/`evals`
  unchanged. Self-heal M.O. is **N/A por artefato** (declarative skill, no `scripts/` dir).
  Per the council-of-MoE Design Decision Record. `cycles_completed:0` +
  `promotion_eligible:false` kept (ADR-017 R1 reset is a no-op).

### Added — `openrig-concierge` skill + `openrig-fleet-engineer` agent (#441)

- `skills/openrig-concierge/` (new; soul-name Navarch) — the front desk and guarded operator for
  [OpenRig](https://github.com/mvschwarz/openrig) (Apache-2.0), the local control plane that runs Claude
  Code and Codex seats as one rig. OpenRig 0.5.14 already ships about 78% of the needed knowledge as
  first-party context packs, so the skill **routes** to them with `rig context get <ref>` (33 refs, each
  resolved on 0.5.14) and copies none. It **owns** only the gap, in four references: `tiers.md` (T0–T3,
  every `rig` command classified by the asset it protects), `trust-gates.md` (Claude workspace trust,
  Claude project-MCP approval, Codex "Hooks need review": diagnose → least privilege → clear →
  pre-configure, with operator guardrails: native hook review only and never a hand-written
  `trusted_hash`, `deny` rather than `ask` for unattended seats, no secret access from seats, no trust by
  name/path/owner alone), `external-crew.md` (a crew on an arbitrary repo: starter choice, builtin
  `agent_ref` reuse from outside the install tree, one worktree per writing seat through member `cwd`
  (never `rig up --cwd`), a culture file that carries the project's own governance, checkout hygiene for
  projected files and managed blocks, the conduct loop from outside the rig, snapshot-first teardown)
  and `sources.md` (the fact ladder, the refresh procedure, naming traps). `CANON.md` records the 11
  decisions. Seven modes: explain, operate, heal, architect, crew, audit, anchor. Every cited `rig`
  command and flag was checked against `rig <cmd> --help` on 0.5.14. There are no scripts, so the skill
  is complete on the npm/Pi and `npx skills` surfaces, which carry skills only.
- `agents/openrig-fleet-engineer.md` (new) — a thin delegable persona (Claude git plugin only). It loads
  the skill through the Skill tool and resolves the references from the skill's base directory. At session
  start it instantiates a concrete agent ID instead of echoing the ID template.
- `skills/README.md` and `agents/README.md`: one inventory row each, plus the concierge family line.

### Fixed — `openrig-concierge`: hard STOP for external crews, plus verified OpenRig facts

The first real run of the skill and the `openrig-fleet-engineer` agent built a Claude crew on a private target
repo under `rig` 0.5.14 (cc75efdd). Review of the resulting guidance showed that no crew recipe for a target
repository (writing, reviewing or research) could yet be backed by evidence. This entry therefore carries one
hard stop plus only verified OpenRig facts; the isolation design is tracked in #453.

- **Stop: external crews are not supported.** External crews on a target repository (any seat, any role,
  attended or unattended) are not supported by this skill until the isolation design (#453) is validated: do
  not launch them. An already-running external-target crew is diagnosis-only; the one permitted action is
  containment teardown (`rig snapshot <rigId>`, then `rig down <rigId> --snapshot`, never `--delete`) on a rig
  the delegation names. The crew recipe is removed; `external-crew.md` is now the STOP with its reasons plus facts
  (`SKILL.md` §0 items 7–8 and its operate/heal modes, `CANON.md` C6, `external-crew.md` §0, the agent's prohibitions, `tiers.md` rule 4).
- **Retraction: never point a seat's `cwd` at a repository checkout.** OpenRig 0.5.14 unconditionally
  guidance-merges a managed block into `<cwd>/CLAUDE.md`, so launching modified a tracked file
  (`external-crew.md` §3, `CANON.md` C6, `SKILL.md` §0 item 5, the agent).
- **Culture delivery:** `culture_file` also resolves to a guidance merge; `startup.files` with
  `delivery_hint: send_text` delivers a culture without writing into the cwd (`external-crew.md` §4).
- **Command shapes (0.5.14).** `rig snapshot`, `snapshot list`, `launch` and `restore` take the rig ID;
  `rig restore status` needs `--rig <rigId>`; single-node `rig launch --plan` is rejected; outside a seat,
  `rig queue create` needs an honest external `OPENRIG_SESSION_NAME` label; `rig queue handoff` needs `--body`,
  with the evidence reference inside it; outside-seat `rig send` carries no sender identity, so sign the body;
  `--wait-for-idle --verify` is not a turn boundary (`tiers.md`, `external-crew.md` §8 and §9, `CANON.md` C7).
- **Stopped-rig relaunch.** `rig up <name> --existing` can fail after a fresh seat launch, and `rig up <spec>`
  with a stopped rig's name creates a second same-name rig. Relaunch under a new name and address rigs by ID
  (`external-crew.md` §6).
- **Readiness under a nesting terminal wrapper**: a seat is ready only when `startupStatus=ready`, `rig capture`
  shows the runtime at a prompt, and `rig ps --nodes --rig <rig>` activity is live (`external-crew.md` §7,
  `trust-gates.md` §1, the agent).

### Fixed — npm/Pi package now ships skill `scripts/` and `bin/` assets

`package.json` `files` listed only `skills/**/*.md`, so every skill whose procedure
calls a helper (`skills/*/scripts/**`, `skills/*/bin/**`) arrived broken on the npm/Pi
surface while working from the git-marketplace Claude plugin. Eight skills were
affected: `agentic-session-harness`, `bot-finding-arbiter`,
`decompose-abstract-to-measurable`, `goal-recovery`, `ooda-loop`, `session-reentry`,
`system-health-responder`, `transcript-corrector`.

- **Added** the asset globs `skills/*/scripts/**` and `skills/*/bin/**`. They exclude
  `__pycache__/`, `*.pyc`, nested `tests/` or `fixtures/` directories, and test scripts
  named `*-test.*`, `*_test.*`, `test_*` or `test-*`.
- **Added** the runtime assets the shipped helpers read or source, as explicit narrow
  paths:
  - `agentic-session-harness/hooks/lib.sh`, sourced by `bin/agentic-reindex` and
    `bin/agentic-decide`.
  - `ooda-loop/templates/*.json`, the schemas `bin/validate_intake_contract.py`
    validates against.
  - `goal-recovery/templates/*.json`, `decompose-abstract-to-measurable/templates/*.json`
    and `decompose-abstract-to-measurable/examples/*.json`, the contract schemas and
    inputs named in those skills' procedures.
- **Narrowed out** two skills that cannot run from the package without a redesign. Their
  `SKILL.md` files still ship, as before.
  - `system-health-responder/bin/**`: the responder needs a machine-local, macOS/launchd
    collector that uses user-scope absolute paths, and 3 of its 5 `bin/` files are test
    suites (#446).
  - `transcript-corrector/scripts/**`: the pipeline needs catalogs that hold an
    organisation-specific roster of personal names, and it writes its audit output into
    the package directory (#447).
- **Proof** from `npm pack --dry-run --json`, before → after: 159 → 191 entries, packed
  size 768,909 → 833,715 bytes, unpacked 2,027,976 → 2,239,508 bytes. The 32 added
  paths are 15 helpers, `hooks/lib.sh` and 16 JSON schemas or examples. All are text
  files, the pack contains no test, fixture, cache or binary file, and nothing was
  removed. On a clean `npm install <tgz>`, all 15 helpers exit 0 on `--help` or a real
  invocation, and `gitleaks detect --no-git` over the extracted tarball finds no leaks.
- No contract change for the Claude plugin, which already ships the whole repository.

### Added — roadmap-tree-projector (durable roadmap N-Tree from a graph SSOT)

Jira/ADR/OpenSpec/Linear store the roadmap NODES (content) but nothing stored the
dependency EDGES between them, the computed graph STATUS, or the analysis LENSES
(SWOT/RACI/Eisenhower/DoR/DoD) — so every recap re-drew them in prose that dies on
context compaction. This adds the missing SSOT + its projector, forged via
`agentic-tool-forge` (type=skill+command):

- `orchestration/roadmap.yaml` — durable, versioned graph SSOT. Nodes carry
  POINTERS (`ref:` — Jira key · PR# · session-key), never copied content (DRY).
  Seed ships GENERIC/REDACTED examples (public repo — privacy guard).
- `skills/roadmap-tree-projector/` — HYBRID skill: a deterministic
  `scripts/project_roadmap.py` (self-locate → validate → cycle-detect → topo-sort
  → render tree + lens; non-zero exit on FAIL, CI-gateable) + a cognitive layer
  (classify ambiguous status, suggest missing edges). WORLD-AWARE: resolves each
  node's ticket-manager/home by its world; never writes orchestration into a
  client repo. Follows `eko-executable-scripts`. 32 tests green
  (`scripts/test_project_roadmap.py`).

### Fixed — roadmap-tree-projector review round (PR #439)

Addresses coderabbit/copilot/codex threads before merge. P1 (silent-wrong):
validate `parents` so a typo'd parent errors instead of silently dropping the
node; fold measured status into the `--json` envelope (`effective_status`);
non-zero exit on unknown `--lens`/bad parent so CI cannot read success on a
broken projection; correct the parse contract (PyYAML required, no faked
fallback — anti-theater); route the status probe by `ref.manager` with the
node's world as the default. P2: reject duplicate YAML keys (PyYAML last-wins
→ hard stop); require node `title`; list `roadmap-tree-projector` in
`skills/README.md`. A second re-review round (the rebase re-triggered a full
review) added: parent-hierarchy CYCLE detection (an edge-only cycle check let a
`parents` cycle pass `--check` then RecursionError at render); `resolve_probe_manager`
now reads the roadmap's OWN `worlds.<name>.ticket_manager` so an added/extended
world routes correctly instead of emitting `null`; a non-list `nodes` / non-mapping
node is now a clean validation error (was an uncaught traceback with no JSON
failure envelope); dependency EDGES are rendered explicitly in the human view
(were only folded into the topo order); the Jira probe uses the positional
`acli jira workitem view <KEY>` (the `--key` flag does not exist) and the GitHub
probe passes `-R <ref.repo>`. Tests 11 → 24 → 32.
- `commands/roadmap-tree.md` — the `/roadmap-tree` human entry point.

### Fixed — Step 9 resolve o metodo de merge; Step 12 deixa de destruir trabalho

Superficies prescritivas em `rules/`, `skills/`, `protocols/` e `docs/`
mandavam comandos git que falham ou destroem trabalho — o mesmo procedimento
de cleanup e a mesma escolha de merge existiam em varias copias divergentes,
algumas oferecendo `rm -rf`, que ignora toda checagem do git.

Agora ha UM procedimento guardado e as demais copias delegam a ele. O conjunto
exato de arquivos tocados e o diff/historico deste PR — nao um numero fixo
aqui, que envelheceria a cada rodada de revisao. O que NAO envelhece e a
garantia: `tests/governance/test-no-destructive-git-prescriptions.sh` reprova
qualquer reintroducao, e roda dentro do `validate-plugin`.

Cada correcao abaixo tem contraprova executada.

- **Step 9 — metodo de merge resolvido, nao fixo.** O `--merge` incondicional
  contrariava os 4 repos do inventario que declaram squash. Agora resolve por
  autoridade LOCAL do repo (declaracao explicita > default), cobre os TRES
  metodos e e **fail-closed** quando o metodo declarado esta desabilitado.
- **Capacidade efetiva, nao so a flag do repo.** `required_linear_history` faz o
  GitHub rejeitar merge commit mesmo com `allow_merge_commit=true`. O gate agora
  consulta rulesets **e** branch protection classica, pagina o endpoint
  (`--paginate --slurp` + `add`) e codifica bases com barra (`release/1.0` cru
  devolvia `[]` com exit 0 — falha ABERTA).
- **Step 12 — todas as guardas antes de qualquer remocao.** PR `MERGED`; worktree
  resolvido pelo REGISTRO a partir de `headRefName` (havia TRES convencoes de
  path incompativeis); `status -uall --ignored` (o `--porcelain` puro omite
  ignorados, e o remove apagaria um `.env` de outra sessao); e ponta atual ==
  `headRefOid` (ancestralidade contaria os commits originais apos squash e
  reprovaria todo cleanup legitimo).
- **`git worktree remove --force` proibido** — destroi WIP nao commitado sem
  aviso. Worktree sujo e fail-closed, nao obstaculo a forcar.
- **Delecao da branch local vira ATOMICA** — `git update-ref -d "refs/heads/$B"
  "$MERGED_OID"`. `git branch -d` RECUSA apos squash/rebase (a ponta deixa de ser
  ancestral da base), mas `-D` tambem nao serve: entre a checagem `MERGED` e a
  execucao outra sessao pode avancar a branch, e `-D` apaga mesmo nao-mesclada.
  A forma com expected-OID FALHA em vez de destruir o commit alheio.
- **Base nunca fixa em `main`**: Steps 3/6/10 resolvem e persistem `BASE_REF`
  (variavel de shell nao sobrevive entre steps).
- **Reviewer indisponivel deixa de ser dispensa de revisao.** Qodo virou fallback
  de verdade (so quando o primario falha) e "ambos indisponiveis" e ESTADO
  BLOQUEANTE ate a passagem DIY ser executada e divulgada no corpo do PR.
- **Comandos de CLI inexistentes removidos** das tres regras: `cr review --plain`,
  `--type uncommitted|all` e `qodo --ci -y` nao existem mais (verificado no
  `--help`); substituidos pelas flags reais.
- **Fail-opens de shell** fechados: sob `set -e`, `V=$(cat inexistente)` aborta e
  torna os fallbacks inalcancaveis; `cmd; RC=$?` aborta no status legitimo 2; e
  `read ... <<<"$(cmd)"` mascara a falha do comando com campos vazios.

### Fixed — `.gitleaks.toml` false-positive gate on `main` (v1.0.0 → v1.1.0)

- The **scheduled** `Supply-Chain Sentinel` gitleaks job had been failing on `main`
  every day (3 of 3 `schedule` runs: 2026-09-16/17/18) while **all 22** `push` /
  `pull_request` runs passed. Cause: the scheduled scan walks full history
  (`git log -p -U0 --full-history --all`, 601 commits) and so reaches commit
  `20df6d93` (2026-02-23), which a push-scoped incremental scan never sees. The 2
  findings were **documentation placeholders**, not secrets — the literal value
  `your_app_password` in `mcp-tools/maos-mcp-hub/.env.example:13` and
  `mcp-tools/maos-mcp-hub/README.md:94`, matched by rule `vek-bitbucket-app-password`
  (whose regex accepts any 8+ non-`$` characters). A red gate that cannot be fixed by
  any commit trains contributors to ignore the one secret-scanning gate the repo has.
- Fix: a **narrow placeholder allowlist** on the global `[allowlist]`, matching only
  the exact documented Bitbucket app-password placeholder lines whose value is literally
  `your_app_password` / `your_app_password_here` — the two proven false positives.
  Chosen over a `.gitleaksignore` fingerprint because a fingerprint ignores a specific
  *location* (`file:rule:startLine`), so it says nothing about the value and would keep
  suppressing that line even if a real secret later replaced the placeholder there;
  this allowlist instead keys on the placeholder *value*, so the exemption evaporates
  the moment the value stops being the documented placeholder. Deliberately NOT
  broadened to arbitrary value shapes (`<…>`, `{{…}}`, `changeme`, `x{8,}`): those occur
  in real weak credentials, and a global exemption for them would silently hide an
  actual leak.
- The allowlist uses `regexTarget = "line"` and is anchored to the whole source
  line (`^…$`), so it exempts only the exact documented Bitbucket app-password
  placeholder lines (bare `KEY=value`, JSON `"KEY": "value",`, and commented
  `# KEY=value_here`) whose value is literally `your_app_password` /
  `your_app_password_here`. Line-anchoring (rather than anchoring the rule
  *match*) is deliberate: a rule match can truncate at a quote, so a
  `$`-anchored match target would still fire on `=your_app_password'REALSECRET'`
  and hide the trailing secret. Testing the entire line means any extra content
  breaks the anchor and the credential stays detectable — verified by control
  tests: a real `BITBUCKET_APP_PASSWORD` value, a value glued/quoted after the
  placeholder, and `changeme` on a Spring or Quarkus datasource password key are
  all still detected, while the finding set is **identical with the allowlist
  present vs. removed** for every real value (the exemption adds no suppression
  beyond the documented placeholder lines).

### Added — Kiro install path + co-habitation/compatibility doc

- `docs/kiro-cohabitation.md` (new) — how MAOS installs on the Kiro family
  (`kiro-cli`, Kiro IDE, Kiro Crew) **alongside** Claude Code on the same machine,
  and an honest account of what ports and what does not (verified on
  `kiro-cli 2.22.0`). Every change is ADDITIVE — nothing under `~/.claude/**` or any
  other harness path is removed, renamed or degraded. Documents Kiro's TWO
  independent skill loaders (`~/.kiro/skills` for kiro-cli + IDE default agent;
  `skills.extra_paths` for Kiro Crew), the single valid agent id `kiro-cli` (`kiro`
  /`kiro-ide`/`kiro-crew` are invalid and write zero files), governance-hook porting
  (**6 of 8 MAOS hook classes port**; only context-compaction governance
  `PreCompact`/`PostCompact` is genuinely lost — Kiro 2.22.0 has no compaction event),
  Kiro's stronger `permissions.yaml` deny layer — scoped to the **IDE + `kiro-cli`
  surfaces**, since Kiro Crew is governed by its own separate trust root and hardening
  `permissions.yaml` does **not** harden Crew — and the first-writer-wins name-masking
  hazard. `agents/` is stated as repository-only source (the skills CLI installs skills,
  not agents; Kiro's own custom-agent surface is JSON under `~/.kiro/agents/`). Powers is
  noted as an unverified target-only distribution surface, not a shipped one.
- `README.md` — new **Installation → Kiro (kiro-cli + Kiro IDE + Kiro Crew)**
  subsection: the two-step install (`npx skills add … -a kiro-cli`, then
  `kirocrew config set skills.extra_paths '["~/.kiro/skills"]'`), why two steps (two
  loaders, skills CLI reaches only one), one copy on disk / no clone, and a pointer to
  `docs/kiro-cohabitation.md`. `AGENTS.md` stays the vendor-neutral SSOT (no `KIRO.md`).
- `docs/multi-host-packaging.md` — the published `skills` agent id for Kiro was `-a kiro`,
  which the CLI **rejects** (`Invalid agents: kiro`) while writing **zero** files, so anyone
  following that line got a silent no-op. Corrected to `-a kiro-cli`, with the Kiro Crew
  second-loader step (`skills.extra_paths`) alongside it and a pointer to
  `docs/kiro-cohabitation.md`.

### Added — `self-heal-relay` pattern across 3 cross-language scripts + pattern doc

- `docs/self-heal-relay.md` (new) — pattern doc (NOT a skill) for the Anima-named
  `self-heal-relay` (soul-name "Phoenix"): on an UNEXPECTED fault a script captures a
  run log + an UNTRUSTED-labelled prompt, then relays the error to a harness-agnostic
  AI fallback chain (`kiro-cli → claude → codex → opencode → gemini → crush → amp`,
  most-qualified-first, each with its own headless syntax + a SCOPED never-trust-all
  tool set) for auto-repair. Cites `~/.kiro/steering/eko-executable-scripts.md` §prop-6
  as the upstream standard; reference impl `bin/kirocrew-extras`.
- `plugin-scripts/governance/worktree-gate.sh` — ported the pattern as a
  `trap self_heal ERR` handler. Fires ONLY on an unexpected fault (unbound var,
  `require_jq` fail, `source` fail); the intentional `exit 2` BLOCK verdict is never
  intercepted (ERR does not trip on a plain `exit 2`, plus a defensive re-exit-2
  guard). The runlog tee goes to STDERR only — the hook's JSON-RPC verdict is left
  uncorrupted.
- `bin/work-compass-aggregate.py` — `__main__` wrapped in `try/except` that RE-RAISES
  `SystemExit` (preserves the clean exit 0, argparse's exit-2 usage, and the exit-1
  route-miss) and relays ONLY on an uncaught `Exception`. Stdlib only
  (`subprocess`/`tempfile`).
- `bin/research-dossier-render.mjs` — `process.on('uncaughtException'/'unhandledRejection')`
  + a `main()` wrapper that relays the exit-2 IO/usage class; the exit-1 GATE-FAILURE
  verdict is guarded and NEVER relayed. Zero-dependency (Node builtins only).
- All three honour opt-out `MAOS_SELFHEAL=0` and order override `MAOS_AI_HARNESS`,
  and embed the run log as UNTRUSTED-labelled prompt data. Existing behavior, exit-code
  semantics, and stdout contracts preserved (`bin/tests/research-dossier.test.sh`:
  90 passed; `tests/validate-plugin.sh`: 0 errors / 0 warnings).

### Added — `sprint-carryover` skill + command (#429)

- `skills/sprint-carryover/SKILL.md` + `commands/sprint-carryover.md` (new) — relocate stranded open
  backlog from past/closed sprints into the active sprint: discover → present → (operator-gated) move
  → report. dry-run default ON; the MOVE is a HUMAN_DOMAIN bulk mutation of a shared tracker and is
  confirm-gated. Level-triggered/idempotent (re-derives from the tracker each pass, no stored queue);
  report table `ticket-id | Title/Description-slug | Old Sprint | New Sprint`; `--json` family
  envelope with `proposed`/`migrated`/`skipped`/`failed`. Composes `work-compass` for the discovery
  fan-out + identity seed; sprint/owner enrichment and pagination are the skill's own tracker-native
  query. EN+PT triggers; capability-detected (MCP first, then `gh`/`acli`/`jira` CLI).

### Fixed — `morning-briefing` v1.8.1: default-scope worktree leakage (PR #422)

- `skills/morning-briefing/SKILL.md` — the default `--scope=current` briefing was
  unconditionally scanning sibling worktrees' content (`git worktree list` +
  per-worktree `git status --short`), silently exposing another agentic
  session's/agent's uncommitted work without operator awareness. Phase 1's
  default now enumerates worktree paths/count only; per-worktree content
  scanning moved to the explicit `--scope=sideways` case (Phase 2.5), and the
  Phase 3 `$state_detail` template no longer renders sibling paths under the
  default scope.
- Same PR, pre-merge bot-review round: fixed 4 correctness bugs in the new
  `sideways` scan block (non-portable `head -N`, `--breadth=all` crashing
  `head`/`gh --limit`, the current worktree not excluded from sideways
  enumeration, and whitespace-unsafe word-splitting on worktree paths).

### Added — `morning-briefing` command card (#403, review-hardened #404)

- `commands/morning-briefing.md` (new) — thin command surface for the existing
  `skills/morning-briefing` skill, closing the gap where the skill loaded
  model-side but `/morning-briefing` resolved to nothing (skill ≠ command).
  Card pattern per `commands/quiesce.md`; flags documented from the skill's own
  interface (`--mode` · `--scope` verb family + modifiers · `--lang` ·
  `--clipboard` · `--save [path?]` + `--save-overwrite` + no-save default).

### Added — DIMG v4 uniform cascade (operator refinement same-day, 5th iteration)

- Cascata uniforme em todos os tiers: dev/hml = barra → GO, senão
debate→council→HITL; ppe debate sempre; prd cadeia completa sempre +
verificador. Substitui o global floor (redundante — dev agora tem cascata
própria). Economic stop embutido nos estágios.

### Added — DIMG v3 ladder (operator refinement same-day, 4th iteration)

- Cascata por tier: global floor <85% → HITL direto; dev ≥85% GO; hml ≥90% GO
  (senão debate→council→HITL); ppe debate obrigatório sempre + ≥95% GO (senão
  council→HITL); prd cadeia completa sempre + verificador independente + ≥99%
  GO (senão HITL). Harmonized from operator notation (removed ambiguous
  duplicated bar token; kept global floor from prior iteration).

### Added — DIMG confidence floor (operator refinement same-day)

- Confidence ladder completo: <85% → HITL direto (sem council); 85% ≤ conf <
  tier bar → debate/converge/council (persiste → HITL); ≥ tier bar → authorize
  (+ gates do tier). Fecha a árvore de decisão do DIMG.

### Added — DIMG branch-tier ranking (operator refinement same-day)

- Tier bars for unattended merge authorization: dev ≥85% · homolog ≥90% ·
  pre-prod ≥95% (+council) · production ≥99% (+council + independent verifier;
  99% cannot be self-declared — external evidence mandatory). GitHub branch
  protections remain the hard floor at every tier; non-merge absolutes
  (secrets, destructive non-merge, HUMAN_DOMAIN) stay outside the calculus.

### Added — Dual-Impact Merge Gate (DIMG) on autonomous merge decisions

- Operator directive 2026-08-26: unattended `--auto-merge=authorized` decisions
  must run the DIMG — impact-of-MERGE (6M/Ishikawa/SWOT/blast-radius) +
  impact-of-NOT-merge (stale drift/security debt/review fatigue); Cat A (routine)
  authorizes at ≥90% certainty; Cat B (CI/infra) requires ≥90% + mandatory
  council; doubt → debate/converge/council → HITL fallback. ⛔ absolutes
  (protected branches, secrets, prod, HUMAN_DOMAIN) never enter the calculus.
  Applied to `skills/quiesce` (SSOT) + `skills/auto-pilot` (L3-extended).

### Docs — skills/README.md full inventory refresh (86 skills + dependency graph)

- `skills/README.md` regenerated from frontmatter `description` of all 86 skills
  (was stale at ~22 entries). Adds name-cluster family map (agentic-tool lifecycle ·
  session lifecycle · concierge routing · governance/convergence · loops/recovery ·
  founder journey) + mermaid inter-dependency graph of the core families (edges from
  `maos:` refs, `[[wikilinks]]`, `skills/` path refs in SKILL.md bodies).
  Driven by operator inventory/quiesce round (eko-engram PDCA #41).

### Added — `session-to-vault` skill (Fonógrafo): vault-agnostic session export + cast

- `skills/session-to-vault/SKILL.md` (new, v0.1.0) — preserves an agent session's
  history as a durable, dated, tagged note in **any** markdown/Obsidian vault, and
  can additionally **cast** that record into a medium a human can see. Promoted from
  a personal-vault protocol and generalized: `--vault-path` and `--placement` are
  parameters, so no vault path, folder taxonomy, or project slug is hardcoded
  (Layer Purity — the engine ships here, the vault-specific routing stays in the
  consuming vault as configuration).
- **New axis `--cast-to`** (`markdown` · `html` · `diagram` · `slides` ·
  `one-pager` · `notebooklm` · `artifact`), orthogonal to `--placement` (WHERE),
  `--format` (HOW MUCH) and `--style` (REGISTER) — `--format=digest
  --cast-to=slides` is a distinct request, so medium is not folded into format.
  Default `none`: a cast is opt-in, and the note remains the authoritative record.
- **Cast-only mode** — when the source is an already-saved note the run is
  **0 · 1 · 7 · 8** (skipping 2→6), so a previously saved export can be re-cast (e.g. into a
  diagram) without the original transcript. Staging the note is deliberately skipped:
  it is the *input*, and re-staging would put it back on the commit path. With
  `--cast-to=none` it is an explicit no-op; it never rewrites the note.
- **Fail-closed disclosure gate — bound to the resolved *sink class*, never to a name
  list.** A medium that publishes to a third-party service is opt-in **by name**, and
  `--cast-to=auto` may resolve only to `markdown`/`html`/`diagram`. Invariant:
  `auto_may_select ∩ external_media = ∅`. Crucially, `one-pager`'s class is
  *conditional* — `content-recast` may resolve its PDF producer to a local binary or a
  hosted service — so § Sink class is resolved, not assumed resolves the class per run
  and **fails closed to external** when it cannot. A disclosure cannot be un-sent.
- **Native casts escape source text** — a transcript is untrusted input; `<script>`,
  event handlers and network-capable URLs are rejected rather than rendered, because the
  secret scan looks for *credentials* and is therefore silent about *markup*.
- **`self` requires an exact host handle** — where sessions are concurrent, the
  most-recent transcript is routinely a different conversation, so § Source resolution
  makes `self` a hard error without exact correlation instead of exporting a neighbour.
- **§ Cast metadata** — `casts` frontmatter is completed at the end of phase 7, inside
  the staged set (cast-only mode uses a staged sidecar register, leaving the source note
  byte-identical); post-scan mutation is forbidden, so no committed byte is unscanned.
- **§ Sanitize Gate + § Stage-scan-commit** — the secret-scrub is not a positional
  phase but a gate standing between staging and *any* commit: the run stages **every**
  output (note and casts) in a private `0700` directory outside the vault, scans the
  **whole set**, and commits only if all of it is clean — local sinks first, external
  sinks last and one at a time. A missing scanner counts as a hit, and a hit discards
  staging so nothing was ever committed. **§ Two-phase contract** bounds this: the
  model presumes every output *can* be staged, but some external producers
  (`artifact`/`slides`) render server-side — scanning the input payload
  is not scanning the published artifact, since a producer may transform what it is
  given (`notebooklm` is NOT in this group — `content-recast` produces its
  source+prompt inline, no external renderer involved, so it stages like any local
  medium). An external medium is therefore admissible only if its producer offers both
  `render-to-staging` (complete output, no external side effect) and
  `publish-staged-bytes` (exactly those bytes); one that publishes on call is
  **excluded from the batch**, never published-unscanned. No external producer here
  declares both operations today, so external media cannot presently join an atomic
  batch — stated, not left implied. Per-artifact scan-then-write was rejected
  because it cannot deliver the abort it promises: once the note passed its own scan
  and was written, a later cast's hit arrives too late. Honest limit, stated in the
  skill: across *several* external sinks an earlier publication still stands if a
  later one fails — the contract is "nothing is published unless everything scanned
  clean", not "everything can be undone".
- **§ Producer availability** — `archify` (for `diagram`) and the host `Artifact`
  tool are **not** bundled with this repo; `auto` probes before selecting and falls
  back to a native medium while saying so, and an explicitly named unavailable
  medium is reported as an error rather than silently substituted. Probing is
  **transitive**: `content-recast` ships here but only *delegates* `slides`/
  `one-pager` to downstream renderers that are **not** bundled, so a present wrapper
  with an absent renderer yields handoff instructions rather than an artifact and is
  never recorded as a written cast (`notebooklm` is not in this group — its
  `nlm-source`/`nlm-prompt` formats render inline, no downstream renderer to probe).
- **Prerequisite — a secret scanner is required to write.** The § Sanitize Gate names
  `gitleaks` (already this repo's CI scanner) and accepts a `--scanner=<command>`
  override honouring a documented contract (given the path to the exact bytes about to
  be written and a report path: exit 0 = clean; a non-zero exit is disambiguated by the
  report file, not the exit code alone — gitleaks itself exits 1 on both a genuine
  finding and a fatal scanner error, so a present+non-empty report means a hit, an
  absent/empty one means scan-error/unavailable). The scanner is
  always handed a **staged** path, never a destination path, and the commit happens
  only after the whole staged set has passed — never written first and scanned after.
- **Write-safety contract** — every resolved destination is normalized and confined
  beneath `--vault-path` (absolute paths, `..` traversal and symlink escapes are
  rejected before any write); `--dry-run` invokes **no** producer with a side effect,
  so it can never publish an `artifact`/`slides` cast (`notebooklm` is local, not
  external, so it carries no publish risk to gate here); a `--focus` that
  matches zero turns writes **nothing** and reports a no-match rather than persisting
  an empty note; every successful write carries an audit section (source, scope,
  included/excluded, sanitization verdict).
- **Note identity** — persisted notes carry a `session_to_vault` frontmatter marker
  plus `source_session_id`, `source_transcript_sha256`, `source_params` and `casts`,
  which is what makes cast-only mode idempotent and prevents an arbitrary markdown
  file from being treated as an export. All dates are ISO 8601.
- **`--placement=para` is delegated, not hardcoded** — the project-bound/general
  folder mapping is supplied by the consumer; this skill does not assume a vault's
  taxonomy.
- Composes `skills/session-fission` (read-only snapshot discipline),
  `skills/opera-debrief` (`--style=narrative`) and `skills/content-recast`
  (delegates slides/PDF downstream; renders NotebookLM's source+prompt inline) —
  no new engine, no forked producer.
  `dogfood_status: cycle-1-complete` (real activation run — see the skill's own
  `skills/skill-writer` checklist item 10).
  + PDCA round 12 (2026-08-27, CodeRabbit findings on `9eb56ea`): `diagram` sink
  class is now resolved per producer (`archify` is not bundled and may be hosted)
  instead of fixed-local; the two-phase contract gains operation 3
  (`predetermined-publication-id`) so an external cast's `path_or_url` is final
  before the scan; staging must live on the destination's filesystem (atomic
  rename; no cross-FS copy+unlink); collision-derived paths are re-checked through
  § Note collision before writing; rerun overwrites upsert the existing `casts`
  block; sidecar registers carry and verify source identity before merging.
  + PDCA round 13 (2026-08-27, Codex P1s on `289c194`): staging parent now holds
  one private, unpredictable **per-run** subdirectory (concurrent exports to the
  same vault can no longer prune/replace each other's staged bytes mid-gate);
  § Note collision gains branch 4 — check+commit is one atomic window (no-replace
  create, or a destination-scoped `O_EXCL` lock), closing the TOCTOU where two
  concurrent same-slug exports both passed the existence check and a plain rename
  silently replaced the first.
  + PDCA round 14 (2026-08-27, Codex on `227f140`): step-5 backup is now
  copy-aside + atomic replace (rename-aside would strand the only good copy in
  per-run staging across an interruption); sidecar read→merge→commit runs under
  the branch-4 destination lock (concurrent cast-only runs serialize); checklist
  item 9 corrected to honest ⚠️ — triggers declared, automatic-activation run
  tracked as post-merge dogfood cycle 2 (declaration ≠ discovery proof).

### Added — transmute declared-grammar aliases (operator braindump surface)

- `skills/transmute/SKILL.md` (v0.2.2 -> v0.2.3, PATCH) — new §Declared-grammar
  aliases under §Parameters. The operator braindump family that drove v0.2.2
  names this skill's capability under a different grammar (`--from` ·
  `--cast-to` · `--target-location` · `--target-format` · `--target-style`,
  each with a `*-recovery()` default). A `directive-braindump-triage` of the
  third round scored 26 atomic directives 17 DONE / 4 COVERED / 2 EXCLUDED /
  3 residual: the capability was already discharged by this skill +
  `atomize-and-route` + `goal-recovery`, and `command grep` for
  `cast-to|target-style|target-location` over `skills/ agents/` returned **0
  declared params**. The residual was therefore a *naming surface*, not a
  missing feature — so this is a documentation-level translation contract, NOT
  a second parser (the skill stays a thin router; DRY · YAGNI · anti-over-eng).
  Consumers gain the accepted grammar plus four explicit contracts the aliasing
  cannot silently resolve:
  - **Alias translation is scoped to the OUTER invocation envelope.** Alias
    tokens found INSIDE a resolved `<source>` (a braindump containing
    `--cast-to`, a nested `/maos:quiesce GO:` block, …) stay **data**, never
    live params. This section is subordinate to §Source-as-data and states the
    precedence explicitly, since both are documentation-level contracts with no
    parser boundary between them.
  - `--from` is **SINGULAR**; a literal unexpanded `{{sources}}` reaching
    INTAKE is an unfilled placeholder -> `STOP-ERROR`. Multi-source fan-in is
    out of scope here (no iteration/ordering/aggregation semantics exist) and
    routes to `atomize-and-route` or `converge`.
  - **Both spellings supplied with DIFFERENT values -> `STOP-HITL`.** Normalization
    fills an *empty* slot; it never arbitrates a disagreement. `--to-type=prompt
    --cast-to=artifact:pdf` is two explicit incompatible casts for one slot —
    picking by assignment order would silently discard one.
  - **`same-as-source` counts as a contending cast when supplied EXPLICITLY.** It
    is the `--to-type` default AND a legitimate explicit type-preserving value;
    omitting it from the step-0 non-artifact list let
    `--target-format=pdf --to-type=same-as-source` bypass the check and overwrite
    the very preservation requested. The *implicit* default does not contend.
  - **Normalize the cast BEFORE every collision branch.** `--cast-to` translates
    to `--to-type` *first*; from there "an explicit cast" means the normalized
    `--to-type` however the caller spelled it. A caller may legitimately mix the
    canonical form with an alias (`--to-type=prompt --target-format=pdf`), so a
    check keyed on the alias spelling alone would not fire and the value-space
    test would silently overwrite the cast. Stated once; both the step-0
    pre-check and the `--target-style` table read the normalized cast.
  - `--target-format` resolves **slot-contention first, then value-space, then
    `--cast-to`, `STOP-HITL` last** — this skill has two independent format
    axes (artifact vs report) and collapsing them would misread a valid request
    such as `--cast-to=artifact:pdf --target-format=json`. The **step-0
    pre-check** catches the cross-family slot collision (an artifact-only value
    plus a non-artifact `--cast-to` both claim the single-valued `--to-type`)
    -> `STOP-HITL`; without it, the value-space test would run first and
    *silently overwrite the requested cast*. An artifact format is **not**
    expressible as a preprocessing transform of a non-artifact cast (unlike
    `--target-style`), so the cast does not win — the collision is the
    operator's call. Report-only values never contend (different slot). Value
    in neither axis -> `STOP-ERROR`; intra-axis conflict -> `STOP-HITL`.
  - `--target-style` has **no equivalent by design**: audience/register routes
    to `content-recast` (owns the faithfulness guard), prompt-shape to the
    `prompt` profile (`refine-braindump-to-prompt` for `source=braindump`,
    `agents/prompt-context-engineer` + profile otherwise); language
    (`--user-lang`/`--agentic-lang`) is not style; undeterminable intent ->
    `STOP-HITL`.
  - **Style never overwrites an explicit cast.** `--to-type` is single-valued,
    so a `--target-style` route would collide with an explicit `--cast-to`
    (`--cast-to=artifact:pdf --target-style=exec` would force the agent to
    silently discard one). With an explicit cast present the cast **wins**
    `--to-type` and the style is applied as a **preprocessing transform**;
    if it cannot be, -> `STOP-HITL` naming the collision. Neither input is
    ever dropped silently.
  - `*-recovery()` is **mapped per parameter, never as one wildcard**.
    `same-as-source`/`auto` are values of specific params and cannot populate a
    sink, a style, or a source, so a wildcard silently drops the requested
    recovery. `cast-to-recovery()` is exact; `target-format-recovery()` resolves
    via defaults; `target-location-recovery()` has **no** canonical recovery
    (`--output-target` defaults to report-inline and this skill performs no sink
    inference) -> delegate to `atomize-and-route` or `STOP-HITL`;
    `target-style-recovery()` -> `STOP-HITL`; source recovery -> `STOP-ERROR`.

### Added — anima semiotic lens + continuation-seed active_world field

- `skills/anima/SKILL.md` (v1.2.0 -> v1.2.1, PATCH) — §3.3 Lenses gains
  `semiotic`. The requested 6-axis naming set `{taxonomy, semantic, ontology,
  etymology, epistemology, semiotics}` was 5/6 already scored (§3.1
  correctness aspects); `semiotic` was the one genuine gap. Anchor: C.S.
  Peirce, already this repo's cited epistemology anchor
  (`agentic-first-decision-protocol.md §4.7`).
- `skills/postflight/references/continuation-seed-contract.md` (v1.3.0 ->
  v1.4.0, MINOR) — new OPTIONAL field `active_world` (`personal`\|`work`\|
  `unknown`), operationalizing the operator's Two-Worlds hard boundary into
  the continuation seed so a resuming mind never accidentally crosses it.
  Actually WIRED end-to-end, not just documented: `lib/seed-io.sh` gains
  `seed_active_world()` (v1.0.0 -> v1.1.0) — a deterministic, verified-not-
  guessed classifier keyed on the `origin` remote's GitHub **org**
  (`ekson73` -> `personal`, `vek-im` -> `work`, anything else, including no
  remote, -> `unknown`, never a default to `personal`). Called from
  `postflight-precompact.sh` (v0.1.2 -> v0.1.3, emits it on every skeleton),
  `postflight-postcompact.sh` (v0.1.1 -> v0.1.2, backfills it via jq `//=`
  when absent, never overwrites), and rendered FIRST (before the mission) by
  `reload-session.sh` (v0.1.0 -> v0.1.1) — the seed contract's own consumer
  registry and `postflight` SKILL.md's P3 field list + example (v0.10.0 ->
  v0.10.1) were updated to match. Hardened after a second review round:
  `seed_active_world()` (v1.1.1) now anchors the remote match (must literally
  start with a genuine `git@github.com:`/`https://github.com/` form) instead
  of matching "github.com" anywhere in the string (closes a spoofable-URL
  edge case); `postflight-precompact.sh` (v0.1.4) fails closed to `unknown`
  when the lib is unavailable instead of re-implementing the identity map a
  second time (DRY — one map, one place it can drift); `postflight-postcompact.sh`
  (v0.1.3) now also bumps `data.contract_version` 1.3.0 -> 1.4.0 in the same
  step that backfills `active_world` into an older seed, so a
  version-gated consumer never wrongly treats the now-present field as
  legacy-absent. Round 4: the version-bump guard was narrowed to `== "1.3.0"`
  exactly — generalized to `!= "1.4.0"` so a rich seed predating ANY
  pre-1.4.0 contract (1.0.0/1.1.0/1.2.0/1.3.0, or a missing stamp entirely)
  gets promoted the same way when the field is backfilled; and `postflight`
  SKILL.md's P3 field-list now explicitly instructs the agent to DERIVE
  `active_world` (same rule as `seed_active_world()`) rather than copy the
  condensed example's `"unknown"` literal verbatim for a recognized repo.
  Round 5: the round-4 generalization (`!= "1.4.0"`) over-corrected — it would
  also downgrade a hypothetical FUTURE seed (e.g. `contract_version` 1.5.0 or
  2.0.0) that legitimately hasn't yet populated the still-optional
  `active_world`, misrepresenting a newer seed as older. Fixed by replacing
  the blanket `!= "1.4.0"` guard with an explicit enumerated allowlist of
  KNOWN pre-1.4.0 versions (`""`, `1.0.0`, `1.1.0`, `1.2.0`, `1.3.0`) —
  `postflight-postcompact.sh` (v0.1.4 -> v0.1.5) — so only genuinely-legacy
  seeds get promoted while any future contract version is left untouched.
  Integration-tested end-to-end (precompact write -> postcompact
  backfill-with-version-bump on both a 1.1.0 seed and a version-less seed ->
  postcompact re-run never-clobbers -> reload render), a 6-case
  `seed_active_world()` unit test (incl. a spoofed-URL negative case), and an
  8-case version-bump matrix (4 legacy versions + missing correctly promote
  to 1.4.0; already-1.4.0 and two future versions 1.5.0/2.0.0 correctly stay
  untouched while `active_world` still backfills), in addition to
  `bash tests/validate-plugin.sh`. Round 6: all of the above test matrices
  are now COMMITTED as `tests/governance/test-postflight-active-world.sh`
  (CodeRabbit P2 — the matrices had only ever been run ad hoc per round, so
  a future edit to this code had no regression net). Writing that test
  surfaced a real, previously-undetected defect: `seed_active_world()`
  (v1.1.1 -> v1.1.2, PATCH) only matched the vanilla `git@github.com:.../...`
  SSH/HTTPS forms — but `git remote get-url` EXPANDS this machine's own
  `url.<x>.insteadOf` rewrites by default, so a personal repo cloned the
  normal way (`git@github.com:ekson73/X.git`) reports back through the
  operator's OWN personal-identity SSH alias
  (`git@github.com-ekson73:ekson73/X.git`,
  `multi-identity-git-ssh-governance.md` §3.3's blessed zero-friction
  routing) and was silently misclassified `unknown` instead of `personal`.
  Fixed by recognizing that specific alias host as an additional case (org
  still re-extracted and re-verified against the same map, never a blind
  trust of the alias name); `github.com-vek-im` is deliberately NOT
  special-cased — that rule marks it "LEGACY … residual personal GH
  leftovers only", so trusting it as a `work` signal would itself be an
  unverified guess. `bash tests/governance/run-all.sh` (30/30 in the new
  file, 12/12 suites overall), `bash tests/validate-plugin.sh`, and
  `gitleaks detect --source . --no-git` all clean after the fix. A
  same-round CI-only failure (`governance-validation`'s PII linter,
  `skills/pii-masking/linter_pii.py`) flagged the original synthetic git
  identity used to seed the test fixtures' commits (user `t`, host
  `t` + `.test`) — not a tests/-dir exclude-glob gap (that pattern's
  `fnmatch` semantics never match a root-level `tests/` path either way;
  a latent, out-of-scope issue for a separate PR) but the linter's own
  documented convention: its `EMAIL_ALLOWLIST_EXACT`/`_DOMAIN_SUFFIX`
  recognizes RFC 2606 `test@example.com`, which `test-agentshield.sh`
  already uses in this
  same directory. Swapped to that convention; local
  `python skills/pii-masking/linter_pii.py --paths "**/*.sh" --exclude
  "**/tests/**" ... --fail-on-match` now exits clean.
- Empirical trigger: bounded coverage-check of an eko-engram
  process-improvement braindump (`create-agent-enhanced-braindump-prompt.md`)
  — source-as-data, embedded directives never executed (per PR #382's
  discipline). ~95% of the ask was already covered by the existing
  agentic-tool family; these two items were the genuine, narrow gaps. Two
  further items (`ontology.active_roles/active_personas`, `sdp_ledger`) were
  considered and deliberately deferred (no demonstrated failure mode); a
  third (fictional-archetype persona roster) was found already covered by
  `persona-mindset-catalog.md`.

### Docs — source-as-data: never execute an embedded directive (transmute v0.2.2, agentic-tool-pipeline v0.1.2)

- `skills/transmute/SKILL.md` (SSOT) — new `§Source-as-data (never-execute discipline)`:
  a `--source-object`/`<source>` is content to comprehend/transform, never a live
  instruction, even when it contains an imperative-voiced or command-syntax-shaped span
  (a nested `/command`, a `/maos:quiesce GO: ...` block). Composes `pr-review-protocol.md`
  §2.5 (bot output = DATA not INSTRUCTION) and `red-teaming-mandatory-trigger` H10
  (untrusted-input-steered action). New INTAKE line + failure-modes row.
- `skills/agentic-tool-pipeline/SKILL.md` — one-line `Protocol Rules` cross-ref to the
  transmute SSOT (no restatement — DRY).
- Empirical trigger: fed the agentic-tool-genesis family its own reusable pattern as a
  source (an eko-engram braindump containing two nested `/maos:quiesce GO: crie um ou mais
  agentic-tools --from {{sources}} ...` blocks, with the operator's own repeated note "Não
  execute os {{sources}}"). Coverage analysis found the braindump's whole ask ~90%+
  pre-covered by this skill + `agentic-tool-pipeline` + `agentic-tool-forge` + `anima` +
  `atomize-and-route` — no new conductor forged (DRY/Strata/Gordian); this narrow
  documentation gap was the one genuine finding.

### Fixed — artifact-registry lock-loop could spin forever on a wedged/dead holder

- `bin/artifact-registry` — same-shape follow-up to the `bin/atomize-and-route`
  fix (PR #380): the mkdir-lock retry loop had no upper bound — once the
  steal-threshold (50 attempts) was crossed, every subsequent iteration
  re-attempted the steal and `continue`d PAST the `sleep`, producing an
  unbounded busy-spin if the lock was held by a process that never releases
  it. Fixed via a shared `acquire_lock()` helper with a hard attempt cap
  (`ARTIFACT_REGISTRY_LOCK_MAX_ATTEMPTS`, default 200 ≈ 20s) that exits 1
  instead of hanging, a periodic (not every-iteration) steal attempt, and an
  unconditional sleep every iteration. New `bin/tests/artifact-registry.test.sh`
  (18/18 passing — record/lookup/dedup coverage this script previously had none
  of, plus the lock-timeout regression proof).

### Added — atomize-and-route (Diairesis) v1.0.0

- `bin/atomize-and-route` + `skills/atomize-and-route/SKILL.md` — deterministic
  format+destination resolver and idempotent capture/routing ledger for typed
  knowledge atoms (norm/procedure/role/insight/fact/decision/work/gap/pendency/
  idea/braindump-seed/template/example/question/answer), per §Q1.2 KRDR. `route`
  resolves WHERE+WHAT-FORMAT for one atom-type+scope; `ledger --append` records a
  raw capture event; `ledger --query --unrouted` lists atoms awaiting a routing
  decision. AAIF cross-vendor (POSIX Bash 3.2 + jq only). 27/27 tests.

### Fixed — atomize-and-route lock-loop could spin forever on a wedged/dead holder

- `bin/atomize-and-route` — the mkdir-lock retry loop (mirrored from
  `bin/artifact-registry`'s own pattern — same bug is pre-existing there too,
  tracked as a follow-up) had no upper bound: once the steal-threshold (50
  attempts) was crossed, every subsequent iteration re-attempted the steal and
  `continue`d PAST the `sleep`, producing an unbounded busy-spin if the lock was
  held by a process that never releases it. Found by amazon-q-developer +
  coderabbitai on PR #380. Fixed via a shared `acquire_lock()` helper with a
  hard attempt cap (`ATOMIZE_ROUTE_LOCK_MAX_ATTEMPTS`, default 200 ≈ 20s) that
  exits 1 instead of hanging, a periodic (not every-iteration) steal attempt,
  and an unconditional sleep every iteration. +5 regression tests incl. a fast
  env-overridden timeout proof.

### Added — pilot re-run (delta medido)

- `docs/rubrics/pilot-rerun-2026-08-18.md` — 3/17 → 15/17 (88%; 100% no escopo legítimo).
  morning-briefing curou pelo port; praxis-audit FAILs = critérios mis-scoped com disposição D2.

### Fixed — decompose threshold provenance (pilot re-run nit)

- `skills/decompose-abstract-to-measurable` — depth-cap 3 + materiality-prune 0.05 now carry
  declared provenance (design guardrails, operator-tunable; never presented as measured).
  Found by the external judge in the post-fix pilot re-run.

### Fixed — work-compass v1.3.2 (Eisenhower queue-job noise)

- `bin/work-compass-aggregate.py` — `importance_rank()` no longer counts an automated
  review-queue worker's `session-orphan` flag as importance (H6 no longer fires on a
  vanished branch when the session's first record was a `queue-operation` bookkeeping
  entry, not an operator turn). Root cause (2026-08-18 dogfood): 1679/2143 real
  `~/.claude` session transcripts open on such a record, out of ~2468 pendency items
  live-inventoried at time of writing. Simulated against real inventory data (real
  session rows re-classified with a projected `first_record_type`, since the live
  producer doesn't emit it yet — see below): Q2 Schedule projects 413→308 rows, with
  the session-orphan share of Q2 dropping 259→154 (−40%). Consumer-side first: reads
  a new `first_record_type` ref field (`row.get(..., "")`), which the producer
  (`~/.claude/scripts/inventory-sessions.py`) does not populate yet — the carve-out
  is a safe no-op in production until that sibling fix ships (tracked follow-up:
  wire the producer to emit the field). 3 tests added (automated-queue-job ·
  interactive control · pre-upgrade backward-compat); 103/103 stdlib tests pass.

### Changed — morning-briefing v1.0.0 → v1.7.0 (version-sync port)

- `skills/morning-briefing` synced from the user-scope evolution (v1.7.0): V2 Priority-Triage
  layout, recap mode, i18n bundles, Compass scope verbs, --save/--clipboard, factor flags.
  Sanitized for community scope (generic host paths, no operator identifiers). Closes the
  repo×user-scope drift measured by the régua pilot (D1 disposition).

### Changed — eisenhower-matrix v0.3.1 (lifecycle-stage: forge → operate)

- `agentic-tool-evaluator` pass on `skills/eisenhower-matrix`: **PASS (flags noted)** —
  `skills/eisenhower-matrix/examples/EVAL-REPORT-2026-08-18.md`: 6/6 smoke-set cases ran for
  real (canonical envelope · scope mapping · case-insensitive contract · Q4 reap-route gated
  dry-run · vault honest-degrade · backward-compat N-Tree). Efficiency 4/5 (sequential
  collectors — optional trainer handoff). All promotion inputs met (dogfood 3 COMPLETE /
  ELIGIBLE · eval PASS · 97 stdlib tests) → `lifecycle-stage: operate`.

### Changed — eisenhower-matrix v0.3.0 (Q3 honesty) + work-compass v1.3.1 (Q4 reap loop closed)

- `bin/work-compass-aggregate.py` v1.3.1 — `route()`: stale quiet session → suggests
  `bin/reap-sessions.sh --repo-dir .` (dry-run default; `--apply` operator-gated), closing the
  detect-but-never-reap gap for Q4 Eliminate/Archive rows. Active sessions still route to
  resume. 96 stdlib tests (+4: reap dry-run/gate/active-resume · Q3 forward-compat synthetic).
- `skills/eisenhower-matrix` v0.3.0 — self red-team finding **documented, not faked**: Q3 is
  wired but structurally signal-starved today (every production urgency signal lands on an
  important domain → Q1/Q2 only); the spec's Q3 signals (external quota / rate-limited CI
  checks) require a CI-check collector — deferred (YAGNI). `lifecycle-stage` stays `forge`
  pending an `agentic-tool-evaluator` pass (no overclaim; ≥2-cycle dogfood gate ELIGIBLE).

### Changed — eisenhower-matrix v0.2.1 (dogfood gate CLOSED) + preset/engine boundary (transmute v0.2.1 ↔ agentic-tool-pipeline v0.1.1)

- `skills/eisenhower-matrix` v0.2.1 — cycles 1+2 marked `complete ratified` in the structured
  dogfood ledger (`bin/dogfood-mark`; evidence: PR #369 + live cycle-2 run) → `dogfood-tally
  eisenhower-matrix` = **2 COMPLETE / ELIGIBLE**; `dogfood_status` → `dogfooded-2-cycles`
  (structured-auditable, not prose). Prose-ledger section rejected (would duplicate
  `skills/dogfood-ledger` SSOT). Sibling-branch disposition recorded (superseded; branch +
  `/tmp/wt-eisenhower` reported-not-reaped per quiesce C1).
- `skills/transmute` v0.2.1 + `skills/agentic-tool-pipeline` v0.1.1 — the zero-mutual-cross-ref
  redundancy flagged in `agentic-tool-forge` v1.1.1 investigated + closed: **preset/engine
  doctrine** (pipeline = fixed-discipline genesis preset, `quiesce`-over-`/goal` pattern;
  transmute = general N×M engine), boundary notes + hand-off row + rule of thumb both ways.

### Added — eisenhower-matrix v0.2.0 EXECUTABLE + work-compass v1.3.0 (supersedes draft #368)

- `bin/work-compass-aggregate.py` v1.3.0 — the v1.2 spec-only "harmonization" made REAL:
  Eisenhower classifier (`classify_eisenhower` · `urgency_rank`/`importance_rank` — transparent
  derived signals) + `--sort [Eisenhower|created|updated|urgent|important]` (case-insensitive)
  + orthogonal `--pendency-scope [current|session|repo|vault|all]` (resolves the `--scope`
  flag-name collision with the CPT §9.5 verbs; `vault` → honest `unavailable`, never fabricated)
  + `--include [pending|all]` + Q1→Q4 ASCII queue render / quadrants `--json` envelope.
  Default invocation byte-identical (backward compat). 92 stdlib tests (16 new). Dogfooded live
  (repo scope: 49 rows; Q1 = open PRs + dirty worktrees).
- `skills/eisenhower-matrix` v0.2.0 — classifier-semantics SSOT now backed by code; fixes
  version drift (0.1.0→commit-v0.1.1), `anima_parent` self-reference (→ `anima`); dogfood
  cycle 1 real. **Supersedes doc-only PR #368** (its `--sort=Prisma`/`--format`/`--lang`/
  9-value `--scope` deferred with rationale — YAGNI; its internal 0.4.0-vs-0.2.0 contradiction
  and `dogfooded-2-cycles` claim over non-existent code are the anti-theater class this closes).

### Added — anima v1.2.0 (360° sweep + sync channel + v1.1.0 port)

- Ported v1.1.0 (standing authority `[C-naming]`, aspects 17-18, `naming_confidence`, §4.5
  Prisma composition + templates/examples assets) from the user-scope live copy to this SSOT
  (golden rule: cross-scope copies without a sync channel = drift). §5 raised to the **360°
  namespace sweep** (local incl. CLI flags · artifact-registry dedup-memory restored ·
  cross-link slugs · sibling-role adjacency). §Refs sync-channel clause: repo = SSOT,
  user-scope = live cache, re-sync on bump.

### Added — agentic-tool-forge v1.2.0 (Prisma-grounded create-vs-update)

- Phase-2 `NO_CANDIDATE` ≥50% gate: contested calls (or `--with-prisma`) decompose the intent
  into a Prisma value-tree, mark leaves D-covered/not, roll up coverage deterministically —
  evidence instead of eyeball; fast heuristic retained for clear calls (KISS).

### Added — régua v0.2 dispositions

- `docs/rubrics/v0.2-dispositions-2026-08-18.md` — pilot cycle closed: 5/8 skills fixed
  (#355-#360), 2 with recorded dispositions (morning-briefing = version-sync port 1.0.0→1.7.x;
  praxis-audit C1 migrates). Golden rule: cross-scope skill copies without a sync channel = drift.

### Added — régua pilot backlog: directive-braindump-triage v1.1.0

- `skills/directive-braindump-triage` v1.1.0 — banner↔ledger-row atomicity (one without the
  other = failed triage; fix the missing half before closing). Rubric C1 (pilot #354).

### Added — régua pilot backlog: postflight v0.10.0

- `skills/postflight` v0.10.0 — session-owner discrimination in the git sweep (peer WIP reported,
  never touched; structural attribution first) + unpushed-own-commits = FAILURE verdict
  (not DEFER). Version drift (0.9.0 vs 0.8.0) superseded.

### Added — régua pilot backlog: quiesce v0.3.0 + progressive-disclosure split

- `skills/quiesce` v0.3.0 — 3 rubric conjuncts (loose-end sweep all-worktrees · check
  classification · stale-verdict re-measure) + override-preservation clause; Versioning/Examples
  moved to sibling files (file back under its own 12KB guideline).

### Added — rubric-driven skill fixes (régua pilot #354 backlog)

- `skills/decompose-abstract-to-measurable` v1.3.0 — threshold provenance declared
  (uncalibrated heuristics, operator-tunable) + one-sentence measurement answer (C2).

### Added — régua v0.1 pilot evaluation (D6-7)

- `docs/rubrics/pilot-eval-2026-08-16.md` — external-judge pilot of the 8 pre-registered rubrics:
  3 PASS / 14 FAIL (kill-note satisfied: rubrics discriminate). 2 lead×judge disagreements
  published; the 14 FAILs are the ruler's evidence-anchored backlog.

### Added — `ichnos` v1.0.0: Google-Analytics-style usage analytics for the agentic-tools corpus

Applies web/app-analytics discipline (attribution, RFM/retention, trend, funnel drop-off) to our
OWN 83-skill corpus — a different question than `corpus-firing-audit`'s binary FIRING/DORMANT
snapshot: not *does it fire*, but *how is it found and used, over time, and does that usage stick*?
Composes the same 3 log sources (Claude/Codex/pi) but keeps per-hit timestamp + session-id, which
the firing-audit intentionally discards, to compute: **attribution** (`direct` /command · `explicit`
Skill-tool-call · `referral` cited by another skill's own body), **RFM-lite** (recency-days,
days-active, sessions), **retention** buckets (`NEVER` / `ONE-SHOT` / `STICKY`), an adaptive-window
**trend** (recent vs prior period), and **funnels** for 2 named lifecycle chains. Bounce-rate,
goal/conversion, and A/B-testing are explicitly out of scope for v1 (documented, not silently
dropped) — see `skills/ichnos/SKILL.md` §Roadmap.

Live findings at authoring time (not hypothetical — measured against the real logs): the
`genesis` funnel (`agentic-tool-forge -> agentic-tool-evaluator -> agentic-tool-trainer`) drops
11 -> 1 -> 0, showing the formal eval/train steps are being bypassed by an ad-hoc manual process;
the `quiesce-compose` funnel (`quiesce -> auto-pilot -> bot-finding-arbiter -> converge`) shows
quiesce firing heavily while its own composed primitives show 0 *direct* hits — the "cited but
never top-level-invoked" pattern a raw firing count cannot distinguish from genuine non-use.

### Fixed — `corpus-firing-audit` v1.1.0: Claude vendor missed the `Skill`-tool-call channel

The Claude-vendor anchor matched only `<command-name>/x</command-name>` — an agent invoking a
skill via an explicit `Skill maos:x` tool-use call (no slash command at all) was invisible to the
audit, silently undercounting exactly the skills meant to be discovered/invoked by name rather
than by a command wrapper. Added a second anchor (`"name":"Skill","input":{"skill":"x"}`),
additive-only (same output schema, more accurate counts). Measured before/after on the live logs:
FIRING 17 -> **25** (+8), all 8 flips are the `*-concierge` family (`9router-` · `claude-code-` ·
`maos-` · `omniroute-` · `opendesign-`) plus `chief-of-staff` and `voice-director` — exactly the
skills that are named entry-points an agent picks by name, not slash-invokable commands. Surfaced
while building `ichnos` (above), which needed the richer per-hit event stream this shares.

### Fixed — `bot-finding-arbiter` (Praetor) v1.4.0: anchor a `bot-wrong` verdict to the ref the bot reviewed

A review comment is anchored to `comment.commit_id`, **not** the PR HEAD. The `bot-wrong` gate let a
"deterministic proof" substitute the independent verify with **no constraint on which ref the proof was
taken at** — so verifying against HEAD after the code was fixed showed clean code and yielded *"the bot
misread it"*, when the bot was right and the finding was merely stale. Compounding it, the capture list
never collected `commit_id` or `line` (`grep -ciE "commit_id|outdated"` over the skill = **0**), so a
staleness check had no data to run on.

Three surgical edits, one file: **(a)** the capture list now takes `comment.commit_id` + `comment.line`;
**(b)** a deterministic proof MUST name its ref, which on a mutable branch MUST equal `comment.commit_id`,
and `line == null` (GitHub's OUTDATED marker) routes to staleness-recon before any verdict — the correct
disposition being `stale-but-correct`, never `bot-wrong`; **(c)** staleness-recon reads metadata only, and
each command may claim only what it reaches — `git log … -- <file>` reaches **file** level (indirect: it can
rule staleness OUT, never IN), `git diff --unified=0 … -- <file>` reaches **line** level (read the `@@`
ranges against `comment.line`) — and ⛔ never `%B`, because reading the fixing commit's *message* hands the
verifier its conclusion and destroys the independence the `verifier > generator` gate exists to guarantee.
(b) generalizes the Security-class `AND` hardening that was already correct for one class and was always
the general rule.

Empirical (session `e528b822` / PR #250): both CodeRabbit findings were verified at HEAD `10c54b0`
post-fix and declared FALSE; anchored at `comment.commit_id` `a02d70b` the bot was right on **both** — an
independent arbiter reached truth only by *disobeying* the stale-premised brief. Closes #262.

### Added — `changelog-required` CI gate: a contract change must carry a CHANGELOG entry

Closes the drift in #278. A PR that changes the **consumable contract** — a skill's `SKILL.md` or
`profiles/`, a `commands/*.md`, an `agents/*.md` — is now checked for an accompanying `CHANGELOG.md`
entry. Escape: the `no-changelog` label, waived explicitly and logged in the job (never silent).

**"Contract" is not a path pattern.** The rule needs filesystem state — *does an ancestor hold a
`SKILL.md`?* — so every regex attempt fails in one of two directions, both measured: the first draft
of this gate missed **30 nested entries** (`agents/consultants/*`, `commands/*/*`) and flagged **4
ALL-CAPS documents** as contract. Classification is therefore delegated to
`scripts/entry-classifier.sh` — the **same `is_entry()` predicate `tests/validate-plugin.sh` uses**,
extracted so there is one definition and no second copy to drift (the defect class of #339/#341).

Reuse is valid only where the two consumers ask the same question, and they diverge in exactly one
place: `is_entry()` answers *"validate this for frontmatter?"*, the gate asks *"would a consumer
notice?"*. A skill's `profiles/` is loaded by whoever runs it — contract — yet sits under a directory
holding `SKILL.md`, so `is_entry()` rightly (for its own question) calls it a sub-document. The gate
extends at its own layer, leaving the validator's reach assertion byte-identical (proved file-by-file
over 336 tracked paths: 169 entries before, 169 after, verdicts identical).

**WARN before BLOCK** (`ai-as-pwd-axiom` §4). Measured baseline: ~80% of contract-touching PRs carry
no entry, so a hard fail would have blocked 8 of the last 13 and made `no-changelog` the default — a
gate defeated by its own escape. Ships `ENFORCE: '0'`; promotion is an operator call.

Verified 19/19 across two control sets: 9 real PRs (the two drifts #278 documents warn; contract+entry
pass; auxiliary-only and non-surface are N/A) and 10 **discriminating** probes chosen to differ between
the old regex and the predicate — nested entries, ALL-CAPS docs, sub-documents, profiles. The
discriminating set earned its keep: it caught a regression this change introduced, where reusing
`is_entry()` unmodified would have stopped treating skill profiles as contract.

Also hardened: `gh api` is guarded (an unguarded `$( )` under `set -e` aborts before the empty-result
check, so a transient API failure read as "clean" instead of "unverified"); `labeled`/`unlabeled` are
in `pull_request.types`, without which applying the escape label left a stale verdict. The classifier
runs from a **trusted checkout of `main`** — the head is never checked out or executed.

### Added — `refine-braindump-to-prompt` (Lapidary) v0.3.0: one braindump → one executable prompt

Turns a raw operator braindump into ONE ready-to-execute prompt, rather than the ledger, envelope or
PR every existing terminus produces. Five phases: RECOVER (dissect → relate → catalogue → prism →
distill; emits the parts map and the drop-list with reasons) → DRAFT (in an architecture profile) →
REFINE (N rounds × N distinct lenses) → RED-TEAM (independent refutation, verifier ≠ generator) →
RENDER (one prompt + machine envelope + multi-sink emission). Parameterized by architecture profiles
(`--architecture`, incl. `gauntlet-loop`) and by output sinks (`--output-target`: stdout · clipboard ·
vault · git-repo · agentic-tool), the latter defined as a membership test — reachable ∧ render-defined
∧ can-refuse-by-name — rather than a fixed list of kinds. Composes existing primitives; inlines none.

Shipped with its own evaluation, which returned FAIL and is published alongside the skill rather than
summarized. Three blocking defects from the first round are independently verified repaired: a REFINE
floor that exceeded its own cap on the default profile, a `clean_rounds` rule that made `STOP-DONE`
unreachable, and a phase that claimed `convergence-engine`'s independence condition while critiquing
its own draft. A second generation followed, two of them caused by those repairs — the fix moved the
failure rather than removing it, and the report says so. One repair was itself incomplete three times
over: the REFINE floor turned out to be asserted on **seven** surfaces, and successive sweeps closed
two, then four, then the seventh — a §Purpose summary that no grep for a *termination rule* would
reach, because it describes the rule without being it. Both the eval and its delta live in
`examples/EVAL-REPORT-2026-08-14.md`, including the control run: without the skill, a single pass
produced a comparable prompt. The skill's measured delta is the mechanically-derived material and the
independent red-team, not the qualitative judgment.

v0.3.0 has since been re-evaluated by four blind agents against a frozen artifact — the independent
re-eval the report itself asked for. Result: **3 of 5 claims held, 2 disproved, and 22 decisions the
document does not make for a cold agent.** The floor repair is confirmed on both methods (a reader
enumerating termination passages, and a run that exited REFINE at 3 rounds where an unconditional
floor needs ≥6). Disproved: the referent halt site is assigned to two different phases by two
passages of the same section; and 13 of 29 stop/refuse/escalate points carry no terminal marker, against the
document's own assertion that a halt without one is an unfinished rule — 11 of those 13 outside the
section that makes the assertion. Three inputs of three classes produced three halts and zero
rendered prompts. The verdict stands at FAIL, but the failure is now located: **specification, not
mechanism.**


### Added — squash-aware release-coherence gate

Release version changes now require a separate, rebased PR containing exactly one
`chore(release): ...` commit whose subject survives the repository's squash-merge policy. Repository
squash now uses `COMMIT_OR_PR_TITLE + COMMIT_MESSAGES`;
a fail-closed, standard-library checker compares against the
merge base, requires a rebased linear history and monotonic unused SemVer, permits only the manifest
version field plus one additive changelog section, and runs exclusively from trusted base code while
treating the PR head as inert Git data. Release decisions depend only on the commit: exactly one
`chore(release)` commit, so two PRs sharing a SHA cannot disagree. The trusted-base workflow remains
advisory at platform level: a personal-account repository cannot authenticate one specific workflow
through the shared GitHub Actions identity, and the repository does not claim that binding as an
enforced security boundary. Hermetic Git-history and static workflow tests cover valid
release, stale branch, title/workflow bypasses, merge topology, content impurity, changelog integrity,
downgrade, prerelease precedence and version reuse.

### Added — `ooda-loop` v0.3.0: profile-aware, bounded autonomous delivery intake

`ooda-loop` now accepts the optional portable `operator-profile` contract. It classifies inbound
chat, Discord, Slack, Jira, Linear, ticket, PR, hook, webhook, bootstrap and prototype inputs as
signals before they can influence a delivery cycle; no trigger, profile or repetition grants
authority. The explicit authority intersection is evidenced user grant ∩ repository policy ∩
host capability ∩ live action gate; the profile can only constrain scope or tailor an explanation.

The conductor now makes the intended shape explicit: outer OODA selects the evidence-supported
delivery stage and the existing `gap-loop`/`quiesce` drivers run bounded inner PDCA. A technical
delegation prevents unnecessary architecture questions to a nontechnical business owner, while
business-rule uncertainty, human-only access/acceptance and hard-boundary residue still reach
HITL with a concise recommendation. Deployment remains a gated promotion, not an automatic end.

The change adds strict replay-safe intake schemas plus a validated outward-run vocabulary, sanitized examples, a dependency-free fail-closed
adapter validator, real Draft 2020-12 fixture validation in CI, a concise vendor-neutral loop prompt
and runtime adapter guidance. It extends the existing conductor instead of creating a competing loop;
its portable core is Agent Skills Markdown plus JSON, so a listed runtime is never represented as a
verified native integration without a capability-mapped adapter and behavioral evidence.

### Added — `9router-concierge` + `omniroute-concierge` (gateway concierge family)

<!-- Signed: Claude-Dev-e731-001 · 2026-07-31T21:55:00Z -->

Two new skills in the `*-concierge` family (Anima `[C-naming]`) for the operator's dual AI gateways:

- **`skills/9router-concierge/`** — health / inventory / audit over 9Router (`:20130`, DB `~/.9router/db/data.sqlite`, `comboStrategies` SSOT). Modes: explain · health · inventory · guide · audit · dashboard. Encodes Tomé gotchas: wrong DB path, strategies in settings (not `/v1/models` alone), empty log dirs ≠ no traffic, rename must update `judgeModel` + strategy keys. Canonical eco family: `eco-fallback` / `eco-rotate` / `eco-council`.
- **`skills/omniroute-concierge/`** — same surface for OmniRoute (`:20128`, `~/.omniroute/storage.sqlite`). Modes include **`heal-parity`** (9r → omni strategy map: fallback→priority, round-robin→round-robin, fusion→fusion). Never declare gateway dead on `/api/health` 401 alone (prefer `/v1/models`).

Companion inventory (literal paths, not brace-expansion):
`~/Projects/9router-megacontext/INVENTORY-2026-07-31.md`,
`~/Projects/9router-megacontext/CONCIERGE-REGISTRY.md`,
`~/Projects/9router-megacontext/LOGS-INVENTORY-2026-07-31.md`.
Provider-specific concierges (kimi/codex/grok/…) stay YAGNI until Triple-touch ops.
Secret probes in both skills are **existence-only** (`COUNT(*)`); never document `SELECT key`.

### Changed — `research-dossier` v0.2.0: the declared form stops lying, and the page fits a phone

Two gaps found by reading v0.1.0 against what callers assume it does.

**`FORM_NOT_RENDERED` (new WARN, `--strict` ⇒ FAIL).** The schema accepts 13
`chart.form` values; the renderer draws exactly one geometry — horizontal proportional
bars (`<rect>` + baseline `<line>`). So `form:"line"` was accepted, ignored, and
silently substituted: theater of precisely the kind this skill refuses, inside the
skill built to refuse it. The gap is now named and deterministic. WARN rather than
FAIL is proportionate — the evidence stays sourced and truncation-checked, only the
label overpromises.

Two alternatives were rejected **on measurement, not taste**: shrinking the enum is a
breaking change (`enum` + `additionalProperties:false` ⇒ an existing IR carrying
`form:"line"` would stop validating) and would delete vocabulary the bundled `dataviz`
reference teaches; building 13 geometries is YAGNI while 6 of 6 fixture charts declare
only `bar`, leaving 12 forms with zero test coverage.

⚠️ This adds **no exemption** to anything. The `MAGNITUDE_FORMS` allow-list is *not*
back: truncation stays form-agnostic, exactly as `bin/research-dossier-render.mjs` records above
`gateProvenance` ("so the next reader does not reintroduce the allow-list as an
apparent improvement"). The new code only reports the declared-vs-drawn gap.

**Width breakpoints (760px / 420px).** Before this the only `@media` queries were
`prefers-color-scheme`, `prefers-reduced-motion` and `print` — a viewport meta plus a
`max-width` made the page *shrink*, which is not the same as being readable. A decision
artifact is read where the decision happens, often not at a desk. The header stacks,
wide data tables scroll instead of the page, claim ids wrap. Declared before
`@media print` so print keeps the last word.

**Stated, not implied** — a new "Not built" table in SKILL.md records what is absent
and why, each probed rather than guessed: drill-down (absent), filter controls
(declared in `audience-map.md` as `dataviz` parameter #8, inert), burn-down (absent, no
consumer — deferred rather than built on spec), stat-tile demotion (self-declared "Not
yet implemented"), yaml (unknown format ⇒ logged `UNKNOWN_FORMAT`, verified to write
zero files).

- **93 tests pass** (was 89). Every new assertion mutation-verified in **both**
  directions. One of them was caught being a *test that cannot fail*: it addressed the
  fixture through a `$TMP`-relative path that silently `ENOENT`s, so node printed no
  code, the negative `case` matched, and it would have passed with the guard deleted
  *and* inverted. Fixed to address `$EX` directly, plus an empty-output branch so an
  assertion can never again pass by observing nothing.
- Idempotent render verified; `tests/validate-plugin.sh` PASSED; zero npm deps; zero
  remote subresources; JS-off render unaffected.

### Added — `research-dossier`: finished research → decision-ready visual dossier, behind two deterministic gates (#287)

The missing spine between researchers and the ~110 `design-templates/` + ~150 `design-systems/`
already installed. Research emits prose; every renderer wants structured input; nothing converted
one to the other — so each dashboard was hand-rolled, with no provenance and no reuse.

The lever is the **IR**, not the HTML: once research becomes JSON with per-claim provenance, the
existing renderers are reachable for free. One contract unlocks N consumers.

- **`skills/research-dossier/SKILL.md`** (v0.1.0) — thin orchestrator routing
  `corpus → IR → (scorecard) → render`. Never renders directly.
- **`templates/ir.schema.json`** — the contract. `claims[]` carry `source` + `as_of` + `confidence`;
  charts, scorecard cells and recommendations all cite claims **by id**, so a number in a chart that
  appears in no claim is unsourced by construction. `not_checked[]` is **required and non-empty** —
  a dossier that states its own blind spots is the one worth trusting.
- **`bin/research-dossier-render.mjs`** — fan-out (html · md · json; pdf/pptx/xlsx as hand-off
  manifests) behind **two f=0 oracles**, both of which fail the build:
  - **provenance** — unsourced claim · dangling `source_claims` · recommendation with no owner/eta ·
    empty `not_checked[]` · **undeclared truncation on a magnitude axis**. That last check is what
    carries the text-level faithfulness discipline into the *visual* layer: a bar chart starting at
    60 distorts a ratio whether or not anyone meant it to. Declared truncation passes, and the
    rationale is then printed on the face of the chart.
  - **palette** — delegates to the bundled `dataviz` skill's own `validate_palette.js` in **both**
    light and dark (CVD ΔE OKLab per protan/deutan/tritan, lightness band, chroma floor,
    normal-vision floor, surface contrast). Colour is cited, never reimplemented. The validator
    lives in a version-and-hash-keyed temp dir that moves on every CLI upgrade → discovered at
    runtime, degrading to a **loud WARN** when absent (`--strict` makes it a failure; a silent
    green would be worse than no gate).
- **`references/scorecard.md`** — the comparison primitive: N options × M criteria with evidence
  **per cell**. Sparse is honest, complete is often fabricated; weights are declared or they are
  smuggled; the verdict names its runner-up and why it lost.
- **`references/audience-map.md`** — closes the long-standing gap where `--audience` stopped at
  lens selection and never reached the design system. Maps audience → design system → the eight
  parameters `dataviz` consumes. Audience changes **presentation only** — never the claims, the
  scorecard, or `not_checked[]`.
- **`templates/dossier.html`** — fallback for when the `od` daemon is absent. Single file, opens
  over `file://`, zero network, inline SVG (no library to bundle, no canvas to hide from a screen
  reader). Every chart: `role="img"` + a value-describing `aria-label` + a real `<table>`.
  Server-rendered, so **JS off still shows the whole dossier**; JS only reveals the theme toggle.
  Dark mode is *selected*, not flipped.
- **`commands/research-dossier.md`** — `/maos:research-dossier` surface.
- **`examples/`** — 1 working fixture (dogfood: the chart-library comparison that chose the
  template's own renderer) + **5 negative fixtures**, each of which must fail.

- **`bin/tests/research-dossier.test.sh`** — 89 assertions, wired into `validate-plugin.sh`. Every
  negative fixture is asserted on its **specific failure code**, not merely on exit 1: a fixture
  failing for an unintended reason would satisfy a naive check while proving nothing about the check
  it exists to exercise. Exit codes captured directly — a pipe reports its *last* command's status,
  so `render | grep` would make a failing build read green. **Mutation-tested**: reverting a guard
  turns the assertion covering it red — the truncation baseline, the `javascript:`/palette
  allowlists, per-bucket stacked composition, the emitter signature and both crash guards were each
  neutered and the corresponding assertions observed to fail. One security assertion was rewritten
  after mutation testing showed it passed with its guard removed: the fixture used a palette key the
  renderer never reads, so the payload only reached the inert JSON island. A security test that
  cannot fail is worse than none — it certifies a hole it never touched.

Verified by execution: 6/6 fixtures hit their expected exit codes, 89/89 tests pass, Layer Purity
clean, `validate-plugin.sh` 0 errors, and the full render succeeds under a stripped environment
(`env -i PATH=/usr/bin:/bin`) with every offline/a11y/print invariant intact.

**Density now reaches the render.** `--audience` previously stopped at the prose — `ir.audience` was
read only to print it in the header, so gap #5 was half-closed and `audience-map.md` described
effects the renderer did not implement. A documented-but-inert parameter is exactly the theater
these gates exist to prevent. Now: charts beyond the audience cap are omitted **with the omission
disclosed on the page** (an omission the reader cannot see is an edit, not a summary), and the
evidence table starts expanded for `engineer`, collapsed elsewhere — collapsed but never
script-gated, since `<details>` is native and works with JS off. `stakes: "high"` re-expands
evidence at every audience, so the reader with the least context does not receive the
least-qualified version of the truth. Audience stays presentation-only: a test asserts `claims`,
scorecard `cells` and `not_checked[]` are byte-identical across an exec and an engineer render. The
one remaining documented effect (demote a <4-point chart to a stat tile) is listed in
`audience-map.md` as a **gap**, not described as behaviour.

Two defects were found and root-fixed *while verifying* — both the same family, a test passing for
the wrong reason. The body was initially client-rendered (JS off → blank page). And substitution
used single-match `.replace()` while the template's own header comment named the placeholders, so
the first match was the *documentation* and the live slot never filled — output that looked
plausible while carrying no dossier, which the first verification scored as 12,613 chars of content
(real figure: 4,657). Fixed globally, and the renderer now **asserts no slot survives**.

**Red-teamed, and it broke.** An independent adversary (≠ author) was tasked with passing the
provenance gate while producing a misleading dossier, and succeeded — a board-grade artifact that
inverted a $1.18M-vs-$0.34M cost comparison, hid a 6-hour outage and a lapsed attestation, and drew
a 19x-reversed chart, at exit 0 with zero failures. The diagnosis was exact: the gate verified that
citations **resolve**, never that they **agree**. Referential integrity was airtight — 19/19
structural attacks caught — while every *semantic* relationship went unchecked. The IR already
carried everything needed (`metric.value`, `direction`, `weight`, per-cell `source_claims`), so the
data model was right and the checks were simply never written.

Nine now close it, each with a test and each mutation-verified: a chart point contradicting the
claim it cites; a `display` string overriding its own `value` (one field, no arithmetic, total
inversion); stacked parts missing their cited total; a verdict that is not the argmax of its
declared weights; a blank scorecard cell whose evidence exists but went unused; `not_checked[]`
filled with boilerplate or marked entirely inconsequential; evidence years staler than the dossier;
and an inflated `y_max`, since truncation is only one of two ways to lie with an axis.

The sharpest structural finding: **`ch.form` was read by the gate and ignored by the renderer**,
which draws every chart as proportional bars — so `form: "line"` bypassed the truncation check while
still rendering truncated bars. `MAGNITUDE_FORMS` was guarding a rendering that did not exist. The
check now gates on what is *drawn*, not what is *declared*.

Two limits are **surfaced rather than hidden**: a weighting can decide an outcome on its own (when
one criterion outweighs all others combined the build warns, because arithmetic cannot refute a
rigged weight — only disclosure can), and summary-vs-claims plus recommendation-vs-its-own-citations
remain semantic judgements outside `f=0` reach. `SKILL.md` now says so. The rendered footer no
longer claims "gates passed" — that read as a certificate over the *conclusion*, and was
load-bearing in the adversary's deception; it now states exactly what was verified and closes with
"a check of the evidence, not an endorsement of the conclusion".

Composes, never duplicates: zero new design systems, zero new per-format renderers, chart form and
colour delegated to the bundled `dataviz` skill.

### Added — `chief-of-staff` (Oikonomos): the operator work-focus conductor — human twin of `reactivate`/Entelecheia

The operator-facing counterpart of the agent-facing `reactivate` conductor: **Entelecheia** orients a fresh
amnesic **agent** at cold-wake; **Oikonomos** keeps the **operator** (human) on focus across live work. ONE
front-door answering *"what should I focus on now? who asked me for what, by when? any loose ends?"*

- **`skills/chief-of-staff/SKILL.md`** (v0.1.0, soul-name **Oikonomos** — Greek *οἰκονόμος*, the household
  steward; root of both *economy* and *ecosystem*, resonating with the operator's Eko-System) — a **route-never-reimplement**
  conductor with a 5-phase pipeline: **GATHER** (delegates `work-compass` — ONE N-Tree of all scattered work across the
  7 CPT domains) → **PRIORITIZE** (delegates `pulse`'s Eisenhower 2×2, the maos-resident core; optionally the richer
  user-scope `ops-strategist` 4-lens at `--depth full` **if present**) → **SURFACE** (the newly-authored people-ask view
  *who·when·by-when*, a **read projection over EXISTING tracker fields** — Jira `reporter`/`duedate`, GitHub author/milestone
  — NOT a new store) → **BRIEF** (`morning-briefing` 7-section SitRep contract) → **PRESENT** (one operator briefing:
  ▶ next-action · Eisenhower quadrants · ⏰ who-asked/by-when · 🧹 loose-ends, read-only). Adds ONLY the genuinely-absent
  pieces (the people-ask projection, the `tag`/`categorize` verbs, the unified front-door); reimplements no aggregation or
  Eisenhower logic. **Read-only by default** (writes/notify/schedule printed for approval), **on-demand only** (no hooks —
  MAOS stays the sole conductor), **Layer-pure** (runs fully on the maos-resident core; `ops-strategist` never a hard dep).
- **`commands/chief-of-staff.md`** — thin `/chief-of-staff` wrapper delegating to the skill (`--mode
  catch-up|drift|who-owes-me|full`, `--depth quick|full`, `--scope`, `--who`, `--lang`, `--json`).
- Distinct from siblings: `maos-concierge` (framework-facing) · `work-compass` (aggregation engine it routes to) ·
  `pulse` (single-session re-orientation) · `reactivate`/Entelecheia (the agent-facing twin) · `ops-strategist`
  (the optional user-scope brain). Named by `skills/anima` per the naming authority.

## [1.22.1] - 2026-08-10

### Fixed

- Sync `packaging/opencode-maos` version to plugin SSOT; wire `validate-skill-frontmatter` into `tests/validate-plugin.sh`; extend `version-sync.yml` to package manifests
- `.agents/skills/multi-agent-os/SKILL.md` + `.claude/skills/multi-agent-os/SKILL.md`: add Agent Skills frontmatter (`name`/`description`) so `npx skills` no longer skips them
- Replace stale auto-generated "TypeScript PascalCase" body with accurate MAOS multi-harness contributor skill

### Added

- `scripts/validate-skill-frontmatter.sh` + `npm run validate:skills`
- `docs/multi-host-packaging.md` install matrix + agent id notes

## [1.22.0] - 2026-07-22

### Added — `reactivate` (soul-name *Entelecheia*): cold-start reactivation conductor for amnesic agents

- **`skills/reactivate/SKILL.md`** + **`commands/reactivate.md`** — a thin **conductor** that wakes an agent
  holding no context: classifies the **consumer** first, orients (`pulse`), recovers the unstated intent
  (`goal-recovery`), deliberates (**THINK**), optionally deepens (`enhance-pipeline` → `converge` →
  `praxis-audit`), then **presents** ranked recommendations routed to the consumer's own form — pt-BR via
  the ask-tool for a live human, a persisted ranked set for a deferred human, a typed JSON
  `recommendation-set` envelope for an agent/subagent/abiotic consumer. **Explicit operator instruction
  overrides every computed condition.**
- **Composes, does not reimplement**: phases 1/2/4 delegate to `pulse`, `goal-recovery`,
  `enhance-pipeline`/`converge`/`praxis-audit`; the act-or-persist decision reuses the
  `convergence-engine` **Return-Gate** verbatim — the conductor adds **no new authorization**.
- **Newly authored only where the family had a genuine hole**: a **THINK** step (no sibling skill
  deliberates over the *decision* — they analyze the object or critique the flaw), a **data-sanitize**
  gate (the chain sanitizes *rhetoric* via `converge` Invariant 6; nothing sanitized *data* before
  presenting), and **one unified PRESENT** (the parts were split across three skills).
- **The zero-artifact branch** — `pulse` correctly **stops** on a true cold start (`fresh start` /
  `all clear`). That is precisely the case this conductor exists for: it continues, enumerating
  invocation → working directory → reachable capability, and when all are empty emits an **honest
  nothing** rather than a fabricated prior state.
- **Invariant**: `converge` is **never** the exit step — its Invariant 6 (*audit-not-persuasion*) forbids
  framing a preferred answer; the recommendation is a downstream transformation at the PRESENT layer.
- Named by `skills/anima` per the host naming authority (system-name `reactivate`; soul-name
  *Entelecheia* — Aristotle, *De Anima* II.1, the second entelechy: latent knowledge moved into exercise);
  recorded in `bin/artifact-registry`.

### Release note — this entry documents an ALREADY-CUT version, it does not cut one

⚠️ **Corrected 2026-07-30 during the PDCA rebase.** This section originally claimed *"cutting 1.22.0 is
what makes the auto-reload-after-compaction half actually fire"*. Measured against `origin/main` at rebase
time, that is **no longer true** and would have shipped a false statement:

- `.claude-plugin/plugin.json` on `main` **already declares `1.22.0`** — the bump landed independently via
  `1a35fdf` (`research-dossier`, #287/#288), not through this PR. Our `plugin.json` diff against `main` is
  now **empty**: this PR no longer performs a version bump at all.
- `hooks/hooks.json` on `main` **already declares `PostCompact`** (verified: 1 occurrence, alongside
  `PreCompact`), so the auto-reload half is already wired for consumers.

What this PR actually contributes to the release is the **missing CHANGELOG heading**: `main` carries the
`1.22.0` *version* with **no `## [1.22.0]` section** documenting it (verified absent on `origin/main`). This
entry fills that gap and records the `reactivate` conductor under it — the version was cut silently, and a
released version with no changelog section is the same undocumented-state problem one layer out.

### Added — deterministic session-handoff spine (auto-save-before-compact → auto-reload-after-compact) (#273)

- **`plugin-scripts/governance/lib/seed-io.sh`** — shared multi-writer seed I/O lib: `seed_dir` (honors
  `POSTFLIGHT_SEED_DIR`, else the absolute git-dir/maos — the SAME path all producers/consumers resolve),
  `seed_is_rich`, `seed_lock`/`seed_unlock` (mkdir-lock + epoch stale-reclaim, ~3s spin then give-up-never-block),
  `seed_write_atomic` (tmp→mv). Guarantees the PreCompact writer and the PostCompact merger target the identical file.
- **`plugin-scripts/governance/postflight-postcompact.sh`** + `PostCompact` hook wiring — fires right after the harness
  compacts; MERGES the harness `compact_summary` into `params.compact_summary` of the SAME continuation-seed. Secret-scans
  BEFORE persisting (⛔: a summary may quote code with live secrets → text dropped + `redacted:true`), 16 KiB size-guard,
  lock-serialized + atomic merge (synthesizes a minimal skeleton if PreCompact was skipped). Fail-open — never `exit 2`
  (a PostCompact veto during an API-limit-recovery would fail the request), always `exit 0`, no-op without jq/lib.
- **`plugin-scripts/governance/reload-session.sh`** + `SessionStart` wiring — the ONLY hook that injects context ACROSS a
  compaction (`additionalContext`, phrased as FACTS). Reads the seed from the FILE (not stdin) → immune to the undocumented
  PostCompact↔SessionStart ordering (monotonic enrichment on disk). Predicate: `source=compact`→inject; `resume`→opt-in
  (`MAOS_RELOAD_ON_RESUME=1`); `startup`/`clear`→never. Deterministic jq render (goal→dod→next_actions→gaps→compact_summary
  →refs→resume_instructions), bounded ≤10k truncation at a line boundary with the `/maos:session-reentry`+`/maos:preflight`
  footer ALWAYS surviving. Always `exit 0`, always valid JSON, never fabricates (no seed / no jq → nothing).
- **`postflight-precompact.sh` enriched** — derives `refs` (git·ticket via `[A-Z]{2,}-[0-9]+` over branch›last-commit·session·
  transcript·cwd), stamps `contract_version:1.3.0`, and — THE LYNCHPIN — writes **upgrade-only** under `seed_lock`: the
  deterministic skeleton NEVER clobbers a richer `/maos:postflight` seed (`seed_is_rich` skip). **`/maos:postflight` P3 PERSIST**
  now upgrades the canonical `continuation-seed.latest.json` in place (`kind=rich-synthesis`, preserves any fused `compact_summary`).
- **Continuation-seed contract v1.3.0** (`skills/postflight/references/continuation-seed-contract.md` + template) — adds
  `params.kind` (enum `deterministic-snapshot|rich-synthesis`, upgrade-only) + `params.compact_summary` slot; registers the two
  new producers (postcompact) + consumer (reload). Verified end-to-end: PreCompact→postflight-rich→PreCompact-again(lynchpin
  held)→PostCompact-fuse→SessionStart-inject; secret-scan redaction confirmed.
- **`skills/ooda-loop/bin/render_dod_as_prompt.py` + `dod-recovery` mode** (skill v0.1.0→0.2.0) — the deterministic ORIENT
  projection that turns a Prisma `measurement_spec` into a validator-gated `dod-as-prompt` envelope (acceptance ← material
  D/T leaves, J excluded; kpis; `termination_predicate` = the driver `--condition`). Correct-by-construction, self-gated
  against `goal-recovery/bin/validate_envelope.py` (fail-closed: refused render emits nothing, exit 3). Adds
  `--only=observe|orient|decide` with **`--only=orient` = `dod-recovery`** (recover/ingest goal → derive+emit DoD; no
  DECIDE/ACT) + `--for-goal`. A MODE, not a new skill (honors the prior "standalone dod-recovery = over-engineering" decision).
  Closes the R4 gap: the `dod-as-prompt` wire had a schema/example/validator/4-consumers but no deterministic authorer.

### Added — `derive-system-from-goal` (Hodos): the vehicle deriver at ooda-loop ORIENT-b (#264)

The executable surface of the **Lei do Sistema** (*"dada a meta, construa o sistema ANTES de persegui-la; meta sem
sistema é intenção sem ação"*) — akasha `[C22]` + the `anti-theater-grounding-protocol` Layer-5 **R9** gate are the
law's text and fire-point; this is its runtime. Closes the ORIENT gap the recon proved: `goal-recovery` recovered the
intent and Prisma measured the destination, but **nothing authored the route** — `ooda-loop` went `dod-as-prompt →
gate → gap-loop` with DECIDE as a pure gate that never authors.

- **`skills/derive-system-from-goal/SKILL.md`** (v0.1.0) — answers *"what is the smallest system that conducts to this
  goal?"*. P1 MINIMAL (BJ Fogg tiny-habits) · P2 CONSISTENCY-over-INTENSITY · P3 THE-SYSTEM-IS-THE-MANAGED-OBJECT ·
  REVISION guard (high adherence + absent outcome ⇒ falsify the **system**, don't blame the executor — the anti-Eliason
  counter the source material lacks). **P0.5 GOAL-SHAPE gate**: a one-shot/bounded goal exits with `N/A` and no envelope
  (*a plan IS its system*) — the Gordian floor that keeps a typo-fix from earning a "system".
- **`skills/derive-system-from-goal/templates/system-as-prompt.schema.json`** + **`skills/derive-system-from-goal/templates/system-as-prompt.example.json`**
  — the typed envelope (implementation-intention trigger→action
  + cadence + signal + REV), mirroring `dod-as-prompt`: `data.layer:"community"` const, `data.contract` +
  `contract_version`, digest-idempotency + SpecError + exit codes.
- **`skills/ooda-loop/SKILL.md`** — **ORIENT-b** branch added to the composition table; the DECIDE gate now validates
  *all APPLICABLE* envelopes (`system-as-prompt` is N/A for a bounded goal — the `{goal, dod}` pair suffices), so a
  one-shot task never blocks on a missing third envelope.
- **`skills/goal-recovery/bin/validate_envelope.py`** + **`skills/goal-recovery/tests/run-tests.sh`** — the shared validator learns the new
  type (reused, not duplicated); 20/20 envelope tests green.
- **Honesty retained by design** (grep-gated at review): the source video is labeled **anecdote, n=1** (the weakest
  evidence in the dossier — the 3 steps map to real research, the raw "systems > goals" thesis is *not* adopted); the
  **Eliason counter-critique** (*systems without goals = mediocrity*) is carried, resolved by keeping goals as
  direction; and the **Metron tension** is stated — "counting executions" is activity-blacklisted, so the admissible
  signal is *"the mechanism still fires — and does firing still move the goal?"* (decision-gated + outcome-anchored,
  precedent SLI S6 drift-signal).

## [1.21.0] - 2026-07-15

### Added — memory-hygiene trio: sleep-time curator (ADR-012) + gateway spec (ADR-013)

- **`docs/adrs/ADR-012-memory-curator-sleep-time.md`** (#267) — accepts the Mnemosyne v2 *sleep-time* extension
  (EXTEND, not re-forge): pointer-freshness · promote/demote tiering · deterministic read-only pre-scan, with
  verbatim safety bounds (read-only out-of-session · tiering-never-deletion · proposals-only for governance).
- **`bin/memory-curator-sweep.sh`** + **`tests/test-memory-curator-sweep.sh`** (18 asserts) + **`agents/memory-curator.md` v2** (#268) —
  the ADR-012 forge: 7-check deterministic READ-ONLY sweep (`index-over-cap` · `dangling-ref` w/ path-traversal
  guard · `orphan-file` · `stale-marker` · `journal-accumulation` · `dup-title` · `pending-artifact`), bash 3.2 + jq, JSON envelope, exit
  `0 clean · 1 error · 2 findings`. Read-only guarantee cksum-locked by the test suite; false-orphan and
  out-of-corpus-ref classes fixture-pinned. Dogfood cycle 1/2 ratified on the real corpus (6 genuine findings).
- **`docs/adrs/ADR-013-memory-crud-gateway.md`** (#269) — accepts the Phase-3 *executor* design: ONE canonical
  memory-CRUD owner ("others ask IT") — 7-verb narrow API (create/read/update/archive/search/neighborhood/index),
  bin + skill (NOT a new MCP server; zero always-on cost), §I/O contract (single-JSON-stdout envelope; exit codes
  aligned with the `bin/artifact-registry` CLI-mutator family, precedent #223), `archive` as the only removal verb,
  advisory-first adoption (directed → WARN → BLOCK, operator-ratified). Build = next phase per the ADR's DoD.

## [1.20.0] - 2026-07-14

### Added — `artifact-registry`: dedup-memory for Anima (naming) & Forge (creation)

- **`bin/artifact-registry` (`record` + `lookup`) + `docs/artifact-registry-spec.md` + `tests/test-artifact-registry.sh`** —
  closes a real gap: Anima does a live *namespace* collision-`Grep` and Forge a live *DRY/PR-state* probe, but **neither
  persists a log of its own past decisions**, so a *synonym* of something already named/created slips through a slug-grep
  (`session-method-audit` returns nothing yet `praxis-audit` already exists for that intent). This adds the missing
  **decision-memory**: every **name** (Anima) + every **create** (Forge) is recorded once, and `lookup` matches on
  **exact slug AND fuzzy purpose** (token-overlap over purpose+slug+aliases) → verdict `DUP-RISK`/`CLEAR` — catching the
  synonym a slug-grep misses. Wired into **Anima** (§5 lookup-before-deciding · DoD record-after) and **Forge**
  (step-1 DRY-probe lookup · step-8 record-after-write); Anima records the `name`, Forge the `create` — two faces of one
  artifact, not a duplicate. Reuses the `dogfood-ledger` pattern (POSIX bash 3.2 + jq · `~/.claude/audit/*.jsonl` ·
  mkdir-lock atomic append · [C06] exit codes); machine-local gitignored working-memory (advisory, never a hard block —
  the decider still owns the call per `naming-authority`). Test 9/9 PASS incl. the synonym→DUP-RISK proof.

### Added — `praxis-audit`: self-referential session-method audit (OODA "Macro-2")

- **`commands/praxis-audit.md` + `skills/praxis-audit/SKILL.md`** (`/maos:praxis-audit`, v0.1.0) — turns
  the firing/theater lens onto THIS session's OWN enacted methods/tools/protocols (the *how*), a sibling
  of `goal-recovery`'s *what* and `corpus-firing-audit`'s standing *corpus*. A **RECON** pre-step (probe +
  capability-detect the enacted-tool sources) then the core phases that reimplement NOTHING:
  **RECAP** (enumerate the session's enacted tool-use → praxis-register, kind-tagged) →
  **AUDIT** (retargets the `corpus-firing-audit` lens onto session praxis: FIRED-WELL / THEATER /
  INCONSISTENT / MISFIRE / GAP, evidence-cited, cure ranked `sharpen-fire-point > add-passive-rule`) →
  **RESEARCH** (`enhance-pipeline` EXPAND) → **COUNCIL** (`convergence-engine` dispatches
  `perspective-trio` + `persona-pipeline` + `red-team` → `converge`; a finding survives only if an
  INDEPENDENT seat confirms it — verifier>generator, red-team-the-verdict, kills false-positive
  self-flagellation) → **FIX** (`gap-loop` drives confirmed method-fixes, worktree-disciplined,
  `--auto-merge=hold` default per EKO-66). Read-only through COUNCIL; FIX is the only mutating phase and
  is gated + `--dry-run`-skippable. Fills the audit-family seam: `corpus-firing-audit` = standing corpus ·
  `end-of-action-self-audit` = produced result · **`praxis-audit` = enacted method**. Notation-free
  collapse of the operator's hand-invoked "Macro-2" (`/deep-research ... procure por gaps/theater nos
  metodos desta sessão | /quiesce ...`) into a single self-evident invocation. Anima-named (`praxis-audit`;
  rejected runner-up `session-method-audit`). Composes existing primitives (corpus-firing-audit lens,
  enhance-pipeline, convergence-engine + its council seats, gap-loop); delta = the self-referential
  subject + the audit→fix wiring. Lean `SKILL.md` (<12KB Goldilocks) + on-demand `reference.md`
  (rationale/proofs/dogfood log — [C07b] inline-vs-spec). `dogfood_status`: first `--dry-run` cycle
  recorded 2026-07-14 (converges with the PR bot council on the one real misfire). 6/6 self-validity ·
  `scope-discipline` 6Q · `anti-theater` 8Q. No separate protocol file (methodology inherited — matches
  `corpus-firing-audit`'s self-contained precedent; DRY/YAGNI).

### Added — WAVE 6 T8-core: intake gatekeeper (deterministic-floor triage)

- **`mcp-tools/maos-mcp-hub/lib/registry/gatekeeper.py`**: `IntakeGatekeeper` — deterministic triage
  of inbound candidate tool DESCRIPTORS on the existing floor SSOTs (composition, zero
  re-derivation): **F1 known-verdict** (`evals/fixtures/intake_verdicts.yaml`, WT10 — an EXCLUDED
  record blocks with its evidence + `safe_successor`; any dispositioned record routes to itself,
  re-intake = HITL) · **F2 flag-veto** (the T9 `_COMPROMISED_FLAGS` set blocks outright;
  abandoned-class flags become floor warnings) · **F3 conductor-isolation**
  (`plugin-scripts/governance/lib/conductors.txt`, RULE-011 — a conductor-class candidate is never
  plain-install eligible; isolated routes only). **Never-auto-accept is structural**: the closed
  `ALLOWED_VERDICTS` vocabulary (`blocked | isolation-required | already-dispositioned |
  hitl-required`) has no "accepted" member — acceptance is exclusively a human act.
  Reject-by-default: malformed candidates are blocked fail-closed. CLI
  `python -m lib.registry.gatekeeper` with the JSON fail contract. Scope = the T8 NARROWED core
  (tasks.md WAVE-6 note); the per-PR ceremony (ADR/changelog emission, sandbox, payload scanning)
  stays deferred until inbound PRs exist.
- **`mcp-tools/maos-mcp-hub/tests/test_hub_gatekeeper.py`**: 10 tests proving both acceptance
  halves — planted-malicious blocked (synthetic `live-threat-npm-keys` flag + the LIVE GSD
  rug-pull fixture row with safe-successor surfacing) and never-auto-accepts (structural
  vocabulary assert + HITL invariant over a candidate spread) + conductor isolation (live overlay
  + synthetic tmp-repo) + determinism + CLI contract.

### Added — `signoff` verb + postflight P3.6 BROADCAST: discoverable continuation marker (ADR-010)

- **`commands/signoff.md` + `skills/signoff/SKILL.md`** (`/maos:signoff`, v0.1.0) — the operator's
  end-of-session **sign-off / encerramento** verb. A thin **OODA-framed** composition
  (Observe=recon + the complete 10-item hunt · Orient=root-cause + anti-theater + Eisenhower ·
  Decide=Taxis disposition · Act=drive-to-green + sweep + ticket-sync + seed + **broadcast** +
  spawn + full git) that reimplements NOTHING — it composes `quiesce` (`--converge`) +
  `postflight full --broadcast --spawn`, with **BROADCAST default-ON** (the point of a sign-off is
  to close cleanly *and* leave a discoverable trail). Anima-named (`signoff`; rejected runner-up
  `disembark`).
- **`skills/postflight/SKILL.md` v0.7.0 → v0.8.0** — adds **P3.6 BROADCAST** (opt-in `--broadcast`;
  OFF by default on `postflight`, default-ON in `signoff`) and completes **P2 DEBRIEF's 10-item
  close-out HUNT** (fails · errors · warnings · risks+mitigations · gaps · pendings ·
  decisions-not-taken · unasked-Qs · unanswered-Qs; each atom dispositioned fix-now / ticket / seed
  / drop — no silent drop).
- **`bin/continuation-broadcast.sh` (v0.2.0) + `bin/tests/continuation-broadcast.test.sh`** — the
  deterministic P3.6 executor: injects a **bounded, structured, byte-idempotent back-pointer MARKER**
  (to the P2.5 continuation ticket + P3 seed) into work artifacts — the exit **commit trailer**
  (`Continue-Here: <key> · seed:<path>`) + the open **PR body** (idempotent upsert via `gh`) under
  `--scope conservative` (default), plus caller-named **docs/changelogs** under `--scope all`
  (**ADRs refused**). Guardrails: `--dry-run` default · `MAOS_BROADCAST=0` kill-switch · idempotent
  upsert (never accumulate) · metadata-only (sanitized) · NOOP when nothing pending · audit-trail.
  - **v0.2.0 MoE-council security hardening** (adversarial verify pass, verifier>generator): the
    upsert is **fail-closed** on any malformed/duplicated/out-of-order sentinel state (whole-line
    matched) so a hand-edited/merge-mangled PR body or doc can **never** be mass-deleted-to-EOF or
    duplicated; the **seed referent is verified to exist** before emitting (no "promise with no
    backing" — an unfound `--seed` is dropped, noop if nothing else backs it); the block is
    **byte-idempotent** (no timestamp → re-apply is a true no-op) and **self-declares stale**;
    ADR/decision-record refusal is **case-insensitive** + covers MADR `decisions/` + **refuses
    symlink targets**; payloads carrying a sentinel/comment/newline are refused; `shift 2` arg-guards
    (no bash-3.2 infinite-loop on a trailing value-flag); `mktemp` fail-closed (no predictable
    `/tmp`). **20-assertion safety suite** (idempotency · byte-idempotence · dry-run-default ·
    fail-closed-on-malformed · ADR/MADR/symlink-refusal · payload-injection · unbacked-seed-drop ·
    kill-switch · sanitize).
- **`docs/adrs/ADR-010-continuation-broadcast.md`** — reconciles the marker with `exit-hygiene.md`'s
  anti-breadcrumb rule: a **structured back-pointer ≠ a free-form "fix next session" TODO** — it is
  exit-hygiene's own *"registered with traceability"* (Axiom 4 + Delegation gate) surfaced at the
  point of future contact (structured · idempotent · bounded · pointer-only · noop-when-clean).
- **SSOTs**: `skills/postflight/references/continuation-broadcast-protocol.md` (marker shape/sinks/
  guardrails) + `skills/postflight/references/close-out-hunt-checklist.md` (the 10-item hunt +
  disposition rubric). **`continuation-seed-contract.md` v1.1.0 → v1.2.0** — 1 new OPTIONAL field
  `risks` (`{risk, mitigation, severity?}`), the seed home for the hunt's forward-looking half.
- **`tests/validate-plugin.sh`** — new validation block (broadcast script exists+executable+
  dry-run-default+kill-switch · test-suite green · signoff skill/command frontmatter · SSOT docs).
- DRY: BROADCAST **points at** the P3 seed + P2.5 ticket — it reinvents neither; `signoff` composes
  `postflight`/`quiesce` — it reimplements neither.

### Added — WAVE 6 T9: TTL & freshness enforcement (registry + console)

- **`mcp-tools/maos-mcp-hub/lib/registry/hub_registry.py`**: the spec's "Freshness + rollback" requirement is now fully
  enforced — (1) **every record carries `ttl` + `last_validated`** (first-party records get the
  `OWN_TTL_DAYS = 90` re-validation deadline, the ttl-policy skill's Protocol/Standard cadence;
  presence enforced by the `all_required_fields_present` invariant); (2) new **`upstream_status`**
  field (`active | abandoned | compromised`) derived from intake-fixture flags
  (`rug-pull-confirmed`/`live-threat-npm-keys` → compromised; `stale`/`404-not-resolving`/
  `abandoned` … → abandoned) — the scenario's date-independent branch, firing today on the live
  GSD/awesome-design-tools rows (the GSD/MemPalace lesson); (3) **`eject_candidates()`** now
  returns `{id, reason}` records covering BOTH branches and is always surfaced in
  `report().invariants` (candidates are HITL-surfaced, never auto-ejected).
- **`mcp-tools/maos-mcp-hub/lib/registry/console.py`**: new 7th view **`freshness`** (+ CLI `--today YYYY-MM-DD`) — the
  HITL surface listing eject-candidates with reasons plus every record's ttl/last_validated/
  upstream_status (deterministic: `today` is an explicit parameter, never the wall clock).
- Tests: +6 (both scenario branches on the live fixture · every-record-carries-ttl · synthetic
  stale golden fixture · freshness view + CLI smoke) — hub suite 388 passed.

### Changed — ADR-007 amended: publish-by-default doctrine (per-tile thaw)

- **`docs/adrs/ADR-007-curated-community-integration-platform.md`**: status `Exploratory/DRAFT (FROZEN)`
  → **`DRAFT (thawed per-tile)`** under the operator's publish-by-default doctrine correction
  (2026-07-10): built first for our own use; publishing = the contribution (adoption is each community
  member's sovereignty, **not** our validation gate). Only the market-validation strand of the
  2026-06-28 freeze is retired; the anti-theater strand (identity earned, never declared) and the
  honest-cost strand (building tiles ≠ operating a perpetual public service) stand, plus a
  named-consumer-today guard against silent scope re-import.
- **WAVE-6 re-sequenced by internal utility**: T9 ttl-freshness → T8 gatekeeper-core (per-PR ceremony
  deferred) → T7 slot-adapter (on first real vendored integration) → T10 hardened-distributor (DEFERRED).
  Companions synced: chapter README wave-table (demand-gate removed; CI floor verified green
  2026-07-10), `openspec/changes/maos-hub-console/tasks.md` (re-sequencing note),
  `research/agentic-moe-2026/20260629-demand-probe-post.md` (reframe banner; §D kill-criterion
  annotated historical/calibration-only; post now links the shipped `bin/conflict-checker.py`).
  Issue #183 retitled to an optional dissemination post (operator-sovereign, no deadline).

### Added — MAOS-Tips: session-start discoverability nudges (ADR-008)

- **`plugin-scripts/session-tip.sh`** (5th SessionStart hook): surfaces ONE curated tip about a maos
  agentic-tool per new session so the ~116 tools (63 skills + 25 cmds + 28 agents) become discoverable
  — *what it does · when to use it · how to invoke it*. Fires only on `.source ∈ {startup, clear}`
  (skips `resume`/`compact`), one per session (`session_id` idempotency) + a no-repeat seen-ledger at
  `~/.claude/maos/tips-state.json` (atomic-mv + symlink-guard; never committed). Advisory, always exits 0,
  degrades to a silent no-op if `tips/` or `jq` is absent. **Recon**: the native "Message from <org>:"
  banner is `companyAnnouncements` (org-server-side, not plugin-writable) — the hook channel is the
  community-portable substitute.
- **Silenceable + tunable**: `MAOS_TIPS=off` · `MAOS_NO_TIPS=1` · `~/.claude/.maos-no-tips` silence it;
  `MAOS_TIPS_EVERY=Nd` throttles to ≤1/N-days; `MAOS_TIPS_LANG=pt-br` reserved (v1 catalog is en-US).
- **`tips/catalog.json`** — 16 seed tips + `families{}` routing (all → `maos-concierge`). **Hybrid source**:
  hand-curated copy + CI-validated integrity.
- **`tips/validate-tips.sh`** — anti-orphan / anti-rot CI gate: fails the build if any `tool_path` is
  orphaned, a `family`/`route` doesn't resolve, or a tip's family drifts from the tool's declared
  `metadata.family` (family-sync). Wired into `tests/validate-plugin.sh`.
- **`commands/tip.md`** (`/maos:tip`) — on-demand tip (`--family <f>`), plus `--emit-announcements [N]`:
  prints paste-ready startup-announcement strings so an operator can replicate the native banner in their
  own `settings.json` / org console. **The plugin never writes settings** (HUMAN_DOMAIN).
- **`tips/inference.md`** (selection logic) · **`tests/governance/test-session-tip.sh`** (behavior fixtures:
  opt-out · skip resume/compact · no-repeat · idempotency · announce · degrade) · **`docs/adrs/ADR-008-*.md`**.
- DRY: a tip is a 1-line PUSH nudge + route to the concierge; depth stays in the concierge (not restated).

### Fixed — `voice` skill renamed to `voice-director` (host `/voice` slash-command collision)

- **`skills/voice/` → `skills/voice-director/`** (`name: voice` → `name: voice-director`). Skills
  auto-register as `/<name>`, so the skill named `voice` still exposed a `/voice` command that
  collided with the host's native `/voice` push-to-talk INPUT mode — even though the operator-facing
  command had already been renamed `/voice` → `/speak`. The distinct, specific name closes the last
  collision surface; `/speak` (`commands/speak.md`) stays the operator entry point and `bin/speak.sh`
  the producer.
- Reference sync: `commands/speak.md` (`Skill` call `skill: "voice-director"` + `skills/voice-director/SKILL.md`
  path), `bin/speak.sh` header comment, `skills/README.md` catalog row, and the three consumers
  (`opera-debrief`, `morning-briefing`, `content-recast`) that route `--media audio-voice` / `--format voice`
  to the skill. Internal `cross_link_slug` + `[[voice]]` slug bumped to `voice-director`.

### Fixed — gateway action-count drift 105 vs 104 (issue #202)

- **Test-suite action-count SSOT** (`mcp-tools/maos-mcp-hub/tests/conftest.py`):
  `EXPECTED_GATEWAY_ACTIONS` + `EXPECTED_TOTAL_ACTIONS` (= 105) — the ONE bump point when a
  gateway gains/loses an action. `test_gateway_discover.py` (per-gateway + cross-gateway
  totals) and `test_hub_registration.py` (startup-log line) now consume it — closes the
  drift class where PR #151 added `pull_request.decline` (105th action) without updating
  three hardcoded `104` assertions (pre-existing RED on clean main, surfaced in #201).
- Doc sync to the real count: `hub.py` self-description/docstring/section header,
  `mcp-tools/maos-mcp-hub/README.md` (×3) and root `CLAUDE.md` gateway table
  (jira 27 · bitbucket 56 · total 105 — was 3 bumps stale at 22/52/96).
- Boy-scout: removed stray empty file `mcp-tools/maos-mcp-hub/=6.0.2` (unquoted
  `pip install pyyaml>=6.0.2` shell-redirect artifact, accidentally committed in #201).
  Full hub suite: **382 passed** (was 379 + 3 failed).


### Changed — MVV Vision touch ratified + WAVE 4 closed (ADR-006 §Consequences follow-up)

- **`CLAUDE.md` §Organizational Identity (Vision)** — the MAOS-Hub MoE sentence proposed by
  ADR-006 §Consequences was **ratified by the operator (HITL) and merged via the dedicated
  PR #206 (2026-07-05)** — never auto-merged, per the bootstrap-SSOT escalation discipline
  (a `CLAUDE.md` bootstrap edit only lands in its own ratification PR, never in a lateral WT).
- Docs sync: ADR-006 §Consequences flipped `MVV touch (proposed)` → `(delivered)`; chapter
  roadmap SSOT (`research/agentic-moe-2026/README.md`) WT11-MVV row → 🟢 merged. **WAVE 4 is
  now 100% closed**; WAVE 6 (T7–T10 community front-door) remains at the operator gate
  (tracking: issue #204).

### Added — MAOS Agora conflict-checker (issue #182 — the ADR-007 re-ratification wedge)

- **`bin/conflict-checker.py`** — single input (a tool stack) → collision report over the 16
  curated incompatibility edges (`conflicts.yaml`), powered by the #180 gating-seam engine.
  Inputs: `--stack` · `--stack-file` · `--rule011` (composes the #188 single-conductor scan —
  detect → cross → report, zero re-implementation). Output: human report + `--json` logged
  fields (`schema maos-conflict-checker/1`, collisions[{a,b,layer,reason,engine_confirmed}],
  unknown_ids, verdict). Exit 0 clean · 2 conflicted. Every collision is cross-confirmed by a
  live `PolicyResolver.check()` (two independent derivations must agree).
- **`lib/gateway/policy.py`**: new `load_conflict_records()` (rich `{a,b,reason,layer}` edges);
  `load_conflicts()` now derives from it — one parser, two views, existing contract intact
  (16/16 policy tests green).
- **`plugin-scripts/governance/lib/conductors.txt`**: +1 superpowers signature
  (`plugins/cache/superpowers-marketplace`, the post-2026-06 Claude Code plugin layout) —
  a REAL detection gap found by the dogfood cycle (install present, both old paths missed).
- Tests: `bin/tests/test_conflict_checker.py` — 17 checks (golden 6-known-collisions ·
  engine-confirmation · determinism byte-stable · RULE-011 composition · CLI exit codes) +
  conductor-scan regression 23/23.
- **Dogfood cycle 001 recorded (complete, ratified)**: run on the operator's REAL environment —
  RULE-011 detected `gstack`+`superpowers` (user scope) → checker reported the genuine
  **superpowers × gstack L2 collision** ("competing always-on instruction layers"). The tool
  proved internal utility on first self-use — the #183 R2 demand-probe unblock criteria are met.

### Added — activation taxonomy applied + karpathy principles internalized (WAVE 5 / T6, ADR-006)

- **`skills/deliberate-coding/SKILL.md`** — MAOS-native articulation of the deliberation-before-
  coding principle family (Think-Before-Coding · Simplicity-First · Surgical-Changes ·
  Goal-Driven). **Patterns-only, zero upstream text** (the `karpathy-claude-md` intake is ADAPT
  with conditions `patterns-only + no-redistribution` — HF2: upstream README claims MIT but ships
  NO LICENSE file). **Credit retained** (Andrej Karpathy — inspiration; multica-ai/
  andrej-karpathy-skills — the popularizing repo). Being a first-party skill, it auto-derives
  into the T1 hub registry as `default-on-for-context`, MIT, license-clean — the native L0 floor.
- **Activation taxonomy applied to the upstream records** (asserted, not prosed): the live
  registry derives `karpathy-claude-md` → `opt-in` (license gate HF2, reason logged);
  `request_activation` refuses upgrades past the derived tier; the mis-attributed
  `forrestchang-andrej-karpathy-skills` (404) stays `excluded` and immutable.
- Tests: `tests/test_activation_karpathy.py` — 7 tests (tier + logged reason, upgrade refusal,
  excluded immutability, first-party derivation, grep-able credit, patterns-only markers,
  content-not-runtime check).


### Added — prose-intent engine (WAVE 5 / T5, ADR-006 + ADR-007)

- **`lib/registry/prose_intent.py`** (`mcp-tools/maos-mcp-hub`): prose need → **bounded interview
  (≤3 Qs)** → custom profile **DRAFT** (HITL). Deterministic pure-integer token-overlap vs the
  curated recipe catalog (tokenizer reused from T4 `context_rank` — one tokenizer, one behavior).
- **The mapping is SHOWN** (T5 acceptance): logged fields — `mapping[]` with per-token reasons
  (`prose 'legado' matches use-case …`), `draft_ids`, the exact draft YAML, `open_questions`.
- **Never auto-applies** (T5 acceptance): `applied: false` always; the module has NO write
  capability — applying routes through the ONE gated path (`console.py select … --confirm`, T3).
- Fail-closed at DRAFT time: `activation=excluded` ids are dropped + surfaced
  (`excluded_dropped`); intra-stack OR-alternatives (e.g. `spec-kit` vs `openspec`) become
  `open_questions` echoing the recipe's own HITL note — never a silent pick. Unmatched prose ⇒
  the ≤3-Q interview (answer domains from live data) — no fabricated mapping (anti-theater).
- Tests: `tests/test_prose_intent.py` — 13 tests (shown-mapping, never-applies incl. no-write-API
  assertion, determinism double-run at engine+CLI, excluded-dropped, conflict-as-open-question,
  bounded-interview).


### Added — context-aware ranking v1 (WAVE 5 / T4, ADR-006 + ADR-007)

- **`lib/registry/context_rank.py`** (`mcp-tools/maos-mcp-hub`): deterministic ranking of registry
  records by **work-compass project signals** (`bin/work-compass-aggregate.py --json` snapshot as
  INPUT — the collector is composed, never re-collected). Signal extraction ignores volatile
  fields (`generated_utc`, `last_ts`, `status`) so two snapshots of the same project state yield
  identical tokens; scoring is pure integers; total order `(-score, tier-rank, id)` —
  **same input → same ranking, byte-stable** (asserted at engine, view, and CLI surfaces).
- **The "why" is emitted** (T4 acceptance): every ranked entry carries `why: […]` — one reason per
  scoring contribution (`signal 'legacy' matches recipe 'legacy-refactor' (+1)` …); zero-score
  entries say so explicitly. `activation=excluded` records are never ranked.
- **Console integration**: the T3 `context-aware` scaffold now runs the engine when the CLI gets
  `--signals COMPASS.json` (malformed/missing snapshot degrades to the tier-ordered baseline,
  fail-safe + stderr diagnostic). `refactor`/`legacy` deliberately NOT stopwords (intent signals).
- Tests: `tests/test_context_rank.py` — 15 tests (golden ranking fixture, volatile-field
  invariance, byte-stability at CLI via double-run diff, excluded-never-ranked, fail-safe
  degradation).


### Added — hub console setup/config modes (WAVE 5 / T3, ADR-006 + ADR-007)

- **`lib/registry/console.py`** (`mcp-tools/maos-mcp-hub`): `HubConsole` — deterministic ASCII
  renderer + HITL-gated profile writer over the T1 `HubRegistry` and the T2 profile SSOT.
  6 views (`preset · category · use-case · context-aware · prose-intent · safe-mode`), all
  byte-stable projections of the DERIVED registry + the curated `recipes.yaml` catalog;
  `--help` / `--safe-mode` CLI flags; optional `--html` artifact (ASCII first-class).
  `context-aware`/`prose-intent` are registry-rendered scaffolds — engines land in T4/T5
  (each view says so).
- **Selection gates (logged fields, per the DoD-gate)**: `select --ids …` is conflict-checked
  against BOTH edge sources (curated conflicts.yaml ∪ per-record `conflicts_with`) →
  `verdict: refused` + `conflicts: [[a,b]]`; `activation=excluded` ids refused fail-closed;
  **no `--confirm` → `written: false, reason: confirmation_required`** — the profile is NEVER
  auto-applied. Confirmed writes round-trip through `lib.gateway.profile.load_profile`
  (`hub-profile/1.x`).
- **`maos-concierge` v1.1.0**: +2 modes — `setup` (hub console) and `config` (profile SSOT
  inspect/validate) — composing T1+T2; reimplements nothing.
- Tests: `tests/test_hub_console.py` — 28 tests (golden safe-mode fixture, byte-stability,
  conflict/excluded/confirm gates, T2 round-trip, live-repo CLI smoke).
- **Pre-merge bot-finding remediation (PDCA on #214)**: atomic profile write (tmp+replace —
  a truncated YAML would brick the fail-closed hub startup); empty selection refused
  (`reason: empty_selection` — an empty enforce-profile is a silent passthrough); `mode`
  vocabulary enforced at API level (not only CLI); `recipes.yaml` type-guards (malformed
  root/items never crash a view); unknown CLI flags error instead of silently no-oping;
  `validate_profile` (T2 SSOT) actually invoked before every write; token-plane surfacing —
  enforce-profiles built from registry TOOL ids emit `warning: enforce_profile_gates_operations`
  (the runtime gate checks gateway OPERATION tokens; plane unification tracked as T4–T6 design).

### Fixed — profile bot-finding remediation (post-merge PDCA of #210)

- **amazon-q 🛑 (CWE-22)**: `$MAOS_HUB_PROFILE` is now normalized (`expanduser().resolve()`) and
  restricted to `.yaml`/`.yml` targets — the hub can only be pointed at profile-shaped files
  (raise `ProfileError` otherwise). Operator-set env remains the trust model; this removes the
  raw-path read.
- **Copilot: schema fail-closed** — an unsupported `schema_version` (≠ `hub-profile/1.x`) now
  raises `ProfileError` instead of half-loading.
- **Copilot ×2: example ids corrected** — docstring + `profile.yaml.example` now use the REAL
  gateway operation tokens (`get`/`create`/`transition` …), with a pointer to level-1 discovery;
  the previous `get_issue`-style examples would have produced a deny-everything profile.
- Unused `dataclasses.field` import removed. +2 regression tests (13 green in the profile suite).


### Fixed — hub-registry bot-finding remediation (post-merge PDCA of #209)

- **F2 (High — Copilot + Qodo): conductor gate was inert** — `_load_conductors()` stored the raw
  `manager|signature-path` lines of `conductors.txt`, so `tid in conductors` never matched and the
  RULE-011 conductor cap only *appeared* to work (masked by license/conflict gates). Now parses the
  manager id (left of `|`); regression test asserts at least one conductor is capped BY the
  conductor gate itself.
- **F3 (Blocker — Qodo): tier upgrade via `request_activation()`** — non-always-on requests were
  granted unconditionally, letting a caller promote an `excluded` (supply-chain-veto) record to
  `opt-in`. Now: `excluded` is immutable via the API (re-derivation only) and any upgrade beyond
  the DERIVED tier is refused (downgrades allowed) — fail-closed restored.
- **F4 (High — Qodo): silent id collision** — `_add()` overwrote records; a third-party id could
  shadow a first-party tool in the SSOT. Now: first-derived wins (skills → agents → third-party
  precedence), every collision is recorded in `report().invariants.id_collisions`, and a
  cross-category collision FAILS the verdict.
- **F5 (Medium — Qodo): vacuous invariant** — `all_required_fields_present` checked dict KEYS of a
  dataclass (always true); now checks NON-EMPTY content of the critical fields (id · provenance ·
  derived_from · activation · license_spdx · rollback · security_status · category).
- **F6 (Medium — Qodo): falsy recipe ids** — `_load_recipes()` now skips empty/null recipe and
  tool ids.
- 7 regression tests appended to `tests/test_hub_registry.py` (38 total green).


### Added — profile-as-gating-input (T2 / WAVE 5) — the persisted enablement profile the hub honors

- **`mcp-tools/maos-mcp-hub/lib/gateway/profile.py`** — `HubProfile` + `load_profile()` (resolution:
  arg > `$MAOS_HUB_PROFILE` > `<hub>/profile.yaml` > None) + `resolver_from_profile()` — the
  persisted enablement-profile SSOT the WAVE-0 gating seam was waiting for (*"the active profile
  comes from OUTSIDE"*). Absent profile / `mode: advisory` / empty ⇒ `None` ⇒ passthrough
  (pre-WAVE-5 behaviour, 0-regression); a PRESENT-but-invalid profile raises `ProfileError`
  (fail-closed — never silently disables gating). `validate_profile(profile, registry)` refuses a
  profile enabling an `activation=excluded` id (supply-chain vetoes can't be re-enabled via YAML).
- **`hub.py` wiring** — ONE shared profile-derived `PolicyResolver` attached to every gateway
  router at mount (`router.policy = _hub_policy`); stderr banner when a profile is ENFORCED or
  loaded advisory-only.
- **`lib/gateway/policy.py`** — every DENY is now a **logged field**: recorded in
  `PolicyResolver.decisions` (bounded ring, `DECISION_LOG_MAXLEN=200`) + mirrored to
  `logging` (`maos_hub.policy` warning). Additive — decision semantics unchanged.
- **`profile.yaml.example`** — documented template (copy to `profile.yaml` to activate).
- **tasks.md T2 acceptance as logged fields (DoD-gate):** disabled tool → dispatch returns the
  structured `Blocked by policy` envelope AND `resolver.decisions[-1]` carries
  `{tool_id, allow: false, reason}`; conflicting tool → denied with `conflicting_with` populated
  (11 tests in `tests/test_gateway_profile.py`; ring-bound proof; registry fail-closed proof).
  Local suite delta vs pristine main = identical pre-existing env failures — zero regression.


### Added — hub-registry SSOT (T1 / WAVE 5) — plugin-level registry, derived not hand-maintained

- **`mcp-tools/maos-mcp-hub/lib/registry/hub_registry.py`** — `HubRegistry`: the plugin-level
  registry SSOT of `openspec/specs/maos-hub-registry/spec.md` (the SSOT the WAVE-5 console and the
  WAVE-6 integrator read). Records DERIVED from the repo's own sources — `skills/*/SKILL.md` +
  `agents/*.md` frontmatter (own tools), `evals/fixtures/intake_verdicts.yaml` (third-party:
  license/provenance/verdict→activation), `lib/gateway/conflicts.yaml` (WAVE-0 Phase-2
  incompatibilities, round-tripped), `plugin-scripts/governance/lib/conductors.txt` (RULE-011).
  Full spec field set per record (`activation` · `license_spdx` · `provenance` · `ttl` +
  `last_validated` · `rollback` · `conflicts_with` · `recipes` · `security_status` …) +
  `derived_from` (provenance of the derivation itself — the checkable "not hand-maintained" field).
- **`mcp-tools/maos-mcp-hub/lib/gateway/recipes.yaml`** — the Phase-2 §4 composition recipes
  promoted into structured data (one-time curated promotion, sibling of `conflicts.yaml`; source
  cited): 6 use-case stacks the registry projects into each record's `recipes[]`.
- **Spec scenarios as logged fields (DoD-gate honoured):** "a new skill ships" (synthetic-repo
  regeneration test) · "third-party proposed as always-on" (`request_activation` refuses on
  `license_spdx=NONE` / `conflicts_with` edge / non-vetted, reason recorded in `gate_decisions`) ·
  "two conductors selected" (`conflicts_roundtrip` invariant: registry graph == conflicts.yaml,
  every endpoint resolves to a record) · "upstream goes stale" (`eject_candidates(today)` flags
  past-TTL records — the GSD/MemPalace lesson). Deterministic verdict→activation map documented
  in the module docstring (EXCLUDED/ABANDON→excluded · SUB-AGENT/DEFER→opt-in ·
  INSTALL/ADAPT/ABSORB→default-on-for-context capped by license/conductor/conflict gates;
  `always-on` never granted to third-party at derivation).
- **`mcp-tools/maos-mcp-hub/tests/test_hub_registry.py`** — 20 tests incl. golden derivation over
  the REAL repo (62 skills · 32 intake entries) + CLI contract
  (`python -m lib.registry.hub_registry` → `verdict: pass`, exit 1 on any invariant violation).
  Additive; no plugin version bump (ADR-003). Local pre-existing env failures (py<3.10 unions,
  absent gateway deps) unchanged vs pristine main — zero regression.


### Removed — Layer-Purity: corp-overlay rules removed (KRDR #160 Phase-B item #1)

- **`rules/agent-delegation.md` [C14], `rules/exit-hygiene.md` [C13], `rules/forge-agent-design.md`
  [C14.1/RBAD] removed** — each was a corporate ("Organization") overlay of a generic community protocol that
  already lives in this repo (`protocols/agent-delegation.md`, `protocols/exit-hygiene.md`,
  `protocols/rbad.md` respectively), differing only by an `Organization` ↔ `Vek` label
  substitution across titles/headers/section-names — a genuine violation of Layer Purity
  (`layer-precedence-policy.md` Rule 2: community repos must never carry corp-specific content).
  Originally added as a batch in commit `eecf329` ("migrate 8 community protocols from user-scope");
  no prior CHANGELOG entry documented their creation, so there is nothing to mirror beyond this
  removal note.
- **Verified safe via recon before removal**: zero other files in the repo reference the 3 removed
  paths (only self-references, which vanish with the files); the 3 generic counterparts are
  confirmed vendor/org-neutral (0 Vek/Organization hits); no registry/manifest enumerates
  `rules/*.md` as a set; `rules/agent-scm.md` was investigated and **correctly excluded** — it is
  NOT a duplicate (no `vek-ai-toolkit` counterpart exists) and its content (generic SCM/git-provider
  engineer role) is genuinely community-appropriate.

### Docs — WT11 MAOS Hub reframe (WAVE 4) — series headers + published artifacts regenerated

- **`research/agentic-moe-2026/` series reframed** — a standardized, grep-able banner
  (`Reframe — MAOS Hub (ADR-006, Accepted 2026-06-29)`) inserted after the title of the 8 series
  files (`00-canonicalization` · `01a/b/c/d` · `02-ntree-moe` · `03-orchestrator-hub` ·
  `final-report`): the "ATH" hub of the series was ratified and realized as the **MAOS Hub**
  (ATH ⊂ agentic-moe-2026 ⊂ MAOS). History preserved — banners are additive, no rewriting of the
  dated 2026-06-27 record. *Acceptance (logged field, DoD-gate):*
  `grep -rl 'Reframe — MAOS Hub (ADR-006' research/agentic-moe-2026/*.md | wc -l` → `8`.
- **Published artifacts regenerated with the MAOS Hub framing** —
  `20260627-CONSOLIDATED.html` (retitled + cover reframe banner; `<title>` now
  "MAOS Hub (Agentic MoE 2026) — …"), `20260627-CONSOLIDATED.pdf` re-printed from the updated HTML
  (headless Chrome; PDF `/Title` metadata carries the new name — checkable field), and
  `20260627-exec-deck.pptx` title slide re-titled (3 runs patched via python-pptx).
- **MVV touch is NOT in this PR** — per ADR-006 §Consequences + ADR-007 §Status discipline the
  `CLAUDE.md` §Organizational Identity Vision edit is **HITL-escalated**: proposed in a dedicated
  ratification PR (operator merges; never a side-change in a lateral worktree).
- **WAVE 4 closes** (this was the WT11 docs slice): remaining backlog = WAVES 5–6 (console T1–T7,
  community T8–T10) per issue #204 + `openspec/changes/maos-hub-console/tasks.md`.

### Docs — ATH→MAOS Hub backlog living roadmap (status persisted)

- **`research/agentic-moe-2026/README.md`** — new §"Status do hands-on" living roadmap table (SSOT):
  WAVES 0–3 shipped (WT0 #187 · WT1 #188 · WT2 #189 · WT3 #197 · WT4 #198 · WT5 #199 · WT8 #200 ·
  WT10 #201), WT6 deferred / WT7 cut, WAVES 4–6 pending (WT11 docs+MVV-HITL, console/community per
  ADR-007 — tracking issue #204).
- **`docs/adrs/ADR-006-ath-moe-hub-adoption.md`** — §"Implementation status" appended as a pure
  pointer to the README SSOT table (no per-wave status duplicated in the ADR).

### Added — intake-batch verdicts (WT10 / P3, stories S10/S9) — the 26 experts dispositioned as data

- **`mcp-tools/maos-mcp-hub/evals/fixtures/intake_verdicts.yaml`** — machine-readable SSOT of the
  batch `agentic-tool-intake` dispositions for the agentic-moe-2026 landscape: 26 INCLUDED experts
  + graphiti BRIDGE + 5 EXCLUDED supply-chain reproductions (32 entries; verdict vocabulary
  INSTALL·ADAPT·ABSORB·SUB-AGENT·ABANDON·DEFER·EXCLUDED). Every verdict cites the existing
  research corpus as evidence (DRY — no re-research); star/license observations dated 2026-06-27;
  TTL `revisit: 2026-09-27`.
- **Supply-chain gate reproduced as data** (spec `maos-hub` → "Supply-chain gate"):
  `gsd-build/get-shit-done` ($GSD rug-pull → safe successor `open-gsd/gsd-core`) and `mempalace`
  (star-manip/unproven-claims class → `mem0ai/mem0`) are `blocked: true` records with evidence.
- **`mcp-tools/maos-mcp-hub/evals/intake_batch_eval.py`** — logged-field acceptance (DoD gate):
  checks A1..A7 incl. **A3 cross-SSOT** (the fixture's `conductor_class` must mirror the RULE-011
  enforcement registry `plugin-scripts/governance/lib/conductors.txt`, and no conductor may
  receive a plain INSTALL — the C1 single-conductor invariant asserted over the batch) and **A6**
  (every evidence ref resolves to a real repo file). `cd mcp-tools/maos-mcp-hub && python -m
  evals.intake_batch_eval` → `verdict: pass`; exit 1 on any violation.
- **`mcp-tools/maos-mcp-hub/tests/test_intake_batch.py`** — 16 tests: eval verdict + per-check
  parametrized asserts + the two named spec reproductions + cross-SSOT mirror + CLI contract.
- **`docs/adoption/intake-batch-2026-07-01.md`** — human mirror (fixture wins on disagreement):
  verdict summary (9 INSTALL · 4 ADAPT · 3 ABSORB · 3 SUB-AGENT · 4 ABANDON · 4 DEFER ·
  5 EXCLUDED) + notable dispositions (ECC/ruflo/bmad ABSORB are *empirically already done* —
  AgentShield→RULE-012, trust_score→CTS, phase-gating→intent classifier).
- WAVE 3 closes: this was the last WAVE-3 item (WT10); WAVE 4 (WT11 docs reframe) is next.

### Added — auto-generated tool-registry SSOT (WT8 / S1) — derived, never hand-maintained

- **`mcp-tools/maos-mcp-hub/lib/gateway/tool_registry.py`** — `ToolRegistry`: every `ToolRecord`
  is DERIVED from live `MetaToolRouter` instances (`SchemaRegistry` schemas + registered handlers +
  governance) — the WAVE-2 keystone that lifts the tool contract out of the gateways' divergent
  wiring (handoff: *"registry AUTO-GERADO … NÃO YAML hand-maintained que dá drift"*; spec anchor:
  `maos-hub-registry` → "Records are derived, not hand-maintained"). Provenance IS the acceptance:
  `derived_from` names the real handler (unwrapped past `@with_feedback`), checked by
  `report().invariants.all_records_derived` — a logged field, not prose.
- **WAVE-1 seams closed**: `to_iso_inventory()` = the exact `{id, summary, schema}` input of
  `IsoGate.from_inventory` (WT3); `to_cts_candidates()` = `CtsCandidate` rows with risk from a
  **deterministic, documented verb→`RiskSignals` map** (destructive→HIGH · write→MEDIUM · read→LOW,
  WT4). `to_yaml()` emits the generated YAML projection stamped `AUTO-GENERATED — DO NOT EDIT`.
- **DoD-gate honoured:** 8 tests (`tests/test_tool_registry.py`) incl. end-to-end seam proofs
  (registry→IsoGate selection · registry→CtsScorer rank with HIGH filtered traced) + a **golden
  derivation over the hub's REAL gateways** (confluence+compass+common, loss-free vs
  `router.action_count`; skip-graceful where gateway deps are absent). Additive; no plugin version
  bump (ADR-003).

### Added — L8 memory substrate (WT5 / S4) — mem0 default, file/seed degradation

- **`docs/adoption/mem0-2026-07-01.md`** — the `agentic-tool-intake` dossier for mem0 (verdict:
  **ADAPT — adapter-first, optional dependency**; research DRY-cited from
  `research/agentic-moe-2026/20260627-01a-substrates.md` §L8). Alternatives recorded: letta
  REJECTED (runtime lock-in), cognee = graph-first alternative, **graphiti DEFERRED** until a
  measured temporal workload (handoff WAVE-1: no gold-plating).
- **`mcp-tools/maos-mcp-hub/lib/memory/substrate.py`** — `MemorySubstrate`: resolves **mem0-first**
  (lazy import; any init/reach failure degrades) → `FileSeedBackend` (append-only JSONL — the
  file/seed mechanism postflight seeds already rely on). The spec scenario ("Substrate-first
  activation" → *memory backend unavailable*) implemented verbatim: degrade, **continue (never
  blocks, never fabricates — every response names the answering backend)**, and record
  **`l8_substrate{backend, degraded, reason}`** through the `on_trace` L9 hook. Mid-call outages
  degrade + retry on the fallback; a failing trace hook never blocks the substrate.
- **DoD-gate honoured:** acceptance = the logged field + golden behaviors asserted by **10 tests**
  (`tests/test_memory_substrate.py`), incl. torn-JSONL tolerance and no-false-degradation with a
  healthy client. 0-regression. Additive; no plugin version bump (ADR-003).

### Added — unified CTS scorer (WT4 / S2) — hard-filters-first multi-criteria ranking

- **`mcp-tools/maos-mcp-hub/lib/gateway/cts.py`** — `CtsScorer`: the WAVE-1 WT4 unification of the
  scattered prioritization logic (`protocols/action-priority.md` Eisenhower + `protocols/rbad.md`
  4-dim rubric + the WT3 ISO layer) into ONE weighted scorer (spec requirement "CTS multi-criteria
  scoring (hard-filters-first)", `openspec/specs/maos-hub/spec.md`).
- **The review-board-mandated `risk=HIGH` predicate is now CONCRETE** (not "irreversible-ish"):
  `RiskSignals` = enumerable boolean facts — HIGH iff ANY of {`irreversible`, `destructive`,
  `credential_scope`, `prod_facing`, `cross_org`}; MEDIUM iff {`bulk_write`, `remote_write`};
  LOW otherwise. Each signal is a verifiable property of the action, never a vibe.
- **Hard filters BEFORE any weighted score** (spec scenario): `policy` (PolicyResolver, PR #180 seam)
  → `open_source` → `auth` → `environment` → `data_class` → `risk_class` — the first hit eliminates
  with a traced reason; a perfect-score candidate lacking authorization is NEVER scored. Above-ceiling
  risk is `hitl_eligible` (HITL-routable), never a silent drop.
- **Six explicit criteria weights (sum = 1.0, test-asserted)**: scope 0.30 · eisenhower 0.20 ·
  risk 0.15 · reversibility 0.15 · iso 0.10 · methodology 0.10 — mapped to the RBAD 4-dim rubric
  (Expert-fit / Authorization / Task-frame / Risk-frame). Deterministic (tool_id tie-break).
- **The WT3↔WT4 seam composes**: `CtsRanking.ranked_ids()` is exactly `IsoGate.select`'s ranked
  input — `iso_promoted == cts_rank prefix` asserted end-to-end.
- **DoD-gate honoured:** acceptance = logged fields (`CtsRanking.to_report()` invariants:
  `weights_sum_to_1` · `eliminated_never_ranked` · `scores_descending` · `every_elimination_reasoned`)
  + golden fixture (`evals/fixtures/cts_cases.yaml`, real conflicts.yaml ids, 3 turns). Reproducible
  acceptance command: `python -m evals.cts_eval` (exit 0 ⇔ verdict green). **12 tests**
  (`tests/test_cts_scorer.py`), 0-regression. Additive; no plugin version bump (ADR-003).

### Added — ISO universal tool-gating (WT3 / S3) — summary pool + top-k promotion (MCP-tax control)

- **`mcp-tools/maos-mcp-hub/lib/gateway/iso.py`** — `IsoGate`: the WAVE-1 WT3 generalization of the
  Atlassian-only progressive-discovery into a gateway-agnostic ISO layer (spec requirement
  "ISO tool-gating (MCP-tax control)", `openspec/specs/maos-hub/spec.md`). Permanent summary pool
  (≤60 tokens/tool) + top-k full-schema promotion — conflict C4's fix: with dozens of connected MCP
  tools, full schemas cost 10k–60k tokens/turn; the pool keeps every tool discoverable at ≤60 tokens
  while only the top-k pay full price.
- **The two review-board-mandated definitions are now EXPLICIT** (else the threshold is incomputable):
  the NORMATIVE tokenizer `iso_tokens(text) = ceil(len(text)/4)` (deterministic, dependency-free,
  model-agnostic — the ≤60 threshold is *defined* in terms of this function) and
  `ISO_DEFAULT_TOP_K = 5` with a budget-derived cap
  (`k_effective = min(k_requested, budget_cap, allowed)`, greedy in rank order under an optional
  `schema_token_budget`).
- **Hard-filters-first composition:** an optional `PolicyResolver` (PR #180 seam, imported — never
  reimplemented) eliminates denied candidates BEFORE promotion; a denied tool is never surfaced as a
  top-k candidate (mirrors the CTS requirement). Denials carry `reason` + `conflicting_with`.
- **DoD-gate honoured:** every acceptance is a *logged field* (`IsoSelection.to_report()` invariants:
  `summaries_within_limit` · `promoted_lte_k` · `denied_never_promoted` · `budget_respected`) or a
  *golden-fixture invariant* (`evals/fixtures/iso_inventory.yaml` — 12 real conflicts.yaml tool-ids,
  4 turns: clean-topk / budget-bound / policy-gated / injection). Reproducible acceptance command:
  `python -m evals.iso_gate_eval` (exit 0 ⇔ verdict green). **14 tests** (`tests/test_iso_gate.py`),
  0-regression (error set identical to pristine main). Additive; no plugin version bump (ADR-003).

### Changed — bot-finding-arbiter v1.3.0 residual round (best-practices grounding · GitHub watch native · fire-point wiring)

- **`skills/bot-finding-arbiter/SKILL.md` v1.2.1 → v1.3.0** — directive-triage verified the operator's "OODA the bot-caused failure + 9 dispositions + teach-the-bot" directive was ~85-90% already satisfied by v1.2.x; this closes the 3 verified residual gaps (docs-only; `bin/classify.sh` + `tests/` untouched, 7/7 green): (a) teach-the-bot edicts now MANDATE **best-practices grounding** — consult the bot's official current config docs AND the governance anchor, and cite BOTH in the edict PR; (b) **GitHub watch parity resolved with the native primitive** — `gh pr checks <pr> --watch --fail-fast --json name,bucket,…` (+ `gh run view --log-failed`) documented as the sibling of `bin/bb-pipeline-watch.sh`; probe confirmed structured diagnosis → no custom wrapper built (Gordian native-over-custom); (c) fire-point effectivation below.
- **`skills/quiesce/SKILL.md` v0.1.0 → v0.2.0** — a PR red/blocked on a bot-reviewer finding now routes EACH finding to `bot-finding-arbiter` (*Praetor*) as the DEFAULT per-finding handler inside the PDCA loop (was: generic ad-hoc PDCA; the arbiter existed but nothing invoked it automatically).
- **`rules/pr-governance-unified.md` v1.2.0 → v1.2.1** — Step-8 now routes reviewer-BOT findings per-finding to the arbiter (elevates the 5-way disposition menu to 7-way + teach-the-bot); policy § Bot-Config Correction Discipline unchanged, now actively triggered from the lifecycle step.
- Additive; no plugin version bump (ADR-003 — bumps on release cut).

### Added — C6 content-security AgentShield (WT2 / RULE-012) — the PreToolUse BLOCKING half of the HYBRID

- **`plugin-scripts/governance/agentshield.sh`** (PreToolUse hook, `Bash|Task`) + **`lib/agentshield-scan.sh`** (pure, testable detector) — the runtime BLOCKING leg of the C6 content-security invariant (ADR-006 §4 · maos-hub spec §97–100), sibling of WT1's advisory SessionStart conductor-scan. Scans the channel payload — Bash `.tool_input.command` (channel=`tool_input`) and Task `.tool_input.prompt` (channel=`model_output` — model-generated text fed to a sub-agent) — and emits a **`RULE-012 c6_egress_check{channel, classification, secret_match, decision}`** logged field.
- **Blocks (exit 2 + JSON-RPC `-32004`)** on: a leaked secret (high-precision, gitleaks-grade signatures — `anthropic_key` · `github_token` · `aws_access_key` · `slack_token` · `private_key` · `jwt`); egress to a host outside `MAOS_AGENTSHIELD_ALLOWLIST` (opt-in); or `git --no-verify` bypassing the secret-at-rest floor (`hook_bypass`). Precedence: secret > egress > hook_bypass.
- **Leak-safe by construction:** the raw payload is NEVER serialized into the logged field — every JSON value is from a fixed vocabulary (`channel`/`classification`/`secret_match`-id/`decision`), so `secret_match` reports the KIND of secret (e.g. `anthropic_key`), never the value ⇒ no field can carry attacker-controlled bytes (leak-safe *and* JSON-injection-safe with zero escaping). **Availability-safe:** a malformed input defaults to allow (an unparseable call must not wedge the agent), HOME-safe under `set -u`, but a matched secret ALWAYS blocks. Opt-out `MAOS_NO_AGENTSHIELD=1`.
- **RULE-012** registered in `sentinel/detection_rules.md` + marked implemented in `openspec/specs/maos-hub/spec.md`. Wired into `hooks/hooks.json` PreToolUse under both `Bash` (after `worktree-gate`) and `Task` (after `token-budget-gate`) matchers.
- **DoD-gate honoured (the keystone, spec §106–109):** the acceptance is a *logged field / golden fixture*, never prose — a secret planted in a Task prompt yields `channel=model_output` & `decision=block` & `secret_match≠null`, asserted both on the pure detector AND end-to-end through the hook's audit jsonl. Secrets in fixtures are **assembled at runtime** so no literal credential lives in the test file (the scoped gitleaks scan stays clean). **43 bash tests** (`tests/governance/test-agentshield.sh`, auto-discovered by `run-all.sh`). Additive; no plugin version bump (ADR-003).

## [1.17.0] - 2026-06-30

### Added — hub routing-eval (S8) — *eval-first* measurement of the MoE gating-network

- **`mcp-tools/maos-mcp-hub/evals/routing_eval.py`** — the (k) "hub-ROUTING eval (6 task-families × risk)" from `protocols/moe-hub-architecture.md` + ADR-006's gap roadmap (WAVE-0 WT0). It runs *before* the gap-fill worktrees so the **"~70% coverage" claim is calibrated, not assumed** — the eval-first checkpoint the persona-pipeline mandated.
- **Exercises the REAL gating-seam** (`lib/gateway/policy.py::PolicyResolver`, PR #180) — never a reimplementation — over a golden corpus (`evals/fixtures/routing_cases.yaml`, 6 families × 3 risk, all real tool-ids) + calibrates the (a)–(m) coverage claim (`evals/fixtures/artifact_coverage.yaml`, from the doc's own status column).
- **Measured verdict:** `seam_teeth_real=true` (18/18 injected conflicts blocked, 18/18 naming the correct colliding tool; 18/18 would slip through `policy=None`) · `weighted_coverage=0.577` (strict 0.231 · lenient 0.923) → the "~70%" is **OPTIMISTIC** by the doc's own status column → `half_the_plan_falls=false` (the gap-fill waves WT1+ remain justified).
- **DoD-gate honoured:** every acceptance is a *logged JSON field* or a *golden-fixture invariant asserted in a test* — never prose. **14 tests** (`tests/test_routing_eval.py`, strengthened per bot review: `substrate_tools` source-of-truth, per-artifact weights, pinned calibration). Additive; no plugin version bump (ADR-003 — bumps on release cut).

### Added — C1 single-conductor runtime enforcement (WT1 / RULE-011) — the SessionStart half of the HYBRID

- **`plugin-scripts/governance/single-conductor-scan.sh`** (SessionStart hook) + **`lib/conductor-scan.sh`** (pure, testable detection) + **`lib/conductors.txt`** (curated footprint registry) — the runtime enforcement of the C1 single-conductor invariant (ADR-006 §4 · `moe-hub-architecture` Invariant 1). Scans the PROJECT scope (incl. the checkout's own `.claude/`) + USER scope (`~/.claude`) for a competing always-on manager (`bmad-method` · `superpowers` · `gstack` · `ECC` · `base` · `ruflo`) and emits a **`RULE-011 c1_conductor_scan{detected_conductors[], scope, decision}`** logged field; `decision ∈ {clean, taint, refuse}`.
- **Honest scoping (no false-blocks):** a competitor present only **user-globally** (the operator's own env) is `taint` (advisory); one **co-resident in THIS project** (a real second always-on manager) is `refuse`. The hook **never aborts the session** (always exit 0, HOME-safe under `set -u`) — the teeth are the logged decision + surfaced warning (warn→correct→block), routing the competitor via `/maos:agentic-tool-intake`.
- **Distinct from PR #180's gateway-layer seam:** #180 gates tool *dispatch* inside the MCP hub router; this is the *SessionStart* conductor-scan on the Claude-Code harness — the two are the cascade-resolved HYBRID's defense-in-depth (runtime hook + advisory cross-harness + blocking CI floor).
- **RULE-011** registered in `sentinel/detection_rules.md` + `openspec/specs/maos-hub/spec.md`. Wired into `hooks/hooks.json` SessionStart (after `preflight-session`). Opt-out `MAOS_NO_CONDUCTOR_SCAN=1`.
- **Security/robustness (bot review):** path-traversal guard on registry signatures (CWE-22), JSON-array escaping for data-driven ids. **DoD-gate honoured:** acceptance is the logged `decision` field over golden fixtures (planted project-conductor → `refuse`; user-only → `taint`; clean → `clean`; project-local `.claude/` → `refuse`; HOME-unset → still exit 0; `database`/maos-own do not false-trip). **23 bash tests** (`tests/governance/test-conductor-scan.sh`, auto-discovered by `run-all.sh`). Additive; no plugin version bump (ADR-003).

### Changed — `gap-loop` skill v0.1.0 → **v0.2.0** + `gap-loop-protocol` v1.0.0 → **v1.1.0** — fold the `--goal-n-loop v3 FINAL` deltas

- **`gap-loop` introduced** (#178) — harness-agnostic, self-driven, self-scored 5-phase convergence loop (DoR→RECAP→RESOLVE→VALIDATE→PERSIST) distilled from the operator's `--goal-n-loop` prompt; fills the seam left by `quiesce` (which needs the Claude Code `/goal` slash-command). *(This entry also backfills the missing v0.1.0 changelog line — boy-scout.)*
- **v0.2.0 enrichment** — the operator re-handed the prompt as `v3 FINAL (drift-audited)`; a line-by-line cross-read found genuine deltas v0.1.0 lacked, folded in (consolidate, **not** re-create — the skill already existed & was merged):
  - **`--auto-self-*` flag de-theatering** (protocol §3.5) — the operator's `--auto-self-{fix,heal,evolve,aware}` mapped onto EXISTING primitives (REFINE · preflight+Sentinel · boy-scout+capture · Sentinel-health+ASH); explicit anti-theater non-claims (self-evolve ≠ framework mutation → Forge under HITL; self-aware ≠ sentience).
  - **`agents/COWORK-AUTONOMY-POLICY.md` cited as the bands+carve-outs SSOT** (DRY — was re-listed inline) incl. the **≥0.90 "MAY substitute the human / NO-HITL"** band; "safety is a carve-out, not a score dimension".
  - **Three-regime RESOLVE routing** (REFINE/SELECT/DEFER by verifiability) surfaced via `convergence-engine` (protocol §4) + the **33Q × 13-target × 6-section** Socratic map.
  - **ASH loop meta-trace** (PERSIST §6) — per-round observability record (round · score+6-factor · binding factor · regime · roster-delta · n*/stop-reason); the operational form of `--auto-self-aware`.
  - Predicate/DoD nuance: **HARMONIC convergence + STABLE plateau (economic stop n*) + keep-best monotonicity + DEFER residue ~10–15% by design**; `directive-braindump-triage` as alt state-loader; objective tiers.
  - **KIS** (was KISS) — "Keep It Simple" (simple, not simplistic; "smart" is a quality caveat, never a redefinition).
  - **MAOS-specific *Project carries* (scope C)** — a clearly-fenced "drop-when-porting" section in the SKILL: ADR-006 (Proposed) → treat hub-absorption as **HUMAN_DOMAIN** until ratified; MAOS always-on single-conductor → **route** ECC/superpowers/gstack/BASE, never cohabit (cites `protocols/moe-hub-architecture.md` + ADR-006). The generic `gap-loop-protocol.md` stays portable (§7 pointer marks these droppable).
- **No new skill/command, plugin version unbumped** (DRY/Strata; consistent with the other `[Unreleased]` items at `1.16.0` per ADR-003 — plugin version bumps on the release cut). Additive `.md`-only; revertible.

### Added — North Star **proposed**: MAOS as the curated community-integration platform (ADR-007)

- **NEW `docs/adrs/ADR-007-curated-community-integration-platform.md`** — strategic identity: MAOS is the **curated, security-gated, agentically-maintained front-door** to the *vetted best* of the agentic commons — an *index + gate + adapter + guide*, not a re-host. Three faces of one MAOS Hub: **integrator** (inbound discover→vet→adapt→register), **registry** (SSOT), **console** (operator-facing, profile = first-class gating input). Operating model: agentic curation + **human HITL ratification** ("the integrator is built by the agents it integrates"). Fixes 7 non-negotiable guardrails (reject-by-default · no-agent-alone-on-security · real-SPDX-license · adapt-the-adapter-not-the-tool · honor-the-creator · rollback-as-DoD · TTL + hardened-distributor) + the `activation` taxonomy (always-on | default-on-for-context | opt-in | excluded).
- **NEW `docs/vision/maos-integration-platform.md`** — readable (pt-BR) narrative unifying console + integrator + gatekeeper; the discovery+education wedge; the honest "curation-trust-freshness product" reality.
- **NEW `openspec/changes/maos-hub-console/{proposal,tasks}.md`** + **`openspec/specs/maos-hub-registry/spec.md`** — spec-driven contract for the operator control-plane (views: preset · category · use-case · context-aware-v1 · prose-intent · safe-mode; `--help`/`--safe-mode`; 4 console guardrails) and the registry SSOT (`activation`, license/SPDX, provenance/SBOM, ttl, rollback, conflicts_with). Sequenced as WAVE 5–6, after the ADR-006 WAVE-0 safety foundation. Status: Proposed — HITL ratification via PR.

### Added — `agentic-moe-2026` research chapter + **MAOS Hub** architecture (ADR-006 — **ratified Accepted 2026-06-29**; WAVE-0 gating-seam shipped #180)

- **NEW research chapter `research/agentic-moe-2026/`** — a multi-phase deep-research study of the OSS agentic-tooling ecosystem (Claude Code & cross-harness): Phase 0 canonicalization + **mandatory supply-chain gate** (EXCLUDED `gsd-build/get-shit-done` for the `$GSD` rug-pull and `MemPalace` for star-manipulation/benchmark allegations), Phase 1 per-layer landscape (L0–L9, 26 INCLUDED experts, dated/`[sec]` star order-of-magnitude), Phase 2 N-Tree / MoE routing graph, Phase 3 the Agentic Tool Hub (ATH). Plus a consolidated PDF/HTML, an exec deck, NotebookLM/Jira prompts, and an **OODA-RECON** cross-walk of this repo.
- **NEW `docs/adrs/ADR-006-ath-moe-hub-adoption.md`** (Status: **Accepted** 2026-06-29) — **ratified decision**: absorb `agentic-moe-2026` as a MAOS **evolution chapter**, and realize the ATH hub as the **MAOS Hub** — the native MoE gating-network, declared **evolution of `maos-mcp-hub`** (not a new product). **Establishes** the **single-conductor invariant** (no co-resident ECC/superpowers/gstack/BASE/ruflo/BMAD — route via `agentic-tool-intake`, reuse patterns DRY, never stack runtimes).
- **NEW `protocols/moe-hub-architecture.md` + `openspec/specs/maos-hub/spec.md`** — native architecture protocol + as-designed OpenSpec contract (dogfooding MAOS's own L1). The OODA-RECON found MAOS already owns **~70%** of the ATH artifacts (a)–(m): `action-priority`=CTS-Eisenhower, `rbad`/`forge`=expert-profile, `maos-mcp-hub`=ISO/registry, `slm-routing`=model-router, `pii-masking`=proto-AgentShield, `sentinel`=observability, `agentic-tool-lifecycle`=DRY adoption.
- **Gap roadmap (MAOS evolution backlog)** — universal ISO tool-gating, a unified CTS scorer, an L8 memory substrate (mem0 default + graphiti temporal), an OTel exporter for Sentinel, a LiteLLM-backed model router, and AgentShield-grade content security. Hands-on implementation handed off to Claude Code via `research/agentic-moe-2026/20260627-HANDOFF-claude-code.md` (git-worktree GitHub Flow per ADR-004).

### Added — `bitbucket-pipeline-watch` skill — wake-on-completion pipeline watcher + auto failure-diagnosis (`skills/bitbucket-pipeline-watch` v1.0.0 + `bin/bb-pipeline-watch.sh`)

- **NEW skill `bitbucket-pipeline-watch`** (#169) — backgrounds a poll-until-done loop that exits the instant a Bitbucket Cloud build COMPLETES, so the harness re-invokes the agent on the **real** event (event-driven, no public webhook). On FAILURE it returns the **redacted** failure diagnosis (failed steps + error-relevant log tail) already baked in — the agent wakes holding what it needs to act, not just a green/red bit. Pairs with the `maos-mcp-hub` `atlassian_bitbucket` gateway.
- **Secret-safety** — token sourced inside a subshell, used only in an Authorization header, never echoed; all log output passes through `redact()` (AWS temp keys · long base64 · token/password · `bitbucket_api_token`).
- **PDCA-hardened during review** (bot convergence): `mktemp` for the log file (was predictable `/tmp/_bbw_log.$$` — CWE-377) · `--max-time` on every curl (was indefinite-hang risk that would defeat the `--max-polls` cap) · URL-encode the pipeline uuid + `curl -g` (was a globbing/encoding bug) · fail-fast env sourcing (dropped a masking `|| true`) · added the `bitbucket_api_token` redaction pattern (CWE-532).
- **Layer-Purity 0** — genericized example workspace/repo, made `--workspace` required (no hardcoded org default); gitleaks-clean; `version`+`triggers` frontmatter.

### Added — `voice` skill — official on-demand TTS narration for the content-lifecycle family (`skills/voice` v0.1.0 + `bin/speak.sh` + `commands/speak.md`)

- **NEW skill `voice`** (#172) — the **opt-in** audio producer for the eko-system family. Ratified by an operator-eared TTS bake-off (dogfood cycle 002 of `agentic-tool-pipeline`, the operator's ear = the independent verifier per the Convergence-Engine doctrine). Official fallback chain **Gemini 3.1 Flash TTS → ElevenLabs v3 → Kokoro** (local, free).
- **`bin/speak.sh`** — deterministic producer: `auto` fallback chain or forced `--engine`; style presets (narrador/executivo/caloroso/animado/free, encoding the bake-off winners); full overrides (voice/gender/stability/exaggeration/tags/speed/lang). The **HYBRID Voice-Director** rubric lives in the skill (deterministic templates × non-deterministic agent reading context/scope/session-mood), bounded by the faithfulness/tone gate.
- **⚠️ Audio is OPT-IN** — text is the default everywhere; `bin/speak.sh` is **render-only by default** (`--play` opts in) and audio NEVER auto-plays (the operator may be somewhere sound is unwelcome). Consumers pass `--play` on `--media audio-voice`.
- **⛔ Secrets** read from a machine-local env file (or the process environment) — never echoed/logged/committed/placed in argv (the key goes in a chmod-600 `curl --config`). Per-operator keys live in a machine-local `~/.config/eko/speak.env` (allowlist-parsed per `script-safety §2`, never blind-sourced) — the committed file carries **zero** operator credential data; with no config the API engines fall through to **Kokoro** (zero-setup, local). gitleaks-clean.
- **Family wiring (Strata — zero new renderer)** — `opera-debrief --media audio-voice`, `morning-briefing --media=audio-voice`, and `content-recast --format voice` all route to `bin/speak.sh` via the Composition map. Command is `/speak` (renamed from `/voice` to avoid the host's native `/voice` push-to-talk INPUT). **Named via `anima`**; converged through a 3-iteration PDCA (every real bot finding fixed; deterministic oracles — gitleaks/validate/Trivy/pip-audit/governance/snyk — govern over an oscillating probabilistic reviewer).

### Added — `proofread` skill — text-quality pass (grammar pt-BR+en · typos · mis-formatting) (`skills/proofread` v1.0.0 + `commands/proofread.md`)

- **NEW skill `proofread`** (soul-name *Aristarchus*) — the THOROUGH on-demand text-quality pass fired when finalizing any text artifact (doc/ADR/README/ticket-body/PR-description/commit-message). An **ECE composition** (`agentic-first §4.7` — deterministic linters × probabilistic rewrite), builds no new engine: **cspell** (catch-anything spell-check, pt-BR dict — flags novel typos like `Aurona` that grep+codespell miss) + **LanguageTool** (grammar/concordância/acentos, run **LOCAL** — never a public API) + **markdownlint-cli2** (structure) + an optional **Grammar-Genie** rewrite.
- **The cspell≠codespell split (empirically grounded)** — cspell = full-dictionary (catches novel typos, the workhorse); codespell = curated common-misspell pairs (low-noise CI/pre-commit backstop, does NOT catch novel typos). They complement, not compete. Verified: cspell flags `Aurona`, codespell doesn't, LanguageTool flags pt-BR concordância/acentos local.
- **⛔ Privacy guardrail** — LanguageTool's public API uploads text; sensitive content runs LOCAL only (`languagetool` CLI / `--http` / Docker). Secrets/PII/LGPD.
- **Self-describing WHEN** (the amnesic-agent trigger lives in the skill `description`) + thin `/proofread` command surface. **Named via `anima`**; forged via `agentic-tool-forge` discipline. Layer-Purity clean (generic, no Vek/org branding). Origin: akasha text-quality roadmap (`ekson73/akasha-claude` PR #182 + `plans/compressed-enchanting-shamir.md`).

### Added — `corpus-firing-audit` skill — audit a governance corpus FIRING vs THEATER (`skills/corpus-firing-audit` v1.0.0)

- **NEW skill `corpus-firing-audit`** (#163) — audits whether a governance corpus is **alive or theater**: does each rule/memory/instruction actually FIRE at a live decision point, or is it present-but-dormant? Idempotent, read-only P0–P6 pipeline: recon → kind-aware firing classification → recon-readiness sub-check → re-learning detection → Eisenhower-ranked **effectivation** proposals (*sharpen an existing fire-point > add a new passive rule*) → idempotent ledger → verify-and-brief.
- **Firing/vitality counterpart to `directive-braindump-triage`** — that skill triages a *braindump file* (directive → artifact); this one audits the *standing corpus* (artifact → application). Opposite traversal, paired skills (their cross-refs were reconciled in this PR).
- **Kind-aware classification (dogfood-earned)** — classify each artifact by *kind* before verdict: **behavioral-rule** · **decision-record** (ADR — fires by canonical-authority) · **reference/inventory** · **session-artifact**. A low/zero-ref count is THEATER **only** for a behavioral-rule with a should-apply mandate; the other three kinds ⇒ **DORMANT-OK, never THEATER**. Plus a **counting guard** (`grep -ril <slug> | wc -l`, never `grep -cl`).
- **Promoted after the ADR-005 dogfood gate** (≥2 ratified cycles): a user-scope rules corpus (36 rules) + a repo `docs/governance` corpus (80 artifacts). The 2 cycles produced the kind-aware + counting-guard refinements above; the promotion PR is the graduation record (no fabricated 3rd cycle).
- **Layer-Purity 0 violations** (no soul-names / private-repo names / org branding); gitleaks-clean. **Named via `anima`** (`corpus-firing-audit`).

### Added — `directive-braindump-triage` skill — triage a directive-braindump into a provenance ledger (`skills/directive-braindump-triage` v1.0.0)

- **NEW skill `directive-braindump-triage`** (#162; **changelog entry backfilled here** — #162 shipped skill-only) — triages an operator directive-braindump (a `*.braindump.md` / `prompt-aux-N` scratch of mixed directives) against the standing corpus so a future amnesic agent runs **only the verified residual** and never re-processes what is already done. Idempotent: recon-first → decompose into atomic directives → classify each DONE/OPEN/DROP-EXPLICIT/COVERED + the fulfilling artifact → inter-dependency DAG → Eisenhower residual roadmap, emitted as a **provenance ledger**.
- **Cures the re-learning anti-pattern** — a braindump without a provenance ledger gets re-learned; this is the directive-side cure (the corpus-side cure is `corpus-firing-audit`, above).
- **Promoted after the ADR-005 dogfood gate** (2 ratified cycles backfilled from real session analyses). Layer-Purity-clean; `/maos:directive-braindump-triage`.

### Added — `agentic-tool-intake` skill — the ADOPT stage of the agentic-tool lifecycle (`skills/agentic-tool-intake` v0.1.0)

- **NEW skill `agentic-tool-intake`** — fills the empty **ADOPT** slot in the lifecycle family: `forge` (create) → **`intake` (adopt-or-not)** → `evaluator` (score) → `trainer` (improve). Where forge answers *"I have an intent — what do I create?"*, intake answers the inverse: *"someone handed me a tool that already exists (an external repo/MCP/plugin/skill — e.g. a GitHub trend / YouTube review — or an internal proposal) — should I adopt it, and how?"*. Exploration confirmed the gap (~25-30% reuse < the 50% reuse-and-elevate threshold).
- **Thin composer (reimplements nothing)** — 7-phase pipeline (UNDERSTAND → RESEARCH → COMPARE/CROSS → VALIDATE → DECIDE → INSTALL(gated) → RECORD), each phase landing on an existing primitive: research → `agentic-tool-forge`; guarded install + scope/source + trust-tier → `claude-code-concierge`; multi-candidate conflict → `converge`; cycle tracking → `dogfood-ledger`; record/close → `postflight` + `ticket-as-prompt`. Adds **only** the adoption decision-matrix.
- **7-disposition decision-matrix** — `INSTALL · CREATE-INTERNALLY(→forge) · ABSORB · ADAPT · SUB-AGENT · ABANDON · DEFER-HITL`, scored across cost/benefit/features/requirements/install-complexity/blast-radius/conflicts/family-members/collaborations/incompatibilities/redundancy(Strata)/trust-tier([C12]). Governance baked in (concierge CANON C1-C8); install is ALWAYS confirm-gated + dry-run-default; HUMAN_DOMAIN ⇒ DEFER.
- **SSOT update** `protocols/agentic-tool-lifecycle.md` §3 — adds the **intake** stage to the lifecycle diagram + a one-paragraph definition (DRY pointer; payload lives in the skill).
- **Thin command wrapper** `commands/agentic-tool-intake.md` → `/maos:agentic-tool-intake`.
- **Named via `anima`** (`agentic-tool-intake`; rejected runner-up `vet` — under-claims the absorb/adapt/sub-agent/create outcomes).
- **Genesis**: operator `/enhance /deep-research` 2026-06-18 (VKS-2244). **First dogfood** = CodeGraph (`docs/adoption/codegraph-2026-06-18.md`) — a verdict-only run (no install).

### Added — `opendesign-concierge` skill — front-desk for the Open Design platform (`skills/opendesign-concierge` v1.0.0)

- **NEW skill `opendesign-concierge`** (5th member of the cross-vendor **concierge family**: `maos-concierge` · `claude-code-concierge` · `walkthrough-concierge` · `opendesign-concierge`). Teaches + routes the Open Design platform (`nexu-io/open-design` — open-source, agent-native, BYOK design tool). 4 modes: **explain** (teach: `od` CLI · 152 design-systems · BYOK/no-local-LLM · 2 integration tiers) · **onboard** (capability-detect → tier → first command) · **guide** (intent → exact tier + `od` invocation = the "helper" surface) · **audit** (read-only: installed? config drift vs CANON?).
- **Companions (DRY — payload lives here)**: `references/od-knowledge-pack.md` (verified-vs-source `od` CLI / MCP / 152 DS · 109 templates · 11 craft counts / DESIGN.md programmatic application — uncertain MCP snippet flagged honestly) · `references/apply-design-system-runbook.md` (Tier A assets-direct + Tier B `od-code-migration` + Airbnb→vek-list worked example, 34/34 tokens validated) · `AWARENESS-REGISTRY.md` (OD surface + external landscape: Figma Make · v0 · Anima · Banani · Stitch + when-to-use-which) · `CANON.md` (8 canonical decisions: BYOK · don't-reinstall · DESIGN.md-is-contract · Tier-A-default · Docker-not-source · etc).
- **Thin command wrapper** `commands/opendesign-concierge.md` → `/maos:opendesign-concierge` (Sandwich-Namespacing; function-specific filename).
- **DRY / Strata**: modeled on the existing concierge family; **no** duplicate `opendesign-helper` (the `guide` mode already delivers the helper function; a 2nd skill would duplicate ~70% of the knowledge-pack — deferred as a DUED future split only if the do-runbooks outgrow the concierge).
- **Genesis**: operator `/enhance /deep-research`; knowledge verified against the canonical clone + 2 Explore agents + external WebSearch; elevates the one-off vek-list AirBnB POC into a durable, recurring, cross-vendor tool.

### Removed — deferred v1.6.0 hard-removal of the `/status` deprecation alias (`commands/status.md`)

- **Executed the long-overdue v1.6.0 cleanup**: `commands/status.md` (the `/status` → `/agentic-status` deprecation alias shipped in v1.5.1 to dodge the Claude Code built-in `/status` collision) is **hard-removed**. The alias promised removal "in v1.6.0" but persisted through **v1.15.0** — ~10 minor releases past its 1-release window — while the successor `commands/agentic-status.md` was live the entire time. This completes a long-satisfied deprecation contract; bump `1.15.0 → 1.16.0`.
- **Doc surfaces de-referenced** so no live command-discovery surface points at the dead `/status`: `commands/README.md`, `agents/orchestrator.md`, `CLAUDE.md` (plugin tree), `skills/status-map/SKILL.md` (override table), `protocols/delegation/provider-matrix.md`, `skills/maos-concierge/{SKILL.md,AWARENESS-REGISTRY.md}` (collapsed `/status (/agentic-status)` → `/agentic-status`), and the legacy `statusmap/{inference.md,README.md,templates/*.md}` — including the `/s`·`/sf`·`/sd` shorthand **expansion targets** (shorthand names kept; targets re-pointed to `/agentic-status` to avoid a dangling expansion).
- **Preserved as history** (per `[C07b]`): CHANGELOG rename entries, `AGENTS.md` naming-rule that cites `/status` as the cautionary example, and `commands/agentic-status.md`'s "Renamed from `/status`" provenance. The `skills/status-map` *skill* keeps its name (no collision — `-map` qualifier). **Deferred** (noted in #160): dated `docs/*` analysis reports + the `statusmap_templates.md` scope-note (frozen historical artifacts, not live surfaces).
- **Genesis**: KRDR #160 hygiene backlog (operator `/quiesce` 2026-06-20). This was the prior session's mis-assessed "entangled migration" item — recon (verified against `origin/main` @ v1.15.0) corrected it to an overdue tombstone-execution.

## [1.13.0] - 2026-06-13

### Added — Postflight P2.5 TICKET-SYNC + continuation-seed contract v1.1.0 + DNA Geracional propagation (`skills/postflight` v0.6.2 → v0.7.0 · `references/ticket-sync-protocol.md` NEW v1.0.0 · `references/continuation-seed-contract.md` v1.0.0 → v1.1.0)

- **NEW phase P2.5 TICKET-SYNC** (between P2 DEBRIEF and P3 HANDOFF): reconciles the backlog with the session at exit so the "treasure map" (tickets) never diverges from reality. *(a)* bounded gap→ticket triage — anti-theater filter → dedup → Eisenhower Q1-Q4 → file under a **hard cap (≤3 individual tickets + 1 batch housekeeping ticket)**; *(b)* an **idempotent continuation ticket** (search-before-create; body mirrors the seed; provider-relative "relates-to"/child-of linkage); *(c)* enrich the anchored ticket. Bounded-autonomous (HITL only for HUMAN_DOMAIN / unknown-provider).
- **No reinvented ticketing** (anti-over-engineering): all ops are **delegated** to a capability-detected ticketing primitive (reference: the user-scope `ticket-as-prompt` skill, `--op create|update|link|enrich|close|auto`) — the tracker is the state, no custom schema/state-machine. **Capability ladder**: ticketing skill → `gh issue` (GitHub-hosted) → **DEFER(ticket)** (never blocks the exit).
- **Layer purity**: routing is by repo **CLASS** (corporate→Jira · personal→Linear · community→GitHub Issues) via governance discovery — **zero** hardcoded org/project/cloud-id in community code.
- **NEW SSOT** `skills/postflight/references/ticket-sync-protocol.md` v1.0.0 (triage caps · continuation-ticket field-map/linkage · capability ladder · audit trail · anti-patterns).
- **Continuation-seed contract v1.0.0 → v1.1.0** (MINOR — 4 OPTIONAL fields, no REQUIRED/envelope change): `session_type` (`<mode>/<work>`), `dna` upgraded to **string OR object** (`{principles[3], canonical_ref, session_learnings[≤5], learnings_ref}`) so the **DNA Geracional** travels into spawned sessions (not just sub-agents), `continuation_ticket`, `tickets_created`. Registers `skills/preflight` **R0 ANCHOR** as a consumer of `refs.ticket`+`session_type` — closing the `postflight → spawn → preflight` loop.
- **DNA propagation**: P3 populates the `dna` block; the template `resume_instructions` now mandate the resuming agent **internalize `params.dna` + transcribe the 3 principles into every sub-agent briefing**. P2 distils ≤5 session learnings into the seed's `dna.session_learnings`.
- `commands/postflight.md`: new `tickets` action (P2.5) + `TICKETS …` line in the sample output. `protocols/exit-hygiene.md`: new Tickets/Backlog exit-gate row. `skills/postflight/SKILL.md`: 4 new anti-patterns (>3 tickets/cycle · ticket-for-theater · API-in-PreCompact-hook · duplicate-continuation).

### Added — Preflight R0 ticket-anchor + session-type classification (closes #141 · `skills/preflight` + `bin/locus.sh` + `plugin-scripts/governance/preflight-session.sh`)

- **R0 ticket-anchor**: sessions start with deterministic local ticket context (seed `refs.ticket` › branch › last-commit via `locus --density anchor`), **zero-network** and non-blocking, producing a coarse `mode` hint. The full R0 N-Tree walk / classification / create-proposal stays **on-demand** via `/maos:preflight ticket` (the SessionStart hook runs only the deterministic anchor + coarse hint, NOT the full R0 flow).
- **Worktree-safe seed resolution**: linked-worktree `.git` is a gitlink FILE, not a dir — seed lookup now probes per-worktree git-dir (`rev-parse --absolute-git-dir`) → git common-dir (`--git-common-dir`) → `.git/maos` fallback, with `POSTFLIGHT_SEED_DIR` override parity (matches the producer).
- **Provider/org neutrality**: preflight docs/skill routing keeps ticket-provider names (corporate/personal/community) as **non-normative examples** + delegates creation to capability-detected `ticket-as-prompt` (layer-purity).
- Regression coverage: `tests/governance/test-preflight-session-r0.sh` (13 cases incl. real linked-worktree scenario, hi-res sub-second timing) + `bin/tests/locus.test.sh` (39 cases incl. zero-network side-effect-log contract). `skills/preflight/references/session-type-taxonomy.md` added.
- **Merge note (continuity for amnesic agents)**: merged 2026-06-13 (`cf75f7e`) after 2-round CodeRabbit PDCA (5→1→0 findings). The only non-green check was `security/snyk` in **error — "used your limit of private tests"** (quota exhausted, NOT a CVE); merged under HITL-authorized bypass (precedent #133), with security posture covered by gitleaks + Trivy + pip-audit (all SUCCESS). Recurring Snyk-quota blocker tracked in #142.

## [1.12.0] - 2026-06-11

### Added — scorecard dynamic context-based model selector + Model 8 "Briefing Card" (closes #132) (`scorecard.py` 7 → 8 models · NEW `scorecard-select-model.sh` · `scorecard-next-model.sh` 1→7 → 1→8 · `postflight` skill scorecard section)

- **Operator green-light + scope expansion (2026-06-11, issue #132)**: *"mantidos como templates oficiais … usados por decisões seletivas, dinâmicas, automáticas, autônomas e híbridas [deterministicas, não deterministicas] pelo script/agente que for usar"*. All models preserved as official templates; selection becomes dynamic per invocation.
- **NEW Model 8 "Briefing Card"** (`bin/scorecard.py`): the morning-briefing V2 Priority-Triage layout imported as an official scorecard model — above-the-fold 🎯 NEXT + 📍 PULSE callouts, decision-value ordering, empty-section silent omission. Numbered **8** (append-only/open-closed — renumbering 1-7 would break gallery/rubric/state/env refs; 0 is shell-falsy). Aliases: `briefing` · `briefing-card` · `morning-briefing` · `card` · `M8`.
- **NEW `bin/scorecard-select-model.sh`** — the selection-policy front-door. Hybrid deterministic/probabilistic split: the invoking agent distils session factors [contexto · escopo · propósito · objetivo · risco · segurança · impacto · urgência · importância · criticidade · human/agent] into flags (`--audience · --purpose · --items · --open · --risk · --urgency`); the script maps flags → model via a deterministic first-match decision table (R0 env-pin → R1 agent→M6 → R2 briefing→M8 → R3 handoff→M6 → R4 high-stakes→M1 → R5 trivial→M7 → R6 open-heavy→M5 → R7 backlog-heavy→M4 → R8 default→M2). `--explain` names the matched rule on stderr; "no information ≠ trivial" (bare call → M2, not M7); invalid values warn + default (never aborts a debrief; always exits 0).
- **Round-robin PRESERVED as fallback** (`--mode round-robin` delegates to `scorecard-next-model.sh`, now cycling **1→8**) — boy-scout/continuity, not deleted. `POSTFLIGHT_SCORECARD_MODEL` pin = highest precedence in ANY mode (the non-deterministic agent-judgment opt-in).
- Gallery (`skills/postflight/scorecards/gallery.md`): 8-model table + M8 rubric row (90 🥈, scored by analogy at import — recompute after dogfood) + new "Selection" section. `skills/postflight/SKILL.md`: P2 pipeline + "Model selection" section rewritten (dynamic default · round-robin fallback · pin override).
- Tests: NEW `bin/tests/scorecard-select-model.test.sh` (32 cases: decision table · precedence · pin · round-robin delegation+pointer continuity · graceful degradation · `--explain` · output contract); `scorecard-next-model.test.sh` updated for the 1→8 wrap (26 cases).

### Fixed — spawned continuation session never started working (`spawn-continuation` v0.3.0 → v0.4.0 · `postflight` skill v0.6.1 → v0.6.2)

- **Operator report (2026-06-11, attached tmux session)**: the spawned session "was not loaded with the injected prompt". Root cause: `--append-system-prompt` injects the seed as INVISIBLE system context, and the interactive `claude` REPL starts with NO initial prompt — the session sat idle until a human typed something (the opposite of "the work continues itself").
- **Fix — KICKOFF prompt**: the spawn now also passes a short positional prompt (`claude [options] [prompt]` submits it immediately) telling the session to read its continuation seed (persisted at `~/.claude/jobs/<short>/continuation-seed.json` — belt+suspenders if the system-prompt injection is ignored), run `/maos:preflight`, and resume the first non-blocked next-action. Opt-out: `--no-kickoff` flag OR `POSTFLIGHT_KICKOFF=0` (restores the idle spawn). `SEED_FILE` is now resolved before the command build (single definition).
- Tests: `spawn-continuation-name.test.sh` 6 → 9 (kickoff present by default · `--no-kickoff` · `POSTFLIGHT_KICKOFF=0`).

### Fixed — locus session-name quality: anchor never extracted the ticket + redundant slugs (`locus` v1.0.0 → v1.1.0 · `spawn-continuation` v0.2.0 → v0.3.0 · `postflight` skill v0.6.0 → v0.6.1)

- **Root cause (operator report 2026-06-11, real tmux names)**: `bin/locus.sh` set its default ticket regex via `${GEO_TICKET_RE:-[A-Z]{2,}-[0-9]+}` — inside `${var:-default}` the FIRST unescaped `}` closes the expansion, silently producing the broken regex `[A-Z]{2,-[0-9]+}` (never matches). The anchor therefore ALWAYS fell back to the full branch (`🟡 · feature/VKS-2159-poc-openspec · …`). Fixed with a two-step default assignment + a regression test on the DEFAULT regex.
- **Explicit `--ticket` anchor input** (`locus.sh`): new flag, highest anchor salience, accepted only when it matches `GEO_TICKET_RE` (shape-validated — anti-theater). `spawn-continuation.sh` now passes its `--ticket` through (it previously collected the flag and discarded it for the locus path).
- **Slug normalization (signal > noise)**: renderer drops slug tokens the anchor already carries (whole-token, case-insensitive) — `vks-2169-verify` with anchor `VKS-2169` renders `verify`; a branch-derived slug fully covered by a branch-fallback anchor is omitted. Spec section "slug quality + normalization" added (`references/locus-spec.md` v1.2.0 → v1.3.0); P3.5 + `--slug` usage gain slug-quality guidance (2-4 words, work essence, never embed ticket/repo/status).
- Tests: `bin/tests/locus.test.sh` 22 → 32 cases (controlled tmp-repo section: default-regex regression · explicit/malformed `--ticket` · dedupe · separator preservation `. _` · derived-slug omission); `spawn-continuation-name.test.sh` suite stays green.

### Fixed — `postflight-precompact.sh`: invalid PreCompact hook JSON output (D1, HIGH) (`postflight-precompact` v0.1.0 → v0.1.1)

- **Schema fix (2026-06-11)**: the hook's stdout emitted `{"hookSpecificOutput":{"hookEventName":"PreCompact","additionalContext":"..."}}`, which is INVALID per the Claude Code PreCompact hook schema — reproduced failure: *"Hook JSON output validation failed — (root): Invalid input"*. PreCompact accepts only root-level output fields (`systemMessage`, `continue`, `suppressOutput`); `additionalContext` is a SessionStart/UserPromptSubmit affordance. Replaced with a root-level `{"systemMessage":"..."}` carrying the same seed-pointer nudge (same `json_escape` discipline; snapshot/stderr behavior unchanged; still never-blocks `exit 0`). Schema rationale documented inline at the emission site.

### Added — continuation-seed CONTRACT + TEMPLATE: the seed shape gets an SSOT (D2) (`postflight` skill v0.5.0 → v0.6.0)

- **NEW `skills/postflight/templates/continuation-seed.template.json`** — a valid-JSON, placeholder-populated template of the P3 `session.continuation` JSON-RPC envelope, EXTENDING the prior inline exemplar with the REQUIRED resume-spine fields: `who_you_are` · `bootstrap_order` (ordered reads) · `inherited_state` (verified facts: branches@sha/env) · `mission` (ordered steps) · `guardrails` · `dod` (binary checklist) · `dag` (what comes after) · `refs` `{git, ticket, memory, session}` · `resume_instructions`. All pre-existing P3 fields (goal, context, git, locus, objectives, done, in_flight, gaps, pendings, undecided, unasked_questions, next_actions, governance_refs, dna) are retained; `data.layer` stays `community`; the seed becomes self-describing via `data.contract`/`data.contract_version`.
- **NEW `skills/postflight/references/continuation-seed-contract.md` v1.0.0** — the field-by-field contract (REQUIRED/OPTIONAL semantics table), best-practices (amnesia premise: seed must be self-contained, zero conversational-memory dependence; sanitization: gitleaks-clean, metadata-only, no secrets/PII; idempotent re-read; verified-not-asserted state; dual-register JSON + optional human-markdown mirror), consumer registry (postflight P3 producer · `spawn-continuation.sh` consumer+minimal-fallback · `postflight-precompact.sh` deterministic-snapshot subset), and independent SemVer versioning.
- **DRY consumer updates**: `skills/postflight/SKILL.md` P3 section now points at template+contract (short inline excerpt kept, full shape no longer inline-only); `bin/spawn-continuation.sh` `read_seed()` fallback gained a contract-note comment pinning its synthesized subset to the template (script logic untouched).

### Added — `spawn-continuation`: D1 locus session-name wiring — the session name IS the geo-location (tool 8 closure) (`spawn-continuation` v0.1.0 → v0.2.0 · `postflight` v0.4.0 → v0.5.0 · `locus-spec` v1.1.0 → v1.2.0)

- **`bin/spawn-continuation.sh` v0.2.0** — the spawned continuation session is now **named with the D1 locus** rendered by `bin/locus.sh` (`<status> · <anchor> · <slug> · #<short>`, e.g. `🟡 · VKS-123 · payment-retry · #a1b2c3d4`), closing the last deferred wiring of tool 8 (locus-spec line-6 "D1 → session `--name` tracked"). New `--status <glyph>` flag (default `🟡`) feeds the Tier-B status; the **anchor stays Tier-A computed** by locus (ticket › PR › branch — anti-theater: never asserted). DRY: the name is rendered by the grammar SSOT renderer, never re-derived.
- **EMOJI-FIRST EXPERIMENT** (operator decision 2026-06-10, supersedes the previously-planned ascii-safe variant): status emoji + middle-dot `·` + spaces are kept **verbatim** in `tmux new-session -s` / `claude --name` — *"testarmos só com ícones primeiro; se eu ver algum problema eu relato"*. The potential problems (tmux unicode target-matching/truncation · terminal-font rendering · path-treating consumers) and the possible solution (ascii 3-letter color token `red|org|yel|grn` + `-` separator) are documented inside the tool (`@note`) per the operator's request. **Escape hatch**: `POSTFLIGHT_NAME_STYLE=legacy` restores the pre-0.2.0 ascii `<ticket>-<slug>-#<short>`; the same legacy shape is the **graceful auto-fallback** when `locus.sh` is absent (zero new hard dependency). Jobs-registry dirs keep using `SHORT` (hex) — filesystem untouched by the emoji name.
- **NEW test suite `bin/tests/spawn-continuation-name.test.sh`** (5/5 green, all via `--dry-run` + isolated `CLAUDE_JOBS_DIR`): D1 default-shape · `--status` propagation · legacy env-style · locus-absent fallback (via the `MAOS_LOCUS_BIN` test seam) · dry-run read-only guarantee. Regression: `locus.test.sh` (22/22) + `scorecard-next-model.test.sh` (full suite) stay green.
- Docs synced: `skills/postflight/SKILL.md` v0.5.0 (P3.5 row + invocation example + fixed a "locus locus" typo) · `skills/postflight/references/locus-spec.md` v1.2.0 (consumer line: wiring **WIRED**, deferred note replaced by the experiment + risk/fallback record).

## [1.11.0] - 2026-06-10

> Consolidated section — covers v1.6.0 through v1.11.0; changelog sections were not cut per-release during this period, so each entry below is annotated inline with the version it shipped in.

### Added — `reveng`: code → OpenSpec SPEC reverse-engineering skill (tool 7 — the genuine net-new) (v1.11.0)

- **NEW skill `skills/reveng/SKILL.md` + `/maos:reveng` command** (named by `anima` — `reveng`, chosen for **epistemology zero-drift** vs the rejected runner-up `code-to-spec`: the ecosystem already calls it "reveng" — a `feature/reveng` integration branch + a `reveng-poc-charter`; `reveng` is also a real established CS abbreviation, e.g. Greg Cook's CRC RevEng tool → not a coinage). Reverse-derives the **as-built behavioral contract** of a codebase as OpenSpec specs: code is a **read-only oracle** (specs never override it — ADR-026 precedence `src > spec > docs`); pipeline = discover capabilities → distill neutral brief (faithfulness anchor) → recast into OpenSpec (`## Purpose` / `### Requirement[SHALL]` / `#### Scenario[WHEN/THEN]`) → **faithfulness check** (every requirement traces to a code/test oracle — no invented behavior) → gap report (cloud-only truth: RLS/triggers/edge-fns) → `openspec validate --specs` → **end-of-reveng score-card** (decision-changing criteria only: coverage · confidence · drift · validate · gaps · idempotency — vanity metrics dropped per the observability discipline).
- **Reuse-and-elevate (Strata), not reinvent**: genuine net-new (maos had no reverse-engineering tool — deliberate sibling-ecosystem gap); the methodology existed **applied-only** in a downstream React+Supabase project (its OpenSpec-adoption + source-precedence ADRs + a 9-capability `openspec/specs/` corpus). `reveng` encodes that as a reusable tool + **inherits the `content-recast` pipeline** (distill→anchor→recast→faithfulness-check→render) adapted from the *audience* axis to the *abstraction* axis. Sibling of `content-recast` in the `spec-lifecycle` family; routes/audits via `openspec-concierge`.
- **Scope-disciplined v0.1.0**: priority pair `src → spec` built fully; other `--from`/`--target` pairs (docs/ADRs/tickets→spec; src→README/AGENTS) are documented roadmap behind a **target-reality (anti-theater) filter** — never re-derive non-drifted docs "because the list allows it".
- **Dogfood cycle 1** (read-only): dry-run on a downstream project's `src/features/kanban` capability → faithfulness-checked against the live oracles (`tickets-store.ts`, `types.ts`, `*.spec.tsx`) → drift ~0% (as-built fidelity) → `openspec validate --specs` **9/9 passed** → 1 cloud-only gap (RLS board-hydration) documented as a limitation. Score-card 🟢. Recorded via `bin/dogfood-mark` (cycle 1, in-progress — self-evaluated, awaiting independent ratification per the ≥2-cycle promotion gate).
- Forged via `agentic-tool-forge`; named by `anima`; 6/6 self-validity + 8/8 anti-theater + 6/6 scope-discipline. Layer-Purity clean (OpenSpec is open-source/universal). Lifecycle handoff `→ /agentic-tool-evaluator` → `/agentic-tool-trainer`.

### Added — `postflight` **P3.5 SPAWN**: autonomous continuation-session launch (tool 5.1) (`postflight` skill v0.1.0 → v0.2.0)

- **NEW `bin/spawn-continuation.sh`** — the P3.5 SPAWN primitive. Consumes `postflight`'s P3 continuation seed and launches a fresh, **named** (`<ticket>-<slug>-#<short>`) detached `claude` session (auto-detect `tmux` → `cmux` → register+print fallback) with the seed injected as durable system context (`--name --session-id --append-system-prompt`) — so the work *continues itself* across the `/compact`/`/clear` boundary instead of waiting on a manual clipboard paste. Registers intent in the `~/.claude/jobs/<short>/{state.json,continuation-seed.json}` convention. POSIX Bash 3.2; jq-free; AAIF cross-vendor. Closes the lifecycle loop `preflight → work → postflight → (spawn) → preflight …`.
- **`skills/postflight/SKILL.md` v0.1.0 → v0.2.0 (MINOR)** — adds P3.5 SPAWN as an **optional, default-ON** phase after P3 HANDOFF (`SWEEP → DEBRIEF → HANDOFF → [SPAWN]`), `DoR(SPAWN)=P3 seed`. **7 guardrails** (high-blast — a real session burns tokens): kill-switch `POSTFLIGHT_SPAWN=0` · once-per-source-session idempotency marker · anti-recursion `POSTFLIGHT_SPAWN_DEPTH` cap (default 1) · capability-detect graceful-noop · seed secret-sanitization (refuses to inject secrets) · audit-trail · `--dry-run`. Composes (does **not** reinvent) the P3 seed + `session-fission`'s reseed idea. `/maos:postflight` command surfaces `--spawn`/`--no-spawn`/`--dry-run` + the `POSTFLIGHT_SPAWN*`/`MAOS_SPAWN_LAUNCHER` env vars.
- **Architecture invariant**: the context>N% auto-fire is a **live-agent skill-level** condition; the deterministic PreCompact shell hook stays snapshot-only and **never spawns** a token-burning session (anti-pattern #5/#9). Operator-authorized default-ON spawn (this session's `/enhance` directive).
- Reuse-and-elevate (Strata): tools 1-5 of the operator's spec were already covered by `preflight` (1-3) + `postflight` P1/P2/P3 (4-5); P3.5 is the one genuine gap (tool 5.1) — built as the next layer, not a rebuild. Cross-vendor / Layer-Purity: `bin/check-layer-purity` clean; `bash -n` + guardrail dry-runs green.

### Added — `postflight`: end-of-session lifecycle skill (exit-hygiene sweep + amnesic continuation seed) (v1.11.0)

- **NEW skill `skills/postflight/SKILL.md`** (named by `anima` — `postflight`, the end-of-session counterpart to `preflight`; together they bound the session: `preflight → work → postflight`). Three responsibilities, **safe-or-DEFER**: **(P1 SWEEP)** operationalizes `protocols/exit-hygiene.md` — surveys git / docs / ADRs / changelogs / memories / rules / tickets / worktrees, classifies by Eisenhower, **acts or registers** a tracked follow-up (read-before-discard mandatory; never clobbers a dirty tree / divergence-with-conflict / held `.git/index.lock`); **(P2 DEBRIEF)** calculates the session map by composing `morning-briefing` (its 7-section state) + synthesizing on top the objectives N-Tree + Eisenhower next-actions + gaps/pendings/undecided; **(P3 HANDOFF)** emits an **ai-agnostic continuation seed** (JSON-RPC-style agent-register envelope + human mirror) a fresh amnesic agent can resume from, printed + best-effort clipboard, `DoR(HANDOFF)=SWEEP+DEBRIEF`. Composes (does **not** reinvent) `exit-hygiene`, `sync-to-git`, `quiesce`, `morning-briefing`, `session-fission`, `commands/worktree`, `bin/dogfood-mark`. `/maos:postflight` command wrapper added (`commands/postflight.md`; subcommands `sweep` | `debrief` | `seed` | full).
- **NEW hook `plugin-scripts/governance/postflight-precompact.sh`** (PreCompact) — a **deterministic safety-net snapshot**: fires before `/compact` / `/clear` (and auto-compaction at high context — the "context > N%" case), writing a factual git/session continuation-seed snapshot inside the repo's git dir (git-ignored — never dirties the working tree; + a durable audit copy) so continuity never fully fails even if the skill was not invoked. **Never blocks** (exit 0 always); **does NOT fake the agentic synthesis** (deterministic skeleton; the rich seed is the skill's job — probabilistic muscle). Registered under a new **`PreCompact`** event in `hooks/hooks.json`. Env: opt-out `POSTFLIGHT_NO_AUTOSNAPSHOT=1`; opt-in PR-fetch `POSTFLIGHT_SNAPSHOT_PRS=1`; dir override `POSTFLIGHT_SEED_DIR`.
- **`skills/preflight/AUDIT.md`** — reuse-verification documenting that `preflight` v1.1.1 already satisfies the start-of-session responsibilities (branch-detect-without-interfering · heal-from-origin · worktree-on-mutation), so `postflight` **composes** rather than duplicates them (DRY / reuse-first). Closes #118.
- Cross-vendor / Layer-Purity: `bin/check-layer-purity` clean (0 operator/vendor strings); `bash tests/validate-plugin.sh` green; PreCompact hook dogfood-tested (valid JSON-RPC snapshot, exit 0).

### Added — `anima`: sovereign precision-naming engine (the namer — forge Phase-4 delegate + standalone) (v1.11.0)

- **NEW skill `skills/anima/SKILL.md`** (+ `kb/{_index,agentic-tools,brand-product,databases}.md`) — the ecosystem's single naming engine: turns "name this X" into ONE sovereign, research-grounded name for anything (directory · file · variable · DB table/column · protocol · skill/command/agent/mcp/plugin · product · manifesto · …). Research-first (web before pronouncing; re-research on gap; HITL-with-ranked-options only on a genuine data gap), a **Register Gate** (machine · agent · human) that routes warmth, a **12 CORRECTNESS + 4 RESONANCE** scorecard, 33-Socratic interrogation, sub-adapters + a self-extending `kb/`, and **envelope-safety** (machine system-name vs optional human soul-name). Returns a decided name + scorecard + rejected runner-up + citations — **not a menu**. `/maos:anima` invocation; standalone or as the forge's naming step.
- **`agentic-tool-forge` Phase-4 now delegates naming to `anima`** (with the existing 5-axis as the inline fallback when anima is unavailable) — completing the documented **body↔soul** pairing (the forge shapes the body; `anima` breathes the name). DRY: ONE naming engine for the whole `forge → evaluate → train` lifecycle.
- Cross-vendor / Layer-Purity: `bin/check-layer-purity` clean (0 operator/vendor strings — corp-specific example namespaces genericized to neutral placeholders on promotion); AAIF (Claude/Cursor/Codex/Copilot/Gemini/Aider). Promoted from user-scope (`anima` v1.0.0); its predecessor `nomenclator` deliberately **not** promoted (redundant — `anima` supersedes it).

### Fixed — `preflight` cross-session layer robustness (v1.10.1)

- **`peer-session-detect.sh`** — `${HOME:-}` guard so an unset `HOME` under the hook's `set -u` can never trigger an unbound-variable exit (resolves to UNKNOWN instead, preserving the never-blocks contract). Coerce a non-numeric `MAOS_PEER_FRESH_SECS` (e.g. `"90s"`) to the default `90` so it can't break the `-le` arithmetic under `set -e`. (PR #116 review — Copilot + Qodo.)
- **`skills/preflight/SKILL.md` → v1.1.1** — section heading "The 3 Responsibilities" → "The Responsibilities (R1–R3, + optional R1.5)" to match the 4-row table (Copilot review).
- **`tests/governance/test-peer-session-detect.sh`** — added a non-numeric `MAOS_PEER_FRESH_SECS` regression assertion.

### Added — `preflight` cross-session layer: peer-agent awareness (v1.10.0)

- **NEW lib `plugin-scripts/governance/lib/peer-session-detect.sh`** (named by `anima` — `peer-session-detect`/`psd_`, deliberately NOT `git-*` because it is a host-concurrency signal, not a git primitive; `git-safe-sync.sh` explicitly excludes host-specific signals, so they live here, kept separate). The **R1.5** cross-session layer of `preflight`: detects OTHER live agent sessions (peers) writing the **SAME checkout** so the session-start hook can **DEFER R2 (heal/pull)** while a peer is active — closing the gap R1's worktree-locks don't cover (same-cwd/same-branch peers, which `.git/index.lock` only catches at the instant of a write). **Optional + capability-detected + gracefully-degrading**: one ships an agent-session-transcript-mtime backend keyed by the working-tree path (self-excluded, freshness-windowed); when no backend resolves (off-host / dir unresolved) it returns `UNKNOWN` and callers treat that as report-only (**never over-defer** → stays useful on Cursor/Codex/Copilot/Aider). READ-ONLY; **never blocks**. Env seams: `MAOS_PEER_SESSION_DIR` (explicit override / portability seam), `MAOS_PEER_PROJECTS_DIR`, `MAOS_PEER_FRESH_SECS` (default 90), `MAOS_SELF_SESSION_ID`. Functions: `psd_peer_sessions` · `psd_status` (`BUSY_PEERS <n>` | `QUIET` | `UNKNOWN`) · `psd_repo_busy_by_peers`.
- **`preflight-session.sh` → v1.1.0** — composes the new lib at the orchestration layer (graceful if absent): computes peer status after R1, **DEFERs R2 when peers are active** (`heal=DEFERRED peers-active(<n>)`), and surfaces `peers=<n>|unknown` in the human line + SessionStart `additionalContext`. The pure-git `git-safe-sync.sh` is **unchanged** (its "no host-specific session signals" invariant is preserved — peer-detection composes on top, it is not injected into the pure-git lib).
- **`skills/preflight/SKILL.md` → v1.1.0** — documents R1.5, the capability-detection + graceful-degradation contract, the env seams, and the honest subdir-cwd limitation; adds the new lib to the Components table.
- **NEW test `tests/governance/test-peer-session-detect.sh`** — capability-detection (missing dir → `UNKNOWN`), fresh-peer counting with self + stale exclusion, empty-dir → `QUIET`, exit-code predicate, path-encoder. Existing governance suite unchanged (regression-clean).
- Cross-vendor / Layer-Purity: the host name appears only inside an env-driven, capability-detected optional backend (the established `morning-briefing` "no hardcoded vendors" pattern); `bin/check-layer-purity` clean.

### Added — `preflight`: governance-aware session/action bootstrap bundle (v1.9.0)

- **NEW skill `skills/preflight/SKILL.md`** (named by `anima`) — the governance-aware orchestrator for the three pre-work readiness steps, run at the start of a session/action: **(R1)** detect the right branch *without interfering* with other agents/sessions/worktrees, **(R2)** safely *heal* the current branch from origin, **(R3)** *isolate* file mutations in a worktree (lazily — only when about to create/update files). Reads whatever governance is present at invocation (`CLAUDE/AGENTS/CONTRIBUTING/README/protocols/memories`) and adapts the branch/worktree conventions rather than hardcoding. Composes (does not reinvent) `worktree-policy`, `/maos:worktree create`, `worktree-utils.sh`. `/maos:preflight` command wrapper added (`commands/preflight.md`).
- **NEW libs (pure git primitives, Layer-Purity clean, no host-specific signals)**:
  - `plugin-scripts/governance/lib/git-branch-detect.sh` (R1, **read-only**) — current branch / `@{upstream}` / ahead-behind / branches **locked by other worktrees** (`git worktree list --porcelain`) / tree-state {CLEAN·DIRTY·DETACHED·MID_REBASE·MID_MERGE}.
  - `plugin-scripts/governance/lib/git-safe-sync.sh` (R2, **safe-or-DEFER**) — `fetch` → classify → act: `merge --ff-only` (clean-behind) · `rebase --autostash` (clean-diverged) · **DEFER** (dirty / detached / mid-op / diverged-conflict→`rebase --abort` / `.git/index.lock` held). Never `--force`, never clobbers uncommitted or concurrent work.
- **NEW hooks**:
  - `plugin-scripts/governance/preflight-session.sh` — **SessionStart** (R1+R2). Reports branch situation + safe-heals; injects a concise `additionalContext`; **never blocks** the session. Opt-out `PREFLIGHT_NO_AUTOHEAL=1` (report-only).
  - `plugin-scripts/governance/preflight-edit-gate.sh` — **PreToolUse:Edit\|Write\|MultiEdit** (R3 safety-net). When about to mutate a file in the MAIN checkout, recommends isolating in a worktree. **WARN by default** (surfaces guidance, never blocks); `PREFLIGHT_EDIT_GATE=block` enforces (exit 2, JSON-RPC `-32003`), `=off` disables. Exempt: `.worktrees/*` edits, append-only `tasks.md`/`sessions.json`, non-git / outside-repo.
  - `hooks/hooks.json` — registers both (SessionStart append; new `Edit|Write|MultiEdit` PreToolUse matcher).
- **Verified**: R1 correctly flags `main` as locked-by-another-worktree (non-interference); R2 dry-run across all 6 states (HEALED_FF · UP_TO_DATE · HEALED_REBASE · DEFER-conflict-with-HEAD-restored · DEFER-dirty · DEFER-detached); edit-gate WARN/block/off/exempt paths; Layer-Purity 0 violations; `validate-plugin.sh` PASS; all scripts `bash -n` clean.
- **Plugin bump** 1.8.1 → 1.9.0 (MINOR — additive feature bundle: 1 skill + 1 command + 2 hooks + 2 libs).

### Added — Agentic Session Harness (ASH) engine (Layer-1 community promotion)

- **Promoted the generic, vendor-neutral session-observability engine** from a host product (vek-im/vkl-rct-list-web) per the operator's documented Track A rename-map. Layer-Purity clean (verified by `bin/check-layer-purity`). New:
  - `skills/agentic-session-harness/` — self-contained engine bundle: `SPEC.md` (FROZEN-17 schema), `bin/agentic-{walkthrough,decisions,decide,reindex,fix-dangling-symlinks}` (renamed from `ash-*`), `hooks/{link,resume,stop-fallback,decide-merge,lib}.sh` (dropped `ash-` prefix). CLIs source `../hooks/lib.sh` relatively. Smoke-tested: lib loads + all CLIs run `--help`.
  - `skills/walkthrough-concierge/` — teach/route/anchor concierge over the engine (sibling of `maos-concierge`); de-coupled from org-specifics.
  - `skills/decision-capture/` — WHEN to call `agentic-decide`.
  - `bin/check-layer-purity` — Layer-Purity verification utility.
- **Opt-in activation**: hooks ship as files (NOT auto-wired) so ASH never forces journaling on consumers.
- **Sentinel coexistence**: ASH journals (`.claude/audit/<YYYY-MM>/<DD>.jsonl`) and Sentinel traces (`session_*.jsonl`) share the sink without collision — complementary (decision-audit vs anomaly-guard).
- **Promotion note**: accelerated past the dogfood gate via explicit operator override 2026-06-02 (audit-trailed); the Vek corporate Layer-2 overlay promotes separately to the private toolkit.

### Fixed — README install/config/usage drift (docs-only)

- **Installation commands were incorrect and would fail if followed**: README used `claude plugins marketplace add` / `claude plugins install multi-agent-os` (`claude plugin`/`claude plugins` are valid aliases — the real breakage was the wrong artifact name + invalid settings shape, both corrected below) and the wrong artifact name (`multi-agent-os` is the **repo**; the **plugin is `maos`** per `plugin.json`). Corrected to the official in-session `/plugin marketplace add ekson73/eko-claude-plugins` + `/plugin install maos@eko-claude-plugins` (verified against code.claude.com/docs), with the `/maos:<name>` namespace clarified, `claude --plugin-dir`/`claude plugin validate` for local dev, and a corrected **project/team** block using `extraKnownMarketplaces` + `enabledPlugins` in `.claude/settings.json` (the prior `{"plugins":["/path"]}` shape was invalid). Same fix applied to `install/DEPRECATED.md`.
- **Stale capability tables refreshed**: README listed 6 commands / 11 skills / 9 agents; the plugin now ships ~15 / 40+ / 20+. Tables relabeled as **representative** with a pointer to `/help`, `/agents`, and `/maos:maos-concierge` (drift-resistant — avoids re-enumerating a fast-moving catalog). `/status` → `/maos:agentic-status` (the rename that resolved the Claude Code built-in `/status` collision). Plugin-structure tree counts corrected.
- Docs-only; no code, manifest, or version change.

### Added — `dogfood-mark --backfill` manifest replay (v1.8.1)

- **`bin/dogfood-mark --backfill <manifest.jsonl>`** — implements the spec §6 Phase-2 backfill (manifest path): batch-replays an evidence-bearing JSONL manifest (one `{tool,cycle_id,status?,ratified?,evidence[]?,note?}` object per line), **re-invoking `dogfood-mark` per row** so all existing validation, the anti-theater `complete`-requires-`ratified`+`evidence` gate, idempotency, and the atomic lock are reused (DRY — no logic duplicated). **Anti-hallucination**: a `complete` row without evidence is REFUSED and tallied as failed — the ≥2 gate is met by **real history, never inflation**. `--dry-run` supported; blank/`#`-comment lines skipped.
- **NEW fixture** `docs/dogfood-backfill-example.jsonl` — honest manifest recording the `convergence-engine` tool's real cycles (001 complete = materialization PR #104; 002 in-progress = first executable dispatch PR #106). Tally is truthful (`1/2`, gate NOT-yet-met) — the fix makes counting *real*, it does not game the gate. Closes the operator-flagged "cycle counting was theater (nobody tallied)".
- **Honest scoping**: Phase 2.1 (auto-*deriving* a manifest by scanning ASH journals / changelogs / transcripts) is **deliberately deferred** — that heuristic prose-scanner is a separate, riskier effort and must not be faked. Spec §6 updated to reflect implemented-vs-deferred.
- **Plugin bump** → 1.8.1 (PATCH — additive flag on an existing primitive; stacks on the v1.8.0 `convergence-guard`).

### Added — `convergence-guard` deterministic master-condition gate (v1.8.0)

- **NEW executable** `bin/convergence-guard` — emits a deterministic `ALLOW` / `REFUSE` verdict (exit `0` / `3`, jq-parseable JSON) for a REFINE/SELECT convergence loop **before it runs**, enforcing the two CHECKABLE proxies of the `convergence-engine` master condition: (1) **verifier > generator** → prefer a deterministic oracle (`f=0`); a clean+passing oracle on a high-confidence output REFUSES the loop (selectivity gate — the self-critique paradox, Huang 2024); (2) **verifier independent** → a same-axis/same-brand verifier is REFUSED (correlated blind-spots). Fail-safe: missing/ambiguous inputs → REFUSE (enum validation + oracle/result dependency). **Independence by correlation-class** — same-brand peers (`claude-opus` vs `claude-sonnet`, `gpt-4` vs `gpt-4o`) REFUSE, not just identical tags; structured axis tags keep their discriminator. Built-in `--self-test` (12/12 assertions = its own deterministic oracle). POSIX Bash 3.2 + jq, Layer-Purity-clean.
- **Why** — closes the gap where the engine's master condition was *documented* but **model-judged**; the gate is now **deterministic-harness-enforced** (matching the existing "stopping is deterministic-harness-enforced, never model self-judgment" invariant). Honest scoping: it enforces the two structural proxies, it does NOT fabricate an accuracy measurement it cannot observe at runtime (anti-theater).
- `skills/convergence-engine/SKILL.md` Protocol Rules gain the mandated `convergence-guard` call (size kept < 12288B repo convention). First real executable dispatch of the engine (routing this very work-set) = the empirical R8 closure.
- **Plugin bump** 1.7.0 → 1.8.0 (MINOR — additive executable + enforcement).

### Added — `convergence-engine` skill + 3 dependent agents (v1.7.0)

- **NEW skill** `skills/convergence-engine/` (`SKILL.md` + `PRIOR-ART.md`) — an iterative multi-agent quality-convergence engine: a **deterministic harness × probabilistic cognition** kernel that routes one of three regimes by verifiability — **REFINE** (self-improve loop) · **SELECT** (best-of-N / debate→converge) · **DEFER** (HITL) — under a non-negotiable **master condition** (`verifier_accuracy > generator_accuracy` AND verifier independent) and a closed-form **economic stop** (`n* = 1 + ⌈ln((1−ρ)·g₀·V/C)/ln(1/ρ)⌉` → robustly ≤3–4 rounds). Floor = human-parity (~90%, NOT 100%); the 10–15% HITL residue is by design.
- **NEW agents** (the engine's probabilistic primitives, ported vendor-neutral): `agents/perspective-trio.md` (3 parallel orthogonal lenses — SELECT/breadth), `agents/cascade-resolver.md` (N sequential diverse score-uplift attempts + 8 termination conditions = economic-stop — REFINE), `agents/persona-pipeline.md` (6-stage risk-scaled review board → `certainty` — vertical-depth verify).
- **Anti-over-engineering / DRY**: the engine **composes existing primitives, builds NO new engine** — SELECT routes to the existing `skills/converge/`; deterministic layer reuses the `CONTRIBUTING.md` bot-convergence gate + hooks + git. Self-critique-paradox guard: never loop on a clean high-confidence output (Huang et al. 2024). `skills/converge/SKILL.md` gains a bidirectional cross-ref (converge = the SELECT-regime synthesizer under the engine).
- **Vendor-neutral (MIT, layer-pure)**: zero corporate/vendor-specific naming; portable across Claude Code / Cursor / Codex / Gemini CLI / Copilot. Research-grounded (Self-Refine Madaan 2023 · Huang 2024 self-correction limits · Reflexion · CRITIC · Multiagent-Debate Du et al. 2024) — see `PRIOR-ART.md`. Related auto-orchestration agents (`best-fit-router`, `agent-forger`) intentionally NOT bundled (YAGNI — not dispatched by the engine).
- **Plugin bump** 1.6.0 → 1.7.0 (MINOR — additive skill + agents).

- **docs(branching)**: documented GitHub Flow (Class B) model in `AGENTS.md` (SSOT) + `ADR-004`; added GEMINI.md / Copilot pointers; README badge. Companion to ADR-003 (source float).

### Added — `maos-concierge` skill (v1.6.0)

- **NEW skill** `skills/maos-concierge/` (SKILL.md + `AWARENESS-REGISTRY.md` + `CANON.md` + `references/socratic-33q.md` + `dashboard.html`) — a single onboarding/guide/anchor entry-point over the entire MAOS framework (agents · skills · commands · protocols · governances). **6 modes**: `explain` (teach), `onboard` (guided newcomer ramp), `guide` (intent → right tool + runbook), `audit` (read-only MAOS-compliance), `anchor` (surface canonical decisions + flag drift), `dashboard` (ASCII onboarding-map + optional self-contained HTML companion).
- **Anti-over-engineering / DRY**: ROUTES + TEACHES + ANCHORS over existing tools — reimplements NOTHING, wraps no skill/MCP, forges no agent (routes TO The Forge), mutates nothing in audit/anchor. Self-executed the Forge 33 Socratic Questions → `references/socratic-33q.md` (the spec).
- **Vendor-neutral (MIT, layer-pure)**: no corporate/vendor-specific content — portable across Claude Code / Cursor / Codex / Gemini CLI / Copilot. Sibling (cross-vendor concierge-family pattern) of `specdd-concierge` / `vek-concierge` (Vek layer) / `atlassian-concierge`.
- **Plugin bump** 1.5.2 → 1.6.0 (MINOR — additive skill). Origin: operator `/enhance` 2026-05-28.

### Added

#### `agentic-tool-evaluator` + `agentic-tool-trainer` — close the create→evaluate→train loop

- **NEW skills** (Agent Skills standard, AAIF cross-vendor): `skills/agentic-tool-evaluator` (behaviorally evaluate/score/QA any agentic-tool — skill/agent/command/prompt/MCP-tool — via with/without control + 0–5 rubric; read-only `EVAL-REPORT` + `--json`) and `skills/agentic-tool-trainer` (reflect-loop improvement `trace→reflect→distill` with Pareto guard + bounded iterations, **plus** distill-a-new-tool-from-an-observed-task mode → `WALKTHROUGH` + draft hand-off).
- **NEW shared reference** `protocols/agentic-tool-lifecycle.md` — taxonomy, AAIF frontmatter contract, behavioral-eval method (golden-set + with/without + rubric, NOT code unit-testing), reflect-loop training method, `--json`/`_agent_feedback` envelope, **Rovo bridge** (SKILL.md→Forge `rovo:agent` codegen — Rovo does not consume SKILL.md natively), DUED sunset.
- **DRY/SSOT**: NO redundant "creator" skill — authoring already lives in `skills/skill-writer` (skills) + `agents/forge.md` (agents, incl. 33 Socratic Q + Goldilocks + KPI). The creator-need "observe task → distill skill" is folded into trainer `distill` mode. Reuses `forge.md` KPI scale; composes with `rule-quality-tests` + `qa-validator` + `operator-quote-capture`.
- **Honest scoping**: "test" = behavioral eval (not code unit-test); "train" = reflective prompt-optimization (DSPy/GEPA/SIMBA lineage). Gamification + collaboration/share-results explicitly deferred to v2 (YAGNI). Design spec: `docs/specs/2026-05-28-agentic-tool-evaluator-trainer-design.md` (33 Socratic Q+A per skill).

#### `quiesce` — session-quiescence agentic-tool (compose /goal + pluggable driver)

- **NEW skill** `skills/quiesce/SKILL.md` + **NEW command** `/quiesce` — thin preset that drives the current session to QUIESCENCE (no open ticket/gap/fix/failure/PR, every PR green + answered, agentic convergence) by composing the native `/goal` condition-loop with a pluggable inner driver (default `auto-pilot`, in-repo; `--driver=auto-orchestrator` for the operator's user-scope stack). PDCA-converges open PRs and auto-files tracking tickets for out-of-radar gaps.
- **Override flags**: `--scope`, `--condition`, `--driver`, `--auto-merge`, `--auto-merge-reason`, `--auto-fix`, `--self-fix`, `--autonomy-threshold`, `--max-pdca`.
- **DRY/SSOT**: reimplements nothing — sibling to `auto-pilot` (single-goal delegation kernel); reuses STOP-marker grammar + Sentinel bounds + worktree-policy.

#### `session-fission` — on-demand, non-destructive tangled-session splitter (v1.6.0, MVP v0.1.0)

- **NEW skill** `skills/session-fission/SKILL.md` — splits one tangled Claude session (an N-Tree of atomic contexts collapsed into a single linear transcript) into clean, focused, atomic-context sessions via **non-destructive distill-and-reseed**. Relieves context bloat, cognitive overhead, and token exhaustion. The source session is **archived, never mutated or deleted** (recoverable via native `/resume`).
- **NEW command** `commands/session-fission.md` — `/maos:session-fission [transcript.jsonl] [--apply]` (dry-run by default).
- **NEW scripts** `plugin-scripts/session-fission/` — `inventory.sh` (READ-ONLY transcript → atomic-context N-Tree JSON), `snapshot.sh` (backup + manifest + gitleaks = rollback anchor, idempotent by SHA), `seed.sh` (Ticket-as-Prompt seed scaffold per cluster; agent fills the distilled context).
- **NEW spec** `docs/specs/session-fission-spec.md` — feasibility verdict, option analysis (A/B + C/D/E), algorithm, data shapes, safety contract.
- **Feasibility (validated vs `code.claude.com/docs/en/sessions` + on-disk transcript schema)**: native `/branch`/`--fork-session` *copy* the whole conversation (don't relieve bloat); surgical mid-message trimming is unsafe (append-only `parentUuid` DAG + paired `tool_use`/`tool_result` ⇒ unresumable). Fission fills the gap: distill each atomic context into a light seed and reseed, preserving the original.
- **Safety**: read-only on source; snapshot before any archive; idempotent; rollback via `/resume` + retained backup. Layer-pure (generic; backup/seed dirs env-configurable; no operator-specific content).
- **Deferred**: v2 automated spawn + CPT `topology.md` emission + rollback command; v3 sentinel anomaly rule + status-map template + morning-briefing/auto-orchestrator deep wiring.

#### `founder-*` family — Anthropic Founder's Playbook converted to agentic-tools

- **NEW skills** (Agent Skills standard, vendor-neutral): `founder-playbook` (lifecycle router + `references/product-matrix.md`), `founder-stage-idea`, `founder-stage-mvp`, `founder-stage-launch`, `founder-stage-scale`. Each stage skill carries its goal, exit-criteria gate, failure modes + mitigations, and ready-to-use exercise prompts / emittable templates.
- **NEW agent**: `founder-coach` — delegatable "founder as orchestrator-of-agents" coaching persona (stage diagnosis + exit-gate review).
- **NEW command**: `/founder-playbook` — thin wrapper over the router skill.
- **Origin**: framework adapted (process & methodology, original prose, attributed — no verbatim copy) from Anthropic, *The Founder's Playbook: Building an AI-Native Startup* (2026-05-14, https://claude.com/blog/the-founders-playbook). Capability classes are vendor-neutral (conversational-research / agentic-coding / workflow-automation) with Claude (Chat/Code/Cowork) as the reference implementation. Resolves #85.

#### Sandwich Namespacing — `command_namespace` + `vendor_reserved_audit` in plugin.json (v1.5.2)

- **NEW `.claude-plugin/plugin.json` `command_namespace` block** — declarative prefix `maos:` for commands (Layer 2 of Sandwich Namespacing 5-layer pattern). Forward-compat: when Claude Code runtime supports `command_namespace` declaration, commands surface as `/maos:<name>` preventing cross-plugin collision. Until runtime supports, Layer 3 (function-specific filename) handles disambiguation.
- **NEW `.claude-plugin/plugin.json` `vendor_reserved_audit` block** — Layer 4 reference pointing to canonical vendor-reserved-words list at [ekson73/vek-dot-claude:docs/vendor-reserved-words.md](https://github.com/ekson73/vek-dot-claude/blob/main/docs/vendor-reserved-words.md) (36+ Claude Code built-ins + Cursor/Copilot/Aider/Gemini/Goose).
- **Origin**: empirical observation 2026-05-21 — `commands/status.md` collided with Claude Code built-in `/status`. Layer 3 fix shipped v1.5.1 (rename to `agentic-status`); Layer 2 + Layer 4 reference shipped here v1.5.2.

### Changed

#### AGENTS.md §34 + §73 refinement — Sandwich Namespacing rationale split (v1.5.2)

- **REFINED §34 Naming rule**: split into 2 statements — skills+agents (no `maos-` prefix in filename — runtime auto-namespaces) vs commands (use function-specific filenames + manifest `command_namespace` block — runtime auto-namespace empirically unreliable). Cites empirical collision evidence + vendor-reserved-words list.
- **REFINED §73 Architecture decision**: same split + cross-reference to sister-PR `ekson73/vek-dot-claude#54` (vendor-words list, Sandwich Layer 4).

#### Command `status` → `agentic-status` (v1.5.1 — naming collision fix)

- **RENAME** `commands/status.md` → `commands/agentic-status.md` to resolve empirical collision with Claude Code built-in `/status` (observed 2026-05-21; built-in surfaces session/model/auth metadata, not agentic-system state)
- **DEPRECATION ALIAS**: `commands/status.md` retained for 1 release with deprecation warning + redirect to `/agentic-status`; hard-removed in **v1.6.0**
- **Sandwich Namespacing pattern** Layer 3 (function-specific filename) — paired with companion PRs:
  - PR-3 manifest extension (`.claude-plugin/plugin.json` `command_namespace` block — Layer 2)
  - Companion vendor-reserved-words list (sister-PR [ekson73/vek-dot-claude#54](https://github.com/ekson73/vek-dot-claude/pull/54), merged — Layer 4 audit reference)
  - AGENTS.md §34/§73 refinement (Layer 5 convention/docs)
- **Unchanged**: `skills/status-map/SKILL.md` already has `-map` qualifier; no collision risk; remains invocation target of `/agentic-status`
- **Refs**: Sister-PR (vendor-words audit list — Sandwich Namespacing Layer 4) at [ekson73/vek-dot-claude#54](https://github.com/ekson73/vek-dot-claude/pull/54) (merged 2026-05-21)

### Added

#### Skill `auto-pilot` v0.1.0 — Autonomous unattended orchestration entry point

- **NEW `skills/auto-pilot/SKILL.md`** — thin orchestration kernel that composes existing primitives (`delegate-governance`, `converge`, `agent-select`, `delegation-{init,dna,finalize}-prompt.md`, `sentinel/`) into a single goal-level entry point. No new agents, no new hooks, no new protocols beyond the DNA payload v1.1 block.
- **NEW `commands/auto-pilot.md`** — operator-facing command surface: `/auto-pilot "<goal>" [--mode=<mode>] [--band=L1|L2|L3] [--max-depth=2]`.
- **Delegation modes**: `sequential`, `parallel`, `recursive`, `debate-converge`, plus `dueto` / `swarm` naming sugar over `parallel`.
- **Autonomy bands** `L1-cautious` / `L2-bounded` (default) / `L3-extended` — keyed off the existing rejection-conditions list in `delegation-init-prompt.md`; no new tunables.
- **Anti-loop invariants** reused from `agents/orchestrator.md` with depth tightened to ≤ 2 for unattended runs.
- **Validation**: `tests/dogfood-auto-pilot.sh` (2 scripted cycles, no real Task spawns) + new assertions in `tests/validate-plugin.sh` (frontmatter, 12 KB size ceiling, reciprocity link).

#### Protocol `delegation-dna-prompt.md` v1.0 → v1.1 — additive DNA Payload block

- **NEW "DNA Payload v1.1 (auto-pilot, optional)" section** — emitted by `auto-pilot` when driving multi-spawn goals. Fields: `parent_agent_id`, `depth` (hard-cap 2), `mode`, `autonomy_band`, `goal_root`, `attempts_remaining`, `escalation_triggers` (pointer to existing §Escalation Rule, not re-authored).
- **Backward-compatible**: v1.0 callers do not emit the block; v1.1 readers tolerate its absence. Token budget still within 1500 (1280 estimated).
- **Reciprocity**: `skills/delegate-governance/SKILL.md` Related section now links `skills/auto-pilot/SKILL.md`.

### Changed

#### Skill `converge` v1.1.0 → v1.1.1 — Operational complement to Invariant 6 (cherry-picked from superseded PR #47)

- **NEW §11 "Downstream-agent handoff" template** — concrete neutral-framing markdown template for handing converge output to next agent/human. Operationalizes Invariant 6 by addressing the most common prompt-injection vector (the handoff message itself).
- **NEW `no-convergence-possible` output template example** — Failure modes section now includes full markdown example for when proposals contradict at axiom level (escalation path documented inline).
- **NEW worktree-compatibility bullet** in "When to use" — clarifies converge output lands in active worktree without coordination conflicts.
- **NEW bidirectional cross-references**:
  - `protocols/delegation/delegation-init-prompt.md` ↔ converge (handoff feeds delegation context)
  - `skills/delegate-governance/SKILL.md` ↔ converge (when sub-agents return competing proposals)
- **NEW PRIOR-ART.md "Dogfooding insights" section** — retrospective on v1.0.0 real-world usage (2-hour session, 7 parallel research agents) documenting what worked + the gap that drove v1.1.0.
- All changes are non-functional doc additions; no behavioral change to existing 5-act protocol or ACT 4 scan.
- Source: cherry-picked from PR #47 (closed as superseded) which was opened pre-#46 merge; this PR preserves PR #47's unique valuable additions atop main's current v1.1.0.

#### Skill `converge` v1.0.0 → v1.1.0

- **NEW Invariant 6: audit-not-persuasion / anti-prompt-injection** — output is a record for downstream evaluation, NOT a debate move. Forbids leading questions, asymmetric framing, victory tallies, "what do you think?" closers, first-person possessives, emotive adjectives applied unevenly, and embedded prompt-injection patterns
- **NEW end-of-ACT-4 mandatory impartiality scan** — before emitting §5 synthesis, scan output for persuasive framing and rewrite neutrally
- **NEW toggle `output_language`** ∈ {`auto`, `pt`, `en`, `es`, `<ISO-639-1>`} — explicit control over output language with reproducibility recorded in audit chain
- **EXTENDED §9 audit chain** — now includes `bias_techniques_applied` (e.g., runner-up-synthesizes attribution disclosure) and `output_language`
- Driven by real-world dogfooding feedback documented in issue #45 (caught a regression in a v1.0.0 production run where AI runner produced output with subtle persuasive framing toward downstream agent — skill needed to defend against this class of regression)

### Added

#### maos-mcp-hub v2.2.0 — VKS-1853: PR Interaction Ops + Params Standardization + Priority Support (Gaps 6, 7, 8)

- `servers/bitbucket/tools.py` — 3 new tools: `add_pr_comment` (top-level or threaded), `update_pr_description` (PUT-only body), `reply_to_pr_comment` (explicit threading wrapper). Standardizes params across ALL `pull_request.*` operations: every op now accepts both `pr_id` (canonical) and `pull_request_id` (alias), plus `account` for multi-persona auth. Helper `_normalize_pr_id(pr_id, pull_request_id)` handles disambiguation (raises on conflict, supports equal values).
- `lib/bitbucket/client.py` — 2 new HTTP methods: `add_pr_comment(pr_id, content, parent_id=None)` → `POST /pullrequests/{id}/comments` and `update_pr_description(pr_id, description)` → `PUT /pullrequests/{id}`. Both `max_retries=0` (non-idempotent; protects against race with concurrent edits for description, against duplicate comments for comments).
- `gateways/bitbucket/actions.py` — `RESOURCE_MAP["pull_request"]` now has 11 ops (was 8). Added governance hints and next-steps for the 3 new ops (e.g., "preferir reply_to_comment para manter threading", "idempotente mas NAO preserva mudancas concorrentes").
- `gateways/jira/actions.py:create_issue` — Now accepts optional `priority: str` (serialized as `{"name": value}`, Jira canonical form) and `assignee_account_id`. When a screen-scheme rejection occurs (e.g., issue type `Intervenção Técnica - I.A.` id 10407 in project VKS), surfaces a `screen_scheme_hint: True` result with a descriptive `hint` instead of a cryptic 400 — unblocks automated issue creation for IT-IA workflow.
- `docs/adrs/ADR-002-pull-request-ops-custom-wrapper.md` — Decision record: custom wrapper chosen over Rovo Dev API (Route B) because PR #40 already demoted atlassian-rovo to Tier-3 fallback. Delegating new functionality *back* to Rovo would reverse the architectural direction.
- `tests/test_bitbucket_client.py` — 5 new tests for PR methods (top-level, threaded reply, 404, update, non-idempotent-no-retry).
- `tests/test_gateway_bitbucket.py` — 9 new tests (11-ops assertion, governance for 3 new ops, `_normalize_pr_id` edge cases: canonical, alias, both equal, both missing, conflict).
- `tests/test_gateway_jira.py` — 4 new tests for priority handling (serialization, omission, screen-scheme rejection, non-priority error propagation).

### Changed

- `hub.py:HUB_VERSION` bumped from `1.0.0` → `2.2.0` (SemVer minor: 3 new ops are additive; existing `pr_id`-only callers still work).
- Gateway action count: Bitbucket 52 → 55 (cross-gateway total 96 → 99). Updated `tests/test_gateway_discover.py` and `tests/test_hub_registration.py` assertions accordingly.
- `servers/bitbucket/__init__.py:__version__` bumped `2.0.0` → `2.2.0`.
- README.md updated to reflect 55-action Bitbucket gateway and 99-action total; new v2.2 History entry.

### Validated

- `pytest` → 171/171 passing (18 new VKS-1853 tests + 153 existing).
- Non-breaking: all existing positional-or-keyword call sites (`pr_id=42`) continue to work. Agents using `pull_request_id=42` now work too.
- Safety: `_normalize_pr_id` raises `ValueError` on conflict or missing — bad calls fail fast with clear message.

#### GaaS/GaaC Agentic Delegation Framework (v1.0)

- `protocols/delegation/provider-matrix.md` — cross-provider lookup (Jira/Linear × Bitbucket/GitHub/GitLab × Secrets × Observability) citing source-of-truth files per cell
- `protocols/delegation/delegation-init-prompt.md` (~894 tok) — start-of-delegation prompt (4 cognitive lenses, Anti-Conflict Phase-1, provider detection, output contract)
- `protocols/delegation/delegation-dna-prompt.md` (~973 tok) — mid-flight guardrails (token watchdog, TTL, Sentinel, escalation, DNA heritage block for recursion)
- `protocols/delegation/delegation-finalize-prompt.md` (~1232 tok) — cleanup/handoff/learning (worktree lifecycle, ticket/PR closure via matrix, sanitize, learning entry template)
- `skills/delegate-governance/SKILL.md` — discoverable skill routing delegator/delegated to the right phase
- `plugin-scripts/gaac/delegate.sh` — CLI emitter auto-detecting ticket (key prefix) + VCS (git remote) providers, prepending dynamic context header
- `templates/memory-snippets/delegate-governance-memory.md` — paste-able blocks for user-scope memory
- `tests/validate-plugin.sh` — delegation-framework assertions (files exist, token budget ≤1500, CLI exec + 3 phases exit 0, skill frontmatter)

#### Converge Skill v1.0.0 — Cross-Agent Proposal Convergence

- `skills/converge/SKILL.md` — vendor-neutral 5-act protocol (steelman → critique → compare → synthesize → reject-log) for converging ≥2 AI-agent proposals into one validated synthesis. Single-session capable, general-purpose (not code-only). Optional toggles: `devil_advocate` (auto/on/off), `cognitive_activations` (inline list or catalog URI), `max_rounds`, `consensus_threshold`, `mcp_backend`.
- `skills/converge/PRIOR-ART.md` — survey of 20+ artifacts (sjarmak/converge, claude-octopus, peteski22/star-chamber, Solvely-Colin/Quorum, blueman82/ai-counsel, claudeblattman.com/council, AltimateAI/claude-consensus, dubs3c/council, onevcat/argue, et al.); cited primitives, universal gaps, quarterly maintenance protocol. Anti-NIH discipline with embedded prior-art table inside SKILL.md.
- Differentiators (validated as universal gaps in 20+ surveyed artifacts): (1) reject-log as first-class artifact, (2) devil's-advocate as TOGGLE (only Quorum had flag; others always-on/off), (3) cognitive-activations 1st-class with pluggable catalog URI (closest was /council with fixed `--type` rosters), (4) steelman-FIRST act ordering (sjarmak had as rule, not phase), (5) general-purpose scope (most prior art is code-review-scoped).

#### Pulse Skill v0.1.0 — Session Re-orientation + Eisenhower-DAG Planning

- `skills/pulse/SKILL.md` — vendor-neutral 5-phase protocol (memory refresh → status snapshot → dependency graph → Eisenhower 2x2 → route+persist) for session re-orientation. Single-session, output-budgeted, runtime-portable. Optional toggles: `persist`, `dry_run`, `consume_prior` (chain-link to prior pulse artifact), `persist_path`, `backlog_path`. Strict phase ordering with explicit skip-rules per phase; `defer-trigger` route as first-class taxon; cycle break-heuristic before escalation.
- `skills/pulse/PRIOR-ART.md` — survey of 20+ artifacts (hacktivist123/agent-session-resume, softaworks/agent-toolkit/session-handoff, MeisnerDan/mission-control, kenjudy/pdca-framework, realYushi/my-gtd-buddy, iamzifei/gtd-coach-plugin, mcpmarket OODA-loop skills, LangGraph plan-and-execute, et al.); cited primitives, universal gaps, decision matrix, quarterly maintenance protocol. Anti-NIH discipline with embedded prior-art digest table inside SKILL.md.
- Differentiators (validated as universal gaps in 20+ surveyed artifacts): (1) memory + status + DAG + Eisenhower + chain-linked persistence combined in one SKILL.md (no surveyed artifact combines >2), (2) `defer-trigger` route as first-class taxon (most tools collapse it into "backlog", losing the wake-up condition), (3) `consume_prior` chain-link semantics for compounding pulses across sessions, (4) cycle break-heuristic before escalation (deterministic recommendation > error), (5) vendor-neutral runtime-portable Skill format (most session-re-orientation tooling is SaaS or runtime-locked).
- Design process: meta-PDCA convergence loop using `/converge` skill (eat-our-own-dog-food). Three proposals (orchestrator A + best-practices-researcher B + code-simplicity-reviewer C) merged via 5-act protocol: steelman → critique → compare → synthesize → reject-log. Audit chain preserved.

### Fixed

#### maos-mcp-hub — VKO-88: Jira search endpoint migration (CHANGE-2046)

- `lib/jira/client.py:search_jql` — Migrated from deprecated `/rest/api/3/search` (HTTP 410) to new `/rest/api/3/search/jql`. Replaced `startAt` integer pagination with `nextPageToken` opaque string. Added optional `fields` and `expand` params for payload control.
- `gateways/jira/actions.py:search_jql` — Updated signature to match: `next_page_token: str = ""`, `fields: list[str] | None = None`, `expand: str | None = None`. Schema auto-regenerated via `SchemaRegistry` from the new signature.
- `tests/test_gateway_jira.py` — Updated existing mock to `/search/jql` + `nextPageToken`. Added 2 regression tests: `test_execution_search_jql_with_pagination_and_fields` (token + fields + expand) and `test_execution_search_jql_no_deprecated_startat_sent` (guard against re-introducing `startAt`).

#### Validated

- pytest tests/ → 153/153 passing (151 + 2 new)
- Real Jira API smoke test: page 1 returned 3 VKS issues + valid `nextPageToken`, page 2 paginated successfully.

### Removed

#### maos-mcp-hub — VKS-1694 Flat-Tools Residue Cleanup (Phase 2 / v1.7)

- `hub.py` — Removed the legacy flat-tool registration block in its entirety (the `if _expose_flat:` gate, the flat loop, and the per-server stderr dump in the summary)
- `MAOS_EXPOSE_FLAT_TOOLS` env var — No longer honored; variable removed from `.env.example`
- `mcp-tools/maos-mcp-hub/servers/bitbucket/server.py` — Deleted (metadata no longer needed; auto-discovery deprecated for Atlassian dirs)
- `mcp-tools/maos-mcp-hub/servers/jira/server.py` — Deleted
- README.md — Removed the "Available Tools (Bitbucket Server)" flat-tool reference section (~110 lines of deprecated docs)

### Changed

#### maos-mcp-hub — VKS-1694 Phase 2 follow-up

- `servers/{bitbucket,jira}/__init__.py` — Gateway-only modules now export just `TOOLS` (no longer `SERVER_INFO`); package version bumped to `2.0.0`
- `hub.py` — Simplified hub summary (no more "Flat servers" line), silenced auto-discovery skip warnings for directories without `server.py` (expected state)
- README.md — "Migration: Flat → Gateway" section updated to reflect v1.7 (removal complete, rollback path removed); "Why the change" + "Timeline" now reference v1.5 → v1.7 trajectory
- CLAUDE.md (root) — Simplified "MCP Tools" section to single-paragraph description of gateway-only architecture

#### Impact (v1.6 → v1.7)

- **No behavior change at runtime** — v1.6 already defaulted to flat-hidden via `MAOS_EXPOSE_FLAT_TOOLS=false`
- **Rollback via env flag removed** — consumers must use `atlassian_*` gateways (zero runtime consumers confirmed by VKS-1694 audit)
- **Handlers preserved** — `servers/{bitbucket,jira}/tools.py` unchanged; gateways still import `TOOLS` dict directly

### Phase 1 (previously under [Unreleased])

#### maos-mcp-hub — VKS-1694 Flat-Tools Residue Cleanup (Phase 1 / v1.6)

- `hub.py` — Flat-tool registration loop gated behind `MAOS_EXPOSE_FLAT_TOOLS` env var (default: `false`); introduced in this release, removed in v1.7
- `.env.example` — Documented `MAOS_EXPOSE_FLAT_TOOLS` rollback flag (removed in v1.7)
- `README.md` — Added "Migration: Flat → Gateway" section with full 30-tool mapping table; marked flat namespace as deprecated
- `CLAUDE.md` (root) — Updated "MCP Tools" section with deprecation notice
- `plugin-scripts/governance/lib/json-rpc.sh` — Updated PR workflow descriptive strings to reference `atlassian_bitbucket` meta-tool

## [1.5.0] - 2026-04-10

### Added

#### Skills (skills/)

- `response-compression/SKILL.md` — Output verbosity control (60-85% token reduction); profiles: none/lite/full/ultra; auto-mapped to agent role; derived from JuliusBrussee/caveman (MIT)

#### Governance (plugin-scripts/governance/)

- `token-budget-gate.sh` — PreToolUse[Bash] hook implementing RULE-009 (Token Bloat detection); blocks excessively verbose Task delegations; GaaS enforcement point

#### Documentation (docs/)

- `research-caveman-response-compression.md` — Research notes on response compression lineage and caveman protocol origins

#### Standards

- `AGENTS.md` — Agent coding standard following AAIF/Linux Foundation open standard (60k+ projects); covers build commands, code conventions, testing, commit guidelines, architecture decisions

#### maos-mcp-hub — Branch Management Tools (Sprint 8 — VKS-1647)

- `bitbucket_create_branch` — Create branch from commit hash (POST /refs/branches)
- `bitbucket_delete_branch` — Delete branch with default-branch protection (DELETE /refs/branches/{name})
- `bitbucket_set_default_branch` — Change repository default branch (PUT /repositories/{ws}/{repo})
- `bitbucket_get_branch_restrictions` — List branch protection rules (GET /branch-restrictions)
- `bitbucket_set_branch_restriction` — Create branch protection rule (POST /branch-restrictions)
- `bitbucket_delete_branch_restriction` — Remove branch protection rule by ID (DELETE /branch-restrictions/{id})
- 19 unit tests covering all new tools (success, error, edge cases)

### Changed

- `hooks/hooks.json` — Added `PreToolUse[Bash]` hook for `token-budget-gate.sh` (RULE-009)
- `sentinel/config.json` — Updated detection thresholds and rule weights
- `skills/context-prep/SKILL.md` — Refined trigger conditions and protocol rules
- `skills/skill-writer/SKILL.md` — Improved authoring guidelines and frontmatter spec
- `skills/README.md` — Updated skill catalog with response-compression entry
- `CLAUDE.md` — Updated plugin structure diagram; added token-budget-gate and response-compression references
- `README.md` — Updated component counts (Skills 15+, Agents 18+, Hooks 5); updated feature descriptions

## [1.4.0] - 2026-03-08

### Added

#### Rules (rules/)

- `action-now-protocol.md` (C15) — Eisenhower matrix for task prioritization with interdependency analysis
- `ai-native-errors.md` (C06) — MCP-JSON-RPC error protocol with recovery instructions
- `context-before-commit.md` (R01) — Context analysis before git commit (scope determination)

#### Documentation (docs/)

- `git-worktree-protocol.md` — Complete C04 git worktree protocol specification
- `git-workflow-standard.md` — Standard git workflow patterns
- `pr-review-protocol-spec.md` — PR review protocol full specification (C07)
- `mcp-jsonrpc-errors.md` — MCP-JSON-RPC error format reference
- `naming-conventions.md` — File and directory naming conventions
- `session-report-standard.md` — Session report format standard
- `session-audit-standard.md` — Session audit format standard
- `glossary-global-terms.md` — Global glossary of terms
- `ralph-loop-pattern.md` — Ralph Loop pattern documentation
- `error-codes-registry.md` — Error codes registry
- `ai-native-environment.md` — AI-native environment setup
- `auto-catchup-protocol.md` — Auto catch-up protocol for session continuity
- `session-identifiers-research.md` — Research on session identity patterns

#### Specs (docs/specs/)

- `auto-shard-agent-architecture.md` — Auto-shard agent architecture design
- `auto-shard-agent-brd.md` — Auto-shard agent business requirements
- `claude-md-sharding-spec.md` — CLAUDE.md sharding specification
- `sync-skill-interface.md` — Sync skill interface specification
- `sync-to-git-spec.md` — Sync-to-git specification

#### Agents (agents/)

- `code-reviewer.md` — Automated code review agent
- `data-analyst.md` — Data analysis and reporting agent
- `debugger.md` — Debugging specialist agent

#### Skills (skills/)

- `skill-writer/SKILL.md` — Skill creation and authoring tool
- `sync-to-git/SKILL.md` — Git synchronization skill

#### Commands (commands/)

- `auto-shard/` — CLAUDE.md sharding utility (8 files: SKILL.md, 6 operations, 1 script)
  - `operations/analyze.md` — Analyze CLAUDE.md for sharding opportunities
  - `operations/classify.md` — Classify content into shard categories
  - `operations/generate.md` — Generate shard files
  - `operations/recursive.md` — Recursive sharding for deep hierarchies
  - `operations/update-refs.md` — Update cross-references after sharding
  - `operations/validate.md` — Validate shard integrity
  - `scripts/detect-large-file.sh` — Detect files exceeding size thresholds
- `code/analyze/dependencies.md` — Dependency analysis command
- `analyze/research/quick-web-research.md` — Quick web research command

### Technical Details

- 36 new files consolidated from user-scope (`~/.claude/`) generic artifacts
- All files verified: no personal or proprietary data included
- Personal file paths sanitized in session-identifiers-research.md
- New `rules/` directory created at project root for reusable enforcement rules

## [1.3.0] - 2026-01-30

### Added

#### Governance Subsystem

- `plugin-scripts/governance/` - Git worktree enforcement hooks
  - `worktree-gate.sh` - Unified gatekeeper for C04 protocol enforcement
  - `auto-name-session.sh` - Automatic session naming based on project/branch/worktree
  - `lib/common.sh` - Shared constants and utilities
  - `lib/json-rpc.sh` - MCP-JSON-RPC error emission helpers
  - `lib/worktree-utils.sh` - Git worktree detection utilities

#### Enforcement Rules

- **RF01**: Block branch creation outside of git worktree
- **RF02**: Block checkout in main working directory
- **RF03**: Block commits to main/master branches
- **RF04**: MCP-JSON-RPC error format (stderr) for AI agent recovery
- **RF05**: Human-readable error messages for interactive sessions
- **RF06**: Bypass flag (`--force-no-worktree`, `--maos-bypass`)

#### Test Suite

- `tests/governance/` - Comprehensive unit tests for governance subsystem
  - `test-common.sh` - Tests for common.sh library
  - `test-json-rpc.sh` - Tests for JSON-RPC error emission
  - `test-worktree-utils.sh` - Tests for worktree detection
  - `test-worktree-gate.sh` - Integration tests for gate script
  - `run-all.sh` - Test suite runner

### Changed

- `hooks/hooks.json` - Added Bash matcher for worktree-gate.sh
- `hooks/hooks.json` - Added auto-name-session.sh to SessionStart

### Technical Details

- All scripts use `set -euo pipefail` for safety
- Errors emitted in MCP-JSON-RPC format to stderr (C06 compliant)
- Exit codes: 0=allow, 2=block (C06 standard)
- Error codes: -32000 (commit), -32001 (branch), -32002 (checkout)
- Audit logging to `~/.claude/audit/governance_*.jsonl`

### Migration Notes

After installing v1.3.0, you can remove duplicate hooks from user settings:
- `~/.claude/hooks/enforce-worktree.sh`
- `~/.claude/hooks/prevent-main-commit.sh`
- `~/.claude/hooks/auto-name-session.sh`

These are now consolidated in the MAOS plugin governance subsystem.

## [1.2.1] - 2026-01-10

### Fixed

- Version sync: plugin.json now matches CHANGELOG (was 1.2.1 vs 1.2.0)
- Note: No code changes, only version metadata alignment

## [1.2.0] - 2026-01-09

### Added

- Auto-install statusline feature in session-start.sh hook
- Statusline script template (`templates/statusline-command.sh`) with:
  - Model and version display
  - Project and branch info
  - Worktree detection
  - Session state from MAOS registry
  - Cost and context usage metrics
  - Visual semaphores for context consumption

### Fixed

- BUG-001: Arithmetic increment with `set -e` in validate-plugin.sh (Critical)
  - Changed `((VAR++))` to `((VAR++)) || true` to prevent exit on 0-to-1 increment
- BUG-002: grep failure in session-end.sh when session log does not exist (High)
  - Added existence check before grep -c
- BUG-003: Missing JSON validation in statusline-command.sh (High)
  - Added validation at start, graceful exit on invalid input
  - Changed shebang from `#!/bin/bash` to `#!/usr/bin/env bash`
- BUG-004: settings.json overwrite without backup in session-start.sh (High)
  - Added `.bak` file creation before modifying user settings

## [1.1.0] - 2026-01-08

> **Note**: Plugin manifest (`plugin.json`) version should be updated to 1.1.0 to match this release.

### Added

#### MVV Generator System

- `commands/mvv.md` - `/mvv` command for Mission, Vision, Values generation
- `skills/ontological-analysis/SKILL.md` - 8-dimension philosophical analysis (v1.0.0)
- `skills/mvv-synthesis/SKILL.md` - Mission/Vision/Values synthesis (v1.0.0)

#### Documentation & Tooling

- `CLAUDE.md` - AI agent development guidance
- `CHANGELOG.md` - Version tracking (Keep a Changelog format)
- `docs/ANALYSIS_REPORT_2026-01-08.md` - Plugin analysis report
- `.worktrees/` - Multi-agent coordination infrastructure
  - `tasks.md` - Task registry
  - `sessions.json` - Session tracking
  - `protected_files.json` - File protection manifest
  - `session_lock.template.json` - Lock file template

#### README Enhancements

- Added badges (MIT License, Claude Code Plugin, Version, Sentinel)
- MVV Generator documentation

### Changed

- Skills count increased from 8 to 10 (added ontological-analysis, mvv-synthesis)
- Commands count increased from 5 to 6 (added /mvv)

### Fixed

- Standardized YAML frontmatter in audit, agent-select, and context-prep skills
- Consistent skill format across all 10 skills

## [1.0.0] - 2026-01-07

### Added

#### Plugin Structure

- `.claude-plugin/plugin.json` - Plugin manifest for Claude Code integration
- `hooks/hooks.json` - Hook configuration for lifecycle events
- `plugin-scripts/` - 4 lifecycle hook scripts
  - `session-start.sh` - Session initialization
  - `pre-delegate.sh` - Pre-delegation checks
  - `post-delegate.sh` - Post-delegation processing
  - `session-end.sh` - Session cleanup

#### Skills (8 initial)

- `audit/SKILL.md` - Sentinel Protocol auditing (v1.1.0)
- `agent-select/SKILL.md` - Agent selection algorithm (v1.0.0)
- `context-prep/SKILL.md` - Pre-delegation context preparation (v1.0.0)
- `hierarchical-merge/SKILL.md` - Branch merge hierarchy rules (v1.0.0)
- `worktree-policy/SKILL.md` - Worktree enforcement policy (v1.1.0)
- `anti-conflict/SKILL.md` - Conflict prevention protocol (v3.2.0)
- `status-map/SKILL.md` - Status visualization system (v1.0.0)
- `ttl-policy/SKILL.md` - Content freshness management (v1.0.0)

#### Commands (5 initial)

- `/sync` - Framework synchronization to consumer projects
- `/audit` - On-demand session auditing
- `/status` - Status map visualization
- `/worktree` - Git worktree management
- `/delegate` - Task delegation to sub-agents

#### Agents (4 total)

- `orchestrator.md` - Master coordinator for multi-agent sessions
- `sentinel-monitor.md` - Anomaly detection and alerting
- `qa-validator.md` - Quality assurance validation
- `consolidator.md` - Output synthesis and consolidation

#### Sentinel Protocol v1.0.0

- `sentinel/config.json` - Detection thresholds configuration
- `sentinel/detection_rules.md` - 10 detection rules:
  1. Loop Detection (auto-block)
  2. Depth Violation (max 3 levels)
  3. Error Cascade (consecutive errors)
  4. Retry Storm (5+ retries/min)
  5. Task Drift (unrelated output)
  6. Chain Break (unexpected break)
  7. Escalation Abuse (>50% escalated)
  8. Stagnation (>5 min execution)
  9. Agent Mismatch (suboptimal selection)
  10. Token Bloat (excessive usage)
- `sentinel/schema/trace_schema.json` - OpenTelemetry aligned traces
- `sentinel/schema/alert_schema.json` - Alert format specification
- `sentinel/lib/trace_writer.md` - Trace persistence patterns
- `sentinel/lib/alert_handler.md` - Alert routing logic

#### Status Map System v1.0.0

- 9 individual template types + 1 consolidated reference file (10 total):
  - PULSE (1-line, every response)
  - COMPACT (6-line, every 5 responses)
  - SESSION_START (session begin)
  - SESSION_END (session end)
  - DELEGATION_PRE (before Task tool)
  - DELEGATION_POST (after Task tool)
  - ERROR_DEBUG (error diagnosis)
  - PRE_COMMIT (commit validation)
  - FULL_REPORT (complete audit)
  - `statusmap_templates.md` (consolidated reference)
- Automatic template inference engine
- Semaphore indicators (green/yellow/red)

#### Protocols

- `protocols/hierarchical-merge-protocol.md` - HMP v1.0
  - Parent-child branch convergence
  - Child Completion Constraint
  - Exception prefixes (hotfix/, emergency/)

#### Documentation

- `README.md` - Plugin overview and installation guide
- `docs/framework-consumption.md` - Consumer project integration
- `docs/worktrees-guide.md` - Multi-agent worktree coordination
- `LICENSE` - MIT License

### Technical Details

- Hook scripts use `set -euo pipefail` for safety
- JSON output from all hook scripts
- OpenTelemetry GenAI semantic conventions for traces
- W3C Trace Context compliant span IDs

### Deprecated

- `claude-md/` directory - Use README.md instead
- `install/` directory - Use Claude Code plugin system
- `scripts/` directory - Use plugin-scripts/

## [0.9.0] - 2026-01-07

### Added

- Initial framework structure
- Core protocol documentation drafts
- Agent definitions (conceptual)

### Technical

- Repository initialization
- MIT License

---

## Version History Summary

| Version | Date | Highlights |
|---------|------|------------|
| 1.4.0 | 2026-03-08 | Consolidate 36 community artifacts: rules, docs, agents, skills, commands |
| 1.3.0 | 2026-01-30 | Governance subsystem, worktree enforcement hooks |
| 1.2.1 | 2026-01-10 | Version sync fix |
| 1.2.0 | 2026-01-09 | Statusline, bug fixes (BUG-001 to BUG-004) |
| 1.1.0 | 2026-01-08 | MVV Generator, CLAUDE.md, worktree infra |
| 1.0.0 | 2026-01-07 | Full plugin release, Sentinel, Status Map |
| 0.9.0 | 2026-01-07 | Initial framework structure |

---

*Multi-Agent OS - A Claude Code Plugin for Multi-Agent Orchestration*
*Maintained by Emilson Moraes | Powered by Claude Code*
