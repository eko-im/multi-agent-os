# Topic: local skills

> Facts checked on **0.98.1** (2026-12-31). `docs/…`, `README.md`, `PRIVACY.md` and `SECURITY.md` are files of `openbot-hub/openbot` at the installed tag; `guides/…` is `https://openbot.run/guides/….md`. Confirm before you answer.

**Look first:** `openbot.list_local_skills`, `openbot.read_local_skill`; the built-in `openbot-skill-creator` skill has the current format and size limits.
**Docs:** `README.md` (Local skills), `docs/architecture/skills-and-plugins.md`, `guides/openbot-marketplace`.

## Facts
- `create_skill` saves a workspace folder with a `SKILL.md` in a library that all agents of the computer share, and installs it for the agent that made it (`README.md`).
- `revise_skill` needs the version that was read. It updates the copy of the agent that revises, when that agent has the skill, **not** the copies of other agents. Those use the Update chip or `install_local_skill` with an exact revision (`README.md`).
- Earlier revisions are kept (`README.md`).
- Registration does not run scripts (`README.md`).
- To use a skill in a message: `$`, or "Use a skill" in the + menu; on a computer, `@` plus part of its name also lists up to 3 (`CHANGELOG.md`, 0.98.0; `docs/architecture/skills-and-plugins.md`).
- A local skill is not on the Marketplace. Publishing is a separate submission.

## Traps
- Do not edit the installed copy: changed files are protected and block the update.
- The library's description limit can be shorter than the Agent Skills standard. Check `openbot-skill-creator` before you port a skill.
