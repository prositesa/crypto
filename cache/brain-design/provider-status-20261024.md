# AI provider install + connection status on the router (2026-10-24)

The user (2026-10-24, readme-answers): the agreed brains are installed on the router and
connected as the plan assigns; this file is the shared record for every assistant. Evidence was
collected read-only over the standing SSH path (Windows OpenSSH, key in ssh-agent); no credential
file was ever opened — only `stat` and the CLIs' own outputs.

## Verified installed (versions = the brain plan section 4 pins)

| Provider | Binary | Version pinned | Seen | Sign-in file (mode/owner, stat only) |
|---|---|---|---|---|
| Claude (claude_cli) | `~/.local/share/claude/versions/2.1.292` | 2.1.292 | `2.1.292 (Claude Code)` | `~/.claude/.credentials.json` 600 trader |
| Gemini (agy_cli) | `~/.local/bin/agy` | 1.3.5 | `1.3.5` | `~/.gemini/antigravity-cli/antigravity-oauth-token` 600 trader |
| ChatGPT (codex_cli) | `~/.local/opt/codex-0.162.1/codex` | 0.162.1 | `codex-cli 0.162.1` | `~/.codex/auth.json` 600 trader |
| Grok (grok_cli) | `~/.local/lib/node_modules/@xai-official/grok/bin/grok-native` | 1.0.52 | `grok 1.0.52 (0920c8169e27)` | `~/.grok/auth.json` 600 trader |
| Copilot (copilot_cli) | `~/.local/opt/copilot-1.0.95/copilot` | 1.0.95 | `GitHub Copilot CLI 1.0.95.` | `~/.copilot/config.json` 600 trader |
| Kimi (kimi_cli) | `~/.kimi-code/bin/kimi` | 2.1.1 | `2.1.1` | `~/.kimi-code/credentials/kimi-code-env-*.json` 600 trader |
| Local (ollama) | `~/.local/opt/ollama-0.40.3` | 0.40.3 | installed; models on `/data/ollama/models`; server not running (starts via `~/.config/ai-tools/start-ollama.sh` after container restarts) | none (no account) |

## Verified CONNECTED (a real headless answer from each, 2026-10-24)

Update, same day: the user re-logged-in **Kimi** to his dedicated account (`kimi login` →
"Logged in to managed:kimi-code"); re-verified with a fresh fixed-number canary
(`~/ai-probe/runs/kimi-fixed/`): the answer echoed the requested integer exactly, exit 0, no
tool calls. Kimi row below stands as PASS, now on the dedicated account.

One minimal canary call per provider (the runbook's exact probe argv, from `~/ai-probe/empty`,
no tools); raw outputs stay on the router in `~/ai-probe/runs/20261024T143722Z-canary/` and
`~/ai-probe/captures/codex/`; redacted views in this folder (`captures/canary-20261024-out.txt`,
`captures/codex/runB2-out.txt`, `runC-out.txt`).

| Provider | Verdict | Evidence |
|---|---|---|
| ChatGPT (codex) | PASS | O2 case2 (runB2): exit 0, schema-valid answer `{"ok":true,"n":5840}`, lockdown clean, 7.8 s. Also case3 (runC): `--output-schema` enforced (unsatisfiable prompt got a schema-VALID `n=0` — core's grounding/validation owns that catch, see README finding list). |
| Claude | PASS | canary: init `tools:[]`, `mcp_servers:[]`, `apiKeySource:"none"`, model claude-opus-5-5, answer correct, exit 0. (The canary script's first TOOLUSE line was a false positive on the `server_tool_use` JSON key; the actual verdict is PASS.) |
| Gemini (agy) | PASS | canary: envelope `status SUCCESS`, `response` holds the correct answer, exit 0. |
| Grok | PASS | canary: answer correct, exit 0. |
| Copilot | PASS | canary: `assistant.message` with the correct answer, `toolRequests:[]`, auto model mai-code-1.1-flash (Free never FINAL, per plan), exit 0. |
| Kimi | PASS | canary: stream-json assistant answer correct, exit 0. |

Caveat (O2 finding 8, 2026-10-24): a provider's status command can report signed-in while the
token is dead (codex did). The canary evidence above is the connection proof; status files alone
are not.

## Not installed by design

- Mistral (vibe) and DeepSeek (dsh): conditional providers, UNAVAILABLE until the user's explicit
  opt-in (brain plan B15; he has not opted in).
- Qwen: needs an API key, which the user refuses — stays unavailable.

## Account switching (the user's one-dedicated-account decision, 2026-10-24)

Each provider is signed in with the user's ONE dedicated account per vendor. The switch commands
are the ai-tools runbook sign-in steps (`.cache/ai-tools/plan.txt`, SIGN-IN section); all start
with `ssh -t trader@172.31.0.2` then `cd ~/ai-probe/empty`:

- Claude: `claude auth logout` then `claude auth login` (never `setup-token`, never `--console`).
- ChatGPT: `cp ~/.codex/auth.json ~/.codex/auth.json.bak && chmod 600 ~/.codex/auth.json.bak`
  first (issue #46430), then `codex login --device-auth` (device code login must be on in ChatGPT
  Settings > Security).
- Gemini (agy): `/logout` inside interactive `agy`, then run `agy` once in the empty dir and sign
  in with the personal Google account (never "Business").
- Grok: `grok login --device-auth` (never plain `grok login` over SSH), then `/privacy` Opt out.
- Copilot: `copilot login --device-code`, answer `y` to plaintext storage; revoke the old grant at
  GitHub Settings > Applications > Authorized OAuth Apps.
- Kimi: `kimi login` (device code, global region; never "Kimi Platform API key").

Brain plan C13 applies after connection: account switches are journaled, at most one per 24 h per
provider except BLOCKED.
