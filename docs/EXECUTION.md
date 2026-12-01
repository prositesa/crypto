# EXECUTION - order pipeline, OMS, protection, adapters, simulated execution

> **Current runtime placement (user amendment, 2026-10-15; reaffirmed 2026-10-25):** the complete product runs on Linux in the CCR2116 router containers; the laptop is for development, builds, Linux tests, synchronization and browser access only. Windows stores, process controls, logon and laptop uptime are not product requirements. See [rules precedence](spec/RULES-PRECEDENCE.md) and [current architecture](ARCHITECTURE.md). Original dated platform measurements and answers remain historical references; they do not establish Linux implementation or deployment. The Linux CORE vault/CLI integration and retirement of the Windows runtime backend were accepted and merged in PR18 (adffa3d8); that legacy dependency is closed. This does not claim router deployment or completion of later runtime phases; current deployment and phase status remain in HANDOFF.


Document ID: EX. Date: 2026-10-08. Phase 1 of 20 (M§84): architecture only. `GLOSSARY.md` (GL) is binding; ids are `EX-nn`; `BX-` ids are from `research/binance.md`. Revised after review (findings F-06, F-13, F12): journal sinks and the database-free dispatch path (3.1), Guard jobs (8.1), emergency entry points (8.2), armed stop and exposure window (9.1, 9.2, 9.6, 9.7), permission watch (10.1), tests (14), requirements on other documents (15). Re-checked on 2026-10-09 against SECURITY 9.2 (`EmergencyJournal` row shape and replay), ARCHITECTURE AR-DB-01, RISK_PORTFOLIO RK-17 and RK-91, LEARNING_RESEARCH 8.5 and the glossary: row format and merge aligned with SC 9.2, the `safety_exit` flag (EX-16), purpose CANCEL_ENTRY (EX-13), crash point CP-J4, test EX-T16. Amended 2026-10-09 for the user's recorded answers (`spec/readme-answers.md`: RD-Q-33, RD-Q-29 and its clarification, RD-Q-19 with the RD-Q-17/18/19 GO LIVE resolution, RD-Q-14, RD-Q-44): every changed passage is labelled USER DEPARTURE 2026-10-09 with the answer id, and the list is in the last section, Amendments 2026-10-09.

Tags: **V** = VERIFIED in an official Binance source (BX id cited); **RV** = REQUIRES_VERIFICATION, closed by the named probe before money depends on it; rules without a BX id are design. Every number is a configuration key (section 13), "proposed default - to be calibrated by evidence". No performance figure appears (M§83).

Scope: M§18, M§19, M§21, M§24, M§26 (execution side), M§58, M§76; A§13, A§14, A§15 (data behind the result fields; schema in TOOLS.md), A§17, A§18, A§30; execution side of M§54, M§65 and M§66 (emergency entry points, protect-first, journal replay, outage windows) and of M§64 (the audit row of a safety exit), of M§56 (permission watch, INV-15) and of M§77 (protection-window line of the GO LIVE package). Reconciliation procedures are in RECONCILIATION.md (RC), risk checks and the breach latch in RISK_PORTFOLIO.md (RK), demotion rules in LEARNING_RESEARCH.md (LR), audit and kill-switch authority in SECURITY.md (SC).

**Current notification requirement (user amendment, 2026-10-21):** product alerts are governed by the mandatory e-mail requirement, superseding the former RD-Q-44 PC-only restriction. The existing Phase 17 FN12 / safe-box notification path remains OPEN; this document claims neither a working sender nor confirmed delivery. Queueing, provider acceptance and confirmed delivery are different states. A stopped or offline router cannot send its own notice; the independent external heartbeat/outage path still needs configuration and verification. See [the recorded e-mail decision](spec/readme-answers.md#2026-10-21--e-mail-alerts-are-mandatory).

> **Historical notification answer, superseded by the later e-mail amendment:**
> **USER DEPARTURE 2026-10-09 (RD-Q-44) - notification reach.** The user accepted that there are no off-PC alerts. Every "alert", "notify", `Notify`, "WARN notification" and "the user is alerted" in this document means a notification that reaches the user only at the PC. Nothing tells a user who is away from the PC that `core` stopped, that a protection gap exists, that the dead-core sweep ran or that the system halted; silence is never evidence of health. The GO LIVE package prints this line.

## 1. Authority and pipeline

| ID | Rule |
|---|---|
| EX-01 | Only `ExecEngine` submits orders. Every AI path ends at a Trade Intent; the AI never calls an exchange, mints ids or sees raw exchange errors (M§58, A§13, INV-03, INV-12, BX-DC-01). **USER DEPARTURE 2026-10-09 (RD-Q-17/18/19 resolution): GO LIVE is allowed at isolation level L1 with no second factor. EX-01 and INV-03 then bind this software and not the machine: code running as a Linux identity with CORE-vault/admin permissions can read the exchange trade key and place orders without `ExecEngine`; no journal key, Risk verdict or protection rule applies to such an order, and reconciliation sees it as foreign (RC-O03, RC-O05).** |
| EX-02 | Stages are fixed: `ToolGateway` intake, Risk Engine (current `RiskLimitSet`, version recorded), `ExecEngine` (which journals through a `JournalSink`, 3.1, and never calls `Store` directly), `Adapter`, exchange, verified state to the AI (INV-06). After each state change one authoritative read per object is compared with the stream-built view. The `ExecutionReport` returned to `ToolGateway` carries the GL:2.12 result fields (`exchange_order_id`, `client_order_id`, `filled_quantity`, `remaining_quantity`, `terminal_unfilled_quantity`, `average_price`, `order_status`, `exchange_status`) plus `protection_status` (A§13, A§14, A§15, BX-DC-05). |
| EX-03 | Approval is not dispatch. At dispatch `ExecEngine` re-evaluates the entry gate (GL:2.4) and the resting-entry rule (EX-34), and requests a fresh verdict (`RISK_CHECK_REQUESTED`) if the approval is older than `exec.risk.max_verdict_age_ms` or symbol state, book or limit-set version changed. Closes and reductions skip the entry gate, not the symbol and reduce-only checks (INV-19, M§55). |
| EX-04 | Books: OBSERVE records only, after a Risk dry run; PAPER uses `PaperBroker`; SHADOW uses `PaperBroker` plus real-adapter validation; LIVE uses `BinanceAdapter`. Code above `Adapter` is identical in every book (D-07, D-37). |
| EX-05 | Writes run as detached Core tasks. At the shim deadline the AI gets `UNKNOWN_OUTCOME` (`success=null`, `client_order_id`, instruction to call `get_order_status`); the work continues (TC-04, INV-08). |

```mermaid
sequenceDiagram
  participant AI as AI episode
  participant TG as ToolGateway
  participant RE as RiskEngine
  participant EE as ExecEngine
  participant JS as JournalSink
  participant OM as OMS and Store
  participant AD as Adapter
  participant XC as Exchange
  AI->>TG: submit_order, Trade Intent request
  TG->>RE: TRADE_INTENT_CREATED, ti id computed
  RE-->>TG: verdict with limit set version and clipped size
  alt rejected
    TG-->>AI: REJECTED_BY_RISK with reason codes
  else approved
    RE->>EE: TRADE_APPROVED
    EE->>EE: gate recheck, symbol lock, key set check, local validation
    EE->>JS: reserve, tx1 intent DISPATCHED, order CREATED, audit row
    opt armed stop proven, EX-63
      EE->>AD: closePosition stop first with its own reserve and mark_sent, verified by clientAlgoId before the entry
    end
    EE->>JS: mark_sent, tx2 order SENT
    EE->>AD: submit_venue_order
    AD->>XC: signed POST order
    XC-->>AD: ack, error or silence
    AD-->>EE: result with outcome_class
    XC-->>AD: user stream events
    AD-->>OM: normalized events
    EE->>AD: verification read, then stop at first fill unless armed, then join read
    EE-->>TG: ExecutionReport
    TG-->>AI: envelope with exchange verified state
  end
```

## 2. Components (M§19)

| Component | Responsibility |
|---|---|
| `OMS` OrderManager | Order records and state machine (4.2); evidence merge from REST, stream, reconciliation; fill ledger; pending operations. |
| `OMS` PositionManager | Net position; Trade lifecycle `trd_` (4.3); per-leg actual fills and stop in force (R inputs); exposure view for `Portfolio` (filled quantity actual, working-entry quantity potential); emits `POSITION_*`, `TRADE_COMPLETED`. |
| `ExecEngine` | Dispatch plans (5, 8); locks and write-ahead journal through a `JournalSink` (3, 3.1); adapter calls; protection (9); timeouts (6); emergency actions for `Guard` (8.2); `ExecutionReport`. No discretion over size, direction or limits. Its module `ExecEngine.dispatch` is the emergency-capable core: it depends only on `JournalSink`, `Adapter` (with `RateGovernor`), `Vault`, the read side of the emergency config EC (RC-15) and an in-memory result queue that `OMS` drains. It imports neither `Store` nor `OMS` (RC-14; import-graph test EX-T06). `DbJournal` is a `Store` adapter injected at construction, so the import rule holds. |
| `Guard` | Protection verification loop; mark-price backstop; `ai_outage.position_policy`; the account-breach and demotion-flatten jobs (8.1); requests emergency actions; also runs inside `core --emergency` (8.2). No AI. |
| `Adapter` | Venue translation, signing, `RateGovernor`, `outcome_class`, event normalization, the periodic `api_permissions` read (10, 10.1). No retries, no policy. |

Order record (M§19): internal, exchange (or algo) and client order ids, `symbol`, `side`, `type`, `quantity`, `price`, `state`, `strategy_version_id`, `decision_id`, UTC nanosecond timestamps, plus `intent_id`, `trade_id`, `limit_set_version`, `book`, `kind`, `origin` (GL:2.11, including BREACH and DEMOTION), `purpose`, `attempt_no`, `journal_source` (DB or EMERGENCY), `exchange_status`, `pending_op`, `cum_filled_qty`, `avg_price`, `terminal_unfilled_quantity`, `request_hash`.

## 3. Identifiers, idempotency and the journal (M§21)

| ID | Rule |
|---|---|
| EX-10 | `trade_intent_id` is deterministic (GL:2.13): the same decision gives the same `ti_` id, so a re-run, replayed event or Form A plus Form T double path cannot create a second intent. A different size is a revision (`exec.intent.max_revisions`). |
| EX-11 | `client_order_id` and `client_algo_id`: `<role3>-<ULID>`, 30 characters, regex `^[\.A-Z\:/a-z0-9_-]{1,36}$` (V BX-ORD-03); roles `ent add red cls stp tkp trl rpl emg bkp brc dmt` (`brc` account-breach close, `dmt` demotion close, 8.1); minted by Core, journaled first, never reused. Binance documents uniqueness only "among open orders" (V wording, RV scope, BX-PROBE-02), so the design never resends an id. LIMIT amendments send an integer `modifyId` from a persistent counter (V BX-CXL-05: echoed in the response, `orderAmendment` rows and stream key `M`). |
| EX-12 | A retry is a new attempt with a new id, allowed only when the previous attempt is terminal and verified absent by id. Its quantity is at most `approved - confirmed_filled` over all earlier attempts, read from the exchange, never the original quantity again. |
| EX-13 | Dispatch key `(intent_id, purpose, attempt_no)` is unique in the journal: by a UNIQUE constraint under `DbJournal` and by the in-memory key set (EX-17) under every sink. `purpose` is PRIMARY, PROTECT_STOP, PROTECT_TP, PROTECT_TRAIL, CLEANUP (cancel of leftover protection or of an armed stop), CANCEL_ENTRY (cancel by id of an entry order, keyed on that order's own intent, so STOP LIVE, WIND_DOWN, emergency E3 and the AI's `cancel_order` are journaled like any other call), EMERGENCY, OUTAGE_CLOSE, BREACH_CLOSE or DEMOTION_CLOSE. One in-flight attempt per intent and purpose. |
| EX-14 | System intents. A close that no AI decision causes (BACKSTOP, EMERGENCY, the outage flatten, BREACH_CLOSE, DEMOTION_CLOSE, the watch sweep, a stop re-placement or emergency close of an existing trade) hangs on a system intent: a deterministic `ti_` id (GL:2.13) with action CLOSE, the trade's `strategy_version_id`, `trade_ref`, `leg` fixed in the job row before the first dispatch, and `trigger_ref` = `<job kind>-<anchor event id>` taken from the durable outbox (or the emergency run id), never generated per run. A replayed event or a restarted job therefore maps to the same intent and the same dispatch keys. A system intent is reduce-only (INV-04), enters the intent machine at EX-IT-03 with an approval that code records without calling `evaluate` (RK-17; a reduction cannot be rejected, RK-92), skips the entry gate (EX-03) and uses the same journal, keys and reconciliation as any intent. The first stop placement after an entry fill, and the armed stop, are not system intents: they keep the ENTER intent id with purpose PROTECT_STOP. |

Write-ahead protocol for every state-changing call: orders, algo orders, cancels, amends (BX-DC-02, INV-07, INV-20), through a `JournalSink` (3.1):

1. `reserve` (tx1; under `DbJournal` `synchronous=FULL`, under `EmergencyJournal` one fsynced record): compare-and-set intent APPROVED to DISPATCHED (a race loser gets the existing state), insert the order CREATED with client id and `request_hash`, write the audit row (embedded in the record under `EmergencyJournal`). Durable on return.
2. `mark_sent` (tx2): set the order SENT, durable on return. Only then are request bytes written.

Layers against BUY, BUY, BUY: EX-10 and EX-13 keys, the in-memory key set (EX-17), tx1 compare-and-set, a per-symbol execution lock and a per-trade protection lock (order: symbol, then trade; each spans one adapter call, never a resolution wait), no id reuse or resend, reconciliation before dispatch after uncertainty, and `RISK.POSITION_CONFLICT` for an ENTER on a symbol with an open trade or working entry. Locks are memory only; after a crash correctness comes from the constraints, the journal files and the exchange read.

| Crash point | State on restart | Action |
|---|---|---|
| before `reserve`, or after `reserve` before `mark_sent`, in either sink (a torn journal record counts as not durable) | nothing sent (order CREATED at most) | close `NOT_SENT`; a new attempt follows EX-12 while the intent is valid |
| after `mark_sent`, before response | order SENT without terminal evidence | UNKNOWN, symbol FROZEN, resolve by query (6, RC) before any new intent on the symbol |
| entry filled, stop not placed or not verified | trade OPENING | protect first: join read, place or verify, before any other dispatch |
| armed stop accepted, entry not yet sent (CP-A1) | armed stop on a flat symbol | the entry intent is EXPIRED or FAILED: cancel the armed stop by id once flat is verified (EX-64) |
| entry sent or filled, process dies before the verification read (CP-A2) | position with the armed stop on the exchange | protect first: the join finds the armed stop VERIFIED; no placement; no interval without protection |
| `core.db` timeout, `EmergencyJournal` used, late database commit (CP-J1) | the key exists in both sinks | replay merges by key; one request only (EX-18) |
| tx1 committed in `core.db`, tx2 fails or times out (CP-J4) | order CREATED in the database, no request bytes sent | safety exit: the whole record (`reserve` and `mark_sent`) is written to `EmergencyJournal` and sent once; the CREATED row merges by key at replay. Any other origin: `NOT_SENT`, closed by the first row of this table |
| crash during replay (CP-J2) | replay checkpoint | replay resumes from the checkpoint; idempotent |
| torn tail record in `EmergencyJournal` (CP-J3) | last intact record gives the stage reached | drop the torn record; bytes never left past the last durable `mark_sent` |

### 3.1 Journal sinks: dispatch without the database (F-06; RC 6.3, RC-14; SC-D05)

Normal dispatch writes `core.db`. The kill path must not depend on it: a locked, full or corrupt database must not block a protective or emergency order (INV-01). The dependency is cut at one interface; `ExecEngine.dispatch` knows `JournalSink` and nothing else about storage. The `EmergencyJournal` file format, hash chain, audit merge and notifications are owned by SECURITY 9.2 (SC-D05) and AR-DB-01; this section adds the dispatch payload, the sink choice and the key set. `AuditFallback`, the earlier name, is retired (SC-D05, AR-S-26).

```python
class JournalSink(Protocol):
    name: str                                    # "DB", "EMERGENCY" or "VOLATILE"
    def reserve(self, rec: DispatchRecord) -> None: ...        # tx1, durable on return
    def mark_sent(self, key: DispatchKey) -> None: ...         # tx2, durable on return
    def note(self, key: DispatchKey, ev: Evidence) -> None: ...  # best-effort result trail
    def load_keys(self) -> Iterable[DispatchKey]: ...          # rebuilds the key set

def dispatch(rec):                               # runs under the symbol lock (EX-13, EX-17)
    if rec.key in KEYS: return existing_result(rec.key)
    if not rec.safety_exit:                      # set only by Guard, Sys and emergency boot (EX-16)
        chain = [DB]                             # entries and AI actions never fall back
    elif EMERGENCY_OPEN or DB.degraded:          # open procedure, emergency boot, sticky timeout
        chain = [EMERGENCY, VOLATILE]
    else:
        chain = [DB, EMERGENCY, VOLATILE]
    for sink in chain:
        try:
            sink.reserve(rec)                    # DB: the caller waits at most exec.journal.db_timeout_ms
            sink.mark_sent(rec.key)              # only now may request bytes leave
            break
        except SinkFailure:
            if sink is DB: DB.degraded = True
    else:
        raise Refused("NOT_SENT")                # nothing was sent
    KEYS.add(rec.key)                            # VOLATILE (EX-19): reduce-only or protective, alert first
    return adapter.submit_venue_order(rec)
```

| ID | Rule |
|---|---|
| EX-15 | Two durable sinks. `DbJournal`: tx1 and tx2 in `core.db` (`synchronous=FULL`), UNIQUE dispatch key, the audit row inside tx1 (INV-20). `EmergencyJournal` (SC 9.2): append-only JSON lines outside `core.db`, one fsynced row per `reserve`, `mark_sent` and `note`, in the SC 9.2 row shape: `ej_seq` (gap-free), `ts_utc_ns`, `kind`, `actor`, `ref`, canonical payload, `prev_hash`, `row_hash`. Kind mapping: `reserve` is INTENT, `mark_sent` is DISPATCH, `note` is OUTCOME, STEP or STATE. The dispatch payload carries the dispatch key, client id, `request_hash`, symbol, side, quantity, `reduce_only`, `origin`, `purpose`, `trade_id`, `journal_source`; that row is also the audit row (AR-DB-01: it stands in for both the `audit_log` row and the order SENT row), so one fsync serves dispatch and the relaxed audit-before-effect rule (SC-D05). Files sit in `data\emergency\` beside the emergency config (RC-C02; SC 9.2: own folder, user-A ACL), one per Core start (`boot_id`). Each is a preallocated spare, zero-filled to `exec.ejournal.prealloc_mb` (appends overwrite allocated clusters, so a full volume does not stop them; EX-PRB-02; readers stop at the first row that fails to parse); `core` keeps `exec.ejournal.spare_files` ready so the first covered action, and emergency boot, adopt one instead of allocating. Consumer SSDs may misreport sync completion (V runtime.md DB-10): the file is a second line, not proof. |
| EX-16 | Sink choice by the `safety_exit` flag of the dispatch record. Only code in `Guard`, `Sys` and emergency boot sets it (the jobs of 8.1, the entry points of 8.2, the first stop after a fill); `ToolGateway` cannot, and the origin alone does not decide it (the outage close has origin CLOSE, like an AI close). Ordinary dispatches (ENTRY, ADD, REPLACE, TAKE_PROFIT, TRAILING, leverage set, AI-requested REDUCE, CLOSE and CANCEL): `DbJournal` only; a `SinkFailure` ends the call `NOT_SENT` and the AI sees the gate or NTC that `Store` raised (GL:2.4); there is no fallback, so an entry can never bypass the INV-20 audit gate or the database constraints. Safety exits (stop placement and re-placement including the first stop after a fill and the armed stop of EX-63, which is a STOP-origin placement while its entry stays ordinary; BACKSTOP; EMERGENCY; BREACH; DEMOTION; the outage close, purpose OUTAGE_CLOSE; the entry cancels of STOP LIVE, WIND_DOWN and emergency E3, purpose CANCEL_ENTRY; and the CLEANUP cancels that follow them): `DbJournal` with `exec.journal.db_timeout_ms`, which bounds the caller's wait for the single writer and not SQLite's own busy timeout (`runtime.db.busy_timeout_ms`, runtime.md), so a late commit is possible (CP-J1); on failure or timeout `EmergencyJournal`, and `db.degraded` is set for `exec.journal.db_retry_s` so later safety exits skip the timeout (the timeout must stay far below `protect.verify_deadline_ms`); during an open EMERGENCY procedure and in `core --emergency`, `EmergencyJournal` is the primary sink from the first record. The first safety exit of a boot that goes through `EmergencyJournal` raises `SECURITY_EVENT` kind `AUDIT_EXIT_VIA_JOURNAL` (SC 9.2). Safety exits only reduce exposure or place protection, so they are exempt from the INV-20 audit-writability gate (SC-D05); RC-10 also lists AI-requested closes, SC-D05 does not, and this document follows SC-D05 (Q-EX-08). |
| EX-17 | In-memory key set. Every dispatch key and every client id journaled or dispatched is in `KEYS`, checked under the symbol lock before `reserve`. At start it is rebuilt by `load_keys()` from `DbJournal` and from every unmerged `EmergencyJournal` file, counting every readable row, also after a chain break (SC 9.2 `EJ_CHAIN_BREAK`): a key is never presumed absent because the chain is damaged; in `core --emergency` from the files plus a fresh exchange listing of our client-id prefix set (ownership by format, RC-15), because `core.db` may be unreadable. Under `DbJournal` the UNIQUE constraint stays as the backstop; under `EmergencyJournal` the set is the enforcement, so INV-07 and EX-13 hold in memory for the process lifetime and from the files across restarts. Two dispatching processes cannot coexist: single-instance lock, and emergency boot takes the same lock (RC 6.3). |
| EX-18 | Replay and merge. Before the entry gate reopens and after `Store` is writable and verified (RC-R02, RC-R03), each unmerged `EmergencyJournal` file is replayed in `ej_seq` order through the repositories: rows keep `journal_source=EMERGENCY`; the audit rows are merged into the chain by `Audit` as kind `EJ_REPLAY`, idempotent on (`ej_file`, `ej_seq`) (SC 9.2 replay steps 1 to 5; AR-DB-01), and this step does the trading-state side under the same trigger; a broken file chain raises `EJ_CHAIN_BREAK` and HALTED as SC 9.2 says, its rows are still replayed marked `UNVERIFIED`, and a torn final row (nothing readable after it) is a torn tail, not a break; a key already present (late commit, CP-J1) is merged, not duplicated; a `reserve` or `mark_sent` without a result becomes UNKNOWN and is resolved by query (RC-D09). Replay is idempotent, checkpointed and restartable. A merged file receives its final `MERGED` line (SC 9.2), is archived read-only and kept `exec.ejournal.retain_days`; the run that merged it never deletes or rewrites it. |
| EX-19 | Last resort. If both durable sinks fail, a reduce-only or protective safety exit may dispatch with a `VolatileJournal` (memory only), after a best-effort `Notify` alert, a log line and, when the journal file is the failed sink, `SECURITY_EVENT` kind `EJ_UNWRITABLE` (SC 9.2). INV-07 then holds for the process lifetime and not across a crash; the crash case is covered by reconciliation, which adopts closing and protective orders of our prefix that have no journal row (RC-O02). This is a recorded exception to the durability wording of INV-07, limited to reduce-only and protective orders (Q-EX-04). Entries and every other origin are refused. |

State kept only in memory while `Store` is down (order and trade states, fills) is written behind: `OMS` queues its writes, `EmergencyJournal` `note` records carry what is needed to rebuild, and the next normal start rebuilds trading state from the exchange (RC-R05) before merging.

## 4. State machines (diagrams in GL:2.11; full tables here)

Only `OMS` writes state. Evidence: **R** REST response, **S** user-stream event, **X** reconciliation read. On conflict X beats R beats S (INV-09); S advances state at once but stays provisional until a verification read confirms it inside `exec.settle_window_ms`.

### 4.1 Trade Intent

| ID | From -> To | Trigger and guard |
|---|---|---|
| EX-IT-01 | start -> RECEIVED | intake valid; an existing `ti_` id returns its state (`RISK.DUPLICATE_INTENT`) |
| EX-IT-02 | RECEIVED, APPROVED -> REJECTED | Risk Engine or gate rejects, or the dispatch-time recheck fails |
| EX-IT-03 | RECEIVED -> APPROVED | verdict approve or clip; limit-set version stored |
| EX-IT-04 | RECEIVED, APPROVED -> EXPIRED | no dispatch within `exec.intent.ttl_s` |
| EX-IT-05 | APPROVED -> DISPATCHED | tx1 compare-and-set wins; gate and verdict still valid (EX-03) |
| EX-IT-06 | DISPATCHED -> COMPLETED | all orders terminal, verification read done, protection VERIFIED for any fill; result FILLED, PARTIAL or NOT_FILLED |
| EX-IT-07 | DISPATCHED -> FAILED | primary order REJECTED or ABSENT with zero fill after the retry policy |

An UNKNOWN order keeps the intent DISPATCHED (frozen), never FAILED. After REJECTED or EXPIRED one revision may follow (`revision` +1, `revision_of`); APPROVED and later are immutable. System intents (EX-14) have no RECEIVED stage: they start at EX-IT-03 with a reduce-only verdict.

### 4.2 Order (attributes: `kind` ORDER or ALGO, `origin`, `book`, `pending_op` NONE, CANCEL, AMEND)

| ID | From -> To | Evidence and effect |
|---|---|---|
| EX-OT-01 | start -> CREATED, then SENT or REJECTED | `reserve` (tx1) with local validation passed; SENT when `mark_sent` (tx2) is durable (`ORDER_SUBMITTED`); REJECTED if validation fails or a crash precedes tx2 (`outcome_class=NOT_SENT`, `ORDER_REJECTED`) |
| EX-OT-02 | SENT -> ACKED | R: HTTP 200, status `NEW` (algo `NEW`); queue verification read |
| EX-OT-03 | SENT -> PARTIALLY_FILLED, FILLED, CANCELED, EXPIRED | S, or R with `RESULT`, shows it first; fills to ledger |
| EX-OT-04 | SENT -> REJECTED | R: REJECTED class, or RETRYABLE_FAILURE (documented 100 percent failure, V BX-ERR-03/04); retry only per EX-12 |
| EX-OT-05 | SENT -> UNKNOWN | R: INDETERMINATE, or restart without terminal evidence; `ORDER_OUTCOME_UNKNOWN`, `SYMBOL_FROZEN` |
| EX-OT-06 | UNKNOWN -> ACKED, PARTIALLY_FILLED, FILLED, CANCELED, EXPIRED, REJECTED | R or X finds it by client id; exchange wins; `SYMBOL_UNFROZEN` after verification |
| EX-OT-07 | UNKNOWN -> ABSENT | X: absent after the settle window and every cross-check (RC); intent FAILED; never resent |
| EX-OT-08 | ACKED, PARTIALLY_FILLED -> PARTIALLY_FILLED, FILLED | `0 < executedQty < origQty`, or `= origQty`; cumulative quantity never decreases; `ORDER_PARTIAL_FILL`, `ORDER_FILLED`; protect the filled quantity |
| EX-OT-09 | ACKED, PARTIALLY_FILLED -> CANCELED | cancel result or S `CANCELED`; with fills a terminal partial (`terminal_unfilled_quantity`) |
| EX-OT-10 | ACKED, PARTIALLY_FILLED -> EXPIRED | `EXPIRED`, `EXPIRED_IN_MATCH`, GTD end, IOC remainder; store `er` (V BX-LIF-06); `ORDER_EXPIRED` |
| EX-OT-11 | ACKED -> TRIGGERED (ALGO) | `ALGO_UPDATE` TRIGGERING or TRIGGERED; link `actualOrderId`, create the engine order (origin ALGO_TRIGGER); `STOP_TRIGGERED` |
| EX-OT-12 | ACKED, TRIGGERED -> REJECTED (ALGO) | `ALGO_UPDATE` REJECTED, for example margin check at trigger (V BX-ALG-08); for a stop: `PROTECTION_MISSING`, emergency close (9.4) |
| EX-OT-13 | TRIGGERED -> FILLED, CANCELED, EXPIRED, REJECTED | engine order read by `actualOrderId`; `FINISHED` alone is not a result |
| EX-OT-14 | any non-terminal -> UNKNOWN | unknown enum value (GL:2.11 mapping; its diagram omits these edges); read by id; never success |
| EX-OT-15 | terminal, contradicting event | state unchanged; mismatch incident to `Recon` |

`pending_op=CANCEL` is set when the cancel is journaled and cleared by result evidence. `-2011` and `-2013` do not say why an order is not open (V BX-ERR-08): they trigger a read. A fill during a pending cancel is normal. ABSENT is strong evidence, not proof.

### 4.3 Trade (`trd_` minted at tx1 of an ENTER)

| ID | From -> To | Trigger and guard |
|---|---|---|
| EX-TT-01 | start -> PENDING_ENTRY; then OPENING on the first fill (stop placed at once, 9, or already armed and verified, EX-63), or CLOSED if the entry ends terminal with zero fill (an armed stop is canceled first, EX-64) | entry dispatched |
| EX-TT-02 | OPENING, ADJUSTING -> OPEN_PROTECTED | protection VERIFIED for the current size within `protect.verify_deadline_ms` |
| EX-TT-03 | OPENING, ADJUSTING, OPEN_PROTECTED -> OPEN_UNPROTECTED | deadline missed, verification fails, or `Guard`/`Recon` finds protection lost; `PROTECTION_MISSING` |
| EX-TT-04 | OPEN_UNPROTECTED -> OPEN_PROTECTED, or CLOSING | stop placed and verified; or an emergency reduce-only close is dispatched (the only other legal exit, INV-01) |
| EX-TT-05 | OPEN_PROTECTED -> ADJUSTING | ADD, REDUCE or protection change dispatched |
| EX-TT-06 | OPEN_PROTECTED -> CLOSING | CLOSE, stop trigger, backstop or wind-down |
| EX-TT-07 | CLOSING -> CLOSED | `positionRisk` and ledger flat; leftovers canceled by id; `POSITION_CLOSED`, `TRADE_COMPLETED`; an external close is recorded here as `EXTERNAL_CLOSE` |
| EX-TT-08 | CLOSING -> OPEN_PROTECTED | close order canceled or expired, position open, protection VERIFIED |
| EX-TT-09 | OPEN_PROTECTED, OPEN_UNPROTECTED -> UNKNOWN; UNKNOWN -> OPEN_PROTECTED, OPEN_UNPROTECTED, CLOSED | state cannot be established or a store query fails (protection `UNKNOWN`, never "missing", BX-DC-06); resolved by read |

## 5. Orders

### 5.1 Types and Binance mapping (one-way mode, `positionSide` omitted, INV-14)

| Purpose | Endpoint and parameters | Notes |
|---|---|---|
| Entry, ADD: MARKET | `POST /fapi/v1/order`, `type=MARKET`, `quantity`, `newClientOrderId`, `newOrderRespType=RESULT` | V BX-ORD-01/04. `RESULT` is never sole evidence (BX-DC-04). Min notional uses mark price (V BX-ORD-07). |
| Entry, ADD: LIMIT | `type=LIMIT`, `price` on tick, `quantity` on step; `IOC`/`FOK` marketable. `GTC` (valid one year), `GTX` post-only and `GTD` (`goodTillDate` more than now plus 600 s) rest, so they are refused for entries while `exec.entry.resting_allowed` is false (EX-34) | V BX-ORD-02. `RPI` never. **USER DEPARTURE 2026-10-09 (RD-Q-33):** resting entries are allowed from the start and are sent as GTD (EX-34); their window is stated in 9.5 and 9.6. |
| REDUCE, CLOSE, emergency, backstop | `type=MARKET` (or LIMIT `GTC`), `reduceOnly=true` | Exempt from `-1008` (V BX-RL-05) and min notional (V BX-ORD-07). |
| Stop (mandatory) | `POST /fapi/v1/algoOrder`, `algoType=CONDITIONAL`, `type=STOP_MARKET`, opposite `side`, `triggerPrice`, `workingType`, `clientAlgoId`; cover `closePosition=true` or `quantity` with `reduceOnly=true` | V BX-ALG-01/03/04; `/order` refuses it (`-4120`); untriggered algo orders cannot be modified (V BX-ALG-02); no dry run exists (V BX-ORD-10). Pages and error list disagree on `closePosition` parameters (RV, BX-PROBE-07); per-type parameters RV (BX-PROBE-08). |
| Take-profit (optional) | reduce-only LIMIT on `/order` by default (`exec.tp.kind`), or `TAKE_PROFIT_MARKET` algo | Coexistence with the stop: RV, BX-PROBE-06. |
| Trailing (optional, additive) | `TRAILING_STOP_MARKET` algo, `activatePrice`, `callbackRate` 0.1 to 10 (V), `reduceOnly=true` | Never replaces the fixed stop. Unit RV (BX-PROBE-08). Activation is `ia` in `ALGO_UPDATE` (V BX-ALG-09). |

Cancel and amend: section 7. Not used: `batchOrders` (BX-ORD-11), WebSocket API order entry (BX-ENV-06).

### 5.2 Local validation before any send (BX-DC-17, BX-DC-13)

Against the cached `exchangeInfo` (BX-CFG-17): symbol `TRADING`, `PRICE_FILTER`, `LOT_SIZE`, `MARKET_LOT_SIZE`, `MIN_NOTIONAL`, `PERCENT_PRICE`, `marketTakeBound`, `MAX_NUM_ORDERS` (algo and normal orders together, V BX-FLT-02). Round with `tickSize` and `stepSize`, never the precision fields (V BX-FLT-01). Quantity rounds down, never above the approved size; a stop trigger rounds toward the entry (tighter) and INV-02 is re-checked; below minimum quantity gives `RISK.SIZE_BELOW_MINIMUM`. Cached `symbolConfig` must show ISOLATED, one-way, leverage within the bracket; leverage is set only when the symbol is flat with no working order (V BX-ACC-04: `-4161`), then verified (effect on resting algo orders: RV, BX-PROBE-17), and always before an armed stop is placed (EX-63). The time-in-force rule of EX-34 runs here too.

| ID | Rule |
|---|---|
| EX-34 | Resting-entry policy (F-13). **USER DEPARTURE 2026-10-09 (RD-Q-33): resting limit entries are allowed from the start. `exec.entry.resting_allowed` now defaults to true in every book, so the AI behaves identically everywhere; the earlier default (false) stays available as a setting the user may choose, and the text that follows describes the false setting.** While `exec.entry.resting_allowed` is false, an ENTER or ADD of type LIMIT accepts only `time_in_force` IOC or FOK. GTC, GTX and GTD would rest on the exchange and could fill while the Linux product runtime is offline. The refusal is never a silent coercion to IOC (the AI is told the truth, D-37; a coerced order would also change what the AI believes it placed). One rule, two enforcement points: (1) `ToolGateway` intake, before an intent exists, as rule TL-V9 (requirement on TOOLS) with code `TOOL.INVALID_ARGUMENT`, path `time_in_force`, rule text "resting entries are disabled; use IOC or FOK"; (2) the dispatch-time gate recheck (EX-03), which rejects the intent (EX-IT-02) with the same code, because the key can change between the two. Reduce-only closes, take-profit LIMITs and cancels are not entries and may be GTC. **With the key true (the default now, RD-Q-33):** a LIMIT ENTER or ADD with GTC or GTX is accepted; Core sends a resting entry as GTD with `exec.entry.gtd_s` (more than 600 s, V) and reports the mapping in `result.adjustments[]` (TL-V4; GTD is outside the AI's enum, TOOLS 5.1), so no entry rests longer than `exec.entry.gtd_s`. The earlier condition that the armed stop (EX-63) be on first is removed by the user: the armed stop stays optional until proven, and with no demo account it cannot be proven (EX-63, EX-64 (d)). **Residual risk, stated plainly:** a resting entry can fill while the Linux product runtime is unavailable, and then no stop exists until that runtime resumes protect-first recovery (9.6, W5); an order that is already working is cancelled by id whenever its entry gate closes: `live_authorized` false (every restart, STOP LIVE), a no-trade condition covering its symbol (`NTC.POWER_ON_BATTERY` included), a loss latch of any breach action (BLOCK_ONLY included), HALTED or EMERGENCY (GL BK-07, EX-77; review finding DA-02, fail closed), while a limit change after approval still does not cancel it (RK-X02); the GO LIVE package prints the entry-to-stop window line (EX-65). |

### 5.3 Partial fills and fill assembly

| ID | Rule |
|---|---|
| EX-30 | Exposure is the actual filled quantity: stream `z` and `ap`, confirmed by `GET order` (`executedQty`, `avgPrice`), net position checked against `positionRisk.positionAmt`. Working entry quantity is potential exposure for limits, never PnL or R. |
| EX-31 | The fill ledger is keyed `(symbol, trade id)`; stream and REST insert once. Commission comes from `userTrades` with its asset (may be BNB, V BX-LIF-04, BX-DC-21); stream `n` is provisional (RV, BX-PROBE-13). Place, modify and cancel responses carry no `avgPrice` or `cumQuote` (V BX-ORD-05), so `average_price` comes from the order read. |
| EX-32 | The stop is sized to the filled quantity at the first fill. `exec.entry.remainder_policy`: KEEP_UNTIL_EXPIRY only when the stop cover is WHOLE_POSITION; otherwise CANCEL_AFTER_FIRST_FILL, and a fill won during the cancel race triggers a stop resize. |
| EX-33 | Terminal partials keep `terminal_unfilled_quantity` and `er` (V BX-LIF-05/06). The final REST status of a partial MARKET order is RV (BX-PROBE-11): logic uses executed quantity and terminal evidence, never a status string. `remaining_quantity` is reported only for non-terminal orders. R inputs are per-leg actual fill price, filled quantity and stop in force. |

## 6. Timeout rule (A§17, M§20, INV-08)

```mermaid
flowchart TD
  A["Order SENT, request written"] --> B{"Outcome class"}
  B -->|"HTTP 200 body"| C["ACCEPTED: ACKED, then verification read"]
  B -->|"4XX Binance code"| D["REJECTED: terminal, reason codes to AI"]
  B -->|"503 Service Unavailable, -1008, -1001"| E["RETRYABLE_FAILURE: query by id first"]
  B -->|"429, 418, -1003, -1015, -1021, -5028, -1022, -2014, -2015"| F["RATE_LIMITED or AUTH_OR_CLOCK: back off or resync clock, query before any retry"]
  B -->|"503 Unknown error, -1006, -1007, 408, other 5XX, timeout or reset after write"| H["INDETERMINATE"]
  H --> I["Freeze symbol, AI told UNKNOWN_OUTCOME, do not resend"]
  I --> J["Query: stream cache, order by client id, both open-order stores, positionRisk, allOrders"]
  J -->|"found"| K["Adopt exchange state, verify, unfreeze"]
  J -->|"absent after settle window"| L["ABSENT: intent FAILED, no auto resend"]
  J -->|"queries fail"| M["Stay UNKNOWN, HALTED path, alert"]
  E -->|"found"| K
  E -->|"absent, attempts left"| N["New attempt, new client id"]
```

| ID | Rule |
|---|---|
| EX-40 | No automatic resend after a timeout or unknown result. The AI is told `UNKNOWN_OUTCOME` (null quantities, `execution_known=false`, BX §15.5); its only next step is `get_order_status`. Resolution runs in Core whether or not the AI calls (procedures: RC). |
| EX-41 | A failure before any request byte is written (DNS, connect refused) means "not sent" (inference). After the write, a timeout, reset or TLS failure is INDETERMINATE (V BX-ERR-02/06; derived for transport faults). |
| EX-42 | Retries cover RETRYABLE_FAILURE only: `exec.retry.entry_attempts` for entries, `exec.retry.reduce_only_attempts` with `exec.retry.backoff_ms` for reduce-only (Binance's own example, V BX-ERR-03); each follows a by-id query and is a new attempt (EX-12). |
| EX-43 | `-1021` is a definitive refusal: resync the clock (BX-DC-10), never loop; whether `-5028` guarantees no order is RV (BX-PROBE-16), so query first. On 429 stop non-essential reads; on 418 stop everything and alert (V BX-RL-03). STATE_CONFLICT codes (`-2011`, `-2013`, `-4116`, `-4117`, `-4046`, `-4059`, `-5026`, `-5027`, `-5043`) always trigger a read. |
| EX-44 | INDETERMINATE is re-checked every `exec.indeterminate.recheck_ms`; after `exec.indeterminate.max_wait_s` the symbol stays frozen and the user is alerted; HALTED follows `recon.max_resolve_s`. |

## 7. Cancel and replace

| Operation | Procedure and evidence |
|---|---|
| Cancel | Journaled under purpose CANCEL_ENTRY or CLEANUP (EX-13; a safety exit takes the sinks of EX-16), `pending_op=CANCEL`, then `DELETE` by client id. Never blanket: list both stores, keep our id prefix, cancel entry orders only (`reduceOnly=false`, `closePosition=false`; an armed stop has `closePosition=true`, so an entry-order cancel never sweeps it: it is canceled by id under EX-64); `allOpenOrders` scope over algo orders is RV (BX-PROBE-04). 200 `CANCELED` carries `executedQty` (V BX-CXL-01); `-2011`/`-2013` mean read; algo `-4117` means retry later (V BX-ALG-12). |
| Replace LIMIT | Risk re-check (a new price changes risk per unit), then `PUT` with `price`, `quantity` (at most the approved remainder) and `modifyId`. Queue priority is lost; a quantity at or below `executedQty` cancels (V BX-CXL-04), a terminal partial. `-5026` falls back to cancel plus a new attempt (role `rpl`); `-5043` waits, then reads; indeterminate: read the order and `orderAmendment` for the `modifyId`. |
| Replace stop | 9.4 (algo orders cannot be modified, V BX-ALG-02). |

## 8. Position actions (M§22, M§23 execution side)

| Action | Orders and guards |
|---|---|
| HOLD | No intent; recorded decision; `Guard` keeps verifying. |
| ADD | `leg`+1, entry-style order, role `add`. Trade OPEN_PROTECTED, symbol TRADABLE; Risk evaluates the whole trade (INV-05 clips or rejects an ADD that chases a loss); the stop never loosens; cover is extended after the first add fill. |
| REDUCE (PARTIAL CLOSE) | `fraction` in (0,1); reduce-only MARKET or LIMIT, role `red`. Rounds down to step; a remainder below minimum quantity becomes a CLOSE. The stop stays; QUANTITY cover is resized after the fill. |
| CLOSE | Reduce-only MARKET (`exec.close.method_default`) or LIMIT with MARKET fallback after `exec.close.limit_ttl_s`, role `cls`. The stop stays until flat is verified, then leftovers are canceled by id. Reduce-only means a stop and a close racing cannot flip the position (INV-04). |
| MOVE_PROTECTION | 9.4, under EX-50. |
| CANCEL_ORDER, REPLACE_ORDER | Section 7. |

| ID | Rule |
|---|---|
| EX-50 | A stop only tightens: LONG new trigger at or above the old and below mark; SHORT at or below the old and above mark (INV-02). Take-profit and trailing may move either way. The stop is removed only at flat. With `exec.stop.loosen_policy=REFUSE` (default) loosening returns `RISK.STOP_LOOSENING_REFUSED`; `RISK_ENGINE_DECIDES` evaluates it as an open-risk increase (GL:3 wording). See Q-EX-01. |
| EX-51 | A stop already crossed by the mark is refused (`RISK.STOP_ALREADY_CROSSED`) with the instruction to use `close_position`. |
| EX-52 | Execution never increases a size: it rounds down, retries obey EX-12, and nothing re-enters after a stop-out. A new entry after a loss is a new decision through Risk (INV-05, M§26, M§44). |

Execution on system events:

| Event | Behaviour |
|---|---|
| STOP LIVE | Unfilled ENTER and ADD orders canceled by id (purpose CANCEL_ENTRY, a safety exit: it leaves through `EmergencyJournal` if `core.db` is down, EX-16; an armed stop of a canceled entry is canceled after the entry is terminal with zero fill and flat is verified, EX-64); protection stays; wind-down by reduce-only actions only (`MODE.WIND_DOWN_REDUCE_ONLY`, D-16). |
| EMERGENCY STOP, CLOSE_ALL | STOP: cancel entry orders by id, keep verified protection, reduce-only MARKET close of trades whose protection cannot be verified. CLOSE_ALL: reduce-only MARKET for `abs(positionAmt)` per symbol, then cancel leftover protection once flat (BX-DC-09). Entry points and journaling: 8.2. |
| AI_NONE | `Guard` applies `ai_outage.position_policy` (HOLD_PROTECTED, or a reduce-only close after `ai_outage.flatten_after_s`, job OUTAGE_POLICY, 8.1). **RD-Q-14 (default adopted 2026-10-09, no departure):** HOLD_PROTECTED is the setting: open positions stay under exchange-side protection and `Guard` with no AI, indefinitely; the first missed management cycle raises a Linux product alert under the mandatory e-mail requirement above (Phase 17 FN12 remains OPEN); FLATTEN_AFTER stays an optional setting. No new entry is dispatched without an AI. |
| `LIMIT_BREACHED` (RK-90) | `Guard` arms the BREACH_ACTION job (8.1, EX-71) and, whatever the breach action (BLOCK_ONLY included), the ENTRY_GATE_CANCEL job (8.1, EX-77). |
| The entry gate closes for a working entry order of ours: end of RECOVERING with `live_authorized=false` (every restart), STOP LIVE, an NTC covering its symbol (`NTC.POWER_ON_BATTERY` included), HALTED, EMERGENCY (GL BK-07) | `Guard` runs ENTRY_GATE_CANCEL (8.1, EX-77): cancel by id, read back, a fill before the cancel is protected first. |
| `STAGE_DEMOTED` (LR 8.5) | `Guard` arms the DEMOTION_FLATTEN job when the policy is FLATTEN_AFTER (8.1, EX-72). |
| Missed `core` heartbeat with a non-flat state | `ctl watch` starts `core --emergency STOP` as a system safety exit (9.7, EX-66). |
| Symbol FROZEN, RECOVERING, reduce-only restriction (`-4105..-4107`, `-4400`, `-4401`, `-4189`, V BX-ORD-06) | No new entries; reads continue; protect first (verify or place protection on every open position before any other dispatch); reduce and close continue, for FROZEN only through `Guard` after a fresh position read. |

### 8.1 Guard jobs (F12; RK-91, LR 8.5, SC-D05)

`Guard` is code with no discretion. Besides the protection loop it owns the jobs below. Each dispatches reduce-only orders through system intents (EX-14) and the safety-exit sinks (EX-16), so none is blocked by a closed entry gate, an unwritable audit log (SC-D05) or a locked database.

| Job | Trigger | Due | Action | Origin, purpose, role | Exit reason |
|---|---|---|---|---|---|
| PROTECT | fill, `ALGO_UPDATE`, poll (BX-CFG-11), resume | now | verify; place or re-place the stop; escalate (9.4) | STOP, PROTECT_STOP, `stp`; failing that EMERGENCY, EMERGENCY, `emg` | PROTECTION_UNVERIFIABLE |
| BACKSTOP | mark beyond the stop trigger for `protect.backstop.breach_hold_s` with no `ALGO_UPDATE` progress | now | reduce-only close | BACKSTOP, EMERGENCY, `bkp` | STOP_LOSS_HIT (proposed mapping: the stop condition was met) |
| OUTAGE_POLICY | AAL AI_NONE and `ai_outage.position_policy=FLATTEN_AFTER` | `ai_outage.flatten_after_s` | reduce-only close of each position | CLOSE, OUTAGE_CLOSE, `cls` | AI_OUTAGE_POLICY |
| BREACH_ACTION | `LIMIT_BREACHED` for RK-L11, L12 or L13 | `breach_grace_s` | per `account_breach_action` | BREACH, BREACH_CLOSE, `brc` | ACCOUNT_BREACH |
| DEMOTION_FLATTEN | `STAGE_DEMOTED` with `open_positions_policy=FLATTEN_AFTER` | `flatten_after_s` | reduce-only close of the demoted version's open trades | DEMOTION, DEMOTION_CLOSE, `dmt` | STAGE_DEMOTION |
| ENTRY_GATE_CANCEL | the entry gate closes for a working entry of ours (GL BK-07): `live_authorized` false at the end of RECOVERING or on STOP LIVE; an NTC covering the symbol; a loss latch of any breach action; HALTED or EMERGENCY | now | `cancel_entries(scope)` for the covered orders only, by id after listing (8.2); the answer of each cancel is read back | CANCEL_ENTRY (a cancel: no order role and no exit reason, no trade is closed) | none |

Origin values are GL:2.11; the origins that may leave while the entry gate or a symbol is closed are STOP, BACKSTOP, EMERGENCY, BREACH and DEMOTION, plus the outage close (origin CLOSE, exit reason AI_OUTAGE_POLICY): a requirement on RC-U04 (15).

| ID | Rule |
|---|---|
| EX-70 | Job record. A job is a row in `Store` (kind, book, scope, anchor event id, snapshot parameters, `due_utc_ns`, state ARMED, RUNNING, DONE or CANCELED, system intent id), written together with its audit row by the safety-exit sink rule (EX-16). A restart reloads ARMED and RUNNING jobs (RC-R03 lists them). An overdue job runs after reconciliation and after protect-first, never before. `live_authorized=false` does not stop a job: it only reduces exposure (RK-S0a). Timers use corrected UTC (BX-DC-10), so a sleep gap counts. The system intent (EX-14) fixes the dispatch keys, so a restarted or doubled job cannot send a second close. |
| EX-71 | BREACH_ACTION. The per-venue 25% drawdown uses BLOCK_ONLY. The 40% venue total-loss stop also preserves open positions and their exchange-side protection, with reductions available until the user's resume. `LIMIT_BREACHED` (RiskEngine, GL:2.10) carries `book`, `limit_key` (`daily_loss_fraction`, `weekly_loss_fraction` or `max_drawdown_fraction`, never an exposure or count limit, RK-23), `limit_set_version`, and the `account_breach_action` and `breach_grace_s` in force (requirement on RK). At `due` `Guard` reads both again from `RiskEngine`: RK-28 keeps them as at breach start or tighter, so a loosening by the AI cannot veto the action (RK-91). `LIMIT_BREACH_CLEARED` before `due` cancels an ARMED job; a RUNNING job completes (a begun action belongs to the loss event, RK-28). BLOCK_ONLY creates no BREACH_ACTION job (latch and gates act, RK-90) but still arms ENTRY_GATE_CANCEL (EX-77), so no entry keeps working through a latch. WIND_DOWN: unfilled ENTER and ADD orders of the book are canceled by id as after STOP LIVE (purpose CANCEL_ENTRY, a safety exit), the book is restricted to reduce-only tools (`MODE.WIND_DOWN_REDUCE_ONLY`), and MANAGE wakes at P1 so the AI exits; `Guard` closes nothing. FLATTEN: entry orders canceled by id, then reduce-only MARKET for `abs(positionAmt)` per symbol of the book, largest notional first (as RC 6.2 E5), two flat reads, then CLEANUP cancel of leftover protection by id (BX-DC-09); `TRADE_COMPLETED` queues REVIEW with exit reason ACCOUNT_BREACH. The same code runs on `PaperBroker` for PAPER and SHADOW (EX-04), so the AI sees identical behaviour in every book (D-37). |
| EX-72 | DEMOTION_FLATTEN. `Promo` emits `STAGE_DEMOTED` after its audit row (LR-28) carrying `strategy_version_id`, `book`, `open_positions_policy` and `flatten_after_s` as in force at demotion (requirement on LR). MANAGE_ONLY (default) creates no job: the version opens no entries or ADDs (effective rung, INV-19) and its positions run under protection and reduce-only AI management. FLATTEN_AFTER arms a job due at demotion time plus `flatten_after_s`; at `due` every trade still open under that `strategy_version_id` in that book is closed reduce-only (MARKET, or LIMIT with MARKET fallback per `exec.close.method_default`) with exit reason STAGE_DEMOTION, then CLEANUP. A trade's job ends when the trade closes; `STAGE_PROMOTED` raising the version back to at least the rung it was demoted from cancels ARMED jobs. Trades of other versions are untouched. A job needs no AI episode and never raises risk (LR-27, INV-05). |
| EX-77 | ENTRY_GATE_CANCEL (review finding DA-02, 2026-10-09; the rule is GL BK-07, fail closed). `Guard` evaluates the entry gate (GL:2.4) for every own working order of role `ent` or `add` at each of these moments: the end of RECOVERING, after such orders were adopted (RC-O01) and their earlier fills resolved (a restart always leaves `live_authorized` false, D-15); STOP LIVE (D-16, already a cancel); the start of an NTC whose scope covers the order's symbol or all symbols (`NTC.POWER_ON_BATTERY` included, RD-Q-42); `LIMIT_BREACHED` of any breach action (EX-71), BLOCK_ONLY included; entry into HALTED or EMERGENCY (RC-10); and on every PROTECT poll (BX-CFG-11), so a missed event cannot leave an order working. The job runs `cancel_entries(scope)` (8.2) with purpose CANCEL_ENTRY as a safety exit (EX-16), so it works with the entry gate closed, the audit log unwritable or the database locked. A cancel with an unknown outcome is resolved by query and never resent (INV-08). A fill that arrives before the cancel is protected first (PROTECT, INV-01) and the cancel then applies to the remainder (`exec.entry.remainder_policy`). A best-effort cancel of resting entries before suspend or shutdown is added where the suspend notification API allows it (G-RV-09, RV-16); it is never relied on, and nothing here helps while the Linux product runtime is down (W5). The same code runs on `PaperBroker` for PAPER and SHADOW (EX-04), so the AI sees identical behaviour in every book (D-37). Test: EX-T18. |

### 8.2 Emergency entry points (F-06, F12; RC 6.2, 6.3; SC-D06)

`Sys`, `Guard` and emergency boot reach `ExecEngine` through three entry points, all journaled as safety exits (EX-16) and all reduce-only or cancel-only: `protect_all(scope)` (RC 6.2 E4 and E5: verify or place the stop; unverified at `protect.verify_deadline_ms`: reduce-only MARKET close, origin EMERGENCY, exit reason PROTECTION_UNVERIFIABLE), `close_all(scope)` (E5 of CLOSE_ALL) and `cancel_entries(scope)` (E3: our entry types by id after listing, purpose CANCEL_ENTRY). Foreign orders, positions and configuration are never touched (RC-O03, O05, O10).

| ID | Rule |
|---|---|
| EX-73 | Emergency boot (`core --emergency STOP` or `CLOSE_ALL`, SC-D06). `ExecEngine.dispatch` is built with `EmergencyJournal` as its only sink, the key set of EX-17, keys from `Vault`, settings from EC (RC-15) and no `OMS`, `Store`, harness or dashboard; local validation (5.2) uses a fresh `exchangeInfo` read (RC-C01), not the cached copy kept in `Store`. Results go to an in-memory ledger (orders placed, fills seen, flat reads) that is also written as `note` records. The run follows RC 6.2, ends HALTED (RC 6.3), and the next normal start rebuilds trading state from the exchange before the journal is merged (EX-18). The fallback adds at most one `exec.journal.db_timeout_ms` to a safety exit inside a running `core` (sticky `db.degraded`); in emergency boot it adds none. |

## 9. Exchange-side protection (M§24, A§18)

### 9.1 Rules

| ID | Rule |
|---|---|
| EX-60 | Every real entry carries a mandatory stop (`RISK.NO_STOP` otherwise), placed on the first fill, not when the entry completes, and verified within `protect.verify_deadline_ms`; or armed before the entry when EX-63 applies. Entry and stop are two calls, so an exposure window exists. The deadline bounds it only while `core`, the Linux router runtime and the network run: a core/container crash, router power loss or restart, or network loss between the fill and the accepted stop leaves a leveraged position without exchange-side protection until the next protect-first (9.6, W2 to W5). The window is measured, bounded where software runs, escalated, and closed only by the armed stop once EX-PRB-01 proves it. **USER DEPARTURE 2026-10-09 (RD-Q-29, RD-Q-33): EX-PRB-01 was a test on a demo account, and no demo account exists anywhere, so it is NOT_APPLICABLE (EX-63). In this build nothing closes the window, and every GO LIVE package states it as OPEN.** No attach-on-fill facility was found in the sources read (RV). |
| EX-61 | The stop is an Algo Service order (5.1) with `workingType=protect.working_type`. Cover: WHOLE_POSITION (`closePosition=true`) once the capability `close_position_stop` is proven (BX-PROBE-07), else QUANTITY (`reduceOnly`, resized after every fill, ADD and REDUCE). |
| EX-62 | A resting stop is not a guaranteed exit: no margin check before trigger, and it can end REJECTED (V BX-ALG-02/08). `ExecEngine` never adds isolated margin and never changes leverage with a position open; sizing keeps `liquidationPrice` beyond the stop (BX-DC-07). After the first fill `positionRisk.liquidationPrice` is read; a stop at or beyond it triggers the emergency close (INV-02). |
| EX-63 | Armed stop (F-13). **USER DEPARTURE 2026-10-09 (RD-Q-29, RD-Q-33): the proof named below, EX-PRB-01, runs on a Binance demo account, and the user decided there is none anywhere, so EX-PRB-01 is NOT_APPLICABLE. `preplaced_stop` therefore stays UNPROVEN, `protect.preplace.enabled` stays inert, and no entry is preceded by an armed stop. The sequence below is still specified and is exercised on `SimExchange` (switch `preplaced_stop`, EX-T07, EX-T08, EX-T09), which gates the software and cannot show what the exchange does. Whether a supervised live first use may ever prove it is not settled by the answers (open item, Amendments).** The capability `preplaced_stop` of `AdapterCapabilities` is PROVEN only after EX-PRB-01: a `closePosition` STOP_MARKET is accepted with no position, stays working (is not `EXPIRED` by the system because no position exists: the `GTE_GTC` wording of V BX-ALG-08), cannot open or flip exposure while it rests or if it triggers, and covers a position opened afterwards. While `protect.preplace.enabled` is true and the capability is PROVEN (WHOLE_POSITION cover only, EX-61), every ENTER, and every ADD on a trade with no verified `closePosition` stop, runs: (1) symbol config and leverage verified first, because this design sets leverage only on a flat symbol with no working order (5.2; effect on resting algo orders RV, BX-PROBE-17); (2) `reserve` of the entry; (3) the stop placed from the approved trigger and a fresh mark through its own `reserve` and `mark_sent` (purpose PROTECT_STOP, role `stp`), INV-02 checked at placement; (4) verified by a read of the algo order by `clientAlgoId` (working, opposite side, trigger side, cover), an indeterminate placement resolved by query first and never by a second blind stop; (5) `mark_sent` and the entry within `protect.preplace.max_lead_ms` of that verification, else verified again; (6) at the first fill the join read (9.3) finds the armed stop VERIFIED, so the trade goes OPENING to OPEN_PROTECTED with no placement call and no interval without protection; if the join finds it missing, EX-60 applies unchanged (stop at the first fill; an immediate trigger takes the emergency close, 9.2). With WHOLE_POSITION cover an ADD or a later partial fill is covered at once. |
| EX-64 | Armed stop: failure, cleanup, latch. (a) Armed stop rejected, or unproven after the query: no entry is sent (the entry ends `NOT_SENT`, intent FAILED; the AI sees the stop's own `EXCH.*` class and `execution_known=true`); a stop that cannot be proven absent is canceled by id. (b) Entry terminal with zero fill: the armed stop is canceled by id once the position is verified flat (purpose CLEANUP). Entry ABSENT: the stop stays until the RC quarantine releases (RC-Q03), so a late fill is protected. Intent EXPIRED or FAILED before dispatch (CP-A1): canceled the same way. `Guard` cancels any armed stop whose entry intent is terminal and whose symbol has been flat for `recon.flat_reads` reads; RC-P06 must exempt armed stops with a live entry intent (15). Cancel precedes any new intent on the symbol, so a stale stop never meets a later position of ours or a foreign one. (c) Latch: if an armed stop ever fills or reduces a position it was not placed to cover, or a position appears from its fill (INV-04 breach), `ExecEngine` closes reduce-only, records an incident and sets `protect.preplace.enabled` false until a class H edit re-enables it (**USER DEPARTURE 2026-10-09 (RD-Q-19, RD-Q-17/18/19 resolution): clearing a safety latch used to need the second factor, as `ctl resolve` did (RC 6.1); no second factor exists now, so the human alone re-enables it, never an AI path; residual: code running as a Linux identity with CORE-vault/admin permissions can reach the local admin API, so nothing separates such code from re-enabling the armed stop after an INV-04 incident**); the GO LIVE package shows it. (d) Demo versus live: EX-PRB-01 ran on demo because a live probe could itself open exposure (BX-DC-20), so the status was to be PROVEN_DEMO until a live armed stop had completed a full verified cycle without incident (LIVE_OBSERVED_CLEAN, set by code); the package says which. **USER DEPARTURE 2026-10-09 (RD-Q-29): there is no demo account, so (d) is void as written: PROVEN_DEMO is never set, `preplaced_stop` stays UNPROVEN, and no path to LIVE_OBSERVED_CLEAN is defined (it presupposed PROVEN_DEMO). The reason a live probe was kept off still holds: it could itself open exposure. The package says UNPROVEN. Decided 2026-10-09 (review finding DA-08): LIVE_OBSERVED_CLEAN is a reserved value that no code path sets in v1; supervised live use as a source of evidence would need a user decision (README RD-Q-53), and the window line reads OPEN in every v1 package.** |
| EX-65 | Window statement and record (F-13). `preplaced_stop` (UNPROVEN, PROVEN_DEMO or LIVE_OBSERVED_CLEAN) and `protect.preplace.enabled` are written to the audit chain at start and on every change. GL INV-01 and the GO LIVE package quote them as the "entry-protection window" line: OPEN while UNPROVEN, CLOSED_PROVEN_DEMO, CLOSED_OBSERVED. Wording: 9.6. The dashboard System page shows the same line (15). **USER DEPARTURE 2026-10-09 (RD-Q-29, RD-Q-33): with no demo account the value stays UNPROVEN, so the line reads OPEN in every package and CLOSED_PROVEN_DEMO is unreachable. Because resting entries are allowed (RD-Q-33), the package also states that an entry can fill while the Linux product runtime is offline with no stop in place.** |
| EX-X01 | **USER DEPARTURE 2026-10-09 (RD-Q-29 clarification) - first contact with the real exchange.** There is no demo account and no staged allocation: real money from the first run. No algo-order test endpoint exists (V BX-ORD-10), and the REQUIRES_VERIFICATION facts of this document are not closed by probes (section "Assumptions and REQUIRES_VERIFICATION"). The first stop, cancel, amend, order read and stream event this code handles from the real exchange are therefore handled on a real position. Consequence of 9.2 and 9.4: if an algo-order parameter set is wrong (for example the `closePosition` parameters on which the pages disagree, BX-PROBE-07, BX-PROBE-08), the stop is rejected, the retry inside `protect.verify_deadline_ms` fails the same way, and the position is closed at market by the emergency path; each such attempt costs fees and slippage and no probe has checked the parameters. What bounds it: the conservative branch written for each RV item stays in force (QUANTITY cover, EX-61; cancel-then-place with a bounded gap, 9.4; no armed stop, EX-63; no dead-man switch, 9.5), unknown values end as UNKNOWN and never as success (EX-OT-14), a stop that cannot be placed ends in a reduce-only close, isolated margin and the funded capital. The GO LIVE package prints "real money from the first run, no staged allocation, code never ran against a real exchange". |

### 9.2 Lifecycle

```mermaid
flowchart TD
  S["Entry approved, symbol config and leverage verified"] --> G{"Armed stop proven and enabled?"}
  G -->|"no"| A
  G -->|"yes"| P["Place closePosition stop before the entry, role stp"]
  P -->|"accepted"| PV["Verify by clientAlgoId"]
  P -->|"rejected or unproven after query"| NS["No entry sent, NOT_SENT, cancel by id if found"]
  PV -->|"working"| EN["Dispatch the entry"]
  PV -->|"not working"| NS
  EN --> A["First fill of an entry or add"]
  A -->|"armed stop in place"| E
  A -->|"no armed stop"| B["Plan stop from approved trigger, fresh mark, actual filled quantity"]
  B --> C{"Trigger on loss side of mark and before liquidation?"}
  C -->|"no"| X["Emergency reduce-only close, role emg"]
  C -->|"yes"| D["Place stop via algoOrder, role stp"]
  D -->|"accepted"| E["Join read: positionRisk, openOrders, openAlgoOrders"]
  D -->|"immediate trigger -2021 or -4142"| X
  D -->|"rejected, retryable or indeterminate"| R["Query by clientAlgoId, retry inside the deadline, never a second blind stop"]
  R --> E
  E -->|"all checks pass"| V["PROTECTION_VERIFIED, trade OPEN_PROTECTED"]
  E -->|"check fails or deadline missed"| U["PROTECTION_MISSING, trade OPEN_UNPROTECTED"]
  U --> X
  X --> F["Verify flat by positionRisk, cancel leftovers by id, trade CLOSED"]
```

### 9.3 Verification checklist (A§18). Status: VERIFIED, PENDING (inside deadline), MISSING, UNKNOWN

| Check | Pass condition |
|---|---|
| Stores | `openOrders` and `openAlgoOrders` both succeeded; if either failed the status is UNKNOWN (no-trade condition), never MISSING (BX-DC-06). Store overlap is RV (BX-PROBE-04): dedupe by `(kind, id)`. |
| Side, cover, status | Opposite side; `closePosition=true`, or `reduceOnly` with summed quantity at least `abs(positionAmt)`; `algoStatus` working |
| Trigger, take-profit | Trigger on the loss side of mark and before `liquidationPrice`; `workingType` as planned; take-profit present when planned |
| Size and side | `abs(positionAmt)` equals the fill ledger within one step; side equals the trade direction |

Run after every placement, fill batch, ADD, REDUCE, MOVE, `ALGO_UPDATE`, resume, by `Guard` polling (BX-CFG-11) and by `protect_all` inside emergency boot (8.2).

### 9.4 Failure escalation

| Situation | Action |
|---|---|
| Stop rejected as immediate trigger, or placement fails or is indeterminate | Immediate trigger: the mark passed it, emergency close. Otherwise query by `clientAlgoId` and retry inside the deadline; deadline missed gives OPEN_UNPROTECTED and the emergency close. |
| `ALGO_UPDATE` REJECTED, EXPIRED, or TRIGGERING without progress for `protect.trigger_stall_ms` | Immediate reduce-only MARKET close (BX-DC-07). |
| Mark beyond the trigger, no `ALGO_UPDATE` progress for `protect.backstop.breach_hold_s` | `Guard` backstop, reduce-only close, role `bkp`. It needs the Linux product runtime and venue connectivity, so it supplements the exchange order, never replaces it. |
| Replace or resize a stop | If coexistence is proven (BX-PROBE-06): place the new stop, verify, cancel the old; no gap. Otherwise cancel, place, verify at once; the gap is logged and bounded by `protect.replace.max_gap_ms`; if the place fails, re-place the old stop once, then emergency close. |
| Emergency close | Reduce-only MARKET for `abs(positionAmt)`, role `emg`; exempt from `-1008` and min notional; journaled as a safety exit (EX-16), so a locked, full or corrupt `core.db` does not delay it beyond one `exec.journal.db_timeout_ms` (EX-T01); verify flat; cancel leftovers by id; `NTC.MISSING_PROTECTION` until resolved. |

### 9.5 What the exchange holds when the Linux product runtime is offline

| Asset | Survives | Residual risk |
|---|---|---|
| Stop, take-profit, trailing (algo) | Yes: held by the Algo Service (V BX-ALG-01) | Gap beyond the trigger; rejection at trigger (V BX-ALG-08) |
| Resting entry LIMIT | Until fill or `goodTillDate` (V BX-ORD-02; auto-cancel may be delayed in extreme conditions); GTC is valid one year (V) | It can fill while the Linux product runtime is offline; protected only if an armed stop rests (EX-63), otherwise unprotected for the outage length (9.6, W5). **USER DEPARTURE 2026-10-09 (RD-Q-33, RD-Q-29): resting entries are allowed and the armed stop stays UNPROVEN, so "otherwise" is the case that applies** |
| Armed `closePosition` stop (EX-63) | Held by the Algo Service like any stop (V BX-ALG-01), once EX-PRB-01 shows it is accepted with no position and stays working (**RD-Q-29: EX-PRB-01 is NOT_APPLICABLE, so this row describes what would hold if it were proven; today no armed stop is placed**) | Same as a stop; plus the probe risks of EX-64 (c), (d); the only cover for a fill that happens while the Linux product runtime is down, asleep or logged off |
| Dead-man `countdownCancelAll` | Optional, `deadman.enabled` false; algo scope RV (BX-PROBE-05). **USER DEPARTURE 2026-10-09 (RD-Q-29): BX-PROBE-05 is a demo probe and cannot run (NOT_APPLICABLE), so the switch stays off (RD-Q-31 default: off until the probe passes)** | none if proven safe |

**USER DEPARTURE 2026-10-09 (RD-Q-33, RD-Q-29): there is no gate on resting entries.** The earlier gate read: `exec.entry.resting_allowed` is false in every book (the AI behaves identically everywhere) until EX-PRB-01 (RV table) proves a `closePosition` stop can be accepted with no position without opening exposure and EX-63 is enabled, or the dead-man switch is proven to leave algo orders in place and is enabled; until then entries are MARKET or marketable LIMIT (IOC or FOK), enforced by EX-34 at intake and at dispatch. Both conditions need a demo account and cannot be met, and the user allowed resting entries from the start: `exec.entry.resting_allowed` is true by default, and resting entries use GTD with `exec.entry.gtd_s` (EX-34). The user may set the key false, which restores the IOC and FOK rule.

Residual risk (GL:1.5): exchange-side protection reduces loss risk and does not remove it. The final bound is the isolated margin of the position and the capital the user funded, not any limit the AI authored. The entry-to-stop window of 9.6 is part of that residual risk until the armed stop is proven. **USER DEPARTURE 2026-10-09 (RD-Q-29, RD-Q-33, RD-Q-44): the armed stop cannot be proven without a demo account, so the window stays open; with resting entries allowed it is open for the whole outage length when a resting entry fills while the Linux product runtime is down (W5); the historical RD-Q-44 restriction ("no message leaves the PC to tell the user") is superseded by the mandatory e-mail requirement above.**

### 9.6 Exposure window register (F-13; INV-01, AR-C-01, GO LIVE package)

Statement for GL INV-01, ARCHITECTURE AR-C-01 and the GO LIVE package (EX-65): entry and stop are separate exchange calls. Until the armed stop is proven (EX-PRB-01) and enabled, a leveraged position can exist without any exchange-side protection between the fill and the accepted stop. `protect.verify_deadline_ms` bounds that interval only while `core`, the Linux router runtime and the network run; rows W2 to W5 are not bounded by it. This is a residual risk, stated, not removed.

| ID | Window | Cause | Bound | Closed by an armed stop? | Other cover |
|---|---|---|---|---|---|
| W1 | fill to accepted stop, software alive | call latency | `protect.verify_deadline_ms`, then emergency close | yes, once proven | measure and escalate (9.4) |
| W2 | W1 with `core` crash or kill | process death | Linux service-supervisor restart (`runtime.restart.*`) or the sweep after `protect.watch.emergency_after_s` (EX-66) | yes | protect-first at start; sweep |
| W3 | W1 with router/container shutdown, reboot or service outage | product runtime stops | until the Linux runtime and required dependencies recover; no laptop logon is involved | yes, and it is the only cover | none |
| W4 | W1 with network or exchange outage | no path to the venue | until reconnect | yes | none |
| W5 | resting entry fills while the Linux product runtime is offline | GTC, GTX or GTD entry | outage length | yes | **USER DEPARTURE 2026-10-09 (RD-Q-33):** none while the Linux product runtime is down. While the Linux product runtime runs, ENTRY_GATE_CANCEL (EX-77, GL BK-07) cancels a working entry whose gate closes (restart without GO LIVE, STOP LIVE, battery, an NTC, a loss latch), so only a fill during the outage itself remains (review finding DA-02). The earlier cover, `exec.entry.resting_allowed=false` (EX-34), is no longer the default. `exec.entry.gtd_s` bounds how long the order can fill, not how long the position stays unprotected after it fills |
| W6 | ADD or partial-fill growth under QUANTITY cover | uncovered increment | until the resize (EX-32) | yes: WHOLE_POSITION cover | resize after the fill |
| W7 | stop replacement gap | cancel then place | `protect.replace.max_gap_ms` | not applicable: place-then-cancel when coexistence is proven (BX-PROBE-06) | emergency close |
| W8 | stop exists but ends REJECTED at trigger, or the price gaps through | exchange behaviour (V BX-ALG-02, BX-ALG-08) | none | no | residual risk (GL 1.5), isolated margin bound |

**USER DEPARTURE 2026-10-09 (RD-Q-29, RD-Q-33, RD-Q-44) - register status.** The column "Closed by an armed stop?" says what an armed stop would do if it were proven; with no demo account it cannot be proven (EX-63), so in this build every window W1 to W6 stays open as stated, W5 is opened wider by the user's choice (resting entries allowed), and alert reach follows the current mandatory e-mail requirement above; the RD-Q-44 PC-only restriction is superseded. The GO LIVE package prints the window line OPEN (EX-65).

Proposed ARCHITECTURE row (AR-FM, failure modes): component `ExecEngine`, `core`, Linux router/container runtime; failure: core/container crash, router power loss or restart, or network outage between entry fill and accepted stop (EX 9.6 W2 to W5); detection: missed heartbeat (the stopped/offline runtime cannot send its own alert; independent outage notification remains Phase 17 work); state: position without exchange-side stop; recovery: armed stop when proven (EX-63), otherwise protect-first at the next start and the `ctl watch` sweep (EX-66); no local software cover exists while the Linux product runtime is unavailable.

### 9.7 Dead-core sweep (F-13; RC 6.3)

`ctl` holds no key (D-01), so it cannot protect anything itself. It can start `core --emergency STOP`, which loads the keys, reads the exchange, verifies or places protection and closes what cannot be verified (8.2). A missed heartbeat with positions open is therefore a safety exit, not only a notification.

| ID | Rule |
|---|---|
| EX-66 | Dead-core sweep. `ctl watch` starts `core --emergency STOP` (trigger WATCH) when all hold: the heartbeat is older than `protect.watch.emergency_after_s`; the last heartbeat shows any trade not CLOSED (open, OPENING, PENDING_ENTRY with a working entry order, UNKNOWN), or cannot be read after a non-flat one; no resume grace runs (`protect.watch.resume_grace_s` after a sleep gap of the watch task itself, so a recovering Linux runtime is not swept while `core` runs its own recovery protocol); and the AdminApi does not answer (a hung `core` is ended after `recon.emergency.admin_timeout_s`, RC 6.3; a free lock means `core` is dead). The sweep runs RC 6.2 E1 to E8 for variant STOP, exits HALTED, and `ctl watch` repeats it every `protect.watch.sweep_interval_s` while the heartbeat stays stale and the last known state is non-flat. A sweep over healthy protected positions changes nothing; its cost is entry orders canceled by id and `live_authorized=false`, which a restart sets anyway (D-15). While the last heartbeat is non-flat, Linux service-supervisor restarts continue with a capped backoff instead of stopping after `runtime.restart.count`; every start begins with protect-first, and the restart burst is one stop plus reads per open symbol (12). The sweep is code acting as a system safety exit (D-08), not an AI action and not a human operating action. It cannot help while the Linux product runtime is unavailable (W3). **Current notification requirement:** a sweep raises a Linux product alert subject to mandatory e-mail; Phase 17 FN12 remains OPEN. The former RD-Q-44 PC-only restriction is historical. |

## 10. Exchange adapter interface (M§18, A§30)

| Group | Operations (venue-neutral) |
|---|---|
| Session | `connect`, `close`, `server_time_offset`, `capabilities` (`AdapterCapabilities`: `algo_orders`, `separate_conditional_store`, `close_position_stop`, `preplaced_stop` (UNPROVEN, PROVEN_DEMO, LIVE_OBSERVED_CLEAN, EX-63; **USER DEPARTURE 2026-10-09 (RD-Q-29): PROVEN_DEMO is never set, there is no demo account**), `reduce_only`, `amend`, `trailing`, `order_test`, `dead_man`, `permission_read`, `client_id_rule`) |
| Rules and reads | `symbol_rules`, `leverage_brackets`, `fee_rates`, `positions`, `balances`, `account_config`, `symbol_config`, `api_permissions` (preflight and periodic, 10.1), `get_order`, `open_orders` (both stores, tagged `kind`), `fills`, `amendments` |
| Writes | `submit_venue_order`, `place_protection`, `cancel`, `amend`; each returns a `VenueResult` (`outcome_class`, order snapshot); raw codes stay internal. These are `Adapter` methods that only `ExecEngine` may call (INV-03); `submit_order` is the AI tool of GL 3 and `place_order` is a retired name |
| Events | `events()` yields `AdapterEvent` (order, algo, account, config, permission, margin call, stream state) with normalized ids and times; unknown values kept raw |
| Absent by design | transfers, withdrawals, margin type, position mode, asset mode, leverage above the bracket (INV-14, INV-15); setup operations exist only on the human-confirmed setup path |

Implementations: `BinanceAdapter` (LIVE; SHADOW validation; REST for orders, routed WebSocket paths for streams, V BX-ENV-02; contract tests on demo at start and in CI, BX-DC-18 - **USER DEPARTURE 2026-10-09 (RD-Q-29): NOT_APPLICABLE, there is no demo account; the contract suite runs against `SimExchange` and the loopback fault-injecting server of ARCHITECTURE AR-RV-06 (documented behaviour only, RC 9.2), and no suite runs against the real exchange before real money**); `PaperBroker` (PAPER, SHADOW; in-process, same interface and events); `SimExchange` (SIMULATION, section 11). `BybitAdapter` and spot are designed, not built, and their facts were not researched (RV); `ExecEngine` consults `capabilities` and refuses unsupported actions instead of emulating them.

### 10.1 Permission watch (F12; INV-15, M§56, SC-T13, SC-R04)

The preflight read at GO LIVE is not enough: a key can gain a permission later. `api_permissions()` therefore also runs on a timer. Binance form: `GET /sapi/v1/account/apiRestrictions` on the spot host `https://api.binance.com` (not the `fapi` host), SIGNED USER_DATA, weight 1, response keys `ipRestrict`, `enableWithdrawals`, `enableInternalTransfer`, `permitsUniversalTransfer`, `enableFutures`, `enableSpotAndMarginTrading` and others (V BX-SEC-05). Field semantics and callability by a futures-only key are RV (BX-PROBE-15); the endpoint does not exist on demo (BX-DC-14), so the watch runs on live only; which rate pool the weight counts against is not stated (RV). `canWithdraw` from the futures account is never a substitute (V BX-SEC-06).

| ID | Rule |
|---|---|
| EX-75 | Poll. Every `recon.poll_s.api_permissions` (key requested of RC, 15) the `Adapter` reads `api_permissions()` in the RECON lane of `RateGovernor` and returns a `PermissionSnapshot` (`withdraw_enabled`, `transfer_enabled`, `trading_scope`, `ip_restricted`; raw body internal). The baseline is the snapshot shown in the GO LIVE package (GL 1.4). Each result is compared with the baseline and emitted as `AdapterEvent(kind=PERMISSION)`. |
| EX-76 | Classes and effects. A snapshot with `enableWithdrawals` true, or `enableInternalTransfer` or `permitsUniversalTransfer` true where the baseline is false, is `WITHDRAWAL_PERMISSION`: the `Adapter` raises `NTC.WITHDRAWAL_PERMISSION_DETECTED` (global) and `ACCOUNT_ALERT`; `Sys` sets HALTED and invalidates `live_authorization` (RC 5.2, SC 7.2); entries are blocked; protection, reduce-only and emergency actions continue (RC-10); no position is closed because of the permission alone; it clears only through `ctl resolve` after the permission is removed at the exchange (**USER DEPARTURE 2026-10-09 (RD-Q-19): this used to need the second factor; none exists now, so the human alone clears it, no AI path can; residual: code running as a Linux identity with CORE-vault/admin permissions can reach the local admin API and call `ctl resolve`**). Any other differing field is `PERMISSION_DRIFT`: `ACCOUNT_ALERT`, notification, shown in `get_system_status`, no gate. A failed, unauthorized or incomplete read is `UNKNOWN`: the last result is kept, the poll backs off, a WARN notification follows after `exec.perm.unknown_alert_s`; UNKNOWN is never read as OK and never raises the NTC. If BX-PROBE-15 shows the endpoint is not callable by the trade key, `exec.perm.poll_enabled` is false and the `WITHDRAW` event alarm of INV-15 is the only runtime control; the GO LIVE line then reads "permission check: manual attestation" only if a `user_approval` row names that waiver. BX-PROBE-15 is the only automated check that withdrawals are disabled (SC-T13, SC-RV-02), so without the recorded waiver GO LIVE is refused, and the same holds when BX-PROBE-15 was NOT RUN (fail closed; review finding DA-03). Foreign orders, positions and configuration are RC-O03, O05 and O10, not this watch. |

## 11. Simulated exchange and PAPER realism (M§76)

One `FillModel` serves `PaperBroker`, `SimExchange` and the backtest engine (M§75, LR).

| Element | Model |
|---|---|
| Latency | Submit, ack, event and cancel delays must be sampled from round trips on the target Linux runtime; existing laptop samples are historical and are not router calibration; a cancel in flight can lose the race to a fill |
| Market orders | Walk the maintained local book at the latency-shifted time; beyond visible depth reject (`marketTakeBound`, `PERCENT_PRICE`) or fill with penalty `paper.impact.coefficient` |
| Limit orders | No fill on touch; queue ahead = displayed size at arrival times `paper.queue.ahead_factor`; fills only from prints at or through the price, partial by volume; a crossing GTX is rejected |
| Fees, funding | Rates read from the account when a read key exists, else explicit settings; commission asset recorded; funding charged to positions open at funding timestamps (V BX-FND-03) |
| Partials, rejects | IOC remainder (`er` 2), incomplete market fill (`er` 9) (V BX-LIF-06); filter, min-notional, reduce-only, virtual-margin and status rejects; emulated rate limits |
| Algo orders | Trigger on the `workingType` price, engine order after latency, gap fills at the next available price, REJECTED at trigger when virtual margin is short, `ALGO_UPDATE`-style events |
| Liquidation | Virtual isolated margin with real brackets; the exchange formula is RV (BX-ACC-08), so a conservative approximation is used and labelled |
| Faults, determinism | `paper.fault.*` injects unknown-outcome responses, timeouts after send, duplicate and delayed events at a low rate, so INDETERMINATE paths run continuously; seeded RNG; each fill stores `fill_model_version` |

SHADOW uses real account context (equity, margin, fee tier, brackets) and validates each intent through `BinanceAdapter` (symbol rules; `order/test` for plain orders if its coverage is proven, RV BX-PROBE-18; no test endpoint exists for algo orders, V BX-ORD-10, so protection requests are validated locally); nothing is sent. OBSERVE records a HYPOTHETICAL intent after a Risk dry run (`MODE.RECORDED_ONLY`).

`SimExchange` runs the real Risk, Execution, OMS and Recon code against a scripted agent (M§78) with injected faults: response lost after send; duplicate, reordered or dropped stream events; stale REST; rejection at trigger; clock jump; HTTP 418. Assertions: no duplicate order, no resend, protect first. Demo trading served contract tests only, never fill calibration (BX-DC-20, BX-ENV-05); **USER DEPARTURE 2026-10-09 (RD-Q-29): no demo trading exists, so nothing is tested or calibrated on it, and fills are calibrated only from real fills of the real-money book.** PAPER output is model output, tagged `UNCALIBRATED` until live fills allow the `promo.gate.*.max_slippage_model_error` comparison, and supports no profit claim (M§83).

Additions for 3.1, 9 and 10.1 (requests to RC 9.1, which owns the fault catalogue): switch `preplaced_stop` in {ACCEPTED, REJECTED, EXPIRES_AT_FLAT, OPENS_EXPOSURE, TRIGGER_NOOP}; `DB_FAULT` target `core_db` with a mode that fails only the second write of a dispatch (CP-J4) and target `emergency_journal` (params full, torn, missing, fsync lie, chain break); `FREEZE_PROCESS` (a sleep gap at a named point); `KILL_CORE` at CP-A1, CP-A2 and CP-J1 to CP-J4; scripted `api_permissions` snapshots. `PaperBroker` implements the armed-stop sequence when the switch is on, so the AI sees the same order of events in every book (D-37).

## 12. Rate-limit budget

Pools (V BX-RL-01): orders 1200 per minute and 300 per 10 seconds per account, shared with COIN-M and any other client; IP weight 2400 per minute. Live values come from `exchangeInfo.rateLimits` and `GET /fapi/v1/rateLimit/order`; the `X-MBX-USED-WEIGHT-*` and `X-MBX-ORDER-COUNT-*` headers are tracked (V BX-RL-02).

Costs (V BX-RL-04, BX §4.2): order, algo order and amend 0 weight and one count per order window; cancel, order read, per-symbol store reads 1; `positionRisk` v3, `userTrades`, `account`, `symbolConfig` 5. One entry cycle (entry, order read, stop, two store reads, position read) is 8 weight and 2 order counts; an armed stop moves the stop call before the entry and leaves the count unchanged. The permission poll (10.1) adds weight 1 per poll on the spot host, whose pool is RV. Weight-40 no-symbol forms are never looped.

`RateGovernor` (in `Adapter`) has four lanes: PROTECT (stops, armed stops, reduce-only closes, cancels, protection verification; never throttled locally), EXEC (entries, amends, leverage), RECON (polling, resync), DATA (backfill, snapshots; lowest). The last three together use at most `rate.ip_weight_fraction` and `rate.order_fraction` of the live pools. 429 stops non-essential lanes; 418 stops all and alerts (EX-43). Streams replace polling (V BX-RL-03). The restart burst is one stop plus reads per open symbol.

## 13. Configuration keys (class H, AI reach NEVER; defaults are "proposed default - to be calibrated by evidence")

| Key | Proposed default - to be calibrated by evidence | Note |
|---|---|---|
| `exec.intent.ttl_s`, `.max_revisions` | 60, 3 | GL:2.11 |
| `exec.risk.max_verdict_age_ms`, `exec.report_wait_ms` | 30000, 8000 | the verdict age is the user's APPROVAL-VALIDITY-30S-20261122 (was 15000 by APPROVAL-VALIDITY-15S, first 5000); the wait stays below the shim deadline (`runtime.*`) |
| `exec.http.write_timeout_ms`, `exec.recv_window_ms` | 10000, 5000 | BX-CFG-02 |
| `exec.settle_window_ms`, `exec.indeterminate.recheck_ms`, `.max_wait_s` | 5000, 1000, 60 | BX-CFG-04 |
| `exec.retry.entry_attempts`, `.reduce_only_attempts`, `.backoff_ms`; `exec.resp_type.market_ioc_fok` | 0, 3, [200, 400, 800]; RESULT | BX-CFG-06, BX-CFG-07 |
| `exec.entry.resting_allowed`, `.gtd_s`, `.remainder_policy` | **true (USER DEPARTURE 2026-10-09, RD-Q-33; was false)**, 900, CANCEL_AFTER_FIRST_FILL | GTD must exceed 600 s (V); EX-34 |
| `exec.stop.loosen_policy`, `exec.tp.kind`, `exec.close.method_default`, `.limit_ttl_s` | REFUSE, REDUCE_ONLY_LIMIT, MARKET, 30 | EX-50 |
| `protect.verify_deadline_ms`, `.working_type`, `.price_protect`, `.trigger_stall_ms` | 3000, MARK_PRICE, false, 3000 | BX-CFG-12 |
| `protect.backstop.enabled`, `.breach_hold_s`, `protect.replace.max_gap_ms` | true, 5, 2000 | BX-CFG-12 |
| `rate.ip_weight_fraction`, `rate.order_fraction`; `deadman.enabled`, `.countdown_ms`, `.heartbeat_s` | 0.5, 0.5; false, 120000, 30 | BX-CFG-13, BX-CFG-14; deadman gated |
| `exec.journal.db_timeout_ms`, `.db_retry_s` | 500, 30 | EX-16; the timeout stays far below `protect.verify_deadline_ms` |
| `exec.ejournal.prealloc_mb`, `.spare_files`, `.retain_days` | 16, 1, 90 | EX-15, EX-18; behaviour on a full volume: EX-PRB-02 |
| `protect.preplace.enabled`, `protect.preplace.max_lead_ms` | true (inert until `preplaced_stop` is PROVEN; **RD-Q-29: it cannot be proven without a demo account, so it stays inert**), 2000 | EX-63, EX-64 |
| `protect.watch.emergency_after_s`, `.resume_grace_s`, `.sweep_interval_s` | 120, 60, 300 | EX-66; read by `ctl watch` and mirrored to EC (15) |
| `recon.poll_s.api_permissions` (key requested of RC, 15), `exec.perm.poll_enabled`, `exec.perm.unknown_alert_s` | 900, true, 3600 | EX-75, EX-76; BX-PROBE-15 |
| `paper.latency.*`, `paper.fee.*`, `paper.impact.coefficient`, `paper.queue.ahead_factor`, `paper.fault.rate`, `paper.seed`, `sim.*` | latency must be measured on the target Linux runtime (laptop samples are historical); fees read from the account; no seed for the rest; marked UNCALIBRATED | section 11 |

## 14. Acceptance tests owned by EXECUTION

They run on `SimExchange` with the real `ExecEngine`, `OMS`, `Recon` and `Guard` (11; RC 9.1). Crash points CP-A1, CP-A2, CP-J1 to CP-J4 are defined in section 3 and extend RC's CP-1 to CP-6. A failing test blocks the phase that owns the code (M§84, M§85).

| ID | Injected fault | Expected outcome |
|---|---|---|
| EX-T01 | **Mandatory (F-06).** `DB_FAULT` locked on `core.db`; an open position whose stop is silently removed (`ALGO_FAULT`). Variant A: stop placement works. Variant B: stop placement keeps failing | A: the stop is placed through `EmergencyJournal` (`journal_source=EMERGENCY`) and verified inside `protect.verify_deadline_ms` of virtual time. B: the reduce-only close leaves inside `protect.verify_deadline_ms` of the detection (the fallback costs at most one `exec.journal.db_timeout_ms`), flat verified, leftovers canceled by id. After the lock is released: replay merges, keys unique, no second request in the log, audit chain verifies; entries were refused throughout (INV-20) |
| EX-T02 | `DB_FAULT` full (disk full) with a protection failure. Variant: the human presses CLOSE ALL in the running `core` instead | Safety exits succeed through the preallocated `EmergencyJournal`; the CLOSE_ALL variant sends one reduce-only MARKET close per symbol, largest notional first, flat verified, leftover protection canceled by id (RC 6.2 E5, E7); entries end `NOT_SENT`; after space is freed the journal is replayed and merged |
| EX-T03 | Both sinks fail (`DB_FAULT` on `core.db` and on `emergency_journal`) with an unprotected position; then the process is killed after the close is sent | The reduce-only close dispatches through `VolatileJournal` after the alert (EX-19); entries are refused; at restart the close is adopted by prefix (RC-O02) and no second close is sent |
| EX-T04 | `core.db` write exceeds the timeout, fallback to `EmergencyJournal`, then the database commit lands late (CP-J1). Variant: tx1 commits and tx2 fails (CP-J4), once for a safety exit and once for an entry | One request only; replay yields one row per key; `db.degraded` skips the timeout for the next safety exit. CP-J4: the safety exit is re-recorded in full in `EmergencyJournal` and sent once; the entry ends `NOT_SENT` with its order closed `NOT_SENT` |
| EX-T05 | Torn tail record in `EmergencyJournal`; crash during replay (CP-J2, CP-J3). Variant: a hash-chain break in the middle of a file | The last intact record gives the stage reached; replay resumes from its checkpoint and is idempotent; a `mark_sent` without a result is UNKNOWN and resolved by query; nothing is resent. Chain break: `EJ_CHAIN_BREAK`, HALTED, rows still replayed marked `UNVERIFIED`, and every readable key is in `KEYS` (EX-17) |
| EX-T06 | Static import-graph test; emergency boot with `core.db` absent (RC-FT29) | `ExecEngine.dispatch` reaches neither `Store`, `OMS`, `Gateway`, `Scheduler` nor `Learn`; the close is sent from EC, `Vault`, `Adapter` and `EmergencyJournal` only |
| EX-T07 | Switch `preplaced_stop` ACCEPTED; `KILL_CORE` at CP-A2 right after the fill. Control run with the switch UNPROVEN and the same kill | Armed: the restart finds the stop VERIFIED, no placement request, no interval without protection on the simulated exchange. Control: the interval equals the restart delay and the report records it as W2 (the window is shown, not hidden) |
| EX-T08 | Armed-stop failure matrix: REJECTED; EXPIRES_AT_FLAT; OPENS_EXPOSURE; TRIGGER_NOOP; `KILL_CORE` at CP-A1; entry ABSENT | REJECTED: no entry sent, intent FAILED. EXPIRES_AT_FLAT: capability falls to UNPROVEN, EX-60 path. OPENS_EXPOSURE: reduce-only close, `protect.preplace.enabled` latched false, incident. TRIGGER_NOOP: the entry fills, the join finds the stop missing, EX-60 path. CP-A1: the armed stop is canceled when the entry intent expires. ABSENT: the stop stays until the quarantine releases |
| EX-T09 | `FREEZE_PROCESS` (sleep) between the fill and the stop | Armed: zero time without protection. Unarmed: the window equals the freeze, recorded as W3; the resume protocol is protect-first before the gate reopens |
| EX-T10 | Dead-core sweep: `KILL_CORE` with an open position and the stop removed; variants: inside the resume grace; healthy protected position; hung `core` | After `protect.watch.emergency_after_s` of virtual time the sweep verifies and places the stop or closes; inside the grace no sweep; healthy position unchanged except entry cancels; a hung `core` is ended after `recon.emergency.admin_timeout_s` |
| EX-T11 | **USER DEPARTURE 2026-10-09 (RD-Q-33): this row tests the setting `resting_allowed=false`, which the user may still choose; the default case is EX-T17.** LIMIT entry with GTC, GTX and GTD while `resting_allowed=false`; the key flips between intake and dispatch; IOC, FOK; reduce-only GTC close | Refused at intake with `TOOL.INVALID_ARGUMENT` (path `time_in_force`) and no intent; flipped key: rejected at EX-IT-02 with the same code; IOC, FOK and the reduce-only close accepted; no coercion; identical in every book |
| EX-T12 | `LIMIT_BREACHED` with FLATTEN and a grace; crash while RUNNING; the AI loosens the limit during the grace; `LIMIT_BREACH_CLEARED` before `due`; WIND_DOWN; `core.db` locked | Restart resumes the job with the same dispatch keys, one close per symbol, flat verified, CLEANUP, exit reason ACCOUNT_BREACH; the effective action is unchanged (RK-28); clearing before `due` cancels an ARMED job; WIND_DOWN cancels entries and restricts the book to reduce-only tools without a Guard close; a locked database changes nothing but the sink; PAPER and SHADOW behave the same |
| EX-T13 | `STAGE_DEMOTED` for version A with MANAGE_ONLY and with FLATTEN_AFTER; version B holds an open trade; A's trade closes early in one run; A is promoted back in another | MANAGE_ONLY creates no job; FLATTEN_AFTER closes A's open trades at `due` with exit reason STAGE_DEMOTION and leaves B untouched; an early close ends the job; promotion back cancels it |
| EX-T14 | Scripted `api_permissions`: `enableWithdrawals` true; a drift in `enableSpotAndMarginTrading`; read errors; endpoint not callable | WITHDRAWAL_PERMISSION: NTC raised, HALTED, `live_authorization` invalid, protection and reduce-only dispatch continue, `ctl resolve` clears after removal. DRIFT: alert only. UNKNOWN: last result kept, WARN after `exec.perm.unknown_alert_s`, no gate. Not callable: poll disabled and the GO LIVE line reads manual attestation |
| EX-T15 | Static: symbols and docs | No symbol named `place_order` in the adapter interface; the write method is `submit_venue_order`; no module besides `ExecEngine` calls an `Adapter` write method (INV-03) |
| EX-T16 | `DB_FAULT` locked on `core.db` with working entry orders and an open protected position; STOP LIVE, then a `WIND_DOWN` breach job; an AI `cancel_order` and an AI `close_position` in the same run | The entry cancels of STOP LIVE and WIND_DOWN leave through `EmergencyJournal` (purpose CANCEL_ENTRY, `safety_exit` set by `Sys` or `Guard`); the AI-requested cancel and close end `NOT_SENT` (EX-16, Q-EX-08) because the AI path has no flag and no fallback; the protected position is untouched; replay merges one row per key |
| EX-T17 | **USER DEPARTURE 2026-10-09 (RD-Q-33, RD-Q-29), default setting `resting_allowed=true`.** LIMIT ENTER with GTC, with GTX, and with IOC and FOK; `preplaced_stop` UNPROVEN (the only value reachable); `FREEZE_PROCESS` (a sleep gap) after a resting entry is accepted and before it fills, then the entry fills during the gap; the entry-protection window line is read from the package builder; same run in PAPER and SHADOW | GTC and GTX are accepted and sent as GTD with `exec.entry.gtd_s`, the mapping is in `result.adjustments[]`, IOC and FOK are unchanged; no armed stop is placed; during the gap the position has no stop and the report records W5 with the gap length (the window is shown, not hidden); at resume protect-first places and verifies the stop before the gate reopens; the line reads OPEN; PAPER and SHADOW behave identically (D-37); the same run with the key false refuses GTC and GTX as in EX-T11 |
| EX-T18 | **Review finding DA-02 (2026-10-09), GL BK-07, default setting `resting_allowed=true`.** Each run starts with a resting LIMIT ENTER that was accepted and is working at the exchange, then: (a) `FREEZE_PROCESS` and a `core` restart, so the order is adopted by RC-O01 with `live_authorized=false`; (b) the AC adapter is removed (`NTC.POWER_ON_BATTERY`); (c) a daily-loss latch begins with breach action BLOCK_ONLY; (d) `NTC.STALE_MARKET_DATA` covers its symbol; (e) STOP LIVE; (f) the cancel returns an unknown outcome; (g) a partial fill lands between the trigger and the cancel | In (a) to (e) the order is cancelled by id (purpose CANCEL_ENTRY) before any new entry can be dispatched and nothing fills afterwards; the cancel is journaled as a safety exit and works with the entry gate closed; in (a) the order is adopted and its earlier fills resolved first, a fill found at adoption is protected first, then the order is cancelled; in (f) the outcome is resolved by query and the order is not resent; in (g) the filled part is protected first (verified within `protect.verify_deadline_ms`) and only the remainder is cancelled; PAPER and SHADOW behave identically (D-37); with `resting_allowed=false` there is no working entry to cancel |

EX-T07, EX-T08 and EX-T09 are the simulator-based gate that replaces EX-PRB-01 for the software (USER DEPARTURE 2026-10-09, RD-Q-29): they show that the code is correct under every variant of the `preplaced_stop` switch and say nothing about what the real exchange accepts. The demo-based probes of the RV table are NOT_APPLICABLE and are not replaced by any test.

## 15. Requirements on other documents

This document edits only itself (and the GL entries listed in the return of this revision). The items below are what the owners of the other documents must carry, so that ids and numbers agree. Status was read from the other documents on 2026-10-09.

| ID | Document | Requirement | Status | Finding |
|---|---|---|---|---|
| EX-R01 | GLOSSARY | INV-01 and GO LIVE package wording (window), 1.5 item 4, `Guard` definition, ExitReason `ACCOUNT_BREACH` and `STAGE_DEMOTION`, `STAGE_DEMOTED`, `LIMIT_BREACHED` and `LIMIT_BREACH_CLEARED` payload fields and consumers, origins `BREACH` and `DEMOTION`, roles `brc` and `dmt`. `EmergencyJournal` is in 2.2 (owner SECURITY) with audit-only wording: it should add that its rows also carry the dispatch records of EX-15 (AR-DB-01 already says so). The types `JournalSink`, `DbJournal` and `VolatileJournal` are EXECUTION-internal and not in 2.2: the lead architect decides whether to list them | Present in GL, except the last two points (open) | F12, F-13, F-06 |
| EX-R02 | ARCHITECTURE | AR-C-01 states the entry-to-stop window (statement in 9.6); the AR-FM row; the INV-20 exemption for safety exits names `EmergencyJournal` as the sink (SC-R05); `AuditFallback` is an alias (AR-S-26) | Adopted (AR-C-01, AR-FM-16, AR-DB-01, AR-S-26) | F-13, F-06 |
| EX-R03 | RECONCILIATION | RC-14: the dependency is `ExecEngine.dispatch` over `JournalSink` and the read side of EC, not the whole `ExecEngine`; RC-C01 EC subset adds `protect.watch.*`, `protect.working_type` and `protect.price_protect` (emergency boot places a stop in E5 and needs them); RC-U04 exempt set is every Guard-originated reduce-only close and entry cancel (STOP, BACKSTOP, EMERGENCY, BREACH, DEMOTION, the outage close); RC-P06 exempts an armed stop with a live entry intent; poll table adds `recon.poll_s.api_permissions` (900, "proposed default - to be calibrated by evidence"); RC-R03 lists Guard job rows and unmerged `EmergencyJournal` files; 9.1 adds the faults and crash points of section 11 and RC-FT23 cites EX-T01 | Open (RC-14, RC-U04 and the poll table still read as before) | F-06, F-13, F12 |
| EX-R04 | DEPLOYMENT_DESKTOP | 8.1: the heartbeat carries the count of trades not CLOSED and the time protection was last VERIFIED; `ctl watch` follows EX-66 (start `core --emergency STOP`, repeat the sweep); Linux service-supervisor restarts continue with capped backoff while the last heartbeat is non-flat, instead of stopping after `runtime.restart.count`; the System page shows the entry-protection window line (EX-65) | Open (8.1 still stops after `runtime.restart.count` and only notifies) | F-13 |
| EX-R05 | TOOLS | Rule TL-V9 for EX-34 (`TOOL.INVALID_ARGUMENT`, path `time_in_force`); `get_system_status` reports whether resting entries are allowed | Adopted (TL-V9, TL-13 `order_policy`) | F-13 |
| EX-R06 | SECURITY | SC 9.2 row kinds INTENT, DISPATCH, OUTCOME, STEP, STATE carry the dispatch payload of EX-15 and tolerate a preallocated zero tail; SC-R04 is met by 8.2, EX-73, EX-66 and 10.1; the GO LIVE package carries the permission baseline (EX-75) and the window line (EX-65) | SC-D05 adopted the single `EmergencyJournal`; the rest is open | F-06, F12, F-13 |
| EX-R07 | RISK_PORTFOLIO | `LIMIT_BREACHED` payload: `book`, `limit_key`, `limit_set_version`, effective `account_breach_action` and `breach_grace_s` (GL 2.10 already lists them); `LIMIT_BREACH_CLEARED` semantics; the WIND_DOWN restriction is `MODE.WIND_DOWN_REDUCE_ONLY` scoped to the book; RK-17 names the origins BREACH and DEMOTION next to EMERGENCY and BACKSTOP as orders that do not call `evaluate` | Open | F12 |
| EX-R08 | LEARNING_RESEARCH | `STAGE_DEMOTED` payload: `strategy_version_id`, `book`, `open_positions_policy`, `flatten_after_s` (GL 2.10 already lists them); execution of FLATTEN_AFTER is EX-72 | Open (LR-28 names no payload) | F12 |
| EX-R09 | TOOLS | **USER DEPARTURE 2026-10-09 (RD-Q-33):** TL-V9 (resting entries refused) applies only while `exec.entry.resting_allowed` is false, which is no longer the default; `get_system_status` `order_policy` reports the new default; the GTC and GTX to GTD mapping in `result.adjustments[]` (TL-V4) is the normal path | Open (written 2026-10-09 against the answers) | RD-Q-33 |
| EX-R10 | GLOSSARY, SECURITY | **USER DEPARTURE 2026-10-09 (RD-Q-29, RD-Q-19, RD-Q-17/18/19 resolution):** `preplaced_stop` value PROVEN_DEMO is unreachable (no demo account) and the INV-01 and GO LIVE window line reads OPEN; the GO LIVE package lines "real money from the first run, no staged allocation, code never ran against a real exchange" and "isolation level L1: code running as a Linux identity with CORE-vault/admin permissions can read the exchange trade key and can call GO LIVE; no second factor"; every "needs the second factor" that EX-64 (c), EX-76 and RC 6.1 used to cite for `ctl resolve` or a class H re-enable now reads "the human alone" | Open | RD-Q-29, RD-Q-19 |
| EX-R11 | README, ARCHITECTURE | **USER DEPARTURE 2026-10-09 (RD-Q-29):** the Phase 2 and Phase 5 exit gates list EX-PRB-01 on demo and BX-PROBE-02, 03, 04, 06, 09, 10, 11, 13 (README roadmap row 5, BX contract probes of Phase 2); they cannot pass as written without a demo account. This document marks its own items NOT_APPLICABLE or simulator-based (Amendments); the gate rows are theirs to re-express | CLOSED 2026-10-09: README section 6 and ARCHITECTURE AR-P-02, AR-P-05 re-express the gates (PROPOSED when written, review finding DA-03; DECIDED 2026-10-09 when the user accepted README RD-Q-53) | RD-Q-29 |
| EX-R12 | LEARNING_RESEARCH, GLOSSARY | **USER DEPARTURE 2026-10-09 (RD-Q-29 clarification):** no staged allocation. EX-RV-07 no longer waits for CONTROLLED_LIVE fills (it reads "real fills of the real-money book"); whether the LAB, OBSERVE, PAPER and SHADOW rungs still precede a version's first LIVE entry is owned there, not here (EX-04 only lists the books); UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49) | Open | RD-Q-29 |

## Spec coverage

| M§ | A§ | Section |
|---|---|---|
| 18 | 30 | 10, 10.1, 5.1, EX-04 |
| 19 | | 2, 4 |
| 21 | | 3, 3.1 (EX-10..EX-19), 14 (EX-T01..EX-T05, EX-T16) |
| 24 | 18 | 9 (EX-60..EX-66, 9.6, 9.7) |
| 25 (enforcement side: breach action by `Guard`) | 20 | 8.1 (EX-70, EX-71) |
| 26 (execution side) | | EX-12, EX-52 |
| 28, 52 (demotion flatten, no live gambling) | 27, 28 | 8.1 (EX-72) |
| 58 | 13 | 1, 10 |
| 76 | | 11 |
| 20 (RC owns) | 14, 16 | EX-02, 4 (evidence rules), 6 |
| | 15 (schema in TOOLS.md) | EX-02, 5.3 |
| | 17 | 6 |
| 22, 23 (AG owns) | 12, 37 | 8 |
| 53, 54 | 21, 42 | EX-04, 8 (system events), 8.2 (EX-73) |
| 55 (fail-safe on storage failure) | 41 | 3.1 (EX-16, EX-19) |
| 56 (permission watch; secrets stay in `Vault`) | 31, 32 | 10.1 (EX-75, EX-76) |
| 64 (audit row of a safety exit; SECURITY owns the log) | 44 | 3.1 (EX-15, EX-18) |
| 65 (execution side of crash recovery) | 16 | 3 (crash table), 3.1 (EX-18), 9.7 (EX-66) |
| 66 (execution side of internet interruption) | 16 | 6, 9.6 (W4), EX-43, EX-44 |
| 77 (GO LIVE package: protection-window line) | 21 | 9.6 (EX-65) |

## Assumptions and REQUIRES_VERIFICATION

Assumptions: one-way, single-asset, isolated margin (D-27, BX-DC-13); REST for orders in v1.

**USER DEPARTURE 2026-10-09 (RD-Q-29): there is no Binance demo account anywhere.** Every probe below that places, fills, cancels or triggers orders, stages positions or tests algo behaviour (BX-PROBE-02, 04, 05, 06, 07, 08, 09, 10, 11, 13, 17, and EX-PRB-01) was a demo probe. It is NOT_APPLICABLE, and its item is not closed. The item stays REQUIRES_VERIFICATION in real-money operation, where the conservative branch written for it is the one in force (EX-X01). The simulator runs each affected scenario under every variant of its switch (RC-A01); that gates the software and does not establish what the exchange does. Unchanged because they place no order and need no demo: BX-PROBE-15 (live read-only, EX-RV-09) and EX-PRB-02 (local disk test). Decided by EXECUTION as owner on 2026-10-09 (review finding DA-08), to be copied unchanged by ARCHITECTURE AR-DEMO-02, README section 6, TOOLS RV-TL-06, GL G-RV-03 and SECURITY SC-C5: BX-PROBE-16 is split, the `-1021` clock handling is a SIM case and "whether `-5028` guarantees no order" needs an order, so that half is NOT_APPLICABLE. BX-PROBE-18 (`order/test` coverage) creates no order, so the missing demo account does not exclude it, but it needs the trade key, which Step 1b and Phase 2 do not handle. It is not a gate (no phase exit key names it) and it is optional: it runs at the earliest in Phase 13, after the user has entered the trade key and the transport spy of AR-P-13 shows that the one request is exactly `POST /fapi/v1/order/test`; until it has run, `order/test` coverage is UNPROVEN and SHADOW validation rests on the local filter checks (BX-DC-17). LIVE_OBSERVED_CLEAN is a reserved value that no code path sets in v1 (EX-64 (d), EX-RV-06).

| ID | Item | Closes by |
|---|---|---|
| EX-RV-01 | Client id reuse scope (the design never reuses) | BX-PROBE-02: NOT_APPLICABLE (RD-Q-29); nothing depends on it because the design never reuses an id |
| EX-RV-02 | `closePosition` parameters (cover mode); coexistence of stop, take-profit, trailing (replace order) | BX-PROBE-07, 06: NOT_APPLICABLE (RD-Q-29); `close_position_stop` stays unproven (QUANTITY cover, EX-61) and coexistence unproven (cancel-then-place with a bounded gap, 9.4) |
| EX-RV-03 | Overlap of `openOrders` and `openAlgoOrders`; `allOpenOrders` scope | BX-PROBE-04: NOT_APPLICABLE (RD-Q-29); dedupe by `(kind, id)` stays and `allOpenOrders` is never used (7) |
| EX-RV-04 | Per-type algo parameters, `GTE_GTC`, trailing unit, `algoStatus` set, trigger-path ids and event order | BX-PROBE-08, 09, 10: NOT_APPLICABLE (RD-Q-29); an unknown value is UNKNOWN and never success (EX-OT-14); consequence for the first stop: EX-X01 |
| EX-RV-05 | Status of partial MARKET fills; stream `n`; `order/test` coverage; leverage versus resting algo orders; dead-man availability | BX-PROBE-11, 13, 17, 05: NOT_APPLICABLE (RD-Q-29); logic uses executed quantity and terminal evidence, commission comes from `userTrades`, the dead-man switch stays off. BX-PROBE-18 (`order/test`): accepted as a no-effect, optional probe that is not a gate and needs the trade key, so it does not run in Step 1b or Phase 2 (preface; review finding DA-08) |
| EX-RV-06 | Armed stop (EX-63): whether a `closePosition` stop is accepted with no position; stays working and is not `EXPIRED` because no position exists (V BX-ALG-08 `GTE_GTC` wording; whether `GTE_GTC` can be requested and applies is RV, BX-ALG-15); cannot open or flip exposure at rest or at trigger; covers a position opened afterwards; what happens when the trigger is crossed with no position (TRIGGER_NOOP); whether leverage can be set and `marginType` is unaffected while it rests (BX-PROBE-17); demo and live behave alike (live probing is unsafe; LIVE_OBSERVED_CLEAN is reserved and no code path sets it in v1, review finding DA-08) | **USER DEPARTURE 2026-10-09 (RD-Q-29): NOT_APPLICABLE, no demo account; `preplaced_stop` stays UNPROVEN.** Original plan, not executed: EX-PRB-01 (new): on a flat demo symbol place one, record accept or reject, wait `protect.preplace.max_lead_ms` and a longer hold, read the algo order, open a small position, force a trigger with and without a position, confirm nothing opens |
| EX-RV-07 | Fill-model parameters are heuristics; timeouts and retry counts are proposals; Bybit and spot capabilities are not researched | **USER DEPARTURE 2026-10-09 (RD-Q-29 clarification): real fills of the real-money book from the first run (there is no CONTROLLED_LIVE tier); contract tests against the real exchange are NOT_APPLICABLE** |
| EX-RV-08 | **Historical Windows storage target (retired).** Current durability/flush and filesystem behavior must be proved on the actual Linux router storage; NTFS/FlushFileBuffers/VHD/laptop observations below are historical only, with no transferred Linux pass.  `EmergencyJournal` durability on this PC: whether `FlushFileBuffers` is honest on this SSD (V runtime.md DB-10: consumer storage may misreport sync); appends into a zero-filled preallocated file on a full NTFS volume; torn-write behaviour after a forced power cut | EX-PRB-02 (new): small quota volume or VHD, fill it, append, kill the process, read back; measure latency only to set `exec.journal.db_timeout_ms`, not as a performance claim |
| EX-RV-09 | `apiRestrictions` callable by a futures-only key, field semantics, rate pool of the spot host | BX-PROBE-15 and a pool check on the weight headers of the spot host |
| EX-RV-10 | `ctl watch` must be able to start `core --emergency STOP` through the Linux service supervisor with the authorized Linux vault/key intake, and the heartbeat can carry non-flat state | G-RV-08, RC-A04, VP-12 |
| EX-RV-11 | Assumption: the SC 9.2 row shape (`ej_seq`, `kind`, `prev_hash`, `row_hash`, canonical payload) carries the dispatch payload of EX-15 without a second file, one row per `reserve`, `mark_sent` and `note`; the hash chain tolerates a preallocated zero tail and a file adopted from the spares; `AuditFallback` is retired (SC-D05, AR-S-26) | SECURITY owner confirms (EX-R06); EX-PRB-02 for the tail behaviour |
| EX-RV-12 | Assumption: a safety exit may use `STOP_LOSS_HIT` as exit reason for BACKSTOP (8.1) and WIND_DOWN needs no new exit reason; `RiskEngine` returns the effective (RK-28) `account_breach_action` and `breach_grace_s` on request | RISK_PORTFOLIO and GL owners confirm |

## Open questions for the user

**Status 2026-10-09 (`spec/readme-answers.md`).** Q-EX-02 is answered by RD-Q-33: resting entries are allowed from the start (the row below keeps the original question and default). Q-EX-07 keeps its recommended default for the "mandatory once proven" half, which is moot while `preplaced_stop` is UNPROVEN (RD-Q-29: no demo, so it cannot be proven). Q-EX-01 (RD-Q-15), Q-EX-03 (RD-Q-32), Q-EX-04 and Q-EX-08 (RD-Q-12), Q-EX-05 and Q-EX-06 (RD-Q-34) take their recommended default ("ALL OTHER RD-Q").

| ID | Question | Recommended default |
|---|---|---|
| Q-EX-01 | GL:3 lets the Risk Engine evaluate a stop loosening through `modify_protection`; this document refuses it by default (EX-50). Which applies? | Refuse: a stop only tightens |
| Q-EX-02 | Allow resting limit entries, which can fill while the Linux product runtime is offline before a stop exists (9.5)? | ANSWERED 2026-10-09 (RD-Q-33): yes, from the start; the original default follows and is SUPERSEDED: No until EX-PRB-01 or the dead-man probe passes; then decide again with W5 (9.6) in view. MARKET, IOC and FOK entries only; GTC and GTX are refused (EX-34) |
| Q-EX-03 | BNB fee discount on or off (BX-DC-21)? | Keep your account setting; the system records the commission asset and converts |
| Q-EX-04 | If both `core.db` and `EmergencyJournal` fail, may a reduce-only or protective safety exit still dispatch with an in-memory journal (EX-19)? It is a recorded exception to the durability wording of INV-07 | Yes, for reduce-only and protective orders only; entries and everything else are refused; reconciliation adopts the order after a crash (RC-O02) |
| Q-EX-05 | May `ctl watch` start `core --emergency STOP` on a stale heartbeat with positions open (EX-66)? It can cancel working entry orders on a false alarm and never closes a verified-protected position | Yes: a leveraged position with no software watching is worse than a canceled entry |
| Q-EX-06 | Historical desktop wording used Task Scheduler; under the Linux amendment, while positions are open, should the Linux service supervisor keep restarting `core` after `runtime.restart.count` (capped backoff, protect-first at every start)? | Yes; the restart burst is one stop plus reads per open symbol |
| Q-EX-07 | Once the armed stop is proven on demo, make it mandatory for every entry (no armed stop, no entry), or best effort? | MOOT 2026-10-09 (RD-Q-29: no demo, so the armed stop is never proven and never mandatory); the original default follows: Mandatory (EX-63, EX-64 a); it only runs when `preplaced_stop` is PROVEN and `protect.preplace.enabled` is true |
| Q-EX-08 | Should AI-requested reduce-only closes also fall back to `EmergencyJournal` when `core.db` is down (RC-10 lists reduce-only closes as possible with audit unwritable; SC-D05 exempts only STOP LIVE, EMERGENCY and `Guard` actions)? | No: the AI path needs the database anyway (decision log, tool-call log) and `Guard` plus the human carry the exits |

## Amendments 2026-10-09 (historical record)

The dated answers and review notes below preserve their original historical wording. The RD-Q-44 PC-only notification restriction is superseded by the mandatory e-mail decision above. References here to a PC, lid close, logoff or desktop keep-awake describe the former runtime target, not a dependency of the Linux product. These records do not establish Linux implementation, router deployment or e-mail delivery.

Source: `spec/readme-answers.md` (the user's answers of 2026-10-09). This is alignment, not redesign: each changed passage carries the label USER DEPARTURE 2026-10-09 and the answer id; nothing the user did not change was loosened.

| Answer id | Section changed | Change |
|---|---|---|
| RD-Q-33 | EX-34 (5.2), 5.1 LIMIT row, 9.5 (asset table, gate paragraph, residual paragraph), 9.6 (W5 row, register status), 13 (`exec.entry.resting_allowed`), 14 (EX-T11 relabelled, EX-T17 added), 15 (EX-R09), Open questions | Resting limit entries are allowed from the start: the key defaults to true, GTC and GTX are sent as GTD with `exec.entry.gtd_s`, the gate on EX-PRB-01 or the dead-man switch is dropped, and the fill-while-offline window (W5) is stated as open. The user may still set the key false |
| RD-Q-29 and clarification | EX-60, EX-63, EX-64 (d), EX-65, new EX-X01, 10 (contract tests), 11 (demo sentence), 9.5 (armed-stop and dead-man rows), 9.6 register, 13 (`protect.preplace.enabled`), 14 (note after EX-T17), 15 (EX-R10 to EX-R12), RV table (preface, EX-RV-01 to EX-RV-07), Open questions (Q-EX-07) | No demo account anywhere. EX-PRB-01 and every order-placing BX probe are NOT_APPLICABLE; `preplaced_stop` stays UNPROVEN, so the entry-protection window is stated OPEN and PROVEN_DEMO is unreachable. The simulator-based gate that remains is EX-T07, EX-T08, EX-T09 (software only). Contract tests on demo are replaced by `SimExchange` and the loopback server. Real money from the first run: EX-X01 states that the first stop, cancel and stream handling meet the real exchange on a real position |
| RD-Q-19 and RD-Q-17/18/19 resolution | EX-01, EX-64 (c), EX-76 | No second factor anywhere; GO LIVE at L1. A class H re-enable of the armed stop and `ctl resolve` after a withdrawal-permission halt need the human alone; EX-01 states that INV-03 binds this software and not the machine at L1 |
| RD-Q-14 | 8 (AI_NONE row) | Default adopted: HOLD_PROTECTED with a local alert on the first missed management cycle; FLATTEN_AFTER optional |
| RD-Q-44 | Scope (new notification-reach paragraph), 9.5 residual, 9.6 register, EX-66 | Every alert is local to the PC; a user away from the PC is not told; silence is never evidence of health |
| RD-Q-33 (Step 1b configuration registry) | 13 (all keys) | The Step 1b registry (`trader.config.keys`) holds none of the keys of section 13: each is refused as unknown until its phase registers it. They are listed with owner phase, default and source id in `trader.config.deferred.DEFERRED_KEYS` and in `docs/evidence/step-1b/config-deferred-keys-and-bounds.md`. The row for `exec.entry.resting_allowed` carries the default **true** (RD-Q-33); a test fails if the key is registered with another default or its row is deleted without registering it |
| Review DA-02 (2026-10-09; RD-Q-13 and RD-Q-42 unchanged by the user) | EX-34, 8 (job table: ENTRY_GATE_CANCEL; EX-71; new EX-77; event table), 9.6 (W5), 14 (new EX-T18), this section (open item 2 closed) | A working entry order is cancelled by id whenever its entry gate closes: restart without GO LIVE, STOP LIVE, battery or any NTC covering the symbol, a loss latch of any breach action, HALTED, EMERGENCY (GL BK-07). The user's accepted exposure remains only for a fill while the Linux product runtime is down (W5) |
| Review DA-03 (2026-10-09) | EX-76 | The "manual attestation" fallback for the permission check needs a `user_approval` row naming the waiver; otherwise GO LIVE is refused |
| Review DA-05 (2026-10-09) | this section ("Kept as non-negotiables") | The rule of EX-60 is kept; its guarantee is weakened for offline fills and an unprovable armed stop, and is no longer listed as unchanged |
| Review DA-07 (2026-10-09) | open items 2, 4, 5; Q-EX-02, Q-EX-07; EX-R11, EX-R12 | Stale notes marked CLOSED, SUPERSEDED, MOOT or UNDECIDED-FIRST-LIVE; nothing deleted |
| Review DA-08 (2026-10-09) | RV preface, EX-RV-05, EX-RV-06, EX-64 (d) | BX-PROBE-16 split (SIM plus NOT_APPLICABLE), BX-PROBE-18 a no-effect optional probe that is not a gate, LIVE_OBSERVED_CLEAN a reserved value no v1 code path sets |
| RD-Q-53 (ANSWERED 2026-10-09, Step 1b closing answers: accepted) | EX-R11, open item 5 | "PROPOSED until README RD-Q-53" becomes "DECIDED 2026-10-09". The classification of this document stands as written (EX-PRB-01 and the order-placing probes NOT_APPLICABLE; BX-PROBE-14 and BX-PROBE-15 live read-only probes whose answer is recorded, a waiver needing a `user_approval` row, EX-76; BX-PROBE-16 split; BX-PROBE-18 optional). The facts the NOT_APPLICABLE items would have shown (armed stop, dead-man switch, client id reuse, algo order lifecycle, partial-fill statuses) stay UNPROVEN and are listed in the GO LIVE package (line 7 of GL 1.4 and SECURITY 7.2); EX-65 still prints the window as OPEN. No EX id, key or test changed |

Reviewed, no change needed: RD-Q-03 (the software live lock is not touched here), RD-Q-06 and RD-Q-10, RD-Q-21 to RD-Q-25, RD-Q-28, RD-Q-36, RD-Q-37, RD-Q-40, RD-Q-42 (W3 already counts a lid close or sleep as an outage; the keep-awake rule is DEPLOYMENT_DESKTOP's). Kept as non-negotiables: the RULE of EX-60 (a stop within the deadline, protect-first, emergency reduce-only close on failure), whose guarantee the user's departures weaken for fills while the Linux product runtime is offline (RD-Q-33) and while no armed stop can be proven (RD-Q-29), EX 9.6 W5 (review finding DA-05), journal-first dispatch with no resend (EX-12, EX-13, EX-40), reduce-only emergency actions (INV-04), withdrawals and transfers absent (INV-15, 10.1), STOP LIVE and the emergency kill, the GTD expiry of resting entries.

New residual risks stated by this amendment: resting entries can fill with no stop while the Linux product runtime is offline (EX-34, W5); the armed stop is unprovable, so the window stays open (EX-63, EX-65); the first contact with the real exchange is on a real position (EX-X01); code running as a Linux identity with CORE-vault/admin permissions can place orders outside `ExecEngine` and call `ctl resolve` (EX-01, EX-76); no message reaches the user off the PC.

Not decided by the answers (left open, not decided here):

1. How `preplaced_stop` could ever become PROVEN without a demo account (a supervised live first use, or never). Until decided it stays UNPROVEN.
2. CLOSED 2026-10-09 (review finding DA-02, fail closed): a loss latch of any breach action (BLOCK_ONLY included), a no-trade condition, `live_authorized=false` after a restart, STOP LIVE, HALTED and EMERGENCY cancel a working entry by id (GL BK-07, ENTRY_GATE_CANCEL EX-77, test EX-T18). It was written here as an open item although RD-Q-13 and RD-Q-42, which the user did not change, already settle it.
3. Which confirmation, if any, replaces the second factor for `ctl resolve` and a class H re-enable (the answers say only that GO LIVE is the typed phrase).
4. UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): whether the OBSERVE, PAPER and SHADOW rungs still precede a version's first LIVE entry (EX-04 lists the books only).
5. CLOSED 2026-10-09: the Phase 2 and Phase 5 exit gates are re-expressed in ARCHITECTURE AR-P-02, AR-P-05, AR-DEMO-01, AR-DEMO-02 and README section 6; they were PROPOSED until the user answered README RD-Q-53 and are DECIDED since 2026-10-09 (the user accepted; `spec/readme-answers.md`, closing answers), and the content of both gates changed (review finding DA-03). EX-R11 is answered by that text. Item 1 above is unchanged by the answer: the armed stop stays UNPROVEN, the window stays OPEN, and the user did not decide whether a supervised live first use may ever prove it.

