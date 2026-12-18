# Profile schema

One Markdown file per profile, written from `templates/profile.template.md`. Three levels:

| Level | Path (under `$CFG/profiles/`) | Applies when |
|---|---|---|
| global | `global.md` | always, as the base |
| category | `categories/<category>.md` | the contact belongs to the category |
| contact | `contacts/<contact-id>.md` | ≥3 owner messages **or** ≥500 owner words to that contact |

Lower levels override only the fields they set; empty fields inherit. `<contact-id>` is a local
opaque id from `contacts.yaml` (for example `c-0007`), never a phone number, e-mail or name.

## Sections

1. **Header**: `level`, `scope` (category or contact id), `updated`, `confidence`
   (`low` < 3 messages, `medium` 3-19, `high` ≥ 20).
2. **Measured** (numbers, from redacted owner messages only):
   - `length_words`: median and p90.
   - `openings`: top 3 openers with share (for example `"oi" 40%`, `none 35%`).
   - `signoffs`: top 3 sign-offs with share, including `none`.
   - `emoji_rate`: emoji per message; `emoji_position`: start | inline | end; `emoji_set`: top 5.
   - `punctuation`: exclamation rate, ellipsis rate, question style, capitalization
     (sentence | lowercase | mixed), line breaks per message.
   - `language`: main language and share (for example `pt-BR 90%, en 10%`).
   - `formality`: 1 (very casual) to 5 (formal), with the cue that decided it
     (pronoun `você`/`tu`/`o senhor`, contractions, slang).
   - `phrases`: up to 10 recurring owner phrases, redacted.
3. **Exemplars**: ≤5, each ≤280 characters, redacted, owner-approved. Never someone else's text.
4. **Rules**: promoted rules from the edits ledger, each with its ledger line ids.
5. **Not me**: words, phrases and habits the owner rejected (from rejected drafts and edits).
6. **Provenance**: one row per source channel with `learned_at` (ISO date of the `learn` run),
   message count, word count, date range, held-out thread count and the `redact.py` version
   used. Each exemplar and measured field records the source it came from. In category and
   global profiles each exemplar also records the HMAC of the contact it came from, and each
   pooled field lists the contact HMACs it counted, so `kill --erase` can remove a contact's
   contribution at every level. No message ids that reveal a person.

## Gmail retention

Gmail-derived data is kept at most `retention.gmail_days` days (default 30, a precaution
under Google's Limited Use policy). In `draft`, the agent skips every exemplar and measured
field whose Gmail source row has a `learned_at` older than that, falls back to the next
profile level, and asks the owner to run `learn --channel gmail` again.

`learn` (step 2) and `status` delete the expired Gmail **per-source feature block** and its
exemplars, then mark every pooled field that depended on it `stale: relearn`. They never
recompute pooled medians from stored counts (a median cannot be un-pooled); the next `learn`
re-measures from data. That deletion and marking is the only write `status` makes.

## Per-source feature blocks

Each profile keeps one **Measured** block per source channel (with `learned_at`), plus a
**Pooled** block the drafter reads. A pooled field lists the sources it came from; when one
of them expires it becomes `stale: relearn` and the drafter falls back to the next level
for that field. In category and global profiles each Measured block and its provenance row
also list the contact HMACs that contributed. `kill --erase` deletes every Measured block
that lists the erased contact, and deletes any Measured block with no contact list at all,
because its contributors cannot be checked. It deletes the Provenance row of every deleted
block too, and removes the contact's HMAC from every pooled field's contact list; the pooled
fields built from a deleted block become `stale: relearn`.

## Invariants

- No third-party text, no raw history, no sensitive content (health, sex life, religion,
  politics, biometrics) in any section.
- Every number is measured from the sample; if a field cannot be measured, write `nm`.
- A profile below the contact threshold is not written; the category applies instead.
