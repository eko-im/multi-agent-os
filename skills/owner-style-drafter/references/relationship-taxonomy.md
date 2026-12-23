# Relationship taxonomy

Each contact in `$CFG/contacts.yaml` has exactly one **category** and zero or more **overlays**.
The owner assigns them; the agent may propose one, never assign it silently.

## Categories

| Category | Who | Default ceiling | Notes |
|---|---|---|---|
| `family` | relatives | draft (autonomous opt-in) | warm, often informal |
| `friends` | personal friends | draft (autonomous opt-in) | |
| `partner-spouse` | partner or spouse | **draft** | autonomous only with disclosure on; recommended to stay draft |
| `groups` | any multi-person chat or thread | **draft, always** | never autonomous |
| `professional` | colleagues, internal team | draft (opt-in) | EU: disclosure required by law in autonomous |
| `clients-pf` | individual clients (consumers) | draft (opt-in) | commitment notice added; consumer-law caution |
| `clients-pj` | business clients | draft (opt-in) | |
| `suppliers` | vendors the owner buys from | draft (opt-in) | |
| `providers` | service providers (bank, ISP, doctor's office admin) | draft (opt-in) | topics often sensitive: tag overlays |
| `business-partners` | partners in a business | draft (opt-in) | |
| `community` | clubs, open-source, neighbors one-to-one | draft (opt-in) | |
| `unknown-first-contact` | a first message, or a sender not yet in `contacts.yaml` (add an entry with a new opaque id before drafting) | **draft, always** | never autonomous |

## Sensitive overlays

`health`, `legal`, `finance`, `minors`, `grief-crisis`, `politics`. An overlay on the contact
or a topic detected in the thread makes the reply **never autonomous** and keeps that content
out of style learning. Pass detected topics to `disclosure_policy.py --topics`.

## Commitment topics

`price`, `discount`, `payment`, `contract`, `signature`, `acceptance`, `deadline`, `cancel`,
`commitment`. They cap the reply at `assisted_send` (the owner approves each one).

## Inheritance

`contact → category → global → defaults`. The category profile is the fallback for every
contact below the contact threshold (≥3 messages or ≥500 words).
