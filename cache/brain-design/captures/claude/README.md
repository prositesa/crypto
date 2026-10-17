# claude_cli captures (O2, PLAN.md 3.5 and 5.2)

Provider: Claude via Claude Code `2.1.292` on the router container trader-vps (Debian 13 arm64, kernel 5.6.3), user trader, signed in with claude.ai (subscription type max). Captured 2026-10-15 about 19:00 UTC from the main loop over SSH, with `capture-kit/claude/make_case.sh <case>` (case header + `claude_lib.sh`): env -i allow-list, cwd `~/ai-probe/empty` (empty before and after), outer `timeout -k 5`, redaction on the router (e-mail, jwt, keys, account ids, URL query values, long tokens) plus a local pass for uuids and session ids. Model calls used: 2 (s01, s02).

| Scenario | File | Provenance | Exit | Wall | What it shows |
|---|---|---|---|---|---|
| version | c05-version.txt | CAPTURED | 0 | 0.26 s | `2.1.292 (Claude Code)` |
| status, signed in | c01-status-in.txt | CAPTURED | 0 | 0.55 s | JSON: loggedIn true, authMethod "claude.ai", apiProvider firstParty, subscriptionType |
| status, signed out (empty CLAUDE_CONFIG_DIR) | c01b-status-out.txt | CAPTURED | 1 | 0.56 s | JSON: loggedIn false, authMethod "none" |
| S01 schema-valid answer, full production flag set | s01-schema-valid.txt | CAPTURED | 0 | 3.15 s | stream-json: system init (tools ["StructuredOutput"], mcp_servers [], permissionMode dontAsk, apiKeySource none, model claude-sonnet-5-5), result subtype success, is_error false, num_turns 2, structured_output {"side":"HOLD","confidence":0.5} |
| S02 schema the prompt cannot satisfy (integer with minimum 10 and maximum 5) | s02-schema-fail.txt | CAPTURED | 1 | 5.24 s | result subtype error_max_turns, is_error true, num_turns 3 (with --max-turns 2) |
| S10/S11 sign-in needed (toy call with an empty CLAUDE_CONFIG_DIR) | s10-signed-out.txt | CAPTURED | 1 | 1.48 s | stream-json with a synthetic assistant message (model "<synthetic>"), zero usage and cost; the result line has subtype "success" BUT is_error true and result "Not logged in · Please run /login": the parser must key on is_error and the anchored text, never on subtype alone |
| invalid flag | c04-invalid-flag.txt | CAPTURED | 1 | 0.57 s | stderr `error: unknown option '--no-such-flag-o2'` |
| S12 version mismatch | none | SYNTHETIC allowed | | | not captured |
| login transcript | none | recorded first login only (the user's own session) | | | not re-run: it would need his browser |

Findings for B5:
- The full production flag set of PLAN 5.2 is ACCEPTED by 2.1.292, including `--system-prompt-file` and `--max-turns`, which `claude --help` does not list (hidden flags). `--tools ""` leaves exactly the StructuredOutput tool.
- A schema-valid answer needs 2 turns (the StructuredOutput tool call), so `--max-turns` must be at least 2; an unsatisfiable schema ends as error_max_turns, exit 1.
- Peak RSS was not measurable with this kit (no /usr/bin/time in the image, sampling found no child): UNMEASURED.
