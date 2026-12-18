# Credits and prior art

Survey of 24 tools that write in one person's voice (skills, open-source projects and
commercial products), scored on six axes: per-relationship profiles, multi-channel reads,
a disclosure-policy engine, draft-first gates, SSOT vs user-config separation and
harness-agnostic packaging. No single tool combined all six; none had a disclosure engine.
This skill copies no text or code from any of them. Ideas below are re-implemented.

## MIT-licensed sources (ideas adapted, attribution required)

| Idea | Source |
|---|---|
| User data root separate from the skill; precedence instruction > corrections > platform > shared > defaults; edits ledger (stated correction = rule, 3× = rule, 1× = note, held-out test before promotion); measured profile section, ≤280-char exemplars, `Not me` list, provenance | [mblode/agent-skills `ghostwriter`](https://github.com/mblode/agent-skills/blob/HEAD/skills/ghostwriter/SKILL.md) |
| Prompt-injection guard (samples are data); anti-AI-tells final pass | [blader/humanizer](https://github.com/blader/humanizer/blob/HEAD/skills/humanizer/SKILL.md) |
| Consent phase; "no raw corpus, only derived rules and approved examples"; refuse deceptive use | [eranshir/personal-voice-capture](https://github.com/eranshir/personal-voice-capture/blob/HEAD/skills/personal-voice-capture/SKILL.md) |
| Outbox state machine `draft → approved → sent` | [glebis/claude-skills `tg-responder`](https://github.com/glebis/claude-skills/blob/HEAD/tg-responder/SKILL.md) |
| Per-recipient sampling, including the language used with each recipient | [github/awesome-copilot `email-drafter`](https://github.com/github/awesome-copilot/blob/HEAD/skills/email-drafter/SKILL.md) |
| Minimum-sample gate (≥3 samples or ≥500 words) and sample-authenticity check | [BrianRWagner/ai-marketing-skills `voice-extractor`](https://github.com/BrianRWagner/ai-marketing-skills/blob/HEAD/voice-extractor/SKILL.md) |
| "Look at what you sent to the same person, never invent a house style" | [charlie947/life-automation-skills `inbox-executive-assistant`](https://github.com/charlie947/life-automation-skills/blob/HEAD/skills/inbox-executive-assistant/SKILL.md) |
| Read the latest thread with the sending tool before drafting; reply in the thread's language | [christofferbergj `write-like-me`](https://github.com/christofferbergj/agent-skills/blob/HEAD/skills/communication/write-like-me/SKILL.md), [LaGrowthMachine `reply-draft-assistant`](https://github.com/LaGrowthMachine/gtm-system/blob/HEAD/skills/reply-draft-assistant/SKILL.md) |

## Ideas only (copyleft, no license, or closed source; nothing copied)

| Idea | Source | Why ideas only |
|---|---|---|
| Relationship personas chosen before drafting | [jxnl/dots `email-like-me`](https://github.com/jxnl/dots/blob/HEAD/agents/skills/email-like-me/SKILL.md) | no license |
| Style-feature taxonomy; per-domain privacy levels | [xming521/WeClone](https://github.com/xming521/WeClone) | AGPL |
| Draft-first mail assistant | [elie222/inbox-zero](https://github.com/elie222/inbox-zero) | AGPL |
| Sensitive topics excluded by default; Copilot vs Autopilot modes | Personal.ai | closed (public product pages) |
| Learn from sent vs rejected drafts | Superhuman | closed (public product pages) |
