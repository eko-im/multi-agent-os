# Candidates (not loaded, not distributed)

Files here are reviewed drafts. They are **outside every loaded path**: the root `package.json`
`pi` manifest loads `./skills`, the package `files` list ships `skills/**` and not `docs/**`, and the
Claude plugin and skills.sh discover `skills/*/SKILL.md`. A file in `docs/candidates/` is therefore
not installed by `pi install ...@main`, by the plugin, or by `npx skills`, and the model cannot
trigger it. The candidate keeps the name `CANDIDATE.md` on purpose, so no loader or validator reads it
as a skill.

## Promotion rule
A candidate moves to `skills/<name>/SKILL.md` (a `git mv`, in its own PR) only when **all** hold:

1. a PASS by a model distinct from the executor, recorded on the **final bytes** being promoted;
2. the technical review by the reviewing agent and the installation by the root agent, with the
   checks green (never `--admin` or a bypass);
3. the cost declared: the monetary cap is **zero** until the FinOps agent sets one in `tetos.md`.

Merging a PR that adds or edits a file here does not install, publish or activate anything.

## Current candidates
- `panoptes-5.2.0/CANDIDATE.md`: the `panoptes` multi-harness coordination contract (5.2.0). Not
  installed. No PASS recorded on its final bytes yet.
