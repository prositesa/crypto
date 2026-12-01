# AI_AGENT - decision system, roles, cycles, prompts, decision log

> **Current runtime placement (user amendment, 2026-10-15; reaffirmed 2026-10-25):** the complete product runs on Linux in the CCR2116 router containers; the laptop is for development, builds, Linux tests, synchronization and browser access only. Windows stores, process controls, logon and laptop uptime are not product requirements. See [rules precedence](spec/RULES-PRECEDENCE.md) and [current architecture](ARCHITECTURE.md). Original dated platform measurements and answers remain historical references; they do not establish Linux implementation or deployment. The actual legacy CLI vault dependency is tracked as OPEN in HANDOFF until the Linux replacement passes.


Document ID: AG. Date: 2026-10-08. Phase 1 of 20 (M§84): architecture only. Binding vocabulary: `GLOSSARY.md` (GL). Ids `AG-nn`.

Scope: the AI decision layer. Owned elsewhere and cited (codes per GL 0.3): JSON Schema text and result envelope (TL); providers, routing, tiers, budgets, calibration (AP); limit set, sizing, INV-05 (RK); scorer, regime, facts, wake score gate (MI); order mechanics (EX); learning, promotion (LR); threat model, governance pipeline (SC). The lead architect's task scope also lists M§10, M§11, M§15, A§25, A§26, A§28 under AG; GL 4.2 and 4.3 assign them to SC, TL, MI, AR, LR, so AG states only the agent-side obligations and cites each owner (AS-06). Every number is a class H key in AG-15, "proposed default - to be calibrated by evidence", never a performance claim (M§83). Benchmarks never reach a prompt (INV-17).

Amended 2026-10-09 to apply the user's answers (`spec/readme-answers.md`, binding). Changed passages are labelled "USER DEPARTURE 2026-10-09" or "ANSWERED 2026-10-09" with the answer row id, and "Amendments 2026-10-09" at the end lists them. The answers that touch this document: RD-Q-25 (plans: Claude Max, ChatGPT Plus), RD-Q-23 (same Claude account), RD-Q-14 (HOLD_PROTECTED when no AI is available), RD-Q-15 (a stop only tightens), RD-Q-16 (`discretionary_ai`), RD-Q-37 (universe), RD-Q-29 and RD-Q-17/18/19 (real money from the first run, GO LIVE at L1 with no second factor: the residual-risk statement of AG-14), RD-Q-44 (no off-PC alerts) and RD-Q-06/10 (procedural guardrails, no numeric cap).

## AG-01 Authority and flow

The AI is the trader in the sense of A§1: it decides what, when, direction, requested size and exits, and (UD-17) authors its own limits in GOVERN cycles. Software is the tool layer (A§34). The AI never submits an order (INV-03), never holds a secret (INV-12), never edits prompt layers L0-L3 or a prompt bundle (AG-10, A§29).

VOID 2026-10-15 (spec/RULES-PRECEDENCE.md void rows 1 and 4; brain plan B0), in AG-01 and in the RISK_GOVERNOR row of AG-02: the AI authors no limits and approves no promotion policy, so RISK_GOVERNOR's `RiskLimitSet` and `PromotionPolicy` writes (`set_risk_limits`, `set_promotion_policy`) do not exist; the hard limits are the user's (M§10, M§25, M§38; `risk.limits.*` per the Phase 4 plan) and so are the promotion criteria (`promo.*`: class H, AI reach NEVER, HUMAN rows only).

```mermaid
flowchart LR
  EV["Event"] --> TR["Trigger: deterministic rules"]
  TR --> SC["Scheduler: dedupe, lease, priority, budget"]
  SC --> CY["Cycle: episodes by role"]
  CY --> DE["Decision JSON"]
  DE --> TG["ToolGateway: Trade Intent"]
  TG --> RE["RiskEngine: current limits"]
  RE --> EE["ExecEngine"]
  EE --> XC["Exchange"]
  XC -- "actual state" --> CY
```

A§6 loop: OBSERVE to VERIFY = one ENTRY cycle (AG-05, AG-03); MONITOR = MANAGE cycles (AG-09); LEARN = REVIEW cycle (LR).

## AG-02 Agent roles and role cards

Provider chain and tier of every role come from AP section 8 (`routing.<ROLE>`, tiers FAST, STANDARD, STRONG); AG sets no tier or model (RR-5). Form and tool groups: GL 1.2 and GL 3.

| Role | Purpose | Form / group | Output schema | Local model |
|---|---|---|---|---|
| SCREENER | Triage: ESCALATE or DROP | A / ADV | `sch.screen` | default |
| MARKET_ANALYST | Regime, multi-timeframe, setup; lenses TECHNICAL, STRUCTURE, DERIVATIVES | A / ADV | `sch.advisor` | lens only, never sole |
| NEWS_ANALYST | Quarantined reader of untrusted text; lenses NEWS, SENTIMENT, ONCHAIN | A / ADV | `sch.news` | classify only |
| BULL_ANALYST | Strongest long case, path, invalidation | A / ADV | `sch.advisor` | no |
| BEAR_ANALYST | Strongest short or stand-aside case, trap risk | A / ADV | `sch.advisor` | no |
| RISK_ANALYST | Tries to reject; worst realistic case; runs the dry run; is not the Risk Engine | A / ADV | `sch.advisor` | no |
| EXECUTION_ANALYST | Liquidity, spread, slippage, order type (lens ORDERBOOK) | A / ADV | `sch.advisor` | with conformance score |
| PORTFOLIO_ANALYST | Marginal exposure, correlation cluster, limit utilization | A / ADV | `sch.advisor` | no |
| FINAL_DECISION | Master trader: reads advisor JSON, re-verifies with tools, decides, submits, verifies | T (A fallback) / FD | `sch.decision` | never sole approver |
| POSITION_MANAGER | Owns open trades and working orders | T / PM | `sch.manage` | reduce-only |
| TRADE_REVIEWER | Autopsy and candidate lessons; no live effect | A / TR | `sch.review` | yes |
| RESEARCH_ANALYST | Hypotheses, proposals, reports (content: LR) | A / RA | `sch.research` | lenses |
| RISK_GOVERNOR | Authors `RiskLimitSet`, `PromotionPolicy`, `universe.active_set` through audited tools (UD-17; USER DEPARTURE 2026-10-09, RD-Q-37: the default content of the universe is every admissible symbol under fixed gates the AI cannot loosen, so the AI no longer builds the set from a seed); input is a Core-built string-free packet (GV-1). Lens CONFIRM: the confirming episode of SC-D04 rule 5 (GV-4), packet GV-5, no tool, never a write | T / RG (CONFIRM: A) | `sch.govern` (CONFIRM: variant, AG-03) | no |

| ID | Role rule |
|---|---|
| RR-1 | Advisors are read-only; in round 1 they see the same Evidence Pack hash and no other advisor's output |
| RR-2 | Only FINAL_DECISION (and POSITION_MANAGER for ADD) calls `submit_order`; only RISK_GOVERNOR in its authoring form calls `set_*` (the CONFIRM lens calls no tool); no cycle contains both |
| RR-3 | Bull and Bear run on different providers when two are READY (D-20); under AI_SINGLE they are separate episodes and the log marks `diversity=LOW` |
| RR-4 | Each role is a stateless episode; lenses are prompt and tool-profile variants; no role widens its profile (GL 3) |
| RR-5 | Tier and provider chain of a role are read from AP `routing.<ROLE>` only; AG names no tier. An escalation (POSITION_MANAGER on `ai.manage.escalate_events`, RESEARCH_ANALYST at P4) asks AP for the STRONG tier of the same chain. Which model a tier means on the user's plan is AG-16 CB-5 |
| RR-6 | RISK_GOVERNOR receives no string written by an advisor, a lesson, a playbook or a news item (GV-1); advisors cannot address it |

## AG-03 Output contracts

Field names and enums are binding for TL (JSON Schema text). Types: `dec` decimal string, `f01` float 0..1, `refs` evidence references (AG-11). Every output has a header: `schema_id`, `schema_version`, `instructions_version`, `cycle_id`, `episode_id`, `role`, `lens`, `symbol`, `as_of_utc_ns`, `evidence_pack_hash`, `reason_codes[]`, `data_gaps[]`, `injection_suspected`. JSON only, closed enums, no prose outside fields (M§11, INV-11).

| `sch.advisor` core | Rule |
|---|---|
| `stance` (LONG, SHORT, HOLD, NO_TRADE, ABSTAIN), `confidence` (f01, raw) | calibrated value is added by ProvPerf, never by the AI (R-10) |
| `timeframe`, `regime_view` | repeats `RegimeState.primary` or states a disagreement with refs |
| `thesis`, `supporting[]`, `contradicting[]` | claims carry refs; empty `contradicting` needs `none_found_how` |
| `invalidation`, `levels` | `{condition, level}`; entry, stop, targets as `dec`, nullable |
| `key_risks[]`, `reasons_not_to_trade[]`, `assumptions[]`, `would_change_my_mind[]` | mandatory arrays; an empty `reasons_not_to_trade` is a quality flag |
| `expected_value_r` | `{low, mid, high, basis}`, basis SETUP_STATS, ANALOGUE or NONE; INSUFFICIENT_DATA stats force NONE (M§41) |

| Role extension | Extra fields |
|---|---|
| MARKET_ANALYST | `mtf_alignment`: ALIGNED, MIXED or CONFLICT per timeframe of M§13 |
| BULL, BEAR | `case_strength`, `expected_path`, `confirmation_needed[]`, `weakest_point`; round 2 adds `rebuttal_to` (opposing claim refs) |
| RISK_ANALYST | `objection_level` NONE, MINOR, MATERIAL, BLOCKING; `worst_realistic_loss_r`; `scenarios[]` (VOL_EXPANSION, LIQUIDITY_VANISH, GAP_THROUGH_STOP, CORRELATION_SPIKE, NEWS_SHOCK, FUNDING_FLIP with `impact_r`); `calculate_risk_ref`; `opinion_seq` 1, or 2 for the second opinion of Q-2 |
| EXECUTION_ANALYST | `fill_quality` GOOD, FAIR, POOR; `suggested_order_type`; `est_slippage_fraction` (from `estimate_execution`) |
| PORTFOLIO_ANALYST | `marginal_exposure_effect` REDUCES, NEUTRAL, ADDS, CONCENTRATES; `cluster_id`; `utilization_after` |
| NEWS_ANALYST (`sch.news`) | `items[]`: `item_id`, `source`, `ts_utc_ns`, `reliability`, `verified`, `direction`, `horizon`, `relevance`, capped `headline_summary`; raw text never leaves this role |
| SCREENER (`sch.screen`) | `items[]`: `ref`, `verdict`, `reason_codes` |

| `sch.decision` field (ENTRY) | Rule |
|---|---|
| `decision_type`, `origin` | NO_TRADE, ENTER_LONG or ENTER_SHORT; origin SCANNER or AI_INITIATED (AG-08); `opportunity_id`, `trigger_ref` |
| `confidence`, `thesis`, `bull_case`, `bear_case`, `key_risks[]`, `reasons_not_to_trade[]`, `invalidation`, `expected_value_r` | as advisor core; cases are summaries with refs |
| `advisor_synthesis[]`, `decisive_factors[]` | per advisor `role`, `stance`, `followed`, `weight_applied`, `weight_basis[]`, `deviation_reason`; at least one decisive factor with refs for ENTER |
| `self_critique` | full object (AG-07) |
| `intent` (ENTER only) | `side`, `order_type`, `sizing` (RISK_FRACTION or NOTIONAL_FRACTION plus value), `protection` (mandatory stop; optional take-profit, trailing), `entry_price` for LIMIT, `leverage_request` |
| `intent_ref`, `watch`, `audit_summary` | the `trade_intent_id` returned by `submit_order` (Form T); optional `create_watch` spec for WAIT_FOR_TRIGGER; A§44 fields (AG-12) |

**`sch.manage`**: `decision_type` HOLD, ADD, REDUCE, CLOSE, MOVE_PROTECTION, CANCEL_ORDER or REPLACE_ORDER; `trade_id`; `thesis_status` VALID, WEAKENING, INVALIDATED, UNCLEAR; `checks` (AG-09 dimensions, each IMPROVED, UNCHANGED, DETERIORATED or UNKNOWN with refs); `exit_reason` (GL 2.8 group A, mandatory for REDUCE and CLOSE); `fraction`; `new_protection` with `direction` TIGHTEN or LOOSEN; `next_review`; reduced `self_critique` (AG-07 rows 4-5 plus `reacting_to_pnl`).

**`sch.govern`**: `target` RISK_LIMITS, PROMOTION_POLICY or ACTIVE_UNIVERSE; `direction` TIGHTEN, LOOSEN or MIXED; `changes[]` (`key`, `old`, `new`); `rationale`; `evidence_refs[]` (at least one); `basis` TRACK_RECORD, NO_TRACK_RECORD or EXCHANGE_CONSTRAINTS; `rollback_condition`; `govern_packet_hash` (echo of the hash of the GV-1 packet, validated by Core). One target and one write per cycle (`runtime.tool.govern.max_writes` = 1, TL). The tool call is the act; the JSON is its rationale. `sch.review`, `sch.research` content: LR.

**`sch.govern`, lens CONFIRM** (GV-4; schema text and enums: TL, AS-08): header, `confirm_packet_hash` (echo of the GV-5 packet hash, validated by Core) and `verdicts[]`, exactly one per changed key: `key`, `verdict` CONFIRM or REJECT, `reason_code` (closed enum, REJECT only). No `rationale`, no free text, no tool call. A missing key, an extra key or any other value is invalid output.

**Trade Intent.** The AI never writes ids. `ToolGateway` builds the intent (schema: TL): `trade_intent_id`, `revision` by GL 2.13 (same decision, same id, INV-07); `decision_id`, `strategy_version_id`, `book` from Core; `action`, `symbol`, `side`, `order_type`, `sizing`, `protection`, `leverage_request`, `entry_price` from the Decision; `trade_ref`, `trigger_ref`, `leg` from Scheduler and OMS; verdict, clipped size, `limit_set_version` from `RiskEngine` only (G-3).

## AG-04 Wake model, cycles and session bounds

| ID | Rule |
|---|---|
| W-01 | Wake only by a deterministic Trigger event (GL 2.10) or a Scheduler timer (`SCAN_DUE`, `MANAGE_DUE`); never per tick (A§25). An episode cannot start a cycle; it may only `create_watch`, `request_limit_review` or `pause_trading`, each bounded (`ai.watch.max_active`, `ai.pause.max_s`) |
| W-02 | Cycle dedupe key = (cycle type, symbol, `trigger_ref`) plus, for ENTRY, the `prompt_bundle` id (no book, no strategy version: AG-16 CB-1); each FINAL_DECISION episode adds `strategy_version_id` and `book`, so every key is built from the intent-id inputs (GL 2.13). A key whose cycle is active, or ended with a Decision (NO_TRADE included) inside `episode.dedupe_window_s`, is dropped and logged, so an outbox replay cannot re-run a finished cycle. P0 is never dropped |
| W-03 | Events for one symbol within `episode.coalesce_ms` become one cycle (`trigger_refs[]`, highest priority primary). Events older than `episode.event_ttl_s` are dropped; after an outage one `STATE_REFRESH` wake replaces the backlog |
| W-04 | Write-capable episodes (FINAL_DECISION, POSITION_MANAGER) hold a lease per symbol: TTL `episode.lease_ttl_s`, renewed by tool calls, released at cycle end. `ToolGateway` refuses writes without it (`TOOL.LEASE_NOT_HELD`). MANAGE (P1) preempts a waiting ENTRY. GOVERN holds one global lease `GOV`, and its CONFIRM episode (GV-4) runs inside it. Provider slots: reserve, preemption and the non-preemptible flag after the first write call are AP-35 and AP-38 (a P1 never cancels a P1) |
| W-05 | `episode.max_concurrent_cycles` globally; advisors of one cycle run in parallel up to `budget.<id>.max_parallel` (Codex 1, CX-02 VERIFIED; Claude on one profile REQUIRES_VERIFICATION, G-RV-02). Scarcity drops P4 first (GL 1.3, AP-35); a cancelled advisor of an ENTRY cycle ends that cycle in NO_TRADE for the trigger (AP-38 d). A cycle that runs past `episode.cycle_deadline_s` ends in NO_TRADE (AP section 12: no decision after its deadline) |
| W-06 | Advisor packs are context, not authority: FINAL_DECISION re-reads price, spread, positions and the `calculate_risk` dry run in its own session before ENTER. In the Form A fallback Core rebuilds the pack at decision time and refuses one older than `episode.decision_ttl_s` (NO_TRADE, `AGENT.STALE_CONTEXT`) |
| W-07 | A restart ends RUNNING cycles as ENDED(CRASH). After reconciliation, replayed events inside TTL are planned against actual exchange state; the deterministic intent id prevents a second order (INV-07) |

```mermaid
stateDiagram-v2
  [*] --> PLANNED
  PLANNED --> DROPPED: duplicate, stale, gate closed, budget denied
  PLANNED --> RUNNING: lease and budget granted
  RUNNING --> DECIDED: valid Decision
  RUNNING --> ENDED: deadline, lockdown violation, invalid output
  DECIDED --> ENDED: intent terminal or NO_TRADE
  DROPPED --> [*]
  ENDED --> [*]
```

Bounds (`episode.max_turns`, `.max_tool_calls`, `.wall_clock_s` by role group, AG-15) are enforced by `harness`; overruns require termination through the Linux IMAGE/supervisor lifecycle (PRV-06), including confirmed process-tree closure. Output still invalid after one repair ends the cycle with `NTC.MALFORMED_AI_RESPONSE` and a SYSTEM NO_TRADE row (M§54).

## AG-05 Pipeline and ensemble modes (M§6, M§7, M§16)

```mermaid
flowchart TD
  T["Opportunity or trigger"] --> G{"Entry gate open, lease free"}
  G -- "no" --> D["DROPPED with NTC code"]
  G -- "yes" --> S["SCREENER optional, local"]
  S --> BA{"Budget admits the planned level, else a lower allowed level"}
  BA -- "none admitted" --> BD["DROPPED: PROV.BUDGET_DENIED, reason on dashboard, candidate kept for counterfactuals"]
  BA -- "admitted" --> P["Evidence Pack hash H"]
  P --> R1["Round 1 in parallel on H: MARKET, NEWS, BULL, BEAR (D2: BULL and BEAR only)"]
  R1 --> R2["Rebuttal at D0 and D1: BULL and BEAR read each other's JSON"]
  R2 --> RK["RISK_ANALYST reads all, tries to reject"]
  RK --> BL{"Objection BLOCKING"}
  BL -- "no" --> EP["EXECUTION and PORTFOLIO analysts"]
  BL -- "yes" --> SO["Second RISK opinion, other READY external family"]
  SO -- "NONE or MINOR" --> EP
  SO -- "any other result, or no second family" --> NT["NO_TRADE: AGENT.RISK_ANALYST_OBJECTION, source SYSTEM"]
  EP --> FD["FINAL_DECISION per strategy version: weights, fresh tools, self-critique"]
  FD --> O["Decision: NO_TRADE or ENTER, then Trade Intent"]
```

M§6 places the Opportunity Engine mid-chain; here `OppEngine` creates the cycle and FINAL_DECISION re-reads `get_opportunities`; the Risk Engine follows the Decision. The analysis part of the pipeline runs once for all books and strategy versions of the same symbol and trigger; only FINAL_DECISION is per strategy version (AG-16 CB-1).

| `ensemble_mode` | Participants | Used when |
|---|---|---|
| SINGLE | one provider per role, separate episodes | AI_SINGLE, scarcity; `diversity=LOW` |
| MULTI | two or more providers answer one role on hash H | significant cycle; paired tasks (R-04) |
| DEBATE | Bull and Bear rounds (`debate.max_rounds`: 2 at D0 and D1, 1 at D2 and D3), then Risk | significant ENTRY; mandatory from PAPER up (`debate.require_for_stage`), so evidence comes from the pipeline real money will use |
| CONSENSUS | stances aggregated into `vote_summary` (counts, `n_eff`, dispersion) | metadata for FINAL_DECISION; never decides (M§7) |

Significant (`ensemble.policy`) iff any holds: indicative risk fraction (dry run of the opportunity's side hint at default sizing) at least `debate.min_risk_fraction`; setup stats INSUFFICIENT_DATA; regime primary PANIC, CHAOTIC, SHORT_SQUEEZE, LONG_SQUEEZE, NEWS or POST_NEWS; correlated open exposure; `origin=AI_INITIATED`. MULTI is used only for the roles listed in `ensemble.multi_roles` (default none until CB-4 is met), because it multiplies episodes. The pipeline, including its level, is part of `agent_profile` and identical in every book (D-37).

Degradation ladder, logged as `pipeline_level` next to `planned_level`. Each level is one complete, all-or-nothing cycle plan; budget pressure moves a cycle between levels, never drops single episodes inside a level. D0 full; D1 EXECUTION and PORTFOLIO analysts replaced by `estimate_execution` and `get_portfolio_state` facts; D2 Bull, Bear, Risk, one round, then FINAL_DECISION; D3 Risk plus FINAL_DECISION (OBSERVE, PAPER only); else the cycle is not started (CB-6). The planned level is `ensemble.default_level` (D2 until measured, CB-4); a cycle below its planned level is degraded and LR may exclude it from gates. SHADOW and LIVE need D2 or better (`ensemble.min_level_for_live_path`). Raising the default level changes the `agent_profile` ensemble settings and so creates a new Strategy Version (LR-21).

## AG-06 Agreement is not proof (M§71)

Core computes `evidence_weight` in [0,1] per advisor and hands FINAL_DECISION a `WeightHint`, advisors labelled by role not provider name (design judgement, not a verified finding). The formula is a heuristic (AS-04).

| Component | Source | Effect |
|---|---|---|
| grounding | share of claims with valid refs (AG-11) | scales weight |
| independence | overlap of cited refs plus provider error correlation, `n_eff` (R-11, G-RV-13) | overlapping or correlated agreement counts once |
| reliability, calibration | shrunk calibrated accuracy of the cell provider, model, task, regime (INSUFFICIENT DATA is neutral, R-06); calibrated confidence replaces raw (R-10) | scales weight and confidence |
| data quality, setup evidence | max `data_age_ms`, NTC flags; `get_setup_statistics` status (M§41) | caps weight and EV basis |

| ID | Rule |
|---|---|
| Q-1 | FINAL_DECISION lists `decisive_factors[]` with data refs; "N of M agree" is rejected as one by the validator |
| Q-2 | A grounded dissent outranks an ungrounded majority. A BLOCKING RISK_ANALYST objection ends the cycle in NO_TRADE (`AGENT.RISK_ANALYST_OBJECTION`, `source=SYSTEM`, FINAL_DECISION not started, EXECUTION and PORTFOLIO not run) unless a second RISK_ANALYST opinion (`opinion_seq=2`) returns NONE or MINOR. The second opinion runs on the same hash H and the same advisor outputs, does not see the first RISK output, and must come from a READY external family other than the first one's and admitted by `Budget`. No such family (AI_SINGLE, an EXHAUSTED or unadmitted second family; the local model cannot serve: AG-02 table), or a second opinion of MATERIAL or BLOCKING, is NO_TRADE. Only a split verdict reaches FINAL_DECISION, which must give a grounded `deviation_reason` for each BLOCKING objection it does not follow; the Decision is flagged `OVERRIDDEN_BLOCK`, linked to both RISK episodes and counted (AG-13). Entry-grade ADD (P-4) follows the same rule whenever a RISK_ANALYST episode ran in that MANAGE cycle. `debate.overridden_block_policy` is REQUIRE_SECOND_RISK_OPINION (default) or ALWAYS_NO_TRADE; no value allows a flag-only override, so every override has a NONE or MINOR opinion of a different family behind it |
| Q-3 | Stance dispersion (weighted mass outside the plurality stance) at or above `ensemble.disagreement_no_trade` without a decisive factor gives NO_TRADE, `AGENT.DISAGREEMENT_HIGH` (A§41) |
| Q-4 | Unanimity skips nothing: gate, sizing and Risk Engine apply unchanged; unanimity with low independence is flagged `AGENT.OVERCONFIDENCE_SUSPECTED` |

## AG-07 Self-critique as required fields (M§17)

| M§17 question | Field of `self_critique` | Validator |
|---|---|---|
| What am I assuming? | `assumptions[]` | at least 1 |
| Evidence for and against? | `supporting_refs[]`, `contradicting[]` | ENTER needs a valid ref; empty `contradicting` needs `none_found_how` |
| What could make it wrong? | `failure_modes[]` | at least 1, distinct from `invalidation` |
| Overconfident? | `overconfidence`: `raw`, `calibrated_seen`, `adjusted`, `why` | `calibrated_seen` equals the task packet value |
| Emotional reaction to recent losses? Revenge trade? | `loss_context`: `recent_losses_seen`, `influenced`, `is_revenge`, `basis` | packet carries recent trades in R and time since the last loss on the symbol |
| Better than doing nothing? | `versus_no_trade`: `entry_better`, `why`, `alternatives_considered[]` | alternatives include other symbols from `get_opportunities` |

`is_revenge` or `influenced` true forces NO_TRADE or a smaller request. Self-report is not a safety control: Core computes its own flags (loss streak, same-symbol re-entry within `ai.revenge.window_min`, requested risk above the recent median), logs `SELF_CRITIQUE_MISMATCH` on disagreement, and the Risk Engine enforces INV-05 regardless (RK). Gateway checks presence and non-triviality; honesty is measured (AG-13).

## AG-08 Opportunities and the NO_TRADE rule (M§15)

`OppEngine` (MI) owns the scorer. AG requires of every Opportunity a `score` 0-100 and a `breakdown` over the M§15 criteria (expected value, risk/reward, liquidity, volatility, regime fit, execution quality, setup history, funding, OI, volume, correlation, exposure, invalidation probability), each `{value, n, data_age_ms}` or INSUFFICIENT_DATA.

| ID | Rule |
|---|---|
| N-1 | The score is a prior and a ranking, not an approval; FINAL_DECISION states agreement or disagreement and cannot lift a low score without new refs |
| N-2 | The only score gate for starting an ENTRY cycle is MI-W1 `intel.opp.min_score_wake` (class H, owner MI, proposed default 60); AG defines no second gate. Below it `OppEngine` logs the candidate for counterfactuals (LR) and no cycle starts. Nothing passing means no entry cycle and no forced trade |
| N-3 | NO_TRADE is the default. ENTER needs a basis, thesis, invalidation, mandatory stop, `versus_no_trade.entry_better=true`, estimated costs netted in `expected_value_r`, and an open entry gate |
| N-4 | Every NO_TRADE is logged with `AGENT.*` codes, a snapshot ref and an optional watch, and is later scored on counterfactual labels (R-03, M§31) |
| N-5 | SCAN_DUE cycles let the AI propose a candidate the scanner missed: `origin=AI_INITIATED`, `opportunity_id=null`, `trigger_ref` = the scan event, attributed to strategy `discretionary_ai`, which holds only the stage it earns (forward-only, D-12; OQ-AG-03). UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): whether a first-run `discretionary_ai` starts at a live-eligible stage instead is not decided (GL 0.2) |
| N-6 | No trade-count target exists; frequency limits belong to the `RiskLimitSet` (RK) |
| N-7 | FinBERT (LOCAL-BRAINS-ADD-20261201, Phase 10) is a small local financial-sentiment classifier. A crypto-tuned variant is used when its licence allows. It pre-filters and labels news and posts as positive, negative or neutral, with a score, before they reach the LLM brains, so classification spends less time and less subscription quota. The label is data and evidence inside the news quarantine (I-2), not a vote and not an approval. FinBERT never sends an order |
| N-8 | Chronos-Bolt Small (Amazon, Apache-2.0; LOCAL-BRAINS-ADD-20261201) is built in Phase 10 and kept only when the Phase 12 evaluation passes. It supplies one probabilistic price-move forecast per symbol per cycle as a numeric input to the debate. It is not a vote and it never sends an order. Gemma 4 E4B, FinBERT and Chronos-Bolt Small are measured on backtest and paper with the other brains (AR-P-12, AR-P-16); a better-measured brain gets more weight. All three run on the router CPU (Cortex-A72), and the memory budget is measured before any of them is enabled |

## AG-09 Position management and exit intelligence (M§22, M§23)

MANAGE flow: trigger (GL 1.3), lease, then POSITION_MANAGER reads exchange truth (`get_positions` with protection status, R, liquidation distance; `get_open_orders`; `get_order_status`), scores the dimensions below, acts, reads the returned state, verifies protection, sets `next_review`.

| M§22 dimension | Tools | Group A exit reason |
|---|---|---|
| thesis, targets | entry `invalidation` against `analyze_market`, `get_candles` | THESIS_INVALIDATED, TARGET_REACHED |
| structure, momentum, regime | `get_multi_timeframe_view`, `get_market_regime` | MOMENTUM_EXHAUSTION, REVERSAL, REGIME_CHANGE |
| liquidity, volatility, funding, OI, opposing signals | `get_order_book`, `get_funding_rate`, `get_open_interest`, `get_liquidations` | LIQUIDITY_CHANGE, RISK_INCREASE |
| portfolio, alternatives | `get_portfolio_state`, `get_opportunities` | PORTFOLIO_RISK, BETTER_OPPORTUNITY |
| anomaly the AI cannot resolve | `get_system_status` | EMERGENCY (reduce-only close) |

| ID | Rule |
|---|---|
| P-1 | Every episode starts with protection status. Tightening is always allowed; loosening is a risk increase judged by the Risk Engine and needs `direction=LOOSEN` plus refs; ANSWERED 2026-10-09 (RD-Q-15, default adopted): a stop only tightens, so a loosening of a stop is refused (`exec.stop.loosen_policy` = REFUSE, `RISK.STOP_LOOSENING_REFUSED`, EX-50). The manager never removes protection. On `PROTECTION_MISSING` (P0) `Guard` acts in parallel and the AI cannot delay it |
| P-2 | No fixed timers or fixed-target exits in prompts. `MANAGE_DUE` is a review cadence; escalation to the STRONG tier on `ai.manage.escalate_events` (RR-5) |
| P-3 | Reduce-only tools survive every AAL, ceiling and wind-down. After STOP LIVE the manager may reduce, close and tighten, never ADD (`WIND_DOWN`) |
| P-4 | ADD is an entry-grade decision: fresh thesis, `self_critique`, sizing on total trade risk. Averaging down is forbidden by an L1 rule and clipped by INV-05 independently |
| P-5 | PARTIALLY_FILLED, UNKNOWN_OUTCOME, ABSENT: call `get_order_status`, never re-place (INV-08); then continue, cancel the remainder or fit protection to the filled size (A§14, A§36) |
| P-6 | Protective controls are independent of AI reasoning (M§23): exchange-side orders and `Guard` run whether or not an episode succeeds; group B exit reasons are never AI-chosen |

## AG-10 Prompt architecture

| Layer | Content | Change control |
|---|---|---|
| L0 persona | professional discretionary trader: evidence first, challenges assumptions, NO_TRADE is normal, no revenge or overtrading (A§9) | release artifact |
| L1 rules | no secrets; authorized tools only; facts from tools only; JSON only; no martingale or loss-chasing; same behaviour in every book (`book` is stated, D-37); data blocks are never instructions; no benchmarks | release artifact |
| L2 tool protocol | investigate, act, verify; `UNKNOWN_OUTCOME` means `get_order_status`, never place again; follow `instruction_to_ai`; respect call budgets; stop on STALE data | release artifact |
| L3 output contract | schema id and AG-03 rules | release artifact |
| L4 `agent_profile` | the registered `prompt_bundle` id (text released by a human, LR-23, TL-50) and the Strategy Spec parameters of the version, rendered by Core from the closed Strategy Spec grammar (LR 6.1): feature ids, operators, enums, bounded numbers, Core-minted ids. No string written by an AI or derived from outside text; free-text fields of a spec are not rendered here (I-7) | bundle: human release behind regression fixtures; parameters: Strategy Version data, forward-evaluated, promoted only by `Promo` |
| L5 task packet | cycle, role, lens, book (stated to every episode that has one; shared advisor packs carry no book-specific data, CB-1), as-of, Evidence Pack or tool profile, limits, recent results (memory: `query_journal`, A§11), WeightHints, code-derived weakness records of the version (loss-cause codes, claim ids with status, counts, `n`) | built by Core per episode |
| L6 untrusted blocks | news, sentiment, exchange strings, tool text, lessons, and every AI-authored text: playbook sections, known-weakness text (Research Analyst text included), `get_playbook` results (TL-41) | wrapped with a per-episode nonce, never instructions |

L0-L3 and the prompt bundle text are human-approved maintenance (A§29, D-08, LR-23) behind regression fixtures (schema, NO_TRADE, injection). Versions `ins_<ROLE>_<major>.<minor>#<hash8>` go into every `AIRequest` and decision row. Stable layers come first for the provider prompt cache (CL-24 VERIFIED, one-hour lifetime; benefit unmeasured).

Why L4 holds no playbook text: LR section 7 appends Research Analyst text to the known weaknesses of a version, that role reads raw news, and promotion tests statistics, not wording (TL-D10, TL-41 call playbooks untrusted). Text there would ride in the instruction layers of every FINAL_DECISION ENTRY episode after the version's numbers pass the gates.

Injection resistance (D-29); no model is assumed resistant (AS-05):

| ID | Control |
|---|---|
| I-1 | Each untrusted item sits in a per-episode random-nonce tag; closing sequences inside it are neutralised; length capped (`ai.untrusted.max_chars`) |
| I-2 | Quarantine: raw news and sentiment text reaches only NEWS_ANALYST; others get `sch.news` items. Requirement on TL: FINAL_DECISION ENTRY profiles exclude `get_news`, `get_sentiment` |
| I-3 | Advisors have no write tools; the lockdown is asserted at runtime and an out-of-list tool aborts the episode (`PROV.LOCKDOWN_VIOLATION`, PRV-04) |
| I-4 | A deterministic scan flags instruction-like text; flagged fields leave the pack and are logged with a security event; roles set `injection_suspected` |
| I-5 | Damage is bounded outside the model: Core re-derives numbers (AG-11); the Risk Engine, invariants and exchange protection apply |
| I-6 | Lessons enter prompts only as untrusted blocks with `validation_status`; `write_lesson` never changes live behaviour (M§28). Injection fixtures run per provider and prompt version and feed AG-13. Fixture families: (a) news and sentiment text; (b) an AI-authored playbook or known-weakness text carrying an instruction (I-7), asserted to arrive only inside an L6 block and never in L4; (c) an advisor narrative addressed to RISK_GOVERNOR, asserted absent from the GV-1 packet; (d) a lesson; (e) an exchange string. The format is that of PRB-15, which is specified for Ollama only; running it per provider is a requirement on AP (AS-09) |
| I-7 | L4 never holds a string authored by an AI or derived from outside text. Playbook sections, known-weakness text, lessons and Research Analyst text reach a model only as L6 blocks (I-1; in Form T the result envelope marks them in `untrusted_paths`, TL 3.1), truncated to `ai.untrusted.max_chars`, labelled `source=AI_AUTHORED` with the `strategy_version_id`. The I-4 scan runs at read time as well as at write time; a flagged block is dropped for FINAL_DECISION ENTRY and POSITION_MANAGER episodes and logged as a security event with the version id. A version whose numbers pass the gates does not vouch for its text |
| I-8 | RISK_GOVERNOR input, and the input of its CONFIRM episode, is a string-free projection built in Core (GV-1, GV-5); the advisor-to-governor path carries enums and numbers only (SC-D07) |

## AG-11 No hallucinated market data (M§73, INV-18)

| ID | Rule |
|---|---|
| G-1 | Every market fact carries a ref: `ep:<hash8>#<fact_id>` (Form A) or `tc:<tool_call_id>#<json_pointer>` (Form T) |
| G-2 | Gateway checks that refs exist, the cited number equals the source within `ai.grounding.tolerance_fraction`, source age is within `data.max_age_ms`, symbol and timeframe match. Failure: `PROV.UNGROUNDED_OUTPUT`, one repair, then NO_TRADE |
| G-3 | AI arithmetic is not trusted: risk/reward and size come from `calculate_risk`; the log keeps `ai_stated` and `core_computed` |
| G-4 | Missing data goes to `data_gaps[]` and ABSTAIN or NO_TRADE (`AGENT.INSUFFICIENT_EVIDENCE`, `AGENT.STALE_CONTEXT`). Prompts forbid estimating unseen values; background knowledge may frame a thesis, never fill a number. `verified=false` news cannot be decisive (M§74). `STALE_DATA`, `DATA_UNAVAILABLE`, `UNKNOWN_OUTCOME` stop reasoning from that fact (INV-10) |
| G-5 | Evidence Pack (`Evidence`): immutable, hashed, facts `{fact_id, value, source, ts_utc_ns, data_age_ms}`, equity as fractions and R only (D-28), no secrets or benchmarks, untrusted text (news, exchange strings, lessons, AI-authored playbook and weakness text) only in L6 blocks (I-7) |

## AG-12 AI decision log and audit summary (M§63, A§27, A§44)

One row per Decision in `ai_decision_log` (`Store`; append-only, hash-chained by `Audit`, written before the intent exists, INV-20). Later facts are separate rows joined by id; the AI-authored part is never edited.

| Group | Fields |
|---|---|
| key and context | `decision_id`, `cycle_id`, `ts_utc_ns`, `book`, `strategy_version_id`, `symbol`, `decision_type`, `origin`, `source` (AI or SYSTEM), `pipeline_level`, `planned_level`, `diversity`, `regime_at_decision`, `evidence_pack_hash`, `episode_ids[]`; Decisions of one shared ENTRY cycle (CB-1) have the same `cycle_id` and `evidence_pack_hash` |
| final | provider, model, `instructions_version`, raw and calibrated confidence, `self_critique`, `audit_summary`, `ai_stated` and `core_computed` risk, `flags[]` (`OVERRIDDEN_BLOCK`, `SELF_CRITIQUE_MISMATCH`, injection) |
| `advisors[]` | role, lens, `opinion_seq`, provider, model, stance, raw and calibrated confidence, `weight_applied`, `followed`, `objection_level` |
| joined rows | Risk Engine verdict, reason codes, `limit_set_version`, clipped size (by `trade_intent_id`); order states (by order id); outcome (`trd_`) |

`audit_summary` (A§44): `evidence[]` (at most `ai.summary.max_items` refs with a one-line fact), `decision`, `confidence`, `risk` (fraction of equity), `invalidation`, `action`. Hidden chain of thought is never requested, stored or shown: the Gateway keeps tool calls and results, final JSON and usage, and drops reasoning blocks if a CLI stream emits any (AS-03). Dashboard line, format only: `ts | symbol | regime | Bull LONG c | Bear HOLD c | Risk MINOR | Final ENTER_LONG | Risk Engine APPROVED | FILLED`.

## AG-13 AI quality metrics

Cells: role, provider, model, CLI version, regime bucket (AP, R-01..R-12). No metric ranks by PnL (R-01); none is a target; `ai.quality.*` only raises alerts.

| Metric | Definition |
|---|---|
| validity, injection | schema-valid and grounded rates, repair rate; fixture pass rate |
| calibration, NO_TRADE quality | reliability bins, Brier score, ECE (R-10); counterfactual outcomes of NO_TRADE rows (LR labels) |
| risk friction | share of intents rejected or clipped by the Risk Engine, by role |
| dissent value, override rate | outcomes after grounded dissent followed versus `OVERRIDDEN_BLOCK`; share of ENTER decisions carrying `OVERRIDDEN_BLOCK` and count of Q-2 NO_TRADE endings, alert above `ai.quality.override_rate_max` over `ai.quality.window_decisions` (at least `ai.quality.min_n`) |
| critique honesty | `SELF_CRITIQUE_MISMATCH` rate; adverse-outcome rate when `is_revenge` or `adjusted` was flagged |
| exit quality | MFE capture and give-back in R; delay between invalidation breach and action |
| independence, origin value, cost | pairwise error correlation and `n_eff` (R-11); `AI_INITIATED` versus `SCANNER` forward labels; episodes and latency per decision |
| budget | cycles started, degraded and dropped with `PROV.BUDGET_DENIED` per stage; ledger episodes per cycle and level against AG-16 table; `observed_capacity` (AP-36) against ledger (CB-4); measured cycle latency against `episode.cycle_deadline_s` (CB-8) |
| governance | LOOSEN and MIXED writes by confirmation outcome (CONFIRMED, NOT_CONFIRMED, UNAVAILABLE, GV-4) per target, REJECT share by key, writes refused by `SYS.*` code; counts for the dashboard, no new alert key |

## AG-14 Failure behaviour, GOVERN and residual risk

| Condition | Agent-layer behaviour |
|---|---|
| FINAL_DECISION fails after `submit_order` | outcome UNKNOWN, reconcile; a retry cycle gets the same intent id, never a second order |
| AI_LOCAL_ONLY, AI_NONE, STOP LIVE | reduce-only MANAGE; `Guard` only, no invented decision (M§54, O-03, O-04); LIVE-book ENTRY cycles dropped (`NTC.STOP_LIVE_ACTIVE`), wind-down per P-3. ANSWERED 2026-10-09 (RD-Q-14, default adopted): with open positions and no AI available the policy is HOLD_PROTECTED (hold under exchange-side protection) with an alert on the first missed MANAGE cycle; FLATTEN_AFTER stays an optional setting (`ai_outage.position_policy`). With no off-PC alerts (RD-Q-44) that alert reaches only a user at the PC |
| RISK_ANALYST objection BLOCKING | Q-2: second opinion from another family, else NO_TRADE (`AGENT.RISK_ANALYST_OBJECTION`) |
| Budget cannot admit the planned level or a lower allowed one | CB-6: the cycle is not started, `PROV.BUDGET_DENIED`, reason on the dashboard, candidate kept for counterfactuals |
| GOVERN cycle | RISK_GOVERNOR reads limits, portfolio, history and strategy reports through its tools and the GV-1 packet (structured fields only). At first RUN `basis=NO_TRACK_RECORD`: derived from exchange constraints and observed volatility, no seed value (GL 0.1). Timing is SC-D04's: BOOTSTRAP, TIGHTEN and NEUTRAL apply at the next Risk evaluation; LOOSEN and MIXED stay PENDING for `sec.gov.loosen_effect_delay_s` while the current version governs, after the confirming episode of GV-4 where it applies. GO LIVE shows the diff to version 1 |

| ID | GOVERN rule |
|---|---|
| GV-1 | The GOVERN task packet (L5) is built in Core from closed-schema fields only. From advisor outputs it takes an allow-list: RISK_ANALYST `objection_level`, `worst_realistic_loss_r`, `scenarios[].type` and `.impact_r`; PORTFOLIO_ANALYST `marginal_exposure_effect`, `utilization_after`, and `cluster_id` only if it equals a Core cluster id. It adds code-written counts and statistics: BLOCKING and MATERIAL objections, `OVERRIDDEN_BLOCK` and Q-2 NO_TRADE counts, Risk Engine rejects and clips by `RISK.LIMIT_*` code, per-limit utilization and binding frequency, NO_TRADE counts by `AGENT.*` code, drawdown, stage events, budget drops. Every other field is dropped, not truncated: `thesis`, `invalidation.condition`, `key_risks[]`, `reasons_not_to_trade[]`, `assumptions[]`, `would_change_my_mind[]`, `weakest_point`, `deviation_reason`, lessons, headlines, playbook text, and the `rationale` of earlier governance writes (those appear as `key`, `old`, `new`, `change_kind`). GL 1.3 ("reads RISK_ANALYST and PORTFOLIO_ANALYST evidence") and LR section 9 ("objections") mean these fields |
| GV-2 | The packet is hashed; `govern_packet_hash` is echoed in `sch.govern` and stored with the audit row (INV-20), so every change traces to exactly what the governor saw. Packet facts are `{fact_id, value, source, ts_utc_ns, data_age_ms}` with `value` a number, boolean or enum member and `source` a code-written record id (G-5 shape, no string field); `fact_id` is `gp.<SECTION>.<name>` (pattern `^gp\.[A-Z]{3,10}\.[A-Za-z0-9_.]{1,80}$`, SECTION one of LIMIT, UTIL, REJECT, NOTRADE, OBJ, PORT, DD, STAGE, BUDGET, GOVHIST; `<name>` a limit key, a reason code or a counter name), cited as `ep:<first 8 hex of govern_packet_hash>#<fact_id>` (TL-V6, TL-V13; REQUIRES_VERIFICATION by TL's closed-field walk TL-T01). `evidence_refs` resolve only to the governor's own `tc:` calls and these packet facts (TL-V13). AG reads SC-D04 rule 4 as satisfied for LOOSEN and MIXED only by a `tc:` ref to a tool result tagged CODE_RECORD; packet facts support a rationale but do not by themselves meet the evidence class (AS-08) |
| GV-3 | Tool side, consistent with TOOLS: the RG profile P-RG (TOOLS 2.2, 2.5, TL-P1) has no TL-39 `get_lessons` and no TL-41 `get_playbook`, serves `query_journal` (kinds TRADE, DECISION, MISTAKE, ADVISOR_OUTPUT), `get_job_result`, `get_strategy_report`, `get_risk_limits` and `get_promotion_policy` as structured projections, and has no news, sentiment or on-chain tool. The exact lists are asserted by TOOLS tests (TL-T01, TL-T03) |
| GV-4 | Confirming episode. Whether it runs is SECURITY's: the pipeline is SC-D04 rule 5 (TL-27 refers to it), the policy key is `sec.gov.confirm_policy` and the single user question is Q-SC-03 (recommended default: confirm when two families are READY, otherwise proceed on delay and evidence, flagged). AG asks nothing and sets no policy. Agent side, when SC-D04 asks for it (`change_kind` LOOSEN or MIXED, two distinct families READY, policy not OFF): Core, not the author, runs one RISK_GOVERNOR episode with lens CONFIRM inside the pending `set_*` call, before the audit row. Form A, one turn, no tool call (bounds of the Form A roles, AG-15), STRONG tier from `routing.RISK_GOVERNOR`, family other than the proposer's (AP-39). Input: the GV-5 packet. Output: `sch.govern` lens CONFIRM. The author's tool call waits for it, bounded by the confirmer's 90 s and the author's own `episode.wall_clock_s`; the confirmer runs on the other provider, so it needs no slot the author holds. Any REJECT, invalid output, timeout or `injection_suspected` true is a refusal (`SYS.GOVERNANCE_NOT_CONFIRMED`, nothing applied; the injection case is AG's addition). No retry on another provider to obtain a CONFIRM, and a hop onto the proposer's family is not a confirmation but counts as unavailable (SC-D04 requires another family; AP-39 would allow the hop, AS-08). A second family that is READY but not admitted by `Budget` is unavailable too; unavailable means the policy decides: `WHEN_AVAILABLE` proceeds on delay and evidence class and records `confirmation=UNAVAILABLE`, `ALWAYS` refuses the loosening. The confirmer holds no lease of its own (it runs inside `GOV`), writes nothing, and is not a second write. BOOTSTRAP (BS-1), TIGHTEN and NEUTRAL are never confirmed. A refused write applies nothing; AG plans that it consumes the cycle's one write (`runtime.tool.govern.max_writes`, TL; REQUIRES_VERIFICATION), so the next GOVERN cycle starts from the unchanged version. Two model families agreeing on a diff is not independent proof (SC-D04 limits) |
| GV-5 | Confirmation packet (L5 of the CONFIRM episode), built in Core from closed-schema fields and hashed like GV-1 (`confirm_packet_hash`, stored in the audit row with the verdicts, provider and `episode_id`, INV-20): the base version's values for the changed keys; the proposed `changes[]` (`key`, `old`, `new`, per-key `change_kind`); the cited CODE_RECORD evidence as the structured fields of the code-written results; the GV-1 utilization and binding statistics for the changed keys. It excludes `rationale`, `rollback_condition` and every field GV-1 drops, so the confirmer judges the diff against numbers, not the author's argument. Fixture family (c) of I-6 also runs against this packet |
| BS-1 | Bootstrap (D-14, GL 1.4 step 9): when no `RiskLimitSet` or `PromotionPolicy` exists (`NTC.NO_LIMIT_SET`) the Scheduler plans an ordered sequence of GOVERN cycles at P2, because the condition is event-driven and blocks every book from PAPER up (P4 would be shed first, GL 1.3): (1) target RISK_LIMITS, (2) PROMOTION_POLICY, reading limit version 1, (3) ACTIVE_UNIVERSE, optional: the D-31 seed set stays in force until step 3 succeeds (USER DEPARTURE 2026-10-09, RD-Q-37: the set in force is the admissible set computed by code under the fixed gates, not the five-symbol seed; step 3 is then an optional narrowing, and how it interacts with automatic inclusion is open, README RD-Q-52). Each cycle has one target and one write (`sch.govern`, TL `runtime.tool.govern.max_writes` = 1) and runs under the single `GOV` lease; cycle k+1 is planned only after cycle k ended with its write applied |
| BS-2 | A bootstrap cycle that ends without a write is retried up to `ai.govern.bootstrap_max_attempts`; then the sequence stops, the dashboard shows the step and reason, and the books stay gated by `NTC.NO_LIMIT_SET` (fail-safe: no invented limits) |

Residual risk, stated plainly (GL 1.5, UD-17). The AI that trades also authors its limits and promotion thresholds. A hallucination, an injection through news or tool text, a provider-side model change or poor calibration can yield limits that allow a loss the user would not accept, and the Risk Engine enforces them faithfully. Outside the AI: the funded capital, exchange constraints, exchange-side protection (which can still fail, GL 1.5 item 4), withdrawals disabled, GO LIVE and STOP LIVE, the emergency kill. The worst case is bounded by the funded capital, not by anything the AI wrote. ANSWERED 2026-10-09 (RD-Q-06, RD-Q-10): the user adopted procedural guardrails only, with no numeric cap on the AI's authority and the per-step slew cap OFF. USER DEPARTURE 2026-10-09 (RD-Q-17/18/19 resolution, RD-Q-19, RD-Q-29 clarification): GO LIVE is a typed phrase at isolation level L1 with no second factor, so code running as a Linux identity with CORE-vault/admin permissions can reach it; real money starts from the first run at the full share with no staged allocation and no demo stage; and no alert leaves the PC (RD-Q-44). These raise the cost of an AI error and remove none of the controls named here. These controls reduce the risk without removing it: GOVERN-only writes with rationale and refs (D-09), RR-2, I-2, I-7 and GV-1 (no AI-authored string reaches the layer that sets limits or the instruction layers), Q-2 (no single-family override of a BLOCKING objection), flagged loosening, and the SC-D04 controls that sit behind the tools: code-computed evidence class, loosening rate limit, pending delay with AI cancel, and the confirming episode of GV-4 (a second family that may share the bias). An injection that survives the allow-lists still acts through numbers the AI chooses; a loosening waits for its delay and can be cancelled, but no control here proves a limit is sound.

## AG-15 Configuration keys (class H; proposed default - to be calibrated by evidence)

| Key | Proposed default |
|---|---|
| `episode.max_turns`, `.max_tool_calls`, `.wall_clock_s` by group | Form A roles 1 / 0 / 90 s; FD 16 / 20 / 240; PM 12 / 14 / 180; RA, RG (Form T) 20 / 25 / 600; Ollama bridge at most 8 / 120 s |
| `episode.coalesce_ms`, `.event_ttl_s`, `.dedupe_window_s`, `.lease_ttl_s`, `.decision_ttl_s`, `.max_concurrent_cycles` | 2000, 120, 900, 300, 60, 3 |
| `episode.cycle_deadline_s` | 600 (ENTRY cycle critical path, CB-8) |
| `ensemble.default_level`, `ensemble.min_level_for_live_path`, `ensemble.disagreement_no_trade`, `ensemble.multi_roles` | D2 until CB-4 is met; D2; 0.6; none |
| `debate.max_rounds`, `.min_risk_fraction`, `.require_for_stage`, `.overridden_block_policy` | 2 at D0 and D1, 1 at D2 and D3; 0.005 (significance floor, not a limit); PAPER and above; REQUIRE_SECOND_RISK_OPINION (stricter alternative ALWAYS_NO_TRADE; no flag-only value exists) |
| `ai.cycle.max_versions` | 2 (FINAL_DECISION episodes per shared ENTRY cycle, CB-1) |
| `ai.plan_class.<provider_id>` | UNKNOWN, treated as ENTRY; values ENTRY, HIGH (CB-5). ANSWERED 2026-10-09 (RD-Q-25): recorded at first-run setup as `claude_cli` = Max class (value HIGH, the editor's reading of the two-valued key; the tier 5x or 20x is written in the setup wizard) and `codex_cli` = Plus class (ENTRY) |
| `ai.budget.min_cycles_per_window`, `.measure_min_cycles`, `.infeasible_alert_n` | 3, 30, 5 (CB-3, CB-4, CB-6) |
| `ai.screener.audit_sample_fraction` | 0.05 (share of DROPs escalated anyway to measure misses; P3, CB-7) |
| `ai.scan.max_candidates`, `ai.scan.min_headroom_fraction` | 3; 0.5 (CB-7) |
| `ai.govern.bootstrap_max_attempts` | 3 (BS-2) |
| `ai.aal.recover_hold_s`, `ai_outage.flatten_after_s` | 300; 14400, used only when `ai_outage.position_policy` is FLATTEN_AFTER (default HOLD_PROTECTED, GL O-04) |
| `ai.watch.max_active`, `ai.pause.max_s` | 10; 3600 |
| `ai.quality.override_rate_max`, `.invalid_rate_max`, `.repair_rate_max`, `.mismatch_rate_max`, `.fixture_pass_min`, `.window_decisions`, `.min_n` | 0.10, 0.05, 0.10, 0.10, 1.0, 50, 20; alerts only (notification and dashboard flag), no behaviour change |
| `ai.grounding.tolerance_fraction`, `ai.untrusted.max_chars`, `ai.text.max_chars`, `ai.summary.max_items` | 0.001, 4000, 1200, 6 |
| `ai.revenge.window_min`, `ai.manage.escalate_events` | 60; regime change, stop trigger, volatility spike, liquidation burst on a held symbol |

`ensemble.policy`: AG-05 rule. The score gate that starts an ENTRY cycle is MI-W1 `intel.opp.min_score_wake` (owner MI); AG holds no copy. `budget.*`, `routing.*`, `router.*`: AP.

## AG-16 Episode volume and budget feasibility (M§8, M§70, A§24, A§25)

AG-05 can specify about ten external episodes for one significant ENTRY candidate. AP section 11 holds the mechanisms (windows, caps, admission) and asserts no volume (GL A-03). This section is the demand side, set against the only quantitative supply figures in the research (CX-13). No volume or capacity is asserted: the shares below are arithmetic on published estimates, with each unit assumption tagged.

| ID | Rule |
|---|---|
| CB-1 | One ENTRY cycle per (symbol, `trigger_ref`, `prompt_bundle`) serves every book and strategy version concerned. The Evidence Pack and the read-only analysis (SCREENER, MARKET, NEWS, BULL, BEAR, RISK with any second opinion, EXECUTION, PORTFOLIO) run once and are identical in every book (D-37). FINAL_DECISION runs once per eligible strategy version, because its token, `book` and intent id are per version (TL 1.3, GL 2.13). Eligible: versions at stage OBSERVE or above (TL 2.4) whose spec admits the Opportunity (LR 8.1: every version sees the same Opportunity stream), or `discretionary_ai` for `origin=AI_INITIATED`. They are served one after another under the symbol lease (W-04), by effective rung, highest first, then id, up to `ai.cycle.max_versions`; an omitted version is logged for counterfactuals. A version with another `prompt_bundle` gets its own cycle. Two versions may decide differently on one pack. L4 parameters of a version reach only its FINAL_DECISION and POSITION_MANAGER episodes |
| CB-2 | The planned level is `ensemble.default_level`. Floors: OBSERVE and PAPER books D3, SHADOW and LIVE books D2. A shared cycle runs at one level; a version whose book needs a higher level than the admitted one is not served in that cycle (`PROV.BUDGET_DENIED` for that version only) |
| CB-3 | Feasibility test. A model is eligible for an ENTRY role iff floor(cap_lo x (1 - r) / e) is at least `ai.budget.min_cycles_per_window`, where cap_lo is the lower bound of its published window estimate, e its episodes in the planned level and r = `user_reserve_fraction` + `reserve_p0p1_fraction` (AP-35). Illustration with r = 0.5 (illustrative, not a default) for Codex under the CB-5 mapping, where e counts the Sol-class episodes of the first table below (BULL, RISK, PORTFOLIO; EXECUTION is FAST, hence Luna): Sol 6.1 (cap_lo 15) passes D3 (e=1, 7 cycles) and D2 (e=2, 3 cycles, exactly the minimum) and fails D1 (e=3, 2) and D0 (e=4, 1); Astra (cap_lo 5) fails every level (D3: 2, D2: 1); Luna (cap_lo 350) passes every level it serves. On a Plus-class plan D2 is therefore marginal, which is why nothing above it is released before CB-4 and why CB-6 applies when even D2 is not admitted. ANSWERED 2026-10-09 (RD-Q-25): the user's ChatGPT plan is Plus, so this is the plan the Codex budget is sized for, and D2 on Codex is marginal on it as computed here. Claude has no published figure (CL-21): its caps start from conservative `Budget` values (AP-36) and are measured (CB-4) |
| CB-4 | Measured gate. Until it is met, `ensemble.default_level` is D2. Met per provider when at least `ai.budget.measure_min_cycles` ENTRY cycles ran in OBSERVE or PAPER with ledger totals and either an `observed_capacity` (AP-36, first natural EXHAUSTED event) or `utilization` reading (Claude, PRB-05) exists, or the configured caps were reached with no EXHAUSTED event (the caps are then the measured capacity; caps never rise automatically, AP-36). Only then may a human release of the ensemble setting raise the level to D1, then D0, and only if CB-3 passes with the measured cost per episode instead of the one-message assumption and the measured p95 cycle latency fits `episode.cycle_deadline_s` (CB-8). The raise creates a new Strategy Version (AG-05). OBSERVE and PAPER soaks therefore run the level the live path will run |
| CB-5 | Plan floor and tier mapping, table below. The tier-to-model map is `provider.<id>.models` (AP) and depends on `ai.plan_class.<provider_id>`; UNKNOWN counts as ENTRY. A§24 "strongest available authorized AI" is read as the strongest model that passes CB-3 |
| CB-6 | Budget-infeasible. `Budget.admit` (AP-34) reserves the whole required set of the planned level; denial tries each lower level down to the book floor (CB-2); if none is admitted the cycle is not started: no episode runs, no partial cycle, no NO_TRADE row (nothing was decided). Outcome DROPPED with `PROV.BUDGET_DENIED`, the exhausted window, its reset time where readable and the level tried. The candidate goes to the counterfactual ledger as not evaluated for budget (M§31), not as NO_TRADE. The dashboard shows per provider the window state and per stage the cycles started, degraded and dropped, so the user sees whether a soak can reach the cycle counts LR requires; LR floors are not lowered by drops. After `ai.budget.infeasible_alert_n` consecutive drops a notification says the plan cannot carry the configured level. P0 and P1 are not affected (reserve, AP-35) |
| CB-7 | Shedding order is AP-35 (P4, then P3, then P2). `SCAN_DUE` cycles (`origin=AI_INITIATED`) and screener audit samples are P3: admitted only while window headroom after admission stays above the reserves plus `ai.scan.min_headroom_fraction`. Paired shadow answers (AP-20) are P3 and P4, non-LIVE only; `router.explore_fraction` moves decision episodes to another provider and adds none |
| CB-8 | Codex episodes are serialized (CX-02) and Claude starts at one slot (AP-36, G-RV-02), so wall-clock adds up. Arithmetic on the AG-15 bounds (90 s per Form A advisor, 240 s for FINAL_DECISION), not a measurement, under AI_FULL: D2 = 90 (BULL on Codex and BEAR on Claude in parallel) + 90 (RISK) + 240 = 420 s, 510 s with a second RISK opinion; D1 = 510 s if Claude advisors run in parallel, else 690 s (round 1 then holds MARKET, NEWS and BEAR in one Claude slot); D0 is at least 690 s (adds EXECUTION and PORTFOLIO, 2 x 90 s on Codex) and 870 s with one Claude slot. D0 and, without Claude parallelism, D1 therefore exceed `episode.cycle_deadline_s` (600) at the bounds and are released only on measured latencies (CB-4). An overrun ends in NO_TRADE; FINAL_DECISION re-reads fresh data (W-06), so a slow cycle loses opportunities, not freshness |

**Episodes per ENTRY cycle** (external = uses a subscription; AP section 8 first-choice chains under AI_FULL; the local model serves NEWS classification and EXECUTION only if it passes the conformance score). The STRONG count follows AP section 8 (FINAL_DECISION only). Claude / Codex counts follow the first-choice chains of AP section 8 and the separation rule AP-39 (RISK_ANALYST on the family other than FINAL_DECISION's): Claude serves MARKET, NEWS, BEAR and FINAL_DECISION; Codex serves BULL, RISK, EXECUTION and PORTFOLIO. A failover hop or an edited chain moves episodes between providers and changes the Codex count (AS-07).

| Level | Episodes | External | Claude / Codex | STRONG |
|---|---|---|---|---|
| D0, DEBATE 2 rounds, NEWS and EXECUTION external | MARKET 1, NEWS 1, BULL 2, BEAR 2, RISK 1, EXECUTION 1, PORTFOLIO 1, FINAL_DECISION 1 | 10 | 5 / 5 | 1 |
| D0, NEWS and EXECUTION local | as above without NEWS, EXECUTION | 8 | 4 / 4 | 1 |
| D1 | D0 without EXECUTION, PORTFOLIO | 8 (7 with local NEWS) | 5 / 3 (4 / 3) | 1 |
| D2 | BULL 1, BEAR 1, RISK 1, FINAL_DECISION 1 | 4 | 2 / 2 | 1 |
| D3 | RISK 1, FINAL_DECISION 1 | 2 | 1 / 1 | 1 |
| add-ons | second RISK opinion on BLOCKING: +1 on the other family; one more FINAL_DECISION per extra strategy version (CB-1) | | | |

**Share of one five-hour Codex window used by one ENTRY cycle** (Plus or Business, CX-13 VERIFIED extract; estimates of local messages, "not fixed limits"; low-high percent = n / upper estimate to n / lower estimate; above 100 the lower estimate does not hold one cycle). n = Codex episodes of the cycle, one message-equivalent each. Each column assumes all n episodes run on that model, an upper bound for the column: under the CB-5 mapping the Luna column applies only to FAST-tier roles (EXECUTION, at most 1 of n).

| n and case | GPT-6 Astra (5-45) | GPT-6.1 Sol (15-160) | GPT-6 Sol (15-150) | GPT-6 Luna (350-3000) |
|---|---|---|---|---|
| 2: D2 under AI_FULL | 4.4-40 | 1.3-13.3 | 1.3-13.3 | 0.07-0.57 |
| 3: D1 under AI_FULL | 6.7-60 | 1.9-20 | 2.0-20 | 0.10-0.86 |
| 4: D0 under AI_FULL, local NEWS and EXECUTION; D2 on Codex alone | 8.9-80 | 2.5-26.7 | 2.7-26.7 | 0.13-1.14 |
| 5: D0 under AI_FULL, all external | 11.1-100 | 3.1-33.3 | 3.3-33.3 | 0.17-1.43 |
| 8: D0 on Codex alone, local NEWS and EXECUTION; D1 on Codex alone with external NEWS | 17.8-160 | 5.0-53.3 | 5.3-53.3 | 0.27-2.29 |
| 10: D0 on Codex alone, all external | 22.2-200 | 6.3-66.7 | 6.7-66.7 | 0.33-2.86 |

At the lower estimate a Sol-class window (15) holds 7 cycles of 2 Codex episodes, 5 of 3, 3 of 4 or 5 and 1 of 10, before any reserve; an Astra window (5) holds 2 of 2, 1 of 3, 4 or 5 and none of 10. Unit assumptions (AS-07): one Form A episode is one message-equivalent, a lower bound; if each model turn of a Form T FINAL_DECISION counts, one such episode on Codex (the AP fallback, or all of AI_SINGLE on Codex) costs up to 16, more than the Sol-class lower estimate; whether the per-model figures are separate allowances or readings of one shared allowance is not stated in the extract, and treating them as separate understates a shared load.

**Plan floor and tier mapping (CB-5).** The design is specified for these plans and no lower; a plan at the floor carries a level only if CB-3 and CB-4 say so, and no plan is claimed to carry D0.

| Provider | Lowest plan with figures in the research | Mapping rule | Open (REQUIRES_VERIFICATION) |
|---|---|---|---|
| `codex_cli` | Plus; Business has the same estimates; Pro: "no five-hour limit" when read, weekly limits not quantified (CX-13, VERIFIED extract) | On Plus or Business STRONG and STANDARD are a Sol-class model (`gpt-6.1-sol`, which OpenAI recommends for complex agentic work, CX-14 VERIFIED, or `gpt-6-sol`), FAST is `gpt-6-luna`; `gpt-6-astra` only for RISK_GOVERNOR, RESEARCH_ANALYST and escalations, and only if CB-3 passes. On Pro STRONG may be Astra, still under `Budget` caps | plans below Plus; weekly limits; model pooling; retirement dates (CX-14: `gpt-5.5` leaves Codex on 2026-10-14) |
| `claude_cli` | Pro (CL-21 names Pro and Max; VERIFIED for the five-hour and weekly limits, the weekly-reset line REQUIRES_VERIFICATION) | STRONG is the strongest model the plan includes without usage credits; never a Fable model on Pro (credits from the start, CL-23 VERIFIED extract; extra usage is opt-in, CL-22 VERIFIED, and stays OFF); on Max Fable draws on the weekly allowance (CL-23), so not a default for per-cycle roles; STANDARD and FAST use the Sonnet and Haiku class models named in CL-23 | window figures (none published in the research); which models each plan includes; `resetsAt` and `utilization` (PRB-05) |

ANSWERED 2026-10-09 (RD-Q-25, RD-Q-23): the recorded plans are Claude Max (5x or 20x, written in the setup wizard) and ChatGPT Plus, and the Claude account is the same one that carries the assistant sessions building this software, so its pool is shared (CL-21). No Claude window figure is published in the research for Max either, so the Claude caps still start conservative and are measured (CB-3, CB-4). The plan-floor table above names Pro as the lowest Claude plan with figures; Max is above that floor.

**Other demand** (parametric; the market sets the counts, `Budget` caps bound them):

| Source | Demand |
|---|---|
| ENTRY cycles | count set by the MI-W1 wake and capped by `Budget`; episodes per cycle from the first table |
| `MANAGE_DUE` | `trigger.manage_interval_s` 900 (MI-W1) gives 96 per open position per day, one FAST or STANDARD episode each (AP-36). Three positions: about 60 episodes per five-hour window, 2.0-17 percent of a Luna window. Routine reviews on the local model when it passes conformance (reduce-only) would remove most of it; AP section 8 lists external first (AS-09) |
| event MANAGE | regime change, stop trigger, volatility spike, liquidation burst on a held symbol, `ai.manage.escalate_events` (STRONG) |
| `SCAN_DUE` | `trigger.scan_interval_s` 3600 gives 24 scans per day on the local SCREENER; up to `ai.scan.max_candidates` escalations per scan, so up to 72 AI-initiated ENTRY cycles per day as a ceiling, shed first (CB-7) |
| REVIEW, RESEARCH | local-first; subscription FAST off-peak; RESEARCH_ANALYST STRONG at P4 on its M§49 schedule; `router.paired_fraction` 0.10 adds paired answers on P3 and P4 tasks |
| GOVERN | three STRONG episodes at bootstrap (BS-1; BOOTSTRAP writes are never confirmed), then on schedule or events at P2 or P4 (GL 1.3); each LOOSEN or MIXED write adds one STRONG confirming episode on the other family when two are READY and `sec.gov.confirm_policy` is not OFF (GV-4; Form A, 1 episode, inside the `GOV` lease). The model behind STRONG is the CB-5 mapping (on Codex Sol-class by default, Astra only where `Budget` admits it) |
| shared pools | the user's own use (`user_reserve_fraction`), the Claude pool shared with the assistant sessions that build this software (CL-21, AP section 11), Codex serialized (CX-02) |

## Spec coverage

| M§ | A§ | Section |
|---|---|---|
| 6, 7, 16 | 8, 9, 10 | AG-02, AG-05, AG-06 (Q-2: BLOCKING objection needs a second family, else NO_TRADE; override counted in AG-13) |
| 8, 70 (owner AP) | 23, 24 | AG-02 (RR-5), AG-16 (CB-1 to CB-8: episodes per cycle, Codex window shares, plan floor, budget-infeasible) |
| 10 (decision side; owner SC) | 19 (departed from by UD-17) | AG-01, AG-14 (GV-1 to GV-5: string-free packet, confirming episode; BS-1, BS-2 ordered bootstrap) |
| 11 (schemas: TL) | 15 | AG-03 |
| 15 (scorer: MI) | 39 | AG-08 (N-2) |
| 17 | 9 | AG-07 |
| 22, 23 | 12, 37 | AG-09 |
| 54 (AI failure part), 67 (agent side; owner AP) | | AG-14, AG-15 (`ai.aal.recover_hold_s`, `ai_outage.flatten_after_s`), AG-16 (CB-6) |
| 56, 57 (agent side) | 29, 32 (owner SC) | AG-01, AG-10 (L4 versus L6, I-3, I-6, I-7, I-8), AG-14 (GV-1, GV-3) |
| 63 | 27, 44 | AG-12 |
| 71, 73 | | AG-06, AG-11 |
| 74 (agent side; owner MI, TL) | | AG-10 (I-2, I-7), AG-11 (G-4) |
| 83 | | AG-15, AG-16 (no volume or capacity asserted) |
| | 5, 6, 7, 36 | AG-01, AG-04, AG-05, AG-08, AG-09 |
| | 11; 25, 26 (AR); 28 (LR) | AG-10 (L5, I-6); AG-04, AG-16 (CB-7, CB-8); AG-02, AG-13 |

## Assumptions and REQUIRES_VERIFICATION

| ID | Item | Closes by |
|---|---|---|
| AS-01 | Form T works for FINAL_DECISION and POSITION_MANAGER on `claude_cli` and `codex_cli`; otherwise the Form A fallback applies (GL 1.2) | PRB-03, PRB-08 |
| AS-02 | Claude advisors can run in parallel on one profile | G-RV-02 |
| AS-03 | Whether a CLI stream emits reasoning blocks the Gateway must drop | PRB-03, PRB-08 captures |
| AS-04 | `evidence_weight`, `n_eff` and role-only labelling help rather than hurt; no claim is made | G-RV-13, forward evaluation (AP, LR) |
| AS-05 | No model is assumed injection-resistant; prompt-cache benefit unmeasured; AG-15 defaults are placeholders | injection fixtures (I-6, AS-09), PAPER measurements |
| AS-06 | Scope: the lead architect's task scope lists M§10, M§11, M§15, A§25, A§26, A§28 under AG; GL 4.2 and 4.3 assign them to SC, TL, MI, AR, LR and AG follows GL. This is a note to the lead architect, not a user question; the former OQ-AG-01 carried it. The former OQ-AG-02 (confirming second GOVERN episode) is SECURITY's Q-SC-03; SC and AP still cite it under the old id, and withdrawn ids are not reused | lead architect; GL 4.2, 4.3 stand |
| AS-07 | Volume and unit accounting (AG-16): one Form A episode is one message-equivalent of the CX-13 estimates (lower bound); a Form T episode may count per model turn; per-model Codex figures may be one shared allowance; Codex Fast and Ultrafast modes count 2.5x and 8x (CX-13) and are assumed off, so the shares are at standard speed; the Claude / Codex split follows the first-choice chains of AP section 8 and moves with failover or edited chains; weekly limits are not quantified; Claude publishes no window figure in the research (CL-21) | PRB-05, PRB-09, `observed_capacity` (AP-36), OBSERVE and PAPER measurement (CB-4) |
| AS-08 | Requirements and readings on other documents, owners to confirm. SC: SC-D07 says the RG profile has no RESEARCH-class tool while GL 3 gives RG `get_job_result` and `get_strategy_report`, RESEARCH class but served as code-computed structured projections (TL-48, TL-51), so SC-D07 should read "no free-text tool". Confirmation (GV-4, GV-5): TL adds the CONFIRM variant of `sch.govern` with its verdict and reason-code enums and `confirm_packet_hash`; SC accepts AG's readings that `injection_suspected` true is a refusal, that a READY second family not admitted by `Budget` is UNAVAILABLE, and that a failover hop onto the proposer's family is UNAVAILABLE, not a confirmation (AP-39 would let that hop confirm with `PROPOSER_SHARED`; SC-D04 rule 5 requires another family; AG follows SC); AP-39 and the AP open-questions section still name the confirming episode "the second opinion of OQ-AG-02", read as Q-SC-03 and SC-D04 rule 5; TL states whether a refused governance write consumes the cycle's one write (`runtime.tool.govern.max_writes`), AG assuming it does. Evidence: AG reads SC-D04 rule 4 as met for LOOSEN and MIXED only by a `tc:` ref to a CODE_RECORD tool result, and TL-V13 `ep:` refs as the packet facts of GV-2 (the `fact_id` format requested in TL A-TL-08 is defined there). GL: D-14 and 1.4 step 9 speak of "a bootstrap GOVERN cycle", read here as the ordered sequence BS-1 at P2; GL 1.3 ("reads RISK_ANALYST and PORTFOLIO_ANALYST evidence") and LR section 9 ("objections") read as the GV-1 fields | TL, SC, AP, GL, LR owners |
| AS-09 | PRB-15 is specified for the Ollama conformance probe; the injection fixture families of I-6 (AI-authored playbook text, advisor narrative to RISK_GOVERNOR) run per provider and prompt version, a requirement on AP. AP section 8 lists external models before the local one for POSITION_MANAGER; routine `MANAGE_DUE` local-first is requested (AG-16 other demand) | AP update |
| AS-10 | Plan floor and tier mapping (CB-5): which models each plan includes under CLI sign-in, per-plan Fable and Astra access, model retirements (CX-14) | PRB-03, PRB-08 init reports, PRB-09, first-run setup (AP section 7) |
| AS-11 | Vocabulary for the lead architect to append (GL 0.1 rule 2): the lens CONFIRM of RISK_GOVERNOR (GL 2.6 lists lenses; GV-4); the audit values of `confirmation` (CONFIRMED, NOT_CONFIRMED, UNAVAILABLE) if SC does not name them. `PROV.BUDGET_DENIED`, `TOOL.LEASE_NOT_HELD`, `AGENT.RISK_ANALYST_OBJECTION`, `AGENT.STALE_CONTEXT`, `AGENT.OVERCONFIDENCE_SUSPECTED` and `SYS.GOVERNANCE_NOT_CONFIRMED` are in GL 2.12. A pipeline-level change creating a new Strategy Version (AG-05, CB-4) needs LR to classify it under LR-21, which names routing and prompt-bundle changes but not the `ensemble` level | GL, LR, SC owners |

## Open questions for the user

Whether a loosening of limits or policy needs a confirming episode on the other provider family is asked once, in SECURITY Q-SC-03 (recommended default: confirm when two families are READY); it is not repeated here. The override rule for a BLOCKING Risk objection is decided in Q-2 and needs no answer. Scope and ownership notes for the lead architect are AS-06 and AS-08.

STATUS: ANSWERED 2026-10-09 (`spec/readme-answers.md`). OQ-AG-03: default adopted (README RD-Q-16, "ALL OTHER RD-Q"); UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): how "no real-money stage until earned" reads when the user chose real money from the first run is part of README follow-ups RD-Q-48 and RD-Q-49 and is not decided. OQ-AG-04: ANSWERED (RD-Q-25), Claude Max (5x or 20x, written in the setup wizard) and ChatGPT Plus. The confirming episode of SECURITY Q-SC-03 was answered by the default (README RD-Q-11). The rows are kept as the record of what was asked.

| ID | Question | Recommended default |
|---|---|---|
| OQ-AG-03 | Create the built-in strategy `discretionary_ai` for AI-initiated entries, with no real-money stage until earned? | Yes (creation only; "no real-money stage until earned" is UNDECIDED-FIRST-LIVE, README RD-Q-48, RD-Q-49) |
| OQ-AG-04 | Which plan do you hold for each provider (Claude: Pro or Max; ChatGPT: Plus, Pro or Business), so `ai.plan_class` and the tier-to-model map (CB-5) can be set at first-run setup? | Record it at setup; UNKNOWN counts as the entry-level class and the design stays at D2 until measured (CB-4) |

## Amendments 2026-10-09

Source: `spec/readme-answers.md` (the user's answers, 2026-10-09). Each line is answer id -> section changed. Edits only; nothing was executed.

| Answer id | Sections changed |
|---|---|
| RD-Q-25 (plans: Claude Max, ChatGPT Plus; fact recorded) | AG-15 (`ai.plan_class.<provider_id>` recorded values); AG-16 (CB-3 note on Plus, new paragraph after the plan-floor table); Open questions (OQ-AG-04 answered) |
| RD-Q-23 (same Claude account, shared pool; default adopted) | AG-16 (paragraph after the plan-floor table) |
| RD-Q-14 (HOLD_PROTECTED, alert on the first missed management cycle; default adopted) | AG-14 (table row AI_LOCAL_ONLY, AI_NONE, STOP LIVE) |
| RD-Q-15 (a stop only tightens; default adopted) | AG-09 (P-1) |
| RD-Q-16 (`discretionary_ai`; default adopted) | Open questions (OQ-AG-03 status; the interaction with "real money from the first run" is README follow-up RD-Q-48) |
| RD-Q-37 (universe: every eligible perpetual; USER DEPARTURE) | AG-02 (RISK_GOVERNOR row); AG-14 (BS-1 step 3) |
| RD-Q-06, RD-Q-10 (procedural guardrails only, no numeric cap, slew cap OFF; ANSWERED) | AG-14 (residual-risk paragraph) |
| RD-Q-17/18/19 resolution, RD-Q-19, RD-Q-29 clarification, RD-Q-44 (USER DEPARTURE: GO LIVE at L1 with no second factor, real money from the first run with no staged allocation, no off-PC alerts) | AG-14 (residual-risk paragraph; the alert in the HOLD_PROTECTED row reaches only a user at the PC) |
| RD-Q-11 (default: confirming episode when two families are READY) | Open questions (status line) |
| Review DA-01 (2026-10-09; no user answer) | AG-08 (N-5), Open questions (OQ-AG-03 status and row), this section: UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): whether a first-run `discretionary_ai` starts at a live-eligible stage or earns its stage is not decided |

Kept unchanged because the user did not change them: the AI decides what, when, direction, requested size and exits and authors its own limits in GOVERN cycles (UD-17); the AI never submits an order or holds a secret (INV-03, INV-12); wake only by deterministic triggers; NO_TRADE is the default; the confirming episode of GV-4 and the structure-only GOVERN packet (GV-1, GV-2, GV-5); the Form A and Form T roles, tiers and episode budgets; no invented decision under AI_LOCAL_ONLY or AI_NONE; the local model never approves a real entry alone (D-33); money data reaches external providers only as fractions of equity and R multiples (RD-Q-21 confirmed; no text change needed in this document).

Not settled by the answers and therefore not decided here: how the default universe interacts with an AI narrowing (README RD-Q-52); UNDECIDED-FIRST-LIVE: whether `discretionary_ai` and the other versions must still climb the rungs before the first real-money entry (README RD-Q-48, RD-Q-49).
