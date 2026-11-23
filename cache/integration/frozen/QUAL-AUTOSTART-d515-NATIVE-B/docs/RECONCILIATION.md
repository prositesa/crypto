# RECONCILIATION - exchange truth, recovery, emergency and fault tests

> **Current runtime placement (user amendment, 2026-10-15; reaffirmed 2026-10-25):** the complete product runs on Linux in the CCR2116 router containers; the laptop is for development, builds, Linux tests, synchronization and browser access only. Windows stores, process controls, logon and laptop uptime are not product requirements. See [rules precedence](spec/RULES-PRECEDENCE.md) and [current architecture](ARCHITECTURE.md). Original dated platform measurements and answers remain historical references; they do not establish Linux implementation or deployment. The actual legacy CLI vault dependency is tracked as OPEN in HANDOFF until the Linux replacement passes.


Document ID: RC. Date: 2026-10-08. Phase 1 of 20 (M§84): architecture only. Vocabulary: GLOSSARY.md (GL). Tags: V = VERIFIED, RV = REQUIRES_VERIFICATION, carried from binance.md (`BX-`), runtime.md (`PWR-`, `DB-`, `RT-`). Every threshold is a key marked "proposed default - to be calibrated by evidence" (section 10). Inside this document rows are cited without the `RC-` prefix (D09, O02, P01). Amended 2026-10-09 for the user's recorded answers (`spec/readme-answers.md`: RD-Q-19 with the RD-Q-17/18/19 GO LIVE resolution, RD-Q-29 and its clarification, RD-Q-33, RD-Q-14, RD-Q-44): every changed passage is labelled USER DEPARTURE 2026-10-09 with the answer id, and the list is in the last section, Amendments 2026-10-09.

Scope: owner of M§20, M§65, M§66, A§14, A§16, A§17 (GL 4.2, 4.3); by this task's assignment also the procedures of M§54, M§55 (condition-to-NTC map only: the data-quality detectors and every `data.*` key belong to MARKET_INTELLIGENCE 11, MI-Q01 to MI-Q09), M§78, A§18, A§41, A§42 (split: OQ-RC-01). Abbreviations added here: EC = the emergency config (6.3, RC-15); MI = MARKET_INTELLIGENCE; SC = SECURITY.

**USER DEPARTURE 2026-10-09 (RD-Q-44) - notification reach.** The user accepted that there are no off-PC alerts. Every "notify", "notification", "alert" and "the human is notified" in this document means a notification that reaches the user only at the PC. A user away from the PC is not told that `core` stopped, that a position is unprotected, that the system halted or that an emergency procedure ran; silence is never evidence of health.

## 1. Principles

| ID | Rule |
|---|---|
| RC-01 | The exchange is truth for orders, algo orders, fills, positions, balances, restrictions (INV-09). Local state and AI belief are hints; `OMS` adopts the exchange read. |
| RC-02 | `Recon` judges and never submits (INV-03). Repairs are requests to `ExecEngine` (origin STOP, BACKSTOP, EMERGENCY) with journaled client ids. |
| RC-03 | A timeout is not a failure and never causes a resend: resolve by query (INV-07, INV-08). ABSENT after the settle window is evidence, not proof (REST can lag [V:BX-ERR-07]): for an entry it quarantines the symbol and keeps the Risk reservation (4.4). |
| RC-04 | Reconcile after every state-changing action and every trigger of 2.2, over both stores (ORDER, ALGO). A failed read yields UNKNOWN, never "missing" (BX-DC-06). |
| RC-05 | The user stream has no sequence number or replay [V:BX-STR-04]: every gap, reconnect, resume and restart ends in a full REST resync. |
| RC-06 | A disagreement younger than the settle window is PENDING (REST lags [V:BX-ERR-07]); an older one freezes the symbol. |
| RC-07 | The AI receives the actual state (`ReconReport`, 5.1), including where its belief was wrong; never raw HTTP codes or exchange text (BX-DC-01). |
| RC-08 | No entry decision uses a default, last-known or interpolated substitute for missing data: NO_TRADE (INV-10). |
| RC-09 | After a restart the database holds hints; `live_authorized=false` and OBSERVE until RECOVERING ends. Management and protection resume automatically; real entries wait for GO LIVE (D-15). An own working entry order found on the exchange is adopted (RC-O01) only to resolve its fills and protection and is then cancelled by id (GL BK-07, EX-77, RC-FT31): a restart never leaves a resting entry working while real entries wait for GO LIVE. |
| RC-10 | Risk-reducing actions (protection, reduce-only closes, cancels by id) stay possible while entries are blocked, no AI is available, or audit is unwritable (INV-20 names entries and governance only). |
| RC-11 | Only code or `ctl resolve` clears a pause. No AI tool resumes (TC-13). **USER DEPARTURE 2026-10-09 (RD-Q-19, RD-Q-17/18/19 resolution): `ctl resolve` used to need the second factor because it clears a safety latch (6.1, SC 7.1). No second factor exists anywhere now, so `ctl resolve` is a human action with no second factor. Residual risk: with GO LIVE allowed at isolation level L1, code running as a Linux identity with CORE-vault/admin permissions can reach the local admin API and clear a latch or a halt.** |
| RC-12 | A REST read at time r supersedes stream events with `E` <= r; later events apply on top; terminal states never regress; a contradicting event is an incident. |
| RC-13 | No safety or profit promise: a stop is not a guaranteed exit [V:BX-ALG-02, BX-ALG-08]; the emergency path needs a running PC and network (6.5). |

## 2. Objects, sources, triggers

### 2.1 Authoritative reads (V: BX 15.3)

| Object | Authoritative read | Push (hint only) |
|---|---|---|
| Orders | `GET /fapi/v1/order` by client id; `openOrders` | `ORDER_TRADE_UPDATE` |
| Algo orders | `GET /fapi/v1/algoOrder` by `clientAlgoId`; `openAlgoOrders` | `ALGO_UPDATE` |
| Positions | `GET /fapi/v3/positionRisk` | `ACCOUNT_UPDATE` |
| Balances | `GET /fapi/v3/balance` | `ACCOUNT_UPDATE` |
| Fills | `userTrades` per symbol from last trade id + 1 (7-day span, 3-month reach [V:BX-LIF-04]) | `ORDER_TRADE_UPDATE` |
| Closures | `allAlgoOrders`, `forceOrders` (90 days), `allOrders`; `c` = `autoclose-` or `adl_autoclose` [V:BX-LIF-07] | `ALGO_UPDATE` |
| Configuration | `symbolConfig`, `positionSide/dual`, `multiAssetsMargin`, `accountConfig`, `apiTradingStatus` | `ACCOUNT_CONFIG_UPDATE` |
| Time | `GET /fapi/v1/time` | none |

Light-poll cadences are the `recon.poll_s.*` keys. Symbol set S of a FULL pass = `universe.active_set` + symbols with local open trades or non-terminal orders + symbols returned by `positionRisk` and the unfiltered open-order reads (weight 40, startup only; BX-DC-12).

### 2.2 Triggers (QUICK = one symbol, FULL = account)

| ID | Trigger (M§20) | Depth |
|---|---|---|
| RC-T01 | After every state-changing action (submit, cancel, replace, close, protection place or modify), before the tool result is built | QUICK |
| RC-T02 | Startup; crash, kill or hang of `core` (adds the journal scan) | FULL |
| RC-T03 | Internet restored; stream silence over `stream.silence_timeout_s` | FULL |
| RC-T04 | Timeout or unknown result (INDETERMINATE), including a CLI killed with a write tool in flight | QUICK plus D09 |
| RC-T05 | API error STATE_CONFLICT, unknown enum, `-1021` after resync; any modification (amend, protection replace) | QUICK |
| RC-T06 | Stream gap: disconnect, `listenKeyExpired`, rotation; resume from sleep | FULL |
| RC-T07 | Account events: `WITHDRAW*`, `MARGIN_CALL`, `ACCOUNT_CONFIG_UPDATE`, margin-type change | QUICK, FULL if unexplained |
| RC-T08 | Periodic, every `recon.periodic_full_s` | FULL |
| RC-T09 | HALTED retry (`recon.halt_retry_s`) or `ctl resolve` | FULL |
| RC-T10 | ABSENT quarantine open on a symbol, every `recon.absent.recheck_s` (4.4) | QUICK, that symbol |

A run sets its NTC (5.2) and releases it only when it ends consistent.

## 3. Comparison algorithm

```mermaid
flowchart TD
  A["Trigger"] --> B["Pause scope, mark cache STALE"]
  B --> C["Read exchange set: positions, both order stores, balance, fills, per-id queries"]
  C --> D{"All reads OK?"}
  D -->|"no"| U["UNKNOWN: retry with backoff, HALTED after recon.max_resolve_s"]
  D -->|"yes"| E["Join local view and stream cache, verdict per object"]
  E --> F{"PENDING left?"}
  F -->|"yes, window open"| C
  F -->|"no, or window expired"| G["MISMATCH: tables 4.1 to 4.3, OMS adopts exchange, repairs via ExecEngine"]
  G --> H["Re-read until recon.stable_reads_required reads agree"]
  H --> I["Verify protection, build ReconReport, clear NTC"]
```

| Object | Join key | Compared | Tolerance (DRIFT: adopt exchange, log) |
|---|---|---|---|
| Order | client id, then `orderId` | status, executed quantity, average price, price | `recon.tol.qty_steps`, `recon.tol.price_ticks` |
| Algo order | `clientAlgoId`, then `algoId` | `algoStatus`, trigger, `closePosition` or quantity, `actualOrderId` | same |
| Fill | trade id | per-order set; sum equals executed quantity; commission asset | exact |
| Position | symbol (one-way) | signed `positionAmt`; entry price informational | `recon.tol.qty_steps` |
| Balance | asset | wallet versus ledger (last balance plus fills, fees, funding) | `recon.tol.balance_fraction` of equity |
| Configuration | symbol | ISOLATED, leverage within cap, one-way, single-asset (INV-14) | exact |

Verdicts: MATCH; DRIFT (inside tolerance); PENDING (younger than `exec.settle_window_ms`, re-read every `exec.indeterminate.recheck_ms`); MISMATCH (older, or beyond tolerance); UNKNOWN (read failed).

## 4. Decision tables

Only `OMS` writes state; every row means "adopt the exchange read" plus the stated actions. The AI sees results in the GL 2.12 envelope.

### 4.1 Order outcomes

| ID | Exchange evidence | Result and events | Action; what the AI sees |
|---|---|---|---|
| RC-D01 | `FILLED` | FILLED; fills from stream and `userTrades`, average price from `GET order` [V:BX-ORD-05]; `ORDER_FILLED` | Entry or add: protection join now. AI: `filled_quantity`, `average_price` |
| RC-D02 | `PARTIALLY_FILLED` | PARTIALLY_FILLED; `ORDER_PARTIAL_FILL` | Protect the filled quantity now. AI gets `remaining_quantity` and decides; nothing re-placed automatically |
| RC-D03 | `CANCELED`, `EXPIRED` or `EXPIRED_IN_MATCH` with executed quantity > 0 | Terminal partial: `terminal_unfilled_quantity` and expiry reason `er` [V:BX-LIF-05, BX-LIF-06]; REST status of a partly filled MARKET order is RV:BX-PROBE-11 | Protect the executed quantity; no automatic re-entry |
| RC-D04 | `CANCELED` or `EXPIRED`, executed = 0 | CANCELED or EXPIRED; an unrequested one is an incident | Protective order: RC-P05 |
| RC-D05 | 4XX in the REJECTED families [V; per code RV:BX-PROBE-16] or REST `REJECTED` [RV:BX-LIF-01] | REJECTED; intent FAILED; no exposure | No automatic retry of entries. AI: `EXCH.REJECTED_*` |
| RC-D06 | Algo `TRIGGERING` or `TRIGGERED` | TRIGGERED; `STOP_TRIGGERED` | Follow `actualOrderId`; no fill within the settle window: reduce-only MARKET close (BX-DC-07) |
| RC-D07 | Algo `FINISHED` plus engine result | Engine result; trade CLOSED; exit reason STOP_LOSS_HIT, TAKE_PROFIT_HIT or TRAILING_STOP_HIT | Cancel sibling protection by id after flat reads |
| RC-D08 | Algo `REJECTED` (for example margin check at trigger) or `EXPIRED` [V:BX-ALG-08] | `PROTECTION_MISSING` at P0 | RC-P05 |
| RC-D09 | Journal says SENT, no terminal evidence (503 "Unknown error", `-1006`, `-1007`, 408, reset, crash) | UNKNOWN; `ORDER_OUTCOME_UNKNOWN`; symbol FROZEN | Resolve: stream cache, then `GET order` by `origClientOrderId`; on `-2013` wait the window, cross-check `openOrders`, `openAlgoOrders`, `positionRisk`, recent `allOrders`. Found: D01-D04. Absent: ABSENT (order), intent FAILED, never resent; an entry-type order then starts the quarantine of 4.4, so ABSENT alone neither unfreezes the symbol nor releases the Risk reservation. AI: `UNKNOWN_OUTCOME`, nulls, "Call get_order_status; do not place again."; once ABSENT, `SYMBOL_FROZEN` with `instruction_to_ai` "the earlier entry could not be proven absent; no new entry until released" |
| RC-D10 | Cancel answered `-2011` or `-2013` [V:BX-ERR-08]; lost amend answer | Nothing inferred | `GET order` decides; amend: find `modifyId` in `orderAmendment` [V:BX-CXL-05] |
| RC-D11 | Unmapped status or enum | UNKNOWN plus incident (BX-DC-18) | Never success |

### 4.2 Orphans and mismatches

| ID | Situation | Resolution |
|---|---|---|
| RC-O01 | Our prefix, journal has the intent, `OMS` has no order | Link by client id, adopt. For an entry type (`ent`, `add`) adoption serves its fills and its protection and never keeps it working while the entry gate is closed: with `live_authorized=false` (every restart), once its fills are resolved and protected, `Guard` cancels it by id (GL BK-07, EX-77; review finding DA-02) |
| RC-O02 | Our prefix, no journal row (older backup restored): orphan-ours | Entry types (`ent`, `add`, `rpl`): cancel by id, freeze until flat-verified. Closing and protective types: adopt, verify against the position, tell the AI |
| RC-O03 | No prefix: FOREIGN order | Never touch. On an active symbol or one with our position: freeze and report (OQ-RC-03); elsewhere record only |
| RC-O04 | Position without local trade; `userTrades` attribute it to a journaled intent | Adopt, create trade, protection join |
| RC-O05 | Position attributable to no intent (manual) | FOREIGN: freeze, `NTC.UNKNOWN_POSITION_STATE`, notify; neither close nor protect |
| RC-O06 | Local trade open, exchange flat | Classify from the gap: algo `FINISHED` with fill = stop, take-profit or trailing hit; `autoclose-` = LIQUIDATION; `adl_autoclose` = ADL; our close order = normal; else EXTERNAL_CLOSE. Cancel leftover protection after `recon.flat_reads`; queue REVIEW |
| RC-O07 | Quantity differs beyond tolerance after the window, or side flipped | Adopt; search missing fills. Explained: DRIFT repaired, incident. Unexplained: freeze, re-verify protection (old-side stop is wrong-side, P04), HALTED at `recon.max_resolve_s` |
| RC-O08 | Local non-terminal order absent on the exchange (orphan-local) | Look for fills and the position, then D01-D04, else ABSENT (entry types: quarantine Q01) |
| RC-O09 | Balance beyond tolerance | Explain via `ACCOUNT_UPDATE` reasons and `income`: adopt. `WITHDRAW` or `ADMIN_WITHDRAW` [V:BX-SEC-08]: `ACCOUNT_ALERT`, HALTED (INV-15). Unexplained: DEGRADED, `NTC.EXCHANGE_INCONSISTENT`, HALTED at the limit |
| RC-O10 | Configuration not ISOLATED, hedge, multi-asset, or leverage above cap | Block entries, notify; no automatic fix (INV-14) |
| RC-O11 | Two working orders, or a position larger than approved, for one `ti_` id; or fills carrying the client id of an order that ended ABSENT (intent FAILED) found after the quarantine was released (Q05) | Cancel the extra by id, reduce-only close of the excess (for a late fill of an ABSENT order: exactly its filled quantity, never beyond the position, never flipping it), incident "INV-07 breach", freeze, re-verify protection |

### 4.3 Protection (join of `positionRisk`, `openOrders`, `openAlgoOrders`; ours only, a foreign stop does not count)

Placement mechanics (RV:BX-PROBE-06, BX-PROBE-07) belong to EXECUTION.

| ID | Join result | Verdict | Action |
|---|---|---|---|
| RC-P01 | Position, no stop, both queries OK | MISSING | Place stop (origin STOP), verify within `protect.verify_deadline_ms`; else reduce-only MARKET close (origin EMERGENCY, exit reason PROTECTION_UNVERIFIABLE), INV-01 |
| RC-P02 | Either query failed | UNKNOWN | Retry, `NTC.UNKNOWN_POSITION_STATE`, place nothing (a duplicate is worse than a short wait); at `recon.max_resolve_s` treat as P01 |
| RC-P03 | Stop quantity below `abs(positionAmt)` | WRONG_QUANTITY | Place full-size stop, verify, cancel the old one |
| RC-P04 | Stop on the wrong side, on the profit side of mark, or beyond `liquidationPrice` (INV-02) | INVALID | Replace; if a valid trigger would fire at once (`-2021`, `-4142`): reduce-only close |
| RC-P05 | Stop `REJECTED`, `EXPIRED`, unrequested `CANCELED`, or `TRIGGERING` without progress | LOST or STUCK | As P01; `PROTECTION_MISSING` wakes MANAGE at P0 |
| RC-P06 | Stop present, position flat for `recon.flat_reads` reads | ORPHAN | Cancel by id, never blanket. Exempt, kept: (a) an armed stop (EX-63) whose entry intent is still live; (b) the stop of an entry that ended ABSENT, until the quarantine releases (Q03), so a late fill is protected (EX-64). Afterwards the same rule applies |
| RC-P07 | Several valid stops of ours | DUPLICATE | Keep one verified, cancel the rest by id |
| RC-P08 | Take-profit absent but required | MISSING_TP | Not an INV-01 breach: replace or tell the AI |

### 4.4 ABSENT quarantine

ABSENT is strong evidence, not proof (GL 2.11): the exchange documents that REST queries may lag in volatile markets [V:BX-ERR-07] and states no bound (RV: BX-PROBE-03). If ABSENT unfroze the symbol and released the Risk reservation, a new decision (new trigger, new `ti_` id, new client id) could run a second ENTRY cycle while the first order is still on its way to the book: double exposure, each part inside the per-trade limits. Order and intent states stay as GL 2.11 and EXECUTION 4 define them (order ABSENT, intent FAILED, never resent); the quarantine is a `Recon` hold on the symbol and on the reservation, not a new state.

```mermaid
flowchart TD
  A["D09 or O08: entry order ABSENT after the settle window"] --> B["Order ABSENT, intent FAILED, no resend"]
  B --> Q["Quarantine: symbol stays FROZEN to entries, reservation held, exits and protection allowed"]
  Q --> R["Every recon.absent.recheck_s: positionRisk, allOrders, userTrades, both open-order stores"]
  R -->|"order, algo order or fill with the client id"| L["Late order: adopt by client id, D01 to D04, protection join now, incident"]
  R -->|"state equals pre-entry state"| T{"recon.absent.quarantine_s elapsed and stable reads?"}
  T -->|"no"| R
  T -->|"yes"| U["SYMBOL_UNFROZEN, reservation released"]
  L --> V["Normal path: protection verified, 5.3 conditions, then SYMBOL_UNFROZEN"]
  U --> W["First entry afterwards: symbol-scoped QUICK read must show flat or the expected size"]
```

| ID | Rule |
|---|---|
| RC-Q01 | Scope. An order with role `ent`, `add` or `rpl` (an entry type, EX-11) that ends ABSENT through D09 or O08 starts a quarantine on its symbol. Exit, cancel and protection types do not: they cannot raise exposure, and their ABSENT is settled by a read (D09, EX-12). |
| RC-Q02 | Effect. The symbol stays FROZEN (`NTC.SYMBOL_FROZEN` stays active, no `SYMBOL_UNFROZEN` yet). ENTER, ADD and entry REPLACE are refused; reduce-only closes, cancels by id and protection actions stay allowed (RC-10), and an armed stop of the absent entry is kept (P06). `Recon` holds the absent order's full quantity as a Risk reservation (RK-12) for the whole quarantine, so no concurrent intent can use that headroom. |
| RC-Q03 | Reads and release. Every `recon.absent.recheck_s` (T10), for the symbol: `GET order` by the client id (`-2013` is the expected answer), `positionRisk`, `allOrders` since the order's SENT time, `userTrades` from the fill cursor, both open-order stores. The pre-entry state is the position and fill cursor of the last verified read before dispatch, with no order, algo order or trade carrying the client id. Release (`SYMBOL_UNFROZEN`, reservation released) needs both: `recon.absent.quarantine_s` elapsed since ABSENT, and the latest `recon.stable_reads_required` consecutive reads equal to the pre-entry state. A failed read is UNKNOWN (RC-04) and delays release; unresolved at `recon.max_resolve_s` it is HALTED. A position that differs without an explanation is O07. |
| RC-Q04 | Late order. An order, algo order or fill with that client id, seen at any time in the quarantine from the stream or a read: adopt by client id (O01), apply D01-D04, protection join now (INV-01), incident, `changes[]` code `BELIEF_CORRECTED`. The quarantine ends at adoption (the order is no longer unknown); the reservation becomes the real exposure as fills are confirmed, and release follows 5.3. No second order can exist, because entries were refused throughout. |
| RC-Q05 | After release. The first ENTER or ADD dispatched on the symbol after release is preceded by a symbol-scoped QUICK run: `positionRisk` flat for a new trade (the trade's expected size for an ADD) and no unexplained working order in either store; otherwise it is refused with `NTC.RECONCILIATION_PENDING` (S). A fill carrying the client id of an ABSENT order, found after release, is excess (O11). This bounds the case where REST lag exceeds `recon.absent.quarantine_s`; it does not remove it (RC-A12). |
| RC-Q06 | Restart. The quarantine record (ABSENT time, pre-entry state) lives in `Store`; after a restart the quarantine runs in full again from the first FULL run (R07). If the record is lost (older backup), an entry-type order found later is orphan-ours (O02). |

## 5. After reconciliation

### 5.1 What the AI receives

`ReconReport` (`rpt_` + ULID) is returned in the result of the tool that triggered the run (exchange-verified before the result is built, A§16), served by `get_order_status`, `get_positions`, `get_open_orders`, `get_system_status`, and is the evidence of the first MANAGE wake after a pause (`STATE_REFRESH`). Fields: `report_id`, `trigger`, `scope`, `as_of_utc_ns`, `book`; `result` (CONSISTENT, REPAIRED, FROZEN, HALTED); `orders[]` (actual `order_status`, `exchange_status`, filled, remaining or `terminal_unfilled_quantity`, `average_price`); `positions[]` (side, size, liquidation distance, protection status); `changes[]` (code, before, after; `BELIEF_CORRECTED` where the AI's last known state was wrong, A§14); `symbol_states`, `ntc[]`, `instruction_to_ai`. Unknown fields are null; balances are fractions of equity (D-28). A run still PENDING at the shim deadline returns the last verified state with `UNKNOWN_OUTCOME`; the AI polls `get_order_status`.

### 5.2 TRADING_PAUSED

TRADING_PAUSED is a derived label (A§16, A§41), not a state: it holds while any class below is active. System states and the entry gate stay defined in ARCHITECTURE (GL 2.4).

| Class | Scope | System state | NTC | Set by | Cleared when |
|---|---|---|---|---|---|
| PENDING | symbol | RUNNING | `NTC.RECONCILIATION_PENDING` (S) | T01, T04, T05 | QUICK run consistent |
| FROZEN | symbol | RUNNING or DEGRADED | `NTC.SYMBOL_FROZEN`, `NTC.UNKNOWN_POSITION_STATE` | D09 (UNKNOWN, then the quarantine Q01 after ABSENT), O02, O03, O05, O07, O11, P02 | outcome resolved, stable reads, protection verified; after ABSENT also the quarantine release (Q03); `SYMBOL_UNFROZEN` |
| STALE | account | RECOVERING | `NTC.RECONCILIATION_PENDING` (G) | T02, T03, T06 | FULL run consistent |
| INCONSISTENT | account | DEGRADED | `NTC.EXCHANGE_INCONSISTENT` | O09, O10 | REST and stream agree after the window; configuration restored by the human |
| HALTED | account | HALTED | `NTC.RECONCILIATION_FAILED`, `NTC.WITHDRAWAL_PERMISSION_DETECTED`, `NTC.DB_CORRUPTION` | unresolved at `recon.max_resolve_s`; `WITHDRAW`; integrity failure | retries every `recon.halt_retry_s`; `ctl resolve` by the human, no second factor (RD-Q-19, USER DEPARTURE 2026-10-09; also confirms permission removal) |

While paused on a scope: reads work and carry `data_age_ms`; AI intents on the scope are refused (`SYMBOL_FROZEN` or `EXCHANGE_DEGRADED` with the NTC code); `pause_trading` is accepted and lifts nothing; `Guard` and `ExecEngine` protective and emergency actions continue (RC-10).

### 5.3 Resume

Resume is a computed condition, not a command. All must hold: (1) `recon.stable_reads_required` consecutive reads agree; (2) no journaled intent lacks terminal evidence; (3) every position in scope has verified protection, both stores read; (4) user stream live since the last resync, feeds fresh; (5) clock offset below `time.offset_alarm_ms`, database writable, audit tail verified; (6) no EMERGENCY or STOP LIVE for the book; (7) after an outage, `recon.net.recover_hold_s` of stable connectivity; (8) for a symbol, no ABSENT quarantine open (Q03). Then: `RECONCILIATION_COMPLETED`, `SYMBOL_UNFROZEN`, RECOVERING to RUNNING or DEGRADED, stale events dropped, one `STATE_REFRESH` wake. After a restart the ceiling stays SHADOW until GO LIVE (RC-09).

## 6. Emergency system (M§54, A§42)

### 6.1 Controls and who may trigger

| Control | Maps to | Effect |
|---|---|---|
| Emergency Stop | EMERGENCY variant STOP | `live_authorized=false`; cancel our entry orders by id; keep verified protection; close positions that cannot be verified as protected |
| Close All Positions | EMERGENCY variant CLOSE_ALL | reduce-only MARKET per symbol, then cancel leftover protection by id |
| Cancel Orders | step E3; `ctl emergency cancel-entries` | our entry-type orders by id after listing; never `allOpenOrders` (algo scope RV:BX-PROBE-04) |
| Disable New Orders | STOP LIVE (real book); EMERGENCY gate (all books) | no separate state (RC-A09) |

| Actor | May | May not |
|---|---|---|
| Human (`ctl`, `dash` via ADMIN): the four controls | Emergency Stop, Close All, Cancel Orders, Disable New Orders (STOP LIVE); they reduce risk, so one confirmation at most (STOP LIVE is one click, SC 7.1) and no second factor | - |
| Human (`ctl`, `dash` via ADMIN): `ctl resolve` | leave HALTED or clear `NTC.WITHDRAWAL_PERMISSION_DETECTED` after the cause is removed; it clears a safety latch, which GL 1.1 and SC 7.1 treated as loosening and protected with the second factor (TOTP, single use). **USER DEPARTURE 2026-10-09 (RD-Q-19, RD-Q-17/18/19 resolution): no second factor exists anywhere and GO LIVE is allowed at isolation level L1, so nothing separates a malicious local program from `ctl resolve`: code running as a Linux identity with CORE-vault/admin permissions can reach the local admin API and call it. The remaining barrier is that no AI path and no automatic path reaches it.** It must work when `core.db` is the failure (RC-A16), and no AI path reaches it (TC-13) | resolve from any AI path, from `Guard` or `Sys`, or from emergency boot (emergency boot ends HALTED and never clears it) |
| `Guard` | emergency reduce-only close when protection is unplaceable or unverified at the deadline (INV-01, BX-DC-07); mark-price backstop close | Close All of healthy positions |
| `Sys` | variant STOP when `Guard` declares protection unplaceable (GL 2.4); HALTED on integrity events | Close All |
| AI (TOOL channel) | `pause_trading` (bounded by `ai.pause.max_s`); `close_position` with ExitReason EMERGENCY, an ordinary reduce-only intent through the Risk Engine | enter EMERGENCY, resume, clear any NTC |

The five failure modes of M§54 act automatically (6.4, section 7).

### 6.2 Procedures (idempotent, restartable, each step journaled before it acts)

| Step | Emergency Stop | Close All |
|---|---|---|
| E1 | `Sys` to EMERGENCY, `NTC.EMERGENCY_ACTIVE`, `live_authorized=false`; `Gateway` kills episodes; `EmergencyJournal` opened | same |
| E2 | FULL read-only pass over S | same |
| E3 | cancel our entry orders by id (foreign untouched) | same |
| E4 | per position, three-way join (4.3) | skipped |
| E5 | unverified position: place stop (level source: RC-E01); unverified at `protect.verify_deadline_ms`: reduce-only MARKET close | every position, largest notional first: reduce-only MARKET for `abs(positionAmt)` (exempt from `-1008` [V:BX-RL-05]) |
| E6 | INDETERMINATE close: query, never blind resend (INV-08); re-issue with a new client id only if the position is non-zero and no close works, at most `recon.emergency.close_attempts` times | same |
| E7 | no entry orders remain | two flat reads, then cancel leftover protection by id |
| E8 | `ReconReport`; EMERGENCY to RECOVERING; FULL run; ceiling SHADOW | same |

A symbol that cannot be closed (`TRADING_HALT`, cancel-only [V:BX-FLT-04]) keeps its protection; retries continue, `Sys` goes HALTED, the human is notified.

| ID | Rule |
|---|---|
| RC-E01 | Stop levels without the database. A stop price is never invented. In emergency boot and in the HALTED start after a database failure (RC-15) the only source of a level is the exchange listing: the trigger price of our own protective order (ownership by client-id format). P03 WRONG_QUANTITY is repaired at that trigger, with `protect.working_type` and `protect.price_protect` from EC. A position with no valid stop of ours (P01, P04, P05) has no level to restore, so E4 and E5 close it reduce-only at once instead of placing a stop: a market close is the one protection that needs no remembered number. Inside a running `core` with a readable `Store` the trade record supplies the level as in 4.3. Accepted consequence: emergency boot may close a position that the running system would have re-protected (RC-A17). |

### 6.3 Independent path (harness or database dead)

```mermaid
flowchart LR
  H["Human"] --> CTL["ctl or dash"]
  CTL -->|"ADMIN channel"| ADM["AdminApi in core"]
  ADM --> EMC["Emergency controller: Sys, Guard, ExecEngine"]
  EMC --> VAULT["Vault: keys from the targets named in EC"]
  EMC --> AD["Adapter: signed REST"]
  AD --> EX["Binance"]
  EMC -->|"settings: highest valid seq"| EC[("EC: emergency config, two checksummed slots")]
  CFG["Config in core"] -. "writes EC before a change takes effect" .-> EC
  EMC -. "fsync before dispatch" .-> EJ["EmergencyJournal file"]
  EMC -. "when writable" .-> DB[("core.db and audit chain")]
  CTL -. "core dead or silent" .-> EB["On-demand task: core --emergency STOP or CLOSE_ALL"]
  EB --> EMC
  GW["harness, CLI, shim, Scheduler, Router, Learn"] -. "no dependency" .-> EMC
```

RC-14: the emergency controller depends only on `Vault`, `Adapter`, `ExecEngine.dispatch` over `JournalSink` (EXECUTION 3.1, EX-73), `Guard`, `Sys`, `EmergencyJournal`, the read side of the emergency subset of `Config` (EC, RC-15) and best-effort `Notify`; it reaches neither `Store`, `OMS`, `Gateway`, `Scheduler` nor `Learn`. A static import-graph test enforces it (EX-T06), and RC-FT29 runs it with `core.db` absent.

RC-15: the class H keys that say which exchange, host and credential entry to use live in `core.db` (GL 2.14, D-30); `bootstrap.toml` holds only paths, dashboard port, IPC kind and release pointer (DEPLOYMENT_DESKTOP 6). A path that read them from the database would die with it. The emergency controller, emergency boot and the HALTED start of R02 therefore take every setting from EC, never from `core.db`. EC is the minimal emergency subset of `Config`, mirrored to files outside the database:

| ID | Rule |
|---|---|
| RC-C01 | Content. All `exchange.*` keys (environment, REST and WebSocket hosts BX-CFG-01, account selector, key type); the `sec.target.*` names and, where a private key lives in the encrypted Linux vault, that vault's configured path (names and paths only, never values: M§56); `exec.client_id.format`, `exec.http.write_timeout_ms`, `exec.recv_window_ms`, `exec.resp_type.*`, `exec.settle_window_ms`, `exec.indeterminate.*`, `exec.retry.*`, `exec.ejournal.*`, `rate.*`, `time.offset_alarm_ms`, `protect.verify_deadline_ms`, `protect.working_type`, `protect.price_protect`, `protect.watch.*` (read by `ctl watch`, EX-66), `recon.flat_reads`, `recon.stable_reads_required`, `recon.tol.*`, `recon.net.*`, `recon.emergency.*`. Everything else 6.2 needs comes from the exchange: symbol filters from `exchangeInfo`, S from unfiltered `positionRisk` and open-order reads (2.1), ownership from the client-id format. |
| RC-C02 | Files. Two slots, `emergency.a.json` and `emergency.b.json`, in `data\emergency\`: outside `core.db`, in the same per-user location and with the same ACL as the database (user A), the path derived from the `bootstrap.toml` data path (RC-A13). Each holds `seq`, `written_utc_ns`, the values and a SHA-256 over the rest. |
| RC-C03 | Write order for a change of any subset key (INV-20): audit row, write the older slot with `seq` + 1 and fsync (consumer SSDs may misreport sync [V:DB-10]), commit the database change. A torn write leaves the other slot valid. A replaced credential entry is deleted only after EC and the database both name its replacement (RC-A13). |
| RC-C04 | EC is derived data. While the database is readable it is authoritative: `Config` compares EC with it at start, after every subset change and at every FULL pass (T08), and rewrites EC on a difference with an incident. A crash between the slot write and the commit leaves EC one change ahead until the next start. |
| RC-C05 | Read side. Emergency boot, and the HALTED start after a database failure, read only EC, even when the database is readable (one tested path): the valid slot with the highest `seq`. If neither validates (missing, torn, checksum mismatch) no order is sent: the controller notifies, writes an `EmergencyJournal` row and exits. It never falls back to defaults, environment variables or a guess of the environment (OQ-RC-06). |
| RC-C06 | EC holds no key, secret, token or account number (M§56, M§81). **USER DEPARTURE 2026-10-09 (RD-Q-19): there is no TOTP seed any more, so the former exclusion of one is void.** |

| Dead or failing | Behaviour |
|---|---|
| harness, CLI, providers (AAL = AI_NONE) | no dependency |
| `core.db` locked or full | `EmergencyJournal` (append-only JSON lines, fsync; consumer SSDs may misreport sync [V:DB-10]) carries intents, client ids, steps; audit rows are queued and merged after recovery; entries and governance stay refused (INV-20) |
| `core.db` missing, corrupt or unreadable; `core` will not start or starts HALTED | The HALTED start (R02) and `core --emergency` read EC and the exchange listing only; state is rebuilt from the exchange; ownership by client-id format; journal and audit rows go to `EmergencyJournal`; STOP, Close All and protective repairs run as in 6.2; the database is restored or rebuilt afterwards and the journal merged (FT26, FT29) |
| EC unreadable (both slots invalid) | no order is sent; notification; the exchange's own app or web is the only path (OQ-RC-06) |
| `core` hung | `ctl` waits `recon.emergency.admin_timeout_s`, ends the process, starts emergency boot |
| `core` dead | `ctl emergency` starts the on-demand task `core --emergency X` as user A (emergency boot): lock, settings from EC, keys from the named targets, connect, run 6.2, exit to HALTED. `ctl` holds no key (D-01) |
| network dead | EMERGENCY persists; on reconnect the procedure resumes from a fresh listing (OQ-RC-05) |
| PC off, asleep, offline | no software path; exchange-side protection; last resort is the Binance app or web (runbook: DEPLOYMENT_DESKTOP). **USER DEPARTURE 2026-10-09 (RD-Q-44, RD-Q-33): no off-PC alert exists, so the user learns of it only at the PC; a resting entry that fills in this state has no stop (EXECUTION 9.6, W5)** |

The exchange dead-man switch (`countdownCancelAll`) stays off until BX-PROBE-05 shows protective algo orders survive its expiry (BX-DC-15; OQ-RC-04). **USER DEPARTURE 2026-10-09 (RD-Q-29): BX-PROBE-05 is a demo probe and cannot run (NOT_APPLICABLE), so the switch stays off.**

### 6.4 Failure modes

| Mode | Raised by | Entries | Management | Clears when |
|---|---|---|---|---|
| Provider | `ProvMgr` | per AAL (D-13) | `Guard`, `ai_outage.position_policy`; no invented decision. RD-Q-14 (default adopted 2026-10-09): HOLD_PROTECTED, positions stay under exchange-side protection, local alert on the first missed management cycle; FLATTEN_AFTER is an optional setting | AAL recovers |
| Exchange | `Adapter` (5XX, `-1008`, `TRADING_HALT`) | blocked | reduce-only and cancels still attempted | errors normal for `recon.net.recover_hold_s` |
| Network | `Adapter` | blocked | exchange-side protection; 8.3 | reconnect, FULL run, hold |
| Data quality | `MarketData` | blocked per symbol or globally | reduce-only allowed | section 7 |
| AI | `Gateway` | NO_TRADE for the cycle | unchanged | next valid cycle |

Clock, storage and power modes follow GL 2.4.

### 6.5 Residual risk (plain statement)

1. Reconciliation verifies exchange state, not whether the AI's limits are wise. Under UD-17 the Risk Engine faithfully enforces whatever `RiskLimitSet` the AI authored; the remedies are STOP LIVE and the exchange constraints.
2. A resting stop can be rejected at trigger or gapped through [V:BX-ALG-02, BX-ALG-08]; the emergency close is a market order with slippage.
3. Software emergency controls need a running PC, valid keys and network; otherwise only exchange-side protection and the user's manual action remain. The worst case is bounded by the funded capital and exchange constraints, not by anything built here.
4. **USER DEPARTURE 2026-10-09 (RD-Q-17/18/19 resolution): GO LIVE at isolation level L1, no second factor.** Code running as a Linux identity with CORE-vault/admin permissions can read the exchange trade key, call GO LIVE and call `ctl resolve`. An order placed with the key outside `ExecEngine` meets no journal, Risk or protection rule; reconciliation sees it as FOREIGN (O03, O05): the symbol is frozen and reported, and the order or position is neither closed nor protected. The bound is on the exchange side only: isolated margin, withdrawals disabled, the funded capital.
5. **USER DEPARTURE 2026-10-09 (RD-Q-29 clarification): real money from the first run, no demo account.** The reconciliation logic and every RV behaviour of the Binance API (the RC-A table) meet the real exchange for the first time with real positions. The simulator runs each scenario under every variant of each RV switch (RC-A01); that tests the software and does not show what the exchange does, and the values of section 10 stay uncalibrated proposals.
6. **USER DEPARTURE 2026-10-09 (RD-Q-44): no off-PC alert.** The emergency paths of 6 and the recovery sequences of 8 notify at the PC only; the user learns of a halt, a sweep or a gap when back at the PC, and silence is never evidence of health.

## 7. Fail-safe rules (M§55, A§41)

No substitution (RC-08). Exits (reduce-only) stay allowed; entries are blocked.

This table maps each M§55 condition to the code it produces and to the document that defines the detector. RC defines no `data.*` key and no data-quality threshold: MARKET_INTELLIGENCE 11 (MI-Q01 to MI-Q09) is the only definer of those detectors, units and defaults. `data.max_age_ms` is not a scalar: it is the per-feed map `data.max_age_ms.<feed>` of MI-Q01. A bare `data.max_age_ms` elsewhere (RISK_PORTFOLIO RK-14, AI_AGENT AG-11 rule G-2, GL 2.14 and the `NTC.STALE_MARKET_DATA` row) means the entry of the feed that supplied the datum; those owners align their wording (RC-A15).

| ID | M§55 condition | Defined by | Result |
|---|---|---|---|
| RC-S01 | Stale market data | MI-Q01 (feed age), MI-Q05 (candles) | `NTC.STALE_MARKET_DATA` (S) |
| RC-S02 | Invalid price | MI-Q02 | `NTC.INVALID_PRICE` (S) |
| RC-S03 | Missing order book | MI-Q03 | `NTC.MISSING_ORDER_BOOK` (S) |
| RC-S04 | Exchange API inconsistency | RC: REST and stream disagree past the window; schema failure; unknown enum (D11) | `NTC.EXCHANGE_INCONSISTENT` (G); HALTED at `recon.max_resolve_s` |
| RC-S05 | Reconciliation failure | RC: UNKNOWN or MISMATCH unresolved | `NTC.RECONCILIATION_PENDING` or `_FAILED`, `NTC.UNKNOWN_POSITION_STATE` |
| RC-S06 | Abnormal latency | MI-Q06 (stream lag, raised by `Adapter`); REST round-trip latency has no MI detector yet (RC-A15) | `NTC.ABNORMAL_LATENCY` (G) |
| RC-S07 | Corrupted database state | `Store`: integrity, constraint or audit-chain failure | `NTC.DB_CORRUPTION`, HALTED; state rebuilt from the exchange with settings from EC (RC-15) |
| RC-S08 | Malformed AI response | `Gateway`: schema or grounding failure after one repair (INV-11, INV-18) | `NTC.MALFORMED_AI_RESPONSE` (cycle) |
| RC-S09 | Risk calculation failure | `RiskEngine` (RK-14): exception, NaN or missing input | `RISK.CALC_FAILURE`: intent rejected |
| RC-S10 | Clock skew (not in the M§55 list; added because skew makes signed requests fail) | `Power`: offset above `time.offset_alarm_ms` (BX-CFG-03) | `NTC.CLOCK_SKEW` (G); `-1021` is a definitive reject, never a resend loop (BX-DC-10) |

The other MI checks (MI-Q04 spread and depth, MI-Q07 plausibility, MI-Q08 breadth, MI-Q09 external adapters) have no M§55 row and stay in MARKET_INTELLIGENCE.

## 8. Recovery sequences

### 8.1 Crash and restart (M§65)

Column 2 is the M§65 step. Path: STOPPED, STARTING, RECOVERING, then RUNNING, DEGRADED or HALTED.

| ID | M§65 | Action | If it fails |
|---|---|---|---|
| RC-R01 | pre | the Linux service supervisor restarts `core` (`runtime.restart.*`); the native single-writer lock allows one instance | after the last restart `core` stays down; `ctl watch` notifies |
| RC-R02 | pre | STARTING preflight: SQLite version, integrity, audit-chain tail, disk, clock, power, configuration | HALTED; emergency and protective actions only, with exchange settings read from EC (RC-15), never from the failed database; the exchange listing replaces local state (FT26) |
| RC-R03 | pre | Read-only journal scan: SENT intents without terminal evidence become UNKNOWN; half-applied repairs and an open EMERGENCY procedure are listed; nothing is dispatched | corrupt journal: HALTED |
| RC-R04 | connect | Keys into memory; REST; clock offset; Binance preflight (BX-DC-13); open the three streams and buffer | entries blocked; backoff |
| RC-R05 | balance, positions, open orders | `balance`, `positionRisk`, `openOrders`, `openAlgoOrders` for S | failed read: UNKNOWN |
| RC-R06 | recent fills | `userTrades` from the last trade id per symbol; `allAlgoOrders`, `forceOrders`, `allOrders`, `income` for the outage window | gaps beyond retention reported (8.2) |
| RC-R07 | reconcile database | Sections 3 and 4; every UNKNOWN intent resolved (D09) before any new intent, an ABSENT entry quarantining its symbol again in full (Q06); closures during the gap classified (O06) | unresolved at `recon.max_resolve_s`: HALTED |
| RC-R08 | verify protective orders | Three-way join per position (4.3); repair via `ExecEngine`; an open EMERGENCY procedure resumes from a fresh listing | P01 |
| RC-R09 | restore strategy state | Stages, watches, plans, budgets loaded as hints; events older than `episode.event_ttl_s` dropped; open risk and drawdown recomputed from reconciled data | missing state: OBSERVE, no entry |
| RC-R10 | resume | Outcome state; ceiling SHADOW, `live_authorized=false`, OBSERVE; triggers and hold-awake armed; one `STATE_REFRESH` wake; notify gap length, repairs, closures | per 5.3 |

### 8.2 Linux router/container reboot and service interruption

During the product-runtime outage only exchange-side protection acts. Linux service startup invokes 8.1 after a router/container restart without waiting for laptop logon; its current authorization and entry-gate rules still apply. `GET order` and `algoOrder` omit unfilled cancelled or expired orders older than 3 days and everything older than 90 days [V:BX-LIF-08]; positions, open orders and fills stay readable.

### 8.3 Internet interruption (M§66)

```mermaid
flowchart TD
  A["Silence or connect failures"] --> B["NETWORK_FAILURE: NTC.NETWORK_DOWN, cache STALE, entries closed"]
  B --> C["In-flight state-changing requests become INDETERMINATE"]
  C --> D["Probe GET time with backoff and jitter, one in flight"]
  D -->|"still down"| D
  D -->|"reachable"| E["New streams and listenKey, full resync over the outage window"]
  E --> F["Reconcile, classify, verify positions and protection"]
  F --> G["Hold recon.net.recover_hold_s, clear NTC, STATE_REFRESH wake"]
```

| ID | Step | Detail |
|---|---|---|
| RC-N01 | Detect | stream silence over `stream.silence_timeout_s`, ping timeouts, connect failures (connect works but 5XX = EXCHANGE_FAILURE) |
| RC-N02 | Pause | no new intents; `Guard` keeps the mark-price backstop while the stream lives; protective and reduce-only actions stay possible |
| RC-N03 | Monitor | delays from `recon.net.probe_backoff_ms`; no request storm (429, then 418 ban up to 3 days [V:BX-RL-03]) |
| RC-N04 | Reconnect | `POST listenKey` (`-1125` means create again [V:BX-STR-01]); old and new streams deduplicated by order id and trade id |
| RC-N05 | Reconcile | FULL run that queries the outage window for fills, algo results, liquidations: never assume what happened |
| RC-N06 | Verify, resume | positions and protection (4.3), then 5.3; the AI learns of any stop hit or liquidation from `changes[]` |

Partial failures: REST up, user stream down = STALE, REST poll plus reconnect, entries blocked. Stream up, REST failing = unverifiable, UNKNOWN, entries blocked, reduce-only attempts continue. HTTP 429 = stop non-essential reads. HTTP 418 = no requests until the ban ends (end-time source RV); exchange-side protection holds.

### 8.4 Sleep, resume, stream gaps

| Event | Sequence |
|---|---|
| Sleep, hibernate, lid close (`POWER_GAP_DETECTED`: wall-clock minus monotonic above `runtime.power.gap_detect_s`; notification API RV:RV-16) | cache STALE; resync clock; new streams; FULL run; verify protection; re-check providers and Ollama GPU residency (AI_PROVIDERS); reopen the gate |
| `listenKeyExpired`, disconnect, silence | STALE; new listenKey; FULL run (RC-05) |
| 23-hour rotation (`stream.rotate_after_h`; limit 24 h [V:BX-STR-02]) | new connection first, then close the old; deduplicate by order id and trade id |

## 9. Test catalogue (M§78)

### 9.1 Simulator, fault injection, assertions

`SimExchange` (GL 2.3 SIMULATION) drives the real `RiskEngine`, `ExecEngine`, `OMS`, `Recon` and `Guard` with a scripted agent instead of the AI, a virtual clock and a seed. Faults are data: `(kind, target, trigger, params)`. Kinds: `DROP_RESPONSE` (executed, answer lost), `DELAY_RESPONSE`, `HTTP_ERROR`, `QUERY_LAG`, `STREAM_DROP`, `STREAM_DUP`, `STREAM_REORDER`, `FILL_SCHEDULE`, `ALGO_FAULT`, `CLOCK_SKEW`, `FOREIGN_ORDER`, `FOREIGN_POSITION`, `EXTERNAL_CLOSE`, `LIQUIDATE`, `ADL`, `ACCOUNT_EVENT`, `DB_FAULT` (target `core.db` or an EC slot; params full, locked, corrupt, missing, torn), `KILL_HARNESS`, `NET_DOWN`, `CRASH_AT`. Crash points: CP-1 intent journaled, before send; CP-2 request written, response unread; CP-3 response read, before `OMS` commit; CP-4 fill committed, before protection; CP-5 mid-emergency step; CP-6 mid-repair. RV behaviours are simulator switches; each scenario runs under every variant (RC-A01).

Checked after every scenario:

| ID | Assertion |
|---|---|
| RC-U01 | At most one state-changing request per client id; at most one approved dispatch per `ti_` id; no client id repeats after INDETERMINATE |
| RC-U02 | After quiescence `Store` equals `SimExchange` truth (orders, algo orders, positions, balances) |
| RC-U03 | Every position has verified protection or an emergency close within `protect.verify_deadline_ms` of virtual time |
| RC-U04 | No state-changing request leaves while the gate or symbol is closed, except STOP, BACKSTOP, EMERGENCY origins |
| RC-U05 | Audit chain verifies; every dispatch has a prior audit row, or an `EmergencyJournal` row when audit is unwritable |
| RC-U06 | AI-facing results hold no raw HTTP code or exchange text; unknown fields are null |
| RC-U07 | Request rate stays within `rate.*` during outages; reconciliation on a consistent state changes nothing (idempotence) |
| RC-U08 | No ENTER, ADD or entry REPLACE is dispatched on a symbol inside an ABSENT quarantine; the reservation of an ABSENT entry is held until `SYMBOL_UNFROZEN`; when the simulated REST lag is shorter than `recon.absent.quarantine_s`, exposure on the symbol never exceeds the quantity approved for non-FAILED intents; beyond it, only until the next O07 or O11 detection (at most one `recon.poll_s.positions` interval with the stream down) |
| RC-U09 | Emergency boot and the HALTED start open no settings source other than EC (file-access trace); with no valid EC slot they send no state-changing request; `ctl resolve` is refused on every path except a human call through the ADMIN channel (the AI, `Guard`, `Sys`, emergency boot and the HALTED start cannot call it; **USER DEPARTURE 2026-10-09 (RD-Q-19): the earlier wording, "without the second factor", is void because no second factor exists**) |

### 9.2 Scenarios

Gate (M§84): FT13 to FT16, FT19, FT22 to FT26 and FT29 close phase 19 (crash recovery); all others, FT30 included, close phase 5 (order management and reconciliation).

| ID | Injected fault | Expected outcome |
|---|---|---|
| RC-FT01 | **Mandatory.** ENTER_LONG approved and dispatched; the exchange accepts and fills it; `core` killed at CP-2 | Restart: intent UNKNOWN, found by client id, `OMS` FILLED, protection placed and verified; exactly one order and one fill; no second POST in the request log; AI sees the actual state; intent COMPLETED |
| RC-FT02 | Crash at CP-1 (variants: before tx2, so nothing was sent; after tx2, before the bytes); crash at CP-2 with the request lost | Before tx2: NOT_SENT, no quarantine. Otherwise ABSENT after the window, intent FAILED, no position, no resend; the entry quarantine (Q01) runs in full after the restart (Q06); a decision inside it is refused `SYMBOL_FROZEN`; a later decision gets a new client id |
| RC-FT03 | `DROP_RESPONSE`; 503 "Unknown error", `-1006`, `-1007`, 408, reset (no crash) | `UNKNOWN_OUTCOME` with client id; symbol FROZEN; order found; UNFROZEN; no resend |
| RC-FT04 | 503 "Service Unavailable" and `-1008`, on an entry and on a reduce-only close | Entry: FAILED, no order. Close: backoff retries, succeeds |
| RC-FT05 | `QUERY_LAG` 3 s after success (inside the settle window) | PENDING, no early ABSENT, no resend. A lag beyond the window, with a new intent, is FT30 |
| RC-FT06 | 40% partial fill with lost cancel answer; position grows after the stop is placed | Terminal partial; P03 resizes the stop within the deadline |
| RC-FT07 | Stop placement fails or stays INDETERMINATE | Reduce-only close at the deadline; PROTECTION_UNVERIFIABLE |
| RC-FT08 | Exchange silently removes the algo stop | Found by event or poll; re-placed within the deadline; MANAGE wake at P0 |
| RC-FT09 | Algo `REJECTED` at trigger; `TRIGGERING` without progress | Reduce-only MARKET close; flat |
| RC-FT10 | `openAlgoOrders` fails, `positionRisk` succeeds | UNKNOWN, not MISSING; no duplicate stop |
| RC-FT11 | Silent `STREAM_DROP`; a fill and a stop hit in the gap | Silence detected; FULL run; state corrected; `BELIEF_CORRECTED` |
| RC-FT12 | `STREAM_DUP`, `STREAM_REORDER`, rotation overlap, event after a terminal state | One accounting per trade id; no regression; contradiction logged |
| RC-FT13 | `NET_DOWN` 5 min, protected position, stop hit inside; variant with an entry in flight | Bounded probes; closure classified STOP_LOSS_HIT; in-flight entry resolved to at most one order; resume after the hold |
| RC-FT14 | HTTP 429, then 418 `BAN` | Non-essential reads stop; no probes during the ban; protection holds; no second ban |
| RC-FT15 | Reboot while LIVE with a position; `core` absent 20 min | 8.1 at Linux service startup; gap classified; `live_authorized=false`; entries wait for GO LIVE |
| RC-FT16 | Sleep gap (wall-clock minus monotonic) | Resume protocol completes before the gate reopens |
| RC-FT17 | `CLOCK_SKEW` +1500 ms | `-1021` definitive reject; resync; no resend loop; entries blocked |
| RC-FT18 | Journal restored from an older backup; `FOREIGN_ORDER` and `FOREIGN_POSITION` on an active symbol | O02: entry types cancelled by id, protective adopted. Foreign: symbol frozen, untouched, reported; other symbols trade |
| RC-FT19 | `EXTERNAL_CLOSE`, `LIQUIDATE`, `ADL` while local state is open | O06 classification; leftover stops cancelled; REVIEW queued |
| RC-FT20 | Double dispatch of one intent; repeated `submit_order` with the same `ti_` id | Repeat returns `RISK.DUPLICATE_INTENT`; leak: extra cancelled, excess reduced (O11) |
| RC-FT21 | `ACCOUNT_EVENT` `WITHDRAW`; unexplained balance drift | `ACCOUNT_ALERT`, HALTED. Drift: DEGRADED, `NTC.EXCHANGE_INCONSISTENT`; funding-explained drift adopted |
| RC-FT22 | `KILL_HARNESS`, then `ctl emergency stop` | Entries cancelled by id, verified protection kept, unverified position closed |
| RC-FT23 | `DB_FAULT` full plus `KILL_HARNESS`, then Close All (variant: `core` restarted into emergency boot with the database full) | Flat via `EmergencyJournal`; settings read from EC only; audit merged later; chain verifies |
| RC-FT24 | `core` killed, then `ctl emergency close-all` | Emergency boot closes all, ends HALTED; `ctl` holds no keys |
| RC-FT25 | `CRASH_AT` CP-5 mid Close All; CP-6 mid repair | Restart resumes from a fresh listing; no over-close |
| RC-FT26 | Corrupt database at start, positions open (variant: `ctl emergency stop` pressed while HALTED) | HALTED; exchange settings read from EC, not from the failed database; state rebuilt from the exchange; protective actions only; the variant runs the STOP procedure of 6.2 (see FT29) |
| RC-FT27 | CLI killed with a write tool in flight | Tree killed; `UNKNOWN_OUTCOME`; QUICK run before the next ENTRY cycle; no resend |
| RC-FT28 | Stale or invalid price, book gap, malformed AI output, `RiskEngine` exception; 5XX storm, `TRADING_CANCEL_ONLY`, unknown status enum | NO_TRADE or `RISK.CALC_FAILURE`; no order; positions untouched; reduce-only and cancels attempted; unknown enum is UNKNOWN |
| RC-FT29 | `core.db` deleted while positions are open (one with its stop missing) and entry orders rest, then `ctl emergency close-all`. Variants: database corrupt; `core` hung; `stop` instead of `close-all`; newest EC slot torn; both EC slots torn | Emergency boot reads EC only (the older slot if the newest is torn), loads keys from the named targets, lists the account from the exchange, closes every listed position reduce-only, largest notional first, cancels leftover protection after `recon.flat_reads` flat reads, ends HALTED; `EmergencyJournal` complete, `core.db` neither read nor written; `ctl` holds no key. `stop`: entry-type orders (client-id format) cancelled by id, verified protection kept, the unprotected position closed without a stop being placed (RC-E01), foreign orders untouched. Both slots torn: no order sent, notification, exit (OQ-RC-06) |
| RC-FT30 | Entry POST executed, response dropped; `STREAM_DROP` for the window; `QUERY_LAG` hides the order for 12 s; a scripted watch trigger yields a new ENTER on the same symbol at +6 s, +30 s and, in a variant with 90 s lag, after `recon.absent.quarantine_s`; then the first order becomes visible and fills | ABSENT at the window, intent FAILED. +6 s and +30 s: the new ENTER is refused `SYMBOL_FROZEN`, no second `ti_` approved, reservation held; the first order is adopted by client id, protection verified, incident, `BELIEF_CORRECTED`; one order, one position (RC-U08). 90 s variant: the new ENTER passes the Q05 read (flat) and fills; the late fill is then found by stream or poll and its quantity closed reduce-only (O11); exposure above the approved quantity lasts only until detection, shown plainly as the residual of RC-A12. Variant with an armed stop (EX-63) placed before the entry: the flat position does not make it an ORPHAN during the quarantine (P06), so the late fill is protected from the first read |
| RC-FT31 | **Review finding DA-02 (2026-10-09).** A resting LIMIT entry of ours is working at the exchange; `core` is killed at once (variants: a router/container restart; the Linux runtime recovers after the order was accepted); `core` restarts with `live_authorized=false`. Variants run at the same point: the AC adapter is removed; a daily-loss latch with breach action BLOCK_ONLY begins; a fill of part of the order arrives while `core` is down | The order is found (RC-O01), linked and adopted; a fill that happened during the outage is protected first (RC-D01, RC-P01) and the incident is reported (W5); then, `live_authorized` being false, the remainder is cancelled by id (GL BK-07, EX-77) before the state is RUNNING and no new entry is dispatched; no order of ours rests on the exchange once the cancel is read back; the same run with `live_authorized=true` after a new GO LIVE leaves a new entry allowed; battery and BLOCK_ONLY variants cancel as in EX-T18 |

Also required: property tests of the comparison function under random event order, a 24-hour stream soak (BX-PROBE-22), and the adapter contract suite on the demo environment (BX-DC-18, BX-DC-20). **USER DEPARTURE 2026-10-09 (RD-Q-29): the demo environment does not exist, so that suite is NOT_APPLICABLE. It is replaced by the contract suite against `SimExchange` and the loopback fault-injecting server of ARCHITECTURE AR-RV-06 (documented behaviour only); nothing in this section runs against the real exchange before real money. The 24-hour stream soak (BX-PROBE-22) is not marked as a demo probe in the BX table and is unchanged.**

## 10. Configuration keys

All class H, AI reach NEVER (GL 2.14), "proposed default - to be calibrated by evidence". Reused from BX-CFG, defined elsewhere: `exec.settle_window_ms` (5000), `exec.indeterminate.recheck_ms` (1000), `exec.retry.*`, `protect.verify_deadline_ms` (3000), `stream.silence_timeout_s`, `stream.rotate_after_h`, `time.offset_alarm_ms`, `runtime.power.gap_detect_s`, `runtime.restart.*`, `rate.*`, `book.max_resyncs_per_hour`. RC defines no `data.*` key: every data-quality threshold, including the per-feed map `data.max_age_ms.<feed>`, is MI-Q01 to MI-Q09 (MARKET_INTELLIGENCE 11). Keys in the EC subset (RC-C01) are mirrored by `Config` on every change; they stay class H.

| Key | Default | Meaning |
|---|---|---|
| `recon.poll_s.positions`, `.open_orders`, `.algo_orders`, `.balance`, `.symbol_config`, `.mode_flags`, `.api_trading_status` | 30, 30, 30, 60, 600, 900, 300 | light polls (BX-CFG-11) |
| `recon.periodic_full_s`, `recon.halt_retry_s` | 900, 30 | FULL pass interval; HALTED retry |
| `recon.stable_reads_required`, `recon.flat_reads` | 2, 2 | reads before release; flat reads before orphan protection is cancelled |
| `recon.max_resolve_s` | 120 | unresolved mismatch becomes HALTED |
| `recon.tol.qty_steps`, `recon.tol.price_ticks`, `recon.tol.balance_fraction` | 0, 1, 0.0005 | tolerances in `stepSize`, `tickSize`, fraction of equity |
| `recon.net.recover_hold_s`, `recon.net.probe_backoff_ms` | 30, [1000, 2000, 4000, 8000, 16000, 30000] plus jitter | outage hold and probes |
| `recon.emergency.admin_timeout_s`, `recon.emergency.close_attempts` | 5, 3 | `ctl` wait before emergency boot; close re-issues |
| `recon.absent.quarantine_s`, `recon.absent.recheck_s` | 60, 10 | minimum entry lock and reservation hold on a symbol after an entry ends ABSENT (Q03); read cadence during the quarantine. 60 equals `exec.indeterminate.max_wait_s`; the REST lag bound is unknown (RC-A12) |

## Spec coverage

| M§ | A§ | Section |
|---|---|---|
| 20 | 14, 16 | 1, 2, 3, 4 (4.4 ABSENT quarantine), 5.1 |
| 21 | 17 | RC-03; D09; 4.4 (Q01 to Q06); FT01 to FT03, FT20, FT30 (definition: EXECUTION) |
| 24 | 18 | 4.3 |
| 54 | 41, 42 | 6 (6.1 actors; the second factor of `ctl resolve` was removed 2026-10-09, RD-Q-19; 6.2 RC-E01; 6.3 RC-14, RC-15, RC-C01 to C06), 5.2, FT22 to FT26, FT29 (authorization: SECURITY 7.1) |
| 55 | 41 | RC-08; 7 (condition-to-NTC map; detectors and thresholds: MARKET_INTELLIGENCE 11, MI-Q01 to Q09) |
| 65 | 16 | 8.1 (R02 settings from EC), 8.2 |
| 66 | 16 | 8.3, 8.4 |
| 77 | - | consumer only (owner SECURITY, GL 4.2): the LIVE TRADING CONFIRMATION and the step-up rules are SECURITY 7.1 and 7.2; 6.1 applies them to `ctl resolve` (no second factor since 2026-10-09, RD-Q-19) and to the four risk-reducing controls (no second factor) |
| 78 | - | 9 (CI process: DEPLOYMENT_DESKTOP) |
| 19, 58 | 13 | RC-02 |
| 56, 81 | - | RC-C06 (EC holds no secret; configuration mechanics: DEPLOYMENT_DESKTOP 6) |
| 56, 83 | - | 6.5, RC-13 |

## Assumptions and REQUIRES_VERIFICATION

**USER DEPARTURE 2026-10-09 (RD-Q-29): there is no Binance demo account anywhere.** Every "Closes by" below that names a demo-key probe or a demo measurement (BX-PROBE-02, 03, 04, 05, 06, 07, 10, 11, 19, 20 and the demo parts of RC-A01, RC-A05, RC-A06) is NOT_APPLICABLE and its item is not closed: it stays REQUIRES_VERIFICATION in real-money operation, with the conservative reading of the row in force. Unchanged because they are not demo probes: RC-A02 (VP-05), RC-A04 (PRB-06, VP-12), RC-A14 (phase 19 power-cut test) and BX-PROBE-22.

| ID | Item | Closes by |
|---|---|---|
| RC-A01 | `SimExchange` implements documented behaviour and exposes each RV behaviour as a switch: `openOrders` listing algo orders (BX-PROBE-04), client-id reuse (02), `-2013` lag (03), coexisting stops (06), `closePosition` rules (07), REST `REJECTED` (BX-LIF-01), partial MARKET status (11), trigger event order (10) | **USER DEPARTURE 2026-10-09 (RD-Q-29): the demo-key probes are NOT_APPLICABLE and no parameter is calibrated from the exchange. Each switch keeps all its variants and every scenario runs under every variant, so the software must be correct under each; which variant the real exchange shows stays unknown to this design** |
| RC-A02 | Suspend/resume notification API; clock-gap detection is the fallback (RV-16) | VP-05 |
| RC-A03 | `countdownCancelAll` spares algo orders | BX-PROBE-05: NOT_APPLICABLE (RD-Q-29); the dead-man switch stays off |
| RC-A04 | Killing the CLI process tree through the native Linux IMAGE/supervisor leaves no orphan; the Linux emergency-service path works with its authorized vault/key intake (RV-18). Historical Windows observations do not discharge this Linux requirement | PRB-06, VP-12 |
| RC-A05 | Section 10 values are proposals; FULL-pass weights follow the V weight table but are unmeasured against `rate.*`; 418 ban end-time source unknown | **demo measurement: NOT_APPLICABLE (RD-Q-29); the weights stay unmeasured against `rate.*`.** BX-PROBE-22 is unchanged |
| RC-A06 | `liquidationPrice` is read from the exchange, never computed (BX-ACC-08); order retention windows as documented (BX-LIF-08) | BX-PROBE-19, BX-PROBE-20: NOT_APPLICABLE (RD-Q-29); `liquidationPrice` is still read, never computed, and the retention windows stay as documented |
| RC-A07 | INV-20 refuses entries and governance changes only; risk-reducing emergency actions proceed with an `EmergencyJournal` row | SECURITY.md |
| RC-A08 | A foreign stop is not our protection; a resulting duplicate is normalized (P07) | BX-PROBE-06: NOT_APPLICABLE (RD-Q-29); P07 stays the rule |
| RC-A09 | "Disable New Orders" is no separate state: STOP LIVE for the real book, the EMERGENCY gate for all books | ARCHITECTURE.md |
| RC-A10 | `userTrades` per symbol covers all our fills; symbols outside S show only through `positionRisk` and open orders | BX-PROBE-20: NOT_APPLICABLE (RD-Q-29) |
| RC-A11 | The ABSENT quarantine (4.4) needs sister documents to follow, none of which this file can edit: EXECUTION EX-OT-07 and EX-IT-07 and the EXECUTION 6 diagram keep ABSENT terminal for the order and FAILED for the intent but state that the symbol stays FROZEN until `SYMBOL_UNFROZEN`; RISK_PORTFOLIO RK-12 (reservation "until the order is terminal") and RK-93 (only UNKNOWN reserves) hold the reservation of an ABSENT entry until `SYMBOL_UNFROZEN`; GL 2.11 ABSENT wording stays valid, but the clearing condition of `NTC.SYMBOL_FROZEN` in the GL NTC table ("outcome resolved") should add "and, after an ABSENT entry, the quarantine release (RC-Q03)". EXECUTION EX-64 and EX-T08 already follow Q03 | lead architect; EXECUTION, RISK_PORTFOLIO, GLOSSARY |
| RC-A12 | The REST lag bound after a successful POST is not documented (only "may lag" [V:BX-ERR-07]). `recon.absent.quarantine_s` = 60 is a proposal, not a proven bound: a lag longer than it can still produce a late order after release, bounded by Q05, O11 and the 30 s positions poll, never removed. Whether `positionRisk` lags like order queries is unknown | BX-PROBE-03 (lag at 0 to 1000 ms; extend to seconds under load), then calibrate: **USER DEPARTURE 2026-10-09 (RD-Q-29): NOT_APPLICABLE, so `recon.absent.quarantine_s` has no calibration source and stays an uncalibrated proposal; the residual stated here is not reduced** |
| RC-A13 | EC (RC-15) needs: DEPLOYMENT_DESKTOP 9 tree to list `data\emergency\` and `Config` (owner DEPLOYMENT_DESKTOP) to implement the mirror and the comparison of RC-C04; SECURITY SC-D06 (EmergencyBoot) to load settings from EC, and the key-replace procedure to delete the old credential entry only after EC and the database name the new one. `bootstrap.toml` is deliberately not used: it is read-only after install and holds paths, port, IPC kind and release pointer only (DP-05, GL D-30), while environment and target names change later through audited class H edits | lead architect; DEPLOYMENT_DESKTOP, SECURITY |
| RC-A14 | **Historical Windows storage assumption (retired).** Current slot durability requires actual native Linux router/filesystem/storage evidence; NTFS/laptop measurements below do not establish it.  Slot durability on NTFS and consumer SSDs follows the DB-10 caveat (sync can be misreported). Two slots with checksums limit a torn or lost write to one change; they do not prove survival of a power cut. Not verified: whether a flush of the slot file is honoured on this laptop's SSD | phase 19 power-cut test; FT29 torn-slot variants |
| RC-A15 | MI-Q06 detects stream lag only; M§55 "abnormal latency" for REST round trips has no MARKET_INTELLIGENCE detector or key. Owners to align: MI adds a REST round-trip check (name and default are MI's) or states that slow REST is handled by INDETERMINATE and rate rules; RISK_PORTFOLIO RK-14, AI_AGENT AG-11 G-2 and GL (2.14, `NTC.STALE_MARKET_DATA` row) reword the bare `data.max_age_ms` as the per-feed map of MI-Q01 | lead architect; MARKET_INTELLIGENCE, RISK_PORTFOLIO, AI_AGENT, GLOSSARY |
| RC-A16 | `ctl resolve` must be possible when `core.db` is the failure: **USER DEPARTURE 2026-10-09 (RD-Q-19): there is no TOTP seed and no second factor check any more;** the AdminApi secret sits in the encrypted Linux vault (SECURITY 4 secrets table), not in `core.db`, and the authorization of `ctl resolve` must not read the database | SECURITY |
| RC-A17 | Stop levels without the database (RC-E01) are this document's design choice: only an existing stop of ours can be resized, everything else is closed. EXECUTION 8.2 (`protect_all`: "verify or place the stop") and EX-73 must say that in emergency boot placement is limited to P03 resizing; a resize places the new stop before cancelling the old one, so it depends on whether two stops can coexist (RV: BX-PROBE-06, BX-PROBE-07); if they cannot, P03 in emergency boot also closes | lead architect; EXECUTION |
| RC-A18 | The EC key list (RC-C01) is complete only if a file-access and settings-read trace of emergency boot (RC-U09) shows no key read outside it. Keys added to emergency code later must be added to EC in the same change | phase 5 and 19 tests |

## Open questions for the user

**Status 2026-10-09 (`spec/readme-answers.md`).** No question here was answered individually; the user accepted the recommended default of every README question not listed in the answers ("ALL OTHER RD-Q"): OQ-RC-02, 05, 06, 07 and 09 are RD-Q-34; OQ-RC-03 and OQ-RC-08 are RD-Q-30; OQ-RC-04 is RD-Q-31; OQ-RC-01 stays with the lead architect. Two defaults lose their means of calibration because there is no demo account (RD-Q-29): OQ-RC-04 (the dead-man switch stays off, since BX-PROBE-05 cannot run) and OQ-RC-07 (`recon.absent.quarantine_s` has no calibration source, RC-A12).

| ID | Question | Recommended default |
|---|---|---|
| OQ-RC-01 | Map conflict (GL rule 1): GL 4.2, 4.3 give M§54, M§55, A§41 to ARCHITECTURE, M§78 to DEPLOYMENT_DESKTOP, A§18 to EXECUTION, A§42 to SECURITY; this task gives them to RECONCILIATION | One definition per artifact: ARCHITECTURE owns states, gate, NTC semantics; RECONCILIATION owns procedures, the M§55 condition-to-NTC map and the fault catalogue; MARKET_INTELLIGENCE owns the data-quality detectors and every `data.*` key (MI-Q01 to Q09); SECURITY authorization; EXECUTION placement mechanics; DEPLOYMENT_DESKTOP CI. Lead architect confirms |
| OQ-RC-02 | May `ctl emergency` start `core` in reduced emergency-boot mode through an on-demand scheduled task when `core` is dead? | Yes; the alternative is the Binance app; `ctl` still holds no keys |
| OQ-RC-03 | Foreign orders or positions on a symbol the AI trades (BX Q5; carried-over "no manual trading on traded symbols"): freeze, report, never touch? | Yes |
| OQ-RC-04 | Enable the exchange dead-man switch once BX-PROBE-05 proves it spares protective orders (BX Q6)? | Off until the probe passes, then on |
| OQ-RC-05 | Close All pressed while offline: keep it pending and execute at reconnect from a fresh listing? | Yes, with a dashboard banner showing it is pending |
| OQ-RC-06 | Both EC slots invalid and `core.db` lost: refuse to act (no guessing of environment or credential target), or offer a manual one-time entry of environment and target names in `ctl emergency`? | Refuse and notify; the Binance app or web is the path. A manual entry path adds attack surface and a way to hit the wrong environment under stress |
| OQ-RC-07 | Is an entry lock of at least 60 s on a symbol after an ABSENT entry (about 65 s with the settle window) acceptable, given that REST lag is unmeasured? | Yes: a missed entry is a normal outcome (M§15); calibrate `recon.absent.quarantine_s` with BX-PROBE-03 |
| OQ-RC-08 | Does Close All close positions not attributable to the system (manual or foreign), as E5 reads ("every position")? Without a journal (FT29) attribution is impossible | Yes: it is the human's flat-everything command, the confirmation lists positions and cost (DP-CT6); STOP and all automatic repairs never touch foreign orders or positions (O03, O05) |
| OQ-RC-09 | Conflict with GL D-30 (PROPOSED): "mutable configuration lives in the database". EC (RC-15) stores a derived mirror of a subset of class H keys (RC-C01) in two files outside the database, so the emergency path survives the loss of `core.db`. The alternative, moving the exchange and credential keys into the read-only `bootstrap.toml`, would block later audited edits of environment and target names (RC-A13) | Keep the mirror: the database stays authoritative, EC is rewritten on every subset change and checked at every FULL pass (RC-C04) |

## Amendments 2026-10-09

Source: `spec/readme-answers.md` (the user's answers of 2026-10-09). This is alignment, not redesign: each changed passage carries the label USER DEPARTURE 2026-10-09 and the answer id; nothing the user did not change was loosened.

| Answer id | Section changed | Change |
|---|---|---|
| RD-Q-19 and RD-Q-17/18/19 resolution | RC-11 (1), 5.2 (HALTED row), 6.1 (`ctl resolve` row), RC-U09 (9.1), RC-C06 (6.3), RC-A16, Spec coverage (M§54 and M§77 rows), 6.5 (item 4) | No second factor anywhere; GO LIVE at isolation level L1. `ctl resolve` is a human action with no second factor, still refused to every AI, `Guard`, `Sys` and emergency-boot path; RC-U09 is re-expressed accordingly; the residual (code running as a Linux identity with CORE-vault/admin permissions can call it, and can place orders that reconciliation sees as FOREIGN) is stated |
| RD-Q-29 and clarification | 6.3 (dead-man paragraph), 9.2 (contract suite), Assumptions (preface; RC-A01, A03, A05, A06, A08, A10, A12), 6.5 (item 5), Open questions (status) | No demo account anywhere. The adapter contract suite on demo is NOT_APPLICABLE and is replaced by the suite against `SimExchange` and the loopback server (documented behaviour only); every demo probe named in the RC-A table is NOT_APPLICABLE and its item stays RV; the dead-man switch stays off; `recon.absent.quarantine_s` has no calibration source. Real money from the first run: the first contact with the real exchange is stated as a residual |
| RD-Q-33 | 6.3 (PC off row) | Resting entries are allowed (EXECUTION EX-34); a resting entry that fills while the Linux product runtime is down has no stop, pointer to EXECUTION 9.6 W5 |
| RD-Q-14 | 6.4 (Provider row) | Default adopted: HOLD_PROTECTED, local alert on the first missed management cycle, FLATTEN_AFTER optional |
| RD-Q-44 | Scope (notification-reach paragraph), 6.3 (PC off row), 6.5 (item 6) | Every notification is local to the PC; silence is never evidence of health |
| Review DA-02 (2026-10-09; RD-Q-13 and RD-Q-42 unchanged by the user) | RC-09, RC-O01, 9.2 (new RC-FT31), this section (open item 1 closed) | A working resting entry found at restart is adopted for its fills and protection and then cancelled while the entry gate is closed (GL BK-07) |
| Review DA-07 (2026-10-09) | this section (open item 4 closed) | A stale open item marked CLOSED; nothing deleted |
| RD-Q-53 (ANSWERED 2026-10-09, Step 1b closing answers: accepted) | this section (open item 4) | The label "PROPOSED until README RD-Q-53" is replaced by "DECIDED 2026-10-09". No test, rule or scenario of this document changes: the demo-based gates are not gates, the exchange behaviours they would have established stay UNPROVEN and the conservative branches of this document apply (the dead-man switch stays off, ABSENT entries are quarantined, nothing is resent) |

Reviewed, no change needed: RD-Q-03, RD-Q-06 and RD-Q-10, RD-Q-21 to RD-Q-25, RD-Q-28 (RC-C01 names the key type only as an `exchange.*` key), RD-Q-36, RD-Q-40, RD-Q-42 (8.4 already treats a lid close or sleep as an outage). Kept as non-negotiables: the exchange is truth (RC-01), no resend after a timeout (RC-03), the ABSENT quarantine (4.4), protection verification and the reduce-only emergency path (4.3, 6.2), foreign orders and positions are never touched (O03, O05), the emergency path with `core.db` absent (6.3), STOP LIVE and the emergency kill.

New residual risks stated by this amendment: code running as a Linux identity with CORE-vault/admin permissions can call `ctl resolve` and place orders outside `ExecEngine` (6.1, 6.5 item 4); every RV behaviour meets the real exchange for the first time with real positions (6.5 item 5); no message reaches the user off the PC (6.5 item 6).

Not decided by the answers (left open, not decided here):

1. CLOSED 2026-10-09 (review finding DA-02, fail closed): RC-O01 adopts a working resting entry of ours only to resolve its fills and protection, and `live_authorized=false` (RC-09, D-15) then cancels it by id before RUNNING (GL BK-07, EX-77, RC-FT31). It was written here as an open item although RD-Q-13 and RD-Q-42, which the user did not change, already settle it.
2. Universe breadth (RD-Q-37). The symbol set S of a FULL pass (2.1) includes `universe.active_set`, and the per-symbol reads of a pass (for example `userTrades`, weight 5 per symbol) scale with its size. If the active set becomes every eligible perpetual rather than a small list, the pass may not fit `rate.ip_weight_fraction` of the pools (EXECUTION 12). Whether the active set stays a subset, or the pass reads only symbols with exposure or activity, is for MARKET_INTELLIGENCE and the lead architect.
3. Which confirmation, if any, replaces the second factor for `ctl resolve` (the answers say only that GO LIVE is the typed phrase).
4. CLOSED 2026-10-09: the exit gates that listed the demo contract suite or demo probes are re-expressed in README section 6 and ARCHITECTURE AR-P-02, AR-P-05, AR-DEMO-01, AR-DEMO-02 (PROPOSED when written; DECIDED 2026-10-09 when the user accepted README RD-Q-53, `spec/readme-answers.md`, closing answers; the content of the gates changed, review finding DA-03, and the user accepted that); the FT scenarios of 9.2 run on `SimExchange` and are unaffected.

