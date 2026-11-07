# OpenMausBot: what it is and what our brain work can take from it (Claude 85437152, 2026-11-07)

Source read: github.com/milind-soni/OpenMausBot at 5e3b992220cb04b02590ab338f5ebd6e8fef81c0 (2026-11-07),
read only (shallow clone in the session scratchpad, nothing installed or run). Licence: Apache-2.0 for
everything EXCEPT `enterprise/` (source-available, production needs a key): never copy from `enterprise/`;
anything taken from the rest keeps the Apache NOTICE/attribution. Every fact below is THIRD-PARTY grade:
it tells us what to capture, it never replaces our own O2 captures on our pinned versions (no-guessing rule).

## 1. What it is
TypeScript/Electron desktop app plus a Node harness server on 127.0.0.1 (7,201 files; server 2,647).
Each "bot" is a real AI CLI the user already signed in to, driven over its structured protocol:
- Claude Code: `--input-format stream-json --output-format stream-json --verbose`, kept warm, `--resume`.
- Codex: `codex app-server` (JSON-RPC 2.0, NDJSON on stdio), not `exec --json`.
- Over ACP (Agent Client Protocol, JSON-RPC on stdio): `kimi acp`, `copilot --acp --stdio`,
  `grok ... agent stdio`, Google Antigravity's ACP server, plus gemini/qwen/cline/cursor/opencode/etc.
- One canonical event bus (`server/harness/bus.ts`), per-thread NDJSON log scrubbed of secrets.
- A job runtime (`docs/runtime-contract.md`, `server/runtime/`): one record per hand-off in SQLite,
  append-only events, lifecycle queued/running/waiting/needs_input/terminal, invariants I1-I10.
- Permission broker + approval cards, routines (cron), webhooks, rooms, an MCP server, a CLI,
  a "bot box" (bubblewrap) sandbox on their cloud, Sentinel (offline log detectors).

## 2. How it differs from us (why we do not adopt it)
| Topic | OpenMausBot | Ours (brain plan 5.2, attestd, safe box) |
|---|---|---|
| Purpose | general agent with tools, shell, browser | stateless forecaster: no tools at all, schema-only answer |
| Call shape | long-lived warm sessions | one-shot `-p` call, fresh empty cwd, killed after |
| Tools | allowed, consent via broker cards | any tool event = LOCKDOWN kill + DISABLED |
| Failure rule | decision model FAILS OPEN | fail closed; unknown = CLI_ERROR, never a guessed QUOTA |
| Error reading | broad regexes over free text | structured fields first, anchored captured table, exit code |
| Isolation | one OS user, bubblewrap per process, seccomp x86-64 only | per-provider UID via IMAGE helper, setpriv no-new-privs, prlimit, env allow-list, RouterOS containers |
| Keys | `~/.openmausbot/config.json` (write-only API) | vault/KeyManager + safe box; subscription sign-ins only |
| Known open hole | documented: a bot shell can post into a Full-access thread | n/a |
| Stack | TypeScript, Electron, desktop | Python 3.14, Linux arm64 router, headless |
Conclusion: do not install, run or port it. Use it as a reference library for CLI behaviour and a few
design patterns.

## 3. Concrete reference value, by our task (owner: Phase 6 brain = Codex; B13/B14 rows)
1. B13/B14 providers (Codex, Grok, Copilot, Kimi): our `brain_cli.py` has parsers for claude, agy,
   codex `exec --json` (stream "not captured end to end yet") and one grok envelope; kimi and copilot
   have catalog rows only. OpenMausBot has working drivers for all six CLIs we installed on trader-vps
   (`server/drivers/{claude,codex}.ts`, `server/drivers/acp/{kimi,copilot,grok}.ts`, `antigravity*.ts`).
   Use them to list the cases to CAPTURE (event names, error frames, sign-in files), not as fixtures.
   Facts they record (to verify on our pins): Kimi and Grok have no status command; kimi-code 2.4.1
   keeps sign-ins under `credentials/kimi-code*.json` and a refused sign-in as a file with empty tokens;
   Copilot env tokens beat the stored login (our forbidden-env list already covers GH_TOKEN etc.).
2. Possible design choice for B13/B14 (evaluate, do not assume): ACP gives ONE protocol for kimi,
   copilot, grok and antigravity, and every tool use arrives as `session/request_permission` that the
   client can refuse, i.e. deny-by-protocol before the tool runs, in addition to our kill-on-event.
   Open questions to measure: does each CLI's ACP mode run read-only tools without asking, and can it
   take a JSON schema? Until measured, the plan's `-p` invocations stay.
3. Claude quota texts (B5/B13): their table for Claude Code 2.1.295 includes "You've hit your Opus
   limit", "...your team's shared budget", "You're out of usage credits", "You're out of extra usage",
   and a structured `api_error: "usage_limit_reached"` (2.1.295, newer than our pin 2.1.292). Our
   `CLAUDE_ERROR_TEXTS` (brain_specs.py) maps to QUOTA only "You've hit your session limit" (DOC),
   "You've hit your weekly limit" (UNVERIFIED; their 2.1.295 table corroborates the wording, still not
   CAPTURED) and "Credit balance is too low" (DOC); the Opus/extra-usage/out-of-credits texts fall to
   CLI_ERROR (fail closed, but no quota back-off). Action: capture them on 2.1.292 before adding any
   row. Also their note: `rate_limit_info.status` is allowed / allowed_warning / rejected,
   and a rejected window with extra usage in use still runs the turn; check our classifier on that case.
4. Claude flag floors (`CLAUDE_FLAG_FLOORS` in their claude.ts): `--strict-mcp-config` 1.0.60,
   `--setting-sources` 1.0.122, `--tools` and `--restricted` 2.1.257: our 2.1.292 pin is above all
   of them; useful when the pin moves.
5. Brain egress (plan Q8/B12 "per-vendor allow-lists after the hosts are measured"): their egress gate
   (`server/bot-box/egress-gate.ts`) resolves names itself and connects only to public addresses, so
   neither DNS nor a redirect reaches the LAN, router, link-local or metadata. Good reference for B12.
6. Discussion rounds (B9) and supervisor restarts: their loop guards end a node after 2 continuations
   with no successful step or the same error 3 times; their restart policy never reruns a turn that
   already acted outward; three clocks only (queue bound, stall window, per-turn activity on the
   monotonic clock). Compare with our B9 round caps when B9 is built.
7. Prompt provenance: every message to a model opens with a harness-written `[From who · what ·
   authority]` line, outside content is labelled as not the person's authority, and model text that
   imitates that marker is escaped. Our prompts already say other answers are data, not instructions
   (`trader/agent/brain/prompts.py`); B9 should also check that one brain's text cannot imitate our
   section markers when it is shown to another brain.
8. Portal (Phase 17): approval/question cards with a named default, per-account usage percent + reset
   time chips, Sentinel-style offline detectors (cost spike, queue wait, retry loop, tool error,
   unasked stop).
9. Ops detail worth copying as a rule: a wrapper reports a child killed by signal N as exit 128+N;
   stderr kept only as the last few lines with secret-shaped text masked and PEM blocks never kept
   (ours keeps no raw output at all, which is stricter).

## 4. Not for us
Computer use, cloud VMs, Composio connectors (Gmail/Slack), voice/phones/meetings, browser agents,
Electron UI, warm-session keep-alive (conflicts with fresh-cwd one-shot calls), fail-open routing.
