# P5-P2: FakeBinance wire facts and the RC-FT / EX-T outcome tables

Draft data for P5 PLAN task E6 (`tests/contract/venue/wire_facts.py`, `test_fake_fidelity.py`) and for
the E11-E16 / E19 campaigns (`tests/sim/test_campaign_rc.py`, `test_campaign_ex.py`). ROADMAP item P5-P2;
P5 PLAN section 16 "P2" (PLAN.md line 1983), E6 (line 1239), E19 (line 1679). No-gate scratch work: no
tracked file, no network, no key. `sources.json` records the PLAN.md sha256 and the time of the build.

Location: the plan names `.cache/p5-design/tables/` (in the shared cache, which sync mirrors); this run
was assigned `<worktree>/.cache/p5-design-work/tables/` (this folder), which sync does not mirror and which
goes away with the worktree. **The lead should move the folder to `CACHE:p5-design/tables/` before E6.**
Nothing in it depends on where it sits: both scripts find the shared cache by searching upward for the
first directory that holds `p5-design/PLAN.md` (directly or in its `.cache`), and take REPO as that
cache's parent, the checkout that holds it (`C:/Users/NSDAA/CRYPTO` on the laptop). Tested from here and
from a copy laid out as `<CRYPTO>/.cache/p5-design/tables/` (see "Last run"). `--cache=DIR` and
`--repo=DIR` override both.

## Files

| File | What |
|---|---|
| `wire_facts.json` | the FakeBinance rows (BX id, request, state, expected answer), the switch table, the fault plan, the request-log schema, the tokens, the F-01..F-07 killers |
| `rc_ft.json` | RC-FT01..RC-FT31: gate, owner tasks, injected faults, variants, expected outcomes as single assertions, keys with plan values, linked wire rows, amendments, void parts, open items |
| `ex_t.json` | EX-T01..EX-T18, same shape |
| `sources.json` | the roots found, sha256 and line count of every cited file, the official pages (S-ids) with URLs |
| `build_tables.py`, `rows_wire.py`, `rows_rc.py`, `rows_ex.py`, `scen.py` | the row data and the builder (finds every line by its anchor text, checks consistency, writes the JSON and the generated blocks of this README) |
| `check_tables.py` | independent checker (shares no code with the builder) |

Rebuild and check (both with `-I`, no write outside this folder):

```
C:/Python314/python.exe -I build_tables.py          # or --check-only
C:/Python314/python.exe -I check_tables.py
```

Last run: see the end of this file.

## Citations

Every citation is `{"file": "<ROOT>:<path>", "line": N, "anchor": "<exact text on line N>"}` (roots as
above). Every row cites:

- the P5 plan (`CACHE:p5-design/PLAN.md`) by line;
- an official source: an S-id of `sources.json` (S1..S18 as in `docs/research/binance.md` 0.1; CM-ERR,
  CM-GI, CM-UDS for the COIN-M pages; STP-FAQ; LIVE-2026-10-15 for the investigator's public GETs) with the
  line of the local capture under `CACHE:p5-design/binance-orders/` (pages captured 2026-10-15), or, when the
  page was not captured, the BX row of `docs/research/binance.md` that read it.

`binance-orders/notes.md` is the investigator's summary file. A line of it is credited to the page its
section summarises: Change log S4, CM-UM notice S9, General info S1, WS API S15, user data streams S5,
trade endpoints S11, LIVE public GETs LIVE-2026-10-15, "Other docs" BN-OTHER (STP FAQ, USD-M endpoint
pages, the Delivery/Liquidation/Rate-limit/Quant-rules FAQs). A citation marked `"dapi": true` is a
joint-page line that is COIN-M evidence (a change-log entry naming `/dapi`, a LIVE dapi measurement).

Error-code rows also carry the code's name and message text read from the capture (`expect.code_doc`), so
the fake can answer with the page's own message.

Line numbers hold for the PLAN sha256 in `sources.json`. The lead appends amendments at the end of
PLAN.md, which does not move them; if a middle edit does, `check_tables.py` says which citation moved and
`build_tables.py` re-finds it by its anchor.

## wire_facts.json

Row fields: `id`, `group`, `venue`, `basis`, `dapi_half`, `title`, `bx` (with each BX row's V/RV status),
`request` `{method, path, params}` (`$TOKENS`, defined in `meta.tokens`; own ids use the AMENDMENT 4
32-character form; signed writes carry recvWindow 3000 and signed reads 5000, plan C-04), `state` (the
truth model before the request), `expect` (http, code, msg, body subset, body_keys, body_absent, events,
headers, log, later_reads, `by_switch`), `cases` (one test id per case), `switch`, `faults`,
`fact_status`, `unverified`, `verify_by`, `kills`, `plan`, `doc`, `plan_5_6_class`, `note`.

- `venue`: FAPI = USD-M `/fapi`; DAPI = COIN-M `/dapi`; BOTH = the `/dapi` twin of the request answers
  the same, allowed only when the row cites a COIN-M source (the builder and the checker refuse a BOTH
  row without one); SPOT = the account-wide spot host `/sapi`.
- `basis`: EXCHANGE (a Binance behaviour; the default), TRANSPORT_MODEL (the fake's wire fault model,
  e.g. CONNECT_FAIL) or FAKE_RULE (the fake's own guard or invariant, e.g. the 405 answers). Only
  EXCHANGE rows need a COIN-M source to be BOTH.
- `dapi_half`: on a FAPI row, `{status: UNVERIFIED, why, path?, doc?}` when the fake also serves the row
  on the `/dapi` twin but no COIN-M source states it. Where COIN-M documents a different answer, the
  twin is its own DAPI row instead (WF-CXL-05, WF-RD-18, WF-ERR-14).

`plan_5_6_class` is a cross-reference only: the class P5 PLAN 5.6, as written, gives the expected code.
It is never an input to the fake (the fake shares no code or rule with src, C-28).

<!-- gen:counts -->
189 rows. Groups: ORD 7, ID 7, FLT 15, TIF 9, RO 6, STP 7, CXL 5, AMD 12, ALG 25, SET 10, RD 18, RL 8, ERR 14, TIME 7, STR 21, ACC 4, SYM 8, FBD 3, CM 3. Venues: FAPI 93, DAPI 24, BOTH 70, SPOT 2. Status: VERIFIED 129, VERIFIED_LIVE 2, UNVERIFIED 58. Basis: EXCHANGE 183, TRANSPORT_MODEL 2, FAKE_RULE 4. FAPI rows whose /dapi half is UNVERIFIED: 21. Switches: 21.
<!-- /gen:counts -->

The plan expects "about 120 rows"; E6 may merge rows; keep the citations of merged rows.

<!-- gen:killers -->
Meta-mutations of E6 and the rows that must kill them: F-01: WF-ID-01, WF-ID-02; F-02: WF-RO-01, WF-RO-02; F-03: WF-ERR-12; F-04: WF-ERR-05, WF-ERR-06, WF-ERR-07; F-05: WF-ERR-13; F-06: WF-ORD-04, WF-ORD-05; F-07: WF-RL-01, WF-RL-02, WF-RL-06.
<!-- /gen:killers -->

Request log (`meta.request_log_schema`): method, path, client id, phase (CONNECT, WRITE, READ, DONE),
executed, canonical-params sha256 (without timestamp, recvWindow, signature), venue, recorded_forbidden.

### Switches

Every campaign scenario runs under every switch value (RC-A01). The first eight are the plan's (E6
line 1260); the others are PROPOSED under the plan's own rule "a switch for every RV or UNVERIFIED
behaviour", because the facts behind them are UNVERIFIED and no plan switch covers them. Three of them
are the RV behaviours RC-A01 names (client-id reuse, REST REJECTED, trigger event order); RC-A01's
"-2013 lag" is the QUERY_LAG fault, whose lag each scenario sets.

<!-- gen:switches -->
| Switch | Origin | Values (default first) | Rows |
|---|---|---|---|
| COINM_CONDITIONAL_ROUTE | plan E6 | ALGO, ORDER | WF-ORD-05 |
| CLOSEPOSITION_RULE | plan E6 | PAGES, ERRORS | WF-ALG-02, WF-ALG-04 |
| OPENORDERS_INCLUDES_ALGO | plan E6 | FALSE, TRUE | WF-ALG-19 |
| PARTIAL_MARKET_FINAL_STATUS | plan E6 | EXPIRED, CANCELED | WF-TIF-09 |
| N_COMMISSION_SEMANTICS | plan E6 | PER_FILL, CUMULATIVE | WF-STR-21 |
| ALGO_TRIGGER_CLIENT_ID_FORM | plan E6 | EXCHANGE_GENERATED, CLIENT_ALGO_ID | WF-ALG-07 |
| TWO_STOPS_COEXIST | plan E6 | TRUE, FALSE_CLOSEPOSITION, FALSE_ALL | WF-ALG-21 |
| DELIVERY_CANCELS_OPEN_ORDERS | plan E6 | FALSE, TRUE | WF-STR-19 |
| CM_FOK_GTX_FORM | proposed | EXPIRED_EVENT, ERROR_CODE | WF-TIF-05, WF-TIF-07 |
| REDUCE_ONLY_EXCESS | proposed | CLIP_EXPIRE, REJECT | WF-RO-02 |
| STP_ON_TRIGGERED_ALGO | proposed | APPLIES, IGNORED | WF-STP-07 |
| CLOSEPOSITION_STOP_EXPIRES_AT_FLAT | proposed | EXPIRES, STAYS | WF-ALG-13 |
| MARGINTYPE_COUNTS_ALGO | proposed | TRUE, FALSE | WF-SET-07 |
| CROSS_SEGMENT_HISTORY | proposed | BOTH, SEGMENT_ONLY | WF-RD-08 |
| COINM_ALGO_UPDATE_STREAM | proposed | NONE, ALGO_UPDATE | WF-ALG-22 |
| LISTENKEY_SCOPE | proposed | PER_ACCOUNT, PER_KEY | WF-STR-04 |
| CLIENT_ID_REUSE_AFTER_TERMINAL | proposed | ACCEPTED, REFUSED | WF-ID-03 |
| REST_REJECTED_STATUS | proposed | NEVER, BODY_REJECTED | WF-ORD-07 |
| ALGO_TRIGGER_EVENT_ORDER | proposed | ORDER_FIRST, ALGO_FIRST | WF-ALG-07 |
| AMBIGUOUS_CODE_EXECUTED | proposed | TRUE, FALSE | WF-ERR-10, WF-ERR-11, WF-ERR-14 |
| LIQUIDATION_CANCEL_FORM | proposed | EXPIRED_ER5, CANCELED | WF-STR-17 |
<!-- /gen:switches -->

Defaults: the plan fixes only COINM_CONDITIONAL_ROUTE = ALGO. TWO_STOPS_COEXIST = TRUE matches FakeKraken's
switch of the same name (kr-design PLAN.md). ALGO_TRIGGER_CLIENT_ID_FORM = EXCHANGE_GENERATED,
ALGO_TRIGGER_EVENT_ORDER = ORDER_FIRST, MARGINTYPE_COUNTS_ALGO = TRUE and AMBIGUOUS_CODE_EXECUTED = TRUE
are the fail-closed choices (the last one: an INDETERMINATE code -1016, -5028 or -4188 leaves an order
behind). TWO_STOPS_COEXIST's refusal code is a parameter (default -4130): that number comes from
third-party sources only and is NOT on the official error page (si-design U8).

### Fault plan

The E6 fault names next to the RECONCILIATION 9.1 names that SimExchange (E10) reuses. The two lists do not
match one to one (9.1 has DELAY_RESPONSE, HTTP_ERROR, NET_DOWN; E6 splits them), so E10 needs this map.
QUERY_LAG takes `positions` = LAG (default: positionRisk hides the fill too, the worst case for O17) or
IMMEDIATE, because RC-A12 leaves open whether positionRisk lags.

<!-- gen:faults -->
| Fault (E6 plan) | RC 9.1 name | Executed |
|---|---|---|
| DROP_RESPONSE | DROP_RESPONSE / HTTP_ERROR | yes (kind -1016: per switch AMBIGUOUS_CODE_EXECUTED, default yes) |
| REFUSE_NOT_EXECUTED | HTTP_ERROR | no |
| CONNECT_FAIL | NET_DOWN (part) | no |
| QUERY_LAG | QUERY_LAG | yes |
| STREAM_DROP | STREAM_DROP | - |
| STREAM_DUP | STREAM_DUP | - |
| STREAM_REORDER | STREAM_REORDER | - |
| STREAM_DELAY | DELAY_RESPONSE (stream side) | - |
| LISTENKEY_EXPIRE | - | - |
| DISCONNECT_24H | - | - |
| FILL_SCHEDULE | FILL_SCHEDULE | - |
| ALGO_FAULT | ALGO_FAULT | - |
| FOREIGN_ORDER | FOREIGN_ORDER | - |
| FOREIGN_POSITION | FOREIGN_POSITION | - |
| EXTERNAL_CLOSE | EXTERNAL_CLOSE | - |
| LIQUIDATE | LIQUIDATE | - |
| ADL | ADL | - |
| ACCOUNT_EVENT | ACCOUNT_EVENT | - |
| CLOCK_SKEW | CLOCK_SKEW | offset: no (-1021); me_window_breach: per switch AMBIGUOUS_CODE_EXECUTED, default yes |
| RATE_429 | HTTP_ERROR (429) | - |
| BAN_418 | HTTP_ERROR (418) | - |
| SYMBOL_RESTRICT | - | - |
| PERMISSION_FLIP | - | - |
<!-- /gen:faults -->

## rc_ft.json and ex_t.json

Row fields: `id`, `title`, `gate` (P5, P5_STATIC, P6, P19, VOID, OUTSIDE_P5_SET), `owners` (plan tasks that
write the test), `mandatory`, `injected`, `variants`, `expected` (each `{id, kind, assert}`; kinds LOG,
STATE, EVENT, REPORT, TIMING, ORDER, STATIC), `switch_variants`, `always_assert` (RC-U01..U08, E19),
`extra_assert`, `keys` (config keys with the plan's value and line), `wire_facts`, `wire_unverified`
(the linked wire rows that are UNVERIFIED), `wire_dapi_unverified` (the linked FAPI rows whose `/dapi`
half is UNVERIFIED), `amendments` (plan amendments that change the doc row), `void` (doc parts that do
not apply on the router or in Phase 5, with the reason), `open_items`, `fact_status`, `unverified`,
`depends_unverified`, `doc` (the doc table row), `doc_text` (its two cells, copied by the builder), `plan`.

Where an amendment changes a doc row, its effect is folded into `expected` and the superseded doc wording
is listed in `void` (RC-FT02, RC-FT15, RC-FT31); `amendments` records why. AMENDMENT 5 applies to E19: SI9
lands before E19 and E10 gives SimExchange the gate switches (write.status UNKNOWN among them).

Gates follow C-06 and E19 (PLAN.md lines 126 and 1688): RC-FT01..15, 17..26, 28..31 and the clock-jump
variant run in Phase 5 on SimExchange (RECONCILIATION 9.2 had given FT13-16, FT19, FT22-26, FT29 to
Phase 19; Phase 19 re-runs them as router drills); FT16 is void (replaced by RC-FT17 v2); FT27 moves to
Phase 6. EX-T01..05, T07..09 (preplaced_stop UNPROVEN only), T12, T15, T16, T18 are in the set; EX-T06 is
a static contract (E0, proven in E11, and the container run of E16); EX-T10 is Phase 19 (watchdog);
EX-T11, T13, T14, T17 are outside the Phase 5 set.

<!-- gen:scenarios -->
| Id | Gate | Owner tasks | Facts | UNVERIFIED wire rows (whole / dapi half) | Title |
|---|---|---|---|---|---|
| RC-FT01 | P5 | E11, E19 | VERIFIED | WF-ALG-01, WF-ALG-02 / WF-RD-07 | M§78: crash after submit, before the response, never duplicates |
| RC-FT02 | P5 | E11, E19 | VERIFIED | WF-RD-06 / WF-RD-04, WF-RD-06, WF-RD-07, WF-RD-09 | Crash before the bytes leave, or with the request lost: NOT_SENT or ABSENT, never a resend |
| RC-FT03 | P5 | E11 | VERIFIED | WF-ERR-02 / - | Ambiguous answer without a crash: UNKNOWN_OUTCOME, frozen, found by id, never resent |
| RC-FT04 | P5 | E11 | VERIFIED | - / - | Documented failures: an entry fails once; a reduce-only close retries and succeeds |
| RC-FT05 | P5 | E11 | VERIFIED | WF-ERR-12 / - | Query lag inside the settle window: PENDING, no early ABSENT, no resend |
| RC-FT06 | P5 | E12 | VERIFIED | WF-ALG-01, WF-ALG-02, WF-ALG-21 / - | Partial fill, lost cancel answer, growing position: terminal partial and resized protection |
| RC-FT07 | P5 | E12 | VERIFIED | WF-ALG-01, WF-ALG-05, WF-ALG-17, WF-ALG-22 / - | Stop placement fails or stays INDETERMINATE: reduce-only close at the deadline |
| RC-FT08 | P5 | E12 | VERIFIED | WF-ALG-12, WF-ALG-13, WF-ALG-22 / - | The exchange silently removes the stop: found by event or poll, re-placed in time |
| RC-FT09 | P5 | E12 | VERIFIED | WF-ALG-11 / - | Stop REJECTED at trigger or stuck TRIGGERING: emergency reduce-only close |
| RC-FT10 | P5 | E12 | VERIFIED | WF-ERR-09 / WF-RD-09 | One open-order read fails: UNKNOWN, never MISSING, no duplicate stop |
| RC-FT11 | P5 | E13 | UNVERIFIED | WF-STR-07, WF-ALG-07 / WF-STR-07, WF-RD-07 | Silent stream drop with a fill and a stop hit in the gap: detected, FULL run, belief corrected |
| RC-FT12 | P5 | E13 | VERIFIED | - / - | Duplicate, reordered, overlapping or late events: one accounting, no regression |
| RC-FT13 | P5 | E13 | VERIFIED | WF-ALG-07 / - | Network down 5 minutes with a protected position and a stop hit; an entry in flight |
| RC-FT14 | P5 | E13 | VERIFIED | - / - | 429, then a 418 ban: non-essential traffic stops, protection holds, no second ban |
| RC-FT15 | P5 | E19 | VERIFIED | WF-ALG-07 / WF-RD-16 | Router power cut with a LIVE position (core absent about 20 minutes) |
| RC-FT16 | VOID | - | NOT_APPLICABLE | - / - | Windows sleep gap (void on the router) |
| RC-FT17 | P5 | E11, E13 | VERIFIED | - / WF-RD-16 | Clock skew +1500 ms: definitive -1021, resync, no resend loop; host clock jump at boot |
| RC-FT18 | P5 | E13 | VERIFIED | WF-STR-20 / WF-ID-06, WF-RD-04 | Journal from an older backup; foreign order and position on an active symbol |
| RC-FT19 | P5 | E13 | VERIFIED | WF-STR-17 / WF-RD-12 | External close, liquidation or ADL while local state is open: classified, leftovers cancelled |
| RC-FT20 | P5 | E11 | VERIFIED | - / - | Double dispatch of one intent: duplicate refused; a leak is cancelled and reduced |
| RC-FT21 | P5 | E13 | VERIFIED | - / - | WITHDRAW event; unexplained balance drift; funding-explained drift |
| RC-FT22 | P5 | E16 | VERIFIED | - / WF-RD-04 | AI harness killed, then the human's emergency stop |
| RC-FT23 | P5 | E5, E16 | VERIFIED | - / WF-RD-09 | Disk full plus harness killed, then Close All (variant: emergency boot with the database full) |
| RC-FT24 | P5 | E16 | VERIFIED | - / - | core killed, then the emergency close-all boot |
| RC-FT25 | P5 | E16 | VERIFIED | - / - | Crash in the middle of Close All or of a repair: resumed from a fresh listing, never over-closed |
| RC-FT26 | P5 | E16 | VERIFIED | - / - | Corrupt database at start with open positions: HALTED start from EC and the exchange |
| RC-FT27 | P6 | - | NOT_APPLICABLE | - / - | CLI killed with a write tool in flight |
| RC-FT28 | P5 | E13 | VERIFIED | WF-SYM-05, WF-ERR-09 / WF-SYM-05 | Bad inputs and degraded exchange: no order, positions untouched, unknown enum is UNKNOWN |
| RC-FT29 | P5 | E16 | VERIFIED | WF-STR-20 / WF-RD-04, WF-RD-09 | core.db deleted with open positions (one unprotected) and resting entries, then emergency close-all |
| RC-FT30 | P5 | E13 | UNVERIFIED | WF-ERR-12 / WF-RD-09 | Late order after ABSENT: quarantine blocks the second entry; the 90 s residual is an example |
| RC-FT31 | P5 | E13 | VERIFIED | - / WF-RD-04, WF-RD-07 | A resting entry is working when core dies: adopted, fills protected first, the rest cancelled before RUNNING |
| EX-T01 | P5 | E5, E16 | VERIFIED | WF-ALG-12, WF-ALG-01 / - | F-06: core.db locked and the stop silently removed: protection through the EmergencyJournal |
| EX-T02 | P5 | E5, E16 | VERIFIED | - / - | Disk full with a protection failure; variant: the human presses CLOSE ALL |
| EX-T03 | P5 | E5, E16 | VERIFIED | - / WF-RD-04 | Both journals fail with an unprotected position; killed after the close is sent |
| EX-T04 | P5 | E5, E16 | VERIFIED | - / - | Database commit late after the fallback (CP-J1); tx1 commits and tx2 fails (CP-J4) |
| EX-T05 | P5 | E5, E16 | VERIFIED | - / - | Torn EmergencyJournal tail; crash during replay; a hash-chain break |
| EX-T06 | P5_STATIC | E0, E11, E16 | VERIFIED | - / WF-RD-04 | The dispatch path reaches neither Store nor OMS; emergency boot with core.db absent |
| EX-T07 | P5 | E19 | VERIFIED | - / - | Kill right after the fill with preplaced_stop UNPROVEN: the unprotected window is recorded (W2) |
| EX-T08 | P5 | E19 | VERIFIED | - / - | Armed-stop failure matrix under UNPROVEN: no armed stop is ever placed |
| EX-T09 | P5 | E19 | VERIFIED | - / - | Process frozen between the fill and the stop under UNPROVEN: the window equals the freeze (W3) |
| EX-T10 | P19 | - | NOT_APPLICABLE | - / - | Dead-core sweep (watchdog) |
| EX-T11 | OUTSIDE_P5_SET | - | VERIFIED | - / - | resting_allowed=false refuses GTC/GTX entries (setting variant) |
| EX-T12 | P5 | E16 | VERIFIED | - / - | Account breach with FLATTEN and a grace; crash while running; clearing; WIND_DOWN; database locked |
| EX-T13 | OUTSIDE_P5_SET | - | VERIFIED | - / - | Stage demotion of a strategy version |
| EX-T14 | OUTSIDE_P5_SET | E13 | UNVERIFIED | WF-RD-17 / - | API permission reads: withdrawals enabled, drift, read errors, endpoint not callable |
| EX-T15 | P5 | E0, E19 | VERIFIED | - / - | Static: write method names and the single caller |
| EX-T16 | P5 | E5, E16 | VERIFIED | - / - | core.db locked; STOP LIVE and a WIND_DOWN job cancel entries; AI cancel and close end NOT_SENT |
| EX-T17 | OUTSIDE_P5_SET | - | VERIFIED | WF-TIF-03 / - | Resting entries allowed (default): GTC and GTX handling, sleep gap after acceptance |
| EX-T18 | P5 | E16 | VERIFIED | - / - | A working resting entry is cancelled by id under every gate close (DA-02, BK-07) |

223 expected assertions in all (RC 161, EX 62).
<!-- /gen:scenarios -->

## What fact_status means

- wire rows: VERIFIED = the answer is stated on an official page (or both contradicting pages agree on
  it); VERIFIED_LIVE = measured from the official API on 2026-10-15; UNVERIFIED = the answer, the code,
  its HTTP status or a bound is not documented, the pages contradict each other, or the row is an
  injected failure mode beyond what a page states. Where a switch exists, the fake must implement every
  value. A BOTH row's status covers both hosts; a FAPI row's `dapi_half` carries the `/dapi` status.
- scenario rows: UNVERIFIED = an expected value of the scenario rests on an unproven exchange fact that no
  switch value covers (RC-FT11: user-stream ping cadence; RC-FT30: the REST lag bound, RC-A12; EX-T14: the
  apiRestrictions semantics). NOT_APPLICABLE = VOID, P6 or P19 rows. Other rows are VERIFIED in this sense
  only; `wire_unverified` and `wire_dapi_unverified` still list every UNVERIFIED wire fact they use.

<!-- gen:unverified -->
UNVERIFIED and LIVE wire rows (58 UNVERIFIED, 2 VERIFIED_LIVE):

| Row | Venue | Status | Why |
|---|---|---|---|
| WF-ORD-05 | DAPI | UNVERIFIED | the effective date of the COIN-M rejection is 'announced separately' (CM-UM notice C.6; U-BN-10) |
| WF-ORD-06 | BOTH | UNVERIFIED | the per-endpoint code for a missing mandatory parameter is not stated; -1102 is the generic page code |
| WF-ORD-07 | FAPI | UNVERIFIED | BX-LIF-01: REJECTED is in the REST status enum, but what a REST REJECTED order looks like (versus an error answer) is undocumented; the stream X list has no REJECTED |
| WF-ID-02 | DAPI | UNVERIFIED | the COIN-M error page has no -4116; the duplicate-id answer of dapi is not documented |
| WF-ID-03 | FAPI | UNVERIFIED | BX-ORD-03 RV: how long a closed order's id stays reserved, and what a query by a reused id returns, is not documented |
| WF-FLT-11 | DAPI | VERIFIED_LIVE | LIVE measurement of the official API (2026-10-15) |
| WF-FLT-14 | FAPI | UNVERIFIED | BX-ALG-13: the change log says 200 across all symbols, the definitions page still shows MAX_NUM_ALGO_ORDERS 100 per symbol |
| WF-FLT-15 | DAPI | UNVERIFIED | LIVE 2026-10-15 value, marked 'possibly stale' by the plan; the dapi algo service parameters are UNVERIFIED (C-11) |
| WF-TIF-02 | FAPI | UNVERIFIED | the expiry reason er of a GTD end is not in the er list (0-9); DOC says auto-cancel may be delayed |
| WF-TIF-03 | DAPI | UNVERIFIED | the absence of GTD is LIVE (dapi exchangeInfo timeInForce list); the refusal code is the fake's choice |
| WF-TIF-05 | DAPI | UNVERIFIED | the COIN-M error page has no -5022; its er list adds 11 'failed Post-only check' |
| WF-TIF-07 | DAPI | UNVERIFIED | the COIN-M error page has no -5021; its er list adds 10 'FOK order could not be filled completely' |
| WF-TIF-09 | BOTH | UNVERIFIED | BX-LIF-05: the REST status a partly filled MARKET order ends in is not stated |
| WF-RO-01 | BOTH | UNVERIFIED | the code for a reduce-only order that would increase the position is not documented; -2022 names 'conflicts with existing open orders' |
| WF-RO-02 | BOTH | UNVERIFIED | whether Binance clips or refuses an oversize reduce-only order is not documented |
| WF-STP-07 | FAPI | UNVERIFIED | P5 PLAN C-21 and section 17: whether STP acts on a triggered algo order is UNVERIFIED |
| WF-CXL-03 | BOTH | UNVERIFIED | the docs do not say whether a never-seen id gets -2011 or -2013; the client treats both alike (O13) |
| WF-ALG-01 | FAPI | UNVERIFIED | the parameter list is DOC, but which of triggerPrice, quantity, price each type requires is RV (BX-ALG-03) |
| WF-ALG-02 | FAPI | UNVERIFIED | BX-ALG-06: the algo pages and the error list contradict each other |
| WF-ALG-04 | FAPI | UNVERIFIED | BX-ALG-06; the PAGES refusal code is the fake's choice (-1106 PARAM_NOT_REQUIRED) |
| WF-ALG-05 | FAPI | UNVERIFIED | which of -2021 and -4142 Binance returns for which type is not stated |
| WF-ALG-07 | FAPI | UNVERIFIED | BX-ALG-10: the engine order's client id and the event order are not documented |
| WF-ALG-09 | FAPI | UNVERIFIED | the refusal code for a callbackRate out of range is not documented |
| WF-ALG-11 | FAPI | UNVERIFIED | an injected failure mode: the stall itself is not documented; TRIGGERING is a DOC status |
| WF-ALG-12 | FAPI | UNVERIFIED | an injected failure mode (RC-FT08): Binance documents no silent removal; protection must not depend on an event (BX-DC-07) |
| WF-ALG-13 | FAPI | UNVERIFIED | BX-ALG-15: GTE_GTC appears only in prose; whether our closePosition stop behaves as GTE_GTC is not documented |
| WF-ALG-16 | FAPI | UNVERIFIED | the algo cancel error for a non-working algo is not documented |
| WF-ALG-17 | FAPI | UNVERIFIED | BX-ALG-08: the REST algoStatus value set is not listed (examples NEW, CANCELED only) |
| WF-ALG-18 | FAPI | UNVERIFIED | the retention rule is DOC; the not-found code of the algo query is not documented |
| WF-ALG-19 | FAPI | UNVERIFIED | BX-ALG-11: openOrders is described without mention of algo orders |
| WF-ALG-21 | FAPI | UNVERIFIED | BX-PROBE-06 / si-design U8: coexistence and the error code are undocumented; -4130 comes from third-party sources and is NOT on the official error page |
| WF-ALG-22 | DAPI | UNVERIFIED | C-11: the COIN-M algo parameter page did not render; where COIN-M algo updates arrive is a P5-P1 item |
| WF-ALG-23 | DAPI | UNVERIFIED | no single-algo GET is documented for COIN-M (C-11); its absence is not proven |
| WF-SET-01 | FAPI | UNVERIFIED | BX-ACC-04: the leverage response fields were not read |
| WF-SET-07 | BOTH | UNVERIFIED | BX-ACC-03: whether algo orders count as open orders for -4047 is not stated |
| WF-SET-09 | FAPI | UNVERIFIED | BX-ACC-03: the parameter name and values were not read; the success body is assumed |
| WF-RD-06 | FAPI | UNVERIFIED | the window rule is DOC; the refusal code of a 7-day window is the fake's choice (-1127) |
| WF-RD-08 | BOTH | UNVERIFIED | the change log states both are returned since 2026-08-05; the exact semantics are not given |
| WF-RD-11 | FAPI | UNVERIFIED | the change log removes `page`; what Binance answers when it is sent is not stated (fake: -1103 UNKNOWN_PARAM) |
| WF-RD-17 | SPOT | UNVERIFIED | BX-SEC-05: field semantics and whether a futures-only key may call it are RV |
| WF-RD-18 | DAPI | UNVERIFIED | the COIN-M Query Order page was not captured; that the query carries cumBase (not cumQuote) is read from the CM-UM notice C.1, which drops cumQuote/cumBase from the place, modify and cancel answers only |
| WF-RL-06 | DAPI | UNVERIFIED | S9 says one shared 300/10 s pool; LIVE dapi exchangeInfo (2026-10-15) lists ORDERS 1200/1m only |
| WF-ERR-02 | BOTH | UNVERIFIED | the codes and their meaning (execution status unknown) are DOC; the HTTP status that carries them is not documented (the fake uses 500), and executing the order is the injected worst case |
| WF-ERR-09 | BOTH | UNVERIFIED | BX-ERR-05: 'please retry later' with no statement whether execution is excluded |
| WF-ERR-10 | BOTH | UNVERIFIED | whether -1016 excludes execution is not documented; CM maintenance also gave 239999 and -1109 |
| WF-ERR-11 | FAPI | UNVERIFIED | BX-PROBE-16: whether -5028 guarantees that no order exists is unproven; its HTTP status is not documented (the fake uses 400) |
| WF-ERR-12 | BOTH | UNVERIFIED | an injected failure mode: the lag is DOC ('may experience query delays'), its bound is not (RC-A12), and whether positionRisk lags like the order queries is unknown (RC-A12) |
| WF-ERR-14 | DAPI | UNVERIFIED | as -5028 (BX-PROBE-16): whether -4188 guarantees that no order exists is unproven; its HTTP status is not documented (the fake uses 400) |
| WF-TIME-05 | BOTH | UNVERIFIED | BX-SEC-03 / SC-RV-04: REST General Info documents HMAC and RSA only; Ed25519 is documented for WebSocket session.logon |
| WF-TIME-06 | BOTH | UNVERIFIED | the HTTP status of -2015 on REST is not stated (the WebSocket API page shows 401) |
| WF-STR-04 | BOTH | UNVERIFIED | the DOC says 'an account with an active listenKey'; per account or per key is a P5-P1 item |
| WF-STR-07 | FAPI | UNVERIFIED | BX-RL-06 documents the 3-minute ping for market streams and the WebSocket API; the user-stream pages do not state it |
| WF-STR-17 | BOTH | UNVERIFIED | the autoclose- marker and er 5 'expired when the account was liquidated' are DOC on both pages, but whether the liquidation's cancel of the open orders shows as EXPIRED er 5 or as CANCELED is not |
| WF-STR-19 | FAPI | UNVERIFIED | the prefix is DOC only on a legacy Portfolio-Margin page; whether delivery cancels open orders is not documented (U-BN-11) |
| WF-STR-20 | BOTH | UNVERIFIED | BX-STR-08: the push rule is DOC; foreign-order visibility on the stream is derived |
| WF-STR-21 | FAPI | UNVERIFIED | BX-LIF-03: 'Commission' without saying per fill or cumulative |
| WF-SYM-02 | DAPI | UNVERIFIED | the COIN-M error page lists none of -4105..-4107, -4400, -4401; the fake reuses the USD-M codes |
| WF-SYM-05 | FAPI | UNVERIFIED | the refusal code for a new order in TRADING_CANCEL_ONLY / TRADING_HALT is not documented |
| WF-SYM-08 | FAPI | VERIFIED_LIVE | LIVE measurement of the official API (2026-10-15) |
| WF-CM-01 | DAPI | UNVERIFIED | the contract size and integer step are LIVE (dapi exchangeInfo); the refusal code of a fractional count is not documented (-1111 precision or -4023 step size; the fake uses -1111) |

FAPI rows whose /dapi half is UNVERIFIED (21): the fake serves the row's answer on the /dapi twin too, but no COIN-M source states it.

| Row | Row status | Why the /dapi half is UNVERIFIED |
|---|---|---|
| WF-ID-03 | UNVERIFIED | no COIN-M source states the id-reuse rule; the fake applies the same switch on /dapi/v1/order |
| WF-ID-06 | VERIFIED | the COIN-M New Order page was not captured; the fake generates an id on /dapi/v1/order the same way |
| WF-ID-07 | VERIFIED | the COIN-M New Order page was not captured: CM-ERR -4015 bounds the length at 36 but states no character set |
| WF-STP-05 | VERIFIED | the STP FAQ is a USD-M page; the CM-UM notice says only that the UM STP setting applies to COIN-M |
| WF-STP-06 | VERIFIED | the STP FAQ is a USD-M page; the CM-UM notice says only that the UM STP setting applies to COIN-M |
| WF-SET-01 | UNVERIFIED | the COIN-M leverage answer was not captured (its fields need not match maxNotionalValue); only the ACCOUNT_CONFIG_UPDATE ac{s,l} event is COIN-M DOC |
| WF-SET-02 | VERIFIED | CM-ERR lists -4028 'Leverage %s is not valid', but the bracket-1 maximum is a USD-M change-log fact (POST /fapi/v1/leverage); the COIN-M maximum was not read |
| WF-SET-09 | UNVERIFIED | the COIN-M Change Margin Type page was not captured |
| WF-RD-03 | VERIFIED | the COIN-M Query Order retention rule was not captured (CM-ERR lists -2013, but not when it applies) |
| WF-RD-04 | VERIFIED | the COIN-M Current All Open Orders page (its weights) was not captured; the CM-UM notice shows only that GET /dapi/v1/openOrders exists (WF-RD-05) |
| WF-RD-06 | UNVERIFIED | COIN-M allOrders: only the plan's limit 100 (4.5) is stated; the window rule, the symbol-optional change and the refusal code are USD-M pages |
| WF-RD-07 | VERIFIED | the COIN-M Account Trade List page was not captured (its symbol or pair parameters and its span need not match) |
| WF-RD-09 | VERIFIED | the COIN-M twin is GET /dapi/v1/positionRisk (plan 4.5); its page was not captured, so the v3 field list and the absence of marginType and leverage must not be assumed on /dapi |
| WF-RD-12 | VERIFIED | forceOrders is a COIN-M twin in plan 4.5, but its weights and retention were not captured |
| WF-RD-16 | VERIFIED | the COIN-M Check Server Time page was not captured |
| WF-RL-05 | VERIFIED | the COIN-M endpoint weights were not captured; the weights of plan 4.5 are the USD-M pages |
| WF-STR-07 | UNVERIFIED | the COIN-M user-stream page states no ping cadence either; the fake pings dstream on the same cadence |
| WF-STR-19 | UNVERIFIED | COIN-M quarterly symbols exist (LIVE: 5 CQ, 5 NQ), but no COIN-M page states the settlement marker or the fate of open orders either |
| WF-STR-21 | UNVERIFIED | as the row: no COIN-M page says whether n is per fill or cumulative; the fake applies the same switch on dstream |
| WF-SYM-05 | UNVERIFIED | -4140 is not on the COIN-M error page and the COIN-M contract-status list was not captured |
| WF-SYM-08 | VERIFIED_LIVE | COIN-M quarterly symbols exist (LIVE: 5 CQ, 5 NQ), but their delivery time, reduce-only window and status path were not read |
<!-- /gen:unverified -->

## Findings for the lead (each names the owner; no file outside this folder was changed)

1. COIN-M error codes differ from USD-M (CM error page capture). On COIN-M, -4087 is INVALID_PAIR and
   -4088 is INVALID_TIME_INTERVAL (USD-M: reduce-only permission and no-place permission); COIN-M uses
   -4089/-4090 for those, -4112 for -4118, -4113 for -4131, -4150 for -4161, -4178 for -4164, -4188 for
   -5028 and -4196..-4199 for -5025/-5027/-5026/-5024. The COIN-M page lists none of -4116, -4117,
   -4105..-4107, -4140, -4141, -4400, -4401, -4402, -4403, -5021, -5022, -5040, -5043, -5047. Plan 5.6 is
   one table, so as written: COIN-M -4197 "same order" (the twin of -5027, "counts as success") and
   -4188 (the twin of -5028, which carries the clock-resync flag) fall to "unknown code" INDETERMINATE, and
   COIN-M -4087/-4088 get EXCH.ACCOUNT_RESTRICTED. Owner: E1 (`outcomes.classify_write_outcome`): a
   per-segment code table, as AMENDMENT 4 already asks ("each adapter has its own write-outcome
   classifier"). DOC codes the fake answers that 5.6 sends to "unknown code": USD-M -5024, -5025; COIN-M
   -4089, -4090, -4112, -4113, -4150, -4196, -4197, -4198, -4199 and -4188 (WF-ERR-14).
2. COIN-M answers are not USD-M answers with another path: the query and cancel bodies carry cumBase,
   not cumQuote (WF-RD-18, WF-CXL-05); positionRisk is `/dapi/v1/positionRisk`, not the v3 field list
   (WF-RD-09 dapi half); COIN-M has no asset-mode `ai` event (WF-STR-14). Many COIN-M pages were not
   captured, so those rows are FAPI with an UNVERIFIED `dapi_half` (list above). Owner: P5-P1 (re-read
   the COIN-M Query/Cancel Order, positionRisk, userTrades, leverage, allOrders and forceOrders pages);
   E6 must not invent the `/dapi` answers beyond what those rows say.
3. RC-FT04 injects -1008 on a reduce-only close and expects backoff retries. The official 503/-1008 text
   exempts reduce-only and close-position orders, so FakeBinance must not script it (WF-RO-04). rc_ft.json
   replaces that variant (v4: the close executes at once). Owner: E11 / E19.
4. RC-FT01/02 under AMENDMENT 5: restart resolves an UNKNOWN first by write.status. RC-FT02's "after tx2,
   before the bytes" splits: a core crash on the same boot id ends NOT_SENT with no ABSENT and no
   quarantine; a host power cut, write.status UNKNOWN and a request lost on the wire keep ABSENT and Q01.
   RC-FT01 no longer asserts which read comes first (S5's FULL reads, userTrades by symbol, precede S6).
   Owner: E11, E19.
5. RC-FT06 under AMENDMENT 5 E12: a stop move is gate.replace_stop; on Binance's U8 error the zero-gap
   bridge completes it, and the max_gap_ms window remains only for TWO_STOPS_COEXIST = FALSE_ALL.
   Owner: E12 (and SI6 for the bridge).
6. EX-T03: plan D14 makes the VolatileJournal close (no durable row by design) a DURABILITY_VIOLATION and
   an EXCHANGE_FAULT input, with an N13 sweep; AMENDMENT 5 exempts only gps/gfl/gfd. The tables follow
   the plan; decide whether VolatileJournal closes should be exempt (open item in ex_t.json).
7. A REST order answer with status REJECTED (BX-LIF-01, now switch REST_REJECTED_STATUS, WF-ORD-07) has no
   row in plan 5.1: O4 covers 200 NEW and O8 an error outcome. Owner: E1/E3: classify it as a definitive
   no-fill REJECTED, or UNKNOWN by O15.
8. RC-FT30 assumes positionRisk lags with the orders (QUERY_LAG positions=LAG). With IMMEDIATE, O17 never
   decides ABSENT and the path is D2. Owner: E13 adds that variant, or the lead pins LAG (open item).
9. EX-T17 says GTC and GTX entries are "sent as GTD"; C-13 decided GTX stays GTX with a Guard TTL and
   COIN-M GTC/GTX are refused (C-12). EX-T17 is outside the gate set; its "if run" expectations follow
   C-13.
10. RC-FT29 variant "core hung": E16 makes emergency mode refuse while core holds the flock, and ending a
    hung core is the Phase 19 watchdog (C-16, EX-T10). Decide: move the variant to Phase 19, or name the
    Phase 5 path.
11. RC-FT31 and EX-T18 (a): plan 7.6 S8 cancels working LIVE entries at every start; it was written for
    "live_authorized=false after a restart", which AMENDMENT 3 replaced with a durable lva_. The tables keep
    S8 unconditional (the plan text, fail closed); confirm it.
12. AC-adapter variants (RC-FT31, EX-T18 (b)) are VOID on the router: no battery signal and no
    NTC.POWER_ON_BATTERY in src. "Windows Update restart" and "PC wakes from sleep" are re-expressed as a
    container restart or power cut (E19 model).
13. RC-U09 (emergency boot and HALTED start read EC only) is in RECONCILIATION 9.1 but E19 asserts only
    RC-U01..U08; the emergency rows (RC-FT23, 24, 26, 29) list it in `extra_assert`. Owner: E19.
14. Thirteen switches are proposed (table above); without them the fake would hard-code an UNVERIFIED
    behaviour. Owner: E6.
15. RC-FT15 (router power cut) appears in no E11-E16 test list, only in E19's power-cut model.
16. Smaller DOC facts the plan does not state: COIN-M ACCOUNT_UPDATE pushes all symbols' positions
    (USD-M: changed ones only); COIN-M has no AUTO_EXCHANGE or WITHDRAW_REJECT reason (plan L-H names
    AUTO_EXCHANGE); COIN-M er adds 10 (FOK) and 11 (post-only); the LIVE dapi exchangeInfo lists no 10 s
    ORDERS limit while the CM-UM notice says the 300/10 s pool is shared (WF-RL-06); the private-stream ping
    cadence behind C-34 is documented only for market streams and the WebSocket API (WF-STR-07).
17. Items for P5-P1 (re-read of official pages) that these rows wait on: WF-ORD-05 (-4120 date), WF-ALG-22
    and WF-ALG-23 (COIN-M algo parameters, updates, single GET), WF-STR-19 (settlement prefix, delivery
    cancels), WF-STR-04 (listenKey per account or per key), WF-ID-02 (COIN-M duplicate id), WF-TIF-05/07
    (COIN-M FOK/GTX form), and the COIN-M pages of finding 2.

## Review round 2 (2026-10-23): what changed

| Finding | Verdict | Change |
|---|---|---|
| RC-FT01 e3 asserted GET by cid as the first request on the symbol | real | e3 now states N7/S6 (resolve by id, write.status first, before any new intent or dispatch; first write is S7) and says nothing about read order |
| RC-FT02 kept the pre-AMENDMENT-5 outcome for "after tx2" | real | v2 (same boot) NOT_SENT via write.status NEVER_SENT; v3 host power cut and v4 lost request keep ABSENT/Q01; superseded doc text in `void`; RC-FT01 gained the write.status amendment |
| 51 BOTH rows without a COIN-M source; cumQuote, -5028, -4140, positionRisk v3 on dapi | real | BOTH now requires a COIN-M citation (builder and checker); rows got CM-GI/CM-UDS/CM-ERR citations where the captures support them, or became FAPI with an UNVERIFIED `dapi_half`, or SPOT; DAPI twins WF-CXL-05 (cumBase), WF-RD-18 (cumBase), WF-ERR-14 (-4188); WF-STR-14 asset-mode event is FAPI only |
| fact_status contradictions (WF-RL-02, WF-ERR-02, WF-ERR-12, WF-STR-17) | real | WF-RL-02 is now the shared 1-minute counter (VERIFIED) and the fapi 10 s counter is WF-RL-08; WF-ERR-02, WF-ERR-12 and WF-STR-17 are UNVERIFIED with reasons; WF-STR-17's expect follows the new LIQUIDATION_CANCEL_FORM switch; RC-FT30 now lists WF-ERR-12 in `wire_unverified` |
| RC-A01 switches missing; -1016/-5028 executed by a default-False parameter | real | CLIENT_ID_REUSE_AFTER_TERMINAL, REST_REJECTED_STATUS (new row WF-ORD-07), ALGO_TRIGGER_EVENT_ORDER, AMBIGUOUS_CODE_EXECUTED (default TRUE; WF-ERR-10, -11, -14) |
| recvWindow 3000 on signed reads | real | GET 5000, writes 3000 (C-04) |
| EX-T06 forbidden list incomplete | real | copied verbatim from plan 4.1 (c) |
| RC-FT06 lacked AMENDMENT 5 E12; EX-T03 lacked D14 effects | real | RC-FT06 per switch value through gate.replace_stop and the zero-gap bridge; EX-T03 asserts D14 and N13 with an open item |
| build_tables.py path and absolute REPO root | real | roots found by upward search from the folder (works here and at `CACHE:p5-design/tables/`); REPO is the cache's checkout, not the worktree; checker finds roots the same way |

## Limits

- No official page was fetched again (that is P5-P1). DOC facts come from the 2026-10-15 captures and the
  BX rows; LIVE facts from the investigator's 2026-10-15 public GETs.
- Request parameters for the algo service follow the documented list; the per-type mandatory set is RV
  (BX-ALG-03), so the fake should accept the plan's request shapes and refuse only what a row names.
- Bodies give the keys the docs list; bodies the docs never showed are marked UNVERIFIED.
- Futures only (USD-M and COIN-M), as the P5 AMENDMENT FV keeps Phase 5; FV17 adds the product fakes.

## Last run

2026-10-23, review round 2 (scratch copies under `<worktree>/.cache/claude-85437152/p5p2-r2/`):

- `build_tables.py`: 0 errors; 189 wire rows (58 UNVERIFIED, 2 VERIFIED_LIVE, 21 FAPI rows with an
  UNVERIFIED `/dapi` half), RC 31 rows, EX 18 rows; roots found: CACHE `C:/Users/NSDAA/CRYPTO/.cache`,
  REPO `C:/Users/NSDAA/CRYPTO`.
- `check_tables.py`: 1086 citations checked, 0 errors, 0 warnings.
- Negative test (a copy with six injected defects: a moved citation, recvWindow 3000 on a GET, a BOTH
  row without a COIN-M source, a `dapi_half` not UNVERIFIED, an unknown wire id, a stale
  `wire_unverified`): the checker reported all six and exited 1. The builder on a copy with WF-ID-03 and
  WF-RD-01 turned back to BOTH reported 3 errors and exited 1.
- Relocation test (a copy laid out as `<CRYPTO>/.cache/p5-design/tables/` with its own PLAN.md, captures
  and docs): both scripts found the copy's roots; checker 1086 citations, 0 errors; the rebuilt JSON is
  identical to the in-place build apart from `built_utc`.
- `ruff check --isolated --select E,F,W,B,UP --ignore E501` on the six scripts: clean.
