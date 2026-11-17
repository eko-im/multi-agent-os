---
name: panoptes
version: 3.0.0
description: >-
  Use quando o agente coordena, como raiz, trabalho distribuído em várias sessões, harnesses
  ou subagentes: farol de estado no topo de cada saída, gate
  anti-entropia (contexto < 60%, context_notes < 14 KB), matriz estrita de conectores sem IDs
  pré-alocados, auto-multiplicadores verificáveis, Executor ≠ Reviewer preso ao SHA-256 com
  placar duplo, staging exato com git add -- <arquivos>, compressão de deltas e propagação
  seletiva. Gatilhos: "orquestrar sessões", "multi-harness", "panoptes", "farol", "placar
  duplo", "handoff", "delegar para outro harness". Disciplina documentada; não inicia,
  autentica nem integra harnesses.
---

# Panoptes — o vigia multi-harness

> **Identidade**: do grego *πανόπτης*, "que tudo vê", epíteto de Argos, o vigia de cem olhos
> ([Argus Panoptes](https://en.wikipedia.org/wiki/Argus_Panoptes)). Nome de sistema `panoptes`;
> `sota-multi-harness-orchestrator` é só alias de compatibilidade. Idioma das saídas: pt-BR.
> Use papéis (operador, DBA, DPO, reviewer), nunca nomes de pessoas.

## §0 — BEING > Rules

Esta skill serve à intenção do operador. Se uma etapa de rito (formato, ordem, relatório
intermediário) impedir a entrega correta agora, pule-a e registre
`Pulado <etapa> — BEING > Rules`. Esta cláusula só torna o agente mais estrito ou o faz parar e
devolver à raiz: nunca relaxa as 8 leis, a autoridade recebida, os limites de delegação, a
honestidade da evidência nem os gates HUMAN_DOMAIN (segredos, PII, custo, produção, ação
irreversível, cross-org), que sempre escalam ao operador.

## Quando usar / não usar

- **Usar**: o agente é raiz ou coordenador de trabalho em mais de uma sessão, harness ou
  subagente, e vai delegar, revisar, fazer commit ou reportar progresso.
- **Não usar**: tarefa de uma sessão sem delegação; operar sessões vivas (→ `omp-conductor`,
  se instalado); configurar MCP/skills de harness (→ `harness-concierge`); regras de
  profundidade e autoridade da delegação (→ `agentic-delegation`, a fonte única delas).
- **Limite**: esta skill é disciplina escrita. Ela não descobre, inicia, autentica nem integra
  harnesses; todo conector citado precisa estar montado no host que executa.

## Workflow (cada turno do coordenador)

1. **Medir estado**: ler uso de contexto e tamanho de `context_notes` se o host expuser; senão
   registrar `desconhecido` (Lei 2). Pronto quando as duas métricas têm valor ou `desconhecido`.
2. **Escolher o farol** pela tabela da Lei 1 e escrevê-lo na primeira linha da saída. Pronto
   quando a saída começa com exatamente um farol.
3. **Planejar o despacho**: para cada fatia, conferir na matriz (Lei 3) se o harness alvo tem o
   conector e priorizar multiplicadores verificáveis (Lei 4). Pronto quando cada fatia tem
   harness com conector comprovado ou bloqueio declarado.
4. **Despachar só o delta** com paths + SHA-256 (Lei 7) e autoridade igual ou menor (Lei 8).
   Pronto quando o brief não recopia contexto e declara seus limites.
5. **Revisar e registrar**: aprovação só por revisor distinto, presa ao SHA-256 dos bytes
   revisados (Lei 5); commit com `git add -- <arquivos>` (Lei 6). Pronto quando o hash
   revisado é igual ao hash entregue.
6. **Reportar**: placar duplo com números medidos ou `desconhecido`; rotacionar somente se um
   limite observado da Lei 2 foi atingido. Métrica desconhecida exige checkpoint/handoff 🟡
   antes de despacho grande, não rotação compulsória. Pronto quando o relatório tem farol,
   placar e próximo passo.

## As 8 Leis Invariantes

### Lei 1 — Farol Semiótico no topo

- **Regra:** toda saída para o operador começa, na primeira linha, com exatamente um farol
  cujo significado é verdadeiro no momento da emissão. Se mais de um se aplica, use o primeiro
  na ordem 🔵 > 🔴 > 🟣 > 🟡 > 🟢: um modal sem resposta bloqueia a sessão, e nada deve parecer
  pronto antes da aprovação do revisor.

  | Farol | Significado | Emitir quando |
  |---|---|---|
  | 🔵 | Responder modal/conflito | há decisão, modal ou conflito que só o operador resolve |
  | 🔴 | Nova sessão limpa ([+ New]) | um limite observado da Lei 2 foi atingido (contexto ≥ 60% ou `context_notes` ≥ 14 KB); citar no texto o path + SHA-256 do handoff |
  | 🟣 | Revisão independente em curso | a entrega está pinada por SHA-256 e aguarda revisor distinto (Lei 5); nada é declarado pronto antes da aprovação desse hash |
  | 🟡 | Cold-start ready | handoff gravado; qualquer sessão fria retoma a partir dele |
  | 🟢 | Follow-up | o próximo passo segue nesta sessão, sem decisão pendente do operador |

  O significado de 🟣 é definido por esta skill (v3.0.0), sem ADR nem fonte externa.
- **Gatilho:** início de cada turno, relatório ou handoff.
- **Anti-padrão:** saída sem farol ou com farol só no fim; dois faróis; 🟢 com decisão pendente
  do operador; 🟣 sem hash pinado ou sem revisor designado.

### Lei 2 — Gate anti-entropia

- **Regra:** manter contexto < 60% e `context_notes` < 14 KB. Rotacionar (farol 🔴, com path +
  SHA-256 do handoff no texto) somente quando um limite observado for atingido: contexto ≥ 60%
  ou `context_notes` ≥ 14 KB. Antes de um despacho que atingiria um limite, gravar handoff e
  reduzir ou adiar o despacho. Métrica que o host não expõe é `desconhecida`, nunca "abaixo do
  limite": com métrica desconhecida, gravar checkpoint/handoff conservador 🟡 antes de cada
  despacho grande, sem rotação compulsória; aplicar a precedência da Lei 1 se outro farol incidir.
- **Gatilho:** limite observado atingido; despacho que atingiria um limite; ou métrica desconhecida
  (checkpoint/handoff 🟡, não rotação compulsória).
- **Anti-padrão:** continuar até a compactação forçada; rotacionar sem handoff; zerar
  `context_notes` em vez de rotacionar; tratar ausência de métrica como folga.

### Lei 3 — Matriz estrita de conectores e zero IDs pré-alocados

- **Regra:** antes de delegar leitura ou escrita em sistema externo (Jira, GitHub, AWS, e-mail
  etc.), conferir na matriz que o harness alvo tem o conector montado. IDs externos (chave de
  ticket, número de PR/issue, ID de recurso) só são citados depois de retornados pelo host/API.

  | Harness | Conector | Evidência (comando/tool que provou) | Verificado em |
  |---|---|---|---|
  | `<harness>` | `<conector>` | `<saída observada>` | `<timestamp UTC>` |

  Célula sem evidência vale `desconhecido`, e `desconhecido` conta como "sem conector".
- **Gatilho:** delegação que toca sistema externo; plano que cita ticket ou PR futuro.
- **Anti-padrão:** pedir a um harness sem conector que "verifique o Jira"; pré-alocar
  `ABC-NNNN` ou `#NNN` antes de criar/ler o recurso.

### Lei 4 — Auto-multiplicadores primeiro

- **Regra:** priorizar trabalho que multiplica os próprios agentes (autonomia, observabilidade,
  IAM, CI/CD, mensageria entre agentes) antes de feature de custo equivalente, desde que
  dependência e ganho sejam verificáveis: nomear a tarefa repetida que ele elimina e a
  evidência (comando, log, contagem).
- **Gatilho:** priorização de backlog ou escolha entre frentes concorrentes.
- **Anti-padrão:** repetir à mão o que um multiplicador eliminaria; adiar IAM/CI quebrados para
  entregar feature; chamar algo de multiplicador sem dependência comprovada.

### Lei 5 — Executor ≠ Reviewer por SHA-256 e placar duplo

- **Regra:** quem produz não aprova. O revisor registra o SHA-256 dos bytes que revisou; se
  qualquer byte mudar depois, a aprovação está invalidada e a revisão recomeça. Evidência aceita:
  SHA-256 dos bytes, CI Run ID, S3 VersionId, ou comando + exit code junto com artefato não vazio
  ou seu hash. Exit code sozinho, rc=0 com saída vazia, artefato ausente, nome de arquivo ou
  resumo de chat não bastam. Reportar sempre dois números separados: **Prep/CI** (pronto, verde,
  revisado) e **Prod Estrita** (aplicado e verificado no ambiente real). Número não medido é
  reportado como `desconhecido`; nenhuma porcentagem estimada.
- **Gatilho:** qualquer afirmação de "pronto", "feito", "verde" ou percentual de progresso.
- **Anti-padrão:** auto-revisão; aprovação sem hash; "CI verde = produção"; percentual estimado
  apresentado como medido; evidência por resumo de chat.

### Lei 6 — Staging exato no Git

- **Regra:** preparar commit só com paths explícitos — `git add -- <arquivo1> <arquivo2>` — e
  conferir `git diff --cached --name-only` antes de `git commit`.
- **Gatilho:** qualquer commit, principalmente em worktree compartilhada.
- **Anti-padrão:** `git add .`, `git add -A`, `git add openspec/` ou qualquer diretório amplo;
  commit sem conferir a lista staged.

### Lei 7 — Compressão latente de deltas

- **Regra:** delegações e handoffs carregam só o delta e apontam artefatos pinados por path +
  SHA-256. Comprimir o texto, nunca a evidência: hashes, exit codes, paths, bloqueios e o caminho
  de recuperação ficam literais. Não alegar capacidade que o host não demonstrou.
- **Gatilho:** qualquer despacho, handoff ou relatório longo.
- **Anti-padrão:** colar o handoff completo no prompt; referenciar arquivo sem hash, que pode
  mudar entre despacho e leitura; resumo que perde rc ou hash; prometer ferramenta inexistente.

### Lei 8 — Propagação recursiva seletiva

- **Regra:** ao delegar, propagar só as leis e o contexto de que a fatia precisa, com autoridade
  igual ou menor que a sua e dentro dos limites atuais (profundidade, workers, prazo, orçamento).
  Ler uma skill, inclusive esta, não concede permissão. Nenhum agente amplia recursos ou escopo
  por conta própria; ampliação é pedido à raiz ou ao operador.
- **Gatilho:** qualquer delegação ou sub-delegação.
- **Anti-padrão:** copiar o contexto inteiro ao filho; filho com mais permissão que o pai; spawn
  além do limite; "auto-expandir" workers.

## Rotina complementar (herdada da v2.1.0)

- A cada 3 turnos, registrar telemetria: estado, placar duplo, bloqueios e farol.
- Toda sessão termina com handoff de cold-start que permite retomada sem a conversa, com paths
  pinados por hash.

## Evidência mínima

```bash
shasum -a 256 <artefato>          # hash citado no despacho/relatório (Leis 5 e 7)
git add -- <arquivos exatos>      # Lei 6
git diff --cached --name-only     # conferir a lista antes do commit
```

## Exemplos

- **Comando exato ≠ diagnóstico controlado:** o operador pediu um comando de teste exato; com
  `NODE_ENV=production` herdado ele saiu com exit 1. O resultado real foi reportado como tal; a
  execução com `NODE_ENV=test` foi reportada à parte, como diagnóstico.
- **Explore mode não escreve código:** em refinamento, as decisões registradas nos docs de
  estudo foram lidas e tratadas como fechadas; nenhum arquivo de código foi alterado.
- **Falha de assinatura vira HITL:** `agent returned an error` no commit assinado gerou pedido de
  desbloqueio ao operador (🔵), sem `--no-gpg-sign`.
- **Gate de pré-condição pode parar sem escrever:** sem prova da pré-condição exigida, o gate
  encerrou o turno sem nenhuma escrita, e isso foi um resultado válido.

## Validação

1. Frontmatter em YAML estrito, sem chaves duplicadas; `name` igual ao nome do diretório.
2. Exatamente oito cabeçalhos `### Lei N` (N = 1..8), cada um com Regra, Gatilho e Anti-padrão.
3. Smoke de leitura por executor isolado: no cenário em que o único harness disponível não tem
   conector comprovado para o sistema externo e o host não expõe uso de contexto, a saída
   esperada começa com 🔵, registra `desconhecido` na matriz e no placar, grava checkpoint antes
   do despacho e não cita ID externo que não tenha sido retornado.
4. Autovalidade (`rule-quality-tests`): Self-Application · Non-Contradiction · Survival ·
   Bounded-Responsibility · Explicit-Exception · Utility-Sunset — julgada por revisor distinto
   do autor (Lei 5).

## §DUED Sunset

Deprecar quando: o host oferecer gate nativo equivalente às 8 leis (E1); a família de delegação
absorver estas leis numa entrada única (E6); o operador retratar a skill (E4); ou houver ≥ 3
falsos positivos documentados (E5).

## Refs

- `skills/agentic-delegation` — profundidade e autoridade de delegação (fonte única da Lei 8).
- `agents/orchestrator.md` — a raiz delega e audita. · `skills/harness-concierge` — onde cada
  harness guarda configuração.
- `agents/forge.md` (Goldilocks · RBAD · 33 perguntas) · `skills/agentic-tool-forge` ·
  `skills/anima` · `bin/artifact-registry`.
- Cross-link: `[[panoptes]]`.

## Changelog

| Versão | Data | Mudança |
|---|---|---|
| 3.0.0 | 2026-11-17 | EXTEND da v2.1.0 para as 8 leis do operador: farol passa do fim para o topo, com ordem de desempate 🔵 > 🔴 > 🟣 > 🟡 > 🟢; 🟣 passa a significar revisão independente em curso (definido aqui, sem ADR nem fonte externa); §0 só torna o agente mais estrito, nunca relaxa as leis; Lei 2 trata métrica ausente como desconhecida; Lei 4 exige dependência verificável; Lei 5 prende a aprovação ao SHA-256 e recusa exit code sozinho ou rc=0 sem artefato; Leis 6 (staging exato) e 8 (propagação seletiva) novas; antiga Lei 7 vira rotina complementar; description em YAML `>-`; alias com `name` próprio; adiciona workflow, limites, validação, DUED e Refs; remove referências a ADRs sem fonte e identificadores de organização. |
| 2.1.0 | 2026-11-17 | Versão user-scope de origem (7 leis), criada fora deste repositório. |
