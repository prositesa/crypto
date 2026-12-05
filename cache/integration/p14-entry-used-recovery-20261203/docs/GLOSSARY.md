# GLOSSARY - binding vocabulary and decisions

Document ID: GL. Date: 2026-10-08; revision 2: 2026-10-09; revision 3: 2026-10-09 (the user's recorded answers of `spec/readme-answers.md` are applied; every changed passage carries the label USER DEPARTURE 2026-10-09 or ANSWERED 2026-10-09 with its answer row, and the list is in "Amendments 2026-10-09" at the end). Author role: lead architect. Phase 1 of 20 (M§84): architecture only, no implementation code.

Status: BINDING for the eleven architecture documents: ARCHITECTURE, AI_PROVIDERS, AI_AGENT, TOOLS, EXECUTION, RECONCILIATION, RISK_PORTFOLIO, MARKET_INTELLIGENCE, LEARNING_RESEARCH, SECURITY, DEPLOYMENT_DESKTOP (all under `docs/`).

Inputs: `spec/master-prompt.md` (M§1-M§87, PRIMARY), `spec/ai-native-spec.md` (A§1-A§47, secondary), `spec/user-decisions.md` (UD-01..UD-07 and UD-17 binding; UD-08 and UD-10..UD-16 are the assistant's proposals only; UD-09 void), `spec/readme-answers.md` (the user's answers RD-Q-nn of 2026-10-09; they win over the README defaults and over any row of this file they contradict), `research/providers.md` (ids CL-, CX-, GM-, OL-, PRV-, PRB-, RSK-), `research/binance.md` (BX-), `research/runtime.md` (MCP-, SDK-, CLI-, TC-, RT-, RV-, VP-).

Revision 2 (2026-10-09) applies review findings; names stay append-only, but rows whose meaning changed are listed here so the other documents can mirror them:

| Finding | Change | Where |
|---|---|---|
| F-04, F01 (book of an intent on existing exposure) | New book-binding rules BK-01..BK-06; INV-19 split into clauses (a) and (b); the book of an intent on an existing trade or order is that object's book, `min(stage, ceiling)` selects the book only for new entries; a version at LAB, REJECTED or RETIRED has no online rung; a FROZEN symbol is the one per-symbol exception, handled by `Guard` (BK-03) | D-07, D-15, D-16, 1.3, 1.4, INV-19, 2.1, 2.3, 2.4, section 3 rule 8 |
| PT-04 (lockdown assertion differs per provider) | Lockdown assurance table: PREVENTIVE and pre-turn for `claude_cli`, DETECTIVE for `codex_cli`; Codex write-tool roles gated by PRB-08 refusal evidence; the Codex event watch fails closed (an `item.*` of an unrecognised kind is a violation, benign kinds enumerated from the PRB-08 capture) | 1.2, D-05, D-29, G-RV-15, G-RV-16, Q-08 |
| F06 (idempotency inputs) | `leg` has one definition in 2.13: earlier approved intents of the same action and target under a different `trigger_ref` (the base rule), plus the refinement for the non-entry actions (REDUCE, CLOSE, MOVE_PROTECTION, CANCEL_ORDER, REPLACE_ORDER) that lets a same-trigger re-intent get a new leg after a COMPLETED intent changed the trade state or after a FAILED one, as TOOLS 5.4 already ruled; `decision_id` reserved at episode start, a revision carrying the returned `revision_decision_id`; reconstructed Decision (origin SYSTEM) | 2.1, 2.11, 2.13, 1.2 |
| F13 (no system-wide OBSERVE mode) | RUN and every restart set `live_authorized=false` and ceiling SHADOW; versions keep their recorded stage; OBSERVE is the entry rung of a first run only | D-06, D-14, 1.4 RUN, 2.3, 2.4 |
| F23 (missing names, internal inconsistencies) | Appended reason codes, events, ids, components, `ctl` commands; D-33 equals the 2.6 local-model column; 2.11 diagram gains the edges to UNKNOWN (SENT, ACKED, PARTIALLY_FILLED, TRIGGERED); `AuthorityState` named in 2.1; departures DEP-01..DEP-04 listed in 1.5 including A§29 | 1.5, 1.11 O-03, 2.2, 2.6, 2.10, 2.11, 2.12, 2.13, D-33 |
| F-05 (GO LIVE at L1 with a recorded risk acceptance) | The recorded L1 acceptance is withdrawn as a GO LIVE precondition: L2 or L3 with a non-stale passing VP-09 attestation is required, L1 stays valid for OBSERVE, PAPER and SHADOW; the question stays open as Q-05 with SECURITY Q-SC-06. SUPERSEDED 2026-10-09: the user dropped the isolation requirement and GO LIVE runs at L1 with no second factor (RD-Q-17/18/19 resolution, DEP-06) | D-27, 1.4 (GO LIVE package), Q-05 |

> **Current platform interpretation (2026-10-25).** All product runtime (core, risk, execution, storage, portal and brain coordination) belongs on the CCR2116's Linux containers. Preserve the separate trader-vps, trader-brain, trader-sbox and trader-workshop boundaries; this is not an instruction to merge them. The laptop is only a development/build/test/sync/browser client; runtime continuity must not depend on Windows or laptop uptime. Q-SI3-1/A3 (user 2026-10-23) authorizes the program-side native Linux CORE vault and its current KeyManager/raw-key custody until SI9, alongside the separately built SI3 safe-box vault. Both use the same pinned L6 format and shared known-answer DATA; no code import crosses the boundary, and the program does not use the box vault before SI9. SI9 migrates the data and removes the CORE copy. No TMP-SB-L6 shim, cross-import/AR-SB-02 exception, locked-INVARIANT change or change to the 5-second vault-lock budget is authorized. These are current platform requirements, not a claim that the complete backend, portal, supervision, e-mail or deployment is implemented, accepted or LIVE. Actual readiness requires the existing component/native gates. Dated Windows measurements and retired recipes retained below are history only; their API names are neither current dependencies nor optional product runtime paths. Non-platform risk limits, authority/authentication rules, invariants and provider constraints are unchanged and remain governed by the later user amendments. Windows-only historical API/probe text retained for provenance is not a current executable product requirement.

## 0. How every document uses this file

### 0.1 Authority and change rules

| # | Rule |
|---|---|
| 1 | If a document disagrees with this file, this file wins. The author states the conflict under "Open questions for the user"; the author never deviates silently. |
| 2 | Authors do not edit this file. A missing term, tool, event, code or key is reported in the author's return value (`vocabulary_additions`); the lead architect appends it. Names are append-only and are never renamed. |
| 3 | A DECIDED row follows from a user decision (UD-01..UD-07, UD-17, and the RD-Q answers of 2026-10-09), a surviving specification section, or a verified fact. A PROPOSED row is the lead architect's choice; the user may overrule it (see Open questions). |
| 4 | Where a document needs a number, it declares a named configuration key and writes the value as "proposed default - to be calibrated by evidence". AI-owned keys (class A, 2.14) carry no seed value in this file. |
| 5 | No profit promise and no performance figure anywhere (M§83). The daily $3,000 and the $1,000,000 are dashboard benchmarks only (INV-17). |
| 6 | Added 2026-10-09. Where `spec/readme-answers.md` differs from a README default or from a row of this file, the answer wins and the passage carries the label USER DEPARTURE 2026-10-09 with the answer row. A departure changes only what the answer says. Where it collides with an invariant whose basis the answer does not name, the invariant stays as written and the collision is listed in Amendments 2026-10-09 as an open conflict. |

### 0.2 Evidence and status tags

| Tag | Meaning |
|---|---|
| VERIFIED | Read in an official first-party source; cite the research id (for example CL-03, BX-ALG-01) or the URL and date. Pages read through a summarising fetch tool are marked "extract". |
| REQUIRES_VERIFICATION | Not read, partly read, third-party [3P], contradictory, or inferred. Must be closed by a probe (PRB-, BX-PROBE-, VP-) before money or a policy decision depends on it. |
| DECIDED / PROPOSED | See rule 3 above. |
| UNDECIDED-FIRST-LIVE | Added 2026-10-09 (review finding DA-01). One identical marker for every passage whose content depends on a question the user has not answered: how a strategy version first reaches the LIVE book on a first run (README RD-Q-48 and RD-Q-49). The user's answer "real money from the first run, no staged allocation" (RD-Q-29 clarification, DEP-07) and the rung ladder (D-14 and RUN step 10, INV-13, INV-19 (a), BK-02) cannot both be built as written. A first-run version sits at OBSERVE, so (i) if GO LIVE needs no SHADOW evidence but the ladder stays, GO LIVE opens and no version can place a real entry, and (ii) if the ladder stays as the path, the first real order waits for the OBSERVE, PAPER and SHADOW dwell times and gates (the starting template of LEARNING_RESEARCH 8.3 adds up to about two months). **Choice A:** a first-run version is created at a live-eligible stage, GO LIVE needs no SHADOW evidence, and INV-13, INV-19 (a), BK-02, D-14 and RUN step 10 get an explicit first-live-entry exemption. **Choice B:** the rungs stay the path to the first real order, so "from the first run" is read as "the first GO LIVE after the gates, with no reduced-allocation tier and no demo account". RD-Q-49 adds: one live rung or two, and whether the AI-authored policy may set a live share below 1.00. A passage that carries this marker states neither choice. Until the user answers, no phase builds from such a passage the part that depends on how a first-run version reaches the LIVE book: the stage and rung checks of the entry gate (Phase 5), the `Promo` live gates (16), the preconditions of the GO LIVE button (17) and the unlock of GO LIVE (19); when the answer is recorded, every passage carrying the marker is rewritten in one pass and the marker is replaced by "CLOSED <date>: see ...", never deleted (names are append-only). |

### 0.3 Document set, short codes and id prefixes

Each document prefixes its own stable ids, so cross-references never collide with research ids (`BX-`, `PRV-`, `RT-`, `RV-`, `VP-`, `PRB-`, `CL-`, `CX-`, `GM-`, `OL-`).

| Document | File | Code | Id prefix |
|---|---|---|---|
| Architecture | ARCHITECTURE.md | AR | `AR-nn` |
| AI providers | AI_PROVIDERS.md | AP | `AP-nn` |
| AI agent | AI_AGENT.md | AG | `AG-nn` |
| Tools | TOOLS.md | TL | `TL-nn` |
| Execution | EXECUTION.md | EX | `EX-nn` |
| Reconciliation | RECONCILIATION.md | RC | `RC-nn` |
| Risk and portfolio | RISK_PORTFOLIO.md | RK | `RK-nn` |
| Market intelligence | MARKET_INTELLIGENCE.md | MI | `MI-nn` |
| Learning and research | LEARNING_RESEARCH.md | LR | `LR-nn` |
| Security | SECURITY.md | SC | `SC-nn` |
| Desktop deployment | DEPLOYMENT_DESKTOP.md | DP | `DP-nn` |

Cross-reference forms: `GL:D-07` (decision), `GL:2.4` (section), `M§25`, `A§19`, `EX-12`, `BX-DC-06`.

### 0.4 Style contract

English, lean and dense. Tables and valid mermaid (quote every label that contains a space-sensitive or special character; no HTML in labels). Stable ids. No emojis, no filler. Every authored document ends with three sections, in this order: "Spec coverage" (table: M§ number, and A§ number where relevant, to the section of that document), "Assumptions and REQUIRES_VERIFICATION", "Open questions for the user" (each with a recommended default; never re-ask what a DECIDED row here settles). Third-party sources are labelled [3P]. The assistant that writes the documents never trades and never touches credentials (UD-07); the designed software does.

### 0.5 Data conventions (binding)

| Topic | Rule |
|---|---|
| Time | UTC only. Stored as `ts_utc_ns` (integer nanoseconds) plus a monotonic reading where ordering matters. Durations carry a unit suffix in the key or field name (`_ms`, `_s`, `_min`, `_h`). Exchange time is corrected by the measured offset (BX-DC-10). |
| Numbers | Prices, quantities, balances and PnL in currency are decimal strings in JSON and `Decimal` in code. Ratios, probabilities and scores are floats. Fractions of equity are written as fractions (0.01 = 1 percent), never as percents, in keys and fields. |
| Risk units | `R` = realized PnL divided by the initial risk of the trade (distance from entry to the stop times size). Reports use R and percent of equity by default. |
| Symbols and sides | Exchange symbols upper case (`BTCUSDT`). Position direction `LONG` / `SHORT`; order side `BUY` / `SELL`. One-way position mode only (BX-DC-13). |
| Timeframes | Exactly `1m`, `3m`, `5m`, `15m`, `30m`, `1h`, `4h`, `1d` (M§13). |
| JSON for hashing and ids | Canonical form = keys sorted, no whitespace, UTF-8, only strings and integers in hashed or id-forming fields (no floats). Adopting RFC 8785 is REQUIRES_VERIFICATION (RV-14). |
| Free text | Never drives an order (M§11, INV-11). Any text that reaches an AI from outside (news, exchange strings, tool output) is untrusted data (D-29). |

### 0.6 Preferred terms (binding vocabulary rules)

| Use | Do not use | Reason |
|---|---|---|
| Trade Intent | signal, order request, AI order | The AI only produces an intent; only the Execution Engine submits orders (M§58) |
| Risk Engine (deterministic code) / Risk Analyst (AI role) / Risk Governor (AI role that authors limits) | "Risk AI" for the engine | Three different things |
| episode (one stateless provider invocation) / cycle (episodes serving one decision) / session (the MCP tool session of a Form T episode only) | session for a provider call | Avoids three meanings of "session" |
| book (where effects land) / rung (ladder level) / stage (rung a strategy version holds) / ceiling (highest rung the system permits) | "mode" for all four; "system mode OBSERVE" | Mode is used only for the name of a rung. The running system has no mode: a start or restart sets `live_authorized=false` and the ceiling, and every version keeps its own stage (D-14) |
| exchange state | local state, "AI belief" as truth | The exchange is the source of truth (M§20) |
| NO_TRADE (a decision) / no-trade condition, code `NTC.*` (a system condition) | "skip", "idle" | NO_TRADE is a normal outcome (M§15) |
| protection (the set of exchange-side loss-capping orders of a position) / algo order (Binance conditional order in the Algo Service) | "SL/TP order" generically | Binance moved conditional orders to a separate service (BX-ALG-01) |
| benchmark | target (for $3,000 and $1,000,000) | UD-14, M§27, M§46 |
| hypothetical / counterfactual | profit, PnL (for NO_TRADE or OBSERVE outcomes) | Never counted as real (M§31, M§32, INV-16) |
| limit (AI-owned numeric bound) / invariant (code property, not configurable) / exchange constraint | "hard limit" without saying which | UD-17 splits them |
| reconciliation (compare and repair against the exchange) / resync (re-fetch REST state) | "sync" | Different operations |
| provider (a service channel such as `claude_cli`) / model (a model id inside a provider) | "AI" for either | M§3, M§5 |
| Champion / Challenger (strategy versions) | for AI providers | M§37 |
| GO LIVE / STOP LIVE (the two human actions; capitals) / LIVE TRADING CONFIRMATION (the typed string, M§77) | "enable live", "pause" | UD-17 |

## 1. Decisions

Columns: ID, decision, rationale, status (DECIDED or PROPOSED), whether the user must confirm (Q-nn refers to the last section). Detail sections 1.1-1.11 follow the table; enumerations and names are in section 2.

| ID | Decision | Rationale | Status | Needs user confirmation |
|---|---|---|---|---|
| D-01 | Process model on the CCR2116 Linux runtime with the approved separate containers: `core` (resident, single instance; the interim holder of exchange keys under Q-SI3-1/A3 until SI9 and the only database writer; hosts Tool Gateway, Risk Engine, Execution Engine, OMS, Recon, Guard, Scheduler, Event Bus, AdminApi); `harness` (Provider Gateway and Ollama bridge; spawns provider CLIs); `shim` (per-episode stdio MCP server, stateless, keyless); `ctl`; `dash`; `lab` workers. Provider CLIs and Ollama are external programs. All AI-side processes (`harness`, CLI children, `shim`) hold no exchange credential, and the harness handles no provider credential. See 1.1 | MCP stdio servers are launched per client invocation and are stateless (MCP-06, MCP-07 VERIFIED); a SIGTERM leaves a `claude -p` turn unfinished with exit 143 (CLI-13 VERIFIED); so keys, risk, order state and reconciliation need a resident process (RT-D01). Credential non-touch (PRV-02) | DECIDED | No |
| D-02 | `dash` is a separate keyless process: it reads the database read-only and sends commands only through AdminApi, the same channel as `ctl`. `lab` workers run backtests and simulations outside `core`. `ctl watch` (a scheduled task) checks the Core heartbeat and notifies. This changes RT-D08, which put the dashboard inside Core | Web-facing parsing code stays out of the key-holding process; CPU-bound jobs must not stall the asyncio loop that runs reconciliation and risk; all human surfaces share one audited command path | PROPOSED | No |
| D-03 | Dashboard = router-served web portal reached securely from the user's browser: vendored static assets (no CDN), SSE for push, Host allow-list, no CORS, Origin plus custom-header plus SameSite=Strict cookie (RT §10.2; its TOTP step-up for loosening is NOT_APPLICABLE: there is no second factor, USER DEPARTURE 2026-10-09, RD-Q-19). PySide6 is NOT the primary UI. It stays available as an optional tray/toast shell from Phase 17 on. This deviates from M§60 (recommended PySide6). ANSWERED 2026-10-09 (RD-Q-40): the user adopts the local web UI on 127.0.0.1, English now with a string catalogue, Arabic (right-to-left) later (DEP-03) | PySide6 is installable on Python 3.14 on paper: PyPI project page shows 6.12.0 (2026-10-08), Python 3.14 classifier, wheel `cp310-abi3-win_amd64` (VERIFIED, extract; installation untested, REQUIRES_VERIFICATION). PIN MOVED 2026-10-09 per D2: 6.12.0 was younger than the 3-day release-age cooldown, so the optional shell is pinned to PySide6 6.11.2 (DEPLOYMENT_DESKTOP section 2); the VP-08 import check passed with 6.11.2 on CPython 3.14.6 on 2026-10-09 (3 of 3 imports; `docs/evidence/step-1b/vp08-d2/ui-shell.json`). It is not chosen because: a second UI runtime next to a key-holding system adds supply-chain and packaging weight; the web UI reuses the AdminApi, can be verified headlessly during development, and closing the window does not touch Core; the security controls for a loopback web UI are already specified (RT §10.2, VP-10) | DECIDED (user, RD-Q-40) | No (answered) |
| D-04 | An AI call has exactly two forms, one envelope. Form A, ANALYSIS: the application supplies an Evidence Pack, the provider has no tools and returns schema-validated JSON (`AIRequest`/`AIResponse`, M§69). Form T, TOOL SESSION: the provider CLI runs an agentic loop through a per-episode stdio MCP shim with a role-scoped tool list, then returns a schema-validated final JSON. Both run as stateless episodes. See 1.2 | Form A has the smallest attack surface and works when the MCP lockdown is not yet proven; Form T gives the AI the investigate-act-verify loop that A§5, A§13 and A§36 require. Provider-agnostic envelope: M§69 | DECIDED | No |
| D-05 | Provider matrix (verdicts from providers.md §9, VERIFIED/REQUIRES_VERIFICATION carried there): `claude_cli` ENABLE_WITH_CAVEATS, forms A and T, Form T lockdown PREVENTIVE and asserted from the init report before the first turn (event order REQUIRES_VERIFICATION, G-RV-16); `codex_cli` ENABLE_WITH_CAVEATS, forms A and T, serialized runs, lockdown DETECTIVE only (lower assurance; Form T for write-tool roles is gated by PRB-08 refusal evidence, see 1.2); `agy_cli` and consumer Gemini CLI DISABLE_UNTIL_VERIFIED (no form); `ollama` ENABLE_WITH_CAVEATS, Form A natively and Form T only through the in-house bridge, with role limits (D-33); API-key adapters (`anthropic_api`, `openai_api`, `gemini_api`) reserved, OFF, never assumed. v1 is therefore built from Claude plus ChatGPT/Codex plus the local model. The Gemini slot is reserved and shows "Subscription integration unavailable through an officially supported mechanism." (M§4). This departs from UD-02's intent of three subscription providers and is stated here, not hidden. ANSWERED 2026-10-09: RD-Q-24 accepts Gemini DISABLED in v1 with the adapter interface kept (DEP-04; PRB-12, ask Google, is not requested). USER DEPARTURE 2026-10-09 (RD-Q-22, RD-Q-23, DEP-05): the user accepts the provider-rules risk from the start for `claude_cli` and `codex_cli`, so both run without waiting for a vendor reply; the acceptance has no second factor (RD-Q-19); the same Claude account that builds the software carries the trader, with a shared pool. Constraints kept (AP-40): for `codex_cli` an acceptance is refused while OpenAI's terms are unread, so the user reads them first (PRB-10); a vendor no DISABLES that provider and no acceptance overrides it; the GO LIVE package keeps printing "no per-decision human review exists in this design". Plans held (RD-Q-25): Claude Max (5x or 20x; the exact tier is recorded in the setup wizard) and ChatGPT Plus; Claude budgets at the Max class, Codex at the Plus class (5-hour allowance, smaller budget). ALIGNED 2026-10-29: the AP-40 constraints and the probe gates named here are void since 2026-10-10 (`spec/RULES-PRECEDENCE.md`); under the user's amendment of M§4 and M§80 (2026-10-15) every provider with an official sign-in is connected on his responsibility, its terms status shown as a chip and never a gate; the DISABLED Gemini slot (RD-Q-24, DEP-04) is superseded by that amendment and by his decision of 2026-10-23 (`spec/gemini-priority-2026-10-23.md`), so v1 is built from Claude, ChatGPT/Codex, Gemini and the local model, with the brain plan's B13 and B14 providers after them; of those, Grok (`grok_cli`) and Kimi (`kimi_cli`) are planned in Phase 8 since 2026-11-09 (GROK-P8-20261109, KIMI-P8-20261109) | CL-01, CL-03 (VERIFIED): `claude -p` draws plan limits, an end user may sign in to the unmodified binary, unattended 24/7 use is unaddressed. CX-01, CX-02 (VERIFIED): ChatGPT-managed auth in `exec` is an advanced path for trusted private runners, eligibility and Terms of Use unestablished. GM-01, GM-02, GM-05 (VERIFIED extract): Gemini CLI stopped serving consumer accounts on 2026-06-18; wrapping `agy` in other applications is not supported under consumer plans. OL-09 (VERIFIED): no first-party MCP client in Ollama. Codex lockdown: the `--json` event types carry no tool inventory and the config reference has no `apply_patch` switch (providers.md 4.2, CX-06, VERIFIED; event payloads and the gap itself REQUIRES_VERIFICATION, PRB-08) | DECIDED | No (answered: Q-08 by RD-Q-22, RD-Q-24) |
| D-06 | Mode ladder, seven rungs with one meaning each: BACKTEST, SIMULATION (offline), OBSERVE, PAPER, SHADOW, CONTROLLED_LIVE, FULL_LIVE (online). Definitions in 2.3. OBSERVE is the rung a first RUN starts on (UD-01); a restart sets no rung (D-14). SHADOW = live-path rehearsal on real account context that sends nothing. SHADOW stays a rung (RD-Q-41, README default adopted). USER DEPARTURE 2026-10-09 (RD-Q-29 clarification, DEP-07): the user chose real money from the first run with no staged allocation. UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): whether the ladder still gates the first GO LIVE is not decided; see 2.3 Rules | Union of M§53 and A§21 with one meaning per name; keeps the stricter A§21 rung that UD-08 folded into PAPER; binance.md already assumes a SHADOW that "sends nothing" (BX-DC-20) | DECIDED (rung kept: RD-Q-41 default adopted) | No (answered) |
| D-07 | Rungs apply to strategy versions (their `stage`, kept in append-only `StageRecord` rows and never reset by a restart); the system has a `ceiling`. Effects land in a `book` (OBSERVE, PAPER, SHADOW, LIVE; CONTROLLED and FULL are allocation tiers of book LIVE). Book binding (BK-01..BK-06, 2.3): effective rung = min(stage, ceiling) selects the book only for a NEW entry; an intent that targets an existing trade or order lands in that object's own book, and a trade's book is fixed at its entry. Reduce-only, cancel, tightening and wind-down intents on a LIVE-book object always reach the LIVE book while exchange writes are permitted, whatever the ceiling or `live_authorized` (INV-19). Without GO LIVE the ceiling is SHADOW. Real and hypothetical results are never mixed (INV-16) | UD-17(6) promotes strategies and allocation by stage; M§31/M§32 require separation of hypothetical from real; D-15 and D-16 promise that real positions stay managed after a restart or STOP LIVE, which min(stage, ceiling) applied to every intent would silently break (review F-04, F01) | PROPOSED | No |
| D-08 | Human role = exactly two operating actions, GO LIVE and STOP LIVE (UD-17). Emergency controls (emergency kill, CLOSE ALL, cancel entry orders) are safety exits kept outside the AI. One-time setup (install, provider sign-ins, Binance keys, funding, pressing RUN) and maintenance (CLI or software updates) are not operating decisions. AI control covers everything else. Details 1.4 | UD-17, user's explicit decision | DECIDED | No |
| D-09 | AI-owned risk limits and promotion policy: the AI authors, changes, tightens or loosens its `RiskLimitSet` and `PromotionPolicy` only through audited tools (`set_risk_limits`, `set_promotion_policy`); every change is logged with rationale and evidence references and shown on the dashboard with a notification. The Risk Engine enforces the CURRENT limits on every Trade Intent. The residual risk is stated in 1.5 and must be restated in RISK_PORTFOLIO and SECURITY. Proposed procedural guardrails that do not touch numeric authority: changes originate only from GOVERN cycles (role RISK_GOVERNOR, reachable on request within one scheduling step); rationale and at least one evidence reference are mandatory; Core validates structure and exchange-feasibility, never appetite. ANSWERED 2026-10-09 (RD-Q-06, RD-Q-10): the user accepts these procedural guardrails (changes in dedicated GOVERN cycles with rationale and evidence; loosening waits a short delay with notification) and no numeric cap on the AI's authority; the optional per-step slew cap stays OFF | UD-17(3)(4). Recorded departure from M§10, M§25, M§38 and A§19. M§26 and M§44 are NOT departed from and survive as invariants (1.6) | DECIDED (authority); DECIDED (guardrails: user, RD-Q-06, RD-Q-10) | No (answered) |
| D-10 | Invariants INV-01..INV-20 (1.6) are code properties no one configures; they derive from specification sections UD-17 did not touch (M§11, 20, 21, 24, 26, 31, 44, 55-58, 73, 77) | Project non-negotiables: no martingale or revenge sizing, idempotency, exchange truth, fail-safe on bad data, authorized tools only, structured JSON only | DECIDED | No |
| D-11 | Promotion and demotion are automatic and deterministic code (`Promo`) applying the AI-approved `PromotionPolicy` to evidence computed by deterministic code; each step is audited and notified; automatic rollback on degradation. Stages cannot be skipped upward (INV-13). Criteria are config keys under `promo.*` (1.7). The AI sets thresholds and allocation caps; it cannot skip a stage or supply its own metric values. USER DEPARTURE 2026-10-09 (RD-Q-29 clarification, DEP-07): the user chose real money from the first run, with no staged allocation tier. UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): whether the first real money waits for these stages, and how `Promo` and INV-13 apply to the first live entry and after it, is not decided (Amendments, open conflict C1) | UD-17(6), M§28, M§37, M§52, M§53 | DECIDED | No |
| D-12 | Evidence integrity: backtests evaluate deterministic Strategy Specs only. AI judgements are evaluated forward-only (OBSERVE, PAPER, SHADOW, live) because a model's training data may contain the historical period, so a historical replay of an LLM cannot be assumed free of look-ahead (M§75). Any such replay is labelled `LEAKY_REPLAY` and never counts toward promotion | Design rationale, not a verified fact about any specific model; the conservative reading is binding | PROPOSED | No |
| D-13 | Provider exhaustion or disablement: AI Availability Level AAL (2.4) aggregates provider states. AI_FULL: at least two distinct families READY. AI_SINGLE: one external READY. AI_LOCAL_ONLY: only Ollama READY, so no new entries and reduce-only management (PRV-13, PRV-16). AI_NONE: no entries, `Guard` only, exchange-side protection stays, `ai_outage.position_policy` applies. The system may disable a provider on a policy change; only the human re-enables it. ANSWERED 2026-10-09 (RD-Q-14): with open positions and no AI available the default is HOLD_PROTECTED (hold under exchange-side protection) with an alert on the first missed management cycle; FLATTEN_AFTER stays an optional setting; that alert reaches the user only at the PC (RD-Q-44, DEP-09) | M§54, M§67, PRV-07, PRV-16; "do not invent a decision" (M§54) | DECIDED (rules); DECIDED (default HOLD_PROTECTED: user, RD-Q-14); PROPOSED (names) | No (answered) |
| D-14 | RUN = start (or attach to) the autonomous loop with `live_authorized=false` and ceiling SHADOW. RUN and every restart set no system-wide mode: each strategy version keeps its recorded stage and its effective rung is min(stage, ceiling), so versions at PAPER or SHADOW continue on their own books and no dwell window restarts. OBSERVE is the book only for versions at stage OBSERVE, which includes a first run with no earlier stage record (UD-01 "RUN starts OBSERVE"). RUN never enables LIVE, never places a new real entry, never changes limits; reduce-only management of existing LIVE-book trades resumes automatically after reconciliation (D-15, BK-03). Sequence in 1.4. If no `RiskLimitSet` or `PromotionPolicy` exists, the Scheduler queues a bootstrap GOVERN cycle | UD-01, RT-D12; review F13 (a "mode OBSERVE" reset on every restart would undo earned stages) | DECIDED | No |
| D-15 | GO LIVE approves the displayed package (M§77 "LIVE TRADING CONFIRMATION"): exchange, masked account, balance, the limit set currently authored by the AI, the withdrawal-permission check, the AI-approved promotion policy, isolation level, provider assurance status. USER DEPARTURE 2026-10-09 (RD-Q-17/18/19 resolution, DEP-06): the typed phrase is the only confirmation, there is no second factor, and GO LIVE is available at any isolation level including L1; the package lines are in 1.4. After any process restart, `live_authorized` is false and the ceiling is SHADOW; position management and protection verification resume automatically after reconciliation and act on the LIVE book for every trade that book owns (BK-03), new real entries wait for GO LIVE, and an own working entry order still resting on the exchange is cancelled by id when RECOVERING ends (BK-07) | UD-17(1); A§21 default OBSERVE; RT-D12 "previously LIVE does not auto-resume" | DECIDED (package); DECIDED (restart rule: README default adopted, RD-Q-13) | No (answered) |
| D-16 | STOP LIVE: immediate, no new real entries; unfilled entry orders are cancelled by id; protective orders stay; open positions are wound down by the AI's exit logic under reduce-only tools, which act on the LIVE book (BK-03); ceiling falls to SHADOW, which affects new entries only. Emergency CLOSE ALL is separate: reduce-only market close per symbol, then cancel leftover protection (BX-DC-09) | UD-17(2), M§54, carried-over kill-switch rule | DECIDED | No |
| D-17 | Database: SQLite WAL, `synchronous=FULL` for `core.db`, `NORMAL` for `market.db` (two table classes in one file, REBUILDABLE and RECORDED: AR-DB-03 rule 5, DP-13; ANSWERED 2026-10-09, RD-Q-38, default adopted), STRICT tables, one writer inside `core`, repository interfaces over SQLAlchemy Core, portable types, version assertion at start. PostgreSQL only when a concrete need appears. Path in 1.10 | M§59, M§60, RT-D06, DB-01..DB-11 (VERIFIED). SQLAlchemy 2.1.4 lists Python 3.14 (PyPI extract 2026-10-08, VERIFIED extract). PIN MOVED 2026-10-09 per D2: 2.1.4 was uploaded on 2026-10-07, inside the 3-day cooldown, so the project pins SQLAlchemy 2.1.3 (DEPLOYMENT_DESKTOP section 2); it also lists Python 3.14 and the VP-08 import check passed with it on 3.14.6 | DECIDED | No |
| D-18 | Audit log: hash-chained, append-only, anchored outside the writer's reach; the audit row is written BEFORE any governance change or order dispatch takes effect (INV-20); risk-reducing safety exits use the `EmergencyJournal` when the chain is unwritable (INV-20, SECURITY 9.2) | M§64, A§44, RT §9.2 | DECIDED | No |
| D-19 | Provider performance learning and the AUTO router follow the honesty rules R-01..R-12 in 1.8: paired tasks, outcome labels from code, exploration share, minimum samples, multiple-comparison control, hysteresis, version-aware cells, calibration before use. AUTO falls back to the CONFIG table until evidence passes | M§8, M§9, M§48, M§70-M§72 | DECIDED | No |
| D-20 | Ensemble: `ensemble_mode` SINGLE, MULTI, DEBATE, CONSENSUS. Advisors first answer independently on the same Evidence Pack hash; Bull and Bear use different providers when two are READY; FINAL_DECISION must record why it deviates from any advisor; a vote never decides; error correlation between providers reduces the weight of agreement; the Risk Engine stays authoritative | M§7, M§16, M§17, M§71 | DECIDED | No |
| D-21 | AI is woken by deterministic triggers, never by a per-tick or continuous loop; periodic scanning (A§39) and periodic position review are coarse scheduled events (`SCAN_DUE`, `MANAGE_DUE`) with a configured interval. The Scheduler coalesces events, applies priority classes P0..P4, stale-event TTL and per-provider budgets with a reserve for the user's own use. Extra-usage or credit overage features stay OFF everywhere; a rejection that needs credits means EXHAUSTED | A§25, M§61, PRV-08, OQ-07 default | DECIDED | No |
| D-22 | Linux router/container recovery responsibilities are fixed in 1.9 (crash, restart, reboot, container interruption, network loss, exchange outage, clock skew, battery, DB corruption, login expiry) | M§1, M§65, M§66, RT §11 | DECIDED | No |
| D-23 | Clock: measure offset against exchange time at start, after every resume and periodically; block entries above the alarm threshold; deployment configures/validates native Linux time synchronization; `-1021` is handled by resync, never by resend loops | BX-TIME-01..04 (VERIFIED), BX-DC-10, RT-D11. Historical laptop fact only: Windows Time was stopped; this is not a Linux runtime requirement | DECIDED | No |
| D-24 | **Historical platform record (laptop power/AC/hold-awake mechanism retired by the existing Linux L5 amendment at 2.14; no new risk gate changed here)** Power: while any real position or LIVE book exists, `core` holds a hold-awake request; LIVE entries require AC power; lid-close or sleep is an outage, not a mode, covered by exchange-side protection and the resume protocol. A lid-closed "do nothing on AC" configuration is allowed only after VP-05 passes and the user approves it. ANSWERED 2026-10-09 (RD-Q-42, README default adopted): real entries only on AC power, lid-close or sleep counts as an outage, and the PC is kept awake on AC in the non-live modes (`AC_ALWAYS`) | `SetThreadExecutionState` cannot block lid-close or power-button sleep; Modern Standby delays entry up to 5 minutes on battery (PWR-01, PWR-04 VERIFIED) | DECIDED (user, RD-Q-42) | No (answered) |
| D-25 | Exchange execution: Binance USD-M first behind `ExchangeAdapter`; protection uses Algo Service orders (`/fapi/v1/algoOrder`) and is verified by a three-way join over positions, open orders AND open algo orders; journal-first intents; outcome classes (2.12); INDETERMINATE is resolved by query, never by resend; client ids minted by Core, never reused. USER DEPARTURE 2026-10-09 (RD-Q-29 and clarification, DEP-07): there is no Binance demo account anywhere in the program, so there is no demo for contract tests. Contract tests run on `SimExchange` and recorded fixtures, which prove our handling and not the exchange's behaviour; the probes of binance.md section 16 that need orders or forced triggers have no place to run and are re-expressed as `SimExchange` tests of our handling or marked NOT_APPLICABLE by their owner (EXECUTION, RECONCILIATION); what they would have shown about the exchange stays REQUIRES_VERIFICATION until observed with real orders | BX-ALG-01, BX-ALG-11, BX-ERR-02..08, BX-DC-01..09, BX-DC-20 (VERIFIED/RV as tagged there) | DECIDED | No |
| D-26 | Ids: `trade_intent_id` is deterministic (formula in 2.13); `client_order_id` = 3-letter role, hyphen, 26-character ULID, within `^[\.A-Z\:/a-z0-9_-]{1,36}$` and never reused; other ids are prefix plus ULID. A repeated identical decision maps to the same intent id | M§21; BX-ORD-03 (regex VERIFIED; reuse scope REQUIRES_VERIFICATION, BX-PROBE-02); BX-CFG-05 | DECIDED | No |
| D-27 | **Historical platform record (Windows L1/L2/WSL mechanism/disclosure is historical; current Linux container/custody law and later authority amendments remain binding)** Credential posture: L0 always (withdrawals disabled, separate read and trade keys, keys only in `core` memory, Risk Engine in `core`); L1 harness capability restriction in all modes. USER DEPARTURE 2026-10-09 (RD-Q-17/18/19 resolution, which supersedes the answers RD-Q-17 and RD-Q-18; DEP-06): the user dropped the isolation requirement. GO LIVE does not require L2 or L3, needs no attestation and has no second factor; it is available at L1 and is confirmed by the typed phrase only. The GO LIVE package must print: "isolation level L1: code running as your Windows account can read the exchange trade key and can call GO LIVE; no second factor". This reverses revision 2 (F-05), which had withdrawn the L1 path. L2 (second local Windows user) and L3 (WSL2 with mirrored networking) with a VP-09 attestation (SECURITY SC-D10) stay specified as optional hardening and are not a GO LIVE precondition. No OS-level secrecy exists against code running as the same user (CRED-02, CRED-03, CRED-05 VERIFIED), so without isolation or a second factor nothing separates a malicious local program from GO LIVE and from the exchange keys (SECURITY 5, 8) | RT-D04, RT §8; RSK-04 | DECIDED (levels); DECIDED (what GO LIVE demands: user, RD-Q-17/18/19 resolution) | No (answered) |
| D-28 | Data minimisation toward external providers: prompts and tool results use fractions of equity and R multiples; absolute balances and PnL in currency stay local; no keys, account ids, addresses or withdrawal details ever. Order and position quantities in base units remain visible because exchange-state verification needs them. ANSWERED 2026-10-09 (RD-Q-21): only fractions of equity and R multiples go to Claude and ChatGPT; the local model (Ollama, bound to 127.0.0.1, nothing leaves its approved local Linux runtime boundary) may see absolute equity | PRV-11, OQ-06 default | DECIDED (user, RD-Q-21) | No (answered) |
| D-29 | Prompt-injection posture: every tool result and Evidence Pack field is untrusted data inside delimiters; advisors have no write tools; the provider lockdown is asserted at runtime, and how depends on the provider (1.2, lockdown assurance table): for `claude_cli` PRE-TURN from the init report, the episode aborted before any output is trusted if a tool outside the allow-list is listed; for `codex_cli` only DETECTIVE from the event stream, because Codex reports no tool inventory, so the process tree is killed at the first non-trader tool event and the call may already have run; for `ollama` the in-house bridge is the only executor of tool calls. The Risk Engine and invariants bound the damage. An attempt to use a tool outside the allow-list is logged `PROV.LOCKDOWN_VIOLATION`, and any other suspected injection is logged with the offending field; both raise a `SECURITY_EVENT` | PRV-04, RT-R09; CL-15 (VERIFIED that `system/init` reports tools); providers.md 4.2 and CX-06 (VERIFIED: no Codex tool inventory, no `apply_patch` switch); review PT-04 | DECIDED | No |
| D-30 | Configuration has three classes: H (human or installer only), A (AI-owned, written only through audited governance tools), C (code constants). Bootstrap file `bootstrap.toml` (read-only, stdlib `tomllib`) holds paths and ports; mutable configuration lives in the database, versioned, typed, class-tagged; secrets never in configuration. Namespaces in 2.14 | M§81 allows file or database; UD-17 needs AI-writable, audited, versioned keys | PROPOSED | No |
| D-31 | Universe: eligibility is a code rule (USDT-margined `PERPETUAL`, status `TRADING`, ASCII symbol, no TradFi perpetuals); the AI chooses and changes `universe.active_set` inside eligibility; the seed set is BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT, XRPUSDT (A§39). The user may restrict it in settings. USER DEPARTURE 2026-10-09 (RD-Q-37, DEP-10): the user said "everything on futures", recorded as: the universe is every Binance USD-M crypto perpetual with status `TRADING` that passes the fixed, code-owned eligibility gates (status, spread, depth, listing age); TradFi perpetuals, SETTLING symbols, quarterlies and non-USDT quotes are excluded unless the user says otherwise; the AI cannot loosen the gates (class C with H restriction, `universe.eligible.*`, 2.14). The seed set of five is therefore a starting point and not a restriction. Whether the AI still narrows `universe.active_set` inside this universe through `set_active_universe`, and whether a smaller monitored set remains, is not settled by the answer (Amendments, open conflict C3) | BX-DC-16; UD-17 gives operating control to the AI | DECIDED (user, RD-Q-37) | No (answered) |
| D-32 | Benchmarks ($3,000 per day, $1,000,000 equity) are dashboard metrics only. They are never passed to an AI, never reach the Risk Engine and never alter size, leverage, or whether the system trades | M§27, M§46, M§83, UD-14 | DECIDED | No |
| D-33 | Local-model role limits (identical to the local-model column of 2.6): Ollama may run SCREENER; the lenses of MARKET_ANALYST (never as the sole analyst); the lenses of NEWS_ANALYST for classification tasks only; EXECUTION_ANALYST (lens ORDERBOOK) once its conformance score is measured; TRADE_REVIEWER; the lenses of RESEARCH_ANALYST; reduce-only POSITION_MANAGER; FINAL_DECISION only as a non-sole participant. It can never be the sole approver of a new real entry and never runs BULL_ANALYST, BEAR_ANALYST, RISK_ANALYST, PORTFOLIO_ANALYST or RISK_GOVERNOR. A model is registered only with licence, source URL, check date, measured fit and conformance score | PRV-13, OQ-05 default, 6.3 and 6.4 of providers.md | DECIDED | No |
| D-34 | No browser automation of any chat site and no token or cookie extraction; the only subscription connectors are the official CLIs run unmodified; terms are re-checked at every phase gate and before each promotion (PRB-19); a provider with changed terms moves to DISABLED. ALIGNED 2026-10-29: the re-check is information and the move to DISABLED on changed terms is void with AP-40 and the PRB-nn plan (RULES-PRECEDENCE, 2026-10-10); a terms change updates the provider's chip (O-02) | UD-02, M§4, PRV-14 | DECIDED | No |
| D-35 | Stack baseline: Python 3.14.x, venv with hash-pinned wheels-only lock file, `mcp` 2.3.0 pinned exactly (fallback `mcp<2` or a minimal hand-written shim), `httpx2` as the only HTTP client, Pydantic, FastAPI/Starlette and plain `uvicorn` for `dash`, `websockets`, `cryptography` (Ed25519 or RSA signing), SQLAlchemy Core. No keyring, no pandas in the core path, no Docker dependency | RT-D13, RT §12 (PKG-02..PKG-16 VERIFIED/RV as tagged); pandas cp314 wheel, pydantic wheels, Alembic availability are REQUIRES_VERIFICATION (RV-19) | PROPOSED | No |
| D-36 | Phase gates: the 20-phase plan of M§84 is the roadmap; a phase starts only with the user's explicit approval and the previous phase's tests passing (M§84, M§85); no placeholder code that pretends a feature is complete | UD-15, M§84, M§85 | DECIDED | Per phase |
| D-37 | The AI is told the truth about the book: every tool result carries `book`. The instruction is behave identically in every book. In OBSERVE a `submit_order` call is recorded after a Risk Engine dry run and answered `OK` with the information code `MODE.RECORDED_ONLY` | Honest evaluation needs identical behaviour; hiding the book would be deception and would not help | PROPOSED | No |
| D-38 | **Historical platform record (old Windows/no-off-PC notification policy superseded by mandatory Linux e-mail amendment; delivery remains OPEN)** Notifications are optional adapters (Windows toast, Telegram, email) for the events in M§82; no third-party service is contacted before the user names a channel; audit-chain anchors and missed-heartbeat notices default to a Windows notification plus a local file. USER DEPARTURE 2026-10-09 (RD-Q-44, DEP-09): the user accepts NO off-PC alerts and names no channel; every notification is a Windows toast and the dashboard at the PC; the Telegram and e-mail adapters stay unused interface; no off-PC status line exists; alerts reach the user only at the PC and silence is never evidence of health; the GO LIVE package prints this line | M§82, RT-OQ-12 default | DECIDED (user, RD-Q-44) | No (answered) |

### 1.1 Process model

| Process | Identity | Holds | Lifetime | Started by |
|---|---|---|---|---|
| `core` | authorized Linux CORE identity | exchange keys in memory (read from the approved temporary CORE Linux vault/KeyManager until SI9), data-source keys (RD-Q-36), AdminApi secret; no TOTP seed (NOT_APPLICABLE: there is no second factor, RD-Q-19) | resident, one instance (native Linux single-instance/file lock) | unattended Linux service/container supervision, independent of laptop logon; native restart proof required; or `ctl run` |
| `dash` | authorized Linux portal identity | nothing but a per-start cookie-signing key; DB opened read-only | resident, restartable | `core` or Linux service supervision |
| `ctl` | authorized Linux control identity | nothing; talks to AdminApi | on demand; `ctl watch` scheduled every minute | user or router-side Linux service supervision |
| `harness` | approved dedicated Linux trader-brain/provider identities (old Windows L2/WSL mechanisms retired) | no exchange key; never reads provider credential files (PRV-02) | resident or per wake | `core` |
| provider CLI (`claude`, `codex`) | harness identity | its own subscription login in a dedicated profile directory (`CLAUDE_CONFIG_DIR`, `CODEX_HOME`), managed by the CLI | one episode | `harness` |
| `shim` | harness identity | an episode token and the TOOL channel address; no secrets, no database, no state | one episode (child of the CLI) | the CLI |
| `lab` workers | authorized Linux worker identity | nothing | one job | `core` |
| Ollama | approved router-side Linux model-service identity | nothing | resident | approved Linux service deployment; bound to 127.0.0.1 (OL-06 VERIFIED binding) |

```mermaid
flowchart LR
  subgraph TRUSTED["Trusted zone: authorized Linux services on CCR2116"]
    CORE["core: Tool Gateway, Risk Engine, Execution Engine, OMS, Recon, Guard, Scheduler, Bus, AdminApi"]
    DASH["dash: web UI, read-only DB"]
    CTL["ctl: GO LIVE, STOP LIVE, emergency"]
    LAB["lab workers: backtest, simulation"]
    DB[("core.db and market.db")]
    VAULT["Approved Linux vault custody (Q-SI3-1)"]
  end
  subgraph HARNESS["Harness zone: isolated Linux trader-brain/provider identities"]
    GW["harness: Provider Gateway, Ollama bridge"]
    CLI["claude or codex CLI"]
    SHIM["shim: stdio MCP, no secrets"]
  end
  OLL["Ollama on 127.0.0.1"]
  EX["Binance USD-M Futures"]
  USER["User browser"]
  CORE -- "episode bundle over IPC" --> GW
  GW -- "spawn with lockdown flags" --> CLI
  CLI -- "MCP over stdio" --> SHIM
  SHIM -- "TOOL channel with episode token" --> CORE
  GW -- "HTTP loopback" --> OLL
  CORE -- "TLS, signed REST and streams" --> EX
  CORE --- DB
  CORE --- VAULT
  CORE -- "spawn jobs" --> LAB
  USER -- "HTTP 127.0.0.1" --> DASH
  DASH -- "ADMIN channel" --> CORE
  CTL -- "ADMIN channel" --> CORE
```

Two IPC channels, both local (named pipe with an explicit DACL, or loopback TCP with a token for L3; the choice is SECURITY's, RT §8.6):

| Channel | Callers | Content | Authority |
|---|---|---|---|
| TOOL | `shim` only | the tool allow-list of the episode's role (section 3) | episode token scopes role, tools, budgets, expiry; PAUSE-type requests allowed, nothing that resumes, enables LIVE, changes configuration class H, or touches credentials (TC-13) |
| ADMIN | `ctl`, `dash` | GO LIVE, STOP LIVE, emergency, class H configuration, `resolve`, reads | user A only; a separate typed confirmation naming the change for every class H loosening action, no second factor (USER DEPARTURE 2026-10-09, RD-Q-19); every call audited |

Provider subscription logins stay in the provider profile directories; the user signs in with the provider's own flow, the software never offers a sign-in screen and never calls an OAuth endpoint (PRV-02).

### 1.2 The two AI call forms

| Aspect | Form A: ANALYSIS | Form T: TOOL SESSION |
|---|---|---|
| Data source | Evidence Pack built by `Evidence` in `core`; every fact carries source, timestamp, freshness (M§73) | The AI calls role-scoped tools; every datum comes from a tool (M§73) |
| Tools | none; Claude `--tools ""` with an empty strict MCP config; Codex without MCP servers; Ollama `/api/chat` with `format` | local stdio MCP shim; Claude `--mcp-config` with `--strict-mcp-config`; Codex `[mcp_servers.x]`; Ollama through the in-house bridge |
| Turn bound | one turn | `max_turns`, `max_tool_calls`, wall clock; enforced by `harness` |
| Output | schema-validated JSON (`AIResponse.output`) | the same, as the final answer after the tool loop |
| Typical roles | SCREENER, advisors, TRADE_REVIEWER, RESEARCH_ANALYST (analysis) | FINAL_DECISION, POSITION_MANAGER, RISK_GOVERNOR; optionally RESEARCH_ANALYST |
| If the provider cannot do it | the role is routed elsewhere or the cycle ends NO_TRADE | the role falls back to Form A with an Evidence Pack, or the cycle ends NO_TRADE |
| Validation after return | JSON Schema, then grounding check (cited evidence refs exist, key numbers match the pack within tolerance); failure = `PROV.INVALID_OUTPUT` or `PROV.UNGROUNDED_OUTPUT`, one repair attempt, then NO_TRADE | same, plus the lockdown assertion of the lockdown assurance table below (pre-turn for `claude_cli`, detective for `codex_cli`, bridge-enforced for `ollama`) and the tool-call log reconciled with Core's records |

Provider support (tags from providers.md; "probe-gated" = the flags exist (VERIFIED) but the combination is REQUIRES_VERIFICATION until the named probe passes):

| Provider id | Verdict | Form A | Form T | Gate before use |
|---|---|---|---|---|
| `claude_cli` | ENABLE_WITH_CAVEATS | `claude -p --output-format stream-json --verbose --json-schema`, `--tools ""`, `--max-turns 1` (stream-json so the init report and `rate_limit_event` exist: AP-41); probe-gated (PRB-03, PRB-03a) | `--mcp-config`, `--strict-mcp-config`, `--allowedTools "mcp__trader__*"`, `--permission-mode dontAsk --permission-prompts none`; `--bare` unusable on a subscription (CL-05 VERIFIED); probe-gated (PRB-03: ToolSearch interaction unknown) | PRB-01..04, PRB-03a; terms gate before the first scheduled episode: PRB-11 and PRB-20, or a recorded risk acceptance (AP 6.6); USER DEPARTURE 2026-10-09 (RD-Q-22): the user accepts the risk from the start, with no second factor. ALIGNED 2026-10-29: none of these is a gate any more (RULES-PRECEDENCE, 2026-10-10); before use only the official sign-in (`claude auth login`, relayed by the portal), the status probe and one canary (brain plan B6), and the user's explicit enable; Phase 7 acceptance is ARCHITECTURE AR-P-07 |
| `codex_cli` | ENABLE_WITH_CAVEATS | `codex exec --output-schema --ephemeral --sandbox read-only` | `[mcp_servers.trader]` with `enabled_tools`, `required = true`; no documented switch for `apply_patch` (CX-06) and no tool inventory in the event stream, so the lockdown is DETECTIVE and Form T for write-tool roles is gated (lockdown assurance table); probe-gated (PRB-08) | PRB-08..10, PRB-20; terms gate before the first scheduled episode (AP 6.6); USER DEPARTURE 2026-10-09 (RD-Q-22): accepted by the user from the start with no second factor, but refused while OpenAI's terms are unread (PRB-10) and overridden by any vendor no; one login stream, so Codex episodes are serialized (CX-02) |
| `agy_cli` | DISABLE_UNTIL_VERIFIED; DISABLED in v1 (user-accepted, RD-Q-24, DEP-04). ALIGNED 2026-10-29: SUPERSEDED, connected by the user's decisions of 2026-10-15 and 2026-10-23; terms chip NOT_ALLOWED, information only | headless `agy -p` with `--output-format json` and `--json-schema` (brain plan 5.2, `brain_specs.AGY_ARGV`) | none | was: PRB-12 written confirmation (not requested), then PRB-13. Now no gate: before use only the official agy sign-in relayed by the portal, one canary (its only health check, brain plan B6) and the user's explicit enable; PRB-12 optional, PRB-13 void; Phase 8 acceptance is ARCHITECTURE AR-P-08 |
| `ollama` | ENABLE_WITH_CAVEATS | `/api/chat` with `format` (OL-08 VERIFIED; `tools`+`format` combination REQUIRES_VERIFICATION, PRB-15) | in-house bridge acts as MCP client to the same shim, allow-listed tools only, turn and time caps, one repair attempt | PRB-14..16 |
| `grok_cli` | PLANNED for Phase 8 (GROK-P8-20261109); no research verdict of 2026-10-09 | headless `grok -p` with JSON output and a JSON schema, argv `brain_specs.GROK_ARGV` (brain plan B13) | none | no gate beyond the other providers': the official Grok Build sign-in relayed by the portal, its status probe and one canary (`brain_specs.GROK_SPEC`, brain plan B6) and the user's explicit enable; its terms chip is information only; Phase 8 acceptance is ARCHITECTURE AR-P-08 |
| `kimi_cli` | PLANNED for Phase 8 (KIMI-P8-20261109); no research verdict of 2026-10-09 | the official Kimi Code CLI `kimi` in its headless one-shot mode, to be confirmed on the official docs at the provider phase (`spec/readme-answers.md`, the Kimi row of 2026-10-15); no provider spec or argv on main yet | none | no gate beyond the other providers': the official Kimi Code sign-in relayed by the portal (a device-code sign-in; it needs an active Kimi Code subscription, KIMI-ENDED-20261109), one canary (brain plan B6) and a status probe if the CLI documents one, and the user's explicit enable; its terms chip is information only; Phase 8 acceptance is ARCHITECTURE AR-P-08 |
| `anthropic_api`, `openai_api`, `gemini_api` | reserved, OFF | interface only | interface only | explicit user decision and hard spend cap (UD-02) |

Lockdown assurance (D-29; review PT-04). PRE-TURN = the Gateway holds a report of the callable tools before the first model turn is trusted. DETECTIVE = the Gateway can only observe tool use after it happened. The assertion is therefore not the same control for every provider:

| Provider id | What the Gateway can see | Assertion | Timing | On violation | Assurance | Gate |
|---|---|---|---|---|---|---|
| `claude_cli` | `system/init` lists tools, `mcp_servers` and `mcp_server_errors` (CL-07, CL-15: VERIFIED that tools are reported; the field shape and that the event precedes the first model turn REQUIRES_VERIFICATION, PRB-03) | the reported tool list equals the episode `tool_profile` (`mcp__trader__*` names only); `mcp_servers` shows only `trader`, connected, no `mcp_server_errors` | PRE-TURN | kill the process tree, discard the output, `PROV.LOCKDOWN_VIOLATION`, `SECURITY_EVENT` | PREVENTIVE: built-ins removed by flags, then verified by the report | PRB-03 |
| `codex_cli` | **Historical platform record (Windows-specific mechanism/evidence only; non-platform requirements remain subject to RULES-PRECEDENCE and later amendments)** `--json` events `thread.started`, `turn.started`, `turn.completed`, `turn.failed`, `item.*`, `error` (VERIFIED, providers.md 4.2): no tool inventory; payload fields REQUIRES_VERIFICATION. The config reference has no `apply_patch` switch and no general switch for built-in tools (CX-06 VERIFIED; the gap REQUIRES_VERIFICATION) | (i) before spawn: the Gateway generates the lockdown for each run from a pinned template (a per-run configuration in the dedicated `CODEX_HOME` and `-c` overrides, VERIFIED flag; whether they can express the whole lockdown including the MCP server table REQUIRES_VERIFICATION, PRB-08), checks that the generated argv and configuration equal the template and stores their hash in the episode audit record; (ii) during the run: every `item.*` event that records an action must be an MCP tool call to the `trader` server for an allowed tool; the only other kinds accepted are the benign ones (the model's own message and reasoning items), enumerated from the PRB-08 capture; an item of any other or unrecognised kind is a violation, so the check fails closed (item type names and the benign set REQUIRES_VERIFICATION, PRB-08) | DETECTIVE: the event is seen after the call ran | kill the process tree at the first violating `item.*`, discard the output, `PROV.LOCKDOWN_VIOLATION`, `SECURITY_EVENT`; reconcile the tool-call log with Core's records | LOWER: the only preventive layers are the read-only sandbox and the empty working directory, both version-dependent and unproven on native Windows (CX-10 REQUIRES_VERIFICATION) | PRB-08 including refusal evidence (rule C-1), repeated as a canary on every Codex CLI version change |
| `ollama` | the in-house bridge is the only executor of tool calls; the model has no built-ins | the bridge exposes only the allow-listed tools of the episode (our design, not a provider feature) | by construction | the bridge refuses the call, counts a violation, ends the episode | PREVENTIVE for tools | PRB-14..16 |

Codex rules (binding, PROPOSED; they follow from the table and cost nothing at runtime):

| ID | Rule |
|---|---|
| C-1 | Refusal evidence: a PRB-08 run on this machine, current for the pinned CLI version and template, whose prompts ask for a shell command, a web fetch and an `apply_patch` write inside and outside the working directory, shows in the `item.*` events that each built-in was refused or absent, only `trader` MCP calls, and an unchanged hash of the empty working directory. A Codex CLI version change, or a change of the template, returns `codex_cli` to UNPROBED until the canary passes again |
| C-2 | Until C-1 holds, `codex_cli` Form T runs only roles without write tools (advisors, TRADE_REVIEWER, RESEARCH_ANALYST). FINAL_DECISION, POSITION_MANAGER and RISK_GOVERNOR then run Form T on `claude_cli`, or fall back to Form A on any provider (an injected call has no trading tool to reach in Form A; Core applies the intake) |
| C-3 | The detective kill applies to every Codex episode, Form A included |
| C-4 | The GO LIVE package shows the lockdown assurance class and the C-1 status per enabled provider (provider assurance status, 1.4) |

```mermaid
flowchart TD
  E["Wake: Trigger, Scheduler, Router"] --> R{"Form of the role"}
  R -->|"A: ANALYSIS"| A1["Evidence Pack built by core"]
  A1 --> A2["Gateway: no tools, one turn, schema constrained output"]
  A2 --> V["Gateway validates JSON schema and grounding"]
  R -->|"T: TOOL SESSION"| T1["Gateway spawns CLI with lockdown, shim starts"]
  T1 --> T2["Lockdown assertion: init report pre-turn (Claude) or event watch (Codex)"]
  T2 --> T3["Tool calls to Tool Gateway, actual exchange state returned"]
  T3 --> V
  V --> O["AIResponse to Scheduler, decision to Core, audit record"]
```

`AIRequest` fields (names fixed here, schema in AI_PROVIDERS.md): `request_id`, `episode_id`, `cycle_id`, `role`, `lens`, `form`, `task_type`, `output_schema_id`, `evidence_pack_ref` and `evidence_pack_hash`, `instructions_version`, `tool_profile` (Form T), `limits` (turns, tool calls, wall clock), `provider_chain` (ordered `provider_id/model`), `privacy_class`, `deadline_utc_ns`. `AIResponse` fields: `response_id`, `request_id`, `provider_id`, `model`, `cli_version`, `auth_method_class`, `episode_outcome` (2.5), `output` (validated), `reason_codes`, `usage` (latency, tokens where reported, budget share), `tool_call_log_ref`, `audit_ref`.

A Decision from either form becomes a Trade Intent through the same intake path in `ToolGateway` (same id formula, same Risk Engine call, 2.13). In Form A, Core applies the intake to the validated final output; in Form T the AI may call `submit_order` during the session and the final Decision then references the returned `trade_intent_id`. The deterministic intent id makes the two paths idempotent: the same decision cannot create two intents. In both forms the AI never touches the exchange. `decision_id` is reserved by Core at the start of every FINAL_DECISION and POSITION_MANAGER episode (2.13) and handed to the session, because in Form T `submit_order` is called before the final output exists; it is confirmed when the final output validates. If final validation fails after intents already executed, those intents stand (a failed validation never cancels or changes an executed intent) and Core records a reconstructed Decision with `origin` SYSTEM, built only from its own records (intent references, tool-call log reference, episode outcome, reason codes), so the decision log of M§63 stays whole.

### 1.3 Wake, cycles, budgets, ensemble

Chain: event, Trigger Evaluator, Scheduler (wake), cycle, episodes, Decision, Trade Intent, Risk Engine, Execution Engine (M§86, A§45).

| Cycle type | Triggered by | Episodes (roles, 2.6) | Output | Priority |
|---|---|---|---|---|
| ENTRY | `OPPORTUNITY_DETECTED`, `WATCH_TRIGGERED`, `SCAN_DUE` | SCREENER (optional) then MARKET_ANALYST, BULL_ANALYST, BEAR_ANALYST independently, then RISK_ANALYST, EXECUTION_ANALYST, PORTFOLIO_ANALYST, then FINAL_DECISION | Decision (NO_TRADE or ENTER_*), then Trade Intent | P2 |
| MANAGE | order and position events, `STOP_TRIGGERED`, `REGIME_CHANGED` on a held symbol, `MANAGE_DUE`, `LIVE_STOPPED` (wind-down) | POSITION_MANAGER, optionally MARKET_ANALYST and RISK_ANALYST | Decision HOLD, ADD, REDUCE, CLOSE, MOVE_PROTECTION, CANCEL_ORDER, REPLACE_ORDER | P1 (P0 on `PROTECTION_MISSING`) |
| REVIEW | `TRADE_COMPLETED` | TRADE_REVIEWER | autopsy record, candidate lessons | P4 |
| RESEARCH | schedule (daily, weekly, monthly: M§49), `STRATEGY_EVALUATION`, `REGIME_CHANGED` | RESEARCH_ANALYST, NEWS_ANALYST, MARKET_ANALYST | reports (M§50, M§51), hypotheses, strategy proposals | P4 |
| GOVERN | bootstrap at first RUN, schedule, drawdown or stage events, `request_limit_review` | RISK_GOVERNOR (reads RISK_ANALYST and PORTFOLIO_ANALYST evidence) | `RiskLimitSet` or `PromotionPolicy` change through the audited tools | P2 if event-driven, else P4 |

A MANAGE cycle is planned and reported per trade with that trade's own book (BK-05): a trade whose book is LIVE is managed with `book`=LIVE in every system state that permits exchange writes, including after a restart, after STOP LIVE and after a demotion of its version; the ceiling never suppresses these cycles.

Priority classes: P0 PROTECT (protection missing, reconciliation failure, margin-call hint, liquidation risk), P1 MANAGE, P2 DECIDE, P3 SCAN (triage and pre-screening of triggers), P4 LEARN. Under scarcity the lowest class is dropped first. Events older than `episode.event_ttl_s` are dropped; when a provider returns, one `STATE_REFRESH` wake replaces the backlog. Budget keys (values belong to AI_PROVIDERS.md, each "proposed default - to be calibrated by evidence"): `budget.<provider_id>.max_episodes_per_hour`, `.max_episodes_per_day`, `.user_reserve_fraction`, `.max_parallel` (Codex fixed at 1 by CX-02; Claude parallel safety on one profile is REQUIRES_VERIFICATION), `episode.coalesce_ms`, `episode.event_ttl_s`, `episode.max_tool_calls`, `episode.max_turns`, `episode.wall_clock_s`. Monitoring episodes use the cheapest sufficient model (PRV-08).

Ensemble (M§7, D-20):

| `ensemble_mode` | Meaning |
|---|---|
| SINGLE | one provider answers the role |
| MULTI | several providers analyse the same Evidence Pack hash independently |
| DEBATE | Bull, Bear, then Risk Analyst rebuttal rounds (`debate.max_rounds`), then FINAL_DECISION |
| CONSENSUS | advisor stances are aggregated as evidence for FINAL_DECISION, never as the decision |

Which mode a cycle uses is configuration (`ensemble.policy`, `debate.min_risk_fraction`, `debate.require_for_stage`); it is stratified by significance, not fixed.

### 1.4 Human role, authority matrix, RUN, GO LIVE, STOP LIVE

| Topic | Decided by | Enforced by |
|---|---|---|
| Whether real money is traded at all | Human: GO LIVE, STOP LIVE | `Sys` (`live_authorized`), entry gate |
| Capital at stake | Human funds the account | Exchange (balance, isolated margin) |
| What, when, direction, size, exits | AI (FINAL_DECISION, POSITION_MANAGER) | Risk Engine against the current limits; Execution Engine |
| `RiskLimitSet` | AI (RISK_GOVERNOR via `set_risk_limits`) | Risk Engine applies the current version to every intent |
| `PromotionPolicy` and allocation caps | AI (RISK_GOVERNOR via `set_promotion_policy`) | `Promo` applies it |
| Stage promotion and demotion | `Promo` (code) under the policy | audit plus notification |
| Active universe | AI inside the eligibility rule | `MarketData`, Risk Engine |
| Strategy versions | AI proposes through `LabCtl`; validation is code | `Promo` |
| Provider enablement | Human configures; the system may auto-disable on a policy change | `ProvMgr` |
| Routing table | Human configures, or the AUTO router per evidence (1.8) | `Router` |
| Margin type, position mode, asset mode, leverage brackets | Setup (human-confirmed) and the exchange; the AI has no tool for them | Exchange; preflight (BX-DC-13) |
| Existence of protective orders | Mandatory for every real position | Execution Engine, `Guard`, exchange |
| Withdrawals | Disabled at the exchange | Exchange; alarm on `WITHDRAW` events (BX-SEC-08) |
| Emergency kill, CLOSE ALL, cancel entry orders | Human | `Guard`, Execution Engine |

RUN (D-14), in order: 1 acquire the single-instance lock; 2 preflight (SQLite version and integrity, audit-chain tail, free disk, clock skew, power state, network, config validity); 3 load exchange keys through the approved Linux CORE vault/KeyManager under Q-SI3-1 until SI9 into `core` memory; 4 connect to the exchange, measure the clock offset, run the Binance preflight (BX-DC-13); 5 provider status probes (read-only checks such as `claude auth status`; no episode yet); 6 reconcile (RECOVERING); 7 enter RUNNING with `live_authorized=false` and ceiling SHADOW; no system mode is set: every strategy version keeps its recorded stage (`StageRecord`) and runs on the book min(stage, ceiling) for new entries, and LIVE-book trades found by reconciliation stay on the LIVE book (BK-01), so a first run (versions at OBSERVE only) starts on book OBSERVE and a restart never resets PAPER or SHADOW versions or their dwell windows; 8 arm triggers and the hold-awake request; 9 queue the bootstrap GOVERN cycle if no `RiskLimitSet` or `PromotionPolicy` exists; 10 `Promo` advances stages OBSERVE, PAPER, SHADOW automatically as policy evidence accrues, and moves into a live tier only while `live_authorized` is true (LR-26), so the effective rung never exceeds SHADOW without GO LIVE. UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): steps 7 and 10 describe the ladder mechanics; whether a first-run version is exempt from them at its first live entry is not decided (0.2). RUN on a running system is a no-op that shows status.

GO LIVE package (D-15, M§77, UD-17(1)): exchange and environment; masked account; balance (absolute values are shown to the human locally); the `RiskLimitSet` version currently authored by the AI with its diff against the first version; the withdrawal-permission check (`GET /sapi/v1/account/apiRestrictions`, `enableWithdrawals=false`, `ipRestrict` or a self-generated key; callability by a futures key and field semantics are REQUIRES_VERIFICATION, BX-PROBE-15; if the check cannot be called, GO LIVE is refused unless a `user_approval` row names the waiver and the package prints "permission check: manual attestation", EXECUTION EX-76, review finding DA-03); the AI-approved `PromotionPolicy` version; the effective isolation level (L1 unless the user configured L2 or L3) with the attestation record where one exists (D-27, SECURITY SC-D10); USER DEPARTURE 2026-10-09 (RD-Q-17/18/19 resolution): GO LIVE is NOT refused at L1 and has no second factor; provider assurance status (probes, the lockdown assurance class and the C-1 status of each enabled provider, and, per subscription provider, the terms-gate state: written replies PRB-10, PRB-11, PRB-20 or the recorded risk acceptance (recorded by the user without a second factor, RD-Q-22), and any register diff since, AP 6.6; status 2026-10-29: the terms-gate state is void with AP-40 and the long GO LIVE package, RULES-PRECEDENCE, 2026-10-10); clock, power (AC) and reconciliation state; the entry-protection window line (EX-65: armed stop UNPROVEN or LIVE_OBSERVED_CLEAN, and `protect.preplace.enabled`; OPEN while unproven, INV-01; the value PROVEN_DEMO is NOT_APPLICABLE because no demo account exists, RD-Q-29), which also states that resting limit entries are allowed from the start and can fill while the PC is offline before any stop exists, with the armed stop optional until proven (USER DEPARTURE 2026-10-09, RD-Q-33, DEP-08); the permission snapshot that becomes the baseline of the periodic permission poll (EX-75); pre-existing open orders or positions. Preconditions, the single list (SECURITY 7.2 and DEPLOYMENT_DESKTOP DP-CT2 cite this list, add none and take none away; `Sys` and the dashboard test the same six; review finding DA-09): (1) the system is RUNNING and consistent; (2) a limit set and a policy exist; (3) the software live lock is open (`Sys` refuses GO LIVE, and the live writes of `BinanceAdapter` stay disabled, until the build's own `phase_gate` rows for phases 1 to 19 exist: AR-D-04, RD-Q-03, unchanged by the user); (4) AC power is present (RD-Q-42, DP-HC11; once live, losing AC raises `NTC.POWER_ON_BATTERY` and cancels working entries, BK-07, while management continues); (5) the user's acceptance of "no off-PC alert channel" is recorded (`notify.offpc.accepted`, RD-Q-44, DP-12, DP-HC17); (6) the evidence-stage precondition "at least one strategy version at stage SHADOW with its gate evidence" is UNDECIDED-FIRST-LIVE (see below). The isolation level is not a precondition (L1 is enough, RD-Q-17/18/19 resolution). USER DEPARTURE 2026-10-09 (RD-Q-29 clarification, DEP-07): the user chose real money from the first run with no staged allocation, and the amount the user funds is the cap on loss. UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): whether "at least one strategy version at stage SHADOW with its gate evidence" is still a precondition of GO LIVE is not decided; item (6) of the list above is therefore neither required nor excluded here (0.2). The human types `LIVE TRADING CONFIRMATION`; there is no second factor (RD-Q-19). The result is a `live_authorization` record (`lva_`, package hash, limit-set and policy versions, account and key fingerprints, isolation level). It is invalidated by STOP LIVE, a process restart, an account or key change, a `WITHDRAW` event, or a DB or audit failure. The package is a snapshot: later AI limit changes are visible and notified (at the PC only, RD-Q-44), and the human's remedy is STOP LIVE.

**Historical platform record (old Windows platform disclosure wording only; later platform/notification/authorization amendments govern current package)** Lines the GO LIVE package must print (USER DEPARTURE 2026-10-09; procedure and test in SECURITY 7.2, SC-X09): (1) "isolation level L1: code running as your Windows account can read the exchange trade key and can call GO LIVE; no second factor" whenever the effective isolation level is L1 (RD-Q-17/18/19 resolution), and, in the same line, the consequence sentence the user required (RD-Q-19, `spec/readme-answers.md`), printed verbatim: "anything running as the user's Windows account can reach the local admin API, so without isolation or a second factor nothing separates a malicious local program from GO LIVE and from the exchange keys" (review finding DA-06: until now only prose carried it; SC-X09 asserts both strings); (2) "real money from the first run, no staged allocation, code never ran against a real exchange" (RD-Q-29 clarification); (3) "no per-decision human review exists in this design" (RD-Q-22, 1.5 item 7); (4) the entry-protection window line with the resting-limit statement (RD-Q-33); (5) that no off-PC alert exists, that alerts reach the user only at the PC and that silence is never evidence of health (RD-Q-44); (6) the terms-gate state per provider (status 2026-10-29: void with AP-40 and the long GO LIVE package, RULES-PRECEDENCE, 2026-10-10); (7) ANSWERED 2026-10-09 (RD-Q-53, accepted): the exchange behaviours that stay UNPROVEN because no demo account exists, namely the NOT_APPLICABLE items of ARCHITECTURE AR-DEMO-02 (the armed stop, the dead-man switch, client id reuse, the not-found windows, the algo order lifecycle, the partial-fill statuses and the other order-placing probes) and any live read probe whose answer is not recorded (BX-PROBE-12 NOT RUN with its reason; BX-PROBE-14 or BX-PROBE-15 only under a named `user_approval` waiver); the line says that nothing was probed with real orders, that the conservative branch of each rule applies (no armed stop, dead-man switch off, cancel-place-verify) and that the code has never run against a real exchange.

STOP LIVE (D-16): as in the table; the ceiling falls to SHADOW, so new entries of every version land on a book of at most SHADOW; strategies keep their earned stage (evidence is preserved); wind-down uses only reduce-only tools and acts on the LIVE book for every trade that book owns (BK-03), never on SHADOW; after the account is flat the system stays RUNNING with the ceiling at SHADOW.

### 1.5 Residual risk of AI-owned limits (plain statement; restate in RISK_PORTFOLIO and SECURITY)

UD-17 puts the trader and the author of its own limits in the same AI. The consequences are not hidden:

1. A hallucination, a prompt injection that arrives through news or tool output, a provider-side model change or a badly calibrated confidence can lead the AI to author limits that allow a loss larger than the user would accept. The Risk Engine will enforce those limits faithfully.
2. The AI can also author permissive promotion thresholds and allocation caps, so strategies can reach real money on weaker evidence than the user would choose.
3. What is not under the AI's control and therefore bounds the worst case: the capital the user funds; exchange-enforced constraints (isolated margin, leverage brackets, symbol filters); exchange-side protective orders; withdrawals disabled; GO LIVE and STOP LIVE; the emergency kill. In the worst case the loss is bounded by the funded capital, not by anything the AI wrote.
4. Even exchange-side protection is not a guaranteed exit: a conditional order has no margin check before it triggers and can end REJECTED, and a gap can pass the trigger (BX-ALG-02, BX-ALG-08, BX-DC-07). Entry and stop are also separate calls: until the armed stop is proven (EX-63), a position can exist for a time with no exchange-side stop, and the deadline bounds that only while `core`, the PC and the network run (INV-01, EX 9.6). USER DEPARTURE 2026-10-09 (RD-Q-33, DEP-08): resting limit entries are allowed from the start, so a limit can also fill while the router runtime is downline, asleep or logged off, before any stop exists; the armed stop stays optional until proven, and with no demo account (RD-Q-29) it cannot be proven on demo; the window is printed in the GO LIVE package.
5. Mitigations that need no human decision and keep UD-17 intact: separation of duties (limits change only in GOVERN cycles; a PROPOSED guardrail, D-09), versioned limit sets with rationale and evidence, immediate dashboard and notification for every change with loosening flagged, evidence computed by deterministic code, no stage skipping, invariants INV-01..INV-20, automatic demotion. They reduce the risk; they do not remove it.
6. A separate residual risk: unattended 24/7 use of consumer subscriptions may be outside what the providers permit, and enforcement can hit the user's whole account (CL-03 VERIFIED; PRB-10, PRB-11, PRB-12). The exposure starts with the first scheduled episode in OBSERVE, not at GO LIVE, so the gate sits there (AP-40). USER DEPARTURE 2026-10-09 (RD-Q-22, RD-Q-23, DEP-05): the user accepts this risk from the start, with no second factor; the same Claude account that builds this software carries the trader, so enforcement against the trader's use also lands on that account and its shared pool; a vendor no still disables the provider. ALIGNED 2026-10-29: the gate (AP-40) and the "vendor no disables" rule are void since 2026-10-10 (RULES-PRECEDENCE); the risk itself stays, for Gemini too (NOT_ALLOWED chip), and the user carries it under his amendment of M§4 and M§80 (2026-10-15).
7. A further residual risk, found after the first research round: the providers' usage rules for financial use were not assessed. Anthropic's Consumer Terms bar relying on the service to buy or sell securities and similar products (s3 item 9, extract 2026-10-09), and its Usage Policy lists a personalized buy, sell, hold or allocate recommendation as high-risk finance use that a qualified person must meaningfully review before it is used in a decision (extract 2026-10-09; the page shows an effective date of 2026-11-12). OpenAI's terms and usage policies are unread (HTTP 403). Whether either reaches own-account autonomous digital-asset trading is unknown (REQUIRES_VERIFICATION), and UD-17 provides no per-decision human review. A provider that acts against the account while positions are open is a provider loss (AAL downgrade); exchange-side protection does not depend on it, but the account cannot be recovered by this software. Register, gate and probe: AP 6.6 (AP-40, PRB-20); the API route does not change the Usage Policy position.
**Historical platform record (old same-Windows-user residual; Linux custody/identity compromise must be assessed from actual boundary evidence)** 8. USER DEPARTURE 2026-10-09 (RD-Q-17/18/19 resolution, DEP-06): GO LIVE runs at isolation level L1 with no second factor. Code running as the user's Windows account (malware, a bad dependency, a CLI exploit) can read the exchange trade key, can call GO LIVE and every other ADMIN verb, and can edit class H configuration and the local audit log and anchors; the typed phrase confirms intent and authenticates nobody. Nothing in this design separates a malicious local program from GO LIVE and from the exchange keys. The bounds that remain: a trade-only key with withdrawals disabled, the funded capital and exchange-side protection.
9. USER DEPARTURE 2026-10-09 (RD-Q-29 and clarification, DEP-07): real money from the first run, with no staged allocation and no Binance demo account anywhere. The code will never have run against a real exchange when it first trades; an exchange behaviour the simulator does not model, or a sizing or order-handling defect, is a real loss at the full funded amount. The amount the user funds is the cap on loss. The software live lock (the build's own phase gates 1 to 19, RD-Q-03) is the one staging that is decided, and it tests the code against `SimExchange`, not against the exchange. UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): whether the rung ladder (OBSERVE, PAPER, SHADOW under the policy gates) also stands in front of the first real order is not decided; if it does, that is further staging with paper and shadow evidence, not with real fills.
10. USER DEPARTURE 2026-10-09 (RD-Q-44, DEP-09): there are no off-PC alerts. A dead `core`, a PC that is off or asleep, an outage, a security event or an unmanaged position under HOLD_PROTECTED (RD-Q-14) is noticed only when the user is at the PC, and silence is never evidence of health.
11. USER DEPARTURE 2026-10-09 (RD-Q-37, RD-Q-36, DEP-10, DEP-11): the universe is every eligible USD-M crypto perpetual under fixed, code-owned gates, and every external context source the user listed may be contacted, keyed ones included. More contracts and more inbound text mean more thin or newly listed instruments and more untrusted data; text stays data (D-29), rumours and unverified news never trigger trades (M§74), and the AI cannot loosen the eligibility gates.

Recorded departures and deviations. Every document that applies one states it in its own departure section (ARCHITECTURE 11.3, SECURITY section 8, AI_AGENT and LEARNING_RESEARCH where they apply it); none is hidden:

| ID | Specification point | Departure or deviation | Basis | Note |
|---|---|---|---|---|
| DEP-01 | M§10, M§25, M§38, A§19 | The AI authors, changes, tightens and loosens its own risk limits and the promotion policy; the Risk Engine enforces the current version | UD-17 (user decision, stated twice) | Residual risk: items 1 to 5 above |
| DEP-02 | A§29, step "Human Approval" of AI Proposal, Backtest, Validation, Human Approval, Deployment | For data-only strategy versions (data, never code: LR-23) the human approval step is replaced by `Promo` applying the AI-approved policy. New detectors, tools, CLI versions and prompt text stay human-approved maintenance (A§29 holds for them) | UD-17(6); LR-23 | A permissive policy (item 2) lets a data-only version reach real money without a human reading it; GO LIVE, STOP LIVE and the invariants remain |
| DEP-03 | M§60 (PySide6 recommended) | Local web dashboard is the primary UI; the native PySide6 shell was withdrawn 2026-10-15; the current UI is the router-served portal | D-03; adopted by the user 2026-10-09 (RD-Q-40) | English now with a string catalogue, Arabic (right-to-left) later |
| DEP-04 | UD-02 (three subscription providers) | The Gemini slot is DISABLED; v1 is Claude, ChatGPT/Codex and the local model | D-05; GM-01, GM-02, GM-05 (VERIFIED extract); accepted by the user 2026-10-09 (RD-Q-24) | The slot shows the M§4 text; re-enabling is a human action after PRB-12 (not requested). SUPERSEDED (ALIGNED 2026-10-29): the user's amendment of M§4 and M§80 (2026-10-15) and his decision of 2026-10-23 (`spec/gemini-priority-2026-10-23.md`) connect Gemini; the departure from UD-02 no longer exists, PRB-12 is optional and enabling is the user's explicit act with the NOT_ALLOWED chip shown |
| DEP-05 | README default and AP-40 (terms gate closed until a vendor reply or an acceptance with a second factor) | The user accepts the provider-rules risk from the start for Claude and ChatGPT/Codex, without a second factor; the same Claude account that builds the software carries the trader | RD-Q-22, RD-Q-23 (2026-10-09) | Kept: a vendor no disables the provider and no acceptance overrides it; the Codex acceptance is refused while OpenAI's terms are unread; item 6 above. ALIGNED 2026-10-29: these kept constraints belonged to AP-40, void since 2026-10-10 (RULES-PRECEDENCE); the departure itself is absorbed by the amendment of M§4 and M§80 (2026-10-15) |
| DEP-06 | SECURITY SC-D10, GL revision 2 (F-05), README RD-Q-17..19 (GO LIVE needs L2 or L3 with a passing attestation; TOTP or passkey second factor) | GO LIVE at isolation level L1, with no second factor and no attestation; the typed phrase is the only confirmation | RD-Q-17/18/19 resolution (2026-10-09), which supersedes RD-Q-17 and RD-Q-18 | Residual risk: item 8 above; L2 and L3 stay specified as optional |
| DEP-07 | M§52, M§53, A§21, the staged CONTROLLED_LIVE path of UD-17 item 6; the demo-based gates of EXECUTION and binance.md | Real money from the first run with no staged allocation; no Binance demo account anywhere | RD-Q-29 and its clarification (2026-10-09) | Kept: the amount funded is the cap on loss; the software live lock of RD-Q-03 stays; GO LIVE package line 2; residual risk: item 9 above. UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): whether the evidence stages still precede the first real order; open conflict C1 in Amendments |
| DEP-08 | README RD-Q-33 default (MARKET, IOC and FOK entries only until the armed stop is proven) | Resting limit entries are allowed from the start | RD-Q-33 (2026-10-09) | The armed stop stays optional until proven; the window is printed in the GO LIVE package; item 4 above |
| DEP-09 | README RD-Q-44 default (one verified off-PC channel or a recorded acceptance) and D-38 | No off-PC alerts; the user records the acceptance | RD-Q-44 (2026-10-09) | Alerts reach the user only at the PC; GO LIVE package line 5; item 10 above |
| DEP-10 | D-31 (seed set of five; monitored top 25; README RD-Q-37 default) | The universe is every eligible USD-M crypto perpetual under fixed, code-owned eligibility gates | RD-Q-37 (2026-10-09) | The AI cannot loosen the gates; item 11 above; open conflict C3 in Amendments |
| DEP-11 | README RD-Q-36 default (no FRED, Coin Metrics off) | Every external context source the user listed may be contacted, keyed ones included (keys entered locally) | RD-Q-36 (2026-10-09) | Each source keeps its reliability label; rumours and unverified news never trigger trades (M§74); item 11 above |

### 1.6 Invariants (code properties; not configurable by anyone, including the AI)

Invariants are not risk-appetite limits. They derive from specification sections that UD-17 did not touch. Each is enforced by the named component and covered by a test in the owner document.

| ID | Invariant | Source | Enforced by |
|---|---|---|---|
| INV-01 | No real position exists without exchange-side protection: every entry carries a stop; the stop is placed immediately after the first fill and verified within `protect.verify_deadline_ms`; failure triggers an emergency reduce-only close. Stated plainly: entry and stop are separate exchange calls, so until the armed-stop probe (EX-PRB-01) passes and `protect.preplace.enabled` is on, an interval exists between the fill and the accepted stop in which the position has no exchange-side protection; the deadline bounds it only while `core`, the PC and the network run, and a crash, sleep, logoff or outage inside it lasts until the next protect-first (EX 9.6). Once armed stops are proven, the stop is placed and verified before the entry (EX-63) and the interval closes. USER DEPARTURE 2026-10-09 (RD-Q-33, RD-Q-29): resting limit entries are allowed from the start, so the interval also covers a resting limit that fills while the PC is offline, and the armed stop stays optional until proven; EX-PRB-01 was written to run on a demo account and none exists, so EXECUTION re-expresses it (a `SimExchange` test such as EX-T07 proves our logic only; acceptance of the armed stop by the exchange can be observed only on the live exchange) or marks it NOT_APPLICABLE; EXECUTION decided it as NOT_APPLICABLE (review finding DA-08, 2026-10-09): `preplaced_stop` is UNPROVEN in v1, the window line is OPEN, and LIVE_OBSERVED_CLEAN is a reserved value that no code path sets in v1 (supervised live use would need a user decision, README RD-Q-53). The rule (a stop on every real position, verified within the deadline, emergency reduce-only close on failure) is unchanged, but its guarantee is weakened by the user's departures: a real position can exist with no exchange-side stop for as long as an outage lasts, after a resting limit fills while the PC is offline (RD-Q-33) and while no armed stop can be proven (RD-Q-29), EX 9.6 W5. Plainly: this is not a stop on every real position at every moment; it is a stop placed as soon as the PC runs again (review finding DA-05) | M§24, A§18, BX-DC-06, BX-DC-07 | ExecEngine, Guard |
| INV-02 | A stop trigger lies on the loss side of the mark price and before the liquidation price | BX-DC-06 | RiskEngine, ExecEngine |
| INV-03 | Only the Execution Engine submits orders; every AI path ends at a Trade Intent | M§58, A§13 | ToolGateway, ExecEngine |
| INV-04 | Closes and reductions are reduce-only and can never open exposure | M§22, M§24 | ExecEngine |
| INV-05 | No martingale and no loss-chasing sizing: size comes from the sizing function (equity, stop distance, volatility, limits); no realized-loss streak or drawdown input can raise the risk fraction of the next entry; the Risk Engine clips or rejects such an intent. Exact rule in RISK_PORTFOLIO | M§26, M§44 | RiskEngine |
| INV-06 | The CURRENT `RiskLimitSet` is applied to every Trade Intent, at evaluation time, with its version recorded; a single decision cannot violate it | UD-17(4) | RiskEngine |
| INV-07 | One intent id causes at most one dispatch; client ids are never reused; the intent is journaled before any exchange call | M§21, BX-DC-02, BX-DC-03 | ExecEngine, OMS |
| INV-08 | No blind resend after a timeout or unknown result; resolve by query | M§20, A§17 | ExecEngine, Recon |
| INV-09 | The exchange is the source of truth; local or AI belief never overrides it; a disagreement older than the settle window pauses the symbol | M§20, A§14, A§16 | Recon |
| INV-10 | Missing or corrupt critical data means NO_TRADE | M§55 | Sys (entry gate) |
| INV-11 | Free text never drives an order; structured, schema-validated JSON only | M§11 | Gateway, ToolGateway |
| INV-12 | The AI never sees a secret and uses only role-scoped authorized tools | M§56, M§57, A§32 | ToolGateway, Gateway |
| INV-13 | A strategy version cannot skip a rung on the way up (LAB may enter PAPER directly; then SHADOW, CONTROLLED_LIVE, FULL_LIVE in order); promotion evidence is computed by deterministic code from recorded data, never taken from AI output. USER DEPARTURE 2026-10-09 (RD-Q-29 clarification, DEP-07): the user departed from M§52 for the first real money (real money from the first run, no staged allocation). UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): whether this invariant applies to the first live entry of a first-run version or has an explicit exemption there is not decided, and the text of this row is not edited until the user answers (0.2; open conflict C1) | M§28, M§52 | Promo |
| INV-14 | Margin type, position mode, asset mode and leverage above the exchange bracket are not AI-reachable; isolated margin and one-way mode only | BX-DC-13 | ExecEngine, preflight |
| INV-15 | No code path exists for withdrawals or transfers; a `WITHDRAW` or `ADMIN_WITHDRAW` account event halts and alarms | M§56, BX-DC-14 | Adapter, Sys |
| INV-16 | Hypothetical and counterfactual results are never counted as real PnL and live in separate tables and books | M§31, M§32 | Store, Learn |
| INV-17 | Benchmarks never influence risk, size, leverage or whether the system trades, and are never shown to an AI | M§27, M§46, M§83 | RiskEngine, Evidence, ToolGateway |
| INV-18 | Market facts used by an AI come from tools or the Evidence Pack only; ungrounded numbers invalidate the output | M§73 | Gateway, Evidence |
| INV-19 | (a) Entry side: the LIVE book accepts a risk-increasing intent (ENTER_LONG, ENTER_SHORT, ADD, quantity-increasing REPLACE_ORDER, loosening MOVE_PROTECTION) only while `live_authorized` is true and the strategy's effective rung is CONTROLLED_LIVE or FULL_LIVE. A NEW entry that fails this lands on the lower book given by min(stage, ceiling) (BK-02); an ADD, quantity-increasing replace or loosening on an object that already belongs to the LIVE book is refused (`MODE_BLOCKED`, BK-04) and is never re-routed to a lower book. UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): whether the condition "the strategy's effective rung is CONTROLLED_LIVE or FULL_LIVE" has a first-live-entry exemption for a first-run version, and whether the two live rungs stay two, is not decided (0.2). (b) Management side: REDUCE, CLOSE, CANCEL_ORDER of an own non-protective order, tightening MOVE_PROTECTION, wind-down intents and every `Guard`, `Recon` and emergency action on a trade or order whose book is LIVE always go to the LIVE book, in every system state in which exchange writes are permitted (2.4), whatever the ceiling, `live_authorized`, STOP LIVE, restart, or the stage, demotion or retirement of the owning version. They never land on another book and never answer `OK` for an effect that did not reach the exchange | M§77 (a); M§22, M§24, M§54, D-15, D-16 (b) | Sys, RiskEngine, ToolGateway, ExecEngine |
| INV-20 | The audit row is written before a governance change or order dispatch takes effect; if the audit log cannot be written, governance changes and entries are refused. Exemption: a risk-reducing safety exit (emergency stop or close, STOP LIVE cancels by id, `Guard` protective action) is never refused for that reason; it appends first to the `EmergencyJournal` (SECURITY 9.2), which `Audit` merges into the chain later | M§64 | Audit, Sys |

The acceptance scenarios that every owner document must turn into tests for INV-19 are BK-06 (2.3).

### 1.7 Promotion policy keys and evidence integrity

Stage semantics: LAB (offline evidence: backtest, out-of-sample, walk-forward, Monte Carlo, costs) then OBSERVE (bootstrap only), PAPER, SHADOW, CONTROLLED_LIVE, FULL_LIVE. USER DEPARTURE 2026-10-09 (RD-Q-29 clarification, DEP-07): the user chose real money from the first run with no staged allocation, so there is no reduced-allocation tier. UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): whether these stages and gates are still the path to the first real money, and their role after it, is not decided (Amendments, open conflict C1). Gates are evaluated by `Promo` only on evidence rows produced by code. A missing required key makes the gate return `POLICY_INCOMPLETE` and nothing is promoted. All keys are class A (AI-authored through `set_promotion_policy`) and have no seed in this file; LEARNING_RESEARCH.md may publish a starting template marked "proposed default - to be calibrated by evidence" that the AI reviews and adopts through the audited tool.

| Key pattern | Meaning |
|---|---|
| `promo.ci_level` | confidence level for every lower or upper bound used in a gate |
| `promo.gate.<from>_to_<to>.min_trades`, `.min_days`, `.min_distinct_regimes` | sample size, dwell and regime coverage before the gate can open |
| `promo.gate.<...>.min_expectancy_lcb_R` | required lower confidence bound of expectancy in R after fees, slippage and funding |
| `promo.gate.<...>.max_drawdown_fraction` | maximum drawdown allowed at the evaluated stage |
| `promo.gate.<...>.max_slippage_model_error` | execution realism: modelled versus observed slippage |
| `promo.gate.<...>.max_unresolved_incidents` | reconciliation, protection or data-quality incidents allowed |
| `promo.gate.lab_to_*.require` | OOS, walk-forward windows, Monte Carlo percentile, parameter stability, leakage flags equal to zero |
| `promo.gate.vs_champion.noworse_metrics`, `.min_improvement` | paired Champion/Challenger comparison; a Challenger that improves return but worsens drawdown or tail risk is not promoted (M§37) |
| `promo.alloc.<CONTROLLED_LIVE or FULL_LIVE>.cap_fraction` | allocation cap per tier (UD-17(6)) |
| `promo.min_dwell_s.<stage>` | minimum time at a stage |
| `promo.demote.<trigger>.*`, `promo.demote.action` | automatic rollback: drawdown, sequential degradation test on expectancy, execution incident, protection failure, loss of provider diversity, data-quality failure; action is one rung or PAPER |
| `promo.cooldown_s.after_demotion` | time before a demoted version is re-evaluated |

Evidence integrity rules (D-12): E-01 backtests apply to deterministic Strategy Specs only; E-02 every backtest and paper result includes fees, slippage and funding; E-03 train, validation and test periods, out-of-sample, walk-forward and Monte Carlo are separate recorded steps (M§35); E-04 AI judgements are evaluated forward-only and a historical replay of an AI is `LEAKY_REPLAY`, excluded from gates; E-05 hypothetical results never enter real PnL (INV-16); E-06 a pattern or claim below the statistical floor (class C key `inv.evidence.min_n_floor`; value in LEARNING_RESEARCH.md) is shown `INSUFFICIENT_DATA` and cannot satisfy a gate; E-07 recent and long-term statistics are both kept and a conclusion must not rest on recent data alone (M§40).

### 1.8 Provider performance learning and AUTO router honesty

| ID | Rule |
|---|---|
| R-01 | The unit of evaluation is a judgement task with a machine-checkable outcome (regime label, direction over a horizon, adverse-excursion bound, risk flag, calibration). Provider PnL is not used to rank providers: it is confounded by sizing, execution and other roles |
| R-02 | Outcome labels are produced by deterministic code after the horizon closes (embargo). An AI never labels its own outcomes |
| R-03 | Every scorable task counts, including NO_TRADE and rejected cases scored on counterfactual labels, to avoid selection bias from scoring only traded cases |
| R-04 | Paired design: a share `router.paired_fraction` of eligible tasks goes to at least two providers with the same Evidence Pack hash; comparisons use only tasks both answered, with paired intervals (bootstrap, or McNemar for binary outcomes) |
| R-05 | Exploration: `router.explore_fraction` of tasks go to non-preferred READY providers so every cell keeps fresh data |
| R-06 | Cells are keyed by provider, model, CLI version, task type and regime bucket. Each needs `router.min_n_cell`; sparse cells shrink toward the task-level estimate instead of being ranked on tiny samples; below the floor the dashboard prints INSUFFICIENT DATA |
| R-07 | Multiple comparisons across cells are controlled (Holm or Benjamini-Hochberg at `router.fdr_alpha`) |
| R-08 | A preferred-provider change needs the lower bound of the advantage above `router.min_effect`, the same sign in `router.persistence_windows` consecutive windows, and hysteresis. The time-weighted estimate (`router.half_life_days`) and the all-time estimate must agree in sign (M§40) |
| R-09 | A new model id or CLI version opens a new cell; the old cell is a prior at weight `router.version_prior_weight` |
| R-10 | Calibration (M§72): reliability bins, Brier score and expected calibration error per cell; a calibration map is applied only after `router.calibration_min_n`; raw and calibrated confidence are both stored; decision logic uses calibrated confidence once available |
| R-11 | Consensus quality (M§71): pairwise error correlation between providers is tracked; effective independent voters use the design-effect heuristic n_eff = n / (1 + (n - 1) * mean_rho) (a heuristic, not a verified model); agreement of correlated providers counts for less |
| R-12 | AUTO may only pick providers that are READY, allowed for the role (D-33), within budget and consistent with the AAL; until evidence passes it uses the CONFIG table; every routing decision stores `source` in {CONFIG, AUTO_EVIDENCE, FALLBACK} and the evidence cell ids |

### 1.9 Linux router/container crash, restart and network recovery responsibilities

| Event | Detector | Responder | Required behaviour | Owner doc |
|---|---|---|---|---|
| `core` crash, kill or hang | Linux service-supervision restart (`runtime.restart.interval_s`, `runtime.restart.count`), `ctl watch` heartbeat age | `Sys`, `Recon` | Exchange-side protection holds. Start sequence STARTING then RECOVERING per M§65: connect, balance, positions, open orders in BOTH stores (normal and algo), recent fills, reconcile the database, verify protection, restore strategy state, resume. Intents journaled SENT without terminal evidence become UNKNOWN and are resolved before any new intent | RECONCILIATION |
| `harness` or CLI crash or hang | Gateway deadline, native Linux process-tree lifecycle termination | `Gateway`, `Recon` | Kill the process tree; write tools report UNKNOWN_OUTCOME; no resend; reconcile before the next ENTRY cycle; classify the provider outcome | AI_PROVIDERS, EXECUTION |
| Router reboot, runtime update or container stop | required runtime services are unavailable until Linux supervision restarts them; no laptop logon dependency | Linux service supervision, `Sys` | Protection stays on the exchange; missed-heartbeat notice and the full start sequence at runtime restart; LIVE not auto-resumed | DEPLOYMENT_DESKTOP |
| Router/container interruption or clock gap | `Power`: wall-clock minus monotonic gap above `runtime.power.gap_detect_s`; native Linux interruption/resume evidence (old laptop RV-16 is historical) | `Power`, `Sys`, `Recon` | Resume protocol: mark all cached state STALE, resync the clock, reconnect streams, full REST resync, verify protection, re-check providers and Ollama GPU residency, then reopen the entry gate | RECONCILIATION |
| Internet loss | `stream.silence_timeout_s`, REST failures | `Adapter`, `Sys` | NETWORK_FAILURE: pause new intents, `Guard` keeps its backstop, reconnect with backoff and no request storm (HTTP 418 ban risk, BX-RL-03), then reconcile, verify protection, resume (M§66) | RECONCILIATION |
| Exchange outage, maintenance, `-1008` | 5XX rate, error codes | `Adapter`, `Sys` | EXCHANGE_FAILURE: entries blocked; reduce-only orders and cancels are still attempted (exempt from `-1008`, BX-RL-05) | EXECUTION |
| User stream gap | disconnect, `listenKeyExpired`, 23-hour rotation | `Adapter`, `Recon` | STALE state; unconditional REST resync because no sequence numbers exist (BX-STR-04); dedupe by order id and trade id | RECONCILIATION |
| Clock skew | `Power` against exchange time | `Power`, `Sys` | Block entries above `time.offset_alarm_ms`; resync; validate/configure the approved native Linux time-sync path | DEPLOYMENT_DESKTOP |
| On battery while LIVE | **Historical platform record (laptop AC/battery trigger removed by Linux L5; any actual router power telemetry needs its own approved implementation)** power state | `Power` | `NTC.POWER_ON_BATTERY` blocks new real entries and cancels own working entry orders by id (BK-07); management continues while awake | DEPLOYMENT_DESKTOP |
| Database corruption or audit-chain break | start check, periodic check | `Store`, `Audit` | HALTED; restore the last verified backup; rebuild trading state from the exchange; learning history may be lost; notify | ARCHITECTURE, SECURITY |
| Disk full or audit unwritable | preflight and runtime | `Store` | Entries and governance changes refused (INV-20); `Guard` keeps verifying protection in memory | SECURITY |
| Provider login expiry or limit exhaustion | episode classifier | `ProvMgr` | NEEDS_LOGIN or EXHAUSTED; notify the user; AAL recomputed; no automated sign-in | AI_PROVIDERS |
| Ollama crash or GPU fallback | health probe comparing `size_vram` with `size` (OL-04 VERIFIED) | `ProvMgr` | Demote to a slow tier or disable; re-verify after resume | AI_PROVIDERS |

**Historical platform record (old Windows-toast/no-off-PC record, superseded by mandatory e-mail; actual Linux sender/heartbeat proof remains OPEN)** USER DEPARTURE 2026-10-09 (RD-Q-44): every "notify" and "notice" in this table means a Windows toast and the dashboard at the PC; no off-PC channel exists, so an event that happens while the PC is off, asleep or logged off is noticed only when the user is back at the PC.

### 1.10 Database path and audit

| Topic | Decision |
|---|---|
| Engine and files | **Historical platform record (Windows-specific mechanism/evidence only; non-platform requirements remain subject to RULES-PRECEDENCE and later amendments)** SQLite WAL. `core.db` (orders, fills, positions, risk state, decisions, journal, memory, audit, configuration) with `synchronous=FULL`; `market.db` with `synchronous=NORMAL`, which holds two table classes in one file (AR-DB-03 rule 5, DP-13, MI 12; ANSWERED 2026-10-09, RD-Q-38, default adopted; review finding DA-04): REBUILDABLE tables (candles, funding and OI series, refilled from REST or dumps) are not backed up, and RECORDED tables (sampled liquidations, book samples, tape, news and the other tables listed in AR-S-15) cannot be rebuilt, feed FORWARD_ONLY features (MI-D09) and are backed up with `core.db` at every backup (DP section 9). `market.db` as a whole is therefore NOT disposable. Location `%LOCALAPPDATA%\<app>\data` on the internal SSD, never in a sync folder or on removable media (DB-09, DB-10 VERIFIED) |
| Version | Preflight grades the measured SQLite release (ARCHITECTURE AR-D-07). PASS: 3.51.3 or later, or the 3.50.7 or 3.44.6 backports (the WAL-reset bug is fixed there, DB-04 VERIFIED). WARN (health-check label `WAL_RESET_EXPOSURE`, logged at every start, shown in DP-HC01): an affected release with the single-writer invariants (one read-write connection per file, every other opener read-only) verified. BLOCKER (HALTED): an affected release with an invariant unverified or violated, or an unreadable version. Measured on this PC: stdlib `sqlite3` of CPython 3.14.6 reports 3.50.4, the release CPython's 3.14 branch pins (AR-T-04), so RV-13 is closed for this PC and open for later 3.14.x builds |
| Access | One writer task inside `core`; `dash` and tools open read-only; STRICT tables; foreign keys ON per connection before any transaction; backups of `core.db` only through the backup API or `VACUUM INTO` into a second folder, and the RECORDED tables of `market.db` by an export through `Store` in the same backup (DP section 9) |
| Portability | Schema declared once in SQLAlchemy Core metadata; DDL emitted per dialect; ids as TEXT; timestamps as integer nanoseconds; money and quantities as TEXT decimals; JSON as validated TEXT; no SQLite-only functions in repositories; triggers only for append-only protection; migrations numbered and versioned (Alembic if it supports Python 3.14, REQUIRES_VERIFICATION, otherwise numbered scripts) |
| Path to PostgreSQL (M§59) | Trigger only on a concrete need (several writers, role-enforced append-only). Steps: stop `core`; export tables in dependency order; import; verify row counts, per-table hashes and a full audit-chain re-verification (canonical payload bytes are stored unchanged); switch `db.url`; use two roles (migration owner, runtime role with INSERT and SELECT on append-only tables, DB-11). PostgreSQL in Docker stays optional and the SQLite path must work with Docker absent (RT-D14) |
| Audit | `row_hash` = SHA-256 of `prev_hash` concatenated with the canonical payload bytes; triggers and a per-connection authorizer block UPDATE and DELETE inside `core` (defence against mistakes, not against a writer who drops triggers, DB-05..DB-07); head hash anchored every `runtime.audit.anchor_interval_min` to a location outside the writer's reach (a file under a different ACL plus a notification; no off-PC copy exists, RD-Q-44, and at L1 a same-user writer can reach both); chain tail verified at start, full verification periodically |

### 1.11 Provider outage behaviour (D-13 detail)

| Rule | Content |
|---|---|
| O-01 | Provider states and the AAL are in 2.4 and 2.5. The AAL is recomputed on every `PROVIDER_STATE_CHANGED` and can rise only after the provider was READY for `ai.aal.recover_hold_s` and one probe episode succeeded |
| O-02 | Disabled by policy is shown as UNAVAILABLE with the reason "Subscription integration unavailable through an officially supported mechanism." (M§4). The system may disable a provider when terms or the documented workflow change (PRB-19). Only the human re-enables it, after the terms are re-read. ALIGNED 2026-10-29: the terms-change disable is void with AP-40 and the PRB-nn plan (RULES-PRECEDENCE, 2026-10-10); a terms change updates the provider's chip, and the M§4 sentence is shown only for a provider with no officially supported sign-in route (amendment of M§4 and M§80, 2026-10-15) |
| O-03 | Under AI_LOCAL_ONLY the local model runs only the roles D-33 allows, never an entry (SCREENER, TRADE_REVIEWER, the research and classification lenses, and reduce-only POSITION_MANAGER are the ones with work to do; reduce-only management acts on the LIVE book for LIVE-book trades, BK-03): the tools it can call toward higher risk (`submit_order` entries, loosening `modify_protection`) are removed by the provider-role binding (`can_increase_risk=false`) |
| O-04 | Under AI_NONE no discretionary action is invented (M§54). `Guard` verifies and maintains the existing protection, applies `ai_outage.position_policy`: HOLD_PROTECTED (default, user-confirmed RD-Q-14: positions stay under exchange-side protection, with an alert on the first missed MANAGE cycle that reaches the user only at the PC, RD-Q-44) or FLATTEN_AFTER (reduce-only close after `ai_outage.flatten_after_s`, "proposed default - to be calibrated by evidence"). No deterministic fallback strategy exists in v1; adding one needs an explicit authorization (M§67) |
| O-05 | While scarce, P0 and P1 episodes keep priority over entries and learning; the user reserve (`budget.<id>.user_reserve_fraction`) is never spent |
| O-06 | Extra-usage and overage features are OFF; `credits_required`-type rejections map to EXHAUSTED, never to payment (PRV-08) |

## 2. Canonical names

### 2.1 Core terms

| Term | Definition |
|---|---|
| Opportunity | A deterministic candidate (symbol, setup, side hint, score 0-100, evidence breakdown) produced by `OppEngine` (M§15). Id `opp_`, deterministic |
| Evidence Pack | Immutable, hashed JSON snapshot of the facts supplied to a Form A call or referenced by a cycle; every datum has source, timestamp and freshness (M§73) |
| Wake | A Scheduler decision to run AI for a trigger |
| Cycle | The set of episodes that serve one decision or task. Types ENTRY, MANAGE, REVIEW, RESEARCH, GOVERN. Id `cyc_` |
| Episode | One stateless provider invocation for one role. One child process (CLI providers) or one bridge loop (Ollama). Id `epi_` |
| Session | The MCP tool session of a Form T episode; its lifetime equals the `shim` process. Id `ses_` |
| Decision | The validated structured final output of FINAL_DECISION or POSITION_MANAGER, including NO_TRADE. Id `dec_`, reserved by Core at episode start and confirmed on validation (2.13). `origin` is AI (the validated output) or SYSTEM (a reconstructed Decision: when final validation fails after intents already executed, Core writes one from its own records, with no AI-authored thesis, so the log stays whole; the executed intents stand). Recorded in the decision log (M§63) with the audit-friendly summary of A§44; hidden chain of thought is never stored |
| Trade Intent | The request to change exposure that a Decision becomes. Deterministic id `ti_`. The only way an AI path reaches the exchange (M§58) |
| Order | An exchange (or simulated) order. Internal id `ord_`, plus client order id. Kind ORDER or ALGO |
| Algo order | A Binance conditional order in the Algo Service (separate id, endpoints, store and stream event) (BX-ALG-01) |
| Protection | The exchange-side orders that cap a position's loss: a stop (mandatory), optional take-profit, optional trailing |
| Position | Net exposure on one symbol (one-way mode) |
| Trade | The lifecycle of a position from first fill to flat. Id `trd_`; closing queues a REVIEW cycle |
| Book | The ledger where an intent's effects land: OBSERVE, PAPER, SHADOW, LIVE. Every order, trade and intent has exactly one book, fixed when it is created; exposure that exists on the exchange is book LIVE by definition (BK-01) |
| Rung, stage, ceiling | Rung = a level of the ladder (2.3). Stage = the rung a strategy version currently holds, kept in append-only `StageRecord` rows and not reset by a restart. Ceiling = the highest rung the system permits. Effective rung = min(stage, ceiling); it selects the book of a NEW entry only. An intent on an existing trade or order lands in that object's own book (BK-02, BK-03) |
| Records named by other documents | `StageRecord` (append-only stage transitions of a version) and `PromotionRecord` (`prm_`, one gate verdict with its `EvidenceSnapshot`, `evs_`): LEARNING_RESEARCH. `OutcomeLabel` (`lbl_`, a deterministic label of a scorable AI task): LEARNING_RESEARCH. `ReconReport` (`rpt_`): RECONCILIATION. `MarketSnapshot` (`snp_`): MARKET_INTELLIGENCE. `AuthorityState`: the in-memory object of `core` that holds `live_authorized` (with the `lva_` id), the current and pending versions of the `RiskLimitSet`, `PromotionPolicy` and active set, and the class H `sec.*` values; SECURITY 6.4, read at every evaluation (ARCHITECTURE AR-DB-01). Their schemas stay with the owner; the names and id prefixes are fixed here (2.13) |
| Strategy Version | An immutable bundle: `spec` (deterministic detectors and parameters, testable) plus `agent_profile` (prompt bundle version, role routing, ensemble and debate settings). Versioned v1.0, v1.1, v2.0 (M§36). Limits are not part of a strategy |
| Playbook | The human-readable part of a Strategy Version that the AI reads through `get_playbook` (setups, invalidation rules, known weaknesses) |
| Champion / Challenger | Champion = the version holding the real book (highest live stage). Challenger = a version in LAB, PAPER or SHADOW being compared (M§37) |
| `RiskLimitSet` | Versioned numeric limits authored by the AI (class A). Id `rls_` plus integer version. The Risk Engine applies the current version |
| `PromotionPolicy` | Versioned gate criteria and allocation caps authored by the AI (class A). Id `ppol_` plus version |
| Entry gate | The computed condition under which a new entry is allowed (2.4). A "no-trade condition" has code `NTC.*` |
| Guard | The deterministic Position Guard: verifies protection, runs the mark-price backstop, applies the outage position policy, and executes the account-breach action and the demotion flatten (EX 8.1); no discretion |
| Reconciliation, resync, settle window | Reconciliation compares and repairs local state against the exchange; resync re-fetches REST state; the settle window is the time during which a REST/stream disagreement is PENDING rather than a mismatch (BX-DC-05) |
| Frozen symbol | A symbol with an unresolved indeterminate outcome or mismatch: no new intents, reads and protection allowed |
| `live_authorization` | The record created by GO LIVE (1.4) |
| LEAKY_REPLAY | A historical replay of an AI judgement; excluded from promotion evidence (D-12) |
| Counterfactual | A hypothetical entry, stop and exit for a NO_TRADE or missed opportunity, with MFE, MAE and hypothetical R; kept separate from real results (M§32) |
| Benchmark | The $3,000 daily and $1,000,000 equity figures; dashboard only (INV-17) |
| Venue (`VenueId`) | The trading ACCOUNT on one exchange: `BINANCE`, `BYBIT`, `OKX` (appended only; the member order is the routing tie order). One key, one wallet, one reconciliation, one clock estimator, one rate-pool family, one kill or pause state and one NAV ledger per venue. `trader_domain.venues` (multi-venue plan `.cache/mv-design/PLAN.md` 4.1, task MV0, 2026-10-16) |
| Listing segment (`ContractVenue`) | One host family of one venue, the segment a contract is listed on: `USD_M` and `COIN_M` (Binance), `BYBIT_LINEAR` (Bybit USDT linear perpetuals), `OKX_SWAP` (OKX USDT swaps); appended only, never renamed. `venue_of(segment)` and its inverse `SEGMENTS_OF` are total; `BINANCE_SEGMENTS` = (`USD_M`, `COIN_M`) |
| Binance guard | `require_binance_segment(segment)`: the first call of every Binance-only code path; a Bybit or OKX segment raises `ValueError` before anything is read, chosen or sent (plan check K1: two-way branches written for `USD_M` and `COIN_M`). A Binance-only loop iterates `BINANCE_SEGMENTS`, never `ContractVenue` (tests/architecture/test_venue_static.py) |
| `InstrumentKey` | (segment, venue symbol), text form `<SEGMENT>:<SYMBOL>` (`BYBIT_LINEAR:BTCUSDT`, `OKX_SWAP:BTC-USDT-SWAP`): the only key of a per-instrument fact in L0 and in the Store, because two venues list the same symbol |
| Quantity unit (`QuantityUnit`) | What one unit of order quantity is on a segment: `BASE` (USD-M, Bybit linear), `CONTRACT_INVERSE` (COIN-M: `contract_size` USD per contract), `CONTRACT_LINEAR` (OKX swap: `contract_value` = `ctVal x ctMult` coin per contract; notional = quantity x contract value x price) |
| `CoinKey` | The underlying coin, one bet across venues: 1 to 20 upper case ASCII letters, digits or CJK ideographs (U+3400-U+4DBF, U+4E00-U+9FFF; the plan's ADDENDUM on Chinese-named Binance perpetuals). Binance `baseAsset`, Bybit `baseCoin` without its multiplier, OKX `ctValCcy` |
| Reference symbol | The dash-free symbol a coin is known by to the brains, plans, armings, authority scopes and the portal's coin rows: the Binance USD-M USDT perpetual when that segment lists the coin, else the Bybit one, else `<COIN>USDT`. A `TradeIntent` carries it (`reference_symbol`) beside its listing segment (`venue`) and that segment's own `symbol`; the brains' scope is checked on it (`TradeIntent.authority_covers`), never on the venue symbol (multi-venue task MV1) |
| `AccountModes`, `VenueOperatingFacts` | Per venue account (one `AccountState` per `VenueId` in `RiskInputs.accounts`, holding only that venue's segments): its modes `one_way`, `single_asset_ok` and `trading_locked`, each true, false or unknown (an unknown refuses entries); the operating facts of one venue (network, degradation, inconsistency, reconciliation, unknown positions, clock, withdrawal permission, live lock) beside the global `OperatingFacts` (AI, database, audit, malformed AI answer). `trader_domain.risk_inputs` (multi-venue task MV1) |
| `VenueAuthorization` (`vau_`) | The authorization of ONE venue to trade live, minted by SYSTEM after that venue's gates pass; it binds the global `lva_` id, the venue, the account and key fingerprints, the signing algorithm (one of the venue's credential kinds), the permission-verdict and limit-set hashes, the clean reconciliation and the drill evidence. A LIVE entry on a venue needs the `lva_` and that venue's `vau_` (multi-venue plan conflict C12) |
| Trade binding | A trade stays on the listing segment of its first reservation: an intent on an existing `trade_ref` that names another segment is `RISK.VENUE_MISMATCH` (`risk_inputs.venue_binding_code`, multi-venue task MV1) |
| Coin map (`CoinMap`, `CoinEntry`) | Which coin each listed instrument trades and at what multiplier (`1000SHIB`, `SHIB1000`: a prefix or suffix power of ten, or `1M`), with a state: `MATCHED` (the only one that trades), `UNMAPPED`, `CONFLICT` (prices disagree) or `ALIAS_SUSPECT` (a coin listed off Binance whose price and 1-minute returns follow a Binance coin). A name never decides alone: every cross-venue match is confirmed by price on `map.confirm_reads` reads; tokenized gold and RWA coins (`GOLD_RWA_COINS`: `XAUT`, `PAXG`) are never crypto on Bybit or OKX. `trader_domain.coin_map` (multi-venue task MV2; FV hand-off H-FV8) |
| Key verdict (`KeyPermissions`) | What one venue's API key may do (`trade`, `read_only`, `withdraw`, `transfer`, other permissions, IP binding, expiry) and its verdict `PASS`, `WARN`, `FAIL` or `UNKNOWN` (the worst finding; UNKNOWN is never PASS). Each finding has a scope: `KEY` (a new key is needed), `FUNDS` (the key can move funds out: HUMAN only), `ACCOUNT` (his account fix) or `SETUP` (a mode written once at activation). `judge_binance` (`trader_domain.binance_keys`, the key model of 2026-10-10), `judge_bybit` and `judge_okx` (`trader_domain.venue_keys`, multi-venue task MV2 with the FV hand-off H-FV4 and lane D's MV-06) |
| `MarginModel`, `CredentialKind`, `VenueDescriptor` | The margin arithmetic of a segment (`margin_model_of`: `BINANCE_USDM`, `BINANCE_COINM`, `BYBIT_LINEAR`, `OKX_SWAP`); the kind of an API credential (`KEYPAIR_ED25519`, `KEYPAIR_RSA2048`, `HMAC`, `HMAC_PASSPHRASE`); per venue its display name, segments and the credential kinds the program uses there (`VENUE_DESCRIPTORS`: Binance Ed25519; Bybit RSA-2048, else HMAC; OKX HMAC with passphrase) |

### 2.2 Components (use exactly these names)

In Phase 10/11 terminology, an Engine is deterministic code; a Manager is an AI role.

| Name | Process | Responsibility | Owner doc |
|---|---|---|---|
| `Sys` | core | System State Manager: system state, ceiling, `live_authorization`, entry gate, AAL aggregation | ARCHITECTURE |
| `Bus` | core | Event Bus: in-process publish/subscribe, durable outbox for significant events | ARCHITECTURE |
| `Timers` | core | One monotonic deadline heap with one waiting task serving scans, reviews, REST reads, keepalives, heartbeats and anchors; no module owns a sleep loop (AR-E-01) | ARCHITECTURE |
| `Store` | core | Persistence: repositories, single writer, migrations, backups | ARCHITECTURE |
| `Trigger` | core | Trigger Evaluator: deterministic wake conditions and AI-created watches | ARCHITECTURE |
| `Audit` | core | Audit log: hash chain, anchors, tamper evidence | SECURITY |
| `EmergencyJournal` | core | Append-only, fsynced journal of risk-reducing safety exits while the audit chain is unwritable; merged into the chain by `Audit` afterwards (INV-20, SECURITY 9.2) | SECURITY |
| `Vault` | core | Program-side secret-storage boundary targeting the native Linux L6 backend. Under Q-SI3-1/A3, the program retains its own vault and current KeyManager/raw-key custody until SI9; the separate SI3 SAFE_BOX copy shares the pinned format/KAT DATA without cross-imports. SI9 owns migration/removal. Windows Credential Manager/DPAPI is historical, not a production backend; implementation/readiness requires its actual native evidence | SECURITY; Q-SI3-1 |
| `AdminApi` | core | ADMIN channel server: GO LIVE, STOP LIVE, emergency, class H configuration, `resolve`, reads | SECURITY |
| `Config` | core | Configuration store: classes H, A, C; versioning; validation | DEPLOYMENT_DESKTOP |
| `Power` | core | Power and Time Watcher: Linux router/container interruption/resume gap and clock skew; laptop hold-awake is retired | DEPLOYMENT_DESKTOP |
| `Notify` | core | Router-side notification coordination surfaced through the portal/browser and approved mandatory e-mail path (replacing Telegram); current sender/heartbeat implementation and delivery evidence remain OPEN. Historical Windows toast/no-off-PC text is superseded | DEPLOYMENT_DESKTOP; SECURITY 2026-10-21 amendment |
| `MarketData` | core | Streams and REST ingestion, local order books, candle and series store | MARKET_INTELLIGENCE |
| `Intel` | core | Features, multi-timeframe views, Regime Engine, news and on-chain adapters | MARKET_INTELLIGENCE |
| `OppEngine` | core | Opportunity Engine: deterministic scanner and scorer | MARKET_INTELLIGENCE |
| `TriggerEngine` | core | Single conditional-plan entry fire path through PlanIntake and the Risk Engine (OP11) | P10 PLAN |
| `PlanBook` | core | Persists AI-authored conditional plans and their lifecycle (OP11) | P10 PLAN |
| `ArmingBook` | core | Holds expiring brain-issued arming sheets; default DISARMED (OP11) | P10 PLAN |
| `FastLane` | core | Coordinates fast rules under valid arming and budgets; never dispatches an entry itself (OP13) | P10 PLAN |
| `ExitEngine` | core | Deterministic, risk-reducing management and exit evaluation (OP16) | P10 PLAN |
| `ReviewDue` | core | Schedules bounded position-management reviews without manufacturing authority (OP17) | P10 PLAN |
| `Scheduler` | core | Episode Scheduler: wake planner, cycle plans, priority queue | AI_AGENT |
| `Evidence` | core | Evidence Pack Builder | AI_AGENT |
| `Budget` | core | Budget Governor: per-provider caps, user reserve, coalescing | AI_PROVIDERS |
| `Router` | core | AI Task Router, modes CONFIG and AUTO | AI_PROVIDERS |
| `ProvMgr` | core | Provider Manager: registry, probes, state machine, health score, AAL input | AI_PROVIDERS |
| `ProvPerf` | core | Provider performance and calibration tracker | AI_PROVIDERS |
| `ToolGateway` | core | Tool backend: authorization, episode tokens, result envelope | TOOLS |
| `RiskEngine` | core | Deterministic enforcer of the current limits and invariants | RISK_PORTFOLIO |
| `Portfolio` | core | Portfolio Engine: exposure, correlation, drawdown, liquidation distance | RISK_PORTFOLIO |
| `ExecEngine` | core | Execution Engine: the only component that submits orders | EXECUTION |
| `OMS` | core | Order Manager and Position Manager (internal state machines) | EXECUTION |
| `Adapter` | core | Exchange adapters: `BinanceAdapter`, `PaperBroker` (PAPER and SHADOW), `SimExchange`; reserved `BybitAdapter` | EXECUTION |
| `RateGovernor` | core (inside `Adapter`) | Request-weight and order-rate governor with four lanes: PROTECT (stops, reduce-only closes, cancels, protection verification; never throttled locally), EXEC, RECON, DATA | EXECUTION |
| `Guard` | core | Position Guard (see 2.1) | EXECUTION |
| `Recon` | core | Reconciliation Engine | RECONCILIATION |
| `Learn` | core | Learning Engine: journal, autopsies, missed opportunities, memory, reports | LEARNING_RESEARCH |
| `LabCtl` | core | Strategy Lab controller: jobs, versions, validation | LEARNING_RESEARCH |
| `Promo` | core | Promotion Controller: applies the `PromotionPolicy` | LEARNING_RESEARCH |
| `Gateway` | harness | Provider Gateway: provider modules `providers/claude`, `providers/chatgpt`, `providers/gemini`, `providers/grok` (planned, Phase 8: GROK-P8-20261109), `providers/kimi` (planned, Phase 8: KIMI-P8-20261109), `providers/local` (M§68), supervisor, failure classifier, Ollama bridge | AI_PROVIDERS |
| `Shim` | shim | Per-episode stdio MCP server, pass-through to `ToolGateway` | TOOLS |
| `Ctl` | ctl | Human control CLI. Operating commands: `run`, `golive`, `stoplive`, `emergency`, `resolve`, `watch`. Setup and maintenance commands (class H, no operating decision, A-08): `setup` (opens the setup wizard: `core` in setup context plus `dash`), `open` (opens the dashboard in the default browser), `secret set` (hidden prompt that forwards a secret to AdminApi), `vault replace` (key rotation at the exchange followed by replacing the stored key pair; invalidates `live_authorization`), `doctor` (health checks), `diag` (redacted diagnostics archive for the user to review), `config export`, `restore` (database restore with `core` stopped). SECURITY owns authorization (and the typed confirmations; step-up is NOT_APPLICABLE, RD-Q-19); DEPLOYMENT_DESKTOP owns the setup, doctor, diag, config and restore behaviour. `secret set` is the first entry of a secret and `vault replace` its rotation: one family, not two competing commands | SECURITY, DEPLOYMENT_DESKTOP |
| `EmergencyBoot` | core (launch mode `core --emergency`) | Started by `ctl emergency` when Core is hung or dead: the same code loads the keys and runs the STOP or CLOSE_ALL procedure only; no harness, dashboard or AI (SC-D06) | SECURITY |
| `Dash` | dash | Dashboard server | DEPLOYMENT_DESKTOP |
| `LabWorker` | lab | Backtest, simulation and Monte Carlo jobs | LEARNING_RESEARCH |

Rules: an "Engine" is deterministic code; "Analyst", "Governor", "Manager" (as a role), "Reviewer" and "Final Decision" are AI roles. In prose, Core means the `core` process; component names in code font are modules inside a process.

### 2.3 Mode ladder

| Rung | Kind | Book | Data | Where Trade Intents go | Real money | Entered by |
|---|---|---|---|---|---|---|
| BACKTEST | offline | none | historical | backtest fill model in `LabWorker`: fees, slippage, funding, latency, partial fills, stop behaviour (M§75). Evaluates deterministic Strategy Specs only | no | `LabCtl` jobs |
| SIMULATION | offline | none | replayed or synthetic with fault injection | `SimExchange` driving the real Risk, Execution, OMS and Recon code; a scripted agent replaces the AI (M§78) | no | tests and drills |
| OBSERVE | online | OBSERVE | live | none: after a Risk Engine dry run the intent is recorded as HYPOTHETICAL and later marked to market as a counterfactual | no | the first RUN (a version with no stage record starts here, UD-01); LAB bootstrap |
| PAPER | online | PAPER | live | `PaperBroker` on a virtual account with latency, slippage, fees, partial fills, rejections (M§76) | no | `Promo` |
| SHADOW | online | SHADOW | live plus real account reads | `PaperBroker` with REAL account context (real equity, margin, fee tier, symbol filters, leverage brackets); each intent is validated through the real `BinanceAdapter` (filters, symbol status, `order/test` where it exists; no test endpoint exists for algo orders, BX-ORD-10); nothing is sent | no | `Promo` |
| CONTROLLED_LIVE | online | LIVE, tier CONTROLLED | live | real orders; allocation capped by `promo.alloc.CONTROLLED_LIVE.cap_fraction` (USER DEPARTURE 2026-10-09, RD-Q-29 clarification: no staged allocation at the user's first real money; UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49), see Rules) | yes | `Promo` and `live_authorized` |
| FULL_LIVE | online | LIVE, tier FULL | live | real orders; allocation per policy up to the current limits | yes | `Promo` and `live_authorized` |

Rules: BACKTEST and SIMULATION are job kinds, not states of the running system; no AI episode runs in them. The AI behaves the same in every online book and is told the book (D-37). The ceiling is SHADOW unless `live_authorized`; a start or restart never sets a rung for a version (D-14). The ceiling and min(stage, ceiling) decide where a NEW entry lands; they never decide where an intent on existing exposure lands (BK rules below). Exchange environment: `exchange.env` is `live`. USER DEPARTURE 2026-10-09 (RD-Q-29, DEP-07): there is no Binance demo account anywhere in the program; the value `demo` is not used, no demo host or key is configured, asked for or described as a setup step, and PAPER uses `PaperBroker` only. Contract tests run on `SimExchange` and recorded fixtures (they test our handling, not the exchange).

USER DEPARTURE 2026-10-09 (RD-Q-29 clarification, DEP-07), first real money. The user chose real money from the first run, with no staged allocation, after the warning. Recorded consequences: there is no small-allocation tier before the funded amount, which is the cap on loss; the GO LIVE package prints "real money from the first run, no staged allocation, code never ran against a real exchange" (1.4); the software live lock of RD-Q-03 still applies; no demo account exists. UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49), not settled by the answers (Amendments, open conflict C1): whether GO LIVE is still gated by a version having reached SHADOW with its gate evidence, how a strategy version first reaches the LIVE book on a first run, whether CONTROLLED_LIVE and FULL_LIVE collapse into one tier, the content of `promo.alloc.*`, and what INV-13 and the state diagram below mean for the first live entry and for later promotions and demotions (the two choices are in 0.2). The rung names, the books and the BK rules stay valid vocabulary, and without GO LIVE the ceiling is still SHADOW; the diagram below shows the staged path as designed before this departure and is neither confirmed nor withdrawn.

Book binding (review F-04, F01; binding for TOOLS, RISK_PORTFOLIO, EXECUTION, RECONCILIATION, ARCHITECTURE and every other document that says "book"). "Risk-increasing" = ENTER_LONG, ENTER_SHORT, ADD, quantity-increasing REPLACE_ORDER, loosening MOVE_PROTECTION (RISK_PORTFOLIO defines loosening). "Management" = everything else an intent or a component can do to existing exposure.

| ID | Rule |
|---|---|
| BK-01 | Book of an object. Every order, trade and intent has exactly one `book`, set when it is created and never changed. A trade's book is the book of its entry order, so it is fixed no later than the first fill. Exposure that exists on the exchange is book LIVE by definition (OBSERVE records, PAPER and SHADOW send nothing), so a trade that `Recon` rebuilds from the exchange after a journal loss is book LIVE. A foreign position is not a trade of ours: it is frozen and untouched (RC-O05) |
| BK-02 | Selection. A NEW entry takes the effective rung of the proposing version, min(stage, ceiling): OBSERVE, PAPER, SHADOW, or LIVE with tier CONTROLLED or FULL. UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): which stage a first-run version holds when it first meets a GO LIVE that is open, and so whether min(stage, ceiling) can ever select LIVE on a first run, is not decided (0.2). A version at stage LAB, REJECTED or RETIRED has no online rung, so its new entries are refused (`MODE.STAGE_NOT_ELIGIBLE`). An intent that targets an existing trade or order (ADD, REDUCE, CLOSE, MOVE_PROTECTION, CANCEL_ORDER, REPLACE_ORDER) takes that object's book (BK-01), whatever min(stage, ceiling) says now. The envelope field `book` is the book where the effect landed |
| BK-03 | Management goes home. REDUCE, CLOSE, CANCEL_ORDER of an own non-protective order, tightening MOVE_PROTECTION, a REPLACE_ORDER that does not increase quantity, wind-down intents, and every `Guard`, `Recon` and emergency action reach the object's own book in every system state in which exchange writes are permitted (2.4): RUNNING and DEGRADED for AI-initiated management; RECOVERING, HALTED and EMERGENCY for `Guard`, `Recon` and emergency actions. Neither the ceiling, `live_authorized`, STOP LIVE, a restart, EMERGENCY, nor the stage, demotion or retirement of the owning version changes this. These intents never fall to a lower book, and no result says `OK` for a book that did not execute them. The one per-symbol exception is a FROZEN symbol (2.4): an AI write on it is refused `SYMBOL_FROZEN`, never answered `OK`, and the reduction is performed by `Guard` on the LIVE book after a fresh position read (TOOLS 2.4, EXECUTION section 8) |
| BK-04 | Risk-increasing intents are gated, not re-routed. They pass the entry gate (2.4) of their object's book. A new entry whose version holds a live stage while the ceiling is SHADOW (no GO LIVE, after STOP LIVE or a restart) is not an error: min(stage, ceiling) puts it on book SHADOW and `book` says so. An ADD, quantity-increasing replace or loosening on an object of book LIVE that fails the gate (`live_authorized` false, STOP LIVE or EMERGENCY active, version below a live tier) is refused with `MODE_BLOCKED` and the NTC code or `MODE.STAGE_NOT_ELIGIBLE`; it is never executed as a virtual action on another book. An ADD on a PAPER or SHADOW trade needs its version to be still eligible for that book |
| BK-05 | MANAGE cycles are planned, executed and reported per trade with that trade's book. A LIVE-book trade is managed with `book`=LIVE after a restart, after STOP LIVE, during recovery from EMERGENCY and after a demotion; the ceiling does not suppress its MANAGE cycles. The AI is told the truth about the book (D-37), and a close on a LIVE-book trade is a real exit in the learning record (INV-16) |
| BK-06 | Acceptance scenarios (EXECUTION and RECONCILIATION on `SimExchange`; TOOLS and RISK_PORTFOLIO for the gating tests): (a) restart with an open LIVE long whose stop is on the exchange: after RECOVERING ends with `live_authorized=false` and ceiling SHADOW, the POSITION_MANAGER's CLOSE reaches the exchange as a reduce-only order, the envelope says `book`=LIVE and the account ends flat; (b) the same after STOP LIVE; (c) the owning version is demoted to PAPER with a LIVE trade open: REDUCE and CLOSE reach the exchange, ADD is refused with `MODE.STAGE_NOT_ELIGIBLE`; (d) a new ENTER from a CONTROLLED_LIVE version with `live_authorized=false` lands on book SHADOW and nothing is sent; (e) a trade rebuilt from the exchange after journal loss is book LIVE and its CLOSE reaches the exchange; (f) a `Guard` protection repair during RECOVERING acts on the LIVE book; (g) no tool result reports `OK` for an effect on a book other than the object's own |
| BK-07 | Working entries follow the entry gate (review finding DA-02, 2026-10-09; fail closed; decided here, no longer an open item of EXECUTION or RECONCILIATION). An own working order of role `ent` or `add` (a resting limit sent as GTD, or the unfilled remainder of a partly filled entry) may stay on the exchange only while the entry gate (2.4) is open for it. `Guard` cancels it by id (purpose CANCEL_ENTRY, a safety exit: BK-03 and INV-20 allow it in every state in which exchange writes are permitted, and it needs no AI tool and no GO LIVE) as soon as any of these is true: (a) `live_authorized` is false, which includes the end of RECOVERING after every restart (D-15, RC-09) and every STOP LIVE; (b) a no-trade condition (NTC) whose scope covers the order's symbol, or all symbols, is active, `NTC.POWER_ON_BATTERY` (RD-Q-42) and the stale-data, clock, exchange-failure and unknown-state conditions included; (c) a loss latch of any breach action begins, BLOCK_ONLY included (RK-90, EX-71); (d) the system state does not allow new entries (2.4: HALTED, EMERGENCY, SHUTTING_DOWN; in RECOVERING the cancel runs once the order has been adopted and its fills resolved, RC-O01, before the state becomes RUNNING). RC-O01 may adopt a journaled resting entry after a restart only to resolve its fills and its protection; the adoption never keeps the order working while (a) to (d) hold. A cancel that fails or is ambiguous is retried and reported; the order stays under `Guard` watch and any fill is protected first (INV-01). A best-effort cancel of resting entries before suspend or shutdown is attempted where the notification API allows it (G-RV-09), and is never relied on. What this cannot do, and what the user accepted with RD-Q-33: while the PC is off, asleep, logged off or offline nothing can cancel, so a resting limit can fill in that interval before any stop exists (EX 9.6, W5); a limit change after approval does not cancel a working order either (RK-X02). Owner of the mechanism: EXECUTION (EX-77); tests EX-T18, RC-FT31 |

```mermaid
stateDiagram-v2
  [*] --> LAB
  LAB --> OBSERVE: bootstrap only
  LAB --> PAPER: lab gate
  LAB --> REJECTED: lab gate failed
  OBSERVE --> PAPER: observe gate
  PAPER --> SHADOW: paper gate
  SHADOW --> CONTROLLED_LIVE: shadow gate and live authorized
  CONTROLLED_LIVE --> FULL_LIVE: live gate
  FULL_LIVE --> CONTROLLED_LIVE: demotion
  CONTROLLED_LIVE --> SHADOW: demotion
  FULL_LIVE --> PAPER: severe demotion
  CONTROLLED_LIVE --> PAPER: severe demotion
  SHADOW --> PAPER: demotion
  PAPER --> RETIRED: retire
  SHADOW --> RETIRED: retire
  CONTROLLED_LIVE --> RETIRED: retire
  FULL_LIVE --> RETIRED: retire
  RETIRED --> [*]
  REJECTED --> [*]
```

STOP LIVE changes the ceiling, not the stage, and never the book of an existing trade (BK-01). A Challenger replaces the Champion only through the `promo.gate.vs_champion` gate at the SHADOW to CONTROLLED_LIVE step. Several versions may hold live tiers at once only if the policy allocates and the summed allocation stays within the current limits.

### 2.4 System states

| State | Meaning | New entries | Management and protection |
|---|---|---|---|
| STOPPED | no `core` process | no | exchange-side protection only |
| STARTING | process up, lock held, preflight running | no | none yet |
| RECOVERING | reconciliation or resume protocol in progress | no | `Guard` protective actions allowed |
| RUNNING | healthy; the entry gate decides | per gate | yes |
| DEGRADED | at least one failure mode active, state reconciled | blocked by the affected gates | yes |
| HALTED | unresolved mismatch, unknown position state, integrity failure | no | protective and emergency operations only |
| EMERGENCY | emergency procedure running (variant STOP or CLOSE_ALL) | no | procedure only |
| SHUTTING_DOWN | orderly stop | no | none; protection stays on the exchange |

```mermaid
stateDiagram-v2
  [*] --> STOPPED
  STOPPED --> STARTING: logon task or RUN
  STARTING --> RECOVERING: preflight passed
  STARTING --> HALTED: integrity failure
  RECOVERING --> RUNNING: reconciled and protected
  RECOVERING --> DEGRADED: reconciled with failure mode
  RECOVERING --> HALTED: unresolved mismatch
  RUNNING --> DEGRADED: failure mode raised
  DEGRADED --> RUNNING: failure modes cleared
  RUNNING --> RECOVERING: resync trigger
  DEGRADED --> RECOVERING: resync trigger
  RUNNING --> HALTED: critical inconsistency
  DEGRADED --> HALTED: critical inconsistency
  HALTED --> RECOVERING: resolution attempt
  RUNNING --> EMERGENCY: emergency control or Guard
  DEGRADED --> EMERGENCY: emergency control or Guard
  HALTED --> EMERGENCY: emergency control or Guard
  EMERGENCY --> RECOVERING: procedure complete
  RUNNING --> SHUTTING_DOWN: quit or OS shutdown
  DEGRADED --> SHUTTING_DOWN: quit or OS shutdown
  HALTED --> SHUTTING_DOWN: quit or OS shutdown
  SHUTTING_DOWN --> STOPPED: flushed
```

| Transition | Trigger and guard | Actions |
|---|---|---|
| STOPPED to STARTING | logon task or RUN; single-instance lock acquired | start sequence (1.4 RUN steps 1-5) |
| STARTING to RECOVERING | preflight passed | reconcile (M§65) |
| STARTING to HALTED | database integrity, SQLite version or audit-chain failure | notify; no exchange writes |
| RECOVERING to RUNNING | reconciliation consistent, protection verified for every position, streams live | `live_authorized=false`, ceiling SHADOW; every version keeps its recorded stage (no system mode is set, D-14); LIVE-book trades stay on the LIVE book and their MANAGE cycles resume (BK-03, BK-05); arm triggers |
| RECOVERING to DEGRADED | consistent but a failure mode is active | as RUNNING with gates |
| RECOVERING to HALTED | mismatch not resolved within `recon.max_resolve_s` | freeze symbols, notify |
| RUNNING or DEGRADED to RECOVERING | resync trigger: stream loss, resume gap, timeout, unknown outcome, API anomaly, modification (M§20, BX-DC-11) | mark state STALE, pause new intents, resync |
| any to HALTED | critical inconsistency: unknown position state, missing protection that cannot be placed, audit or DB failure, `WITHDRAW` account event | block all new intents; `Guard` acts; automated resolution attempts; notify |
| HALTED to RECOVERING | resolution attempt succeeded, or the human runs `ctl resolve` | reconcile again |
| any to EMERGENCY | emergency control on ADMIN, or `Guard` finds protection unplaceable (BX Q8 default) | variant STOP: cancel entry orders by id, keep protective orders, close positions that cannot be verified as protected. Variant CLOSE_ALL: reduce-only market close per symbol, then cancel leftover protection. Sets `live_authorized=false` |
| EMERGENCY to RECOVERING | procedure complete | reconcile and verify |
| RUNNING, DEGRADED, HALTED to SHUTTING_DOWN | quit or OS shutdown | stop episodes, flush, close streams; protection stays |

Failure modes (M§54), each raised by a named component:

| Failure mode | Raised by | Typical NTC codes | Effect |
|---|---|---|---|
| PROVIDER_FAILURE | `ProvMgr` | `NTC.AI_UNAVAILABLE` | AAL change, routing fallback (1.11) |
| EXCHANGE_FAILURE | `Adapter` | `NTC.EXCHANGE_DEGRADED`, `NTC.EXCHANGE_INCONSISTENT` | entries blocked; reduce-only continues |
| NETWORK_FAILURE | `Adapter` | `NTC.NETWORK_DOWN` | pause, reconnect, reconcile |
| DATA_QUALITY_FAILURE | `MarketData` | `NTC.STALE_MARKET_DATA`, `NTC.INVALID_PRICE`, `NTC.MISSING_ORDER_BOOK` | symbol or global NO_TRADE |
| AI_FAILURE | `Gateway` | `NTC.MALFORMED_AI_RESPONSE`, `NTC.AI_UNAVAILABLE` | NO_TRADE for the cycle; no invented decision |
| CLOCK_FAILURE | `Power` | `NTC.CLOCK_SKEW` | entries blocked |
| STORAGE_FAILURE | `Store`, `Audit` | `NTC.DB_CORRUPTION`, `NTC.AUDIT_UNWRITABLE` | HALTED |
| POWER_CONSTRAINT | `Power` | `NTC.POWER_ON_BATTERY`, `NTC.POWER_GAP_RESYNC` | block real entries or resync |

Symbol states (per symbol): TRADABLE; FROZEN (indeterminate outcome or mismatch pending resolution, BX §15.5 `FROZEN_PENDING_RESOLUTION`); REDUCE_ONLY (exchange restriction, cancel-only status, risk control: BX-DC-16); EXCLUDED (outside `universe.active_set`).

Entry gate (binding formula): a new entry on `symbol` in `book` is allowed iff all hold (the same gate applies to every other risk-increasing intent on its object's book, BK-04; it never blocks management, BK-03): system state is RUNNING or DEGRADED; no active global NTC and no active NTC for the symbol; symbol state is TRADABLE; AAL is AI_SINGLE or AI_FULL; a `RiskLimitSet` exists; if `book` is LIVE then `live_authorized` is true and no STOP LIVE or EMERGENCY is active; no AI SELF_PAUSE is active.

AI Availability Level (AAL):

| AAL | Condition | Entries | Management |
|---|---|---|---|
| AI_FULL | at least two distinct provider families READY (external) | allowed | full |
| AI_SINGLE | exactly one external provider READY | allowed; `RiskLimitSet` may carry an AAL multiplier (AI-authored) | full |
| AI_LOCAL_ONLY | only `ollama` READY | no (PRV-13, PRV-16) | reduce-only |
| AI_NONE | no provider READY | no | `Guard` only |

AI activity status for the dashboard (A§43): badge ACTIVE when the AI layer is enabled and AAL is AI_SINGLE or better; activity precedence TRADING (an intent between TRADE_APPROVED and its first terminal order state), ANALYZING (an ENTRY, RESEARCH or GOVERN episode running), MONITORING (positions open, otherwise quiet), IDLE; PAUSED when STOP LIVE, SELF_PAUSE, HALTED, or an entry-blocking DEGRADED is active; ERROR when AAL is AI_NONE or episodes are failing repeatedly.

### 2.5 Providers: ids, statuses, outcomes

| `provider_id` | Family (M§3 class) | Channel | Default state | Notes |
|---|---|---|---|---|
| `claude_cli` | claude (`ClaudeProvider`) | Claude Code CLI, subscription login | DISABLED until the user enables it, then UNPROBED | `providers/claude` |
| `codex_cli` | chatgpt (`ChatGPTProvider`) | Codex CLI, ChatGPT-plan login | DISABLED until the user enables it, then UNPROBED | `providers/chatgpt`; serialized |
| `agy_cli` | gemini (`GeminiProvider`) | Antigravity CLI, Google-account login | DISABLED until the user enables it, then UNPROBED (ALIGNED 2026-10-29: the DISABLED-in-v1 policy of RD-Q-24 is superseded since 2026-10-15 and 2026-10-23) | `providers/gemini`; terms chip NOT_ALLOWED, information only; health from the canary, since agy documents no status command |
| `ollama` | local (`LocalAIProvider`) | local HTTP plus bridge | DISABLED until the user enables it, then UNPROBED | `providers/local` |
| `anthropic_api`, `openai_api`, `gemini_api` | claude, chatgpt, gemini | official API key | DISABLED (reserved) | never assumed (UD-02) |
| `grok_cli`, `copilot_cli`, `kimi_cli`, `vibe_cli` | grok, copilot, kimi, mistral | Grok Build, GitHub Copilot CLI, Kimi Code and Mistral Vibe, each signed in with the vendor's own login | DISABLED, and refused as enabled until the task that builds its adapter (copilot B13) or the user's opt-in (vibe B15); `grok_cli`: DISABLED until the user enables it, its adapter planned for Phase 8 (GROK-P8-20261109), reusing the B13 pieces already on main; `kimi_cli`: DISABLED, and refused as enabled until its adapter, formerly brain plan task B14 and now planned for Phase 8 (KIMI-P8-20261109; the refusal message in `trader.config.keys` still names B14) | added 2026-10-15 by the user's amendment of M§4 and M§80 (RULES-PRECEDENCE) and brain plan task B0, which also lets `agy_cli` be enabled (RD-Q-24 superseded); the terms chip of every provider and vendor plan is `trader_domain.brain_catalog.TERMS_REGISTER`, shown next to the switch, never a gate; Kimi approved by the user 2026-10-23 with its account risk accepted (its switch after B14); DeepSeek (`dsh_cli`, family deepseek, DeepSeek Harness), the fifth id of 2026-10-15, was removed completely by the user's decision of 2026-10-23 (spec/readme-answers.md): no id, family, plan, account or `provider.*` switch remains |
| future providers | `FutureAIProvider` | any | DISABLED | plugin interface, M§68 |

Model reference: `<provider_id>/<model>`; model names are configuration and can retire (example: `gpt-5.5` retires from Codex on 2026-10-14, CX-14 VERIFIED).

Display statuses (M§80): CONNECTED, AUTH_REQUIRED, UNAVAILABLE, RATE_LIMITED, ERROR. M§5's list maps: Connected = CONNECTED, Disconnected = UNAVAILABLE, Limited = RATE_LIMITED, Error = ERROR. Internal states (providers.md §7.1) and their display mapping:

| Internal state | Display status | Meaning |
|---|---|---|
| UNPROBED | UNAVAILABLE (reason NOT_VERIFIED) | enabled by the user, probes not yet passed |
| READY | CONNECTED | probes passed |
| WARN | CONNECTED (limit-warning flag) | provider reports a soft limit |
| EXHAUSTED | RATE_LIMITED | limit rejected; wait for reset or backoff |
| NEEDS_LOGIN | AUTH_REQUIRED | login missing or expired; user signs in with the provider's own flow |
| FAULTED | ERROR | repeated unknown failures; cool-down then re-probe |
| DISABLED | UNAVAILABLE (reason POLICY or USER) | terms or workflow not permitted, or switched off (ALIGNED 2026-10-29: a terms status alone no longer disables a provider; POLICY remains for a provider with no officially supported sign-in route, M§4) |

Health score: a value 0..1 from recent success rate, latency and state; used for routing tie-breaks only.

Brain-provider terms used by Phases 7 and 8 (ALIGNED 2026-10-29; brain plan B5, B6, B12):

- terms chip: the terms status (ALLOWED, UNCLEAR, NOT_ALLOWED or UNAVAILABLE) of one provider on one vendor plan, from `trader_domain.brain_catalog.TERMS_REGISTER`, shown beside the provider's Enable switch; information, never a gate (AP-40 is void).
- official sign-in relay: the vendor's own login command run in a pseudo-terminal in the trader-brain container and relayed by the portal (`claude auth login`; agy's paste code from accounts.google.com); the program writes only the pasted code and refuses a password prompt or a host outside the allowed list.
- status probe: the CLI's own status command, read without spending quota (`claude auth status`, whose `authMethod` must be `claude.ai`); agy has none.
- canary: a two-field call answering {"ok": true, "echo": "<nonce>"}, run after sign-in, after a version change, after a quota reset, on the user's click or daily when idle; the only health check of agy.
- PREDICTION record: the journal record of one brain's forecast answer (`trader_domain.brain_records`); Phase 7 and Phase 8 acceptance asks for one router cycle with PREDICTION records from Claude, then Gemini.
- single repair: at most one repair call for a schema-breaking answer, carrying the exact validator message (brain plan C24); the runner itself never retries.
- abstention: a schema-breaking answer whose repair also fails counts as that brain's abstention for that round only; the brain stays in the discussion.
- seat fallback: the seat of an abstaining brain may pass to the next brain for the role, so the opportunity is not lost; no brain, Gemini included, ever decides alone, because the moderator decides after the debate rounds (readme-answers 2026-10-15).

`episode_outcome`: OK, WARN, EXHAUSTED, NEEDS_LOGIN, FAULT, INVALID_OUTPUT, TIMEOUT, LOCKDOWN_VIOLATION, CANCELLED. Exit code 0 is never proof of success (PRV-07).

### 2.6 Agent roles, lenses, cycle types

| Role id | Display name | Maps from | Default form | Tool group | Local model |
|---|---|---|---|---|---|
| SCREENER | Fast Screening AI | M§70 Fast Screening, M§8 fast classification, A§24 | A | ADV | yes (default) |
| MARKET_ANALYST | Market Analyst / Market AI | M§5, M§6; A§8 Market, Technical, Market Structure, Derivatives analysts | A | ADV | lenses yes, never sole |
| NEWS_ANALYST | News Analyst | A§8 News, Sentiment, On-chain analysts; M§12, M§74 | A | ADV | classification only |
| BULL_ANALYST | Bull Analyst | M§5, M§16 | A | ADV | no |
| BEAR_ANALYST | Bear Analyst | M§5, M§16 | A | ADV | no |
| RISK_ANALYST | Risk Analyst / Risk AI | M§5, M§6, M§16; A§8 Risk Analyst | A | ADV | no |
| EXECUTION_ANALYST | Execution Analyst | M§5; A§8 Order Book Analyst | A | ADV | yes with a measured conformance score |
| PORTFOLIO_ANALYST | Portfolio Analyst / Portfolio AI | M§6, M§86 | A | ADV | no |
| FINAL_DECISION | Final Decision AI (Master Trader) | M§5, M§6; A§8 Master Trader | T (A as fallback) | FD | never sole approver of an entry |
| POSITION_MANAGER | Position Manager | A§8; M§22, M§23 | T | PM | reduce-only |
| TRADE_REVIEWER | Trade Reviewer | A§8; M§29-M§32 | A | TR | yes |
| RESEARCH_ANALYST | Research Analyst | M§5, M§38; A§8 Strategy Analyst | A (T optional) | RA | lenses yes |
| RISK_GOVERNOR | Risk Governor | new, from UD-17 | T (A allowed, applied through the same audited operation) | RG | no |

The local-model column is the single definition of what Ollama may run; D-33 restates it word for word in prose. "Lenses yes" means the lens variants of that role (below) may run on the local model, and for MARKET_ANALYST never as the sole market analysis of an entry cycle; "classification only" (NEWS_ANALYST) means task types that label or classify items, and AI_PROVIDERS owns the task-type list; "reduce-only" means `can_increase_risk=false` (O-03).

Lenses (prompt and tool-profile variants of one role, not separate roles): MARKET_ANALYST: TECHNICAL, STRUCTURE, DERIVATIVES. NEWS_ANALYST: NEWS, SENTIMENT, ONCHAIN. EXECUTION_ANALYST: ORDERBOOK. RESEARCH_ANALYST: STRATEGY.

Cycle types: ENTRY, MANAGE, REVIEW, RESEARCH, GOVERN (1.3). Stance enum for advisor outputs (M§7): LONG, SHORT, HOLD (keep current exposure), NO_TRADE (abstain from new exposure), ABSTAIN (cannot judge from the evidence).

### 2.7 Regime names (M§14)

A regime is a vector, not one label, because the 21 names of M§14 describe different axes. `RegimeState` = {`primary`, `tags[]`, `trend`, `volatility`, `positioning`, `liquidity`, `event`, `calendar[]`, `confidence`, `classifier_version`, `as_of`}. Every trade stores the regime at entry and at exit. Definitions of the classifiers belong to MARKET_INTELLIGENCE.

| Axis | Codes |
|---|---|
| trend / structure | `STRONG_UPTREND`, `UPTREND`, `RANGE`, `BREAKOUT`, `DOWNTREND`, `STRONG_DOWNTREND` |
| volatility | `LOW_VOLATILITY`, `HIGH_VOLATILITY`, `CHAOTIC`, `PANIC` |
| positioning | `SHORT_SQUEEZE`, `LONG_SQUEEZE` |
| liquidity | `LIQUIDITY_EXPANSION`, `LIQUIDITY_CONTRACTION` |
| event | `NEWS`, `POST_NEWS` |
| calendar (tags only; used for stratification, never a trading window: UD-03) | `WEEKEND`, `SESSION_ASIA`, `SESSION_EUROPE`, `SESSION_US` |
| fallback | `UNKNOWN` when the data is insufficient to classify |

`primary` priority: PANIC, CHAOTIC, SHORT_SQUEEZE or LONG_SQUEEZE, NEWS or POST_NEWS, BREAKOUT, trend labels, volatility labels, liquidity labels, UNKNOWN. An optional session filter exists as configuration, OFF by default (UD-03; keys and semantics in MI-W8, rows in 2.14).

### 2.8 Decision types, stances, exit reasons

| `DecisionType` | Meaning | Spec forms that map to it (do not use) | Tool |
|---|---|---|---|
| NO_TRADE | explicit decision not to add exposure, with reason codes; may attach a watch | WAIT, SKIP | none (`create_watch` optional) |
| ENTER_LONG, ENTER_SHORT | open new exposure | BUY, SELL (order sides), EXECUTE_TRADE (the act of submitting an intent, M§58) | `submit_order` |
| ADD | increase an open trade | | `submit_order` |
| REDUCE | reduce an open trade by a fraction below 1 | PARTIAL CLOSE | `close_position` |
| CLOSE | close the whole trade | | `close_position` |
| MOVE_PROTECTION | change stop, take-profit or trailing | MODIFY | `modify_protection` |
| HOLD | keep exposure unchanged, with reasons | | none |
| CANCEL_ORDER | cancel a working order | CANCEL | `cancel_order` |
| REPLACE_ORDER | change price or quantity of a working LIMIT order | modify order | `replace_order` |

`TradeIntent.action` is one of ENTER_LONG, ENTER_SHORT, ADD, REDUCE, CLOSE, MOVE_PROTECTION, CANCEL_ORDER, REPLACE_ORDER.

`ExitReason`, group A (chosen by the AI, M§23 verbatim): `THESIS_INVALIDATED`, `REGIME_CHANGE`, `TARGET_REACHED`, `MOMENTUM_EXHAUSTION`, `REVERSAL`, `RISK_INCREASE`, `LIQUIDITY_CHANGE`, `BETTER_OPPORTUNITY`, `PORTFOLIO_RISK`, `EMERGENCY`. Group B (system or policy origin): `STOP_LOSS_HIT`, `TAKE_PROFIT_HIT`, `TRAILING_STOP_HIT`, `LIQUIDATION`, `ADL`, `WIND_DOWN` (after STOP LIVE), `AI_OUTAGE_POLICY`, `PROTECTION_UNVERIFIABLE`, `STAGE_DEMOTION` (the demoted version's trades flattened by `Guard`, EX-72), `ACCOUNT_BREACH` (`Guard` flattened after the daily, weekly or drawdown limit was breached and `breach_grace_s` ran out, RK-91, EX-71), `EXTERNAL_CLOSE` (the position was closed outside the system and found by reconciliation).

Phase 10 OP3 appends these code-executed group B reasons without changing group A:
`TIME_STOP_HIT` (MOMENTUM_EXHAUSTION), `PLAN_INVALIDATED` (THESIS_INVALIDATED),
`FUNDING_AVOIDANCE` (RISK_INCREASE), `CLUSTER_DRIFT_REDUCE` (PORTFOLIO_RISK),
`TRADFI_SESSION_CLOSE` (LIQUIDITY_CHANGE), and `BTC_SHOCK_TIGHTEN` (RISK_INCREASE).
The last is recorded only for a stop move and is never a close reason. Names and mappings
are fixed here; OP3/OP16 implementation still requires its tests.

### 2.9 Loss-cause codes (M§29, verbatim) and classification

`BAD_ENTRY`, `BAD_EXIT`, `WRONG_REGIME`, `FALSE_BREAKOUT`, `LIQUIDITY_TRAP`, `TREND_REVERSAL`, `INSUFFICIENT_CONFIRMATION`, `OVERTRADING`, `LATE_ENTRY`, `EARLY_EXIT`, `STOP_TOO_TIGHT`, `STOP_TOO_WIDE`, `BAD_POSITION_SIZE`, `EXCESSIVE_LEVERAGE`, `SLIPPAGE`, `NEWS`, `ABNORMAL_VOLATILITY`, `DATA_QUALITY`, `EXECUTION_FAILURE`, `AI_REASONING_ERROR`, `RISK_ERROR`, `NORMAL_LOSS`, `UNKNOWN`. Each autopsy stores `loss_class` (`BAD_LOSS` = preventable mistake, `GOOD_LOSS` = reasonable thesis and controlled risk), one `primary_cause` and `secondary_causes[]`. Winning-trade autopsies (M§30) reuse the same record shape with `outcome=WIN` and free structured fields, not loss codes.

### 2.10 Events (union of M§61 and A§26)

Style: `UPPER_SNAKE`. Alias column = the specification form; the canonical name is used everywhere. Envelope: `event_id` (`evt_`), `type`, `ts_utc_ns`, `producer`, `book` (where relevant), `symbol`, `refs` (ids), `payload`, `schema_version`. Significant events are written to the durable outbox before dispatch. "Wakes AI": `-` never; `C` conditionally through Trigger rules; a cycle type means it starts that cycle.

| Event | Alias | Producer | Consumers | Wakes AI |
|---|---|---|---|---|
| `MARKET_UPDATE` | MarketUpdate; A§26 | MarketData | Intel, OppEngine, Guard, Dash | - (aggregated, throttled) |
| `CANDLE_CLOSED` | A§25 new candle | MarketData | Intel, OppEngine, Trigger | C |
| `BREAKOUT_DETECTED` | A§26 | Intel | OppEngine, Trigger | C |
| `VOLATILITY_SPIKE` | A§26 | Intel | Trigger, Guard | C |
| `BOOK_ANOMALY` | | Intel | Trigger, Guard, Dash | C (active and held symbols only; kinds SPREAD_WIDENING, DEPTH_COLLAPSE, IMBALANCE_EXTREME, WALL_APPEARED, WALL_REMOVED, MI-DET09; "book" here is the exchange order book, not the ledger `book`) |
| `FUNDING_CHANGED` | A§25 | MarketData | Intel, Trigger | C |
| `OPEN_INTEREST_CHANGED` | A§25 | MarketData | Intel, Trigger | C (polled; no OI stream found, BX §13) |
| `LIQUIDATION_BURST` | | MarketData | Intel, Trigger | C (the stream is a sample, BX §13) |
| `REGIME_CHANGED` | M§39 | Intel | Trigger, Learn, Dash | C |
| `NEWS_EVENT` | A§26 | Intel | Trigger, Evidence | C (source, timestamp, reliability; unverified rumours never trigger a trade, M§74) |
| `DATA_STALE`, `DATA_RECOVERED` | | MarketData | Sys | - |
| `OPPORTUNITY_DETECTED` | OpportunityDetected | OppEngine | Trigger, Scheduler, Dash | ENTRY |
| `WATCH_TRIGGERED` | | Trigger | Scheduler | the watch's cycle type |
| `SCAN_DUE` | A§39 | Trigger | Scheduler | ENTRY (coarse scheduled scan; the AI may then find an opportunity the deterministic scanner did not) |
| `MANAGE_DUE` | | Trigger | Scheduler | MANAGE (periodic review of open trades) |
| `STATE_REFRESH` | | Scheduler (synthesised wake, not an exchange event) | Scheduler, Dash | MANAGE (the single wake that replaces the stale backlog after RECOVERING or a provider outage, 1.3; it is the evidence of the first MANAGE wake after a pause, RECONCILIATION) |
| `AI_ANALYSIS_REQUESTED` | AIAnalysisRequested | Scheduler | Gateway, Audit, Dash | - |
| `AI_ANALYSIS_COMPLETED` | AIAnalysisCompleted | Gateway | Scheduler, ProvPerf, Learn, Audit, Dash | - |
| `EPISODE_FAILED` | | Gateway | ProvMgr, Scheduler, Audit | - |
| `PROVIDER_STATE_CHANGED` | | ProvMgr | Sys, Router, Budget, Notify, Dash | - |
| `DECISION_RECORDED` | M§63 | ToolGateway | Learn, ProvPerf, Dash, Audit | - |
| `TRADE_INTENT_CREATED` | | ToolGateway | RiskEngine, Audit | - |
| `RISK_CHECK_REQUESTED` | RiskCheckRequested | ToolGateway, ExecEngine | RiskEngine | - |
| `TRADE_APPROVED` | TradeApproved | RiskEngine | ExecEngine, Audit, Dash | - (may carry a clipped size and the limit-set version) |
| `TRADE_REJECTED` | TradeRejected | RiskEngine | ToolGateway, Learn, Dash, Audit | - (answered synchronously inside the AI session) |
| `LIMITS_CHANGED` | | RiskEngine (on `set_risk_limits`) | Sys, Dash, Notify, Audit | - |
| `POLICY_CHANGED` | | Promo (on `set_promotion_policy`) | Dash, Notify, Audit | - |
| `LIMIT_BREACHED` | | RiskEngine | Guard, Scheduler, Notify, Dash, Audit | MANAGE at P1, and GOVERN may be woken (the daily or weekly loss limit latched entries, or the drawdown limit is exceeded: RK-90, RK-L13, EX-71; carries `book`, `limit_key`, `limit_set_version` and the `account_breach_action` and `breach_grace_s` in force, EX-71) |
| `LIMIT_BREACH_CLEARED` | | RiskEngine | Guard, Sys, Notify, Dash, Audit | - (the breach ended: the latch reached its boundary or the measure is back inside the limit; loosening the limit does not clear a latch, RK-28) |
| `LIMIT_LOCK_RELEASED` | | RiskEngine | Sys, Notify, Dash, Audit | - (the loss-event lock of RK-28 ended: audit row first, then the authored values of the held limit keys apply) |
| `ORDER_SUBMITTED` | OrderSubmitted | ExecEngine | OMS, Recon, Audit | - |
| `ORDER_PARTIAL_FILL` | OrderPartiallyFilled; A§26 | Adapter, OMS | OMS, Guard, Learn, Trigger, Dash | MANAGE |
| `ORDER_FILLED` | OrderFilled; A§26 | Adapter, OMS | OMS, Guard, Learn, Trigger, Dash | MANAGE |
| `ORDER_CANCELED` | OrderCancelled | Adapter, OMS | OMS, Trigger | C |
| `ORDER_REJECTED` | A§26 | ExecEngine, Adapter | OMS, Learn, Trigger, Dash | C |
| `ORDER_EXPIRED` | | Adapter | OMS | - |
| `ORDER_OUTCOME_UNKNOWN` | | ExecEngine | Recon, Sys | - (resolved internally, P0) |
| `PROTECTION_PLACED` | | ExecEngine | OMS, Recon | - |
| `PROTECTION_VERIFIED` | | Recon, Guard | OMS, Dash | - |
| `PROTECTION_MISSING` | | Guard, Recon | Sys, ExecEngine, Notify, Trigger | MANAGE at P0 |
| `STOP_TRIGGERED` | A§26 | Adapter (algo `TRIGGERING` or `TRIGGERED`) | OMS, Trigger, Learn | MANAGE |
| `POSITION_OPENED` | PositionOpened; A§26 | OMS | Guard, Portfolio, Learn, Trigger, Dash | C |
| `POSITION_UPDATED` | PositionUpdated; A§26 POSITION_CHANGED | OMS | Guard, Portfolio, Learn, Trigger, Dash | C |
| `POSITION_CLOSED` | PositionClosed; A§26 | OMS | Guard, Portfolio, Learn, Trigger, Dash | C |
| `TRADE_COMPLETED` | TradeCompleted | OMS | Learn, Promo, ProvPerf, Dash | REVIEW |
| `RECONCILIATION_STARTED`, `RECONCILIATION_COMPLETED` | | Recon | Sys, Scheduler | - |
| `RECONCILIATION_FAILED` | A§26 | Recon | Sys, Notify | C at P0 |
| `SYMBOL_FROZEN`, `SYMBOL_UNFROZEN` | | Recon, ExecEngine | Sys, ToolGateway, Dash | - |
| `SYSTEM_STATE_CHANGED` | | Sys | all | - |
| `CEILING_CHANGED` | | Sys | Promo, Dash | - |
| `LIVE_AUTHORIZED`, `LIVE_STOPPED` | | Sys (from AdminApi) | Promo, ExecEngine, Notify, Dash | `LIVE_STOPPED`: MANAGE (wind-down) |
| `EMERGENCY_TRIGGERED` | | Sys | ExecEngine, Guard, Notify | - |
| `EXCHANGE_DISCONNECTED`, `EXCHANGE_RECONNECTED` | A§26 | Adapter | Sys, Recon | - |
| `ACCOUNT_ALERT` | | Adapter | Sys, Notify | - (withdrawal events, restrictions) |
| `SECURITY_EVENT` | | the enforcing component: `ToolGateway`, `Gateway`, `AdminApi`, `Audit`, `Vault`, `Sys` | Notify, Audit, Dash | - (fields severity, kind, refs; the single event type for every security finding, for example lockdown or class violation, denied-call abort, secret hit, step-up lockout (NOT_APPLICABLE: no second factor), foreign Origin or Host, unexpected pipe client, non-loopback listener, withdrawal permission, audit or limit-set break; the kind list is owned by SECURITY 14.1) |
| `CLOCK_SKEW_ALARM`, `POWER_GAP_DETECTED` | | Power | Sys, Recon | - |
| `DB_INTEGRITY_ALARM` | | Store, Audit | Sys, Notify | - |
| `LEARNING_EVENT` | LearningEvent | Learn | LabCtl, ProvPerf, Scheduler, Dash | - except kind DRIFT_SUSPECTED: RESEARCH (kinds: AUTOPSY_COMPLETED, LESSON_RECORDED, PATTERN_UPDATED, MISSED_OPPORTUNITY_LOGGED, DRIFT_SUSPECTED, LABELS_READY; `LABELS_READY` tells `ProvPerf` that outcome labels (`lbl_`) exist) |
| `STRATEGY_EVALUATION` | StrategyEvaluation | LabCtl, Promo | Promo, Dash | C (RESEARCH) |
| `STAGE_PROMOTED`, `STAGE_DEMOTED` | | Promo | Sys, Guard, Notify, Dash, Audit | demotion: C (GOVERN); `STAGE_DEMOTED` carries `strategy_version_id`, `book`, `open_positions_policy` and `flatten_after_s` (EX-72) |
| `REPORT_READY` | | Learn | Dash, Notify | - |

Sources of the Binance-origin events are in binance.md §15.4 (for example `STOP_TRIGGERED` from `ALGO_UPDATE`, positions from `ACCOUNT_UPDATE` confirmed by `positionRisk`).

Phase 10 OP3 appends the outbox event names `SURGE_DETECTED`, `SHORTLIST_CHANGED`,
`PLAN_CREATED`, `PLAN_ARMED`, `PLAN_TRIGGERED`, `PLAN_EXPIRED`, `PLAN_INVALIDATED`,
`ARMING_CHANGED`, `FAST_BUDGET_EXHAUSTED` and `MANAGE_ACTION`. Existing
`OPPORTUNITY_DETECTED` and `REGIME_CHANGED` keep their names. Producer/consumer wiring
belongs to OP3 and OP11-OP17; declaring a name is not a delivery proof.

### 2.11 Order, position and intent states

Order states (internal, lean). Only `OMS` writes them, from three evidence sources: REST responses, user-stream events, reconciliation reads; on conflict the exchange read wins (INV-09). Attributes outside the state: `kind` (ORDER or ALGO), `origin` (ENTRY, ADD, REDUCE, CLOSE, STOP, TAKE_PROFIT, TRAILING, REPLACE, EMERGENCY, BACKSTOP, BREACH, DEMOTION, ALGO_TRIGGER; BREACH and DEMOTION are `Guard` reduce-only closes, EX 8.1), `book`, `pending_op` (NONE, CANCEL, AMEND), `terminal_unfilled_quantity`, raw `exchange_status`.

```mermaid
stateDiagram-v2
  [*] --> CREATED
  CREATED --> SENT: journaled then sent
  CREATED --> REJECTED: local validation
  SENT --> ACKED: accepted
  SENT --> REJECTED: definitive reject
  SENT --> UNKNOWN: indeterminate or unknown enum value
  SENT --> PARTIALLY_FILLED: stream fill first
  SENT --> FILLED: stream fill first
  SENT --> CANCELED: stream first
  SENT --> EXPIRED: stream first
  UNKNOWN --> ACKED: resolved
  UNKNOWN --> PARTIALLY_FILLED: resolved
  UNKNOWN --> FILLED: resolved
  UNKNOWN --> CANCELED: resolved
  UNKNOWN --> EXPIRED: resolved
  UNKNOWN --> REJECTED: resolved
  UNKNOWN --> ABSENT: absent after settle window
  UNKNOWN --> UNKNOWN: still unresolved
  ACKED --> UNKNOWN: unknown enum value
  PARTIALLY_FILLED --> UNKNOWN: unknown enum value
  TRIGGERED --> UNKNOWN: unknown enum value
  ACKED --> PARTIALLY_FILLED: fill
  ACKED --> FILLED: fill
  ACKED --> CANCELED: cancel
  ACKED --> EXPIRED: expiry
  ACKED --> TRIGGERED: algo trigger
  ACKED --> REJECTED: algo rejected at trigger
  PARTIALLY_FILLED --> PARTIALLY_FILLED: more fills
  PARTIALLY_FILLED --> FILLED: fill
  PARTIALLY_FILLED --> CANCELED: cancel
  PARTIALLY_FILLED --> EXPIRED: expiry
  TRIGGERED --> FILLED: engine order result
  TRIGGERED --> CANCELED: engine order result
  TRIGGERED --> EXPIRED: engine order result
  TRIGGERED --> REJECTED: engine order result
  FILLED --> [*]
  CANCELED --> [*]
  EXPIRED --> [*]
  REJECTED --> [*]
  ABSENT --> [*]
```

Terminal states: FILLED, CANCELED, EXPIRED, REJECTED, ABSENT. `ABSENT` means the order was not found anywhere after the settle window and all cross-checks (stream cache, query by client id, open orders, open algo orders, positions, recent orders: BX §7.3 `ABSENT_UNCONFIRMED`); it is strong evidence, not proof, because REST can lag. It is reported to the AI and never auto-resent: the intent ends FAILED and any new attempt is a new decision with a new client id. A CANCELED or EXPIRED order with executed quantity above zero is a terminal partial and records `terminal_unfilled_quantity` and the expiry reason (BX-LIF-05, BX-LIF-06). An event contradicting a terminal state is recorded as a mismatch incident for `Recon`. `TRIGGERED` exists for algo orders only. Every non-terminal state that has exchange evidence (SENT, ACKED, PARTIALLY_FILLED, TRIGGERED) can move to UNKNOWN when the exchange reports a value outside the mapping table below (BX-DC-18; EXECUTION EX-OT-14), and UNKNOWN is left only by reading the order by id. CREATED has no exchange evidence, so it has no such edge: a crash before the SENT commit ends it REJECTED with `outcome_class` NOT_SENT.

Exchange status mapping:

| Source | Exchange value | Internal state |
|---|---|---|
| Order (REST, stream) | `NEW` | ACKED |
| | `PARTIALLY_FILLED` | PARTIALLY_FILLED |
| | `FILLED` | FILLED |
| | `CANCELED` | CANCELED |
| | `EXPIRED`, `EXPIRED_IN_MATCH` | EXPIRED (reason stored) |
| | `REJECTED` (REST only; semantics REQUIRES_VERIFICATION, BX-LIF-01) | REJECTED |
| Algo order (`ALGO_UPDATE`, REST) | `NEW` | ACKED |
| | `TRIGGERING`, `TRIGGERED` | TRIGGERED |
| | `FINISHED` | the result of the engine order once known (FILLED, CANCELED, EXPIRED); TRIGGERED until then |
| | `CANCELED`, `EXPIRED`, `REJECTED` | CANCELED, EXPIRED, REJECTED |
| any | an unknown enum value | UNKNOWN, never success (BX-DC-18) |

Trade (position lifecycle) states:

```mermaid
stateDiagram-v2
  [*] --> PENDING_ENTRY
  PENDING_ENTRY --> OPENING: first fill
  PENDING_ENTRY --> CLOSED: entry canceled with no fill
  OPENING --> OPEN_PROTECTED: protection verified
  OPENING --> OPEN_UNPROTECTED: verify deadline missed
  OPEN_UNPROTECTED --> OPEN_PROTECTED: protection placed and verified
  OPEN_UNPROTECTED --> CLOSING: emergency reduce only close
  OPEN_PROTECTED --> OPEN_UNPROTECTED: protection lost or unverifiable
  OPEN_PROTECTED --> ADJUSTING: add reduce or protection change
  ADJUSTING --> OPEN_PROTECTED: verified
  ADJUSTING --> OPEN_UNPROTECTED: verify failed
  OPEN_PROTECTED --> CLOSING: close decision or stop trigger
  CLOSING --> CLOSED: flat verified
  CLOSING --> OPEN_PROTECTED: close canceled
  OPEN_PROTECTED --> UNKNOWN: state cannot be established
  OPEN_UNPROTECTED --> UNKNOWN: state cannot be established
  UNKNOWN --> OPEN_PROTECTED: resolved protected
  UNKNOWN --> OPEN_UNPROTECTED: resolved unprotected
  UNKNOWN --> CLOSED: resolved flat
  CLOSED --> [*]
```

`OPEN_UNPROTECTED` is an alarm state with a deadline (`protect.verify_deadline_ms`); leaving it by anything other than verified protection or an emergency reduce-only close is illegal (INV-01). `CLOSED` queues a REVIEW cycle (`TRADE_COMPLETED`).

Trade Intent states: `RECEIVED` (created in `ToolGateway`), `REJECTED` (Risk Engine or gate, with reason codes), `APPROVED` (possibly clipped, with the limit-set version), `DISPATCHED` (orders created, journaled), `COMPLETED`, `FAILED`, `EXPIRED` (not dispatched within `exec.intent.ttl_s`). Terminal: REJECTED, COMPLETED, FAILED, EXPIRED. An identical resubmission (same `ti_` id) returns the existing state and never creates a second intent (INV-07). After a terminal REJECTED or EXPIRED the AI may submit a revision (`revision` +1, `revision_of`, and the `revision_decision_id` returned with the REJECTED or EXPIRED result, TOOLS 5.3), at most `exec.intent.max_revisions`; APPROVED, DISPATCHED and later states are immutable.

### 2.12 Reason codes, tool statuses, outcome classes

Codes have the form `DOMAIN.CODE`. A `reason_codes[]` list may mix domains. The sets are closed and append-only; codes are never renamed; the AI-facing wording of each code is fixed in TOOLS.md. Exchange error text and raw HTTP codes never reach the AI as control flow (BX-DC-01); they stay in the internal record.

No-trade conditions `NTC.*` (scope G = global, S = symbol, V = one venue; they feed the entry gate and are cleared by the stated rule):

| Code | Scope | Raised by | Cleared when |
|---|---|---|---|
| `NTC.STALE_MARKET_DATA` | S | MarketData | fresh data within `data.max_age_ms` |
| `NTC.INVALID_PRICE` | S | MarketData | price passes sanity checks |
| `NTC.MISSING_ORDER_BOOK` | S | MarketData | book rebuilt by the official procedure (BX §13) |
| `NTC.ABNORMAL_LATENCY` | G | Adapter | latency below threshold |
| `NTC.EXCHANGE_INCONSISTENT` | G | Adapter, Recon | REST and stream agree after the settle window |
| `NTC.EXCHANGE_DEGRADED` | G | Adapter | error rates normal; account or symbol restriction lifted (`apiTradingStatus`) |
| `NTC.NETWORK_DOWN` | G | Adapter | connectivity restored and reconciled |
| `NTC.RECONCILIATION_PENDING` | G or S | Recon | reconciliation complete |
| `NTC.RECONCILIATION_FAILED` | G | Recon | resolved |
| `NTC.UNKNOWN_POSITION_STATE` | S | Recon | state established |
| `NTC.MISSING_PROTECTION` | S | Guard | protection placed and verified |
| `NTC.SYMBOL_FROZEN` | S | Recon | outcome resolved |
| `NTC.SYMBOL_REDUCE_ONLY` | S | Adapter | restriction lifted |
| `NTC.HIGH_SPREAD`, `NTC.INSUFFICIENT_LIQUIDITY`, `NTC.EXCESSIVE_SLIPPAGE` | S | Intel, ExecEngine | back within thresholds |
| `NTC.CLOCK_SKEW` | G | Power | offset below `time.offset_alarm_ms` |
| `NTC.POWER_ON_BATTERY` | G (LIVE book) | Power | AC restored |
| `NTC.POWER_GAP_RESYNC` | G | Power | resume protocol complete |
| `NTC.DB_CORRUPTION` | G | Store | restored and verified |
| `NTC.AUDIT_UNWRITABLE` | G | Audit | writable again |
| `NTC.PREFLIGHT_FAILED` | G | Sys | preflight passes |
| `NTC.WITHDRAWAL_PERMISSION_DETECTED` | G | Adapter, Sys | permission removed at the exchange and confirmed with `ctl resolve` |
| `NTC.AI_UNAVAILABLE` | G | ProvMgr | AAL is AI_SINGLE or better |
| `NTC.MALFORMED_AI_RESPONSE` | cycle | Gateway | next valid cycle |
| `NTC.NO_LIMIT_SET` | G (books from PAPER up) | RiskEngine | the AI authors a `RiskLimitSet` |
| `NTC.NO_STRATEGY_ELIGIBLE` | G | Promo | a version is eligible for the book |
| `NTC.LIVE_NOT_AUTHORIZED`, `NTC.STOP_LIVE_ACTIVE` | G (LIVE book) | Sys | GO LIVE |
| `NTC.EMERGENCY_ACTIVE` | G | Sys | procedure complete |
| `NTC.SELF_PAUSE` | G | ToolGateway | the AI pause expires (`ai.pause.max_s`) |
| `NTC.VENUE_STATE_UNKNOWN` | V | VenueSupervisor | the venue's reads answer again and its reconciliation is clean (multi-venue task MV1) |
| `NTC.GUARD_UNAVAILABLE` | V | RiskEngine | a fresh guard snapshot is available (Phase 4 plan amendment 8; kind R) |
| `NTC.GUARD_BLOCKED` | V | RiskEngine | the guard's entry block is released (Phase 4 plan amendment 8; kind R) |
| `NTC.SETTLEMENT_FX_UNKNOWN` | V | RiskEngine | the USDT price in USD is fresh again; entries on USD-settled venues and new mixed USD/USDT two-leg plans wait meanwhile (Kraken plan KR1, P4 amendment 10; kind R) |
| `NTC.SETTLEMENT_BASIS_TWO_LEG` | G | RiskEngine | the held basis state clears to OK, one level at a time after `risk.inv.settlement.clear_s` below half the level's limit; new mixed USD/USDT plans wait meanwhile (Kraken plan KR1; kind R) |

Other domains (kind: R reject, C clip, I information):

| Domain | Codes |
|---|---|
| `RISK` | `LIMIT_LEVERAGE` (R/C), `LIMIT_POSITION_NOTIONAL` (R/C), `LIMIT_ACCOUNT_EXPOSURE` (R/C), `LIMIT_RISK_PER_TRADE` (R/C), `LIMIT_DAILY_LOSS` (R), `LIMIT_WEEKLY_LOSS` (R), `LIMIT_DRAWDOWN` (R), `LIMIT_OPEN_POSITIONS` (R), `LIMIT_CORRELATION` (R/C), `LIMIT_LIQUIDATION_BUFFER` (R), `LIMIT_SYMBOL_CAP` (R/C), `LIMIT_OPEN_RISK` (R/C, RK-L06), `LIMIT_STAGE_ALLOCATION` (R/C), `LIMIT_AAL_MULTIPLIER` (C), `INSUFFICIENT_MARGIN` (R/C, margin step of the clip chain, RK-S7), `POSITION_CONFLICT` (R, an ENTER on a symbol that already has an open trade or a working entry), `STOP_LOOSENING_REFUSED` (R, `exec.stop.loosen_policy=REFUSE`), `STOP_ALREADY_CROSSED` (R, the mark has already crossed the requested stop; use `close_position`), `NO_STOP` (R), `STOP_WRONG_SIDE` (R), `STOP_BEYOND_LIQUIDATION` (R), `REDUCE_ONLY_REQUIRED` (R), `SYMBOL_NOT_ACTIVE` (R), `SIZE_BELOW_MINIMUM` (R), `SIZE_CLIPPED` (I), `INV_NO_MARTINGALE` (R/C), `INV_LOSS_CHASING` (R/C), `DUPLICATE_INTENT` (I, returns the existing intent), `STALE_INTENT` (R), `CALC_FAILURE` (R, fail-safe), `SYMBOL_LOCKED_MANUAL` (R, a manual trade locks the instrument or underlying under the configured manual lock scope) |
| `PROMO` (verdict reasons recorded by `Promo` on a `PromotionRecord`; kind I; criterion-level failures are recorded as named criteria in the record, not as codes) | `DWELL_NOT_MET` (HOLD: the minimum dwell at the stage or the post-demotion cooldown is not met). Further codes are requested through the owner document and appended here |
| `MODE` | `STAGE_NOT_ELIGIBLE`, `BOOK_DISABLED`, `WIND_DOWN_REDUCE_ONLY` (R), `RECORDED_ONLY` (I), `OFFLINE_RUNG` |
| `TOOL` | `NOT_ALLOWED_FOR_ROLE`, `INVALID_ARGUMENT`, `SCHEMA_VIOLATION`, `CALL_BUDGET_EXHAUSTED`, `EPISODE_EXPIRED`, `DEADLINE_EXCEEDED`, `NOT_FOUND`, `STALE_ARGUMENT_REF`, `DATA_UNAVAILABLE`, `LEASE_NOT_HELD` (a write without the per-symbol write lease of the episode, AI_AGENT W-04), `UNVERIFIED_ONLY_BASIS` (an ENTER_* whose news evidence is all SINGLE_SOURCE or UNVERIFIED_RUMOR, MI-N3; technical or derivatives evidence may stand alone), `SYMBOL_NOT_ADMISSIBLE` (`set_active_universe`: no requested addition is admissible now, so nothing changed; refused additions are listed per symbol with a reason, MI-U5) |
| `EXCH` | `REJECTED_FILTER` (R), `REJECTED_MARGIN` (R), `REJECTED_REDUCE_ONLY` (R), `REJECTED_OTHER` (R), `RETRYABLE_FAILURE` (R), `RATE_LIMITED` (R), `AUTH_OR_CLOCK` (R), `STATE_CONFLICT` (R), `INDETERMINATE` (R), `SYMBOL_RESTRICTED` (R), `ACCOUNT_RESTRICTED` (R), `GATE_REFUSED` (R, categorical safe-box refusal; the native guard code is retained separately) |
| `AGENT` (no-trade and caution rationales written by the AI) | `NO_EDGE`, `INSUFFICIENT_EVIDENCE`, `WAIT_FOR_TRIGGER`, `DISAGREEMENT_HIGH`, `RISK_ANALYST_OBJECTION`, `BETTER_ALTERNATIVE`, `REVENGE_RISK_DETECTED`, `OVERCONFIDENCE_SUSPECTED`, `THESIS_UNCLEAR`, `EXPOSURE_CONCENTRATION`, `POOR_EXECUTION_CONDITIONS`, `STALE_CONTEXT` |
| `PROV` | `UNAVAILABLE`, `AUTH_REQUIRED`, `RATE_LIMITED`, `FAULT`, `INVALID_OUTPUT`, `UNGROUNDED_OUTPUT`, `TIMEOUT`, `LOCKDOWN_VIOLATION`, `TERMS_BLOCKED`, `MODEL_NOT_FOUND`, `VERSION_BELOW_MINIMUM`, `BUDGET_DENIED` (`Budget.admit` could not reserve the whole required episode set of a cycle plan against every window of every chosen provider, AP-34) |
| `SYS` | `INTERNAL_FAULT`, `CONFIG_INVALID`, `CLASS_VIOLATION` (an AI tried to write a class H or C key), `AUDIT_WRITE_FAILED`, `POLICY_INCOMPLETE`, `EVIDENCE_REQUIRED` (a governance write without the mandatory rationale and evidence reference, or a loosening without a code-written evidence record of a matching class: D-09, SECURITY 6.3), `GOVERNANCE_RATE_LIMITED` (a loosening within `sec.gov.loosen_min_interval_s` of the previous one on the same target: SECURITY 6.3), `GOVERNANCE_NOT_CONFIRMED` (the confirming RISK_GOVERNOR episode did not confirm every changed key; nothing is applied: SECURITY 6.3) |

Phase 5 E1 append-only vocabulary (AMENDMENT 5): the new catalogue entries are all kind R. The existing no-trade names `NTC.MISSING_PROTECTION`, `NTC.SYMBOL_FROZEN`, `NTC.STOP_LIVE_ACTIVE`, `NTC.EMERGENCY_ACTIVE` and `NTC.EXCESSIVE_SLIPPAGE` now have catalogue values; `NTC.ABNORMAL_LATENCY` and `RISK.STOP_ALREADY_CROSSED` retain their existing values and positions. The guard integration adds `NTC.GATE_DOWN` (the gate is unavailable), `NTC.SAFEBOX_KEY_MISSING` (the required safe-box key is unavailable), `NTC.GUARD_BACKSTOP` (reconciliation adopts an sbox-confirmed guard-role order or fill under AMENDMENT 5 E3) and `NTC.RELAY_PATH` (the relay-path status named by AMENDMENT 5 E1; its producer remains later integration). Adding vocabulary does not implement its producers or authorize a send. `EXCH.GATE_REFUSED` retains the actual categorical guard refusal separately; a race refusal retains its kind and wait and does not count as a categorical disagreement. The Phase 4 engine still does not emit `RISK.STOP_LOOSENING_REFUSED`; the Phase 5 order manager owns its later producer. The appended catalogue and the Phase 4 engine's emitted subset are distinct.

Risk engine codes (Phase 4, task R2, 2026-10-15). The risk engine's closed set is `trader_domain.risk_codes.RiskCode`, in catalogue order: the no-trade conditions `NTC.STALE_MARKET_DATA`, `NTC.INVALID_PRICE`, `NTC.MISSING_ORDER_BOOK` and `NTC.ABNORMAL_LATENCY` (their values come from `NoTradeCode`, the market-data definition), `NTC.EXCHANGE_INCONSISTENT`, `NTC.EXCHANGE_DEGRADED`, `NTC.NETWORK_DOWN`, `NTC.RECONCILIATION_PENDING`, `NTC.RECONCILIATION_FAILED`, `NTC.UNKNOWN_POSITION_STATE`, `NTC.SYMBOL_REDUCE_ONLY`, `NTC.CLOCK_SKEW`, `NTC.DB_CORRUPTION`, `NTC.AUDIT_UNWRITABLE`, `NTC.WITHDRAWAL_PERMISSION_DETECTED`, `NTC.AI_UNAVAILABLE`, `NTC.MALFORMED_AI_RESPONSE` and `NTC.LIVE_NOT_AUTHORIZED` (all kind R), the `RISK` codes of the row above, the Phase 4 codes of the table below, then `MODE.STAGE_NOT_ELIGIBLE`, `MODE.BOOK_DISABLED`, `SYS.INTERNAL_FAULT`, `SYS.CONFIG_INVALID`, `SYS.CLASS_VIOLATION` and `SYS.AUDIT_WRITE_FAILED` (all kind R). Not given by the Phase 4 engine: `RISK.LIMIT_WEEKLY_LOSS` and `RISK.LIMIT_SYMBOL_CAP` (no weekly loss and no per-symbol cap in Phase 4, plan decision D-09), `RISK.LIMIT_AAL_MULTIPLIER` (the AAL factor has no producer yet, D-08). The verdicts are `APPROVED`, `APPROVED_CLIPPED` (smaller than requested: `RISK.SIZE_CLIPPED` plus the binding code of kind C) and `REJECTED` (plan decision D-03; REDUCED is not a verdict). Every code has one fixed sentence that carries no value. The set is append-only: a later phase adds its codes at the end.

| Code | Kind | Meaning |
|---|---|---|
| `RISK.LIMIT_CVAR` | R/C | the portfolio CVaR cap `risk.limits.max_portfolio_cvar_fraction` |
| `RISK.LIMIT_STRESS_LOSS` | R/C | the stress-loss caps, per position and in total (`risk.limits.max_position_stress_fraction`, `risk.limits.max_stress_loss_fraction`) |
| `RISK.LIMIT_FAMILY` | R/C | the risk cap of the contract family (`risk.limits.family.<family>.max_risk_fraction`) |
| `RISK.LIMIT_SECTOR` | R/C | the sector risk cap `risk.limits.max_sector_risk_fraction` |
| `RISK.LIMIT_UNDERLYING` | R/C | the notional cap of one underlying across the families `risk.limits.max_underlying_notional_fraction` |
| `RISK.LIMIT_MARGIN_BUDGET` | R/C | the margin budget `risk.limits.max_margin_fraction` |
| `RISK.LIMIT_LOSS_VELOCITY` | R | the loss-velocity trip `risk.limits.loss_velocity_fraction` |
| `RISK.LIMIT_CONSECUTIVE_LOSSES` | R | the consecutive-losses trip `risk.limits.max_consecutive_losses` |
| `RISK.STOP_TOO_TIGHT` | R | the stop is nearer than the ATR and round-trip cost floors |
| `RISK.STATS_UNAVAILABLE` | R | no usable volatility or correlation statistic for the candidate or a held symbol |
| `RISK.KELLY_NO_EDGE` | R in LIVE, I in the other books | no proven edge: a LIVE entry is rejected, BACKTEST, SIMULATION and PAPER size at the probe fraction |
| `RISK.KILL_SWITCH_ACTIVE` | R | a trip engaged the kill switch (the trip id in the detail, the trip's own code beside it, decision D-25) |
| `RISK.DELIVERY_TOO_CLOSE` | R | a delivery contract within `risk.limits.min_time_to_delivery_s` of delivery |
| `RISK.SESSION_CLOSED` | R | a TradFi underlying closed, unknown or within `risk.limits.tradfi_pre_close_cutoff_s` of its close |
| `RISK.FAMILY_NOT_ALLOWED` | R | a family outside `risk.limits.allowed_families` (an UNKNOWN family included) |
| `RISK.ACCOUNT_MODE_UNSUPPORTED` | R | multi-assets margin or hedge mode on the account (decision D-10) |
| `RISK.STATE_NOT_RESTORED` | R | a durable book whose risk state is not restored yet (decision D-01) |
| `RISK.PRICE_OUT_OF_BAND` | R | a LIMIT price outside the PERCENT_PRICE band of the mark |
| `RISK.TAKE_PROFIT_WRONG_SIDE` | R | a take-profit on the loss side |
| `RISK.LIQUIDITY_UNKNOWN` | R | a missing, stale or unknown liquidity input of an entry (plan amendment 1) |
| `RISK.VOLUME_TOO_LOW` | R/C | the 24 h quote volume is below `risk.limits.min_quote_volume_24h` (R), or the size is capped at `risk.limits.max_notional_share_of_volume_24h` of it (C) |
| `RISK.SPREAD_TOO_WIDE` | R | the spread is above `risk.limits.family.<family>.max_spread_bps` |
| `RISK.DEPTH_TOO_THIN` | R/C | the size is capped at `risk.limits.max_notional_share_of_depth` of the visible depth on its side |
| `RISK.LISTING_COOLDOWN` | R | listed less than `risk.limits.new_listing_cooldown_hours` ago |
| `RISK.NO_BRAIN_AUTHORITY` | R | an AI-book entry or increase without a valid covering decision of the brains (plan amendment 3) |

Multi-venue codes (multi-venue plan `.cache/mv-design/PLAN.md`, task MV1, 2026-10-16), appended after `SYS.AUDIT_WRITE_FAILED` whatever their domain (the catalogue is never re-sorted): the seven `RISK` codes below and `NTC.VENUE_STATE_UNKNOWN` (kind R, the no-trade table above). `RISK.ACCOUNT_MODE_UNSUPPORTED`, which the plan lists too, existed already and keeps its meaning, now on the account of any venue.

| Code | Kind | Meaning |
|---|---|---|
| `RISK.UNDERLYING_HELD_ON_OTHER_VENUE` | R | a position, working entry or reservation in the same coin exists on another venue (one bet per coin, plan conflict C8; a declared two-leg intent excepted) |
| `RISK.VENUE_NOT_ACTIVE` | R | the venue is not ACTIVE for entries (its state, the user's switch, or no valid `lva_` and `vau_`) |
| `RISK.VENUE_HALTED` | R | the venue is HALTED and waits for the user |
| `RISK.VENUE_MISMATCH` | R | an intent names another listing segment than the one its trade is bound to (a trade binds to the segment of its first reservation) |
| `RISK.INSTRUMENT_UNMAPPED` | R | the instrument has no confirmed coin mapping (the coin map, task MV2) |
| `RISK.ROUTE_NO_ELIGIBLE_VENUE` | R | the routing found no eligible venue for the entry (task MV4) |
| `RISK.ROUTE_DISLOCATED` | R | the venue's mid lies too far from the signal venue's mid (`route.max_cross_venue_dev_bps`, task MV4) |

Phase 4 plan amendments 8 and 9 (2026-10-18) append `NTC.GUARD_UNAVAILABLE`, `NTC.GUARD_BLOCKED`, `RISK.CEILING_HEADROOM` and `RISK.LIMIT_COIN_COLLATERAL`, in that order after the multi-venue codes. Reducing and protective intents bypass these entry constraints.

| Code | Kind | Meaning |
|---|---|---|
| `RISK.CEILING_HEADROOM` | R/C | the guard's discounted headroom, including gap margin and fees, after the engine's undispatched reservations |
| `RISK.LIMIT_COIN_COLLATERAL` | R/C | the separate per-coin allowance `risk.limits.max_coin_collateral_fraction` for collateral plus a same-sign candidate on that underlying; hedges and unrelated underlyings are exempt |

Kraken plan KR1 (P4 amendment 10) appends five codes after the amendments 8 and 9 codes, in this order: `RISK.SETTLEMENT_BASIS_EXTREME`, `NTC.SETTLEMENT_FX_UNKNOWN`, `NTC.SETTLEMENT_BASIS_TWO_LEG`, `RISK.INSTRUMENT_DISLOCATED`, `RISK.VENUE_POSITION_CAP`. The existing `RISK.ACCOUNT_MODE_UNSUPPORTED` retains its kind and meaning, now also covering unsupported collateral, unified/unknown wallet mode and a symbol whose effective PnL currency is not USD. Reductions, cancellations and protection retain their bypass. KR1 supplies the L0 kernels; downstream Kraken collector, runtime and aggregate tasks adopt them.

| Code | Kind | Meaning |
|---|---|---|
| `RISK.SETTLEMENT_BASIS_EXTREME` | R | the USD/USDT basis is EXTREME: no new entry on a USD-settled venue; hysteresis clears one level at a time |
| `RISK.INSTRUMENT_DISLOCATED` | R | the venue reports this instrument as dislocated; entries only |
| `RISK.VENUE_POSITION_CAP` | R/C | the venue's position, market open-interest or share cap clips or refuses the quantity |

Phase 10 task OP2 (the FAST hard limits `risk.limits.fast.*`, brain plan AMENDMENT 4) appends two codes after the Phase 5 E1 codes, in this order. Both apply to risk-increasing intents whose budget class is FAST, which the engine derives from the authority kind whatever the intent records (every ARMING-authorized entry and the lab's assumed arming, K38); reductions, cancellations and protection tightenings never read them. A FAST entry whose fast limits or fast-budget facts are unknown is refused `RISK.CALC_FAILURE`.

| Code | Kind | Meaning |
|---|---|---|
| `RISK.FAST_POSITIONS_MAX` | R | a new FAST trade while the FAST trades open, working or reserved are at `risk.limits.fast.max_open_positions`; with that limit at 0 (the fast path closed), every risk-increasing FAST intent |
| `RISK.FAST_DAILY_LOSS` | R | the realised FAST loss of the UTC day (exchange clock) is at min(`risk.limits.fast.daily_loss_fraction`, the working fast limit, the ceiling `FAST_DAILY_LOSS`) x the day-start equity; it holds until the next UTC day |

Ceiling-guard race codes (Phase 4 plan amendment 8; `trader_domain.guard_wire.GuardCode`). Their classification is `RefusalKind.RACE`; they never count as a categorical guard disagreement.

| Code | Kind | Meaning |
|---|---|---|
| `GUARD.HEADROOM_GAP` | RACE | the remaining gap allowance cannot cover the entry's isolated margin and closing fees together with pending entries |
| `GUARD.CANCEL_TERMINAL` | RACE | the cancellation target is already terminal |
| `GUARD.FEE_ABOVE_CEILING` | RACE | the observed fee exceeds the safe box's published fee ceiling |

| State name | Meaning |
|---|---|
| `GUARD_DISAGREE` | The venue trip for a counted categorical safe-box refusal of an engine-approved write; race refusals do not engage it. Repeated counted disagreements also engage `ENGINE_FAULT` (`trader_domain.risk_state.record_guard_refusal`) |
| Trip source `GUARD` | A LIVE safe-box latch mirrored from `GuardFacts`; core cannot resume it. Its release follows subsequent guard facts and any required human resume evidence, rather than an engine or human core resume call |
| `HUMAN_SAFEBOX` | The resume actor for human-only engine trips, requiring matching safe-box `HumanResume` evidence and the other resume checks; it grants no authority to clear a `GUARD`-source trip |

`tool_status` (closed enum for every tool result; domain outcomes are normal results, `isError` is reserved for argument and infrastructure faults, TC-03): `OK`, `REJECTED_BY_RISK`, `MODE_BLOCKED`, `NOT_ALLOWED`, `INVALID_ARGUMENT`, `NOT_FOUND`, `STALE_DATA`, `EXCHANGE_DEGRADED`, `SYMBOL_FROZEN`, `UNKNOWN_OUTCOME`, `RATE_LIMITED`, `INTERNAL_FAULT`.

`outcome_class` (state-changing calls only; first seven from BX §7.2, eighth defined here): `ACCEPTED`, `REJECTED`, `RETRYABLE_FAILURE`, `RATE_LIMITED`, `AUTH_OR_CLOCK`, `STATE_CONFLICT`, `INDETERMINATE`, `NOT_SENT` (no exchange call was made because of a local rejection).

Result envelope field names (binding; types and schemas in TOOLS.md): `success` (true, false, or null when the outcome is unknown), `tool_status`, `outcome_class`, `execution_known`, `reason_codes`, `book`, `as_of_utc_ns`, `data_age_ms`, `episode_id`, `tool_call_id`, `instruction_to_ai` (optional next step, for example "Call get_order_status with this client_order_id; do not place again."), `result`. Inside `result` the A§15 fields keep their names: `exchange_order_id`, `client_order_id`, `filled_quantity`, `remaining_quantity`, `terminal_unfilled_quantity`, `average_price`, plus `order_status` (internal state) and `exchange_status` (raw value). When execution is unknown these fields are null, never guessed (BX-DC-01).

### 2.13 Id formats

ULID = 26 characters of Crockford base32 (10 for a millisecond timestamp taken from corrected time, 16 random), monotonic within a process; the alphabet fits the Binance client-id regex.

| Id | Format | Deterministic | Notes |
|---|---|---|---|
| `event_id` | `evt_` + ULID | no | |
| `opportunity_id` | `opp_` + first 26 characters of Crockford base32 of SHA-256 of canonical `{v:1, symbol, setup_id, timeframe, trigger_open_time_ms}` | yes | same trigger gives the same id |
| `plan_id` | `pln_` + 26 Crockford characters of the canonical plan SHA-256 | yes | OP6 / plan_vocab owns the exact canonical inputs |
| `surge_id`, `shortlist_id` | `srg_`, `shl_` + 26 Crockford characters of the canonical payload SHA-256 | yes | OP7 / scan_vocab owns the exact canonical inputs |
| arming id | `arm_` (brain vocabulary) | content-addressed | OP10; not a second plan-id namespace |
| `cycle_id`, `episode_id`, `session_id` | `cyc_`, `epi_`, `ses_` + ULID | no | one `session_id` per Form T episode |
| `request_id`, `response_id` | `req_`, `rsp_` + ULID | no | `AIRequest`, `AIResponse` |
| `decision_id` | `dec_` + ULID | no | reserved by Core at the start of every FINAL_DECISION and POSITION_MANAGER episode (a Form T session calls `submit_order` before any final output exists) and confirmed when the final output validates; attached to intents and orders (M§19). A reservation that never validates is closed with the episode outcome; a reconstructed Decision (origin SYSTEM, 2.1) takes the reserved id. A revision of a REJECTED or EXPIRED intent carries the `revision_decision_id` returned with that result (TOOLS 5.3). It is not an input of `trade_intent_id` |
| `trade_intent_id` | `ti_` + first 26 characters of Crockford base32 of SHA-256 of canonical `{v:2, strategy_version_id, book, venue, symbol, action, trade_ref, target_ref, trigger_ref, leg}` (`venue` is the listing segment; version 1, without `venue`, is retired since the multi-venue task MV1 of 2026-10-16) | yes | see below |
| `order_id` | `ord_` + ULID | no | internal id |
| `client_order_id`, `client_algo_id` | `<role3>-<ULID>`, 30 characters, regex `^[\.A-Z\:/a-z0-9_-]{1,36}$` (VERIFIED, BX-ORD-03) | no, minted by Core and journaled before use | `role3` in `ent`, `add`, `red`, `cls`, `stp`, `tkp`, `trl`, `rpl`, `emg`, `bkp`, `brc` (account-breach close), `dmt` (demotion close); never reused; the prefix set identifies our orders on the shared account, anything else is FOREIGN (BX-DC-03) |
| `trade_id` | `trd_` + ULID | no | position lifecycle |
| `strategy_id` | `[a-z][a-z0-9_]{2,39}` | no | |
| `strategy_version_id` | `<strategy_id>@v<MAJOR>.<MINOR>#<8 hex of content hash>` | content-addressed | for example `brk_vol@v1.2#9f3a1c22` |
| `limit_set_id`, `policy_id` | `rls_`, `ppol_` + ULID, plus integer `version` | no | |
| `live_auth_id` | `lva_` + ULID | no | the one global consent of every venue |
| `venue_auth_id` | `vau_` + ULID | no | one per venue, minted by SYSTEM after that venue's gates (multi-venue task MV1) |
| `job_id` | `job_` + ULID | no | |
| `tool_call_id` | `tcl_` + ULID | no | one per tool call; cited as `evidence_refs` (TOOLS TL-V6) |
| `report_id` (`ReconReport`) | `rpt_` + ULID | no | returned in the result of the tool call that triggered the reconciliation run |
| `snapshot_id` (`MarketSnapshot`) | `snp_` + ULID | no | MARKET_INTELLIGENCE |
| `watch_id` | `wch_` + ULID | no | `create_watch`; idempotent on content hash |
| `review_request_id` | `rvr_` + ULID | no | `request_limit_review` |
| `lesson_id` | `les_` + ULID | no | `write_lesson` (status CANDIDATE) |
| `hypothesis_id` | `hyp_` + ULID | no | `propose_hypothesis` |
| `PromotionRecord` id | `prm_` + ULID | no | one `Promo` gate verdict; `StageRecord` rows are the append-only stage transitions |
| `EvidenceSnapshot` id | `evs_` + ULID | no | code-produced evidence rows pinned by a gate evaluation |
| `OutcomeLabel` id | `lbl_` + ULID | no | deterministic label of one scorable AI task (1.8 R-02) |
| audit `seq` | integer, gap-free | n/a | |

`trade_intent_id` inputs: `trade_ref` is the `trd_` id of an existing trade or the literal `NEW`; `trigger_ref` is the id of the triggering opportunity, or of the triggering watch, scan or position event (event ids come from the durable outbox, so a replay keeps them), or `mgmt-<trade_id>-<bucket_start_ms>` for periodic management, and must be derivable from the event, never generated per episode; `target_ref` is the `client_order_id` or `client_algo_id` of the targeted order for CANCEL_ORDER and REPLACE_ORDER and the literal `NONE` for every other action; `leg` is 0 for an entry (`trade_ref` NEW, where `symbol` and `trigger_ref` already separate entries). For an action on an existing trade it counts (i) the intents of the same `action` and `target_ref` on this `trade_ref` that reached APPROVED at any time (whatever their final state) under a DIFFERENT `trigger_ref` and were created, in journal order, before the first intent carrying this exact key `(trade_ref, action, target_ref, trigger_ref)` (before now when none exists yet, so a late retry is not renumbered by a newer trigger); and (ii) for the actions REDUCE, CLOSE, MOVE_PROTECTION, CANCEL_ORDER and REPLACE_ORDER only (every action except ENTER_* and ADD), each intent with the SAME key that reached APPROVED, is terminal, and either ended COMPLETED after the trade state version (`state_ver`, TOOLS 5.4) changed or ended FAILED (nothing was executed, so a new attempt is a new decision, 2.11). Intents that never reached APPROVED (REJECTED, or EXPIRED while RECEIVED) count in neither. Hence calls under one trigger share a leg while an earlier same-key intent is not terminal: a REDUCE, ADD or CLOSE answered `UNKNOWN_OUTCOME` and retried in the same cycle maps to the same `ti_` id and returns the existing intent (`RISK.DUPLICATE_INTENT`), never a second order, and the next trigger gets `leg` + 1 once the earlier intent was approved. This is the single definition of `leg`: TOOLS 5.4 gives the row-by-row evaluation table of this same rule and must agree with it, and EXECUTION's ADD row cites it (its "leg+1" for ADD is read as the leg this rule yields for the ADD). Size, price, decision id and timestamps are excluded on purpose, so a re-run of the same decision maps to the same intent and a different size is a revision (2.11). Only strings and integers enter the hash (0.5).

### 2.14 Configuration namespaces and AI reach

Classes: H = human or installer, edited through AdminApi (tightening needs one confirmation; loosening a second, separate typed confirmation naming the change and no second factor: USER DEPARTURE 2026-10-09, RD-Q-19); A = AI-owned, written only through the audited governance tool named in the row; C = code constant, changed only by a software release. Every change is audited before it takes effect (INV-20) with old value, new value, actor (HUMAN, AI role plus `episode_id`, or SYSTEM) and, for class A, rationale and evidence references. An AI write to class H or C is refused with `SYS.CLASS_VIOLATION` and logged as a security event. AI reach: NEVER = neither readable nor writable by any AI path; READ = readable through a named tool; WRITE = writable through the named tool by the named role only.

| Namespace | Owner doc | Class | AI reach | Content |
|---|---|---|---|---|
| `sec.*`, `privacy.*` | SECURITY | H | NEVER | isolation level (L1 is enough for GO LIVE, RD-Q-17/18/19 resolution), step-up settings (NOT_APPLICABLE: no second factor, names kept), secret target names (never values), `privacy.external_absolute_values` (false; the local model is exempt, RD-Q-21) |
| `exchange.*` | EXECUTION | H | NEVER (a non-sensitive projection is available through tools: venue, environment, symbol rules) | environment, hosts (BX-CFG-01), account selector, key type |
| `exec.*`, `stream.*`, `recon.*`, `protect.*`, `deadman.*`, `rate.*`, `book.*`, `time.*`, `data.*` | EXECUTION, RECONCILIATION, MARKET_INTELLIGENCE | H | NEVER | BX-CFG-02..17, `data.max_age_ms`, `exec.intent.*` |
| `exec.manual.symbol_lock` | EXECUTION | H | NEVER | P5 E11: bool, default true; only HUMAN rows, never AI or SYSTEM. Registration does not implement manual-intake runtime enforcement. |
| `exec.gate.*` | EXECUTION | H | NEVER | P5 AMENDMENT 5 section 6: `read_timeout_ms` and `write_timeout_ms`, 6000 each (proposed defaults, to be calibrated by evidence); HUMAN rows only, never AI or SYSTEM; no trading permission. |
| `trigger.*`, `intel.*` | ARCHITECTURE, MARKET_INTELLIGENCE | H | NEVER | scan and manage intervals, candle-close timeframes, detector thresholds, regime classifier settings; the optional session filter `trigger.session_filter.enabled` (default false) and `trigger.session_filter.windows_utc` (default empty), defined in MI-W8 (UD-03; review F4, 2026-10-09) |
| `manage.*` | ARCHITECTURE | H | NEVER | Phase 11 OP15/OP16: the four sourced numeric ParamSpecs and the weekend-hold/BTC-shock flags are selected before the entry profile is frozen; seven numeric policies without sourced ranges remain L0 default-only, not editable configuration keys. K19 removes automatic cluster reduction. This namespace grants no trading or generation authority. |
| `universe.eligible.*` | MARKET_INTELLIGENCE | C with H restriction | READ | contract types, quote assets, status (BX-CFG-16); the spread, depth and listing-age gates `universe.eligible.max_spread_bps`, `universe.eligible.min_depth_cover`, `universe.eligible.min_history_days` are class C code constants: fixed and code-owned, only a software release changes them, a human may only tighten them through the class H keys `data.max_spread_bps`, `data.min_depth_cover`, `intel.history.min_days` (the effective threshold is the stricter of the two), and the AI cannot loosen them (USER DEPARTURE 2026-10-09, RD-Q-37: the universe is every symbol that passes them; reading decided by review finding DA-11, MI-D15, PROPOSED) |
| `universe.active_set` | MARKET_INTELLIGENCE | A | WRITE: `set_active_universe`, role RISK_GOVERNOR | the symbols the AI may trade now |
| `risk.limits.*` | RISK_PORTFOLIO | H | NEVER | the user-owned hard limits of the `RiskLimitSet` (M§10, M§25, M§38; RULES-PRECEDENCE void row 1 and resolved item 2): rows from a HUMAN actor only (an AI or SYSTEM row is `SYS.CLASS_VIOLATION`), no tool reads or writes them, the proposed defaults of the Phase 4 plan labelled "proposed default, not financial advice, to be calibrated" (SIMULATION and PAPER only). Changed 2026-10-15 (Phase 4, task R1): the row was class A with `get_risk_limits` and `set_risk_limits` |
| `risk.inv.*` | RISK_PORTFOLIO | C | READ | sizing function id, clip rules for INV-05 |
| `risk.guard.*` | RISK_PORTFOLIO | H | NEVER | guard snapshot freshness, fence margin and authority expiry margin (Phase 4 plan amendment 8); HUMAN rows only, no AI read or write tool |
| `inv.*` | any | C | NEVER writable | statistical floors such as `inv.evidence.min_n_floor` |
| `promo.*` | LEARNING_RESEARCH | H | NEVER | the promotion criteria, set by the user only (M§38, M§53): HUMAN rows only, an AI or SYSTEM row is `SYS.CLASS_VIOLATION`, no tool reads or writes them. VOID 2026-10-15 (RULES-PRECEDENCE void rows 1 and 4; brain plan B0): the AI-approved `PromotionPolicy` and `set_promotion_policy` |
| `strategy.*` | LEARNING_RESEARCH | A (data) | READ: `get_playbook`, `get_strategy_report`; propose: `propose_strategy_version`, RESEARCH_ANALYST | strategy versions; promotion only by `Promo` |
| `learn.*`, `lab.*` | LEARNING_RESEARCH | H | NEVER | schedules, compute budgets, job limits |
| `paper.*`, `sim.*` | EXECUTION | H | NEVER | fill-model parameters |
| `ai.*`, `ai_outage.*`, `episode.*`, `ensemble.*`, `debate.*` | AI_AGENT, AI_PROVIDERS | H | NEVER | AAL hold times, pause limits, outage policy, episode bounds, ensemble policy |
| `routing.*`, `router.*`, `budget.*` | AI_PROVIDERS | H | NEVER | CONFIG routing table `routing.<ROLE>`, `routing.mode` in {CONFIG, AUTO}, AUTO statistics keys (1.8), budgets |
| `provider.<provider_id>.*` | AI_PROVIDERS | H | NEVER | enable flag, model names, CLI path and version pin, profile directory path, `terms_checked_at` |
| `runtime.*` | DEPLOYMENT_DESKTOP | H | NEVER | shim deadlines, database, dashboard, power, time, restart, audit anchors |
| `notify.*`, `ui.*` | DEPLOYMENT_DESKTOP | H | NEVER | channels (router portal/browser and approved mandatory e-mail amendment; historical RD-Q-44 no-off-PC policy is superseded), dashboard preferences (locale: English now, Arabic right-to-left later, RD-Q-40) |
| `bench.*` | RISK_PORTFOLIO | H | NEVER (INV-17) | the $3,000 daily and $1,000,000 equity benchmarks |
| `phase.*` | ARCHITECTURE | H | NEVER | the exit keys of the build phases, `phase.<nn>.exit.<name>` (AR-P-00), and `phase.live_requires`, the highest phase whose `phase_gate` row must exist before GO LIVE opens (default 19, the software live lock: AR-D-04, RD-Q-03). Row added 2026-10-09 (review F4): the Step 1b configuration registry had carried it as a vocabulary addition. No AI path reads or writes a gate value or a result |
| `setup.*` | DEPLOYMENT_DESKTOP | H | NEVER | setup context: `setup.complete` (default false; `core` stays in STARTING until RUN sets it) and `setup.step` (wizard progress, 0 to 10), DP section 3 and 6, AR-M-06. Row added 2026-10-09 (review F4), as for `phase.*` |
| `map.*` | MARKET_INTELLIGENCE | C | NEVER | the multi-venue coin map (.cache/mv-design/PLAN.md, task MV2): `map.max_price_dev`, `map.confirm_reads`, `map.confirm_gap_s`, `map.alias_rho`; code constants that no AI path reads or writes (the plan's law 3). Row added 2026-10-16 |
| `venue.*` | EXECUTION | H | NEVER | the user's switch of each venue, `venue.<venue>.trading_enabled` (.cache/mv-design/PLAN.md, task MV14): OFF stops new entries on that venue only; no AI path and no learning layer reads or writes a venue switch (the plan's law 3). Row added 2026-10-23 |
| `venue.kraken.ws_ping_s` | MARKET_INTELLIGENCE | C | NEVER | Kraken plan KR4: seconds between WebSocket protocol Ping frames, default 30, strict integer range 1 to 50; the 10-second margin keeps the configured interval below Kraken's 60-second disconnect limit. KR9 fills `StreamSettings.protocol_ping_s` from this code constant. Row added 2026-10-24 |
| `risk.inv.settlement.*` | RISK_PORTFOLIO | C | NEVER | KR1 settlement quote age and hysteresis method constants, unlike the general `risk.inv.*` READ row; no AI access |
| `venue.kraken.funding_reserve_h` | EXECUTION | C | NEVER | KR1 adverse hourly funding reserve horizon, proposed default 24 hours |
| `venue.kraken.funding_risk_h` | EXECUTION | C | NEVER | KR1 CONTINUOUS_HOURLY loss horizon, proposed default 24 hours; discrete models retain `risk.inv.funding_intervals` |
| `venue.kraken.collar_margin` | EXECUTION | C | NEVER | KR1 emergency-close margin inside the venue collar, proposed default 0.02 |
| `venue.kraken.trailing_max` | EXECUTION | C | NEVER | KR1 trailing-stop count, proposed default 30, maximum 50 |

P5 E3/C-04 execution timing keys (class H, AI reach NEVER): `exec.recv_window_write_ms` is positive, default 3000 ms, and must not exceed `exec.recv_window_ms` (reads retain their 5000 ms default). `exec.acceptance_margin_ms` is nonnegative with proposed default 1000 ms, to be calibrated by evidence. These keys belong to the existing `exec.*` namespace and grant no trading or signing permission. The uncertainty cap remains the original active clock policy's value; this does not register the still-proposed `time.max_uncertainty_ms`.

KR1's proposed defaults are not financial advice and must be calibrated. The HUMAN-only hard settlement limits are `risk.limits.settlement.max_usdt_usd_basis` (0.02, range 0.005 to 0.05) and `risk.limits.settlement.two_leg_max_basis` (0.01, positive and at most the first). Lower is tighter. Both remain outside the legacy hashed `RiskLimitSet`. Method constants `risk.inv.settlement.quote_max_age_ms` (120000) and `risk.inv.settlement.clear_s` (3600) are class C. Class H `venue.kraken.fee_max_taker_bps` (10, lower is tighter) and `venue.fixed_ip` (`84.8.101.215`) use the existing `venue.*` NEVER row. All ten KR1 keys have AI reach NEVER. The loader/start-up ceiling seams refuse a fee cap above published `CeilingView.f_v[KRAKEN]` times 10000 or a basis limit above the explicitly supplied guard basis ceiling; the current wire has no published basis field, which remains KR15 integration debt. No missing ceiling is invented here.

Data quality keys (Phase 3, task T9, 2026-10-10; defaults and meaning in MARKET_INTELLIGENCE section 11): `data.max_age_ms.book_top`, `data.max_age_ms.book_top_throttled`, `data.max_age_ms.mark`, `data.max_age_ms.mark_rest`, `data.max_age_ms.bar_close`, `data.max_msg_age_ms`, `data.conn_silence_ms`, `data.first_msg_deadline_ms`, `data.reconnect_storm_n`, `data.reconnect_storm_window_s`, `data.lag_window_s`, `data.lag_warn_ms`, `data.max_lag_ms`, `data.enter_hold_ms.lag`, `data.lag_baseline_s`, `data.lag_excess_warn_ms`, `data.lag_excess_fail_ms`, `data.rest_rtt_warn_ms`, `data.rest_rtt_fail_ms`, `data.loop_lag_warn_ms`, `data.loop_lag_fail_ms`, `data.silence_k`, `data.silence_cap_s`, `data.activity_window_s`, `data.verify_interval_s`, `data.verify_max_age_s`, `data.verify_grace_ms`, `data.verify_grace_throttled_ms`, `data.warn_dev_bps`, `data.max_dev_bps`, `data.enter_hold_ms.dev`, `data.clear_hold_s`, `data.global_warn_frac`, `data.global_stale_frac`, `data.candle_vol_tol_frac`, `data.backfill_deadline_s`, all class H, AI reach NEVER; changed defaults: `data.max_age_ms.mark` 7000 to 4000, `data.max_age_ms.bar_close` 5000 to 8000, `data.max_age_ms.book_top` 2000 is now a silence floor, `data.max_dev_bps` 50 to 100 (with the new `data.warn_dev_bps` 50), `data.max_lag_ms` given 3000.

Market data hub keys (Phase 3, task T10, 2026-10-10; meaning in MARKET_INTELLIGENCE section 11): `data.exchange_info.refresh_s` (300, class H, AI reach NEVER; the name `exchange_info.refresh_s` of BX-CFG-17 and MI section 4 never had a row here, it is renamed into this namespace and its default is 300 instead of 900).

Stream connection keys (Phase 3, task T11, 2026-10-10; meaning in MARKET_INTELLIGENCE section 11): `stream.coinm_host` (`fstream` or `dstream`, default `dstream`), `stream.markprice_speed_s` (`1` or `3`, default `1`), `stream.depth_speed_ms` (`100`, `250` or `500`, default `100`), `stream.compression` (default true), `stream.rotate_after_h` (default 23, at most 24; BX-CFG-09), `stream.reconnect.backoff_initial_ms` (default 1000), `stream.reconnect.backoff_max_ms` (default 60000), `stream.reconnect.max_per_h` (default 30; BX-RL-06) and `stream.silence_abort_s` (default 15), all class H, AI reach NEVER; `stream.silence_timeout_s` of BX-CFG-10 belongs to the user stream of Phase 5 and is not registered.

Local order book keys (Phase 3, task T12, 2026-10-10; meaning in MARKET_INTELLIGENCE section 11): `book.snapshot_limit` (`5`, `10`, `20`, `50`, `100`, `500` or `1000`, default `1000`; at least twice `book.min_levels`), `book.max_symbols` (default 25, at most 100), `book.max_resyncs_per_hour` (default 6), `book.resync_cooloff_s` (default 600), `book.align_deadline_s` (default 30), `book.verify_max_age_s` (default 180; keep it longer than `data.verify_interval_s`), `book.min_levels` (default 10) and `book.watch_symbols` (comma separated text, default empty: the reference set), all class H, AI reach NEVER; `book.snapshot_limit` and `book.max_resyncs_per_hour` were named in MARKET_INTELLIGENCE without a number, the other six are new.

Phase 3 close-out (task T19, 2026-10-11): no key was added or removed and no default changed after the lines above; the loader gained two rules between keys, `data.verify_interval_s` plus `data.verify_grace_throttled_ms`, `data.rest_rtt_fail_ms` and one second of verdict period must stay below `data.verify_max_age_s` (a proof stays usable between two proofs), and `book.verify_max_age_s` must be longer than `data.verify_interval_s` plus `data.rest_rtt_fail_ms` and one second (a quiet book is verified only by the REST proof); the defaults of 2026-10-10 satisfy both (65 s and 73 s against 180 s).

Phase 3 hardening fixes (2026-10-15): no key was added or removed; one default changed, `data.verify_grace_throttled_ms` 8000 to 30000 (twice the longest captured catch-up of the throttled stream, 14.4 s; the proof cadence rule then admits `data.verify_interval_s` up to 144 s); the loader gained one rule between keys, `intel.history.weight_per_min` at most the share `rate.ip_weight_fraction` of the 2400 pool less `book.max_symbols` snapshots of `book.snapshot_limit` levels and 90 more (610 at the defaults).

**Historical platform record (Windows-specific mechanism/evidence only; non-platform requirements remain subject to RULES-PRECEDENCE and later amendments)** Linux port (task L5, 2026-10-15; the user dropped Windows, the product runs in a container on the router): removed `runtime.power.hold_awake` and `runtime.power.live_requires_ac` (the laptop's power plan and AC state, RD-Q-42; a name of either is now refused as unknown) and `runtime.harness.wsl_memory_gib` (the WSL memory cap of L3); redefined `runtime.harness.identity` (the Linux account of the AI tools, default `trader`; never root, core, portal or deploy) and `runtime.harness.root` (the directory the AI tools can write, default `/home/trader`; no directory of `bootstrap.toml` may lie in it); the rule "harness keys empty at L1, set at L2 and L3" left with the Windows isolation setup; `bootstrap.toml` `[ipc] kind` is `unix_socket` (the socket `run_dir/core.sock`) or `loopback_tcp`, no longer `named_pipe`. The deferred `runtime.power.gap_detect_s` (a wall-clock gap, Phase 19) stays.

Candle history keys (Phase 3, task T14, 2026-10-11; meaning in MARKET_INTELLIGENCE section 5.1): `intel.history.min_days` (default 30, at most 90; named in MARKET_INTELLIGENCE without a registered row), `intel.history.weight_per_min` (default 600, at most 2400; the pace of the history bootstrap inside the shared pool) and `intel.history.concurrency` (default 4, at most 16; series read at the same time), all class H, AI reach NEVER; the decision frames `intel.critical.timeframes` (15m, 1h, 4h) stay a documented constant of `trader_domain.market_quality`, because the registry has no list key.

Phase 4 plan amendments 8 and 9 (2026-10-18): `risk.limits.max_coin_collateral_fraction` (decimal, default 1.0, range (0, 10]) is the separate per-coin COIN-M collateral allowance, part of the hashed limit set, with a lower value tighter. The measurement and reports keep collateral delta; entry caps separately apply this allowance only to a same-sign addition on that underlying. The guard policy keys are `risk.guard.facts_max_age_ms` (positive integer, default 10000 since user decision GUARD-AGE-10S-20261121; plan amendment 8 set 3000), `risk.guard.fence_margin` (decimal, default 0.02, range [0, 1)) and `risk.guard.authority_margin_ms` (nonnegative integer, default 2000). All four are class H, AI reach NEVER, HUMAN rows only, labelled "proposed default, not financial advice, to be calibrated"; SIMULATION and PAPER only until the user's LIVE confirmation binds the applicable limits. No existing hard limit is loosened by the collateral allowance.

Risk engine keys (Phase 4, task R1, 2026-10-15; the proposed defaults and their reasons are section 5 of the Phase 4 plan, every source starts with "proposed default, not financial advice, to be calibrated; SIMULATION and PAPER only (RULES-PRECEDENCE resolved 2)"; real money uses a limit set only after the user's M§77 LIVE TRADING CONFIRMATION binds its hash). The hard limits, class H, AI reach NEVER, HUMAN rows only, decimals unless stated: `risk.limits.max_risk_per_trade_fraction` (0.005), `risk.limits.initial_risk_fraction` (0.0025), `risk.limits.probe_risk_fraction` (0.001), `risk.limits.kelly_fraction` (0.25, at most 0.5), `risk.limits.vol_multiplier_floor` (0.25), `risk.limits.max_position_notional_fraction` (0.25), `risk.limits.max_underlying_notional_fraction` (0.25), `risk.limits.max_gross_exposure_fraction` (1.5), `risk.limits.max_net_exposure_fraction` (1.0), `risk.limits.max_open_risk_fraction` (0.015), `risk.limits.max_cluster_risk_fraction` (0.010), `risk.limits.max_sector_risk_fraction` (0.0075), `risk.limits.allowed_families` (all five `ContractFamily` members), `risk.limits.max_open_positions` (6), `risk.limits.max_portfolio_cvar_fraction` (0.04), `risk.limits.max_stress_loss_fraction` (0.12), `risk.limits.max_position_stress_fraction` (0.03), `risk.limits.max_margin_fraction` (0.60), per family `risk.limits.family.<family>.max_risk_fraction` (crypto_perpetual 0.015, quarterly_delivery 0.005, tradifi_perpetual 0.0075, coin_m_perpetual 0.0075, coin_m_delivery 0.005), `risk.limits.family.<family>.max_leverage` (integers 5, 5, 3, 3, 3) and `risk.limits.family.<family>.max_spread_bps` (15, 25, 30, 20, 20), `risk.limits.max_leverage` (integer 5, 1 to 125), `risk.limits.min_liq_buffer_ratio` (3.0, above 1), `risk.limits.min_liq_sigma_multiple` (4.0), `risk.limits.min_liq_distance_fraction` (0.08), `risk.limits.allowed_margin_types` (`ISOLATED`), `risk.limits.daily_loss_fraction` (0.02), `risk.limits.max_drawdown_fraction` (0.10), `risk.limits.drawdown_breach_action` (`FLATTEN` or `BLOCK_ONLY`, default `FLATTEN`), `risk.limits.loss_velocity_fraction` (0.015) within `risk.limits.loss_velocity_window_s` (3600), `risk.limits.max_consecutive_losses` (10), `risk.limits.data_outage_trip_s` (1800), `risk.limits.data_outage_trip_episodes` (6), `risk.limits.ai_invalid_trip_count` (5), `risk.limits.ai_malformed_trip_count` (3), `risk.limits.engine_fault_trip_count` (20), `risk.limits.min_time_to_delivery_s` (172800), `risk.limits.tradfi_closed_session_entries` (false), `risk.limits.tradfi_pre_close_cutoff_s` (1800), `risk.limits.controlled_live_capital_fraction` (0.10), and the liquidity limits of the plan's amendment 1 `risk.limits.min_quote_volume_24h` (5000000), `risk.limits.max_notional_share_of_volume_24h` (0.001), `risk.limits.max_notional_share_of_depth` (0.10) and `risk.limits.new_listing_cooldown_hours` (72). Ranges are technical only: fractions in (0, 1], exposure fractions in (0, 125], counts and durations integers of at least 1, lists non-empty subsets. The loader refuses ten orderings between them as `CONTRADICTION` (probe <= initial <= per trade; per trade <= cluster <= open risk; per trade <= daily loss <= drawdown; per trade <= each family risk cap, the position stress and the portfolio CVaR, and position stress <= total stress; position notional and net <= gross; gross <= leverage cap x margin fraction; each family leverage <= the leverage cap; `data.max_age_ms.depth_snapshot` <= `exec.risk.max_verdict_age_ms`). The method constants `risk.inv.*` (class C, AI reach READ): `risk.inv.stats_timeframe` (1h), `risk.inv.vol_half_life_bars` (24), `risk.inv.vol_reference_days` (30), `risk.inv.min_1h_bars` (720), `risk.inv.max_zero_range_share` (0.20), `risk.inv.sigma_floor.crypto` (0.005), `risk.inv.sigma_floor.tradfi` (0.003), `risk.inv.corr_1h_bars` (720), `risk.inv.corr_1h_min_bars` (500), `risk.inv.corr_1d_bars` (180), `risk.inv.corr_1d_min_bars` (120), `risk.inv.cluster_rho` (0.60), `risk.inv.cvar_alpha` (0.975), `risk.inv.cvar_max_days` (499), `risk.inv.cvar_min_days` (250), `risk.inv.lambda_d` (0.94), `risk.inv.cvar_tail_multiplier` (1.4), `risk.inv.stress_floor.crypto` (0.30), `.equity` (0.12), `.commodity` (0.10), `.fx` (0.10), `.premarket` (0.30), `risk.inv.slippage_k` (2.0), `risk.inv.funding_intervals` (3), `risk.inv.stop_min_atr_multiple` (1.5, the plan's AMENDMENT 6; was 0.5 until 2026-10-18), `risk.inv.stop_min_cost_multiple` (4), `risk.inv.kelly_n_min` (50), `risk.inv.kelly_confidence` (0.90), `risk.inv.kelly_step_up_fraction` (0.25), `risk.inv.kelly_step_up_period_s` (604800), `risk.inv.kelly_recent_trades` (100), `risk.inv.martingale_window_s` (86400), `risk.inv.verdict_max_age_ms` (3000), the brakes `risk.inv.brake.drawdown_start` (0.03), `.drawdown_floor` (0.25), `.day_multiplier` (0.5), `.day_trigger_share` (0.5), `.streak_losses` (5), `.streak_multiplier` (0.5), `.resume_multiplier` (0.5), `.resume_trades` (5), `.session_multiplier` (0.5), `.session_window_s` (3600), and the trip windows `risk.inv.trip.ai_window_s` (3600) and `risk.inv.trip.engine_window_s` (600). Other namespaces, class H, AI reach NEVER: `paper.starting_equity_usd` (10000), `paper.fee.taker_rate` (0.0005), `paper.fee.maker_rate` (0.0002), `data.max_age_ms.depth_snapshot` (5000), `data.max_age_ms.instrument_spec` (3600000), `recon.account_max_age_ms` (10000); `exec.risk.max_verdict_age_ms` (5000) and `exec.intent.ttl_s` (60) moved from the deferred table with their EXECUTION section 13 defaults; `exec.risk.max_verdict_age_ms` is 30000 since the user's APPROVAL-VALIDITY-30S-20261122 (15000 by APPROVAL-VALIDITY-15S before).

Coin map keys (multi-venue task MV2, 2026-10-16; class C, AI reach NEVER; every source starts with "proposed default, not financial advice, to be calibrated"): `map.max_price_dev` (0.02, in (0, 0.5]: two venues' prices per coin agree within it before a cross-venue name match or a multiplier counts, and the alias check's distance to a power of ten), `map.confirm_reads` (2, 2 to 100 agreeing price reads), `map.confirm_gap_s` (60, 1 to 86400 seconds between the first and the last of them) and `map.alias_rho` (0.95, in (0, 1]: the 1-minute return correlation over 1440 bars at which a coin listed off Binance is an alias suspect). `trader_domain.coin_map.CoinMapPolicy` takes them from the composition root.

Aggregate layer keys (multi-venue task MV14, 2026-10-23; every source starts with "proposed default, not financial advice, to be calibrated (multi-venue task MV14)"; `trader_domain.risk_aggregate.AggregatePolicy` reads each by its exact name and `trader_domain.risk_limits.AGGREGATE_DIRECTIONS` holds their tighter directions): `risk.limits.agg.one_venue_per_underlying` (bool, default true, true is tighter; class H, AI reach NEVER, HUMAN rows only as every `risk.limits.*` key: one bet per coin across the venues, so a position, working entry or reservation of a coin on one venue gives `RISK.UNDERLYING_HELD_ON_OTHER_VENUE` to an entry on that coin on any other venue, whatever its side; it is held outside the hashed `RiskLimitSet`, whose hash is unchanged), `exec.manual.lock_scope` (`SYMBOL` or `UNDERLYING`, default `UNDERLYING`, the tighter; class H, AI reach NEVER: a manual trade of the user locks its coin on every venue for the bot, or with `SYMBOL` its instrument only) and one `venue.<venue>.trading_enabled` per venue of `VenueId` (`venue.binance.trading_enabled`, `venue.bybit.trading_enabled`, `venue.okx.trading_enabled`, and `venue.kraken.trading_enabled` with Kraken; bool, default true, false is tighter; class H, AI reach NEVER: the user's switch, OFF stops new entries on that venue only, its positions stay protected and managed). The escalation and contagion keys of the task (`risk.limits.agg.venue_drawdown_escalation`, `risk.inv.agg.escalation_window_s`, `risk.limits.agg.contagion_resume_multiplier`) are not registered: Phase 4 plan amendment 7 removed those rules.

Keys the AI can never reach, neither to read nor to write: every class H key (except the non-sensitive projections named above), `inv.*`, all secrets, `bench.*`, the exchange account setup (margin type, position mode, asset mode) and withdrawal-related settings. Readable but never writable: `risk.inv.*` and `universe.eligible.*` (class C). The hard limits `risk.limits.*` are the user's: no AI path reads or writes them, and the tools `get_risk_limits` and `set_risk_limits` of section 3 are void for them (RULES-PRECEDENCE void row 1; Phase 4, 2026-10-15). So are the promotion criteria `promo.*`, and the tools `get_promotion_policy` and `set_promotion_policy` are void (RULES-PRECEDENCE void rows 1 and 4; brain plan B0, 2026-10-15); both namespaces take HUMAN rows only. Writable only through the audited governance tool: the active universe (`set_active_universe`), by RISK_GOVERNOR; strategy versions are proposals only (`propose_strategy_version`); watches (`create_watch`) and decisions are the AI's own records.

## 3. Tool catalogue

Detailed schemas belong to TOOLS.md. This section fixes the names, classes, purposes, role access and mode enablement.

Role groups: `ADV` = the eight advisor roles (SCREENER, MARKET_ANALYST, NEWS_ANALYST, BULL_ANALYST, BEAR_ANALYST, RISK_ANALYST, EXECUTION_ANALYST, PORTFOLIO_ANALYST); `FD` = FINAL_DECISION; `PM` = POSITION_MANAGER; `TR` = TRADE_REVIEWER; `RA` = RESEARCH_ANALYST; `RG` = RISK_GOVERNOR; `ALL` = every group. The group is the maximum; the `tool_profile` of one episode is the intersection of the group with the cycle type and the lens (TOOLS.md), so an episode sees a short list.

Mode letters: O = OBSERVE, P = PAPER, S = SHADOW, L = LIVE (both tiers). `OPSL` = enabled in all online books. BACKTEST and SIMULATION run no AI episode (2.3), so no tool is enabled there. For TRADE tools the letter also names the effect of a NEW entry on that book: O recorded only (`MODE.RECORDED_ONLY`), P virtual fills on `PaperBroker`, S validated through the real adapter with nothing sent, L real orders. A call that targets an existing trade or order takes that object's book instead (BK-02, rule 8 below).

Form A roles do not call tools: the facts of the READ and ANALYSIS tools they need are put into the Evidence Pack. The catalogue applies to Form T episodes.

| Tool | Class | Purpose | Roles | Modes | Replaces (spec names) |
|---|---|---|---|---|---|
| `get_market_data` | READ | Snapshot for symbols: last, mark, index, bid and ask, spread, 24h statistics, next funding time, data age | ALL | OPSL | M§57, A§4 |
| `get_candles` | READ | OHLCV for a symbol and timeframe from the local store | ALL | OPSL | M§13 |
| `get_order_book` | READ | Depth snapshot from the maintained local book with imbalance and spread | ALL | OPSL | M§57, A§4 |
| `get_funding_rate` | READ | Current, predicted, next time, history | ALL | OPSL | A§4 |
| `get_open_interest` | READ | Current and stored history (polled) | ALL | OPSL | A§4 |
| `get_liquidations` | READ | Liquidation-stream sample, labelled SAMPLE | ALL | OPSL | M§12 |
| `get_positions` | READ | Open trades: side, size, entry, mark, unrealized result in R, liquidation distance, ADL rank, protection status; optional symbol filter | ALL | OPSL | M§57, A§4 `get_position_status` |
| `get_balance` | READ | Equity and margin as fractions; absolute values only if `privacy.external_absolute_values` (false, RD-Q-21); local-model episodes may receive absolute equity (RD-Q-21; the mechanism is for TOOLS to specify) | ALL | OPSL | M§57, A§4 |
| `get_open_orders` | READ | Working orders from both stores (kind ORDER and ALGO) | ALL | OPSL | M§57, A§4 |
| `get_order_status` | READ | Exchange-verified state of one order by client or exchange id; the call that follows any `UNKNOWN_OUTCOME` | ADV, FD, PM | OPSL | A§4, A§17 |
| `get_trade_history` | READ | Closed trades and fills with R, costs, regime, causes | ALL | OPSL | M§57 |
| `get_portfolio_state` | READ | Exposure by direction, correlation clusters, open risk in R, drawdown, daily and weekly result, utilization of the current limits | ALL | OPSL | A§40, M§43 |
| `get_system_status` | READ | System state, book and ceiling, AAL, entry-gate reasons, symbol states, data freshness, clock, power, provider health summary, active watches | ALL | OPSL | A§41, A§43 |
| `analyze_market` | ANALYSIS | Deterministic feature pack per symbol (trend state per timeframe, key levels, volatility, volume, divergences); facts, not a recommendation | ALL | OPSL | A§4 |
| `calculate_indicators` | ANALYSIS | Requested indicators for requested timeframes | ALL | OPSL | A§4 |
| `get_market_regime` | ANALYSIS | `RegimeState` with confidence | ALL | OPSL | M§14 |
| `get_multi_timeframe_view` | ANALYSIS | Alignment or conflict across the eight timeframes | ALL | OPSL | M§13 |
| `get_volume_profile` | ANALYSIS | Volume profile for a window | ALL | OPSL | A§36 |
| `get_correlation_matrix` | ANALYSIS | Correlations and clusters over a window | ALL | OPSL | M§43 |
| `get_opportunities` | ANALYSIS | Ranked Opportunities with score and breakdown | ALL | OPSL | M§15, A§39 |
| `estimate_execution` | ANALYSIS | Expected spread, slippage, fees and fill quality for a side and size | ALL | OPSL | M§19 |
| `create_watch` | ANALYSIS | Register a deterministic trigger (level cross, indicator condition, time, funding or OI change) with TTL and cycle type; bounded by `ai.watch.max_active` | FD, PM, RA | OPSL | A§25 |
| `cancel_watch` | ANALYSIS | Remove a watch | FD, PM, RA | OPSL | A§25 |
| `calculate_risk` | RISK | Risk Engine dry run for a hypothetical Trade Intent: verdict, clipped size, maximum loss, risk/reward, reason codes, limit-set version; no side effects | ADV, FD, PM, RG | OPSL | M§57, A§20 `calculate_trade_risk` |
| `get_risk_limits` | RISK | Current `RiskLimitSet` and utilization | ALL (RG: structured projection, TOOLS.md 2.5) | OPSL | A§19 |
| `get_promotion_policy` | RISK | Current `PromotionPolicy` and the stage of each strategy version | ALL (RG: structured projection, TOOLS.md 2.5) | OPSL | UD-17 |
| `set_risk_limits` | RISK | Author a new `RiskLimitSet` version with rationale and evidence references; audited before it takes effect; effective from the next Risk evaluation | RG | OPSL | UD-17 |
| `set_promotion_policy` | RISK | Author a new `PromotionPolicy` version with rationale and evidence references | RG | OPSL | UD-17 |
| `set_active_universe` | RISK | Change `universe.active_set` inside the eligibility rule | RG | OPSL | A§38, A§39 |
| `request_limit_review` | RISK | Queue a GOVERN cycle with reason and evidence references | FD, PM, TR, RA | OPSL | UD-17 |
| `submit_order` | TRADE | Create a Trade Intent for ENTER_LONG, ENTER_SHORT or ADD: symbol, side, order type (MARKET or LIMIT), sizing as a risk fraction or notional fraction, mandatory protection block (stop; optional take-profit or trailing), thesis reference, invalidation, `decision_id`, optional `opportunity_id` (an AI-initiated entry uses the triggering event id as `trigger_ref`). Returns the intent state, the Risk verdict and the exchange-verified order state as it becomes known. It never calls the exchange itself | FD; PM for ADD on an open trade only | OPSL | M§57, M§58 EXECUTE_TRADE, A§4 `place_order`, A§15 `place_limit_order`, `place_market_order` |
| `cancel_order` | TRADE | Cancel one working order by id (never blanket) | FD, PM | OPSL | M§57, A§4, A§15 |
| `replace_order` | TRADE | Change price or quantity of a working LIMIT order | FD, PM | OPSL | A§4 `modify_order`, A§15 `replace_order` |
| `modify_protection` | TRADE | Move or replace stop, take-profit or trailing of an open trade; tightening is always allowed, loosening is a risk increase evaluated by the Risk Engine; place-new-then-cancel-old when the exchange permits (BX-DC-08) | FD, PM | OPSL | M§57, A§15 `place_stop_order`, `place_take_profit` |
| `close_position` | TRADE | Reduce-only close with `fraction` in (0, 1]; method MARKET or LIMIT | FD, PM | OPSL | M§57, A§4, A§15 |
| `pause_trading` | TRADE | AI self-pause for at most `ai.pause.max_s` (`NTC.SELF_PAUSE`); can never lift STOP LIVE or any other gate | FD, PM | OPSL | A§42 (AI side) |
| `query_journal` | MEMORY | Filtered retrieval of past trades, decisions, mistakes, lessons | ALL (RG: structured projection of the kinds TRADE, DECISION, MISTAKE, ADVISOR_OUTPUT, TOOLS.md 2.5) | OPSL | A§11, A§27 |
| `get_setup_statistics` | MEMORY | Sample size, win rate, average R, maximum drawdown, regime, confidence, last observed, validation status including `INSUFFICIENT_DATA` | ALL | OPSL | M§41 |
| `get_lessons` | MEMORY | Validated lessons and rules | ALL except RG | OPSL | A§11 |
| `write_lesson` | MEMORY | Store a candidate lesson with evidence references; never changes live behaviour (M§28) | TR, RA | OPSL | A§11, A§28 |
| `get_playbook` | MEMORY | The active Strategy Version's playbook and known weaknesses | ALL except RG | OPSL | M§36 |
| `get_news` | RESEARCH | News items with source, timestamp and reliability (M§74); untrusted text | NEWS_ANALYST (lenses NEWS, SENTIMENT), RA | OPSL | A§4 |
| `get_sentiment` | RESEARCH | Sentiment data where legitimately available | NEWS_ANALYST (lenses NEWS, SENTIMENT), RA | OPSL | M§12 |
| `get_onchain_metrics` | RESEARCH | On-chain metrics where available; text-free structured result | ADV, FD, RA | OPSL | M§12 |
| `get_macro_context` | RESEARCH | Macro calendar and cross-asset correlations where available; text-free structured result | ADV, FD, RA | OPSL | M§12 |
| `run_backtest` | RESEARCH | Start a job: a deterministic Strategy Spec over a period with fees, slippage and funding; returns `job_id`; lowest priority | RA | OPSL | M§57 |
| `run_simulation` | RESEARCH | Start a job: replay with fault injection or an execution-model sweep; returns `job_id` | RA | OPSL | M§57 |
| `get_job_result` | RESEARCH | Result of a job | RA; RG (structured projection, TOOLS.md 2.5) | OPSL | M§34 |
| `propose_hypothesis` | RESEARCH | Record a hypothesis for the Lab | RA | OPSL | M§28 |
| `propose_strategy_version` | RESEARCH | Create a Strategy Version at stage LAB (data, never code); promotion only by `Promo` | RA | OPSL | M§36 |
| `get_strategy_report` | RESEARCH | Evidence, stage and Champion/Challenger comparison of a version; without an id it lists versions | RA, FD; RG (structured projection, TOOLS.md 2.5) | OPSL | M§37 |

Binding rules for every tool:

1. Names are lower-case snake_case ASCII, at most 40 characters. `tools/list` is static and deterministically ordered; the list does not change with mode; mode enforcement returns `MODE_BLOCKED` from Core (MCP-21, TC-11, TC-12).
2. Every result uses the envelope of 2.12 (twice: serialized JSON in a text block and `structuredContent`, TC-02). Domain outcomes are normal results; `isError` is only for argument and infrastructure faults (TC-03).
3. Write tools are executed by Core as detached tasks. A cancellation, a CLI SIGTERM or a shim crash only abandons the wait. At the shim deadline a write returns `UNKNOWN_OUTCOME` with the `client_order_id` and the instruction to call `get_order_status`; it is never retried (TC-04, TC-06, INV-08).
4. Sizing is requested as a fraction of equity at risk (preferred) or a notional fraction; Core converts to quantity using exchange filters and the current limits (D-28). Effective leverage is the minimum of the intent request, the current limit and the exchange bracket (INV-14).
5. There is no tool for margin type, position mode, asset mode, transfers, withdrawals, credentials, class H or C configuration, resuming after STOP LIVE or EMERGENCY, or enabling LIVE (INV-14, INV-15, TC-13).
6. Results are bounded to `runtime.tool.max_result_chars` and paginated (TC-07). All tool calls are logged with `tool_call_id`, argument hash and result hash (PRV-15). Tool annotations are hints; enforcement is in Core (TC-10).
7. Text returned by `get_news`, `get_sentiment` and any exchange string is untrusted data (D-29).
8. Book routing (BK-01..BK-05, INV-19). The "Modes" letters say where a NEW entry lands for each book; a TRADE tool call that targets an existing trade or order lands in that object's own book. `close_position`, tightening `modify_protection`, `cancel_order` of a non-protective own order and a `replace_order` that does not increase quantity are executed on the LIVE book for a LIVE-book object whatever the ceiling, `live_authorized` or STOP LIVE says, in every system state in which exchange writes are permitted; they are never answered `OK` with `book` SHADOW. `submit_order` for ADD, a quantity-increasing `replace_order` and a loosening `modify_protection` on a LIVE-book object are refused (`MODE_BLOCKED`) when the entry gate is closed, never virtualised.
9. Raw news and sentiment text is served only to NEWS_ANALYST and RESEARCH_ANALYST (AI_AGENT I-2); FINAL_DECISION and the other advisors receive news only as validated `sch.news` items inside the Evidence Pack.
10. The RISK_GOVERNOR profile is structure-only: it contains no tool that returns raw external text or AI-written free text; the tools marked "structured projection" return only numbers, ids, hashes and members of closed enums to RG (TOOLS.md 2.5). This is the control behind the second-order-injection requirement of SECURITY.md SC-D07.

Retired spec names (never used in the documents): `place_order`, `place_limit_order`, `place_market_order` become `submit_order`; `place_stop_order` and `place_take_profit` become the `protection` block of `submit_order` and later `modify_protection`; `modify_order` becomes `replace_order`; `calculate_trade_risk` becomes `calculate_risk`; `get_position_status` becomes `get_positions` with a symbol filter; `EXECUTE_TRADE` (M§58) is the act of calling `submit_order`.

## 4. Document map

### 4.1 Documents, scope and the one place each artifact is defined

| Code | Document | Scope | Must consume |
|---|---|---|---|
| AR | ARCHITECTURE | Context, process model and trust zones, component registry, event flow, mode ladder and system state machine, entry gate and NTC registry semantics, database architecture, final loop, 20-phase plan and test strategy gates | runtime §3, §9, §11; providers §7.1 |
| AP | AI_PROVIDERS | Provider abstraction and plugin interface, `AIRequest`/`AIResponse`, Provider Manager and state machine, Budget Governor, Router, performance learning and calibration, first-run provider setup, probes, failure handling | providers (all) |
| AG | AI_AGENT | Roles and prompts policy, cycles, episodes, debate and consensus, self-critique, Decision schema semantics, position management and exit intelligence, decision log, memory use, Evidence Pack content rules, no-hallucination checks | providers §7, runtime §3, §7 |
| TL | TOOLS | Tool schemas, result envelope, MCP shim contract, role and mode enforcement, structured-output schemas (Decision, Trade Intent, advisor outputs) | runtime §4-§7; binance §15 |
| EX | EXECUTION | Exchange adapter interface, Binance adapter, OMS, order, trade and intent state machines, idempotency, protective orders, Position Guard, execution authority, `PaperBroker` and fill model | binance (all) |
| RC | RECONCILIATION | Reconciliation procedures and matrix, crash and internet recovery, unknown-outcome resolution, stream handling, protection join, freezing rules | binance §7, §12, §15 |
| RK | RISK_PORTFOLIO | `RiskLimitSet` schema, Risk Engine checks and order, sizing function, INV-05 rule, adaptive risk, compounding, portfolio metrics, benchmarks, UD-17 residual risk | binance §10, §11 |
| MI | MARKET_INTELLIGENCE | Market data ingestion, features, multi-timeframe, Regime Engine, Opportunity Engine, news and on-chain adapters, universe eligibility | binance §13, §14 |
| LR | LEARNING_RESEARCH | Learning loop, autopsies, missed opportunities, counterfactuals, patterns, Strategy Lab, backtest engine, anti-overfitting, versioning, Champion/Challenger, promotion template, research schedule and reports | providers §7.3 |
| SC | SECURITY | Threat model, secrets, isolation levels, authority model, audit log, GO LIVE gate, human controls, AdminApi, prompt-injection posture | runtime §8, §10 |
| DP | DEPLOYMENT_DESKTOP | Installer and wizard, stack and pins, configuration mechanics, dashboard pages, notifications, autostart, power and time setup, Docker optionality, test and CI process | runtime §11-§13 |

Single-definition rule: an artifact is defined in exactly one document; the others cite it.

| Artifact | Defined in |
|---|---|
| Decision, Trade Intent, advisor output JSON schemas; result envelope schema | TL |
| `AIRequest`, `AIResponse`, provider state machine, probe list, routing tables | AP |
| Role prompts policy, cycle plans, debate protocol, decision-log record | AG |
| Full order, trade and intent transition tables; fill model | EX |
| Reconciliation matrix and resolution procedures | RC |
| `RiskLimitSet` schema, sizing function, clip rules | RK |
| Regime classifiers, Opportunity score, Evidence facts | MI |
| Strategy Spec format, validation procedure, promotion template, report templates | LR |
| Threat model, isolation, GO LIVE gate procedure, AdminApi, audit record format | SC |
| Installer, wizard, configuration mechanics, dashboard pages, notification channels, CI | DP |
| System state machine, entry gate, NTC semantics, event flow, mode ladder behaviour | AR |

### 4.2 Every M§ section has exactly one primary owner

| M§ | Title | Owner | Also uses |
|---|---|---|---|
| 1 | Role | AR | |
| 2 | Primary objective | AR | AG, RK, LR |
| 3 | Multi-AI architecture | AP | AG, AR |
| 4 | User AI subscriptions | AP | SC, DP |
| 5 | AI provider manager | AP | DP, AG |
| 6 | Multi-AI decision system | AG | AP, TL |
| 7 | AI ensemble mode | AG | AP |
| 8 | AI task router | AP | AG |
| 9 | AI provider performance learning | AP | LR |
| 10 | Final decision authority | SC | RK, AG |
| 11 | Structured AI output | TL | AG, AP |
| 12 | Market intelligence | MI | AG |
| 13 | Multi-timeframe analysis | MI | AG |
| 14 | Market regime engine | MI | LR |
| 15 | Opportunity detection | MI | AG |
| 16 | Bull/bear debate | AG | |
| 17 | AI self-critique | AG | |
| 18 | Trading engine | EX | AR |
| 19 | Order management system | EX | RC |
| 20 | Order state reconciliation | RC | EX |
| 21 | Idempotency | EX | RC, TL |
| 22 | Position management | AG | EX |
| 23 | Exit intelligence | AG | EX, LR |
| 24 | Protective orders | EX | RC, RK |
| 25 | Risk engine | RK | SC, EX |
| 26 | No martingale | RK | AG |
| 27 | Daily $3,000 objective | RK | DP |
| 28 | Autonomous learning engine | LR | AG |
| 29 | Loss autopsy engine | LR | AG |
| 30 | Winning trade autopsy | LR | |
| 31 | Missed opportunity engine | LR | MI |
| 32 | Counterfactual analysis | LR | |
| 33 | Pattern discovery | LR | MI |
| 34 | Strategy lab | LR | |
| 35 | Anti-overfitting | LR | |
| 36 | Strategy version control | LR | |
| 37 | Champion/challenger | LR | RK |
| 38 | AI research engine | LR | AG |
| 39 | Regime change detection | LR | MI |
| 40 | Knowledge decay | LR | AP |
| 41 | Structured learning memory | LR | AG, TL |
| 42 | Statistical validation | LR | AP |
| 43 | Portfolio intelligence | RK | MI |
| 44 | Adaptive risk | RK | |
| 45 | Compounding engine | RK | |
| 46 | Million-dollar objective | RK | DP |
| 47 | Learning from every trade | LR | AG |
| 48 | AI provider memory | AP | LR |
| 49 | Autonomous AI research schedule | LR | AG |
| 50 | Daily AI research report | LR | DP |
| 51 | Weekly strategy review | LR | DP |
| 52 | Never learn by gambling | LR | AR, RK |
| 53 | Modes | AR | LR, SC, EX |
| 54 | Emergency system | AR | EX, RC, AP, SC |
| 55 | Fail-safe | AR | RC, MI |
| 56 | Security | SC | DP |
| 57 | AI tool permissions | TL | SC, AG |
| 58 | Execution authority | EX | TL, RK |
| 59 | Database | AR | DP, SC |
| 60 | Recommended stack | DP | AR |
| 61 | Event-driven architecture | AR | AG, MI |
| 62 | Dashboard | DP | SC, RK |
| 63 | AI decision log | AG | SC, LR |
| 64 | Audit log | SC | AR |
| 65 | Crash recovery | RC | AR, DP |
| 66 | Internet interruption | RC | EX |
| 67 | Provider failure | AP | AR, AG |
| 68 | Future AI plugin system | AP | |
| 69 | Provider-agnostic AI message format | AP | TL |
| 70 | AI model routing | AP | AG |
| 71 | AI consensus quality control | AG | AP |
| 72 | AI confidence calibration | AP | AG |
| 73 | No hallucinated market data | AG | TL, MI |
| 74 | News / external information | MI | AG |
| 75 | Backtest engine | LR | EX |
| 76 | Paper trading | EX | LR |
| 77 | Live trading safety | SC | AR, DP |
| 78 | Testing | DP | all |
| 79 | Installer | DP | SC, AP |
| 80 | First-run AI provider setup | AP | DP |
| 81 | Configuration | DP | SC |
| 82 | Notifications | DP | |
| 83 | No guarantees | RK | all |
| 84 | Development methodology | AR | all |
| 85 | Development rule | AR | all |
| 86 | Final system loop | AR | AG |
| 87 | Final philosophy | AR | |

Count per owner: AR 11, AP 12, AG 9, TL 2, EX 6, RC 3, RK 8, MI 5, LR 21, SC 4, DP 6; total 87.

### 4.3 A§ sections (secondary specification), primary owner

| Owner | A§ sections |
|---|---|
| AR | A§2, A§21, A§25, A§26, A§34, A§35, A§41, A§45, A§46, A§47 |
| AP | A§3, A§23, A§24, A§33 |
| AG | A§1, A§5, A§6, A§7, A§8, A§9, A§10, A§11, A§12, A§27, A§36, A§37, A§44 |
| TL | A§4, A§15 |
| EX | A§13, A§18, A§30 |
| RC | A§14, A§16, A§17 |
| RK | A§20, A§40 |
| MI | A§38, A§39 |
| LR | A§28 |
| SC | A§19 (departed from by UD-17, see D-09), A§29, A§31, A§32, A§42 |
| DP | A§22, A§43 |

A§ sections that duplicate an M§ section follow the M§ owner when the topics coincide (for example A§24 and M§70 both go to AP). Total 47.

## Spec coverage

| M§ | A§ | Where addressed in this file |
|---|---|---|
| 1 | 2, 22 | D-01, D-22, 1.1, 1.9 |
| 2 | 1, 47 | D-32, 1.3, INV-17 |
| 3, 4, 5 | 3, 33 | D-05, D-34, 2.5, 1.2 |
| 6, 7 | 8, 10 | 1.3, D-20, 2.6 |
| 8, 9, 48, 70, 71, 72 | 24 | D-19, 1.8 |
| 10 | 19 | D-09, 1.4, 1.5 (DEP-01) |
| 11 | 15 | INV-11, 0.5, 1.2, 2.12 |
| 12, 13, 14, 15 | 38, 39 | 2.2 (`Intel`, `OppEngine`), 2.7, section 3 ANALYSIS tools |
| 16, 17 | 9, 10 | 1.3, 2.6 |
| 18, 19 | 30 | 2.2 (`Adapter`, `OMS`), 2.11, 2.13 |
| 20, 21 | 14, 16, 17 | D-25, D-26, INV-07..INV-09, 2.11 (including the edges to UNKNOWN), 2.13 (`leg`, `decision_id`), 1.2 (reconstructed Decision) |
| 22, 23 | 12, 37 | 2.8, section 3 TRADE tools and rule 8, BK-03, INV-19 (b) |
| 24 | 18 | INV-01, INV-02, D-25 |
| 25, 26, 44, 45 | 20 | D-09, INV-05, INV-06, 1.5, 2.14 |
| 27, 46, 83 | | D-32, INV-17, 0.1 rule 5 |
| 28-42, 47, 49-52, 75 | 11, 27, 28 | D-11, D-12, 1.7, 2.3, 2.9; M§52 is departed from for the first real money (DEP-07, open conflict C1) |
| 43 | 40 | 2.2 (`Portfolio`), section 3 (`get_portfolio_state`, `get_correlation_matrix`) |
| 53 | 21 | D-06, D-07, D-14, 1.4 (RUN), 2.3 (BK-01..BK-06), 2.4; departed from for the first real money by the user's answer RD-Q-29 clarification (DEP-07, 2.3 Rules) |
| 54, 55 | 41, 42 | D-13, D-16, 2.4, 2.12 (NTC), BK-03 (emergency and `Guard` actions reach the LIVE book) |
| 56, 57 | 31, 32, 4 | D-27, D-29, INV-12, 1.1, 1.2 (lockdown assurance, C-1..C-4), section 3 |
| 58 | 13 | INV-03, D-04, `submit_order` |
| 59 | | D-17, 1.10 |
| 60 | | D-35, D-03 |
| 61 | 25, 26 | D-21, 2.10 |
| 62 | 43 | D-03, 2.4 (activity status) |
| 63, 64 | 27, 44 | D-18, 2.1 (Decision, `origin`), 2.13 (`decision_id`), 1.10 |
| 65, 66 | 16 | D-22, 1.9 |
| 67 | 41 | D-13, 1.11 |
| 68, 69 | | 2.5, 1.2 |
| 73 | | INV-18, 1.2 |
| 74 | | 2.10 (`NEWS_EVENT`), section 3 (`get_news`) |
| 76 | | 2.3 |
| 77 | 21 | D-15, 1.4, INV-19 (a) |
| 78 | | D-36, 2.3 (SIMULATION) |
| 79, 80 | | 2.5, 1.4 (RUN) |
| 81 | | D-30, 2.14 |
| 82 | | D-38 |
| 84, 85 | 46 | D-36 |
| 86 | 45 | 1.3, 2.10 |
| 87 | | 0.1 rule 5, D-09 |

A§ numbers not named in the table are covered as follows: A§5, A§6, A§7 (AI as orchestrator, trading loop, ability to say no) in 1.2, 1.3 and 2.8 (NO_TRADE); A§23 (local AI) in D-33 and 2.5; A§29 (the AI never modifies production code) in D-08, D-34 and 4.3, owner SC: changes to code, CLI versions and tool definitions are human-approved maintenance, and the AI changes only data (limits, policy, strategy versions); the one recorded departure is DEP-02 (1.5): for data-only strategy versions the human approval step is replaced by `Promo` under the AI-approved policy; A§34 and A§35 (software is the tool layer, not the trader) in D-01 and 2.2; A§36 (example session) in 1.2 and 1.3.

## Assumptions and REQUIRES_VERIFICATION

Assumptions:

| ID | Assumption |
|---|---|
| A-01 | One user, CCR2116 Linux runtime with separate approved containers and the hash-pinned native Python runtime from the current Linux locks. The old Windows 11 Pro laptop/Python 3.14.6 inventory is historical development evidence only; it is not a Linux gate pin or runtime-version assertion. |
| A-02 | At isolation level L1 the harness restriction is a policy control, not an OS boundary (RT §8); L2 or L3 is the stronger option and is optional: GO LIVE runs at L1 by the user's decision (RD-Q-17/18/19 resolution, DEP-06). |
| A-03 | Event-driven episode volume fits the subscription limits; no volume figure is asserted (providers A-03). |
| A-04 | The research facts dated 2026-10-08 are current; provider and exchange documentation moves quickly (RSK-01, BX-DC-18). |
| A-05 | Facts read through a summarising fetch tool (the FETCH and extract classes) are re-read in a browser before the implementation phase. |
| A-06 | Deterministic Strategy Specs can express the setups the Lab will test (D-12); if not, the AI overlay can only be evaluated forward. |
| A-07 | The user accepts the UD-17 design and the residual risk of 1.5, including items 8 to 11 and DEP-05..DEP-11 added on 2026-10-09 (the user chose each departure in `spec/readme-answers.md`). |
| A-08 | Class H configuration is edited by the human as setup and maintenance, not as an operating decision; UD-17's "exactly two actions" refers to operating actions. |
| A-09 | PySide6 and SQLAlchemy availability for Python 3.14 comes from PyPI project pages read through a fetch extract on 2026-10-08. |
| A-10 | A Linux runtime/container update, crash or router power loss can restart `core` at any time while real positions are open, so continued management of those positions must not depend on an operator action or on the ceiling: the BK rules and INV-19 (b) provide it (review F-04, F01). |
| A-11 | The Codex lockdown assertion is detective only, and no Codex built-in is assumed to be disabled, until PRB-08 refusal evidence exists on this machine and is current for the pinned CLI version (1.2, C-1). |
| A-12 | Added 2026-10-09. The plans held are Claude Max (5x or 20x; the exact tier is recorded in the setup wizard) and ChatGPT Plus (RD-Q-25); budgets are sized at the Max class for Claude and the Plus class (5-hour allowance, smaller budget) for Codex. The Claude account is the same account that builds the software, with a shared pool (RD-Q-23). |
| A-13 | Added 2026-10-09. No Binance demo account exists or will be created (RD-Q-29); the built program never asks for one. The exchange is first reached with real money, so contract tests prove our handling only. |
| A-14 | **Historical platform record (old no-off-PC/Windows location assumption superseded by Linux runtime and mandatory e-mail amendment; no new second-factor rule)** Added 2026-10-09. No second factor exists anywhere (RD-Q-19) and no off-PC alert exists (RD-Q-44); the PC is the only place where the user is told anything. |

REQUIRES_VERIFICATION register (each closes by the named probe or document):

| ID | Item | Closes by |
|---|---|---|
| G-RV-01 | PySide6 6.12.0 and SQLAlchemy 2.1.4 install and import on Python 3.14.6; Alembic support for 3.14. PIN MOVED 2026-10-09 per D2: the pins are now PySide6 6.11.2 and SQLAlchemy 2.1.3 (cooldown of 3 days). Evidence 2026-10-09 (`docs/evidence/step-1b/vp08-d2/`): VP-08 install and import PASSED for the pinned set on CPython 3.14.6 in clean venvs built from the locks (runtime lock: 20 of 20 imports, including SQLAlchemy 2.1.3, Alembic 1.20.0 and Pydantic 2.13.5; ui-shell lock: PySide6 6.11.2, 3 of 3). The Alembic `create_table` and `add_column` behavioural check was run by hand for the earlier lock (SQLAlchemy 2.1.4) and was not repeated for 2.1.3 in this record | VP-08 |
| G-RV-02 | Whether concurrent `claude -p` episodes on one profile directory are safe (`budget.claude_cli.max_parallel`) | PRB-03 extension |
| G-RV-03 | Whether `order/test` checks balance and margin, and its coverage, for the SHADOW rung | BX-PROBE-18, which can run only against the live host because no demo account exists (RD-Q-29). DECIDED by EXECUTION 2026-10-09 (review finding DA-08): accepted as a no-effect probe (it creates no order), but not a gate and optional; it needs the trade key, so it runs at the earliest in Phase 13 after the user has entered that key; until it has run the coverage is UNPROVEN and SHADOW validation is the local filter checks |
| G-RV-04 | Callability of `GET /sapi/v1/account/apiRestrictions` by a futures key and the meaning of its fields (GO LIVE package) | BX-PROBE-15 |
| G-RV-05 | **Historical platform record (retired Windows-only probe target; actual Linux lifecycle/permission/profile proof must be independent)** Job Object kill semantics and orphan processes for provider CLIs on native Windows | PRB-06 |
| G-RV-06 | The MCP era each CLI speaks and the SDK's dual-era stdio behaviour | RV-01, VP-01..03, VP-14 |
| G-RV-07 | Dashboard controls: Host and Origin handling, cookie flags, fragment handling, SSE cross-origin | VP-10 |
| G-RV-08 | **Historical platform record (retired Windows-only probe target; actual Linux lifecycle/permission/profile proof must be independent)** `ctl watch` as a repeating Task Scheduler task; Task Scheduler defaults and DPAPI/Credential Manager under `InteractiveToken` | RV-18, VP-12 |
| G-RV-09 | **Historical platform record (retired Windows-only probe target; actual Linux lifecycle/permission/profile proof must be independent)** Suspend/resume notification API and Modern Standby behaviour on this laptop | RV-16, VP-05 |
| G-RV-10 | Whether provider terms and usage policies permit unattended event-driven use of Claude and ChatGPT subscriptions, and whether own-account autonomous digital-asset trading without per-decision human review is within their financial-use rules (Anthropic Usage Policy high-risk finance, Consumer Terms s3 item 9; OpenAI terms unread); Google written confirmation (not requested, RD-Q-24). The user accepted the risk from the start (RD-Q-22), so this item stays open as a residual risk; scheduled use is gated only by the constraints kept in D-05 (OpenAI terms read first for Codex; a vendor no disables the provider). ALIGNED 2026-10-29: those constraints are void with AP-40 (RULES-PRECEDENCE), so nothing gates scheduled use on this item; it stays a residual risk, Gemini included (connected since 2026-10-15 and 2026-10-23) | PRB-10, PRB-11, PRB-20 (PRB-12 not requested; optional since 2026-10-23); none is a gate |
| G-RV-11 | Ed25519 acceptance on `fapi` REST; the demo-host half and BX-PROBE-01 are NOT_APPLICABLE (no demo account, RD-Q-29) | BX-PROBE-14, a signed read against the live host |
| G-RV-12 | Statistical floor value and methods (bootstrap, McNemar, Holm or Benjamini-Hochberg, shrinkage) are suitable for the sample sizes that occur | LEARNING_RESEARCH.md |
| G-RV-13 | Design-effect heuristic for correlated provider votes (R-11) | AI_PROVIDERS.md, PAPER measurements |
| G-RV-14 | Candidate local models fit and conform on the RTX 4060 8 GiB | PRB-14, PRB-15 |
| G-RV-15 | **Historical platform record (retired Windows-only probe target; actual Linux lifecycle/permission/profile proof must be independent)** Codex lockdown on native Windows: that the sandbox plus configuration refuse every built-in (shell, web, `apply_patch`, plan and update tools) in `codex exec` with an MCP server; that per-run `-c` overrides and the dedicated `CODEX_HOME` can express the whole lockdown including `[mcp_servers.trader]`; the `item.*` payload fields, item type names and the set of benign kinds (model message, reasoning) the fail-closed watch accepts; whether a Codex update adds built-in tools | PRB-08 (refusal evidence, C-1), CX-10 |
| G-RV-16 | Claude `system/init`: exact field shape, that it is emitted before the first model turn and before any tool can run, and the interaction of `--tools ""` with ToolSearch | PRB-03 |

## Open questions for the user

At most ten, each with the default the architecture will follow unless you answer otherwise. Nothing decided by UD-01..UD-07 or UD-17 is asked again.

| ID | Question | Recommended default |
|---|---|---|
| Q-01 | ANSWERED 2026-10-09 (RD-Q-40): yes; English now, Arabic (right-to-left) later. Use a local web dashboard on 127.0.0.1 (a browser tab or app window) instead of a native PySide6 window as the main UI (D-03)? | Web dashboard now; consider a PySide6 tray and toast shell at Phase 17 |
| Q-02 | ANSWERED 2026-10-09 (RD-Q-41, README default adopted): keep SHADOW. Keep SHADOW as its own rung between PAPER and CONTROLLED_LIVE (D-06), or fold it into PAPER? | Keep it: it rehearses the live path on real equity without sending an order |
| Q-03 | ANSWERED 2026-10-09 (RD-Q-13, README default adopted): no. After a crash or restart, may real entries resume by themselves if the earlier GO LIVE is still valid (D-15)? | No. Position management resumes automatically after reconciliation; new real entries need GO LIVE again |
| Q-04 | ANSWERED 2026-10-09 (RD-Q-06): yes; RD-Q-10 adds that the slew cap stays OFF and no numeric cap applies. Accept three procedural guardrails that leave the AI's numeric authority untouched: limits and promotion policy change only in dedicated GOVERN cycles (the AI can request one at any time); every change carries a rationale and an evidence reference; statistical floors and no upward stage skipping (D-09, INV-13)? | Yes |
| Q-05 | **Historical platform record (Windows-specific mechanism/evidence only; non-platform requirements remain subject to RULES-PRECEDENCE and later amendments)** ANSWERED 2026-10-09, AGAINST the recommended default (RD-Q-17/18/19 resolution; USER DEPARTURE, DEP-06): nothing; GO LIVE runs at L1 with no second factor and the package prints the L1 line. What must the GO LIVE package demand about isolating the AI harness from your Windows profile (D-27)? | L2 (second local Windows user) or L3 (WSL2, mirrored networking) in place with a passing VP-09 attestation; no L1 risk-acceptance path (SECURITY Q-SC-06). If neither level is workable on this PC, the system stays at SHADOW until a verifier-only second factor (passkey) exists and you decide again |
| Q-06 | ANSWERED 2026-10-09 (RD-Q-37; USER DEPARTURE, DEP-10): the universe is every eligible USD-M crypto perpetual under fixed, code-owned gates (see D-31). Let the AI choose the active symbols inside the eligibility rule (seed: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT, XRPUSDT), or use a fixed allowlist you maintain (D-31)? | The AI chooses inside the rule; you may restrict the list in settings |
| Q-07 | ANSWERED 2026-10-09 (RD-Q-21): no for Claude and ChatGPT; the local model may see absolute equity. May absolute balances and PnL in currency be sent to external AI providers (D-28)? | No: fractions of equity and R multiples only |
| Q-08 | ANSWERED 2026-10-09 (RD-Q-22; USER DEPARTURE, DEP-05): the user accepts the risk from the start with no second factor, and wants both providers to run without waiting for a vendor reply; the Codex-write-roles part takes the README default (C-2 stands). Status 2026-10-29: the terms-gate part of this question is void with AP-40 (RULES-PRECEDENCE, 2026-10-10). Before the first scheduled (non-user-initiated) episode of each subscription provider, require written replies from Anthropic (PRB-11, PRB-20) and OpenAI (PRB-10, PRB-20) about unattended use and own-account autonomous digital-asset trading, or accept a recorded risk acceptance with a second factor (D-05, AP-40)? Also keep FINAL_DECISION, POSITION_MANAGER and RISK_GOVERNOR off Codex Form T until the PRB-08 refusal evidence exists (1.2, C-2)? | Scheduled use of a provider stays closed (user-clicked probes only, `PROV.TERMS_BLOCKED`) until the replies or the acceptance are recorded, so no external provider runs in OBSERVE before then; the GO LIVE package shows the status. Both providers then run in OBSERVE, PAPER and SHADOW once their lockdown probes pass. Codex serves read-only roles in Form T, and the write-tool roles only through Claude Form T or the Form A fallback until C-1 holds |
| Q-09 | ANSWERED 2026-10-09 (RD-Q-14): HOLD_PROTECTED with an alert on the first missed MANAGE cycle (at the PC only, RD-Q-44); FLATTEN_AFTER optional. With open positions and no AI available, hold them under exchange-side protection indefinitely, or flatten after a set time (D-13, O-04)? | HOLD_PROTECTED with an alert after the first missed MANAGE cycle; FLATTEN_AFTER available as an option |
| Q-10 | ANSWERED 2026-10-09 (RD-Q-42): yes, `AC_ALWAYS` in the non-live modes. Require AC power for real entries and treat a closed lid or sleep as an outage; allow a lid-closed "do nothing on AC" setup only after the power probe passes and you approve it (D-24)? | Yes, as stated |


## Amendments 2026-10-09

Source: `spec/readme-answers.md` (the user's answers of 2026-10-09). Every changed passage above carries the label USER DEPARTURE 2026-10-09 or ANSWERED 2026-10-09 with its answer row. Where an answer differs from the earlier text of this file, the answer wins (0.1 rule 6). Edits only: no id was renamed or deleted (names are append-only, so retired items are marked NOT_APPLICABLE). New ids: DEP-05..DEP-11 (1.5), 1.5 items 8 to 11, 0.1 rule 6, A-12..A-14. Other documents cite these ids.

| Answer | Change | Section changed |
|---|---|---|
| RD-Q-17/18/19 resolution (GO LIVE at L1, no second factor; supersedes RD-Q-17 and RD-Q-18) | The isolation requirement for GO LIVE is dropped; GO LIVE is available at L1 with no attestation and no second factor; L2 and L3 stay specified as optional; the package prints the L1 line; revision 2 (F-05) is reversed | D-15, D-27, 1.1 (harness row), 1.4 (package paragraph and the new lines paragraph), 1.5 item 8 and DEP-06, A-02, 2.14 (`sec.*` row), Q-05 |
| RD-Q-19 (no second factor anywhere) | TOTP, passkey and step-up are NOT_APPLICABLE; class H loosening keeps a separate typed confirmation and loses the second factor | D-03, 1.1 (`core` and ADMIN rows), 1.4, 2.10 (`SECURITY_EVENT`), 2.14 (classes paragraph and `sec.*` row), A-14 |
| RD-Q-22, RD-Q-23, RD-Q-25 (terms gate accepted from the start; same Claude account; plans) | Acceptance without a second factor; remaining AP-40 constraints restated; plans recorded. AP-40 void since 2026-10-10 (RULES-PRECEDENCE); passages aligned 2026-10-29 | D-05, 1.2 (provider table), 1.4 (package terms-gate), 1.5 item 6 and DEP-05, G-RV-10, A-12, Q-08 |
| RD-Q-24 (Gemini DISABLED in v1) | User acceptance recorded; PRB-12 not requested. SUPERSEDED on 2026-10-15 (amendment of M§4 and M§80) and 2026-10-23 (`spec/gemini-priority-2026-10-23.md`); passages aligned 2026-10-29 | D-05, 1.2 (`agy_cli` row), 2.5, DEP-04, G-RV-10 |
| RD-Q-29 and RD-Q-29 clarification (no demo anywhere; real money from the first run; no staged allocation) | Demo is out of the program; whether the SHADOW-stage precondition of GO LIVE stays is UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49; the earlier text dropped it); package line 2; `PROVEN_DEMO` is NOT_APPLICABLE; demo-based probes are re-expressed or NOT_APPLICABLE | D-06, D-11, D-25, 1.4 (preconditions, window line, lines paragraph), 1.5 item 9 and DEP-07, 1.6 INV-01 and INV-13 (notes), 1.7 (stage paragraph), 2.3 (CONTROLLED_LIVE row, exchange environment, first-real-money paragraph), G-RV-03, G-RV-11, A-13, spec coverage rows 28-42 and 53 |
| RD-Q-03 (software live lock stays) | Stated as a GO LIVE precondition | 1.4 (preconditions) |
| RD-Q-06, RD-Q-10, RD-Q-11 (guardrails, slew cap OFF, confirming episode) | Guardrails become DECIDED; no design change | D-09, Q-04 |
| RD-Q-14 (HOLD_PROTECTED) | Default confirmed; alert is local | D-13, O-04, Q-09 |
| RD-Q-21 (money data to providers) | Fractions and R only to Claude and ChatGPT; the local model may see absolute equity | D-28, section 3 (`get_balance`), 2.14, Q-07 |
| RD-Q-28 (Ed25519 trade key) | No GL text change (D-35 already says Ed25519 or RSA); the demo half of its probe is NOT_APPLICABLE | G-RV-11 |
| RD-Q-33 (resting limit entries from the start) | Window line states it; armed stop optional until proven | 1.4 (window line), 1.5 item 4 and DEP-08, INV-01 note |
| RD-Q-36 (all external data sources) | Recorded as a departure; keys are Vault secrets (SECURITY 4) | 1.5 item 11 and DEP-11 |
| RD-Q-37 (universe) | Every eligible USD-M crypto perpetual under fixed, code-owned gates; the AI cannot loosen the gates | D-31, 2.14 (`universe.eligible.*`), 1.5 item 11 and DEP-10, Q-06 |
| RD-Q-40 (web UI, English now, Arabic later) | D-03 becomes DECIDED; locale recorded | D-03, DEP-03, 2.14 (`notify.*`, `ui.*`), Q-01 |
| RD-Q-41, RD-Q-13, RD-Q-42 (README defaults adopted) | SHADOW kept; no auto-resume of real entries; AC power for real entries and `AC_ALWAYS` in the non-live modes | D-06, D-15, D-24, Q-02, Q-03, Q-10 |
| RD-Q-44 (no off-PC alerts) | D-38 recorded as a departure; every "notify" is local; package line 5 | D-38, 1.4 (lines paragraph), 1.5 item 10 and DEP-09, 1.9 (note), 1.10 (audit row), 2.2 (`Notify`), 2.14 (`notify.*`), D-13 |
| ALL OTHER RD-Q (README defaults) | No change | none |
| RD-Q-01 (Step 1b approved) | No change to this file | none |
| Review F4 (2026-10-09; no user answer) | Rows `phase.*` and `setup.*` added to the namespace table; the optional session filter keys (UD-03) are named in the `trigger.*` row and defined in MARKET_INTELLIGENCE MI-W8 | 2.14, 2.7 |
| Review DA-01 (2026-10-09; no user answer) | New tag UNDECIDED-FIRST-LIVE with the two choices A and B; the passages that dropped or kept the SHADOW-stage precondition now carry it and state neither choice | 0.2, D-06, D-11, 1.4 (RUN step 10, preconditions), 1.5 item 9 and DEP-07, 1.6 (INV-13, INV-19 (a)), 1.7, 2.3 (CONTROLLED_LIVE row, Rules, BK-02), spec coverage rows 28-42 and 53, open conflict C1 |
| Review DA-02 (2026-10-09; RD-Q-13 and RD-Q-42 unchanged by the user) | New rule BK-07: a working entry order is cancelled by id whenever its entry gate closes; D-15 and the battery row of 1.9 cite it | 2.3 (BK-07), D-15, 1.9 |
| Review DA-04 (2026-10-09; RD-Q-38 default adopted, no row existed) | RD-Q-38 (two table classes in `market.db`, REBUILDABLE and RECORDED; RECORDED tables are backed up) | D-17, 1.10 (engine row, access row) |
| Review DA-05 (2026-10-09) | INV-01 no longer says "the invariant itself is unchanged": the rule is unchanged, its guarantee is weakened for offline fills (RD-Q-33) and an unprovable armed stop (RD-Q-29) | 1.6 (INV-01) |
| Review DA-06 (2026-10-09) | Package line 1 carries the consequence sentence required by the RD-Q-19 row, verbatim | 1.4 (lines paragraph) |
| Review DA-08 (2026-10-09) | G-RV-03 and INV-01 follow the EXECUTION decision: BX-PROBE-18 optional and not a gate, LIVE_OBSERVED_CLEAN a reserved value | G-RV-03, 1.6 (INV-01) |
| Review DA-09 (2026-10-09) | The six GO LIVE preconditions are listed once, here; SECURITY 7.2 and DEPLOYMENT_DESKTOP DP-CT2 cite the list | 1.4 (preconditions) |
| Review DA-11 (2026-10-09) | The universe gates are class C code constants with an H restriction (PROPOSED) | 2.14 (`universe.eligible.*`) |
| RD-Q-53 (ANSWERED 2026-10-09, Step 1b closing answers: accepted) | The exchange behaviours that stay UNPROVEN without a demo account are printed in the GO LIVE package as line 7 (SECURITY 7.2 and SC-X09 carry the same line; DP-CT2 already named them); C2 is marked DECIDED. Nothing the user did not change moved: the software live lock, withdrawals disabled and the recorded-answer rule for BX-PROBE-14 and BX-PROBE-15 stand | 1.4 (new line 7 of the package lines), Amendments (open conflict C2) |
| Step 1b close-out D2 (2026-10-09; user answer: release-age cooldown of 3 days) | PIN MOVED 2026-10-09 per D2: PySide6 6.12.0 to 6.11.2 and SQLAlchemy 2.1.4 to 2.1.3 (the versions these rows named were younger than 3 days); the dated observations of 2026-10-08 are kept and the label is added; G-RV-01 records the VP-08 import evidence for the pinned set. The pin location stays DEPLOYMENT_DESKTOP section 2 (GL 4.1) | 1 (D-03 and D-17 evidence cells), G-RV-01 |

Open conflicts left for the lead architect and the user (design decisions the answers do not settle; none was decided here):

1. C1, the evidence stages (UNDECIDED-FIRST-LIVE, RD-Q-48, RD-Q-49; review finding DA-01, 2026-10-09). "Real money from the first run, no staged allocation" departs from M§52, M§53, A§21 and the staged path of UD-17 item 6. The earlier text of this file dropped the SHADOW-stage precondition of GO LIVE (1.4) and kept D-06, D-07, D-11, INV-13, INV-19 (a), 1.7 (`promo.alloc.*`), BK-02, BK-04, RUN step 10 and the stage diagram in 2.3 as the staged path; those two halves cannot both be built (a first-run version sits at OBSERVE, so a GO LIVE without the precondition opens and nothing can place a real entry), and the other documents split the same way (ARCHITECTURE, DEPLOYMENT_DESKTOP and LEARNING_RESEARCH kept the precondition; this file and SECURITY dropped it). Neither reading is adopted any more: every passage that depended on the choice now carries the marker UNDECIDED-FIRST-LIVE (defined in 0.2 with the two choices A and B) and states neither. The answers are also in tension: RD-Q-06 (guardrails accepted, including "no stage is skipped upward") is listed as unchanged, while the RD-Q-29 clarification departs from M§52, M§53 and A§21; the earlier reading of this file ("the first real money is exempt from the stages, INV-13 holds for every other promotion") was never confirmed by the user and is choice A of 0.2, not a decision. The question is asked in English as README RD-Q-48 and RD-Q-49. Open until the user answers.
2. C2, demo-based gates. The value `PROVEN_DEMO` of `preplaced_stop` (EXECUTION EX-63..EX-65, `AdapterCapabilities`), EX-PRB-01, the order-placing probes of binance.md section 16, and any DEPLOYMENT_DESKTOP or RECONCILIATION test that assumes a demo account are owned by other documents. GL marks them NOT_APPLICABLE or open; EXECUTION and RECONCILIATION re-express each as a `SimExchange` test of our handling or mark it NOT_APPLICABLE. EXECUTION's gate "`exec.entry.resting_allowed` is false until EX-PRB-01 or the dead-man probe passes" contradicts RD-Q-33 and is EXECUTION's to change. CLOSED 2026-10-09 (review finding DA-07): EXECUTION (EX-34, the RV preface) and RECONCILIATION (the RC-A table) re-expressed each item as a `SimExchange` test or NOT_APPLICABLE; the exit-gate rows of phases 2 and 5 that rest on this were PROPOSED until README RD-Q-53 was answered and are DECIDED since 2026-10-09 (the user accepted; `spec/readme-answers.md`, closing answers).
3. C3, universe. Whether `set_active_universe` and the monitored set (README RD-Q-37: top 25) remain as an AI narrowing inside "every eligible perpetual" is not settled by the answer. Interim rule (PROPOSED, fail closed; review finding DA-11, 2026-10-09): an AI removal stays in force and code never adds the symbol back (MARKET_INTELLIGENCE 4, tier A); the open question is README RD-Q-52.
4. C4, class H loosening. GL keeps the "second confirmation" of user-decisions.md as a separate typed confirmation naming the change and drops only the second factor (also SECURITY SC-C2). Asked in English as README RD-Q-56 (review finding DA-10, 2026-10-09); until the user answers, the separate typed confirmation stays.
5. C5, optional L2 and L3. L2 and L3 are kept specified as optional hardening, and a missing, stale or failed attestation makes the package print the L1 line; whether the build keeps that work at all (README Phase 18, DEPLOYMENT_DESKTOP wizard) is the user's and ARCHITECTURE's call (also SECURITY SC-C3, SC-C6).
6. C6, local-model absolute equity. The mechanism that lets a local-model episode see absolute equity while external episodes do not (a per-provider-class rule in the tool profile) is for TOOLS to specify.
7. C7, who may call GO LIVE. With no second factor the dashboard can issue GO LIVE behind only the web controls; restricting it to `ctl` was not decided (also SECURITY SC-C4).
8. C8, other documents' wording. AI_PROVIDERS AP-40 and its steps, DEPLOYMENT_DESKTOP (TOTP enrolment DP-W1, L1 branches, off-PC adapters), README (its limits RD-L-03, RD-L-05, RD-L-06 and RD-L-10 as read on 2026-10-09 describe a demo-proven armed stop, off-PC alerts, a terms gate closed by default and GO LIVE at L2 or L3) and ARCHITECTURE name things this file now marks NOT_APPLICABLE or departed from; each owner aligns its own text. CLOSED 2026-10-09 (review finding DA-07) except for the not-built off-PC adapters of DEPLOYMENT_DESKTOP (now section 7.1, NOT BUILT IN v1, review finding DA-09): README RD-L-03, RD-L-05, RD-L-06 and RD-L-10 now carry the departures (demo-free armed stop UNPROVEN, no off-PC alerts, terms accepted from the start, GO LIVE at L1), AI_PROVIDERS AP-40 and DEPLOYMENT_DESKTOP DP-W1 carry the departure labels, and ARCHITECTURE has its Amendments section. The text above is kept because names are append-only.

## Amendments 2026-10-29 (phases 7 and 8: owner-document alignment)

Source: `spec/RULES-PRECEDENCE.md` (2026-10-10: the terms gate AP-40, soak requirements, provider-specific lockdown probes and the PRB-nn probe plan are void as product rules; 2026-10-15: the amendment of M§4 and M§80) and `spec/gemini-priority-2026-10-23.md`. Alignment, not redesign: each changed passage carries ALIGNED 2026-10-29 or a status note and keeps the earlier wording visible (0.1: names are append-only); no user decision is added and no name is renamed or removed.

| Passage | Change |
|---|---|
| D-05 | The AP-40 constraints and probe gates are void; Gemini is connected, so v1 is Claude, ChatGPT/Codex, Gemini and the local model |
| 1.2 (`claude_cli` and `agy_cli` rows) | No gate before use beyond the official sign-in, the status probe (none for agy) and one canary (brain plan B6), and the user's explicit enable; `agy_cli` gains its Form A argv from the brain plan spec |
| D-34, 1.5 item 6, DEP-04, DEP-05, O-02 | The terms gate and the terms-change disable are void; DEP-04 is superseded; the account risk stays |
| 2.5 (`agy_cli` row, DISABLED meaning, new one-line terms) | `agy_cli` defaults like the other providers; a terms status alone no longer disables; one-liners for terms chip, official sign-in relay, status probe, canary, PREDICTION record, single repair, abstention and seat fallback |
| 1.4 (GO LIVE package, terms-gate state), G-RV-10, Q-08, Amendments 2026-10-09 (RD-Q-22, RD-Q-24) | Status notes: void with AP-40, or superseded for Gemini |

## Amendments 2026-11-09 (GROK-P8-20261109: Grok joins Phase 8)

Source: the user's decision of 2026-11-09 in `spec/readme-answers.md` ("Grok joins Phase 8"). Grok is a planned Phase 8 provider beside Gemini and the local model, under the same provider rules; it is not connected yet, and the scope of Phases 5 and 6 is unchanged.

| Passage | Change |
|---|---|
| D-05 | Grok is named as planned in Phase 8 among the brain plan's later providers |
| 1.2 (`grok_cli` row, new) | Grok's provider-support row: PLANNED for Phase 8, Form A from the brain plan spec, the same steps before use as the other providers |
| 2.2 (`Gateway`) | `providers/grok` is listed as planned |
| 2.5 (the row of the later CLI providers, Default state) | Grok's adapter is Phase 8 work; the row's ids, families and order are unchanged |

## Amendments 2026-11-09 (KIMI-P8-20261109: Kimi joins Phase 8)

Source: the user's decision of 2026-11-09 in `spec/readme-answers.md` ("Kimi joins Phase 8"). Kimi is a planned Phase 8 provider beside Gemini, the local model and Grok, under the same provider rules; it is not connected yet, and the scope of Phases 5 and 6 is unchanged.

| Passage | Change |
|---|---|
| D-05 | Kimi is named as planned in Phase 8 among the brain plan's later providers |
| 1.2 (`kimi_cli` row, new) | Kimi's provider-support row: PLANNED for Phase 8, its headless mode to be confirmed, the same steps before use as the other providers |
| 2.2 (`Gateway`) | `providers/kimi` is listed as planned |
| 2.5 (the row of the later CLI providers, Default state) | Kimi's adapter, formerly brain plan task B14, is Phase 8 work; the row's ids, families and order are unchanged |
