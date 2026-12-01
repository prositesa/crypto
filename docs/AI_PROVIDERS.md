# AI_PROVIDERS - Provider layer, Provider Manager, router, performance learning

> **Current runtime placement (user amendment, 2026-10-15; reaffirmed 2026-10-25):** the complete product runs on Linux in the CCR2116 router containers; the laptop is for development, builds, Linux tests, synchronization and browser access only. Windows stores, process controls, logon and laptop uptime are not product requirements. See [rules precedence](spec/RULES-PRECEDENCE.md) and [current architecture](ARCHITECTURE.md). Original dated platform measurements and answers remain historical references; they do not establish Linux implementation or deployment. The actual legacy CLI vault dependency is tracked as OPEN in HANDOFF until the Linux replacement passes.


Document ID: AP. Date: 2026-10-08. Phase 1 of 20 (M§84): architecture only. Amended 2026-10-09 to the user's recorded answers (`spec/readme-answers.md`, RD-Q-nn): every changed passage is labelled USER DEPARTURE 2026-10-09 or names the answer row; the list is "Amendments 2026-10-09" at the end. Amended 2026-11-26 to the user's decisions of that day; the list is "Amendments 2026-11-26" at the end. Owns M§3-M§5, M§8, M§9, M§48, M§67-M§70, M§72, M§80, the provider-reliability part of M§71, and A§3, A§23, A§24, A§33. Vocabulary: GLOSSARY.md (GL). Facts: research/providers.md. Tags: [V] VERIFIED (official pages read 2026-10-08, mostly via a summarising fetch tool), [V2] VERIFIED by a re-read on 2026-10-09 through the same kind of tool (an extract: a human re-reads the exact wording before a decision depends on it), [R] REQUIRES_VERIFICATION, [3P] third-party. Every threshold is a configuration key, "proposed default - to be calibrated by evidence". No profit claim or performance figure (M§83).

## 1. Decisions

| ID | Decision |
|---|---|
| AP-01 | A provider is a plugin behind one stable interface; engines see only `AIRequest` and `AIResponse` (M§68, M§69). |
| AP-02 | Connectors are the official CLIs run unmodified and the local endpoint. The Gateway never touches a provider credential, offers no sign-in, automates no browser, bypasses no CAPTCHA, MFA or limit (M§4, A§33, PRV-02). |
| AP-03 | One episode is one stateless invocation; provider state comes from probes and outcomes, and exit code 0 is never proof (PRV-01, PRV-07). |
| AP-04 | Routing is CONFIG by default; AUTO is deterministic code over labelled evidence (R-01..R-12), never an AI. Providers are ranked on machine-labelled claims, never on trade PnL. No AI touches `routing.*`, `router.*`, `budget.*`. |
| AP-05 | Quota is a budget (all-or-nothing admission, user reserve never spent, overage OFF). Provider loss never yields an invented decision: failover chain, then AAL, then NO_TRADE (M§54, M§67). |
| AP-06 | Plugin and CLI changes are human-approved maintenance (A§29). No silent model substitution: CLI fallback models are unused; an unknown model (for example `gpt-5.5` after its Codex retirement on 2026-10-14 [V CX-14]) is `PROV.MODEL_NOT_FOUND`. |
| AP-38 to AP-43 | Added by the review round, defined where they apply: AP-38 concurrency slots and preemption (11), AP-39 family separation (8), AP-40 provider rules gate (6.6; void since 2026-10-10, RULES-PRECEDENCE), AP-41 Claude invocation contract (6.1), AP-42 throttle versus exhaustion and reset parsing (6.1), AP-43 staged AUTO gate (9.3). |

## 2. Component view

`ProvMgr`, `Router`, `Budget`, `ProvPerf` run in `core`; `Gateway` and plugins in `harness`, with no exchange key (GL 2.2).

```mermaid
flowchart LR
  SCH["Scheduler: cycle plan"] --> BUD["Budget: admit cycle"]
  BUD --> RTR["Router: provider_chain"]
  RTR --> GW["Gateway in harness"]
  GW --> PLG["providers/claude, chatgpt, gemini, grok and kimi (planned, Phase 8), local, future"]
  PLG --> EXT["Provider CLI or Ollama"]
  GW -->|"AIResponse or classified failure"| SCH
  SCH -->|"cancel a lower class episode for a P0 or P1 slot, AP-38"| GW
  GW -->|"outcome, latency, usage"| PM["ProvMgr: states, health"]
  GW -->|"validated claims"| PP["ProvPerf: cells, calibration"]
  GW -->|"charge"| BUD
  RG["Rules register and terms chip, 6.6"] -->|"chip status, information only"| PM
  PM -->|"PROVIDER_STATE_CHANGED"| SYS["Sys: AAL"]
  PM --> RTR
  PP --> RTR
  SYS --> SCH
```

## 3. Provider abstraction and plugin system (M§3, M§68)

Modules: `providers/chatgpt` (`codex_cli`, reserved `openai_api`), `providers/claude` (`claude_cli`, `anthropic_api`), `providers/gemini` (`agy_cli`, `gemini_api`), `providers/grok` (`grok_cli`; PLANNED for Phase 8, GROK-P8-20261109, 6.7), `providers/kimi` (`kimi_cli`; PLANNED for Phase 8, KIMI-P8-20261109, 6.8), `providers/local` (`ollama`); a new directory is a `FutureAIProvider`.

```toml
# providers/<name>/manifest.toml, beside provider.py, classifier.py, fixtures/, README.md
plugin_api = 1
provider_id = "claude_cli"
family = "claude"
channel = "SUBSCRIPTION"     # SUBSCRIPTION | API | LOCAL: the three agent kinds of A§3
forms = ["A", "T"]
min_version = "2.1.259"
env_allow = []               # extra variable NAMES, never secrets
```

```python
class AIProviderPlugin(Protocol):
    manifest: ProviderManifest
    async def probe(self, ctx: ProbeContext) -> ProbeReport: ...      # version, auth status, lockdown, trivial episode
    async def list_models(self) -> list[ModelInfo]: ...                # id, tier FAST|STANDARD|STRONG, context, effort
    async def run_episode(self, req: AIRequest, env: EpisodeEnv) -> RawEpisodeResult: ...
    def classify(self, raw: RawEpisodeResult) -> Classified: ...      # pure: outcome, reason, reset_at, usage hint
    def tool_inventory(self, raw: RawEpisodeResult) -> list[str]: ... # lockdown assertion input
    async def cancel(self, episode_id: str) -> None: ...              # kills the process tree
```

Registration is configuration-driven: at start `Gateway` scans `providers/*/manifest.toml`; `ProvMgr` registers each valid `provider_id` as DISABLED; `provider.<provider_id>.*` (class H, written `<id>` below) enables it and holds models, CLI path, version pin, profile directory, `terms_checked_at`.

| ID | Contract rule | Basis |
|---|---|---|
| AP-07 | No credential files, keyring entries or OAuth endpoints; documented status commands only. | PRV-02 |
| AP-08 | Child environments come only from `EnvBuilder` (allow-list, forbidden names asserted absent and required values asserted present per episode: AP-41); a SUBSCRIPTION plugin that finds API-key auth refuses the episode. | PRV-03 |
| AP-09 | Processes start only through `env.supervisor` (Linux IMAGE/supervisor lifecycle, wall-clock limit, confirmed tree termination); a kill resends nothing, write tools report `UNKNOWN_OUTCOME`. | PRV-06 |
| AP-10 | `classify` and `tool_inventory` are pure, tested on redacted recorded fixtures; unknown output is FAULT. | PRV-07 |
| AP-11 | The plugin returns raw material; `Gateway` validates, asserts the tool inventory against `tool_profile`, builds the `AIResponse`, writes the audit record. | PRV-15 |
| AP-12 | A plugin has no exchange, database or other network access. | D-01 |
| AP-13 | `plugin_api` is a major version; an unsupported major or invalid manifest is not registered (`SYS.CONFIG_INVALID`). | M§68 |

New provider: add the directory, implement the interface, record fixtures, pass the conformance kit (env scrub, classifier fixtures, extra-tool rejection, no orphan after kill, invalid output, API-key auth refused), record `terms_checked_at`, pass the probes, obtain human approval. Engines are untouched: they see only `AIRequest`, `AIResponse` and closed enums.

## 4. Provider-agnostic message format (M§69)

| `AIRequest` field | Rule |
|---|---|
| `request_id`, `episode_id`, `cycle_id` | `req_`, `epi_`, `cyc_` + ULID |
| `role`, `lens`, `form` | GL 2.6 enums; `form` is `A` (no tools) or `T` (tool session) |
| `task_type`, `output_schema_id` | closed set (9.1); schema owned by TOOLS.md |
| `purpose`, `paired_group_id` | `DECISION`, `PAIRED_SHADOW` (recorded, never acted on), `PROBE`; group links answers to one pack hash |
| `evidence_pack_ref`, `evidence_pack_hash`, `instructions_version`, `tool_profile` | pack required for Form A; prompt bundle version; Form T tool-list name and hash |
| `limits` | `{max_turns, max_tool_calls, wall_clock_s}` from `episode.*` |
| `provider_chain` | ordered `provider_id/model`, plus `routing {source, cell_ids}` |
| `privacy_class`, `deadline_utc_ns` | `EXTERNAL_RELATIVE` (default), `EXTERNAL_ABSOLUTE` (only if `privacy.external_absolute_values`), `LOCAL`; absolute deadline. Confirmed by the user 2026-10-09 (RD-Q-21, default adopted): Claude and ChatGPT receive only fractions of equity and R multiples, `privacy.external_absolute_values` stays false, and the local model may see absolute equity |

| `AIResponse` field | Rule |
|---|---|
| `response_id`, `request_id` | `rsp_` + ULID; echo |
| `provider_id`, `model`, `model_reported`, `cli_version` | configured model; the model the CLI reports, if it does [R] |
| `auth_method_class` | `SUBSCRIPTION`, `API_KEY`, `LOCAL`, `UNKNOWN` |
| `episode_outcome`, `reason_codes` | GL 2.5 enum; `PROV.*` |
| `output`, `usage` | validated object else null; `{latency_ms, tokens_in, tokens_out, budget_weight, budget_share}`, tokens null if unreported |
| `tool_call_log_ref`, `audit_ref` | ids |

| ID | Rule |
|---|---|
| AP-14 | `output` is a JSON object under `output_schema_id`; anything else gives null plus `PROV.INVALID_OUTPUT`. Free text never drives an action (INV-11). |
| AP-15 | Validation: size cap, parse, JSON Schema, grounding (cited refs exist, key numbers match the pack: INV-18). Failure gives `PROV.INVALID_OUTPUT` or `PROV.UNGROUNDED_OUTPUT`; one repair attempt (charged), then NO_TRADE for the role. |
| AP-16 | Hidden reasoning is not stored (A§44); stored: validated output, hashes of bundle and raw output, tool-call log, classifier fields. A response after `deadline_utc_ns` is dropped by `Scheduler`. |

## 5. Provider Manager (M§5)

`ProvMgr` consumes probe reports and episode outcomes from `Gateway`; it launches nothing and signs in to nothing.

| Duty | Mechanism |
|---|---|
| Register, enable, disable | Manifest scan; `provider.<id>.enabled`. The system may disable on a terms change (PRB-19, `PROV.TERMS_BLOCKED`); only the human re-enables (O-02). Scheduled use of a subscription provider also needs its terms gate OPEN (AP-40, 6.6). ALIGNED 2026-10-29: both terms rules are void as product gates (RULES-PRECEDENCE, 2026-10-10: AP-40 and the PRB-nn plan); under the user's amendment of M§4 and M§80 (2026-10-15) a terms change updates the provider's chip and gates nothing, and enabling stays the user's explicit act |
| Test connectivity, authenticate | Status probe, no quota; a trivial episode only on explicit user click. Verify the login the user made in the provider's own flow, guide when missing; no automated login, MFA or CAPTCHA handling |
| Monitor | Series from `prov_episode`: availability, limit events, errors, latency, usage. Cost: plan consumption (`budget_weight`, `budget_share`) for subscriptions, since a CLI's dollar figure is only an estimate [V providers.md 3.2]; a currency estimate against `spend_cap` for API adapters |
| Models, tasks | `provider.<id>.models` (tier, effort); `routing.<ROLE>` names provider and tier; a startup check confirms each model exists |
| Health score | 0..1, tie-break only (GL 2.5): `state_gate * (w_success * s + w_latency * l)`; `s` weighted success over `ai.health.window_episodes`; `l` = 1 - p50 / `ai.health.latency_ref_ms`, clipped; `state_gate` 1 READY, 0.5 WARN, else 0 |

```mermaid
stateDiagram-v2
  [*] --> DISABLED
  DISABLED --> UNPROBED: user enables
  UNPROBED --> READY: all probes pass
  UNPROBED --> NEEDS_LOGIN: no valid login
  UNPROBED --> UNPROBED: probe failed, reason kept
  READY --> WARN: soft limit signal
  WARN --> READY: warning cleared
  READY --> EXHAUSTED: limit rejected
  WARN --> EXHAUSTED: limit rejected
  EXHAUSTED --> READY: reset reached and canary OK
  READY --> NEEDS_LOGIN: auth failure
  EXHAUSTED --> NEEDS_LOGIN: auth failure
  NEEDS_LOGIN --> UNPROBED: user signed in
  READY --> FAULTED: repeated unknown failures
  FAULTED --> UNPROBED: cool down elapsed
  READY --> UNPROBED: CLI changed or lockdown violation
  READY --> DISABLED: user or policy
```

| State | M§80 display | Rules |
|---|---|---|
| DISABLED | UNAVAILABLE (POLICY or USER) | Reachable from every state; default for new and blocked providers |
| UNPROBED | UNAVAILABLE (NOT_VERIFIED) | A failed probe keeps this state with its id (refines providers.md 7.1). New CLI version or flags need full probes, a re-login the auth probe only (PRV-09). A closed terms gate (AP-40) also kept this state, reason `PROV.TERMS_BLOCKED`, detail "terms gate closed", with only user-clicked probe episodes running; ALIGNED 2026-10-29: void with AP-40 since 2026-10-10 (RULES-PRECEDENCE), so no terms status keeps a provider here |
| READY, WARN | CONNECTED (WARN adds a limit-warning flag) | WARN serves P0 and P1, otherwise only when nothing else is READY |
| EXHAUSTED | RATE_LIMITED | Ends at `resetsAt` or the parsed reset time, else exponential backoff to `provider.<id>.backoff_ceiling_s`. The next admitted lowest-priority episode is the canary (no synthetic probing); failure lengthens the backoff |
| NEEDS_LOGIN | AUTH_REQUIRED | User action only; no retry |
| FAULTED | ERROR | After `ai.health.fault_threshold` consecutive unclassified failures; cool-down `provider.<id>.cooldown_s` |

Every transition writes `prov_state_log` and publishes `PROVIDER_STATE_CHANGED`; `Sys` recomputes the AAL (GL 2.4); `Notify` alerts on non-READY states and AAL downgrades (M§82). `ProvMgr` exports the count of distinct READY families, the "loss of provider diversity" input of `Promo`.

## 6. Provider chapters (M§4, A§3, A§33)

M§4 mechanisms used: official login and agent interface through the CLI (`claude -p`, `codex exec`), local endpoint (`ollama`), official API (reserved, 6.5). Official desktop/browser integration: none evaluated [R]; browser automation of chat sites is forbidden (D-34).

ALIGNED 2026-10-29 (phases 7 and 8). Since 2026-10-10 the PRB-nn probe plan, provider-specific lockdown probes, soak requirements and the terms gate AP-40 are not product gates (`spec/RULES-PRECEDENCE.md`). An `[R PRB-nn]` tag below names a fact that is still REQUIRES_VERIFICATION and the procedure first written to settle it; such facts are now settled by the brain plan's captures (O2, B5), tests (B6) and the canary, and none of them blocks a provider. The vendor terms facts in this section and in 6.6 are information: the portal shows them as each provider's terms chip beside its Enable switch (`trader_domain.brain_catalog.TERMS_REGISTER`), and enabling is the user's explicit act under his amendment of M§4 and M§80 (2026-10-15).

### 6.1 Claude: `claude_cli` (`providers/claude`) - ENABLE_WITH_CAVEATS

| Aspect | Content |
|---|---|
| Basis | `claude -p` usage draws from plan limits [V CL-01]; an end user may sign in to the unmodified binary [V CL-03]. Limits assume ordinary individual usage, product builders are pointed to API keys, unattended 24/7 use is unaddressed, enforcement may be unannounced [V CL-03]. Consumer Terms bar automated access except through an API key or where Anthropic explicitly permits it [V CL-04, V2]; they also bar relying on the service to buy or sell securities and similar products, and the Usage Policy treats a personalized buy, sell, hold or allocate recommendation as high-risk finance use that a qualified person must meaningfully review before it is used in a decision [V2 extracts; reach to own-account digital-asset trading R PRB-20]. Register: 6.6 (information, not a gate; the Claude Pro and Max chip is NOT_ALLOWED, Consumer Terms s.3, `trader_domain.brain_catalog`). Personal single-user use only |
| Forms | Flag set of providers.md 3.7. Both forms: `--tools ""`, `--strict-mcp-config` (Form A with an empty `--mcp-config`), `--json-schema`, `--permission-mode dontAsk --permission-prompts none`, `--no-session-persistence`, `--output-format stream-json --verbose`: the init report and `rate_limit_event` exist only in stream-json [V providers.md 3.6], so Form A uses it too (AP-41, AP-42). Form A adds `--max-turns 1`; Form T adds `--mcp-config`, `--allowedTools "mcp__trader__*"` and the role turn bound. Flags [V]; the combination and `ToolSearch` interaction [R PRB-03]; whether a schema-constrained final answer fits `--max-turns 1` and whether the stream-json `result` carries `structured_output` [R PRB-03a]. `--bare` is unusable on a subscription [V CL-05]. No `--fallback-model`, `autoContinueAtUsageLimit` off |
| Environment, settings, init assertion (AP-41) | `EnvBuilder` (AP-08) starts from an empty allow-list, sets required values and asserts the forbidden names (PRV-03: API-key and OAuth-token variables, `CLAUDE_CODE_USE_*`). Required: dedicated `CLAUDE_CONFIG_DIR`, empty cwd; `ENABLE_CLAUDEAI_MCP_SERVERS=false`; `CLAUDE_CODE_MAX_RETRIES` = `provider.claude_cli.max_retries` (documented default 10, capped at 15 as of v2.1.186 [V2 env-vars page]); `CLAUDE_CODE_RETRY_WATCHDOG` never set, since it lifts the cap and an episode would wait through outages instead of failing fast (PRV-07). `--settings '{"disableClaudeAiConnectors":true,"disableAllHooks":true}'` [V2 mcp page for the connector switch and the variable; V CL-12 for hooks] and `--setting-sources` reduced to the managed scope (an empty value accepted? [R PRB-03]). Reason: under the claude.ai login this design requires, Claude Code fetches the connectors of the user's claude.ai account automatically, such as mail, calendar or file stores if the account has them; the page lists terminal and Agent SDK sessions among the fetching paths and does not say that `-p` or `--strict-mcp-config` excludes them; the setting or the variable does, and `--mcp-config` servers are unaffected [V2 code.claude.com/docs/en/mcp]. Left on, every episode, NEWS_ANALYST (untrusted text) included, would see that tool surface behind `ToolSearch` (CL-14; M§56, M§57). Init assertion: `mcp_servers` equals exactly [trader] (Form T) or empty (Form A) and `tools` is a subset of the `tool_profile`; deferred MCP tools may be absent from `tools`, so `mcp_servers` is the primary check [R PRB-03]. Any other entry, a connector included, is `PROV.LOCKDOWN_VIOLATION`; the remedy is the setting, never an allow-list entry for a connector |
| Auth, signals, gates | `claude auth status` must show `authMethod` `claude.ai` [V CL-17]; an expired login halts unattended runs [V CL-19], lifetime [R; the 14-day soak PRB-07 is void, and an expiry is seen through the "Login expired" texts of the classifier (B5) and the status probe and canary (B6)]; minimum version 2.1.259 [V]; the original native-Windows sandbox observation [V RT CLI-11] is historical; current Linux execution requires the reviewed IMAGE boundary as well as tool restrictions. Signals (AP-42): final `result` (`subtype`, `is_error`, `terminal_reason`, `structured_output`), `rate_limit_event` (`allowed_warning` gives WARN, `rejected` gives EXHAUSTED), `errorCode credits_required` (EXHAUSTED), `system/api_retry`, then strings [V providers.md 3.6]; `resetsAt` unit [R PRB-05]. Throttle: a wall-clock kill whose stream shows `api_retry` with status 429 or 529 and no answer is EXHAUSTED with `throttle_kind` SERVER, exponential backoff, and does not count toward `ai.health.fault_threshold`; other TIMEOUTs keep the FAULT path. Reset text such as "resets 3:45pm" is a local time or weekday and time without date or zone [V errors page], so it is a fallback only when `resetsAt` is missing: resolve it with the machine's local time-zone rules (daylight saving included) to the next matching instant, and ignore it when past or beyond `provider.<id>.reset_parse_max_h`, using exponential backoff instead. Gates (2026-10-09 wording): PRB-01..07 and PRB-03a; terms gate (6.6): PRB-11 and PRB-20, or a recorded risk acceptance, before the first scheduled episode (USER DEPARTURE 2026-10-09, RD-Q-22: the user chose the acceptance from the start; PRB-11 and PRB-20 are optional). ALIGNED 2026-10-29: VOID as product gates since 2026-10-10 (RULES-PRECEDENCE: the PRB-nn plan, provider-specific lockdown probes and AP-40); `claude_cli` waits for no PRB-nn probe, vendor reply or recorded acceptance; it becomes READY after the official sign-in through `claude auth login` relayed by the portal, the status probe and one canary (brain plan B6); its health then follows the status probe and the canary, the lockdown is a tested property of the shipped argv and environment (B6), and Phase 7 closes on the acceptance of ARCHITECTURE AR-P-07. Plan held: Max, 5x or 20x, recorded in setup (RD-Q-25; section 11) |

### 6.2 ChatGPT: `codex_cli` (`providers/chatgpt`) - ENABLE_WITH_CAVEATS

| Aspect | Content |
|---|---|
| Basis | ChatGPT-managed auth for `codex exec` is documented as an advanced path for trusted private runners, API key being the default [V CX-01, CX-02]. Consumer eligibility and Terms of Use are not established; the terms pages returned HTTP 403 on 2026-10-08, and so did the usage-policies page on 2026-10-09 [V2], so OpenAI's terms and usage policies, including any financial-use clause, are unread [R CX-04, PRB-10, PRB-20]. The verdict stays ENABLE_WITH_CAVEATS because a first-party page describes the workflow (Gemini has an explicit non-support statement, GM-05), but scheduled use stays closed by default until the terms are read and a reply or a recorded acceptance exists (AP-40, 6.6) |
| Forms | `codex exec --json --ephemeral --sandbox read-only --output-schema`, empty cwd, dedicated `CODEX_HOME`, shell and web search disabled by config (providers.md 4.3); `cli_auth_credentials_store = "file"` pinned in that `config.toml` and passed with `-c` on every invocation so the login stays in `CODEX_HOME`, checked as a step of PRB-08 (SC-D12, SC-R01; `-c` precedence remains R, SC-RV-16; the Windows-default-store question is historical and does not select a Linux credential backend). Form T: `[mcp_servers.trader]` with `enabled_tools`, `required=true`; Form A: no MCP server [V keys]. No documented switch removes `apply_patch`, so `Gateway` asserts from the JSONL events that only `trader` calls occurred [V gap; R PRB-08] |
| Login | One machine and one serialized stream per login state [V CX-02]: `max_parallel` 1, per-provider lock, `auth.json` never copied. `codex login status` exit 0 means credentials exist, not validity [V CX-11]. Refresh is attempted when `last_refresh` is over about 8 days old [V CX-02]; a runtime host or provider session unavailable longer may drop to NEEDS_LOGIN [R CX-12, PRB-09] |
| Signals, gates | `turn.failed`, `error`, non-zero exit; limit wording uncaptured [R PRB-09]; unknown is FAULT, persistent 401 is NEEDS_LOGIN; `/status` is unreliable in user reports [3P CX-15], never a gate. Gates PRB-06, PRB-08, PRB-09; terms gate (6.6): PRB-10 and PRB-20, or a recorded risk acceptance, before the first scheduled episode (USER DEPARTURE 2026-10-09, RD-Q-22: the user chose the acceptance from the start, but the acceptance is refused until the user has read OpenAI's terms, PRB-10; PRB-20 and the written ask are optional). Plan held: Plus, recorded in setup (RD-Q-25; section 11) |

### 6.3 Gemini: `agy_cli` (`providers/gemini`) - connected by the user's decision (research verdict 2026-10-09: DISABLE_UNTIL_VERIFIED)

Gemini CLI stopped serving Google AI Pro, Ultra and free individual accounts on 2026-06-18 [V extract GM-01, GM-02]. In Antigravity, headless `agy -p` is for direct scripting but wrapping `agy` inside other applications is "not supported under consumer plans" [V extract GM-05], third-party access can mean suspension [V extract GM-04], and no way to remove built-in tools or read quota is documented [V GM-07]. The user's program is plausibly an "application", so the conservative reading is unsupported (M§4: never fake support). Re-checked on 2026-10-26 (`trader_domain.brain_catalog`): official Google agy supports account sign-in and direct headless scripts, and the current FAQ says wrapping agy in third-party applications is unsupported on consumer plans; the terms chip of every consumer Gemini plan (Free, AI Plus, AI Pro, AI Ultra) is therefore NOT_ALLOWED, a vendor-support fact.

ALIGNED 2026-10-29. These facts are information, not a gate. The user's amendment of M§4 and M§80 (2026-10-15, RULES-PRECEDENCE: "connect them all ... I am responsible") connects every provider with an official sign-in whatever its terms say, and his decision of 2026-10-23 (`spec/gemini-priority-2026-10-23.md`) removed the DISABLED state and asked for the real adapter, harness integration, isolation, tests and enablement, with no permanent stub. So:

- Current state: `agy_cli` is a real provider. Its spec, parsers and fixtures (brain plan B5) and the bounded pre-call module `providers/gemini` (B6: account-directory metadata checks, auto-update off in the child environment, and the agy settings merge-write as pure transformations) are on main; the privileged execution path (`attestd` and the IMAGE spawn helper, brain AMENDMENT 6) that applies the settings and launches agy, the PTY paste-code sign-in relay, the canary, the portal tile and the router rollout (B6, B10 to B12) are still to be built. agy documents no status command, so the canary is its only health check (`brain_specs`).
- Enabling: the portal shows the NOT_ALLOWED chip beside the Enable switch; enabling is the user's explicit act, journaled with the chip shown (brain plan B7); no account rotation [V GM-05]. PRB-12 (written confirmation from Google) stays available if the build needs it and is not required (2026-10-23); PRB-13 is void as a gate (RULES-PRECEDENCE).
- Gemini works with the other brains (readme-answers, 2026-10-15): our validator checks every answer, a schema-breaking answer gets at most one repair call (brain plan C24), a failed repair counts as an abstention for that round only, and the seat may fall back to the next brain for the role so the opportunity is not lost; the moderator decides after the debate rounds. Quorum one (AI-HEALTH-QUORUM-ONE-20261121, kept by PLAN-SIMPLIFY-P9-APPROVED-20261126; the safe box accepts it, PLAN-SIMPLIFY-P6-P7-P8-SI-APPROVED-20261126): when only one external brain is healthy, Gemini or another, it may fill the seats alone as separate attested calls; the local model never counts toward `ai_available`.
- USER DEPARTURE 2026-10-09 (RD-Q-24, DEP-04), SUPERSEDED on 2026-10-15 and 2026-10-23: the user had accepted v1 with Gemini DISABLED and had not requested PRB-12; the adapter interface was kept so a later phase could enable the slot after PRB-12, and no API-key adapter exists in v1 (OQ-AP-04). Its consequence "at most two external families can be READY" (AP-A5) no longer holds.

### 6.4 Local AI: `ollama` (`providers/local`) - ENABLE_WITH_CAVEATS

| Aspect | Content |
|---|---|
| Basis, forms | Local MIT software, no permission gate [V OL-01]; `127.0.0.1:11434`, `OLLAMA_NO_CLOUD=1` [V OL-01, OL-06]. Form A: `/api/chat` with `format` = JSON Schema, client-side validation [V OL-08]. Form T: in-house bridge (MCP client to the same shim, allow-listed tools, turn and time caps, one repair attempt: PRV-12); a tool loop then a constrained final call, since `tools` plus `format` in one request is unverified [R PRB-15] |
| Health, models | `GET /api/ps` reports `size` and `size_vram` [V OL-04]; design: equal means tier FAST, partial offload SLOW; re-check after resume; one parallel slot, 503 on a full queue, context set explicitly [V OL-05]. Registry entry per model (PRV-13); candidates and licences in providers.md 6.3, 6.4; fit is inference [R PRB-14] |
| Roles, signals | GL 2.6, D-33, `can_increase_risk=false`, never sole approver of a real entry. No quota, so never EXHAUSTED: refusal or 503 is FAULT. Gates PRB-14..16 |
| Models (PLAN-SIMPLIFY-P9-APPROVED-20261126; LOCAL-BRAINS-ADD-20261201) | Three local LLMs run under Ollama: the installed Qwen and Llama 3.2 3B (`llama3.2:3b`), and Gemma 4 E4B (Apache-2.0) added in Phase 8. Each is measured natively before it takes any role. One local LLM runs per role or cycle, and more than one votes in the same cycle only if the user asks for it later. A local LLM never counts toward `ai_available` and cannot alone approve a new real entry (AI-HEALTH-LOCAL-NOT-COUNTED-20261122, D-33). These models run on the router CPU (Cortex-A72); the memory budget is measured before any of them is enabled |

### 6.5 Official API adapters

`anthropic_api`, `openai_api`, `gemini_api`: interface only in v1, plugins with `channel = "API"`, DISABLED, never assumed (UD-02, A§3), never an automatic fallback for a subscription provider (RSK-09). Enabling needs an explicit user decision, a hard `provider.<id>.spend_cap` enforced by `Budget`, and a provider-secret location defined by SECURITY.md, since D-01 gives the harness no provider credential (OQ-AP-04). All three vendors point automation to API keys [V CL-03, CX-01, GM-05], so these are the documented path if a subscription workflow is withdrawn (RSK-01).

Claude alternative, by explicit user decision only (UD-02): Max and Team plans include monthly Claude Platform credits (Max 5x $100 and Max 20x $200 per month in the support article, amounts can change) that cover `claude -p` only when it runs with an API key from the linked Console organization; `claude -p` signed in with the plan draws plan limits instead [V CL-02, V2 re-read 2026-10-09]. This is the API-adapter route above: it uses the API-key exception of Consumer Terms (RG-01), but it does not change the Usage Policy or the financial-use questions (RG-02, RG-03; the Usage Policy is reported to apply to API use as well [R PRB-20]), and the terms that govern API-key use (Commercial Terms) were not read [R].

### 6.6 Provider rules register and the former terms gate (M§4, A§33)

The first research round assessed terms and limits, not usage policies. The register lists every rule found that bears on unattended, autonomous digital-asset trading through a subscription login, with what was and was not read. Its URLs are the input of PRB-19 (content hash and diff) and its status is shown in the GO LIVE package.

| ID | Rule (paraphrase) | Source | Status | Bears on |
|---|---|---|---|---|
| RG-01 | Automated or non-human access to the consumer service is barred, except through an Anthropic API key or where Anthropic explicitly permits it | Consumer Terms s3 item 7, anthropic.com/legal/consumer-terms (effective 2025-10-08) | [V CL-04; V2] | `claude_cli` scheduled use |
| RG-02 | Relying on the service, its outputs or its actions to buy or sell securities, or to give or receive advice on them, is barred; the extract says the same for commodities, derivatives and other financial products, and that Anthropic is not a broker-dealer or investment adviser | Consumer Terms s3 item 9 (item number and scope from a summarising tool) | [V2 extract]; whether digital assets and perpetual futures fall inside those words [R PRB-20] | `claude_cli`: FINAL_DECISION, POSITION_MANAGER, RISK_GOVERNOR |
| RG-03 | Usage Policy, high-risk AI recommendations: a personalized recommendation to buy, sell, hold or allocate among specific investment products is a high-risk finance use; a qualified person must meaningfully review it, with authority to change it, before it is used in a decision; the exclusion covers applying a fixed rule, formula or algorithm where the model exercises no judgment about the individual. This design has no per-decision human review (UD-17: the human performs GO LIVE and STOP LIVE only) and its decision roles exercise judgment | anthropic.com/legal/aup | [V2, extracts through a summarising tool; the extract of 2026-10-09 taken in this review pass returned the Finance bullet with digital assets named among its listed investment products, so the category is not in doubt]. The page shows an effective date of 2026-11-12, after today, so what the version in force today says, and whether the text changes again before that date, are [R]; the design plans for the stricter reading. Whether own-account trading falls under it, and whether GO LIVE / STOP LIVE supervision could satisfy the review control, is not stated [R PRB-20] | all Claude roles that judge |
| RG-04 | Limits assume ordinary individual usage; product builders use API keys; enforcement may happen without notice; an end user may sign in to the unmodified binary | code.claude.com/docs/en/legal-and-compliance | [V CL-03] | `claude_cli` |
| RG-05 | `claude -p` and Agent SDK usage draw from plan limits; unattended or scheduled use is not addressed | support.claude.com/en/articles/15036540 | [V CL-01] | `claude_cli` |
| RG-06 | OpenAI Terms of Use and usage policies, including any financial-use or automation clause | openai.com/policies (terms pages, usage policies) | unread, HTTP 403 on 2026-10-08 and again on 2026-10-09 [V2]; a search summary reports a ban on programmatic extraction [3P CX-04]; [R PRB-10, PRB-20] | `codex_cli` |
| RG-07 | ChatGPT-managed auth in automation is an advanced workflow for trusted private runners, the API key stays the recommended path; consumer plans and terms are not addressed | learn.chatgpt.com/docs/non-interactive-mode, /auth/ci-cd-auth | [V CX-01, CX-02] | `codex_cli` |
| RG-08 | Wrapping `agy` in applications is unsupported on consumer plans; third-party access can mean suspension | GM-04, GM-05 | [V extract]; re-checked 2026-10-26 (chip NOT_ALLOWED, `trader_domain.brain_catalog`) | `agy_cli` (information; connected by the user's decision, 6.3) |

PRB-20 (probe, actor user; the assistant that wrote this document asks nothing of any provider, UD-07): ask Anthropic support and OpenAI support in writing, separately: "I run software on my own PC, signed in to my own <plan> through your unmodified CLI, single user, on my own exchange account. The model exercises judgment to open and close positions in digital-asset perpetual futures; no person reviews each decision, the human only starts and stops live trading. Is that a high-risk finance use under your usage policy, does this supervision satisfy any human-review requirement, and is it within your consumer terms?" Keep each dated reply with the register hash. Pass: a written reply that the use is permitted or that per-decision review is not required. On a no, or a reply that requires review: the provider is DISABLED (`PROV.TERMS_BLOCKED`) and an acceptance never overrides it. On no reply: the gate stays closed unless the user records the acceptance below. ALIGNED 2026-10-29: PRB-20 is no longer a gate (RULES-PRECEDENCE voids the PRB-nn plan and AP-40); it stays an optional question the user may ask, and a reply is information for the chip.

| ID | Rule |
|---|---|
| AP-40 | VOID since 2026-10-10 (RULES-PRECEDENCE: the provider terms gate is an addition beyond the master prompt) and superseded by the user's amendment of M§4 and M§80 (2026-10-15). ALIGNED 2026-10-29: no provider waits for a PRB-nn probe, a vendor reply or a recorded acceptance; a provider becomes READY after its official sign-in, its status probe (none for agy) and one canary (brain plan B6); the terms status of each provider and vendor plan is a chip beside its Enable switch (`trader_domain.brain_catalog.TERMS_REGISTER`, for example NOT_ALLOWED for Claude Pro and Max and for every consumer Gemini plan) and gates nothing; enabling is the user's explicit act, journaled with the chip shown (brain plan B7); a provider with no officially supported sign-in route shows the M§4 sentence. The 2026-10-09 rule follows as history only, not as a requirement: Provider rules gate. A subscription provider (`claude_cli`, `codex_cli`) is READY only if its probes pass and its terms gate is OPEN. OPEN means (a) written replies recorded for the provider (PRB-11 or PRB-10, and PRB-20) that do not forbid the use, or (b) a recorded risk acceptance by the user, entered in the application, that lists the unresolved register items (RG ids) it covers and the register hash. USER DEPARTURE 2026-10-09 (RD-Q-22, RD-Q-19): the user accepts the risk from the start and wants both providers to run without waiting for a vendor reply, so (b) is the expected way to open the gate and the written asks PRB-11 and PRB-20 are optional and block nothing; no second factor exists, so the acceptance is one explicit confirmation in the dialog and not a second-factor loosening. An acceptance cannot cover a register item nobody has read: while RG-06 is unread, an acceptance for `codex_cli` is refused until the user has read the OpenAI terms and usage-policy pages in a browser and their content hashes are recorded (PRB-19), because M§4 is default-deny; this is as near as the design comes to treating Codex like Gemini without an explicit non-support statement. This constraint stays under RD-Q-22: for `codex_cli` the reading of OpenAI's pages (PRB-10, hashes recorded by PRB-19) is required before the acceptance is accepted, while the written ask to OpenAI is optional. While CLOSED the provider is UNPROBED with `PROV.TERMS_BLOCKED`; only probe episodes started by a user click run; the Scheduler, Trigger, OBSERVE cycles and the auth soaks of Phases 6 and 7 (AR-P-06, AR-P-07) route nothing to it. The gate closes again when PRB-19 finds a register diff, when a provider notice or reply forbids the use (then DISABLED), or when the user withdraws the acceptance. The acceptance is a setup act like enabling the provider (D-08), not an operating decision; Ollama has no gate. Kept as the user stated it (RD-Q-22): if a vendor later answers that the use is not permitted, that provider is DISABLED (`PROV.TERMS_BLOCKED`) and no acceptance overrides the answer. State at the first RUN: `claude_cli` is READY for scheduled use once its probes pass and the user has recorded the acceptance in setup; `codex_cli` stays CLOSED until the user has read OpenAI's terms and usage-policy pages and recorded the acceptance, so the user's wish to run both without waiting is limited by that one constraint. |

Probe additions and extensions (the research register PRB-01..19 is unchanged; the lead architect appends PRB-03a and PRB-20 to it; void as product gates since 2026-10-10, RULES-PRECEDENCE, and kept as procedures that can settle REQUIRES_VERIFICATION facts):

| ID | Procedure | Pass |
|---|---|---|
| PRB-03a | Form A exactly as shipped: `--tools "" --strict-mcp-config` with an empty `--mcp-config`, `--json-schema` with a real decision schema, `--max-turns 1`, `--permission-mode dontAsk --permission-prompts none`, `--no-session-persistence`, `--output-format stream-json --verbose`, from the empty cwd with the AP-41 environment and settings. Run with the shipped schema and with a prompt that cannot satisfy it (to capture the structured-output failure subtype). Record whether the answer fits one turn (else try `--max-turns 2`), the final `result` fields, where `structured_output` appears, the init report, and that `rate_limit_event` appears in the stream | A schema-valid answer in the turns allowed; init report parsed; the Form A `--max-turns` value is fixed by this probe |
| PRB-03 extension | Run its cases (a) to (d) with a real connector present on the claude.ai account (if the account has none, the user adds a harmless one for the test and removes it afterwards): once without the two switches of AP-41 (record whether the connector appears in `mcp_servers`, in `tools` and through `ToolSearch`), once with them | With the switches the init report holds only the probe server and no connector tool is callable; the diagnostic run shows what the switches remove |
| PRB-18 extension | The expected-environment test also asserts the required values (`ENABLE_CLAUDEAI_MCP_SERVERS=false`, `CLAUDE_CODE_MAX_RETRIES` set, `CLAUDE_CODE_RETRY_WATCHDOG` absent) beside the forbidden names | Assertion holds |

Plain statement (2026-10-09 wording; ALIGNED 2026-10-29: the gate and the acceptance it names are void with AP-40, so nothing below holds a provider back; what stays true is the account risk: a provider may limit or suspend the account, possibly while positions are open, and the Claude account is the one that builds this software). The acceptance records a risk decision of the user; it does not make an unpermitted use permitted. With both gates closed the AAL is AI_LOCAL_ONLY or AI_NONE, so RUN analyses and decides nothing through an external provider until a reply or an acceptance exists. A provider that limits or suspends the account while positions are open is a provider loss (states EXHAUSTED, NEEDS_LOGIN or FAULTED, AAL downgrade: 12); exchange-side protection and wind-down do not depend on any provider, but the account itself cannot be recovered by this software, and the Claude account is shared with the assistant sessions that build it (CL-21). The GO LIVE package shows per provider the gate state (REPLY_RECORDED with date, ACCEPTED_RISK with date and covered items, or CLOSED), any register diff since, and the line "no per-decision human review exists in this design" next to RG-03; it is information, since the gate already applies before the first scheduled episode. USER DEPARTURE 2026-10-09 (RD-Q-22, RD-Q-23): the user accepted this risk from the start, with no second factor, and accepts that the Claude account that carries the trader is the account that builds this software; the package states each provider's gate as "risk accepted by the user, no second factor" and keeps the line "no per-decision human review exists in this design". The acceptance changes who carries the risk, not its size.

### 6.7 Grok: `grok_cli` (`providers/grok`) - PLANNED for Phase 8 (GROK-P8-20261109)

The user's decision of 2026-11-09 (`spec/readme-answers.md`, "Grok joins Phase 8") adds Grok to Phase 8 beside Gemini (6.3) and the local model (6.4). It is PLANNED, not connected: Phase 8 is accepted only after Phases 5, 6 and 7 close in order (ARCHITECTURE AR-P-08).

| Aspect | Content |
|---|---|
| Vendor and tool | xAI; the official Grok Build CLI (command `grok`), run unmodified; already installed in trader-vps (AGENTS.md) |
| Sign-in | The vendor's official subscription login relayed by the portal, like every provider (AP-02 as amended 2026-10-15). Recorded on 2026-10-15 (`spec/readme-answers.md`, the two Grok rows of that day): `grok login` opens a browser sign-in for a SuperGrok or X Premium+ subscription and has a headless mode, to be confirmed on xAI's own site at the provider phase. The exact sign-in command and what is still uncaptured of it are in the spec (`brain_specs.GROK_SPEC`). The program types no password and reads no credential |
| API key | Not in the main path where that is possible (GROK-P8-20261109). The xAI console API key, recorded on 2026-10-15 as the official programmatic route before the subscription login was found, is not the main path, and the catalogue has no Grok API-key provider id |
| Rules | The same as for the other providers: parsers and fixtures, runner wiring and a canary; READY after the official sign-in, its status probe and one canary (brain plan B6); the terms chip of each Grok plan (`trader_domain.brain_catalog.TERMS_REGISTER`) is shown beside the Enable switch as information and gates nothing; enabling is the user's explicit act (brain plan B7); the moderator decides after the debate (brain plan C24), and when only one external brain is healthy it may fill the seats alone (quorum one, PLAN-SIMPLIFY-P9-APPROVED-20261126); the local model never counts toward `ai_available` |
| Current state | Pieces of the earlier brain plan B13 work are on main and are reused, not rebuilt (`spec/readme-answers.md`, 2026-10-25, item 3): the provider spec `brain_specs.GROK_SPEC`, the envelope parser `brain_cli.parse_grok_envelope` and the pre-call module `providers/grok` (account-directory metadata checks, `GROK_MEMORY=0`). Grok is not connected until Phase 8 completes its runner wiring, sign-in relay and canary and passes the acceptance of ARCHITECTURE AR-P-08 |

### 6.8 Kimi: `kimi_cli` (`providers/kimi`) - PLANNED for Phase 8 (KIMI-P8-20261109)

The user's decision of 2026-11-09 (`spec/readme-answers.md`, "Kimi joins Phase 8") adds Kimi to Phase 8 beside Gemini (6.3), the local model (6.4) and Grok (6.7), under the same rules as Grok. It is PLANNED, not connected: Phase 8 is accepted only after Phases 5, 6 and 7 close in order (ARCHITECTURE AR-P-08), and it closes only after Kimi is signed in during the portal session (BUILD-ALL-THEN-PORTAL-SIGNIN-20261126).

| Aspect | Content |
|---|---|
| Vendor and tool | Moonshot AI; the official Kimi Code CLI (command `kimi`), run unmodified; already installed in trader-vps (AGENTS.md). The older `kimi-cli` project is discontinued and is not used (`spec/readme-answers.md`, the Kimi row of 2026-10-15) |
| Sign-in | The vendor's official subscription login relayed by the portal, like every provider (AP-02 as amended 2026-10-15). Recorded on 2026-10-15 (`spec/readme-answers.md`, the Kimi row of that day): `kimi login` uses a device-code sign-in for a Kimi Code membership, its quota included in the membership, and the code can be entered on any device; its headless one-shot mode, install method and terms for automated use are to be confirmed on the official docs at the provider phase. Recorded on 2026-10-25 (`spec/readme-answers.md`, "User runs Claude and Kimi sign-in commands"): the user's own managed Kimi Code sign-in on the router returned success. The program types no password and reads no credential |
| Subscription | The user said on 2026-11-09 that the Kimi subscription has ended (`spec/readme-answers.md`, KIMI-ENDED-20261109, a decision about Kimi Code as a coding assistant of this project). If this provider uses the same subscription, connecting it (its official sign-in and canary) needs that subscription renewed, which is the user's act. No build waits on the renewal: the adapter is built in Phase 8 like the other providers and stays fail-closed until its captures, which are taken in the single portal sign-in session at the end of the build, where the user signs in to every provider; Kimi stays in scope, and Phases 8 and 9 close after Kimi is signed in (BUILD-ALL-THEN-PORTAL-SIGNIN-20261126) |
| API key | Not in the main path where that is possible (KIMI-P8-20261109). The managed Kimi Code sign-in is distinct from the API-key mode (`spec/readme-answers.md`, 2026-10-21); the catalogue has no Kimi API-key provider id, and `MOONSHOT_API_KEY` and `KIMI_API_KEY` are among the forbidden environment names `trader_domain.brain_specs.ENV_FORBIDDEN_NAMES` |
| Rules | The same as for the other providers: parsers and fixtures, runner wiring and a canary; READY after the official sign-in and one canary (brain plan B6), with a status probe if the official CLI documents one (to be confirmed at the provider phase); the terms chip of its plan (`trader_domain.brain_catalog.TERMS_REGISTER`, whose Kimi row carries the user's approval of 2026-10-23 with the account risk accepted) is shown beside the Enable switch as information and gates nothing; enabling is the user's explicit act (brain plan B7); the moderator decides after the debate (brain plan C24), and when only one external brain is healthy it may fill the seats alone (quorum one, PLAN-SIMPLIFY-P9-APPROVED-20261126); the local model never counts toward `ai_available` |
| Current state | On main and reused, not rebuilt: the catalogue entries of `trader_domain.brain_catalog` (provider id `kimi_cli`, family kimi, plan `KIMI_PLUS` with its terms register row, and the runner account ai-kimi 1106 in `trader_domain.brain_catalog.UID_OF`), the call-count keys `budget.kimi_cli.*` of `trader.config.brain_keys`, the account-operation projection of `trader.sys.service.brain_account_context`, the safe-box uids of `trader_safebox.attestd.spawn_profile` and `trader_safebox.attestd.account_protocol`, and the switch `provider.kimi_cli.enabled`, which `trader.config.keys` still refuses as true until the adapter exists (its message names the former brain plan task B14). No `providers/kimi` module, provider spec or envelope parser exists yet: Phase 8 builds them with the runner wiring, the sign-in relay and the canary, and Kimi is not connected until it passes the acceptance of ARCHITECTURE AR-P-08 |

## 7. First-run provider setup (M§80)

Each provider is connected and shown independently; one failure never blocks another. Displayed (M§80): CONNECTED, AUTH_REQUIRED, UNAVAILABLE, RATE_LIMITED, ERROR.

| Step | Providers | Action | Outcome |
|---|---|---|---|
| 1 | claude, codex | Detect executable, check `cli_version` against `min_version`; show the sign-in command for the dedicated profile directory (optionally open a console running it); the user signs in, the app never sees the token; the user records the plan held (Claude: Max, 5x or 20x; ChatGPT: Plus; RD-Q-25) | UNAVAILABLE (`PROV.VERSION_BELOW_MINIMUM`), or AUTH_REQUIRED until done |
| 2 | claude, codex | Status probe; user attests "usage credits and overage OFF"; lockdown probe with the real flag set (PRB-03, PRB-03a, PRB-08), run with the connector switches of AP-41; one trivial episode started by the user's click. ALIGNED 2026-10-29: the probe ids are void as gates (RULES-PRECEDENCE); under the brain plan a sign-in ends with the status probe and one canary (B6), and the lockdown is a tested property of the shipped argv and environment | probes passed, or ERROR / UNAVAILABLE naming the probe id |
| 2a | claude, codex | ALIGNED 2026-10-29: terms chip, not a gate. The terms status of the provider and its plan is shown beside the Enable switch (6.6; AP-40 void since 2026-10-10); enabling is the user's explicit act, journaled with the chip shown (amendment of M§4 and M§80, 2026-10-15; brain plan B7). Was (2026-10-09): a terms-gate step in which the user recorded written replies or a risk acceptance before scheduled use (RD-Q-22, RD-Q-19) | The chip never blocks; the status follows sign-in, status probe and canary (CONNECTED, AUTH_REQUIRED, UNAVAILABLE, RATE_LIMITED or ERROR) |
| 3 | ollama | `GET /api/ps`, trivial `/api/chat`, residency tier, loopback check | CONNECTED with tier |
| 4 | gemini | ALIGNED 2026-10-29: sign in through the official agy login relayed by the portal (the user opens the accounts.google.com link and pastes the code; the program types no password and refuses a host outside the allowed list, B6); the NOT_ALLOWED chip is shown beside Enable and enabling is the user's explicit act; health comes from the canary, since agy documents no status command. Was (2026-10-09): no action, the M§4 message, DISABLED in v1 by RD-Q-24, superseded on 2026-10-15 and 2026-10-23 | CONNECTED, AUTH_REQUIRED, UNAVAILABLE, RATE_LIMITED or ERROR, as for the other providers |
| 5 | grok | PLANNED for Phase 8 (GROK-P8-20261109, 6.7): sign in through the official Grok Build login relayed by the portal; the terms chip is shown beside Enable and enabling is the user's explicit act; health from the status probe and the canary | CONNECTED, AUTH_REQUIRED, UNAVAILABLE, RATE_LIMITED or ERROR, as for the other providers |
| 6 | kimi | PLANNED for Phase 8 (KIMI-P8-20261109, 6.8): sign in through the official Kimi Code login relayed by the portal (a device-code sign-in), which needs an active Kimi Code subscription; the terms chip is shown beside Enable and enabling is the user's explicit act; health from the canary, and from a status probe if the official CLI documents one | CONNECTED, AUTH_REQUIRED, UNAVAILABLE, RATE_LIMITED or ERROR, as for the other providers |

Logs carry variable names, never values; token-shaped strings are redacted. A helper-launched sign-in console under isolation level L2 is [R].

## 8. Task router (M§8, M§70, A§23, A§24)

`Router.route(role, lens, task_type, form, privacy_class, deadline, ensemble)` returns `{provider_chain, source, cell_ids, diversity_degraded, diversity_reason}`; `source` is `CONFIG`, `AUTO_EVIDENCE` or `FALLBACK` (an AUTO request that fell back, or a hop beyond the first; R-12); `diversity_reason` is NONE, SINGLE_FAMILY, TRADER_SHARED or PROPOSER_SHARED (AP-39). Both modes first filter: F1 state READY (the OPEN terms gate this filter once included is void with AP-40, 6.6) (WARN only for P0, P1 or when nothing else is READY; an EXHAUSTED provider past its reset time gets only the canary); F2 role binding (GL 2.6, D-33, `can_increase_risk`, AAL); F3 form supported, else Form A (GL 1.2); F4 a model of the tier exists; F5 privacy (`LOCAL` stays local); F6 `Budget` admits; F7 p95 latency fits `deadline_utc_ns`. Step S1 (AP-39) then orders the survivors for separation; it removes none. Slot availability is the Scheduler's concern (AP-38), not a filter.

Static table `routing.<ROLE>`, the v1 start with Gemini unavailable (2026-10-09; Gemini is a connected provider since 2026-10-15 and 2026-10-23, and the brain plan seats it in the discussion like the others, first choice for BULL and last for BEAR, B4), editable on the dashboard. The assignment is arbitrary and carries no performance claim; tiers map to model ids in `provider.<id>.models`.

| Role | Chain (provider / tier) | AUTO | Separation (AP-39) |
|---|---|---|---|
| SCREENER | ollama FAST; if absent no AI wake (the deterministic score decides) | yes | none |
| MARKET_ANALYST | claude_cli STANDARD, codex_cli STANDARD; ollama lenses, never sole | yes | none |
| NEWS_ANALYST | ollama (classification), claude_cli FAST | yes | none |
| BULL_ANALYST | codex_cli STANDARD, claude_cli STANDARD | yes | family differs from BEAR (D-20) |
| BEAR_ANALYST | claude_cli STANDARD, codex_cli STANDARD | yes | family differs from BULL (D-20) |
| RISK_ANALYST | codex_cli STANDARD, claude_cli STANDARD | yes | family differs from the cycle's FINAL_DECISION |
| EXECUTION_ANALYST | ollama if its conformance score passes, else codex_cli FAST | yes | none |
| PORTFOLIO_ANALYST | codex_cli STANDARD, claude_cli STANDARD | no | none |
| FINAL_DECISION | claude_cli STRONG, codex_cli STRONG, else NO_TRADE; ollama never sole approver | yes | reference family |
| POSITION_MANAGER | routine 4-hourly MANAGE_DUE reviews of open positions: ollama first (reduce-only), then the cheapest sufficient READY FAST or STANDARD; FAST-entry and event reviews go to the external brains first, with ollama as the reduce-only fallback (PLAN-SIMPLIFY-P10-P11-APPROVED-20261126) | yes | none |
| TRADE_REVIEWER | ollama, then a subscription FAST model off-peak | no | none |
| RESEARCH_ANALYST | claude_cli STRONG, codex_cli STRONG; ollama lenses | no | none |
| RISK_GOVERNOR | codex_cli STRONG, claude_cli STRONG; no local | no | family differs from the serving FINAL_DECISION families; a confirming episode also differs from the proposer's family |

Simple classification and review sit on Local AI, complex reasoning on external STANDARD, the major decision on the strongest authorised model (M§8, A§24). `routing.auto_eligible.<ROLE>` requires scorable claims (9.1); RISK_GOVERNOR has no machine-checkable label for "good limits" (R-01), so it stays CONFIG. The CONFIG orders above already put the objector and the limit author on the other family than the trader and BEAR; S1 keeps that true when failover or the user's edits change it. A§23 is realised through the cycle plan and the SCREENER's escalation output, not a provider-selection tool: a role choosing its own provider would let injected text steer spending and break the paired design (R-04).

| ID | Separation rule (both modes; RK-02, RQ-06, SC-T05 rely on it) |
|---|---|
| AP-39 | Family separation, step S1 after F1..F7 and before the CONFIG or AUTO ordering. "Family" is the manifest `family`. The reference is, for RISK_ANALYST, the family the cycle plan assigns to FINAL_DECISION; for RISK_GOVERNOR, the serving families: families whose share of FINAL_DECISION DECISION episodes (all books) over the last `router.sep_window_cycles` ENTRY cycles exceeds `router.sep_max_trader_share`, plus the family heading the current FINAL_DECISION chain, so the bootstrap GOVERN at first RUN is separated before any history exists. S1 stably partitions the survivors: candidates outside the reference first, the rest after, keeping the CONFIG or AUTO order inside each part; separation outranks AUTO evidence. `diversity_degraded` is evaluated on the provider that actually serves the episode, a failover hop included: true with reason TRADER_SHARED when the serving family is in the reference although two external families were READY, SINGLE_FAMILY when only one is READY. `Gateway` writes `diversity` = LOW on the audit row of the resulting decision or governance change. A confirming RISK_GOVERNOR episode (SC-D04 rule 5, switched by `sec.gov.confirm_policy`, SECURITY Q-SC-03) passes the proposer's family in `ensemble`: that family is moved last, not removed, then S1 applies, and a route that still lands on the proposer's family carries reason PROPOSER_SHARED. Such a same-family second look is information only: SC-D04 rule 5 counts a confirmation only from a family other than the author's and otherwise records `confirmation=UNAVAILABLE`, so the caller never counts it as a confirmation. With exactly two external families the aims cannot all hold: a proposer separate from the trader forces the confirmer into the trader's family, so the confirmation is independent of the proposer, not of the trader. RISK_GOVERNOR stays CONFIG-only; S1 is a fixed ordering rule, not learned. This document supplies the flag and the route; what a LOW row triggers belongs to SECURITY. SC-D04 rule 3 already applies the loosening delay `sec.gov.loosen_effect_delay_s` to every LOOSEN or MIXED whatever the flag, so a LOW row is never effective earlier than a separated one; whether LOW should lengthen that delay is a SECURITY decision, not made here. |

| ID | AUTO step (`routing.mode = AUTO`) |
|---|---|
| AP-17 | Candidates are the survivors of F1..F7, ordered by S1 (AP-39); evidence is each candidate's level-1 cell (provider, model, `cli_version`, `task_type`) in `ProvPerf`, plus the `regime_bucket` level where AP-43 has enabled it. |
| AP-18 | The incumbent stays unless a challenger passes R-08: lower bound of the paired advantage above `router.min_effect`, same sign in `router.persistence_windows` consecutive non-overlapping windows, time-weighted and all-time estimates agreeing, BH-adjusted across compared cells (R-07), `router.switch_cooldown_windows` since the last switch. A regime-bucket cell overrides the task-level preference only if level 2 is enabled for that task type (AP-43) and it passes this alone. |
| AP-19 | Tied set = candidates whose advantage over the leader is not significant; order it by operations (cost as `Budget` headroom or API spend, p50 latency, health). Evidence decides among operationally acceptable providers; operations decide among evidentially tied ones. |
| AP-20 | `router.explore_fraction` of DECISION episodes go to a non-preferred READY candidate (R-05). `router.paired_fraction` of eligible tasks also get a `PAIRED_SHADOW` answer on the same pack hash (R-04), initially only for P3 and P4 tasks and non-LIVE books. Both draws happen only above `router.paired_min_headroom` (the weakest window of either provider after the P0/P1 and user reserves), so evidence collection is shed before anything else under scarcity, and paired answers are requested for a task type only while its level-1 pair cell is below `router.min_n_pair` (AP-43). |
| AP-21 | Fall back to CONFIG order when mode is CONFIG, the role is not AUTO-eligible, all candidate cells are INSUFFICIENT_DATA, the two estimates disagree in sign, or `ProvPerf` is unavailable. |

Ensembles (M§7, D-20): BULL and BEAR get different providers when two external ones are READY; MULTI takes the k best-ranked distinct families, ranked (M§8 "highest-confidence") by the lower confidence bound of calibrated accuracy, never self-reported confidence. If distinctness is impossible `diversity_degraded` is recorded and `FINAL_DECISION` is told. RISK_ANALYST and RISK_GOVERNOR follow AP-39. With two families, one of BULL and BEAR necessarily shares the family of FINAL_DECISION; that is why advisors reach it labelled by role (AG-06) and pairwise error correlation is measured (AP-31).

## 9. Provider performance learning (M§9, M§48)

### 9.1 What is scored

Roles with scorable output emit `claims[]` in the validated output: `{task_type, symbol, timeframe, horizon_bars, parameter, label or probability}` (schema is TOOLS.md's; OQ-AP-05). Labels come from code after the horizon plus an embargo (R-02).

| `task_type` (closed, append-only) | Claim; label from realised data after the request |
|---|---|
| `regime_classification` | regime axis value; rule owned by MARKET_INTELLIGENCE.md |
| `direction_h`, `reversal_h` | direction and size reached before an adverse bound within h bars; reversal within h bars |
| `adverse_excursion_h` | maximum adverse excursion beyond a bound within h (real or hypothetical entry) |
| `volatility_expansion_h`, `news_impact_h` | realised-volatility ratio, or an item's price move, beyond a threshold within h |
| `screening_h` | "worth full analysis" against a deterministic quality label on the later path (counterfactual) |

Claims concern market behaviour, not PnL, so they accumulate in OBSERVE, PAPER and SHADOW as in live books: no real money is risked to learn (M§52, INV-16).

### 9.2 Data model (`core.db`; ledger append-only, aggregates recomputable; the columns together cover every M§9 field)

`prov_episode` holds provider, family, model, `model_reported`, `cli_version`, role, lens, form, `task_type`, `purpose`, `regime_bucket`, symbol, timeframe, `latency_ms`, outcome, `throttle_kind`, priority class, `preempted_by`, `routing_source`, `cell_ids`, `diversity_degraded`, `diversity_reason`, pack hash. `prov_claim` holds prediction, `confidence_raw`, `confidence_calibrated`, horizon, `label`, `correct`, `brier_term`; labels are written by code only. `prov_cell_stat`, `prov_pair_stat`, `prov_route_log`, `prov_state_log` hold aggregates (n, k, intervals, estimates, Brier, ECE, status OK or INSUFFICIENT_DATA, `calibration_status`), routing decisions and state transitions.

### 9.3 Statistical rules

| ID | Rule |
|---|---|
| AP-22 | Every scorable task counts, including NO_TRADE and rejected cases on counterfactual labels (R-03). |
| AP-23 | Intervals at `router.ci_level`: Wilson score for proportions, exact McNemar on discordant pairs, paired block bootstrap for Brier differences with block length at least the horizon (overlapping horizons are serially dependent, so effective n is below raw n and is reported) [R G-RV-12]. |
| AP-24 | Floor = max(`router.min_n_cell`, `inv.evidence.min_n_floor`). Proposed derivation: `router.min_n_cell` = ceil(z^2 * 0.25 / hw^2) for target half-width `router.max_ci_halfwidth` (worst case p = 0.5). Below the floor a cell shows INSUFFICIENT_DATA and is never ranked (M§41). Worked arithmetic (not a performance figure) with the proposed `router.ci_level` 0.95 and `router.max_ci_halfwidth` 0.10: ceil(1.96^2 x 0.25 / 0.10^2) = 97 labelled claims per cell. The full grid of at least 2 external providers x 7 task types x 8 regime buckets is 112 cells per model and CLI version, about 10,900 claims before pair statistics and persistence; the 14 level-1 cells (provider x task type) need about 1,360. Overlapping horizons lower effective n further (AP-23). The grid is therefore staged (AP-43). |
| AP-25 | Sparse cells shrink toward the task-level estimate (beta-binomial, `router.shrink_strength`) (R-06). |
| AP-26 | Time-weighted (`router.half_life_days`) and all-time estimates are both stored and must agree in sign (M§40). A new model id or CLI version opens a new cell with the old one as a prior at `router.version_prior_weight` (R-09). |
| AP-27 | `regime_bucket` proposed default: trend-axis group (UP, DOWN, RANGE, BREAKOUT) times volatility flag (HIGH or other), 8 buckets from the GL 2.7 axes. |
| AP-43 | Staged AUTO gate. v1 ships `routing.mode` = CONFIG (class H, default) and records `claims[]` from the first episode; AUTO (M§70) exists as a mechanism the human may select once a gate passes, and falls back to CONFIG per AP-21 until then. Level 1 = (provider, model, `cli_version`, `task_type`): AUTO may rank a task type once its level-1 cells meet the floor (AP-24) and pass R-08. Level 2 adds `regime_bucket` and is enabled per task type only after level 1 passed for it and the level-2 cell meets the floor on its own; until then regime-bucket cells are stored, shown as INSUFFICIENT_DATA and never ranked. The AI Center shows for each cell n against the floor and the time to reach it at the observed claim rate (an extrapolation, not a promise). CLI versions are pinned and changed by a human (AP-06), so version churn is human-paced; a model-id change opens new cells (AP-26). |

Strength per market type, risk analysis, regime detection or reversals is read from level-2 cells (`regime_bucket` x `task_type`, shown as INSUFFICIENT_DATA until AP-43 enables them). Per cell, with intervals: `entry_rate`, `false_alarm_rate` (ENTER stance, adverse label), `miss_rate` (NO_TRADE stance, favourable label), `abstain_rate`; they show which AI overtrades or is too conservative (AI Center, M§50) and do not alter routing in v1. Superiority is never hard-coded: CONFIG is a default, AUTO keeps exploring, every change is logged and notified (M§48).

## 10. Confidence calibration and provider reliability (M§72, M§71 provider part)

| ID | Rule |
|---|---|
| AP-28 | Per cell: reliability table (equal-mass bins `router.calibration_bins`, merged below `router.calibration_min_bin_n`), Brier score, ECE, overconfidence index (mean stated minus observed frequency in the top bins), bootstrap intervals. |
| AP-29 | Calibration map: isotonic fit on past data, accepted only if n >= `router.calibration_min_n` and it lowers Brier on a later walk-forward window; else identity, `calibration_status = UNCALIBRATED`. Sparse cells fall back to provider and task type, then provider, then identity; a new model or CLI version is STALE until refit. |
| AP-30 | `confidence_raw` and `confidence_calibrated` are both stored. Every consumer (AI_AGENT prompts, RISK_PORTFOLIO sizing if it uses one) reads the calibrated value and treats UNCALIBRATED as no information. Spec example (M§72): stated 0.90 against 0.61 observed over a meaningful sample maps to about 0.61, and only past the floor. |
| AP-31 | `ProvPerf.provider_reliability(provider_id, model, task_type, regime_bucket)` returns status, n, accuracy interval, Brier, ECE, `calibration_status`, pairwise error correlation, the n_eff heuristic of R-11 [R G-RV-13], and an agreement table: empirical P(correct given k of n agree, provider set) on paired tasks, INSUFFICIENT_DATA until the floor. Agreement is measured, not assumed; AI_AGENT shows it to `FINAL_DECISION` as evidence, never vote weight (D-20). |

## 11. Usage-window budgeting: waking the AI only when needed (PRV-08, A§25)

Subscription pools are shared with the user's other use and, for Claude, with the assistant sessions that build this software [V CL-21]. Remaining quota is not reliably readable, so `Budget` keeps its own ledger with conservative caps and re-anchors on real exhaustion events.

| Provider | Quota windows [V] | Readable by the app |
|---|---|---|
| `claude_cli` | five-hour and weekly, shared across Claude apps and Claude Code (CL-21); extra usage OFF by attestation (CL-22) | `rate_limit_event`, `resetsAt`, `utilization` [R PRB-05] |
| `codex_cli` | five-hour (Plus, Business), weekly possible, Pro no five-hour limit; Fast mode counts 2.5 times (CX-13) | failure events only [R PRB-09] |

Plans held (RD-Q-25, user answer 2026-10-09; a fact recorded at setup, not a performance claim). Claude: Max, 5x or 20x, the exact tier recorded in the setup wizard. ChatGPT: Plus. Claude is budgeted at the Max class and Codex at the Plus class, which has a five-hour allowance and the smaller budget. The rule "UNKNOWN counts as the entry-level class" (RD-Q-25 default) therefore applies to neither provider; the Claude tier inside Max stays unrecorded until the user enters it, and `Budget` keeps its conservative starting caps (AP-36), which assume no published figure for Claude (CL-21), until measurements raise them. The mapping of Max and Plus to the `ai.plan_class` values and to the tier-to-model map (AI_AGENT CB-5) belongs to AI_AGENT and is not decided here (Amendments, open item P-1). The Claude account is the one that builds this software and the pool is shared with it (RD-Q-23, CL-21).

| ID | Layer | Mechanism |
|---|---|---|
| AP-32 | W0 triggers | Deterministic `Trigger` rules decide whether anything happens; the AI never runs per tick (D-21). |
| AP-33 | W1 coalescing, screen | Events inside `episode.coalesce_ms` become one wake; older than `episode.event_ttl_s` are dropped; after an outage one `STATE_REFRESH` replaces the backlog. A P3 scan passes the local SCREENER before any external episode spends quota. |
| AP-34 | W2 admission | A cycle plan lists required and optional episodes. `Budget.admit` reserves the whole required set against every window of every chosen provider, or refuses with `PROV.BUDGET_DENIED`; optional episodes are dropped under scarcity (`degraded_cycle`). A cycle that cannot finish never starts. |
| AP-35 | W3 priority | Shed P4, then P3, then P2. P0 and P1 draw on `budget.<id>.reserve_p0p1_fraction`; `user_reserve_fraction` is never spent (O-05). |
| AP-36 | W4 tiering, caps | MANAGE and REVIEW use FAST or STANDARD models; `budget_weight` per model; caps per hour, provider window (`window_h`), day, week; `max_parallel` (Codex 1, CX-02; Claude starts at 1 [R G-RV-02]; slots and preemption: AP-38). Caps are class H and never rise automatically; each EXHAUSTED event stores ledger totals as `observed_capacity` telemetry for tuning. |
| AP-37 | W5 exhaustion | Stop, wait for the reset, send a canary. No rotation, no probe loop, overage OFF; `credits_required` means EXHAUSTED (O-06). |
| AP-38 | W6 slots, preemption | The P0/P1 reserve of AP-35 is a quota fraction, not a concurrency slot, and a provider with one slot (Codex always, Claude until G-RV-02 allows more) can be held for up to the Form T bound (600 s for RESEARCH and GOVERN, AG-15) by an episode of low priority. Rules: (a) if `max_parallel` is at least 2, `budget.<id>.reserved_slots_p0p1` slots admit only P0/P1 episodes; (b) for an admitted P0/P1 episode the Scheduler resolves in this order: a chain entry on an external provider with a free slot; else preemption on the first external hop; else the next hop (ollama, reduce-only, D-33); else wait within `deadline_utc_ns`; (c) preemption cancels, through `cancel` and the supervisor (AP-09), the running episode of strictly lower priority class on that provider, lowest class first (P4, P3, P2), newest first, that has issued no write tool call; `ToolGateway` sets a non-preemptible flag before it processes the first write call (`submit_order`, `set_*`, protection changes), after which a cancel is refused; a P1 never cancels a P1; (d) the slot is free only when the Linux supervisor confirms that the owned process tree has exited; the victim ends CANCELLED with the scheduler reason `preempted` in its cycle record, its `budget_weight` charge stays, nothing is resent, a P3/P4 cycle is re-queued once if still due, and a P2 ENTRY cycle whose advisor was cancelled ends NO_TRADE for that trigger. Scenario test AP-S1 (15). AI_AGENT W-04 (lease preemption among cycles) and W-05 (concurrency) must cite this rule. |

## 12. Failover and total provider failure (M§67, M§54)

| `episode_outcome` | Reason | Provider state | Same request |
|---|---|---|---|
| OK, WARN | none | READY, WARN | return; WARN deprioritised |
| EXHAUSTED | `PROV.RATE_LIMITED` | EXHAUSTED | next provider at once |
| NEEDS_LOGIN | `PROV.AUTH_REQUIRED` | NEEDS_LOGIN | next provider; notify |
| FAULT | `PROV.FAULT` | toward FAULTED | next provider |
| TIMEOUT | `PROV.TIMEOUT` | toward FAULTED, unless the stream shows server throttling (AP-42 in 6.1: `api_retry` 429 or 529 and no answer), which is EXHAUSTED with `throttle_kind` SERVER | tree killed; next provider, except after a write tool call: the symbol is FROZEN by `Recon` until resolved, so no new decision can trade it (INV-08) |
| INVALID_OUTPUT | `PROV.INVALID_OUTPUT`, `PROV.UNGROUNDED_OUTPUT` | health only | one repair (AP-15), next provider, then NO_TRADE for the role |
| LOCKDOWN_VIOLATION | `PROV.LOCKDOWN_VIOLATION` | UNPROBED until a human acknowledges | abort, security event, next provider |
| CANCELLED | none; scheduler reason `preempted` in the cycle record (AP-38) | unchanged | stop; no hop, no resend |

Each hop re-runs F1..F7, re-checks `deadline_utc_ns` and charges `Budget`; hops are capped by `routing.max_failover_hops`. A decision past its deadline is not made: the cycle ends NO_TRADE. A hop that merges BULL and BEAR onto one provider, or that puts RISK_ANALYST or RISK_GOVERNOR on the family of FINAL_DECISION, records `diversity_degraded` (AP-39).

| AAL (GL 2.4) | Provider-layer behaviour |
|---|---|
| AI_FULL to AI_SINGLE | Chains collapse to one family, ensemble roles flagged, trader, objector and limit author share the family (`diversity` LOW on every decision and governance row, AP-39), entries continue, `Notify` |
| AI_LOCAL_ONLY | F2 removes entry-capable roles from `ollama` (`can_increase_risk=false`, O-03); only SCREENER, TRADE_REVIEWER and reduce-only POSITION_MANAGER run; no GOVERN cycle, so limits stay as last authored |
| AI_NONE | Nothing is routed; `Guard` keeps exchange-side protection verified; `ai_outage.position_policy` applies (default HOLD_PROTECTED, confirmed by the user 2026-10-09, RD-Q-14: hold under exchange-side protection and alert on the first missed MANAGE cycle, e-mailed by the safe box's mail sender (e-mail alerts are mandatory, 2026-10-21; P17 FN12; RD-Q-44's PC-only alert is superseded by mandatory e-mail, 2026-10-21); FLATTEN_AFTER stays an optional setting); no decision is invented. No deterministic fallback strategy exists in v1; adding one needs explicit human authorisation (M§67) via the reserved class H key `ai_outage.fallback_strategy_id` (default none) |
| Recovery | After `ai.aal.recover_hold_s` READY and a successful canary (O-01); one `STATE_REFRESH` replaces the backlog |

## 13. Configuration keys (class H; AI reach NEVER, GL 2.14)

| Key | Meaning; proposed default - to be calibrated by evidence |
|---|---|
| `provider.<id>.enabled`, `.models`, `.cli_path`, `.version_pin`, `.profile_dir`, `.terms_checked_at`, `.cooldown_s`, `.backoff_ceiling_s`, `.spend_cap` | default DISABLED; cool-down and backoff exponential from 60 s to a 3,600 s ceiling; `spend_cap` for API adapters only, no default |
| `provider.<id>.terms_gate` (derived, read-only), `.terms_reply_ref`, `.terms_acceptance_ref`, `.reset_parse_max_h`, `provider.claude_cli.max_retries` | CLOSED; audit-row ids, none until recorded; 192 h (the longest documented window is weekly, CL-21, plus slack); 2 |
| `router.sep_window_cycles`, `router.sep_max_trader_share` | 20; 0.10 |
| `routing.mode`, `routing.<ROLE>`, `routing.auto_eligible.<ROLE>`, `routing.max_failover_hops` | CONFIG; section 8 table; 2 hops |
| `router.ci_level`, `.fdr_alpha`, `.max_ci_halfwidth` | 0.95; 0.10; 0.10 |
| `router.min_n_cell`, `.min_n_pair`, `.min_effect`, `.calibration_min_n` | derived from the half-width (AP-24), never chosen by feel |
| `router.persistence_windows`, `.switch_cooldown_windows`, `.half_life_days`, `.shrink_strength`, `.version_prior_weight`, `.explore_fraction`, `.paired_fraction`, `.paired_min_headroom`, `.calibration_bins`, `.calibration_min_bin_n` | 3; 3; 30; 20; 0.3; 0.05; 0.10; 0.30 of the weakest window's cap still free after the reserves (gates exploration as well as paired answers, AP-20); 10; 20 |
| `budget.<id>.max_episodes_per_hour`, `.max_episodes_per_window` with `.window_h`, `.max_episodes_per_day`, `.max_episodes_per_week`, `.user_reserve_fraction`, `.reserve_p0p1_fraction`, `.max_parallel`, `.reserved_slots_p0p1`, `.weight.<model>` | no volume asserted: start at the lowest values that support the event design, raise after PAPER measurements; weight 1.0; `max_parallel` 1 for Codex and, until G-RV-02, for Claude; `reserved_slots_p0p1` 1 when `max_parallel` is at least 2, else 0 (preemption, AP-38) |
| `ai.health.window_episodes`, `.fault_threshold`, `.latency_ref_ms`, `.w_success`, `.w_latency` | 50; 3; per role; 0.7; 0.3 |

## 14. Residual risks of the provider layer

| ID | Risk and mitigation (reduces, does not remove) |
|---|---|
| AP-R1 | Unattended 24/7 use of consumer subscriptions may be outside what Anthropic or OpenAI permit, and the financial-use clauses (RG-02, RG-03) may reach autonomous digital-asset trading with no per-decision human review; enforcement can hit the user's whole account, which for Claude is also the account that builds this software [V CL-03, CL-21]: gate before the first scheduled episode (AP-40), low volume, single user, no rotation, status in the GO LIVE package (PRB-10, PRB-11, PRB-20). Residual: a written yes can be withdrawn, an acceptance does not make the use permitted, the API route does not cure the Usage Policy question (6.5), and the effective Usage Policy text is not settled (RG-03). USER DEPARTURE 2026-10-09 (RD-Q-22): the user accepted this risk from the start and chose not to wait for a vendor reply, with no second factor on the acceptance. What this removes is the pause before the first scheduled episode; what it leaves is the same exposure: an account limit or suspension without notice, possibly while positions are open, on the account that also builds this software (RD-Q-23). ALIGNED 2026-10-29: the mitigation "gate before the first scheduled episode (AP-40)" is void since 2026-10-10 (RULES-PRECEDENCE); under the user's amendment of M§4 and M§80 (2026-10-15) he carries this risk for every provider he connects, including Gemini, whose consumer plans carry the NOT_ALLOWED chip; the other mitigations (low volume, single user, no rotation, status shown) and the residual exposure stay. |
| AP-R2 | Providers can change models, limits or terms without notice: version-keyed cells, canary, probes on every update, terms diffs (PRB-19). AUTO can switch on spurious evidence and provider errors correlate (AP-31): floors, FDR control, persistence, cooldown, CONFIG fallback. |
| AP-R3 | Quota can run out during a market event: reserve and shedding protect management; entries may be lost, a normal outcome; exchange-side protection depends on no AI. Under UD-17 the RISK_GOVERNOR runs on an external provider: its limits are only as sound as its output, it is never AUTO-routed, it is routed to a family other than FINAL_DECISION's where two are READY (AP-39), and GL 1.5 applies unchanged. |
| AP-R4 | Family separation (AP-39) lowers the correlation between the trader, its objector and its limit author; it does not remove it. Two vendors can share failure modes and data; with one READY family there is no separation (flagged LOW); with two, a confirming episode shares the trader's family; one of BULL and BEAR always does. Orderings that push RISK_ANALYST and RISK_GOVERNOR onto the single-slot Codex lengthen ENTRY cycles and can trigger deadline hops back to the trader's family (flagged). |
| AP-R5 | Preemption (AP-38) buys latency for P0/P1 with low-priority work: a cancelled episode has consumed quota and a cancelled advisor ends that ENTRY cycle as NO_TRADE. The kill requires native Linux process-tree and resource-limit evidence [R PRB-06]; old Job Object observations do not prove it. |

## 15. Scenario tests owned by this document

| ID | Scenario | Pass |
|---|---|---|
| AP-S1 | Stub provider with one slot runs a P4 RESEARCH Form T episode; a volatility event on a held symbol admits a P1 MANAGE episode (AP-38). Variants: the victim already issued a write call; a P1 episode already holds the slot; a second external provider has a free slot | Victim CANCELLED, process tree gone with no orphan (PRB-06), P1 starts before its `deadline_utc_ns`, charge kept, P4 cycle re-queued once; in the variants no cancel happens and the P1 episode hops or waits |
| AP-S2 | Both families READY and FINAL_DECISION on `claude_cli`; then `codex_cli` EXHAUSTED; then a confirming GOVERN episode | RISK_ANALYST and RISK_GOVERNOR route to `codex_cli`; with `codex_cli` EXHAUSTED they route to `claude_cli` with `diversity_degraded` and `diversity` LOW on the governance row; the confirmer is never first in the proposer's family while another family is READY; at bootstrap the first GOVERN is separated with no history |
| AP-S3 | Terms gate CLOSED for `claude_cli` | No Scheduler, Trigger or soak episode reaches it; a user-clicked probe does; the gate opens only with a recorded reply or acceptance, and a register diff or a written no closes it (an acceptance never overrides a no); an acceptance for `codex_cli` while RG-06 is unread is refused. ALIGNED 2026-10-29: VOID with AP-40 (RULES-PRECEDENCE, 2026-10-10); this scenario is no longer a pass condition. The property that replaces it (the chip never blocks a call; enabling is journaled with the chip shown) belongs to brain plan B7 and B11 |
| AP-S4 | Fake init report with an extra server named like a connector; environment without `ENABLE_CLAUDEAI_MCP_SERVERS=false`; environment with `CLAUDE_CODE_RETRY_WATCHDOG` | `PROV.LOCKDOWN_VIOLATION` and abort; the expected-environment test (PRB-18 extension) fails on the two environment cases |
| AP-S5 | Replay a stream with `api_retry` 429 events then a wall-clock kill; reset strings across midnight and across a daylight-saving change | EXHAUSTED with `throttle_kind` SERVER and no FAULT count; reset parsed to the correct instant or ignored per AP-42 |

## Spec coverage

| M§ | A§ | Section |
|---|---|---|
| 3, 68 | | 3 |
| 4 | 3, 33 | AP-02, 6 (verdicts, exact message in 6.3), 6.5, 6.6 (rules register, AP-40) |
| 5 | | 5, 7 (step 2a) |
| 8, 70 | 23, 24 | 8 (AP-39), AP-43 |
| 9, 48 | | 9 |
| 40, 42, 52 (use) | | AP-23, AP-26, 9.1 |
| 54 (AI failure), 67 | | 12, AP-38 |
| 56, 57 (provider side) | | AP-41 |
| 11 (provider side), 69 | | 4 (AP-14, AP-15) |
| 71 (provider reliability), 72 | | 10, AP-39 (correlated errors) |
| 78 (provider-layer scenarios) | | 15 |
| 80 | | 7, 5 |

## Assumptions and REQUIRES_VERIFICATION

| ID | Assumption |
|---|---|
| AP-A1 | The 2026-10-08 research holds (GL A-04, A-05); flag and error-string names are re-read in a browser before Phases 6 and 7. |
| AP-A2 | Personal use: one user, the Linux router deployment, own accounts, nothing distributed with credentials; event-driven volume fits subscription limits (none asserted, GL A-03). |
| AP-A3 | Roles can emit machine-checkable `claims[]` and MARKET_INTELLIGENCE / LEARNING_RESEARCH supply label rules; otherwise AUTO is unavailable and routing stays CONFIG. |
| AP-A4 | The user's claude.ai account may hold connectors; the design assumes it does until PRB-03 has run with one present. |
| AP-A5 | At most two external families are READY in v1 (Gemini DISABLED), so AP-39 has one alternative family at most. SUPERSEDED for Gemini (ALIGNED 2026-10-29): Gemini is connected since 2026-10-15 and 2026-10-23, so the gemini family can be READY too, and the brain plan adds further families (B13, B14). POSITION_MANAGER is not a reference family: it is cheapest-sufficient and reduce-biased; revisit if its ADD path proves to carry material risk. |
| AP-A6 | The 2026-10-09 re-reads (marked [V2]) are extracts by a summarising tool; the sentences the gate rests on (RG-02, RG-03) are re-read by the user in a browser before an acceptance is recorded. ALIGNED 2026-10-29: no gate and no acceptance remain (AP-40 void); the re-read is advisable before the user enables a provider, not required. |

The "Closes by" column names procedures that can settle each fact; since 2026-10-10 none of them is a product gate (RULES-PRECEDENCE), and the brain plan's captures (O2, B5, B12), tests (B6) and canary settle the provider facts first (ALIGNED 2026-10-29).

| Area | REQUIRES_VERIFICATION | Closes by |
|---|---|---|
| Claude | unattended 24/7 use; `--tools ""` with `ToolSearch`; `--restricted` on a subscription; `resetsAt` unit; login lifetime; concurrent runs on one profile; `--bare` as the `-p` default; model named in the init report; connectors under `-p` and `--strict-mcp-config` and whether the two switches of AP-41 remove them, an empty `--setting-sources`, deferred MCP tools in the init report; Form A in one turn and `structured_output` in stream-json; reset-text parsing | PRB-11, PRB-03 (extended), PRB-03a, PRB-05, PRB-07, G-RV-02, CL-05 |
| Provider rules | Anthropic Usage Policy: text in force now (the page shows 2026-11-12), reach to own-account digital-asset trading, whether GO LIVE / STOP LIVE supervision can satisfy the review control, application to API use; Consumer Terms s3 item 9 scope for digital assets and perpetual futures; Commercial Terms for API-key use; OpenAI Terms of Use and usage policies (unread) | PRB-20, PRB-10, PRB-11, PRB-19 |
| Codex | Terms of Use and eligibility; exit codes, event schema, limit payload; `apply_patch` gap; refresh after long sleeps | PRB-10, PRB-20, PRB-08, PRB-09 |
| Google, Ollama | "direct scripting" confirmation, lockdown, no-TTY hang; `tools` with `format`, fit and speed on 8 GiB, API authentication | agy: the O2 and B12 captures (quota and model-refusal texts, `agy models` slugs, first-run menu keys, success detector, credential survival across a restart), the B6 fake-CLI tests and the canary; PRB-12 optional since 2026-10-23 and PRB-13 void as a gate. Ollama: PRB-14..16 as procedures, void as gates; G-RV-14 |
| Cross-cutting | Linux supervisor process-tree termination semantics (also for preemption, AP-38); statistical floor and adequacy of the standard methods (Wilson, McNemar, bootstrap, BH, isotonic) at real sample sizes, and whether the level-1 floor is reachable at the real claim rate; design-effect heuristic; whether family separation lowers error correlation at all (AP-31 measures it); ledger versus real quota use; sign-in under L2; `claims[]` schema | G-RV-05, G-RV-12, G-RV-13 |

## Open questions for the user

GL Q-07, Q-08 and Q-09 (data minimisation, written provider replies or recorded acceptance before the first scheduled episode, all-down policy) are not repeated. Status 2026-10-09 (`spec/readme-answers.md`; the text below is the question as asked): OQ-AP-01 and OQ-AP-06 and OQ-AP-07 answered by RD-Q-26 (default); OQ-AP-02, OQ-AP-03 and OQ-AP-05 by RD-Q-27 (default); OQ-AP-04 by RD-Q-24 (no API adapter in v1); OQ-AP-08 by RD-Q-22 (a vendor's written no disables that provider and no acceptance overrides it; no per-decision review is added; the acceptance itself needs no second factor); OQ-AP-09 by RD-Q-23 (same account, no API key in v1; the "closed until a reply or acceptance" part is satisfied by the acceptance the user records at setup, RD-Q-22). Whether a confirming second GOVERN episode runs is decided once, in SECURITY Q-SC-03 (`sec.gov.confirm_policy`); the earlier OQ-AG-02 was withdrawn by AI_AGENT and merged into it. SECURITY's recommended default is to confirm when two families are READY; AI_AGENT GV-4 and its closing note still state the earlier default Off and need aligning. This document supplies the route (AP-39) either way. Status 2026-10-29 (ALIGNED with RULES-PRECEDENCE): the terms-gate parts of OQ-AP-08 and OQ-AP-09 ("a vendor's written no disables that provider", "scheduled use closed until a reply or acceptance") are void with AP-40; OQ-AP-04's answer (no API adapter in v1) stands, and its basis RD-Q-24 is superseded only for the Gemini subscription CLI.

| ID | Question | Recommended default |
|---|---|---|
| OQ-AP-01 | Accept the starting `routing.<ROLE>` table (section 8; RISK_ANALYST and RISK_GOVERNOR start on `codex_cli`, the trader and BEAR on `claude_cli`) or assign providers yourself? | Accept; `routing.mode = CONFIG` until level-1 cells pass the AUTO gates (AP-43) |
| OQ-AP-02 | May evidence collection (exploration, paired shadow answers) spend subscription quota? | Yes at `router.paired_fraction`, P3 and P4 tasks and non-LIVE books only, and only above `router.paired_min_headroom` |
| OQ-AP-03 | With one external provider READY, run BULL and BEAR on it as separate episodes, or skip the debate? | Run both, flagged `diversity_degraded` |
| OQ-AP-04 | If you ever enable an API adapter, where does its key live, given D-01? | No adapter in v1; decide with SECURITY.md first |
| OQ-AP-05 | May advisor and Decision outputs carry a `claims[]` list of probabilities that code can later score? | Yes; without it AUTO cannot exist |
| OQ-AP-06 | A§23 says the AI picks local or external by complexity. Accept routing by role and cycle plan (section 8)? | Accept |
| OQ-AP-07 | GL D-33 omits the EXECUTION_ANALYST and RESEARCH_ANALYST local lenses that GL 2.6 allows. Which wins? | GL 2.6, gated by the measured conformance score |
| OQ-AP-08 | If Anthropic or OpenAI answers in writing that autonomous own-account digital-asset trading is high-risk finance use needing per-decision human review, or that scheduled use is not permitted, what should the system do? | That provider is DISABLED (`PROV.TERMS_BLOCKED`) and an acceptance never overrides the answer; the AAL falls to AI_SINGLE or AI_LOCAL_ONLY. No per-decision review is added unless you change UD-17; an API-key route is a separate decision (OQ-AP-04) and does not cure the Usage Policy question |
| OQ-AP-09 | May the Claude account that also builds this software carry the trader, or should the trader use a separate subscription or, by explicit decision, a Console API key with the plan's monthly credits (6.5)? | Same account, scheduled use closed until a reply or acceptance (AP-40); no API key in v1 (status 2026-10-29: the "closed until a reply or acceptance" part is void with AP-40, RULES-PRECEDENCE, 2026-10-10) |

## Amendments 2026-10-09 (alignment to the user's recorded answers)

Source: `spec/readme-answers.md` (the user's answers of 2026-10-09; the recommended default of the README applies to every question not listed there). Alignment, not redesign: each changed passage is labelled USER DEPARTURE 2026-10-09 or names the answer row, and every non-negotiable the user did not change was kept (a vendor's written no disables the provider; no browser automation, no token reading, no CAPTCHA or MFA bypass; overage OFF; the Codex acceptance refused while OpenAI's terms are unread). Format: answer row -> section changed.

| Answer row | Section changed | Change |
|---|---|---|
| RD-Q-22 | 6.1 and 6.2 (gates), 6.6 (AP-40 and the plain statement), 7 (step 2a), 14 (AP-R1), Open questions | Provider terms gate accepted by the user from the start: the recorded acceptance is the expected way to open the gate, PRB-11 and PRB-20 are optional, the Codex reading of OpenAI's terms (PRB-10) stays required before the Codex acceptance, a vendor's written no still disables the provider; the acceptance is entered with one confirmation and no second factor. The gate itself is void since 2026-10-10 (RULES-PRECEDENCE); passages aligned 2026-10-29 |
| RD-Q-19 | 6.6 (AP-40), 7 (step 2a) | The "second factor used for re-enabling a provider" is removed from the acceptance; no second factor exists anywhere |
| RD-Q-23 | 6.6 (plain statement), 11 (plans paragraph), 14 (AP-R1), Open questions | Same Claude account, shared pool, no API key in v1: stated as accepted |
| RD-Q-24 | 6.3, 7 (step 4), Open questions | Gemini DISABLED in v1 accepted; PRB-12 not requested; adapter interface kept; no API adapter. SUPERSEDED on 2026-10-15 (amendment of M§4 and M§80) and 2026-10-23 (`spec/gemini-priority-2026-10-23.md`) for the Gemini subscription CLI; the "no API adapter" part stands; 6.3 and step 4 aligned 2026-10-29 |
| RD-Q-25 | 6.1, 6.2, 7 (step 1), 11 (plans paragraph) | Plans recorded at setup: Claude Max (5x or 20x, exact tier entered in the wizard), ChatGPT Plus; Claude budgeted at the Max class, Codex at the Plus class; the entry-level assumption for UNKNOWN no longer applies to either |
| RD-Q-21 | 4 (`privacy_class` row) | Fractions of equity and R multiples only to Claude and ChatGPT; absolute equity allowed for the local model |
| RD-Q-14 | 12 (AAL table, AI_NONE) | HOLD_PROTECTED confirmed; the alert is local only |
| RD-Q-26, RD-Q-27 | Open questions | Status line only (defaults adopted) |

Open items this pass did not decide (owners decide):

| ID | Item | Why it is open |
|---|---|---|
| P-1 | The mapping of Claude Max and ChatGPT Plus to the `ai.plan_class` values (ENTRY, HIGH) and to the tier-to-model map of AI_AGENT CB-5, and a key or audit field for the exact Claude tier (5x or 20x) | The answers give the facts, not the mapping; AI_AGENT owns the key |
| P-2 | The probe register wording of PRB-10, PRB-11 and PRB-20 in `research/providers.md` and the matching rows in README, GL Q-08 and AI_AGENT, which still describe the written replies as a precondition | Not owned here; this document now treats PRB-11 and PRB-20 as optional and PRB-10 as a required reading for Codex only, as README does |
| P-3 | The Codex Form T write-role rule C-1 and C-2 (PRB-08 refusal evidence) | Unchanged by the answers; the acceptance does not lift it |

## Amendments 2026-10-15 (the user's amendment of M§4 and M§80; brain plan task B0)

| Passage | Amendment |
|---|---|
| AP-02, AP-07 | AMENDED: a provider is signed in through the vendor's own official login of its unmodified CLI, run in a pseudo-terminal in the trader-brain container and relayed by the portal (the user opens the link and enters the code on his phone); the program never types a password, never reads, copies or stores a credential, opens no credential file and automates no browser (`claude auth login`, never `setup-token`; brain plan C17). |
| 6.3 | AMENDED: Gemini (`agy_cli`) is connected, not DISABLED: the user decided "connect them all ... I am responsible" (RULES-PRECEDENCE, 2026-10-15), so RD-Q-24 and DEP-04 are superseded; its terms chip was first recorded as UNCLEAR, leaning NOT ALLOWED, and since the re-check of 2026-10-26 it is NOT_ALLOWED for every consumer Gemini plan, a vendor-support fact (the current FAQ says wrapping agy in third-party applications is unsupported on consumer plans) shown as information and never a gate (`trader_domain.brain_catalog`; updated 2026-10-29); enabling it is the user's explicit act. |
| AP-40 | VOID (RULES-PRECEDENCE: the provider terms gate is an addition beyond the master prompt): the terms status of each provider and vendor plan is shown as a chip next to its Enable switch and gates nothing; a provider with no officially supported route shows "Subscription integration unavailable through an officially supported mechanism." (M§4). |

## Amendments 2026-10-29 (phases 7 and 8: owner-document alignment)

Source: `spec/RULES-PRECEDENCE.md` (2026-10-10 voids and the amendment of M§4 and M§80 of 2026-10-15), `spec/gemini-priority-2026-10-23.md` and the user's 2026-10-29 rows in `spec/readme-answers.md` (Claude closes phases 7 to 10; build now, formal exit after phases 5 and 6). Alignment, not redesign: each changed passage carries the label ALIGNED 2026-10-29 and keeps the 2026-10-09 wording visible as history. No user decision is added here; the Phase 7 and Phase 8 exit names are a proposal awaiting the user's approval (ARCHITECTURE AR-P-07, AR-P-08).

| Passage | Change |
|---|---|
| 1 (AP-38 to AP-43 row) | AP-40 marked void |
| 2 (component diagram) | The rules register feeds a terms chip, not a gate |
| 5 (Register row, state diagram, UNPROBED row) | The terms-gate transitions and the terms-change disable are void; a terms change updates the chip |
| 6 (preface) | `[R PRB-nn]` tags name open facts, not gates; the terms facts are information shown as chips |
| 6.1 (Basis; Auth, signals, gates) | The Claude Pro and Max chip NOT_ALLOWED is information; PRB-01..07, PRB-03a and the terms gate are void as gates; `claude_cli` becomes READY after the official sign-in, the status probe and one canary (B6); the 14-day soak PRB-07 is void and an expiry is detected by the classifier, the status probe and the canary |
| 6.3 | Gemini is a connected provider by the user's decisions of 2026-10-15 and 2026-10-23; the vendor-support fact (re-checked 2026-10-26, chip NOT_ALLOWED) is information; the current state on main and the work still to build are stated; Gemini never decides alone (one repair, abstention, seat fallback) (quorum one since 2026-11-21; see Amendments 2026-11-26) |
| 6.6 (heading, RG-08, PRB-20, AP-40, probe table intro, plain statement) | AP-40 void, the 2026-10-09 rule kept as history; a provider becomes READY after its official sign-in, its status probe (none for agy) and one canary; PRB-20 optional; the account risk stays |
| 7 (steps 2, 2a, 4) | The probe ids are void as gates; step 2a is the terms chip; step 4 signs Gemini in through the official agy login relayed by the portal, health from the canary |
| 8 (filter F1, static table) | The OPEN terms gate is no longer part of READY; Gemini is seated by the brain plan |
| 14 (AP-R1), 15 (AP-S3), Assumptions (AP-A5, AP-A6, Closes-by note, Google row), Open questions (status line, OQ-AP-09 answer) | Void gate mitigations and scenario marked; the agy facts close through the O2 and B12 captures, the B6 tests and the canary |
| Amendments 2026-10-09 (RD-Q-22, RD-Q-24), Amendments 2026-10-15 (6.3) | Marked void or superseded; the Gemini chip updated to NOT_ALLOWED |

Not rewritten here: the Codex chapter 6.2 (with its references to RG-06, PRB-08 to PRB-10 and the C-1 and C-2 rule of P-3) belongs to the Phase 6 lane; the AP-40 voiding above applies to it as well.

## Amendments 2026-11-09 (GROK-P8-20261109: Grok joins Phase 8)

Source: the user's decision of 2026-11-09 in `spec/readme-answers.md` ("Grok joins Phase 8"). Grok becomes a planned Phase 8 provider beside Gemini and the local model, under the same provider rules; nothing here says that it is built or connected, and the scope of Phases 5 and 6 is unchanged.

| Passage | Change |
|---|---|
| 2 (component diagram) | The plugin node names `providers/grok`, planned for Phase 8 |
| 3 (modules) | `providers/grok` (`grok_cli`) is listed as planned |
| 6.7 (new) | The Grok chapter: vendor and tool, official sign-in relayed by the portal, no API key in the main path, the shared provider rules, the B13 pieces reused, status PLANNED |
| 7 (step 5, new) | Grok's first-run step, planned for Phase 8 |

## Amendments 2026-11-09 (KIMI-P8-20261109: Kimi joins Phase 8)

Source: the user's decision of 2026-11-09 in `spec/readme-answers.md` ("Kimi joins Phase 8"). Kimi becomes a planned Phase 8 provider beside Gemini, the local model and Grok, under the same provider rules; nothing here says that it is built or connected, and the scope of Phases 5 and 6 is unchanged. If it uses the Kimi subscription that the user said has ended (KIMI-ENDED-20261109), connecting it needs that subscription renewed, the user's act.

| Passage | Change |
|---|---|
| 2 (component diagram) | The plugin node names `providers/kimi`, planned for Phase 8 |
| 3 (modules) | `providers/kimi` (`kimi_cli`) is listed as planned |
| 6.8 (new) | The Kimi chapter: vendor and tool, official sign-in relayed by the portal, the subscription dependency, no API key in the main path, the shared provider rules, the pieces already on main, status PLANNED |
| 7 (step 6, new) | Kimi's first-run step, planned for Phase 8 |

## Amendments 2026-11-26

Source: `spec/readme-answers.md` (the user's decisions of 2026-11-26). Each wrong passage is replaced by the current rule; no 2026-10-09 history row is changed.

| Passage | Change |
|---|---|
| 6.3 (Gemini with the other brains), 6.7 and 6.8 (Rules rows) | Quorum one replaces 'no brain decides alone': when only one external brain is healthy it may fill the seats alone; the local model never counts toward `ai_available` (PLAN-SIMPLIFY-P9-APPROVED-20261126; PLAN-SIMPLIFY-P6-P7-P8-SI-APPROVED-20261126) |
| 6.4 (new Models row) | Qwen and Llama 3.2 3B are installed; one runs per role or cycle (PLAN-SIMPLIFY-P9-APPROVED-20261126) |
| 6.7 and 6.8 (intros) | Phase 8 is accepted only after Phases 5, 6 and 7 close in order; development may run in parallel (P5-REMAINING-BEFORE-ANY-PHASE-20261126; PARALLEL-PHASES-7-20-20261112); 6.8 adds that Phase 8 closes only after Kimi is signed in during the portal session (BUILD-ALL-THEN-PORTAL-SIGNIN-20261126) |
| 6.8 (Subscription row) | The Kimi adapter is built in Phase 8 without waiting for the renewal and stays fail-closed; the user signs in once, in the single portal session at the end of the build; Kimi stays in scope and Phases 8 and 9 close after its sign-in (BUILD-ALL-THEN-PORTAL-SIGNIN-20261126) |
| 8 (POSITION_MANAGER row) | Routine 4-hourly position reviews go to the local model first; FAST-entry and event reviews go to the external brains first, with ollama as the reduce-only fallback (PLAN-SIMPLIFY-P10-P11-APPROVED-20261126) |
| 12 (AI_NONE row) | The missed-MANAGE alert is e-mailed by the safe box's mail sender (P17 AMENDMENT 3 FN12; e-mail mandatory since 2026-10-21) |
| Amendments 2026-10-29 (6.3 row) | The history row points to quorum one (since 2026-11-21) |
