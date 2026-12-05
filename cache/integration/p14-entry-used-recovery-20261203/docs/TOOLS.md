# TOOLS - tool layer, catalogue and contracts

> **Current runtime placement (user amendment, 2026-10-15; reaffirmed 2026-10-25):** the complete product runs on Linux in the CCR2116 router containers; the laptop is for development, builds, Linux tests, synchronization and browser access only. Windows stores, process controls, logon and laptop uptime are not product requirements. See [rules precedence](spec/RULES-PRECEDENCE.md) and [current architecture](ARCHITECTURE.md). Original dated platform measurements and answers remain historical references; they do not establish Linux implementation or deployment. The actual legacy CLI vault dependency is tracked as OPEN in HANDOFF until the Linux replacement passes.


Document ID: TL. Date: 2026-10-08; revised 2026-10-09 (review round: structure-only RISK_GOVERNOR profile and news quarantine, intent legs, symbol scope, one schema owner, missing intake checks, local profile, shim budget; GL revision 2 book rules applied to 2.4). Phase 1 of 20 (M§84): architecture only. Inputs: `GLOSSARY.md` (GL, binding), `master-prompt.md` (M§), `ai-native-spec.md` (A§), `user-decisions.md`, `research/runtime.md` (MCP-, SDK-, CLI-, TC-, RV-, VP-), `providers.md` (CL-, CX-, OL-, PRV-, PRB-), `binance.md` (BX-). Tags: VERIFIED (research id) or REQUIRES_VERIFICATION. Every number is a named configuration key, "proposed default - to be calibrated by evidence", class H, never AI-reachable. No profit claim; benchmarks appear in no tool (INV-17).

Primary owner (GL 4.2, 4.3) of M§11, M§57, A§4 and A§15, and of the artifacts GL 4.1 assigns to TL: the Decision, Trade Intent and advisor-output JSON Schemas (section 6, one schema per `output_schema_id`) and the result envelope schema (3.1). Tool-side coverage only, owner in brackets: M§58 (EX; section 5 is the tool side of the submission contract, order mechanics stay in EXECUTION.md), M§56 (SC), M§73 (AG), M§74 (MI), A§20 (RK), A§31 and A§32 (SC), A§35 (AR), A§37 (AG). Ids: `TL-01..51` tools (GL section 3 order), `TL-Dnn` decisions, `TL-Cnn` checks, `TL-Vnn` validation rules, `TL-Enn` error layers, `TL-Tnn` tests.

Amended 2026-10-09 to apply the user's answers (`spec/readme-answers.md`, binding). Changed passages are labelled "USER DEPARTURE 2026-10-09" or "ANSWERED 2026-10-09" with the answer row id, and "Amendments 2026-10-09" at the end lists them. The answers that touch this document: RD-Q-33 (resting limit entries allowed from the start: TL-V9, TL-T05, A-TL-09), RD-Q-21 (money data to external providers as fractions and R multiples only: 1.4), RD-Q-15 (a stop only tightens: TL-34), RD-Q-37 (universe: TL-29), RD-Q-29 (no demo account: RV-TL-06), RD-Q-17/18/19 and RD-Q-29 clarification (GO LIVE at L1 with no second factor, real money from the first run: section 9, A-TL-03), RD-Q-06/10 (procedural guardrails) and RD-Q-35 (the tool-layer rules accepted as a bundle).

## 1. Architecture of the tool layer

### 1.1 Decisions

| ID | Decision | Basis |
|---|---|---|
| TL-D01 | One contract, two bindings. MCP: `Shim` (stdio, one per Form T episode) to `ToolGateway`, used by `claude_cli`, `codex_cli` and the Ollama bridge. In-process: `Evidence` builds Form A packs by invoking READ and ANALYSIS tools under the role's own profile (2.2), so the quarantine of TL-D13 holds in Form A too; each pack fact gets a `tool_call_id` and the Form T envelope; SIMULATION's scripted agent (M§78) and contract tests use it as well. No AI process has an in-process path | D-01, D-04, RT-D01 |
| TL-D02 | `ToolGateway` is the only authorization point; CLI, shim, MCP annotations and clients are not trust anchors | MCP-11, MCP-20, TC-10 |
| TL-D03 | Episode token: random 256-bit handle, claims held in `core`, revoked at episode end; not an exchange credential | INV-12 |
| TL-D04 | The shim lists only the episode's `tool_profile` (exact names and the schema variant of that profile, fixed per process, independent of mode); the CLI allow-list repeats it; Core re-checks (TL-C2). A per-episode list is a reading of MCP-21: REQUIRES_VERIFICATION | PRV-04, PRV-05 |
| TL-D05 | Tools are deterministic functions of stored data and versioned feature definitions; no model call; randomness only in seeded jobs | A§35 |
| TL-D06 | Every datum has source, as-of time and age. Unavailable data is `TOOL.DATA_UNAVAILABLE`, never zero, default or interpolation | M§73, INV-18 |
| TL-D07 | Writes run in `core` as detached tasks, journal first; cancel, SIGTERM or shim death abandon only the wait; the shim never retries a write. Every write is retry-safe by key: intent id (5.4), content hash or `base_version` | TC-04, TC-06, INV-08 |
| TL-D08 | Core derives every order and intent id; the AI supplies substance only | INV-07, BX-DC-03 |
| TL-D09 | No tool exists for margin type, position mode, asset mode, transfers, withdrawals, credentials, class H or C keys, resuming after STOP LIVE or EMERGENCY, enabling LIVE, or `bench.*`. `pause_trading` is the only PAUSE-type request | INV-14, INV-15, TC-13 |
| TL-D10 | Outside text (news, exchange strings) and AI-authored text (lessons, playbooks, hypotheses, rationales, advisor prose) is untrusted and labelled in `untrusted_paths` | D-29 |
| TL-D11 | `trade_intent_id` adds `target_ref` and counts `leg` by GL 2.13 (amended there, the single definition): ENTER_* always 0 (symbol and trigger separate entries); ADD one leg per distinct trigger; risk-reducing actions additionally one leg per terminal same-key intent under the same trigger that FAILED or changed the trade state version. 5.4 is the evaluation procedure and the `state_ver` counter; on any difference GL 2.13 wins. A replay stays stable because the first call journals the intent | Q-TL2 |
| TL-D12 | Structure-only profile and taint. Each result field is STRUCT (number, boolean, hash, timestamp, id matching its registered pattern, or a member of a closed enum) or TEXT (any other string). TEXT is untrusted. RISK_GOVERNOR receives STRUCT only (2.5). Core stamps every AI-written record with `author_role` and `taint` (RAW_TEXT_EXPOSED when the author's profile held TL-42 or TL-43, else NONE); the AI cannot set either | SC-D07, SC-R02, AG GV-1, I-2, I-7, D-29 |
| TL-D13 | Profiles are explicit allow-lists per role, cycle, lens and provider (2.2, 2.3, 2.6), not "a base set plus extras". A tool added to the catalogue is in no profile until a table row lists it. The manifest carries the exact list and hash of every profile (3.5) and test TL-T03 asserts them | GL 3 rules 9 and 10, SC-D07, AG I-2 |
| TL-D14 | One schema owner. This document defines the closed schema of every `output_schema_id` (`sch.*`), the intent body, the claims element and the single evidence-reference grammar (section 6). AG-03 field names and enums are binding for it; no other document restates a schema | GL 4.1, AG-03, AP 4 |
| TL-D15 | One control flow for a trade intent: `ToolGateway` never calls `ExecEngine`. It journals the intent, publishes `TRADE_INTENT_CREATED`, receives the synchronous Risk verdict, and waits for the `ExecutionReport` that `ExecEngine` produces after `TRADE_APPROVED` (5.2). No tool holds an `Adapter` or `ExecEngine` reference | INV-03, GL 2.10, EX-02, AR-E-04 |

### 1.2 Bindings

```mermaid
flowchart LR
  subgraph HZ["Harness zone"]
    CLI["claude or codex CLI"]
    BR["Ollama bridge, MCP client"]
    SH["Shim: stdio MCP per episode, no secrets"]
  end
  subgraph CZ["core"]
    TG["ToolGateway: authorize, validate, envelope, log"]
    EV["Evidence: Form A packs"]
    SA["Scripted agent: SIMULATION"]
    BK["Backends: MarketData, Intel, OppEngine, Portfolio, RiskEngine, ExecEngine, OMS, Learn, LabCtl, Config, Sys"]
  end
  CLI -- "MCP stdio" --> SH
  BR -- "MCP stdio" --> SH
  SH -- "TOOL channel: ack and result frames" --> TG
  EV -- "in-process invoke" --> TG
  SA -- "in-process invoke" --> TG
  TG --> BK
```

Server name `trader` (`mcp__trader__<tool>`, D-05). Shim rules: stdout carries only MCP messages, logs go to stderr, exit on stdin EOF (MCP-05, MCP-06, SDK-07). If SDK 2.3.0 cannot register raw JSON Schemas or return `isError` with a structured envelope, the fallback is the minimal hand-written shim (D-35): REQUIRES_VERIFICATION (VP-14). Start-up cost is a second reason to keep that fallback open (section 8, RV-TL-07).

TOOL channel (local; transport chosen by SECURITY). The token reaches the shim in its `env` and is presented at connect; then JSON lines:

| Frame | Direction | Content |
|---|---|---|
| request | shim to Core | `id`, `tool`, `args`, `deadline_ms` (bounds reads; for writes only the wait) |
| ack, zero or more | Core to shim | `tool_call_id`; for writes `trade_intent_id`, then `client_order_id` once journaled |
| result | Core to shim | the envelope (3.1) |

After the deadline the shim returns `UNKNOWN_OUTCOME` for a write, with the acked ids if any, else with the instruction to verify through `get_open_orders` and `get_positions`. A naive resubmission of an entry or ADD returns the existing intent (5.4); a naive repeat of a risk-reducing action after the first has taken effect is a new decision (5.4 states the bound).

### 1.3 Episode token claims

Identity (`episode_id`, `session_id`, `cycle_id`, `cycle_type`, `role`, `lens`); `profile_id` and `tool_profile` (2.2, 2.3, 2.6, with the schema variant per tool); scope (`strategy_version_id`; `symbol_scope`: cycle symbols, or `universe.active_set` for SCAN_DUE; `trade_scope`: trade ids or ALL_OPEN of that version; `trigger_ref`; `decision_id` reserved at episode start for FD and PM; `lease_keys`: the symbols for which the Scheduler granted the write lease, or `GOV`, AG W-04); flags (`can_increase_risk`, O-03 and D-33; `privacy_class` EXTERNAL or LOCAL); budgets (`episode.max_tool_calls`, per class, `runtime.tool.max_inflight`); `exp_utc_ns` (deadline plus `runtime.tool.token.ttl_margin_s`).

### 1.4 How credentials stay inside `core` (A§31, A§32, M§56)

1. Exchange keys exist only in `Vault` and `Adapter`; no tool, backend interface or log line receives them.
2. Result models are closed allow-list serializers: no schema holds account ids, key fingerprints, addresses, listen keys, signatures, raw exchange error text or HTTP codes (BX-DC-01); no tool accepts a path, URL, command or header.
3. An outbound scrubber checks every envelope for secret patterns (TC-08); a hit blocks the result, returns `SYS.INTERNAL_FAULT` and raises a security event.
4. External episodes get fractions of equity and R multiples; absolute equity only if `privacy.external_absolute_values` is true or `privacy_class` is LOCAL (D-28, Q-07, Q-TL5). Base-unit sizes stay visible. ANSWERED 2026-10-09 (RD-Q-21, default adopted explicitly): `privacy.external_absolute_values` stays false, so no absolute balance or PnL goes to Claude or ChatGPT, and the local model (LOCAL) may see absolute equity.
5. `Gateway` builds the harness environment from an allow-list (PRV-03, PRB-18) and Core refuses an episode whose environment holds a secret-pattern name (RT 8.5). Logs hold hashes and redacted bodies (PRV-15).
6. ANSWERED 2026-10-09 (RD-Q-21). The rule is the user's; the mechanism below is PROPOSED here because SECURITY SC-R11 and GL (`get_balance`) ask TOOLS to specify it. Core sets `privacy_class` in the episode token from the provider that runs the episode and never from AI text or arguments: `claude_cli` and `codex_cli` give EXTERNAL (AI_PROVIDERS `EXTERNAL_RELATIVE`), `ollama` gives LOCAL. `get_balance` (TL-08), the Evidence facts built from it and any other result that could carry an amount in currency return the absolute fields (`equity`, absolute margin and PnL) only when the token's `privacy_class` is LOCAL, or when it is EXTERNAL_ABSOLUTE while `privacy.external_absolute_values` is true (it stays false by the user's answer); otherwise the fields are absent and the fractions of equity and R multiples remain. P-LOCAL-PM holds no TL-08 and so receives none. A pack or result built for a LOCAL episode must not be reused for an EXTERNAL one (a requirement on AI_PROVIDERS failover and on AI_AGENT Evidence: after a failover from the local model to an external provider the pack is rebuilt with fractions only).

## 2. Authorization (M§57)

### 2.1 Checks on every call

Every tool passes these in order, with no per-tool opt-out (M§57: each tool enforces authorization); failures map to TL-E3 and TL-E4 (3.3). Tool-specific rules are in section 4. Order: TL-C1 to TL-C8; for a write, TL-C9 then takes the per-symbol turn and TL-C11 and TL-C12 run inside it; TL-C10 runs last.

| ID | Check |
|---|---|
| TL-C1 | token valid, unexpired, episode RUNNING, connection bound (`TOOL.EPISODE_EXPIRED`) |
| TL-C2 | tool in the episode `tool_profile` (`TOOL.NOT_ALLOWED_FOR_ROLE`) |
| TL-C3 | total, per-class and in-flight budgets (`TOOL.CALL_BUDGET_EXHAUSTED`) |
| TL-C4 | arguments against the closed schema of the profile's variant: JSON Schema 2020-12, no external `$ref` (MCP-19) (`TOOL.SCHEMA_VIOLATION`) |
| TL-C5 | rules TL-V1..V13; ids resolve inside `strategy_version_id`, `symbol_scope`, `trade_scope`; refs resolve inside this cycle (`TOOL.INVALID_ARGUMENT`, `NOT_FOUND`, `STALE_ARGUMENT_REF`, `UNVERIFIED_ONLY_BASIS`) |
| TL-C6 | a write reaches only its named class A target (`SYS.CLASS_VIOLATION`, security event) |
| TL-C7 | `can_increase_risk=false` removes entries, ADD, loosening, quantity increases |
| TL-C8 | state gates (2.4) |
| TL-C9 | REST-backed reads come from cache inside `runtime.tool.rest_read.min_interval_ms` (age reported, no error); writes are serialized per symbol in arrival order |
| TL-C10 | afterwards: scrub, size bound, untrusted labels, tool-call log (`tool_call_id`, argument and result hashes); audit row BEFORE the effect for TRADE and governance writes (INV-20, `SYS.AUDIT_WRITE_FAILED`). STOP LIVE, EMERGENCY and `Guard` protective actions are exempt and use the `EmergencyJournal` (SC-D05); an AI-initiated reduction is not listed there, and whether it should be is SECURITY's question (REQUIRES_VERIFICATION) |
| TL-C11 | write lease (AG W-04): a FINAL_DECISION or POSITION_MANAGER trade write on a symbol (TL-31..35) needs the lease of that symbol, TL-27..29 need `GOV`; the Scheduler grants both in the token (`lease_keys`), Core's lease table must still show this episode as holder inside `episode.lease_ttl_s`, and every accepted call renews it (`TOOL.LEASE_NOT_HELD`, tool_status NOT_ALLOWED, NOT_SENT) |
| TL-C12 | one open trade or working entry per symbol and book. Delegated: an ENTER on a symbol with an open trade, a working or UNKNOWN entry, a live reservation or a non-flat position is `REJECTED_BY_RISK` `RISK.POSITION_CONFLICT` by `RiskEngine` RK-S4a under its per-book serialization (RK-12). TOOLS supplies the ordering premise (TL-C9, TL-C11) and nothing else: the deterministic intent id cannot catch two ENTERs under different triggers (5.4) |

### 2.2 Permission matrix

Base set B = TL-01..09, 11..21, 25, 26, 37, 38, 39, 41 (26 tools). Each profile below is the complete list; "B + x" is shorthand for B with x added. `tool_profile` = profile, intersected with the cycle rule, the lens (2.3) and the provider rule (2.6). A profile that is not in this table does not exist.

| Profile | Roles and condition | Exact tool set (count) | Notes |
|---|---|---|---|
| P-ADV | SCREENER, MARKET_ANALYST, BULL_ANALYST, BEAR_ANALYST, RISK_ANALYST, EXECUTION_ANALYST, PORTFOLIO_ANALYST | B + 10, 24, 44, 45 (30) | no write (D-29); no raw news or sentiment tool |
| P-NEWS | NEWS_ANALYST | B + 10, 24, 42, 43, 44, 45 (32) | the only advisor that reads raw news and sentiment text (AG I-2) |
| P-FD | FINAL_DECISION | B + 10, 22, 23, 24, 30, 31, 32, 33, 34, 35, 36, 44, 45, 51 (40; 38 in an ENTRY cycle) | no TL-42, TL-43: news reaches it only as `sch.news` items inside the Evidence (AG I-2). TL-44 and TL-45 stay because they are text-free by schema (TL-T01), and the macro calendar is a fact it must re-verify |
| P-PM | POSITION_MANAGER | B + 10, 22, 23, 24, 30, 31 (ADD on an open trade only), 32, 33, 34, 35, 36 (37) | on provider `ollama` it is replaced by P-LOCAL-PM (2.6) |
| P-TR | TRADE_REVIEWER | B + 30, 40 (28) | |
| P-RA | RESEARCH_ANALYST | B + 22, 23, 30, 40, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51 (40) | with P-NEWS the only holder of TL-42, TL-43; everything it writes is stamped `taint` (TL-D12) |
| P-RG | RISK_GOVERNOR | TL-01..09, 11..21, 24, 25*, 26*, 27, 28, 29, 37*, 38, 48*, 51* (30) | structure-only (2.5); `*` = structured projection; no TL-39, TL-41, TL-42..45 |
| P-LOCAL-PM | POSITION_MANAGER, Form T, provider `ollama` | TL-01, 07, 09, 10, 34, 35 (6) | reduce-only (2.6) |

`can_increase_risk=false` (Ollama under AI_LOCAL_ONLY, D-33, O-03) removes TL-31 and the loosening forms of TL-33 and TL-34 from any profile it applies to. Advisors use Form A by default; their rows govern the in-process Evidence profile (TL-D01) and any Form T use.

### 2.3 Narrowing by cycle, lens and provider

Cycle rule: ENTRY removes TL-34 and TL-35 (`ORDER_FILLED` starts a MANAGE cycle within one scheduling step; Q-TL1); MANAGE under STOP LIVE is wind-down (2.4); other cycles remove nothing. Lenses (TL-13 always included; no lens = full role set): TECHNICAL 01, 02, 14..18; STRUCTURE 01..03, 14, 16..18; DERIVATIVES 01, 03..06, 19; ORDERBOOK 01, 03, 21; NEWS 42; SENTIMENT 42, 43; ONCHAIN 44; STRATEGY 37..39, 41, 46..51. Lenses only intersect: they never add a tool, so TL-42 and TL-43 stay with NEWS_ANALYST and RESEARCH_ANALYST.

### 2.4 State and mode gating

Tool lists never change with mode (GL section 3 rule 1); Core answers instead. The book rules are GL BK-01..BK-06 and INV-19: a new entry takes the effective rung; an intent on an existing trade or order takes that object's book.

| Condition | Applies to | Result |
|---|---|---|
| Book of the intent (BK-02) | TL-31..35 | New ENTER_*: book = effective rung min(stage, ceiling). OBSERVE: Risk dry run, recorded, `MODE.RECORDED_ONLY`. PAPER: `PaperBroker` virtual fills. SHADOW: validated through the real adapter, nothing sent. LIVE: real orders. ADD, REDUCE, CLOSE, MOVE_PROTECTION, CANCEL_ORDER, REPLACE_ORDER: the book of the targeted trade or order, whatever the ceiling says now. `book` in every envelope names where the effect landed, and no result says OK for an effect on another book (BK-06 g); behaviour must not change with it (D-37) |
| Stage LAB, REJECTED, RETIRED, or below a live tier; book disabled | risk-increasing intents only: ENTER_*, ADD, quantity-increasing replace, loosening | MODE_BLOCKED, `MODE.STAGE_NOT_ELIGIBLE`, `MODE.BOOK_DISABLED`. REDUCE, CLOSE, tightening and cancel of an own non-protective order on an existing object are not blocked by stage, demotion or retirement (BK-03) |
| `live_authorized` false | new entry of a LIVE-stage version; ADD, quantity-increasing replace, loosening on a LIVE-book object | the new entry is no error: it lands on SHADOW and `book` says so (INV-19 a). The other three are MODE_BLOCKED with `NTC.LIVE_NOT_AUTHORIZED`, never re-routed to a lower book (BK-04). Reducing intents on a LIVE-book object reach the LIVE book (INV-19 b) |
| STOP LIVE active (wind-down) | TL-31..35 | TL-31 refused (`MODE.WIND_DOWN_REDUCE_ONLY`, `NTC.STOP_LIVE_ACTIVE`); TL-33 decreases only; TL-34 tightens only; TL-32, TL-35 allowed, on the LIVE book for LIVE-book trades |
| Entry gate closed (GL 2.4) | ENTER_*, ADD, quantity-increasing replace, loosening | MODE_BLOCKED with every active NTC code; stale-data NTCs report STALE_DATA, exchange NTCs EXCHANGE_DEGRADED |
| Symbol FROZEN | every AI write on it | SYMBOL_FROZEN; `get_order_status` is the way out; reductions then run through `Guard` (EX section 8) |
| Symbol REDUCE_ONLY | risk-increasing writes | MODE_BLOCKED `NTC.SYMBOL_REDUCE_ONLY`; reductions proceed |
| Symbol EXCLUDED (outside `universe.active_set`) | risk-increasing writes | REJECTED_BY_RISK `RISK.SYMBOL_NOT_ACTIVE`. A held trade or working order on it stays under reduce-only management: REDUCE, CLOSE, tightening and cancel by id proceed (TL-V1, TL-29, RK-S1) |
| SELF_PAUSE | entry-gated actions | MODE_BLOCKED `NTC.SELF_PAUSE`; management unaffected |
| System state RECOVERING, HALTED, EMERGENCY, SHUTTING_DOWN | AI writes; exchange-state reads | AI writes MODE_BLOCKED (AI-initiated management needs RUNNING or DEGRADED; `Guard`, `Recon` and emergency actions act in the other states, BK-03); exchange-state reads STALE_DATA until reconciled; TL-13 always answers |
| Governance TL-27..29 | any online book | GOVERN cycles only (D-09), under the `GOV` lease (TL-C11), at most `runtime.tool.govern.max_writes` per cycle |
| BACKTEST, SIMULATION | TL-46..48 | no AI episode runs there; results carry `MODE.OFFLINE_RUNG` |

### 2.5 The structure-only RISK_GOVERNOR profile (SC-D07, SC-R02, AG GV-1, GV-3)

Why. The governor writes the limit set the `RiskEngine` then enforces faithfully (GL 1.5). Text written by an AI that reads raw news (RESEARCH_ANALYST: hypotheses, version `change_reason` and known weaknesses, lessons; TRADE_REVIEWER: lessons) or by an advisor (thesis, risks) must not reach it: a crafted headline could otherwise become a lesson, a weakness note or an "objection" that argues for permissive limits, and cited as "evidence" by a valid `tc:` reference. The earlier matrix gave RG the base set, which contains `query_journal`, `get_lessons` and `get_playbook`, none with an RG-specific filter; P-RG removes that path.

```mermaid
flowchart LR
  NEWS["Raw news and sentiment text"] --> NA["NEWS_ANALYST"]
  NEWS --> RA["RESEARCH_ANALYST"]
  NA -->|"sch.news items"| EVF["Evidence for FINAL_DECISION"]
  RA -->|"lessons, hypotheses, version text, tainted"| MEM["Journal, lessons, playbook"]
  MEM -->|"untrusted L6 blocks"| FD["FINAL_DECISION"]
  MEM -.->|"no path"| RG["RISK_GOVERNOR"]
  CODE["Code-computed records"] --> PRJ["Structured projections and GOVERN packet"]
  ADV["Advisor outputs"] -->|"GV-1 allow-list: enums and numbers"| PRJ
  PRJ --> RG
```

Rules.

| ID | Rule |
|---|---|
| TL-P1 | P-RG is the explicit list of 2.2. It contains no tool that returns TEXT. Tools that exist for other roles with TEXT fields are served to RG as a schema variant, selected by Core from the token's role, never by an argument. The variant is an allow-list of fields, so a field added to a tool later is invisible to RG until it is named here and passes TL-T01 |
| TL-P2 | A string that is a closed enum, or an id with a registered anchored pattern and a length bound, is STRUCT. AI-chosen identifiers are not trusted as ids: `strategy_id` and every `strategy_version_id` reach RG only as episode-local aliases `S1..Sn` assigned by Core, because a 40-character id can carry words (GL 2.13 pattern `[a-z][a-z0-9_]{2,39}`) |
| TL-P3 | The GOVERN task packet is built in Core from closed-schema fields (AG GV-1): the same STRUCT rule applies to it, and its schema is walked by TL-T01. A review request reaches it as {reason enum, requester role enum, count}; the requester's `evidence_refs` are not dereferenceable by RG |
| TL-P4 | Governance writes cite evidence only from records RG itself received (TL-V13). The `rationale` and `rollback_condition` text of a governance write is stored for humans and the audit row and is never returned to any AI tool, including to RG in a later cycle |

Projections (everything not named is dropped, not truncated).

| Tool | RG receives | Withheld |
|---|---|---|
| TL-25 `get_risk_limits` | `version`, `limit_set_id`, per key: authored value, effective value, `loosen_direction`, `release_condition` (LATCH_BOUNDARY, BREACH_END, LOSS_STATE_CLEARED: the three release conditions of RK-28, A-TL-06), utilization numbers; `status`, `change_kind`, `change_flags`, `effective_from`, `author_kind` (HUMAN, AI_ROLE, SYSTEM), `evidence_class` | `rationale`, `rollback_condition`, notes of earlier writes |
| TL-26 `get_promotion_policy` | version, keys and values, `status`, `change_kind`; per version: alias, stage, gate status | `rationale`, strategy names |
| TL-37 `query_journal` | kinds TRADE (R, costs_R, regime, `exit_reason`, `loss_class`), DECISION (`decision_type`, symbol, regime, raw and calibrated confidence, Risk verdict, `intent_state`, flags), MISTAKE (`primary_cause`, `secondary_causes`, `loss_class`), ADVISOR_OUTPUT limited to the GV-1 allow-list (RISK_ANALYST `objection_level`, `worst_realistic_loss_r`, `scenarios[].type` and `.impact_r`; PORTFOLIO_ANALYST `marginal_exposure_effect`, `utilization_after`, `cluster_id` only if it equals a Core cluster id) | kinds LESSON and EPISODE_SUMMARY (absent from the RG enum), every prose field |
| TL-48 `get_job_result` | `status`, metrics with intervals, flags (enum), `n_prior_runs`, `evidence_class` | any message |
| TL-51 `get_strategy_report` | alias, stage, evidence rows computed by code (metric enum, value, interval, n), Champion/Challenger deltas, `n_exploratory_runs`, `evidence_class` | `change_reason`, known weaknesses, playbook and spec text |
| every other tool of P-RG | unchanged, because all fields are STRUCT (TL-T01 proves it per field) | none |

TL-48 and TL-51 are RESEARCH-class in GL section 3; they appear in P-RG only as the projections above. SC-D07 must say so (section 10). Not closed by this section: an injected advisor or a hallucinating governor can still steer through numbers and enums (section 9).

### 2.6 The local POSITION_MANAGER profile (D-33, O-03, PRV-12, PRV-13)

P-LOCAL-PM applies to every Form T POSITION_MANAGER episode on provider `ollama`, whatever the AAL. It has no entry path (no TL-31, no ADD), TL-34 only tightens and TL-35 only reduces.

Why a dedicated profile. The Ollama bridge resends every tool definition on each `/api/chat` turn (inference from OL-07: the loop calls `/api/chat` repeatedly with `tools`; REQUIRES_VERIFICATION, PRB-15), for up to 8 turns (AG-15). P-PM has 37 tools (36 without TL-31). At an estimated 150 to 300 tokens per definition that is about 5,000 to 11,000 tokens before any task data (estimate, REQUIRES_VERIFICATION: measure with the model's tokenizer in PRB-15). Historical development-hardware comparison only, not a runtime placement or capacity claim: the context an 8 GiB laptop GPU can hold is small: the Ollama default is 4,096 tokens below 24 GiB VRAM (OL-05, VERIFIED); `qwen3:8b` weights are a 5.2 GB download (providers.md 6.3); its published architecture is 36 layers, 8 key-value heads, head dimension 128 (VERIFIED, extract of the publisher's `config.json` for `Qwen/Qwen3-8B`, read 2026-10-09). The f16 KV cache is then 2 x 36 x 8 x 128 x 2 bytes = 147,456 bytes per token, about 0.14 MiB (my arithmetic), so roughly 1.1 GiB at 8,192 tokens and 1.7 GiB at 12,288 tokens, on top of weights and compute buffers and a display share; whether 8 to 12 thousand tokens stay fully on the GPU is inference to be measured (PRB-14 at 8192, 32768, 65536). What happens when a prompt exceeds `num_ctx` is not documented in the pages read (REQUIRES_VERIFICATION).

| ID | Rule |
|---|---|
| TL-L1 | P-LOCAL-PM has at most `runtime.tool.local_pm.max_tools` tools (6 today) and its definitions at most `runtime.tool.local_pm.def_token_budget` tokens |
| TL-L2 | Fit: `definition_tokens + prompt_tokens (L0-L3 and task packet) + max_calls x result_tokens + output_reserve` must not exceed `runtime.tool.local_pm.ctx_fit_fraction` x the measured fast-tier `num_ctx` of the model (PRB-14); `max_calls` is `runtime.tool.local_pm.max_calls`, which caps `episode.max_tool_calls` of a P-LOCAL-PM token below the bridge's 8 turns (AG-15), and `result_tokens` is the token count of `runtime.tool.local.max_result_chars`. The bridge sets `options.num_ctx` explicitly on every request (OL-05) and refuses to send an episode that would not fit; token counts are the API's if it reports them (REQUIRES_VERIFICATION) else a conservative estimate. Order of magnitude with the proposed defaults: 2,500 for definitions plus 4 results of about 700 tokens (2,000 characters at roughly 3 characters per token, estimate) is about 5,300 tokens before the prompt and the output reserve, so the check can pass only at a `num_ctx` well above the 4,096 default and is to be settled by measurement, not by this estimate |
| TL-L3 | Local results are compacted to `runtime.tool.local.max_result_chars` per result with the fixed per-tool field order of 3.1 |
| TL-L4 | If PRB-14 and PRB-15 do not show that TL-L2 holds for a registered model, no model is registered for local Form T POSITION_MANAGER. AI_LOCAL_ONLY then manages by `Guard` rules and exchange-side protection only (O-04), the dashboard says so, and the statement "reduce-only management by a local model" of D-33 is not available on this machine until measured |

## 3. Common contract

### 3.1 Result envelope

```json
{
  "tool": "submit_order", "tool_version": "1.0.0",
  "success": null, "tool_status": "UNKNOWN_OUTCOME", "outcome_class": "INDETERMINATE",
  "execution_known": false, "reason_codes": ["EXCH.INDETERMINATE"],
  "book": "LIVE", "as_of_utc_ns": 1791460000000000000, "data_age_ms": 0,
  "episode_id": "epi_...", "tool_call_id": "tcl_...",
  "instruction_to_ai": "Call get_order_status with this client_order_id; do not place again.",
  "untrusted_paths": [], "page": {"next_cursor": null, "truncated": false},
  "result": {"trade_intent_id": "ti_...", "intent_state": "DISPATCHED", "client_order_id": "ent-...",
             "exchange_order_id": null, "order_status": null, "filled_quantity": null,
             "remaining_quantity": null, "average_price": null, "symbol_state": "FROZEN"}
}
```

| Field | Rule |
|---|---|
| `success` | true or false; null only with UNKNOWN_OUTCOME |
| `tool_status`, `outcome_class`, `reason_codes` | closed sets of GL 2.12; `reason_codes[0]` is the primary code when `success` is not true |
| `execution_known` | null for tools that change nothing; for writes it mirrors `ExecEngine` |
| `book` | where the effect landed (BK-02); for a risk-reducing call on an existing object, that object's book |
| `as_of_utc_ns`, `data_age_ms` | one coherent snapshot; age of the oldest datum used; per-item `age_ms` where sources differ |
| `untrusted_paths` | JSON Pointer patterns naming TEXT strings (TL-D12); control and zero-width characters and markup stripped, length capped. AI-written records also carry `author_role` and `taint` |
| `evidence_class` | on results of TL-25 (RISK_UTILIZATION), TL-38 (SETUP_STATISTICS), TL-51 (EVIDENCE_SNAPSHOT) and the `admission` block of TL-20 with scope MONITORED (EXCHANGE_CONSTRAINTS; mapping to SC's "feasibility record" is REQUIRES_VERIFICATION): `CODE_RECORD` plus the class, set by `ToolGateway` for records computed by deterministic code (SC-D04 rule 4, SC-R07) |
| `page` | `next_cursor`, `truncated`; never silent; newest first; an oversized item loses optional fields in a fixed per-tool order |
| `result` | per-tool closed schema. Exchange objects use the A§15 names (A§15 `status` is `order_status` plus raw `exchange_status`) and add `verified_by` (STREAM, REST, JOURNAL, BOOK_ADAPTER) and `last_verified_utc_ns`; unknown values are null, never guessed |

`tool_call_id` is `tcl_` plus a ULID. Delivery: serialized JSON in a text block plus identical `structuredContent` with an `outputSchema` (TC-02, MCP-09); the text block is canonical because some CLIs may forward only text (RV-09).

### 3.2 Validation rules

| ID | Rule |
|---|---|
| TL-V1 | Symbols `^[A-Z0-9]{2,20}$`. Reads accept any eligible symbol. Risk-increasing writes (ENTER_*, ADD, quantity-increasing replace, loosening) need the symbol in `universe.active_set` (`RISK.SYMBOL_NOT_ACTIVE`, answered REJECTED_BY_RISK by `RiskEngine` RK-S0b; this is the tool-side statement of that rule, not a second check). Reduce-only, cancel-by-id and tightening writes need only a held trade or working order of this version inside `trade_scope`, whether or not the symbol is still active (RK-S1). Ids match GL 2.13 |
| TL-V2 | Prices and quantities are decimal strings; fractions and scores floats; times `_utc_ns` integers; every window and list is bounded |
| TL-V3 | Objects are closed: unknown keys rejected, not ignored. Enums closed, strings capped, control characters refused |
| TL-V4 | Tick and step rounding is Core's (BX-DC-17), reported in `result.adjustments[]`, and never flips a side, a direction or the loss side of a stop |
| TL-V5 | Referenced objects exist inside the token scope and are in a state the action needs |
| TL-V6 | Evidence references, one grammar everywhere (`ref`, section 6): `tc:<tool_call_id>[#<json_pointer>]` for a tool result (AG-11 G-1 Form T) or `ep:<hash8>#<fact_id>` for an Evidence Pack fact, `hash8` being the first 8 hex digits of the pack hash and `fact_id` the MI `Fact.fact_id` (AG-11 G-1 Form A). A list holds 1..16 refs. Each must resolve inside this cycle (this episode's calls, earlier episodes' calls, the cycle's pack facts) and the pointer must exist in the stored result (`TOOL.STALE_ARGUMENT_REF` or `NOT_FOUND`). Governance writes are narrower: TL-V13 |
| TL-V7 | Governance writes carry `base_version`; a stale base gives `TOOL.STALE_ARGUMENT_REF`; identical content on the same base returns the version already created, so a retry after UNKNOWN_OUTCOME is safe. A call whose content equals the current version is the pure cancel of a pending loosening (SC-D04 rule 2): `change_kind` NEUTRAL, any pending version superseded |
| TL-V8 | Lists take `limit` (default `runtime.tool.page.default_limit`, max `.max_limit`) and an opaque `cursor`; order is deterministic |
| TL-V9 | Resting-entry rule (EX-34). An ENTER_* or ADD of order type LIMIT must carry `time_in_force` (required by the schema, so nothing is coerced). While `exec.entry.resting_allowed` is false only IOC and FOK are accepted; GTC and GTX return `TOOL.INVALID_ARGUMENT`, path `time_in_force`, rule text "resting entries are disabled; use IOC or FOK". MARKET entries carry none. The same refusal applies to `replace_order` on an order of origin ENTRY or ADD. `GTD` is outside the AI's enum (BX-ORD-02); when the key is later true Core sends a requested GTC as GTD with `exec.entry.gtd_s` and reports it in `result.adjustments[]`. USER DEPARTURE 2026-10-09 (RD-Q-33): the user allowed resting limit entries from the start, so the class H key `exec.entry.resting_allowed` (owner EXECUTION, EX-34) takes the value true by default (EX-34 now carries this default, EXECUTION amendment of 2026-10-09); the refusal above then applies only if the user sets the key false, and the GTD conversion is the normal path for a requested GTC. A resting entry can fill while the Linux product runtime is offline before any stop exists on the exchange: the armed stop stays optional until proven, and with no demo account it is unproven (RD-Q-29); the entry-to-stop window is printed in the GO LIVE package. Reduce-only closes, take-profit LIMITs and cancels are not entries and may be GTC. TL-13 reports `order_policy.resting_entries_allowed` so the AI need not probe. The dispatch-time recheck is EX-03 |
| TL-V10 | `TOOL.UNVERIFIED_ONLY_BASIS` (MI-N3, M§74). For ENTER_LONG, ENTER_SHORT and ADD, `decisive_factors[]` (Form A: the Decision's list; Form T: the body's, 5.1) is checked by the class of each ref (table below): (a) at least one decisive factor holds a ref of class MARKET, ANALYSIS or STATE; (b) every decisive factor holds at least one ref that is not a NEWS item with `usable_as_sole_basis=false`; a factor whose refs are all such items is not decisive and fails. `usable_as_sole_basis` is read from Core's stored news record (true iff MI `verification` is OFFICIAL or CORROBORATED), never from AI text, and `sch.news.verified` is overwritten from it. Technical or derivatives evidence may stand alone (MI-N3). The check is structural: it cannot detect a rumor-driven entry that also cites a trivial market fact. What closes that gap is the quarantine (2.2: FINAL_DECISION never sees raw news), AG G-4 (`verified=false` cannot be decisive) and the Risk Engine |
| TL-V11 | LR-41. An ENTER_* or ADD whose `reason_codes` (the body's, or the Decision's in Form A) contain a code of `runtime.tool.entry.forbidden_agent_codes` (default `AGENT.INSUFFICIENT_EVIDENCE`) returns `TOOL.INVALID_ARGUMENT`, path `reason_codes`, rule text "an entry cannot carry AGENT.INSUFFICIENT_EVIDENCE; choose NO_TRADE with a watch". In Form T the final Decision is checked against the same list; a contradiction found there cannot undo an executed intent, so Core flags it `ENTRY_CONTRADICTION` in the decision log (AG-12 `flags[]`, vocabulary addition) |
| TL-V12 | Free-text fields of writes (`rationale`, `statement`, `change_reason`, `note`, `thesis`) are stripped of control characters and markup, capped (section 8), and scanned by the deterministic instruction scan (AG I-4). A flagged field is stored with `injection_flag`, returned as null by every later read, and raises a security event; the write is not refused. The scan runs again at read time for TL-37, TL-39 and TL-41, and a flagged block is dropped for FINAL_DECISION and POSITION_MANAGER (AG I-7). The scan is heuristic and incomplete (AG AS-05): a layer, not the control |
| TL-V13 | Governance evidence. `evidence_refs` of TL-27..29 resolve only to (i) calls of the RISK_GOVERNOR's own episode (`tc:`) or (ii) facts of its GOVERN packet (`ep:` with the first 8 hex digits of `govern_packet_hash`, AG GV-2; the packet's `fact_id` format is AG's, REQUIRES_VERIFICATION). A ref into another episode, an advisor output or a lesson returns `TOOL.INVALID_ARGUMENT`, path `evidence_refs`. SC-D04 rule 4 adds the evidence-class test for LOOSEN and MIXED |

Class of a reference (input of TL-V10; the class of an `ep:` fact follows the MI feature that produced it, MI-F01..F12 MARKET or ANALYSIS, MI-F13 CONTEXT, news facts NEWS; the exact kind-to-class map is MI's, section 10):

| Class | Source | Satisfies TL-V10 (a) |
|---|---|---|
| MARKET | TL-01..06 | yes |
| ANALYSIS | TL-14..21 | yes |
| STATE | TL-07..09, 11..13 | yes |
| CONTEXT | TL-44, 45 | no |
| NEWS | TL-42, 43; `sch.news` items | no; TL-V10 (b) applies |
| RISK, MEMORY, JOB | TL-24..26; TL-37..41; TL-46..51 | no |

### 3.3 Status mapping and error layers

`OK` means processed to a definitive outcome; read `success`. `outcome_class` and `execution_known` are null for reads. `isError` is true only for INVALID_ARGUMENT and INTERNAL_FAULT (TC-03); the envelope still travels in the text block. Writes that end NOT_SENT have `execution_known=true`.

| Layer | Condition | `tool_status` | `success` | `outcome_class` | `execution_known` | Codes |
|---|---|---|---|---|---|---|
| TL-E1 | unknown tool, malformed request | JSON-RPC error, no envelope | - | - | - | only MCP-reserved codes (MCP-03) |
| TL-E2 | all data stale or invalid; no source (partial data: OK with per-item `status`) | STALE_DATA; NOT_FOUND | false | - | - | `NTC.STALE_MARKET_DATA`, `NTC.INVALID_PRICE`, `NTC.MISSING_ORDER_BOOK`; `TOOL.DATA_UNAVAILABLE` |
| TL-E3 | bad argument or rule breach; bad or stale reference; not authorized or no lease | INVALID_ARGUMENT; NOT_FOUND; NOT_ALLOWED | false | NOT_SENT | true | `TOOL.*` (including `UNVERIFIED_ONLY_BASIS`, `LEASE_NOT_HELD`, `SYMBOL_NOT_ADMISSIBLE`), `SYS.CLASS_VIOLATION` |
| TL-E4 | gate closed; Risk reject | MODE_BLOCKED, SYMBOL_FROZEN, EXCHANGE_DEGRADED; REJECTED_BY_RISK | false | NOT_SENT | true | `MODE.*`, `NTC.*`; `RISK.*` (R), including `POSITION_CONFLICT` |
| TL-E5 | accepted, clipped or recorded | OK | true | ACCEPTED | true | `RISK.SIZE_CLIPPED` with `RISK.LIMIT_*` (C); `MODE.RECORDED_ONLY` in OBSERVE |
| TL-E6 | definitive reject; state conflict; retryable failure; auth or clock; rate limit | OK; OK; EXCHANGE_DEGRADED; EXCHANGE_DEGRADED; RATE_LIMITED | false | REJECTED; STATE_CONFLICT; RETRYABLE_FAILURE; AUTH_OR_CLOCK; RATE_LIMITED | true; true (actual state returned); as `ExecEngine` verified | `EXCH.*` |
| TL-E7 | indeterminate or write deadline; infrastructure fault | UNKNOWN_OUTCOME; INTERNAL_FAULT | null; false | INDETERMINATE; NOT_SENT before journaling, else UNKNOWN_OUTCOME | false; accordingly | `EXCH.INDETERMINATE`; `SYS.INTERNAL_FAULT`, `CONFIG_INVALID`, `AUDIT_WRITE_FAILED`; `TOOL.DEADLINE_EXCEEDED` (reads) |
| TL-E8 | governance write refused, nothing applied | INVALID_ARGUMENT (incomplete set, evidence missing); MODE_BLOCKED (rate-limited, not confirmed) | false | NOT_SENT | true | `SYS.POLICY_INCOMPLETE`, `SYS.EVIDENCE_REQUIRED`; `SYS.GOVERNANCE_RATE_LIMITED`, `SYS.GOVERNANCE_NOT_CONFIRMED` |

`AGENT.*` codes are written by the AI inside outputs and `PROV.*` codes describe episode outcomes (AI_PROVIDERS); no tool returns them.

### 3.4 AI-facing wording (fixed; `{x}` filled by Core)

| Code | Wording |
|---|---|
| `TOOL.NOT_ALLOWED_FOR_ROLE` | Not available to your role in this cycle. |
| `TOOL.LEASE_NOT_HELD` | You do not hold the write lease for `{scope}`; another cycle owns it or yours expired. Nothing was executed; stop writing and finish with what you hold. |
| `TOOL.INVALID_ARGUMENT`, `SCHEMA_VIOLATION` | Argument `{path}` breaks `{rule}`. Nothing was executed; correct it and call again. |
| `TOOL.UNVERIFIED_ONLY_BASIS` | The entry rests only on unverified news (`{factor}`). Nothing was executed; add market or analysis evidence for it, or choose NO_TRADE. |
| `TOOL.SYMBOL_NOT_ADMISSIBLE` | Symbol not admissible now: `{reason}`. Nothing was changed for it. |
| `TOOL.CALL_BUDGET_EXHAUSTED`, `EPISODE_EXPIRED`, `DEADLINE_EXCEEDED` | Budget used up / episode ended: finish with the evidence you hold. / Not finished in time; nothing was changed. |
| `TOOL.NOT_FOUND`, `STALE_ARGUMENT_REF`, `DATA_UNAVAILABLE` | Unknown in your scope / out of date: re-read and decide again. / Data not available: do not estimate it. |
| `MODE.STAGE_NOT_ELIGIBLE`, `BOOK_DISABLED`, `WIND_DOWN_REDUCE_ONLY` | This strategy version cannot send risk-increasing intents now / the book is closed to intents / wind-down accepts only reductions, cancels and tighter protection. |
| `MODE.RECORDED_ONLY` (I), `OFFLINE_RUNG` (I) | Recorded in the OBSERVE book, nothing sent. / Offline evidence, not a live or paper outcome. |
| `EXCH.REJECTED_FILTER`, `_MARGIN`, `_REDUCE_ONLY`, `_OTHER`, `RETRYABLE_FAILURE` | The exchange refused the order (symbol rule, margin, would add exposure, other) or could not process it. No order exists; a new attempt is a new decision. |
| `EXCH.RATE_LIMITED`, `AUTH_OR_CLOCK` | Wait `{retry_after_ms}` and verify state first. / The system cannot use the exchange now; do not retry. |
| `EXCH.STATE_CONFLICT`, `INDETERMINATE` | The order's state does not allow this; the actual state is returned. / Outcome unknown: call `get_order_status` with the `client_order_id`; do not place again. |
| `EXCH.SYMBOL_RESTRICTED`, `ACCOUNT_RESTRICTED` | Reductions only on this symbol / the account is restricted. |
| `RISK.*` | `{limit label}`: requested `{x}`, allowed `{y}`, limit set v`{n}`. Fixed: NO_STOP "A stop is mandatory."; STOP_WRONG_SIDE "The stop must lie on the loss side of the mark price."; STOP_BEYOND_LIQUIDATION "The stop must trigger before liquidation."; STOP_LOOSENING_REFUSED "A stop only tightens."; STOP_ALREADY_CROSSED "The mark has already crossed this stop; use close_position."; POSITION_CONFLICT "A position or entry already exists on this symbol; use ADD or close it first."; INV_* "An invariant forbids this sizing."; CALC_FAILURE "Risk could not be computed; treated as rejected."; SIZE_CLIPPED "Size reduced to `{y}`."; DUPLICATE_INTENT "This intent exists; its state is returned." |
| `NTC.*` | No new entries: `{condition}`. Clears when `{rule of GL 2.12}`. Management and reductions are unaffected unless stated. |
| `SYS.*` | INTERNAL_FAULT, CONFIG_INVALID "Internal fault; nothing is assumed; the operator is informed."; CLASS_VIOLATION "You cannot change this key."; AUDIT_WRITE_FAILED "Not applied: the change could not be audited."; POLICY_INCOMPLETE "Required keys are missing: `{keys}`."; EVIDENCE_REQUIRED "A governance change needs a rationale and, for a loosening, a code-written evidence record of the matching class. Nothing was applied."; GOVERNANCE_RATE_LIMITED "A loosening on this target was accepted too recently; retry after `{retry_after_s}`. Tightening is always possible."; GOVERNANCE_NOT_CONFIRMED "A confirming review did not confirm `{keys}`. Nothing was applied." |

### 3.5 Versioning

Each tool has `tool_version` (semver of its schemas). The manifest lists name, version, schema hash and the profile variant (default or RG), and for every profile (2.2) its exact tool list and list hash; its `manifest_hash` goes into every episode audit record and `Gateway` compares tool names with the init report (PRV-04). Optional additions are minor; a new required argument, a removed field or a changed enum meaning is major and needs a prompt-bundle review (AI_AGENT). Names are never renamed (GL rule 2); a schema change is a human-approved release, not an AI action (A§29). The shim answers `server/discover` and the legacy handshake because the CLI's era is unknown (MCP-03, MCP-04).

## 4. Tool catalogue

Names, classes and role sets follow GL section 3 as amended; the exact tool list of each profile is 2.2 and is authoritative where the Roles column abbreviates (ALL = every profile that lists the tool; B and the profile ids are defined in 2.2; "RG*" = structured projection, 2.5). All 51 tools are enabled in every online book and gated by 2.4. The table fixes names, types, bounds and requiredness; normative JSON Schemas are generated from typed models in the implementation phase, with full schemas for the intent body, the evidence reference, the header, the claims element and the `sch.*` outputs in sections 5 and 6. `*` required; `tf` is one of `1m 3m 5m 15m 30m 1h 4h 1d`; list tools take `limit` and `cursor` (TL-V8). Effect, if unmarked: read-only and idempotent. **M** writes an AI record; **G** audited, versioned governance write; **X** exchange-affecting, only through `ExecEngine`; **J** starts a `LabWorker` job; **ID** deterministic intent id (5.4).

| TL | Tool | Arguments | `result` data | Roles | Effect, limits, validation |
|---|---|---|---|---|---|
| 01 | `get_market_data` | `symbols*` 1..10 | per symbol: `status` OK/STALE/INVALID, last, mark, index, bid, ask, spread_bps, 24h change and volume, funding_rate, next_funding_utc_ns, `age_ms` | ALL | a STALE symbol carries no values (M§55); all stale: STALE_DATA |
| 02 | `get_candles` | `symbol*, tf*, limit, end_utc_ns, include_open` | bars `[t_open_utc_ns,o,h,l,c,v]`, `complete`, `gaps[]` | ALL except LOCAL-PM | closed bars by default; `limit` ≤ `runtime.tool.candles.max_bars`; gaps reported, never filled |
| 03 | `get_order_book` | `symbol*, depth` | bids, asks, spread_bps, imbalance_top_n, `book_age_ms` | ALL except LOCAL-PM | `depth` ≤ `runtime.tool.orderbook.max_depth`; invalid or resyncing book: STALE_DATA `NTC.MISSING_ORDER_BOOK` |
| 04 | `get_funding_rate` | `symbol*, history_n` | rate, next time, interval_h, history, `predicted` | ALL except LOCAL-PM | `predicted` is null unless a source is verified (BX §13 lists only `lastFundingRate` and `nextFundingTime`): REQUIRES_VERIFICATION |
| 05 | `get_open_interest` | `symbol*, period, n` | current, history, `source` | ALL except LOCAL-PM | polled and stored locally; no stream (BX §13) |
| 06 | `get_liquidations` | `symbol*, window_s` | events, counts, `label: SAMPLE` | ALL except LOCAL-PM | the stream is a sample (BX §13) |
| 07 | `get_positions` | `symbol?` | trades: `trade_id`, symbol, direction, quantity, entry, mark, unrealized_R, liquidation_distance_fraction, adl_rank, leverage, `protection`{status, stop, tps, trailing}, trade state | ALL | exchange-confirmed (BX-ACC-06); STALE_DATA during a resync |
| 08 | `get_balance` | - | margin_used, available, unrealized, realized_today as equity fractions; `equity` only if allowed (1.4 items 4 and 6: LOCAL episodes, ANSWERED 2026-10-09, RD-Q-21) | ALL except LOCAL-PM | |
| 09 | `get_open_orders` | `symbol?, kind?` | ids (`client_order_id` of our own orders, pattern `<role3>-<ULID>`, GL 2.13; null for a `foreign` order, whose id is an exchange-side string and TEXT, so the tool stays text-free for P-RG), `kind` ORDER/ALGO, origin, side, type, price, trigger, quantity, filled, status, reduce_only, `trade_id`, `foreign` | ALL | reads both stores; either failing is STALE_DATA, never "missing" (BX-DC-06) |
| 10 | `get_order_status` | `order_ref*` (client id; exchange id plus symbol; or algo ids) | order group (5.3), `verified_by` | ADV, FD, PM, LOCAL-PM | one exchange read per object per `runtime.tool.rest_read.min_interval_ms`; NOT_FOUND only if the journal lacks the id; absent inside the settle window = pending (BX-DC-05) |
| 11 | `get_trade_history` | `symbol?, book?, since_utc_ns?` | closed trades: R, costs_R, regimes, holding_s, `exit_reason`, `loss_class`, `book` | ALL except LOCAL-PM | real and hypothetical never mixed (INV-16) |
| 12 | `get_portfolio_state` | - | exposure by direction, clusters, open_risk_R, drawdown_fraction, daily and weekly result_fraction, per-limit `{used, limit, version}`, position count | ALL except LOCAL-PM | no benchmark (INV-17) |
| 13 | `get_system_status` | - | state, book, ceiling, `live_authorized`, AAL, entry_gate{open, reasons}, `order_policy`{resting_entries_allowed}, symbol states, data freshness, clock offset, `on_ac_power`, provider summary, self-pause | ALL except LOCAL-PM | answers in every state; no secret or benchmark; `order_policy` is a derived boolean, a non-sensitive projection of `exec.entry.resting_allowed` (GL 2.14) |
| 14 | `analyze_market` | `symbol*, tfs` | per tf: trend_state, key_levels, volatility, volume_z, divergences, `feature_version` | ALL except LOCAL-PM | facts, no recommendation field; cached per candle close |
| 15 | `calculate_indicators` | `symbol*, tf*, indicators*` ({id, params}), `n` | series per indicator | ALL except LOCAL-PM | at most 8 per call; ids from the versioned registry (MARKET_INTELLIGENCE) |
| 16 | `get_market_regime` | `symbol*` | `RegimeState` (GL 2.7) | ALL except LOCAL-PM | |
| 17 | `get_multi_timeframe_view` | `symbol*` | state per timeframe, alignment, conflicts | ALL except LOCAL-PM | all eight timeframes |
| 18 | `get_volume_profile` | `symbol*, tf*, window_bars, bins` | POC, value area, bins | ALL except LOCAL-PM | `window_bars` ≤ 1000, `bins` ≤ 100 |
| 19 | `get_correlation_matrix` | `symbols*` 2..20, `window_h`, `tf` | matrix, clusters, sample size | ALL except LOCAL-PM | `window_h` ≤ 720 |
| 20 | `get_opportunities` | `min_score?`, `scope?` (ACTIVE default, MONITORED) | ranked `opportunity_id`, symbol, setup, side_hint, score 0..100, breakdown, `in_active_set`; scope MONITORED adds per symbol outside the active set `admission`{`admissible`, `reasons[]` (NOT_MONITORED, HISTORY_SHORT, SAMPLES_INSUFFICIENT, DEPTH_THIN, SPREAD_WIDE, DATA_STALE, NTC_ACTIVE), `depth_cover_min`, `spread_bps_max`, `rank`, `in_top_k`, `as_of_utc_ns`} | ALL except LOCAL-PM | deterministic `OppEngine` output; the AI may also trade an opportunity of its own on the cycle's `trigger_ref`. MONITORED rows never wake ENTRY and are the evidence for widening the active set (MI-U8); the `admission` block carries `evidence_class` EXCHANGE_CONSTRAINTS |
| 21 | `estimate_execution` | `symbol*, side*, sizing*, order_type` | spread_bps, slippage_bps, fee_bps, grade, `model_id` | ALL except LOCAL-PM | labelled estimate (book walk, fee tier) |
| 22 | `create_watch` | `symbol?, condition*` (kind LEVEL_CROSS, INDICATOR, TIME, FUNDING_CHANGE, OI_CHANGE; params), `ttl_s*`, `wake_cycle*` | `watch_id` (`wch_`), expiry | FD, PM, RA | **M**; ≤ `ai.watch.max_active`; `ttl_s` ≤ `runtime.tool.watch.max_ttl_s`; idempotent on content hash; only wakes (Scheduler budgets apply) |
| 23 | `cancel_watch` | `watch_id*` | status | FD, PM, RA | **M**; idempotent |
| 24 | `calculate_risk` | `action*` plus the target tool's body without `decision_id` | `verdict` APPROVED / APPROVED_CLIPPED / REJECTED, allowed size, max_loss_equity_fraction, risk_reward, effective_leverage, liquidation_distance_fraction, binding_limits, `limit_set_version`, entry_gate | ADV, FD, PM, RG | no side effect, reserves nothing, consumes no intent id; same `RiskEngine.evaluate` path as submit; the binding check runs at submit against the then-current limits (INV-06) |
| 25 | `get_risk_limits` | - | current `RiskLimitSet` (schema: RISK_PORTFOLIO) with authored value, effective value and release condition per key (RK-27), utilization, version, `status` | ALL except LOCAL-PM; RG* | `evidence_class` RISK_UTILIZATION; RG variant in 2.5 |
| 26 | `get_promotion_policy` | - | current `PromotionPolicy`; per version stage and gate status; `status` | ALL except LOCAL-PM; RG* | RG variant in 2.5 |
| 27 | `set_risk_limits` | `base_version*, limits*, rationale*, evidence_refs*` | `new_version`, `status` PENDING or ACTIVE, `effective_from`, `change_kind` (BOOTSTRAP, TIGHTEN, NEUTRAL, LOOSEN, MIXED), per-key diff with its change kind, `change_flags`, `audit_seq` | RG | **G**; GOVERN cycle, `GOV` lease; audit first (INV-20); Core checks types, domains, completeness, exchange feasibility, never appetite (D-09); evidence refs per TL-V13; pending, delay, rate limit and confirmation per SC-D04 (TL-E8); `LIMITS_CHANGED`, loosening flagged; the pure cancel is TL-V7 |
| 28 | `set_promotion_policy` | `base_version*, policy*, rationale*, evidence_refs*` | as TL-27 | RG | **G**; missing required keys: `SYS.POLICY_INCOMPLETE`, nothing applied; `POLICY_CHANGED` |
| 29 | `set_active_universe` | `base_version*, symbols*, rationale*, evidence_refs*` | `active_set`, added, removed, `change_kind`, `change_flags`, `rejected_inadmissible[]` ({symbol, reasons[]}), `status`, `effective_from` | RG | **G**; Core reads the stored admission record of each added symbol, never AI numbers (MI-U4); a symbol failing it is not added and is listed in `rejected_inadmissible[]`, and the rest of the change applies (MI-U5); when nothing remains to apply there is no new version and no audit row for a change, and the primary code is `TOOL.SYMBOL_NOT_ADMISSIBLE`; removals are never delayed; a removed symbol with an open trade stays Held under reduce-only management (TL-V1). USER DEPARTURE 2026-10-09 (RD-Q-37): the default content of the active set is every admissible symbol computed by code under gates the AI cannot loosen (MARKET_INTELLIGENCE 4); the checks of this tool are unchanged (MI-U1..U9), and how an AI removal interacts with the automatic inclusion is open (README RD-Q-52; interim rule in MARKET_INTELLIGENCE 4, tier A: a removal stays in force and code never adds the symbol back); the admission gate is also re-evaluated at every ENTRY decision (MI-U7, review DA-11) |
| 30 | `request_limit_review` | `reason*` (DRAWDOWN, LIMIT_BINDING, REGIME_SHIFT, NEW_EVIDENCE, EXEC_QUALITY, OTHER), `evidence_refs*` | `review_request_id` (`rvr_`) | FD, PM, TR, RA | **M**; queues a GOVERN cycle; one per reason per `runtime.tool.review.cooldown_s`; changes nothing itself; reason DRAWDOWN is accepted only while `RiskEngine` reports utilization above `risk.inv.warn_fraction` for a loss limit, from its own state and not from the argument, else `TOOL.INVALID_ARGUMENT` and nothing is queued (RK-29); the request reaches the governor only as {reason, role, count} (TL-P3) |
| 31 | `submit_order` | intent body plus `decision_id*` (5.1) | intent, risk, order, protection, observed (5.3) | FD; PM (ADD) | **X**, **ID**; TL-C11, TL-C12, TL-V9..V11; section 5 |
| 32 | `cancel_order` | `order_ref*, decision_id*` | order group | FD, PM | **X**, **ID** (Core resolves `order_ref` to `target_ref`); one id per call, never blanket; refuses stop, trailing and foreign orders (TL-34 moves protection); a terminal order returns its state |
| 33 | `replace_order` | `order_ref*, new_price?, new_quantity?, decision_id*` | order group | FD, PM | **X**, **ID**; LIMIT only (BX-CXL-04); TL-V9 for orders of origin ENTRY or ADD; Core adds `modifyId` (BX-CXL-05); a set `pending_op` gives STATE_CONFLICT |
| 34 | `modify_protection` | `trade_id*, stop?, take_profit?, trailing?, decision_id*` | protection after, `change_kind`, `unprotected_interval_ms` | FD, PM, LOCAL-PM | **X**, **ID**; stop removal impossible (`RISK.NO_STOP`); loosening goes through Risk (EX-50: refused by default; ANSWERED 2026-10-09, RD-Q-15, default adopted: a stop only tightens, `exec.stop.loosen_policy` = REFUSE); new-then-old if two protections can coexist (BX-PROBE-06), else cancel-place-verify with emergency close (BX-DC-08) |
| 35 | `close_position` | `trade_id*, fraction*` (0,1], `method*` MARKET/LIMIT, `limit_price?`, `exit_reason*` (GL 2.8 group A), `decision_id*` | order group, remaining quantity, protection resized | FD, PM, LOCAL-PM | **X**, **ID**; reduce-only (INV-04); below 1 is REDUCE, 1 is CLOSE |
| 36 | `pause_trading` | `duration_s*, reason*` (UNCERTAIN_STATE, ANOMALY, DISAGREEMENT, OTHER) | `pause_until_utc_ns` | FD, PM | **M**; ≤ `ai.pause.max_s`; sets `NTC.SELF_PAUSE`; the AI cannot extend or lift it |
| 37 | `query_journal` | `kind*` (TRADE, DECISION, MISTAKE, LESSON, ADVISOR_OUTPUT, EPISODE_SUMMARY), `filter` | structured records with `book` | ALL except LOCAL-PM; RG* | `limit` ≤ `runtime.tool.journal.max_items`; free text untrusted and carrying `author_role`, `taint`; no chain of thought exists (A§44). RG variant: kinds TRADE, DECISION, MISTAKE, ADVISOR_OUTPUT only, structured fields (2.5) |
| 38 | `get_setup_statistics` | `setup_id*, regime?, strategy_version_id?` | windows RECENT, MEDIUM, LONG: n, win_rate, avg_R, avg_loss_R, max_drawdown, CI, last_observed, `validation_status` | ALL except LOCAL-PM | below `inv.evidence.min_n_floor`: `INSUFFICIENT_DATA`, null estimates (E-06); recent never alone (E-07); `evidence_class` SETUP_STATISTICS |
| 39 | `get_lessons` | `scope?` | validated lessons: `lesson_id`, statement, evidence n | ALL except RG and LOCAL-PM | statement is TEXT, untrusted, `taint` shown; absent from P-RG (2.5) |
| 40 | `write_lesson` | `statement*, kind*, scope, evidence_refs*` | `lesson_id` (`les_`), CANDIDATE | TR, RA | **M**; never changes live behaviour (M§28); `Learn` validates; dedupe on content hash; TL-V12; Core stamps `author_role`, `taint` |
| 41 | `get_playbook` | `strategy_version_id?` | sections, supported regimes, known weaknesses | ALL except RG and LOCAL-PM | TEXT, untrusted (AG I-7: arrives only in an L6 block); absent from P-RG (2.5) |
| 42 | `get_news` | `symbol?, since_utc_ns?` | per item: `item_id` (MI `news_id`), `source_id`, `source_class`, `published_utc_ns`, `ingested_utc_ns`, `reliability` A..D, `verification` (OFFICIAL, CORROBORATED, SINGLE_SOURCE, UNVERIFIED_RUMOR), `usable_as_sole_basis`, `symbols[]`, headline, summary | NEWS_ANALYST (lenses NEWS, SENTIMENT), RA | headline and summary are TEXT, untrusted; `usable_as_sole_basis` is true iff `verification` is OFFICIAL or CORROBORATED (M§74, TL-V10); no source: `TOOL.DATA_UNAVAILABLE`; absent from P-FD and P-ADV (AG I-2) |
| 43 | `get_sentiment` | `symbol?, source?` | indices: name, value, as_of | NEWS_ANALYST (lenses NEWS, SENTIMENT), RA | where legitimately available, else DATA_UNAVAILABLE; same exclusion as TL-42 |
| 44 | `get_onchain_metrics` | `asset*, metrics*` | series with source | ADV, FD, RA | where available, else DATA_UNAVAILABLE; text-free: ids, numbers, enums only (TL-T01) |
| 45 | `get_macro_context` | `horizon_h` | calendar events (`event_kind` enum, time, importance enum), cross-asset correlations (DERIVED) | ADV, FD, RA | `horizon_h` ≤ 168; text-free like TL-44 |
| 46 | `run_backtest` | section 7 | `job_id`, status | RA | **J** |
| 47 | `run_simulation` | section 7 | `job_id`, status | RA | **J** |
| 48 | `get_job_result` | `job_id*` | status, metrics, flags, `evidence_class` | RA; RG* | RG variant in 2.5 |
| 49 | `propose_hypothesis` | `statement*, kind*` (SETUP, FILTER, EXIT, RISK_OBSERVATION, PROMPT_PROPOSAL), `expected_observable*, evidence_refs*` | `hypothesis_id` (`hyp_`) | RA | **M**; queued for the Lab; no production effect; PROMPT_PROPOSAL is read by humans only (A§29); TL-V12 |
| 50 | `propose_strategy_version` | `strategy_id?, parent_version_id?, spec*, agent_profile_ref?, change_reason*, evidence_refs*` | `strategy_version_id`, stage LAB, validation report | RA | **M**; `spec` is data in the Strategy Spec format (LEARNING_RESEARCH), never code; `agent_profile_ref` names a registered prompt bundle (routing, ensemble, debate keys are class H); promotion only by `Promo`; TL-V12 on its text fields |
| 51 | `get_strategy_report` | `strategy_version_id?` | version list, or evidence, stage, Champion/Challenger comparison, `n_exploratory_runs` | RA, FD; RG* | evidence rows are computed by code (INV-13), `evidence_class` EVIDENCE_SNAPSHOT; RG variant in 2.5 |

## 5. Trade Intent submission contract (M§58, A§13, A§15)

The AI reaches an exchange only as: AI, `submit_order` (or a management tool), Trade Intent, `RiskEngine`, `ExecEngine`, adapter (TL-D15). `ToolGateway` validates, journals and publishes the intent, receives the Risk verdict and later the `ExecutionReport`; it holds no reference to `ExecEngine` or to an `Adapter` (INV-03). DecisionType to tool (GL 2.8): ENTER_LONG, ENTER_SHORT, ADD to TL-31; REDUCE, CLOSE to TL-35; MOVE_PROTECTION to TL-34; CANCEL_ORDER to TL-32; REPLACE_ORDER to TL-33; NO_TRADE and HOLD call nothing.

### 5.1 Intent body (arguments of TL-31 = this body plus `decision_id`)

```json
{ "$id": "tl:IntentBody/1", "type": "object", "additionalProperties": false,
  "required": ["symbol","action","order_type","sizing","protection","invalidation","thesis","confidence",
               "decisive_factors","evidence_refs"],
  "properties": {
    "symbol": {"$ref":"#/$defs/symbol"},
    "action": {"enum":["ENTER_LONG","ENTER_SHORT","ADD"]},
    "side": {"enum":["BUY","SELL"]},
    "trade_id": {"$ref":"#/$defs/trade_id"},
    "order_type": {"enum":["MARKET","LIMIT"]},
    "entry_price": {"$ref":"#/$defs/decimal"},
    "time_in_force": {"enum":["GTC","IOC","FOK","GTX"]},
    "sizing": {"type":"object","additionalProperties":false,"required":["basis","value"],
      "properties":{"basis":{"enum":["RISK_FRACTION","NOTIONAL_FRACTION"]},
                    "value":{"type":"number","exclusiveMinimum":0,"maximum":1}}},
    "leverage_request": {"type":"integer","minimum":1},
    "protection": {"type":"object","additionalProperties":false,"required":["stop"],"properties":{
      "stop": {"$ref":"#/$defs/trigger"},
      "take_profit": {"type":"array","maxItems":3,"items":{"$ref":"#/$defs/take_profit"}},
      "trailing": {"$ref":"#/$defs/trailing"}}},
    "opportunity_id": {"$ref":"#/$defs/opp_id"},
    "invalidation": {"type":"object","additionalProperties":false,"required":["price"],
      "properties":{"price":{"$ref":"#/$defs/decimal"},"note":{"type":"string","maxLength":200}}},
    "thesis": {"type":"string","maxLength":600}, "confidence": {"$ref":"#/$defs/f01"},
    "reason_codes": {"type":"array","maxItems":5,"items":{"$ref":"#/$defs/agent_code"}},
    "decisive_factors": {"$ref":"#/$defs/decisive_factors"},
    "evidence_refs": {"type":"array","minItems":1,"maxItems":16,"items":{"$ref":"#/$defs/ref"}}},
  "allOf": [{"if":{"properties":{"order_type":{"const":"LIMIT"}}},"then":{"required":["entry_price","time_in_force"]}},
            {"if":{"properties":{"action":{"const":"ADD"}}},"then":{"required":["trade_id"]}}] }
```

`$defs`: id patterns per GL 2.13 (`trade_id`, `opp_id`) and `symbol` per TL-V1; `decimal` a non-negative decimal string; `f01` a float in [0,1]; `agent_code` the `AGENT.*` set of GL 2.12; `ref` the single evidence-reference grammar (TL-V6, section 6); `trigger` {`trigger_price`, `working_type` MARK_PRICE or CONTRACT_PRICE}; `take_profit` {`trigger_price`, `fraction_of_position`}; `trailing` {`activation_price`, `callback_rate`}; `decisive_factors` 1..5 items {`kind` (TREND, STRUCTURE, MOMENTUM, DERIVATIVES, LIQUIDITY, REGIME, EXECUTION, PORTFOLIO, SETUP_STATS, NEWS, SENTIMENT, ONCHAIN_MACRO), `refs` 1..4 `ref`, `statement` (cap `statement`, section 8)}, every ref also listed in `evidence_refs`. Field names follow AG-03: `entry_price` (not a limit-price name), `sizing.value`, and `side`, which is optional here because Core derives it (BUY for ENTER_LONG, SELL for ENTER_SHORT, the trade's direction for ADD) and rejects a different value. `GTD` and `RPI` are excluded (BX-ORD-02); TL-V9 governs `time_in_force`. `RISK_FRACTION` is the equity fraction lost if the stop fills; Core converts it to quantity from stop distance, filters and current limits. `thesis`, `note` and `statement` never drive logic (M§11). TL-V10 and TL-V11 read `decisive_factors` and `reason_codes`.

| Supplied by the AI | Derived or fixed by Core |
|---|---|
| symbol, action, `trade_id` (ADD), optional `side`, order type, entry price, time in force, sizing, leverage request, protection, `opportunity_id`, invalidation, thesis, confidence, reason codes, decisive factors, evidence refs, reserved `decision_id` | `trade_intent_id` (5.4: `strategy_version_id` and `trigger_ref` of the token, `book`, `trade_ref` = `trade_id` or NEW, `target_ref` NONE, `leg`); `book` (new entry: effective rung, BK-02; ADD: the trade's book); `client_order_id`, `client_algo_id`; quantity; effective leverage = min(request, current limit, exchange bracket) (INV-14); `reduceOnly` by action (INV-04); default `workingType`, `newOrderRespType` (BX-CFG-06), `recvWindow`, `modifyId` |

### 5.2 Pipeline

```mermaid
sequenceDiagram
  participant A as AI via CLI
  participant S as Shim
  participant T as ToolGateway
  participant R as RiskEngine
  participant X as ExecEngine
  participant E as Adapter for the book
  A->>S: tools/call submit_order
  S->>T: request frame with deadline
  T->>T: TL-C1 to C12, V rules, derive ids, entry gate
  T-->>S: ack tool_call_id
  T->>R: TRADE_INTENT_CREATED, intent RECEIVED and journaled
  R-->>T: verdict returned synchronously
  alt rejected
    T-->>S: result frame REJECTED_BY_RISK
  else approved
    R->>X: TRADE_APPROVED on the Bus
    T-->>S: ack trade_intent_id
    X->>X: journal DISPATCHED then SENT, mint client_order_id
    X-->>T: ack client_order_id
    X->>E: order per book
    E-->>X: ack, fills or timeout
    X->>X: verification read, stop at first fill, join read
    X-->>T: ExecutionReport
    T-->>S: result frame with the envelope
  end
  S-->>A: content and structuredContent
```

This is the flow of GL 2.10, EX-02 and AR-E-04: the verdict returns synchronously to the tool call, `ExecEngine` acts on `TRADE_APPROVED`, and the report returns to the waiting call. A closed entry gate rejects before an intent exists (MODE_BLOCKED); a Risk reject leaves a REJECTED intent. Later reads show exchange state, never the AI's belief (A§14).

### 5.3 Result (what `ExecEngine` returns to the AI)

| Group | Fields |
|---|---|
| intent | `trade_intent_id`, `revision`, `intent_state` (GL 2.11), `revision_decision_id` after REJECTED or EXPIRED |
| risk | `verdict`, `limit_set_version`, requested and allowed size, `binding_limits[]`, `reason_codes` |
| order (A§15; every TRADE tool) | `exchange_order_id`, `client_order_id`, `order_status`, `exchange_status`, `filled_quantity`, `remaining_quantity` (non-terminal only), `terminal_unfilled_quantity` with `expiry_reason` (terminal partial), `average_price`, `quantity`, `adjustments[]` |
| protection | `status` NOT_APPLICABLE, PENDING_FILL, PLACED, VERIFIED, MISSING; `stop_client_algo_id`; `trigger_price`; `verified_utc_ns` |
| position | `trade_id`, direction, quantity, entry price once filled |
| observed | `verified_by`, `last_verified_utc_ns`, `symbol_state` |

Fills come from stream fills confirmed by the order read, commission from `userTrades` (BX-DC-04); unknown means null. The call returns when the order is stable or after `runtime.tool.submit.settle_wait_ms`, plus at most `protect.verify_deadline_ms` for protection. `ExecEngine` places the stop itself after the first fill (INV-01); the AI never does (A§36's "verify protection" is `protection.status` then `get_open_orders`).

### 5.4 Idempotency (M§21)

`trade_intent_id` follows GL 2.13, which is the single definition (formula, `leg`): SHA-256 of `{v:1, strategy_version_id, book, symbol, action, trade_ref, target_ref, trigger_ref, leg}`. `target_ref` is the client order or algo id that CANCEL_ORDER and REPLACE_ORDER act on (Core resolves `order_ref` to it), else `NONE`; without it a second cancel of a different order in one cycle would collide with the first. The key of an intent is every field except `trigger_ref` and `leg`.

State version. `OMS` keeps a counter `state_ver` per trade, increased by every committed change of the trade's position quantity, protection set or set of non-terminal orders (an order that never became non-terminal, such as a local rejection, changes nothing). Each intent stores the value it was created against (`created_ver`).

Leg procedure (the evaluation of GL 2.13 under TL-D11; GL 2.13 wins on any difference). Under the per-symbol turn (TL-C9), K is the set of journaled intents of the same key in any state (system intents of `Guard` and `Recon`, EX-14, included) and L is the latest intent in K with the same `trigger_ref`. The first matching row decides. The intent is journaled RECEIVED at once (BX-DC-02), so every later call finds it; this is what keeps a replay stable when a later trigger's intent already exists.

| Case | `leg` |
|---|---|
| K has no intent with this `trigger_ref` | ENTER_*: 0. Other actions: the number of intents in K that reached APPROVED at any time under other triggers, whatever their final state (0 if none) |
| L is RECEIVED, APPROVED or DISPATCHED | L's: the call returns L (retry-safe, also after a crash) |
| L is REJECTED or EXPIRED | L's: the revision rules below |
| L is COMPLETED or FAILED and the action is ENTER_* or ADD | L's: one entry or add per trigger |
| L is COMPLETED, the action is risk-reducing (REDUCE, CLOSE, MOVE_PROTECTION, CANCEL_ORDER, REPLACE_ORDER) and `state_ver` now differs from L.`created_ver` | L.leg + 1: L changed the trade, so this is a new decision on new state |
| L is COMPLETED, risk-reducing, and `state_ver` equals L.`created_ver` | L's: nothing changed, the same decision |
| L is FAILED and the action is risk-reducing | L.leg + 1: nothing was executed (no fill, EX-IT-07), and a new attempt is a new decision (GL 2.11) |

Consequences. Two cancels of different orders, two reductions and two stop tightenings inside one trigger each execute once (the second after the first took effect), and a reduction that FAILED can be attempted again under the same trigger; a retry of a non-terminal intent never creates another. Under a management trigger (`mgmt-<trade_id>-<bucket_start_ms>`) an ADD is limited to one per bucket; the bucket never causes `RISK.DUPLICATE_INTENT` for a risk-reducing intent whose predecessor had an effect or failed. Residual: once a risk-reducing intent has taken effect, a blind identical repeat is a new decision, so a repeated REDUCE of 0.5 reduces again. That can only shrink exposure (reduce-only, INV-04), never past flat, and is bounded by `runtime.tool.call_budget.WRITE`; the primary guards are the `UNKNOWN_OUTCOME` instruction and the non-terminal row above. Two ENTERs under different triggers on one symbol (for example `BREAKOUT_DETECTED` and `SCAN_DUE` seconds apart) get different ids, so the id cannot stop them: TL-C11 and `RISK.POSITION_CONFLICT` (RK-S4a, test RK-T10) do.

| Existing intent (same `ti_`) | Same body | Changed body |
|---|---|---|
| RECEIVED | current state, `RISK.DUPLICATE_INTENT` | same; the first body stands |
| REJECTED, EXPIRED | same result | revision +1, `revision_of`, the returned `revision_decision_id`, at most `exec.intent.max_revisions` |
| APPROVED, DISPATCHED, COMPLETED, FAILED | existing state, `RISK.DUPLICATE_INTENT`, no new order | same; immutable |

Writes are journaled before any exchange call (BX-DC-02). On a write deadline the shim returns UNKNOWN_OUTCOME; the AI calls `get_order_status` and does not place again (A§17); `Recon` resolves by query and never resends (INV-08).

## 6. Structured output schemas (M§11)

Free text never drives an order. The fields code consumes are `decision_type`, `intent` (Form A), `intent_ref` and `intent_refs` (Form T), the tool arguments themselves, and the machine fields named below. This section is the single owner of the schemas (TL-D14): one closed schema per `output_schema_id` of AG-02 and AP 4, with the field names and enums of AG-03, which are binding here. The earlier `tl:Decision/1` and `tl:AdvisorOutput/1` are retired: their fields did not match AG-03 and AG's validators (Q-1, G-2, AG-07) could not read them. Every object is closed (TL-V3). Text caps are the keys of section 8.

### 6.1 Common definitions

The evidence reference is the only reference form (TL-V6): it unifies AG-11 G-1, the Evidence Pack fact id of MI 7.1 and the tool-call id of GL 2.13. A claim is the machine-scorable element AP 9.1 needs (OQ-AP-05).

```json
{ "$id": "tl:defs/1", "$defs": {
  "ref": {"type":"string","maxLength":260,"pattern":
    "^(tc:tcl_[0-9A-HJKMNP-TV-Z]{26}(#/[^ ]{0,200})?|ep:[0-9a-f]{8}#[A-Za-z0-9_.:-]{1,64})$"},
  "f01": {"type":"number","minimum":0,"maximum":1},
  "dec": {"type":"string","pattern":"^[0-9]{1,18}(\\.[0-9]{1,18})?$"},
  "data_gap": {"type":"object","additionalProperties":false,"required":["item","status"],
    "properties":{"item":{"type":"string","pattern":"^[a-z0-9_.:-]{1,64}$"},
                  "status":{"enum":["STALE","UNAVAILABLE","INSUFFICIENT_DATA","INVALID"]}}},
  "claim": {"type":"object","additionalProperties":false,
    "required":["task_type","symbol","timeframe","horizon_bars"],
    "properties":{"task_type":{"enum":["regime_classification","direction_h","reversal_h",
        "adverse_excursion_h","volatility_expansion_h","news_impact_h","screening_h"]},
      "symbol":{"$ref":"#/$defs/symbol"}, "timeframe":{"$ref":"#/$defs/tf"},
      "horizon_bars":{"type":"integer","minimum":1},
      "parameter":{"type":["number","null"]},
      "label":{"type":"string","maxLength":40}, "probability":{"$ref":"#/$defs/f01"}},
    "oneOf":[{"required":["label"]},{"required":["probability"]}]}
}}
```

`task_type` is the closed, append-only set of AP 9.1; `horizon_bars` is bounded by `runtime.tool.claims.max_horizon_bars`; which of `label` (regime and screening claims) or `probability` (the others) a task type uses, and the unit of `parameter` (for example ATR multiples), are AP 9.1 and the LR/MI label rules (REQUIRES_VERIFICATION until they publish them); Core rejects a claim whose kind does not match. A list holds at most `runtime.tool.claims.max_per_output` claims. Labels are written by code after the horizon plus an embargo (R-02); no output ever carries a calibrated value.

```json
{ "$id": "tl:header/1", "type": "object",
  "required": ["schema_id","schema_version","instructions_version","cycle_id","episode_id","role","lens",
               "symbol","as_of_utc_ns","evidence_pack_hash","reason_codes","data_gaps","injection_suspected"],
  "properties": {
    "schema_id": {"enum": ["sch.screen","sch.advisor","sch.news","sch.decision","sch.manage","sch.govern","sch.review","sch.research"]},
    "schema_version": {"const": 1},
    "instructions_version": {"pattern": "^ins_[A-Z_]+_[0-9]+\\.[0-9]+#[0-9a-f]{8}$"},
    "cycle_id": {"pattern": "^cyc_[0-9A-HJKMNP-TV-Z]{26}$"}, "episode_id": {"pattern": "^epi_[0-9A-HJKMNP-TV-Z]{26}$"},
    "role": {"enum": ["SCREENER","MARKET_ANALYST","NEWS_ANALYST","BULL_ANALYST","BEAR_ANALYST","RISK_ANALYST",
                      "EXECUTION_ANALYST","PORTFOLIO_ANALYST","FINAL_DECISION","POSITION_MANAGER","TRADE_REVIEWER",
                      "RESEARCH_ANALYST","RISK_GOVERNOR"]},
    "lens": {"enum": [null,"TECHNICAL","STRUCTURE","DERIVATIVES","NEWS","SENTIMENT","ONCHAIN","ORDERBOOK","STRATEGY"]},
    "symbol": {"type": ["string","null"], "pattern": "^[A-Z0-9]{2,20}$"}, "as_of_utc_ns": {"type": "integer"},
    "evidence_pack_hash": {"type": ["string","null"], "pattern": "^[0-9a-f]{64}$"},
    "reason_codes": {"type": "array", "maxItems": 8, "items": {"pattern": "^AGENT\\.[A-Z_]+$"}},
    "data_gaps": {"type": "array", "maxItems": 8, "items": {"$ref": "tl:defs/1#/$defs/data_gap"}},
    "injection_suspected": {"type": "boolean"} } }
```

The header echoes values of the task packet; `Gateway` checks equality with the `AIRequest` and a mismatch is `PROV.INVALID_OUTPUT`. `evidence_pack_hash` is null in Form T, where the tool-call log is the basis. A required array may be empty unless stated.

### 6.2 Schemas by output id

`sch.advisor` (MARKET_ANALYST, BULL_ANALYST, BEAR_ANALYST, RISK_ANALYST, EXECUTION_ANALYST, PORTFOLIO_ANALYST): header plus all of the following.

| Field | Type and bound | Rule |
|---|---|---|
| `stance` | LONG, SHORT, HOLD, NO_TRADE, ABSTAIN | ABSTAIN when evidence is insufficient |
| `confidence` | `f01`, raw | the calibrated value is added by `ProvPerf`, never by the AI (R-10) |
| `timeframe` | `tf` or null | |
| `regime_view` | {`primary` (a `RegimeState.primary` code), `disagrees` boolean, `refs` 0..4} | `refs` at least 1 when `disagrees` |
| `thesis` | string, cap `thesis` | never drives logic |
| `supporting[]`, `contradicting[]` | at most 6 items {`claim` cap `claim`, `refs` 1..4} | `none_found_how` (string, cap `item`) required when `contradicting` is empty |
| `invalidation`, `levels` | {`condition` cap `claim`, `level` `dec` or null}; {`entry`, `stop`, `targets[]` at most 3} all `dec` or null | |
| `key_risks[]`, `reasons_not_to_trade[]`, `assumptions[]`, `would_change_my_mind[]` | at most 5 each; strings cap `item`, or `AGENT.*` codes for `reasons_not_to_trade` | all four required; an empty `reasons_not_to_trade` is a quality flag (AG-03) |
| `expected_value_r` | {`low`, `mid`, `high` number or null, `basis` SETUP_STATS, ANALOGUE, NONE} | INSUFFICIENT_DATA statistics force NONE (M§41) |
| `claims[]` | `claim` | required, may be empty |

Role extensions, required for that role and absent otherwise (a closed `if role` branch each):

| Role | Fields |
|---|---|
| MARKET_ANALYST | `mtf_alignment`: object with the eight timeframe keys, each ALIGNED, MIXED or CONFLICT |
| BULL_ANALYST, BEAR_ANALYST | `case_strength` `f01`, `expected_path` (cap `claim`), `confirmation_needed[]` (at most 5, cap `item`), `weakest_point` (cap `item`); round 2 adds `rebuttal_to[]` of {`episode_id`, `pointer`}, a JSON Pointer into the opponent's validated output (a pointer to a claim, not an evidence ref) |
| RISK_ANALYST | `objection_level` NONE, MINOR, MATERIAL, BLOCKING; `worst_realistic_loss_r` number; `scenarios[]` (at most 6) of {`type` VOL_EXPANSION, LIQUIDITY_VANISH, GAP_THROUGH_STOP, CORRELATION_SPIKE, NEWS_SHOCK, FUNDING_FLIP; `impact_r` number}; `calculate_risk_ref` (a `tc:` ref to a TL-24 call); `opinion_seq` 1 or 2 (AG Q-2) |
| EXECUTION_ANALYST | `fill_quality` GOOD, FAIR, POOR; `suggested_order_type` MARKET or LIMIT; `est_slippage_fraction` number at least 0, taken from TL-21 |
| PORTFOLIO_ANALYST | `marginal_exposure_effect` REDUCES, NEUTRAL, ADDS, CONCENTRATES; `cluster_id` (a Core cluster id or null); `utilization_after[]` of {`limit` (pattern `^RK-L[0-9]{2}$`), `value` number} |

`sch.news` (NEWS_ANALYST): header plus `items[]` (at most `runtime.tool.news.max_items`) of {`item_id` (MI `news_id`), `source` (MI `source_id`), `ts_utc_ns`, `reliability` A, B, C, D, `verified` boolean (overwritten by Core from MI `verification`, TL-V10), `direction` UP, DOWN, NEUTRAL, UNCLEAR, `horizon` INTRADAY, DAYS, WEEKS, UNCLEAR, `relevance` `f01`, `headline_summary` (cap `runtime.tool.news.summary_max_chars`)} and `claims[]`. `headline_summary` is the only text that leaves the quarantine; downstream it is TEXT, untrusted and tainted (TL-D12). `direction`, `horizon`: closed here from AG-03's field names; AG to confirm (A-TL-06).

`sch.screen` (SCREENER): header plus `items[]` of {`ref` (an `opp_` or `evt_` id, or a symbol), `verdict` ESCALATE or DROP, `reason_codes` (`AGENT.*`)} and `claims[]` (task type `screening_h`).

`sch.decision` (FINAL_DECISION, ENTRY cycle): header plus the following.

| Field | Type and bound | Rule |
|---|---|---|
| `decision_type` | NO_TRADE, ENTER_LONG, ENTER_SHORT | |
| `origin` | SCANNER or AI_INITIATED (AG-08) | AI_INITIATED means `opportunity_id` null and `trigger_ref` the scan event. GL 2.1 uses `origin` for AI or SYSTEM: Q-TL6 |
| `opportunity_id`, `trigger_ref` | `opp_` id or null; the token's `trigger_ref` | |
| `confidence`, `thesis`, `invalidation`, `key_risks[]`, `reasons_not_to_trade[]`, `expected_value_r` | as `sch.advisor` | |
| `bull_case`, `bear_case` | {`summary` cap `bullbear`, `refs` 1..4} | summaries with refs (AG-03) |
| `advisor_synthesis[]` | {`role`, `stance`, `followed` boolean, `weight_applied` `f01`, `weight_basis[]` (GROUNDING, INDEPENDENCE, RELIABILITY, CALIBRATION, DATA_QUALITY, SETUP_EVIDENCE), `deviation_reason` (cap `claim`) or null} | `deviation_reason` required when `followed` is false (M§7) |
| `decisive_factors[]` | as 5.1 | at least 1 for ENTER; "N of M agree" is not one (AG Q-1); TL-V10 |
| `self_critique` | below | |
| `intent` | Form A, ENTER only: {`side`, `order_type`, `sizing`, `protection`, `entry_price`, `time_in_force`, `leverage_request`} with the sub-schemas of 5.1 | Core builds the intent body (5.1) from the Decision |
| `intent_ref` | `ti_` id or null | Form T: the ENTER intent Core recorded |
| `watch`, `audit_summary`, `claims[]` | a TL-22 argument set or null; {`evidence[]` (at most `ai.summary.max_items` of {`ref`, `fact` cap `item`}), `decision`, `invalidation`, `action` (cap `item`), `confidence` `f01`, `risk` number as a fraction of equity} (A§44, AG-12); `claim` list | |

`self_critique` (AG-07): `assumptions[]` (1..5, cap `item`); `supporting_refs[]` (`ref`, at least 1 unless NO_TRADE); `contradicting[]` of {`claim`, `refs`} with `none_found_how` when empty; `failure_modes[]` (1..5, cap `item`); `overconfidence` {`raw` `f01`, `calibrated_seen` `f01` or null, `adjusted` `f01`, `why` cap `claim`}; `loss_context` {`recent_losses_seen` integer at least 0, `influenced` boolean, `is_revenge` boolean, `basis` cap `claim`}; `versus_no_trade` {`entry_better` boolean, `why` cap `claim`, `alternatives_considered[]` (at most 5 symbols or `opp_` ids)}. The semantic checks (`calibrated_seen` equals the packet value, `is_revenge` forces NO_TRADE or a smaller request, Core's own flags) are AG-07's and `Gateway`'s.

`sch.manage` (POSITION_MANAGER): header plus `decision_type` (HOLD, ADD, REDUCE, CLOSE, MOVE_PROTECTION, CANCEL_ORDER, REPLACE_ORDER), `trade_id`, `thesis_status` (VALID, WEAKENING, INVALIDATED, UNCLEAR), `checks` (object with the keys THESIS, TARGETS, STRUCTURE, MOMENTUM, REGIME, LIQUIDITY, VOLATILITY, FUNDING, OPEN_INTEREST, OPPOSING_SIGNALS, PORTFOLIO, ALTERNATIVES, ANOMALY, each {`state` IMPROVED, UNCHANGED, DETERIORATED, UNKNOWN; `refs` at most 3}; the key list freezes the AG-09 dimensions, AG to confirm, A-TL-06), `exit_reason` (GL 2.8 group A; required for REDUCE and CLOSE), `fraction` (0,1] for REDUCE and CLOSE, `new_protection` {`direction` TIGHTEN or LOOSEN, `stop`, `take_profit`, `trailing`} for MOVE_PROTECTION, `next_review` {`after_s` integer, `watch_id` or null}, a reduced `self_critique` (`overconfidence`, `loss_context` and `reacting_to_pnl` boolean), `intent_refs[]` (the `ti_` ids Core recorded; a MANAGE episode may act several times) and `claims[]`. The tool calls are the act; Core's records win.

`sch.govern` (RISK_GOVERNOR): header plus `target` (RISK_LIMITS, PROMOTION_POLICY, ACTIVE_UNIVERSE), `direction` (TIGHTEN, LOOSEN, MIXED; a claim, Core stores the computed `change_kind` and any mismatch, MI-U1), `changes[]` of {`key` (pattern `^(risk\.limits|promo|universe)\.[a-z0-9_.]{1,80}$`), `old`, `new` (number, boolean, decimal string, enum member or at most 30 symbols)}, `rationale` (cap `rationale`), `evidence_refs[]` (1..16, TL-V13), `basis` (TRACK_RECORD, NO_TRACK_RECORD, EXCHANGE_CONSTRAINTS), `rollback_condition` (cap `claim`), `govern_packet_hash` (AG GV-2). The tool call is the act and the JSON its rationale: `changes` is compared with the applied diff and Core's record wins. `rationale` and `rollback_condition` are write-only (TL-P4).

`sch.review` (TRADE_REVIEWER) and `sch.research` (RESEARCH_ANALYST): header plus a payload whose field list LEARNING_RESEARCH owns (LR 3 autopsy, LR 12 reports); TL fixes the envelope: the closed-object rule, the `ref` grammar, `claims[]`, and `lesson_candidates[]` (TL-40 argument bodies; in Form A Core submits them through the in-process binding of TL-40, in Form T the role calls the tool), `hypotheses[]` (TL-49 bodies) and `strategy_proposals[]` (TL-50 bodies). Fields LR already names: `trade_id`, `pass` (1 or 2), process scores for thesis quality, evidence use and risk plan (`f01`), `loss_class` (BAD_LOSS, GOOD_LOSS), `primary_cause` and `secondary_causes[]` (GL 2.9), cause evidence refs. The closed schema is generated when LR publishes the registry (A-TL-07).

### 6.3 Rules for Decisions

| ID | Rule |
|---|---|
| TL-S1 | NO_TRADE and HOLD need at least one `AGENT.*` reason code. ENTER_* is subject to TL-V10 and TL-V11 |
| TL-S2 | Form T: `intent_ref` (or `intent_refs`) must equal the intents Core recorded in the episode; `intent` is absent. Core compares the Decision's `decisive_factors`, `confidence` and `thesis` with the submitted body; a difference is logged as flag `BODY_MISMATCH` (AG-12 `flags[]`, vocabulary addition) and the submitted body stands |
| TL-S3 | Form A: Core builds the intent body of 5.1 from the Decision (symbol from the header, `action` = `decision_type`, `thesis`, `confidence`, `invalidation`, `decisive_factors`, `reason_codes`, `opportunity_id`, the `intent` fields, `evidence_refs` = the refs of `decisive_factors` and `self_critique.supporting_refs`), and `ToolGateway` runs the same intake, id formula and Risk call as for a tool call (GL 1.2) |
| TL-S4 | Core's record wins over any state the Decision claims. A failed final validation never cancels or changes executed intents; Core records a reconstructed Decision (SYSTEM-authored, no AI thesis, taking the reserved `decision_id`) so the log of M§63 stays whole (Q-TL6) |
| TL-S5 | No output carries a chain of thought, an id the AI minted, a calibrated confidence or a benchmark (A§44, INV-17) |

## 7. Research and job tools (M§34, M§57)

| Aspect | `run_backtest` (TL-46) | `run_simulation` (TL-47) |
|---|---|---|
| Subject | a Strategy Version's deterministic `spec` (E-01); an AI overlay is never replayed (E-04) | the same, plus a scenario |
| Arguments | `strategy_version_id*`, `period*` {start_utc_ns, end_utc_ns}, `symbols*`, `timeframes`, `cost_profile` BASELINE/STRESSED, `split*` TRAIN_VAL_TEST/WALK_FORWARD, `mc_runs`, `seed` | `strategy_version_id*`, `scenario*` (`EXEC_MODEL_SWEEP` over slippage, latency, fee tier; or `FAULT_INJECTION` from an EXECUTION registry), `period*`, `seed` |
| Cannot | disable fees, slippage or funding (E-02); pass code, paths or URLs; choose the data source; see data after `period` end plus embargo | touch any exchange, demo account or key |
| Runs in | `LabWorker`, outside `core`, read-only data snapshot, no keys, no network | `SimExchange` driving the real Risk, Execution, OMS and Recon code |
| Returns | `job_id` (`job_`), QUEUED; an identical job (arguments, spec hash, data snapshot) returns the existing one | same |
| Limits | `lab.job.*` (class H, LEARNING_RESEARCH); per episode `runtime.tool.call_budget.job`; lowest priority | same |

`get_job_result` returns `status` (QUEUED, RUNNING, DONE, FAILED, CANCELLED, EXPIRED), metrics after fees, slippage and funding with confidence intervals, flags, `n_prior_runs` for the same spec, `evidence_class` EXPLORATORY and `MODE.OFFLINE_RUNG`; RISK_GOVERNOR receives the projection of 2.5. `Promo` reads only GATE-class results that `LabCtl` produces under `promo.gate.lab_to_*.require` (INV-13), so the AI cannot pick its own favourable run; `get_strategy_report` discloses `n_exploratory_runs` as the multiple-testing count (E-03). Hypotheses and strategy versions are data proposals; no research tool touches live behaviour, limits or credentials (M§28, M§38).

## 8. Tool configuration keys (class H, AI reach NEVER; each "proposed default - to be calibrated by evidence")

| Key | Default | Meaning |
|---|---|---|
| `runtime.shim.deadline_s.read`, `runtime.shim.deadline_s.write` | 15, 30 | below every CLI timeout (TC-04; Codex 60 s CX-05, Claude about 28 h CL-13) |
| `runtime.shim.startup_budget_ms` | 5000 | below the Codex start timeout default of 10 s (CLI-20, VERIFIED). Raised from 3000: a reviewer measurement on this machine (Python 3.14.6, clean venv, `mcp` 2.3.0, `python -I -c 'from mcp.server import MCPServer'`) took 2,494 ms on the first cold run and 711 to 735 ms warm with 605 modules loaded, before the server object, `server/discover` or the IPC connect (REQUIRES_VERIFICATION, one machine, VP-04 repeats it with antivirus). The "smaller environment" of AR-R-01 cannot shrink the `mcp` dependency set (SDK-14, AR-T-07). The Claude default of 30 s is from runtime.md (REQUIRES_VERIFICATION) |
| `runtime.shim.startup_fallback_fraction` | 0.5 | VP-04 rule: if the measured p95 cold start exceeds this fraction of the budget (2,500 ms at 5000), build the minimal hand-written stdlib shim (D-35). The single reviewer cold run above (2,494 ms) sits at that threshold, so the fallback is a likely outcome of VP-04 and should be planned, not treated as remote |
| `runtime.tool.max_result_chars`, `runtime.tool.max_args_chars` | 20000, 8000 | below Claude's 50,000-character spill to file (CL-13) |
| `runtime.tool.local.max_result_chars` | 2000 | per result for P-LOCAL-PM (TL-L3); lowered from 4000 so that a few results fit a small context (TL-L2) |
| `runtime.tool.local_pm.max_tools`, `.def_token_budget`, `.ctx_fit_fraction`, `.max_calls` | 8, 2500, 0.8, 4 | TL-L1, TL-L2. 2500 is 8 definitions at an estimated 300 tokens each (estimate, REQUIRES_VERIFICATION) |
| `runtime.tool.page.default_limit`, `runtime.tool.page.max_limit` | 20, 100 | TL-V8 |
| `runtime.tool.candles.max_bars`, `runtime.tool.orderbook.max_depth` | 500, 50 | TL-02, TL-03 |
| `runtime.tool.max_inflight` | 4 | parallel calls per episode |
| `runtime.tool.call_budget.<class>` | WRITE 6, GOVERN 2, JOB 4, WATCH 4 | beside `episode.max_tool_calls` (AI_AGENT) |
| `runtime.tool.rest_read.min_interval_ms` | 2000 | per-object exchange read spacing (BX-DC-12) |
| `runtime.tool.submit.settle_wait_ms` | 3000 | wait for a stable order state |
| `runtime.tool.govern.max_writes` | 1 | governance writes per GOVERN cycle (one target, one write: AG BS-1) |
| `runtime.tool.watch.max_ttl_s`, `runtime.tool.review.cooldown_s` | 86400, 3600 | TL-22, TL-30 |
| `runtime.tool.rationale.max_chars`, `runtime.tool.news.item_max_chars`, `runtime.tool.news.max_items`, `runtime.tool.journal.max_items` | 2000, 1200, 20, 50 | text and list bounds |
| `runtime.tool.news.summary_max_chars` | 200 | `sch.news.headline_summary` |
| `runtime.tool.text.caps.<name>` | thesis 600, bullbear 300, claim 200, statement 160, item 120 | the caps named in sections 5 and 6; numeric bounds in the schema text equal them |
| `runtime.tool.claims.max_per_output`, `runtime.tool.claims.max_horizon_bars` | 6, 1000 | 6.1 |
| `runtime.tool.entry.forbidden_agent_codes` | [AGENT.INSUFFICIENT_EVIDENCE] | TL-V11; the human may add codes |
| `runtime.tool.token.ttl_margin_s` | 30 | token life beyond the episode deadline |

Keys of other documents used: `episode.max_tool_calls`, `episode.lease_ttl_s`, `ai.watch.max_active`, `ai.pause.max_s`, `ai.summary.max_items`, `data.max_age_ms`, `exec.intent.max_revisions`, `exec.entry.resting_allowed`, `exec.entry.gtd_s`, `protect.verify_deadline_ms`, `risk.inv.warn_fraction`, `lab.*`, `privacy.external_absolute_values`, `inv.evidence.min_n_floor`.

## 9. Residual risk, injection posture and tests

UD-17 lets the AI author its own limits (TL-27..29). The residual risk is that of GL 1.5: a hallucination, injected text or a model change can author permissive limits or policy, and `RiskEngine` will enforce them faithfully. The tool layer narrows this and cannot remove it: governance writes exist only for RISK_GOVERNOR in GOVERN cycles under the `GOV` lease, need a rationale, evidence refs from the governor's own episode and packet (TL-V13), a current `base_version`, are audited before taking effect, flag loosening, reach no class H or C key and cannot skip a stage (INV-13). The worst case is bounded outside the tool layer: funded capital, exchange constraints, exchange-side protection, withdrawals disabled, GO LIVE and STOP LIVE, the emergency kill. USER DEPARTURE 2026-10-09 (RD-Q-17/18/19 resolution, RD-Q-29 clarification): GO LIVE is a typed phrase at isolation level L1 with no second factor, and real money starts from the first run at the full share with no staged allocation, so no reduced first tier and no second factor stand between an AI error and a real order; the checks of this layer, the Risk Engine, the Execution Engine, exchange constraints and the funded capital remain; ANSWERED 2026-10-09 (RD-Q-06, RD-Q-10): the guardrails of the governance tools are procedural only, with no numeric cap and the slew cap OFF.

The second-order path (news, then an analyst or advisor narrative, then a lesson, playbook, hypothesis or advisor prose, then the governor) is closed in the tool layer as follows: raw news and sentiment reach only NEWS_ANALYST and RESEARCH_ANALYST (2.2); no AI-written or outside text reaches P-RG (2.5); the GOVERN packet and the RG projections pass the closed-field walk (TL-T01); governance evidence is limited to the governor's own records (TL-V13); text is scanned at write and read time and stamped with its author's taint (TL-V12, TL-D12). The tests below pin each control.

Not closed, stated plainly. (1) Numbers and enums: an injected or mistaken advisor, or the governor's own hallucination, can steer through closed fields (an `objection_level` of NONE, a small `worst_realistic_loss_r`) and every structural check passes. (2) FINAL_DECISION still reads AI-authored lesson and playbook text and the `headline_summary` of the quarantined reader as untrusted blocks (AG I-7); the damage is a bad trade inside the current limits. (3) The instruction scan is heuristic. (4) AI-chosen identifiers are neutralised for RG by aliasing and are not for other roles. (5) TL-V10 is structural: it cannot see a rumor-driven entry that cites a trivial market fact.

Injection elsewhere: outside text is labelled, stripped and capped (3.1); no tool acts on instructions found in data; `Gateway` reconciles the CLI event stream with Core's `tool_call_log_ref` and treats a call missing from Core's log as `PROV.LOCKDOWN_VIOLATION` (D-29, PRV-04; the assurance differs per provider, GL 1.2).

| ID | Test |
|---|---|
| TL-T01 | Closed-field walk. For every tool of P-RG (its RG variant) and for the GOVERN packet schema, walk the result JSON Schema and fail on a string property without `enum`, `const` or an anchored `pattern` with `maxLength` from the id registry, on a free-form object, or on a missing `additionalProperties: false`. The same walk for TL-44 and TL-45 (text-free) |
| TL-T02 | Canary. Plant unique canary strings in every TEXT source (news and sentiment text, lesson statements, playbook and known-weakness text, hypotheses, version `change_reason`, advisor prose, earlier governance `rationale`, AI-chosen strategy ids, review notes); run scripted GOVERN fixtures through the real `ToolGateway`; assert no canary byte in any envelope or packet delivered to an RG token, and no news canary in any FINAL_DECISION ENTRY result |
| TL-T03 | Exact lists. Assert the exact tool list and list hash of P-RG, P-FD (full and ENTRY), P-NEWS, P-ADV and P-LOCAL-PM, and that TL-42 and TL-43 appear in P-NEWS and P-RA only |
| TL-T04 | Intent replay (5.4). Inside one `trigger_ref`: two cancels of different orders, two reductions and two stop tightenings execute exactly once each; a reduction that FAILED can be attempted again; ENTER_* carries leg 0; a retry of a non-terminal intent returns it; a second ENTER_* or ADD under the same trigger returns the first; two ENTERs under different triggers on one symbol yield one trade (RK-T10) |
| TL-T05 | Basis and consistency. An entry whose only decisive factor cites an unverified news item is refused `TOOL.UNVERIFIED_ONLY_BASIS`; a technical-only entry passes; an entry carrying `AGENT.INSUFFICIENT_EVIDENCE` is refused; a GTC or GTX entry is refused while `exec.entry.resting_allowed` is false. USER DEPARTURE 2026-10-09 (RD-Q-33): the default of the key is true, so this test sets the key to false explicitly for the refusal case and also asserts that, under the default, a GTC entry is accepted and sent as GTD with `exec.entry.gtd_s` and reported in `result.adjustments[]` |
| TL-T06 | Lease and book. A write without the lease returns `TOOL.LEASE_NOT_HELD`; the scenarios (a) to (g) of BK-06 for the gating rows of 2.4 (the gating tests BK-06 assigns to TOOLS) |
| TL-T07 | Local profile fit. Count the tokens of the P-LOCAL-PM definitions with the registered model's tokenizer and fail when `runtime.tool.local_pm.def_token_budget` or TL-L2 is exceeded |

## 10. Requirements on other documents and glossary changes

Reported to the lead architect; this document edits none of the documents below except the glossary rows listed last.

| To | Requirement |
|---|---|
| SECURITY | SC-D07 (and the SC-R02 wording) must say: the RG profile contains no tool that returns raw external text or AI-written free text; TL-39 and TL-41 are absent; TL-25, TL-26, TL-37, TL-48 and TL-51 are structured projections (TOOLS 2.5); TL-48 and TL-51 are RESEARCH-class in GL section 3 and appear only as projections; the exact lists are asserted by TL-T03. "No RESEARCH-class tool" is false as written |
| AI_AGENT | AG I-2 says raw news and sentiment text reaches "only NEWS_ANALYST"; GL section 3 rule 9 and 2.2 also give TL-42 and TL-43 to RESEARCH_ANALYST (its output is tainted, TL-D12, and has no path to RG): align I-2 to the GL wording or ask for RESEARCH_ANALYST to lose the two tools. AG-03 `intent` lacks `decisive_factors` and `reason_codes`, which the intake rules TL-V10 and TL-V11 read; flags `BODY_MISMATCH` and `ENTRY_CONTRADICTION` for AG-12; confirm the enums TL fixed from AG-03 names (A-TL-06); the format of GOVERN packet `fact_id`s (TL-V13); `Evidence` builds packs only through the role's profile (TL-D01); the decision `origin` clash (Q-TL6) |
| RISK_PORTFOLIO | RK-S0b and RK-S1 already match TL-V1; RK-22 names the argument `changes`, TL-27 `limits` (a complete set, RK-20): reconcile; RK-S4a is the only owner of `RISK.POSITION_CONFLICT` |
| EXECUTION | `OMS` provides `state_ver` per trade with the increments of 5.4 (A-TL-05); TL-V9 is the rule EX-34 asks for, with its wording; system intents (EX-14) take part in the leg count |
| MARKET_INTELLIGENCE | the kind-to-class map of Evidence facts (TL-V10); the format of `Fact.fact_id`; confirm `usable_as_sole_basis` = `verification` in {OFFICIAL, CORROBORATED}; TL-20 and TL-42 now carry MI-U8 and the `NewsItem` fields |
| AI_PROVIDERS | PRB-14 and PRB-15 gain the criterion "definitions plus prompt tokens fit the measured fast-tier `num_ctx`" for P-LOCAL-PM (TL-L2, TL-L4); `claims[]` kind (label or probability) and `parameter` unit per task type (6.1) |
| LEARNING_RESEARCH | publish the `sch.review` and `sch.research` field registry (A-TL-07); LR-41 is realised as TL-V11 |
| ARCHITECTURE, DEPLOYMENT_DESKTOP | AR-R-01 does not shrink the shim dependency set; VP-04 uses the 5000 ms budget and the fallback fraction |

Glossary changes made by the 2026-10-09 revision (the findings concerned the glossary; the 5.4 table was re-checked against the current GL 2.13 text, which already carries the FAILED and `state_ver` wording, so this pass edits no glossary row): section 3 Roles cells of `get_risk_limits`, `get_promotion_policy`, `query_journal`, `get_lessons`, `get_playbook`, `get_news`, `get_sentiment`, `get_onchain_metrics`, `get_macro_context`, `get_job_result`, `get_strategy_report`; section 3 binding rules 9 and 10; 2.13 `trade_intent_id` (`target_ref`, `leg` rule). The codes `TOOL.LEASE_NOT_HELD`, `TOOL.UNVERIFIED_ONLY_BASIS` and `TOOL.SYMBOL_NOT_ADMISSIBLE` are already in GL 2.12. Vocabulary additions still to be appended by the lead: decision-log flags `BODY_MISMATCH`, `ENTRY_CONTRADICTION`; envelope fields `evidence_class`, `author_role`, `taint`, `order_policy`; profile ids P-ADV, P-NEWS, P-FD, P-PM, P-TR, P-RA, P-RG, P-LOCAL-PM.

## Spec coverage

| M§ | A§ | Where addressed |
|---|---|---|
| 11 | 15 | 3.1, 5.1, 6 |
| 17 (self-critique fields; owner AG) | 9 | 6.2 `self_critique` |
| 56 (tool side; owner SC) | 31, 32 (owner SC) | 1.4, TL-D08, TL-D09, TL-C6 |
| 57 | 4 | 2, 4, 8 |
| 58 (tool side; owner EX) | 13, 15 | 5, TL-D08, TL-D15 |
| 69 (message format; owner AP) | | 6.1, 6.2 (`output_schema_id`, `claims[]`) |
| 73 (tool side; owner AG) | 4, 35 (owner AR) | TL-D05, TL-D06, TL-V6, 3.1 (`as_of_utc_ns`, `data_age_ms`), TL-01..21 |
| 74 (tool side; owner MI) | - | 2.2 (TL-42, TL-43 profiles), TL-42..45, TL-V10, TL-D10, TL-D12 |
| 25, 26, 44 (tool side; owner RK) | 20 (owner RK) | TL-24, TL-C7, TL-C12, TL-27; INV-05 stays in `RiskEngine` |
| 10 (departure by UD-17; owner SC) | 19 | TL-27..29, 2.5, 9 |
| 20, 21, 65, 66 (tool side) | 14, 16, 17 | 5.2..5.4, TL-10, TL-D07 |
| 22, 23, 24 | 18 (owner EX), 37 (owner AG) | TL-32..36, 5.3, 5.4. A§37: WAIT = NO_TRADE (+ `create_watch`); BUY, SELL, ADD = TL-31; REDUCE, CLOSE = TL-35; CANCEL = TL-32; MODIFY = TL-33, TL-34 |
| 12-15, 43 (tool side) | 38-40 | TL-01..21 |
| 28, 34, 36, 37, 41 (tool side) | 27-29 | TL-37..41, TL-46..51, 7 |
| 27, 46, 83 | - | INV-17 notes at TL-12, TL-13 |
| 53-55, 77 (tool side) | 21, 41, 42 | 2.4, TL-36, TL-D09 |
| 61 (watches) | 25 | TL-22, TL-23 |
| 63, 64 (tool side) | 27, 44 | TL-C10, 6 |
| 68, 69 (tool side) | - | TL-D01, TL-D14 |

## Assumptions and REQUIRES_VERIFICATION

VERIFIED facts relied on (research of 2026-10-08): MCP-05..07, 09..14, 19..21; SDK-07..09, 11, 14; CLI-03, 04, 07, 08, 12, 20, 21; CL-13, CL-14; CX-05; OL-05, OL-07; TC-01..13; BX-DC-01..06, 17; BX-ORD-02..05; BX-CXL-04, 05; BX-LIF-05; PRV-03..05, 15. VERIFIED (extract, 2026-10-09): the architecture of `Qwen/Qwen3-8B` from the publisher's `config.json` (https://huggingface.co/Qwen/Qwen3-8B/raw/main/config.json): 36 layers, 32 attention heads, 8 key-value heads, head dimension 128, 40,960 positions. No third-party source is used.

| ID | Assumption or open item | Closes by |
|---|---|---|
| A-TL-01 | Schemas of `RiskLimitSet`, `PromotionPolicy`, Strategy Spec, indicator registry and Evidence facts belong to their owners | owner documents |
| A-TL-02 | `decision_id` is reserved at episode start for FD and PM and confirmed on validation (settled by GL 2.13, revision 2) | closed |
| A-TL-03 | The token sits in the shim's environment; at L1 the harness identity can read it, acceptable because it opens only the episode's profile until expiry. USER DEPARTURE 2026-10-09 (RD-Q-17/18/19 resolution): L1 is now also the level at which GO LIVE runs, so this reading is the live reading and not only a pre-GO LIVE one; the token still opens only the episode's profile | SECURITY (VP-09 is no longer a GO LIVE gate) |
| A-TL-04 | Every string in an RG-visible result is a closed enum or a registered id pattern (ULID, hash, symbol, `RK-L` id) and carries no words; AI-chosen identifiers are the exception and are aliased for RG only (TL-P2). A new tool field is invisible to RG until listed (TL-P1). The `setup` ids of TL-20 and TL-38 are assumed to come from the closed registry of the Strategy Spec grammar (LR 6.1, MI), not from AI text; if a spec could name a setup in free text they are aliased like strategy ids (REQUIRES_VERIFICATION, LR and MI). The id of a FOREIGN order is an exchange-side string and is null in TL-09 for every role | TL-T01, TL-T02 |
| A-TL-05 | `OMS` provides the per-trade `state_ver` counter with the increments of 5.4; its definition is a requirement on EXECUTION | EXECUTION |
| A-TL-06 | The closed enums and shapes TL fixed where AG-03 names only fields: news `direction` and `horizon`, `decisive_factors[].kind`, `checks` keys, `rebuttal_to`, `utilization_after`, `advisor_synthesis.weight_basis`; the `release_condition` enum of 2.5 (RISK_PORTFOLIO confirms) | AI_AGENT, RISK_PORTFOLIO confirm |
| A-TL-07 | LEARNING_RESEARCH publishes the field registry of `sch.review` and `sch.research` | LEARNING_RESEARCH |
| A-TL-08 | MARKET_INTELLIGENCE publishes the kind-to-class map of Evidence facts and the `fact_id` format; AI_AGENT the GOVERN packet `fact_id` format | MI, AG |
| A-TL-09 | `order_policy.resting_entries_allowed` in TL-13 is a non-sensitive projection of a class H key, allowed by GL 2.14. USER DEPARTURE 2026-10-09 (RD-Q-33): the projected value is true by default | lead architect |
| RV-TL-01 | A per-episode fixed `tools/list` is compatible with MCP-21 and each CLI, including a per-profile schema variant for the same tool name (RG) | VP-01..03 |
| RV-TL-02 | SDK 2.3.0 registers tools from raw JSON Schema and returns `isError` with a structured envelope; else the hand-written shim | VP-14, extended |
| RV-TL-03 | Each CLI forwards `structuredContent` or only text; tool-name limits per CLI (RV-09, RV-10) | VP-01..03 |
| RV-TL-04 | Claude keeps MCP tools callable under `--tools ""` despite tool-search deferral (CL-14); Codex MCP approvals under `exec` (CLI-21); Codex 60 s tool timeout above the 30 s write deadline | PRB-03, PRB-08 |
| RV-TL-05 | Detached write tasks and ack frames behave under SDK cancellation (SDK-11) | VP-14, EXECUTION tests |
| RV-TL-06 | `order/test` coverage for SHADOW (BX-PROBE-18), coexisting protective orders (BX-PROBE-06), `openOrders` versus `openAlgoOrders` (BX-PROBE-04), a predicted-funding source for TL-04. USER DEPARTURE 2026-10-09 (RD-Q-29): BX-PROBE-04 and BX-PROBE-06 need orders placed and no demo account exists, so they stay UNPROVEN until first observed with real money (README RD-Q-53, accepted 2026-10-09); while coexistence of two protective orders is unproven, the "otherwise" branch of BX-DC-08 (cancel, place, verify, emergency close if the place fails) is the written path, and TL-09 reads both stores; BX-PROBE-18 uses `order/test` only; EXECUTION decided on 2026-10-09 (review finding DA-08) that BX-PROBE-18 is a no-effect, optional probe that is not a gate and needs the trade key, so it runs at the earliest in Phase 13, and until then `order/test` coverage is UNPROVEN and SHADOW validation is the local filter checks | the probes (BX-PROBE-18); BX-PROBE-04 and 06 re-expressed as `SimExchange` scenarios |
| RV-TL-07 | Shim cold start fits `runtime.shim.startup_budget_ms` (5000) with antivirus and after a reboot; the reviewer figures of section 8 (2,494 ms cold, 711 to 735 ms warm, 605 modules) are one machine, one clean venv | VP-04 |
| RV-TL-08 | The Ollama bridge resends all tool definitions each turn (inference from OL-07); 150 to 300 tokens per definition; roughly 3 characters per token for compact JSON results (TL-L2); what Ollama does when a prompt exceeds `num_ctx`; whether the API reports prompt token counts | PRB-15 |
| RV-TL-09 | KV cache of 0.14 MiB per token for `qwen3:8b` at f16 is my arithmetic on the VERIFIED architecture; whether 8,000 to 12,000 tokens stayed fully on the original development-laptop GPU (historical); Linux runtime capacity requires its own evidence | PRB-14 |
| RV-TL-10 | `evidence_class` EXCHANGE_CONSTRAINTS on the TL-20 `admission` block is what SC-D04 rule 4 means by "feasibility record" | SECURITY, MARKET_INTELLIGENCE |

## Open questions for the user

STATUS: ANSWERED 2026-10-09 (`spec/readme-answers.md`). Q-TL1, Q-TL2, Q-TL3, Q-TL4, Q-TL7, Q-TL8 and Q-TL9: the recommended default of each was adopted through README RD-Q-35 ("ALL OTHER RD-Q", the tool-layer rules accepted as a bundle). Q-TL5: ANSWERED explicitly (RD-Q-21), yes: LOCAL (Ollama) episodes may receive absolute equity and external episodes stay on fractions of equity and R multiples. Q-TL6 is addressed to the lead architect and was not asked of the user. The rows are kept as the record of what was asked.

| ID | Question | Recommended default |
|---|---|---|
| Q-TL1 | In an ENTRY cycle, may FINAL_DECISION also call `close_position` and `modify_protection` on the position it just opened? | No. `ORDER_FILLED` starts a MANAGE cycle within one scheduling step; `Guard` covers the gap |
| Q-TL2 | Accept the leg rule of 5.4: one ENTER or ADD per trade and trigger, while risk-reducing actions may repeat under one trigger once the previous one took effect or FAILED (a blind identical repeat of a reduction then reduces again, bounded by the WRITE budget and reduce-only)? | Yes |
| Q-TL3 | Reject entries whose only decisive evidence is unverified news or sentiment (TL-V10)? | Yes |
| Q-TL4 | A definitive exchange reject is `tool_status` OK with `success:false`, `outcome_class` REJECTED. Add `EXCHANGE_REJECTED` to the closed set instead? | Keep OK plus REJECTED; the set stays closed |
| Q-TL5 | May LOCAL (Ollama) episodes receive absolute equity, since nothing leaves the PC, while external episodes stay on fractions (Q-07)? | Yes |
| Q-TL6 | Glossary points for the lead architect: GL 2.1 calls the AI-or-SYSTEM field of a Decision `origin`, AG-03 uses `origin` for SCANNER or AI_INITIATED and AG-12 calls AI or SYSTEM `source`; the vocabulary additions listed in section 10; the RK-22 `changes` versus TL-27 `limits` argument name | Adopt AG-12's `source` for AI or SYSTEM and keep `origin` for SCANNER or AI_INITIATED; append the names; keep `limits` (a complete set) |
| Q-TL7 | May FINAL_DECISION ever receive raw headlines (for example when NEWS_ANALYST is unavailable)? | No: the cycle runs without news evidence and ends NO_TRADE if the setup needs it |
| Q-TL8 | If P-LOCAL-PM does not fit the measured fast-tier context (TL-L4), should the local POSITION_MANAGER run Form A on a compact pack, with Core applying the reduce-only intake? | Not in v1: AI_LOCAL_ONLY manages by `Guard` and exchange-side protection only; revisit after PRB-14 and PRB-15 |
| Q-TL9 | RISK_GOVERNOR sees strategy versions only as per-episode aliases (TL-P2); is losing readable names acceptable? | Yes |


## Amendments 2026-10-09

Source: `spec/readme-answers.md` (the user's answers, 2026-10-09). Each line is answer id -> section changed. Edits only; nothing was executed.

| Answer id | Sections changed |
|---|---|
| RD-Q-33 (resting limit entries allowed from the start; USER DEPARTURE) | Header paragraph; 3.2 (TL-V9: the refusal applies only if the key is set false, GTD conversion is the normal path); 9 (TL-T05: refusal case sets the key false, default case asserts acceptance as GTD); Assumptions (A-TL-09: projected value true by default) |
| RD-Q-21 (money data to external providers only as fractions and R multiples; default adopted explicitly) | 1.4 item 4 and new item 6 (the mechanism SECURITY SC-R11 and GL ask TOOLS to specify, marked PROPOSED); 4 (row TL-08 cross-reference); Open questions (Q-TL5 answered) |
| RD-Q-15 (a stop only tightens; default adopted) | 4 (row TL-34 `modify_protection`) |
| RD-Q-37 (universe: every eligible perpetual; USER DEPARTURE) | 4 (row TL-29 `set_active_universe`) |
| RD-Q-29 (no Binance demo account; USER DEPARTURE) | Assumptions (RV-TL-06: BX-PROBE-04 and BX-PROBE-06 stay UNPROVEN until first observed live; BX-PROBE-18 uses `order/test` only) |
| Review DA-08 (2026-10-09; no user answer) | Assumptions (RV-TL-06): BX-PROBE-18 follows the EXECUTION decision: optional, not a gate, needs the trade key |
| RD-Q-53 (ANSWERED 2026-10-09, Step 1b closing answers: accepted) | Assumptions (RV-TL-06): the wording "README follow-up RD-Q-53" becomes "accepted 2026-10-09"; BX-PROBE-04 and BX-PROBE-06 stay UNPROVEN until first observed with real money and the "otherwise" branch of BX-DC-08 stays the written path. No tool contract changed |
| Review DA-11 (2026-10-09; no user answer) | 4 (row TL-29 `set_active_universe`): The admission gate is also re-evaluated at every ENTRY decision (MI-U7); the interim rule for AI removals (MI 4, tier A) is cited; the open question stays README RD-Q-52 |
| RD-Q-17/18/19 resolution, RD-Q-19 (GO LIVE at L1, no second factor; USER DEPARTURE), RD-Q-29 clarification (real money from the first run, no staged allocation; USER DEPARTURE), RD-Q-06, RD-Q-10 (procedural guardrails, no numeric cap) | 9 (residual-risk paragraph); Assumptions (A-TL-03) |
| RD-Q-35 and ALL OTHER RD-Q (defaults) | Open questions (status line for Q-TL1 to Q-TL9) |

Kept unchanged because the user did not change them: one contract with two bindings and `ToolGateway` as the only authorization point; the episode token is not an exchange credential; no tool exists for margin type, position mode, transfers, withdrawals, credentials, class H or C keys, resuming after STOP LIVE or EMERGENCY, or enabling LIVE (TL-D09); the structure-only RISK_GOVERNOR profile and the news quarantine; the Risk Engine is the only path to approval and the Execution Engine the only order path; the profiles of 2.2; `can_increase_risk` rules; the book rules of 2.4 (GL BK-01..BK-06) as GL states them.

Not settled by the answers and therefore not decided here: how an AI removal from the active set interacts with automatic inclusion (README RD-Q-52); UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): how the book rules of 2.4 read for a first live tier at the full share, which is GL's to restate once the user answers; EXECUTION EX-R09 asks for exactly the TL-V9, TL-13 and adjustments wording above, so no resting-entry point is left open here.
