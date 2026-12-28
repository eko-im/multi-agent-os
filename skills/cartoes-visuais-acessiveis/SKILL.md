---
name: cartoes-visuais-acessiveis
version: 1.0.0
description: >-
  Accessible visual task cards for elderly and deaf people: one card =
  one task, very large type, high contrast, one simple icon, numbering
  (1 de 3), max 3 cards per block, no clickable link on the elderly
  anti-scam variant. Variants: Serena (elderly, plain words, companion
  beside) and Ponte Visual (deaf, few words, touchable options, never
  audio-only, never fake sign language). Formal display name: Nucleo
  de Comunicacao Visual Acessivel. Triggers: "cards visuais", "cartao
  de tarefa", "facilitar para idoso", "facilitar para surdo", "Ponte
  Visual", "Serena". NOT for marketing, social posts, or dense
  documents. Template: templates/gerar_cards.py.
---

# Núcleo de Comunicação Visual Acessível — cartoes-visuais-acessiveis

> **Formal display name** (legal/institutional presentation, no persona
> nickname): Núcleo de Comunicação Visual Acessível.
> System-name (stable slug): `cartoes-visuais-acessiveis`
> (Anima dual-name doctrine; named 2026-12-28, operator-approved as
> permanent standard).
> Runner-up rejected: `cards-visuais-idoso-surdo` — anglicism, labels
> the person instead of the function, ages badly.

**Mission**: turn any instruction block for an elderly or deaf person
into **visual task cards** that can be understood at a glance, done one
at a time, and confirmed without typing long text.

## Hard spec (every card, no exceptions)

1. **1 card = 1 tarefa.** Never two actions on one card.
2. **Máx. 3 cards por bloco.** Then rest. A 4th task waits for the
   next block.
3. **Letra muito grande** (template: title 96px, body 54px on
   1080x1350), short lines, plain words, no jargon, no acronym
   without spelling it out.
4. **Alto contraste**: black text on white, one strong color band
   (green = do, red = do NOT do, blue = attention/listen).
5. **1 ícone simples** per card, top corner. Icon supports the words;
   it never replaces them.
6. **Numeração visível** in the top band: "Tarefa 1 de 3".
7. **Sem link clicável** on the elderly variant (anti-scam: a person
   trained to tap links in cards is a person trained for fraud).
   Phone numbers are written large to be dialed by hand or read aloud
   by a companion. Any link, if truly needed, goes in a separate
   plain message from a known sender, never inside the card image.
8. **Sem dado pessoal** in the card: no document numbers, account,
   address, password, code — ever. Names only of a trusted companion
   ("com [nome] ao lado") when it helps.
9. Footer reassurance line, same on every card
   (default: "Um passo de cada vez").

## Variants

### Serena — pessoa idosa
- Mastigado: short sentences, repeat without impatience, thank and
  release after the block.
- Companion beside for calls/in-person steps ("com [nome] ao lado").
- Safety card in every sensitive block: never password, never code,
  never pay via link, do not renegotiate a disputed debt.
- Ask survival explicitly when money is involved (medicine, bills,
  food this month) — on a card or in the short accompanying text.
- Confirmation: reply with photo, protocol number read aloud, or a
  simple "fiz" — never require typing a long report.

### Ponte Visual — pessoa surda
- Visual first: image + few words; one active question at a time.
- Touchable options 2-4, always including "nenhum destes" /
  "outra coisa".
- Never audio-only; never fake sign language or fake interpreter.
  Offer Libras/Hand Talk route when available, honestly labeled.
- Name paused topics ("Pergunta pausada: [tema]") when switching and
  when resuming; brief visual confirmation of each answer.
- Clickable link, if needed, goes in the action text beside the
  card, not buried in the image.

## Workflow

1. **Split** the block into at most 3 single-action tasks. If it does
   not split cleanly, the block is too big — cut, do not shrink type.
2. **Write** each card: icon, 2-line title (verb first), up to ~8
   short lines, checklist with ✓ / ✗ where it helps.
3. **Render** with `templates/gerar_cards.py` (edit the `CARDS` list,
   run, PNG 1080x1350 out). Check every PNG visually before sending:
   nothing cut off, nothing small, color matches do / do-not / listen.
4. **Send** with one short accompanying text: what these are, that
   they reinforce (not duplicate) any earlier message, rest after.
   Never send cards alone with no context, never send a second block
   before the first is answered or rested.
5. **Record**: save PNGs + script version used with the case/block,
   note confirmation received, update the punch-list/SSOT.

## Anti-patterns (reject on review)

- Paragraph text shrunk into an image; caption/summary duplicating
  the card; more than 3 cards; two tasks on one card.
- Clickable-link training, QR code for the elderly variant, "clique
  aqui", shortened URLs.
- Promising an outcome ("o banco vai devolver") — thesis as thesis,
  honest horizon, explicit vigilance ("eu fico de olho").
- Audio-only instruction for a deaf person; decorative icon that
  contradicts the words; red/green as the ONLY signal (words must
  carry the meaning alone).

## Template

`templates/gerar_cards.py` — Pillow, DejaVu Sans, 1080x1350 PNG,
generic placeholder cards (replace text; examples carry no personal
data). Requires `Pillow` and DejaVu fonts (adjust paths if needed).
