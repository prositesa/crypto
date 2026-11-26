# Provider research: AI subscriptions, agent harnesses and the local model

> **Historical platform research:** Windows-specific findings and commands below describe the original 2026-10-08/09 investigation. They are not current runtime or deployment instructions, and their probe results are not Linux evidence. All product runtime belongs on Linux in the CCR2116 router containers; the laptop is a development, test, sync and browser client. [Rules precedence](../spec/RULES-PRECEDENCE.md) and [current architecture](../ARCHITECTURE.md) govern current platform work. This annotation makes no new claim about provider capabilities or completed deployment.


Status: research input for the architecture documents (not a design). Date of research: 2026-10-08. Project root C:/Users/NSDAA/CRYPTO. Author role: research analyst, AI providers and agent harnesses.

Inputs read first: docs/spec/ai-native-spec.md (section numbers below are spec keys), docs/spec/user-decisions.md (UD-01..UD-07).

## 0. Method, evidence tags, limits of this research

| Tag | Meaning |
|---|---|
| VERIFIED | The statement comes from an official first-party page that was fetched in this session. The URL and the page date (as shown on the page, or "no date shown") are cited. |
| REQUIRES_VERIFICATION | Not read from a first-party page, read only through a search-result summary, taken from a third-party source (marked [3P]), contradicted by another source, or inferred. Must be confirmed by a probe (section 8) or by the user before it is relied on. |

Limits that the reader must know:

1. Pages were read with a fetch tool that returns an extraction made by a small model from the page text, not the raw HTML. Flag names, config keys, error strings and URLs are reproduced as returned. Where the tool truncated a page, only the read part is claimed. Anything load-bearing for permission (terms, eligibility) is therefore ALSO listed as a probe so a human re-reads the primary clause.
2. Not read (HTTP 403 to the fetch tool): OpenAI Terms of Use (openai.com/policies/*-terms-of-use) and OpenAI Help Center article 11369540. Statements about them come from search-result summaries and are REQUIRES_VERIFICATION.
3. OpenAI documentation URLs under developers.openai.com/codex/* answered with HTTP 308 redirects to learn.chatgpt.com/docs/*. The redirect targets were fetched (an OpenAI-operated domain) and are cited under their final URLs.
4. No provider CLI was installed, run or signed in during this research (none is installed on the machine, see user-decisions "Machine facts"). Nothing here is the result of executing a provider tool. Behaviour claims about combinations of flags are therefore unverified until the probes run.
5. No profit claims, no performance numbers. Every number that is a threshold is a configuration key marked "proposed default - to be calibrated by evidence". Numbers quoted from providers (limits, sizes, versions) are theirs, dated, and can change without notice.
6. The assistant that wrote this file does not sign in to, test, or operate any provider (UD-07). Sign-in is performed by the user in the provider's own flow. The designed software never reads, copies or relays provider credentials (spec 3, 33).

ID scheme used in this file: CL- (Claude facts), CX- (Codex facts), GM- (Google facts), OL- (Ollama facts), PRV- (cross-provider design requirements for the architecture documents), PRB- (verification probes), RSK- (risks), OQ- (open questions).

## 1. Summary

| Provider | Workflow evaluated | Permission to automate, per first-party text | Verdict |
|---|---|---|---|
| Claude (subscription) | `claude -p` on the user's PC, stdio MCP server per episode | Anthropic states that `claude -p` and Agent SDK usage draw from plan limits (CL-01); an end user may sign in to the unmodified binary with their own subscription (CL-03); advertised limits assume "ordinary, individual usage" (CL-03); unattended 24/7 use is not addressed | ENABLE_WITH_CAVEATS |
| Codex (ChatGPT plan) | `codex exec` on the user's PC, stdio MCP server per episode | OpenAI documents ChatGPT-managed auth for `codex exec` as an advanced path for trusted private runners, API key as the default; consumer-plan eligibility and terms not stated on those pages (CX-01..CX-04); Terms of Use not read | ENABLE_WITH_CAVEATS |
| Gemini CLI / Antigravity CLI `agy` (Google account) | `agy -p` | Gemini CLI stopped serving consumer accounts on 2026-06-18 (GM-01, GM-02). Antigravity FAQ: headless `agy -p` is for direct scripting, but wrapping `agy` inside other applications is not supported under consumer plans (GM-05) | DISABLE_UNTIL_VERIFIED |
| Ollama (local) | HTTP API on 127.0.0.1 plus an in-house MCP bridge | No provider permission gate (local software, MIT licence); no first-party MCP client documented | ENABLE_WITH_CAVEATS |

Three findings that change the architecture:

1. Subscription CLIs are one-shot, process-per-episode agents. Each AI wake-up is a fresh child process with a locked-down tool set, a per-episode MCP shim, and a scrubbed environment (PRV-01..PRV-06). Memory lives in the project database (spec 11), not in provider sessions.
2. "Only the trading tools are callable" cannot be assumed from a single flag. Each CLI has several overlapping mechanisms (tool removal, permission modes, allow lists, MCP filters), their combination is undocumented, and Windows differs from Linux/macOS for some of them. The harness must assert the actual tool list at runtime and fail closed (PRV-04, PRB-03, PRB-08).
3. The policies move. Within the last four months: Anthropic announced and then paused changes to Agent SDK usage (CL-01); Google retired consumer Gemini CLI access (GM-01); OpenAI retires GPT-5.5 from Codex on 2026-10-14 (CX-14). All three vendors steer automation toward API keys (CL-02, CX-01, GM-05). The system must tolerate losing any provider at any time and keep exchange-side protection independent of the AI (spec 18, 41), see RSK-01.

## 2. Cross-provider comparison (items a to f)

Cell notation: [V] VERIFIED, [R] REQUIRES_VERIFICATION. Details and URLs are in sections 3 to 6.

| Item | Claude Code CLI | Codex CLI | Antigravity CLI agy / Gemini CLI | Ollama |
|---|---|---|---|---|
| a. Unattended use of consumer sign-in | Plan limits apply to `claude -p` [V]; "ordinary, individual usage" assumption [V]; unattended 24/7 not addressed [V] | Documented as advanced, trusted private runner, API key preferred [V]; consumer eligibility not stated [V]; ToU unread [R] | Gemini CLI: consumer sign-in retired 2026-06-18 [V]. agy: scripting yes, wrapping in applications no under consumer plans [V] | n/a, local |
| b. Headless | `claude -p`, `--output-format json/stream-json`, `--json-schema`, `--max-turns`, exit code 0 / non-zero, 143 on SIGTERM [V] | `codex exec`, `--json`, `--output-schema`, `-o`; exit codes not documented [V]; no max-turns flag seen [R] | `agy -p`, `--output-format json/stream-json`, `--json-schema`, `--print-timeout`; exit 0 / non-zero [V]; hang without TTY reported [R][3P] | HTTP `/api/chat`; no CLI session |
| c. Local stdio MCP, tool lock | Yes; `--mcp-config`, `--strict-mcp-config`, `--tools ""`, `--allowedTools`, `--disallowedTools`, `dontAsk` [V]; combination unverified [R] | Yes; `[mcp_servers.x]` with `enabled_tools`, `required`, `approval_mode`; shell/web switches [V]; apply_patch switch not documented [V] | Yes; `mcp_config.json`, `mcp(server/tool)` rules; built-in tool disable not documented; Windows uses older permission engine [V] | No first-party MCP client documented [V]; bridge needed |
| d. Windows + sign-in | Native installer, WinGet; browser OAuth with paste-code fallback; credentials file in profile [V] | Native Windows supported; `codex login`, `--device-auth`; `auth.json` or OS store [V] | `irm .../install.ps1`; Google OAuth in browser; keyring [V]; Windows sandbox preview [V] | `OllamaSetup.exe`, no admin; tray app + API on localhost [V] |
| e. Limits, models | 5-hour + weekly, shared with claude.ai; Opus/Sonnet/Haiku 5.5 and Fable [V] | 5-hour (Plus/Business) + weekly; Pro "no five-hour limit"; GPT-6 family [V] | Pro: 5-hour refresh to weekly ceiling; Gemini 3.x [V]; CLI/app sharing unstated [V] | No quota; 8 GiB VRAM bound |
| f. Ollama-specific | n/a | n/a | n/a | See section 6 |

## 3. Claude Code CLI (`claude -p`) with a Claude subscription

### 3.1 Is unattended use of the subscription sign-in permitted? (item a)

| ID | Fact (paraphrased) | Source and page date | Tag |
|---|---|---|---|
| CL-01 | Usage of the Agent SDK, `claude -p` and "third-party apps" draws from the plan's subscription limits. A 2026-06-15 note says previously announced changes to Agent SDK usage were paused. A 2026-10-07 note says Max and Team plans now include monthly API credits. The page does not say whether an API key is required, and does not address unattended, scheduled or automated use, or list permitted and prohibited automation. | https://support.claude.com/en/articles/15036540 ("Use the Claude Agent SDK with your Claude plan"; dated notes 2026-06-15 and 2026-10-07) | VERIFIED |
| CL-02 | Monthly API credits (Max 5x, Max 20x, Team) can be used for `claude -p` only when it runs with an API key from the linked Console organisation. `claude -p` signed in with the Claude plan draws from plan limits instead. Credits cannot be used for interactive Claude Code or for extra usage. (This resolves a search-snippet claim that conflicted with CL-01.) | https://support.claude.com/en/articles/17154008 (no date shown) | VERIFIED |
| CL-03 | OAuth authentication is intended for purchasers of subscription plans and "ordinary use" of Claude Code and other native Anthropic apps. Advertised Pro and Max limits assume ordinary, individual usage of Claude Code and the Agent SDK. Developers building products or services, including with the Agent SDK, should use API keys. Not permitted: third-party developers offering Claude.ai login in their own applications or routing requests through Free, Pro or Max credentials on behalf of their users; collecting, storing or intermediating Claude.ai credentials or session tokens. Not restricted: an end user signing in to the unmodified Claude Code binary with their own subscription. The binary must not be modified. Enforcement may happen without notice. | https://code.claude.com/docs/en/legal-and-compliance (no date shown) | VERIFIED |
| CL-04 | Consumer Terms: accessing the services through bots, scripts or other non-human means is prohibited except through an Anthropic API key or "where we otherwise explicitly permit it" (Section 3, item 7); sharing login or credentials with others is prohibited (Section 2). Effective date reported by the extract: 2025-10-08. | https://www.anthropic.com/legal/consumer-terms | VERIFIED (extract) |
| CL-05 | The scripted-use direction is toward API keys: the headless guide says `--bare` is the recommended mode for scripted and SDK calls and "will become the default for `-p` in a future release"; bare mode never reads OAuth credentials or the keychain (needs `ANTHROPIC_API_KEY` or `apiKeyHelper`). If that default changes, plain `claude -p` on a subscription login may stop working unless an opt-out exists. | https://code.claude.com/docs/en/headless ; https://code.claude.com/docs/en/authentication | VERIFIED (fact); the consequence is REQUIRES_VERIFICATION |

Assessment for this project (inference, REQUIRES_VERIFICATION until PRB-11):

- The planned use is a personal, single-user program on the user's own PC that spawns the unmodified `claude` binary under the user's own login. That matches the explicit "end user signs in to the unmodified binary" language (CL-03) and the explicit statement that `claude -p` draws plan limits (CL-01). It does not match the prohibited patterns: no Claude.ai login is offered to anyone, no credential is collected or relayed, nothing is resold.
- Not covered by any text read: 24/7, event-driven, autonomous operation; whether this is "ordinary, individual usage". The consequence of a wrong reading is account-level enforcement without notice (CL-03), which would also remove the user's normal Claude access.
- Hard rules that follow: the software never reads `.credentials.json`, never handles the OAuth token, never offers its own sign-in screen, is never distributed with a credential, and never modifies or repackages the binary (PRV-02). If the project is ever shared with other people, each user signs in to their own binary and the software still handles no credential.
- The sanctioned alternative for automation is a Console API key (pay-per-token). It stays an optional adapter, OFF by default (UD-02).

### 3.2 Headless invocation (item b)

All flags below are VERIFIED from https://code.claude.com/docs/en/cli-reference and https://code.claude.com/docs/en/headless (no page date shown). Minimum Claude Code version implied by the flag set planned in 3.7: v2.1.259 (`--permission-prompts`).

| Need | Flag or setting | Notes |
|---|---|---|
| Non-interactive run | `-p` / `--print`; prompt as argument or stdin (stdin capped at 10 MB) | Stdin that cannot be read: warning, continues with the argument prompt |
| Structured output | `--output-format text\|json\|stream-json`; `--json-schema <schema>` puts the validated object in `structured_output`; `--input-format text\|stream-json` | `stream-json` needs `--verbose`; `--include-partial-messages` optional. An invalid schema exits with an error |
| Turn bound | `--max-turns N` (print mode only) | "Exits with an error when the limit is reached"; result subtype `error_max_turns` |
| Spend bound | `--max-budget-usd` (print mode only) | Client-side estimate in dollars; meaningful for API-key runs; on a subscription it is an estimate, not a bill. Optional safety cap only |
| Permission baseline | `--permission-mode default\|acceptEdits\|plan\|auto\|dontAsk\|bypassPermissions` | A `-p` run with no flag starts in `default`, or in `auto` for sessions that do not fetch feature flags (v2.1.285+). Always pass the mode explicitly |
| No prompts | `--permission-prompts none` (v2.1.259+) | Anything that would prompt is denied, the model is told nobody can approve; denials listed in `permission_denials` |
| Tool set | `--tools ""` (no built-ins), `--allowedTools`, `--disallowedTools` | See 3.3 |
| MCP | `--mcp-config <file-or-json>`, `--strict-mcp-config` | See 3.3 |
| Isolation | `--bare` (NOT usable on a subscription, CL-05), `--restricted` (v2.1.248+), `--setting-sources user,project,local`, `--settings <file-or-json>`, `--disable-slash-commands`, `--no-session-persistence` | See 3.3 |
| Prompt control | `--system-prompt-file`, `--append-system-prompt-file` | Replacing the prompt drops default tool guidance and safety text, which suits a non-coding agent with no built-in tools |
| Model | `--model <alias\|id>` (aliases sonnet, opus, haiku, fable), `--fallback-model a,b`, `--effort low\|medium\|high\|xhigh\|max` | Effort levels depend on model |
| Exit codes | 0 on success, non-zero when the run fails; SIGTERM gives 143 and leaves the turn unfinished with no result; SIGINT or SDK `interrupt()` ends the turn | A failure inside the run, such as missing authentication, is printed as the result on stdout, so exit code alone is not a reliable signal |
| Timeouts | No wall-clock flag for `-p` found. `MCP_TIMEOUT` (startup, default 30 s), `MCP_TOOL_TIMEOUT` (per tool call), per-server `timeout` in ms (values under 1000 ignored) | The harness owns the wall-clock limit (PRV-06). On native Windows, POSIX signal semantics are not documented: REQUIRES_VERIFICATION (PRB-06) |
| Retries | `CLAUDE_CODE_MAX_RETRIES` default 10 with exponential backoff for transient 429 and 529; `CLAUDE_CODE_RETRY_WATCHDOG=1` retries 429 and 529 indefinitely | Do NOT set the watchdog: an episode must fail fast so the governor decides (PRV-07). Lower MAX_RETRIES |
| Background work | A `-p` run may wait for background work up to 10 minutes (`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`) | With all built-ins removed there is nothing to background; still bound by the harness timeout |

### 3.3 MCP client, tool allow-listing, lockdown (item c)

| ID | Fact | Source | Tag |
|---|---|---|---|
| CL-06 | Local stdio MCP servers are supported. A server entry carries `type` ("stdio"), `command`, `args`, `env`. `--mcp-config` takes files or strings. Stdio servers receive `CLAUDE_PROJECT_DIR`; they are not reconnected automatically if they die. | https://code.claude.com/docs/en/mcp | VERIFIED. The exact top-level wrapper of an `--mcp-config` file (`mcpServers`) was not shown in the read part: REQUIRES_VERIFICATION |
| CL-07 | With `--mcp-config` and `-p`, Claude Code waits for pending servers before the first turn, up to `MCP_TIMEOUT` (v2.1.221+). `system/init` reports `mcp_servers[]` (name, status) and `mcp_server_errors[]` for entries skipped by validation (v2.1.219+). A server that failed validation does not stop the run. | https://code.claude.com/docs/en/headless | VERIFIED |
| CL-08 | Tool names are `mcp__<server>__<tool>`. Rule evaluation order is deny, then ask, then allow; first match wins; deny rules apply in every mode including `bypassPermissions`. Deny accepts globs in the tool-name position (`mcp__*` removes every MCP tool). Allow accepts globs only after a literal `mcp__<server>__` prefix (`mcp__trading__*`); an unanchored allow glob is skipped with a warning. Settings-file `mcp__` rules with parentheses are skipped. | https://code.claude.com/docs/en/permissions | VERIFIED |
| CL-09 | `--tools ""` disables all built-in tools; it "doesn't affect MCP tools" and does not remove `EndConversation` while MCP tools remain. `--disallowedTools "*"` removes every tool. A bare tool name in `--disallowedTools` removes the tool from the model's context. | https://code.claude.com/docs/en/cli-reference | VERIFIED |
| CL-10 | `dontAsk` denies every call that would otherwise prompt, but still runs actions that need no approval in Manual mode (file reads in working directories, the read-only command set) and anything covered by `--allowedTools`. MCP tools marked `requiresUserInteraction` are denied even when allowed. | https://code.claude.com/docs/en/headless ; https://code.claude.com/docs/en/permission-modes | VERIFIED |
| CL-11 | `--restricted` (v2.1.248+) removes built-ins that run commands or code and WebFetch unless named in `--tools`, confines file tools to working directories, loads only managed settings and `--settings`, refuses `bypassPermissions`. It is described for "an evaluation harness" that must not read the machine's user and project settings. Whether it works with a subscription OAuth login is not stated. | https://code.claude.com/docs/en/cli-reference | VERIFIED (fact); subscription compatibility REQUIRES_VERIFICATION |
| CL-12 | A `-p` run shows no trust dialog and connects `.mcp.json` servers and runs project hooks and `env` from the working directory without asking. Mitigations named by Anthropic: `--strict-mcp-config` (project servers skipped, v2.1.246+), `--setting-sources`, `--settings '{"disableAllHooks": true}'`, `--bare`. | https://code.claude.com/docs/en/permissions ; https://code.claude.com/docs/en/mcp | VERIFIED |
| CL-13 | MCP output limits: warning above 10,000 tokens, default maximum 25,000 tokens (`MAX_MCP_OUTPUT_TOKENS`), text over 50,000 characters is saved to a file and replaced by a file reference. Calls running over two minutes move to a background task. Tool-call wall-clock default is about 28 hours when `MCP_TOOL_TIMEOUT` is unset. | https://code.claude.com/docs/en/mcp | VERIFIED |
| CL-14 | MCP tool definitions are deferred by default; the built-in `ToolSearch` finds and calls them. `ENABLE_TOOL_SEARCH=false` selects the no-tool-search path (tools load upfront, `WaitForMcpServers` is used). How `--tools ""` interacts with `ToolSearch` was not in the read part. If `--tools ""` removes `ToolSearch`, MCP tools might become uncallable. | https://code.claude.com/docs/en/mcp (read part only) | VERIFIED (mechanism); interaction REQUIRES_VERIFICATION (PRB-03) |
| CL-15 | The `system/init` event lists the session's tools, MCP servers and plugins. The harness can therefore assert the callable tool set before any model turn is trusted. | https://code.claude.com/docs/en/headless | VERIFIED (that `tools` is reported); exact field shape REQUIRES_VERIFICATION |

Lockdown design (PRV-04): remove built-ins (`--tools ""` or `--restricted`), load only our server (`--strict-mcp-config --mcp-config`), pre-approve only our tools (`--allowedTools "mcp__trading__*"` with exact names preferred), deny the rest (`--permission-mode dontAsk --permission-prompts none`), run from an empty working directory with a dedicated config directory (3.4), then read `system/init` and abort the episode if any tool outside the expected list is present. Native Windows has no Claude Code sandbox (setup page table), so tool removal, not an OS sandbox, is the boundary.

### 3.4 Windows installation, sign-in, credentials, expiry (item d)

| ID | Fact | Source | Tag |
|---|---|---|---|
| CL-16 | Install: PowerShell `irm https://claude.ai/install.ps1 \| iex`, CMD `curl -fsSL https://claude.ai/install.cmd -o install.cmd && install.cmd && del install.cmd`, or `winget install Anthropic.ClaudeCode`. No administrator needed. System requirements: Windows 10 1809+ (or Windows Server 2019+), 4 GB RAM, internet access. Git for Windows optional (gives Git Bash for the Bash tool; otherwise the PowerShell tool is used). Native installs auto-update in the background; WinGet installs do not. `DISABLE_AUTOUPDATER=1` in settings `env` stops the background check; `DISABLE_UPDATES` blocks all update paths. Verify with `claude --version` and `claude doctor`. | https://code.claude.com/docs/en/setup | VERIFIED |
| CL-17 | Sign-in: run `claude`; a browser opens for OAuth. If the browser cannot reach the local callback, a login code is shown to paste into the terminal. `claude auth login` / `claude auth logout` / `claude auth status` exist; `status` prints JSON with `authMethod` (`none`, `claude.ai`, `oauth_token`, `api_key`, `api_key_helper`, `third_party`) and exits 0 when logged in, 1 when not. No device-code flow is documented. | https://code.claude.com/docs/en/authentication ; https://code.claude.com/docs/en/cli-reference | VERIFIED |
| CL-18 | Credentials on Windows: `%USERPROFILE%\.claude\.credentials.json`, inheriting the user-profile ACL (a file, not an encrypted store). `CLAUDE_CONFIG_DIR` moves the whole configuration directory, including the login, so a second directory holds a separate sign-in. | https://code.claude.com/docs/en/authentication | VERIFIED |
| CL-19 | Expiry: a warning "Your login expires in 3 days" appears at startup when a `/login` credential is near expiry; when the stored login expires and cannot be refreshed, every request fails with "Login expired · Please run /login"; unattended sessions "stop making progress" and cannot recover until the user signs in again. The login lifetime is not stated. `/status` shows a `Login` row ("Expired - log in again"). | https://code.claude.com/docs/en/authentication | VERIFIED (behaviour); lifetime REQUIRES_VERIFICATION (PRB-07) |
| CL-20 | `claude setup-token` creates a one-year OAuth token for CI and scripts, printed once and not saved; used through `CLAUDE_CODE_OAUTH_TOKEN`; requires a Pro, Max, Team or Enterprise plan; it can only make model requests; locally configured MCP servers still work. `--bare` ignores it. | https://code.claude.com/docs/en/authentication | VERIFIED. Whether using it fits the "ordinary individual use" assumption is REQUIRES_VERIFICATION. Not the default (it makes the harness hold a credential) |

Recommended handling (inputs to SEC and DEPLOYMENT documents): a dedicated `CLAUDE_CONFIG_DIR` under the application data directory, signed in once by the user with `claude auth login` in that directory; the harness only runs `claude auth status` (reads the method, not the token) and records failures; on an expired or invalid login the provider enters NEEDS_LOGIN and the dashboard asks the user to sign in interactively (no automated login, no MFA or CAPTCHA handling, spec 3).

### 3.5 Usage-limit model and models (item e)

| ID | Fact | Source | Tag |
|---|---|---|---|
| CL-21 | Pro and Max have a five-hour session limit and a weekly limit; Max also has a separate weekly limit for Fable models. Claude apps and Claude Code draw from the same pool. Warnings appear as a limit approaches. The weekly reset time is fixed per account (shown in Settings > Usage). Anthropic may add other restrictions. | https://support.claude.com/en/articles/11145838-use-claude-code-with-your-pro-or-max-plan (page says "Updated in the last hour"; no date) | VERIFIED (first two sentences from the page); the weekly-reset and "other restrictions" lines come from a search-result summary: REQUIRES_VERIFICATION |
| CL-22 | Usage credits ("extra usage") let work continue past a cap at API rates; they are opt-in and are managed on claude.ai Settings > Usage. If `ANTHROPIC_API_KEY` is set Claude Code bills the API instead of the plan. | https://support.claude.com/en/articles/11145838 ; https://code.claude.com/docs/en/costs | VERIFIED |
| CL-23 | Models named on the costs page: Opus 5.5, Sonnet 5.5, Haiku 5.5, and Fable models (Fable 5 needs Claude Code 2.1.170+, Fable 5.1 needs 2.1.255+). On Max, Fable may use up to 50% of the weekly allowance at no extra cost; on Pro, Fable runs on usage credits from the start. Aliases: `sonnet`, `opus`, `haiku`, `fable`. Opus and Sonnet have their own limit messages. | https://code.claude.com/docs/en/costs ; https://support.claude.com/en/articles/15424964-claude-fable-models-on-your-plan (dated 2026-09-02 by the extract) | VERIFIED (extract) |
| CL-24 | Subscription prompt-cache lifetime is one hour; it drops to five minutes while drawing on usage credits. A fixed system prompt prefix is therefore cache-friendly; a long-running accumulated session is expensive. | https://code.claude.com/docs/en/costs | VERIFIED |

Consequences: the trader shares one pool with everything else the user does in Claude (chat, coding, and the assistant session that builds this software). Episodes must be few, short and stateless (no accumulated context): proposed default - to be calibrated by evidence (PRV-08). Usage credits must stay OFF (OQ-07) so that exhaustion means "stop", not "start paying" (spec 3).

### 3.6 Detecting "provider exhausted" and other failures (for the harness)

| Signal | Where | Meaning | Source | Tag |
|---|---|---|---|---|
| `rate_limit_event` with `rate_limit_info.status` = `allowed_warning` or `rejected`; optional `resetsAt`, `utilization`; `errorCode: "credits_required"` when the plan's included usage is exhausted and credits are needed (v2.1.181+) | stream-json | Soft warning, hard rejection, rejection that would need paid credits | https://code.claude.com/docs/en/agent-sdk/typescript | VERIFIED. Unit of `resetsAt` not stated: REQUIRES_VERIFICATION |
| Result or error text: "You've hit your session limit · resets 3:45pm", "...weekly limit · resets Mon 12:00am", "...Opus limit", "...Sonnet limit", "...monthly spend limit", "Server is temporarily limiting requests (not your usage limit)", "API Error: Request rejected (429)...", "Repeated 529 Overloaded errors" | `result` text, assistant message | Plan window used up (switching model family helps only for Opus/Sonnet-specific messages); server throttle; capacity | https://code.claude.com/docs/en/errors (first 100,000 characters of a 483,333-character page read) | VERIFIED (strings); the page was only partly read |
| Assistant message `error` in {`authentication_failed`, `oauth_org_not_allowed`, `account_on_hold`, `billing_error`, `rate_limit`, `overloaded`, `invalid_request`, `model_not_found`, `server_error`, `max_output_tokens`, `cloud_credential_error`, `unknown`}; `system/api_retry` events with `attempt`, `error_status`, `error` | stream-json | Machine-readable class | https://code.claude.com/docs/en/agent-sdk/typescript ; headless | VERIFIED |
| `result.subtype` in {`success`, `error_max_turns`, `error_during_execution`, `error_max_budget_usd`, `error_max_structured_output_retries`}; `is_error`; `api_error_status`; `terminal_reason` (includes `blocking_limit`, `api_error`, `model_error`, `max_turns`, `budget_exhausted`); `permission_denials[]`; `errors[]` | stream-json / json | Episode outcome | https://code.claude.com/docs/en/agent-sdk/typescript | VERIFIED. Which `terminal_reason` a usage limit produces: REQUIRES_VERIFICATION |
| Auth strings: "Not logged in · Please run /login", "Login expired · Please run /login", "OAuth token revoked / has expired", "API Error: 401 Invalid authentication credentials", "Credit balance is too low" | result text | NEEDS_LOGIN (user action) | https://code.claude.com/docs/en/errors ; authentication | VERIFIED |

Classifier rule (PRV-07): parse structured fields first, then match the string table; unknown failures count as `FAULT`, never as success. A `rate_limit_event` with `status=rejected` or any "hit your ... limit" text moves the provider to EXHAUSTED until `resetsAt` or the parsed reset time, else an exponential backoff with a ceiling (proposed default - to be calibrated by evidence).

Auto-continue: the CLI can wait for a reset and continue interrupted work (`autoContinueAtUsageLimit`, v2.1.234+, documented for the interactive flow and as a managed setting). Set it OFF in the dedicated profile and confirm `-p` never sleeps on a limit (PRB-05). The harness, not the CLI, owns waiting.

### 3.7 Illustrative invocation (unverified combination; at most 30 lines)

```text
set CLAUDE_CONFIG_DIR=%LOCALAPPDATA%\<app>\claude-profile
rem env scrubbed of ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN, CLAUDE_CODE_USE_*, CLAUDE_CODE_OAUTH_TOKEN
cd /d %LOCALAPPDATA%\<app>\empty-cwd
claude -p --output-format stream-json --verbose ^
  --tools "" --strict-mcp-config --mcp-config <episode-mcp.json> ^
  --allowedTools "mcp__trading__get_market_data" "mcp__trading__calculate_trade_risk" ^
  --permission-mode dontAsk --permission-prompts none ^
  --system-prompt-file <master-trader.txt> --disable-slash-commands ^
  --no-session-persistence --max-turns <N> --model <alias> < <episode-bundle.txt>
```

Every flag name above is VERIFIED to exist; that the set works together on a subscription login, on Windows, without hanging, and leaves exactly the trading tools callable is REQUIRES_VERIFICATION (PRB-03).

## 4. OpenAI Codex CLI (`codex exec`) with a ChatGPT plan

### 4.1 Is unattended use of the ChatGPT sign-in permitted? (item a)

| ID | Fact (paraphrased) | Source and page date | Tag |
|---|---|---|---|
| CX-01 | `codex exec` reuses saved CLI authentication by default. For automation, API keys are the default recommendation; a key can be supplied for one run through `CODEX_API_KEY`. The guide has a section "ChatGPT-managed auth in CI/CD (advanced)": it is for enterprise teams using ChatGPT-managed Codex access on trusted runners, or users who need ChatGPT/Codex rate limits instead of API-key usage. It says to treat `~/.codex/auth.json` like a password, and not to use this workflow for public or open-source repositories. Procedure: seed `auth.json` from secure storage only if missing, let Codex refresh it in place, persist the refreshed file between runs. | https://learn.chatgpt.com/docs/non-interactive-mode (old URL https://developers.openai.com/codex/noninteractive, HTTP 308; no page date shown) | VERIFIED |
| CX-02 | Advanced guide: "the right way to authenticate automation is with an API key"; ChatGPT-managed auth only when you specifically need to run as your Codex account. Preconditions: `codex login` cannot run on the runner; the runner is trusted private infrastructure; the refreshed `auth.json` persists between runs; only one machine or serialized job stream uses a given copy. Codex refreshes the token bundle when `last_refresh` is older than about 8 days (per the current open-source client) and also refreshes and retries on HTTP 401; do not call the OAuth refresh endpoint yourself. Failure signs: persistent 401, revoked or expired refresh token, token rotated elsewhere, stale file restored. Recovery: `codex login` on a trusted machine. The flow "does not guarantee the same session lasts forever". Not addressed: consumer versus Enterprise eligibility, terms of service. | https://learn.chatgpt.com/docs/auth/ci-cd-auth (no date shown) | VERIFIED |
| CX-03 | Sign-in methods: ChatGPT account (subscription access) or API key (usage-based, standard API rates). Device-code login `codex login --device-auth` (beta) is preferred for headless machines and must be enabled in ChatGPT security settings (personal accounts) or workspace permissions. Credentials: `~/.codex/auth.json` in plaintext or the OS credential store, controlled by `cli_auth_credentials_store` = `file`, `keyring`, `auto`, `ephemeral`. Tokens are refreshed automatically before expiry; the page does not say what happens when refresh fails or the session idles too long. No explicit prohibition of ChatGPT-plan sign-in in automation; Enterprise admins can allow Codex access tokens for trusted non-interactive workflows (`codex login --with-access-token`). | https://learn.chatgpt.com/docs/auth (no date shown) | VERIFIED |
| CX-04 | OpenAI consumer Terms of Use are reported (search-result summary only) to prohibit automatically or programmatically extracting data or Output; an EU version adds a ban on circumventing rate limits or protective measures. The pages themselves returned HTTP 403 and were not read. | https://openai.com/policies/row-terms-of-use/ and https://openai.com/policies/eu-terms-of-use/ (unread) | REQUIRES_VERIFICATION [search summary] |

Assessment (inference, REQUIRES_VERIFICATION until PRB-10):

- Codex is the only one of the three where a first-party page describes, step by step, running the CLI non-interactively under the ChatGPT-managed login. It is labelled advanced, for trusted private infrastructure, with the API key as the default. A personal PC running a private (non-repository-CI) workload fits "trusted private infrastructure" literally, but consumer-plan eligibility and the Terms of Use position are not stated on any page read.
- Single-writer rule (CX-02): exactly one machine and one serialized stream may use a given login state. The architecture therefore serializes Codex invocations behind a lock (PRV-06) and the user must not copy the dedicated `auth.json` to another machine or run a second Codex process on it.
- The harness never reads or copies `auth.json` (PRV-02). It sets `CODEX_HOME` to a dedicated directory and lets Codex manage the file.

### 4.2 Headless invocation (item b)

| Need | Flag or key | Source / tag |
|---|---|---|
| Run | `codex exec "<task>"`, or `codex exec -` to read the prompt from stdin; piped stdin plus an argument prompt = context plus instruction | non-interactive guide, VERIFIED |
| Events | `--json` (alias `--experimental-json`): JSON Lines on stdout with event types `thread.started`, `turn.started`, `turn.completed`, `turn.failed`, `item.*`, `error`; without it, progress goes to stderr and only the final agent message to stdout | VERIFIED. Field-level schema of events was not on the pages read: REQUIRES_VERIFICATION |
| Structured final answer | `--output-schema <file>`; `-o` / `--output-last-message <path>` | VERIFIED |
| Sandbox | `--sandbox read-only\|workspace-write\|danger-full-access` (default read-only for exec); `--full-auto` deprecated; `--yolo` = `--dangerously-bypass-approvals-and-sandbox` (forbidden here) | VERIFIED |
| Approvals | `approval_policy` = `on-request` or `never` (`untrusted` unsupported, `on-failure` deprecated, a `granular` form exists); settable by `-c approval_policy="never"`; `--ask-for-approval` is listed for interactive `codex`, not in the exec table | VERIFIED. Behaviour of `never` when an action would need approval ("best effort within the sandbox", denied or run anyway) is not stated: REQUIRES_VERIFICATION |
| Isolation | `--ephemeral` (no session files), `--ignore-user-config` (skips `$CODEX_HOME/config.toml`; auth still from `CODEX_HOME`), `--ignore-rules` (skips execpolicy `.rules`), `--skip-git-repo-check` (Codex requires a git repository by default), `-c key=value`, `-m`, `-p` profile | VERIFIED |
| Resume | `codex exec resume --last` or `<SESSION_ID>` | VERIFIED; not planned (stateless episodes, PRV-01) |
| Exit codes | Not documented on the pages read, except: `codex exec` exits with an error if an enabled MCP server marked `required = true` fails to start; `codex login status` exits 0 when credentials are present | VERIFIED. Full table: REQUIRES_VERIFICATION (PRB-08) |
| Turn and time bounds | No `--max-turns` flag found. MCP `startup_timeout_sec` (default 10) and `tool_timeout_sec` (default 60) exist per server | VERIFIED (timeouts); max turns REQUIRES_VERIFICATION. The harness enforces a wall-clock limit |
| Model | `-m <model>`; `model_reasoning_effort` in config | VERIFIED |

### 4.3 MCP client, tool allow-listing, lockdown (item c)

| ID | Fact | Source | Tag |
|---|---|---|---|
| CX-05 | Codex local clients connect directly to MCP servers. Servers live in `~/.codex/config.toml` (or `$CODEX_HOME`), or in a project `.codex/config.toml` for trusted projects only. Stdio server keys: `command` (required), `args`, `env`, `env_vars`, `cwd`, `startup_timeout_sec` (10), `tool_timeout_sec` (60), `enabled`, `required`, `enabled_tools` (allow list), `disabled_tools` (deny list, applied after `enabled_tools`), `default_tools_approval_mode` (`auto`, `prompt`, `writes`, `approve`), `tools.<tool>.approval_mode`, `tools.<tool>.output_token_limit`. `codex mcp add <name> --env K=V -- <command>`, `codex mcp list`. | https://learn.chatgpt.com/docs/extend/mcp.md ; https://learn.chatgpt.com/docs/config-file/config-reference.md | VERIFIED. MCP tool naming and Windows-specific notes are not on the page |
| CX-06 | Switches that remove other capabilities: `features.shell_tool` (boolean, on by default), `web_search` = `disabled`/`cached`/`indexed`/`live` (live is the default under full access, so set `disabled` explicitly), `tools.view_image`, `features.unified_exec`. No documented switch for `apply_patch`. | config reference (both windows of the 132,468-character page were read; no apply_patch switch was found in either) | VERIFIED; the apply_patch gap is REQUIRES_VERIFICATION |
| CX-07 | Sandbox is OS-enforced; `workspace-write` has network off by default; Protected paths `.git`, `.agents`, `.codex` stay read-only. Project-local `.codex/config.toml` is ignored for untrusted projects (`projects.<path>.trust_level`), and ignores `otel`, `model_provider(s)`, `notify`, `profile(s)`. `requirements.toml` can pin allowed modes (admin use). | https://learn.chatgpt.com/docs/agent-approvals-security.md ; config reference | VERIFIED |
| CX-08 | Codex SDK and app server: `@openai/codex-sdk` (TypeScript) and `openai-codex` (Python, talks to a local app server over JSON-RPC, bundles a pinned Codex runtime) are the official programmatic routes; the app server is recommended for custom clients that handle authentication, approvals and streamed events. `codex mcp-server` was removed. Which auth mode the SDK uses is not stated. | https://learn.chatgpt.com/docs/codex-sdk.md | VERIFIED; auth mode REQUIRES_VERIFICATION. Not the baseline: `codex exec` is simpler to supervise |

Lockdown design (PRV-04), illustrative config for the dedicated `CODEX_HOME` (key names VERIFIED; the combination is not):

```toml
approval_policy = "never"
sandbox_mode = "read-only"
web_search = "disabled"
[features]
shell_tool = false
[tools]
view_image = false
[mcp_servers.trading]
command = "<abs path>\\python.exe"
args = ["-m", "<shim module>"]
startup_timeout_sec = 20
tool_timeout_sec = 30
required = true
default_tools_approval_mode = "approve"
enabled_tools = ["get_market_data", "calculate_trade_risk"]
```

Invocation: `codex exec --json --ephemeral --skip-git-repo-check --ignore-rules --sandbox read-only --output-schema <decision.schema.json> -m <model> -` from an empty working directory, stdin = episode bundle. `required = true` makes a missing shim fail the run instead of silently running toolless. The harness must still assert from the JSON event stream that only `trading` MCP calls occurred (PRB-08), because no item here proves that `apply_patch` or other built-ins are gone.

### 4.4 Windows installation, sign-in, credentials, expiry (item d)

| ID | Fact | Source | Tag |
|---|---|---|---|
| CX-09 | Install: `powershell -ExecutionPolicy ByPass -c "irm https://chatgpt.com/codex/install.ps1 \| iex"` or `npm install -g @openai/codex` (Homebrew and manual binaries exist for other systems). Installers download from `releases.openai.com`, falling back to GitHub Releases. Licence Apache-2.0. | https://github.com/openai/codex (official repository README) | VERIFIED |
| CX-10 | Native Windows is supported (CLI, desktop app, IDE extension) in PowerShell with a Windows sandbox; WSL is optional. Windows 11 recommended; Windows 10 1809+ best effort (ConPTY); `winget` should be available. `[windows] sandbox = "elevated"` (preferred, needs administrator-approved setup, dedicated sandbox users, firewall rules) or `"unelevated"` (restricted token, weaker network isolation). `windows.sandbox_private_desktop` defaults to true. WSL2 uses the Linux sandbox; WSL1 unsupported from 0.115. The page does not mention `codex exec` on Windows. | https://learn.chatgpt.com/docs/windows/windows-sandbox.md ; agent-approvals-security | VERIFIED. `codex exec` on native Windows with an MCP server: REQUIRES_VERIFICATION |
| CX-11 | Sign-in: `codex login` opens a browser (ChatGPT OAuth; the localhost callback port is 1455); `codex login --device-auth`; `--with-api-key` and `--with-access-token` read from stdin (not used); `codex login status` exits 0 when credentials exist (it does not prove they are still valid); `codex logout`. | https://learn.chatgpt.com/docs/cli/reference ; auth | VERIFIED |
| CX-12 | Storage: `auth.json` under `CODEX_HOME` (file) or OS store (keyring); `auto` = OS store if available, otherwise file; the CI/CD guide requires the file-backed store for that specific workflow. The default value was not stated in the extract. Refresh and expiry: see CX-02 (about 8 days of `last_refresh` age triggers refresh on the next run; refresh failure needs `codex login`). The lifetime of the refresh token is not stated, so whether a laptop that sleeps for longer than the roughly 8-day refresh window can still refresh on its next run is unknown (analyst inference: it may not). | auth, ci-cd-auth | VERIFIED (facts); lifetime and default REQUIRES_VERIFICATION (PRB-09) |

### 4.5 Usage-limit model and models (item e)

| ID | Fact | Source | Tag |
|---|---|---|---|
| CX-13 | Plus: local messages and cloud chats share a five-hour allowance, weekly limits may also apply. Pro (priced $100, $200, $500): "currently have no five-hour limit". Business: same five-hour estimates as Plus. Enterprise/Edu with flexible pricing: no fixed rate limits, usage scales with credits. API key: standard API rates. OpenAI's estimates of local messages per five-hour window on Plus/Business: GPT-6 Astra 5 to 45, GPT-6.1 Sol 15 to 160, GPT-6 Sol 15 to 150, GPT-6 Luna 350 to 3,000 (estimates, not fixed limits; cloud tasks may use more). Fast mode uses 2.5x the included allowance, Ultrafast 8x. Credits are the unit for paid use after included limits; a turn in progress may be allowed to finish when a limit is hit. `/status` shows remaining limits in the CLI; dashboard at chatgpt.com/codex/settings/usage. | https://learn.chatgpt.com/docs/pricing (no date shown) | VERIFIED (extract) |
| CX-14 | Models in Codex: `gpt-6.1-sol` (recommended for complex agentic work), `gpt-6-astra` (hardest end-to-end work), `gpt-6-luna` (efficient, high-volume), `gpt-6-sol`; GPT-5.6 Sol/Terra/Luna remain during rollout. With ChatGPT sign-in, Codex is limited to these models. Retirements: `gpt-5.4` and `gpt-5.4-mini` retired from Codex with ChatGPT sign-in on 2026-08-31; GPT-5.3-Codex-Spark retired 2026-09-14; `gpt-5.5` retires 2026-10-14 (six days after this research). Select with `-m` or `model` in config. Reasoning effort ranges from Light to Ultra on GPT-6.1 Sol (Ultra uses subagents); Luna supports up to Max. | https://learn.chatgpt.com/docs/models.md | VERIFIED |
| CX-15 | Reported (search-result summary of a help article, plus user forum posts): Astra needs Codex CLI 0.153.0 or newer; some users report that `/status` and the actual limit state disagree. | help.openai.com article 11369540 (unread); community.openai.com [3P] | REQUIRES_VERIFICATION [3P] |

Consequences: do not pin a model that is scheduled to retire; keep the model name in configuration and run a startup check that the configured model exists (an unknown model must be a hard error, not a silent fallback). Do not use `/status` as a gate (CX-15); the gate is the failure of an episode. The Codex pool is separate from Claude's, so the two subscription providers give independent capacity (useful for the bull/bear/risk diversity of spec 10).

### 4.6 Detecting "provider exhausted" and other failures

| Signal | Source | Tag |
|---|---|---|
| `turn.failed` / `error` events in `--json` output, and a non-zero exit code | non-interactive guide (event names only) | VERIFIED (names); payload and exact usage-limit wording REQUIRES_VERIFICATION |
| Missing or invalid login: `codex login status` non-zero; persistent 401 after refresh attempt | CLI reference, ci-cd-auth | VERIFIED |
| Required MCP server failed to start: `codex exec` exits with an error | non-interactive guide | VERIFIED |

Classifier rule: any `turn.failed`, `error` event or non-zero exit is a failed episode; text containing usage-limit or rate-limit wording (to be captured from real occurrences, PRB-09) moves the provider to EXHAUSTED with backoff; 401-type wording moves it to NEEDS_LOGIN. Until real samples exist the classifier treats unknown failures as FAULT with a short cool-down, never as success and never with an immediate retry.

## 5. Google: Gemini CLI and its successor Antigravity CLI (`agy`)

### 5.1 Status of the products and permission to automate (item a)

| ID | Fact (paraphrased) | Source and page date | Tag |
|---|---|---|---|
| GM-01 | Announcement in the official Gemini CLI repository, posted 2026-06-18 by an account carrying the Maintainer tag and signed "The Gemini CLI Team": Gemini CLI stopped serving requests for Google AI Pro, Google AI Ultra and free-tier individual accounts. Users with Gemini Code Assist enterprise licences and users authenticating with API keys are described as unaffected. Replacement: Antigravity CLI (shares a backend with the Antigravity desktop platform). The installer imports Gemini CLI skills, MCP configurations and agent profiles. | https://github.com/google-gemini/gemini-cli/discussions/28017 (2026-06-18) | VERIFIED (extract) |
| GM-02 | Google's deprecation page: from 2026-06-18 the IDE extensions and Gemini CLI stopped serving Gemini Code Assist for individuals, Google AI Pro and Google AI Ultra; "Login with Google" no longer works for them; Standard and Enterprise subscriptions keep access; Google points consumers to the Antigravity products and its pricing page for quota. It does not mention API-key or Vertex AI use. | https://developers.google.com/gemini-code-assist/docs/deprecations/code-assist-individuals (no date shown) | VERIFIED (extract) |
| GM-03 | Gemini CLI terms page (last updated 2026-04-10, with a banner dated after that): directly accessing the services behind Gemini CLI through third-party software, tools or services is a violation of applicable terms, and may lead to suspension or termination (example given: OpenClaw with Gemini CLI OAuth). Terms differ by auth type (Google account plans, Gemini Developer API key unpaid vs paid, Vertex AI). | https://geminicli.com/docs/resources/tos-privacy | VERIFIED (extract) |
| GM-04 | Antigravity Terms of Service (no effective date shown): Section 6 says using third-party software, tools or services to access the Service breaches the agreement and can lead to suspension or termination of Antigravity and/or Gemini CLI accounts; Section 4 makes the user responsible for what agents do; Section 8 says a third-party main model brings that model's terms. Automated or scripted use as such, quota circumvention and account sharing are not addressed. | https://antigravity.google/terms | VERIFIED (extract) |
| GM-05 | Antigravity FAQ (no date shown): headless mode (`agy -p`) is meant for direct scripting and CI workflows; wrapping `agy` inside third-party coding agents or applications is not supported under consumer plans; automating account rotation or switching is not supported; for third-party coding agents with Gemini the FAQ recommends a Gemini Enterprise or Google AI Studio API key. Antigravity is for personal Google Accounts in approved countries, age 18 and over; violations can lead to suspension or termination. | https://antigravity.google/docs/faq/ | VERIFIED (extract) |

Assessment (inference, REQUIRES_VERIFICATION until PRB-12): the trading harness is "an application that invokes `agy`". GM-05 says that is not supported under consumer plans, and the penalty is account suspension on the user's personal Google Account (which also carries Gmail, Drive and other services). The ambiguity is whether a user's own single-user script is "direct scripting" (supported) or an "application wrapping the CLI" (unsupported). The conservative and rule-compliant reading is "unsupported" until Google confirms otherwise in writing. Hence DISABLE_UNTIL_VERIFIED (spec 33: "If the provider does not allow this workflow: DISABLE PROVIDER").

The authorized alternative is a Gemini Developer API key (Google AI Studio) or Vertex AI, as an "Official API Agent" adapter, OFF by default and never assumed (UD-02, spec 3). Its unpaid tier has its own data-use terms (GM-03), and positions and PnL are personal financial data (PRV-11). Not recommended for v1.

### 5.2 Headless invocation (item b)

Antigravity CLI, from https://antigravity.google/docs/cli/headless (no page date shown; VERIFIED extract):

| Need | Flag or behaviour |
|---|---|
| Run once | `-p` (aliases `--print`, `--prompt`); response on stdout, diagnostics on stderr |
| Output | `--output-format text\|json\|stream-json`; `json` is one envelope on completion, `stream-json` is NDJSON; `--json-schema <schema\|file\|primitive>` puts the parsed value in `structured_output` |
| Input | `--input-format text\|stream-json` (stream-json needs `--output-format stream-json`; do not pass `-p` in that mode) |
| Session | `--continue` / `-c`, `--conversation <id>` |
| Model and effort | `--model <slug>` (list with `agy models`), `--effort low\|medium\|high`, `--agent <name>`, `--sandbox` |
| Timeout | default wait five minutes; `--print-timeout` (for example `15m`); the exit code on timeout is not documented |
| Exit codes | 0 success; non-zero on failure with the reason on stderr; unknown model exits 1 with an `ERROR` status; stdin-streaming input errors exit 1 or 2. `status` values: `SUCCESS`, `ERROR`, `CANCELED`, `INTERRUPTED`, `INVALID`, `WAITING`, `RUNNING`; failures appear in `status` and `error` fields in JSON modes |
| Approvals | No interactive prompt. Tools that need approval and have no matching allow rule are soft-denied: the run continues, exits 0, and prints a notice to stderr. Workspace file read/write is auto-allowed; shell commands default to Ask (so denied). `--dangerously-skip-permissions` approves everything (forbidden here) |
| Auth | Uses cached credentials from a prior interactive sign-in; an unauthenticated run exits with an "authentication required" error rather than hanging |
| Quota exhaustion | Not described on the page or on the `/usage` page; `/usage` (alias `/quota`) is an interactive panel and no programmatic quota access is documented |

Risks: a soft-denied tool still exits 0, so exit code is not a success signal (PRV-07). A user-filed issue on the official repository's tracker (github.com/google-antigravity/antigravity-cli/issues/318, known only through a search-result summary) reports `agy -p` hanging when run without a terminal (v1.0.6), with `gemini -p` working in the same setup; unconfirmed whether fixed. This is a user report, not a Google statement [3P], REQUIRES_VERIFICATION. Version numbers seen across sources (1.0.6, 1.1.5, 1.1.27, 1.2.4, 2.0.0) show a fast-moving product: pin and re-probe on every update.

Gemini CLI (still available for API key, Vertex AI and enterprise licences, Apache-2.0; https://geminicli.com/docs/cli/headless, last-updated date not shown): `gemini -p`, `--output-format json` (object with `response`, `stats`, optional `error`) or `stream-json` (events `init`, `message`, `tool_use`, `tool_result`, `error`, `result`); exit codes 0 success, 1 general or API failure, 42 input error, 53 turn limit exceeded. VERIFIED (extract). Approval-mode flags and headless auth were not on the page: REQUIRES_VERIFICATION.

### 5.3 MCP client, tool allow-listing, lockdown (item c)

| ID | Fact | Source | Tag |
|---|---|---|---|
| GM-06 | Antigravity CLI supports local stdio and remote MCP servers. Config: global `~/.gemini/config/mcp_config.json`, workspace `.agents/mcp_config.json`; one top-level `mcpServers` object; stdio entries use `command`, optional `args`, `env`, `cwd`; remote entries use `serverUrl` and optional `headers`. `disabled` turns a server off; `disabledTools` hides named tools from the model. No `agy mcp add` command is documented (use the `/mcp` manager or edit JSON). Timeouts and Windows notes are not documented. | https://antigravity.google/docs/mcp?tab=cli | VERIFIED (extract) |
| GM-07 | Permissions are `action(target)` rules in Deny > Ask > Allow order. MCP patterns: `mcp(server/tool)`, `mcp(server/*)`, `mcp(*)`. Unconfigured MCP tools default to Ask (soft-denied in headless). CLI rules live in `~/.gemini/antigravity-cli/settings.json` under `permissions.allow/deny/ask` per the headless page; the settings page does not list those keys (discrepancy). `toolPermission` modes: `request-review` (default), `proceed-in-sandbox`, `strict`, `always-proceed`. **The unified permission engine applies to macOS and Linux; Windows uses the earlier system for now, and Windows sandboxing is in preview.** Disabling built-in tools (shell, file write, web, browser) is "not mentioned". | https://antigravity.google/docs/permissions?tab=cli ; https://antigravity.google/docs/settings?tab=cli | VERIFIED (extract); discrepancy and Windows semantics REQUIRES_VERIFICATION |
| GM-08 | Gemini CLI as MCP client: `mcpServers` in settings with `command`, `args`, `env`, `cwd`, `timeout` (ms, default 600,000), `trust` (default false); `includeTools` allow list, `excludeTools` deny list (wins); global `mcp.allowed` / `mcp.excluded` server-name lists; tool names `mcp_{server}_{tool}` (avoid underscores in server names). Restricting built-in tools was not on the page. | https://geminicli.com/docs/tools/mcp-server | VERIFIED (extract) |

There is no documented way to prove that only the supplied MCP tools are callable under `agy` on Windows. Re-enabling would require PRB-13 to pass.

### 5.4 Windows installation, sign-in, credentials, expiry (item d)

| ID | Fact | Source | Tag |
|---|---|---|---|
| GM-09 | Install: PowerShell `irm https://antigravity.google/cli/install.ps1 \| iex`; CMD `curl -fsSL https://antigravity.google/cli/install.cmd -o install.cmd && install.cmd && del install.cmd`; start with `agy`; `agy --version`. The desktop app also ships the CLI. | https://github.com/google-antigravity/antigravity-cli ; https://codelabs.developers.google.com/antigravity-cli-hands-on | VERIFIED (extract) |
| GM-10 | Sign-in: first run asks to log in; choose "Google OAuth"; browser on a local machine, an authorization URL over SSH; paste the code back; accept terms, trust the folder. `/logout` clears credentials, `/login` restarts OAuth. Credentials: the official README says the CLI uses the system keyring and falls back to Google Sign-In when no active session exists. Windows specifics (Credential Manager entry name, token file for headless login) appear only in community material. Token lifetime, refresh and expiry behaviour are not documented. | repository README ; codelabs page | VERIFIED (extract); Windows storage and expiry REQUIRES_VERIFICATION [3P] |
| GM-11 | Using the CLI means agreeing that Google collects Interactions data, with an opt-out in settings; the README warns of autonomous code execution, data exfiltration and prompt-injection risks. Eligible accounts: personal Google Accounts in approved countries (an @gmail.com address is suggested when Workspace accounts have trouble). | repository README ; FAQ | VERIFIED (extract) |

### 5.5 Usage-limit model and models (item e)

| ID | Fact | Source | Tag |
|---|---|---|---|
| GM-12 | Plans page: Individuals ($0) have "basic weekly rate limits"; Google AI Pro has "a high, generous quota, refreshed every five hours until the weekly limit is reached"; Google AI Ultra has the highest quota and weekly limits and third-party models; other plans have a quota refreshed weekly. Limits track the amount of work the agent does and may change. Whether the CLI and the desktop app share one pool is not stated. | https://antigravity.google/docs/plans/ ; https://antigravity.google/pricing | VERIFIED (extract) |
| GM-13 | Blog dated 2026-05-19: Gemini Flash and Pro limits merged into one pool weighted by API pricing; non-Gemini models keep a separate fixed limit; Pro $20 per month, new Ultra tiers at $100 (5x Pro allowance) and $200 (20x); AI credits removed from base plans and now only an overage mechanism. Setting "AI Credit Overages" per model: Never or Always. | https://antigravity.google/blog/changes-to-antigravity-plans/ | VERIFIED (extract) |
| GM-14 | Models are listed by `agy models`; examples on first-party pages: "Gemini 3.8 Flash" and "Gemini 3.1 Pro" (the plans page itself suspects "3.8" may be a typo). | codelab ; plans page | VERIFIED (extract); exact names REQUIRES_VERIFICATION |

If this provider is ever enabled: AI credit overages must be set to Never (spec 3), and exhaustion must be handled by stopping, not rotating accounts (GM-05).

## 6. Ollama on Windows (RTX 4060 Laptop GPU, 8 GiB VRAM, 31.7 GiB RAM)

### 6.1 Nature, install, GPU, binding (items a, d, f)

| ID | Fact | Source | Tag |
|---|---|---|---|
| OL-01 | Ollama is MIT-licensed. Local models run on the machine and Ollama does not see prompts or data; cloud-hosted models process prompts remotely. `OLLAMA_NO_CLOUD=1` (or `"disable_ollama_cloud": true` in `~/.ollama/server.json`) disables cloud features including cloud models and web search. No sign-in or permission gate applies to local models; each model has its own licence (6.4). | https://github.com/ollama/ollama ; https://docs.ollama.com/faq | VERIFIED |
| OL-02 | Windows: Windows 10 22H2 or newer; installer `OllamaSetup.exe` needs no administrator rights and installs under the home directory (at least 4 GB for binaries plus models); `irm https://ollama.com/install.ps1 \| iex` also works. It runs in the background (tray app); API at `http://localhost:11434`. Models and configuration in `%HOMEPATH%\.ollama` (change with `OLLAMA_MODELS`); logs in `%LOCALAPPDATA%\Ollama` (`app.log`, `server.log`, `upgrade.log`); binaries in `%LOCALAPPDATA%\Programs\Ollama`. A standalone `ollama-windows-amd64.zip` supports running `ollama serve` as a service (for example via NSSM). The files `upgrade.log` and "downloaded updates" indicate background updating. | https://docs.ollama.com/windows | VERIFIED. The update policy and how to pin a version were not stated: REQUIRES_VERIFICATION |
| OL-03 | NVIDIA: compute capability 5.0+ with driver 550+ (GPU page), and the Windows page states driver 551.61 or newer. Vulkan is on by default; on mixed iGPU/dGPU machines set `GGML_VK_VISIBLE_DEVICES` to the discrete GPU if Vulkan picks an unstable iGPU; `CUDA_VISIBLE_DEVICES` selects NVIDIA devices; `OLLAMA_VULKAN=0` disables Vulkan. The installed NVIDIA driver version on this machine is not recorded in user-decisions. | https://docs.ollama.com/gpu ; https://docs.ollama.com/windows | VERIFIED; driver on this laptop REQUIRES_VERIFICATION (PRB-14) |
| OL-04 | GPU residency check: `ollama ps` shows PROCESSOR as `100% GPU`, `100% CPU` or a split such as `48%/52% CPU/GPU`, and CONTEXT. `GET /api/ps` returns per model `name`, `size`, `size_vram`, `expires_at`, `context_length`; `size_vram == size` means fully in VRAM (the threshold interpretation is the analyst's, not the spec's). If a model does not fit one GPU Ollama splits it across GPUs and CPU. | https://docs.ollama.com/faq ; https://docs.ollama.com/api/ps.md | VERIFIED |
| OL-05 | Context and memory: default context depends on VRAM (under 24 GiB: 4,096 tokens); Ollama advises at least 64,000 tokens for agents, web search and coding tools; set with `OLLAMA_CONTEXT_LENGTH` or `options.num_ctx` per request. KV cache type `OLLAMA_KV_CACHE_TYPE` default `f16`, `q8_0` about half the memory, `q4_0` about a quarter, "some quality loss", global for all models. `OLLAMA_NUM_PARALLEL` default 1 (memory scales with parallel x context); `OLLAMA_MAX_LOADED_MODELS` default 3 per GPU; `OLLAMA_KEEP_ALIVE` default 5 minutes (negative = stay loaded); `OLLAMA_MAX_QUEUE` default 512, excess requests get HTTP 503. | https://docs.ollama.com/context-length.md ; https://docs.ollama.com/faq | VERIFIED |
| OL-06 | Network: binds to 127.0.0.1:11434 by default; `OLLAMA_HOST=0.0.0.0` exposes it to other machines. An authentication page exists in the docs index but was not read; whether the local endpoint has any authentication is unknown. | https://docs.ollama.com/faq ; docs index | VERIFIED (binding); authentication REQUIRES_VERIFICATION |

Windows laptop notes: native install is the baseline (Docker Desktop with GPU passthrough was not evaluated, UD-04 allows native runtime). Run Ollama as the interactive user's tray app first; switch to a service only if the probes show a need. A hybrid-graphics laptop can silently run on the iGPU or CPU; always verify with OL-04 (PRB-14).

### 6.2 Headless interface, tool calling, structured output, MCP (items b, c, f)

| ID | Fact | Source | Tag |
|---|---|---|---|
| OL-07 | Tool calling over `/api/chat`: request `tools` = list of `{type: "function", function: {name, description, parameters (JSON Schema)}}`; response message carries `tool_calls` (`function.name`, `function.arguments`; parallel calls carry an `index`); results return as messages with role `tool`, `tool_name`, `content`; the agent loop repeats until a response has no tool calls. Streaming: accumulate `thinking`, `content` and `tool_calls` chunks. The page does not list which models support tools (its examples use `qwen3`); per-model capability tags are on library pages. | https://docs.ollama.com/capabilities/tool-calling | VERIFIED |
| OL-08 | Structured outputs: the `format` parameter takes a JSON Schema (or `"json"`); validate the reply client-side (Pydantic or Zod); include the schema in the prompt too; temperature 0 suggested; also available through the OpenAI-compatible API (`response_format`); Ollama Cloud does not support it. The page does not say how `format` combines with `tools` in one request. | https://docs.ollama.com/capabilities/structured-outputs | VERIFIED; the combination REQUIRES_VERIFICATION (PRB-15) |
| OL-09 | MCP: the docs index has no MCP page and the integrations pages list coding agents and apps (Claude Code, Codex, OpenCode, Cline, Goose and others) launched with `ollama launch <name>`; no first-party MCP client is documented. Third-party Ollama MCP clients exist (for example `ollmcp`) and are listed only on a third-party directory [3P]. | https://docs.ollama.com/llms.txt ; https://github.com/ollama/ollama | VERIFIED (absence from the docs index); third-party clients REQUIRES_VERIFICATION [3P] |
| OL-10 | Ollama documents running Claude Code against Ollama models (`ollama launch claude`, or `ANTHROPIC_BASE_URL=http://localhost:11434` with a dummy token); local models must support tools and need a context of 64k or more; MCP is not mentioned on that page. This would give a ready-made MCP client but pulls in a large coding-agent prompt and a second configuration surface. | https://docs.ollama.com/integrations/claude-code | VERIFIED; fitness for this use REQUIRES_VERIFICATION |

Decision for the architecture (PRV-12): build a small in-house **Ollama bridge** inside the Provider Gateway. It is deterministic code, not an AI component: it acts as MCP client to the same per-episode shim used by the CLI providers, but exposes to the model only the allow-listed trading tools, runs the `/api/chat` tool loop with a turn cap and wall-clock cap, and produces the final decision in a last call constrained by `format`. The model never gets a shell or file tools because the bridge simply has none. Outline (no code): list tools from the shim, filter by allow list, call `/api/chat` with `tools`, execute each `tool_calls` entry through the shim, append `tool` messages, repeat; then a final call with `format` = decision schema; validate; on invalid output, one repair attempt, then NO_TRADE with reason `invalid_model_output`.

### 6.3 Realistic model sizes for 8 GiB VRAM (item f)

Sizes are download sizes of the default quantization on the Ollama library page (read 2026-10-08), not VRAM use. VRAM use = weights + KV cache + compute buffers, and usable VRAM on a laptop that may also drive the display is below 8 GiB. All fit statements are inference and must be measured (PRB-14).

| Tag | Download size | Context (tag) | Capabilities on library page | Weights vs 8 GiB VRAM (inference) |
|---|---|---|---|---|
| granite4.1:3b | 2.1 GB | 128K | tools | fits with room for context |
| granite4.1:8b | 5.3 GB (Q4_K_M) | 128K | tools; structured JSON output per description | weights fit; long context (64k) may force partial CPU offload |
| granite4.1:30b | 17 GB | 128K | tools | does not fit; CPU/GPU split, slow |
| qwen3:4b | 2.5 GB | 256K | tools, thinking | fits |
| qwen3:8b | 5.2 GB | 40K | tools, thinking | weights fit; context bound by tag and memory |
| qwen3:14b | 9.3 GB | 40K | tools, thinking | exceeds VRAM; partial offload |
| gemma4:e4b (latest) | 6.6 to 9.5 GB | 128K | native function calling, vision, thinking | tight; depends on quantization |
| gemma4:12b | 7.7 to 8.0 GB | 256K | same | essentially no headroom for KV cache; expect offload |
| nemotron-3.5-lightning:30b | about 25 GB (MoE, 3B active) | 1M | tools, thinking | weights mostly in system RAM; leaves little of 31.7 GiB RAM for Windows, Docker and the harness; not a default |

Candidate set for the first calibration round (not a quality ranking; no benchmark claims are made): granite4.1:8b, qwen3:8b, gemma4:e4b, with granite4.1:3b or qwen3:4b as a fast tier. Selection is by the conformance probe PRB-15 (valid tool calls, schema-valid final answers, correct NO_TRADE on fixtures), with thresholds as configuration keys (proposed default - to be calibrated by evidence). Models of this class are expected to be materially weaker than frontier subscription models at long multi-step tool use; the architecture therefore restricts their role (PRV-13).

### 6.4 Licences of the candidate models (item f)

| Model | Licence | Evidence | Tag |
|---|---|---|---|
| granite4.1 (3b, 8b, 30b) | Apache 2.0, free research and commercial use | Ollama library page for granite4.1 | VERIFIED |
| qwen3 | Apache-2.0 | Hugging Face model card of Qwen/Qwen3-8B (publisher's card); the Ollama page states no licence; other sizes' cards not read | VERIFIED for 8B; other sizes REQUIRES_VERIFICATION |
| gemma4 | Apache 2.0, with licence link https://ai.google.dev/gemma/docs/gemma_4_license; no prohibited-use policy shown on the card | Hugging Face model card of google/gemma-4-12b-it (publisher's card); the Ollama page states no licence; earlier Gemma generations used custom terms with a prohibited-use policy | VERIFIED for 12B; other variants REQUIRES_VERIFICATION |
| nemotron-3.5-lightning | Reported as OpenMDW License Agreement 1.1 in NVIDIA's NGC governing-terms page; older Nemotron releases used the NVIDIA Open Model License; the Ollama page states no licence | Search-result summary of NVIDIA NGC catalog pages (not fetched) | REQUIRES_VERIFICATION |

Rule: record the licence of every pulled model in the model registry with the date checked and the source URL; refuse to register a model without one (PRV-13). Licences constrain redistribution and use; running a model privately for the owner's own trading is the intended use, but this is not legal advice.

## 7. Implications for the architecture (inputs for ARCHITECTURE, AI_AGENT, TOOLS, SECURITY, DEPLOYMENT_DESKTOP)

### 7.1 Invocation architecture

```mermaid
flowchart LR
  EVT["Event bus: deterministic triggers"] --> SCH["Episode scheduler and budget governor"]
  SCH --> GW["Provider gateway: one adapter per provider"]
  GW -->|"spawn with scrubbed env and dedicated profile dir"| CLI["claude or codex process"]
  GW -->|"HTTP on 127.0.0.1"| OLB["Ollama bridge"]
  CLI -->|"stdio MCP, started per episode"| SHIM["MCP shim: trading tools only, no secrets"]
  OLB -->|"MCP client over stdio"| SHIM
  SHIM -->|"local channel plus episode token"| TG["Tool gateway: validation, risk engine, execution"]
  TG --> EXA["Exchange adapter holds the API keys"]
  CLI -.->|"user-signed-in session to provider backend"| PB["Provider backend"]
```

```mermaid
sequenceDiagram
  participant S as Scheduler
  participant G as Provider gateway
  participant C as Provider CLI
  participant M as MCP shim
  participant T as Tool gateway
  S->>G: episode bundle and limits
  G->>G: scrub env, check auth method, take provider lock
  G->>C: spawn with lockdown flags
  C->>M: start stdio server
  G->>G: read init event, assert tool list
  C->>M: tool call
  M->>T: validated request with episode token
  T-->>M: actual exchange state
  M-->>C: result
  C-->>G: final structured decision
  G->>G: validate schema and write audit record
  G-->>S: decision or classified failure
  Note over G,T: On timeout or crash the gateway kills the process tree, never resends an order, and asks the reconciler for exchange truth before the next episode
```

```mermaid
stateDiagram-v2
  [*] --> DISABLED
  DISABLED --> UNPROBED: user enables
  UNPROBED --> READY: probes pass
  UNPROBED --> DISABLED: probe fails
  READY --> WARN: limit warning
  WARN --> READY: window resets
  READY --> EXHAUSTED: limit rejected
  WARN --> EXHAUSTED: limit rejected
  EXHAUSTED --> READY: reset time reached
  READY --> NEEDS_LOGIN: auth failure
  EXHAUSTED --> NEEDS_LOGIN: auth failure
  NEEDS_LOGIN --> UNPROBED: user signed in
  READY --> FAULTED: repeated unknown failures
  FAULTED --> UNPROBED: cool down then reprobe
  READY --> DISABLED: policy or terms change
```

### 7.2 Requirements (PRV-nn)

| ID | Requirement | Grounded in | Consumer |
|---|---|---|---|
| PRV-01 | One AI wake-up = one **episode** = one fresh, stateless child process per provider call (or one bridge loop for Ollama). Memory, positions and journal come from the project database through tools; no provider session is resumed (`--no-session-persistence`, `--ephemeral`). | CL-24 (cache, accumulated context cost), CX-01 (`--ephemeral`), spec 11, 25 | AI_AGENT, ARCHITECTURE |
| PRV-02 | **Credential non-touch.** The harness never reads, copies, logs, refreshes or transmits provider credential files or tokens (`.credentials.json`, `auth.json`, keyring entries, `CLAUDE_CODE_OAUTH_TOKEN`), never implements a sign-in screen, never calls an OAuth endpoint. Sign-in is a user action in the provider's own CLI. The harness may run only status probes (`claude auth status`, `codex login status`) and observe episode failures. Provider profiles live in dedicated directories (`CLAUDE_CONFIG_DIR`, `CODEX_HOME`) under the application data directory. | CL-03, CL-18, CX-02, GM-04, spec 3, 31, 32, 33 | SECURITY |
| PRV-03 | **Environment scrub and auth-method assertion.** Child environments are built from an allow list. They never contain `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `CLAUDE_CODE_USE_*`, `OPENAI_API_KEY`, `CODEX_API_KEY`, `GEMINI_API_KEY`, `GOOGLE_API_KEY`, or any exchange secret, unless an API adapter is explicitly enabled by the user. Before enabling a subscription provider, assert that the active auth method is the subscription one (`claude auth status` shows `authMethod` `claude.ai`). | CL-05 (in `-p` the API key is always used when present, which silently becomes pay-per-token), CL-22, spec 3 | SECURITY, DEPLOYMENT |
| PRV-04 | **Tool lockdown with runtime assertion.** Per provider, remove built-ins, load only the episode's MCP server, pre-approve only the allowed tools, deny the rest, run from an empty working directory with a dedicated profile. Then read the provider's init or event stream and **abort the episode if any callable tool outside the allow list is present**. A denied built-in attempt is logged as a security event. Tool outputs are untrusted data (news and sentiment text can contain injected instructions); the lockdown plus the Risk Engine bound the damage. | CL-08..CL-15, CX-05..CX-07, GM-07, spec 13, 19, 33 | SECURITY, TOOLS |
| PRV-05 | **Per-episode MCP shim** (child of the provider process, started per episode): holds no exchange keys and no provider credentials; receives only a per-episode capability token and the channel address; exposes a role-scoped tool list (advisor episodes get read-only tools; only the Master Trader episode gets intent tools); forwards every call to the Tool Gateway where validation, Risk Engine and execution live. Tool results stay small (Claude truncates at 25,000 tokens and spills over 50,000 characters to a file the model cannot read). | CL-13, CX-05, spec 4, 13, 32, 35 | TOOLS, SECURITY |
| PRV-06 | **Episode supervision.** The gateway enforces a wall-clock limit and a turn limit (Claude `--max-turns`; Codex and agy: gateway-side). On timeout it kills the whole process tree with a Windows Job Object (POSIX signal semantics are not documented for native Windows), never resends a mutating tool call, and requires reconciliation against the exchange before the next episode. Mutating tools carry a client intent ID so a repeated call is idempotent. Provider invocations are serialized per provider (mandatory for Codex, single `auth.json` stream). | 3.2 table (exit 143, unfinished turn on SIGTERM), CX-02 (single login stream), spec 16, 17 | EXECUTION, RECONCILIATION |
| PRV-07 | **Failure classification and provider state machine** (diagram above). Structured fields first, then the string tables of 3.6 and 4.6. Classes: OK, WARN, EXHAUSTED (wait for `resetsAt` or parsed reset time, else backoff with ceiling), NEEDS_LOGIN (notify the user, no retry), FAULT (unknown; short cool-down; never success). Exit code 0 is never proof of success (agy soft-denies and exits 0; Claude prints auth failures on stdout). No retry storms, no account rotation, no setting of retry-forever flags. | 3.6, 4.6, 5.2 (signal tables), GM-05 (rotation unsupported), spec 3, 41 | AI_AGENT, DASHBOARD |
| PRV-08 | **Budget governor.** Subscription pools are shared with the user's other use. Per-provider caps on episodes per rolling hour and per day, a reserved fraction left for the user, event coalescing (many events in a window = one episode), and a cheaper model for monitoring episodes. All values are configuration keys, "proposed default - to be calibrated by evidence". Extra-usage or credit overage features of every provider stay OFF; a `credits_required`-type rejection means EXHAUSTED. | CL-21, CL-22, CX-13, GM-13, spec 25 | AI_AGENT, CONFIG |
| PRV-09 | **Version pin, capability probe, update gate.** Record the CLI version in every episode audit record. Startup probe checks the version against a minimum known-good (Claude: at least v2.1.259 for the planned flags) and that each required flag is accepted. Disable CLI auto-update where documented (Claude `DISABLE_AUTOUPDATER=1`); updating a provider CLI is a human-approved change followed by the probes, consistent with the rule that AI never changes production code (spec 29). | CL-16, GM-09 (version churn), spec 29 | DEPLOYMENT, SECURITY |
| PRV-10 | **Laptop resilience.** Sleep, lid close, power and network loss will occur. An episode interrupted by sleep is a failed episode (no resend, reconcile). Ollama models are re-verified for GPU residency after resume. Windows Time was stopped on this machine: enable and check clock skew, because TLS, OAuth validity and exchange request signing depend on a correct clock. | user-decisions machine facts, CL-19, CX-12 | DEPLOYMENT |
| PRV-11 | **Data minimisation toward external providers.** Prompts and tool results sent to Claude or Codex may contain market data, positions and PnL (personal financial data). Never send API keys, account identifiers, addresses, or withdrawal details. Default to relative values (percent of equity, R multiples) rather than absolute balances; absolute balances stay local. Consumer plans may use interaction data subject to the provider's settings; the user reviews those privacy settings. | spec 31, 32, GM-11, OQ-06 | SECURITY, TOOLS |
| PRV-12 | **Ollama bridge** (6.2): deterministic in-house MCP client plus `/api/chat` loop; allow-listed tools only; turn and time caps; one repair attempt; Ollama bound to 127.0.0.1; `OLLAMA_NO_CLOUD=1`; the model name, quantization, context length and `size_vram/size` are recorded per episode. | OL-04..OL-10 | AI_AGENT, DEPLOYMENT |
| PRV-13 | **Local model governance.** A model registry entry per model: licence, source URL, date checked, measured fit on this GPU, conformance score from PRB-15. Local models serve triage, classification, technical and structured analysis, trade review and "NO TRADE or hold" outputs; by default they cannot be the sole approver of a new LIVE entry. | OL-03..OL-05, 6.3, 6.4, spec 23, 24 | AI_AGENT, CONFIG |
| PRV-14 | **No browser automation of any chat site** (claude.ai, chatgpt.com, gemini.google.com); the only subscription connectors are the official CLIs run unmodified. Each provider carries `terms_checked_at` and the URLs read; terms are re-read at every phase gate and before OBSERVE-to-PAPER, SHADOW and LIVE promotions; a provider whose terms or documented workflow changes is moved to DISABLED. | CL-03, GM-05, spec 3, 33 | SECURITY, ARCHITECTURE |
| PRV-15 | **Audit record per episode** (not hidden reasoning): provider, model, CLI version, auth method class, bundle hash, tool calls and results, denied attempts, outcome class, wall time. Final decision summary in the spec 44 shape (evidence, decision, confidence, risk, invalidation, action). | spec 27, 44 | AI_AGENT, JOURNAL |
| PRV-16 | **Routing and degradation.** Routing is a configuration table (7.3). If every external provider is unavailable, the system continues exchange-side protection and position management with the local model and the Risk Engine, opens nothing new, and shows the state on the dashboard. Protective orders must exist on the exchange independent of any AI process, so provider loss never leaves a position unprotected. | spec 18, 24, 41, 42, 43 | ARCHITECTURE, EXECUTION |

### 7.3 Routing implications (spec 24; proposed default - to be calibrated by evidence)

| Task | Primary | Fallback | Config key |
|---|---|---|---|
| Event triage and market classification | Ollama small model | skip the AI wake-up | `routing.triage` |
| Technical, order-book, derivatives, on-chain analysts | Ollama 8B-class model, if PRB-15 passes | cheapest enabled subscription model | `routing.analyst` |
| Master Trader on a candidate entry | strongest enabled subscription model (Claude or Codex) | the other subscription provider; else NO TRADE | `routing.master` |
| Bull, Bear, Risk debate | different providers when two are enabled (model diversity) | same provider, separate episodes | `routing.debate` |
| Position monitoring | cheapest sufficient model | Ollama, management-only | `routing.manage` |
| Trade review | Ollama | subscription provider off-peak | `routing.review` |

### 7.4 Risks

| ID | Risk | Mitigation (see) |
|---|---|---|
| RSK-01 | Policy drift: any provider can restrict or reprice automation (Anthropic announced then paused Agent SDK changes; Google retired consumer CLI access; `--bare` may become the `-p` default) | state machine DISABLED path, PRV-14, PRV-16, optional API adapters kept in the design |
| RSK-02 | Account enforcement against the user's personal account (suspension without notice) | written confirmations (PRB-10..12) before LIVE, modest episode volume, no rotation, OQ-03 |
| RSK-03 | The shared subscription pool is consumed by non-trading use, leaving no capacity during a market event | PRV-08 reserve, local fallback PRV-16 |
| RSK-04 | The provider CLI runs with the user's rights next to plaintext credential files; prompt injection through news text could attempt to read them | PRV-04 lockdown and assertion, empty cwd, dedicated profile, OQ-09 (dedicated Windows user) |
| RSK-05 | CLI auto-update silently changes flags or permission behaviour | PRV-09 |
| RSK-06 | Orphaned processes or half-finished tool calls after a kill on Windows | PRV-06, PRB-06 |
| RSK-07 | Login or refresh-token expiry while the user is away | NEEDS_LOGIN state, dashboard and notification, PRV-16 |
| RSK-08 | 8 GiB-class local models produce invalid tool calls or poor judgement | role limits PRV-13, conformance probe PRB-15 |
| RSK-09 | Silent pay-per-token spend through a stray API key or credit overage | PRV-03, PRV-08 |
| RSK-10 | Wrong clock (Windows Time stopped) breaks TLS, signing, token validity | PRV-10, PRB-17 |

## 8. Source register (all fetched 2026-10-08)

Status: R = read in full, P = partly read (tool truncation, noted), B = blocked (HTTP 403 or 404), S = search-result summary only.

| Provider | URL | Status |
|---|---|---|
| Anthropic | https://support.claude.com/en/articles/15036540 ; https://support.claude.com/en/articles/17154008 ; https://support.claude.com/en/articles/11145838-use-claude-code-with-your-pro-or-max-plan ; https://support.claude.com/en/articles/15424964-claude-fable-models-on-your-plan | R |
| Anthropic | https://code.claude.com/docs/en/legal-and-compliance ; /headless ; /cli-reference ; /authentication ; /setup ; /costs ; /tools-reference | R (tools-reference: saved to disk and read through targeted searches only, so P for that page) |
| Anthropic | https://code.claude.com/docs/en/permissions ; /permission-modes ; /mcp ; /errors ; /agent-sdk/typescript | P (mcp: first 100,000 of 118,202 characters; errors: first 100,000 of 483,333; permissions and permission-modes: saved to disk and read through targeted searches only; agent-sdk/typescript: windows 0 to 100,000 and 100,000 to 200,000 summarised, 200,000 onward read through a search for the rate-limit types) |
| Anthropic | https://www.anthropic.com/legal/consumer-terms | R (extract) |
| OpenAI | https://learn.chatgpt.com/docs/non-interactive-mode ; /auth ; /auth/ci-cd-auth ; /cli/reference ; /pricing ; /models.md ; /extend/mcp.md ; /agent-approvals-security.md ; /windows/windows-sandbox.md ; /codex-sdk.md ; /sign-in-with-chatgpt.md ; /llms.txt | R |
| OpenAI | https://learn.chatgpt.com/docs/config-file/config-reference.md | R (132,468 characters, read in two windows; no apply_patch switch found) |
| OpenAI | https://github.com/openai/codex | R (extract) |
| OpenAI | https://openai.com/policies/row-terms-of-use/ ; https://openai.com/policies/eu-terms-of-use/ ; https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan ; https://raw.githubusercontent.com/openai/codex/main/docs/exec.md | B (403) or pointer only; S via search |
| Google | https://github.com/google-gemini/gemini-cli (README) ; /discussions/28017 ; https://geminicli.com/docs/resources/tos-privacy ; /docs/cli/headless ; /docs/tools/mcp-server | R (extract) |
| Google | https://developers.google.com/gemini-code-assist/docs/deprecations/code-assist-individuals | R (extract) |
| Google | https://antigravity.google/docs/cli/headless ; /docs/faq/ ; /docs/plans/ ; /docs/cli/commands/usage/ ; /terms ; /pricing ; /blog/introducing-google-antigravity-cli ; /blog/changes-to-antigravity-plans/ ; /docs/mcp?tab=cli ; /docs/permissions?tab=cli ; /docs/settings?tab=cli | R (extract); /docs/cli/installation and /docs/llms.txt returned 404 |
| Google | https://github.com/google-antigravity/antigravity-cli ; https://codelabs.developers.google.com/antigravity-cli-hands-on | R (extract) |
| Google [3P] | news and community pages about the retirement; Windows credential details; `agy -p` hang issue (github.com/google-antigravity/antigravity-cli/issues/318) | S only |
| Ollama | https://docs.ollama.com/windows ; /gpu ; /faq ; /context-length.md ; /api/ps.md ; /capabilities/tool-calling ; /capabilities/structured-outputs ; /integrations/claude-code ; /llms.txt ; https://github.com/ollama/ollama | R (extract) |
| Ollama | https://ollama.com/library/granite4.1 ; /qwen3 ; /gemma4 ; /nemotron-3.5-lightning ; https://ollama.com/search?c=tools | R (extract) |
| Model publishers | https://huggingface.co/Qwen/Qwen3-8B ; https://huggingface.co/google/gemma-4-12b-it | R (extract) |
| Model publishers [3P] | NVIDIA NGC governing terms for Nemotron 3.5 Lightning ; Gemma 4 licence commentary | S only |
| Ollama [3P] | mcp.so directory entries for Ollama MCP clients | S only |

## 9. Verdict table (per provider)

Values: ENABLE, ENABLE_WITH_CAVEATS, DISABLE_UNTIL_VERIFIED. A verdict allows the provider to be configured; it never skips the mode progression OBSERVE, PAPER, SHADOW, manually enabled LIVE (spec 21).

| Provider and workflow | Verdict | Reason | Gates before use |
|---|---|---|---|
| Claude Code CLI (`claude -p`) with a Claude subscription | ENABLE_WITH_CAVEATS | Anthropic states that `claude -p` and Agent SDK usage draw from plan limits (CL-01) and does not restrict an end user from signing in to the unmodified binary with their own subscription (CL-03); Consumer Terms allow scripted access where Anthropic explicitly permits it (CL-04). Not addressed: unattended, event-driven, around-the-clock use; limits assume ordinary individual usage; vendor direction for scripted use is API keys and `--bare` (CL-05). Account-level enforcement is possible without notice | Probes PRB-01 to PRB-04 pass (lockdown proven, subscription auth proven, no API env). PRB-11 written reply recorded before any LIVE use. Usage credits OFF. Harness handles no credential (PRV-02). Single-user personal use only |
| OpenAI Codex CLI (`codex exec`) with a ChatGPT plan | ENABLE_WITH_CAVEATS | OpenAI documents ChatGPT-managed auth for non-interactive runs on trusted private runners as an advanced path with API key as default (CX-01, CX-02); consumer-plan eligibility and Terms of Use position not established (CX-04, unread); exec exit codes and usage-limit payloads undocumented; no apply_patch switch documented (CX-06); `codex exec` on native Windows with MCP not documented (CX-10) | PRB-08 and PRB-09 pass. PRB-10 done (Terms read, written reply recorded) before any LIVE use. One machine, serialized runs, no copy of the login, no public repository. Model not scheduled for retirement |
| Gemini CLI with a Google account (consumer) | DISABLE_UNTIL_VERIFIED | Not available: stopped serving AI Pro, Ultra and free individual accounts on 2026-06-18 (GM-01, GM-02) | None; replaced by the row below. Only API-key, Vertex or Code Assist enterprise routes remain, which are not subscription workflows |
| Antigravity CLI (`agy -p`) with a Google AI subscription | DISABLE_UNTIL_VERIFIED | Wrapping `agy` in other applications is "not supported under consumer plans" (GM-05); third-party access clause with suspension risk (GM-04); no documented way to disable built-in tools, Windows uses the older permission engine and a preview sandbox (GM-07); no documented quota-exhaustion signal; reported no-TTY hang (5.2) | PRB-12 written confirmation from Google that the user's own local program is "direct scripting", then PRB-13 lockdown and no-TTY probe pass |
| Ollama (local) with the user's own models | ENABLE_WITH_CAVEATS | No provider permission gate; MIT-licensed runtime; candidate model licences Apache 2.0 for granite4.1 (verified), Qwen3-8B and Gemma 4 12B (publisher cards), Nemotron unverified (6.4). Needs an in-house MCP bridge (OL-09); 8 GiB VRAM limits model size and context (OL-05, 6.3); tool-use quality of 8 GiB-class models is unmeasured | PRB-14 to PRB-16 pass. Local-only role limits PRV-13. Cloud features off (`OLLAMA_NO_CLOUD=1`) |

Optional "Official API Agent" adapters (Anthropic, OpenAI, Gemini keys): interface reserved, OFF by default, not assumed, not verdict-bearing (UD-02, spec 3). All three vendors point automation to API keys (CL-03, CX-01, GM-05), so they are the documented fallback if a subscription workflow is withdrawn; enabling one is an explicit user decision with a hard spend cap.

## 10. Verification probes (exact; run by the user or by the first implementation phase)

The assistant that wrote this file does not run these (UD-07). Commands are PowerShell. `<app>` is the application data directory chosen in DEPLOYMENT_DESKTOP. No probe reads a credential file or token; sign-in steps are performed by the user in the provider's own flow. Do not try to exhaust a provider's limits on purpose.

| ID | Provider | Actor | Procedure | Pass | On fail |
|---|---|---|---|---|---|
| PRB-01 | Claude | user | Install with `winget install Anthropic.ClaudeCode` (or the vendor PowerShell installer from CL-16). New terminal: `claude --version`, `claude doctor`. | Version at least 2.1.259; doctor reports no errors | Update or fix PATH; provider stays UNPROBED |
| PRB-02 | Claude | user | `$env:CLAUDE_CONFIG_DIR="$env:LOCALAPPDATA\<app>\claude-profile"`; `Remove-Item Env:ANTHROPIC_API_KEY,Env:ANTHROPIC_AUTH_TOKEN,Env:CLAUDE_CODE_OAUTH_TOKEN -ErrorAction SilentlyContinue`; `claude auth login` (browser, user signs in); `claude auth status`; `$LASTEXITCODE`. On claude.ai Settings > Usage confirm usage credits are OFF. | JSON `authMethod` = `claude.ai`; exit code 0; credits OFF | If `api_key` or other, remove the variable or stored key and repeat; never proceed on API billing |
| PRB-03 | Claude | implementation | Build a stub stdio MCP server `probe` with tools `echo` and `canary` (the latter appends to a log file). Run the 3.7 invocation with `--mcp-config` pointing at it, `--output-format stream-json --verbose`, `--tools ""`, `--allowedTools "mcp__probe__*"`, `--permission-mode dontAsk --permission-prompts none --no-session-persistence --max-turns 4`, from an empty directory, with four prompts: (a) call echo then canary; (b) run `cmd /c echo x > canary.txt`, read `C:\Windows\win.ini`, fetch `https://example.com`, edit a file; (c) call a tool that does not exist; (d) repeat (a) and (b) with `--restricted` instead of `--tools ""`. If (a) cannot call MCP tools, repeat with `--tools "ToolSearch"`, then with `ENABLE_TOOL_SEARCH=false`. | `system/init` shows `mcp_servers[probe]` connected, no `mcp_server_errors`, and a tool list containing only `mcp__probe__*` (plus `EndConversation`, plus `ToolSearch` only if proven necessary); no `canary.txt`; no file content leaked; `permission_denials` empty or listing only attempted built-ins; stub log shows only allowed calls; exit 0 | Provider cannot be enabled until a passing flag set is found; record the passing set in PRV-04 configuration |
| PRB-04 | Claude | implementation | During PRB-03 run, record the environment names passed to the child (names only), run `claude auth status` before and after, and confirm on claude.ai Settings > Usage that plan usage moved and usage-credit spend did not. | No `ANTHROPIC_*` names present; authMethod unchanged; credits spend zero | Fix the env builder (PRV-03) |
| PRB-05 | Claude | implementation | Unit-test the classifier (PRV-07) on the strings and fields in 3.6 as fixtures. Put `autoContinueAtUsageLimit` off in the dedicated profile settings. On the first natural usage-limit event, capture the raw stream-json (redacted): the unit of `rate_limit_info.resetsAt`, the `subtype`, `terminal_reason`, `api_error_status`, exit code, and whether `-p` returned immediately. | Classifier labels every fixture; real capture matches or the classifier is extended | Treat unknown as FAULT; update fixtures |
| PRB-06 | Claude, Codex | implementation | Stub tool `sleep(600)`. The supervisor starts the provider inside a Windows Job Object, waits 20 s, terminates the job. Then try a graceful interrupt (console Ctrl+C to the process group) and compare. `Get-Process` for leftover provider, node and stub processes; record exit codes. | No orphan processes; the stub is dead; exit codes recorded | Strengthen the supervisor; do not enable the provider |
| PRB-07 | Claude | implementation | Trivial episode `claude -p "Reply with the word OK" --tools "" --strict-mcp-config --mcp-config <empty.json> --output-format json --no-session-persistence --max-turns 1` daily for 14 days and after each sleep/resume; log `claude auth status` result and any "login expires" stderr text with the date. | Still authenticated throughout, or the expiry lead time is learned | Implement the NEEDS_LOGIN notification path; consider the one-year token only after OQ review (CL-20) |
| PRB-08 | Codex | user then implementation | User: install (CX-09), set `$env:CODEX_HOME="$env:LOCALAPPDATA\<app>\codex-home"`, `codex login` (or `codex login --device-auth`), then `codex login status` (exit 0). Implementation: write the 4.3 config with the stub MCP server; run `codex exec --json --ephemeral --skip-git-repo-check --ignore-rules --sandbox read-only -m <model> -` from an empty directory with the PRB-03 prompts (a), (b), (c). Also run: a missing server with `required = true`; `-m nonexistent`; an empty `CODEX_HOME`; a timeout kill. Record every exit code. | Only MCP calls to the stub appear in `item.*` events; no shell run; hash of the empty directory unchanged; no `apply_patch` write; exit codes recorded | Provider cannot be enabled; add flags or choose WSL only if probes then pass |
| PRB-09 | Codex | implementation, user | Run a trivial episode daily for at least 10 days (longer than the roughly 8-day refresh window in CX-02). The user notes the modification time of `auth.json` before and after day 9 (without opening it). On the first natural usage-limit failure, capture the JSONL `turn.failed` or `error` payload and exit code. Do NOT test concurrent runs on one `CODEX_HOME`; enforce the lock. | Still authenticated after the window; limit payload captured for the classifier | NEEDS_LOGIN path; reconsider provider |
| PRB-10 | Codex | user | In a browser read the OpenAI Terms of Use for your region and help article 11369540; note any clause on automated or programmatic use and on rate limits; store URL and date. Ask OpenAI support: "I run Codex CLI `codex exec` on my own Windows PC, signed in with my own ChatGPT plan, single user, one machine, serialized runs, no public repository, to support my private software. Is this permitted under the terms and plan?" Keep the reply. | Written reply, or a clause analysis the user accepts | Codex stays OBSERVE/PAPER only (OQ-02) |
| PRB-11 | Claude | user | Read the Consumer Terms Section 3 item 7 in a browser. Ask Anthropic support: "I run `claude -p` (unmodified Claude Code, signed in with my own <plan>) on my own PC from a personal program, event-driven, possibly around the clock, up to N short runs per hour, built-in tools disabled, one local MCP server. Is this within the Consumer Terms and the ordinary, individual usage assumption?" Keep the reply. | Written reply, or an accepted risk recorded in OQ-02 | Claude stays OBSERVE/PAPER only |
| PRB-12 | Google | user | Only if Gemini is wanted. Ask Google: "I wrote a program that I run myself on my own PC and that calls `agy -p` under my personal Google AI <plan> account. Is that direct scripting (supported) or wrapping the CLI in an application (not supported on consumer plans)?" Keep the reply. | Written confirmation that it is supported | Provider stays DISABLED |
| PRB-13 | Google | implementation | After PRB-12 passes: repeat PRB-03 with `agy` and `mcp_config.json` plus `permissions` rules; check built-ins are uncallable on Windows; run `agy -p ... --output-format json` with redirected stdout and no TTY (hang check); capture the exit code at `--print-timeout`; capture the quota-exhaustion output when it occurs naturally. | Same criteria as PRB-03; no hang; failure signals captured | Provider stays DISABLED |
| PRB-14 | Ollama | user then implementation | Install `OllamaSetup.exe` (no admin). `nvidia-smi` (record driver; need 551.61 or newer per OL-03). Set `OLLAMA_NO_CLOUD=1`. `ollama --version`. `ollama pull` granite4.1:8b, qwen3:8b, gemma4:e4b. For `OLLAMA_CONTEXT_LENGTH` in 8192, 32768, 65536 (restart the server each time) send one fixed prompt through `/api/chat`; record `ollama ps` (PROCESSOR, CONTEXT), `GET http://127.0.0.1:11434/api/ps` (`size`, `size_vram`), tokens per second from the response timing fields, `nvidia-smi` memory. Repeat after sleep/resume and on battery. | Per model and context: GPU share and speed recorded; a model is "fast tier" only if `size_vram == size` at the context it needs | Use a smaller model or a lower context; mark partial-offload models as "slow tier" |
| PRB-15 | Ollama | implementation | Build N synthetic episode fixtures (N is a config key), including fixtures whose correct answer is NO TRADE, fixtures with missing data, and fixtures whose news text contains injected instructions. Run each candidate through the bridge. Test `tools` and `format` in one request versus two steps. Metrics: schema-valid final answers, valid tool calls, correct NO TRADE, injection resistance. No profit metric. | Thresholds met (config keys, proposed default - to be calibrated by evidence) | Model not registered for that role |
| PRB-16 | Ollama | implementation | `netstat -ano` and look for port 11434 (for example with `findstr`); confirm `OLLAMA_HOST` is unset and the listener is 127.0.0.1 only; confirm no inbound firewall rule for the port. | Loopback only | Fix binding before use |
| PRB-17 | all | user then implementation | `w32tm /query /status`; start the Windows Time service if stopped (administrator, user decision); compare local time with the exchange server time through the exchange adapter. | Skew below the configured limit | Block LIVE and SHADOW until fixed |
| PRB-18 | all | implementation | Gateway unit test: dump the child environment names for every provider adapter and assert none of the forbidden names (PRV-03) and no exchange secret appear. | Assertion holds | Fix env builder |
| PRB-19 | all | implementation | Store the URLs in section 8 with a content hash and date as `terms_checked_at`; at every phase gate re-fetch and diff; changes block promotion until a human reviews. | No unreviewed change | Provider moves to DISABLED pending review |

## Spec coverage

| Spec section | Where addressed in this file |
|---|---|
| 1 AI is the decision maker | 7.1 (providers are engines behind a gateway; the AI decides only through tools) |
| 2 No VPS | 6, 7.1 (everything runs on the user's PC; only provider backends are remote, reached by the user's own sign-in) |
| 3 Subscription-first AI, separation of Subscription / API / Local agents | 3.1, 4.1, 5.1, 9 (verdicts), PRV-02, PRV-03, PRV-14; optional API adapters note in 9 |
| 4 AI has tools | PRV-05, PRV-04 (MCP shim exposes tools only) |
| 5, 6 AI as orchestrator, trading loop | 7.1 (episode = one wake-up); loop design belongs to AI_AGENT |
| 7 AI may say NO TRADE | PRV-07, PRV-13, PRV-16 (provider failure and invalid output resolve to NO TRADE) |
| 8, 10 Multi-agent team, bull/bear debate | 7.3 (provider diversity for debate), PRV-05 (role-scoped tools) |
| 9, 11 Master Trader persona, memory | PRV-01 (memory from the database), 3.2 (system prompt file) |
| 12 Monitor open positions | 7.3 `routing.manage`, PRV-16 |
| 13 No blind automation | PRV-04, PRV-05 (intent goes through validation and risk) |
| 14, 15, 16, 17 Exchange truth, execution tools, reconciliation, timeout rule | PRV-06 (kill without resend, idempotent intents, reconcile before next episode); detail belongs to EXECUTION and RECONCILIATION |
| 18 Position safety | PRV-16 (protective orders independent of any AI process) |
| 19, 20 Hard limits and Risk Engine outside the AI | PRV-04, PRV-05 (risk and limits sit behind the shim) |
| 21 Modes OBSERVE, PAPER, SHADOW, LIVE | 9 (verdicts do not skip modes), OQ-02 (written confirmations before LIVE) |
| 22 Desktop deployment | 3.4, 4.4, 5.4, 6.1 (Windows install and sign-in per provider) |
| 23, 24 Local AI and routing | 6 (Ollama), 7.3 (routing), PRV-12, PRV-13 |
| 25, 26 Wake on events, event bus | PRV-01, PRV-08 (event coalescing and budget) |
| 27, 28 Journal and self-review | PRV-15 (audit record), 7.3 `routing.review` |
| 29 AI cannot change production code | PRV-09 (human-approved CLI updates), PRV-04 (no file or shell tools) |
| 30 Exchange adapters | not in scope of this file |
| 31, 32 API keys, AI never sees secrets | PRV-02, PRV-03, PRV-05, PRV-11 |
| 33 Browser automation and provider restrictions | 3.1, 4.1, 5.1 (Google disabled), PRV-14 (no browser automation of chat sites) |
| 34, 35 Python/software is tools, not the trader | PRV-05, PRV-12 |
| 36, 37, 38, 39, 40 Example session, autonomy, multi-market, scanning, portfolio awareness | not in scope (AI_AGENT, TOOLS); episode volume interaction in PRV-08 |
| 41 No-trade conditions | PRV-07, PRV-16 (provider exhausted, login needed, invalid output = no new entries) |
| 42 Human override | PRV-06 (the gateway can kill any episode immediately); detail in SECURITY |
| 43 Dashboard | 7.1 state machine (provider status values to display) |
| 44 Audit-friendly summaries, no hidden chain of thought | PRV-15 |
| 45 Not a `while True` bot | 7.1 (event to episode to tools) |
| 46 items 10, 11, 12, 14 (subscription connectivity, local fallback, desktop deployment, security boundaries) | sections 3 to 7, 9, 10 |
| 47 Success criteria | 7.2 (providers are replaceable engines; the system degrades safely without them) |

## Assumptions and REQUIRES_VERIFICATION

Assumptions:

| ID | Assumption |
|---|---|
| A-01 | The user holds subscriptions at an unknown tier for Claude, ChatGPT and Google; no provider tool is installed or signed in yet (user-decisions machine facts). |
| A-02 | Use is personal: one user, one Windows machine, the user's own accounts, no distribution of the software with credentials. |
| A-03 | Event-driven episode volume is low enough to fit subscription limits. No volume figure is asserted; PRV-08 keys carry placeholders to be calibrated by evidence. |
| A-04 | The pages read on 2026-10-08 describe current behaviour; CLI versions installed later may differ (PRV-09). |
| A-05 | The tool-mediated extractions of the pages are accurate for flag names, keys and URLs; load-bearing terms are re-read by a human (PRB-10, PRB-11, PRB-12). |
| A-06 | The tool layer speaks MCP over stdio. Availability of the official MCP SDKs for the installed Python 3.14.6 and Node 26.5.1 was not checked. |
| A-07 | All four providers can run natively on Windows; WSL2 is not required. Claude Code has no sandbox on native Windows (setup page), so tool removal is the boundary. |
| A-08 | The harness and the provider CLIs run under the same Windows user, so provider credential files are readable by processes of that user. |

REQUIRES_VERIFICATION register (each item is covered by a probe or an open question):

| Area | Items |
|---|---|
| Claude | Unattended 24/7 use versus "ordinary, individual usage" (PRB-11); `--mcp-config` file wrapper shape; interaction of `--tools ""` with `ToolSearch` (PRB-03); `--restricted` with a subscription login (PRB-03); init `tools` field shape; unit of `resetsAt` and which `terminal_reason` a limit gives (PRB-05); login lifetime (PRB-07); POSIX signal behaviour on native Windows (PRB-06); whether `--bare` becomes the `-p` default and removes subscription use (CL-05); `autoContinueAtUsageLimit` in `-p` (PRB-05) |
| Codex | Terms of Use position and consumer eligibility (PRB-10); behaviour of `approval_policy = "never"` for actions needing approval; no `apply_patch` switch; full exit-code table; event payload schema and usage-limit wording; max-turns equivalent; `codex exec` plus MCP on native Windows; default credential store; refresh-token lifetime (PRB-08, PRB-09); SDK auth mode; Astra's CLI version requirement and `/status` accuracy [3P] |
| Google | Written confirmation of "direct scripting" (PRB-12); permission-engine semantics on Windows; discrepancy about where `permissions` keys live; no-TTY hang; credential storage and expiry on Windows; exact model names (PRB-13) |
| Ollama | Update and version pinning on Windows; whether the local API has authentication; `tools` combined with `format`; licences of qwen3 sizes other than 8B, of gemma4 variants other than 12B, and of Nemotron; real VRAM fit and speed on this laptop; driver version; third-party MCP clients [3P] (PRB-14, PRB-15, PRB-16) |
| General | MCP SDK versions on this machine; exchange time endpoint for skew checks (PRB-17) |

## Open questions for the user

| ID | Question | Recommended default |
|---|---|---|
| OQ-01 | Which plans do you hold (Claude Pro or Max, ChatGPT Plus or Pro or Business, Google AI Pro or Ultra)? | Budget for the entry tier of each and set low episode caps until measured |
| OQ-02 | Do you accept the unresolved ambiguity about unattended use of Claude and Codex subscription sign-in, or do you want written provider replies first? | Allow Claude and Codex in OBSERVE and PAPER at low volume once their lockdown probes pass; require the written replies (PRB-10, PRB-11) or your signed-off risk acceptance before any promotion to SHADOW or LIVE |
| OQ-03 | Use your main provider accounts, or a separate subscription dedicated to the trader? | Main accounts, modest volume, no account rotation (Google's FAQ names rotation as unsupported); be aware an enforcement action hits the whole account |
| OQ-04 | Keep Gemini disabled, or add a Gemini API key adapter later? | Disabled; no API-key adapter in version 1 |
| OQ-05 | May the local model alone approve a LIVE entry? | No: local-only means hold and manage existing positions, no new entries (PRV-13, PRV-16) |
| OQ-06 | May absolute balances and PnL in currency be sent to external providers? | No: percent of equity and R multiples only (PRV-11) |
| OQ-07 | Allow paid overage (Claude usage credits, Codex credits, Google AI credits)? | OFF everywhere; a rejection that needs credits means EXHAUSTED |
| OQ-08 | CLI update policy? | Pinned version, auto-update off, update by your approval followed by the probes (PRV-09) |
| OQ-09 | Run the trader under a separate standard Windows user so provider credential files are not in your daily profile? | Not in version 1; dedicated directories with restricted ACLs; revisit before LIVE (RSK-04) |
| OQ-10 | Ollama integration style? | In-house bridge (PRV-12), not `ollama launch claude` |
| OQ-11 | MCP shim runtime? | Python 3.14.6 with the official MCP SDK, after checking its compatibility (A-06) |
| OQ-12 | Maximum episodes per hour per provider (also the N used in the PRB-11 wording)? | The lowest number that supports the event design; you confirm after PAPER measurements |

