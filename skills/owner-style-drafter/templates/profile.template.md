<!-- owner-style-drafter profile. Copy to $CFG/profiles/{global.md|categories/<cat>.md|contacts/<id>.md}.
     Never commit a filled copy. Only redacted owner text; no third-party text, no sensitive content. -->
# Profile: {level} / {scope}

- level: {global|category|contact}
- scope: {category-name or contact-id}
- updated: {iso_date}
- confidence: {low|medium|high}

## Measured per source (one block per channel; delete the block when the source expires)

### source: {channel} · learned_at: {iso_date}

| Field | Value |
|---|---|
| length_words (median / p90) | {n} / {n} |
| openings / signoffs / emoji / punctuation / language / formality | {values} |
| contacts (HMAC, category/global only; erase deletes a block without this row) | {hmac, ...} |

## Pooled (what the drafter reads; `stale: relearn` when a source block was deleted)

Category and global profiles list the contact HMACs each pooled field counted, so
`kill --erase` can mark it `stale: relearn`.

| Field | Value | contacts (HMAC, category/global only) |
|---|---|---|
| length_words (median / p90) | {n} / {n} | {hmac, ...} |
| openings (top 3, share) | {"oi" 40%, none 35%, ...} | {hmac, ...} |
| signoffs (top 3, share) | {"abs" 30%, none 60%, ...} | {hmac, ...} |
| emoji_rate / position / set | {0.4} / {end} / {😊 🙏} | {hmac, ...} |
| punctuation | {exclamation 0.2/msg; ellipsis rare; lowercase starts} | {hmac, ...} |
| language | {pt-BR 90%, en 10%} | {hmac, ...} |
| formality (1-5) and cue | {2: "você", contractions} | {hmac, ...} |
| phrases (≤10, redacted) | {"bora", "fechado", ...} | {hmac, ...} |

## Exemplars (≤5, ≤280 chars each, redacted, owner-approved)

1. {exemplar} (source: {channel}; contact: {hmac}, category/global only)

## Rules (promoted from the edits ledger)

- {rule} (ledger: {line-ids})

## Not me

- {word, phrase or habit the owner rejected}

## Provenance

| source | learned_at | messages | words | range | held-out threads | redact.py | contacts (HMAC, category/global only) |
|---|---|---|---|---|---|---|---|
| {channel} | {iso_date} | {n} | {n} | {from}..{to} | {n} | {version} | {hmac, ...} |
