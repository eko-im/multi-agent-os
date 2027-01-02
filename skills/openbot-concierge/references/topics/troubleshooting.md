# Topic: troubleshooting

> Facts checked on **0.99.0** (2027-01-01). `docs/…`, `README.md`, `PRIVACY.md` and `SECURITY.md` are files of `openbot-hub/openbot` at the installed tag; `guides/…` is `https://openbot.run/guides/….md`. Confirm before you answer.

**Look first:** the exact error text, the installed version of the app **and** of the server, and the provider.
**Docs:** `docs/TROUBLESHOOTING.md`, `guides/fix-agent-errors`, `docs/messaging.md` (Troubleshooting), `CHANGELOG.md`, `SUPPORT.md`.

## Order
1. Search the error text in `docs/TROUBLESHOOTING.md` and `guides/fix-agent-errors`.
2. Search `CHANGELOG.md` **at the latest release tag**, in the versions after the installed one: the fix may be one update away. "On a joined server, the server must also be on the new version" is common.
3. Search the open issues of `openbot-hub/openbot`. An issue is a report, not a proven cause.
4. No match: say NOT VERIFIED and offer a bug report.

## Facts
- Logs are in the `logs` folder of the application data: `~/.config/OpenBot/logs` on Linux, `~/Library/Application Support/OpenBot/logs` on macOS, `%APPDATA%\OpenBot\logs` on Windows. A server also has `openbot logs`. The app's own log is in Settings → Support → Support log (`docs/TROUBLESHOOTING.md`).
- A chat is missing: quit and start OpenBot again first. Do not reset, and do not move the data folder (`docs/TROUBLESHOOTING.md`).
- "A newer version saved your data": install the latest version. The data is intact (`docs/TROUBLESHOOTING.md`).
- `Response still truncated after two output token limit continuations`: choose a lower effort or another model, or a larger Max output for a custom endpoint (`guides/fix-agent-errors`).

- After two minutes of provider silence the chat offers Retry and Stop under "No answer yet"; there is no Retry if the agent might have acted already (`CHANGELOG.md`, 0.97.0).
- Exception: while a Grok chat shows "Compacting context", the notice comes after five minutes, with Stop; Retry shows too when the agent did no work yet (`CHANGELOG.md`, 0.98.0).

## Traps
- Never suggest `--no-sandbox`. The project says that it is not a supported workaround.
- A bug report is a public issue. Leave out tokens, chat text, private paths and unreviewed logs. A crash dump can hold secrets.
- A vulnerability goes through `SECURITY.md`, never a public issue.
