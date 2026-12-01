# RISK_PORTFOLIO - Risk Engine, limits, sizing, portfolio, benchmarks, no-trade gates

> **Current runtime placement (user amendment, 2026-10-15; reaffirmed 2026-10-25):** the complete product runs on Linux in the CCR2116 router containers; the laptop is for development, builds, Linux tests, synchronization and browser access only. Windows stores, process controls, logon and laptop uptime are not product requirements. See [rules precedence](spec/RULES-PRECEDENCE.md) and [current architecture](ARCHITECTURE.md). Original dated platform measurements and answers remain historical references; they do not establish Linux implementation or deployment. The actual legacy CLI vault dependency is tracked as OPEN in HANDOFF until the Linux replacement passes.


Document ID: RK. Date: 2026-10-08; revised 2026-10-09 (review round F-03, F-09, F-10, F02, F22: effect time of loosenings against SC-D04 pending, warn zone, flat-account release RK-30, closed-set names now in GL). Amended 2026-10-09 for the user's recorded answers (`spec/readme-answers.md`: RD-Q-29 clarification, RD-Q-17/18/19 resolution, RD-Q-33, RD-Q-37, RD-Q-14, RD-Q-44, RD-Q-21; RD-Q-06 and RD-Q-10 confirmed): every changed passage is labelled USER DEPARTURE 2026-10-09 with the answer id, and the list is in the last section, Amendments 2026-10-09. Phase 1 of 20 (M§84): architecture only. Vocabulary: GLOSSARY.md (GL), binding. Ids `RK-nn`. Tags: VERIFIED (research id) or REQUIRES_VERIFICATION (RV). Numeric defaults appear only labelled "proposed default - to be calibrated by evidence"; AI-owned keys (class A) carry no seed.

Owned here: M§10 (with SECURITY.md), M§25-M§27, M§43-M§46; A§19 (departed from), A§20, A§38-A§41. Cited, not redefined: protection and `Guard` (EXECUTION.md), reconciliation (RECONCILIATION.md), tool schemas (TOOLS.md), promotion gates (LEARNING_RESEARCH.md), regime and spread inputs (MARKET_INTELLIGENCE.md).

## 1. Authority model and residual risk

| Topic | Decided by | Enforced by |
|---|---|---|
| Hard risk ceilings (`risk.limits.*`, class H) and working limits | The user sets the ceilings. The AI may set and tighten its working `RiskLimitSet` within them. | `RiskEngine` enforces the tighter applicable limit on every intent (INV-06). |
| Whether one intent passes now | nobody: a deterministic function | `RiskEngine` |
| When a LOOSENING of loss-protection keys takes effect while a loss event is active (RK-28) | software release (class C rule); the AI authors the value, not the moment | `RiskEngine` |
| Sizing, cost model, ladder, no-martingale rules, benchmark isolation (`risk.inv.*`, class C) | software release | `RiskEngine` |
| Capital at stake; isolated margin, brackets, filters | human funds the account; exchange | exchange, preflight (INV-14) |
| Real money on or off; emergency kill | human: GO LIVE, STOP LIVE, emergency | `Sys`, `Guard` |

RISK-CEILING-INSIDE-USER-20261201 governs the user ceiling. GOVERN can adjust working limits within it. RESEARCH can request review. Research and the AI cannot write the ceiling (M§10, M§25, M§38). M§26 and M§44 remain in force.

GOVERN versions working limits within the user's ceiling. Every applicable decision uses the tighter value. A TIGHTEN is current and effective at once. A LOOSEN or MIXED write is versioned, audited and notified at acceptance, stays PENDING for `sec.gov.loosen_effect_delay_s` (SECURITY SC-D04 rule 3; the AI can supersede or cancel it) and becomes the current version at activation. A loosening that becomes current outside a loss event is effective at once. If a loss event is active at that instant (latch, breach, loss state or warn zone, RK-28), a loosening of an exposure, count, cluster, account-loss or breach-action key is held at the value in force until the event ends, so that working-limit changes remain bounded while the moment of effect cannot be chosen under loss. Without this binding a loss would wake the GOVERN cycle (GL 1.3), which could lift the loss limits and resume trading: the "increase risk to recover losses" path that M§26 and M§44 forbid and UD-17 does not depart from. A hold must not become a permanent halt, so a flat book is released at a week boundary (RK-30). RQ-02 asks the user to confirm or overrule this reading, RQ-08 the release.

**Historical answers of 2026-10-09, superseded for ceiling ownership and the loss-stop action by RISK-LIMITS-USER-20261127 and RISK-CEILING-INSIDE-USER-20261201, on the former authority model (`spec/readme-answers.md`).** RD-Q-06 and RD-Q-10 (default adopted, no departure): procedural guardrails only (limits and policy change in dedicated GOVERN cycles with a rationale and evidence; a loosening waits the SC-D04 delay with notification); no numeric cap on the AI's authority; the optional per-step slew cap stays OFF. RD-Q-07, RD-Q-08, RD-Q-09 and RD-Q-11 (RQ-02, RQ-08, RQ-01, RQ-07, RQ-03, RQ-06) were not answered individually and take their recommended defaults, so the strict reading of effect time (RK-28), the flat-book release (RK-30), the evidence ladder (RK-52) and FLATTEN as an authorable breach action (RK-91) stand as written. Departures that add residual risk to this table are RK-X01 to RK-X05 in 1.1.

### 1.1 Residual risk, stated plainly

| ID | Failure | Consequence | What still bounds it | Residual |
|---|---|---|---|---|
| RK-01 | A hallucination or injected text drives `set_risk_limits` to permissive values | The engine enforces them faithfully | funded capital, isolated margin, brackets (INV-14); GOVERN-only writes, rationale and evidence refs (SC-D04); flagged, notified changes (RK-27) | The permissive set is used until STOP LIVE |
| RK-02 | The limit author and the trader share model families, so errors correlate | No independent second line | RISK_GOVERNOR on a different provider family than FINAL_DECISION when possible (RQ-06) | Common-mode failure |
| RK-03 | Limits loosened after losses, or while an account-loss limit is latched | More exposure right after a bad period | exposure, count, cluster, account-loss and breach-action keys: a loosening that becomes current inside a loss event is held until no loss event is active (RK-28, RK-T09), with a flat-book release at a week boundary so the hold is not a permanent halt (RK-30); review requests gated (RK-29); change flags (RK-25); ladder keeps realized risk per trade from rising (RK-52, RK-53); `Promo` takes no allocation increase inside a loss event (LR-47) | Notional, leverage and liquidation-buffer keys are not held (RQ-07); after the flat-book release the authored values apply; the human remedy is STOP LIVE |
| RK-04 | Weak promotion thresholds and allocation caps (LEARNING_RESEARCH.md) | Strategies reach real money on thin evidence | `LIMIT_STAGE_ALLOCATION` applies the cap in force; stage order (INV-13) | Cap values are AI-chosen. **USER DEPARTURE 2026-10-09 (RD-Q-29 clarification): the user chose real money from the first run with no staged allocation, so an allocation cap no longer brakes the first real exposure (c = 1, RK-40); the funded amount is the bound (RK-X01)** |
| RK-05 | A stop is not a guaranteed exit: gaps, slippage, trigger `REJECTED`, no margin check before trigger (BX-ALG-02, BX-ALG-08, BX-DC-07, VERIFIED) | Loss can exceed the sized 1R | stop-slippage multiplier (RK-42), liquidation buffer (RK-44), `Guard` backstop (EXECUTION.md) | Tail loss beyond plan |
| RK-06 | Wrong inputs: slippage, correlation, liquidation estimate (formula undocumented, BX-ACC-08 RV) | Sizing too large | `RISK.CALC_FAILURE`, conservative fallbacks (RK-14, RK-43) | Estimation error |
| RK-07 | Isolated margin is meant to confine a position's loss to its margin; the behaviour, incl. auto-add margin, is RV | Loss beyond one position's margin | preflight asserts `isAutoAddMargin` off where it exists (field VERIFIED, BX-ACC-03; effect RV) | ADL, exchange failure |
| RK-08 | A permissive set authored before any loss: very high caps, `account_breach_action` BLOCK_ONLY, a long `breach_grace_s` | The engine and `Guard` honour it; RK-28 binds only a loosening that becomes current during a loss event (latch, breach, loss state, or a loss measure above `risk.inv.warn_fraction` of its limit) | funded capital, isolated margin, brackets (INV-14); flagged, notified LOOSEN (RK-27); SC-D04 delay and evidence class; STOP LIVE | The AI can pre-authorise exposure and a weak breach action while no loss event is active, including while every loss measure is below the warn fraction. The binding stops a loss-triggered change of the set, not a bad set |
| RK-09 | `Guard` and `Recon` actions do not pass `evaluate` (RK-17) so that no limit, latch or data fault can stop a protective close | A defect in them is not caught by Risk | reduce-only and exchange-read quantities (INV-04), no AI input, RK-T11 | A wrong close of a healthy position; it cannot open exposure |
| RK-X01 | **USER DEPARTURE 2026-10-09 (RD-Q-29 clarification).** Real money from the first run, no staged allocation, no demo account: the first real order is also the first time the cost model (RK-42), the liquidation estimate (RK-44, RV BX-ACC-08) and the slippage inputs meet real fills | The first trades are sized at the full per-trade fraction on estimates no real fill has checked, with `f_cert` seeded at L02, a number the AI authors (class A, no seed) | funded capital, isolated margin, brackets (INV-14); the ladder (RK-52: `f_cert` starts at L02 and rises only on evidence); the stop-slippage multiplier and the liquidation buffer (RK-42, RK-44); the exchange-side stop; STOP LIVE | A loss on the first trade is possible and is bounded by the funded capital, not by an allocation tier. The GO LIVE package prints "real money from the first run, no staged allocation, code never ran against a real exchange" |
| RK-X02 | **USER DEPARTURE 2026-10-09 (RD-Q-33).** Resting limit entries are allowed from the start | A resting entry approved under the limits of one instant can still fill after a limit change: `evaluate` ran at approval and at dispatch (RK-13). The other cases are closed (review finding DA-02, 2026-10-09, fail closed): a daily or weekly latch of any breach action (RK-90), BLOCK_ONLY included, a no-trade condition on its symbol, `live_authorized` false and the other closed entry gates now cancel a working entry by id (GL BK-07, EXECUTION EX-77). It can also fill while the Linux product runtime is down, before any stop exists (EXECUTION 9.6, W5) | `exec.entry.gtd_s` (a resting entry is sent as GTD and expires, EXECUTION EX-34); its full quantity stays reserved while it works (RK-12); STOP LIVE, WIND_DOWN, FLATTEN and emergency STOP cancel entry orders by id (EXECUTION 8, EX-71), and so does every closed entry gate (EX-77); the exchange-side stop after the fill; isolated margin | A fill after a limit change, and a fill with no stop while the Linux product runtime is down, for up to `exec.entry.gtd_s` |
| RK-X03 | **USER DEPARTURE 2026-10-09 (RD-Q-37).** The universe is every Binance USD-M crypto perpetual with status TRADING that passes the fixed, code-owned eligibility gates (spread, depth, status, listing age); the AI cannot loosen the gates | Symbols that pass the gates but trade thinner or have a shorter history than the five seed symbols can gap and slip more; the cost, correlation and liquidation inputs of RK-42, RK-44 and RK-61 are per symbol and uncalibrated | the gates are class H and not AI-owned; the AI-authored per-symbol, cluster and open-risk caps (L04, L06, L08); the stop-slippage multiplier and the liquidation buffer (RK-42, RK-44); `RISK.SIZE_BELOW_MINIMUM`; the exchange filters | A wider surface for tail events; the AI-authored caps decide how much of the account sits in thin symbols |
| RK-X04 | **USER DEPARTURE 2026-10-09 (RD-Q-44).** No off-PC alert | Every notification of this document (RK-27, RK-30, `LIMIT_BREACHED`, a held loosening, a breach action, a halt) reaches the user only at the PC; a user away from the PC is told nothing | `Guard` and the exchange-side stop need none of the user's attention; STOP LIVE and the emergency controls exist but need the PC | Silence is never evidence of health. The GO LIVE package prints this line |
| RK-X05 | **USER DEPARTURE 2026-10-09 (RD-Q-17/18/19 resolution).** GO LIVE at isolation level L1, no second factor | Code running as a Linux identity with CORE-vault/admin permissions can read the exchange trade key and call GO LIVE; an order placed with the key outside `ExecEngine` meets no limit, latch, reservation or protection rule of this document | withdrawals disabled at the exchange, isolated margin, brackets, the funded capital; reconciliation freezes and reports foreign orders and positions (RECONCILIATION O03, O05) | The Risk Engine binds this software only; the exchange's own constraints bound anything else. The GO LIVE package prints "isolation level L1: code running as a Linux identity with CORE-vault/admin permissions can read the exchange trade key and can call GO LIVE; no second factor" |

Worst case: the loss is bounded by the capital funded to the futures wallet, not by anything the AI wrote. The mitigations reduce the risk and remove none of it. No limit value here is evidence of safety or profit (M§83).

## 2. Risk Engine contract

```mermaid
flowchart LR
  AI["FINAL_DECISION or POSITION_MANAGER"] -->|"submit_order, close_position, modify_protection, replace_order"| TG["ToolGateway intake: Trade Intent ti_"]
  TG --> RE["RiskEngine.evaluate: pure function of intent, snapshot, effective limits"]
  LS[("RiskLimitSet version n, authored")] --> EL["Effective limits: authored value, held at the pin during a loss event (RK-28)"]
  EL --> RE
  PF["Portfolio snapshot and reservations"] --> RE
  XC["Exchange constraints: filters, brackets, margin"] --> RE
  RE -->|"APPROVED or APPROVED_CLIPPED, reservation"| XE["ExecEngine: just-in-time re-check, then orders"]
  RE -->|"REJECTED with RISK codes"| TG
  XE --> EXCH["Exchange: isolated margin, protection"]
  GOV["RISK_GOVERNOR: set_risk_limits, GOVERN cycle"] -->|"audited, version n+1"| LS
  GD["Guard and Recon actions: emergency, backstop, repair, no AI input"] -->|"reduce-only, INV-04, no evaluate (RK-17)"| XE
```

| ID | Rule |
|---|---|
| RK-10 | One pure function `evaluate(intent, snapshot, limit_set) -> RiskVerdict`, where `limit_set` is the CURRENT authored version together with its lock state, from which the effective limits follow (RK-28). `submit_order` and `calculate_risk` (dry run) call the same function, so they cannot disagree. The snapshot is hashed (`inputs_hash`) so any verdict is replayable. |
| RK-11 | Classification is done by code from the action type, the intent fields and OMS records (the order or stop in force), never from an AI label and never from market data. **Risk-increasing**: ENTER_LONG, ENTER_SHORT, ADD, a REPLACE_ORDER that raises size or worsens price, a MOVE_PROTECTION that loosens a stop. They run the full path of section 3 (RK-S0a, RK-S1, RK-S0b, RK-S2..RK-S10). **Risk-reducing**: REDUCE, CLOSE, a MOVE_PROTECTION that tightens a stop, CANCEL_ORDER of an own non-protective order (an entry order; `cancel_order` refuses stops, trailing and foreign orders, TL-32, INV-19 b), a REPLACE_ORDER that neither raises size nor worsens price. They run RK-S0a and the reduce-only check of RK-S1 only. They are never blocked by a limit, a latch, a no-trade condition (NTC), a missing limit set, the active set, `live_authorized`, the stage, or stale, missing or non-finite market data, and they depend on no mark, volatility, correlation, cost or equity input. They can fail only on exchange state: the trade, order or position does not exist, or reduce-only validity does not hold (`RISK.REDUCE_ONLY_REQUIRED`). Where the exchange state of the symbol is itself unknown or FROZEN, the AI path is closed by EXECUTION.md and TOOLS.md 2.4, not by this engine, and `Guard` acts after a fresh position read (EX section 8). The loss-side-of-mark check of a stop tightening (INV-02) is made at dispatch, where the mark is read (EX-50, EX-51). |
| RK-12 | Evaluation of risk-increasing intents is serialized per book. An approval creates a reservation (quantity, notional, risk to stop, cluster) counted in every later evaluation until the order is terminal (fills become real exposure, the rest is released). Two concurrent intents cannot each pass and jointly breach a limit. Risk-reducing intents take no reservation: they can only free headroom, and concurrent reductions on one symbol are serialized by the execution lock (EX section 3). |
| RK-13 | A verdict records `limit_set_version`, the lock state (`lock_id`, RK-28) and `valid_until` = verdict time + `exec.risk.max_verdict_age_ms`. That key (class H, AI reach NEVER; owner EXECUTION.md, EX-03; its value is set there: 30000 ms by the user's APPROVAL-VALIDITY-30S-20261122, after 15000 ms by APPROVAL-VALIDITY-15S-20261122, first proposed at 5000 ms) is the single approval lifetime: this document defines no second TTL key. It is distinct from `exec.intent.ttl_s`, which bounds the intent (RK-S0a). `ExecEngine` re-evaluates at dispatch if the approval expired or the limit version, the lock state or the position changed. The CURRENT version always wins (INV-06). |
| RK-14 | Fail-safe (M§55) for the risk-increasing path: any missing, stale (`data.max_age_ms`), non-finite or inconsistent input, or any exception, yields `REJECTED` with `RISK.CALC_FAILURE`. Nothing is approved by default. The risk-reducing path never yields `CALC_FAILURE` for a market-data input, because it reads none (RK-11); an exception in it is `SYS.INTERNAL_FAULT`, is logged, and does not stop `Guard` (RK-17). |
| RK-15 | The AI supplies only intent fields. Prices, volatility, correlation, costs and equity come from the snapshot; intent fields are validated, never trusted. |
| RK-16 | Denied as raising inputs: benchmarks (INV-17), raw AI confidence, realized-loss streak, drawdown, "recovery needed". |
| RK-17 | Not every order is an AI Trade Intent. Orders issued by `Guard` (origins EMERGENCY and BACKSTOP), repair and reduce-only or cancel actions requested by `Recon` (RC), and the human emergency commands (EMERGENCY STOP, CLOSE_ALL) do not call `evaluate`. They carry no AI input; side and quantity come from the exchange-read position (reduce-only MARKET for `abs(positionAmt)`, EX-71, EX 8.2); the reduce-only validity of RK-S1 (side opposite to `positionAmt`, quantity at most `abs(positionAmt)`) is applied to them by `ExecEngine` on that read, as INV-04, in place of `evaluate`; they hang on a system intent whose approval code records without calling `evaluate` (EX-14), and they are journaled and idempotent in `ExecEngine` (EX-13). INV-01 and INV-02 apply as everywhere. INV-06 concerns Trade Intents, so it is not weakened. An AI-originated close, including one with exit reason EMERGENCY (RC), is an ordinary Trade Intent and takes the risk-reducing path of RK-11. |

Inputs, all stamped with `as_of` and age. The risk-reducing path (RK-11) reads only the intent, the trade's book, `positionAmt` and the order records of the positions and orders row; it records the limit-set version if one exists but depends on none, and reads no market, cost, feature, equity or system-flag input.

| Group | Fields | Source and tag |
|---|---|---|
| Intent and limits | action, symbol, side, type, sizing request (risk fraction preferred, or notional fraction), protection block, `strategy_version_id`, `book`; the CURRENT `rls_` version and the lock state (pins, RK-28) | `ToolGateway`, `Config`, `risk_state` |
| Account | `totalWalletBalance`, `totalMarginBalance`, `availableBalance`; HWMs; day and week start equity; flows | `account`, `balance` v3, BX-ACC-07 VERIFIED |
| Positions, orders | `positionAmt`, `entryPrice`, `markPrice`, `liquidationPrice`, `isolatedWallet`, `notional`, `adl`; working entries (both order stores); reservations | `positionRisk` v3, BX-ACC-06 VERIFIED; BX-DC-06 |
| Symbol rules | tick, step, `minQty`, `maxQty`, `MIN_NOTIONAL`, `PERCENT_PRICE`, `marketTakeBound`, status; `leverageBracket` | `exchangeInfo`, BX-FLT-01/02, BX-ACC-05 VERIFIED |
| Market, costs | mark, bid, ask, funding rate, next funding time, interval; `estimate_execution`; `commissionRate`, fee tier, BNB flag | BX §13/§14, BX-ACC-10/11 VERIFIED |
| Features, system | volatility, `RegimeState`, correlation clusters; entry-gate snapshot, `live_authorized`, AAL, stage and allocation, `f_cert`, loss state, loss-event flags (RK-28) | `Intel`, `Portfolio`, `Sys`, `Promo`, `risk_state` |

`RiskVerdict` (field semantics here; JSON Schema in TOOLS.md). A§20 mapping: `approved` = verdict is not REJECTED; `maximum_position` = `approved_quantity`; `maximum_loss` = `max_loss_fraction`; `risk_reward` = `risk_reward_net`.

| Field | Meaning |
|---|---|
| `verdict` | `APPROVED`, `APPROVED_CLIPPED` (smaller than requested, `RISK.SIZE_CLIPPED`), `REJECTED` (tool_status `REJECTED_BY_RISK`, outcome_class `NOT_SENT`). A risk-reducing intent is `APPROVED` with no sizing fields, or `REJECTED` with `RISK.REDUCE_ONLY_REQUIRED` |
| `reason_codes[]`, `binding_constraint` | `RISK.*` codes; the cap that set the final size |
| `approved_quantity`, `approved_notional_fraction`, `effective_leverage` | after rounding down; leverage is an output (RK-44) |
| `risk_fraction_effective`, `max_loss_fraction`, `worst_case_loss_R` | planned loss at the stop incl. costs, as a fraction of base equity and in R (at least 1) |
| `risk_reward_net`, `liq_price_estimate`, `liq_buffer_ratio` | net of fees and slippage, null without a take-profit; pre-trade estimate, replaced by the exchange value after the fill |
| `utilization{}` | per limit: used, effective limit (and authored limit where held, RK-28), headroom, after this intent |
| `limit_set_version`, `lock_id`, `valid_until`, `inputs_hash`, `inputs_age_ms`, `dry_run` | audit and replay |

AI-facing results use fractions and R, not currency (D-28). **RD-Q-21 (default adopted 2026-10-09, no departure):** this binds the external providers (Claude and ChatGPT); the local model may see absolute equity, since nothing leaves the PC. `calculate_risk` is a dry run: no side effect, no reservation, no intent id consumed; it may be stale at submission, hence the dispatch re-evaluation; identical in every book.

```json
{ "verdict": "APPROVED_CLIPPED", "reason_codes": ["RISK.SIZE_CLIPPED", "RISK.LIMIT_ACCOUNT_EXPOSURE"],
  "binding_constraint": "max_gross_exposure_fraction", "approved_quantity": "0.012",
  "max_loss_fraction": 0.0043, "worst_case_loss_R": 1.08, "effective_leverage": 4,
  "limit_set_version": "rls_01J...#7", "dry_run": false }
```
(Shape only; the numbers are illustrative, not recommendations.)

## 3. Evaluation order (RK-S0a, RK-S1, RK-S0b, RK-S2..RK-S10)

Clip (C) when a smaller size satisfies a limit; reject (R) when no size does, or the clipped size is below the exchange minimum. Codes are GL 2.12. Every limit named below is the effective limit (RK-28).

Order: RK-S0a for every intent; RK-S1 classifies; a risk-reducing intent is checked for reduce-only validity there and goes straight to RK-S10 (no step between them runs); a risk-increasing intent continues with RK-S0b and RK-S2..RK-S10. RK-S0a and RK-S0b are the two halves of the former single precondition step: the half that needs market data, the limit set, the symbol list or a no-trade condition applies to risk-increasing intents only.

| Step | Applies to | Check | Codes |
|---|---|---|---|
| RK-S0a | every intent | Repeated `ti_` id returns the existing intent (its own reservation is never counted against itself); intent younger than `exec.intent.ttl_s`; for an action on an existing trade or order, the trade or order exists and the book is the trade's own book, so a restart with `live_authorized` false cannot strand a real position (RK-AS8); shape and schema already validated by `ToolGateway` | `RISK.DUPLICATE_INTENT`, `STALE_INTENT`, `TOOL.NOT_FOUND` |
| RK-S1 | every intent | Classify (RK-11). Risk-reducing: reduce-only validity from the exchange-read position (side opposite to `positionAmt`, quantity at most `abs(positionAmt)`); a CANCEL_ORDER must name one of our open non-protective orders (TL-32 refuses stops, trailing and foreign orders); then RK-S10. No mark, NTC, limit-set, stage, active-set, `live_authorized` or freshness check applies | `RISK.REDUCE_ONLY_REQUIRED` |
| RK-S0b | risk-increasing | Limit set exists; book enabled, stage eligible, `live_authorized` (INV-19); symbol in `universe.active_set` and TRADABLE; entry-gate snapshot fresh and no active NTC (the NTC code is returned); inputs fresh (RK-14) | `NTC.NO_LIMIT_SET` and the other active `NTC.*`, `MODE.*`, `RISK.SYMBOL_NOT_ACTIVE`, `RISK.CALC_FAILURE` |
| RK-S2 | risk-increasing | Protection invariants: stop present, on the loss side, before the liquidation estimate (INV-01, INV-02) | `RISK.NO_STOP`, `STOP_WRONG_SIDE`, `STOP_BEYOND_LIQUIDATION` |
| RK-S3 | risk-increasing | Account-level limits (need no size): daily, weekly, drawdown | `RISK.LIMIT_DAILY_LOSS`, `LIMIT_WEEKLY_LOSS`, `LIMIT_DRAWDOWN` |
| RK-S4 | risk-increasing | Position conflict, then count (rules below) | `RISK.POSITION_CONFLICT` (GL 2.12), `RISK.LIMIT_OPEN_POSITIONS` |
| RK-S5 | risk-increasing | No-martingale and no-loss-chasing rules (RK-53..RK-55) | `RISK.INV_NO_MARTINGALE`, `INV_LOSS_CHASING` |
| RK-S6 | risk-increasing | Sizing (section 5): `f_eff`, loss per unit, `q_risk` | `RISK.LIMIT_AAL_MULTIPLIER` |
| RK-S7 | risk-increasing | Clip chain over the rows RK-L01, L03..L08, stage allocation and margin; derive leverage (L09); liquidation buffer (L10) | the `RISK.LIMIT_*` code of each row, `LIMIT_STAGE_ALLOCATION`, `INSUFFICIENT_MARGIN` |
| RK-S8 | risk-increasing | Exchange feasibility: round down to step, `minQty`, `maxQty`, `MIN_NOTIONAL`, tick, `PERCENT_PRICE` | `RISK.SIZE_BELOW_MINIMUM`, `SIZE_CLIPPED` |
| RK-S9 | risk-increasing | Re-verify every limit on the final quantity; any violation is a defect | `RISK.CALC_FAILURE` |
| RK-S10 | every intent | Verdict, reservation (risk-increasing only), audit row, `TRADE_APPROVED` or `TRADE_REJECTED` | none |

| ID | RK-S4 rules (position conflict, then count) |
|---|---|
| RK-S4a | Position conflict (M§21, EX section 3 layer against duplicate entries; this document owns the check). An ENTER_LONG or ENTER_SHORT is `REJECTED` with `RISK.POSITION_CONFLICT` when, in the same book, its symbol has any of: an open trade (not yet CLOSED, EX 4.3); a working or UNKNOWN entry order in either order store; a live reservation of another intent; a non-flat `positionRisk` in either direction, whoever opened it. The only way to add to a held symbol is ADD on that trade (whole-trade sizing, RK-46; no averaging down, RK-55). A larger opposite-direction ENTER therefore cannot flip a position, and two triggers cannot each open a trade on one symbol: the second sees the first one's reservation (RK-12). To reverse, CLOSE first, then ENTER once the trade is CLOSED and the position verified flat. In one-way mode `positionRisk` holds one signed `positionAmt` per symbol (VERIFIED, BX-ACC-06, BX-ACC-01); that a larger opposite order nets through zero and flips is the usual one-way behaviour and is not separately probed (RV, RK-AS11), and the rule does not depend on it. A foreign position on a traded symbol is also a conflict (preflight forbids it, BX-DC-13). |
| RK-S4b | Counting rule for `L07` (`max_open_positions`). Count = distinct symbols in the book with a non-flat position, an open trade, a working or UNKNOWN entry order, or a live reservation. An ENTER adds one (after RK-S4a, so it is always a symbol not yet counted); an ADD adds none; a reservation released on a terminal unfilled order stops counting. `LIMIT_OPEN_POSITIONS` rejects when the count after this intent would exceed the effective limit. |

## 4. Hard-limit catalogue (M§25)

`risk.limits.*` are user-owned class H ceiling settings with AI reach NEVER. A working set remains subject to governance (RK-22) and the tighter applicable user limit at every evaluation. Denominators are E_base for per-trade and per-position rows and E_acct for exposure rows (RK-40). Loss rows specify their own venue and equity bases. The “Tighter” column gives the direction that reduces risk. RK-28 continues to hold affected working-limit changes during a loss event.

| Id | Key | Unit | Code (kind) | Scope | Breach action | Tighter | Loss-event lock (RK-28) |
|---|---|---|---|---|---|---|---|
| RK-L01 | `max_risk_per_trade_fraction` | planned loss at the stop incl. costs / E_base; whole trade for ADD | LIMIT_RISK_PER_TRADE (R/C) | trade | clip | lower | no |
| RK-L02 | `initial_risk_fraction` | same; seeds `f_cert` once per book (RK-52) | none | book | later edits have no effect | lower | no |
| RK-L03 | `max_position_notional_fraction` | notional / E_base | LIMIT_POSITION_NOTIONAL (R/C) | position | clip | lower | no |
| RK-L04 | `symbol_caps.<SYMBOL>` | notional / E_base, overrides downward | LIMIT_SYMBOL_CAP (R/C) | symbol | clip | lower | no |
| RK-L05 | `max_gross_exposure_fraction`, `max_net_exposure_fraction` | sum of notionals, signed sum / E_acct | LIMIT_ACCOUNT_EXPOSURE (R/C) | account | clip | lower | held |
| RK-L06 | `max_open_risk_fraction` | sum of planned losses at stops / E_acct | LIMIT_OPEN_RISK (R/C) | account | clip | lower | held |
| RK-L07 | `max_open_positions` | count | LIMIT_OPEN_POSITIONS (R) | account | reject | lower | held |
| RK-L08 | `max_cluster_risk_fraction`, `max_sector_exposure_fraction` | cluster open risk / E_acct; sector notional / E_acct | LIMIT_CORRELATION (R/C) | cluster, sector | clip, else reject | lower | held |
| RK-L09 | `max_leverage` | multiple; effective = min(request, limit, bracket, buffer-derived) | LIMIT_LEVERAGE (R/C) | position | clip | lower | no |
| RK-L10 | `min_liq_buffer_ratio` | (entry to liquidation) / (entry to stop), greater than 1 | LIMIT_LIQUIDATION_BUFFER (R) | position | reject; open positions: `Guard` (INV-02) | higher | no |
| RK-L11 | `daily_loss_fraction` | Closed trades realized during the UTC day on this venue, net of their fees and funding, divided by the venue's day-start equity. Exclude unrealized PnL on open positions. | LIMIT_DAILY_LOSS (R) | venue | 20% default. Block new entries to the next UTC day (RK-90). | lower | held |
| RK-L12 | `weekly_loss_fraction` | UTC ISO-week result including unrealized PnL, fees and funding, excluding external flows, divided by week-start equity | LIMIT_WEEKLY_LOSS (R) | account | latch to next week | lower | held |
| RK-L13 | `max_drawdown_fraction` | Drawdown from this venue's equity high-water mark. | LIMIT_DRAWDOWN (R) | venue | 25% default, BLOCK_ONLY. Resume under RK-90. | lower | held |
| RK-L14 | `account_breach_action`, `breach_grace_s` | enum BLOCK_ONLY, WIND_DOWN, FLATTEN; seconds | none | See RK-91 for the three venue loss stops. Other breach rules retain their existing scope. | `Guard` executes the applicable breach action. Daily loss, drawdown and total loss block new risk on the affected venue. | toward FLATTEN; lower | held; action and grace in force at breach start |
| RK-L15 | `aal_single_multiplier` | in (0, 1] | LIMIT_AAL_MULTIPLIER (C) | AAL = AI_SINGLE | scales `f_eff` | lower | no |
| RK-L16 | `dyn.*` reference points and floors | see RK-51 | none | sizing | multiplier at most 1 | see RK-51 | no |
| Total loss | `max_total_loss_fraction` | Loss from this venue's own flow-adjusted highest equity. Automatic drawdown recovery never rebases this peak. | TOTAL-LOSS-PER-VENUE-HWM-20261127 | venue | At 40%, block all risk increases on this venue. E-mail immediately and every six hours until the user resumes that venue. Open positions retain their stops and reduce-only management. Only human resume rebases this peak. | lower | human resume |

| ID | Governance rule |
|---|---|
| RK-20 | A set is complete or not written; no defaults fill gaps. Missing or invalid: `SYS.CONFIG_INVALID`, and `NTC.NO_LIMIT_SET` persists. |
| RK-21 | Core validates structure and exchange feasibility, never appetite. All numbers finite (M§26: nothing unlimited); fractions at least 0 (0 blocks); multipliers in (0, 1]; `max_leverage` at least 1; `min_liq_buffer_ratio` greater than 1 (INV-02 floor). |
| RK-22 | `set_risk_limits(base_version, limits, rationale, evidence_refs)` (`limits` is a complete set, RK-20; the diff against the base is computed by code, TL-27): compare-and-swap on `base_version`; role, cycle, evidence class, rate limit, confirmation and delay per SC-D04; audit row first (INV-20). TIGHTEN, NEUTRAL and BOOTSTRAP are current at acceptance; LOOSEN and MIXED are PENDING for `sec.gov.loosen_effect_delay_s` (class H, owner SECURITY) and become current at activation (`GOV_ACTIVATED`). A version that becomes current governs the evaluations that start afterwards, and the effective value of each key follows RK-28, which is applied at that instant: a loosening accepted before a loss event and activated inside it is held exactly like one accepted inside it, and the lock does not depend on the value of the delay. |
| RK-23 | Tightening an exposure, count, cluster, notional or leverage key below current utilization closes nothing: it blocks risk-increasing intents until utilization falls. Tightening L11, L12 or L13 below the current measure makes the measure a breach at once (RK-28 (b), RK-90): the latch or level block applies and RK-91 applies the action for that limit. Daily loss and drawdown block new risk without flattening. `account_breach_action` never applies to exposure or count limits. A tightening is never delayed. |
| RK-24 | The "Tighter" column is the single source for SC-D04's `change_kind` (TIGHTEN, LOOSEN, MIXED, NEUTRAL) and for the pin order of RK-28 (`account_breach_action`: BLOCK_ONLY, then WIND_DOWN, then FLATTEN is increasingly tight). |
| RK-25 | The engine adds `change_flags` to the audit row and `LIMITS_CHANGED` (at acceptance and again at activation, SC-D04 rule 8), judged at the instant the loosening becomes current: `LOOSENED_IN_LOSS_STATE` (any key loosened while loss state is active, RK-53), `LOOSENED_WHILE_BREACHED` (a key at or past its limit, or a latch or grace window, was active), `LOOSENED_IN_WARN_ZONE` (a loss measure was above `risk.inv.warn_fraction` of its limit, RK-28 (d)), `EFFECT_DEFERRED` (RK-28 held at least one key; the per-key diff lists the held keys and their release condition). |
| RK-26 | The user sets the hard ceiling in settings. The dashboard shows the ceiling and effective working limits. The AI can adjust its working set only inside the ceiling. |
| RK-27 | `LIMITS_CHANGED` carries diff, `change_kind`, flags, rationale; `Notify` severity is high when a flag is set; the dashboard keeps the version history and shows, for each held key, the authored value, the effective value and the release condition. `get_risk_limits` returns the same three fields (TOOLS TL-25). |
| RK-28 | **Loss-event lock: effect time, not authorship.** Loss event = any of: (a) a daily or weekly latch is active (RK-90); (b) a breach: a measure at or beyond its effective L11, L12 or L13 limit, `breach_grace_s` running, or a breach action (RK-91) begun and not complete; (c) loss state is active (RK-53); (d) warn zone: a measure of L11, L12 or L13 is above `risk.inv.warn_fraction` of its effective limit (RK-90), which also covers a move toward a limit that is purely unrealized. Protected keys are the rows marked "held": L05, L06, L07, L08, L11, L12, L13, L14. **The rule is applied at the instant a version becomes current**: acceptance for TIGHTEN, NEUTRAL and BOOTSTRAP, activation (`GOV_ACTIVATED`) for LOOSEN and MIXED, which SC-D04 rule 3 holds PENDING (RK-22). If the new authored value of a protected key is looser than its effective value at that instant and a loss event is active, the loosening is versioned, audited and flagged as usual (authorship, UD-17) but held: the engine records `pin(k)` = the effective value of `k` just before, and evaluates `eff(k) = tighter(authored(k), pin(k))`. A loosening queued before the event and activated inside it is therefore held, and a pending version does not escape the lock by timing. A TIGHTEN is effective at once and, where a pin exists, lowers it to the new value (a later LOOSEN pins at the tightened value). So no sequence of `set_risk_limits` calls, in one GOVERN cycle or many, raises `eff(k)` above the lowest value it had since the event began. **Release** of all pins happens at the first instant no loss event is active, that is, the latest of: the next latch boundary of every latch active at that time (next UTC day for L11, next ISO week for L12), the end of any breach, loss state clearing (new `HWM_closed`, RK-53), and every loss measure back under the warn fraction; the flat-book release of RK-30 can end it earlier. The engine writes the audit row first (INV-20), emits `LIMIT_LOCK_RELEASED` with the release condition (LATCH_BOUNDARY, BREACH_END, LOSS_STATE_CLEARED, WARN_CLEARED or STALL_WEEK) when at least one pin existed, and notifies at normal severity, then the authored values apply. Release has no hysteresis: a loosening held in the warn zone applies as soon as the measure is back under the fraction (residual, RK-08; the fraction is calibrated by evidence, RK-AS5). Consequences: a latched account stays blocked until its boundary however high the AI sets the limit; open-position and exposure caps cannot be raised to resume entries inside the event; inside an active breach or `breach_grace_s` the action and the grace that `Guard` executes are the ones in force when the breach began (they can be tightened, never loosened). Keys not marked are effective at once; planned loss per trade stays bounded by the ladder and its independent check (RK-52, RK-53), a larger allocation c is held by `Promo` inside a loss event (LR-47), and notional, leverage and liquidation-buffer keys are outside the lock by choice (RQ-07). `eff` is never looser than the authored version, so INV-06 holds a fortiori. The pins are part of `risk_state` and of the audit row that created them; a restart cannot clear them, and if they cannot be read the engine blocks risk-increasing intents (RK-14) until they are rebuilt from the audit chain. |
| RK-29 | **GOVERN wakes and review requests.** A loss event may wake a GOVERN cycle by itself (drawdown and stage events, including a demotion: GL 1.3, LR-28). That cycle keeps its tools; because of RK-28 it cannot resume entries or raise protected limits inside the event, and it can still tighten, change unprotected keys and act on the promotion policy and the active set (`Promo` still takes no allocation increase inside the event, LR-47). `request_limit_review` with reason DRAWDOWN is accepted by `ToolGateway` only when `RiskEngine` reports, from `risk_state` and not from the argument, utilization above `risk.inv.warn_fraction` (RK-90) for at least one of L11, L12, L13; otherwise it is answered `TOOL.INVALID_ARGUMENT` and queues nothing. The per-reason cooldown of TL-30 still applies. A review admitted in the warn zone is inside the loss event by RK-28 (d), so it cannot loosen a protected key either: it exists to tighten, to look at the evidence and to act on unprotected keys. |
| RK-30 | **Lock liveness: flat-book release.** A hold must not become a permanent halt. A drawdown breach on a flat book (L13 is level-based, RK-90) or a protected key tightened to a blocking value cannot end by itself: loss state clears only on a new `HWM_closed`, which needs entries, and entries are what is blocked. A stall exists when the book is flat (no open trade, no non-flat `positionRisk` in either direction, no working or UNKNOWN entry, no live reservation), at least one pin exists, and a minimum-size dry run of an ENTER with a valid stop (as RK-64, effective limits) on every TRADABLE symbol of `universe.active_set` that no NTC blocks is rejected with the code of a protected key (`LIMIT_ACCOUNT_EXPOSURE`, `LIMIT_OPEN_RISK`, `LIMIT_OPEN_POSITIONS`, `LIMIT_CORRELATION`, `LIMIT_DAILY_LOSS`, `LIMIT_WEEKLY_LOSS`, `LIMIT_DRAWDOWN`). The stall begins at the instant these conditions first hold together; a pin is created only by a loosening that becomes current, so the wait counts from that loosening and not from the breach. At the first ISO-week boundary (Monday 00:00 UTC) that falls at least `risk.inv.lock.stall_min_s` after the stall began (class C, proposed default 86400 - to be calibrated by evidence), if the stall still exists, all pins release: audit row first (INV-20), `LIMIT_LOCK_RELEASED` with release condition STALL_WEEK, notification at high severity, then the authored values apply. It releases pins only: a latch ends at its own boundary (RK-90), RK-53 still holds the per-trade risk fraction, `Promo` still holds allocation increases while a loss event is active (LR-47), and every limit the authored set still violates keeps blocking entries (an L13 not loosened above the current drawdown keeps `RISK.LIMIT_DRAWDOWN`). With any exposure, working entry or reservation open there is no stall release. Residual: the AI can flatten to reach it (a reduction), and the authored values then apply one week boundary after the stall began, with loss state possibly still active. RQ-08. |

```mermaid
stateDiagram-v2
  [*] --> FREE
  FREE --> FREE: TIGHTEN, or a LOOSEN that becomes current with no loss event, effective at once
  FREE --> HELD: LOOSEN becomes current while a loss event is active, pin is the value in force
  HELD --> HELD: TIGHTEN lowers the pin, further LOOSEN changes nothing effective
  HELD --> FREE: no loss event active, or flat-book release RK-30, audit row first, authored value applies
```
(State of one protected key. A LOOSEN is PENDING for the SC-D04 delay before it becomes current.)

Not changeable by the AI (GL 2.14): the user's hard ceilings (`risk.limits.*`); funded capital; margin type, position mode, leverage brackets, filters (INV-14); protective orders (INV-01); `risk.inv.*` (class C); `bench.*`.

## 5. Sizing function (M§25, M§45)

| ID | Rule |
|---|---|
| RK-40 | `E_acct = min(totalWalletBalance, totalMarginBalance)`: unrealized profit never raises size and unrealized loss lowers it. `E_base = E_acct x c` where `c` is the current per-account capital rung or the smaller share permitted by the strategy. Its own gross notional and open risk are capped at c x L05 and c x L06 (`q_stage`, `LIMIT_STAGE_ALLOCATION`). The approved ladder starts at 10% once reference capital reaches USD 1,000 and rises to 25/50/100% on the recorded criteria. Smaller accounts can use their full balance. (LIVE-CAPITAL-LADDER-AUTO-20261126). |
| RK-41 | `f_eff = min(f_req, L01, f_cert) x m_aal x m_dyn`; every multiplier is at most 1. A notional-fraction request is converted to its implied risk fraction and clipped to `f_eff`. |
| RK-42 | Costs enter the loss per unit: entry slippage from `estimate_execution`, capped at `marketTakeBound` x mark (field VERIFIED, BX-FLT-01); stop-exit slippage x `k_s` = `risk.inv.cost.stop_slip_multiplier` (proposed default 2.0 - to be calibrated by evidence); entry fee by order type, exit fee taker; adverse funding only, over `n_fund` = `risk.inv.cost.funding_intervals` intervals (proposed default 3 - to be calibrated by evidence). The stop is rounded to tick toward the entry, never wider. |
| RK-43 | Fallbacks: no execution estimate means slippage = `marketTakeBound` x mark (conservative); fee rate, funding or bracket unknown means `RISK.CALC_FAILURE`. |
| RK-44 | Leverage is an output. Pre-trade liquidation estimate (own derivation from the generic maintenance-margin condition; the exchange formula is undocumented in the pages read, BX-ACC-08 RV; compared with `positionRisk` after the fill, BX-PROBE-20): LONG `P_liq = (P_e (1 - 1/lev) - cum/q) / (1 - mmr)`, SHORT `P_liq = (P_e (1 + 1/lev) + cum/q) / (1 + mmr)`; `mmr`, `cum` from the bracket of the final notional (field names VERIFIED, BX-ACC-05; semantics RV). `lev_eff` = the requested leverage, else the lowest at which the margin for `q_risk` fits `availableBalance`; never above `L09`, the bracket maximum, or the highest leverage keeping the ratio at least `L10`; none, even at 1, rejects. |
| RK-45 | Round down only, never up to reach a minimum, to `minQty + k x stepSize` (BX-FLT-02), never by `quantityPrecision` (BX-FLT-01); then recompute the loss (RK-S9). |
| RK-46 | ADD is sized as a whole trade: risk at the stop in force (or the supplied new stop) on the combined position, weighted entry, must stay within `f_eff`. |

```text
P_e     = P_ref + slip_e                 # ask for MARKET BUY, limit price for LIMIT
S_x     = S_tick - k_s * slip_stop       # LONG shown; SHORT mirrors every sign
L_u     = (P_e - S_x) + fee_e*P_e + fee_x*S_x + P_e*max(0, r_fund)*n_fund
q_risk  = f_eff * E_base / L_u
q       = min(q_risk, q_notional, q_symbol, q_gross, q_net, q_open_risk,
              q_cluster, q_stage, q_margin, q_martingale)   # caps net of reservations
q_final = minQty + floor((min(q, maxQty) - minQty) / stepSize) * stepSize
reject SIZE_BELOW_MINIMUM if q < minQty or q_final*P_mark < MIN_NOTIONAL
max_loss_fraction = q_final * L_u / E_base          # <= f_eff by construction
worst_case_loss_R = L_u / (P_e - S_tick)            # >= 1; costs and stop slippage
```

Cap formulas: `q_notional = min(L03, L04) x E_base / P_e`; `q_gross = (L05g x E_acct - gross_used) / P_e`; `q_open_risk = (L06 x E_acct - risk_used) / L_u`; `q_margin = availableBalance / (P_e/lev_eff + fee_e)`; the others follow the same pattern. `r_fund` is the signed rate with "positive means longs pay" assumed (funding formula and timing VERIFIED, BX-FND-01/03; sign convention RV, checked against `income` `FUNDING_FEE`).

## 6. Dynamic risk, adaptive risk, no martingale (M§25, M§26, M§44)

RK-50: the only upward path for realized risk per trade is the ladder (RK-52). Every other dynamic input multiplies by at most 1.

| RK-51 input | Source | Effect |
|---|---|---|
| Equity | account read | size follows `E_acct` at constant fraction (section 8) |
| Stop distance | intent | denominator of `L_u` |
| Volatility, portfolio volatility | `Intel`, `Portfolio` | `m_vol`, `m_port` = clamp(reference / now, floor, 1) |
| Regime | `RegimeState` | `m_regime` from `dyn.regime.<CODE>` in (0, 1]; UNKNOWN has its own required key |
| Drawdown | `HWM_total` | `m_dd` = clamp(1 - DD / L13, floor, 1) |
| Strategy confidence | calibrated only, once available (AI_PROVIDERS.md) | `m_conf` = clamp(conf / reference, floor, 1); raw or uncalibrated confidence has no effect |
| Strategy performance | `Promo` evidence | allocation c and the ladder, not a multiplier |
| Exposure, correlation | `Portfolio` | caps L05..L08 |

References and floors are class A (`risk.limits.dyn.*`); a looser reference is a LOOSEN. The functional form and the bound of 1 are class C.

**RK-52 Ladder.** `f_cert` is a per-book state (same logic in every book, D-37), created at L02 on first use. It falls at once to L01 if L01 drops below it, and one step on `STAGE_DEMOTED` or an unresolved protection or reconciliation incident. It rises one step (times 1 + `risk.inv.ladder.step_fraction`, capped at L01) only if all hold: loss state inactive; the strategy holds a live tier whose latest `Promo` live gate passed, no demotion pending; no unresolved incident and an unchanged regime class for `risk.inv.ladder.min_dwell_s`; slippage error inside the `promo` gate; drawdown at most `risk.inv.ladder.max_dd_use` x L13. Proposed defaults - to be calibrated by evidence: step 0.25, dwell 604800 s, max_dd_use 0.5. Raising L01 alone never raises `f_cert`. Each move is an audit row with the predicate values.

```mermaid
stateDiagram-v2
  [*] --> NORMAL
  NORMAL --> LOSS_STATE: realized equity below HWM_closed
  LOSS_STATE --> NORMAL: new HWM_closed
  NORMAL --> NORMAL: evidence predicates hold for the dwell, f_cert up one step
  NORMAL --> NORMAL: demotion or incident, f_cert down one step
  LOSS_STATE --> LOSS_STATE: f_cert may only fall
```

| ID | Rule |
|---|---|
| RK-53 | `INV_LOSS_CHASING`: while loss state is active (realized, flow-adjusted equity below `HWM_closed`), `f_cert` cannot rise. An independent check, not the sizing code, also requires `f_eff` not above the value in force at the last `HWM_closed`, and clips otherwise. In loss state this check, not the lock, is what keeps a loosened L01, L15 or `dyn.*` key (RK-L16) from raising the per-trade risk fraction. It compares fractions of E_base, so a raised allocation cap c is not caught by it; that path is closed in `Promo`, which takes no allocation increase inside a loss event (LR-47, RK-AS6). It can fire only on a defect or a race, which is its purpose. |
| RK-54 | `INV_NO_MARTINGALE`: after a trade on symbol X closes with R below 0, for `risk.inv.martingale.window_s` (proposed default 86400 - to be calibrated by evidence) or until a later trade on X closes at R of 0 or more, an entry on X is clipped to the losing trade's peak quantity and risk fraction. A tighter stop cannot enlarge the size. |
| RK-55 | `INV_NO_MARTINGALE`: ADD is rejected when the mark is on the loss side of the combined position's weighted entry (no averaging down). |
| RK-56 | Never raising risk (M§44, M§26): realized-loss streak, drawdown depth, a missed or hit benchmark (INV-17), stated confidence without evidence, "recover losses". They are not inputs to `evaluate` (RK-16); RK-S5 is a second path; tests RK-T02, RK-T03. Authoring a looser limit after a loss is a further path, closed for the account-level, exposure, count and cluster keys by RK-28 and RK-29 (tests RK-T09, RK-T12); a larger allocation after a loss is another, closed by LR-47. |

## 7. Portfolio intelligence (M§43, A§38, A§40)

`Portfolio` publishes a `PortfolioSnapshot` on `POSITION_*`, fills and throttled marks. A stale snapshot gives `RISK.CALC_FAILURE` for a risk-increasing intent; a risk-reducing intent does not read it (RK-11).

| Metric | Definition | Feeds |
|---|---|---|
| Directional and sector exposure | gross, net, long, short, per-label notional / E_acct | L05, L08 |
| Correlation and clusters | RK-61 | L08, `get_correlation_matrix` |
| Open risk | sum of planned losses at stops, reservations included | L06 |
| Stress loss | every stop hit together, with `k_s` slippage, no hedge credit | reported; bounded by L06 |
| Portfolio volatility | covariance of 1h returns under the RK-61 correlation rule | `m_port` |
| Liquidation risk | minimum over positions of (mark - `liquidationPrice`) / mark, exchange value (BX-ACC-08) | L10, `Guard` |
| Aggregate drawdown | `HWM_total` and `HWM_closed`; day and week results; time under water | L11..L13, `m_dd`, loss state |

| ID | Rule |
|---|---|
| RK-61 | Correlated positions are one bet. Returns at 1h; windows 168 h and 720 h; the larger absolute correlation is used; a cluster is a connected set with absolute correlation at least `risk.inv.corr.cluster_rho` (0.7); `risk.inv.hedge_credit` is 0, so cluster risk is the sum of absolute planned losses. All are proposed defaults - to be calibrated by evidence. Crypto majors are expected to cluster, so the cluster cap will often equal the open-risk cap. |
| RK-62 | Sector labels come from `underlyingSubType` where populated (values RV) plus the `Intel` mapping. An unlabelled symbol joins its highest-correlation cluster. |
| RK-63 | Centralized risk (A§38): one `RiskEngine` for all strategies, symbols and tiers; L07 caps simultaneous positions. |
| RK-64 | Scanning (A§39): `OppEngine` marks each Opportunity `risk_feasible` from a dry run at minimum size; infeasible ones carry the code and are not offered as candidates. |

## 8. Compounding engine (M§45)

| ID | Rule |
|---|---|
| RK-70 | Size is recomputed from `E_acct` at every evaluation (fixed fraction): gains compound, losses shrink the next size. No schedule and no growth-rate input exist. |
| RK-71 | Deposits (`ACCOUNT_UPDATE` reason `DEPOSIT`, `income` TRANSFER types; names VERIFIED, BX-SEC-08, BX-ACC-11) adjust the HWMs and day and week bases: a deposit is not profit. A `WITHDRAW` event halts (INV-15). |
| RK-72 | Leverage is not a size lever: no rule raises `q` to use available leverage (RK-44). |
| RK-73 | No full-Kelly or growth-optimal fraction in v1: small-sample estimates overstate edge. It may be shown as information, never passed to `evaluate` (PROPOSED). |

## 9. Benchmarks (M§27, M§46, M§83)

The dashboard shows the net result of each UTC day as a percentage of that venue's equity at the start of the day and the same return for all venues combined. Compare both with the daily 10% benchmark. For each venue and for the combined total, set each UTC day's target to that day's actual opening equity multiplied by 1.10. The compounding line connects these daily targets as the actual opening equity changes. The equity benchmark is USD 30,000,000. Realized performance, drawdown, open risk and exposure remain visible. Only the dashboard consumes these benchmarks (BENCHMARK-PERCENT-30M-20261127, INV-17).

| ID | Guarantee that benchmarks cannot affect risk, size or trading |
|---|---|
| RK-75 | Computed and rendered only in `dash`; `bench.*` is class H and AI reach NEVER; never in Evidence Packs, prompts or tool results. |
| RK-76 | `RiskEngine`, `Evidence`, `ToolGateway`, `Scheduler`, `Trigger` have no import path to the benchmark module (import-graph test). |
| RK-77 | No key and no code path stops trading at a daily figure, forces a trade, or raises size or leverage after a miss. Above or below the display benchmark the system continues normally, or NO_TRADE if nothing is valid. |
| RK-78 | The AI sees its real daily and weekly result as a fraction of equity against its limits (A§40), never the benchmark. |
| RK-79 | Metamorphic test RK-T03: with `bench.*` absent, 0 or 1e9, verdicts and Evidence Pack hashes are identical on a replay set. |

## 10. NO-TRADE gates (M§55, A§7, A§41)

NO_TRADE is a normal outcome (M§15). Gates run in this order; the first failing code is the reported reason and all active codes are listed. Codes are GL 2.12; thresholds live in the owner namespaces (`data.*`, `intel.*`, `exec.*`).

```mermaid
flowchart LR
  W["Wake or intent"] --> A["G01-G07 system gates"] --> B["G08 loss latches"] --> C["G09 execution quality"] --> D["G10 RiskEngine"] --> OK["Approved"]
  A -->|"fail"| NT["NO_TRADE with codes"]
  B -->|"fail"| NT
  C -->|"fail"| NT
  D -->|"REJECTED"| NT
```

| Gate | A§41 condition | Codes | Scope |
|---|---|---|---|
| G01 | system unsafe | `NTC.EMERGENCY_ACTIVE`, `DB_CORRUPTION`, `AUDIT_UNWRITABLE`, `PREFLIGHT_FAILED`, `WITHDRAWAL_PERMISSION_DETECTED` | global |
| G02 | not authorized | `NTC.LIVE_NOT_AUTHORIZED`, `STOP_LIVE_ACTIVE` (LIVE book), `NO_LIMIT_SET`, `NO_STRATEGY_ELIGIBLE` | global |
| G03 | reconciliation pending, unknown position state, missing protective order | `NTC.RECONCILIATION_PENDING`, `RECONCILIATION_FAILED`, `UNKNOWN_POSITION_STATE`, `SYMBOL_FROZEN`, `MISSING_PROTECTION`, `EXCHANGE_INCONSISTENT` | global or symbol |
| G04 | exchange degraded | `NTC.NETWORK_DOWN`, `EXCHANGE_DEGRADED`, `ABNORMAL_LATENCY`, `SYMBOL_REDUCE_ONLY` | global or symbol |
| G05 | clock, power | `NTC.CLOCK_SKEW`, `POWER_ON_BATTERY` (LIVE), `POWER_GAP_RESYNC` | global |
| G06 | bad market data | `NTC.STALE_MARKET_DATA`, `INVALID_PRICE`, `MISSING_ORDER_BOOK` | symbol |
| G07 | AI unavailable or unusable | `NTC.AI_UNAVAILABLE` (AAL below AI_SINGLE), `SELF_PAUSE`, `MALFORMED_AI_RESPONSE` | global or cycle |
| G08 | daily loss, drawdown, venue loss limits reached | `RISK.LIMIT_DAILY_LOSS`, `LIMIT_WEEKLY_LOSS`, `LIMIT_DRAWDOWN` | venue for daily, drawdown and total loss. The 40% human-resume stop is separate from the automatic 25% drawdown recovery. |
| G09 | high spread, thin liquidity, excessive slippage | `NTC.HIGH_SPREAD`, `INSUFFICIENT_LIQUIDITY`, `EXCESSIVE_SLIPPAGE` | symbol |
| G10 | risk limit exceeded (per intent) | all other `RISK.*` | intent |
| (AI) | AI disagreement too high, insufficient evidence | `AGENT.DISAGREEMENT_HIGH`, `INSUFFICIENT_EVIDENCE`: reasons in a NO_TRADE Decision, not gates | decision |

| ID | Rule |
|---|---|
| RK-80 | `Sys` evaluates G01-G09 before scheduling an ENTRY episode, so no provider budget is spent while a gate holds; `Sys` reads the latch state from `RiskEngine` (addition proposed to ARCHITECTURE.md). `RiskEngine` re-evaluates them at RK-S0b (G01-G07, G09) and RK-S3 (G08, against the effective limits of RK-28). |
| RK-81 | Gates block risk-increasing intents only (RK-11): they are checked in RK-S0b and RK-S3, which a risk-reducing intent never reaches. Protection, reduction, wind-down and MANAGE cycles continue, with every global and symbol NTC active and with stale or missing market data. No gate exists for a benchmark (RK-77). **RD-Q-14 (default adopted 2026-10-09, no departure) - no AI available (G07, AAL below AI_SINGLE) with positions open:** new entries stay NO_TRADE; the positions are held under exchange-side protection and `Guard` (HOLD_PROTECTED); the first missed management cycle raises an alert through the approved e-mail channel and portal (DP-12); `ai_outage.position_policy=FLATTEN_AFTER` is an optional setting, and its close is a `Guard` system intent that does not call `evaluate` (RK-17, EXECUTION EX-14, EX 8.1). |

## 11. Kill switch and hard-limit protection (M§54; human controls in SECURITY.md section 7)

| ID | Rule |
|---|---|
| RK-90 | Latch. When the day (week) result reaches the effective daily (weekly) limit, entries are blocked until the next UTC day (ISO week); `LIMIT_BREACHED` is emitted and MANAGE is woken at P1. A latch clears only at its boundary: loosening the limit while it is active does not clear it (RK-28; the loosening is flagged `LOOSENED_WHILE_BREACHED` and `EFFECT_DEFERRED`, and applies at release). The same event may wake GOVERN (GL 1.3), which can tighten at once (RK-29). For venue drawdown, block at 25%. With positions open, entries resume once drawdown falls below 25% and other gates permit. With the venue flat, the automatic resume after 24 hours rebases the drawdown high-water mark and halves size for the next five closed trades. This never clears the 40% total-loss stop or rebases its peak. Above `risk.inv.warn_fraction` of any limit (proposed default 0.8 - to be calibrated by evidence) the dashboard and `get_risk_limits` warn, a DRAWDOWN review request becomes admissible (RK-29) and a loosening of a protected key that becomes current is held (RK-28 (d)); entries are not blocked by the warning. |
| RK-91 | RISK-LIMITS-USER-20261127 and TOTAL-LOSS-PER-VENUE-HWM-20261127 set the venue's daily, drawdown and total-loss stops to block new risk. A breach leaves open positions under exchange protection and normal risk-reducing management. Other breach rules retain their existing scope and action. Where an independent rule calls for a guarded wind-down or flatten, preserve the action and grace in force at breach onset and use reduce-only orders, keeping protection until flat. Emergency actions for independently missing or failed protection remain available. |
| RK-92 | The engine can never prevent a reduction or a close: a risk-reducing intent is not subject to any limit, latch, NTC, limit-set, active-set, stage, `live_authorized` or market-data condition (RK-11), and `Guard` and `Recon` actions do not pass `evaluate` at all (RK-17). They remain subject to exchange state only. |

| Layer | Trigger | Effect | Cleared by |
|---|---|---|---|
| AI self-pause | `pause_trading` | blocks own entries up to `ai.pause.max_s`; lifts nothing | expiry |
| Gate or limit | RK-80, RK-90 | blocks risk-increasing intents | cause cleared, boundary |
| Loss-event lock | RK-28 | holds a LOOSEN of protected keys at the pin | no loss event active (latch boundary, breach ended, loss state cleared, warn zone left), or the flat-book release (RK-30) |
| Breach action | RK-91 | wind-down or flatten | action complete; entries follow the gates |
| STOP LIVE | human | no new real entries, wind-down (D-16) | GO LIVE |
| Emergency STOP or CLOSE_ALL | human, `Guard` | EMERGENCY (GL 2.4) | human, after reconciliation |

Bypass analysis (RK-93):

| Path | Closed by |
|---|---|
| AI calls the exchange | none exists (INV-03) |
| Size through ADD, REPLACE_ORDER, loosening MOVE_PROTECTION | evaluated as risk-increasing (RK-11) |
| Exposure through a second ENTER on a held symbol, an opposite ENTER that flips the position, or two triggers entering one symbol | `RISK.POSITION_CONFLICT` (RK-S4a); reservations (RK-12); ADD is the only way to add (RK-46, RK-55); test RK-T10 |
| A risk-increasing action disguised as a reduction (a "close" that opens or flips, a REPLACE_ORDER that enlarges) | classification by code from the action and OMS records (RK-11); reduce-only validity against the exchange-read position (RK-S1); `reduceOnly` at dispatch (INV-04); tests RK-T05, RK-T11 |
| Loosening limits after a loss: raise a daily or weekly limit to clear a latch, raise exposure or count caps, set BLOCK_ONLY inside the grace window, queue a loosening before the event so that it activates inside it (SC-D04 pending), request a drawdown review without drawdown | held from the instant the version becomes current until no loss event is active (RK-28); DRAWDOWN reviews admissible only above `risk.inv.warn_fraction` (RK-29); latch clears only at its boundary (RK-90); the hold ends early only on a flat stalled book at a week boundary (RK-30); tests RK-T09, RK-T12 |
| Concurrent intents; stale approval; limits changed after approval | reservations (RK-12); re-evaluation at dispatch (RK-13) |
| Retry after timeout | no resend (INV-08); an UNKNOWN entry reserves its full quantity until resolved |
| Restart | reservations rebuilt from exchange state (RECONCILIATION.md); lock pins rebuilt from `risk_state` and the audit chain (RK-28) |
| PAPER and SHADOW brokers | same `evaluate` (D-37) |
| `Guard` emergency and backstop orders, `Recon` repairs, human CLOSE_ALL | not an `evaluate` path, so no limit, latch, NTC or data fault can block them (RK-17); reduce-only with exchange-read quantities (INV-04); no AI input |

## 12. Interfaces and acceptance

Tools: `calculate_risk`, `get_risk_limits`, `set_risk_limits`, `request_limit_review`, `get_portfolio_state`, `get_correlation_matrix`. Events: consumes `RISK_CHECK_REQUESTED`, `POSITION_*`, `ORDER_*`, `STAGE_*`; produces `TRADE_APPROVED`, `TRADE_REJECTED`, `LIMITS_CHANGED` (at acceptance and at activation) and `LIMIT_BREACHED`, `LIMIT_BREACH_CLEARED`, `LIMIT_LOCK_RELEASED` (GL 2.10; the release condition payload of the last is a proposed addition, RK-AS9). State in `Store`: limit sets, verdicts with `inputs_hash`, reservations, `risk_state` (HWMs, `f_cert`, latches, loss-event flags, lock pins with their audit references), snapshots.

Phase 4 (M§84) passes only when these pass:

| Test | Content |
|---|---|
| RK-T01 | An independent second implementation recomputes every limit for random intents and random sets, and no APPROVED verdict violates any. |
| RK-T02 | Martingale suite: loss then larger size, tighter stop, ADD on a loser, L01 raised after a loss. |
| RK-T03 | Benchmark metamorphic test. |
| RK-T04 | Rounding never increases loss, never rounds up. |
| RK-T05 | Fail-safe on NaN, stale or missing inputs, both directions. Risk-increasing: each such input gives `REJECTED` with `RISK.CALC_FAILURE`. Risk-reducing, inverted: with NaN, stale or missing marks and costs, no limit set, the symbol absent from `universe.active_set`, `live_authorized` false, and every global and symbol NTC active, a valid reduce-only REDUCE or CLOSE, a CANCEL_ORDER of an own non-protective order and a stop-tightening MOVE_PROTECTION are APPROVED; an invalid reduce-only intent (wrong side, quantity above the position) is `REJECTED` with `RISK.REDUCE_ONLY_REQUIRED`. |
| RK-T06 | Race and crash: two intents; crash between approval and dispatch. |
| RK-T07 | Limit-version race. |
| RK-T08 | Stop before the liquidation estimate. |
| RK-T09 | Loss-event lock. For each loss event (daily latch, weekly latch, L13 breach, loss state only, grace window running, warn zone only): over random sequences of `set_risk_limits` calls (LOOSEN, TIGHTEN, MIXED, loosen-after-tighten, repeated, accepted inside the event, and accepted before it and activated inside it under the SC-D04 delay) on L05..L08, L11..L14 and `breach_grace_s`, interleaved with clock ticks short of the release and with the flat-book release not yet due, the effective value of every protected key never exceeds the lowest value it had since the event began, the latch stays set, an intent that was blocked stays blocked, and `Guard` executes the action and grace in force at breach start. In short: after a breach, no sequence of `set_risk_limits` calls raises permissible exposure before the boundary. At release the authored values apply after an audit row. A restart in the middle keeps the pins. `request_limit_review(DRAWDOWN)` is refused at or below `risk.inv.warn_fraction` and accepted above it, and a GOVERN cycle it starts cannot loosen a protected key. A tightening of L11..L13 below the current measure becomes a breach at once (RK-23). |
| RK-T10 | Position conflict: ENTER on a losing same-direction position; an opposite-direction ENTER larger than the open position; two ENTERs on one symbol from two triggers evaluated back to back and concurrently (second gets `RISK.POSITION_CONFLICT`, one trade results); ENTER while an entry is working or UNKNOWN; ENTER after CLOSE before the position is verified flat; the count of RK-S4b with an ADD. |
| RK-T11 | Reduction path independence: `Guard` and `Recon` orders dispatch with `RiskEngine` stopped or faulted (call-graph test: they never call `evaluate`); an AI close with a faulted engine is answered `SYS.INTERNAL_FAULT` while `Guard` still closes; INV-04 holds (no reduction opens or flips exposure). |
| RK-T12 | Lock liveness (RK-30). Flat book with an L13 breach, and flat book with L07 or L05 tightened to 0, each with a queued authored loosening: entries stay blocked at every instant before the first ISO-week boundary at least `risk.inv.lock.stall_min_s` after the stall began; at that boundary the pins release with an audit row first and `LIMIT_LOCK_RELEASED` (STALL_WEEK), the authored values apply, and the clock-edge cases (stall begun just before a boundary, a restart across it) behave the same. No release with an open trade, a non-flat position, a working or UNKNOWN entry or a live reservation. The release clears no latch, leaves `INV_LOSS_CHASING` and the `Promo` allocation hold in force, and an L13 not loosened above the drawdown still rejects with `RISK.LIMIT_DRAWDOWN`. |
| RK-T13 | **USER DEPARTURE 2026-10-09 (RD-Q-29 clarification, RD-Q-33).** (a) No staged allocation: a LIVE-book version with no allocation tier sizes with c = 1, so `q_stage` equals the caps of L05 and L06 and `LIMIT_STAGE_ALLOCATION` never binds below them; with a test policy that supplies a cap below 1, sizing follows RK-40 and LR-45 (the mechanism is unchanged). (b) Resting entry: an ENTER approved as a resting limit keeps its full quantity reserved (RK-12) until terminal; a daily-loss latch that begins while it works blocks a second intent on that symbol and cancels the working order by id whatever the breach action, BLOCK_ONLY included (GL BK-07, EXECUTION EX-77; decided 2026-10-09, review finding DA-02); a fill that arrived before the cancel is reported, protect-first applies and the latch stays set; with breach action WIND_DOWN or FLATTEN the cancel is also part of EXECUTION EX-71. Expected: (a) c = 1 and the caps unchanged; a supplied cap below 1 scales as RK-40 says. (b) One order, one reservation, no second intent while it works; the working order is canceled when the latch begins, a fill that came first is protected first and never clears the latch; a test that expects the working order to stay under BLOCK_ONLY fails by design |

## Spec coverage

| M§ | A§ | Where addressed |
|---|---|---|
| 10 (and the M§38 note) | 19 | 1, RK-21..RK-30, RK-17, 11 |
| 25 | 20 | 2, 3 (RK-S0a..RK-S10, RK-S4a, RK-S4b), 4, 5, 6 (RK-51) |
| 26 | | 6 (RK-53..RK-56), RK-28, RK-29, RK-30, RK-72 |
| 27, 46, 83 | | 9 (RK-75..RK-79), 1.1 |
| 43 | 38, 40 | 7, RK-S4a, RK-S4b |
| 44 | | RK-50, RK-52, RK-56, RK-28, RK-29, RK-30 |
| 45 | | 5, 8 |
| 54 (uses) | | 11 (RK-90..RK-93), RK-17 |
| 55, 58 (uses) | 41 | 10, RK-11, RK-14, RK-S0a, RK-S0b, RK-17, RK-81, RK-92 |
| 20, 21, 65, 66 (uses) | 14 | RK-S0a (duplicate and stale intent, exchange-read position), RK-S4a, RK-12, RK-13, RK-93 |
| 28, 37, 52, 53 (uses) | 39 | RK-40, RK-52, RK-64 |
| 22, 24 (uses) | | RK-11, RK-S1 (reduce-only validity), RK-17 (INV-04 for `Guard` and `Recon`), RK-92 |

## Assumptions and REQUIRES_VERIFICATION

| ID | Item | Closes by |
|---|---|---|
| RK-AS1 | Liquidation formula and `cum` semantics (RK-44 is an own derivation) | BX-PROBE-20 |
| RK-AS2 | Funding sign convention | read-only `income` history against `premiumIndex` rates |
| RK-AS3 | Isolated-margin loss confinement; whether `isAutoAddMargin` can be set off | new probe, proposed addition to the BX list |
| RK-AS4 | `underlyingSubType` values usable as sector labels | read-only `exchangeInfo` call |
| RK-AS5 | All proposed defaults (cost multipliers, windows, ladder, thresholds, the warn fraction of RK-90 and the stall minimum of RK-30) are uncalibrated; no evidence exists yet | PAPER and SHADOW measurements |
| RK-AS6 | Semantics of `promo.alloc.*.cap_fraction` (E_base = c x E_acct raises absolute risk per trade, and RK-53 compares fractions of E_base only): LEARNING_RESEARCH.md states them in LR-45 (equity share) and holds a larger c inside a loss event in LR-47 (class C `inv.promo.loss_event_hold`). Still read from there, not re-verified here: the `promo` gate rows read by the ladder, and that `Promo` reads the loss-event flags of RK-28 including the warn zone (d) and not a shorter list | LEARNING_RESEARCH.md (LR-45, LR-47 in place; LR-47 wording to include the warn zone). **USER DEPARTURE 2026-10-09 (RD-Q-29 clarification):** with no staged allocation c = 1 for the first real money (RK-40), so the allocation half of this item matters only for a cap the policy still supplies; whether any remains is UNDECIDED-FIRST-LIVE (RD-Q-49) |
| RK-AS7 | `estimate_execution` covers stop-size orders; Binance facts read through a summarising tool are re-read before Phase 4 (BX A-01) | EXECUTION.md, MARKET_INTELLIGENCE.md |
| RK-AS8 | Design: a risk-reducing intent acts on the trade's own book even when `live_authorized` is false (restart, STOP LIVE), so a real position can always be reduced. Now stated by GL INV-19 (b), BK-03, EX-03 and TOOLS 2.4 (rows for `live_authorized` false, stage and symbol states); RK-S0a and RK-S1 are the engine side | none; re-check if GL 2.4 or TOOLS 2.4 changes |
| RK-AS9 | Closed-set names. Now in the glossary and in TOOLS: code `RISK.POSITION_CONFLICT` (GL 2.12, AI-facing wording in TOOLS 3.4), events `LIMIT_BREACHED`, `LIMIT_BREACH_CLEARED`, `LIMIT_LOCK_RELEASED` (GL 2.10). Still proposed, not made here: the change flags of RK-25 (`LOOSENED_IN_LOSS_STATE`, `LOOSENED_WHILE_BREACHED`, `LOOSENED_IN_WARN_ZONE`, `EFFECT_DEFERRED`), the release-condition payload of `LIMIT_LOCK_RELEASED` (GL 2.10 describes the event without it), and the class C key `risk.inv.lock.stall_min_s` under `risk.inv.*` (GL 2.14 covers it by namespace) | lead, GLOSSARY.md |
| RK-AS10 | Mirrors in other documents (reported, not edited here). Read and found in place: TOOLS TL-V1 and 2.4 (reductions independent of symbol, stage and gate), TL-25 (authored value, effective value and release condition per held key), TL-30 (DRAWDOWN gate, RK-29), TL-C12 (`RISK.POSITION_CONFLICT`, RK-S4a), LR-45 and LR-47 (allocation), EX-14 and EX-71 (system intents without `evaluate`; effective action and grace), GL 2.10 and 2.12. Still to mirror: TL-25 `release_condition` gains WARN_CLEARED and STALL_WEEK next to LATCH_BOUNDARY, BREACH_END and LOSS_STATE_CLEARED (RK-28 (d), RK-30); LR-47's list of loss events gains the warn zone (RK-AS6); the GL `set_risk_limits` row ("effective from the next Risk evaluation") and SC-D04 residual-risk wording should read "current at acceptance (TIGHTEN) or activation (LOOSEN), effective per RK-28" (SC-R07 already limits RK-22's immediate effect to TIGHTEN, NEUTRAL, BOOTSTRAP, which RK-22 now states); GL 1.5 item 5 may list the lock as a mitigation | lead, TOOLS.md, LEARNING_RESEARCH.md, SECURITY.md, GLOSSARY.md |
| RK-AS11 | In one-way mode `positionRisk` carries one signed `positionAmt` per symbol (VERIFIED, BX-ACC-06, BX-ACC-01). That a larger opposite-direction order nets through zero and flips the position is the usual one-way behaviour and was not separately probed (REQUIRES_VERIFICATION); RK-S4a does not depend on it | BX-PROBE-20 covers the sign of `positionAmt` in one-way; netting through zero is a proposed addition to it |
| RK-AS12 | Reduce-only orders are exempt from the `-1008` throttle and from the minimum-notional check (VERIFIED, BX-RL-05, BX-ORD-07); this supports reductions staying possible in degraded exchange states but is not a guarantee of acceptance | none |
| RK-AS13 | The loss-side-of-mark check (INV-02) of a stop tightening is made at dispatch where the mark is read (EX-50, EX-51), not in `evaluate`; a mark too stale for it makes `ExecEngine` refuse the tightening, never the Risk Engine | EXECUTION.md |
| RK-AS14 | SC-D04 activation (`GOV_ACTIVATED`) is a Core action that swaps the current version in memory after its audit row (SC-D04 rule 3, SC-D09). RK-28 is evaluated inside that swap, so the pins exist before any later evaluation reads the new version, and the lock does not depend on the value of `sec.gov.loosen_effect_delay_s`. The class H delay and the pending state are owned by SECURITY and only read here | SECURITY.md confirms the swap hook |

## Open questions for the user

**Status 2026-10-09 (`spec/readme-answers.md`).** None of RQ-01 to RQ-08 was answered individually; the user accepted the recommended default of every README question not listed in the answers ("ALL OTHER RD-Q"): RQ-01 and RQ-07 are RD-Q-08, RQ-02 and RQ-08 are RD-Q-07, RQ-03 is RD-Q-09, RQ-04 is part of RD-Q-40 (no distance-to-target projection), RQ-06 is RD-Q-11. RQ-05 is affected by the RD-Q-29 clarification (no staged allocation) as the row says. RQ-06 now has two external families to choose between (Claude and ChatGPT, Gemini disabled in v1, RD-Q-24), plus the local model (status 2026-10-29: superseded, Gemini is a connected provider since the amendment of M§4 and M§80 of 2026-10-15 and the decision of 2026-10-23, `spec/gemini-priority-2026-10-23.md`, so the gemini family is a further choice).

| ID | Question | Recommended default |
|---|---|---|
| RQ-01 | Keep the evidence ladder (M§44 as code), so raising the ceiling L01 does not raise realized risk per trade until code-checked evidence allows? It narrows the practical effect of AI authority | Yes |
| RQ-02 | UD-17 already decides that the AI authors and may loosen its limits at any time, so that is not asked again and the AI keeps that authority. This asks only about effect time, which UD-17 does not fix and M§26 and M§44 (not departed from) bear on: when a loosening of an exposure, count, cluster, account-loss or breach-action key becomes current (after the SC-D04 delay) while a loss event is active (latch, breach, loss state or warn zone), it is versioned, flagged and notified as usual but takes effect when the event ends (RK-28), or earlier only by the flat-book release (RK-30). Keep that binding? Alternatives: bind only while a latch or breach is active, not in loss state or the warn zone (less strict); or none (effect when current, which lets a loss trigger a cycle that lifts the loss limits and resumes trading, the path M§26 and M§44 forbid) | Keep, strict form (latch, breach, loss state or warn zone) |
| RQ-03 | May the AI choose FLATTEN as `account_breach_action`, executed by `Guard`? It is chosen in advance and cannot be loosened once a breach has begun (RK-91) | Yes |
| RQ-04 | Show required growth or time to target? | No |
| RQ-05 | Is the allocation cap an equity share, `E_base = c x E_acct` (RK-40)? | Yes; LEARNING_RESEARCH.md confirms it in LR-45, so this stays only as the record of the reading. **USER DEPARTURE 2026-10-09 (RD-Q-29 clarification): no staged allocation, so c = 1 on the LIVE book for the first real money; the reading stays for any cap the policy still supplies (UNDECIDED-FIRST-LIVE, RD-Q-49)** |
| RQ-06 | Run RISK_GOVERNOR on a different provider family than FINAL_DECISION when two are READY? | Yes (routing in AI_PROVIDERS.md) |
| RQ-07 | Extend the loss-event lock to the notional, leverage and liquidation-buffer keys (L03, L04, L09, L10)? They do not raise planned loss per trade (RK-52, RK-53) but can raise tail exposure. Promotion allocation caps (c) are outside the lock and the RK-53 check, but `Promo` takes no allocation increase inside a loss event (LR-47), which settles that half | No for L03, L04, L09, L10, revisit with PAPER and SHADOW evidence; for allocation caps, as LR-47 (no increase inside a loss event) |
| RQ-08 | Release of the lock on a flat book (RK-30). Without it a drawdown breach (level-based L13) on a flat book, or a protected key tightened to a blocking value, is a permanent halt: loss state clears only on a new high, and entries are what is blocked, so neither the AI nor GO LIVE or STOP LIVE would resume entries. RK-30 releases the pins at the first ISO-week boundary at least `risk.inv.lock.stall_min_s` after the stall began, flat book only, so a loosening still cannot take effect the same day and cannot take effect with exposure open. Alternatives: never release (permanent halt until a new high that cannot come); or release at once on a flat book (weaker, allows same-day resumption) | Week-boundary release, flat book only, 86400 s minimum (proposed default - to be calibrated by evidence) |

## Amendments 2026-10-09

Source: `spec/readme-answers.md` (the user's answers of 2026-10-09). This is alignment, not redesign: each changed passage carries the label USER DEPARTURE 2026-10-09 and the answer id; nothing the user did not change was loosened.

| Answer id | Section changed | Change |
|---|---|---|
| RD-Q-29 clarification (real money from the first run, no staged allocation, no demo) | 1.1 (RK-04 residual cell, new RK-X01), RK-40, 12 (new RK-T13 (a)), Assumptions (RK-AS6), Open questions (RQ-05 row) | c = 1 on the LIVE book; the first real exposure is no longer braked by an allocation tier; the new residual RK-X01 states that the first real fills are also the first contact of the cost model, the liquidation estimate and the slippage inputs with reality, sized from an AI-authored L02. The engine mechanism `LIMIT_STAGE_ALLOCATION` is unchanged |
| RD-Q-33 | 1.1 (new RK-X02), 12 (new RK-T13 (b)) | Resting entries are allowed (EXECUTION EX-34). New residual RK-X02 (reworded by review finding DA-02: a BLOCK_ONLY latch, an NTC and the other closed entry gates now cancel a working entry, GL BK-07): a working order can still fill after a limit change, or while the Linux product runtime is down |
| RD-Q-17/18/19 resolution | 1.1 (new RK-X05) | GO LIVE at L1, no second factor: the Risk Engine binds this software only; orders placed with the key outside `ExecEngine` meet none of these rules |
| Review DA-01 (2026-10-09; no user answer) | RK-40, RK-AS6, RQ-05, open item 2 | UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): RK-40 no longer says that a cap below 1 is "not part of the design the user chose"; whether the policy may set one is left to the user's answer. c = 1 for the first real money stays |
| Review DA-02 (2026-10-09; RD-Q-13 and RD-Q-42 unchanged by the user) | RK-X02, RK-T13 (b), open item 1 | A BLOCK_ONLY latch, an NTC and the other closed entry gates cancel a working entry (GL BK-07, EXECUTION EX-77); the residual is a fill after a limit change or while the Linux product runtime is down |
| RD-Q-37 | 1.1 (new RK-X03) | Universe widened to every eligible perpetual under the fixed class H gates; the residual of thinner symbols is stated |
| RD-Q-14 | RK-81 | Default adopted: no AI available with positions open gives NO_TRADE for entries and HOLD_PROTECTED for positions; FLATTEN_AFTER optional and a system intent |
| RD-Q-44 | 1.1 (new RK-X04) | Every notification is local to the PC |
| RD-Q-21 | 2 (after the fraction-and-R sentence) | Default adopted: fractions and R to the external providers; the local model may see absolute equity |
| RD-Q-06 and RD-Q-10 | 1 (new paragraph) | Confirmed, no change to the rules: procedural guardrails only, slew cap OFF, no numeric cap on the AI's authority |

Reviewed, no change needed: RD-Q-03 (the software live lock is not touched here), RD-Q-22 to RD-Q-25 (RK-02 and RQ-06 stand; with Gemini disabled the two external families are Claude and ChatGPT; status 2026-10-29: superseded, Gemini is connected since 2026-10-15 and 2026-10-23, `spec/gemini-priority-2026-10-23.md`), RD-Q-28, RD-Q-36, RD-Q-40 (RK-75 keeps the benchmarks in `dash` only, whichever UI shows them), RD-Q-42 (gate G05 already blocks real entries on battery: `NTC.POWER_ON_BATTERY` for LIVE). Kept as non-negotiables: the AI-authored limits with the loss-event lock (RK-28), the flat-book release (RK-30), the ladder (RK-52, RK-53), no martingale and no loss chasing (RK-54 to RK-56), the benchmark isolation (RK-75 to RK-79), the reduce-only path that no limit can block (RK-11, RK-92), the kill-switch layers (11), exchange-side protection and withdrawals disabled.

New residual risks stated by this amendment: RK-X01 (first real fills on unchecked estimates, full allocation), RK-X02 (resting entries fill after a limit change or, with the PC off, with no stop), RK-X03 (thin symbols in the universe), RK-X04 (no off-PC alert), RK-X05 (L1, no second factor).

Not decided by the answers (left open, not decided here):

1. CLOSED 2026-10-09 (review finding DA-02, fail closed): a loss latch of any breach action and a no-trade condition cancel a working entry by id (GL BK-07, EXECUTION EX-77, RK-T13 (b)). It was written here as an open item although RD-Q-13 and RD-Q-42, which the user did not change, already settle it.
2. UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): whether the AI-authored `PromotionPolicy` may still set an allocation cap below 1 (UD-17 item 6 gives the AI that authority; the user's choice is no staged allocation), and how the ladder predicate of RK-52 ("the strategy holds a live tier whose latest `Promo` live gate passed") reads when LEARNING_RESEARCH defines its tiers without CONTROLLED_LIVE. RK-52 is unchanged here.

## Amendments 2026-10-29 (phases 7 and 8: owner-document alignment)

Source: `spec/RULES-PRECEDENCE.md` (the amendment of M§4 and M§80 of 2026-10-15) and `spec/gemini-priority-2026-10-23.md`. Status notes only; the 2026-10-09 wording stays visible and no rule of this document changes.

| Passage | Change |
|---|---|
| Open questions (status of 2026-10-09, RQ-06), Amendments 2026-10-09 ("Reviewed, no change needed") | "Gemini disabled in v1" marked superseded: Gemini is a connected provider, so the gemini family is a further choice for RQ-06 |
